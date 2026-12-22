"""Seeded monthly GBM for hypothetical sensitivity, not a market forecast."""

from __future__ import annotations

import json
from hashlib import sha256
from math import cos, exp, floor, log, pi, sqrt
from random import Random
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ALGORITHM = "gbm-monthly-box-muller-linear-quantiles-v1"
PERCENTILES = (0.05, 0.25, 0.5, 0.75, 0.95)
LIMITATIONS = (
    "Hypothetical only. Not a price forecast, probability estimate for the market, confidence interval, or investment advice.",
    "Displayed quantiles summarize only the generated paths under the stated assumptions.",
    "Factor shocks and elasticities are operator assumptions, not fitted coefficients or causal estimates.",
    "Monthly GBM assumes a fixed drift and volatility and omits jumps, changing regimes, and transaction costs.",
    "The baseline is a hypothetical or operator-entered USD-per-troy-ounce value, not a market quote.",
)


def canonical_bytes(obj) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


class FactorAssumption(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
    shock_pct: float = Field(strict=True, allow_inf_nan=False, ge=-100, le=100)
    elasticity: float = Field(strict=True, allow_inf_nan=False, ge=-5, le=5)


class ScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, validate_default=True)
    base_price: float = Field(default=100, strict=True, allow_inf_nan=False, ge=0.01, le=1_000_000)
    base_mode: Literal["hypothetical", "operator_assumption"] = "hypothetical"
    horizon_months: int = Field(default=12, strict=True, ge=1, le=60)
    annual_drift_pct: float = Field(default=3, strict=True, allow_inf_nan=False, ge=-50, le=50)
    annual_volatility_pct: float = Field(default=15, strict=True, allow_inf_nan=False, ge=0, le=150)
    paths: int = Field(default=500, strict=True, ge=100, le=3000)
    seed: int = Field(default=42, strict=True, ge=0, le=2**32 - 1)
    factors: tuple[FactorAssumption, ...] = Field(default=(), max_length=8)

    @model_validator(mode="after")
    def valid_total(self):
        if len({x.name for x in self.factors}) != len(self.factors):
            raise ValueError("Provide unique factor names.")
        if not -100 <= self.annual_drift_pct + sum(x.shock_pct * x.elasticity for x in self.factors) <= 100:
            raise ValueError("Effective annual drift must be within -100 to 100 percent.")
        return self


class FanPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    month: int
    p05: float
    p25: float
    p50: float
    p75: float
    p95: float


class ScenarioResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    mode: Literal["hypothetical_simulation"] = "hypothetical_simulation"
    request: ScenarioRequest
    algorithm: str
    effective_annual_drift_pct: float
    fan: tuple[FanPoint, ...]
    limitations: tuple[str, ...]
    run_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


def _quantile(values: list[float], q: float) -> float:
    index = (len(values) - 1) * q
    low = floor(index)
    weight = index - low
    value = values[low] + weight * (values[min(low + 1, len(values) - 1)] - values[low])
    return float(f"{value:.12g}")


def simulate(request: ScenarioRequest | dict) -> ScenarioResult:
    # Re-parse even a passed model so unchecked model_construct cannot bypass limits.
    r = ScenarioRequest.model_validate(
        request.model_dump() if isinstance(request, ScenarioRequest) else request
    )
    effective = r.annual_drift_pct + sum(item.shock_pct * item.elasticity for item in r.factors)
    variance = r.annual_volatility_pct / 100
    mean = (effective / 100 - variance**2 / 2) / 12
    scale = variance / sqrt(12)
    source = Random(r.seed)
    values = [r.base_price] * r.paths
    points = [FanPoint(month=0, **dict.fromkeys(("p05", "p25", "p50", "p75", "p95"), r.base_price))]
    for month in range(1, r.horizon_months + 1):
        for index in range(r.paths):
            normal = sqrt(-2 * log(1 - source.random())) * cos(2 * pi * source.random()) if scale else 0
            values[index] *= exp(mean + scale * normal)
        ordered = sorted(values)
        points.append(
            FanPoint(
                month=month,
                **dict(
                    zip(("p05", "p25", "p50", "p75", "p95"), (_quantile(ordered, q) for q in PERCENTILES))
                ),
            )
        )
    payload = {
        "mode": "hypothetical_simulation",
        "request": r.model_dump(mode="json"),
        "algorithm": ALGORITHM,
        "effective_annual_drift_pct": effective,
        "fan": [p.model_dump() for p in points],
        "limitations": LIMITATIONS,
    }
    return ScenarioResult.model_validate(
        dict(payload, run_sha256=sha256(canonical_bytes(payload)).hexdigest())
    )
