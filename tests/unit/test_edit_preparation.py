"""Focused contracts for saved preparation; all media/project writes are fixtures."""
import json
from pathlib import Path

import pytest

from backend.services import agent_script_package as packages
from backend.services import brand_context
from backend.services import edit_preparation as preparation
from backend.services import script_assembly_service as assembly
from backend.services.media_resolver import MediaItem, media_resolver


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "Brand"
    folder = root / "2026-11-03 Test"
    scripts = folder / "Scripts"
    scripts.mkdir(parents=True)
    script = scripts / "Reviewed.md"
    script.write_text('# A "quoted" script\n**Length:** 30 seconds\nCurrent reviewed words.\n', encoding="utf-8")
    context = {"project_folder": str(folder), "brand_root": str(root), "brand": "Fixture Brand",
               "scripts": [{"full_path": str(script)}]}
    monkeypatch.setattr(preparation, "project_context", lambda _: context)
    monkeypatch.setattr(brand_context, "project_context", lambda _: context)
    monkeypatch.setattr(media_resolver, "root_dir", str(root))
    monkeypatch.setattr(media_resolver, "_media_by_path", {})
    monkeypatch.setattr(media_resolver, "resolve_audio_pair", lambda _: None)
    monkeypatch.setattr(assembly, "source_facts", lambda _: {"duration": 400})
    monkeypatch.setattr(assembly, "framing_for_file", lambda *args, **kwargs: {"fit_mode": "fill"})
    monkeypatch.setattr(preparation, "source_facts", lambda _: {"duration": 400})
    monkeypatch.setattr(preparation, "framing_for_file", lambda *args, **kwargs: {"fit_mode": "fill"})
    monkeypatch.setattr(preparation, "_cached_evidence", preparation._cached_evidence)

    def source(name="C0001.mp4", content=b"unique fixture camera"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def package(cuts):
        return packages.write_script_package(str(folder), str(script), {
            "brand": "Fixture Brand", "title": 'Title with "quotes" and \\slashes',
            "variants": [{"id": "primary", "cuts": cuts}]})

    def evidence(rows):
        path = scripts / "evidence.json"
        path.write_text(json.dumps({"schema_version": 1, "cuts": rows}), encoding="utf-8")
        return path

    return folder, script, source, package, evidence, tmp_path / "prepared"


def cut(source, start=1, end=2, quote="Hello world", **kwargs):
    return {"source_file": str(source), "source_in": start, "source_out": end,
            "quote": quote, "speaker": "Speaker", **kwargs}


def words(source, start=1, end=2, quote="Hello world", index=1, **kwargs):
    tokens = quote.split()
    width = (end - start) / len(tokens)
    return {"cut_index": index, "source_file": str(source), "source_revision": preparation._revision(source),
            "intended_quote": quote, "start": start, "end": end,
            "words": [{"word": token, "start": start + i * width, "end": start + (i + 1) * width}
                      for i, token in enumerate(tokens)], **kwargs}


def test_serializer_escapes_and_hashes_normalized_markdown(project):
    folder, script, source, package, evidence, output = project
    camera = source('folder with spaces/C"quoted.mp4') if not __import__('os').name == 'nt' else source("folder with spaces/C0001.mp4")
    # BOM and CRLF normalize exactly like the readable Markdown loader/compiler.
    script.write_bytes(b'\xef\xbb\xbf# Title\r\nA "quoted" line.\r\n')
    path = package([cut(camera, quote='He said "hello". \\ Path')])
    loaded, markdown, current = packages.load_package(str(script))
    assert current and loaded.variants[0].cuts[0].quote == 'He said "hello". \\ Path'
    assert loaded.script_revision == preparation.hashlib.sha256('# Title\nA "quoted" line.\n'.encode()).hexdigest()
    assert json.loads(Path(path).read_text())["title"] == 'Title with "quotes" and \\slashes'


def test_json_error_names_file_line_and_column(project):
    folder, script, source, package, evidence, output = project
    sidecar = script.with_suffix(".editflow.json")
    sidecar.write_text('{\n  "bad": "unescaped "quote""\n}', encoding="utf-8")
    with pytest.raises(ValueError, match=r"Reviewed\.editflow\.json at line 2, column"):
        packages.load_package(str(script))


def test_prepares_one_saved_batch_without_claiming_listening_or_picture(project):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera)])
    result = preparation.prepare_edit(str(folder), str(script), str(evidence([words(camera)])), output_dir=str(output))
    assert result["executable"]
    artifact = preparation.load_prepared_edit(result["compiled_plan_path"], str(folder))
    assert [op["action"] for op in artifact["operations"]].count("create_sequence") == 1
    add = next(op for op in artifact["operations"] if op["action"] == "add")
    assert add["audio_track_index"] == add["video_track_index"] == 0
    assert artifact["verification"]["speech_listening"] == artifact["verification"]["picture"] == "unknown"
    assert len(artifact["plan"]["cuts"]) == 1
    assert artifact["plan"]["cuts"][0]["source_out"] == 2
    assert artifact["plan"]["summary"]["total_duration"] == 1  # brief asks 30; camera not padded


@pytest.mark.parametrize("change", ["script", "source", "evidence", "artifact"])
def test_saved_execution_rejects_changes(project, change):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera)])
    evidence_path = evidence([words(camera)])
    result = preparation.prepare_edit(str(folder), str(script), str(evidence_path), output_dir=str(output))
    if change == "script":
        script.write_text(script.read_text() + "Changed words.\n")
    elif change == "source":
        camera.write_bytes(b"replaced camera with different recording")
    elif change == "evidence":
        evidence_path.write_text(evidence_path.read_text() + " ")
    else:
        path = Path(result["compiled_plan_path"])
        data = json.loads(path.read_text())
        data["operations"][0]["name"] = "tampered"
        path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="changed|integrity"):
        preparation.load_prepared_edit(result["compiled_plan_path"], str(folder))


def test_explicit_evidence_cache_reused_only_for_source_fingerprint_and_revision(project):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera)])
    first = preparation.prepare_edit(str(folder), str(script), str(evidence([words(camera)])), output_dir=str(output))
    second = preparation.prepare_edit(str(folder), str(script), output_dir=str(output))
    assert first["executable"] and second["executable"]
    assert first["artifact_revision"] == second["artifact_revision"]
    manifest = json.loads(Path(second["manifest_path"]).read_text())
    assert manifest["cuts"][0]["provenance"] == "preparation_cache"
    camera.write_bytes(b"other content from a revised recording")
    third = preparation.prepare_edit(str(folder), str(script), output_dir=str(output))
    assert not third["executable"]
    assert third["counts"]["unverified_speech_cuts"] == 1


def test_duplicate_basenames_never_supply_other_sources_word_evidence(project):
    folder, script, source, package, evidence, output = project
    camera = source("A/C0001.mp4", b"actual recording")
    other = source("B/C0001.mp4", b"other recording")
    package([cut(camera)])
    other.with_suffix(".transcript.json").write_text(json.dumps(words(other)))
    media_resolver._media_by_path["other"] = MediaItem(stem="C0001", name="C0001.transcript.json",
        path=str(other.with_suffix(".transcript.json")), file_type="transcript", ext=".json")
    result = preparation.prepare_edit(str(folder), str(script), output_dir=str(output))
    assert not result["executable"] and result["counts"]["verified_speech_cuts"] == 0
    rejected = preparation.prepare_edit(str(folder), str(script), str(evidence([words(other)])), output_dir=str(output))
    assert any(p["code"] == "evidence_source_mismatch" for p in rejected["validation"]["errors"])


def test_excerpt_relative_words_become_absolute_once(project):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera, 51, 53.2)])
    row = words(camera, 1, 3.2, excerpt_offset=50, timing_basis="excerpt_relative")
    result = preparation.prepare_edit(str(folder), str(script), str(evidence([row])), output_dir=str(output))
    assert result["executable"]
    verified = json.loads(Path(result["manifest_path"]).read_text())["cuts"][0]
    assert verified["verified_word_range"] == {"start": 51, "end": 53.2}
    assert verified["excerpt_offset"] == 50
    assert verified["words"][0]["start"] == 51


def test_segment_only_timing_is_unknown_not_invented(project):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera)])
    row = words(camera)
    row.pop("words")
    row["segments"] = [{"start": 1, "end": 2, "text": "Hello world"}]
    result = preparation.prepare_edit(str(folder), str(script), str(evidence([row])), output_dir=str(output))
    verified = json.loads(Path(result["manifest_path"]).read_text())["cuts"][0]
    assert verified["word_timing"] == "unknown" and verified["verified_word_range"] is None
    assert not result["executable"]


@pytest.mark.parametrize("start,end,word_start,word_end,extra,expected", [
    (0, 1.7, 1.22, 2.60, [], "selected_range_omits_quote"),
    (51.4, 55.633, 51, 53.22, [{"word": "Next", "start": 53.5, "end": 54}], "selected_range_includes_other_speech"),
])
def test_known_inconsistent_dialogue_ranges_are_blocked(project, start, end, word_start, word_end, extra, expected):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera, start, end)])
    row = words(camera, word_start, word_end)
    row["words"].extend(extra)
    result = preparation.prepare_edit(str(folder), str(script), str(evidence([row])), output_dir=str(output))
    assert not result["executable"]
    assert expected in {p["code"] for p in result["validation"]["errors"]}
    verified = json.loads(Path(result["manifest_path"]).read_text())["cuts"][0]
    assert verified["omitted_first_words"] or verified["omitted_last_words"]
    if extra:
        assert verified["trailing_next_words"][0]["word"] == "Next"


def test_frame_continuity_and_reviewed_silent_ending_do_not_extend_camera(project):
    folder, script, source, package, evidence, output = project
    first, second = source(), source("second.mp4")
    visual, music = source("ending.mp4"), source("music.wav")
    package([cut(first, 1, 2.017), cut(second, 3, 4.019)])
    evidence_path = evidence([words(first, 1, 2.017), words(second, 3, 4.019, index=2)])
    samples = {}
    for name in ("start", "mid", "end"):
        path = output.parent / f"sample-{name}.png"
        path.write_bytes(b"reviewed sample fixture")
        samples[name] = str(path)
    reviewed = output.parent / "reviewed.json"
    reviewed.write_text(json.dumps({"placements": [
        {"reviewed": True, "kind": "visual", "source_file": str(visual), "source_in": 0, "source_out": 1,
         "timeline_start": 2.033333333333333, "ending": True,
         "review": {"purpose": "ending CTA picture", "inspected_range": {"start": 0, "end": 1}, "sample_paths": samples}},
        {"reviewed": True, "kind": "music", "source_file": str(music), "source_in": 0, "source_out": 3.033333333333333,
         "review": {"listening_notes": "Reviewed music bed for CTA ending", "inspected_range": {"start": 0, "end": 3.04}}},
    ]}))
    result = preparation.prepare_edit(str(folder), str(script), str(evidence_path), str(reviewed), str(output))
    assert result["executable"], result["validation"]
    artifact = preparation.load_prepared_edit(result["compiled_plan_path"])
    cuts = artifact["plan"]["cuts"]
    assert cuts[0]["timeline_end"] == cuts[1]["timeline_start"]
    assert cuts[1]["timeline_end"] == pytest.approx(2.033333333333333)
    assert cuts[1]["source_out"] < 4.06
    camera_adds = [op for op in artifact["operations"] if op["action"] == "add" and op["mediaPath"] in (str(first), str(second))]
    ending_add = next(op for op in artifact["operations"] if op["action"] == "add" and op["mediaPath"] == str(visual))
    assert len(camera_adds) == 2 and ending_add["audio_track_index"] == -1
    music_add = next(op for op in artifact["operations"] if op["action"] == "add" and op["mediaPath"] == str(music))
    assert music_add["video_track_index"] == -1 and music_add["audio_track_index"] == 2
    assert artifact["plan"]["summary"]["total_duration"] == pytest.approx(3.033333333333333)


def test_review_true_without_inspection_is_unverified(project):
    folder, script, source, package, evidence, output = project
    camera, visual = source(), source("visual.mp4")
    package([cut(camera)])
    reviewed = output.parent / "reviewed.json"
    reviewed.write_text(json.dumps({"placements": [{"kind": "visual", "source_file": str(visual),
                         "source_out": 1, "reviewed": True}]}))
    result = preparation.prepare_edit(str(folder), str(script), str(evidence([words(camera)])), str(reviewed), str(output))
    assert not result["executable"]
    assert "placement_review_unverified" in {p["code"] for p in result["validation"]["errors"]}


def test_updated_exact_transcript_replaces_stale_cache_without_reusing_old_words(project):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera)])
    transcript = camera.with_suffix(".transcript.json")
    transcript.write_text(json.dumps(words(camera)))
    first = preparation.prepare_edit(str(folder), str(script), output_dir=str(output))
    assert first["executable"]
    transcript.write_text(json.dumps(words(camera, 1.8, 2.8)))
    second = preparation.prepare_edit(str(folder), str(script), output_dir=str(output))
    assert not second["executable"]
    assert "selected_range_omits_quote" in {p["code"] for p in second["validation"]["errors"]}
    with pytest.raises(ValueError, match="changed"):
        preparation.load_prepared_edit(first["compiled_plan_path"])


def test_music_tail_needs_explicit_visual_coverage(project):
    folder, script, source, package, evidence, output = project
    camera, music = source(), source("music.wav")
    package([cut(camera)])
    reviewed = output.parent / "reviewed.json"
    reviewed.write_text(json.dumps({"placements": [{"kind": "music", "source_file": str(music),
        "source_out": 3, "reviewed": True,
        "review": {"listening_notes": "Reviewed selected music bed", "inspected_range": {"start": 0, "end": 3}}}]}))
    result = preparation.prepare_edit(str(folder), str(script), str(evidence([words(camera)])), str(reviewed), str(output))
    assert not result["executable"]
    assert "visual_coverage_gap" in {p["code"] for p in result["validation"]["errors"]}


def test_stale_sidecar_is_blocked_and_current_markdown_is_manifest_authority(project):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera)])
    script.write_text(f"""# Current revision
| # | Person | Source file | Cut IN -> OUT | Quote | Timeline |
|---|---|---|---|---|---|
| 1 | Speaker | `{camera}` | 0:03 -> 0:04 | Current quote | 0:00 -> 0:01 |
""", encoding="utf-8")
    result = preparation.prepare_edit(str(folder), str(script), output_dir=str(output))
    artifact = json.loads(Path(result["compiled_plan_path"]).read_text())
    assert not result["executable"]
    assert artifact["script_revision"] == packages.markdown_revision(str(script))
    assert artifact["plan"]["cuts"][0]["quote"] == "Current quote"
    assert artifact["plan"]["cuts"][0]["source_in"] == 3
    assert "stale_execution_package" in {p["code"] for p in result["validation"]["errors"]}


def test_missing_source_never_reports_verified_alignment(project):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera)])
    camera.unlink()
    result = preparation.prepare_edit(str(folder), str(script), output_dir=str(output))
    assert not result["executable"]
    assert result["counts"]["unverified_speech_cuts"] == 1
    assert result["verification"]["word_alignment"] == "unverified"


def test_changed_cache_cannot_supply_untracked_word_evidence(project):
    folder, script, source, package, evidence, output = project
    camera = source()
    package([cut(camera)])
    first = preparation.prepare_edit(str(folder), str(script), str(evidence([words(camera)])), output_dir=str(output))
    cache = next((output / "evidence-cache").glob("*.json"))
    data = json.loads(cache.read_text())
    data["start"], data["end"] = 1.1, 1.9
    data["words"][0].update(start=1.1, end=1.5)
    data["words"][1].update(start=1.5, end=1.9)
    cache.write_text(json.dumps(data))
    second = preparation.prepare_edit(str(folder), str(script), output_dir=str(output))
    assert first["executable"] and not second["executable"]
