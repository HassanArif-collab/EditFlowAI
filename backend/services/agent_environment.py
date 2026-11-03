"""Cache installation facts for agent tooling; never cache live project state."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import threading
import time

from scripts.opencode_dispatch import AdapterError, find_cli_binary, normalize_model

_CACHE = {}
_LOCK = threading.Lock()
_REPO_ROOT = Path(__file__).resolve().parents[2]
CACHE_PATH = _REPO_ROOT / "data/production/agent_environment_cache.json"
_HELPERS = ("scripts/opencode_dispatch.py", "scripts/editflow_cli.py",
            "backend/services/edit_preparation.py", "backend/services/premiere_production.py")


def _helper_versions():
    versions = {}
    for name in _HELPERS:
        try:
            content = (_REPO_ROOT / name).read_bytes()
            versions[name] = {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
        except OSError:
            versions[name] = {"sha256": None, "available": False}
    return versions


def _read_persistent_cache(identity):
    try:
        cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        if (not isinstance(cached, dict) or cached.get("schema") != 1 or cached.get("identity") != identity
                or not isinstance(cached.get("version"), str) or not cached["version"].strip()
                or len(cached["version"]) > 120 or type(cached.get("checked_at")) not in (int, float)):
            return None
        return {"version": cached["version"], "checked_at": cached["checked_at"], "errors": []}
    except (OSError, ValueError, TypeError):
        return None


def _write_persistent_cache(identity, probe):
    temporary = None
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix=".agent_environment-",
                                         suffix=".tmp", dir=CACHE_PATH.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump({"schema": 1, "identity": identity, "version": probe["version"],
                       "checked_at": probe["checked_at"]}, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, CACHE_PATH)
    except OSError:
        # A read-only cache directory must not prevent installation inspection.
        pass
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def doctor(*, refresh=False):
    """Return cached CLI/version/default-model capabilities, with no live RPC.

    The persistent cache contains installation facts only. Its identity includes
    the resolved CLI stat, normalized defaults and Python executable/version.
    Helper hashes are refreshed on every call, independently of the version cache.
    """
    model = os.environ.get("OPENCODE_DEFAULT_MODEL")
    provider = os.environ.get("OPENCODE_DEFAULT_PROVIDER", "opencode")
    try:
        defaults = normalize_model(model, provider)
        cli = str(Path(find_cli_binary()).resolve())
        stat = Path(cli).stat()
    except (AdapterError, OSError, ValueError) as exc:
        return {"success": False, "cached": False, "installation": {"cli_path": None, "version": None},
                "helper_versions": _helper_versions(),
                "errors": [{"code": getattr(exc, "code", "configuration_error"), "message": str(exc)[:240]}]}
    runtime = {"python": str(Path(sys.executable).resolve()), "python_version": platform.python_version()}
    identity = {"cli": cli, "mtime_ns": stat.st_mtime_ns, "ctime_ns": stat.st_ctime_ns, "size": stat.st_size,
                "provider": defaults["providerID"], "model": defaults["id"], "runtime": runtime}
    key = json.dumps(identity, sort_keys=True)
    with _LOCK:
        probe = None if refresh else deepcopy(_CACHE.get(key)) or _read_persistent_cache(identity)
        reused = probe is not None
        if probe is None:
            probe = {"version": None, "checked_at": time.time(), "errors": []}
            try:
                proc = subprocess.run([cli, "--version"], capture_output=True, text=True, encoding="utf-8",
                                      errors="strict", timeout=5, shell=False,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if proc.returncode or not proc.stdout.strip():
                    probe["errors"].append({"code": "version_probe_failed", "message": "CLI version probe failed"})
                else:
                    probe["version"] = proc.stdout.strip()[:120]
            except (OSError, subprocess.TimeoutExpired, UnicodeError):
                probe["errors"].append({"code": "version_probe_failed", "message": "CLI version probe failed"})
            if not probe["errors"]:
                _write_persistent_cache(identity, probe)
        _CACHE.clear()
        _CACHE[key] = deepcopy(probe)
        result = {"success": not probe["errors"], "cached": reused, "checked_at": probe["checked_at"],
                  "installation": {"cli_path": cli, "version": probe["version"]},
                  "runtime": runtime,
                  "defaults": {"provider": defaults["providerID"], "model": defaults["id"]},
                  "capabilities": {"transport": "authenticated_cli", "session_status": True,
                                   "bounded_wait": True, "max_wait_seconds": 30,
                                   "durable_dispatch": True, "mutation_retries": False},
                  "helper_versions": _helper_versions(),
                  "errors": probe["errors"]}
        return result


def clear_cache():
    with _LOCK:
        _CACHE.clear()
