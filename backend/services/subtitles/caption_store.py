"""Durable per-sequence caption persistence, rendered overlay sidecars, and glossary storage.

Stores editable caption state (words with emphasis/hidden/breaks/emojis,
full Style + Motion + Layout + Grouping + Timing settings, chapters, and audio)
in SQLite AND as an atomic ``.captions.json`` sidecar alongside every rendered
ProRes/Animation ``.mov`` overlay so switching sequences, reopening reels days
later, or duplicating sequences automatically restores full editability.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
SIDECAR_SUFFIX = ".captions.json"


def normalize_path_key(path: Optional[str]) -> str:
    """Normalize filesystem paths for cross-slash/case-insensitive Windows matching."""
    raw = str(path or "").strip().replace("\\", "/")
    while "//" in raw:
        raw = raw.replace("//", "/")
    raw = raw.rstrip("/")
    return raw.lower() if os.name == "nt" else raw


def sidecar_path_for_overlay(overlay_path: str | Path) -> Path:
    """Return the companion ``.captions.json`` sidecar path for a rendered ``.mov``."""
    p = Path(overlay_path)
    return p.with_suffix(SIDECAR_SUFFIX)


def write_overlay_sidecar(overlay_path: str | Path, payload: dict[str, Any]) -> Optional[Path]:
    """Atomically write ``<overlay_stem>.captions.json`` next to the rendered video."""
    if not overlay_path:
        return None
    target = sidecar_path_for_overlay(overlay_path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        doc = {
            "schema_version": SCHEMA_VERSION,
            "saved_at": time.time(),
            **payload,
        }
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, target)
        return target
    except OSError as exc:
        logger.warning("Failed to write caption sidecar %s: %s", target, exc)
        return None


def read_overlay_sidecar(overlay_path: str | Path) -> Optional[dict[str, Any]]:
    """Read ``<overlay_stem>.captions.json`` if present and valid."""
    if not overlay_path:
        return None
    target = sidecar_path_for_overlay(overlay_path)
    try:
        if not target.is_file():
            return None
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("words"), list):
            return data
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to read caption sidecar %s: %s", target, exc)
    return None


def _summarize_state(state: dict[str, Any], extra: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    words = state.get("words") if isinstance(state.get("words"), list) else []
    emphasis_count = sum(1 for w in words if isinstance(w, dict) and (w.get("emphasis") or w.get("pill")))
    settings = state.get("settings") if isinstance(state.get("settings"), dict) else {}
    motion = settings.get("motion") if isinstance(settings.get("motion"), dict) else {}
    style = settings.get("style") if isinstance(settings.get("style"), dict) else {}
    summary: dict[str, Any] = {
        "word_count": len(words),
        "emphasis_count": emphasis_count,
        "preset": settings.get("preset") or "custom",
        "preset_name": state.get("preset_name") or "",
        "font_family": style.get("fontFamily") or "",
        "motion_preset": motion.get("preset") or "fade_up",
        "motion_highlight": motion.get("highlight") or "none",
        "updated_at": state.get("updated_at") or state.get("saved_at") or 0,
    }
    if extra:
        summary.update(extra)
    return summary


class CaptionProjectStore:
    """SQLite-backed durable store for sequence caption drafts, render snapshots, and glossaries."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.db_path, timeout=30.0)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA busy_timeout=30000")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS sequence_caption_states (
                    project_path_norm TEXT NOT NULL,
                    sequence_id TEXT NOT NULL,
                    project_path TEXT NOT NULL DEFAULT '',
                    sequence_name TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL,
                    last_overlay_path TEXT NOT NULL DEFAULT '',
                    word_count INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (project_path_norm, sequence_id)
                );
                CREATE INDEX IF NOT EXISTS idx_seq_states_seq_id
                    ON sequence_caption_states(sequence_id);
                CREATE INDEX IF NOT EXISTS idx_seq_states_seq_name
                    ON sequence_caption_states(sequence_name);

                CREATE TABLE IF NOT EXISTS overlay_render_snapshots (
                    overlay_path_norm TEXT PRIMARY KEY,
                    overlay_path TEXT NOT NULL,
                    overlay_filename TEXT NOT NULL,
                    project_path_norm TEXT NOT NULL DEFAULT '',
                    sequence_id TEXT NOT NULL DEFAULT '',
                    sequence_name TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_render_snap_filename
                    ON overlay_render_snapshots(overlay_filename);
                CREATE INDEX IF NOT EXISTS idx_render_snap_seq_id
                    ON overlay_render_snapshots(sequence_id);

                CREATE TABLE IF NOT EXISTS caption_glossary (
                    scope TEXT PRIMARY KEY,
                    terms_text TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS saved_color_swatches (
                    id TEXT PRIMARY KEY,
                    hex TEXT NOT NULL,
                    name TEXT NOT NULL DEFAULT '',
                    group_name TEXT NOT NULL DEFAULT 'Saved',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_color_swatches_group
                    ON saved_color_swatches(group_name, sort_order);
                """
            )
        except Exception:
            db.close()
            raise
        return db

    @staticmethod
    def _clean_payload(raw: dict[str, Any], *, now: float) -> dict[str, Any]:
        words = raw.get("words")
        if not isinstance(words, list):
            words = []
        settings = raw.get("settings")
        if not isinstance(settings, dict):
            settings = {}
        chapters = raw.get("chapters")
        if not isinstance(chapters, list):
            chapters = []
        return {
            "schema_version": SCHEMA_VERSION,
            "words": words,
            "settings": settings,
            "chapters": chapters,
            "audio_url": str(raw.get("audio_url") or ""),
            "audio_range_in": float(raw.get("audio_range_in") or 0.0),
            "source_name": str(raw.get("source_name") or ""),
            "preset_name": str(raw.get("preset_name") or ""),
            "t_start": float(raw.get("t_start") or 0.0),
            "duration": float(raw.get("duration") or 0.0),
            "overlay_path": str(raw.get("overlay_path") or ""),
            "sequence_id": str(raw.get("sequence_id") or ""),
            "sequence_name": str(raw.get("sequence_name") or ""),
            "project_path": str(raw.get("project_path") or ""),
            "updated_at": now,
        }

    def save_sequence_state(
        self,
        *,
        sequence_id: str,
        project_path: str = "",
        sequence_name: str = "",
        state: dict[str, Any],
    ) -> dict[str, Any]:
        seq_id = str(sequence_id or "").strip()
        if not seq_id or seq_id == "preview":
            raise ValueError("A valid Premiere sequence_id is required.")
        now = time.time()
        payload = self._clean_payload(
            {
                **state,
                "sequence_id": seq_id,
                "sequence_name": sequence_name or state.get("sequence_name") or "",
                "project_path": project_path or state.get("project_path") or "",
            },
            now=now,
        )
        proj_norm = normalize_path_key(payload["project_path"])
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        with closing(self._connect()) as db, db:
            db.execute(
                """
                INSERT INTO sequence_caption_states
                    (project_path_norm, sequence_id, project_path, sequence_name,
                     payload_json, last_overlay_path, word_count, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_path_norm, sequence_id) DO UPDATE SET
                    project_path = excluded.project_path,
                    sequence_name = excluded.sequence_name,
                    payload_json = excluded.payload_json,
                    last_overlay_path = CASE
                        WHEN excluded.last_overlay_path != '' THEN excluded.last_overlay_path
                        ELSE sequence_caption_states.last_overlay_path
                    END,
                    word_count = excluded.word_count,
                    updated_at = excluded.updated_at
                """,
                (
                    proj_norm,
                    seq_id,
                    payload["project_path"],
                    payload["sequence_name"],
                    encoded,
                    payload["overlay_path"],
                    len(payload["words"]),
                    now,
                ),
            )
        return {"saved": True, "updated_at": now, "summary": _summarize_state(payload)}

    def save_render_snapshot(
        self,
        *,
        overlay_path: str,
        sequence_id: str = "",
        project_path: str = "",
        sequence_name: str = "",
        state: dict[str, Any],
    ) -> dict[str, Any]:
        ov_path = str(overlay_path or "").strip()
        if not ov_path:
            raise ValueError("overlay_path is required for render snapshot.")
        now = time.time()
        payload = self._clean_payload(
            {
                **state,
                "overlay_path": ov_path,
                "sequence_id": sequence_id or state.get("sequence_id") or "",
                "sequence_name": sequence_name or state.get("sequence_name") or "",
                "project_path": project_path or state.get("project_path") or "",
            },
            now=now,
        )
        payload["saved_at"] = now
        ov_norm = normalize_path_key(ov_path)
        ov_name = Path(ov_path).name.lower()
        proj_norm = normalize_path_key(payload["project_path"])
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

        with closing(self._connect()) as db, db:
            db.execute(
                """
                INSERT INTO overlay_render_snapshots
                    (overlay_path_norm, overlay_path, overlay_filename,
                     project_path_norm, sequence_id, sequence_name,
                     payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(overlay_path_norm) DO UPDATE SET
                    overlay_path = excluded.overlay_path,
                    overlay_filename = excluded.overlay_filename,
                    project_path_norm = excluded.project_path_norm,
                    sequence_id = excluded.sequence_id,
                    sequence_name = excluded.sequence_name,
                    payload_json = excluded.payload_json,
                    created_at = excluded.created_at
                """,
                (
                    ov_norm,
                    ov_path,
                    ov_name,
                    proj_norm,
                    payload["sequence_id"],
                    payload["sequence_name"],
                    encoded,
                    now,
                ),
            )

        if payload["sequence_id"] and payload["sequence_id"] != "preview":
            self.save_sequence_state(
                sequence_id=payload["sequence_id"],
                project_path=payload["project_path"],
                sequence_name=payload["sequence_name"],
                state=payload,
            )

        sidecar = write_overlay_sidecar(ov_path, payload)
        return {
            "saved": True,
            "overlay_path": ov_path,
            "sidecar_path": str(sidecar) if sidecar else "",
            "created_at": now,
            "summary": _summarize_state(payload),
        }

    def _lookup_overlay_snapshot(self, db: sqlite3.Connection, overlay_path: str) -> Optional[dict[str, Any]]:
        if not overlay_path:
            return None
        # 1. Fastest & most portable: sidecar JSON sitting right beside the .mov
        sidecar = read_overlay_sidecar(overlay_path)
        if sidecar:
            return sidecar
        # 2. Exact normalized path in SQLite
        ov_norm = normalize_path_key(overlay_path)
        row = db.execute(
            "SELECT payload_json FROM overlay_render_snapshots WHERE overlay_path_norm = ?",
            (ov_norm,),
        ).fetchone()
        if row:
            try:
                return json.loads(row["payload_json"])
            except Exception:  # noqa: BLE001
                pass
        # 3. Filename match (handles drive letter or folder relocation)
        fname = Path(overlay_path).name.lower()
        if fname:
            row = db.execute(
                """
                SELECT payload_json FROM overlay_render_snapshots
                WHERE overlay_filename = ? ORDER BY created_at DESC LIMIT 1
                """,
                (fname,),
            ).fetchone()
            if row:
                try:
                    return json.loads(row["payload_json"])
                except Exception:  # noqa: BLE001
                    pass
        return None

    def resolve_sequence_state(
        self,
        *,
        sequence_id: str = "",
        project_path: str = "",
        sequence_name: str = "",
        overlay_clips: Optional[list[dict[str, Any]]] = None,
        playhead: float = 0.0,
        preferred_overlay_path: str = "",
    ) -> dict[str, Any]:
        """Resolve the best editable caption state for the active Premiere sequence.

        Resolution priority:
          1. Explicit ``preferred_overlay_path`` (user switched between multi-segment overlay clips)
          2. Active timeline EditFlow ``.mov`` overlay clip (sidecar or DB render snapshot) —
             unless a newer non-empty draft exists for the exact same ``sequence_id``
          3. Saved sequence draft by ``(project_path, sequence_id)`` or ``sequence_id`` alone
          4. Unambiguous saved sequence draft by ``sequence_name``
        Also reports any legacy pre-upgrade ``.mov`` overlays that have no metadata yet.
        """
        seq_id = str(sequence_id or "").strip()
        proj_norm = normalize_path_key(project_path)
        seq_name = str(sequence_name or "").strip()
        clips = overlay_clips if isinstance(overlay_clips, list) else []
        pref_norm = normalize_path_key(preferred_overlay_path)

        resolved_overlays: list[dict[str, Any]] = []
        legacy_overlays: list[dict[str, Any]] = []

        with closing(self._connect()) as db:
            for clip in clips:
                if not isinstance(clip, dict):
                    continue
                cpath = str(clip.get("path") or "").strip()
                if not cpath:
                    continue
                snap = self._lookup_overlay_snapshot(db, cpath)
                meta = {
                    "path": cpath,
                    "name": str(clip.get("name") or Path(cpath).name),
                    "track": int(clip.get("track") or 1),
                    "track_name": str(clip.get("trackName") or clip.get("track_name") or f"V{int(clip.get('track') or 1) + 1}"),
                    "start": float(clip.get("start") or 0.0),
                    "end": float(clip.get("end") or 0.0),
                    "disabled": bool(clip.get("disabled")),
                }
                if snap and isinstance(snap.get("words"), list):
                    resolved_overlays.append({
                        **meta,
                        "snapshot": snap,
                        "summary": _summarize_state(snap, {"track_name": meta["track_name"]}),
                    })
                else:
                    legacy_overlays.append(meta)

            # Look up saved sequence draft
            draft_state: Optional[dict[str, Any]] = None
            draft_source = ""
            if seq_id and seq_id != "preview":
                row = None
                if proj_norm:
                    row = db.execute(
                        """
                        SELECT payload_json FROM sequence_caption_states
                        WHERE project_path_norm = ? AND sequence_id = ?
                        """,
                        (proj_norm, seq_id),
                    ).fetchone()
                if not row:
                    row = db.execute(
                        """
                        SELECT payload_json FROM sequence_caption_states
                        WHERE sequence_id = ? ORDER BY updated_at DESC LIMIT 1
                        """,
                        (seq_id,),
                    ).fetchone()
                if row:
                    try:
                        parsed = json.loads(row["payload_json"])
                        if isinstance(parsed, dict) and parsed.get("words"):
                            draft_state = parsed
                            draft_source = "sequence_draft"
                    except Exception:  # noqa: BLE001
                        pass

            # Name-based fallback only if neither timeline overlay nor sequence_id matched
            name_state: Optional[dict[str, Any]] = None
            if not resolved_overlays and not draft_state and seq_name:
                rows = db.execute(
                    """
                    SELECT payload_json FROM sequence_caption_states
                    WHERE LOWER(sequence_name) = LOWER(?) AND word_count > 0
                    ORDER BY updated_at DESC LIMIT 2
                    """,
                    (seq_name,),
                ).fetchall()
                if rows:
                    try:
                        parsed = json.loads(rows[0]["payload_json"])
                        if isinstance(parsed, dict) and parsed.get("words"):
                            name_state = parsed
                    except Exception:  # noqa: BLE001
                        pass

        # Choose the best overlay clip from resolved_overlays
        chosen_overlay: Optional[dict[str, Any]] = None
        if resolved_overlays:
            if pref_norm:
                for ro in resolved_overlays:
                    if normalize_path_key(ro["path"]) == pref_norm:
                        chosen_overlay = ro
                        break
            if not chosen_overlay:
                # Prefer enabled overlay covering the current playhead, highest track first
                at_playhead = [
                    ro for ro in resolved_overlays
                    if not ro["disabled"] and ro["start"] - 0.05 <= playhead <= ro["end"] + 0.05
                ]
                if at_playhead:
                    at_playhead.sort(key=lambda r: (r["track"], r["summary"].get("updated_at", 0)), reverse=True)
                    chosen_overlay = at_playhead[0]
                else:
                    enabled = [ro for ro in resolved_overlays if not ro["disabled"]] or resolved_overlays
                    enabled.sort(key=lambda r: (r["summary"].get("updated_at", 0), r["track"]), reverse=True)
                    chosen_overlay = enabled[0]

        public_overlays = [
            {
                "path": ro["path"],
                "name": ro["name"],
                "track": ro["track"],
                "track_name": ro["track_name"],
                "start": ro["start"],
                "end": ro["end"],
                "disabled": ro["disabled"],
                "word_count": ro["summary"]["word_count"],
                "emphasis_count": ro["summary"]["emphasis_count"],
                "preset_name": ro["summary"]["preset_name"],
                "motion_preset": ro["summary"]["motion_preset"],
            }
            for ro in resolved_overlays
        ]

        # Decide between explicit overlay selection, newer draft, timeline overlay, or name match
        if chosen_overlay and pref_norm:
            snap = chosen_overlay["snapshot"]
            return {
                "found": True,
                "source": "timeline_overlay",
                "state": snap,
                "summary": chosen_overlay["summary"],
                "resolved_overlays": public_overlays,
                "legacy_overlays": legacy_overlays,
            }

        if chosen_overlay and draft_state:
            draft_ts = float(draft_state.get("updated_at") or 0.0)
            ov_ts = float(chosen_overlay["snapshot"].get("saved_at") or chosen_overlay["snapshot"].get("updated_at") or 0.0)
            same_overlay = normalize_path_key(draft_state.get("overlay_path")) == normalize_path_key(chosen_overlay["path"])
            if same_overlay and draft_ts > ov_ts + 1.0:
                return {
                    "found": True,
                    "source": "sequence_draft",
                    "state": draft_state,
                    "summary": _summarize_state(draft_state, {"track_name": chosen_overlay["track_name"]}),
                    "resolved_overlays": public_overlays,
                    "legacy_overlays": legacy_overlays,
                }
            return {
                "found": True,
                "source": "timeline_overlay",
                "state": chosen_overlay["snapshot"],
                "summary": chosen_overlay["summary"],
                "resolved_overlays": public_overlays,
                "legacy_overlays": legacy_overlays,
            }

        if chosen_overlay:
            return {
                "found": True,
                "source": "timeline_overlay",
                "state": chosen_overlay["snapshot"],
                "summary": chosen_overlay["summary"],
                "resolved_overlays": public_overlays,
                "legacy_overlays": legacy_overlays,
            }

        if draft_state:
            return {
                "found": True,
                "source": draft_source,
                "state": draft_state,
                "summary": _summarize_state(draft_state),
                "resolved_overlays": public_overlays,
                "legacy_overlays": legacy_overlays,
            }

        if name_state:
            return {
                "found": True,
                "source": "sequence_name_match",
                "state": name_state,
                "summary": _summarize_state(name_state),
                "resolved_overlays": public_overlays,
                "legacy_overlays": legacy_overlays,
            }

        return {
            "found": False,
            "source": "none",
            "state": None,
            "summary": None,
            "resolved_overlays": public_overlays,
            "legacy_overlays": legacy_overlays,
        }

    # ── Persistent Proper-Noun / Vocabulary Glossary ──────────────────

    def get_glossary(self, scope: str = "global") -> dict[str, Any]:
        key = str(scope or "global").strip()[:100] or "global"
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT terms_text, updated_at FROM caption_glossary WHERE scope = ?",
                (key,),
            ).fetchone()
        if not row:
            return {"scope": key, "terms": "", "updated_at": 0}
        return {"scope": key, "terms": row["terms_text"], "updated_at": row["updated_at"]}

    def save_glossary(self, terms_text: str, scope: str = "global") -> dict[str, Any]:
        key = str(scope or "global").strip()[:100] or "global"
        cleaned = str(terms_text or "").strip()[:16_000]
        now = time.time()
        with closing(self._connect()) as db, db:
            db.execute(
                """
                INSERT INTO caption_glossary (scope, terms_text, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(scope) DO UPDATE SET
                    terms_text = excluded.terms_text,
                    updated_at = excluded.updated_at
                """,
                (key, cleaned, now),
            )
        return {"scope": key, "terms": cleaned, "updated_at": now}

    # ── Extension-Wide Persistent Color Swatches (Color Storer) ───────

    @staticmethod
    def _normalize_hex_color(raw: str) -> str:
        s = str(raw or "").strip().lower()
        if s.startswith("#"):
            s = s[1:]
        if len(s) == 3 and all(c in "0123456789abcdef" for c in s):
            s = "".join(c * 2 for c in s)
        if len(s) == 8 and all(c in "0123456789abcdef" for c in s):
            s = s[:6]
        if len(s) != 6 or not all(c in "0123456789abcdef" for c in s):
            raise ValueError(f"Invalid hex color: {raw!r}")
        return f"#{s}"

    def list_color_swatches(self) -> dict[str, Any]:
        with closing(self._connect()) as db:
            rows = db.execute(
                """
                SELECT id, hex, name, group_name, sort_order, created_at
                FROM saved_color_swatches
                ORDER BY sort_order ASC, created_at DESC
                """
            ).fetchall()
        swatches = [
            {
                "id": r["id"],
                "hex": r["hex"],
                "name": r["name"],
                "group": r["group_name"],
                "sort_order": r["sort_order"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
        groups: list[str] = []
        for sw in swatches:
            g = sw["group"] or "Saved"
            if g not in groups:
                groups.append(g)
        if "Saved" not in groups:
            groups.insert(0, "Saved")
        return {"swatches": swatches, "groups": groups}

    def save_color_swatch(
        self,
        *,
        hex_color: str,
        name: str = "",
        group_name: str = "Saved",
        swatch_id: str = "",
    ) -> dict[str, Any]:
        import uuid as _uuid

        norm_hex = self._normalize_hex_color(hex_color)
        clean_name = str(name or "").strip()[:60]
        clean_group = str(group_name or "Saved").strip()[:48] or "Saved"
        now = time.time()

        with closing(self._connect()) as db, db:
            # Avoid exact duplicates within the same group; update name/timestamp if identical hex exists
            existing = None
            if swatch_id:
                existing = db.execute(
                    "SELECT id, sort_order FROM saved_color_swatches WHERE id = ?",
                    (swatch_id.strip(),),
                ).fetchone()
            if not existing:
                existing = db.execute(
                    "SELECT id, sort_order FROM saved_color_swatches WHERE lower(hex) = ? AND lower(group_name) = ?",
                    (norm_hex.lower(), clean_group.lower()),
                ).fetchone()

            if existing:
                sid = existing["id"]
                sort_order = existing["sort_order"]
                db.execute(
                    """
                    UPDATE saved_color_swatches
                    SET hex = ?, name = CASE WHEN ? != '' THEN ? ELSE name END,
                        group_name = ?, created_at = ?
                    WHERE id = ?
                    """,
                    (norm_hex, clean_name, clean_name, clean_group, now, sid),
                )
            else:
                sid = (swatch_id or f"sw_{_uuid.uuid4().hex[:12]}").strip()
                max_row = db.execute("SELECT COALESCE(MAX(sort_order), -1) AS m FROM saved_color_swatches").fetchone()
                sort_order = int(max_row["m"]) + 1 if max_row else 0
                db.execute(
                    """
                    INSERT INTO saved_color_swatches (id, hex, name, group_name, sort_order, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (sid, norm_hex, clean_name, clean_group, sort_order, now),
                )
            row = db.execute(
                "SELECT id, hex, name, group_name, sort_order, created_at FROM saved_color_swatches WHERE id = ?",
                (sid,),
            ).fetchone()

        swatch = {
            "id": row["id"],
            "hex": row["hex"],
            "name": row["name"],
            "group": row["group_name"],
            "sort_order": row["sort_order"],
            "created_at": row["created_at"],
        }
        return {"swatch": swatch, **self.list_color_swatches()}

    def delete_color_swatch(self, swatch_id: str) -> dict[str, Any]:
        sid = str(swatch_id or "").strip()
        with closing(self._connect()) as db, db:
            cur = db.execute("DELETE FROM saved_color_swatches WHERE id = ?", (sid,))
            deleted = cur.rowcount > 0
        return {"deleted": sid if deleted else None, **self.list_color_swatches()}
