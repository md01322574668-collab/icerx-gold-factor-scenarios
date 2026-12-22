"""Locally prepared transformed edition; it is never distributed with the software."""

import os
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel

from ..gold_models import Asset, Dataset, Month, Positive, Source
from .compare import ASSETS, ComparativeDataset, DataEdition, Mode

TRANSFORM = "Each asset's source benchmark divided by its January 2019 benchmark × 100, rounded to eight decimals. No raw benchmarks are bundled."
PUBLISHER = "https://www.worldbank.org/en/research/commodity-markets"
CATALOG = "https://datacatalog.worldbank.org/search/dataset/0038238/commodity-prices-history-and-projections"


class FrozenArtifact(BaseModel):
    schema_version: int
    citation: str
    attribution: str
    transform: str
    source: Source
    base_month: Month
    levels: dict[Month, dict[Asset, Positive]]


def frozen_path() -> Path:
    explicit = os.getenv("GOLD_EDITION_PATH")
    if explicit:
        return Path(explicit).expanduser()
    cache_home = Path(os.getenv("XDG_CACHE_HOME", str(Path.home() / ".cache")))
    return cache_home / "icerx-gold" / "workbench-edition.json"


def frozen_edition(path: Path | None = None) -> ComparativeDataset:
    artifact = path if path is not None else frozen_path()
    with artifact.open("rb") as handle:
        raw = handle.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError("Frozen edition exceeds its size limit.")
    snapshot = FrozenArtifact.model_validate_json(raw)
    dates = sorted(snapshot.levels)
    url = urlsplit(snapshot.source.source_url or "")
    fingerprint = snapshot.source.workbook_sha256
    if (
        not dates
        or snapshot.schema_version != 1
        or dates[0] != "2019-01"
        or dates[-1] != "2025-12"
        or snapshot.base_month != dates[0]
        or snapshot.source.mode != "live"
        or snapshot.source.downloaded_at is None
        or snapshot.source.downloaded_at.tzinfo is None
        or url.scheme != "https"
        or url.hostname != "thedocs.worldbank.org"
        or url.username
        or url.password
        or len(fingerprint) != 64
        or any(c not in "0123456789abcdef" for c in fingerprint)
        or snapshot.transform != TRANSFORM
        or snapshot.levels[dates[0]] != {a: 100 for a in ASSETS}
    ):
        raise ValueError("Frozen edition is inconsistent with its provenance contract.")
    return ComparativeDataset(
        edition=DataEdition(
            mode="frozen",
            source=snapshot.source,
            first=dates[0],
            last=dates[-1],
            transform=snapshot.transform,
            artifact_sha256=sha256(raw).hexdigest(),
        ),
        levels=snapshot.levels,
    )


def from_dataset(dataset: Dataset, mode: Mode) -> ComparativeDataset:
    dates = sorted(dataset.prices)
    if not dates:
        raise ValueError("Source contained no monthly series.")
    return ComparativeDataset(
        edition=DataEdition(
            mode=mode,
            source=dataset.source,
            first=dates[0],
            last=dates[-1],
            transform="Source benchmark levels normalized within selected periods at calculation time.",
        ),
        levels=dataset.prices,
    )
