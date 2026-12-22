"""Descriptive trailing factor standardization on explicit historical providers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import isfinite, tanh
from statistics import fmean, pstdev
from typing import Literal, Protocol

from pydantic import BaseModel

from ..domain import BaseDataProvider, HistoricalSeries
from ..providers import DataFetchError, validate_window


@dataclass(frozen=True)
class FactorDefinition:
    factor_id: str
    series_id: str
    display_name: str
    unit: str
    direction: Literal[-1, 1] | None = None


class BaseFactor(Protocol):
    definition: FactorDefinition

    def score(self, series: HistoricalSeries, as_of: date, window: int) -> FactorReading: ...


class FactorReading(BaseModel):
    factor_id: str
    series_id: str
    display_name: str
    unit: str
    status: Literal[
        "available", "source_unavailable", "insufficient_history", "constant_reference", "invalid_reference"
    ]
    observed_at: date | None = None
    value: float | None = None
    reference_count: int = 0
    reference_mean: float | None = None
    reference_stddev: float | None = None
    z_score: float | None = None
    signed_score: float | None = None
    assumed_direction: Literal[-1, 1] | None = None
    days_since_latest: int | None = None
    mode: str | None = None
    source_url: str | None = None
    source_sha256: str | None = None
    acquired_at: str | None = None
    note: str | None = None


class FactorDashboard(BaseModel):
    as_of: date
    start: date
    window: int
    readings: list[FactorReading]
    limitations: list[str]


class RollingFactor:
    def __init__(self, definition: FactorDefinition):
        self.definition = definition

    def score(self, series: HistoricalSeries, as_of: date, window: int) -> FactorReading:
        if type(window) is not int or not 3 <= window <= 252:
            raise ValueError("Reference window must be 3–252 preceding observations.")
        d = self.definition
        if series.series_id != d.series_id:
            raise ValueError("Provider returned a different series.")
        rows = sorted((x for x in series.observations if x.date <= as_of), key=lambda x: x.date)
        if len({x.date for x in rows}) != len(rows):
            raise ValueError("Duplicate observations cannot be used in a reference window.")
        base: dict[str, object] = {
            "factor_id": d.factor_id,
            "series_id": d.series_id,
            "display_name": d.display_name,
            "unit": d.unit,
            "assumed_direction": d.direction,
            "mode": series.mode,
            "source_url": series.source_url,
            "source_sha256": series.content_sha256,
            "acquired_at": series.acquired_at.isoformat(),
            "note": series.note,
        }
        if not rows:
            return FactorReading.model_validate({**base, "status": "insufficient_history"})
        latest = rows[-1]
        values = [x.value for x in rows[-window - 1 : -1]]
        base = base | {
            "observed_at": latest.date,
            "days_since_latest": (as_of - latest.date).days,
            "value": latest.value,
            "reference_count": len(values),
        }
        if len(values) < window:
            return FactorReading.model_validate({**base, "status": "insufficient_history"})
        mean = fmean(values)
        std = pstdev(values)
        if std == 0:
            return FactorReading.model_validate(
                {**base, "status": "constant_reference", "reference_mean": mean, "reference_stddev": std}
            )
        z = (latest.value - mean) / std
        if not isfinite(z):
            return FactorReading.model_validate(
                {**base, "status": "invalid_reference", "reference_mean": mean, "reference_stddev": std}
            )
        direction = self.definition.direction
        return FactorReading.model_validate(
            {
                **base,
                "status": "available",
                "reference_mean": mean,
                "reference_stddev": std,
                "z_score": z,
                "signed_score": 100 * tanh(direction * z / 2) if direction is not None else None,
            }
        )


DEFAULT_FACTORS: tuple[BaseFactor, ...] = (
    RollingFactor(FactorDefinition("real_rate", "DFII10", "10-year U.S. real yield", "percent", -1)),
    RollingFactor(
        FactorDefinition("broad_dollar", "DTWEXBGS", "Nominal broad U.S. dollar index", "index", -1)
    ),
    RollingFactor(
        FactorDefinition("breakeven_inflation", "T10YIE", "10-year breakeven inflation", "percent")
    ),
)


def dashboard(
    provider: BaseDataProvider,
    start: date,
    end: date,
    window: int = 60,
    *,
    factors: tuple[BaseFactor, ...] = DEFAULT_FACTORS,
) -> FactorDashboard:
    validate_window(start, end)
    if type(window) is not int or not 3 <= window <= 252:
        raise ValueError("Reference window must be 3–252 preceding observations.")
    if not 1 <= len(factors) <= 12 or len({f.definition.factor_id for f in factors}) != len(factors):
        raise ValueError("Choose 1–12 unique factor plugins.")
    output = []
    for factor in factors:
        d = factor.definition
        try:
            series = provider.fetch(d.series_id, start, end)
            output.append(factor.score(series, end, window))
        except DataFetchError:
            output.append(
                FactorReading(
                    factor_id=d.factor_id,
                    series_id=d.series_id,
                    display_name=d.display_name,
                    unit=d.unit,
                    assumed_direction=d.direction,
                    status="source_unavailable",
                    note="No observations were substituted.",
                )
            )
    return FactorDashboard(
        as_of=end,
        start=start,
        window=window,
        readings=output,
        limitations=[
            "Each z-score uses a fixed number of prior available observations before the latest observation; no forward filling.",
            "The signed score is an assumed descriptive direction mapping, not a learned coefficient, signal, or recommendation.",
            "The broad dollar index is not DXY. Breakeven inflation is market-implied and has no assumed gold direction here.",
            "No composite score or model drift is inferred from these historical summaries.",
        ],
    )


__all__ = [
    "DEFAULT_FACTORS",
    "BaseFactor",
    "FactorDashboard",
    "FactorDefinition",
    "FactorReading",
    "RollingFactor",
    "dashboard",
]
