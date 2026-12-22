<img src="docs/assets/goldmind.svg" width="76" alt="GoldMind logo">

# GoldMind

**An evidence-first gold and macro research terminal.**

GoldMind brings historical commodity analysis, a reproducible scenario laboratory, structured multi-role research and local MCP tools into one open-source workspace.

[![Verify](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml/badge.svg)](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-gold)](LICENSE) · [简体中文](docs/README.zh-CN.md)

[**Live demo**](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) · [Usage guide](docs/usage.md) · [Data & methodology](DATA.md)

[![GoldMind research terminal](docs/assets/goldmind-terminal.webp)](docs/assets/goldmind-demo.gif)

[15-second interactive demo](docs/assets/goldmind-demo.gif)

## Research workspace

| Area | Capabilities |
|---|---|
| Historical data | Compare equal-length gold, silver, platinum and Brent windows; inspect coverage and common-date returns. |
| Macro factors | Extensible FRED and local CSV providers; trailing z-scores with observation dates and source hashes. |
| Scenario laboratory | Adjust explicit assumptions and explore reproducible Monte Carlo path quantiles. |
| Research committee | Four-stage, five-role evidence review with contrasting cases, configurable rounds and optional model-assisted evidence selection. |
| Edition archive | Freeze simulations by content hash in SQLite, compare assumptions and export results. |
| Integrations | FastAPI, Typer CLI, native FastMCP stdio and a responsive TypeScript terminal. |

Historical observations and hypothetical scenarios have separate workflows.
GoldMind is designed for research and education; scenario distributions describe
the supplied assumptions rather than calibrated future market outcomes.

## Quick start

**Browser:** [Open the static scenario laboratory](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) and adjust the assumptions.

**Local API and CLI** (Python 3.11+):

```bash
git clone https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git
cd icerx-gold-factor-scenarios
python -m pip install .
goldmind serve
```

Open [API documentation](http://127.0.0.1:8000/docs) or the [historical workbench](http://127.0.0.1:8000/workbench/).

**Connected web terminal** (Node 22):

```bash
cd web
npm ci
npm run dev
```

Open the local Vite URL and choose Connected API. The browser-only mode is available
for standalone scenario exploration.

**Reproducible development environment:**

```bash
uv sync --frozen --all-extras
uv run pytest -q
```

## Architecture

```mermaid
flowchart LR
  H[Historical sources] --> P[Provider plugins]
  P --> F[Factor analysis]
  H --> W[Historical workbench]
  A[Explicit assumptions] --> Q[Seeded scenario engine]
  Q --> E[SQLite editions]
  Q --> R[LangGraph evidence review]
  R --> I[Five research roles]
  L[Optional model adapter] -. selects evidence .-> I
  F --> API[FastAPI]
  E --> API
  R --> API
  Q --> API
  API --> WEB[TypeScript terminal]
  Q --> CLI[Typer CLI]
  E --> MCP[FastMCP]
  R --> MCP
```

The core simulator and deterministic research work locally. The optional
LangGraph/LiteLLM integration supports a configured model for evidence emphasis;
the numerical results come from the deterministic engine.

## Documentation

- [Usage guide](docs/usage.md): simulation, edition archive, API, MCP configuration and local container setup.
- [Historical workbench](docs/historical-workbench.md): World Bank workbook preparation, comparison methods and legacy commands.
- [Data and methodology](DATA.md): source scope, provenance and reuse considerations.
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Implementation notes](docs/review-v2.1.md)

**MIT License** · Charlotte Taylor · icerx
