"""Canonical models for observations, factors, scenarios, and immutable editions."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints, model_validator

Finite = Annotated[float, Field(allow_inf_nan=False, strict=True, ge=-1e12, le=1e12)]
Mode = Literal["fred_observed", "local_unverified", "cftc_observed", "gpr_observed"]


class Observation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    date: date
    value: Finite


class HistoricalSeries(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    series_id: str = Field(pattern=r"^[A-Z0-9_]{1,32}$")
    mode: Mode
    source_url: str | None
    acquired_at: datetime
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    observations: tuple[Observation, ...]
    note: str


@dataclass(frozen=True)
class FactorDefinition:
    factor_id: str
    series_id: str
    display_name: str
    unit: str
    direction: Literal[-1, 1] | None = None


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


class EditionMeta(BaseModel):
    edition_id: str
    content_sha256: str
    created_at: str
    mode: Literal["hypothetical_simulation"]
    run_sha256: str


class StoredEdition(BaseModel):
    meta: EditionMeta
    result: ScenarioResult


class InputChange(BaseModel):
    old: JsonValue
    new: JsonValue


class EditionDiff(BaseModel):
    from_edition: str
    to_edition: str
    same_basis: bool
    input_changes: dict[str, InputChange]
    drift_delta_pct: float
    terminal_p50_delta: float | None
    limitations: list[str]


class PolicyEvent(BaseModel):
    """An attributed official publication, not an interpreted event signal."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    title: str = Field(min_length=1, max_length=400)
    source_url: str
    published_at: datetime


class PolicyFeed(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    mode: Literal["official_policy_feed"] = "official_policy_feed"
    publisher: Literal["Federal Reserve Board"] = "Federal Reserve Board"
    source_url: str
    acquired_at: datetime
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    items: tuple[PolicyEvent, ...]
    limitations: tuple[str, ...] = (
        "Recent Federal Reserve monetary-policy press releases only, not a comprehensive economic or news archive.",
        "Headlines and publication times are source metadata, not sentiment, price evidence, or signals.",
    )
