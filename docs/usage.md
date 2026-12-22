# GoldMind usage guide

[Overview](../README.md) · [Data and methodology](../DATA.md)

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
charges. Missing or invalid responses fail without a silent substitute. The deterministic mode is suitable for offline environments.

Use [`.env.example`](../.env.example) as an environment variable reference; set
these in the shell or your own secret manager. The application does not load an
arbitrary `.env` automatically. `ICERX_GOLD_FACTORS_CSV` points to an operator
file with columns `series_id,date,value`; `source=fred` requires the operator's
FRED key. Three supported FRED series are DFII10, DTWEXBGS and T10YIE;
the last has no assumed gold direction, and DTWEXBGS is **not DXY**. See
[DATA.md](../DATA.md). The FRED transport requires a configured key. Historical data is prepared by the operator.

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

The Dockerfiles define local images.
For public deployments add auth, request limits and TLS and do not expose model keys
or unrestricted local archives. See [CI templates](../deploy/ci/README.md); the
active Verify workflow continues to run legacy and modern offline Python tests.
The enhanced CI and research example are optional templates.
