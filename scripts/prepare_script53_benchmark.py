"""Reproduce the isolated Script53 preparation benchmark; never calls Premiere.

Build reads recovered ASR logs and existing assets, aligns only the short generated
VO on a cache miss, and samples exact visual ranges. Prepare records the two known
bad original ranges separately, then prepares the corrected copy once. Original
scripts, source media, sequences and graphics are never rewritten.
"""
from __future__ import annotations

import argparse
import asyncio
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

REPO = Path(os.environ.get("EDITFLOW_REPO_ROOT", "D:/AI_VIDEO_AUTOMATION/EditFlowAI"))
sys.path.insert(0, str(REPO))
PROJECT = Path("D:/MARKETING/Jamia Masjid Chicago/2026-10-30 Video for 501(c)(3)")
BENCHMARK = PROJECT / "Script53_Production/Workflow_Benchmark_20261103"
ORIGINAL = PROJECT / "Scripts/Script53_Foundation_Seals_Production.md"
HUMAN_LOG = Path("C:/Users/Hassan Arif/.gemini/antigravity/brain/85e1c68f-dfd6-4efe-b065-5409ca240559/.system_generated/tasks/task-117.log")
RAW_LOG = Path("C:/Users/Hassan Arif/.gemini/antigravity-cli/brain/e3837add-f0ec-47f5-a9e3-e41f5c67460b/.system_generated/tasks/task-80.log")
FPS = 30
WORD = re.compile(r"^\s+(\d+(?:\.\d+)?)\s*->\s*(\d+(?:\.\d+)?):\s*'(.*)'(?:\s*\(prob:.*\))?\s*$")
RANGES = {1: (54.4, 57.84), 2: (52.52, 54.12), 4: (41.34, 44.28),
          5: (50.22, 51.60), 6: (34.30, 36.90), 7: (81.02, 83.32),
          8: (73.20, 74.68), 9: (256.54, 259.04), 10: (1.22, 2.60),
          11: (10.88, 12.72), 12: (51.00, 53.22)}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if not path.is_file() or path.read_text(encoding="utf-8") != encoded:
        path.write_text(encoded, encoding="utf-8")


def revision(path):
    stat = Path(path).stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_log(path, raw=False):
    result, current = {}, None
    for line_number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if raw:
            header = re.match(r"Aligning (C6037|C6040|C6019)\.MP4\s", line)
            if line.startswith("Aligning "):
                current = {"C6037": 10, "C6040": 11, "C6019": 12}.get(header.group(1)) if header else None
                if current:
                    result[current] = {"words": [], "log_path": str(path), "header_line": line_number}
        else:
            header = re.match(r"=== Cut (\d+):", line)
            if header:
                current = int(header.group(1))
                result[current] = {"words": [], "log_path": str(path), "header_line": line_number}
        match = WORD.match(line)
        if current and match:
            start, end, text = match.groups()
            # Zero-duration surrounding ASR tokens are recorded but cannot be
            # offered as independently timed words to the preparation validator.
            key = "words" if float(end) > float(start) else "zero_duration_tokens"
            result[current].setdefault(key, []).append({"word": text.strip(), "start": float(start), "end": float(end), "log_line": line_number})
    return result


def narration_words(source, folder):
    from backend.services.media_fingerprint import compute_file_fingerprint
    from backend.config import get_settings
    fingerprint = compute_file_fingerprint(source)
    cached = folder / "narration-alignment.json"
    if cached.is_file():
        data = read(cached)
        if data.get("source_fingerprint") == fingerprint and data.get("source_revision") == revision(source):
            return data
        raise ValueError("The targeted narration alignment source changed; review before another alignment.")
    # Read the exact content-addressed existing cache before starting any model.
    existing = Path(get_settings().MEDIA_CACHE_DIR) / "transcripts" / f"{fingerprint}.json"
    result = read(existing) if existing.is_file() else None
    word_list = result.get("words", []) if result else []
    if result and not word_list:
        word_list = [word for segment in result.get("segments", []) for word in segment.get("words", [])]
    performed = 0
    if not word_list:
        # Reuse the maintained service without changing saved Whisper settings,
        # writing source sidecars, scanning a library or contacting a provider.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        from backend.services.whisper_service import WhisperService
        service = WhisperService()
        service.settings = service.settings.model_copy(update={
            "WHISPER_MODEL": "small", "WHISPER_DEVICE": "cpu", "WHISPER_COMPUTE_TYPE": "int8",
            "MEDIA_CACHE_DIR": folder / "cache", "WRITE_TRANSCRIPT_SIDECAR": False})
        service._active_model_name = "small"
        service._device_preference = "cpu"
        print("Aligning only existing 4.32-second narration with maintained local small/CPU service.", flush=True)
        result = asyncio.run(service.transcribe(str(source), language="en", word_timestamps=True, vad_filter=False)).model_dump()
        service.unload_model()
        word_list = [word for segment in result.get("segments", []) for word in segment.get("words", [])]
        performed = 1
    if not word_list:
        raise ValueError("The authorized targeted narration alignment returned no words.")
    data = {"source_file": str(source), "source_revision": revision(source), "source_fingerprint": fingerprint,
            "words": word_list, "transcript_result": result, "targeted_alignment_count": performed,
            "verification_provenance": {"kind": "single_source_local_asr" if performed else "exact_fingerprint_cache",
                "source_at_alignment_revision": revision(source) if performed else "unknown",
                "model": "faster-whisper-small-cpu-int8" if performed else result.get("model"),
                "speech_listening": "unknown", "paid_calls": 0}}
    save(cached, data)
    return data


def selected_words(all_words, start, end):
    return [word for word in all_words if word["start"] >= start - .001 and word["end"] <= end + .001]


def markdown(cuts, title, extra=""):
    lines = [f"# {title}", "", "**Length:** 30 seconds", "**Aspect Ratio:** 9:16 Vertical (1080x1920)", "",
        "Isolated workflow benchmark derived from the existing Script53 production script. All original files and sequences remain unchanged.",
        "Recovered ASR words are alignment candidates, with no speech listening approval. Prior human-source revisions at alignment are unknown; current source revisions are bound for this benchmark.",
        "Speech retains its exact source range. Explicit silent site footage and music cover the ending; camera audio is not extended to reach 30 seconds.", extra, "", "## Exact source cuts", ""]
    for index, item in enumerate(cuts, 1):
        lines.extend([f"### Cut {index}: {item['speaker']}", f"Source: `{item['source_file']}`", f"Source IN/OUT: {item['source_in']:.3f}–{item['source_out']:.3f} seconds.", f"> {item['quote']}", ""])
    return "\n".join(lines) + "\n"


def frame_schedule(cuts):
    cursor = 0.0
    schedule = []
    for item in cuts:
        end = cursor + item["source_out"] - item["source_in"]
        schedule.append({"timeline_start": round(cursor * FPS) / FPS, "timeline_end": round(end * FPS) / FPS})
        cursor = end
    return schedule


def sample(source, start, end, name, folder):
    from backend.config import get_settings
    paths = {}
    for label, value in (("start", start), ("mid", (start + end) / 2), ("end", max(start, end - 1 / FPS))):
        destination = folder / "Samples" / f"{name}-{label}.png"
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.is_file():
            subprocess.run([get_settings().FFMPEG_PATH, "-v", "error", "-threads", "2", "-y", "-ss", f"{value:.6f}",
                "-i", str(source), "-frames:v", "1", "-vf", "scale=360:640:force_original_aspect_ratio=decrease", str(destination)],
                capture_output=True, check=True, timeout=60)
        paths[label] = str(destination)
    return paths


def contact_sheet(rows, folder):
    from PIL import Image, ImageDraw
    sheet = Image.new("RGB", (1080, len(rows) * 290), "#d8d8d8")
    draw = ImageDraw.Draw(sheet)
    for row_index, row in enumerate(rows):
        for column, label in enumerate(("start", "mid", "end")):
            picture = Image.open(row["review"]["sample_paths"][label]).convert("RGBA")
            picture.thumbnail((350, 250))
            x, y = column * 360 + (360 - picture.width) // 2, row_index * 290 + 22
            sheet.paste(picture, (x, y), picture)
            draw.text((column * 360 + 6, row_index * 290 + 4), f"{row_index + 1}. {row['id']} / {label}", fill="black")
    sheet.save(folder / "visual-contact.png")


def build(folder):
    from backend.services.agent_script_package import write_script_package
    folder.mkdir(parents=True, exist_ok=True)
    original_package = read(ORIGINAL.with_suffix(".editflow.json"))
    snapshots = folder / "Original_References"
    snapshots.mkdir(exist_ok=True)
    for path in (ORIGINAL, ORIGINAL.with_suffix(".editflow.json")):
        target = snapshots / path.name
        if not target.exists():
            shutil.copy2(path, target)
        elif sha(target) != sha(path):
            raise ValueError("An original production reference changed since this benchmark was created.")
    recovered = {**parse_log(HUMAN_LOG), **parse_log(RAW_LOG, raw=True)}
    cuts = deepcopy(original_package["variants"][0]["cuts"])
    evidence = []
    for index, item in enumerate(cuts, 1):
        source = Path(item["source_file"])
        if not source.is_file():
            raise FileNotFoundError(f"Exact original source is missing: {source}")
        if index == 3:
            candidate = narration_words(source, folder)
            all_words = candidate["words"]
            start, end = all_words[0]["start"], all_words[-1]["end"]
            provenance = candidate["verification_provenance"]
            reference = folder / "narration-alignment.json"
            zero = []
        else:
            entry = recovered[index]
            all_words = entry["words"]
            start, end = RANGES[index]
            provenance = {"kind": "recovered_prior_asr_log", "log_path": entry["log_path"],
                "log_sha256": sha(entry["log_path"]), "header_line": entry["header_line"],
                "source_at_alignment_revision": "unknown", "current_revision_bound_for_benchmark": True,
                "speech_listening": "unknown", "model": "recovered local Whisper; exact model not recorded in log"}
            reference = Path(entry["log_path"])
            zero = entry.get("zero_duration_tokens", [])
        phrase = selected_words(all_words, start, end)
        if not phrase:
            raise ValueError(f"No recovered words for cut {index}.")
        item.update(source_in=start, source_out=end, quote=" ".join(word["word"].strip() for word in phrase))
        evidence.append({"cut_index": index, "source_file": str(source), "source_revision": revision(source),
            "intended_quote": item["quote"], "start": start, "end": end, "words": all_words,
            "excerpt_offset": 0, "timing_basis": "absolute", "transcript_path": str(reference),
            "verification_provenance": provenance, "excluded_zero_duration_tokens": zero})
    schedule = frame_schedule(cuts)
    script = folder / "Script53_Benchmark.md"
    script.write_text(markdown(cuts, "Script 53 — Isolated Preparation Benchmark"), encoding="utf-8")
    package = {**original_package, "title": "Script 53 - Isolated Workflow Benchmark", "variants": [{"id": "primary", "label": "Recovered exact-word candidates", "cuts": cuts}]}
    write_script_package(str(PROJECT), str(script), package)
    save(folder / "evidence.json", {"schema_version": 1, "cuts": evidence})
    save(folder / "source-schedule.json", {"speech_end": schedule[-1]["timeline_end"], "cuts": schedule})
    raw = PROJECT.parent / "Raw Data/Construction of Jamia Masjid/Phase 4 Concrete and Earth Retention system"
    site = raw / "Earth Working/myairbridge-Jamia Masjid 1/Jamia Masjid 1/DJI_0042.MP4"
    pour = raw / "Concrete Pouring/WhatsApp Video 2026-09-24 at 3.25.25 AM.mp4"
    crew = raw / "Concrete Pouring/2.mp4"
    gfx = PROJECT / "Script53_Production/Graphics"
    speech_end = schedule[-1]["timeline_end"]
    specifications = [
        ("hook", "graphic", gfx / "01_foundation_hook.mov", 0, schedule[0]["timeline_end"], 0, 2),
        ("pour-detail", "visual", pour, 15, 15 + schedule[0]["timeline_end"] - 2, 2, 1),
        ("opaque-bridge", "graphic", gfx / "02_trucks_bridge.mov", 0, schedule[2]["timeline_end"] - schedule[2]["timeline_start"], schedule[2]["timeline_start"], 1),
        ("structural-rise", "visual", site, 10, 11.1666666667, schedule[5]["timeline_end"] - 1.1666666667, 1),
        ("concrete-crew", "visual", crew, 48, 49.2666666667, schedule[6]["timeline_end"] - 1.2666666667, 1),
        ("replacement-site", "visual", site, 10, 12.5, schedule[8]["timeline_start"], 1),
        ("ending-opaque-site", "visual", site, 12.5, 12.5 + 30 - speech_end, speech_end, 1),
        ("closing-cta", "graphic", gfx / "03_closing_cta.mov", 0, 6, 24, 2),
    ]
    placements = []
    for name, kind, source, start, end, timeline, track in specifications:
        if not source.is_file():
            raise FileNotFoundError(source)
        placements.append({"id": name, "kind": kind, "source_file": str(source), "source_revision": revision(source),
            "source_in": start, "source_out": end, "timeline_start": timeline, "track": track,
            "ending": name == "ending-opaque-site", "reviewed": False,
            "review": {"purpose": name.replace("-", " "), "inspected_range": {"start": start, "end": end},
                       "sample_paths": sample(source, start, end, name, folder), "status": "samples_pending_inspection"}})
        print(f"Sampled {name}.", flush=True)
    rejected = PROJECT.parent / "Raw Data/Construction of Jamia Masjid/Earth retention System/Drone data/DJI_20260627084341_0039_D_MASTER.MP4"
    rejected_row = {"id": "REJECT-rooftops", "review": {"sample_paths": sample(rejected, 2, 4.5, "REJECT-rooftops", folder)}}
    music = PROJECT / "Script54_Production/Script54_Original_Instrumental.wav"
    placements.append({"id": "existing-music", "kind": "music", "source_file": str(music), "source_revision": revision(music),
        "source_in": 0, "source_out": 30, "timeline_start": 0, "track": 2, "reviewed": False,
        "review": {"purpose": "reuse existing original synthesized instrumental", "inspected_range": {"start": 0, "end": 30},
            "listening_notes": "No listening approval established during this preparation benchmark.", "status": "listening_unknown"}})
    save(folder / "reviewed-media.json", {"schema_version": 1, "placements": placements,
        "rejected_ranges": [{"source_file": str(rejected), "source_in": 2, "source_out": 4.5,
            "reason": "Neighboring rooftops do not establish the claimed construction activity.",
            "sample_paths": rejected_row["review"]["sample_paths"], "substitute_source": str(site), "substitute_range": [10, 12.5]}]})
    contact_sheet(placements[:-1] + [rejected_row], folder)
    summary = {"project_folder": str(PROJECT), "benchmark_folder": str(folder), "script_path": str(script),
        "speech_end": speech_end, "ending_duration": 30 - speech_end, "visual_contact": str(folder / "visual-contact.png"),
        "targeted_alignment_count": read(folder / "narration-alignment.json")["targeted_alignment_count"],
        "native_mutations": 0, "paid_calls": 0, "human_listening": "unknown"}
    save(folder / "build-summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False))


def prepare(folder, visual_notes):
    from backend.services.agent_script_package import write_script_package
    from backend.services.edit_preparation import prepare_edit
    reviewed_path = folder / "reviewed-media.json"
    reviewed = read(reviewed_path)
    proposed_music = [row for row in reviewed["placements"] if row["kind"] == "music"]
    if proposed_music:
        save(folder / "proposed-music-pending-listening.json", {"placements": proposed_music, "status": "listening_unknown_not_in_executable_batch"})
        reviewed["placements"] = [row for row in reviewed["placements"] if row["kind"] != "music"]
    for row in reviewed["placements"]:
        if row["kind"] != "music" and visual_notes:
            row["reviewed"] = True
            row["review"].update(status="exact_source_samples_inspected", inspection_notes=visual_notes)
    save(reviewed_path, reviewed)
    script = folder / "Script53_Benchmark.md"
    package = read(script.with_suffix(".editflow.json"))
    regression = folder / "Original_Range_Regression.md"
    bad = deepcopy(package)
    bad_cuts = bad["variants"][0]["cuts"]
    bad_cuts[9].update(source_in=0, source_out=1.7)
    bad_cuts[11].update(source_in=51.4, source_out=55.6333333333)
    regression.write_text(markdown(bad_cuts, "Script 53 — Original Range Regression", "Deliberately retains the bad original Bilal and extended Iqbal ranges; never executable."), encoding="utf-8")
    write_script_package(str(PROJECT), str(regression), bad)
    bad_result = prepare_edit(str(PROJECT), str(regression), str(folder / "evidence.json"),
                              str(reviewed_path), str(folder / "Regression_Artifacts"))
    save(folder / "original-range-regression.json", bad_result)
    target_errors = [error for error in bad_result["validation"]["errors"] if error.get("cut_index") in (10, 12)]
    if not any(error["code"] == "selected_range_omits_quote" and error.get("cut_index") == 10 for error in target_errors):
        raise ValueError("Original Bilal range regression did not reject omitted words.")
    if not any(error["code"] == "selected_range_includes_other_speech" and error.get("cut_index") == 12 for error in target_errors):
        raise ValueError("Extended original Iqbal range regression did not reject the next sentence.")
    result = prepare_edit(str(PROJECT), str(script), str(folder / "evidence.json"),
                          str(reviewed_path), str(folder / "Prepared_Artifacts"))
    save(folder / "prepared-result.json", result)
    handoff(folder)
    print(json.dumps({**result, "original_range_regression": {"passed": True, "target_errors": target_errors}}, ensure_ascii=False))


def handoff(folder):
    result = read(folder / "prepared-result.json")
    built = read(folder / "build-summary.json")
    regression = read(folder / "original-range-regression.json")
    artifact = read(result["compiled_plan_path"])
    sourceaudit = {"original_script_unchanged": sha(ORIGINAL) == sha(folder / "Original_References" / ORIGINAL.name),
        "original_sidecar_unchanged": sha(ORIGINAL.with_suffix(".editflow.json")) == sha(folder / "Original_References" / ORIGINAL.with_suffix(".editflow.json").name),
        "source_count": len({cut["source_file"] for cut in artifact["plan"]["cuts"]}),
        "camera_cuts_linked_A1": all(cut["video_track"] == cut["audio_track"] == 0 for cut in artifact["plan"]["cuts"] if cut["kind"] == "recorded_dialogue"),
        "speech_end": built["speech_end"], "timeline_duration": artifact["plan"]["summary"]["total_duration"],
        "human_word_alignment_provenance": "recovered_prior_asr_logs; source-at-alignment revision unknown; current revision bound",
        "speech_listening": "unknown", "final_picture": "unknown", "export": "unknown", "native_mutations": 0,
        "rejected_rooftop_range": [2, 4.5], "replacement_site_range": [10, 12.5]}
    data = {"success": True, "prepared_result": result, "executable": result["executable"],
        "targeted_alignment_count": built["targeted_alignment_count"],
        "proposed_music": str(folder / "proposed-music-pending-listening.json"),
        "bad_regression_result": str(folder / "original-range-regression.json"),
        "bad_regression_validation": regression["validation"], "sourceaudit": sourceaudit}
    save(folder / "handoff.json", data)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("build", "prepare", "handoff"))
    parser.add_argument("--output", type=Path, default=BENCHMARK)
    parser.add_argument("--visual-review-notes", default="")
    arguments = parser.parse_args()
    destination = arguments.output.resolve()
    if not destination.is_relative_to(BENCHMARK.resolve()):
        parser.error("Benchmark output must stay inside the explicitly authorized isolated folder.")
    if arguments.stage == "build":
        build(destination)
    elif arguments.stage == "prepare":
        prepare(destination, arguments.visual_review_notes)
    else:
        print(json.dumps(handoff(destination), ensure_ascii=False))
