# icerx · Gold and Commodity Comparison

Compare gold, silver, platinum and Brent crude using the World Bank's historical monthly benchmark prices. Run it as an installable CLI, call its FastAPI service from a notebook, or import a tidy CSV into a spreadsheet. No account, API key or paid data service is required. This is an independent project, not a World Bank product.

**Author:** Charlotte Taylor · **Stage:** v1.0.0 · **Python:** 3.11–3.13

## Quick start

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

See [DATA.md](DATA.md) for upstream attribution, scope, and source notes.
See [CONTRIBUTING.md](CONTRIBUTING.md) for architecture, testing and bug reports.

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
