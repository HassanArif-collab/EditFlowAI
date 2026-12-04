from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4


LOOK_GROUPS = ("style", "motion", "layout", "grouping", "timing")


class CaptionLookLibrary:
    def __init__(self, path: Path):
        self.path = path

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        try:
            db.execute("""CREATE TABLE IF NOT EXISTS looks (
                id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                legacy_key TEXT UNIQUE, deleted INTEGER NOT NULL DEFAULT 0
            )""")
        except Exception:
            db.close()
            raise
        return db

    @staticmethod
    def _payload(look: dict) -> str:
        name = look.get("name")
        if not isinstance(name, str) or not 0 < len(name.strip()) <= 100:
            raise ValueError("Give the look a name of 1–100 characters.")
        if not isinstance(look.get("style"), dict) or not look["style"]:
            raise ValueError("The look has no caption style.")
        payload = {"name": name.strip()}
        for group in LOOK_GROUPS:
            value = look.get(group, {})
            if not isinstance(value, dict):
                raise ValueError(f"Invalid look settings: {group}.")
            payload[group] = value
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
        if len(text.encode("utf-8")) > 32_768:
            raise ValueError("The look settings are too large.")
        return text

    @staticmethod
    def _look(look_id: str, payload: str) -> dict:
        return {"id": look_id, "isUser": True, **json.loads(payload)}

    def list(self) -> list[dict]:
        with closing(self._connect()) as db:
            return [self._look(*row) for row in db.execute(
                "SELECT id, payload FROM looks WHERE deleted = 0 ORDER BY rowid"
            )]

    def save(self, look: dict) -> dict:
        payload = self._payload(look)
        look_id = look.get("id")
        if not isinstance(look_id, str) or not re.fullmatch(r"user_[a-f0-9]{32}", look_id):
            raise ValueError("A new look needs a valid save ID.")
        with closing(self._connect()) as db, db:
            db.execute("INSERT OR IGNORE INTO looks (id, payload) VALUES (?, ?)", (look_id, payload))
            existing = db.execute("SELECT payload, deleted FROM looks WHERE id = ?", (look_id,)).fetchone()
            if existing != (payload, 0):
                raise ValueError("The save ID belongs to a different or deleted look.")
        return self._look(look_id, payload)

    def update(self, look_id: str, look: dict) -> dict:
        if not isinstance(look_id, str) or not re.fullmatch(r"user_[a-zA-Z0-9_-]{1,80}", look_id):
            raise ValueError("Invalid look ID.")
        payload = self._payload(look)
        with closing(self._connect()) as db, db:
            row = db.execute("SELECT deleted FROM looks WHERE id = ?", (look_id,)).fetchone()
            if not row or row[0]:
                raise KeyError(look_id)
            db.execute("UPDATE looks SET payload = ? WHERE id = ? AND deleted = 0", (payload, look_id))
        return self._look(look_id, payload)

    def import_legacy(self, looks: list[dict], *, restore: bool = False) -> dict:
        imported, skipped = 0, 0
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for look in looks:
                try:
                    payload = self._payload(look)
                except (ValueError, UnicodeError, RecursionError):
                    skipped += 1
                    continue
                old_id = look.get("id")
                legacy_key = hashlib.sha256(json.dumps([old_id, payload], ensure_ascii=True, sort_keys=True).encode()).hexdigest()
                previous = db.execute("SELECT id, deleted FROM looks WHERE legacy_key = ?", (legacy_key,)).fetchone()
                if previous:
                    if restore and previous[1]:
                        db.execute("UPDATE looks SET deleted = 0 WHERE id = ?", (previous[0],))
                        imported += 1
                    continue
                if isinstance(old_id, str):
                    exact = db.execute("SELECT payload, deleted FROM looks WHERE id = ?", (old_id,)).fetchone()
                    if exact and exact[0] == payload:
                        if restore and exact[1]:
                            db.execute("UPDATE looks SET deleted = 0 WHERE id = ?", (old_id,))
                            imported += 1
                        continue
                look_id = old_id if isinstance(old_id, str) and re.fullmatch(r"user_[a-zA-Z0-9_-]{1,80}", old_id) else f"user_{uuid4().hex}"
                count = db.execute("INSERT OR IGNORE INTO looks (id, payload, legacy_key) VALUES (?, ?, ?)",
                                   (look_id, payload, legacy_key)).rowcount
                if not count:
                    count = db.execute("INSERT OR IGNORE INTO looks (id, payload, legacy_key) VALUES (?, ?, ?)",
                                       (f"user_{uuid4().hex}", payload, legacy_key)).rowcount
                imported += count
        return {"looks": self.list(), "imported": imported, "skipped": skipped}

    def delete(self, look_id: str) -> bool:
        with closing(self._connect()) as db, db:
            return bool(db.execute("UPDATE looks SET deleted = 1 WHERE id = ?", (look_id,)).rowcount)
