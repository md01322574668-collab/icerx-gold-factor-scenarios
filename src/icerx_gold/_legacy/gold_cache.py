"""Last-known-good cache: atomic replace, bounded reads, observable freshness."""

import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock

from .gold_models import Dataset
from .gold_provider import DataUnavailable, Provider

MAX_CACHE_BYTES = 4 * 1024 * 1024


class Repository:
    def __init__(
        self,
        provider: Provider,
        path: Path,
        ttl: timedelta = timedelta(hours=24),
        max_stale: timedelta = timedelta(days=90),
    ):
        if ttl < timedelta(0) or max_stale < ttl:
            raise ValueError("Set 0 <= TTL <= max stale")
        self.provider = provider
        self.path = path
        self.ttl = ttl
        self.max_stale = max_stale
        self._lock = Lock()

    @staticmethod
    def _age(dataset: Dataset, now: datetime) -> timedelta:
        stamp = dataset.source.downloaded_at
        if stamp is None or stamp.tzinfo is None or stamp > now + timedelta(minutes=5):
            raise ValueError("Missing or invalid download timestamp")
        return max(timedelta(0), now - stamp)

    def _load(self) -> Dataset:
        with self.path.open("rb") as file:
            raw = file.read(MAX_CACHE_BYTES + 1)
        if len(raw) > MAX_CACHE_BYTES:
            raise ValueError("Cache exceeds the size limit")
        ds = Dataset.model_validate_json(raw)
        if ds.source.mode != "live" or not ds.prices or max(ds.prices) != ds.source.latest_observation:
            raise ValueError("Inconsistent cache metadata")
        return ds

    def _write(self, dataset: Dataset) -> None:
        body = dataset.model_dump_json().encode("utf-8")
        if len(body) > MAX_CACHE_BYTES:
            raise ValueError("Dataset exceeds the cache limit")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self.path.parent, prefix=".pink-sheet-", delete=False
            ) as handle:
                temporary = Path(handle.name)
                handle.write(body)
                handle.flush()
                os.fsync(handle.fileno())
            temporary.replace(self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def _mark(dataset: Dataset, mode: str, age: timedelta, error: str | None = None) -> Dataset:
        source = dataset.source.model_dump()
        source.update(mode=mode, age_hours=round(age.total_seconds() / 3600, 3))
        if error:
            source["note"] = "; ".join(filter(None, [source["note"], error]))
        return Dataset.model_validate({"prices": dataset.prices, "source": source})

    def get(self, *, offline: bool = False, refresh: bool = False) -> Dataset:
        if offline and refresh:
            raise ValueError("Offline mode cannot refresh")
        with self._lock:
            now = datetime.now(UTC)
            cached = None
            age = None
            try:
                candidate = self._load()
                age = self._age(candidate, now)
                cached = candidate
            except (OSError, ValueError):
                pass
            if offline:
                if cached is None or age is None or age > self.max_stale:
                    raise DataUnavailable("No acceptable local cache; run an online refresh first")
                return self._mark(cached, "offline-cache", age)
            if cached is not None and age is not None and not refresh and age <= self.ttl:
                return self._mark(cached, "fresh-cache", age)
            try:
                latest = self.provider.fetch()
                if cached is not None and latest.source.latest_observation < cached.source.latest_observation:
                    raise DataUnavailable("Upstream edition is older than the last successful download")
            except DataUnavailable:
                if cached is None or age is None or age > self.max_stale:
                    raise
                return self._mark(
                    cached, "stale-cache", age, "Live refresh failed; last-known-good data returned"
                )
            try:
                self._write(latest)
            except (OSError, ValueError):
                return self._mark(
                    latest, "live", timedelta(0), "Live data loaded, but cache could not be written"
                )
            return self._mark(latest, "live", timedelta(0))
