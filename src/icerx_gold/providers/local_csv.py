"""Explicit operator-managed CSV observations, never verified market data."""

import csv
import io
import re
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path

from ..domain.exceptions import ProviderFetchError
from ..domain.models import HistoricalSeries
from .common import MAX_BYTES, MAX_ROWS, _parse, validate_window


class LocalCsvProvider:
    """An operator-managed long-form CSV with series_id,date,value columns."""

    def __init__(self, path: str | Path):
        self._path = Path(path)

    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        validate_window(start, end)
        if not isinstance(series_id, str) or not re.fullmatch(r"[A-Z0-9_]{1,32}", series_id):
            raise ProviderFetchError("The series identifier is invalid.")
        try:
            with self._path.open("rb") as f:
                raw = f.read(MAX_BYTES + 1)
            if not raw or len(raw) > MAX_BYTES:
                raise ValueError("Local source exceeded its size limit.")
            records = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
            if records.fieldnames != ["series_id", "date", "value"]:
                raise ValueError("Local CSV does not match the column contract.")
            selected = []
            for index, row in enumerate(records, 1):
                if index > MAX_ROWS or None in row or None in row.values():
                    raise ValueError("Malformed or oversized local CSV.")
                if row["series_id"] == series_id:
                    selected.append(row)
            observations = _parse(selected, start, end, skip_outside=True)
        except (ValueError, OSError, csv.Error, TypeError, KeyError):
            raise ProviderFetchError("The configured local CSV is unavailable or invalid.") from None
        return HistoricalSeries(
            series_id=series_id,
            mode="local_unverified",
            source_url=None,
            acquired_at=datetime.now(UTC),
            content_sha256=sha256(raw).hexdigest(),
            observations=observations,
            note="Operator-supplied observations; publisher and authenticity are unverified.",
        )
