#!/usr/bin/env python3
"""Authenticated OpenCode CLI adapter. Mutations are recorded before invocation.

The CLI owns credentials and endpoint discovery. Never replay an uncertain mutation
through another transport; inspect its recorded request and session instead.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import quote
import uuid

DEFAULT_MODEL_ID = "deepseek-v4.1-flash-free"
DEFAULT_PROVIDER_ID = "opencode"
MAX_TIMEOUT = 30.0
DEFAULT_STATE_DIR = Path(__file__).resolve().parents[1] / "data" / "opencode_requests"
TERMINAL_OUTCOMES = {"succeeded", "failed", "interrupted", "cancelled", "canceled"}


class AdapterError(RuntimeError):
    def __init__(self, code, message, outcome="unknown"):
        super().__init__(message)
        self.code, self.outcome = code, outcome

    def as_dict(self):
        return {"code": self.code, "message": str(self), "outcome": self.outcome}


def normalize_model(model=None, provider=DEFAULT_PROVIDER_ID):
    """Return a bare model ID and provider; reject mismatched/stacked prefixes."""
    provider = provider or DEFAULT_PROVIDER_ID
    if not isinstance(provider, str) or (model is not None and not isinstance(model, str)):
        raise ValueError("Provider and model IDs must be strings")
    model = DEFAULT_MODEL_ID if model is None else model.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", provider):
        raise ValueError("Invalid provider ID")
    if "/" in model:
        prefix, model = model.split("/", 1)
        if prefix != provider:
            raise ValueError("Model prefix must match provider ID")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]+", model):
        raise ValueError("Invalid model ID; use model or provider/model")
    return {"id": model, "providerID": provider, "variant": "default"}


def configured_model():
    return normalize_model(os.environ.get("OPENCODE_DEFAULT_MODEL"),
                           os.environ.get("OPENCODE_DEFAULT_PROVIDER", DEFAULT_PROVIDER_ID))


def _version_key(path):
    return tuple(int(x) for x in re.findall(r"\d+", path.parent.name))


def find_cli_binary():
    """Discover updated versioned installations, stable resources or PATH."""
    roaming = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    override = os.environ.get("OPENCODE_CLI", "").strip().strip('"')
    candidates = ([Path(override)] if override else []) + sorted(
        (roaming / "ai.opencode.desktop/cli").glob("*/opencode-cli.exe"),
        key=_version_key, reverse=True)
    candidates.append(local / "Programs/ai.opencode.desktop/resources/opencode-cli.exe")
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate.resolve())
    if override:
        located = shutil.which(override)
        if located:
            return located
    located = shutil.which("opencode-cli") or shutil.which("opencode-cli.exe")
    if located:
        return located
    raise AdapterError("cli_not_found", "Could not locate opencode-cli; set OPENCODE_CLI.", "not_started")


def _bounded_timeout(value):
    return max(0.01, min(float(value), MAX_TIMEOUT))


def _unwrap(response):
    return response.get("data", response) if isinstance(response, dict) else response


def _error_summary(value):
    if isinstance(value, str):
        return {"message": value[:240]}
    if isinstance(value, dict):
        return {key: str(value[key])[:240] for key in ("type", "code", "name", "message") if key in value}
    return {"message": "OpenCode reported an error"}


def compact_session(session, messages=()):
    """Summarize host type/content/payload events without returning their bodies."""
    if not isinstance(session, dict) or not isinstance(session.get("id"), str):
        raise AdapterError("response_shape", "Session response does not contain an ID")
    model = session.get("model") or {}
    if not isinstance(model, dict):
        raise AdapterError("response_shape", "Session model is not an object")
    try:
        model = normalize_model(model.get("id"), model.get("providerID", DEFAULT_PROVIDER_ID)) if model else None
    except ValueError:
        model = {"id": str(model.get("id", ""))[:160], "providerID": str(model.get("providerID", ""))[:80]}
    errors, paths, types, tools = [], [], Counter(), Counter()

    def visit(value, depth=0, collect_paths=False):
        if depth > 10:
            return
        if isinstance(value, dict):
            collect_paths = collect_paths or value.get("type") == "file" or (
                value.get("type") == "tool" and value.get("name") in {"write", "edit", "apply_patch"})
            if value.get("error") and len(errors) < 5:
                item = _error_summary(value["error"])
                if item not in errors:
                    errors.append(item)
            for key, child in value.items():
                if key in {"artifact_path", "artifact_paths"} or (
                    collect_paths and key in {"path", "filePath", "file_path"}):
                    for item in child if isinstance(child, list) else [child]:
                        if isinstance(item, str) and item not in paths and len(paths) < 20:
                            paths.append(item[:1024])
                if key not in {"text", "command", "oldString", "newString", "output"}:
                    visit(child, depth + 1, collect_paths)
        elif isinstance(value, list):
            for child in value[:100]:
                visit(child, depth + 1, collect_paths)

    visit({"error": session.get("error")})
    for message in messages:
        if not isinstance(message, dict) or not isinstance(message.get("type"), str):
            raise AdapterError("response_shape", "Message response does not contain typed events")
        event_type = message["type"][:80]
        types[event_type if event_type in types or len(types) < 16 else "other"] += 1
        visit(message)
        payload = message.get("payload", message)
        if isinstance(payload, dict):
            for block in payload.get("content", []) if isinstance(payload.get("content", []), list) else []:
                if isinstance(block, dict) and block.get("type") == "tool":
                    state = block.get("state") or {}
                    if not isinstance(state, dict):
                        raise AdapterError("response_shape", "Tool state is not an object")
                    state = str(state.get("status", "unknown"))[:40]
                    tools[state if state in tools or len(tools) < 10 else "other"] += 1
    clock = session.get("time") if isinstance(session.get("time"), dict) else {}
    outcome = session.get("outcome") or "unknown"
    busy, idle = clock.get("busy"), clock.get("idle")
    if isinstance(busy, (int, float)) and (not isinstance(idle, (int, float)) or busy > idle):
        outcome = "running"
    return {"success": True, "status": "success", "session_id": session["id"],
            "model": model, "outcome": outcome, "errors": errors,
            "progress": {"message_count": len(messages), "message_types": dict(types),
                         "tools": dict(tools), "time": {k: clock[k] for k in ("updated", "busy", "idle") if k in clock}},
            "artifact_paths": paths}


class OpenCodeAdapter:
    def __init__(self, *, cli=None, state_dir=None, timeout=10, runner=None):
        self.cli = str(cli) if cli else None
        self.state_dir = Path(state_dir or os.environ.get("OPENCODE_STATE_DIR", DEFAULT_STATE_DIR)).resolve()
        self.timeout = _bounded_timeout(timeout)
        self.runner = runner or subprocess.run

    def call_api(self, method, path, payload=None, *, timeout=None):
        mutation = method.upper() not in {"GET", "HEAD", "OPTIONS"}
        command = [self.cli or find_cli_binary(), "api", method.upper(), path]
        if payload is not None:
            command += ["-d", json.dumps(payload, ensure_ascii=False, separators=(",", ":"))]
        try:
            proc = self.runner(command, capture_output=True, text=True, encoding="utf-8",
                               errors="strict", timeout=_bounded_timeout(timeout or self.timeout),
                               shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as exc:
            raise AdapterError("timeout", "CLI timed out; inspect the request/session before any new dispatch.",
                               "unknown" if mutation else "read_failed") from exc
        except OSError as exc:
            raise AdapterError("cli_launch_failed", "Could not launch OpenCode CLI.", "not_started") from exc
        except UnicodeError as exc:
            raise AdapterError("invalid_encoding", "CLI returned invalid UTF-8.", "unknown" if mutation else "read_failed") from exc
        if proc.returncode:
            detail = (proc.stderr or "") + "\n" + (proc.stdout or "")
            auth = bool(re.search(r"\b(401|403|unauthorized|forbidden|authentication required|not authenticated)\b", detail, re.I))
            raise AdapterError("authentication_failed" if auth else "cli_failed",
                               "OpenCode authentication was rejected." if auth else "OpenCode CLI failed; inspect the request/session.",
                               "rejected" if auth else ("unknown" if mutation else "read_failed"))
        try:
            response = json.loads(proc.stdout)
        except (ValueError, TypeError) as exc:
            raise AdapterError("invalid_json", "CLI response was not JSON; verify endpoint/CLI installation.",
                               "unknown" if mutation else "read_failed") from exc
        if not isinstance(response, (dict, list)):
            raise AdapterError("response_shape", "CLI response must be a JSON object or list.",
                               "unknown" if mutation else "read_failed")
        if isinstance(response, dict) and response.get("error"):
            error = _error_summary(response["error"])
            auth = bool(re.search(r"401|403|unauthorized|forbidden", json.dumps(error), re.I))
            raise AdapterError("authentication_failed" if auth else "api_error",
                               "OpenCode authentication was rejected." if auth else "OpenCode API returned an error.",
                               "rejected" if auth else ("unknown" if mutation else "read_failed"))
        return response

    def status(self):
        projects = _unwrap(self.call_api("GET", "/api/project"))
        if not isinstance(projects, list) or any(not isinstance(x, dict) or "id" not in x for x in projects):
            raise AdapterError("response_shape", "Project endpoint returned an unexpected shape", "read_failed")
        return {"success": True, "status": "online", "transport": "authenticated_cli", "project_count": len(projects)}

    def _mutate(self, operation, path, payload, request_id=None):
        fingerprint = hashlib.sha256(json.dumps([operation, path, payload], ensure_ascii=False,
                                               sort_keys=True).encode("utf-8")).hexdigest()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        if request_id is not None:
            if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 200:
                raise ValueError("Request ID must contain 1-200 characters")
            index_path = self.state_dir / ("request-" + hashlib.sha256(request_id.encode("utf-8")).hexdigest() + ".json")
            try:
                with index_path.open("x", encoding="utf-8") as stream:
                    json.dump({"fingerprint": fingerprint}, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
            except FileExistsError:
                try:
                    identical = json.loads(index_path.read_text(encoding="utf-8")).get("fingerprint") == fingerprint
                except (OSError, ValueError):
                    identical = False
                if not identical:
                    raise AdapterError("request_id_conflict", "Request ID already belongs to a different or unreadable request.", "not_started")
        record_path = self.state_dir / (fingerprint + ".json")
        record = {"request_id": request_id or fingerprint[:24], "operation": operation,
                  "fingerprint": fingerprint, "status": "invoking", "outcome": "unknown",
                  "model": payload.get("model"),
                  "created": time.time(), "session_id": path.split("/")[3] if operation == "dispatch" else None}
        try:
            with record_path.open("x", encoding="utf-8") as stream:
                json.dump(record, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            try:
                previous = json.loads(record_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                previous = {"outcome": "unknown", "status": "unreadable_request"}
            return {"success": previous.get("status") == "accepted", "status": "existing_request",
                    "request_id": previous.get("request_id"), "session_id": previous.get("session_id"),
                    "model": previous.get("model"),
                    "outcome": previous.get("outcome", "unknown"), "errors": previous.get("errors", []),
                    "replayed": False, "artifact_paths": [str(record_path)]}
        try:
            response = _unwrap(self.call_api("POST", path, payload))
            if not isinstance(response, dict) or not isinstance(response.get("id"), str):
                raise AdapterError("response_shape", "Mutation response does not contain an ID", "unknown")
            record.update(status="accepted", outcome="accepted")
            if operation == "create-session":
                record["session_id"] = response["id"]
        except AdapterError as exc:
            record.update(status="failed" if exc.outcome in {"rejected", "not_started"} else "unknown",
                          outcome=exc.outcome, errors=[exc.as_dict()])
        record["updated"] = time.time()
        temporary = record_path.with_suffix("." + uuid.uuid4().hex + ".tmp")
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, record_path)
        return {"success": record["status"] == "accepted", "status": "dispatched" if operation == "dispatch" and record["status"] == "accepted" else record["status"],
                "session_id": record["session_id"], "request_id": record["request_id"], "outcome": record["outcome"],
                "model": record.get("model"),
                "errors": record.get("errors", []), "replayed": False, "artifact_paths": [str(record_path)]}

    def create_session(self, title, directory=".", model=None, provider=None, *, request_id=None):
        provider = provider or os.environ.get("OPENCODE_DEFAULT_PROVIDER", DEFAULT_PROVIDER_ID)
        model = model if model is not None else os.environ.get("OPENCODE_DEFAULT_MODEL")
        return self._mutate("create-session", "/api/session", {"title": title,
                            "location": {"directory": str(Path(directory).resolve())},
                            "model": normalize_model(model, provider)}, request_id)

    def dispatch(self, session_id, prompt, *, request_id=None):
        if not prompt.strip():
            raise ValueError("Prompt must not be empty")
        return self._mutate("dispatch", f"/api/session/{quote(session_id, safe='')}/prompt", {"text": prompt}, request_id)

    def session_status(self, session_id, *, timeout=None):
        started = time.monotonic()
        budget = _bounded_timeout(timeout or self.timeout)
        path = f"/api/session/{quote(session_id, safe='')}"
        session = _unwrap(self.call_api("GET", path, timeout=budget))
        if not isinstance(session, dict) or session.get("id") != session_id:
            raise AdapterError("response_shape", "Session endpoint returned a different/missing ID", "read_failed")
        remaining = budget - (time.monotonic() - started)
        if remaining <= 0:
            raise AdapterError("timeout", "Session read exceeded its time budget", "read_failed")
        messages = _unwrap(self.call_api("GET", path + "/message", timeout=remaining))
        if not isinstance(messages, list):
            raise AdapterError("response_shape", "Message endpoint did not return a list", "read_failed")
        return compact_session(session, messages)

    poll = session_status

    def wait(self, session_id, seconds=10, interval=1):
        deadline = time.monotonic() + _bounded_timeout(seconds)
        result = None
        while time.monotonic() < deadline:
            try:
                result = self.session_status(session_id, timeout=deadline - time.monotonic())
            except AdapterError as exc:
                if exc.code != "timeout":
                    raise
                return {**(result or {"success": False, "status": "unknown", "session_id": session_id,
                                      "model": None, "outcome": "unknown", "progress": {}, "artifact_paths": []}),
                        "errors": [exc.as_dict()], "wait_expired": True}
            if result["outcome"] in TERMINAL_OUTCOMES:
                return {**result, "wait_expired": False}
            time.sleep(min(max(float(interval), 0.01), max(0, deadline - time.monotonic())))
        return {**(result or {"success": False, "status": "unknown", "session_id": session_id, "outcome": "unknown"}),
                "wait_expired": True}


def call_api(method, path, payload=None):
    """Compatibility helper; authenticated CLI only, with no fallback/retry."""
    return OpenCodeAdapter().call_api(method, path, payload)


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="subcommand", required=True)
    commands.add_parser("status")
    commands.add_parser("doctor")
    create = commands.add_parser("create-session")
    create.add_argument("--title", required=True)
    create.add_argument("--dir", default=".")
    create.add_argument("--model")
    create.add_argument("--provider")
    create.add_argument("--request-id")
    dispatch = commands.add_parser("dispatch")
    dispatch.add_argument("--session", required=True)
    prompt = dispatch.add_mutually_exclusive_group(required=True)
    prompt.add_argument("--prompt")
    prompt.add_argument("--prompt-file")
    dispatch.add_argument("--request-id")
    for name in ("poll", "session-status", "wait"):
        command = commands.add_parser(name)
        command.add_argument("--session", required=True)
        if name == "wait":
            command.add_argument("--seconds", type=float, default=10)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    adapter = OpenCodeAdapter()
    try:
        if args.subcommand == "doctor":
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from backend.services.agent_environment import doctor
            result = doctor()
        elif args.subcommand == "status":
            result = adapter.status()
        elif args.subcommand == "create-session":
            result = adapter.create_session(args.title, args.dir, args.model, args.provider, request_id=args.request_id)
        elif args.subcommand == "dispatch":
            prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig") if args.prompt_file else args.prompt
            result = adapter.dispatch(args.session, prompt, request_id=args.request_id)
        elif args.subcommand == "wait":
            result = adapter.wait(args.session, args.seconds)
        else:
            result = adapter.session_status(args.session)
    except (AdapterError, ValueError, OSError) as exc:
        error = exc.as_dict() if isinstance(exc, AdapterError) else {"code": "invalid_request", "message": str(exc)[:240], "outcome": "not_started"}
        result = {"success": False, "status": "error", "outcome": error["outcome"], "errors": [error]}
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
