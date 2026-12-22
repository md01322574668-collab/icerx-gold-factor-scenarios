"""Typed public research and source contracts."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Month = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")]
Asset = Literal["gold", "silver", "platinum", "brent"]
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Finite = Annotated[float, Field(allow_inf_nan=False)]
Mode = Literal["live", "fresh-cache", "stale-cache", "offline-cache", "local-workbook"]


class Source(BaseModel):
    provider: Literal["World Bank Pink Sheet"] = "World Bank Pink Sheet"
    mode: Mode
    source_url: str | None = None
    downloaded_at: datetime | None = None
    last_modified: str | None = None
    workbook_sha256: str
    latest_observation: Month
    age_hours: float | None = Field(default=None, ge=0)
    note: str | None = None


class Dataset(BaseModel):
    prices: dict[Month, dict[Asset, Positive]]
    source: Source


class Window(BaseModel):
    start: Month | None = None
    end: Month | None = None
    months: int = Field(default=24, ge=3, le=600)


class Observation(BaseModel):
    month: Month
    prices_usd: dict[Asset, Positive]
    indexed_first_observation: dict[Asset, Positive]
    mom_pct: dict[Asset, Finite]


class Relationship(BaseModel):
    pearson_r: Finite | None
    paired_months: int
    first_paired_month: Month | None
    last_paired_month: Month | None


class Coverage(BaseModel):
    quoted_months: int
    return_months: int
    change_pct: Finite | None
    monthly_stdev_pct: Finite | None


class Report(BaseModel):
    source: Source
    window: Window
    actual_start: Month
    actual_end: Month
    units: dict[Asset, str]
    history: list[Observation]
    correlations: dict[Asset, Relationship]
    coverage: dict[Asset, Coverage]


class MonthSpan(BaseModel):
    start: Month
    end: Month


class MonthCoverage(BaseModel):
    available: int = Field(ge=0)
    missing: list[MonthSpan]


class AssetQuality(BaseModel):
    quotes: MonthCoverage
    adjacent_returns: MonthCoverage
    gold_paired_returns: MonthCoverage | None = None


class QualityReport(BaseModel):
    source: Source
    requested_start: Month
    requested_end: Month
    calendar_months: int = Field(ge=1)
    workbook_start: Month
    workbook_end: Month
    outside_workbook: list[MonthSpan]
    internal_workbook_gaps: list[MonthSpan]
    assets: dict[Asset, AssetQuality]
