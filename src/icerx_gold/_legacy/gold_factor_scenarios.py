import argparse
import io
import math
import re
from statistics import correlation
from xml.etree import ElementTree
from zipfile import ZipFile

from .source_fetch import retrieve

PORTAL = "https://www.worldbank.org/en/research/commodity-markets"
KNOWN = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
FILE_LINK = re.compile(
    r"https://thedocs\.worldbank\.org/en/doc/[a-zA-Z0-9-]+/related/CMO-Historical-Data-Monthly\.xlsx", re.I
)
SERIES = {"gold": "gold", "silver": "silver", "platinum": "platinum", "crude oil, brent": "brent"}


def links(html):
    return list(dict.fromkeys(FILE_LINK.findall(html)))


def acquire(snapshot):
    if snapshot:
        return retrieve(KNOWN, snapshot)
    errors = []
    try:
        page, _ = retrieve(PORTAL, timeout=15)
        candidates = links(page.decode("utf-8"))
    except (OSError, ValueError) as e:
        errors.append(str(e))
        candidates = []
    for url in list(dict.fromkeys([*candidates[:3], KNOWN])):
        try:
            data, meta = retrieve(url, timeout=22)
            if not data.startswith(b"PK"):
                raise ValueError("response is not an XLSX ZIP archive")
            meta["discovery"] = "official portal" if url in candidates else "pinned official workbook edition"
            return data, meta
        except (OSError, ValueError) as e:
            errors.append(str(e))
    raise ValueError("No downloadable World Bank workbook: " + "; ".join(errors))


def parse_prices(data):
    def tree(archive, name):
        if archive.getinfo(name).file_size > 30 * 1024 * 1024:
            raise ValueError("Uncompressed workbook section exceeds 30 MiB")
        return ElementTree.fromstring(archive.read(name))

    with ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        strs = (
            [
                "".join(n.text or "" for n in si.iter() if n.tag.endswith("}t") or n.tag == "t")
                for si in tree(archive, "xl/sharedStrings.xml").findall("{*}si")
            ]
            if "xl/sharedStrings.xml" in names
            else []
        )
        for name in names:
            if not re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name):
                continue
            prices = {}
            cols = {}
            for row in tree(archive, name).findall(".//{*}row"):
                cells = {}
                for cell in row.findall("{*}c"):
                    col = re.match(r"[A-Z]+", cell.get("r", ""))
                    if col is None:
                        continue
                    value = cell.find("{*}v")
                    if cell.get("t") == "inlineStr":
                        val = "".join(n.text or "" for n in cell.findall(".//{*}t"))
                    elif value is None:
                        continue
                    elif cell.get("t") == "s":
                        val = strs[int(value.text)]
                    else:
                        val = value.text or ""
                    cells[col[0]] = val.strip()
                possible = {k: SERIES[v.casefold()] for k, v in cells.items() if v.casefold() in SERIES}
                if {"gold", "silver", "platinum", "brent"} <= set(possible.values()):
                    cols = possible
                    continue
                date = next((v for v in cells.values() if re.fullmatch(r"\d{4}M(?:0[1-9]|1[0-2])", v)), None)
                if date and cols:
                    record = {}
                    for column, key in cols.items():
                        try:
                            value = float(cells.get(column, ""))
                        except ValueError:
                            continue
                        if math.isfinite(value) and value > 0:
                            record[key] = value
                    if "gold" in record:
                        prices[date.replace("M", "-")] = record
            if prices:
                return prices
    raise ValueError("No recognizable monthly Gold column and YYYYMMM observations")


def history(prices, months):
    months_sorted = sorted(prices)
    rows = []
    for date in months_sorted[-months:]:
        year, month = map(int, date.split("-"))
        prior = f"{year if month > 1 else year - 1:04d}-{month - 1 if month > 1 else 12:02d}"
        before = prices.get(prior, {})
        row = prices[date]
        changes = {k: round((v / before[k] - 1) * 100, 6) for k, v in row.items() if k in before}
        rows.append({"month": date, "gold_usd_per_troy_ounce": row["gold"], "mom_pct": changes})
    risks = {}
    for factor in ("silver", "platinum", "brent"):
        pairs = [
            (r["mom_pct"]["gold"], r["mom_pct"][factor])
            for r in rows
            if {"gold", factor} <= r["mom_pct"].keys()
        ]
        r = None
        if len(pairs) >= 3:
            try:
                r = round(correlation(*zip(*pairs)), 6)
            except ValueError:
                pass
        risks[factor] = {"pearson_r": r, "paired_months": len(pairs)}
    return {"history": rows, "correlations": risks}


def main():
    from pathlib import Path

    from .gold_models import Window
    from .gold_provider import DataUnavailable, WorldBankProvider
    from .gold_service import export_csv, quality_report, report, repository

    p = argparse.ArgumentParser(description="World Bank gold-price and cross-commodity history")
    p.add_argument("--months", type=int, default=24)
    p.add_argument("--start", help="Inclusive YYYY-MM (when set, replaces the trailing window)")
    p.add_argument("--end", help="Inclusive YYYY-MM")
    p.add_argument("--cache", type=Path, help="Override cache location")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--offline", action="store_true", help="Read a validated cache only")
    source.add_argument("--refresh", action="store_true", help="Attempt a live refresh before cache")
    source.add_argument(
        "--snapshot", help="Use a local World Bank-format monthly XLSX; provenance unverified"
    )
    output = p.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true")
    output.add_argument("--csv", action="store_true")
    output.add_argument("--quality", action="store_true", help="Export JSON calendar coverage and gap audit")
    args = p.parse_args()
    try:
        query = Window(months=args.months, start=args.start, end=args.end)
        ds = (
            WorldBankProvider().local(args.snapshot)
            if args.snapshot
            else repository(args.cache).get(offline=args.offline, refresh=args.refresh)
        )
        if args.quality:
            print(quality_report(ds, query).model_dump_json(indent=2))
            return
        data = report(ds, query)
    except (DataUnavailable, ValueError) as e:
        p.exit(2, f"Gold report failed: {e}\n")
    if args.json:
        print(data.model_dump_json(indent=2))
    elif args.csv:
        print(export_csv(data), end="")
    else:
        print(data.source.model_dump_json())
        print("Month | Gold USD/troy oz | Gold monthly change %")
        for row in data.history:
            change = row.mom_pct.get("gold")
            print(
                f"{row.month} | {row.prices_usd.get('gold', 'n/a')} | "
                + ("n/a" if change is None else f"{change:.4f}")
            )
        print("Correlation and paired observations:")
        for asset, result in data.correlations.items():
            print(f"  {asset}: {result.pearson_r}, n={result.paired_months}")


if __name__ == "__main__":
    main()
