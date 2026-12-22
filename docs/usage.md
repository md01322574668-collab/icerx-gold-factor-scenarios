# GoldMind usage guide

[Overview](../README.md) · [Data and methodology](../DATA.md)

## GoldMind scenario research and reproducibility

```bash
goldmind simulate --base-price 100 --months 12 --drift-pct 2 --volatility-pct 15 --seed 7 --json > run.json
goldmind freeze run.json --json
goldmind research "Explore uncertainty and opposing assumptions" --debate-rounds 2 --language zh --format markdown --freeze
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
| `GET /ready` | Process and configuration readiness (no provider-network probe) |
| `GET /api/v2/capabilities` | Feature and configured-provider availability, not price |
| `POST /api/v2/scenarios/simulate` | Validated hypothetical paths |
| `GET /api/v2/factors/dashboard`, `/factors/latest` | Configured observations; `profile=core\|five` |
| `GET /api/v2/factors/history` | One allowed observed series, bounded date range and provenance |
| `GET /api/v2/context/market-history` | Configured operator-owned dated spot or futures prices |
| `GET /api/v2/context/policy-releases?limit=10` | Opt-in, recent official Fed press release metadata |
| `GET/POST /api/v2/editions` | Local content-addressed archive |
| `GET /api/v2/editions/compare?a=...&b=...` | Comparison with basis checks |
| `POST /api/v2/research/run` | Synchronously return a complete structured research report |
| `POST /api/v2/agent/research/stream`, `/research/stream` | SSE stage / snapshot / result / error events; optional checkpoint |
| `GET /api/v2/agent/research/stream` | Resume retained stream using checkpoint header and event ID |

Install `.[agent]` to use the actual LangGraph dependency and optional LiteLLM
provider. Default research is deterministic even when LangGraph is installed.
If LangGraph is absent it transparently uses the same bounded built-in state
machine, not a fake model. Optional provider mode only lets a configured LLM
select evidence IDs and emphasis; user prose and numeric observations are not
sent to it. It requires an explicit operator model/key and can incur provider
charges. Missing or invalid responses fail without a silent substitute. The deterministic mode is suitable for offline environments. Choose `--language en` or `--language zh` or send the same setting in the research request.
Default `context=none` is offline. Opt into `context=official_news` only with `ICERX_GOLD_ENABLE_OFFICIAL_NEWS=1`; the 72-hour bounded official release/title feed preserves publication/update time and source. Select `context=illustrative_news` for explicitly illustrative offline context. Missing observed data is labeled unavailable, rather than replaced with a fabricated news item.

### Stream recovery

Set `retain_checkpoint: true` in the research POST body when the client wants
to recover from network disconnection. The response contains an
`X-GoldMind-Checkpoint` bearer header and sequential SSE event IDs.
Resume with a GET to the same route, the bearer header, and `Last-Event-ID`.
The original computation is retained for up to five minutes, with a maximum
of 16 retained runs and 16 bounded event frames each.

For a local single-worker server, optionally set `ICERX_GOLD_CHECKPOINT_DB`
to a private SQLite file in an existing directory. Completed event streams can
be replayed after restart; a process interrupted before completion returns a
typed interruption error. The journal stores the bearer digest, not the raw
bearer, and does not retain the original question. Report frames can contain
operator-supplied scenario labels; keep the archive private. Retention is
opt-in per request, and expired entries are purged during store operations.
The browser keeps its resume credential in memory.

Use [`.env.example`](../.env.example) as an environment variable reference; set
these in the shell or your own secret manager. The application does not load an
arbitrary `.env` automatically. `ICERX_GOLD_FACTORS_CSV` points to an operator
file with columns `series_id,date,value`; `source=fred` requires the operator's
FRED key. Three supported FRED series are DFII10, DTWEXBGS and T10YIE;
the last has no assumed gold direction, and DTWEXBGS is **not DXY**. See
[DATA.md](../DATA.md). The FRED transport requires a configured key. Its exact-query cache is fresh
for five minutes and retains the original observation acquisition timestamp
and source digest. Optionally set `ICERX_GOLD_FRED_CACHE` to a private SQLite
file. The cache stores observations rather than API keys. Explicit `refresh=true` bypasses the cache. Expired data and alternative
sources are not substituted for a failed request. Historical data is prepared
by the operator.
Setting `ICERX_GOLD_ENABLE_FED_POLICY=1` enables recent titles, publication timestamps and official
links from the [Federal Reserve Board monetary-policy RSS feed](https://www.federalreserve.gov/feeds/press_monetary.xml).
The separate route is off by default, makes no LLM calls, does not include full article content,
and associates no sentiment, market move, geopolitical score or position with announcements.
Choose the five-factor profile with `profile=five`. For `source=public_macro`, configure
`ICERX_GOLD_ENABLE_PUBLIC_MACRO=1` and optionally `ICERX_GOLD_PUBLIC_CACHE` for
the AI-GPR geopolitical proxy and CFTC COMEX managed-money positions. The other
three macro observations use the configured FRED key; if not configured, incomplete
coverage remains explicit. Alternatively, configure an operator CSV containing all
five series identifiers, as described in [DATA.md](../DATA.md). The CFTC series is
weekly positioning, not gold price; the GPR index is daily, not a market-risk probability.

To access licensed dated gold price observations, configure `ICERX_GOLD_MARKET_CSV`
with the same `series_id,date,value` columns and `GOLD_SPOT_USD` or
`GOLD_FUTURES_USD`. Request `/api/v2/context/market-history` with
`series_id`, `start`, and `end`. The provider does not authenticate the input
source or make a live exchange-price feed. The World Bank workbench is separate.



### Prospective scenario scorecard

Register eligible dated scenarios before their target and score them against a
matching observed price series. See [scorecard methodology and CLI](scorecard.md).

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

For release-pinned uvx and MCPB installs, see [distribution](mcp-distribution.md).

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

The Dockerfiles define local images.
For public deployments add auth, request limits and TLS and do not expose model keys
or unrestricted local archives. See [Verification and deployment](../deploy/ci/README.md) for the hosted gates,
separate required container/Pages workflows, and the weekday illustrative research artifact.

### Extending the research data layer

The provider contract and the canonical scenario, factor, edition and research
types live under `icerx_gold.domain`. Implement a provider with an explicit
source and observation contract, then register an instantiated provider in
`ProviderRegistry`. A new factor supplies its definition and descriptive score;
register it in `FactorRegistry`. The built-in three FRED series are separate
plugins. The historical comparison workbench remains accessible; see [compatibility and migration](compatibility.md).

Use `uv sync --frozen --all-extras` for a reproducible development environment.
Run `uv run pytest -q` for the offline tests and
`ICERX_CHECK_QUALITY=1 ICERX_CHECK_BROWSER=1 uv run pytest tests/integration/test_quality_gate.py -q`
for the additional product checks on a host with Chromium. A Docker-capable host
can opt in to the container smoke test as documented in the verification guide.
