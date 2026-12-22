"""Types shared by explicit historical providers and factor plugins."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Finite = Annotated[float, Field(allow_inf_nan=False, strict=True, ge=-1e12, le=1e12)]
Mode = Literal["fred_observed", "local_unverified"]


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
