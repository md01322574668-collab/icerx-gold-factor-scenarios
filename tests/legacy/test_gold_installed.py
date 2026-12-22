"""Keep the browser workbench usable from a wheel, not just a source checkout."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


def test_installed_gold_workbench_opens_without_prepared_data(tmp_path):
    if os.environ.get("GITHUB_ACTIONS") != "true" and os.environ.get("ICERX_CHECK_WHEEL") != "1":
        pytest.skip("Requires a non-editable install; run with ICERX_CHECK_WHEEL=1")
    script = """
import sys
from pathlib import Path
from fastapi.testclient import TestClient
import gold_api
assert not Path(gold_api.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve())
with TestClient(gold_api.app) as client:
    page = client.get("/workbench/")
    assert page.status_code == 200 and "Commodity Window Lab" in page.text
    assert client.get("/workbench/workbench.mjs").status_code == 200
    assert client.get("/workbench/style.css").status_code == 200
    missing = client.get("/api/v2/edition", params={"mode": "frozen"})
    assert missing.status_code == 503 and "gold-factor-freeze" in missing.json()["detail"]
"""
    env = {**os.environ, "GOLD_EDITION_PATH": str(tmp_path / "not-prepared.json")}
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(Path(__file__).resolve().parents[2])],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=25,
    )
    assert result.returncode == 0, result.stderr
