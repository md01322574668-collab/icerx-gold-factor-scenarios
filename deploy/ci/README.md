# Verification and deployment

The live definitions are in [`.github/workflows/`](../../.github/workflows/).
There are no duplicate workflow templates here.

* **Verify:** locked cross-platform Python matrix (Linux 3.11–3.13 and Windows
  3.12), independent lint/format/type checks, deterministic npm tests, exact
  static-build reproduction, real Chromium offline/connected browser checks,
  a coverage gate, wheel/source-distribution install checks, and Compose build
  and local smoke checks. All run on standard public GitHub-hosted runners.
  The browser gate requires both browser cases to execute, not skip.
* **Static research demo:** a successful Verify run for a push to `main`
  builds from that verified commit. The build job has only read permissions;
  the deployment job uses the official Pages/OIDC permissions and protected
  `github-pages` environment. A maintainer must select **GitHub Actions**
  as the Pages source in repository Settings → Pages → Build and deployment.
  A manual dispatch from `main` can rebuild the latest demo. Both the root
  redirect and `/demo/` route are published; the job rejects unreproducible
  committed demo files.
* **Weekday scenario example:** scheduled at 22:00 UTC Monday–Friday, and
  manually dispatchable. This is a weekday schedule, not a trading-calendar
  service. It saves a short-lived (seven days), explicitly hypothetical
  artifact with the seeded input, scenario JSON, frozen SQLite edition,
  deterministic Markdown report and metadata. It uses no data or LLM API
  key, reports **no observed market data**, and does not commit, publish
  public market analysis, or modify Pages. A successful run does not
  represent a real market observation.

## Reproduce locally

Rebuild the committed demo with `sh scripts/build-demo.sh` before committing
UI changes. The same quality gates can be invoked individually:

```sh
uv sync --locked --extra dev
uv run --no-sync pytest -q
ICERX_CHECK_QUALITY=1 ICERX_CHECK_BROWSER=1 uv run --no-sync pytest tests/integration/test_quality_gate.py -k 'not container' -q
ICERX_CHECK_DOCKER=1 uv run --no-sync pytest tests/integration/test_quality_gate.py -k container_smoke -q
uv build
uv run --no-sync python scripts/generate_example_brief.py --output out/brief-example
```

Docker and Chromium must be installed for their local opt-in checks.
The example script refuses to overwrite an existing output directory.
