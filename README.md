<img src="docs/assets/goldmind.svg" width="76" alt="GoldMind logo">

# GoldMind

**A research terminal for gold markets, macroeconomic factors and Monte Carlo scenarios. 黄金因子、宏观经济与蒙特卡洛情景研究终端。**

Explore historical commodity windows, five macro research factors, seeded Monte Carlo
scenarios and bilingual evidence review in a local workspace.

[![Live demo](https://img.shields.io/badge/Live_demo-Explore_GoldMind-087E8B)](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/)
[![Verify](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml/badge.svg)](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/md01322574668-collab/icerx-gold-factor-scenarios)](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/releases/latest)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)
· [简体中文](docs/README.zh-CN.md)

[Live demo](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) · [Usage](docs/usage.md) · [Data & methodology](DATA.md) · [MCP](docs/mcp-distribution.md)

**[Prospective scorecard](docs/scorecard.md)** · 30-day evaluation · 0 public scored observations.

![GoldMind interactive scenario terminal](docs/assets/goldmind-demo.webp)

## Quick start

Try the browser demo or run the version-pinned local API and CLI using [uv](https://docs.astral.sh/uv/getting-started/installation/):

```bash
uvx --from 'gold-factor-scenarios @ git+https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git@v3.1.0' goldmind serve
```

[API documentation](http://127.0.0.1:8000/docs) · [Historical workbench](http://127.0.0.1:8000/workbench/).
For the full connected terminal, clone the repository and run:

```bash
git clone https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git
cd icerx-gold-factor-scenarios
docker compose up --build
```

Open [the local terminal](http://127.0.0.1:8080/). The [usage guide](docs/usage.md)
also covers Python environments and local frontend development.

## Research workspace

| Workflow | Features |
|---|---|
| Historical comparison | Matched gold, silver, platinum and Brent windows, coverage and returns. |
| Macro context | Real yields, broad USD, breakeven inflation, geopolitical-risk proxy and CFTC gold positioning, with provider provenance. |
| Scenario laboratory | Seeded Monte Carlo path quantiles, contribution charts and adjustable assumptions. |
| Research committee | Quantitative anchor, context, opposing cases and strategist; English and Chinese reports. |
| Prospective evaluation | Registered dated scenarios scored against matched realized observations: MAPE, interval coverage and direction. |
| Edition archive | Content-addressed SQLite scenario editions, comparison, export and resumable research streams. |
| Integration | FastAPI, Typer CLI, local FastMCP stdio and TypeScript web terminal. |

Historical observations and hypothetical scenarios use distinct workflows.
The five factors describe context; simulated distributions depend on operator assumptions.
Official numerical and announcement sources are opt-in.

## MCP quick setup

Add to Claude Desktop or Cursor (requires uv); the first run resolves dependencies.

```json
{
  "mcpServers": {
    "goldmind": {
      "command": "uvx",
      "args": [
        "--from",
        "gold-factor-scenarios[mcp] @ git+https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git@v3.1.0",
        "goldmind-mcp"
      ]
    }
  }
}
```

Alternatively download the UV-backed MCPB from the [release](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/releases/latest).
[Client setup, archive settings and distribution metadata](docs/mcp-distribution.md).

## Architecture

```mermaid
flowchart LR
  H[Historical sources] --> P[Provider registry]
  P --> F[Five-factor context]
  H --> W[Historical workbench]
  A[Scenario assumptions] --> Q[Seeded simulation]
  Q --> S[SQLite repositories]
  Q --> R[Research graph]
  F --> API[Modular FastAPI]
  R --> API
  S --> API
  Q --> API
  API --> WEB[TypeScript terminal]
  Q --> CLI[Typer CLI]
  S --> MCP[FastMCP]
  R --> MCP
```

## Documentation

[Usage](docs/usage.md) · [Historical workbench](docs/historical-workbench.md) · [Data methodology](DATA.md)
· [Scorecard methodology](docs/scorecard.md) · [Security](SECURITY.md) · [Compatibility](docs/compatibility.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md).

**MITNC-1.0** · Charlotte Taylor · icerx

## License

Project-owned source and documentation distributed from this branch are
licensed under [MIT + No Claude (MITNC-1.0)](LICENSE)
(`LicenseRef-MITNC-1.0`), effective 2026-12-22. The
[official upstream text](https://github.com/the-shop/mitnc/blob/c60939f0d38bcd3368c16680de33d2cf96adb87a/LICENSE) is used unchanged except
for the existing copyright holder. This is a **source-available** license,
not an OSI-approved open-source license.

Previously distributed MIT-licensed versions retain their original terms and
rights; this change does not revoke those grants or alter old tags or release
artifacts. Third-party code, dependency notices, external data and their
applicable licenses or terms remain unchanged. See [DATA.md](DATA.md).
Independent users' choice of tools is governed by Section 2(c) of the
license; this is not a blanket prohibition on independent tool use.
