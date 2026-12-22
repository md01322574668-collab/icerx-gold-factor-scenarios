"""Small local-input and state helpers shared by GoldMind operator entry points."""

from __future__ import annotations

import os
from pathlib import Path

MAX_INPUT_BYTES = 2 * 1024 * 1024


def edition_path(override: str | Path | None = None) -> Path:
    """Use an operator-assigned path or an ordinary user-local state location."""
    configured = (
        override or os.environ.get("ICERX_GOLD_EDITION_DB") or os.environ.get("ICERX_GOLD_EDITION_STORE")
    )
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".cache" / "icerx-gold" / "editions.sqlite3"


def read_json_bytes(path: Path) -> bytes:
    """Read local, regular operator files only, with a fixed parser size cap."""
    if not path.is_file():
        raise ValueError("Expected a regular local JSON file.")
    with path.open("rb") as source:
        raw = source.read(MAX_INPUT_BYTES + 1)
    if not raw or len(raw) > MAX_INPUT_BYTES:
        raise ValueError("JSON file is empty or exceeds the 2 MiB limit.")
    return raw


def open_edition_store(override: str | Path | None = None, *, read_only: bool = False):
    from icerx_gold.infrastructure.storage import SQLiteRepository
    from icerx_gold.scenarios.editions import EditionStore

    path = edition_path(override)
    return EditionStore(path, repository=SQLiteRepository(path, read_only=read_only))


def scorecard_observations_path(override: str | Path | None = None) -> Path | None:
    configured = override or os.environ.get("ICERX_GOLD_SCORECARD_OBSERVATIONS")
    return Path(configured).expanduser() if configured else None
