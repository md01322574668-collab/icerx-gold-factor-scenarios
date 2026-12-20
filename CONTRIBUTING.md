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
