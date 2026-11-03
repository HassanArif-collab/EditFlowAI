#!/usr/bin/env python3
"""Save/verify local production evidence without editing Premiere or replaying jobs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path


def fingerprint(path: str | Path) -> dict:
    source = Path(path).resolve(strict=True)
    if not source.is_file():
        raise ValueError(f"Expected a file: {source}")
    stat = source.stat()
    # Stat fingerprints avoid hashing hours of production footage. They detect
    # normal asset revisions; they are not a content-integrity guarantee.
    return {"path": str(source), "size_bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def script_revision(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def save_checkpoint(output: str | Path, project_path: str, sequence_id: str, script: str,
                    assets: list[str], completed_stages: list[str], request_id: str | None = None,
                    export_job_id: str | None = None, replace: bool = False) -> dict:
    destination = Path(output).resolve()
    if destination.exists() and not replace:
        raise FileExistsError("Checkpoint exists; use --replace only after reviewing the current evidence.")
    if not sequence_id.strip():
        raise ValueError("An exact sequence ID is required.")
    project = fingerprint(project_path)
    if Path(project["path"]).suffix.lower() != ".prproj":
        raise ValueError("project_path must be a saved .prproj file.")
    script_file = fingerprint(script)
    document = {"schema_version": 1, "saved_at": datetime.now(timezone.utc).isoformat(),
        "project_path": project["path"], "sequence_id": sequence_id,
        "script": {**script_file, "revision": script_revision(script)},
        "asset_fingerprints": [fingerprint(value) for value in dict.fromkeys(assets)],
        "fingerprint_kind": "path_size_mtime_ns", "completed_stages": list(dict.fromkeys(completed_stages)),
        "request_id": request_id, "export_job_id": export_job_id,
        "resume_rule": "Verify local fingerprints and read the exact live sequence before resuming. Unknown mutation/export outcomes must not be replayed blindly."}
    # This utility writes evidence only. It cannot mark live mutations or exports
    # successful; completed_stages are the operator's recorded observations.
    destination.parent.mkdir(parents=True, exist_ok=True)
    if replace:
        temporary = destination.with_name(destination.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            with temporary.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(document, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    else:
        with destination.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(document, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return {"success": True, "checkpoint_path": str(destination), "sequence_id": sequence_id,
            "asset_count": len(document["asset_fingerprints"]), "completed_stages": document["completed_stages"]}


def verify_checkpoint(checkpoint: str | Path, max_problems: int = 20) -> dict:
    document = json.loads(Path(checkpoint).read_text(encoding="utf-8-sig"))
    if document.get("schema_version") != 1:
        raise ValueError("Unsupported checkpoint schema.")
    problems = []
    if not Path(document["project_path"]).is_file():
        problems.append({"path": document["project_path"], "reason": "saved Premiere project is missing"})
    script = document["script"]
    for saved in [script, *document.get("asset_fingerprints", [])]:
        try:
            current = fingerprint(saved["path"])
            if any(current[key] != saved[key] for key in ("path", "size_bytes", "mtime_ns")):
                problems.append({"path": saved["path"], "reason": "file fingerprint changed"})
        except (OSError, ValueError) as exc:
            problems.append({"path": saved["path"], "reason": str(exc)})
    try:
        if script_revision(script["path"]) != script["revision"]:
            problems.append({"path": script["path"], "reason": "script revision changed"})
    except UnicodeError as exc:
        problems.append({"path": script["path"], "reason": f"script is not valid UTF-8: {exc}"})
    except OSError:
        pass  # Missing files were reported above.
    limit = max(0, min(100, max_problems))
    return {"success": True, "local_files_unchanged": not problems,
        "project_path": document["project_path"], "sequence_id": document["sequence_id"],
        "completed_stages": document["completed_stages"], "request_id": document.get("request_id"),
        "export_job_id": document.get("export_job_id"), "problem_count": len(problems),
        "problems": problems[:limit], "problems_omitted": max(0, len(problems) - limit),
        "live_sequence_status": "unknown", "next_step": "Run validate-sequence with the recorded project_path and sequence_id before resuming."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("save")
    save.add_argument("--output", required=True)
    save.add_argument("--project-path", required=True)
    save.add_argument("--sequence-id", required=True)
    save.add_argument("--script", required=True)
    save.add_argument("--asset", action="append", default=[])
    save.add_argument("--completed-stage", action="append", default=[])
    save.add_argument("--request-id")
    save.add_argument("--export-job-id")
    save.add_argument("--replace", action="store_true")
    verify = commands.add_parser("verify")
    verify.add_argument("--checkpoint", required=True)
    verify.add_argument("--max-problems", type=int, default=20)
    args = parser.parse_args()
    try:
        if args.command == "save":
            result = save_checkpoint(args.output, args.project_path, args.sequence_id, args.script,
                args.asset, args.completed_stage, args.request_id, args.export_job_id, args.replace)
        else:
            result = verify_checkpoint(args.checkpoint, args.max_problems)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result = {"success": False, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
