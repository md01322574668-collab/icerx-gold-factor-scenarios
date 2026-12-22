"""Repository contracts and the zero-dependency SQLite adapter.

Storage owns persistence, table layout, transactions and bounded payload reads.
Scenario integrity, retention policy and event presentation remain with callers.
The unchanged table names and columns allow existing archives to be reused.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

# A journal has at most sixteen 16-KiB UTF-8 frames. JSON escaping can
# multiply encoded length; cap corrupted or manually modified records.
_MAX_CHECKPOINT_JSON = 2 * 1024 * 1024


@dataclass(frozen=True)
class SnapshotRecord:
    edition_id: str
    content_sha256: str
    created_at: str
    mode: str
    run_sha256: str
    payload: bytes


@dataclass(frozen=True)
class CheckpointRecord:
    expires: float
    done: bool
    frames: list[str]


class BaseSnapshotRepository(Protocol):
    """Raw immutable snapshot I/O; the service verifies content digests."""

    def insert_snapshot(self, record: SnapshotRecord) -> None: ...
    def list_snapshots(self, limit: int) -> list[dict[str, Any]]: ...
    def read_snapshot(self, edition_id: str, max_bytes: int) -> dict[str, Any] | None: ...


class BaseCheckpointRepository(Protocol):
    """Durable, bounded event journal I/O keyed by a bearer-token digest."""

    def initialize_checkpoints(self, now: float) -> None: ...
    def insert_checkpoint(self, digest: str, expires: float, now: float, capacity: int) -> None: ...
    def update_checkpoint(self, digest: str, record: CheckpointRecord) -> None: ...
    def read_checkpoint(self, digest: str, now: float) -> CheckpointRecord | None: ...


def open_edition_db(path: Path) -> sqlite3.Connection:
    """Open an existing archive or initialize its original on-disk schema."""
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


class SQLiteRepository(BaseSnapshotRepository, BaseCheckpointRepository):
    """Both repository interfaces can share a single operator-owned database.

    The two tables retain their original schemas. Each operation opens and closes
    a bounded connection; checkpoint writes use secure_delete and a short lock
    timeout independently of immutable archive reads.
    """

    def __init__(self, path: str | Path, *, read_only: bool = False):
        self.path = Path(path)
        self.read_only = read_only

    def _snapshot_db(self) -> sqlite3.Connection:
        if not self.read_only:
            return open_edition_db(self.path)
        conn = sqlite3.connect(self.path.absolute().as_uri() + "?mode=ro", uri=True, timeout=3)
        conn.row_factory = sqlite3.Row
        return conn

    def insert_snapshot(self, record: SnapshotRecord) -> None:
        with closing(self._snapshot_db()) as db, db:
            db.execute(
                """INSERT OR IGNORE INTO scenario_editions
                (edition_id,content_sha256,created_at,mode,run_sha256,payload)
                VALUES (?,?,?,?,?,?)""",
                (
                    record.edition_id,
                    record.content_sha256,
                    record.created_at,
                    record.mode,
                    record.run_sha256,
                    record.payload,
                ),
            )

    @staticmethod
    def _has_table(db: sqlite3.Connection, name: str) -> bool:
        return (
            db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
            is not None
        )

    def list_snapshots(self, limit: int) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with closing(self._snapshot_db()) as db:
            if self.read_only and not self._has_table(db, "scenario_editions"):
                return []
            rows = db.execute(
                """SELECT edition_id,content_sha256,created_at,mode,run_sha256
                FROM scenario_editions ORDER BY created_at DESC,edition_id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def read_snapshot(self, edition_id: str, max_bytes: int) -> dict[str, Any] | None:
        if not self.path.exists():
            return None
        with closing(self._snapshot_db()) as db:
            if self.read_only and not self._has_table(db, "scenario_editions"):
                return None
            row = db.execute(
                """SELECT edition_id,content_sha256,created_at,mode,run_sha256,
                CASE WHEN length(payload)<=? THEN payload END AS payload
                FROM scenario_editions WHERE edition_id=?""",
                (max_bytes, edition_id),
            ).fetchone()
        return None if row is None else dict(row)

    def insert_forecast(
        self,
        registration_sha256: str,
        cohort_sha256: str,
        origin_date: str,
        horizon_days: int,
        payload: bytes,
    ) -> None:
        if len(payload) > 16 * 1024:
            raise ValueError("Forecast registration exceeds its storage budget.")
        with closing(self._snapshot_db()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS forecast_registrations (
                registration_sha256 TEXT PRIMARY KEY,
                cohort_sha256 TEXT NOT NULL, origin_date TEXT NOT NULL,
                horizon_days INTEGER NOT NULL, payload BLOB NOT NULL,
                UNIQUE (cohort_sha256, origin_date, horizon_days)
            ) WITHOUT ROWID""")
            db.execute(
                "INSERT INTO forecast_registrations VALUES (?,?,?,?,?)",
                (registration_sha256, cohort_sha256, origin_date, horizon_days, payload),
            )

    def read_forecasts(self, horizon_days: int, limit: int) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with closing(self._snapshot_db()) as db:
            if not self._has_table(db, "forecast_registrations"):
                return []
            rows = db.execute(
                """SELECT registration_sha256, cohort_sha256, origin_date, horizon_days,
                CASE WHEN length(payload)<=16384 THEN payload END AS payload
                FROM forecast_registrations WHERE horizon_days=?
                ORDER BY origin_date,cohort_sha256 LIMIT ?""",
                (horizon_days, limit + 1),
            ).fetchall()
            if len(rows) > limit:
                raise ValueError("Forecast archive exceeds the bounded scoring cohort limit.")
            return [dict(row) for row in rows]

    def _checkpoint_db(self) -> sqlite3.Connection:
        if self.read_only:
            raise ValueError("A read-only repository cannot manage checkpoints.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=0.25)
        try:
            db.execute("PRAGMA secure_delete=ON")
            return db
        except Exception:
            db.close()
            raise

    def initialize_checkpoints(self, now: float) -> None:
        with closing(self._checkpoint_db()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS research_checkpoint (
                digest TEXT PRIMARY KEY, expires REAL NOT NULL,
                done INTEGER NOT NULL, frames TEXT NOT NULL
            )""")
            db.execute("DELETE FROM research_checkpoint WHERE expires <= ?", (now,))

    def insert_checkpoint(self, digest: str, expires: float, now: float, capacity: int) -> None:
        with closing(self._checkpoint_db()) as db, db:
            db.execute("DELETE FROM research_checkpoint WHERE expires <= ?", (now,))
            cursor = db.execute(
                "INSERT INTO research_checkpoint SELECT ?, ?, 0, '[]' "
                "WHERE (SELECT count(*) FROM research_checkpoint) < ?",
                (digest, expires, capacity),
            )
            if cursor.rowcount != 1:
                raise OverflowError("checkpoint capacity reached")

    def update_checkpoint(self, digest: str, record: CheckpointRecord) -> None:
        with closing(self._checkpoint_db()) as db, db:
            db.execute(
                "UPDATE research_checkpoint SET done = ?, frames = ? WHERE digest = ?",
                (record.done, json.dumps(record.frames), digest),
            )

    def read_checkpoint(self, digest: str, now: float) -> CheckpointRecord | None:
        with closing(self._checkpoint_db()) as db, db:
            db.execute("DELETE FROM research_checkpoint WHERE expires <= ?", (now,))
            row = db.execute(
                "SELECT expires, done, CASE WHEN length(frames) <= ? THEN frames END "
                "FROM research_checkpoint WHERE digest = ?",
                (_MAX_CHECKPOINT_JSON, digest),
            ).fetchone()
        if row is None:
            return None
        expires, done, encoded = row
        try:
            frames = json.loads(encoded)
            if (
                not isinstance(frames, list)
                or len(frames) > 16
                or any(not isinstance(frame, str) or len(frame.encode("utf-8")) > 16_384 for frame in frames)
            ):
                raise ValueError("invalid frame budget")
            return CheckpointRecord(float(expires), bool(done), frames)
        except (ValueError, TypeError, UnicodeError) as exc:
            raise sqlite3.DatabaseError("Malformed checkpoint record") from exc
