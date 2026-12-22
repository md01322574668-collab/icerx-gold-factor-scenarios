"""Short-lived, opt-in SSE journal. The operator process is the retention boundary."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from time import time

from ..infrastructure.storage import BaseCheckpointRepository, CheckpointRecord, SQLiteRepository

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

    def __init__(
        self,
        capacity: int = 16,
        ttl: float = 300,
        path: Path | None = None,
        *,
        repository: BaseCheckpointRepository | None = None,
    ):
        self.capacity = capacity
        self.ttl = ttl
        self.entries: dict[str, Checkpoint] = {}
        self.path = path
        self.repository = (
            repository if repository is not None else (SQLiteRepository(path) if path is not None else None)
        )
        if self.repository is not None:
            self.repository.initialize_checkpoints(time())

    def _write(self, digest: str, entry: Checkpoint) -> None:
        assert self.repository is not None
        self.repository.update_checkpoint(digest, CheckpointRecord(entry.expires, entry.done, entry.frames))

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
        if self.repository is not None:
            self.repository.insert_checkpoint(digest, entry.expires, time(), self.capacity)
            entry.persist = lambda value: self._write(digest, value)
        self.entries[digest] = entry
        return key, entry

    def find(self, key: str) -> Checkpoint | None:
        self._prune()
        digest = sha256(key.encode()).hexdigest()
        local = self.entries.get(digest)
        if local is not None or self.repository is None:
            return local
        record = self.repository.read_checkpoint(digest, time())
        if record is None:
            return None
        frames = list(record.frames)
        if not record.done:
            frames.append(INTERRUPTED)
        return Checkpoint(record.expires, frames=frames, done=True)
