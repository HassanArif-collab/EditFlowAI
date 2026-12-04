"""EditFlow AI — Captions routes (words → cues → SRT + audio transcription).

Endpoints (all under ``/api/captions``):

  POST /cues                words → grouped cues (standalone or post-cut remap)
  POST /srt                 cues → SRT text + a file under data/output/captions/
  GET  /presets             style presets for the panel's picker
  POST /transcribe-mixdown  uploaded WAV → word-level timestamps
  POST /overlay            cues → animated transparent ProRes .mov
  POST /preview             first seconds of the overlay + preview frames

The SRT this produces is what ``captions_manager.jsx`` imports via
project.importFiles + sequence.createCaptionTrack. Words may come from any
existing source (Scribe exact times, Whisper, Review editor) — transcribe
once, use for cuts and captions.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import sqlite3
from pathlib import Path
import subprocess
import uuid
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from ..services.subtitles.cue_builder import (
    CueOpts,
    build_cues,
    remap_kept_words_to_output,
)
from ..services.subtitles.animated_overlay import OverlayStyle, render_overlay
from ..services.subtitles.caption_store import CaptionProjectStore
from ..services.subtitles.look_library import CaptionLookLibrary
from ..services.subtitles.presets import load_presets
from ..services.subtitles.srt_export import cues_to_srt
from ..services.subtitles.word_sanitizer import sanitize_words
from ..services.whisper_service import whisper_service
from ..utils.error_helpers import check_and_prune_disk_space, clean_system_error
from ..utils.progress import ProgressReporter
from ..utils.subprocess_utils import run_silent
from .whisper_admin import is_model_installed

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/captions", tags=["captions"])
colors_router = APIRouter(prefix="/colors", tags=["colors"])


class CuesReq(BaseModel):
    words: Optional[list[dict]] = None
    source: Optional[str] = "standalone"        # "standalone" | "final_cut"
    opts: Optional[dict[str, Any]] = None       # CueOpts overrides


@router.post("/cues")
async def cues(req: CuesReq):
    if not req.words:
        raise HTTPException(status_code=400, detail="Pass words.")
    words = req.words

    if (req.source or "standalone") == "final_cut":
        words = remap_kept_words_to_output(words)

    try:
        opts = CueOpts(**(req.opts or {}))
    except TypeError as exc:
        raise HTTPException(status_code=400, detail=f"Bad cue option: {exc}") from exc

    built = build_cues(words, opts)
    return {
        "cues": built,
        "summary": {
            "cues": len(built),
            "words": len(words),
            "duration": round(built[-1]["end"] - built[0]["start"], 2) if built else 0.0,
        },
    }


@router.get("/presets")
async def presets():
    """Style presets for the panel's picker (built-ins; graphic imports later)."""
    return {"presets": load_presets()}


def _look_library() -> CaptionLookLibrary:
    from ..config import get_settings

    return CaptionLookLibrary(get_settings().DATA_DIR / "caption_looks.sqlite3")


def _caption_store() -> CaptionProjectStore:
    from ..config import get_settings

    return CaptionProjectStore(get_settings().DATA_DIR / "caption_projects.sqlite3")


def _look_operation(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (sqlite3.Error, OSError) as exc:
        logger.exception("Caption look storage failed")
        raise HTTPException(status_code=503, detail="Can't access the caption look library. Check EditFlow's data folder and try again.") from exc


class CaptionLookImport(BaseModel):
    looks: list[dict[str, Any]] = Field(max_length=1000)
    restore: bool = False


class CaptionLookDelete(BaseModel):
    id: str = Field(min_length=1, max_length=85)


@router.get("/looks")
def caption_looks():
    return {"looks": _look_operation(_look_library().list)}


@router.post("/looks")
def save_caption_look(look: dict[str, Any]):
    return {"look": _look_operation(_look_library().save, look)}


@router.put("/looks/{look_id}")
def update_caption_look(look_id: str, look: dict[str, Any]):
    try:
        return {"look": _look_operation(_look_library().update, look_id, look)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Caption look not found.") from exc


@router.post("/looks/import")
def import_caption_looks(req: CaptionLookImport):
    return _look_operation(_look_library().import_legacy, req.looks, restore=req.restore)


@router.post("/looks/delete")
def delete_caption_look(req: CaptionLookDelete):
    if not _look_operation(_look_library().delete, req.id):
        raise HTTPException(status_code=404, detail="Caption look not found.")
    return {"deleted": req.id}


# ── Per-sequence durable caption state & rendered overlay sidecars ────

class SequenceStateSaveReq(BaseModel):
    sequence_id: str = Field(min_length=1, max_length=200)
    project_path: str = ""
    sequence_name: str = ""
    words: list[dict[str, Any]] = Field(default_factory=list)
    settings: dict[str, Any] = Field(default_factory=dict)
    chapters: list[dict[str, Any]] = Field(default_factory=list)
    audio_url: str = ""
    audio_range_in: float = 0.0
    source_name: str = ""
    preset_name: str = ""
    overlay_path: str = ""
    t_start: float = 0.0
    duration: float = 0.0


class SequenceStateResolveReq(BaseModel):
    sequence_id: str = ""
    project_path: str = ""
    sequence_name: str = ""
    overlay_clips: list[dict[str, Any]] = Field(default_factory=list)
    playhead: float = 0.0
    preferred_overlay_path: str = ""


class RenderSnapshotReq(BaseModel):
    overlay_path: str = Field(min_length=1, max_length=1000)
    sequence_id: str = ""
    project_path: str = ""
    sequence_name: str = ""
    words: list[dict[str, Any]] = Field(default_factory=list)
    settings: dict[str, Any] = Field(default_factory=dict)
    chapters: list[dict[str, Any]] = Field(default_factory=list)
    audio_url: str = ""
    audio_range_in: float = 0.0
    source_name: str = ""
    preset_name: str = ""
    t_start: float = 0.0
    duration: float = 0.0


@router.put("/sequence-state")
def save_sequence_caption_state(req: SequenceStateSaveReq):
    try:
        return _caption_store().save_sequence_state(
            sequence_id=req.sequence_id,
            project_path=req.project_path,
            sequence_name=req.sequence_name,
            state=req.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (sqlite3.Error, OSError) as exc:
        logger.exception("Failed saving sequence caption state")
        raise HTTPException(status_code=503, detail="Could not save sequence caption state.") from exc


@router.post("/sequence-state/resolve")
def resolve_sequence_caption_state(req: SequenceStateResolveReq):
    try:
        return _caption_store().resolve_sequence_state(
            sequence_id=req.sequence_id,
            project_path=req.project_path,
            sequence_name=req.sequence_name,
            overlay_clips=req.overlay_clips,
            playhead=req.playhead,
            preferred_overlay_path=req.preferred_overlay_path,
        )
    except (sqlite3.Error, OSError) as exc:
        logger.exception("Failed resolving sequence caption state")
        raise HTTPException(status_code=503, detail="Could not load saved sequence captions.") from exc


@router.post("/render-snapshot")
def save_caption_render_snapshot(req: RenderSnapshotReq):
    try:
        return _caption_store().save_render_snapshot(
            overlay_path=req.overlay_path,
            sequence_id=req.sequence_id,
            project_path=req.project_path,
            sequence_name=req.sequence_name,
            state=req.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (sqlite3.Error, OSError) as exc:
        logger.exception("Failed saving caption render snapshot")
        raise HTTPException(status_code=503, detail="Could not save caption render snapshot.") from exc


class SrtReq(BaseModel):
    cues: list[dict]
    name: Optional[str] = None


@router.post("/srt")
async def srt(req: SrtReq):
    text = cues_to_srt(req.cues)
    if not text:
        raise HTTPException(status_code=400, detail="No non-empty cues to export.")
    srt_path = ""
    try:
        from ..config import get_settings
        out_dir = get_settings().DATA_DIR / "output" / "captions"
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = (req.name or f"captions-{uuid.uuid4().hex[:8]}").rsplit(".", 1)[0]
        # Keep the file inside out_dir even if name contains separators.
        stem = stem.replace("/", "_").replace("\\", "_")
        path = out_dir / f"{stem}.srt"
        path.write_text(text, encoding="utf-8")
        srt_path = str(path)
    except Exception as exc:  # noqa: BLE001
        logger.warning("captions.srt: file write failed: %s", exc)
    return {"srt": text, "srt_path": srt_path}


def _whisperx_model_size(active_model: str) -> str:
    """Map a full model name (e.g. 'Systran/faster-whisper-large-v3') to the
    plain size string WhisperX loads ('large-v3')."""
    name = active_model or "large-v3"
    if "faster-whisper-" in name:
        name = name.split("faster-whisper-")[-1]
    return name


@router.post("/transcribe-mixdown")
async def transcribe_mixdown(
    file: UploadFile = File(...),
    client_id: Optional[str] = Form(None),
    sequence_name: Optional[str] = Form(None),
    in_seconds: float = Form(0.0),
    out_seconds: float = Form(0.0),
    language: Optional[str] = Form(None),
    force: bool = Form(False),
    engine: str = Form("auto"),
):
    """Receive a WAV (sequence audio export) from the panel, transcribe it.

    Returns word-level timestamps for cue grouping + caption import.
    Returns 409 with body {error: "no_model", ...} if no Whisper model is
    installed — the frontend uses this signal to pop the Whisper download UI.
    """
    from ..config import get_settings

    try:
        # 1. Read the uploaded file bytes and compute a content-addressed hash.
        content = await file.read()
        await file.close()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded audio file is empty (0 bytes).")
        file_content_hash = hashlib.sha256(content).hexdigest()[:16]

        # 2. Resolve the active model + compute a deterministic fingerprint
        #    incorporating the file content hash. Different files will never
        #    share a fingerprint or return each other's cached transcripts.
        active_model = whisper_service.get_active_model_name()
        lang_key = (language or "auto").strip().lower()
        seq_key = (
            f"{sequence_name}|{in_seconds}|{out_seconds}"
            if sequence_name
            else (file.filename or "upload").strip()
        )
        fingerprint = whisper_service.compute_fingerprint(
            content_or_hash=file_content_hash,
            sequence_key=seq_key,
            model_name=active_model,
            language=lang_key,
            engine=engine,
        )

        # 3. Persist the uploaded media under data/media_cache/mixdowns/ with its true extension.
        mixdowns_dir = get_settings().DATA_DIR / "media_cache" / "mixdowns"
        mixdowns_dir.mkdir(parents=True, exist_ok=True)
        check_and_prune_disk_space(mixdowns_dir, min_mb=50, auto_prune=True, prune_pattern="*.wav", keep_count=10)
        ext = (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
        file_ext = f".{ext}" if ext else ".wav"
        wav_path = mixdowns_dir / f"{fingerprint}{file_ext}"
        wav_path.write_bytes(content)
        # 2b. If the upload itself is a video, keep one frame as the
        # preview background (AE frame-capture parity, source-side).
        # Never breaks transcription.
        bg_url = None
        try:
            ext = (file.filename or "").rsplit(".", 1)[-1].lower()
            if ext in ("mp4", "mov", "m4v", "mkv", "webm", "avi"):
                from ..utils import ffmpeg_utils
                probe = ffmpeg_utils.probe_media(str(wav_path)) if hasattr(
                    ffmpeg_utils, "probe_media") else None
                dur_v = 2.0
                try:
                    dur_v = float((probe or {}).get("duration", 2.0)) or 2.0
                except (TypeError, ValueError):
                    pass
                frames = await asyncio.to_thread(
                    ffmpeg_utils.extract_frames, str(wav_path),
                    max(2.0, dur_v), None, 1, "540x960", 5,
                ) if hasattr(ffmpeg_utils, "extract_frames") else []
                if frames:
                    import base64 as _b64
                    from ..config import get_settings as _gs
                    _out = _gs().DATA_DIR / "output" / "captions"
                    _out.mkdir(parents=True, exist_ok=True)
                    bg_path = _out / f"{fingerprint}.bg.jpg"
                    bg_path.write_bytes(_b64.b64decode(frames[0]))
                    bg_url = f"/api/captions/file/{bg_path.name}"
        except Exception as exc:  # noqa: BLE001
            logger.debug("caption bg frame skipped: %s", exc)

        # 3. Transcribe (shared with /transcribe-sequence).
        out = await _transcribe_wav(wav_path, fingerprint, language, engine, force, client_id)
        out["bg_url"] = bg_url
        out["audio_url"] = f"/api/captions/file/{wav_path.name}"
        return out

    except HTTPException:
        # Re-raise 409 (and any other deliberate HTTPException) unchanged
        # so the try/except below doesn't mask it as a 500.
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("captions.transcribe_mixdown failed")
        raise HTTPException(
            status_code=500,
            detail=clean_system_error(exc, target_path=wav_path if "wav_path" in locals() else None),
        ) from exc


async def _transcribe_wav(wav_path, fingerprint: str, language: Optional[str], engine: str,
                          force: bool, client_id: Optional[str]) -> dict:
    """Shared transcription core for uploads and sequence mixdowns: cache
    peek → WhisperX (forced alignment) → Whisper fallback → sanitized words."""
    active_model = whisper_service.get_active_model_name()
    if not active_model:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "no_model",
                "available": [],
                "download_hint": "open_settings_whisper",
            },
        )
    if not is_model_installed(active_model):
        logger.info("captions: active model %s not yet in cache; will auto-download on transcribe", active_model)

    # range_in/range_out=0 → whole file (the caller already trimmed).
    reporter = ProgressReporter(task_type="transcribe", client_id=client_id)
    lang = language if language and language != 'auto' else None

    # Cache peek BEFORE any model load: repeat runs of the same range return
    # instantly instead of re-running WhisperX (which on CPU can take
    # minutes or OOM before the whisper fallback would hit the same cache).
    result = (whisper_service.peek_cached_transcript(fingerprint)
              if not force else None)
    engine_used = None
    if result is not None:
        engine_used = (result.engine or "cached") + "+cache"
        logger.info("captions: transcript cache hit, skipping models")
    # WhisperX forced alignment on a MISS only (~50ms word boundaries). Any
    # failure falls back to the whisper path below and the response
    # `engine` says which ran.
    if result is None and engine in ("auto", "whisperx"):
        try:
            from ..services.transcribe.whisperx_engine import WhisperXEngine
            wx = WhisperXEngine(model_size=_whisperx_model_size(active_model))
            if wx.is_available():
                result = await wx.transcribe(
                    str(wav_path), language=lang, word_timestamps=True,
                )
                engine_used = "whisperx"
        except Exception as wx_exc:  # noqa: BLE001
            logger.warning("whisperx failed, falling back to whisper: %s", wx_exc)
            result = None

    if result is None:
        result = await whisper_service.transcribe_fingerprinted(
            source_path=str(wav_path),
            file_fingerprint=fingerprint,
            language=lang,
            word_timestamps=True,
            vad_filter=True,
            progress=reporter,
            force=force,
            range_in=0.0,
            range_out=0.0,
        )
        engine_used = result.engine

    # Cache parity: ensure transcript result is committed to the cache registry
    if result is not None and fingerprint:
        try:
            if not getattr(result, "content_hash", None):
                result.content_hash = fingerprint
            if not getattr(result, "model", None):
                result.model = active_model
            if not getattr(result, "engine", None):
                result.engine = engine_used or "whisperx"
            whisper_service._save_transcript_cache(fingerprint, result)
        except Exception as cache_exc:  # noqa: BLE001
            logger.warning("captions: failed to save transcript cache: %s", cache_exc)

    # Flatten segments → word list. sanitize_words guards against overlaps,
    # zero durations and missing timestamps.
    words_out: list[dict] = []
    for seg in result.segments:
        if getattr(seg, "words", None):
            for w in seg.words:
                words_out.append({
                    "word": w.word,
                    "start": w.start,
                    "end": w.end,
                    "confidence": getattr(w, "probability", None),
                })
        elif getattr(seg, "text", "").strip():
            # Fallback: segment text exists but word-level alignment missed words
            # (e.g. fast speech, accents, overlapping audio).
            # Interpolate word timings across segment duration so zero sentences are dropped.
            raw_words = seg.text.strip().split()
            if raw_words:
                s_dur = max(0.05, seg.end - seg.start)
                w_step = s_dur / len(raw_words)
                for idx, rw in enumerate(raw_words):
                    w_start = round(seg.start + idx * w_step, 3)
                    w_end = round(seg.start + (idx + 1) * w_step, 3)
                    words_out.append({
                        "word": rw,
                        "start": w_start,
                        "end": w_end,
                        "confidence": 0.5,
                    })
    words_out = sanitize_words(words_out)

    return {
        "words": words_out,
        "fingerprint": fingerprint,
        "duration": result.duration,
        "model": result.model or active_model,
        "engine": engine_used or result.engine,
    }


class SequenceTranscribeReq(BaseModel):
    clips: list[dict]                 # [{path, start, end, in, out}] from captionsManager.sequenceAudioClips
    sequence_name: Optional[str] = None
    duration: Optional[float] = None
    range_in: Optional[float] = None
    range_out: Optional[float] = None
    language: Optional[str] = None
    engine: str = "auto"
    force: bool = False
    client_id: Optional[str] = None


@router.post("/transcribe-sequence")
async def transcribe_sequence(req: SequenceTranscribeReq):
    """Transcribe the active sequence's own audio (unmuted tracks, as cut).

    Word times come back in SEQUENCE time, so captions line up with the edit
    with no re-timing — the reliable replacement for remapping source-time
    words after a cut.
    """
    from ..config import get_settings
    from ..services.subtitles.sequence_audio import clean_clips, fingerprint as clips_fp, mix_sequence_audio
    from ..services.subtitles.animated_overlay import _ffmpeg_path

    clips, skipped = clean_clips(req.clips)
    if not clips:
        detail = "No audio to transcribe on unmuted tracks."
        if skipped:
            detail += f" Skipped {len(skipped)} clip(s): {skipped[0]['reason']} ({skipped[0]['path']})."
        raise HTTPException(status_code=400, detail=detail)
    try:
        active_model = whisper_service.get_active_model_name()
        lang_key = (req.language or "auto").strip().lower()
        rin = float(req.range_in or 0.0)
        fp_suffix = f"{active_model}|{lang_key}|{req.engine}"
        if rin > 0.01:
            fp_suffix += f"|in:{rin:.3f}"
        fp = clips_fp(clips, fp_suffix)
        wav_path = get_settings().DATA_DIR / "media_cache" / "mixdowns" / f"seq-{fp}.wav"
        info = {"duration": req.duration, "clips": len(clips), "overlaps": 0}
        if not wav_path.exists() or req.force:
            info = await asyncio.to_thread(mix_sequence_audio, _ffmpeg_path(), clips, wav_path, req.duration)
        out = await _transcribe_wav(wav_path, f"seq-{fp}", req.language, req.engine, req.force, req.client_id)
        if rin > 0.01:
            for w in out.get("words", []):
                w["start"] = round(w["start"] + rin, 3)
                w["end"] = round(w["end"] + rin, 3)
        out["mixdown"] = info
        out["skipped"] = skipped
        out["range_in"] = rin
        out["audio_url"] = f"/api/captions/file/{wav_path.name}"
        return out
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("captions.transcribe_sequence failed")
        raise HTTPException(
            status_code=500,
            detail=clean_system_error(exc, target_path=wav_path if "wav_path" in locals() else None),
        ) from exc


class SequenceFrameReq(BaseModel):
    frame_path: Optional[str] = None
    clip_path: Optional[str] = None
    source_time: Optional[float] = None
    width: Optional[int] = 1080
    height: Optional[int] = 1920


@router.post("/sequence-frame")
async def get_sequence_frame(req: SequenceFrameReq):
    """Save and serve a background preview frame from Premiere Pro or a source clip."""
    import time as _time
    from ..config import get_settings
    from ..services.subtitles.animated_overlay import _ffmpeg_path

    out_dir = get_settings().DATA_DIR / "output" / "captions"
    out_dir.mkdir(parents=True, exist_ok=True)
    check_and_prune_disk_space(out_dir, min_mb=20, auto_prune=False)
    out_file = out_dir / "preview_frame.jpg"

    # Option A: Frame exported directly by Premiere Pro (exportFramePNG)
    if req.frame_path and Path(req.frame_path).is_file():
        try:
            ffmpeg = _ffmpeg_path()
            cmd = [ffmpeg, "-y", "-v", "error", "-i", str(req.frame_path),
                   "-vf", f"scale={min(1920, req.width or 1080)}:-2",
                   "-q:v", "3", str(out_file)]
            await asyncio.to_thread(run_silent, cmd, timeout=10)
            if out_file.is_file():
                return {"url": f"/api/captions/file/{out_file.name}?v={int(_time.time() * 1000)}"}
        except Exception as e:
            logger.warning("sequence_frame direct copy failed: %s", e)

    # Option B: Fallback via source video clip under playhead
    if req.clip_path and Path(req.clip_path).is_file():
        try:
            ffmpeg = _ffmpeg_path()
            t = max(0.0, float(req.source_time or 0.0))
            is_image = Path(req.clip_path).suffix.lower() in (
                ".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".psd", ".tiff"
            )
            cmd = [ffmpeg, "-y", "-v", "error"]
            if not is_image:
                cmd.extend(["-ss", f"{t:.3f}", "-accurate_seek"])
            cmd.extend([
                "-i", str(req.clip_path),
                "-vframes", "1",
                "-vf", f"scale={min(1920, req.width or 1080)}:-2",
                "-q:v", "3", str(out_file)
            ])
            await asyncio.to_thread(run_silent, cmd, timeout=15)
            if out_file.is_file():
                return {"url": f"/api/captions/file/{out_file.name}?v={int(_time.time() * 1000)}"}
        except Exception as e:
            logger.warning("sequence_frame clip extract failed: %s", e)
            raise HTTPException(status_code=400, detail=clean_system_error(e, target_path=out_file)) from e

    raise HTTPException(status_code=400, detail="No valid frame path or source clip provided")


# ── Fonts + frame encoder (the WYSIWYG render path) ─────────────────────

@router.get("/fonts")
async def fonts(refresh: bool = False):
    """Fonts installed on this machine, for the caption font picker."""
    from ..services.subtitles.system_fonts import list_system_fonts
    return {"fonts": await asyncio.to_thread(list_system_fonts, refresh)}


class EncodeStartReq(BaseModel):
    width: int
    height: int
    band_y: int = 0
    band_h: Optional[int] = None
    fps_num: int = 30
    fps_den: int = 1
    name: Optional[str] = None
    codec: str = "prores"


@router.post("/encode/start")
async def encode_start(req: EncodeStartReq):
    """Open a render job; the panel then streams frames to /encode/{id}/frames."""
    import time as _time
    import uuid as _uuid

    from ..config import get_settings
    from ..services.subtitles import encoder
    from ..services.subtitles.animated_overlay import _ffmpeg_path

    stem = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in (req.name or "Captions")).strip()[:60]
    render_tag = _uuid.uuid4().hex[:6]
    out = (get_settings().DATA_DIR / "output" / "captions" /
           f"EditFlow Captions - {stem or 'Captions'} - {_time.strftime('%Y%m%d-%H%M%S')}-{render_tag}.mov")
    try:
        job = await asyncio.to_thread(
            encoder.start, _ffmpeg_path(), out, req.width, req.height, req.band_y,
            req.band_h if req.band_h is not None else req.height, req.fps_num, req.fps_den, req.codec,
            comment=f"editflow_captions_v1:{render_tag}")
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=clean_system_error(exc, target_path=out)) from exc
    return {"job_id": job.id, "path": str(job.path), "frame_bytes": job.frame_bytes}


def _job(job_id: str):
    from ..services.subtitles import encoder
    try:
        return encoder.get(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Render job not found (cancelled or finished).")


@router.post("/encode/{job_id}/frames")
async def encode_frames(job_id: str, request: Request):
    """A batch of frame records (see services/subtitles/encoder.py)."""
    from ..services.subtitles import encoder
    job = _job(job_id)
    body = await request.body()
    try:
        frames = await asyncio.to_thread(encoder.feed, job, body)
    except (ValueError, RuntimeError) as exc:
        encoder.cancel(job_id)
        raise HTTPException(status_code=400, detail=clean_system_error(exc, target_path=job.path)) from exc
    return {"frames": frames}


@router.post("/encode/{job_id}/finish")
async def encode_finish(job_id: str):
    from ..services.subtitles import encoder
    job = _job(job_id)
    try:
        return await asyncio.to_thread(encoder.finish, job)
    except Exception as exc:  # noqa: BLE001
        encoder.cancel(job_id)
        raise HTTPException(status_code=500, detail=clean_system_error(exc, target_path=job.path)) from exc


@router.post("/encode/{job_id}/cancel")
async def encode_cancel(job_id: str):
    from ..services.subtitles import encoder
    return {"cancelled": await asyncio.to_thread(encoder.cancel, job_id)}


class GlossaryReq(BaseModel):
    terms: str = ""
    scope: str = "global"


class CorrectReq(BaseModel):
    words: list[dict]
    language: str = "en"
    vocab: str = ""
    context: str = ""
    model: Optional[str] = None       # None = active/recommended Ollama Cloud or local text model
    fix_capitalization: bool = True
    fix_punctuation: bool = True
    fix_spelling: bool = True
    use_glossary: bool = True
    use_llm: bool = True


class AutoHighlightReq(BaseModel):
    words: list[dict]
    intensity: str = "balanced"       # subtle | balanced | punchy
    mode: str = "replace"             # replace | merge
    max_words_per_caption: int = 4
    language: str = "en"
    vocab: str = ""
    context: str = ""
    model: Optional[str] = None


def _guard_vram_for_caption_ai(model_name: str) -> dict[str, Any]:
    """Ensure local GPU VRAM is safe before running a local LLM; skip completely for :cloud models."""
    from ..services.provider_service import is_ollama_cloud_model

    if is_ollama_cloud_model(model_name):
        return {"mode": "cloud", "vram_freed": False}
    try:
        free_mb, total_mb = whisper_service._query_gpu_vram_mb()
        loaded = getattr(whisper_service, "_model", None) is not None
        if loaded and total_mb > 0 and free_mb < 4800:
            whisper_service.unload_model()
            logger.info("captions.ai: unloaded Whisper from GPU (free VRAM was %d MiB) before local Ollama pass", free_mb)
            return {"mode": "local", "vram_freed": True, "free_vram_mb": free_mb}
        return {"mode": "local", "vram_freed": False, "free_vram_mb": free_mb}
    except Exception:  # noqa: BLE001
        return {"mode": "local", "vram_freed": False}


def _merge_vocab_terms(saved_terms: str, request_terms: str) -> str:
    parts = [s.strip() for s in (saved_terms or "", request_terms or "") if s and s.strip()]
    return ", ".join(parts)


@router.get("/ai/status")
async def caption_ai_status(refresh: bool = False):
    """Return Ollama Cloud/local status, recommended models, VRAM info, and saved glossary."""
    from ..services.provider_service import provider_service

    status = await provider_service.get_caption_ai_status(fetch_cloud_catalog=refresh)
    glossary = _caption_store().get_glossary("global")
    try:
        free_mb, total_mb = whisper_service._query_gpu_vram_mb()
    except Exception:  # noqa: BLE001
        free_mb, total_mb = 0, 0
    return {
        **status,
        "glossary": glossary.get("terms", ""),
        "free_vram_mb": free_mb,
        "total_vram_mb": total_mb,
        "whisper_loaded": getattr(whisper_service, "_model", None) is not None,
    }


@router.put("/ai/glossary")
def save_caption_ai_glossary(req: GlossaryReq):
    """Persist custom brand / proper-noun vocabulary for caption proofreading."""
    try:
        return _caption_store().save_glossary(req.terms, scope=req.scope)
    except (sqlite3.Error, OSError) as exc:
        logger.exception("Failed saving caption glossary")
        raise HTTPException(status_code=503, detail="Could not save vocabulary glossary.") from exc


# ── Extension-Wide Color Storer (/api/colors/swatches) ───────────────


class ColorSwatchReq(BaseModel):
    hex: str
    name: str = ""
    group: str = "Saved"
    id: str = ""


@colors_router.get("/swatches")
def list_color_swatches():
    """Return all persistently stored extension-wide color swatches and groups."""
    try:
        return _caption_store().list_color_swatches()
    except (sqlite3.Error, OSError) as exc:
        logger.exception("Failed loading saved color swatches")
        raise HTTPException(status_code=503, detail="Could not load saved color swatches.") from exc


@colors_router.post("/swatches")
def save_color_swatch(req: ColorSwatchReq):
    """Store a color swatch (optionally named and grouped by client/brand)."""
    try:
        return _caption_store().save_color_swatch(
            hex_color=req.hex,
            name=req.name,
            group_name=req.group,
            swatch_id=req.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (sqlite3.Error, OSError) as exc:
        logger.exception("Failed saving color swatch")
        raise HTTPException(status_code=503, detail="Could not save color swatch.") from exc


@colors_router.delete("/swatches/{swatch_id}")
def delete_color_swatch(swatch_id: str):
    """Delete a saved color swatch by ID."""
    try:
        return _caption_store().delete_color_swatch(swatch_id)
    except (sqlite3.Error, OSError) as exc:
        logger.exception("Failed deleting color swatch")
        raise HTTPException(status_code=503, detail="Could not delete color swatch.") from exc


@router.post("/correct")
async def correct_transcript(req: CorrectReq):
    """AI + glossary proofreading pass over a transcript: fixes capitalization,
    proper nouns, punctuation, and mishearings while strictly preserving every timestamp.
    """
    import time as _time

    from ..services.provider_service import is_ollama_cloud_model, provider_service
    from ..services.subtitles.transcript_corrector import (
        CORRECTION_SCHEMA,
        apply_corrections,
        apply_glossary_phrases,
        build_prompt,
        chunk_words_with_context,
        parse_corrections,
    )

    t0 = _time.perf_counter()
    words = req.words or []
    if not words:
        raise HTTPException(status_code=400, detail="No words to correct.")

    saved_glossary = ""
    if req.use_glossary:
        try:
            saved_glossary = _caption_store().get_glossary("global").get("terms", "")
        except Exception:  # noqa: BLE001
            saved_glossary = ""
    merged_vocab = _merge_vocab_terms(saved_glossary, req.vocab)

    working_words = [dict(w) for w in words]
    glossary_changes: list[dict] = []
    if req.use_glossary and merged_vocab:
        g_res = apply_glossary_phrases(working_words, merged_vocab)
        working_words = g_res["words"]
        glossary_changes = g_res["changes"]

    target_model = (req.model or "").strip()
    if not target_model:
        try:
            st = await provider_service.get_caption_ai_status(fetch_cloud_catalog=False)
            target_model = st.get("default_model") or ""
        except Exception:  # noqa: BLE001
            target_model = ""

    all_corrections: list[dict] = []
    failures: list[str] = []
    used_model = target_model
    is_cloud = is_ollama_cloud_model(target_model)
    fallback_from: Optional[str] = None
    fallback_reason: Optional[str] = None

    if req.use_llm:
        _guard_vram_for_caption_ai(target_model)
        for win_start, act_start, act_end, window_words in chunk_words_with_context(working_words, size=120, overlap=8):
            prompt = build_prompt(
                window_words,
                language=req.language,
                vocab=merged_vocab,
                context=req.context,
                fix_capitalization=req.fix_capitalization,
                fix_punctuation=req.fix_punctuation,
                fix_spelling=req.fix_spelling,
                active_start=act_start,
                active_end=act_end,
            )
            try:
                resp = await provider_service.chat(
                    messages=[{"role": "user", "content": prompt}],
                    model=target_model or None,
                    temperature=0,
                    max_tokens=1024,
                    response_format=CORRECTION_SCHEMA,
                    keep_alive="2m",
                    think=False,
                )
            except Exception as exc:  # noqa: BLE001 — one bad chunk must not lose the rest
                failures.append(f"words {win_start + act_start}-{win_start + act_end}: {exc}")
                continue
            if resp.get("error"):
                failures.append(f"words {win_start + act_start}-{win_start + act_end}: {resp['error']}")
                continue
            if resp.get("model"):
                used_model = resp["model"]
                is_cloud = bool(resp.get("is_cloud", is_ollama_cloud_model(used_model)))
            if resp.get("fallback_from"):
                fallback_from = resp["fallback_from"]
                fallback_reason = resp.get("fallback_reason")
            for c in parse_corrections(resp.get("response", ""), len(window_words)):
                if act_start <= c["i"] < act_end:
                    all_corrections.append({"i": win_start + c["i"], "to": c["to"]})

    result = apply_corrections(
        working_words,
        all_corrections,
        vocab=merged_vocab,
        fix_capitalization=req.fix_capitalization,
        fix_punctuation=req.fix_punctuation,
        fix_spelling=req.fix_spelling,
    )
    final_words = result["words"]
    llm_changes = result["changes"]

    # Post-pass: ensure user glossary brand spellings survive after LLM punctuation
    if req.use_glossary and merged_vocab:
        post_g = apply_glossary_phrases(final_words, merged_vocab)
        final_words = post_g["words"]
        if post_g["changes"]:
            glossary_changes.extend(post_g["changes"])

    if result["rejected"]:
        logger.warning("captions.correct: rejected %d implausible correction(s), applied %d — e.g. %s",
                       len(result["rejected"]), len(llm_changes), result["rejected"][:3])

    # Compute net changes compared against original input words
    net_changes = []
    for idx, (orig, final) in enumerate(zip(words, final_words)):
        b = str(orig.get("word", orig.get("text", "")))
        a = str(final.get("word", final.get("text", "")))
        if b != a:
            net_changes.append({"i": idx, "from": b, "to": a, "start": final.get("start")})

    return {
        "words": final_words,
        "applied": len(net_changes),
        "glossary_applied": len(glossary_changes),
        "llm_applied": len(llm_changes),
        "changes": net_changes,
        "rejected": result["rejected"],
        "failures": failures,
        "model": used_model or None,
        "is_cloud": is_cloud,
        "fallback_from": fallback_from,
        "fallback_reason": fallback_reason,
        "elapsed_ms": round((_time.perf_counter() - t0) * 1000),
    }


@router.post("/auto-highlight")
async def auto_highlight_transcript(req: AutoHighlightReq):
    """AI pass via Ollama Cloud/local to mark key editorial words with emphasis=True."""
    import time as _time

    from ..services.provider_service import is_ollama_cloud_model, provider_service
    from ..services.subtitles.caption_highlighter import (
        HIGHLIGHT_SCHEMA,
        build_highlight_prompt,
        filter_and_apply_highlights,
        normalize_intensity,
        parse_highlights,
    )
    from ..services.subtitles.transcript_corrector import chunk_words

    t0 = _time.perf_counter()
    words = req.words or []
    if not words:
        raise HTTPException(status_code=400, detail="No words to highlight.")

    saved_glossary = ""
    try:
        saved_glossary = _caption_store().get_glossary("global").get("terms", "")
    except Exception:  # noqa: BLE001
        saved_glossary = ""
    merged_vocab = _merge_vocab_terms(saved_glossary, req.vocab)

    target_model = (req.model or "").strip()
    if not target_model:
        try:
            st = await provider_service.get_caption_ai_status(fetch_cloud_catalog=False)
            target_model = st.get("default_model") or ""
        except Exception:  # noqa: BLE001
            target_model = ""

    _guard_vram_for_caption_ai(target_model)
    intensity = normalize_intensity(req.intensity)

    all_picks: list[dict[str, int]] = []
    failures: list[str] = []
    used_model = target_model
    is_cloud = is_ollama_cloud_model(target_model)
    hl_fallback_from: Optional[str] = None
    hl_fallback_reason: Optional[str] = None

    for offset, chunk in chunk_words(words, size=160):
        prompt = build_highlight_prompt(
            chunk,
            intensity=intensity,
            max_words_per_caption=req.max_words_per_caption,
            language=req.language,
            vocab=merged_vocab,
            context=req.context,
        )
        try:
            resp = await provider_service.chat(
                messages=[{"role": "user", "content": prompt}],
                model=target_model or None,
                temperature=0.1,
                max_tokens=640,
                response_format=HIGHLIGHT_SCHEMA,
                keep_alive="2m",
                think=False,
            )
        except Exception as exc:  # noqa: BLE001
            failures.append(f"words {offset}-{offset + len(chunk)}: {exc}")
            continue
        if resp.get("error"):
            failures.append(f"words {offset}-{offset + len(chunk)}: {resp['error']}")
            continue
        if resp.get("model"):
            used_model = resp["model"]
            is_cloud = bool(resp.get("is_cloud", is_ollama_cloud_model(used_model)))
        if resp.get("fallback_from"):
            hl_fallback_from = resp["fallback_from"]
            hl_fallback_reason = resp.get("fallback_reason")
        for p in parse_highlights(resp.get("response", ""), len(chunk)):
            all_picks.append({"i": p["i"] + offset, "score": p["score"]})

    if failures and not all_picks:
        raise HTTPException(status_code=502, detail=failures[0])

    applied = filter_and_apply_highlights(
        words,
        all_picks,
        intensity=intensity,
        mode=req.mode,
        vocab=merged_vocab,
    )
    return {
        **applied,
        "intensity": intensity,
        "mode": req.mode,
        "failures": failures,
        "model": used_model or None,
        "is_cloud": is_cloud,
        "fallback_from": hl_fallback_from,
        "fallback_reason": hl_fallback_reason,
        "elapsed_ms": round((_time.perf_counter() - t0) * 1000),
    }


class OverlayReq(BaseModel):
    cues: list[dict]
    name: Optional[str] = None
    width: int = 1080
    height: int = 1920
    fps: int = 30
    font_size: int = 96
    all_caps: bool = False
    rise_ms: int = 280
    preset: str = "slide_up"
    pos_y_ratio: float = 0.78
    pos_x_ratio: float = 0.5
    box_width_ratio: float = 0.9
    pill_color: str = "#0a1a2e"
    pill_opacity: float = 0.85
    pill_outline: bool = True
    animate_preset: str = "fadeup_words"
    easing: str = "expo_out"
    intensity: float = 1.0
    slide_px: int = 60
    font_family: str = "Arial"
    font_bold: bool = True
    text_color: str = "#ffffff"
    stroke_color: str = "#000000"
    stroke_width: int = 0
    shadow_enabled: bool = True
    shadow_color: str = "#000000"
    shadow_opacity: float = 0.6
    shadow_distance: int = 4
    shadow_blur: int = 5
    pill_stroke_color: str = "#5c8cf0"
    pill_stroke_width: int = 2
    pill_radius: float = 0.5


def _build_style(req) -> "OverlayStyle":
    """Shared style builder for /overlay and /preview (one mapping)."""
    from ..services.subtitles.animated_overlay import ANIM_MOTION, OverlayStyle
    anim = dict(ANIM_MOTION.get(req.animate_preset or "fadeup_words",
                                ANIM_MOTION["fadeup_words"]))
    style_kw: dict = dict(
        width=max(320, min(req.width, 3840)),
        height=max(320, min(req.height, 3840)),
        fps=30 if req.fps not in (24, 25, 30, 50, 60) else req.fps,
        font_size=max(24, min(req.font_size, 400)),
        all_caps=req.all_caps,
        pos_y_ratio=max(0.1, min(req.pos_y_ratio, 0.95)),
        pos_x_ratio=max(0.0, min(req.pos_x_ratio, 1.0)),
        box_width_ratio=max(0.3, min(req.box_width_ratio, 1.0)),
        pill_color=req.pill_color or "#0a1a2e",
        pill_opacity=max(0.0, min(req.pill_opacity, 1.0)),
        pill_outline=bool(req.pill_outline),
        pill_stroke_color=req.pill_stroke_color or "#5c8cf0",
        pill_stroke_width=max(0, min(req.pill_stroke_width, 10)),
        pill_radius=max(0.0, min(req.pill_radius, 1.0)),
        easing=req.easing or "expo_out",
        intensity=max(0.1, min(req.intensity or 1.0, 3.0)),
        slide_px=max(0, min(req.slide_px if req.slide_px is not None else 60, 400)),
        font_family=req.font_family or "Arial",
        font_bold=bool(req.font_bold),
        text_color=req.text_color or "#ffffff",
        stroke_color=req.stroke_color or "#000000",
        stroke_width=max(0, min(req.stroke_width, 10)),
        shadow_enabled=bool(req.shadow_enabled),
        shadow_color=req.shadow_color or "#000000",
        shadow_opacity=max(0.0, min(req.shadow_opacity, 1.0)),
        shadow_distance=max(0, min(req.shadow_distance, 50)),
        shadow_blur=max(0, min(req.shadow_blur, 50)),
        caption_level=bool(anim.get("caption_level", False)),
        motion=anim.get("motion", "rise"),
    )
    # The preset owns its rise time (pop/squash snap); an explicit rise_ms
    # applies only when the preset doesn't define one — passing both to
    # OverlayStyle raises "multiple values" (seen live).
    if "rise_ms" in anim:
        style_kw["rise_ms"] = anim["rise_ms"]
    elif req.rise_ms:
        style_kw["rise_ms"] = max(50, min(req.rise_ms, 2000))
    return OverlayStyle(**style_kw)


@router.post("/overlay")
async def overlay(req: OverlayReq):
    """Render cues as an animated transparent overlay .mov (fade-up words).

    Each word rises + fades in at its timestamp (the AE fadeup_words look),
    encoded ProRes 4444 with alpha. The panel drops the .mov on V2 via the
    existing import + insertClip ops. Renders take minutes for long reels
    (CPU pixel loop); the file lands under data/output/captions/.
    """
    from ..config import get_settings

    words = sum(len(c.get("words") or []) for c in req.cues)
    if not words:
        raise HTTPException(status_code=400, detail="No words to render.")
    try:
        style = _build_style(req)
        duration = max(
            float(w.get("end", 0) or 0)
            for c in req.cues for w in (c.get("words") or [])
        )
        out_dir = get_settings().DATA_DIR / "output" / "captions"
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = (req.name or f"overlay-{uuid.uuid4().hex[:8]}").rsplit(".", 1)[0]
        stem = stem.replace("/", "_").replace("\\", "_")
        # Unique file per render: repeat clicks (or a still-running render)
        # must never share an output path — on Windows the second ffmpeg
        # dies with "Error opening output file" on the locked file.
        stem = f"{stem}-{uuid.uuid4().hex[:8]}"
        mov_path = await render_overlay(req.cues, duration, style, out_dir / f"{stem}.mov")
        return {
            "mov_path": str(mov_path),
            "duration": round(duration, 2),
            "cues": len(req.cues),
            "words": words,
            "width": style.width,
            "height": style.height,
        }
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("captions.overlay failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


class PreviewReq(OverlayReq):
    seconds: float = 6.0


@router.post("/preview")
async def preview(req: PreviewReq):
    """Render the first ``seconds`` of the overlay + return preview frames.

    The AE panel's canvas preview, Premiere-flavored: real rendered pixels
    (same code path as the final .mov), shown as a thumbnail strip so style
    mistakes are visible BEFORE a multi-minute full render.
    """
    import base64
    from ..config import get_settings
    from ..services.subtitles.animated_overlay import _ffmpeg_path, render_overlay

    words = sum(len(c.get("words") or []) for c in req.cues)
    if not words:
        raise HTTPException(status_code=400, detail="No words to render.")
    try:
        style = _build_style(req)
        span = max(1.0, min(float(req.seconds or 6.0), 12.0))
        head = [c for c in req.cues
                if min(float(w.get("start", 0) or 0) for w in (c.get("words") or [{}])) < span]
        if not head:
            raise HTTPException(status_code=400, detail="No cues in the preview span.")
        out_dir = get_settings().DATA_DIR / "output" / "captions"
        out_dir.mkdir(parents=True, exist_ok=True)
        mov = out_dir / f"preview-{uuid.uuid4().hex[:8]}.mov"
        await render_overlay(head, span, style, mov)
        # Playable preview: composite the transparent overlay over dark
        # gray → h264 MP4 the panel <video> can actually play (browsers
        # don't alpha-composite ProRes). Same pixels, same timing.
        mp4 = mov.with_suffix(".mp4")
        proc = await asyncio.to_thread(
            run_silent,
            [_ffmpeg_path(), "-hide_banner", "-y",
             "-f", "lavfi",
             "-i", (f"color=c=0x1a1a1a:s={style.width}x{style.height}"
                    f":r={style.fps}:d={span}"),
             "-i", str(mov),
             "-filter_complex",
             "[0:v][1:v]overlay=0:0,format=yuv420p",
             "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart",
             "-r", str(style.fps), str(mp4)],
            capture_output=True, text=False, timeout=300,
        )
        mp4_url = None
        if proc.returncode == 0 and mp4.exists():
            mp4_url = f"/api/captions/file/{mp4.name}"
        times = sorted({round(span * f, 2) for f in (0.15, 0.5, 0.85)})
        frames = []
        for t in times:
            png = mov.with_name(f"{mov.stem}-f{int(t * 10)}.png")
            proc = await asyncio.to_thread(
                run_silent,
                [_ffmpeg_path(), "-hide_banner", "-y",
                 "-ss", str(t), "-i", str(mov),
                 "-frames:v", "1", "-update", "1", str(png)],
                capture_output=True, text=False, timeout=120,
            )
            if proc.returncode != 0 or not png.exists():
                continue
            frames.append({
                "t": t,
                "png": "data:image/png;base64," + base64.b64encode(
                    png.read_bytes()).decode("ascii"),
            })
            try:
                png.unlink()
            except OSError:
                pass
        return {"mov_path": str(mov), "seconds": span, "frames": frames,
                "preview_mp4": mp4_url,
                "width": style.width, "height": style.height}
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("captions.preview failed")
        raise HTTPException(status_code=500, detail=clean_system_error(exc)) from exc


@router.get("/file/{name}")
async def caption_file(name: str):
    """Serve a rendered caption artifact (preview mp4/mov, SRT).

    Path-guarded to data/output/captions/ — names only, no separators.
    """
    from fastapi.responses import FileResponse

    from ..config import get_settings
    if not name or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(status_code=400, detail="Bad file name.")
    if not name.endswith((".mp4", ".mov", ".srt", ".ass", ".jpg", ".png", ".wav")):
        raise HTTPException(status_code=400, detail="Unsupported file type.")
    path = get_settings().DATA_DIR / "output" / "captions" / name
    if not path.is_file():
        path = get_settings().DATA_DIR / "media_cache" / "mixdowns" / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(path)
