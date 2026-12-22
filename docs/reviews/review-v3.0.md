# GoldMind 3.0 engineering review

Historical record for v3.0; later releases supersede its delivery status.

The product overview is maintained separately in the bilingual README. This record
maps the published changes to the V2.2 review and documents evidence boundaries.

| Review criterion | Implementation and evidence |
|---|---|
| Workflow activation | Locked multi-OS Verify, dedicated package/Compose and browser gates, Pages artifact deployment of verified main SHA, weekday deterministic artifact. Old deployment templates replaced by canonical workflows and operator documentation. |
| API and storage | Modular FastAPI app, dependencies and five routers; existing v1/v2 paths remain; config-only readiness, bounded history and research aliases. Shared SQLite snapshot/checkpoint persistence keeps existing schemas, archive integrity and private checkpoint semantics. |
| Five-factor data | Core profile preserved; opt-in five profile uses real yield, broad USD, breakeven inflation, daily AI-GPR index and CFTC gold positions. AI-GPR and CFTC sources retrieved and correctly attributed; unavailable FRED data stays unavailable without a key. Separately configured market CSV is dated operator data, not real-time exchange quotes. |
| Agent and languages | Five external role templates, bilingual CLI/API/SSE/MCP, retained evidence provenance and source-date distinctions. Recent Fed and FCDO official announcement titles are available only with explicit operator configuration; illustrative context is separate. |
| Public web | Native SVG static renderer and ECharts connected renderer; equivalent model and table accessibility, 320px browser and local API test. Static JS/CSS total reduced from 598,889 B to 35,785 B (94.02%); gzip from 207,031 to 14,323 B (93.08%, per file). Real 15-second 996×724 WebP 236,552 B, previous GIF 747,581 B. |
| Compatibility | Top-level legacy imports warn, existing CLI/HTTP contracts retained, no announced removal before v4.0. |
| MCP distribution | Version-pinned uvx, validated UV-runtime MCPB and registry descriptor, local Smithery configuration; extracted bundle tested with official MCP SDK and English/Chinese research. A directory listing requires separate publisher acceptance. |

## Verification and scope

- Local regression: 128 passed with four optional host gates skipped; 87.63% statement coverage; Ruff, style and mypy pass.
- Local actual Chromium static and connected API interaction tests pass, including language switching, no API traffic in static mode, chart controls and accessibility. Static reproduction and bundle integrity gates pass.
- Actual public-source API check on December 22, 2026 (no FRED key): AI-GPR latest available observation November 30, 2026, value 136.52; CFTC latest position report December 16, 2026, managed-money net/open interest 29.264674%. These are observation dates, not today's live values; see [DATA](../../DATA.md).
- Official news metadata retrieval successfully queried Fed and FCDO; zero recent Fed items and four FCDO update records in the bounded 72-hour window. Counts are a test observation, not a standing forecast or sentiment classifier.
- Factor direction and rolling statistics are descriptive; the review's fixed weights and calibrated probability request are not estimated from evidence. The scenario engine continues to use explicit operator assumptions, never inferred forecasts. Not a trading or recommendation system.
- The weekday workflow yields an explicitly hypothetical run manifest and reports as temporary CI artifacts, not a daily market report, a public financial recommendation, automated Git commits, or a hidden paid model call. A holiday-aware market calendar, dated market observations, legal data rights and editorial policy would be required for actual market reporting.
- No external LLM key is configured, no paid service call; actual third-party desktop client installation and directory listings are independent follow-up steps. The package's SDK protocol and bundle launch were actually exercised.
- Local host has no Docker daemon; hosted Compose gate is the build/reachability verification route. The published demo is network-free, and the five-factor observed endpoints are available through API rather than a separate browser market dashboard.
