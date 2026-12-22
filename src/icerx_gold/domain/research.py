"""Stable research request, event, and citation contracts."""

from __future__ import annotations

from datetime import datetime
from math import isfinite
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

Language = Literal["en", "zh"]
ContextMode = Literal["none", "official_news", "illustrative_news"]
Mode = Literal["deterministic", "replay", "llm"]
Stage = Literal["quant", "sentiment", "debate", "strategist"]
Role = Literal["quant", "sentiment", "bull", "bear", "strategist"]
EventKind = Literal["stage", "snapshot", "result", "error"]


class ResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(default="", max_length=1000)
    mode: Mode = "deterministic"
    debate_rounds: int = Field(default=2, ge=1, le=3)
    language: Language = "en"
    context: ContextMode = "none"

    @model_validator(mode="after")
    def validate_context(self):
        if self.mode == "replay" and self.context == "official_news":
            raise ValueError("Offline replay cannot request official news.")
        return self


class ResearchEvent(BaseModel):
    event: EventKind
    data: dict


class Evidence(BaseModel):
    id: str
    label: str
    title: str
    url: str | None = None
    retrieved_at: str | None = None
    published_at: str | None = None
    recorded_at: str | None = None
    time_basis: Literal["published", "updated", "illustrative"] | None = None
    source_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    details: str
    source_mode: Literal[
        "hypothetical_simulation",
        "supplied_assumptions",
        "scope_limit",
        "official_news_metadata",
        "illustrative_news",
    ]
    run_sha256: str

    @model_validator(mode="after")
    def validate_metadata(self):
        if self.source_mode == "illustrative_news":
            if any((self.url, self.published_at, self.recorded_at, self.retrieved_at, self.source_sha256)):
                raise ValueError("Illustrations cannot claim actual publication provenance.")
            if self.time_basis != "illustrative":
                raise ValueError("Synthetic metadata requires an illustrative time basis.")
        elif self.source_mode == "official_news_metadata":
            parsed = urlsplit(self.url or "")
            if (
                parsed.scheme != "https"
                or parsed.hostname not in {"www.federalreserve.gov", "www.gov.uk"}
                or parsed.username
                or parsed.password
                or not self.retrieved_at
                or not self.source_sha256
            ):
                raise ValueError("Official metadata requires attributed source provenance.")
            timestamps = [self.published_at, self.recorded_at, self.retrieved_at]
            if any(datetime.fromisoformat(value).utcoffset() is None for value in timestamps if value):
                raise ValueError("Official metadata timestamps must include timezones.")
            if self.time_basis == "published" and (
                not self.published_at or self.published_at != self.recorded_at
            ):
                raise ValueError("Published metadata must retain its publication timestamp.")
            if self.time_basis == "updated" and (
                not self.recorded_at
                or (
                    self.published_at
                    and datetime.fromisoformat(self.published_at) > datetime.fromisoformat(self.recorded_at)
                )
            ):
                raise ValueError(
                    "Update metadata must retain its update time and any independently provided publication time."
                )
            if self.time_basis is None and (self.published_at or self.recorded_at):
                raise ValueError("Source manifests cannot claim event timestamps.")
            if self.time_basis == "illustrative":
                raise ValueError("Official metadata cannot be illustrative.")
        return self


class Finding(BaseModel):
    stage: Stage
    role: Role
    text: str
    evidence_ids: list[str]
    round: int | None = None


class FactorInput(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    shock_pct: float = Field(ge=-100, le=100, allow_inf_nan=False)
    elasticity: float = Field(ge=-5, le=5, allow_inf_nan=False)


class ScenarioInput(BaseModel):
    base_price: float = Field(gt=0, allow_inf_nan=False)
    base_mode: str
    horizon_months: int = Field(ge=1, le=60)
    annual_drift_pct: float = Field(allow_inf_nan=False)
    annual_volatility_pct: float = Field(ge=0, allow_inf_nan=False)
    factors: list[FactorInput] = Field(default_factory=list, max_length=8)


class Quantiles(BaseModel):
    month: int = Field(ge=0, le=60)
    p05: float = Field(ge=0, allow_inf_nan=False)
    p25: float = Field(ge=0, allow_inf_nan=False)
    p50: float = Field(ge=0, allow_inf_nan=False)
    p75: float = Field(ge=0, allow_inf_nan=False)
    p95: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def ordered(self):
        if not self.p05 <= self.p25 <= self.p50 <= self.p75 <= self.p95:
            raise ValueError("quantiles must be ordered")
        return self


class ScenarioEvidence(BaseModel):
    mode: Literal["hypothetical_simulation"]
    request: ScenarioInput
    fan: list[Quantiles] = Field(min_length=2, max_length=61)
    effective_annual_drift_pct: float = Field(allow_inf_nan=False)
    run_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def check_fan(self):
        if [row.month for row in self.fan] != list(range(self.request.horizon_months + 1)):
            raise ValueError("the complete scenario fan is required")
        if not all(
            isfinite(v) and v == self.request.base_price
            for v in (self.fan[0].p05, self.fan[0].p25, self.fan[0].p50, self.fan[0].p75, self.fan[0].p95)
        ):
            raise ValueError("month zero does not match the scenario baseline")
        return self


class ResearchReport(BaseModel):
    """Completed review bound to one verified simulation and its evidence."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    mode: Mode
    engine: Literal["langgraph", "builtin_state_machine"]
    language: Language = "en"
    context: ContextMode = "none"
    answer: str
    emphasis: str
    model_used: bool
    evidence: list[Evidence] = Field(min_length=1, max_length=16)
    stages: list[Stage]
    debate_rounds: int = Field(ge=1, le=3)
    findings: list[Finding] = Field(min_length=1, max_length=16)
    run_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    disclaimer: str

    @model_validator(mode="after")
    def verify_references(self):
        ids = {item.id for item in self.evidence}
        if len(ids) != len(self.evidence) or any(
            item.run_sha256 != self.run_sha256 for item in self.evidence
        ):
            raise ValueError("Evidence IDs and simulation provenance must be consistent.")
        context_kinds = {item.source_mode for item in self.evidence} & {
            "official_news_metadata",
            "illustrative_news",
        }
        expected = {
            "none": set(),
            "official_news": {"official_news_metadata"},
            "illustrative_news": {"illustrative_news"},
        }[self.context]
        if not context_kinds <= expected:
            raise ValueError("Research context provenance must match the requested source.")
        if any(not set(item.evidence_ids) <= ids for item in self.findings):
            raise ValueError("Every finding must cite registered evidence.")
        if self.stages != ["quant", "sentiment", "debate", "strategist"]:
            raise ValueError("All four research stages are required.")
        if self.model_used != (self.mode == "llm"):
            raise ValueError("Model-use declaration must match execution mode.")
        return self
