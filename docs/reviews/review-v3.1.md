# V3.1 implementation review

The V3.1 engineering review focused on reliable release automation, clean
dependency boundaries, repository governance, and prospective scenario scoring.

| Review item | Resolution |
|---|---|
| Tag-driven release | Strict stable tags, reusable Verify gates, sealed artifacts, multi-platform container build, GitHub Release, optional trusted PyPI publication. Manual dispatch validates without publishing. |
| Chart dependencies | Native public renderer and explicit connected renderer; ECharts retained only for the connected terminal. Shared projections, pinned dependencies, renderer and build gates. |
| Documentation | Historical engineering decisions archived here; current product, release and data guides separate. |
| Security | Private vulnerability disclosure policy, dependency graph and alerts, bounded weekly Dependabot updates, no automatic merges. |
| Prospective scorecard | Separate registration, source-consistent realized observations, MAPE / interval coverage / directional accuracy, CLI/MCP, public no-sample state, example artifact. |

The scorecard is intentionally empty until eligible registrations mature and
source-reviewed realized quotes are supplied. Local timestamps and supplied
quotes are not independent proof of forecast accuracy. The public demo does
not automatically publish operator data. PyPI is separately opt-in after
package ownership and Trusted Publisher setup. MCP directory submissions and
community outreach are distinct from the repository release.

See [scorecard methodology](../scorecard.md), [release automation](../release-automation.md),
and [security policy](../../SECURITY.md).
