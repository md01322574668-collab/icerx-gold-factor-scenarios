<img src="docs/assets/goldmind.svg" width="72" height="72" alt="GoldMind research mark">

# GoldMind · Commodity research workbench

[![GoldMind terminal in offline demo mode](docs/assets/goldmind-terminal.webp)](docs/assets/goldmind-demo.gif)

[Watch the 15-second local demo](docs/assets/goldmind-demo.gif) · [Open the static scenario terminal](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) (GitHub Pages) · Hypothetical inputs, browser-only.

**A reproducible research terminal for gold and commodity history, explicit macro-factor assumptions, seeded scenarios and auditable multi-role research.**

[![Verify](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml/badge.svg)](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml) [![MIT license](https://img.shields.io/badge/license-MIT-gold)](LICENSE) [![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](pyproject.toml)

GoldMind keeps factual historical observations and hypothetical research separate. No account or paid service is needed for deterministic scenario research. An optional LLM may select the emphasis of verified evidence, but it cannot alter calculations. This is an independent project, not a World Bank or Federal Reserve product.

**Author:** Charlotte Taylor · **Python:** 3.11–3.13

[简体中文](docs/README.zh-CN.md)

## Start GoldMind locally

Requires Python 3.11 or newer. From this checkout (Node 22 for the independent frontend):

```bash
python -m pip install .
goldmind serve
```

For a reproducible developer environment, `uv sync --frozen --all-extras` installs the checked lockfile.

The API listens on [127.0.0.1:8000](http://127.0.0.1:8000/docs). Open the legacy historical workspace at [/workbench/](http://127.0.0.1:8000/workbench/). For the new connected research terminal, in a second shell run:

```bash
cd web
npm ci
npm run dev
```

Open the Vite address (normally http://localhost:5173), select **Connected API**, then run a scenario. The default browser-only mode is explicitly local; it never substitutes a local result for a failed server request. The browser demo and Python simulator have different seeded algorithms and are labeled separately.
Install optional extras locally with `python -m pip install '.[dev,mcp,agent]'`
to develop or run the additional integrations. Use `goldmind simulate --help`
to inspect the scenario inputs, or `goldmind mcp-serve` for MCP over stdio
(with the MCP extra installed). These are source-install commands, not registry
instructions.

### What GoldMind does

- Compare sourced observations without mixing publication dates with price dates.
- Explore seeded hypothetical GBM scenarios from declared inputs. Quantile paths
  are conditional illustrations, not target prices, promises, or calibrated forecasts.
- Produce a structured research brief with a deterministic default. The optional
  model adapter is a separate interpretation layer; it can fail or be wrong and
  does not make evidence authoritative. No model account is needed by default.

## Choose your workflow

| I want to… | Start here |
| --- | --- |
| Inspect when two historical windows diverged | Open Commodity Window Lab and compare equal-length calendar periods. |
| Tell a missing quote from a flat market | Run the coverage audit before interpreting the chart. |
| Reproduce a comparison for a review | Keep the same local edition and export JSON or CSV with its provenance. |
| Call the calculations from a notebook | Use the original v1 endpoints or the v2 comparison API. |

## Architecture

```mermaid
flowchart LR
  H[Historical observations] --> P[Explicit provider plugins]
  P --> F[Descriptive factor z-scores]
  H --> W[Legacy Commodity Window Lab]
  A[Declared assumptions] --> Q[Seeded GBM sandbox]
  Q --> E[SHA-256 SQLite editions]
  Q --> R[Four-stage evidence review]
  R --> G[Quant / context / bull / bear / strategist roles]
  L[Opt-in constrained LLM] -. selects evidence emphasis .-> G
  F --> API[FastAPI]
  E --> API
  Q --> API
  G --> API
  API --> WEB[TypeScript Vite terminal]
  Q --> CLI[Typer and Rich CLI]
  E --> CLI
  G --> MCP[Official FastMCP stdio]
  Q --> MCP
  E --> MCP
```

Historical levels, z-scores, coverage and return statistics are computed by software,
not inferred from narrative. The **hypothetical simulator is not calibrated against
historical price or factor returns**. Observation direction assumptions are
descriptive, not estimates of causality.

## GoldMind scenario research and reproducibility

```bash
goldmind simulate --base-price 100 --months 12 --drift-pct 2 --volatility-pct 15 --seed 7 --json > run.json
goldmind freeze run.json --json
goldmind research "Explore uncertainty and opposing assumptions" --debate-rounds 2 --json
goldmind compare <edition-id-a> <edition-id-b> --json
```

Use `--input scenario.json` for custom factors, each with a stable ID, assumed
shock percentage and elasticity. The arithmetic contribution is **shock × elasticity**
in annual drift percentage points. The bounded simulator produces 5th/25th/median/75th/95th
quantiles of generated monthly GBM paths, not estimates of future market probability.
The edition store re-computes before accepting a freeze, deduplicates identical results
and verifies content and run hashes on read. Differences are only shown on comparable
bases, and varying the random seed can change sampling variation.

The FastAPI service exposes:

| API | Use |
|---|---|
| `GET /api/v2/capabilities` | Feature and configured-provider availability, not price |
| `POST /api/v2/scenarios/simulate` | Validated hypothetical paths |
| `GET /api/v2/factors/dashboard` | Explicitly configured CSV/FRED observations |
| `GET/POST /api/v2/editions` | Local content-addressed archive |
| `GET /api/v2/editions/compare?a=...&b=...` | Comparison with basis checks |
| `POST /api/v2/agent/research/stream` | SSE stage / snapshot / result / error events |

Install `.[agent]` to use the actual LangGraph dependency and optional LiteLLM
provider. Default research is deterministic even when LangGraph is installed.
If LangGraph is absent it transparently uses the same bounded built-in state
machine, not a fake model. Optional provider mode only lets a configured LLM
select evidence IDs and emphasis; user prose and numeric observations are not
sent to it. It requires an explicit operator model/key and can incur provider
charges. Missing or invalid responses fail without a silent substitute. No
real model credentials or live inference were used in the offline tests.

Use [`.env.example`](.env.example) as an environment variable reference; set
these in the shell or your own secret manager. The application does not load an
arbitrary `.env` automatically. `ICERX_GOLD_FACTORS_CSV` points to an operator
file with columns `series_id,date,value`; `source=fred` requires the operator's
FRED key. Three supported FRED series are DFII10, DTWEXBGS and T10YIE;
the last has no assumed gold direction, and DTWEXBGS is **not DXY**. See
[DATA.md](DATA.md). The optional FRED transport is tested against recorded-format
test fixtures, not a live key; no licensed market history is bundled.

### MCP local integration

```bash
python -m pip install '.[mcp]'
goldmind mcp-serve
```

For a desktop MCP client, configure the absolute path to the installed command
in the environment where you installed the package:

```json
{
  "mcpServers": {
    "goldmind": {
      "command": "/absolute/path/to/venv/bin/goldmind",
      "args": ["mcp-serve"]
    }
  }
}
```

The SDK exposes `simulate_scenario`, `list_editions`, `compare_editions` and
`research`. The MCP process is read-only for stored editions, accepts no
arbitrary file path from tools, and never calls a model, browser, or trading service.
Set `ICERX_GOLD_EDITION_DB` to choose the shared local archive before starting.

### Deployment

The included Dockerfiles and Compose example publish the web interface on
loopback port 8080 and run the API on an internal network:

```bash
docker compose up --build
```

The images are locally buildable definitions, not a claimed published registry image.
The cloud authoring environment did not have Docker; Compose has not been executed there.
For public deployments add auth, request limits and TLS and do not expose model keys
or unrestricted local archives. See [CI templates](deploy/ci/README.md); the
active Verify workflow continues to run legacy and modern offline Python tests.
The optional enhanced CI and research example are staged as templates until a scoped
workflow-writing authorization is available.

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
[DATA.md](DATA.md) for scope and provenance.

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

See [DATA.md](DATA.md) for upstream attribution, scope, and source notes.
See [CONTRIBUTING.md](CONTRIBUTING.md) for architecture, testing and bug reports.
The [review implementation matrix](docs/review-v2.1.md) records the delivered scope and intentional boundaries.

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
