"""Exercise the real operator and Python MCP SDK stdio entry points with no network."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from icerx_gold.scenarios import ScenarioRequest, simulate
from icerx_gold.scenarios.editions import EditionStore

SOURCE = Path(__file__).resolve().parents[2] / "src"


def environment() -> dict[str, str]:
    entries = [str(SOURCE)]
    if path := os.environ.get("PYTHONPATH"):
        entries.append(path)
    platform = {
        "PATH",
        "PATHEXT",
        "HOME",
        "USERPROFILE",
        "SYSTEMROOT",
        "WINDIR",
        "SYSTEMDRIVE",
        "HOMEDRIVE",
        "HOMEPATH",
        "LOCALAPPDATA",
        "APPDATA",
        "TMP",
        "TEMP",
        "TMPDIR",
        "LANG",
        "LC_CTYPE",
        "LC_ALL",
        "COMSPEC",
    }
    return {
        **{key: value for key, value in os.environ.items() if key.upper() in platform},
        "PYTHONPATH": os.pathsep.join(entries),
        "PYTHONDONTWRITEBYTECODE": "1",
        "LANGSMITH_TRACING": "false",
        "LANGCHAIN_TRACING_V2": "false",
    }


def cli(where: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "icerx_gold.cli", *args],
        cwd=where,
        env=environment(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
    )


def output(where: Path, *args: str) -> dict:
    reply = cli(where, *args, "--json")
    assert reply.returncode == 0, reply.stderr
    return json.loads(reply.stdout)


def test_cli_simulate_freeze_compare_and_reject_forged_run(tmp_path):
    path = str(tmp_path / "editions.sqlite")
    first = output(tmp_path, "simulate", "--months", "3", "--base-price", "111.0")
    second = output(tmp_path, "simulate", "--months", "3", "--base-price", "111.0", "--drift-pct", "7")
    assert first["mode"] == "hypothetical_simulation"
    assert len(first["fan"]) == 4
    assert first["fan"][0]["p50"] == 111.0
    assert first["run_sha256"] != second["run_sha256"]
    ids = []
    for i, run in enumerate((first, second)):
        file = tmp_path / f"scenario-{i}.json"
        file.write_text(json.dumps(run), encoding="utf-8")
        frozen = output(tmp_path, "freeze", str(file), "--store", path)
        assert frozen["run_sha256"] == run["run_sha256"]
        assert output(tmp_path, "freeze", str(file), "--store", path)["edition_id"] == frozen["edition_id"]
        ids.append(frozen["edition_id"])
    compared = output(tmp_path, "compare", *ids, "--store", path)
    assert compared["same_basis"] is True
    assert compared["terminal_p50_delta"] is not None
    assert compared["from_edition"] == ids[0]

    file.write_text(json.dumps({**first, "run_sha256": "0" * 64}), encoding="utf-8")
    forged = cli(tmp_path, "freeze", str(file), "--store", path, "--json")
    assert forged.returncode != 0 and not forged.stdout
    assert len(EditionStore(path).list()) == 2

    duplicate_input = cli(tmp_path, "simulate", "--input", str(file), "--months", "2", "--json")
    assert duplicate_input.returncode != 0 and not duplicate_input.stdout


def test_cli_offline_research_emits_only_deterministic_approved_evidence(tmp_path):
    simulated = output(tmp_path, "simulate")
    report = output(tmp_path, "research", "What is the modeled downside?", "--debate-rounds", "2")
    assert report["mode"] == "deterministic"
    assert report["model_used"] is False
    assert report["run_sha256"] == simulated["run_sha256"]
    assert report["evidence"] and all(e["run_sha256"] == report["run_sha256"] for e in report["evidence"])
    assert "not" in report["disclaimer"].lower()


def test_stdio_mcp_official_client_scoped_read_only(tmp_path):
    path = tmp_path / "existing archive #1.sqlite"
    store = EditionStore(path)
    old = store.freeze(simulate(ScenarioRequest(horizon_months=3, seed=2)))
    new = store.freeze(simulate(ScenarioRequest(horizon_months=3, seed=5)))
    before = path.read_bytes()

    async def inspect():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "icerx_gold.mcp", "--store", str(path)],
            cwd=tmp_path,
            env=environment(),
        )
        async with asyncio.timeout(25):
            async with stdio_client(params) as transport:
                async with ClientSession(*transport) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    assert {tool.name for tool in tools.tools} == {
                        "simulate_scenario",
                        "list_editions",
                        "compare_editions",
                        "research",
                        "get_forecast_accuracy_scorecard",
                    }
                    scenarios = await session.call_tool(
                        "simulate_scenario",
                        {
                            "request": {"horizon_months": 3, "seed": 2},
                        },
                    )
                    assert not scenarios.isError
                    assert scenarios.structuredContent["run_sha256"] == old.run_sha256
                    listing = await session.call_tool("list_editions", {"limit": 2})
                    assert not listing.isError
                    assert {e["edition_id"] for e in listing.structuredContent["editions"]} == {
                        old.edition_id,
                        new.edition_id,
                    }
                    comp = await session.call_tool(
                        "compare_editions",
                        {
                            "from_edition": old.edition_id,
                            "to_edition": new.edition_id,
                        },
                    )
                    assert not comp.isError
                    assert comp.structuredContent["same_basis"]
                    scorecard = await session.call_tool("get_forecast_accuracy_scorecard", {})
                    assert not scorecard.isError
                    assert scorecard.structuredContent["sample_count"] == 0
                    assert scorecard.structuredContent["mape_pct"] is None
                    invalid_horizon = await session.call_tool(
                        "get_forecast_accuracy_scorecard", {"horizon": "31d"}
                    )
                    assert invalid_horizon.isError
                    invalid = await session.call_tool("simulate_scenario", {"request": {"paths": 1_000_000}})
                    assert invalid.isError
                    research = await session.call_tool(
                        "research", {"question": "How wide is the scenario?", "debate_rounds": 1}
                    )
                    assert not research.isError
                    assert research.structuredContent["mode"] == "deterministic"
                    assert research.structuredContent["model_used"] is False
                    assert research.structuredContent["evidence"]
                    zh = await session.call_tool("research", {"language": "zh"})
                    assert not zh.isError
                    assert zh.structuredContent["language"] == "zh"
                    assert any("\u4e00" <= c <= "\u9fff" for c in zh.structuredContent["answer"])
                    invalid_lang = await session.call_tool("research", {"language": "xx"})
                    assert invalid_lang.isError

    asyncio.run(inspect())
    assert path.read_bytes() == before


def test_research_markdown_and_explicit_local_freeze(tmp_path):
    path = str(tmp_path / "report.sqlite")
    result = cli(
        tmp_path, "research", "Review uncertainty", "--format", "markdown", "--freeze", "--store", path
    )
    assert result.returncode == 0, result.stderr
    assert "# GoldMind scenario research" in result.stdout
    assert "deterministic hypothetical scenario" in result.stdout
    assert "Scenario edition" in result.stdout
    [edition] = EditionStore(path).list()
    assert edition.edition_id in result.stdout
    assert edition.run_sha256 in result.stdout
    response = cli(tmp_path, "research", "--freeze", "--store", path, "--format", "json")
    assert response.returncode == 0, response.stderr
    assert json.loads(response.stdout)["edition"]["edition_id"] == edition.edition_id
    assert cli(tmp_path, "research", "--json", "--format", "markdown").returncode != 0
    assert cli(tmp_path, "research", "--store", path).returncode != 0


def test_research_markdown_redirects_utf8_in_legacy_console_encoding(tmp_path):
    env = dict(environment(), PYTHONIOENCODING="cp1252")
    response = subprocess.run(
        [sys.executable, "-m", "icerx_gold.cli", "research", "--format", "markdown"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        timeout=20,
    )
    assert response.returncode == 0, response.stderr
    decoded = response.stdout.decode("utf-8")
    assert "# GoldMind scenario research" in decoded
    assert "·" in decoded
