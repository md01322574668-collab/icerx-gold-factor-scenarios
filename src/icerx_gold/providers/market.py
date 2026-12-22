"""Explicit CFTC gold positioning and separately licensed, operator-supplied quotes."""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path

from ..domain.exceptions import ProviderFetchError
from ..domain.models import HistoricalSeries, Observation
from ..infrastructure.cache import ObservationCache
from ..infrastructure.http import BoundedHttp
from .common import MAX_BYTES, validate_window
from .local_csv import LocalCsvProvider

COT_SERIES = "CFTC_GOLD_MM_NET_PCT_OI"
COT_SOURCE = "https://publicreporting.cftc.gov/Commitments-of-Traders/Disaggregated-Futures-Only/72hh-3qpy"
COT_API = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
COT_CONTRACT = "088691"
_MAX_COT_ROWS = 1000
_FIELDS = (
    "report_date_as_yyyy_mm_dd",
    "cftc_contract_market_code",
    "market_and_exchange_names",
    "open_interest_all",
    "m_money_positions_long_all",
    "m_money_positions_short_all",
)
_COT_NOTE = (
    "Source: U.S. Commodity Futures Trading Commission, Disaggregated Futures Only (public-domain "
    "government information; https://www.cftc.gov/WebPolicy/index.htm), COMEX gold 088691. "
    "Transformed: 100 × (managed-money longs − shorts) / total futures open interest. "
    "Weekly report-position dates precede publication; revisions and release lag are not modeled. "
    "Futures only, excludes ETF flows and central-bank purchases; not an as-known-at-time vintage or price quote."
)


def _contract_count(value: object) -> int:
    if type(value) is int:
        count = int(value)
    elif isinstance(value, str) and re.fullmatch(r"[0-9]{1,12}", value):
        count = int(value)
    else:
        raise ValueError("Invalid contract count.")
    if not 0 <= count <= 10**11:
        raise ValueError("Contract count outside accepted bounds.")
    return count


def parse_cot(raw: bytes, start: date, end: date, acquired_at: datetime) -> HistoricalSeries:
    try:
        if not raw or len(raw) > MAX_BYTES:
            raise ValueError("Unexpected response size.")
        rows = json.loads(raw)
        if not isinstance(rows, list) or len(rows) >= _MAX_COT_ROWS:
            raise ValueError("Invalid or potentially truncated CFTC response.")
        points = []
        seen = set()
        for row in rows:
            if (
                row["cftc_contract_market_code"] != COT_CONTRACT
                or row["market_and_exchange_names"].strip() != "GOLD - COMMODITY EXCHANGE INC."
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T00:00:00(?:\.0+)?", row[_FIELDS[0]])
            ):
                raise ValueError("Unexpected contract or date.")
            observed = date.fromisoformat(row[_FIELDS[0]][:10])
            if not start <= observed <= end or observed in seen or observed > acquired_at.date():
                raise ValueError("Out-of-window, future, or duplicate report date.")
            seen.add(observed)
            # Suppressed values remain missing; malformed nonmissing data are rejected.
            if any(row.get(field) in (None, "") for field in _FIELDS[3:]):
                continue
            oi, long, short = (_contract_count(row[field]) for field in _FIELDS[3:])
            if oi == 0 or long > oi or short > oi:
                raise ValueError("Inconsistent CFTC contract counts.")
            points.append(Observation(date=observed, value=100.0 * (long - short) / oi))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise ProviderFetchError(
            "CFTC gold positioning source returned unavailable or invalid data."
        ) from None
    return HistoricalSeries(
        series_id=COT_SERIES,
        mode="cftc_observed",
        source_url=COT_SOURCE,
        acquired_at=acquired_at,
        content_sha256=sha256(raw).hexdigest(),
        observations=tuple(sorted(points, key=lambda p: p.date)),
        note=_COT_NOTE,
    )


class CftcPositionProvider:
    """Fixed, bounded Socrata endpoint. No credentials or request-controlled host."""

    def __init__(self, *, cache: ObservationCache | None = None):
        self._http = BoundedHttp(MAX_BYTES, budget=12, trust_env=True)
        self._cache = cache

    @staticmethod
    def _params(series_id: str, start: date, end: date) -> dict[str, str]:
        validate_window(start, end)
        if series_id != COT_SERIES:
            raise ProviderFetchError("Unknown CFTC positioning series.")
        return {
            "$select": ",".join(_FIELDS),
            "$where": (
                f"cftc_contract_market_code='{COT_CONTRACT}' "
                f"AND report_date_as_yyyy_mm_dd >= '{start.isoformat()}T00:00:00' "
                f"AND report_date_as_yyyy_mm_dd <= '{end.isoformat()}T00:00:00'"
            ),
            "$order": "report_date_as_yyyy_mm_dd ASC",
            "$limit": str(_MAX_COT_ROWS),
        }

    def _cached(self, key: str, start: date, end: date) -> HistoricalSeries | None:
        cached = self._cache.get(key) if self._cache is not None else None
        if (
            cached is not None
            and cached.mode == "cftc_observed"
            and cached.series_id == COT_SERIES
            and cached.source_url == COT_SOURCE
            and all(start <= x.date <= end for x in cached.observations)
        ):
            return cached
        return None

    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        params = self._params(series_id, start, end)
        key = f"cftc-v1:{start}:{end}"
        if (cached := self._cached(key, start, end)) is not None:
            return cached
        data = parse_cot(self._http.get(COT_API, params), start, end, datetime.now(UTC))
        if self._cache is not None:
            self._cache.put(key, data)
        return data

    async def fetch_async(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        import asyncio

        return await asyncio.to_thread(self.fetch, series_id, start, end)


class LocalMarketProvider:
    """Accept only dated, operator-supplied gold price observations.

    A user must have rights to the input source. No credentials, exchange scraper,
    unlicensed quote API, synthetic fallback, or verification of authenticity.
    """

    SERIES = frozenset({"GOLD_SPOT_USD", "GOLD_FUTURES_USD"})

    def __init__(self, path: str | Path):
        self._csv = LocalCsvProvider(path)

    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        if series_id not in self.SERIES:
            raise ProviderFetchError("Only gold spot or gold futures USD user-supplied series are enabled.")
        result = self._csv.fetch(series_id, start, end)
        if any(p.value <= 0 for p in result.observations):
            raise ProviderFetchError("Market price observations must be positive.")
        return result.model_copy(
            update={
                "note": "Operator-supplied dated USD-per-troy-ounce observations; source rights, contract/roll "
                "conventions, timestamp, price type and authenticity are not verified. Not a real-time quote."
            }
        )
