"""Save a reviewable, immutable production plan without calling Premiere or ASR.

Evidence is deliberately explicit. Segment timestamps, similar filenames and an
editor's selected range do not establish word timing or final audible quality.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import time
from typing import Any

from .agent_script_package import load_package, markdown_revision, read_json_file, write_script_package
from .brand_context import project_context
from .media_fingerprint import compute_file_fingerprint
from .media_framing import framing_for_file, source_facts
from .media_resolver import media_resolver
from .script_assembly_service import script_assembly_service

MAX_PROBLEMS = 20


def _canonical(value: str | Path) -> str:
    return os.path.normcase(str(Path(value).expanduser().resolve()))


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _revision(path: str | Path) -> str:
    stat = Path(path).stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def _file_guard(path: str | Path, media: bool = False) -> dict:
    path = Path(path).resolve()
    before = _revision(path)
    fingerprint = compute_file_fingerprint(path) if media else hashlib.sha256(path.read_bytes()).hexdigest()
    if _revision(path) != before:
        raise ValueError(f"File changed while preparing: {path}")
    return {"path": str(path), "revision": before, "fingerprint": fingerprint,
            "fingerprint_type": "media_content" if media else "sha256"}


def _immutable(path: Path, value: Any) -> None:
    """Content-named files are never silently replaced, even after manual edits."""
    encoded = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(encoded)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != encoded:
            raise ValueError(f"Prepared artifact already exists with different content: {path}")


def _tokens(text: str) -> list[str]:
    # Treat punctuation/typographic join dashes as editorial boundaries. Preserve
    # apostrophes consistently in contractions (don't, you're).
    text = str(text).casefold().replace("’", "'")
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", text, flags=re.UNICODE)


def _number(value: Any, label: str, minimum: float = 0) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a finite number.")
    number = float(value)
    if not math.isfinite(number) or number < minimum:
        raise ValueError(f"{label} must be a finite number at or after {minimum}.")
    return number


def _problem(code: str, message: str, cut_index: int | None = None) -> dict:
    return {"code": code, "message": message, **({"cut_index": cut_index} if cut_index else {})}


def _raw_words(data: dict) -> list[dict]:
    return data.get("words") or [word for segment in data.get("segments", []) for word in segment.get("words", [])]


def _source_matches(data: dict, facts: dict) -> bool:
    """Only exact source paths plus a revision or a content fingerprint qualify."""
    source = data.get("source_file", "")
    if not source or not Path(source).is_absolute() or _canonical(source) != _canonical(facts["path"]):
        return False
    revision = data.get("source_revision")
    fingerprint = data.get("source_fingerprint") or data.get("content_hash")
    return bool((revision == facts["revision"] or fingerprint == facts["fingerprint"])
                and (not revision or revision == facts["revision"])
                and (not fingerprint or fingerprint == facts["fingerprint"]))


def _cached_evidence(facts: dict, folder: Path, quote: str = "") -> tuple[dict | None, str]:
    key = _digest([_canonical(facts["path"]), facts["fingerprint"], facts["revision"]])
    quote_key = _digest([key, _tokens(quote)])
    explicit_matches = []
    for candidate in (folder / "evidence-cache").glob(f"{quote_key}-*.json"):
        data = read_json_file(candidate)
        if not candidate.stem.endswith("-" + _digest(data)[:20]):
            continue
        reference = data.get("evidence_guard")
        if (_source_matches(data, facts) and reference and Path(reference["path"]).is_file()
                and _file_guard(reference["path"]) == reference):
            explicit_matches.append(data)
    if len(explicit_matches) == 1:
        return explicit_matches[0], "preparation_cache"
    transcript_matches = []
    for cache in (folder / "evidence-cache").glob(f"{key}-*.json"):
        data = read_json_file(cache)
        if not cache.stem.endswith("-" + _digest(data)[:20]):
            continue
        if _source_matches(data, facts):
            reference = data.get("transcript_guard")
            if reference and (not Path(reference["path"]).is_file() or _file_guard(reference["path"]) != reference):
                continue
            transcript_matches.append(data)
    if len(transcript_matches) == 1:
        return transcript_matches[0], "preparation_cache"
    # Known exact locations/index entries only: never crawl every transcript or
    # load a transcription model just to prepare an edit.
    source = Path(facts["path"])
    from ..config import get_settings
    candidates = [source.with_suffix(".transcript.json"), source.with_suffix(".json"),
                  Path(get_settings().MEDIA_CACHE_DIR) / "transcripts" / f"{facts['fingerprint']}.json"]
    candidates.extend(Path(item.path) for item in media_resolver._media_by_path.values()
                      if item.file_type == "transcript" and item.ext.lower() == ".json"
                      and (item.stem.casefold() == source.stem.casefold()))
    for candidate in dict.fromkeys(candidates):
        if not candidate.is_file():
            continue
        data = read_json_file(candidate)
        if not isinstance(data, dict) or not _source_matches(data, facts):
            continue
        data = {**data, "source_file": facts["path"], "source_revision": facts["revision"],
                "source_fingerprint": facts["fingerprint"], "transcript_path": str(candidate.resolve()),
                "transcript_guard": _file_guard(candidate)}
        # WhisperResult words are already absolute after audio_offset is applied.
        # Explicit excerpt_relative evidence must declare its offset separately.
        data.setdefault("timing_basis", "absolute")
        data.setdefault("excerpt_offset", data.get("audio_offset", 0))
        _immutable(folder / "evidence-cache" / f"{key}-{_digest(data)[:20]}.json", data)
        return data, "exact_source_transcript"
    return None, ""


def _verify_cut(cut, data: dict | None, facts: dict, provenance: str, fps: float) -> tuple[dict, list[dict]]:
    result = {"cut_index": cut.cut_index, "source_file": facts["path"],
              "source_revision": facts["revision"], "source_fingerprint": facts["fingerprint"],
              "quote": cut.quote, "selected_range": {"start": cut.source_in, "end": cut.source_out},
              "status": "unverified", "word_timing": "unknown", "speech_listening": "unknown",
              "provenance": provenance or "none", "transcript_path": None,
              "verified_word_range": None, "excerpt_offset": None}
    errors = []
    if not data:
        result["reason"] = "No word evidence tied to this exact source revision."
        return result, errors
    if not _source_matches(data, facts):
        errors.append(_problem("evidence_source_mismatch", "Evidence needs the exact absolute source path and current revision/fingerprint.", cut.cut_index))
        return result, errors
    quote = data.get("intended_quote", cut.quote)
    if _tokens(quote) != _tokens(cut.quote):
        errors.append(_problem("evidence_quote_mismatch", "Evidence intended_quote differs from the current script cut.", cut.cut_index))
        return result, errors
    result["transcript_path"] = data.get("transcript_path")
    offset = _number(data.get("excerpt_offset", 0), "excerpt_offset")
    basis = data.get("timing_basis", "absolute")
    if basis not in ("absolute", "excerpt_relative"):
        raise ValueError("timing_basis must be absolute or excerpt_relative.")
    result.update(excerpt_offset=offset, timing_basis=basis,
                  alignment_provenance=data.get("verification_provenance", data.get("engine", "explicit_word_evidence")))
    words = []
    for word in _raw_words(data):
        if "start" not in word or "end" not in word:
            result["reason"] = "Word timestamps are missing; segment timing cannot establish them."
            return result, errors
        shift = offset if basis == "excerpt_relative" else 0
        start, end = _number(word["start"], "word.start") + shift, _number(word["end"], "word.end") + shift
        if end <= start or (words and start < words[-1]["start"]):
            raise ValueError("Evidence words must be chronological, with end after start.")
        words.append({"word": str(word.get("word", word.get("text", ""))), "start": start, "end": end})
    wanted = _tokens(quote)
    if not words or not wanted:
        result["reason"] = "No exact word timestamps; segment-only evidence remains unverified."
        return result, errors
    flattened = [(token, index) for index, word in enumerate(words) for token in _tokens(word["word"])]
    tokens = [token for token, _ in flattened]
    matches = [i for i in range(len(tokens) - len(wanted) + 1) if tokens[i:i + len(wanted)] == wanted]
    if not matches:
        errors.append(_problem("quote_not_in_word_evidence", "The intended quote is absent from the supplied word list.", cut.cut_index))
        return result, errors
    # Prefer a phrase overlapping this selected range; refuse equally plausible
    # retakes rather than silently choosing the first occurrence.
    score = lambda i: abs(words[flattened[i][1]]["start"] - cut.source_in) + abs(words[flattened[i + len(wanted) - 1][1]]["end"] - cut.source_out)
    matches.sort(key=score)
    if len(matches) > 1 and abs(score(matches[0]) - score(matches[1])) < 1 / fps:
        errors.append(_problem("ambiguous_quote_evidence", "Several word ranges match this quote; provide cut-specific evidence.", cut.cut_index))
        return result, errors
    first = flattened[matches[0]][1]
    last = flattened[matches[0] + len(wanted) - 1][1]
    selected = words[first:last + 1]
    start, end = selected[0]["start"], selected[-1]["end"]
    tolerance = 1 / fps + 0.005
    # An explicit start/end describes the intended *word* range, not permission to
    # replace word boundaries with segment or editor-selected timestamps.
    if "start" in data or "end" in data:
        if "start" not in data or "end" not in data:
            raise ValueError("Evidence needs both start and end when either is supplied.")
        declared_start = _number(data["start"], "evidence.start") + (offset if basis == "excerpt_relative" else 0)
        declared_end = _number(data["end"], "evidence.end") + (offset if basis == "excerpt_relative" else 0)
        if abs(declared_start - start) > tolerance or abs(declared_end - end) > tolerance:
            errors.append(_problem("evidence_range_inconsistent", "Evidence start/end disagrees with the matched word boundaries.", cut.cut_index))
    omitted_first = [w for w in selected if w["start"] < cut.source_in - tolerance]
    omitted_last = [w for w in selected if w["end"] > cut.source_out + tolerance]
    leading = [w for w in words[:first] if w["end"] > cut.source_in + tolerance and w["start"] < start]
    trailing = [w for w in words[last + 1:] if w["start"] < cut.source_out - tolerance and w["end"] > end]
    result.update(verified_word_range={"start": start, "end": end}, words=selected,
                  omitted_first_words=omitted_first, omitted_last_words=omitted_last,
                  leading_other_words=leading, trailing_next_words=trailing)
    if cut.source_in > start + tolerance or cut.source_out < end - tolerance:
        errors.append(_problem("selected_range_omits_quote", f"Selected {cut.source_in:.3f}–{cut.source_out:.3f}s omits intended words at {start:.3f}–{end:.3f}s.", cut.cut_index))
    if leading or trailing:
        errors.append(_problem("selected_range_includes_other_speech", "Selected range includes words outside the intended quote; review the adjacent sentence.", cut.cut_index))
    # Long handles without surrounding words cannot prove the extra audio is
    # silent. Keep that uncertainty explicit rather than approve incidental speech.
    if not leading and cut.source_in < start - 0.25:
        errors.append(_problem("unverified_leading_handle", "Selected range starts over 250ms before the verified quote; supply surrounding word evidence or trim it.", cut.cut_index))
    if not trailing and cut.source_out > end + 0.25:
        errors.append(_problem("unverified_trailing_handle", "Selected range ends over 250ms after the verified quote; supply surrounding word evidence or trim it.", cut.cut_index))
    if not errors:
        result.update(status="verified", word_timing="verified")
    return result, errors


def _reviewed_placements(path: str | None, plan, source_guards: dict, errors: list, warnings: list) -> list[dict]:
    if not path:
        return []
    data = read_json_file(path)
    placements = data.get("placements", [])
    speech_end = max((c.timeline_end for c in plan.cuts if c.kind in ("recorded_dialogue", "generated_narration")), default=0)
    prepared = []
    for index, row in enumerate(placements, 1):
        kind = row.get("kind")
        if kind not in ("visual", "graphic", "music"):
            raise ValueError("Reviewed placements must be visual, graphic, or music.")
        source = Path(row.get("source_file", ""))
        if not source.is_absolute() or not source.is_file():
            errors.append(_problem("reviewed_source_unresolved", f"Placement {index} needs an exact existing absolute source file."))
            continue
        item, resolution_error = script_assembly_service._resolve_script_source(str(source), plan.project_folder, plan.script_path)
        if resolution_error or not item:
            errors.append(_problem("reviewed_source_unresolved", f"Placement {index}: {resolution_error}"))
            continue
        if kind == "music" and item.file_type != "audio":
            errors.append(_problem("reviewed_source_type", f"Placement {index}: music needs an audio file."))
            continue
        if kind != "music" and item.file_type not in ("video", "image"):
            errors.append(_problem("reviewed_source_type", f"Placement {index}: a visual needs an image or video file."))
            continue
        facts = source_guards.get(_canonical(source))
        if facts is None:
            facts = _file_guard(source, media=True)
            source_guards[_canonical(source)] = facts
        if row.get("source_revision") and row["source_revision"] != facts["revision"]:
            errors.append(_problem("reviewed_source_changed", f"Placement {index} was reviewed against an older source revision."))
        start = round(_number(row.get("timeline_start", 0), "timeline_start") * plan.fps) / plan.fps
        source_in = round(_number(row.get("source_in", 0), "source_in") * plan.fps) / plan.fps
        source_out = round(_number(row["source_out"], "source_out") * plan.fps) / plan.fps
        if source_out <= source_in:
            raise ValueError("Reviewed placement OUT must follow IN by at least one frame.")
        duration = source_out - source_in
        media_duration = source_facts(str(source)).get("duration", 0) if item.file_type != "image" else 0
        if media_duration and source_out > media_duration + 1 / plan.fps:
            errors.append(_problem("reviewed_range_exceeds_source", f"Placement {index} exceeds its source duration."))
        if row.get("ending") and start < speech_end - 1 / plan.fps:
            errors.append(_problem("ending_overlaps_speech", f"Placement {index} is marked ending but starts before speech ends."))
        review = row.get("review", {})
        inspected = review.get("inspected_range", {})
        samples = review.get("sample_paths", {})
        if kind == "music":
            review_verified = (row.get("reviewed") is True and bool(review.get("listening_notes"))
                               and inspected.get("start", math.inf) <= source_in + 1 / plan.fps
                               and inspected.get("end", -1) >= source_out - 1 / plan.fps)
        else:
            review_verified = (row.get("reviewed") is True and bool(review.get("purpose"))
                               and inspected.get("start", math.inf) <= source_in + 1 / plan.fps
                               and inspected.get("end", -1) >= source_out - 1 / plan.fps
                               and all(samples.get(key) and Path(samples[key]).is_absolute() and Path(samples[key]).is_file() for key in ("start", "mid", "end")))
            if review_verified:
                for sample in (samples[key] for key in ("start", "mid", "end")):
                    source_guards.setdefault(_canonical(sample), _file_guard(sample))
        if not review_verified:
            errors.append(_problem("placement_review_unverified", f"Placement {index} lacks recorded inspection evidence for its selected range."))
        track = row.get("track", 2 if kind == "music" else 1)
        if isinstance(track, bool) or not isinstance(track, int) or track < (2 if kind == "music" else 1):
            raise ValueError("Music must use A3 or above; reviewed overlays must use V2 or above (zero-based indices).")
        mode = row.get("fit_mode", "contain" if kind == "graphic" else "fill")
        zoom = _number(row.get("zoom", 1), "zoom", minimum=1)
        if mode not in ("fill", "contain") or zoom > 3:
            raise ValueError("Reviewed visual framing needs fill/contain and zoom from 1 to 3.")
        prepared.append({"kind": kind, "source_file": str(source.resolve()), "source_revision": facts["revision"],
                         "source_fingerprint": facts["fingerprint"], "source_in": source_in, "source_out": source_out,
                         "timeline_start": start, "timeline_end": start + duration, "duration": duration,
                         "track": track, "ending": bool(row.get("ending")), "review_status": "verified" if review_verified else "unverified",
                         "review": review, "framing": {} if kind == "music" else framing_for_file(str(source), plan.width, plan.height, mode, zoom)})
    return prepared


def _coverage_errors(plan, duration: float) -> list[dict]:
    """Temporal placement coverage, which does not establish rendered opacity."""
    intervals = [(cut.timeline_start, cut.timeline_end) for cut in plan.cuts if cut.video_track >= 0]
    intervals.extend((row["timeline_start"], row["timeline_end"]) for row in plan.reviewed_media if row["kind"] != "music")
    cursor = 0.0
    gaps = []
    for start, end in sorted(intervals):
        if start > cursor + 1 / plan.fps + 1e-6:
            gaps.append((cursor, start))
        cursor = max(cursor, end)
    if duration > cursor + 1 / plan.fps + 1e-6:
        gaps.append((cursor, duration))
    return [_problem("visual_coverage_gap", f"No placed visual covers {start:.3f}–{end:.3f}s; provide a reviewed visual slot.")
            for start, end in gaps]


def prepare_edit(project_folder: str, script_path: str, evidence_path: str | None = None,
                 reviewed_media_path: str | None = None, output_dir: str | None = None) -> dict:
    """Compile the current script once and save evidence, guards and one batch.

    The returned object is bounded; full cuts/word evidence/operations live in the
    saved files. No provider, transcription, bridge, import or timeline call occurs.
    """
    started = time.perf_counter()
    context = project_context(project_folder)
    project = Path(context["project_folder"]).resolve()
    script = Path(script_path).resolve()
    if not script.is_file() or script.suffix.lower() != ".md":
        raise ValueError("Preparation needs the current readable Markdown script.")
    owned = {Path(row["full_path"]).resolve() for row in context["scripts"]}
    if not script.is_relative_to(project) and script not in owned:
        raise ValueError("The script does not belong to the selected project.")
    folder = Path(output_dir).resolve() if output_dir else project / ".editflow" / "prepared"
    revision = markdown_revision(str(script))
    package_info = load_package(str(script))
    # Reuse current in-memory exact media index. A different brand's index must
    # never constrain direct full-path resolution in this preparation.
    media_root = str(Path(context.get("brand_root") or project).resolve())
    previous_root = media_resolver.root_dir
    media_resolver.root_dir = media_root
    try:
        plan = script_assembly_service.compile_script_to_plan(str(script), brand=context["brand"],
                    project_folder=str(project), auto_broll=False)
        errors = list(plan.validation["errors"])
        warnings = list(plan.validation["warnings"])
        if package_info and not package_info[2]:
            errors.append(_problem("stale_execution_package", "The execution sidecar does not match the current Markdown revision. Regenerate and review its links."))
        guards = {"markdown": {"path": str(script), "revision": revision}, "files": [], "inputs": []}
        if script.with_suffix(".editflow.json").is_file():
            guards["inputs"].append(_file_guard(script.with_suffix(".editflow.json")))
        for path in (evidence_path, reviewed_media_path):
            if path:
                guards["inputs"].append(_file_guard(path))
        evidence = read_json_file(evidence_path) if evidence_path else {}
        rows = evidence.get("cuts", [])
        by_index = {}
        for row in rows:
            index = row.get("cut_index")
            if isinstance(index, bool) or not isinstance(index, int) or index < 1 or index in by_index:
                raise ValueError("Evidence cut_index values must be unique positive integers.")
            by_index[index] = row
        if set(by_index) - {cut.cut_index for cut in plan.cuts}:
            errors.append(_problem("unknown_evidence_cut", "Evidence contains a cut_index absent from the current compiled script."))
        source_guards, cut_evidence = {}, []
        for cut in plan.cuts:
            if not cut.source_file:
                cut_evidence.append({"cut_index": cut.cut_index, "source_file": None, "status": "unverified",
                                     "word_timing": "unknown", "verified_word_range": None,
                                     "reason": "No exact source file is resolved for this cut."})
                continue
            key = _canonical(cut.source_file)
            if key not in source_guards:
                source_guards[key] = _file_guard(cut.source_file, media=True)
            facts = source_guards[key]
            # resolve_audio_pair uses stems for legacy authoring. Evidence cannot
            # inherit that unverified basename association.
            cut.transcript_file = None
            cut.enhanced_audio_file = None
            if cut.kind not in ("recorded_dialogue", "generated_narration"):
                cut_evidence.append({"cut_index": cut.cut_index, "status": "not_speech", "word_timing": "not_applicable"})
                continue
            data = by_index.get(cut.cut_index)
            provenance = "explicit_evidence" if data else ""
            if data is None:
                data, provenance = _cached_evidence(facts, folder, cut.quote)
            verified, failures = _verify_cut(cut, data, facts, provenance, plan.fps)
            cut_evidence.append(verified)
            errors.extend(failures)
            if verified["status"] == "verified" and provenance == "explicit_evidence":
                source_key = _digest([_canonical(facts["path"]), facts["fingerprint"], facts["revision"]])
                quote_key = _digest([source_key, _tokens(cut.quote)])
                cached = {**data, "source_fingerprint": facts["fingerprint"], "source_revision": facts["revision"],
                          "evidence_guard": _file_guard(evidence_path)}
                _immutable(folder / "evidence-cache" / f"{quote_key}-{_digest(cached)[:20]}.json", cached)
            if data and data.get("evidence_guard"):
                guards["inputs"].append(data["evidence_guard"])
            if data and data.get("transcript_path") and Path(data["transcript_path"]).is_file():
                guard = _file_guard(data["transcript_path"])
                source_guards.setdefault(_canonical(guard["path"]), guard)
                cut.transcript_file = guard["path"]
            if verified["status"] != "verified" and not failures:
                warnings.append(_problem("word_evidence_unverified", f"Cut {cut.cut_index}: {verified.get('reason', 'word evidence is unverified')}", cut.cut_index))
        plan.reviewed_media = _reviewed_placements(reviewed_media_path, plan, source_guards, errors, warnings)
    finally:
        media_resolver.root_dir = previous_root
    unverified = sum(row["status"] == "unverified" for row in cut_evidence)
    if not plan.cuts:
        errors.append(_problem("empty_compiled_plan", "No source cuts survived compilation; review the selected ranges."))
    if unverified:
        errors.append(_problem("speech_evidence_required", f"{unverified} speech cut(s) need exact source word evidence before execution."))
    if markdown_revision(str(script)) != revision:
        raise ValueError("Markdown changed during preparation. Prepare its current revision again.")
    plan.script_revision = revision
    # An explicit ending visual/music is allowed to outlast speech. No camera
    # source range is ever extended to pad a requested brief duration.
    duration = max([cut.timeline_end for cut in plan.cuts] + [p["timeline_end"] for p in plan.reviewed_media] + [0])
    errors.extend(_coverage_errors(plan, duration))
    plan.validation = {"valid": not errors, "errors": errors, "warnings": warnings}
    plan.summary.update(total_duration=duration, reviewed_media_count=len(plan.reviewed_media))
    operations = script_assembly_service.plan_to_edl_ops(plan) if not errors else []
    guards["files"] = list(source_guards.values())
    verification = {"structural": "verified" if not errors else "failed",
                    "word_alignment": "verified" if not unverified and not any(p.get("cut_index") for p in errors) else "unverified",
                    "speech_listening": "unknown", "picture": "unknown", "export": "unknown"}
    payload = {"schema_version": 1, "kind": "editflow_prepared_plan", "project_folder": str(project),
               "brand": context["brand"], "script_path": str(script), "script_revision": revision,
               "guards": guards, "plan": plan.to_dict(), "operations": operations,
               "validation": plan.validation, "verification": verification}
    artifact_revision = _digest(payload)
    artifact = {**payload, "artifact_revision": artifact_revision}
    stem = f"{script.stem}-{artifact_revision[:20]}"
    compiled_path = folder / f"{stem}.prepared.json"
    operations_path = folder / f"{stem}.operations.json"
    manifest = {"schema_version": 1, "project_folder": str(project), "brand": context["brand"],
                "script_path": str(script), "script_revision": revision, "artifact_revision": artifact_revision,
                "compiled_plan_path": str(compiled_path), "operations_path": str(operations_path),
                "sources": guards["files"], "cuts": cut_evidence, "reviewed_media": plan.reviewed_media,
                "verification": verification, "validation": plan.validation,
                "counts": {"cuts": len(plan.cuts), "verified_speech_cuts": sum(r["status"] == "verified" for r in cut_evidence),
                           "unverified_speech_cuts": unverified, "reviewed_media": len(plan.reviewed_media), "operations": len(operations)}}
    # Cache provenance can change while the executable artifact remains exactly
    # the same; its separately content-named manifest preserves both observations.
    manifest_path = folder / f"{stem}-{_digest(manifest)[:12]}.manifest.json"
    _check_guards(artifact)
    _immutable(compiled_path, artifact)
    _immutable(operations_path, operations)
    _immutable(manifest_path, manifest)
    return {"success": True, "prepared": True, "executable": not errors, "project_folder": str(project),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "manifest_path": str(manifest_path), "compiled_plan_path": str(compiled_path),
            "operations_path": str(operations_path), "artifact_revision": artifact_revision,
            "script_revision": revision, "counts": manifest["counts"], "verification": verification,
            "validation": {"valid": not errors, "errors": errors[:MAX_PROBLEMS], "warnings": warnings[:MAX_PROBLEMS]},
            "omitted_counts": {"errors": max(0, len(errors) - MAX_PROBLEMS), "warnings": max(0, len(warnings) - MAX_PROBLEMS)}}


def _check_guards(artifact: dict) -> None:
    markdown = artifact["guards"]["markdown"]
    if not Path(markdown["path"]).is_file() or markdown_revision(markdown["path"]) != markdown["revision"]:
        raise ValueError("Prepared script revision changed; prepare and review the current Markdown.")
    for expected in artifact["guards"]["files"] + artifact["guards"]["inputs"]:
        path = expected["path"]
        if not Path(path).is_file() or _revision(path) != expected["revision"]:
            raise ValueError(f"Prepared source/input revision changed: {path}")
        actual = _file_guard(path, media=expected["fingerprint_type"] == "media_content")
        if actual != expected:
            raise ValueError(f"Prepared source/input fingerprint changed: {path}")


def load_prepared_edit(path: str, project_folder: str | None = None) -> dict:
    """Return the saved plan and operations only after integrity/revision checks.

    The caller still owns the live Premiere target guards and one request-ID
    dispatch. This function neither recompiles nor mutates the saved plan.
    """
    artifact = read_json_file(path)
    if artifact.get("kind") != "editflow_prepared_plan" or artifact.get("schema_version") != 1:
        raise ValueError("This is not a supported prepared EditFlow plan artifact.")
    revision = artifact.get("artifact_revision")
    if _digest({key: value for key, value in artifact.items() if key != "artifact_revision"}) != revision:
        raise ValueError("Prepared artifact integrity check failed. Prepare and review again.")
    if project_folder and _canonical(project_folder) != _canonical(artifact["project_folder"]):
        raise ValueError("Prepared artifact belongs to another project.")
    _check_guards(artifact)
    if not artifact.get("validation", {}).get("valid") or not artifact.get("operations"):
        raise ValueError("Prepared artifact is not executable; resolve its saved validation problems.")
    return artifact
