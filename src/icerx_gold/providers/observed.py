"""Explicit bounded FRED and local CSV plugins. No fallback providers."""

import csv
import io
import json
import math
import re
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ..domain import HistoricalSeries, Observation

_FRED = "https://api.stlouisfed.org/fred/series/observations"
_ENABLED = {"DFII10", "DTWEXBGS", "T10YIE"}
_MAX = 2 * 1024 * 1024
_MAX_ROWS = 15_000


class DataFetchError(RuntimeError):
    pass


def validate_window(start: date, end: date) -> None:
    if type(start) is not date or type(end) is not date or not 0 <= (end - start).days <= 3660:
        raise ValueError("The observation window must be ordered and no longer than 3,660 days.")


def _parse(rows, start, end, *, skip_outside=False) -> tuple[Observation, ...]:
    seen = set()
    collected = []
    for index, row in enumerate(rows, 1):
        if index > _MAX_ROWS:
            raise ValueError("Input exceeded the observation limit.")
        d = date.fromisoformat(row["date"])
        if not start <= d <= end:
            if skip_outside:
                continue
            raise ValueError("Provider returned dates outside the requested window.")
        if d in seen:
            raise ValueError("Source contains duplicate observation dates.")
        seen.add(d)
        raw = row["value"]
        if raw in (".", ""):
            continue
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError("Source observation is not finite.")
        collected.append(Observation(date=d, value=value))
    return tuple(sorted(collected, key=lambda x: x.date))


class _RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # No request, including the query credential, may be forwarded elsewhere.
        raise DataFetchError("FRED redirects are not followed.")


class FredProvider:
    """Official FRED observations API; opt-in and limited to registered series."""

    def __init__(self, api_key: str, *, opener=None):
        if not isinstance(api_key, str) or not re.fullmatch(r"[a-z0-9]{32}", api_key):
            raise ValueError("An explicitly configured 32-character lowercase FRED API key is required.")
        self._api_key = api_key
        self._opener = opener if opener is not None else build_opener(_RejectRedirect()).open

    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        validate_window(start, end)
        if series_id not in _ENABLED:
            raise DataFetchError("The identifier is not an enabled FRED series.")
        url = (
            _FRED
            + "?"
            + urlencode(
                {
                    "series_id": series_id,
                    "api_key": self._api_key,
                    "file_type": "json",
                    "observation_start": start.isoformat(),
                    "observation_end": end.isoformat(),
                    "sort_order": "asc",
                    "limit": 4000,
                }
            )
        )
        req = Request(url, headers={"Accept": "application/json", "User-Agent": "icerx-goldmind/2"})
        try:
            with self._opener(req, timeout=6) as response:
                raw = response.read(_MAX + 1)
            if not raw or len(raw) > _MAX:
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
        except (KeyError, TypeError, ValueError, OSError, DataFetchError):
            raise DataFetchError("Official FRED observations are unavailable for this series.") from None
        return HistoricalSeries(
            series_id=series_id,
            mode="fred_observed",
            source_url="https://fred.stlouisfed.org/series/" + series_id,
            acquired_at=datetime.now(UTC),
            content_sha256=sha256(raw).hexdigest(),
            observations=observations,
            note="Retrieved observations may be revised; this is not a point-in-time vintage or a current quote.",
        )


class LocalCsvProvider:
    """An operator-managed long-form CSV with series_id,date,value columns."""

    def __init__(self, path: str | Path):
        self._path = Path(path)

    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        validate_window(start, end)
        if not isinstance(series_id, str) or not re.fullmatch(r"[A-Z0-9_]{1,32}", series_id):
            raise DataFetchError("The series identifier is invalid.")
        try:
            with self._path.open("rb") as f:
                raw = f.read(_MAX + 1)
            if not raw or len(raw) > _MAX:
                raise ValueError("Local source exceeded its size limit.")
            records = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
            if records.fieldnames != ["series_id", "date", "value"]:
                raise ValueError("Local CSV does not match the column contract.")
            selected = []
            for index, row in enumerate(records, 1):
                if index > _MAX_ROWS or None in row or None in row.values():
                    raise ValueError("Malformed or oversized local CSV.")
                if row["series_id"] == series_id:
                    selected.append(row)
            observations = _parse(selected, start, end, skip_outside=True)
        except (ValueError, OSError, csv.Error, TypeError, KeyError):
            raise DataFetchError("The configured local CSV is unavailable or invalid.") from None
        return HistoricalSeries(
            series_id=series_id,
            mode="local_unverified",
            source_url=None,
            acquired_at=datetime.now(UTC),
            content_sha256=sha256(raw).hexdigest(),
            observations=observations,
            note="Operator-supplied observations; publisher and authenticity are unverified.",
        )
