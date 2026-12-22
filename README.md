<img src="docs/assets/goldmind.svg" width="76" alt="GoldMind logo">

# GoldMind

**An open research terminal for gold and macroeconomic scenarios.**

Explore historical commodity windows, macro factor observations, conditional Monte Carlo
scenarios, and structured evidence review in a local research workspace.

[![Verify](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml/badge.svg)](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-gold)](LICENSE)
· [简体中文](docs/README.zh-CN.md)

[**Live demo**](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) · [Usage](docs/usage.md) · [Data & methodology](DATA.md)

![GoldMind interactive scenario terminal](docs/assets/goldmind-demo.gif)

## Quick start

Open the [browser demo](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) to explore a hypothetical scenario.

**Local API and CLI** (Python 3.11+):

```bash
git clone https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git
cd icerx-gold-factor-scenarios && python -m pip install .
goldmind serve
```

Open [API documentation](http://127.0.0.1:8000/docs) or the [historical workbench](http://127.0.0.1:8000/workbench/).
For the connected research terminal, run `npm ci && npm run dev` from the `web/` directory in a second terminal (Node 22).

## Research workspace

| Workflow | Features |
|---|---|
| Historical analysis | Matched gold, silver, platinum and Brent windows, coverage and return comparisons. |
| Macro factors | FRED or operator CSV observations, extensible factor registry, trailing z-scores and source provenance. |
| Scenario laboratory | Seeded Monte Carlo path quantiles and assumption contribution charts. |
| Research committee | Four stages, five roles, opposing cases and optional model-assisted evidence selection. |
| Edition archive | Content-addressed SQLite scenario editions, comparison and export. |
| Integration | FastAPI, Typer CLI, FastMCP stdio and TypeScript web terminal. |

Historical observations and hypothetical scenarios use distinct workflows.
Scenario distributions describe supplied assumptions and support research and education.

## MCP quick setup

Install the local MCP extra with `python -m pip install '.[mcp]'`.
For Claude Desktop or Cursor, use the absolute path to the installed GoldMind executable:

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

On Windows, point `command` to the environment's `Scripts/goldmind.exe`.
See the [MCP guide](docs/usage.md#mcp-local-integration) for tools and archive settings.

## Architecture

```mermaid
flowchart LR
  H[Historical sources] --> P[Provider registry]
  P --> F[Factor registry]
  H --> W[Historical workbench]
  A[Scenario assumptions] --> Q[Seeded simulation]
  Q --> E[SQLite editions]
  Q --> R[Research graph]
  R --> I[Five research roles]
  L[Optional model adapter] -. evidence selection .-> I
  F --> API[FastAPI]
  E --> API
  R --> API
  Q --> API
  API --> WEB[TypeScript terminal]
  Q --> CLI[Typer CLI]
  E --> MCP[FastMCP]
  R --> MCP
```

## Documentation

- [Usage](docs/usage.md) · [Historical workbench](docs/historical-workbench.md) · [Data and methodology](DATA.md)
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
- [Terminal screenshot](docs/assets/goldmind-terminal.webp)

**MIT License** · Charlotte Taylor · icerx
