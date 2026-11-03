"""Bounded native Premiere inspection, guarded save and evidenced exports.

RPC is injected so this service never imports or starts the MCP server. Native
calls use the existing callModule route and require the exact active target.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

Rpc = Callable[..., dict]
_LOCK = threading.RLock()
_INSTALL_CACHE: dict | None = None
_DIAGNOSIS_PATH = Path(__file__).resolve().parents[2] / "data" / "production" / "export-diagnoses.json"

# ES3 only. In particular, escaped slash classes matter to ExtendScript even
# when a newer JavaScript parser accepts another spelling.
_NATIVE_MODULE = r'''({run:function(o){
    function norm(x){return String(x||'').split('\\').join('/').toLowerCase();}
    function fail(e){return {success:false,status:'failed',error:String(e),dispatched:false};}
    function guard(){
        if(!o.expected_project_path||!o.expected_sequence_id)return 'Exact project and sequence identity required.';
        if(!app.project||norm(app.project.path)!==norm(o.expected_project_path))return 'The open Premiere project changed.';
        if(!app.project.activeSequence||String(app.project.activeSequence.sequenceID)!==String(o.expected_sequence_id))return 'The active sequence changed. Open the exact target first.';
        return '';
    }
    var err=guard();if(err)return fail(err);
    var seq=app.project.activeSequence;
    if(o.action==='snapshot'){
        var state=sequenceReader.readCurrentSequence();
        if(typeof state==='string')state=JSON.parse(state);
        err=guard();if(err)return fail(err);
        if(!state||state.error)return fail(state&&state.error||'Cannot read sequence.');
        return {success:true,project_path:app.project.path,sequence:state,host_version:String(app.version||'unknown')};
    }
    if(o.action==='capabilities'){
        var qePng=false;
        // Do not enable QE, launch AME, change the sequence or capture pixels here.
        try{if(typeof qe!=='undefined'&&qe&&qe.project){var qs=qe.project.getActiveSequence();qePng=!!(qs&&typeof qs.exportFramePNG==='function');}}catch(ignore){}
        return {success:true,host_version:String(app.version||'unknown'),project_path:app.project.path,sequence_id:String(seq.sequenceID),
            direct_export:typeof seq.exportAsMediaDirect==='function',
            ame_api:!!(app.encoder&&typeof app.encoder.encodeSequence==='function'&&typeof app.encoder.startBatch==='function'),
            native_png:{status:(typeof seq.exportFramePNG==='function'||qePng)?'available':'unknown',
                sequence_api:typeof seq.exportFramePNG==='function',qe_api:qePng,verified_capture:false}};
    }
    if(o.action==='capture'){
        var frames=[];
        for(var i=0;i<o.times.length;i++){
            err=guard();if(err)return {success:false,status:'failed',error:err,frames:frames};
            var r=captionsManager.captureSequenceFrame({time:o.times[i],usePlayhead:false,
                expected_project_path:o.expected_project_path,expected_sequence_id:o.expected_sequence_id,strict_target:true});
            if(typeof r==='string')r=JSON.parse(r);
            r=r||{success:false,error:'Empty frame response'};
            r.time=o.times[i];
            if(r.method==='exportFramePNG'&&r.path){
                var dest=o.output_dir+'/frame-'+o.frame_keys[i]+'.png';
                if(new File(r.path).copy(dest))r.path=dest;
                else {r.success=false;r.error='Could not copy native frame into inspection directory.';}
            }
            frames.push(r);
        }
        return {success:true,frames:frames};
    }
    if(o.action==='save'){
        err=guard();if(err)return fail(err);
        var saved;
        try{saved=app.project.save();}catch(e){return {success:false,status:'unknown',outcome_unknown:true,dispatched:true,error:String(e)};}
        // save() is void on some hosts and returns 0 on others. Always return an
        // object, so the bridge does not mistake a native 0 for an empty reply.
        var savedOk=(saved===undefined||saved===0||saved===true);
        return {success:savedOk,status:savedOk?'saved':'unknown',outcome_unknown:!savedOk,dispatched:true,
            save_return_type:typeof saved,save_return_value:saved===undefined?null:String(saved),
            project_path:app.project.path,sequence_id:String(seq.sequenceID)};
    }
    if(o.action==='export'){
        err=guard();if(err)return fail(err);
        var preset=new File(o.preset_path),output=new File(o.output_path);
        if(!preset.exists||!/[.]epr$/i.test(o.preset_path))return fail('An existing .epr preset is required.');
        if(!output.parent.exists||output.exists)return fail('Output parent must exist and output must not already exist.');
        if(o.route==='direct'){
            if(typeof seq.exportAsMediaDirect!=='function')return fail('Direct export API unavailable.');
            var direct;
            try{direct=seq.exportAsMediaDirect(o.output_path,o.preset_path,0);}catch(e){return {success:false,status:'unknown',outcome_unknown:true,dispatched:true,error:String(e)};}
            // Adobe's CEP declarations expose a String; other host versions use
            // a Boolean. Never approve an arbitrary truthy error string.
            var directOk=direct===true||direct==='No Error';
            var directFailure=direct===false||(typeof direct==='string'&&direct!==''&&direct!=='No Error');
            return {success:directOk,status:directFailure?'failed':'unknown',dispatched:true,completed:false,
                native_return_type:typeof direct,native_return:direct===undefined?null:String(direct),
                error:directFailure?String(direct):null,outcome_unknown:!directOk&&!directFailure};
        }
        if(o.route!=='ame')return fail('route must be direct or ame.');
        if(!app.encoder||typeof app.encoder.encodeSequence!=='function')return fail('AME API unavailable.');
        var job;
        try{
            app.encoder.launchEncoder();
            job=app.encoder.encodeSequence(seq,o.output_path,o.preset_path,0,false);
        }catch(e){return {success:false,status:'unknown',dispatched:true,outcome_unknown:true,error:String(e)};}
        var id=(typeof job==='string'||typeof job==='number')?String(job):'';
        var tidy=id.replace(/^\s+|\s+$/g,'');
        var number=Number(tidy);
        if(!tidy||/(error|exception|failed)/i.test(tidy)||/^(false|true|undefined|null)(\b|[:_\s])/i.test(tidy)||
            (isFinite(number)&&number<=0)||(typeof job==='number'&&!isFinite(job)))
            return {success:false,status:'failed',dispatched:true,error:'AME returned no valid job ID.',native_return:id};
        try{app.encoder.startBatch();}catch(e){return {success:false,status:'queued',queued:true,completed:false,
            job_id:id,dispatched:true,error:'Job queued but startBatch failed: '+String(e)};}
        return {success:true,status:'queued',queued:true,completed:false,job_id:id,dispatched:true};
    }
    return fail('Unknown production operation.');
}})'''


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _failure(error: Any, status: str = "failed", **extra) -> dict:
    return {"success": False, "status": status, "error": str(error), **extra}


def _target(args: dict) -> dict:
    project = str(args.get("expected_project_path") or args.get("project_path") or "").strip()
    sequence = str(args.get("sequence_id") or args.get("expected_sequence_id") or "").strip()
    if not project or not sequence:
        raise ValueError("expected_project_path and sequence_id are required.")
    if not Path(project).is_absolute() or Path(project).suffix.lower() != ".prproj":
        raise ValueError("expected_project_path must be an absolute .prproj path.")
    return {"expected_project_path": project.replace("\\", "/"), "expected_sequence_id": sequence}


def _native(rpc: Rpc, target: dict, action: str, *, timeout: int = 30,
            request_id: str | None = None, **payload) -> dict:
    try:
        rpc_options = {"queue_if_offline": False, "timeout": timeout}
        if request_id:
            rpc_options["request_id"] = request_id
        response = rpc("callModule", {"module": _NATIVE_MODULE, "fn": "run", **target,
                       "action": action, **payload}, **rpc_options)
    except Exception as exc:
        return _failure(exc, "unknown", outcome_unknown=True, transport_failure=True)
    if not isinstance(response, dict):
        return _failure("Unstructured Premiere response.", "unknown", outcome_unknown=True)
    if response.get("cached") or response.get("queued") or response.get("offline"):
        return _failure("A live connected Premiere response is required.", "unknown", outcome_unknown=True)
    if response.get("outcome_unknown") or response.get("timeout") or (
        response.get("success") is False and "result" not in response and
        any(word in str(response.get("error", "")).lower() for word in ("timeout", "timed out", "disconnected"))
    ):
        return _failure(response.get("error") or "Native outcome is unknown.", "unknown", outcome_unknown=True)
    data = response.get("result", response)
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            data = None
    if not isinstance(data, dict):
        return _failure(response.get("error") or "Native outcome is unknown.", "unknown", outcome_unknown=True)
    if response.get("success") is False and data is not response:
        # Target guard failures are definite no-ops. Transport timeouts are not.
        if data.get("dispatched") is False or "changed" in str(data.get("error", "")).lower():
            return data
        if data.get("status") not in {"queued", "failed"}:
            return _failure(response.get("error") or data.get("error") or "Native outcome is unknown.",
                            "unknown", outcome_unknown=True)
    if not data.get("success") and "status" not in data:
        error = str(data.get("error") or "Native outcome is unknown.")
        if "changed" in error.lower() or data.get("dispatched") is False:
            return _failure(error, dispatched=False)
        return _failure(error, "unknown", outcome_unknown=True)
    return data


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _json_file(path: Path, default: dict | None = None) -> dict:
    if not path.exists():
        return dict(default or {})
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid manifest: {path}")
    return data


def _review_states() -> dict:
    return {"picture_review": {"status": "unknown", "reason": "Captured pixels require visual review."},
            "speech_review": {"status": "unknown", "reason": "No listening review was performed."},
            "export_review": {"status": "unknown", "reason": "No completed export has been reviewed."}}


def capture_plan(sequence: dict, times: list | None = None) -> list[float]:
    """Keep every midpoint, cut ending and both sides of overlay boundaries."""
    duration = float(sequence.get("duration") or 0)
    fps = float(sequence.get("fps") or 25)
    if not math.isfinite(duration) or duration <= 0 or not math.isfinite(fps) or fps <= 0:
        raise ValueError("Sequence duration and frame rate must be finite and positive.")
    step = 1 / fps
    last = max(0.0, duration - step)
    points = [0.0, last]
    if times:
        for value in times:
            value = float(value)
            if not math.isfinite(value) or value < 0 or value >= duration:
                raise ValueError("Capture times must be finite, nonnegative and before the sequence end.")
            points.append(value)
    else:
        for index, track in enumerate(sequence.get("videoTracks", [])):
            for clip in track.get("clips", []):
                start, end = float(clip["startTime"]), float(clip["endTime"])
                if not math.isfinite(start) or not math.isfinite(end) or end <= start:
                    raise ValueError("Invalid clip interval in sequence snapshot.")
                points.extend([(start + end) / 2, max(start, end - step)])
                if index > 0:
                    points.extend([max(0, start - step), start, max(start, end - step), end])
    # Microsecond identity avoids a wide tolerance that used to merge short
    # overlays away. Keep the true final-frame sample even near another point.
    return sorted({round(min(last, max(0.0, point)), 6) for point in points})


def _contact_sheet(frames: list[dict], output: Path) -> tuple[int, str | None, list[dict]]:
    from PIL import Image, ImageDraw
    tiles, problems = [], []
    for frame in frames:
        if frame.get("success") is not True or frame.get("method") != "exportFramePNG":
            continue
        path = Path(frame.get("path") or "")
        try:
            with Image.open(path) as source:
                if source.format != "PNG":
                    raise ValueError("Native frame is not a PNG.")
                tile = source.convert("RGB")
                tile.thumbnail((216, 384))
                tiles.append((tile.copy(), float(frame["time"])))
        except (OSError, ValueError, KeyError) as exc:
            problems.append({"time": frame.get("time"), "error": str(exc)})
    if not tiles:
        (output / "native-contact.jpg").unlink(missing_ok=True)
        return 0, None, problems
    sheet = Image.new("RGB", (216 * 4, 412 * math.ceil(len(tiles) / 4)), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for index, (tile, time) in enumerate(tiles):
        x, y = index % 4 * 216, index // 4 * 412
        sheet.paste(tile, (x, y))
        draw.text((x + 5, y + 386), f"{time:.3f}s", fill="white")
    destination = output / "native-contact.jpg"
    sheet.save(destination)
    return len(tiles), str(destination), problems


def inspect_sequence(args: dict, rpc: Rpc) -> dict:
    """Capture one bounded page. next_cursor resumes against the same snapshot."""
    try:
        target = _target(args)
        output = Path(args.get("output_dir") or args.get("output") or "")
        if not str(args.get("output_dir") or args.get("output") or "") or not output.is_absolute():
            raise ValueError("output_dir must be absolute.")
        limit = int(args.get("max_frames", 24))
        cursor = int(args.get("cursor", 0))
        if not 1 <= limit <= 24 or cursor < 0:
            raise ValueError("max_frames must be 1..24 and cursor must be nonnegative.")
        snapshot = _native(rpc, target, "snapshot")
        if not snapshot.get("success"):
            return snapshot
        sequence = snapshot["sequence"]
        points = capture_plan(sequence, args.get("times"))
        # Include the final frame even when the caller requests a one-frame page.
        # All other points remain in the saved plan for explicit continuation.
        if len(points) > limit:
            points = [points[-1], *points[:-1]]
        identity = hashlib.sha256(json.dumps({"target": target, "sequence": sequence, "points": points},
                                            sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        report_path = output / "inspection.json"
        previous = _json_file(report_path) if cursor else {}
        if cursor and (previous.get("snapshot_id") != identity or previous.get("next_cursor") != cursor):
            return _failure("Inspection snapshot or cursor changed; start a new inspection directory.")
        if cursor >= len(points):
            return _failure("cursor is beyond the capture plan.")
        output.mkdir(parents=True, exist_ok=True)
        page = points[cursor:cursor + limit]
        result = _native(rpc, target, "capture", timeout=90, output_dir=output.as_posix(), times=page,
                         frame_keys=[f"{index:06d}" for index in range(cursor, cursor + len(page))])
        page_frames = result.get("frames", [])
        frames = previous.get("frames", []) + page_frames
        captured = len(page_frames)
        next_index = cursor + captured
        next_cursor = next_index if next_index < len(points) else None
        native_count, sheet, problems = _contact_sheet(frames, output)
        required = len(points)
        evidence_complete = next_cursor is None and native_count == required and not problems
        report = {"success": bool(result.get("success")), "status": "captured" if evidence_complete else "incomplete",
                  **target, "sequence_id": target["expected_sequence_id"], "snapshot_id": identity,
                  "sequence": sequence, "frames": frames, "sample_times": points,
                  "sampled_times": [frame.get("time") for frame in frames], "unsampled_times": points[next_index:],
                  "next_cursor": next_cursor, "total_samples": required, "page_frames": captured,
                  "native_frames": native_count, "contact_sheet": sheet, "report": str(report_path),
                  "unknown_native_times": [frame.get("time") for frame in frames
                                           if frame.get("success") is not True or frame.get("method") != "exportFramePNG"],
                  "capture_status": "complete" if evidence_complete else "incomplete",
                  "capture_problems": problems, **_review_states()}
        if not result.get("success"):
            report["error"] = result.get("error", "Native capture did not finish.")
            if result.get("outcome_unknown"):
                report["outcome_unknown"] = True
        report["picture_review"]["evidence_status"] = "complete" if evidence_complete else "incomplete"
        _write_json(report_path, report)
        return report
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return _failure(exc)


def save_project(args: dict, rpc: Rpc) -> dict:
    """Save exactly once; an unknown native/transport outcome must be inspected."""
    try:
        target = _target(args)
    except (ValueError, TypeError) as exc:
        return _failure(exc)
    request_id = str(args.get("request_id") or uuid.uuid4())
    result = _native(rpc, target, "save", timeout=60, request_id=request_id)
    return {**result, "project_path": target["expected_project_path"],
            "sequence_id": target["expected_sequence_id"], "retry_safe": False,
            "request_id": request_id,
            "next_step": "Inspect the saved project before retrying." if not result.get("success") else None}


def _detect_ame() -> dict:
    """Bounded installed-app checks; absence of evidence is not evidence of absence."""
    candidates: set[str] = set()
    if os.name == "nt":
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Adobe Media Encoder.exe"
                    try:
                        with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ | view) as key:
                            candidates.add(str(winreg.QueryValueEx(key, "")[0]).strip('"'))
                    except OSError:
                        pass
                    key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
                    try:
                        with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ | view) as uninstall:
                            for index in range(winreg.QueryInfoKey(uninstall)[0]):
                                with winreg.OpenKey(uninstall, winreg.EnumKey(uninstall, index)) as entry:
                                    try:
                                        name = str(winreg.QueryValueEx(entry, "DisplayName")[0])
                                        if "adobe media encoder" in name.lower():
                                            location = str(winreg.QueryValueEx(entry, "InstallLocation")[0])
                                            candidates.add(str(Path(location) / "Adobe Media Encoder.exe"))
                                    except OSError:
                                        pass
                    except OSError:
                        pass
        except ImportError:
            pass
    for base in {os.environ.get("ProgramFiles", "C:/Program Files"), os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")}:
        adobe = Path(base) / "Adobe"
        if adobe.is_dir():
            candidates.update(str(path) for path in adobe.glob("Adobe Media Encoder*/Adobe Media Encoder.exe"))
    on_path = shutil.which("Adobe Media Encoder.exe")
    if on_path:
        candidates.add(on_path)
    detected = sorted(path for path in candidates if Path(path).is_file())
    return {"status": "detected" if detected else "not_detected", "paths": detected,
            "detection_scope": "Windows app paths, uninstall registry, PATH and standard Adobe install directories."}


def production_capabilities(args: dict | None = None, rpc: Rpc | None = None) -> dict:
    """Read-only installation flags and optional guarded native API probe."""
    global _INSTALL_CACHE
    with _LOCK:
        cached = _INSTALL_CACHE is not None
        if _INSTALL_CACHE is None or (args or {}).get("refresh"):
            _INSTALL_CACHE = {"ame_installation": _detect_ame(), "checked_at": _now()}
            cached = False
        result = {"success": True, **_INSTALL_CACHE, "installation_cached": cached,
                  "native_png": {"status": "unknown", "verified_capture": False}}
    if rpc is not None:
        try:
            native = _native(rpc, _target(args or {}), "capabilities")
            result["native"] = native
            if native.get("success"):
                result["native_png"] = native.get("native_png", result["native_png"])
        except ValueError as exc:
            result["native"] = _failure(exc)
    return result


def _tool_paths() -> tuple[str, str]:
    from backend.config import get_settings
    settings = get_settings()
    return settings.FFPROBE_PATH, settings.FFMPEG_PATH


def verify_export_file(output: Path, expected_duration: float | None = None) -> dict:
    """Probe and fully decode actual media; this does not sign off content/speech."""
    if not output.is_file() or output.stat().st_size <= 0:
        return {"status": "unknown", "reason": "No nonempty completed output file exists."}
    try:
        before = output.stat()
        ffprobe, ffmpeg = _tool_paths()
        probe = subprocess.run([ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(output)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        if probe.returncode:
            return {"status": "failed", "reason": "ffprobe rejected output.", "error": probe.stderr[-1500:]}
        data = json.loads(probe.stdout)
        video = [stream for stream in data.get("streams", []) if stream.get("codec_type") == "video"]
        duration = float(data.get("format", {}).get("duration", 0))
        if not video or not math.isfinite(duration) or duration <= 0:
            return {"status": "failed", "reason": "Output has no positive-duration video stream."}
        if expected_duration and abs(duration - expected_duration) > max(0.25, expected_duration * 0.01):
            return {"status": "failed", "reason": "Output duration differs from the target sequence.",
                    "duration_seconds": duration, "expected_duration_seconds": expected_duration}
        decode = subprocess.run([ffmpeg, "-v", "error", "-xerror", "-i", str(output), "-map", "0:v:0", "-map", "0:a?",
                                 "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
        if decode.returncode or decode.stderr.strip():
            return {"status": "failed", "reason": "Output did not fully decode cleanly.", "error": decode.stderr[-1500:]}
        after = output.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            return {"status": "unknown", "reason": "Output changed during verification; encoder may still be writing."}
        return {"status": "passed", "ffprobe": "passed", "decode": "passed", "duration_seconds": duration,
                "size_bytes": after.st_size, "mtime_ns": after.st_mtime_ns,
                "video_codec": video[0].get("codec_name"),
                "audio_streams": sum(stream.get("codec_type") == "audio" for stream in data.get("streams", []))}
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return {"status": "unknown", "reason": str(exc)}


def _export_result(manifest: dict, path: Path, *, reused: bool = False) -> dict:
    return {**manifest, "success": manifest["status"] in {"queued", "completed"},
            "queued": manifest["status"] == "queued", "completed": manifest["status"] == "completed",
            "outcome_unknown": manifest["status"] == "unknown",
            "manifest_path": str(path), "existing_job": reused}


def _reconcile_file(manifest: dict, verification: dict) -> None:
    fingerprint = {key: verification.get(key) for key in ("size_bytes", "mtime_ns")}
    previous = manifest.get("completed_file_fingerprint")
    if previous and verification.get("status") == "passed" and previous != fingerprint:
        verification = {"status": "unknown", "reason": "Output identity changed after recorded completion.",
                        "current_verification": verification}
    manifest["file_verification"] = verification
    if manifest.get("status") == "failed":
        return
    if verification["status"] == "passed":
        manifest["status"] = "completed"
        if all(value is not None for value in fingerprint.values()):
            manifest["completed_file_fingerprint"] = fingerprint
    elif manifest.get("status") == "completed":
        manifest["status"] = "failed" if verification["status"] == "failed" else "unknown"


def export_sequence(args: dict, rpc: Rpc) -> dict:
    """Dispatch once and persist identity before RPC. Repeated calls verify only."""
    try:
        target = _target(args)
        output = Path(str(args.get("output_path") or ""))
        preset = Path(str(args.get("preset_path") or args.get("preset") or ""))
        route = args.get("route", "ame")
        if not output.is_absolute() or not output.suffix or not output.parent.is_dir():
            raise ValueError("output_path must be an absolute filename in an existing directory.")
        if not preset.is_absolute() or preset.suffix.lower() != ".epr" or not preset.is_file():
            raise ValueError("preset_path must name an existing absolute .epr file.")
        if route not in {"direct", "ame", "verify"}:
            raise ValueError("route must be direct, ame or verify.")
        preset_hash = hashlib.sha256(preset.read_bytes()).hexdigest()
        identity = {**target, "output_path": str(output.resolve()), "preset_path": str(preset.resolve()),
                    "preset_sha256": preset_hash, "route": route}
        job_key = hashlib.sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        # One ledger per output blocks conflicting exports as well as duplicates.
        manifest_path = output.with_name(output.name + ".editflow-export.json")
        with _LOCK:
            existing = _json_file(manifest_path)
            if existing:
                verify_identity = all(existing.get(key) == value for key, value in identity.items() if key != "route")
                if (route == "verify" and not verify_identity) or (route != "verify" and existing.get("job_key") != job_key):
                    return _failure("This output already belongs to another recorded export. Choose a new output path.",
                                    manifest_path=str(manifest_path))
                # Reconciliation still requires the exact target to remain active.
                live = _native(rpc, target, "capabilities")
                if not live.get("success"):
                    return live
                verification = verify_export_file(output, existing.get("expected_duration_seconds"))
                _reconcile_file(existing, verification)
                existing["checked_at"] = _now()
                # A failed native request remains failed even if an unrelated or
                # partial file happens to decode. Unknown/queued dispatches can be
                # reconciled by their recorded new output file.
                _write_json(manifest_path, existing)
                return _export_result(existing, manifest_path, reused=True)
            if route == "verify":
                return _failure("No recorded export exists for this output; no native export was dispatched.")
            if output.exists():
                return _failure("Output already exists without a matching export manifest. Choose a new output path.")
            capabilities = production_capabilities({**args, **target}, rpc)
            native = capabilities.get("native", {})
            if not native.get("success"):
                return _failure(native.get("error", "Native capability preflight failed."))
            if route == "ame" and (not native.get("ame_api") or capabilities["ame_installation"]["status"] != "detected"):
                return _failure("AME installation/API was not detected. Inspect installation before queueing.",
                                capabilities=capabilities)
            if route == "direct" and not native.get("direct_export"):
                return _failure("Direct export API unavailable.", capabilities=capabilities)
            diagnosis_path = _DIAGNOSIS_PATH
            diagnoses = _json_file(diagnosis_path)
            diagnosis_key = hashlib.sha256((str(native.get("host_version")) + "|" + preset_hash).encode()).hexdigest()
            if route == "direct" and diagnosis_key in diagnoses:
                return _failure("Direct export previously returned Unknown Error for this host version/preset. No retry dispatched.",
                                diagnosis=diagnoses[diagnosis_key], capabilities=capabilities)
            snapshot = _native(rpc, target, "snapshot")
            if not snapshot.get("success"):
                return snapshot
            manifest = {"schema_version": 1, "job_key": job_key, "request_id": str(uuid.uuid4()), **identity,
                        "status": "unknown", "created_at": _now(), "host_version": native.get("host_version"),
                        "expected_duration_seconds": snapshot["sequence"].get("duration"),
                        "dispatch_started": True, "output_before_dispatch": {"exists": False},
                        "retry_safe": False, **_review_states()}
            if args.get("request_id"):
                manifest["request_id"] = str(args["request_id"])
            # Reserve atomically across processes before dispatch. A crashed or
            # timed-out request remains unknown; do not automatically send it twice.
            with manifest_path.open("x", encoding="utf-8") as stream:
                json.dump(manifest, stream, ensure_ascii=False, indent=2)
            result = _native(rpc, target, "export", timeout=1800 if route == "direct" else 60,
                             request_id=manifest["request_id"],
                             output_path=output.as_posix(), preset_path=preset.as_posix(), route=route)
            manifest["native_result"] = result
            manifest["status"] = result.get("status", "unknown")
            if manifest["status"] not in {"queued", "failed", "unknown"}:
                manifest["status"] = "unknown"
            if result.get("job_id"):
                manifest["job_id"] = result["job_id"]
            if result.get("error"):
                manifest["error"] = result["error"]
            error_text = str(result.get("error") or result.get("native_return") or "")
            if route == "direct" and "unknown error" in error_text.lower():
                diagnoses[diagnosis_key] = {"host_version": native.get("host_version"), "preset_path": str(preset),
                                           "preset_sha256": preset_hash, "error": error_text, "recorded_at": _now()}
                _write_json(diagnosis_path, diagnoses)
            verification = verify_export_file(output, manifest.get("expected_duration_seconds"))
            _reconcile_file(manifest, verification)
            manifest["checked_at"] = _now()
            _write_json(manifest_path, manifest)
            return _export_result(manifest, manifest_path)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return _failure(exc)
