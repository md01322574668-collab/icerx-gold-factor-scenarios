"""Shared validation for bounded historical readers."""

import math
from datetime import date

from ..domain.models import Observation

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 15_000


def validate_window(start: date, end: date) -> None:
    if type(start) is not date or type(end) is not date or not 0 <= (end - start).days <= 3660:
        raise ValueError("The observation window must be ordered and no longer than 3,660 days.")


def _parse(rows, start, end, *, skip_outside=False) -> tuple[Observation, ...]:
    seen = set()
    collected = []
    for index, row in enumerate(rows, 1):
        if index > MAX_ROWS:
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
