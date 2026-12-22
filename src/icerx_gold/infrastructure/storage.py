"""SQLite schema and connection lifecycle for immutable local scenario payloads."""

import sqlite3
from pathlib import Path


def open_edition_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=3)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("""CREATE TABLE IF NOT EXISTS scenario_editions (
            edition_id TEXT PRIMARY KEY, content_sha256 TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL, mode TEXT NOT NULL,
            run_sha256 TEXT NOT NULL, payload BLOB NOT NULL
        ) WITHOUT ROWID""")
        return conn
    except Exception:
        conn.close()
        raise
