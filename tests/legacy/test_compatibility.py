"""Legacy shims are the same modules, not independent implementations."""

import json
import sys
from importlib import import_module

import pytest

from .test_gold import workbook


def test_legacy_imports_share_canonical_objects():
    modules = (
        "gold_api",
        "gold_cache",
        "gold_factor_scenarios",
        "gold_models",
        "gold_provider",
        "gold_service",
        "source_fetch",
        "gold_workbench.compare",
        "gold_workbench.editions",
        "gold_workbench.endpoints",
        "gold_workbench.freeze",
    )
    for name in modules:
        assert import_module(name) is import_module(f"icerx_gold._legacy.{name}")


@pytest.mark.parametrize("output", ["json", "quality", "csv", "text"])
def test_historical_cli_real_entry_function_local_fixture(tmp_path, monkeypatch, capsys, output):
    from gold_factor_scenarios import main

    source = tmp_path / "unit workbook.xlsx"
    source.write_bytes(workbook())
    options = [] if output == "text" else ["--" + output]
    monkeypatch.setattr(
        sys, "argv", ["gold-factor-scenarios", "--months", "3", "--snapshot", str(source), *options]
    )
    main()
    result = capsys.readouterr().out
    if output in ("json", "quality"):
        document = json.loads(result)
        assert document["source"]["mode"] == "local-workbook"
        if output == "json":
            assert document["history"][-1]["prices_usd"]["gold"] == 119
        else:
            assert document["calendar_months"] == 3
    else:
        assert "119.0" in result
        assert "month,asset,price" in result if output == "csv" else "Gold USD/troy oz" in result


@pytest.mark.parametrize(
    "module",
    [
        "gold_api",
        "gold_cache",
        "gold_factor_scenarios",
        "gold_models",
        "gold_provider",
        "gold_service",
        "source_fetch",
        "gold_workbench.compare",
    ],
)
def test_legacy_warning_on_clean_import(module):
    import os
    import subprocess
    from pathlib import Path

    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2] / "src")
    command = [
        sys.executable,
        "-W",
        "always::DeprecationWarning",
        "-c",
        f"import importlib; importlib.import_module({module!r})",
    ]
    completed = subprocess.run(command, env=env, capture_output=True, text=True, timeout=45)
    assert completed.returncode == 0, completed.stderr
    assert f"{module} is a legacy compatibility import" in completed.stderr
    assert "no earlier than v4.0" in completed.stderr
