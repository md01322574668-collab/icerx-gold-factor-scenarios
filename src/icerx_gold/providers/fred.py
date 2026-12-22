"""Explicit, historical observations from the official FRED API."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, date, datetime
from functools import lru_cache
from hashlib import sha256
from urllib.parse import urlencode
from urllib.request import Request

from ..domain.exceptions import ProviderFetchError
from ..domain.models import HistoricalSeries
from ..infrastructure.cache import ObservationCache
from ..infrastructure.http import BoundedHttp
from .common import MAX_BYTES, _parse, validate_window

_FRED = "https://api.stlouisfed.org/fred/series/observations"
_ENABLED = {"DFII10", "DTWEXBGS", "T10YIE"}


class FredProvider:
    """Opt-in, allowlisted provider; optional cache preserves original acquisition timestamp."""

    def __init__(self, api_key: str, *, opener=None, cache: ObservationCache | None = None):
        if not isinstance(api_key, str) or not re.fullmatch(r"[a-z0-9]{32}", api_key):
            raise ValueError("An explicitly configured 32-character lowercase FRED API key is required.")
        self._api_key = api_key
        self._opener = opener
        self._http = BoundedHttp(MAX_BYTES)
        self._cache = cache

    def _query(self, series_id: str, start: date, end: date) -> tuple[str, dict[str, str]]:
        validate_window(start, end)
        if not isinstance(series_id, str) or series_id not in _ENABLED:
            raise ProviderFetchError("The identifier is not an enabled FRED series.")
        return f"fred-v1:{series_id}:{start}:{end}", {
            "series_id": series_id,
            "api_key": self._api_key,
            "file_type": "json",
            "observation_start": start.isoformat(),
            "observation_end": end.isoformat(),
            "sort_order": "asc",
            "limit": "4000",
        }

    @staticmethod
    def _decode(raw: bytes, series_id: str, start: date, end: date) -> HistoricalSeries:
        try:
            if not raw or len(raw) > MAX_BYTES:
                raise ValueError("FRED response exceeded its size limit.")
            payload = json.loads(raw)
            rows = payload["observations"]
            if (
                not isinstance(rows, list)
                or len(rows) > 4000
                or type(payload.get("count")) is not int
                or payload["count"] != len(rows)
            ):
                raise ValueError("FRED response is invalid or truncated.")
            observations = _parse(rows, start, end)
        except (KeyError, TypeError, ValueError):
            raise ProviderFetchError("Official FRED observations are unavailable for this series.") from None
        return HistoricalSeries(
            series_id=series_id,
            mode="fred_observed",
            source_url="https://fred.stlouisfed.org/series/" + series_id,
            acquired_at=datetime.now(UTC),
            content_sha256=sha256(raw).hexdigest(),
            observations=observations,
            note="Retrieved observations may be revised; this is not a point-in-time vintage or a current quote.",
        )

    def _cached(self, identity: str, series_id: str, start: date, end: date) -> HistoricalSeries | None:
        cached = self._cache.get(identity) if self._cache is not None else None
        if (
            cached is not None
            and cached.mode == "fred_observed"
            and cached.series_id == series_id
            and cached.source_url == "https://fred.stlouisfed.org/series/" + series_id
            and all(start <= point.date <= end for point in cached.observations)
        ):
            return cached
        return None

    def fetch(self, series_id: str, start: date, end: date, *, refresh: bool = False) -> HistoricalSeries:
        identity, params = self._query(series_id, start, end)
        if not refresh and (cached := self._cached(identity, series_id, start, end)) is not None:
            return cached
        if self._opener is not None:
            request = Request(
                _FRED + "?" + urlencode(params),
                headers={"Accept": "application/json", "User-Agent": "icerx-goldmind/2"},
            )
            try:
                with self._opener(request, timeout=6) as response:
                    raw = response.read(MAX_BYTES + 1)
            except (OSError, ProviderFetchError, ValueError):
                raise ProviderFetchError(
                    "Official FRED observations are unavailable for this series."
                ) from None
        else:
            raw = self._http.get(_FRED, params)
        result = self._decode(raw, series_id, start, end)
        if self._cache is not None:
            self._cache.put(identity, result)
        return result

    async def fetch_async(
        self, series_id: str, start: date, end: date, *, refresh: bool = False
    ) -> HistoricalSeries:
        if self._opener is not None:
            return await asyncio.to_thread(self.fetch, series_id, start, end, refresh=refresh)
        identity, params = self._query(series_id, start, end)
        if not refresh and self._cache is not None:
            cached = await asyncio.to_thread(self._cached, identity, series_id, start, end)
            if cached is not None:
                return cached
        raw = await self._http.get_async(_FRED, params)
        result = self._decode(raw, series_id, start, end)
        if self._cache is not None:
            await asyncio.to_thread(self._cache.put, identity, result)
        return result


@lru_cache(maxsize=4)
def _configured_cache(path: str | None) -> ObservationCache:
    # The cache namespace contains public series IDs and dates only, never API keys.
    return ObservationCache(path)


def configured_fred(api_key: str, cache_path: str | None = None) -> FredProvider:
    """Construct an explicitly configured provider with a shared five-minute cache."""
    return FredProvider(api_key, cache=_configured_cache(cache_path or None))
