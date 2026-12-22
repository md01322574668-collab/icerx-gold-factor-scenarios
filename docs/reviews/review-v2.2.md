# GoldMind 2.2 engineering review

Historical record for v2.2; later releases supersede its delivery status.

This record tracks implementation decisions and verification scope separately
from the product overview and the user-facing usage guide.

| Review area | Implementation |
|---|---|
| Repository layout | Historical implementation moved to `src/icerx_gold/_legacy/` with thin compatibility modules under `src/`; original tests now use the legacy marker. |
| Canonical contracts | Scenario, factor, edition, provider and research contracts are in the domain package. Final reports validate evidence references and run identity. |
| Factor extensions | Explicit registry, individual real-rate, broad-dollar and breakeven plugins, shared rolling statistics. |
| Data adapters | Separate FRED and local CSV sources; bounded HTTP with retry, exact-window fresh cache and optional SQLite. Explicit Federal Reserve policy release metadata endpoint. |
| Research graph | Independently defined quant/context/debate/strategist nodes, external selector prompt resource and evidence validation. A retained event journal enables SSE recovery and optional durable SQLite replay. |
| Research output | Deterministic Markdown export with optional scenario freeze; optional model chooses evidence, not numeric claims. |
| Web workspace | Dedicated store, HTTP/SSE client, scenario, archive and research components; professional ECharts fan and waterfall charts with tabular alternatives. |
| Distribution | Reproducible static demo, bilingual entry points, MCP configuration, package checks and actual interaction tests. |

## Scope choices

- The active Verify workflow runs the Python matrix and automatically selects the
  Linux 3.12 product checks. Pages publishes the committed static build from
  `main/docs`. Additional split workflow definitions live under `deploy/ci`;
  activating them requires a workflow-write credential and Pages source selection.
- An opt-in deterministic example report stores an illustrative scenario artifact.
  Publishing an automated daily market report requires a configured data edition,
  validated market-data rights, a disclosure policy and a separate publication decision.
- Model-selected market probabilities would lack a calibrated basis. The project
  uses simulated quantiles, checks every complete scenario against the seeded
  engine, and preserves explicit operator assumptions.
- The optional model adapter is explicitly selected. A failed model does not
  automatically incur a second provider call. Optional external observability
  requires a separate privacy and cost decision.
- The optional Federal Reserve feed carries official release metadata only.
  It is separate from numerical factors and the scenario engine. Live licensed
  market quotes, positioning and geopolitical sentiment are not part of the
  built-in default research sources.
- Checkpoint recovery replays the same event journal and does not silently start
  a new run. For durable single-worker SQLite retention, interrupted computations
  are reported as interrupted rather than being recreated after restart.

See [CHANGELOG](../../CHANGELOG.md) for version history and [usage](../usage.md)
for operator settings, commands and protocol details.
