"""Small agent responses must retain identity guards and honest unknown states."""
import hashlib
from types import SimpleNamespace

import pytest

from backend import mcp_server as mcp
from backend.routes import script_assembly_routes as routes
from scripts import editflow_cli as cli
from scripts import production_checkpoint as checkpoint


def test_validator_uses_one_guarded_read_rpc(monkeypatch):
    monkeypatch.setattr(mcp, "ensure_backend_online", lambda: {"online": True})
    calls = []
    def rpc(command, payload, **kwargs):
        calls.append((command, payload, kwargs))
        return {"success": True, "live": True, "result": {"success": True, "read_only": True}}
    monkeypatch.setattr(mcp, "_call_premiere_rpc", rpc)
    result = mcp.execute_tool("premiere_validate_sequence", {
        "expected_project_path": "D:/brand/edit.prproj", "sequence_id": "exact-id", "max_problems": 1000})
    assert result["read_only"]
    assert calls == [("callModule", {"module": "sequenceReader", "fn": "validateSequence",
        "project_path": "D:/brand/edit.prproj", "sequence_id": "exact-id", "max_problems": 100}, {"queue_if_offline": False})]
    calls.clear()
    assert not mcp.execute_tool("premiere_validate_sequence", {"sequence_id": "id"})["success"]
    assert not mcp.execute_tool("premiere_validate_sequence", {
        "expected_project_path": "D:/brand/edit.prproj", "sequence_id": "id", "max_problems": "bad"})["success"]
    assert calls == []


def test_validator_rejects_cached_or_offline_state(monkeypatch):
    monkeypatch.setattr(mcp, "ensure_backend_online", lambda: {"online": True})
    monkeypatch.setattr(mcp, "_call_premiere_rpc", lambda *a, **kw: {
        "success": True, "cached": True, "result": {"success": True}})
    result = mcp.execute_tool("premiere_validate_sequence", {"expected_project_path": "a.prproj", "sequence_id": "id"})
    assert not result["success"] and "live" in result["error"]


def test_project_context_full_default_stays_compatible(monkeypatch):
    monkeypatch.setattr(mcp, "ensure_backend_online", lambda: {"online": True})
    calls = []
    def http(method, url, **kwargs):
        calls.append(url)
        return {"success": True, "assets": [{"path": "media.mov"}]}
    monkeypatch.setattr(mcp, "_http_request", http)
    assert mcp.execute_tool("editflow_project_context", {"project_folder": "D:/project"})["assets"] == [{"path": "media.mov"}]
    assert "compact" not in calls[-1]
    result = mcp.execute_tool("editflow_project_context", {"project_folder": "D:/project", "compact": True})
    assert calls[-1].endswith("&compact=true")
    assert result["compact"] and result["counts"]["assets"] == 1
    assert "assets" not in result


def test_mcp_preserves_server_compact_or_failure_response(monkeypatch):
    monkeypatch.setattr(mcp, "ensure_backend_online", lambda: {"online": True})
    for expected in ({"success": True, "compact": True, "counts": {"assets": 400}},
                     {"success": False, "error": "Wrong project"}):
        monkeypatch.setattr(mcp, "_http_request", lambda *a, **kw: expected)
        assert mcp.execute_tool("editflow_project_context", {"project_folder": "D:/project", "compact": True}) == expected


def test_compact_context_keeps_counts_paths_and_bounded_references():
    full = {"project_folder": "D:/project", "brand": "A", "paths": {"scripts": "D:/project/Scripts"},
        "scripts": [{"full_path": f"script-{i}.md"} for i in range(30)],
        "assets": [{"path": f"media-{i}.mov", "long_metadata": "x" * 10000} for i in range(50)],
        "transcripts": [{"path": "source.transcript.json"}], "visuals": [{"path": "visual.mov"}],
        "script_library": {"total": 90, "reference_files": ["rules.md"]}, "profiles": ["brand.editflow.json"]}
    result = routes._compact_authoring_context(full, ["shot_log.jsonl"])
    assert result["counts"] == {"scripts": 30, "assets": 50, "transcripts": 1, "visuals": 1, "reference_scripts": 90}
    assert "assets" not in result and "script_library" not in result
    assert len(result["source_artifact_paths"]["script_paths"]) == 20
    assert result["omitted_counts"]["media_paths"] == 30
    assert result["source_artifact_paths"]["visual_metadata_paths"] == ["shot_log.jsonl"]
    assert result["source_artifact_paths"]["transcript_paths"] == ["source.transcript.json"]


def test_compact_endpoint_is_optional_and_scopes_metadata_paths(tmp_path, monkeypatch):
    from backend.services import brand_context
    from backend.services.visual_library_service import visual_library_service as library
    brand = tmp_path / "brand"
    brand.mkdir()
    context = {"brand": "A", "brand_root": str(brand), "project_folder": str(brand / "project"), "scripts": []}
    monkeypatch.setattr(brand_context, "project_context", lambda folder: context)
    monkeypatch.setattr(routes, "_prepare_media_resolver", lambda *a: None)
    monkeypatch.setattr(routes.media_resolver, "_media_by_path", {"x": SimpleNamespace(
        path="D:/source.transcript.json", name="source", stem="source", file_type="transcript", duration=1, speaker="a")})
    monkeypatch.setattr(library, "query_items", lambda **kwargs: [{"path": "D:/visual.mov"}])
    monkeypatch.setattr(library, "_curated_sources", lambda: [brand / "shot_log.jsonl", tmp_path / "other" / "shot_log.jsonl"])
    full = routes.authoring_context("ignored")
    assert len(full["transcripts"]) == 1 and len(full["visuals"]) == 1
    compact = routes.authoring_context("ignored", compact=True)
    assert compact["source_artifact_paths"]["visual_metadata_paths"] == [str(brand / "shot_log.jsonl")]


def test_cli_exposes_compact_context_and_exact_sequence_validation():
    assert cli.build_parser().parse_args(["context", "--project", "p", "--compact"]).compact
    args = cli.build_parser().parse_args(["validate-sequence", "--project-path", "p.prproj", "--sequence-id", "id"])
    assert args.sequence_id == "id" and args.max_problems == 20


def test_checkpoint_tracks_script_revision_asset_changes_and_stage_evidence(tmp_path):
    project = tmp_path / "edit.prproj"
    project.write_bytes(b"project")
    script = tmp_path / "script.md"
    script.write_bytes(b"# Script\r\nDialogue\r\n")
    asset = tmp_path / "card.mov"
    asset.write_bytes(b"media")
    output = tmp_path / "checkpoint.json"
    result = checkpoint.save_checkpoint(output, str(project), "target-id", str(script), [str(asset)],
        ["compiled", "assets_verified"], request_id="one-batch", export_job_id="42")
    assert result["asset_count"] == 1
    assert checkpoint.script_revision(script) == hashlib.sha256(b"# Script\nDialogue\n").hexdigest()
    verified = checkpoint.verify_checkpoint(output)
    assert verified["local_files_unchanged"]
    assert verified["live_sequence_status"] == "unknown"
    assert verified["request_id"] == "one-batch"
    with pytest.raises(FileExistsError):
        checkpoint.save_checkpoint(output, str(project), "target-id", str(script), [], [])
    asset.write_bytes(b"new media")
    script.write_text("Changed", encoding="utf-8")
    verified = checkpoint.verify_checkpoint(output, max_problems=1)
    assert not verified["local_files_unchanged"]
    assert verified["problem_count"] >= 2
    assert len(verified["problems"]) == 1 and verified["problems_omitted"] >= 1
    assert verified["sequence_id"] == "target-id"
