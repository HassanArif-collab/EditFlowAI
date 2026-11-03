"""Isolated adapter regression tests; no live dispatches or paid generation."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import opencode_dispatch as oc
from backend.services import agent_environment as environment


def response(value, returncode=0, stderr=""):
    return SimpleNamespace(stdout=json.dumps(value, ensure_ascii=False), stderr=stderr, returncode=returncode)


def adapter(tmp_path, runner):
    return oc.OpenCodeAdapter(cli="C:/Program Files/OpenCode/opencode-cli.exe", state_dir=tmp_path, runner=runner)


@pytest.mark.parametrize("model,provider,expected", [
    (None, "opencode", "deepseek-v4.1-flash-free"),
    ("opencode/deepseek-v4.1-flash-free", "opencode", "deepseek-v4.1-flash-free"),
    ("anthropic/claude-test", "anthropic", "claude-test"),
])
def test_model_normalization(model, provider, expected):
    assert oc.normalize_model(model, provider)["id"] == expected


@pytest.mark.parametrize("model", ["other/deepseek", "opencode/opencode/deepseek", "", "/deepseek", "opencode/", "model --unsafe", 123])
def test_invalid_prefixes_rejected_before_creating_state(tmp_path, model):
    client = adapter(tmp_path / "state", lambda *a, **k: pytest.fail("must not invoke"))
    with pytest.raises(ValueError):
        client.create_session("test", model=model)
    assert not client.state_dir.exists()


def test_cli_discovery_sorts_versions_and_supports_stable_and_quoted_override(tmp_path, monkeypatch):
    roaming, local = tmp_path / "Roaming", tmp_path / "Local"
    for version in ("2.9.0-x64", "2.10.0-x64"):
        target = roaming / "ai.opencode.desktop" / "cli" / version / "opencode-cli.exe"
        target.parent.mkdir(parents=True)
        target.touch()
    stable = local / "Programs/ai.opencode.desktop/resources/opencode-cli.exe"
    stable.parent.mkdir(parents=True)
    stable.touch()
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.delenv("OPENCODE_CLI", raising=False)
    assert "2.10.0-x64" in oc.find_cli_binary()
    monkeypatch.setenv("OPENCODE_CLI", '"' + str(stable) + '"')
    assert oc.find_cli_binary() == str(stable.resolve())


def test_utf8_and_quoted_windows_payload_roundtrips_through_real_argv(tmp_path):
    executable = tmp_path / "fake cli with spaces.py"
    executable.write_text("import json,sys\nargs=sys.argv[1:]\nbody=json.loads(args[args.index('-d')+1])\n"
                          "assert body['text']=='اردو café \\\"quoted\\\" C:\\\\Folder Name\\\\card.mov'\n"
                          "print(json.dumps({'id':'message-1'}))\n", encoding="utf-8")
    calls = []
    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.run([sys.executable, str(executable), *argv[1:]], **kwargs)
    result = adapter(tmp_path / "state", run).dispatch("ses_1", 'اردو café "quoted" C:\\Folder Name\\card.mov')
    assert result["success"]
    assert len(calls) == 1
    argv, options = calls[0]
    assert argv[:4] == ["C:/Program Files/OpenCode/opencode-cli.exe", "api", "POST", "/api/session/ses_1/prompt"]
    assert options["encoding"] == "utf-8" and options["shell"] is False
    assert "اردو" in argv[-1] and '"quoted"' in json.loads(argv[-1])["text"]


@pytest.mark.parametrize("bad_output,code", [("<html>wrong endpoint</html>", "invalid_json"),
                                          ('"web page"', "response_shape"), ("{}", "response_shape")])
def test_bad_mutation_response_is_unknown_and_never_replayed(tmp_path, bad_output, code):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(stdout=bad_output, stderr="", returncode=0)
    client = adapter(tmp_path, run)
    first = client.dispatch("ses_1", "render once", request_id="first")
    assert first["outcome"] == "unknown" and first["errors"][0]["code"] == code
    second = client.dispatch("ses_1", "render once", request_id="another-id")
    assert second["status"] == "existing_request" and not second["replayed"]
    assert not second["success"] and len(calls) == 1


@pytest.mark.parametrize("mode,outcome,code", [("auth", "rejected", "authentication_failed"),
                                             ("timeout", "unknown", "timeout"),
                                             ("server", "unknown", "cli_failed")])
def test_auth_failure_differs_from_unknown_and_record_precedes_invocation(tmp_path, mode, outcome, code):
    calls = []
    def run(argv, **kwargs):
        records = [p for p in tmp_path.glob("*.json") if not p.name.startswith("request-")]
        assert len(records) == 1
        record = json.loads(records[0].read_text(encoding="utf-8"))
        assert record["status"] == "invoking" and record["outcome"] == "unknown"
        assert "text" not in record and "render once" not in records[0].read_text(encoding="utf-8")
        calls.append(argv)
        if mode == "timeout":
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return response({}, returncode=1, stderr="401 Unauthorized secret-token" if mode == "auth" else "500 Server Error")
    client = adapter(tmp_path, run)
    first = client.dispatch("ses_1", "render once")
    assert first["outcome"] == outcome and first["errors"][0]["code"] == code
    assert "secret-token" not in json.dumps(first)
    second = client.dispatch("ses_1", "render once")
    assert second["status"] == "existing_request" and len(calls) == 1


def test_request_id_cannot_be_reused_for_different_payload(tmp_path):
    calls = []
    def run(*args, **kwargs):
        calls.append(args)
        return response({"id": "msg-1"})
    client = adapter(tmp_path, run)
    assert client.dispatch("ses_1", "first", request_id="job-1")["success"]
    with pytest.raises(oc.AdapterError, match="Request ID already"):
        client.dispatch("ses_1", "second", request_id="job-1")
    assert len(calls) == 1


def test_corrupt_request_record_is_never_replayed(tmp_path):
    client = adapter(tmp_path, lambda *a, **k: response({"id": "m"}))
    result = client.dispatch("ses_1", "once")
    Path(result["artifact_paths"][0]).write_text("{", encoding="utf-8")
    client.runner = lambda *a, **k: pytest.fail("must not replay corrupt state")
    retry = client.dispatch("ses_1", "once")
    assert retry["outcome"] == "unknown" and retry["status"] == "existing_request"


def test_compact_host_events_keep_failure_model_tools_and_artifacts():
    session = {"id": "ses_1", "model": {"id": "opencode/deepseek-v4.1-flash-free", "providerID": "opencode"},
               "outcome": "failed", "time": {"updated": 40, "busy": 10, "idle": 30}}
    messages = [{"type": "idle", "outcome": "failed", "error": {"type": "provider.no-route", "message": "No route"}},
                {"type": "assistant", "content": [{"type": "text", "text": "full body SECRET"},
                  {"type": "tool", "name": "edit", "state": {"status": "completed", "input": {"path": "D:/Output/card.py", "newString": "SECRET"}}},
                  {"type": "tool", "name": "read", "state": {"status": "completed", "input": {"path": "D:/Input/private.txt"}}}]},
                {"type": "assistant", "payload": {"artifact_paths": ["D:/Output/card.mov"]}}]
    result = oc.compact_session(session, messages)
    assert result["model"]["id"] == "deepseek-v4.1-flash-free"
    assert result["outcome"] == "failed" and result["errors"][0]["type"] == "provider.no-route"
    assert result["progress"]["tools"] == {"completed": 2}
    assert result["artifact_paths"] == ["D:/Output/card.py", "D:/Output/card.mov"]
    assert "SECRET" not in json.dumps(result) and "private.txt" not in json.dumps(result)


def test_busy_timestamp_prevents_stale_success_from_finishing_wait():
    result = oc.compact_session({"id": "ses_1", "outcome": "succeeded", "time": {"busy": 30, "idle": 20}})
    assert result["outcome"] == "running"


def test_json_authentication_error_is_recorded_as_rejected(tmp_path):
    result = adapter(tmp_path, lambda *a, **kw: response({"error": {"code": 403, "message": "Forbidden"}})).dispatch("ses_1", "once")
    assert result["outcome"] == "rejected"
    assert result["errors"][0]["code"] == "authentication_failed"


def test_session_status_and_poll_identical_and_no_mutations(tmp_path):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return response({"data": [{"type": "idle", "outcome": "succeeded"}]}) if argv[3].endswith("/message") else response(
            {"data": {"id": "ses_1", "outcome": "succeeded", "model": {"id": "deepseek", "providerID": "opencode"}}})
    client = adapter(tmp_path, run)
    assert client.session_status("ses_1") == client.poll("ses_1")
    assert all(argv[2] == "GET" for argv in calls)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("value", [{"id": "wrong"}, [], {"data": {"id": "wrong"}}])
def test_session_response_shape_mismatch_never_claims_success(tmp_path, value):
    with pytest.raises(oc.AdapterError, match="different/missing"):
        adapter(tmp_path, lambda *a, **kw: response(value)).session_status("ses_1")


def test_message_shape_mismatch_is_rejected(tmp_path):
    results = iter([response({"id": "ses_1"}), response({"data": [{"role": "assistant", "text": "wrong schema"}]})])
    with pytest.raises(oc.AdapterError, match="typed events"):
        adapter(tmp_path, lambda *a, **kw: next(results)).poll("ses_1")


def test_status_is_compact_and_wrong_endpoint_fails(tmp_path):
    client = adapter(tmp_path, lambda *a, **kw: response([{"id": "p", "canonical": "secret project"}]))
    assert client.status() == {"success": True, "status": "online", "transport": "authenticated_cli", "project_count": 1}
    client.runner = lambda *a, **kw: response({"status": "ok", "html": "wrong server"})
    with pytest.raises(oc.AdapterError, match="unexpected shape"):
        client.status()


def test_wait_clamps_overall_budget_and_each_call_to_thirty_seconds(tmp_path, monkeypatch):
    clock = [0.0]
    client = adapter(tmp_path, lambda *a, **kw: pytest.fail("not used"))
    budgets = []
    def status(session_id, timeout):
        budgets.append(timeout)
        clock[0] += min(2, timeout)
        return {"success": True, "session_id": session_id, "outcome": "unknown"}
    monkeypatch.setattr(oc.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(oc.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(client, "session_status", status)
    assert client.wait("ses_1", seconds=999)["outcome"] == "unknown"
    assert max(budgets) <= 30 and clock[0] <= 30


def test_wait_timeout_returns_honest_unknown_snapshot(tmp_path, monkeypatch):
    client = adapter(tmp_path, lambda *a, **kw: pytest.fail("not used"))
    def status(*args, **kwargs):
        raise oc.AdapterError("timeout", "Timed out", "read_failed")
    monkeypatch.setattr(client, "session_status", status)
    result = client.wait("ses_1", seconds=1)
    assert result["wait_expired"] and result["outcome"] == "unknown"
    assert not result["success"] and result["errors"][0]["code"] == "timeout"


def test_create_session_uses_configured_normalized_model(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setenv("OPENCODE_DEFAULT_MODEL", "opencode/deepseek-test")
    def run(argv, **kwargs):
        seen.append(json.loads(argv[-1]))
        return response({"data": {"id": "ses_new"}})
    result = adapter(tmp_path / "state", run).create_session('Title "quoted"', str(tmp_path / "My Workspace"))
    assert result["success"] and result["session_id"] == "ses_new"
    assert seen[0]["model"]["id"] == "deepseek-test" and "My Workspace" in seen[0]["location"]["directory"]


@pytest.fixture
def doctor_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(environment, "CACHE_PATH", tmp_path / "production" / "environment-cache.json")
    environment.clear_cache()
    return environment.CACHE_PATH


def test_doctor_caches_only_installation_probe_and_invalidates_updates(tmp_path, monkeypatch, doctor_cache):
    cli = tmp_path / "opencode-cli.exe"
    cli.write_bytes(b"version one")
    calls = []
    monkeypatch.setattr(environment, "find_cli_binary", lambda: str(cli))
    monkeypatch.setattr(environment.subprocess, "run", lambda argv, **kwargs: calls.append(argv) or SimpleNamespace(returncode=0, stdout="2.10.0\n"))
    monkeypatch.setenv("OPENCODE_DEFAULT_MODEL", "opencode/deepseek-test")
    environment.clear_cache()
    first, second = environment.doctor(), environment.doctor()
    assert not first["cached"] and second["cached"] and len(calls) == 1
    assert calls[0] == [str(cli), "--version"]
    assert second["defaults"] == {"provider": "opencode", "model": "deepseek-test"}
    assert "project" not in json.dumps(second) and "credential" not in json.dumps(second)
    second["defaults"]["model"] = "modified"
    assert environment.doctor()["defaults"]["model"] == "deepseek-test"
    cli.write_bytes(b"version two bigger")
    assert not environment.doctor()["cached"] and len(calls) == 2
    assert not environment.doctor(refresh=True)["cached"] and len(calls) == 3


def test_doctor_reuses_persistent_probe_and_invalidates_defaults_and_python(tmp_path, monkeypatch, doctor_cache):
    cli = tmp_path / "opencode-cli.exe"
    cli.write_bytes(b"cli")
    calls = []
    monkeypatch.setattr(environment, "find_cli_binary", lambda: str(cli))
    monkeypatch.setattr(environment.subprocess, "run", lambda argv, **kw: calls.append(argv) or SimpleNamespace(returncode=0, stdout="2.10.0"))
    monkeypatch.setenv("OPENCODE_DEFAULT_MODEL", "opencode/first")
    first = environment.doctor()
    assert not first["cached"] and doctor_cache.is_file() and len(calls) == 1
    environment.clear_cache()  # Simulate a fresh CLI process losing all memory.
    second = environment.doctor()
    assert second["cached"] and second["checked_at"] == first["checked_at"] and len(calls) == 1
    stored = json.loads(doctor_cache.read_text(encoding="utf-8"))
    assert set(stored) == {"schema", "identity", "version", "checked_at"}
    assert stored["identity"]["runtime"] == second["runtime"]
    monkeypatch.setenv("OPENCODE_DEFAULT_MODEL", "opencode/second")
    environment.clear_cache()
    assert not environment.doctor()["cached"] and len(calls) == 2
    monkeypatch.setattr(environment.platform, "python_version", lambda: "3.99.0-test")
    environment.clear_cache()
    assert not environment.doctor()["cached"] and len(calls) == 3
    cli.write_bytes(b"new binary")
    environment.clear_cache()
    assert not environment.doctor()["cached"] and len(calls) == 4


@pytest.mark.parametrize("broken", ["not-json", "[]", "{}", '{"schema":999,"version":"wrong"}'])
def test_doctor_tolerates_malformed_persistent_cache(tmp_path, monkeypatch, doctor_cache, broken):
    cli = tmp_path / "opencode-cli.exe"
    cli.write_bytes(b"cli")
    calls = []
    doctor_cache.parent.mkdir()
    doctor_cache.write_text(broken, encoding="utf-8")
    monkeypatch.setattr(environment, "find_cli_binary", lambda: str(cli))
    monkeypatch.setattr(environment.subprocess, "run", lambda *args, **kw: calls.append(args) or SimpleNamespace(returncode=0, stdout="2.10.0"))
    assert environment.doctor()["installation"]["version"] == "2.10.0" and len(calls) == 1
    environment.clear_cache()
    assert environment.doctor()["cached"] and len(calls) == 1


def test_doctor_refreshes_helper_hashes_without_reprobing_cli(tmp_path, monkeypatch, doctor_cache):
    import hashlib
    cli = tmp_path / "opencode-cli.exe"
    cli.write_bytes(b"cli")
    for name in environment._HELPERS:
        helper = tmp_path / name
        helper.parent.mkdir(parents=True, exist_ok=True)
        helper.write_bytes(name.encode("utf-8"))
    calls = []
    monkeypatch.setattr(environment, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(environment, "find_cli_binary", lambda: str(cli))
    monkeypatch.setattr(environment.subprocess, "run", lambda *a, **kw: calls.append(a) or SimpleNamespace(returncode=0, stdout="2.10.0"))
    first = environment.doctor()
    name = "scripts/editflow_cli.py"
    assert first["helper_versions"][name]["sha256"] == hashlib.sha256(name.encode("utf-8")).hexdigest()
    (tmp_path / name).write_bytes(b"updated canonical helper")
    second = environment.doctor()
    assert second["cached"] and len(calls) == 1
    assert second["helper_versions"][name]["sha256"] != first["helper_versions"][name]["sha256"]
    assert second["helper_versions"][name]["bytes"] == len(b"updated canonical helper")
    (tmp_path / name).unlink()
    assert environment.doctor()["helper_versions"][name] == {"sha256": None, "available": False}


def test_existing_cli_flags_remain_parseable():
    parser = oc.build_parser()
    assert parser.parse_args(["create-session", "--title", "test", "--dir", "D:/Space Name", "--model", "opencode/deepseek"]).model == "opencode/deepseek"
    assert parser.parse_args(["dispatch", "--session", "ses_1", "--prompt-file", "D:/Space Name/task.md"]).prompt_file
    assert parser.parse_args(["session-status", "--session", "ses_1"]).session == "ses_1"
