"""Run the reproducible product gates in the dedicated Verify jobs."""

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOSTED_GATE = (
    os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("ICERX_SKIP_HOSTED_PRODUCT_GATE") != "1"
    and sys.platform.startswith("linux")
    and sys.version_info[:2] == (3, 12)
)
LOCAL_GATE = os.environ.get("ICERX_CHECK_QUALITY") == "1"


def run(command, cwd=ROOT, *, env=None, timeout=180):
    result = subprocess.run(
        command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=env, timeout=timeout
    )
    assert result.returncode == 0, f"{command} failed:\n{result.stdout}\n{result.stderr}"
    return result.stdout


def files(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob("*") if p.is_file()}


@pytest.mark.skipif(not (LOCAL_GATE or HOSTED_GATE), reason="Single Linux 3.12 hosted gate or local opt-in.")
def test_new_source_quality_and_reproducible_web_build():
    commands = [
        [sys.executable, "-m", "ruff", "check", "src", "tests"],
        [sys.executable, "-m", "ruff", "format", "--check", "src", "tests"],
        [sys.executable, "-m", "mypy", "src/icerx_gold", "--exclude", "src/icerx_gold/_legacy"],
    ]
    for command in commands:
        run(command)
    web = ROOT / "web"
    run(["npm", "ci", "--no-audit", "--no-fund"], web)
    run(["npm", "test"], web)
    environment = dict(os.environ, VITE_STATIC_DEMO="true")
    run(["npm", "run", "build"], web, env=environment)
    assert files(web / "dist") == files(ROOT / "docs/demo"), "Run scripts/build-demo.sh before committing."
    run(["npm", "run", "build"], web, env=dict(os.environ, VITE_STATIC_DEMO="false"))


@pytest.mark.skipif(
    not (HOSTED_GATE or os.environ.get("ICERX_CHECK_BROWSER") == "1"), reason="Browser gate opt-in."
)
def test_browser_product_gate():
    web = ROOT / "web"
    browser_env = dict(os.environ)
    if HOSTED_GATE and not browser_env.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"):
        # The hosted image supplies stable Chrome. Prefer it when available
        # so a newly released runner OS need not be supported by the pinned
        # Playwright browser-downloader on its first day.
        candidates = ("google-chrome", "google-chrome-stable", "chromium")
        installed = next((path for name in candidates if (path := shutil.which(name))), None)
        if installed:
            run([installed, "--version"], web, timeout=20)
            browser_env["PLAYWRIGHT_CHROMIUM_EXECUTABLE"] = installed
        else:
            run(["npx", "playwright-core", "install", "chromium"], web, timeout=120)
    # The public Pages artifact and the connected build are different entry
    # points. Exercise each explicitly rather than testing the same dist twice.
    browser_env.pop("GOLDMIND_TEST_BACKEND", None)
    browser_env.pop("GOLDMIND_TEST_STATIC", None)
    run(["npm", "run", "build"], web, env=dict(browser_env, VITE_STATIC_DEMO="true"))
    static_output = run(
        [
            "node",
            "--test",
            "--test-reporter=tap",
            "--test-name-pattern=mobile offline",
            "test/workspace.e2e.mjs",
        ],
        web,
        env=dict(browser_env, GOLDMIND_TEST_STATIC="1"),
        timeout=120,
    )
    static_case = re.search(r"^ok \d+ - mobile offline workspace[^\n]*$", static_output, re.MULTILINE)
    assert static_case and "# SKIP" not in static_case.group(), static_output
    assert re.search(r"^# pass [1-9]\d*$", static_output, re.MULTILINE), static_output
    run(["npm", "run", "build"], web, env=dict(browser_env, VITE_STATIC_DEMO="false"))
    with TemporaryDirectory(prefix="goldmind-ci-") as scratch:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        env = dict(browser_env, ICERX_GOLD_EDITION_DB=str(Path(scratch) / "editions.sqlite3"))
        backend = f"http://127.0.0.1:{port}"
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "gold_api:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(60):
                if process.poll() is not None:
                    pytest.fail("API exited before browser smoke test")
                try:
                    with urlopen(backend + "/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.2)
            else:
                pytest.fail("API did not reach healthy state")
            output = run(
                ["npm", "run", "test:browser"],
                web,
                env=dict(env, GOLDMIND_TEST_BACKEND=backend),
                timeout=120,
            )
            assert re.search(r"(?:#|ℹ) skipped 0(?:\s|$)", output), output
        finally:
            process.terminate()
            process.wait(timeout=10)


@pytest.mark.skipif(
    not (HOSTED_GATE or os.environ.get("ICERX_CHECK_DOCKER") == "1"),
    reason="Hosted Linux or local Docker opt-in.",
)
def test_container_smoke():
    assert shutil.which("docker"), "Docker required for container smoke."
    command = ["docker", "compose", "--project-name", f"goldmind-quality-{os.getpid()}"]
    try:
        run(command + ["up", "--build", "--detach", "--wait", "--wait-timeout", "90"], timeout=420)
        for path in ("/", "/health", "/api/v2/capabilities"):
            for _ in range(15):
                try:
                    with urlopen("http://127.0.0.1:8080" + path, timeout=5) as response:
                        assert response.status == 200
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                pytest.fail(f"Compose endpoint not healthy: {path}")
    finally:
        run(command + ["down", "--volumes", "--remove-orphans"], timeout=45)


def test_mcpb_bundle_and_descriptor(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    for target in (first, second):
        run([sys.executable, "scripts/build-mcpb.py", str(target)])
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    archive = first / f"goldmind-{project['version']}.mcpb"
    assert archive.read_bytes() == (second / archive.name).read_bytes()
    first_descriptor = (first / "server.json").read_bytes()
    assert first_descriptor == (second / "server.json").read_bytes()
    descriptor = json.loads(first_descriptor)
    package = descriptor["packages"][0]
    assert descriptor["version"] == project["version"]
    assert package["registryType"] == "mcpb" and package["transport"]["type"] == "stdio"
    assert package["identifier"].endswith(f"/releases/download/v{project['version']}/{archive.name}")
    assert package["fileSha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
    with ZipFile(archive) as bundle:
        names = bundle.namelist()
        assert len(names) == len(set(names)) and bundle.testzip() is None
        assert {"manifest.json", "pyproject.toml", "uv.lock", "README.md", "LICENSE"}.issubset(names)
        assert all(not name.startswith("/") and ".." not in name.split("/") for name in names)
        assert all(not (name.endswith(".env") or name.endswith(".sqlite3")) for name in names)
        manifest = json.loads(bundle.read("manifest.json"))
        assert manifest["version"] == project["version"]
        assert manifest["server"]["type"] == "uv"
        assert manifest["server"]["entry_point"] in names
        assert manifest["server"]["mcp_config"]["args"][-1] == "goldmind-mcp"
