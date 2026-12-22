# icerx · Gold and Commodity Comparison

Compare gold, silver, platinum and Brent crude using the World Bank's historical monthly benchmark prices. Run it as an installable CLI, call its FastAPI service from a notebook, or import a tidy CSV into a spreadsheet. No account, API key or paid data service is required. This is an independent project, not a World Bank product.

**Author:** Charlotte Taylor · **Version:** 2.0.0 · **Python:** 3.11–3.13

[简体中文](historical-workbench.zh-CN.md)

## Commodity Window Lab

A local workbench compares two ordered historical windows of equal calendar
length. It puts gold, silver, platinum and Brent on a common **start = 100**
scale and makes missing observations visible before calculating paired
monthly-return correlations. Nothing forecasts prices or generates trading
signals.

```bash
python -m pip install .
gold-factor-freeze              # needs internet once; records the local edition
uvicorn gold_api:app --host 127.0.0.1 --port 8000
```

Open **[http://127.0.0.1:8000/workbench/](http://127.0.0.1:8000/workbench/)**.
The default compares 2019 and 2022 from your prepared 2019–2025 edition.
Edit the months, inspect the shared scales and date gaps, and download JSON
or CSV. The workbench has no external scripts, analytics, model dependencies,
or API credentials. After preparation the default report makes no external
network requests. This repository and Python wheel do **not** contain any
historical price or index observations.

```bash
gold-factor-compare --a-start 2019-01 --a-end 2019-12 --b-start 2022-01 --b-end 2022-12
gold-factor-compare --csv > comparison.csv
curl 'http://127.0.0.1:8000/api/v2/edition?mode=frozen'
curl 'http://127.0.0.1:8000/api/v2/compare.csv?mode=frozen'
```

### How to read a comparison

| Output | Method |
| --- | --- |
| Indexed levels | For each asset, divide by its first calendar month's price and multiply by 100. If that anchor is missing, the line is unavailable; it is not silently rebased to a later date. |
| Monthly change | Uses adjacent quotes strictly inside the window. A gap stays missing and invalidates the return on either side. This is a benchmark change, not an investor's realized return. |
| Endpoint change | Requires both endpoints and may span interior gaps. Check the coverage table alongside it. |
| Gold correlations | Pairwise Pearson correlations are computed on the **same complete-case dates across all four assets** inside each period. Fewer than three paired dates or zero variance returns no value. Treat small samples as descriptive, not causal. |

Same-length windows can still cover different calendar seasons. The workbench
flags the World Bank's June 2025 methodology change for gold and platinum
when the pair of windows spans that boundary. Use the workbook Description tab
and avoid assuming a change in sourcing is a market event.

### Explicit source modes

- **Frozen** (default): prepares a transformed 2019–2025 excerpt locally via
  `gold-factor-freeze`. Refreshing is an explicit command, not a background
  download. If preparation fails, the prior validated local edition stays in place.
- **Current**: selects the existing validated World Bank data provider/cache. It
  can contact official World Bank HTTPS origins, and reports whether it used the
  live workbook, a valid cache, or a stale last-known-good cache.
- **Cache only**: uses ordinary v1 cache storage without network. Prepare it with
  `gold-factor-scenarios --refresh --months 6 --json` if empty.
- **Local workbook** (CLI): `gold-factor-compare --mode local-workbook --snapshot FILE.xlsx`
  reads a workbook supplied by the operator. Its provenance is not attested.

The workbench never silently swaps a missing mode for another. Set
`GOLD_EDITION_PATH` to use the same local transformed edition across CLI and
server processes. The edition contains the workbook acquisition time, source
URL and SHA-256, plus a digest of the local artifact on output. A catalogue
license is not proof of series-specific redistribution rights: see
[DATA.md](../DATA.md) for scope and provenance.

## Original CLI and v1 routes

```bash
python -m pip install .
gold-factor-scenarios --months 24
gold-factor-scenarios --start 2025-01 --end 2025-12 --csv > pink-sheet-2025.csv
gold-factor-scenarios --months 24 --json
```

`--start` sets an inclusive lower bound instead of a trailing window. `--end`
is inclusive and can be used alone to take the trailing window as of a historical
month. The output uses observations published in the currently retrieved edition,
not a point-in-time vintage. For strict reproducibility, preserve the exact source
workbook under the provider's terms and rerun with `--snapshot PATH.xlsx`. The tool
labels externally supplied local workbooks as unverified and returns their digest.

## Start the API

```bash
uvicorn gold_api:app --host 127.0.0.1 --port 8000
curl 'http://127.0.0.1:8000/api/v1/report?start=2025-01&end=2025-12'
curl 'http://127.0.0.1:8000/api/v1/report.csv?months=24' -o commodities.csv
```

Open [Swagger UI](http://127.0.0.1:8000/docs) for the complete contract.
`GET /api/v1/source` returns provenance; `GET /health` is a process probe, not
a promise that the upstream data source is available. Invalid or empty windows
return 422. An unavailable upstream with no eligible cache returns 503.
The API is intended for localhost or a trusted network. Add your own TLS, auth
and request limits before any public service deployment.

## A real, reproducible case

Using the World Bank's December 2026 monthly workbook checked on 20 December,
gold averaged **USD 3,821 per troy ounce in November 2026**. Across June–November
2026 (six paired monthly percentage changes), the estimated Pearson correlations
with gold were approximately **0.962 for silver, 0.969 for platinum and 0.535 for
Brent**. This tiny window is a workflow example, not evidence of stable
relationships. Compare it with longer and earlier windows:

```bash
gold-factor-scenarios --start 2026-06 --end 2026-11 --json
gold-factor-scenarios --start 2025-01 --end 2026-11 --json
```

The report records pair counts and date bounds, each asset's quoted and return
coverage, monthly standard deviation, and first-to-last quoted-price change.
Index values rebase each series to its own first available quote within the chosen
window; check coverage before comparing indexed series that start in different months.
A monthly change requires the previous adjacent month's actual quote and may use
a quote just before the output window. No gaps are filled or treated as one
month. Correlations need at least three overlapping observations and
non-constant series. All output is descriptive, not a forecast, causal estimate
or investment recommendation.

## Operational behavior

The default disk cache refreshes after 24 hours; on upstream failure it may return
a clearly marked stale cache no older than 90 days. Explicit offline use is
network-free and obeys the same maximum age. A download timestamp describes the
workbook fetch, not the newest price observation. Local reads are size-bounded and
writes atomically replace only after validating the workbook. A known official
edition is used if discovery fails; it is labeled and cannot downgrade a newer
cache. Do not prefill or modify the cache with untrusted content.

```bash
export GOLD_CACHE_PATH=/path/to/writable/pink-sheet.json
gold-factor-scenarios --refresh --months 6 --json
gold-factor-scenarios --offline --months 6 --csv
```

Opaque HTTP or spreadsheet failure never creates or substitutes fictional records.

## Source, support and contributing

See [DATA.md](../DATA.md) for upstream attribution, scope, and source notes.
See [CONTRIBUTING.md](../CONTRIBUTING.md) for architecture, testing and bug reports.

## Audit coverage before comparing returns

```bash
gold-factor-scenarios --start 2025-01 --end 2025-12 --quality
curl 'http://127.0.0.1:8000/api/v1/quality?start=2025-01&end=2025-12'
```

The audit counts calendar months, not just published observations. It separates
dates before or after the workbook's gold-anchored range from gaps inside it.
For each commodity it returns counts and inclusive runs of missing monthly
quotes and adjacent returns. For each non-gold series it also reports which
months lack a pair of adjacent returns with gold. A quote in the immediately
preceding month can count toward a first-month return. The audit does not
impute any data or change the original report's observation-window semantics.

With no explicit start, the quality window ends at the requested end month
or the latest available observation and covers the requested number of calendar
months. Explicit ranges may span up to 1,200 months. An entirely out-of-range
window returns zero available counts rather than implying the source published
zeros. The response includes the same source, edition and cache provenance as
the comparison report. The CLI's `--quality` flag emits JSON by itself.
