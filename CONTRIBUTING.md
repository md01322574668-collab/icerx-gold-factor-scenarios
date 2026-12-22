# Contributing

## Development

```sh
uv sync --frozen --all-extras
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src/icerx_gold --exclude src/icerx_gold/_legacy
```

For the web workspace, run `npm ci`, `npm test` and `npm run build` under
`web/`. Rebuild the committed Pages demo with `sh scripts/build-demo.sh`.
Run the [product checks](deploy/ci/README.md) for changes affecting charts,
API integration or the demo.

## Layout

| Location | Responsibility |
|---|---|
| `src/icerx_gold/domain/` | Canonical data, scenario, edition and research contracts |
| `src/icerx_gold/providers/`, `factors/` | Explicitly registered historical data adapters and factors |
| `src/icerx_gold/infrastructure/` | Bounded HTTP, fresh-only cache, SQLite storage |
| `src/icerx_gold/scenarios/` | Hypothetical engine and content-addressed editions |
| `src/icerx_gold/agents/` | Bounded research nodes, prompt resource and checkpoint replay |
| `src/icerx_gold/api/`, `cli/`, `mcp/` | Delivery interfaces |
| `src/icerx_gold/_legacy/`, `tests/legacy/` | Historical workbench and compatibility tests |
| `web/src/` | TypeScript state, clients, components and charts |

Add new factors or data providers through explicit registration. Preserve
source units, time windows and provenance. Use the existing domain contracts;
consider a new API version for breaking changes. New fixtures should be
small synthetic examples with a known expected result.

## Release checklist

- Verify Python, TypeScript and browser tests. CI covers Python 3.11–3.13 on
  Linux and 3.12 on Windows.
- Build wheel and sdist; exercise installed `goldmind` and legacy commands
  outside the checkout, including MCP and the historical workbench.
- Use the manual Verify live-source smoke test for changes in source handling.
- Rebuild the static demo and check the committed artifact against a clean build.
- Update [CHANGELOG.md](CHANGELOG.md) and separate technical documentation.
- Keep raw upstream workbooks, local editions, private logs, credentials and
  personal file paths out of repository content and issue attachments.

Bug reports should include the input mode, command, error message and relevant
provenance fields. For visual walkthroughs, use an explicitly labelled scenario
or data whose redistribution rights have been verified.
