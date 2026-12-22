# Compatibility and migration

GoldMind 3 retains the original commodity-history CLI and API, including the
`gold-factor-scenarios`, `gold-factor-compare`, and `gold-factor-freeze` commands.
Existing scenario archives remain readable and the version 2 API URLs continue
to work.

The historical top-level Python imports (for example `gold_api`,
`gold_models`, and `gold_workbench`) are compatibility shims. Importing one
emits a standard `DeprecationWarning`; it refers to the same implementation as
before. Warning display is governed by Python's usual warning filters. Use
`python -Wd` to audit a migration. The private `icerx_gold._legacy` namespace
is not a new public API.

New integrations should use the documented `goldmind` CLI, `goldmind serve`
HTTP interface, `icerx_gold.scenarios` and MCP. Use the historical commands
when working with the World Bank commodity-history workflow. Migration of the
Python shims will be considered no earlier than a future major version
(v4.0); a removal date has not been set. The supported CLI and HTTP entry
points have no planned withdrawal in v3.0.

See [usage](usage.md) and [data methodology](../DATA.md).
