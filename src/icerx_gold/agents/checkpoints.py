"""Short-lived, opt-in SSE journal. The operator process is the retention boundary."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import AsyncIterator, Callable
from contextlib import closing
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from time import time

MAX_EVENTS = 16
MAX_FRAME_BYTES = 16_384
INTERRUPTED = (
    'event: error\ndata: {"code":"checkpoint_interrupted",'
    '"message":"The original process stopped before completing research. No run was restarted."}\n\n'
)


@dataclass
class Checkpoint:
    expires: float
    frames: list[str] = field(default_factory=list)
    done: bool = False
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    producer: asyncio.Task | None = None
    persist: Callable[[Checkpoint], None] | None = None

    def append(self, frame: str) -> None:
        # Reserve one final slot for the producer's sanitized terminal error.
        if len(self.frames) >= MAX_EVENTS - 1 or len(frame.encode()) > MAX_FRAME_BYTES:
            raise ValueError("checkpoint frame budget exceeded")
        self.frames.append(frame)
        self.changed.set()
        if self.persist is not None and not frame.startswith(("event: result\n", "event: error\n")):
            self.persist(self)

    def terminate(self, error: str | None = None) -> None:
        if error is not None:
            self.frames.append(error)
        self.done = True
        self.changed.set()
        if self.persist is not None:
            self.persist(self)

    async def read(self, cursor: int) -> AsyncIterator[str]:
        while True:
            while cursor < len(self.frames):
                frame = self.frames[cursor]
                cursor += 1
                yield f"id: {cursor}\n{frame}"
            if self.done:
                return
            self.changed.clear()
            await self.changed.wait()


class CheckpointStore:
    """Single-worker journal; SQLite is explicitly opt-in, with short retention."""

    def __init__(self, capacity: int = 16, ttl: float = 300, path: Path | None = None):
        self.capacity = capacity
        self.ttl = ttl
        self.entries: dict[str, Checkpoint] = {}
        self.path = path
        if path is not None:
            with closing(self._db()) as db, db:
                db.execute("""CREATE TABLE IF NOT EXISTS research_checkpoint (
                    digest TEXT PRIMARY KEY, expires REAL NOT NULL,
                    done INTEGER NOT NULL, frames TEXT NOT NULL
                )""")
                db.execute("DELETE FROM research_checkpoint WHERE expires <= ?", (time(),))

    def _db(self) -> sqlite3.Connection:
        assert self.path is not None
        db = sqlite3.connect(self.path, timeout=0.25)
        db.execute("PRAGMA secure_delete=ON")
        return db

    def _write(self, digest: str, entry: Checkpoint) -> None:
        with closing(self._db()) as db, db:
            db.execute(
                "UPDATE research_checkpoint SET done = ?, frames = ? WHERE digest = ?",
                (entry.done, json.dumps(entry.frames), digest),
            )

    def _prune(self) -> None:
        now = time()
        for key, entry in list(self.entries.items()):
            if entry.done and entry.expires <= now:
                del self.entries[key]

    def open(self) -> tuple[str, Checkpoint]:
        self._prune()
        if len(self.entries) >= self.capacity:
            raise OverflowError("checkpoint capacity reached")
        key = token_urlsafe(24)
        digest = sha256(key.encode()).hexdigest()
        entry = Checkpoint(time() + self.ttl)
        if self.path is not None:
            with closing(self._db()) as db, db:
                db.execute("DELETE FROM research_checkpoint WHERE expires <= ?", (time(),))
                cursor = db.execute(
                    "INSERT INTO research_checkpoint SELECT ?, ?, 0, '[]' "
                    "WHERE (SELECT count(*) FROM research_checkpoint) < ?",
                    (digest, entry.expires, self.capacity),
                )
                if cursor.rowcount != 1:
                    raise OverflowError("checkpoint capacity reached")
            entry.persist = lambda value: self._write(digest, value)
        self.entries[digest] = entry
        return key, entry

    def find(self, key: str) -> Checkpoint | None:
        self._prune()
        digest = sha256(key.encode()).hexdigest()
        local = self.entries.get(digest)
        if local is not None or self.path is None:
            return local
        with closing(self._db()) as db, db:
            db.execute("DELETE FROM research_checkpoint WHERE expires <= ?", (time(),))
            row = db.execute(
                "SELECT expires, done, frames FROM research_checkpoint WHERE digest = ?", (digest,)
            ).fetchone()
        if row is None:
            return None
        expires, done, encoded = row
        frames = json.loads(encoded)
        if not done:
            frames.append(INTERRUPTED)
        return Checkpoint(expires, frames=frames, done=True)
