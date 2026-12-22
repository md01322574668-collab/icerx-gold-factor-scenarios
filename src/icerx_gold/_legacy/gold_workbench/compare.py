"""Equal-length historical comparison, complete-case correlations, and export."""

from __future__ import annotations

import csv
import io
from statistics import StatisticsError, correlation
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..gold_models import Asset, Finite, Month, Positive, Source

ASSETS: tuple[Asset, ...] = ("gold", "silver", "platinum", "brent")
Mode = Literal["frozen", "current", "cache-only", "local-workbook"]
LEVEL_DEFINITION = (
    "Each asset is rebased to 100 on the first calendar month of each period; no later substitute."
)
RETURN_DEFINITION = (
    "Monthly percent changes use two adjacent quotes inside the selected period. Missing values stay missing."
)
COHORT_DEFINITION = "Each gold pair uses the same complete-case months across all four assets in its period; no imputation. Compare counts as well as correlations."


class ComparisonError(ValueError):
    """Comparison cannot be interpreted as requested."""


class Bounds(BaseModel):
    model_config = ConfigDict(frozen=True)
    start: Month
    end: Month


class DataEdition(BaseModel):
    mode: Mode
    source: Source
    first: Month
    last: Month
    transform: str
    artifact_sha256: str | None = None


class ComparativeDataset(BaseModel):
    edition: DataEdition
    levels: dict[Month, dict[Asset, Positive]]


class MonthlyRow(BaseModel):
    month: Month
    level_100: dict[Asset, Positive]
    change_pct: dict[Asset, Finite]
    complete_case: bool


class AssetCoverage(BaseModel):
    valid_quotes: int
    valid_adjacent_returns: int
    missing_quotes: list[Month]
    missing_adjacent_returns: list[Month]
    period_return_pct: Finite | None


class PairResult(BaseModel):
    pearson_r: Finite | None
    n: int
    reason: Literal["fewer_than_three", "constant_series"] | None = None


class PeriodReport(BaseModel):
    window: Bounds
    calendar_months: int
    possible_return_months: int
    common_return_months: list[Month]
    coverage: dict[Asset, AssetCoverage]
    gold_correlations: dict[Asset, PairResult]
    series: list[MonthlyRow]


class ComparisonReport(BaseModel):
    edition: DataEdition
    period_a: PeriodReport
    period_b: PeriodReport
    metric_definitions: dict[str, str]
    limitations: list[str]


DEFAULT_A = Bounds(start="2019-01", end="2019-12")
DEFAULT_B = Bounds(start="2022-01", end="2022-12")


def _ord(month: str) -> int:
    year, n = map(int, month.split("-"))
    if year < 1:
        raise ComparisonError("Years must be 0001 or later.")
    return (year - 1) * 12 + n - 1


def _month(number: int) -> str:
    year, n = divmod(number, 12)
    return f"{year + 1:04d}-{n + 1:02d}"


def _calendar(window: Bounds) -> list[str]:
    start, end = _ord(window.start), _ord(window.end)
    if not 3 <= end - start + 1 <= 120:
        raise ComparisonError("Each period must span 3–120 calendar months.")
    return [_month(n) for n in range(start, end + 1)]


def _pair(rows: list[MonthlyRow], asset: Asset) -> PairResult:
    if len(rows) < 3:
        return PairResult(pearson_r=None, n=len(rows), reason="fewer_than_three")
    try:
        r = correlation([row.change_pct["gold"] for row in rows], [row.change_pct[asset] for row in rows])
        return PairResult(pearson_r=max(-1.0, min(1.0, r)), n=len(rows))
    except StatisticsError:
        return PairResult(pearson_r=None, n=len(rows), reason="constant_series")


def _period(dataset: ComparativeDataset, bounds: Bounds, calendar: list[str]) -> PeriodReport:
    start = dataset.levels.get(calendar[0], {})
    end = dataset.levels.get(calendar[-1], {})
    rows = []
    for index, month in enumerate(calendar):
        levels = dataset.levels.get(month, {})
        prior = dataset.levels.get(calendar[index - 1], {}) if index else {}
        changes = {a: 100 * (levels[a] / prior[a] - 1) for a in ASSETS if a in levels and a in prior}
        rows.append(
            MonthlyRow(
                month=month,
                level_100={a: 100 * levels[a] / start[a] for a in ASSETS if a in levels and a in start},
                change_pct=changes,
                complete_case=len(changes) == len(ASSETS),
            )
        )
    complete = [row for row in rows if row.complete_case]
    coverage = {}
    for asset in ASSETS:
        quote_gaps = [m for m in calendar if asset not in dataset.levels.get(m, {})]
        return_gaps = [row.month for row in rows[1:] if asset not in row.change_pct]
        coverage[asset] = AssetCoverage(
            valid_quotes=len(calendar) - len(quote_gaps),
            valid_adjacent_returns=len(calendar) - 1 - len(return_gaps),
            missing_quotes=quote_gaps,
            missing_adjacent_returns=return_gaps,
            period_return_pct=(
                100 * (end[asset] / start[asset] - 1) if asset in end and asset in start else None
            ),
        )
    return PeriodReport(
        window=bounds,
        calendar_months=len(calendar),
        possible_return_months=len(calendar) - 1,
        common_return_months=[row.month for row in complete],
        coverage=coverage,
        gold_correlations={asset: _pair(complete, asset) for asset in ASSETS[1:]},
        series=rows,
    )


def compare_periods(dataset: ComparativeDataset, a: Bounds, b: Bounds) -> ComparisonReport:
    ca, cb = _calendar(a), _calendar(b)
    if a.end >= b.start:
        raise ComparisonError("The earlier period must end before the later period starts.")
    if len(ca) != len(cb):
        raise ComparisonError("Use periods of equal calendar length.")
    if a.start < dataset.edition.first or b.end > dataset.edition.last:
        raise ComparisonError(
            f"Both periods must be inside the edition ({dataset.edition.first} to {dataset.edition.last})."
        )
    caveats = [
        "Same-length windows need not cover the same calendar seasons.",
        "Endpoint change requires both endpoint quotes and can span an interior gap; consult the coverage audit.",
        "Pearson correlation is descriptive and may be unstable in short windows. It is not evidence of causality or a forecast.",
        "Historical monthly USD benchmarks and derived indices are not live prices, transaction returns, or investment advice.",
    ]
    if a.start < "2025-06" <= b.end:
        caveats.append(
            "The Pink Sheet Description records gold and platinum benchmark methodology changes beginning June 2025. Cross-break comparisons are not a like-for-like source-method experiment."
        )
    return ComparisonReport(
        edition=dataset.edition,
        period_a=_period(dataset, a, ca),
        period_b=_period(dataset, b, cb),
        metric_definitions={
            "levels": LEVEL_DEFINITION,
            "returns": RETURN_DEFINITION,
            "cohort": COHORT_DEFINITION,
        },
        limitations=caveats,
    )


def comparison_csv(report: ComparisonReport) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(
        [
            "period",
            "month",
            "asset",
            "level_start_100",
            "monthly_change_pct",
            "in_common_return_cohort",
            "period_return_pct_start_to_end",
            "workbook_sha256",
            "source_url",
            "downloaded_at",
            "artifact_sha256",
            "mode",
        ]
    )
    source = report.edition.source
    for period_name, period in (("A", report.period_a), ("B", report.period_b)):
        for row in period.series:
            for asset in ASSETS:
                writer.writerow(
                    [
                        period_name,
                        row.month,
                        asset,
                        row.level_100.get(asset),
                        row.change_pct.get(asset),
                        row.complete_case,
                        period.coverage[asset].period_return_pct if row.month == period.window.end else None,
                        source.workbook_sha256,
                        source.source_url,
                        source.downloaded_at,
                        report.edition.artifact_sha256,
                        report.edition.mode,
                    ]
                )
    return out.getvalue()
