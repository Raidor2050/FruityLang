"""The journal: every plan FruityLang ran, so it can be shown, re-run and undone.

SQLite (stdlib) at ``~/FruityLang/journal.db``. Only the daemon writes it
(decision D14). Rows are append-only apart from their status.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created     REAL NOT NULL,
    source      TEXT NOT NULL,          -- 'run', 'command', 'undo'
    name        TEXT NOT NULL,
    input       TEXT,                   -- what the user typed, or the script path
    dsl         TEXT,
    plan        TEXT NOT NULL,          -- Plan as JSON
    results     TEXT NOT NULL,          -- per-step results (with `before`) as JSON
    undo        TEXT NOT NULL,          -- FL undo history {before, after}
    status      TEXT NOT NULL,          -- done | failed | undone
    detail      TEXT,                   -- failure or undo report as JSON
    fake        INTEGER NOT NULL DEFAULT 0,
    session     TEXT NOT NULL DEFAULT '',  -- daemon instance + FL project: undo stays inside it
    updated     REAL
);
CREATE INDEX IF NOT EXISTS entries_status ON entries(status, id);

"""


@dataclass(frozen=True)
class Entry:
    id: int
    created: float
    source: str
    name: str
    input: str | None
    dsl: str | None
    plan: dict[str, Any]
    results: list[Any]
    undo: dict[str, Any]
    status: str
    detail: dict[str, Any] | None
    fake: bool
    session: str = ""

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "created": self.created,
            "source": self.source,
            "name": self.name,
            "input": self.input,
            "status": self.status,
            "steps": len(self.plan.get("steps", [])),
            "fake": self.fake,
        }


class Journal:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")  # WAL: no fsync per commit, still crash-safe
        self._db.executescript(SCHEMA)
        self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # what a killed one left beside it
        self._migrate()

    def _migrate(self) -> None:
        """Add columns that newer versions use to journals made by older ones."""
        have = {row[1] for row in self._db.execute("PRAGMA table_info(entries)")}
        with self._db:
            if "session" not in have:
                self._db.execute("ALTER TABLE entries ADD COLUMN session TEXT NOT NULL DEFAULT ''")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def add(
        self,
        *,
        source: str,
        name: str,
        plan: dict[str, Any],
        results: list[Any],
        undo: dict[str, Any],
        status: str,
        input: str | None = None,
        dsl: str | None = None,
        detail: dict[str, Any] | None = None,
        fake: bool = False,
        session: str = "",
    ) -> int:
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO entries (created, source, name, input, dsl, plan, results, undo,"
                " status, detail, fake, session) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    time.time(),
                    source,
                    name,
                    input,
                    dsl,
                    json.dumps(plan),
                    json.dumps(results),
                    json.dumps(undo),
                    status,
                    json.dumps(detail) if detail is not None else None,
                    int(fake),
                    session,
                ),
            )
            return int(cur.lastrowid or 0)

    def set_status(self, entry_id: int, status: str, detail: dict[str, Any] | None = None) -> None:
        with self._lock, self._db:
            self._db.execute(
                "UPDATE entries SET status=?, detail=?, updated=? WHERE id=?",
                (status, json.dumps(detail) if detail is not None else None, time.time(), entry_id),
            )

    def get(self, entry_id: int) -> Entry | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM entries WHERE id=?", (entry_id,)).fetchone()
        return _entry(row) if row else None

    def last_undoable(self, *, fake: bool, session: str) -> Entry | None:
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM entries WHERE status='done' AND source!='undo' AND fake=?"
                " AND session=? ORDER BY id DESC LIMIT 1",
                (int(fake), session),
            ).fetchone()
        return _entry(row) if row else None

    def recent(self, limit: int = 20, *, fake: bool | None = None) -> list[Entry]:
        sql = "SELECT * FROM entries"
        args: tuple[Any, ...] = ()
        if fake is not None:
            sql += " WHERE fake=?"
            args = (int(fake),)
        with self._lock:
            rows = self._db.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
        return [_entry(r) for r in rows]


def _entry(row: sqlite3.Row) -> Entry:
    return Entry(
        id=row["id"],
        created=row["created"],
        source=row["source"],
        name=row["name"],
        input=row["input"],
        dsl=row["dsl"],
        plan=json.loads(row["plan"]),
        results=json.loads(row["results"]),
        undo=json.loads(row["undo"]),
        status=row["status"],
        detail=json.loads(row["detail"]) if row["detail"] else None,
        fake=bool(row["fake"]),
        session=row["session"],
    )
