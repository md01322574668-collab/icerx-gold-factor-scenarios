"""Licensed newspaper-derived daily AI-GPR series, not a live news or gold-price feed."""

from __future__ import annotations

import asyncio
import csv
import io
import math
from datetime import UTC, date, datetime
from hashlib import sha256

from ..domain.exceptions import ProviderFetchError
from ..domain.models import HistoricalSeries, Observation
from ..infrastructure.cache import ObservationCache
from ..infrastructure.http import BoundedHttp
from .common import validate_window

GPR_SERIES = "AI_GPR"
GPR_SOURCE = "https://www.matteoiacoviello.com/ai_gpr"
GPR_CSV = "https://www.matteoiacoviello.com/ai_gpr_files/ai_gpr_data_daily.csv"
_MAX_BYTES = 5 * 1024 * 1024
_MAX_ROWS = 50_000
_GPR_NOTE = (
    "Source: Matteo Iacoviello and Jonathan Tong (2026), The AI-GPR Index: Measuring Geopolitical "
    "Risk using Artificial Intelligence, working paper. CC BY (https://creativecommons.org/licenses/by/4.0/); "
    "data from https://www.matteoiacoviello.com/ai_gpr. Selected daily GPR_AI column only; filtered by date. "
    "Daily observation frequency does not imply daily dataset publication; inspect observed date and age. "
    "News-derived index, normalized to 1985–2019 mean of 100, not a direct risk probability, live headline, "
    "gold-price forecast or unrevised point-in-time vintage."
)


def parse_gpr(raw: bytes, start: date, end: date, acquired_at: datetime) -> HistoricalSeries:
    try:
        if not raw or len(raw) > _MAX_BYTES:
            raise ValueError("Unexpected response size.")
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        fields = reader.fieldnames
        if fields is None or len(fields) != len(set(fields)) or not {"Date", "GPR_AI"} <= set(fields):
            raise ValueError("Unexpected daily index schema.")
        seen = set()
        observations = []
        for index, row in enumerate(reader, 1):
            if index > _MAX_ROWS or None in row or None in row.values():
                raise ValueError("Malformed or oversized daily index.")
            observed = date.fromisoformat(row["Date"])
            if observed in seen or observed > acquired_at.date():
                raise ValueError("Duplicate or future date in daily index.")
            seen.add(observed)
            if not start <= observed <= end:
                continue
            val = row["GPR_AI"]
            if val in ("", "."):
                continue
            number = float(val)
            if not math.isfinite(number) or number < 0:
                raise ValueError("Invalid daily index.")
            observations.append(Observation(date=observed, value=number))
        if not seen:
            raise ValueError("Empty daily index.")
    except (TypeError, KeyError, ValueError, csv.Error):
        raise ProviderFetchError("Daily AI-GPR source returned unavailable or invalid data.") from None
    return HistoricalSeries(
        series_id=GPR_SERIES,
        mode="gpr_observed",
        source_url=GPR_SOURCE,
        acquired_at=acquired_at,
        content_sha256=sha256(raw).hexdigest(),
        observations=tuple(sorted(observations, key=lambda p: p.date)),
        note=_GPR_NOTE,
    )


class GeopoliticalRiskProvider:
    """Explicit no-key daily dataset read. No fallback to fabricated values."""

    def __init__(self, *, cache: ObservationCache | None = None):
        self._http = BoundedHttp(_MAX_BYTES, budget=15, trust_env=True)
        self._cache = cache

    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        validate_window(start, end)
        if series_id != GPR_SERIES:
            raise ProviderFetchError("Unknown geopolitical risk series.")
        key = f"ai-gpr-v1:{start}:{end}"
        cached = self._cache.get(key) if self._cache is not None else None
        if (
            cached is not None
            and cached.mode == "gpr_observed"
            and cached.series_id == GPR_SERIES
            and cached.source_url == GPR_SOURCE
            and all(start <= x.date <= end for x in cached.observations)
        ):
            return cached
        result = parse_gpr(self._http.get(GPR_CSV, {}), start, end, datetime.now(UTC))
        if self._cache is not None:
            self._cache.put(key, result)
        return result

    async def fetch_async(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        return await asyncio.to_thread(self.fetch, series_id, start, end)
