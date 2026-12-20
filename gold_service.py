"""Deterministic historical comparison and tabular export."""
import csv
import io
from pathlib import Path
import os
from statistics import correlation, stdev

from gold_cache import Repository
from gold_models import Dataset, Report, Window
from gold_provider import WorldBankProvider

ASSETS = ("gold", "silver", "platinum", "brent")
UNITS = dict.fromkeys(ASSETS[:3], "USD per troy ounce") | {"brent": "USD per barrel"}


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
    dates = [d for d in sorted(dataset.prices) if
             (window.start is None or d >= window.start) and (window.end is None or d <= window.end)]
    if window.start is None:
        dates = dates[-window.months:]
    if not dates:
        raise EmptyWindow("No World Bank observations matched the requested window")
    bases = {}
    rows = []
    for date in dates:
        values = dataset.prices[date]
        bases.update({a: v for a, v in values.items() if a not in bases})
        prior = dataset.prices.get(prior_month(date), {})
        rows.append({"month": date, "prices_usd": values,
                     "indexed_first_observation": {a: 100 * v / bases[a] for a, v in values.items()},
                     "mom_pct": {a: 100 * (v / prior[a] - 1) for a, v in values.items() if a in prior}})
    corr = {}
    coverage = {}
    for a in ASSETS:
        quote = [r["prices_usd"][a] for r in rows if a in r["prices_usd"]]
        moves = [r["mom_pct"][a] for r in rows if a in r["mom_pct"]]
        coverage[a] = {"quoted_months": len(quote), "return_months": len(moves),
                       "change_pct": 100 * (quote[-1] / quote[0] - 1) if len(quote) >= 2 else None,
                       "monthly_stdev_pct": stdev(moves) if len(moves) >= 2 else None}
        if a == "gold":
            continue
        pairs = [r for r in rows if {"gold", a} <= r["mom_pct"].keys()]
        value = None
        if len(pairs) >= 3:
            try:
                value = correlation([r["mom_pct"]["gold"] for r in pairs], [r["mom_pct"][a] for r in pairs])
            except ValueError:
                pass
        corr[a] = {"pearson_r": value, "paired_months": len(pairs),
                   "first_paired_month": pairs[0]["month"] if pairs else None,
                   "last_paired_month": pairs[-1]["month"] if pairs else None}
    return Report(source=dataset.source, window=window, actual_start=dates[0], actual_end=dates[-1],
                  units=UNITS, history=rows, correlations=corr, coverage=coverage)


def export_csv(result: Report) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["month", "asset", "price", "unit", "index_first_quote_100", "mom_pct",
                     "provenance_mode", "workbook_sha256", "source_url", "downloaded_at"])
    for row in result.history:
        for a in ASSETS:
            if a in row.prices_usd:
                writer.writerow([row.month, a, row.prices_usd[a], result.units[a],
                                 row.indexed_first_observation[a], row.mom_pct.get(a, ""),
                                 result.source.mode, result.source.workbook_sha256,
                                 result.source.source_url, result.source.downloaded_at])
    return out.getvalue()
