"""Seeded monthly GBM for hypothetical sensitivity, not a market forecast."""

from __future__ import annotations

import json
from hashlib import sha256
from math import cos, exp, floor, log, pi, sqrt
from random import Random

from ..domain.models import FactorAssumption as FactorAssumption
from ..domain.models import FanPoint, ScenarioRequest, ScenarioResult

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
