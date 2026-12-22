"""Extend the existing public Verify workflow without changing its permissions."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(
    os.environ.get("ICERX_CHECK_QUALITY") != "1"
    and not (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and sys.platform.startswith("linux")
        and sys.version_info[:2] == (3, 12)
    ),
    reason="Use the single Linux 3.12 hosted job or opt in locally; avoids duplicate matrix work.",
)
def test_new_source_quality_and_reproducible_web_build():
    commands = [
        ([sys.executable, "-m", "ruff", "check", "src", "tests"], ROOT),
        ([sys.executable, "-m", "ruff", "format", "--check", "src", "tests"], ROOT),
        (
            [
                sys.executable,
                "-m",
                "mypy",
                "src/icerx_gold",
            ],
            ROOT,
        ),
        (["npm", "ci", "--no-audit", "--no-fund"], ROOT / "web"),
        (["npm", "test"], ROOT / "web"),
        (["npm", "run", "build"], ROOT / "web"),
    ]
    for command, cwd in commands:
        result = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=140
        )
        assert result.returncode == 0, f"{command} failed:\n{result.stdout}\n{result.stderr}"
