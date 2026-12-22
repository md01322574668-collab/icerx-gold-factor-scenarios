"""Fresh-only exact-query cache. SQLite is opt-in; no silent stale reuse."""

from __future__ import annotations

import sqlite3
import time
from collections import OrderedDict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from threading import Lock

from pydantic import ValidationError

from ..domain.models import HistoricalSeries

_MAX_PAYLOAD = 2 * 1024 * 1024
_MAX_DISK_ROWS = 256


class ObservationCache:
    """Bounded memory LRU with an optional operator-controlled SQLite file."""

    def __init__(self, path: str | Path | None = None, *, ttl_seconds: int = 300, entries: int = 32):
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 86400:
            raise ValueError("Cache TTL must be 1–86400 seconds.")
        if type(entries) is not int or not 1 <= entries <= 128:
            raise ValueError("Memory cache must contain 1–128 entries.")
        self.path = Path(path) if path is not None else None
        self.ttl = ttl_seconds
        self.entries = entries
        self._memory: OrderedDict[str, tuple[float, HistoricalSeries]] = OrderedDict()
        self._lock = Lock()

    def _remember(self, key: str, stored: float, series: HistoricalSeries) -> None:
        with self._lock:
            self._memory[key] = (stored, series)
            self._memory.move_to_end(key)
            if len(self._memory) > self.entries:
                self._memory.popitem(last=False)

    def _fresh(self, stored: float) -> bool:
        return 0 <= time.time() - stored < self.ttl

    def get(self, key: str) -> HistoricalSeries | None:
        with self._lock:
            cached = self._memory.get(key)
            if cached:
                if self._fresh(cached[0]):
                    self._memory.move_to_end(key)
                    return cached[1]
                del self._memory[key]
        if self.path is None or not self.path.is_file():
            return None
        try:
            with closing(sqlite3.connect(self.path, timeout=0.2)) as db:
                row = db.execute(
                    "SELECT stored,digest,payload FROM observations WHERE key=? AND length(payload)<=?",
                    (key, _MAX_PAYLOAD),
                ).fetchone()
            if not row or not self._fresh(row[0]) or sha256(row[2]).hexdigest() != row[1]:
                return None
            series = HistoricalSeries.model_validate_json(row[2])
        except (sqlite3.Error, OSError, ValidationError, TypeError):
            return None
        self._remember(key, row[0], series)
        return series

    def put(self, key: str, series: HistoricalSeries) -> None:
        stored = time.time()
        self._remember(key, stored, series)
        if self.path is None:
            return
        payload = series.model_dump_json().encode()
        if len(payload) > _MAX_PAYLOAD:
            return
        try:
            self.path.parent.mkdir(exist_ok=True, parents=True)
            with closing(sqlite3.connect(self.path, timeout=0.2)) as db, db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS observations "
                    "(key TEXT PRIMARY KEY, stored REAL, digest TEXT, payload BLOB)"
                )
                db.execute(
                    "INSERT OR REPLACE INTO observations VALUES (?,?,?,?)",
                    (key, stored, sha256(payload).hexdigest(), payload),
                )
                db.execute(
                    "DELETE FROM observations WHERE stored<? OR key IN (SELECT key FROM observations "
                    "ORDER BY stored DESC, key DESC LIMIT -1 OFFSET ?)",
                    (stored - self.ttl, _MAX_DISK_ROWS),
                )
        except (sqlite3.Error, OSError):
            # Local cache failures do not invalidate a fresh, validated source response.
            return
