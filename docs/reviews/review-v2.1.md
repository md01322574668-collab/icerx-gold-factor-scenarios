# GoldMind 2.1: review-to-implementation matrix

Historical record for v2.1; later releases supersede its delivery status.

This record tracks the technical recommendations and the deliberately bounded
implementation. It is not a claim of forecast accuracy, investment performance,
community popularity, or paid AI access.

| Review area | Delivered behavior | Boundary / follow-up |
|---|---|---|
| Domain architecture | Additive `src/icerx_gold` domain, provider, factor, scenario, agent, API, MCP and CLI packages; preserve legacy import paths | Existing historical module layout remains as compatibility surface; no breaking migration |
| Provider framework | Typed protocol, bounded local CSV and authorized FRED endpoint, explicit provenance, no forward filling | FRED HTTP contract is fixture-tested; live key not supplied. DXY, CFTC, WGC and unrestricted news feeds not enabled without verified source/rights |
| Quantitative core | Prior-observation z-scores; signed score only for explicit directions; operator-defined shock × elasticity; seeded monthly GBM path quantiles | No empirical fitted drift, predictive confidence interval, assigned real-world probabilities, trading signal or price target |
| Editions | Content-addressed SQLite, SHA-256, duplicate collapse, validated freeze/read, basis-aware comparison and input changes | Archive is for reproducible hypothetical assumptions, not a prediction leaderboard or causal attribution |
| Agent orchestration | Actual opt-in LangGraph engine, default deterministic four stages / five roles, bounded rounds and SSE; validated roles/evidence | LiteLLM selects emphasis/allowed IDs only, no invented claims, no arbitrary tool calls, no real LLM provider verified. No automatically fabricated current sentiment |
| MCP | Official Python SDK FastMCP stdio with simulation, list, comparison and deterministic review; tested with actual MCP client | Read-only archive, no remote credentials, arbitrary tools, external model or automatic trading |
| Web | TypeScript + Vite responsive research terminal; offline browser illustration and connected API, editable shocks, fan visualization, freeze/diff/export, SSE | Vite static deployment is appropriate for an offline demo; no Next.js runtime or third-party chart services. No OHLC candlesticks without licensed OHLC series |
| Engineering | Python installable wheel/sdist, uv lock, Ruff, mypy, Python and browser test suite, Docker Compose definitions | Docker was unavailable for execution in authoring environment; no claims of a built or published container |
| CI | Existing public Verify workflow executes offline regression tests; Linux 3.12 additional quality test runs lint/types and npm build. Enhanced workflows supplied as reviewable templates | Do not broaden GitHub account scope for a CI file. Optional templates do not run until explicitly activated by a repository-scoped maintainer |
| Distribution | English-first README, bilingual docs, original mark and static offline demo files for branch Pages | No spam posts, fabricated daily updates, self-issued registry badge, or repeated automated financial market commentary |
| Daily brief | One-command deterministic research with explicit assumptions and artifact-only workflow template | No scheduled commits of unsupported current market analysis; deliberate manual generation. Wait for verified public data/license and explicit spending limits before adding a live scheduled feed |

## Verification commands

```sh
uv sync --frozen --all-extras
uv run pytest -q --cov=icerx_gold --cov-fail-under=85
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src/icerx_gold
(cd web && npm ci && npm test && npm run build)
# Optional browser suite (use a locally installed Chromium; for API mode provide a running test API).
(cd web && npm run test:browser)
./scripts/build-demo.sh
```

The optional provider tests use fixtures/mocks explicitly. The review is an aid
to engineering discipline, not a requirement to add unnecessary or unverifiable
frameworks. Model outputs and simulated distributions are not market advice.

## Local acceptance snapshot

- Clean uv lock environment: 56 tests passed, 1 wheel-specific test skipped; the separate installed-wheel test passed. New package coverage 87.30%.
- Ruff lint/format, mypy (25 source files), and npm unit tests (4) passed. TypeScript production and static builds passed.
- Two real Chromium end-to-end tests: mobile offline mode with no API traffic; connected mode with real local Uvicorn, scenario, two archive editions, comparisons and SSE.
- Actual screenshot and 15.2-second captured GIF, 76 frames; no external or model requests.

- First hosted Verify run exposed Windows CP1252 redirected CLI output; CLI now emits ASCII-safe JSON preserving all decoded Unicode, with a regression assertion. Linux and package jobs had passed in that run.
