"""AI proofreading & glossary correction pass over a Whisper transcript.

Fixes:
  1. Proper-noun & sentence-start capitalization (`chicago` -> `Chicago`,
     `jamia masjid` -> `Jamia Masjid`, `i` -> `I`)
  2. Punctuation restoration (periods `.`, commas `,`, question marks `?`,
     exclamation marks `!`, apostrophes `dont` -> `don't`)
  3. Speech-recognition mishearings guided by context & custom brand glossary

STRICT TIMESTAMP INVARIANT:
  Word count and word indices never change — every correction is a 1:1 indexed
  replacement, so every word's `start`/`end` timestamp survives untouched.
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

# Ollama native JSON Schema for constrained structured output.
CORRECTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "corrections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "i": {"type": "integer"},
                    "to": {"type": "string"},
                },
                "required": ["i", "to"],
            },
        }
    },
    "required": ["corrections"],
}

_LEAD_PUNCT_RE = re.compile(r"""^([(\[{"'“‘«‹¡¿]+)""")
_TRAIL_PUNCT_RE = re.compile(r"""([.,!?;:…،؛؟۔।॥)\]}"'”’»›—–-]+)$""")


def _split_punct(token: str) -> tuple[str, str, str]:
    """Split a word token into ``(leading_punct, core, trailing_punct)``."""
    s = str(token or "")
    lead_m = _LEAD_PUNCT_RE.match(s)
    lead = lead_m.group(1) if lead_m else ""
    rest = s[len(lead):]
    trail_m = _TRAIL_PUNCT_RE.search(rest)
    trail = trail_m.group(1) if trail_m else ""
    core = rest[: len(rest) - len(trail)] if trail else rest
    return lead, core, trail


def _bare_norm(token: str) -> str:
    """Lowercase alphanumeric core ignoring apostrophes (for case/punct equivalence)."""
    _, core, _ = _split_punct(token)
    return re.sub(r"['’`]", "", core).lower()


def parse_glossary_entries(vocab: str) -> tuple[list[list[str]], dict[str, str]]:
    """Parse user glossary text into multi-word phrases and explicit ``wrong => right`` rules.

    Supports comma, semicolon, or newline separated entries, e.g.::
        Jamia Masjid, Chicago, Skokie, Rahima Aziz, Al Minhal, jamya => Jamia
    """
    phrases: list[list[str]] = []
    explicit_map: dict[str, str] = {}
    if not vocab:
        return phrases, explicit_map

    raw_items = re.split(r"[,،;\r\n]+", str(vocab))
    for item in raw_items:
        entry = item.strip()
        if not entry:
            continue
        if "=>" in entry or "->" in entry:
            sep = "=>" if "=>" in entry else "->"
            lhs, rhs = entry.split(sep, 1)
            lhs_t = lhs.strip().lower()
            rhs_t = rhs.strip()
            if lhs_t and rhs_t and not re.search(r"\s", lhs_t) and not re.search(r"\s", rhs_t):
                explicit_map[lhs_t] = rhs_t
            continue
        tokens = [t for t in entry.split() if t]
        if tokens:
            phrases.append(tokens)

    # Longest phrases first so "Jamia Masjid" matches before "Masjid"
    phrases.sort(key=lambda toks: (-len(toks), -sum(len(t) for t in toks)))
    return phrases, explicit_map


def apply_glossary_phrases(words: list[dict], vocab: str) -> dict[str, Any]:
    """Deterministic multi-word proper-noun & spelling pass (preserves punctuation & timestamps).

    Matches user vocabulary phrases case-insensitively across consecutive words, e.g.
    ``["jamia", "masjid,"]`` -> ``["Jamia", "Masjid,"]``. Works offline with zero LLM latency.
    """
    out = [dict(w) for w in (words or [])]
    phrases, explicit_map = parse_glossary_entries(vocab)
    if not out or (not phrases and not explicit_map):
        return {"words": out, "applied": 0, "changes": []}

    changes: list[dict[str, Any]] = []
    n = len(out)

    def _get_word(idx: int) -> str:
        return str(out[idx].get("word", out[idx].get("text", "")))

    def _set_word(idx: int, new_val: str) -> None:
        old_val = _get_word(idx)
        if old_val == new_val:
            return
        if "word" in out[idx]:
            out[idx]["word"] = new_val
        if "text" in out[idx]:
            out[idx]["text"] = new_val
        if "word" not in out[idx] and "text" not in out[idx]:
            out[idx]["word"] = new_val
        changes.append({
            "i": idx,
            "from": old_val,
            "to": new_val,
            "start": out[idx].get("start"),
            "source": "glossary",
        })

    # 1. Explicit single-word substitution rules (e.g. jamya => Jamia)
    if explicit_map:
        for i in range(n):
            lead, core, trail = _split_punct(_get_word(i))
            if not core:
                continue
            target = explicit_map.get(core.lower())
            if target and core != target:
                _set_word(i, f"{lead}{target}{trail}")

    # 2. Multi-word and single-word proper-noun casing phrases
    for phrase in phrases:
        plen = len(phrase)
        if plen > n:
            continue
        p_norms = [_bare_norm(tok) for tok in phrase]
        if any(not pn for pn in p_norms):
            continue
        for i in range(0, n - plen + 1):
            matched = True
            for k in range(plen):
                if _bare_norm(_get_word(i + k)) != p_norms[k]:
                    matched = False
                    break
            if not matched:
                continue
            for k in range(plen):
                lead, core, trail = _split_punct(_get_word(i + k))
                _, target_core, target_trail = _split_punct(phrase[k])
                # Keep the transcript's own punctuation; only adopt glossary punctuation
                # if the glossary token itself carries an internal period like "Dr." or "St."
                final_trail = trail or target_trail
                new_val = f"{lead}{target_core}{final_trail}"
                _set_word(i + k, new_val)

    return {"words": out, "applied": len(changes), "changes": changes}


def build_prompt(
    words: list[dict],
    language: str = "en",
    vocab: str = "",
    context: str = "",
    *,
    fix_capitalization: bool = True,
    fix_punctuation: bool = True,
    fix_spelling: bool = True,
    active_start: int = 0,
    active_end: Optional[int] = None,
) -> str:
    """Build a strict 1:1 indexed proofreading prompt for Ollama / LLM chat."""
    if active_end is None:
        active_end = len(words)

    numbered = "\n".join(
        f"{i}\t{w.get('word', w.get('text', ''))}"
        for i, w in enumerate(words)
    )

    tasks: list[str] = []
    if fix_capitalization:
        tasks.append(
            "- Fix capitalization: capitalize proper nouns (cities, places, people, mosques, "
            "organizations, months, Islamic terms like Jamia Masjid, Chicago, Allah, Ramadan, Quran), "
            "the pronoun 'I', and the first word of every sentence."
        )
    if fix_punctuation:
        tasks.append(
            "- Restore accurate punctuation attached directly to words: periods (.) at sentence ends, "
            "commas (,) at natural clause pauses, question marks (?) on questions, exclamation marks (!) "
            "where emphatic, and apostrophes (dont -> don't, thats -> that's, were -> we're)."
        )
    if fix_spelling:
        tasks.append(
            "- Fix clear speech-to-text mishearings using surrounding sentence context and the glossary."
        )
    if not tasks:
        tasks.append("- Fix clear speech-to-text mishearings only.")

    lines = [
        "You are an expert video caption proofreader correcting a speech-to-text transcript.",
        "",
        "WHAT TO FIX:",
        *tasks,
        "",
        "STRICT RULES (NEVER VIOLATE):",
        '1. Return ONLY a JSON object: {"corrections": [{"i": <index>, "to": "<corrected_word>"}]}',
        "2. ONE word in, ONE word out. NEVER put spaces inside \"to\". NEVER split one word into two, "
        "never merge two words into one, never add or delete words.",
        "3. Do NOT fix grammar, rewrite phrasing, remove repetitions, or tidy up false starts/stutters. "
        "Only fix casing, punctuation, apostrophes, and clear STT mishearings.",
        "4. Only include indices that ACTUALLY CHANGE. Omit words that are already correct.",
        "5. Keep the same script/alphabet each word uses (English stays Latin, Urdu/Arabic stays Arabic script).",
    ]
    if active_start > 0 or active_end < len(words):
        lines.append(
            f"6. Only return corrections for indices {active_start} through {active_end - 1} "
            "(earlier/later lines are read-only context)."
        )

    lines += [
        "",
        "EXAMPLE:",
        "Input:",
        "0\twe",
        "1\tvisited",
        "2\tjamia",
        "3\tmasjid",
        "4\tin",
        "5\tchicago",
        "6\tand",
        "7\ti",
        "8\tdont",
        "9\tforget",
        "Output:",
        '{"corrections": [{"i": 0, "to": "We"}, {"i": 2, "to": "Jamia"}, {"i": 3, "to": "Masjid"}, '
        '{"i": 5, "to": "Chicago,"}, {"i": 7, "to": "I"}, {"i": 8, "to": "don\'t"}, {"i": 9, "to": "forget."}]}',
        "",
        f"Language: {language or 'en'}",
    ]
    if vocab:
        lines += ["", "Known proper nouns & correct spellings (ALWAYS prefer these exact spellings):", vocab]
    if context:
        lines += ["", "Video topic / context:", context[:600]]
    lines += ["", "TRANSCRIPT:", numbered, "", "JSON response:"]
    return "\n".join(lines)


def _edit_distance(a: str, b: str) -> int:
    """Levenshtein distance. Small enough to inline; no dependency needed."""
    if a == b:
        return 0
    if not a or not b:
        return max(len(a), len(b))
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def vocab_set(vocab: str) -> set[str]:
    """All vocabulary tokens (both exact and lowercase bare cores)."""
    out: set[str] = set()
    for t in re.split(r"[,،;\s=>\->]+", vocab or ""):
        cleaned = t.strip()
        if not cleaned:
            continue
        out.add(cleaned)
        _, core, _ = _split_punct(cleaned)
        if core:
            out.add(core)
            out.add(core.lower())
    return out


def is_plausible_correction(
    before: str,
    after: str,
    vocab: set[str] | None = None,
    *,
    allow_case_and_punct: bool = True,
) -> bool:
    """Validate that a suggested 1:1 replacement is a genuine proofreading fix, not a hallucination.

    - Pure capitalization, punctuation, and apostrophe fixes (`i` -> `I,`,
      `chicago` -> `Chicago.`, `dr` -> `Dr.`, `dont` -> `don't`) are ALWAYS
      accepted when `allow_case_and_punct=True`.
    - Spelling / mishearing replacements compare lowercase bare cores with a
      bounded Levenshtein budget (wider for words present in the user's glossary).
    """
    if not before or not after:
        return False
    if before == after:
        return False
    if re.search(r"\s", after):
        return False

    lead_a, core_a, trail_a = _split_punct(after)
    _, core_b, _ = _split_punct(before)

    # Reject runaway punctuation hallucinations (e.g. "word....!!!!")
    if len(lead_a) > 3 or len(trail_a) > 4:
        return False

    # Pure capitalization / punctuation / apostrophe restoration — always safe!
    if allow_case_and_punct and core_b and core_a:
        if _bare_norm(before) == _bare_norm(after):
            return True

    # Compare lowercase bare word cores so casing + punctuation never eat the edit budget
    cb = (core_b or before).lower()
    ca = (core_a or after).lower()
    if cb == ca:
        return True

    dist = _edit_distance(cb, ca)
    if vocab and (after in vocab or core_a in vocab or ca in vocab):
        return dist <= max(3, len(ca) // 2)

    budget = max(2, (max(len(cb), len(ca)) + 2) // 3)
    if dist > budget:
        return False
    if cb[0] == ca[0] or cb[-1] == ca[-1]:
        return True
    return dist <= 1


def parse_corrections(raw: str, word_count: int) -> list[dict]:
    """Pull indexed corrections out of a model reply (`{"corrections": [...]}` or `[...]`).

    Anything malformed, out of range, or containing whitespace is dropped cleanly.
    """
    if not raw:
        return []
    text = str(raw).strip()
    data: Any = None

    # 1. Try direct JSON parse first (structured output path)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and isinstance(parsed.get("corrections"), list):
            data = parsed["corrections"]
        elif isinstance(parsed, list):
            data = parsed
    except Exception:
        data = None

    # 2. Fallback: extract first JSON object or array from prose/fenced markdown
    if data is None:
        obj_m = re.search(r"\{[\s\S]*\}", text)
        if obj_m:
            try:
                parsed = json.loads(obj_m.group(0))
                if isinstance(parsed, dict) and isinstance(parsed.get("corrections"), list):
                    data = parsed["corrections"]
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

    # 3. Salvage complete {"i": N, "to": "..."} objects if num_predict truncated the tail
    if data is None:
        salvaged = []
        for m in re.finditer(r'\{\s*"i"\s*:\s*(\d+)\s*,\s*"to"\s*:\s*"((?:[^"\\]|\\.)*)"\s*\}', text):
            try:
                to_val = json.loads(f'"{m.group(2)}"')
            except Exception:
                to_val = m.group(2)
            salvaged.append({"i": int(m.group(1)), "to": to_val})
        if salvaged:
            data = salvaged

    if not isinstance(data, list):
        return []

    out: list[dict] = []
    seen: set[int] = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("i"))
        except (TypeError, ValueError):
            continue
        to = item.get("to")
        if not isinstance(to, str):
            continue
        to = to.strip()
        if not to or idx < 0 or idx >= word_count or idx in seen:
            continue
        if re.search(r"\s", to):
            continue
        seen.add(idx)
        out.append({"i": idx, "to": to})
    return out


def apply_corrections(
    words: list[dict],
    corrections: list[dict],
    vocab: str = "",
    *,
    fix_capitalization: bool = True,
    fix_punctuation: bool = True,
    fix_spelling: bool = True,
) -> dict[str, Any]:
    """Apply validated 1:1 indexed replacements. Timestamps are NEVER modified."""
    out = [dict(w) for w in words]
    known = vocab_set(vocab)
    changes = []
    rejected = []

    for c in corrections:
        i = c["i"]
        if i < 0 or i >= len(out):
            continue
        before = str(out[i].get("word", out[i].get("text", "")))
        after = str(c["to"])
        if before == after:
            continue

        # Respect user's granular toggles if some categories are disabled
        lead_b, core_b, trail_b = _split_punct(before)
        lead_a, core_a, trail_a = _split_punct(after)
        same_bare = _bare_norm(before) == _bare_norm(after)

        if not fix_spelling and not same_bare:
            rejected.append({"i": i, "from": before, "to": after})
            continue
        if not fix_punctuation and (lead_a != lead_b or trail_a != trail_b):
            after = f"{lead_b}{core_a}{trail_b}"
            if after == before:
                continue
        if not fix_capitalization and same_bare and core_a.lower() == core_b.lower() and core_a != core_b:
            after = f"{lead_a}{core_b}{trail_a}"
            if after == before:
                continue

        if not is_plausible_correction(before, after, known, allow_case_and_punct=True):
            rejected.append({"i": i, "from": before, "to": after})
            continue

        if "word" in out[i]:
            out[i]["word"] = after
        if "text" in out[i]:
            out[i]["text"] = after
        if "word" not in out[i] and "text" not in out[i]:
            out[i]["word"] = after
        changes.append({
            "i": i,
            "from": before,
            "to": after,
            "start": out[i].get("start"),
        })

    return {
        "words": out,
        "applied": len(changes),
        "changes": changes,
        "rejected": rejected,
    }


def chunk_words(words: list[dict], size: int = 120) -> list[tuple[int, list[dict]]]:
    """Split words into compact chunks with absolute start offsets."""
    if size <= 0:
        size = 120
    return [(i, words[i:i + size]) for i in range(0, len(words), size)]


def chunk_words_with_context(
    words: list[dict],
    size: int = 120,
    overlap: int = 8,
) -> list[tuple[int, int, int, list[dict]]]:
    """Split words into chunks with read-only context overlap on both sides.

    Returns ``[(window_start, active_rel_start, active_rel_end, window_words)]``.
    """
    n = len(words)
    if size <= 0:
        size = 120
    overlap = max(0, min(overlap, size // 3))
    out: list[tuple[int, int, int, list[dict]]] = []
    for pos in range(0, n, size):
        end = min(n, pos + size)
        w_start = max(0, pos - overlap)
        w_end = min(n, end + overlap)
        out.append((w_start, pos - w_start, end - w_start, words[w_start:w_end]))
    return out
