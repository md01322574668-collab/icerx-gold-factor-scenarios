"""Trailing, no-imputation factor standardization."""

from datetime import date
from math import isfinite, tanh
from statistics import fmean, pstdev

from ..domain.exceptions import FactorComputationError
from ..domain.models import FactorDefinition, FactorReading, HistoricalSeries


class RollingFactor:
    def __init__(self, definition: FactorDefinition):
        self.definition = definition

    def score(self, series: HistoricalSeries, as_of: date, window: int) -> FactorReading:
        if type(window) is not int or not 3 <= window <= 252:
            raise ValueError("Reference window must be 3–252 preceding observations.")
        d = self.definition
        if series.series_id != d.series_id:
            raise FactorComputationError("Provider returned a different series.")
        rows = sorted((x for x in series.observations if x.date <= as_of), key=lambda x: x.date)
        if len({x.date for x in rows}) != len(rows):
            raise FactorComputationError("Duplicate observations cannot be used in a reference window.")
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
