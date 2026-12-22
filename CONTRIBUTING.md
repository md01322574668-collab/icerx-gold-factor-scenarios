# Contributing

Run tests in a virtual environment:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install '.[dev]'
python -m pytest -q
gold-factor-scenarios --refresh --months 6 --cache /tmp/icerx-gold-smoke.json --json
```

Normal tests run without network access. The workflow's manual dispatch adds a
real-source smoke test. A bug report should include the command, exception or
HTTP status, and relevant provenance fields, not the full locally cached workbook.
Never upload private paths, account credentials, licensed datasets, or live cache
files to issues or pull requests. If an upstream workbook format changes, add a
small in-memory regression fixture for the change.

## Modules

- `gold_api.py`: FastAPI request/response boundary.
- `gold_service.py`: analysis and provenance-aware CSV, independent of network and filesystem.
- `gold_models.py`: Pydantic source and report contracts.
- `gold_provider.py`: official source discovery and validation; adapters implement `Provider.fetch`.
- `gold_cache.py`: filesystem last-known-good repository wrapping a provider.
- `gold_factor_scenarios.py`: CLI entry point and historical workbook parser.
- `source_fetch.py`: bounded transport shared by provider acquisition.

Maintain the original published units, avoid implicit gap filling, and distinguish
empirical reports from forecasts. For breaking JSON changes, add a new API version.

## Release checklist

- Run the offline suite before opening a PR. CI tests the declared Python
  versions on Linux plus Python 3.12 on Windows.
- Build the source distribution and wheel with `python -m build`.
  Install the wheel in a clean environment and run `gold-factor-scenarios --help`
  outside the checkout. CI checks this on Linux and Windows.
- When source handling changes, use the manual **Verify** workflow to check
  the live public source. Do not make pull-request checks depend on that service.
- Update CHANGELOG.md for user-visible changes. Keep data units and CLI/API
  compatibility within the current major version.

## Research changes

For changes to the workbench or its interpretation, describe the dates, units,
source mode and expected output in the pull request. Include a regression test
for missing data wherever practical. Upload only synthetic fixtures: do not
commit an upstream workbook, a derived local edition, private logs, or credentials.
If a visual walkthrough uses real observations, verify the distribution rights
or use a clearly marked synthetic example instead.
