"""Prospectively register a scenario and score it against dated, supplied quotes.

Existing hypothetical editions are ineligible by default. A separate, one-shot
registration records the origin observation and the scenario's terminal median
and interval before the target date. No historic registration time can be
provided through the operator entry points.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..domain.models import StoredEdition
from ..infrastructure.storage import SQLiteRepository
from .editions import EditionStore
from .engine import canonical_bytes

MAX_CSV = 2 * 1024 * 1024
MAX_ROWS = 10_000
MAX_FORECASTS = 1_000
COLUMNS = ("date", "available_at", "series_id", "source", "currency", "unit", "basis", "price")
Slug = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,96}$")]
Price = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=0.000001, le=1e12)]
Sha = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
CohortKey = tuple[str, str, str, str, str]

LIMITATIONS = (
    "Only separately registered prospective scenarios are eligible. Ordinary historical or synthetic editions are not forecasts.",
    "Quoted observations are operator-supplied; source rights, authenticity, availability timestamps and local clock are not independently verified.",
    "Each modeled month is matched to 30 calendar days using the origin quote date; exact date matches only. No previous/next trading-day substitution or backfill.",
    "Coverage measures hits within hypothetical path p05–p95, not a calibrated market confidence interval; direction treats a flat price as a separate outcome.",
    "MAPE uses the realized price denominator. Aggregates across different quote series, sources, or bases are omitted.",
    "No statistical skill, investment suitability or comparison to a benchmark can be inferred from this descriptive scorecard.",
)


class Quote(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    date: date
    available_at: datetime
    series_id: Slug
    source: Slug
    currency: Literal["USD"]
    unit: Literal["troy_ounce"]
    basis: Literal["spot_close", "spot_fixing"]
    price: Price

    @field_validator("available_at")
    @classmethod
    def aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Observation availability must include a timezone.")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def validate_date(self):
        if not date(1900, 1, 1) <= self.date <= date(2500, 12, 31):
            raise ValueError("Observation date is outside supported bounds.")
        if self.available_at.date() < self.date:
            raise ValueError("A dated quote cannot be available before its observation date (UTC).")
        return self

    @property
    def cohort(self) -> CohortKey:
        return (self.series_id, self.source, self.currency, self.unit, self.basis)


class ForecastRegistration(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    edition_id: str = Field(pattern=r"^ed-[0-9a-f]{64}$")
    origin: Quote
    origin_csv_sha256: Sha
    registered_at: datetime
    target_date: date
    horizon_days: int = Field(strict=True, ge=30, le=1800, multiple_of=30)
    p05: Price
    p50: Price
    p95: Price

    @model_validator(mode="after")
    def validate_time_and_prices(self):
        if self.registered_at.tzinfo is None or self.registered_at.utcoffset() is None:
            raise ValueError("Registration timestamp must include a timezone.")
        if not (
            self.origin.available_at <= self.registered_at
            and self.origin.date
            <= self.registered_at.astimezone(UTC).date()
            <= self.origin.date + timedelta(days=1)
            and self.target_date == self.origin.date + timedelta(days=self.horizon_days)
            and self.registered_at.astimezone(UTC).date() < self.target_date
        ):
            raise ValueError(
                "Registration requires an available origin quote and a future exact target date."
            )
        if not self.p05 <= self.p50 <= self.p95:
            raise ValueError("Terminal interval must contain the median.")
        return self


def horizon_days(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{1,3}d", value):
        raise ValueError("Horizon must use days, such as 30d.")
    days = int(value[:-1])
    if not 30 <= days <= 1800 or days % 30:
        raise ValueError("Horizon must be a multiple of 30d through 1800d.")
    return days


def read_quotes(path: Path, *, now: datetime) -> tuple[dict[tuple[CohortKey, date], Quote], str]:
    if not path.is_file():
        raise ValueError("Expected a regular local quotes CSV.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_CSV + 1)
    if not raw or len(raw) > MAX_CSV:
        raise ValueError("Quotes CSV is empty or exceeds the 2 MiB limit.")
    quotes: dict[tuple[CohortKey, date], Quote] = {}
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError("Unexpected quotes CSV header.")
        for number, row in enumerate(reader, 1):
            if number > MAX_ROWS or None in row or any(value is None for value in row.values()):
                raise ValueError("Invalid row structure or too many rows.")
            # Require unambiguous calendar dates, timezone-bearing availability,
            # and a decimal/scientific numeric string (not Infinity or NaN).
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["date"]):
                raise ValueError("Expected ISO calendar date.")
            if not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})",
                row["available_at"],
            ):
                raise ValueError("Expected ISO timezone-bearing availability.")
            if not re.fullmatch(r"[+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", row["price"]):
                raise ValueError("Expected a positive numeric price.")
            columns: dict = dict(row)
            columns["price"] = float(row["price"])
            quote = Quote.model_validate(columns)
            key = (quote.cohort, quote.date)
            if key in quotes or quote.available_at > now:
                raise ValueError("Duplicate or future-available quote.")
            quotes[key] = quote
    except (UnicodeError, csv.Error, ValueError, OverflowError):
        raise ValueError(
            "Invalid quotes CSV: check schema, prices, dates, availability and duplicates."
        ) from None
    return quotes, sha256(raw).hexdigest()


def _check_edition(registration: ForecastRegistration, edition: StoredEdition | None) -> None:
    if edition is None or edition.meta.edition_id != registration.edition_id:
        raise ValueError("Registered edition is missing.")
    request = edition.result.request
    terminal = edition.result.fan[-1]
    created = datetime.fromisoformat(edition.meta.created_at)
    if (
        created.tzinfo is None
        or created > registration.registered_at
        or request.base_mode != "operator_assumption"
        or request.base_price != registration.origin.price
        or request.horizon_months * 30 != registration.horizon_days
        or terminal.month != request.horizon_months
        or (terminal.p05, terminal.p50, terminal.p95)
        != (registration.p05, registration.p50, registration.p95)
    ):
        raise ValueError("Registered scenario does not match its verified edition and observation.")


def register_forecast(
    store: Path,
    edition_id: str,
    origin: date,
    series_id: str,
    horizon: str,
    observations: Path,
    *,
    source: str | None = None,
    basis: str | None = None,
) -> dict:
    """Register a single operator-assumption edition. No caller-set freeze time."""
    now = datetime.now(UTC)
    days = horizon_days(horizon)
    if not store.is_file():
        raise ValueError("Scenario edition archive does not exist.")
    quotes, digest = read_quotes(observations, now=now)
    matches = [
        q
        for q in quotes.values()
        if q.date == origin
        and q.series_id == series_id
        and (source is None or q.source == source)
        and (basis is None or q.basis == basis)
    ]
    if len(matches) != 1:
        raise ValueError("Select one unambiguous supplied origin observation.")
    baseline = matches[0]
    edition = EditionStore(store, repository=SQLiteRepository(store, read_only=True)).get(edition_id)
    if edition is None:
        raise ValueError("Scenario edition not found.")
    terminal = edition.result.fan[-1]
    registration = ForecastRegistration(
        edition_id=edition_id,
        origin=baseline,
        origin_csv_sha256=digest,
        registered_at=now,
        target_date=origin + timedelta(days=days),
        horizon_days=days,
        p05=terminal.p05,
        p50=terminal.p50,
        p95=terminal.p95,
    )
    _check_edition(registration, edition)
    payload = canonical_bytes(registration.model_dump(mode="json"))
    fingerprint = sha256(payload).hexdigest()
    cohort_sha = sha256(canonical_bytes(baseline.cohort)).hexdigest()
    SQLiteRepository(store).insert_forecast(fingerprint, cohort_sha, origin.isoformat(), days, payload)
    return {"registration_sha256": fingerprint, **registration.model_dump(mode="json")}


def _direction(value: float, baseline: float) -> int:
    return int(value > baseline) - int(value < baseline)


def _metrics(samples: list[dict]) -> dict:
    n = len(samples)
    return {
        "sample_count": n,
        "mape_pct": (sum(x["absolute_percentage_error"] for x in samples) / n) if n else None,
        "interval_coverage_pct": (100 * sum(x["interval_hit"] for x in samples) / n) if n else None,
        "directional_accuracy_pct": (100 * sum(x["direction_hit"] for x in samples) / n) if n else None,
    }


def evaluate(
    store: Path,
    horizon: str = "30d",
    observations: Path | None = None,
) -> dict:
    """Read-only prospective scenario assessment. Missing data stays missing."""
    now = datetime.now(UTC)
    days = horizon_days(horizon)
    quotes, quote_sha = read_quotes(observations, now=now) if observations else ({}, None)
    repo = SQLiteRepository(store, read_only=True)
    edition_store = EditionStore(store, repository=repo)
    rows = repo.read_forecasts(days, MAX_FORECASTS)
    by_cohort: dict[CohortKey, list[dict]] = defaultdict(list)
    counts: dict[CohortKey, dict[str, int]] = defaultdict(
        lambda: {"registered_count": 0, "pending_count": 0, "missing_count": 0}
    )
    seen = set()
    for row in rows:
        payload = row["payload"]
        fingerprint = row["registration_sha256"]
        if not isinstance(payload, bytes) or sha256(payload).hexdigest() != fingerprint:
            raise ValueError("Forecast registration failed its integrity check.")
        record = ForecastRegistration.model_validate_json(payload)
        cohort = record.origin.cohort
        identity = (cohort, record.origin.date, record.horizon_days)
        if (
            record.registered_at > now
            or record.horizon_days != days
            or row["horizon_days"] != days
            or row["origin_date"] != record.origin.date.isoformat()
            or sha256(canonical_bytes(cohort)).hexdigest() != row["cohort_sha256"]
            or identity in seen
        ):
            raise ValueError("Forecast registration has invalid identity, date, or duplicate origin.")
        seen.add(identity)
        _check_edition(record, edition_store.get(record.edition_id))
        counts[cohort]["registered_count"] += 1
        # A target date equal to today but with no available quote remains pending.
        actual = quotes.get((cohort, record.target_date))
        if actual is None:
            kind = "pending_count" if record.target_date >= now.date() else "missing_count"
            counts[cohort][kind] += 1
            continue
        if actual.available_at <= record.registered_at:
            raise ValueError("Realized quote must become available after registration.")
        by_cohort[cohort].append(
            {
                "registration_sha256": fingerprint,
                "edition_id": record.edition_id,
                "origin_date": record.origin.date.isoformat(),
                "registered_at": record.registered_at.isoformat(),
                "origin_price": record.origin.price,
                "origin_csv_sha256": record.origin_csv_sha256,
                "target_date": record.target_date.isoformat(),
                "realized_available_at": actual.available_at.isoformat(),
                "p05": record.p05,
                "p50": record.p50,
                "p95": record.p95,
                "realized_price": actual.price,
                "absolute_percentage_error": 100 * abs(actual.price - record.p50) / actual.price,
                "interval_hit": record.p05 <= actual.price <= record.p95,
                "direction_hit": _direction(record.p50, record.origin.price)
                == _direction(actual.price, record.origin.price),
            }
        )

    cohorts = [
        {
            **dict(zip(("series_id", "source", "currency", "unit", "basis"), cohort)),
            **counts[cohort],
            **_metrics(by_cohort[cohort]),
            "samples": by_cohort[cohort],
        }
        for cohort in sorted(counts)
    ]
    scored = [samples for samples in by_cohort.values() if samples]
    n = sum(len(samples) for samples in scored)
    aggregate = _metrics(scored[0]) if len(scored) == 1 else {**_metrics([]), "sample_count": n}
    return {
        "schema_version": 1,
        "mode": "prospective_scenario_scorecard",
        "status": "available" if n else "no_scored_observations",
        "horizon": horizon,
        "as_of": now.isoformat(),
        "observation_mode": "operator_supplied_unverified" if observations else "not_configured",
        "observations_sha256": quote_sha,
        **{
            key: sum(x[key] for x in counts.values())
            for key in ("registered_count", "pending_count", "missing_count")
        },
        **aggregate,
        "cohorts": cohorts,
        "limitations": list(LIMITATIONS),
    }
