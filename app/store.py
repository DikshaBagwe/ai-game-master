"""SQLite storage, so games survive a restart.

A session record is {"state": ..., "pending": ...}, where `pending` holds a
question the player has not answered yet.
"""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            for table in ("sessions", "saves"):
                db.execute(
                    f"CREATE TABLE IF NOT EXISTS {table} (id TEXT PRIMARY KEY, data TEXT NOT NULL)"
                )

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:  # commits on success, rolls back on error
                yield db
        finally:
            db.close()

    def _get(self, table: str, session_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(f"SELECT data FROM {table} WHERE id = ?", (session_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def _put(self, table: str, session_id: str, record: dict) -> None:
        with self._connect() as db:
            db.execute(
                f"INSERT OR REPLACE INTO {table} (id, data) VALUES (?, ?)",
                (session_id, json.dumps(record)),
            )

    def get_session(self, session_id: str) -> dict | None:
        return self._get("sessions", session_id)

    def put_session(self, session_id: str, record: dict) -> None:
        self._put("sessions", session_id, record)

    def get_save(self, session_id: str) -> dict | None:
        return self._get("saves", session_id)

    def put_save(self, session_id: str, record: dict) -> None:
        self._put("saves", session_id, record)
