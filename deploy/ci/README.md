# Verification and deployment

The repository's active Verify workflow runs the cross-platform Python matrix.
The Linux Python 3.12 job also exercises the product quality gate:
lint, format, typing, clean npm installation, tests, byte-for-byte static demo
reproduction, Chromium offline/connected tests against a real local API, and Docker builds with a Compose smoke check.

GitHub Pages currently deploys the committed `docs/` directory from `main`.
Rebuild the demo with `sh scripts/build-demo.sh` before committing UI changes.

## Optional workflow definitions

These definitions are available for a maintainer who configures Actions workflow
write permissions:

- `verify-enhanced.yml`: locked uv environments, independent product and container jobs.
- `pages.yml`: builds and deploys the demo to the existing `/demo/` path; change the
  Pages source to GitHub Actions when enabling this workflow.
- `research-example.yml`: manually generates a deterministic hypothetical report
  and local edition as a short-lived artifact; scheduled execution requires the
  repository variable `GOLDMIND_DAILY_EXAMPLE=1`.

The report job creates an illustrative scenario, not a current market brief.
It uses no operator data, model service or market-data credentials. It does not
make repository commits. The separate container smoke test can be invoked with
`ICERX_CHECK_DOCKER=1 pytest -k container_smoke` on a Docker-capable host.
