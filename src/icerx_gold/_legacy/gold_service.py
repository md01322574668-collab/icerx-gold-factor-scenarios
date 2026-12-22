"""Deterministic historical comparison and tabular export."""

import csv
import io
import os
from pathlib import Path
from statistics import correlation, stdev

from .gold_cache import Repository
from .gold_models import (
    Asset,
    AssetQuality,
    Coverage,
    Dataset,
    MonthCoverage,
    MonthSpan,
    Observation,
    QualityReport,
    Relationship,
    Report,
    Window,
)
from .gold_provider import WorldBankProvider

ASSETS: tuple[Asset, ...] = ("gold", "silver", "platinum", "brent")
UNITS = {asset: "USD per barrel" if asset == "brent" else "USD per troy ounce" for asset in ASSETS}


class EmptyWindow(ValueError):
    """The requested date bounds contain no data."""


def repository(path: Path | None = None) -> Repository:
    if path is None:
        if custom := os.getenv("GOLD_CACHE_PATH"):
            path = Path(custom).expanduser()
        else:
            cache_home = Path(os.getenv("XDG_CACHE_HOME", str(Path.home() / ".cache")))
            path = cache_home / "icerx-gold" / "pink-sheet.json"
    return Repository(WorldBankProvider(), path)


def prior_month(month: str) -> str:
    year, mon = map(int, month.split("-"))
    return f"{year - (mon == 1):04d}-{mon - 1 if mon > 1 else 12:02d}"


def report(dataset: Dataset, window: Window) -> Report:
    if window.start and window.end and window.start > window.end:
        raise EmptyWindow("start must be earlier than or equal to end")
    dates = [
        d
        for d in sorted(dataset.prices)
        if (window.start is None or d >= window.start) and (window.end is None or d <= window.end)
    ]
    if window.start is None:
        dates = dates[-window.months :]
    if not dates:
        raise EmptyWindow("No World Bank observations matched the requested window")
    bases = {}
    rows: list[Observation] = []
    for date in dates:
        values = dataset.prices[date]
        bases.update({a: v for a, v in values.items() if a not in bases})
        prior = dataset.prices.get(prior_month(date), {})
        rows.append(
            Observation(
                month=date,
                prices_usd=values,
                indexed_first_observation={a: 100 * v / bases[a] for a, v in values.items()},
                mom_pct={a: 100 * (v / prior[a] - 1) for a, v in values.items() if a in prior},
            )
        )
    corr: dict[Asset, Relationship] = {}
    coverage = {}
    for a in ASSETS:
        quote = [r.prices_usd[a] for r in rows if a in r.prices_usd]
        moves = [r.mom_pct[a] for r in rows if a in r.mom_pct]
        coverage[a] = Coverage(
            quoted_months=len(quote),
            return_months=len(moves),
            change_pct=100 * (quote[-1] / quote[0] - 1) if len(quote) >= 2 else None,
            monthly_stdev_pct=stdev(moves) if len(moves) >= 2 else None,
        )
        if a == "gold":
            continue
        pairs = [r for r in rows if {"gold", a} <= r.mom_pct.keys()]
        value = None
        if len(pairs) >= 3:
            try:
                value = correlation([r.mom_pct["gold"] for r in pairs], [r.mom_pct[a] for r in pairs])
            except ValueError:
                pass
        corr[a] = Relationship(
            pearson_r=value,
            paired_months=len(pairs),
            first_paired_month=pairs[0].month if pairs else None,
            last_paired_month=pairs[-1].month if pairs else None,
        )
    return Report(
        source=dataset.source,
        window=window,
        actual_start=dates[0],
        actual_end=dates[-1],
        units=UNITS,
        history=rows,
        correlations=corr,
        coverage=coverage,
    )


def export_csv(result: Report) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(
        [
            "month",
            "asset",
            "price",
            "unit",
            "index_first_quote_100",
            "mom_pct",
            "provenance_mode",
            "workbook_sha256",
            "source_url",
            "downloaded_at",
        ]
    )
    for row in result.history:
        for a in ASSETS:
            if a in row.prices_usd:
                writer.writerow(
                    [
                        row.month,
                        a,
                        row.prices_usd[a],
                        result.units[a],
                        row.indexed_first_observation[a],
                        row.mom_pct.get(a, ""),
                        result.source.mode,
                        result.source.workbook_sha256,
                        result.source.source_url,
                        result.source.downloaded_at,
                    ]
                )
    return out.getvalue()


def _month_number(month: str) -> int:
    year, mon = map(int, month.split("-"))
    if year < 1:
        raise EmptyWindow("Month year must be 0001 or later")
    return (year - 1) * 12 + mon - 1


def _format_month(number: int) -> str:
    year, month = divmod(number, 12)
    return f"{year + 1:04d}-{month + 1:02d}"


def _spans(months: list[int]) -> list[MonthSpan]:
    """Compress consecutive, ascending month indices into closed intervals."""
    runs: list[tuple[int, int]] = []
    for month in months:
        if runs and month == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], month)
        else:
            runs.append((month, month))
    return [MonthSpan(start=_format_month(start), end=_format_month(end)) for start, end in runs]


def _coverage(calendar: range, available: set[int]) -> MonthCoverage:
    return MonthCoverage(
        available=len(available), missing=_spans([m for m in calendar if m not in available])
    )


def quality_report(dataset: Dataset, window: Window) -> QualityReport:
    """Audit every calendar month, independent of existing observation-window semantics."""
    if not dataset.prices:
        raise EmptyWindow("No World Bank observations to audit")
    prices = {_month_number(month): row for month, row in dataset.prices.items()}
    first, last = min(prices), max(prices)
    end = _month_number(window.end) if window.end else last
    start = _month_number(window.start) if window.start else end - window.months + 1
    if start < 0 or start > end:
        raise EmptyWindow("Requested calendar window starts before year 0001 or after its end")
    if end - start + 1 > 1200:
        raise EmptyWindow("Data quality windows may span at most 1,200 months")
    calendar = range(start, end + 1)
    quotes = {asset: {m for m in calendar if asset in prices.get(m, {})} for asset in ASSETS}
    returns = {asset: {m for m in quotes[asset] if asset in prices.get(m - 1, {})} for asset in ASSETS}
    return QualityReport(
        source=dataset.source,
        requested_start=_format_month(start),
        requested_end=_format_month(end),
        calendar_months=len(calendar),
        workbook_start=_format_month(first),
        workbook_end=_format_month(last),
        outside_workbook=_spans([m for m in calendar if m < first or m > last]),
        internal_workbook_gaps=_spans([m for m in calendar if first <= m <= last and m not in prices]),
        assets={
            asset: AssetQuality(
                quotes=_coverage(calendar, quotes[asset]),
                adjacent_returns=_coverage(calendar, returns[asset]),
                gold_paired_returns=None
                if asset == "gold"
                else _coverage(calendar, returns[asset] & returns["gold"]),
            )
            for asset in ASSETS
        },
    )
