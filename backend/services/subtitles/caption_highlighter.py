"""Editorial AI auto-highlighting for short-form video captions.

Selects high-impact words (numbers, dollar figures, brand/place names, emotional
hooks, action verbs, CTAs) via Ollama structured JSON output and applies strict
editorial guardrails (stop-word exclusion, max-per-caption & consecutive-word
caps, and Subtle/Balanced/Punchy density targets).
"""
from __future__ import annotations

import json
import math
import re
from typing import Any, Optional

from .transcript_corrector import _split_punct, vocab_set

HIGHLIGHT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "highlights": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "i": {"type": "integer"},
                    "score": {"type": "integer"},
                },
                "required": ["i", "score"],
            },
        }
    },
    "required": ["highlights"],
}

# Intensity -> (target_ratio, hard_cap_ratio, description)
INTENSITY_PROFILES: dict[str, tuple[float, float, str]] = {
    "subtle": (0.13, 0.18, "only the single strongest hook, stat, or proper noun every 1-2 captions (~12-15% of words)"),
    "balanced": (0.22, 0.28, "1 punchy keyword or 2-word key phrase per caption (~20-25% of words)"),
    "punchy": (0.32, 0.40, "1-2 high-impact keywords per caption for energetic social reels (~30-35% of words)"),
}

# Function / glue words that should NEVER be highlighted unless explicitly in user vocab
STOP_WORDS: set[str] = {
    # English function words
    "a", "an", "the", "and", "or", "but", "nor", "so", "yet", "for", "of", "in", "on", "at",
    "to", "from", "by", "with", "about", "as", "into", "onto", "through", "over", "under",
    "between", "out", "up", "down", "off", "is", "am", "are", "was", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would", "shall", "should",
    "can", "could", "may", "might", "must", "i", "me", "my", "mine", "myself", "we", "us",
    "our", "ours", "you", "your", "yours", "he", "him", "his", "she", "her", "hers", "it",
    "its", "they", "them", "their", "theirs", "this", "that", "these", "those", "there",
    "here", "where", "when", "what", "which", "who", "whom", "whose", "how", "if", "then",
    "than", "because", "while", "just", "very", "really", "actually", "literally", "basically",
    "like", "also", "too", "even", "still", "already", "some", "any", "such", "well", "now",
    "uh", "um", "uhm", "erm", "ah", "hmm", "mhm",
    # Common contractions of pronouns/auxiliaries
    "i'm", "i've", "i'll", "i'd", "we're", "we've", "we'll", "you're", "you've", "you'll",
    "they're", "they've", "it's", "that's", "there's", "here's", "he's", "she's", "what's",
    # Roman-Urdu & Urdu common postpositions / particles
    "ka", "ki", "ke", "ko", "se", "me", "mein", "pe", "par", "hai", "hain", "tha", "thi",
    "the", "ho", "hota", "hoti", "aur", "ya", "toh", "bhi", "hi", "ne", "ye", "yeh", "wo",
    "woh", "is", "us", "un", "in", "jo", "jab", "agar", "lekin", "magar", "phir", "ab",
    "کا", "کی", "کے", "کو", "سے", "میں", "پر", "ہے", "ہیں", "تھا", "تھی", "تھے",
    "اور", "یا", "تو", "بھی", "ہی", "نے", "یہ", "وہ", "اس", "ان", "جو", "جب", "اگر",
    "لیکن", "پھر", "اب", "ایک", "کہ",
}


def normalize_intensity(intensity: Optional[str]) -> str:
    key = str(intensity or "balanced").strip().lower()
    return key if key in INTENSITY_PROFILES else "balanced"


def build_highlight_prompt(
    words: list[dict],
    *,
    intensity: str = "balanced",
    max_words_per_caption: int = 4,
    language: str = "en",
    vocab: str = "",
    context: str = "",
) -> str:
    """Build a beat-aware editorial highlight prompt for Ollama."""
    level = normalize_intensity(intensity)
    target_ratio, _, desc = INTENSITY_PROFILES[level]
    visible_count = sum(1 for w in words if w.get("hidden") is not True)
    target_n = max(1, round(visible_count * target_ratio))
    step = max(2, min(8, int(max_words_per_caption or 4)))

    # Group words into visual caption-sized beats so the LLM sees phrasing rhythm
    beat_lines: list[str] = []
    for b_start in range(0, len(words), step):
        seg = words[b_start : b_start + step]
        parts = []
        for offset, w in enumerate(seg):
            if w.get("hidden") is True:
                continue
            tok = str(w.get("word", w.get("text", ""))).strip()
            if tok:
                parts.append(f"[{b_start + offset}] {tok}")
        if parts:
            beat_lines.append("  ".join(parts))

    lines = [
        "You are a senior short-form video editor (Reels / Shorts / TikTok) selecting which caption words to EMPHASIZE visually.",
        "",
        f"INTENSITY: {level.upper()} — pick roughly {target_n} words total ({desc}).",
        "",
        "PRIORITIZE highlighting:",
        "- Numbers, amounts, statistics, timeframes ($700,000, 300, 100%, 24 hours, today)",
        "- Important proper nouns, organizations, cities, and brand names (Jamia Masjid, Chicago, Ramadan, Sadaqah)",
        "- Emotional hooks, contrast words, urgency words, and call-to-action verbs (urgent, crisis, donate, share, free, never, broken, save)",
        "",
        "STRICT RULES:",
        '1. Return ONLY a JSON object: {"highlights": [{"i": <word_index>, "score": <1|2|3>}]}',
        "   - score 3 = must-highlight (hook, number, brand/place, CTA)",
        "   - score 2 = strong emphasis word",
        "   - score 1 = optional secondary accent",
        "2. NEVER highlight filler, articles, pronouns, or glue words (the, a, an, in, of, to, and, is, it, we, you, that).",
        "3. Highlight at most 1-2 words per caption line (or one short 2-word proper noun like Jamia Masjid). Never highlight an entire line.",
        "4. Return ONLY indices that appear in brackets [i] below.",
        "",
        f"Language: {language or 'en'}",
    ]
    if vocab:
        lines += ["", "Key brand/proper-noun terms (great candidates when relevant):", vocab]
    if context:
        lines += ["", "Video context:", context[:500]]
    lines += ["", "CAPTION LINES:", "\n".join(beat_lines), "", "JSON response:"]
    return "\n".join(lines)


def parse_highlights(raw: str, word_count: int) -> list[dict[str, int]]:
    """Parse structured highlight picks from model output."""
    if not raw:
        return []
    text = str(raw).strip()
    data: Any = None

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and isinstance(parsed.get("highlights"), list):
            data = parsed["highlights"]
        elif isinstance(parsed, list):
            data = parsed
    except Exception:
        data = None

    if data is None:
        obj_m = re.search(r"\{[\s\S]*\}", text)
        if obj_m:
            try:
                parsed = json.loads(obj_m.group(0))
                if isinstance(parsed, dict) and isinstance(parsed.get("highlights"), list):
                    data = parsed["highlights"]
            except Exception:
                data = None
    if data is None:
        arr_m = re.search(r"\[[\s\S]*\]", text)
        if arr_m:
            try:
                parsed = json.loads(arr_m.group(0))
                if isinstance(parsed, list):
                    data = parsed
            except Exception:
                data = None

    # 3. Salvage complete {"i": N, "score": S} objects if num_predict truncated the tail
    if data is None:
        salvaged = []
        for m in re.finditer(r'\{\s*"i"\s*:\s*(\d+)\s*,\s*"score"\s*:\s*(\d+)\s*\}', text):
            salvaged.append({"i": int(m.group(1)), "score": int(m.group(2))})
        if not salvaged:
            for m in re.finditer(r'\{\s*"score"\s*:\s*(\d+)\s*,\s*"i"\s*:\s*(\d+)\s*\}', text):
                salvaged.append({"i": int(m.group(2)), "score": int(m.group(1))})
        if salvaged:
            data = salvaged

    if not isinstance(data, list):
        return []

    best_by_idx: dict[int, int] = {}
    for item in data:
        if isinstance(item, int):
            idx, score = item, 2
        elif isinstance(item, dict):
            try:
                idx = int(item.get("i"))
            except (TypeError, ValueError):
                continue
            try:
                score = int(item.get("score", 2))
            except (TypeError, ValueError):
                score = 2
        else:
            continue
        if idx < 0 or idx >= word_count:
            continue
        score = max(1, min(3, score))
        if idx not in best_by_idx or score > best_by_idx[idx]:
            best_by_idx[idx] = score

    return [{"i": idx, "score": sc} for idx, sc in best_by_idx.items()]


def filter_and_apply_highlights(
    words: list[dict],
    picks: list[dict[str, int]],
    *,
    intensity: str = "balanced",
    mode: str = "replace",
    vocab: str = "",
) -> dict[str, Any]:
    """Filter LLM highlight suggestions with stop-word, consecutive-run, and density guardrails."""
    level = normalize_intensity(intensity)
    _, cap_ratio, _ = INTENSITY_PROFILES[level]
    out = [dict(w) for w in (words or [])]
    n = len(out)
    if not n:
        return {"words": [], "indices": [], "highlighted_count": 0, "total_words": 0, "filtered_out": 0}

    known_vocab = vocab_set(vocab)
    visible_indices = [i for i, w in enumerate(out) if w.get("hidden") is not True]
    max_picks = max(1, int(math.ceil(len(visible_indices) * cap_ratio)))

    # 1. Remove stop words, hidden words, and tiny punctuation-only tokens
    valid_candidates: list[dict[str, int]] = []
    filtered_out = 0
    for item in picks:
        idx = item["i"]
        if idx < 0 or idx >= n:
            filtered_out += 1
            continue
        w = out[idx]
        if w.get("hidden") is True:
            filtered_out += 1
            continue
        raw_text = str(w.get("word", w.get("text", ""))).strip()
        _, core, _ = _split_punct(raw_text)
        low = core.lower()
        if not low:
            filtered_out += 1
            continue
        is_vocab_word = (core in known_vocab or low in known_vocab)
        if not is_vocab_word and low in STOP_WORDS:
            filtered_out += 1
            continue
        if not is_vocab_word and len(low) <= 1 and not low.isdigit():
            filtered_out += 1
            continue
        # Slight boost for numeric/currency tokens and vocab words
        eff_score = int(item.get("score", 2))
        if any(ch.isdigit() for ch in core) or is_vocab_word:
            eff_score = min(4, eff_score + 1)
        valid_candidates.append({"i": idx, "score": eff_score})

    # 2. Sort by score desc, then earlier index first, enforce density cap & max 3 consecutive words
    valid_candidates.sort(key=lambda x: (-x["score"], x["i"]))
    chosen: set[int] = set()

    def _consecutive_run_len(test_idx: int) -> int:
        run = 1
        left = test_idx - 1
        while left in chosen:
            run += 1
            left -= 1
        right = test_idx + 1
        while right in chosen:
            run += 1
            right += 1
        return run

    for cand in valid_candidates:
        if len(chosen) >= max_picks:
            filtered_out += 1
            continue
        if _consecutive_run_len(cand["i"]) > 3:
            filtered_out += 1
            continue
        chosen.add(cand["i"])

    # 3. Apply emphasis flags cleanly
    replace_mode = str(mode or "replace").strip().lower() != "merge"
    for i, w in enumerate(out):
        if i in chosen:
            w["emphasis"] = True
        elif replace_mode:
            w.pop("emphasis", None)
            w.pop("pill", None)

    final_indices = sorted(i for i, w in enumerate(out) if w.get("emphasis"))
    return {
        "words": out,
        "indices": final_indices,
        "added_indices": sorted(chosen),
        "highlighted_count": len(final_indices),
        "total_words": n,
        "filtered_out": filtered_out,
    }
