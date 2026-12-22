"""In-process contracts complement the official subprocess transport tests."""

import asyncio
import json

from typer.testing import CliRunner

from icerx_gold.cli import app
from icerx_gold.mcp.server import make_server


def test_cli_commands_and_bad_inputs(tmp_path):
    runner = CliRunner()
    a = runner.invoke(app, ["simulate", "--months", "2", "--paths", "100", "--json"])
    assert a.exit_code == 0, a.output
    record = json.loads(a.output)
    path = tmp_path / "scenario.json"
    path.write_text(a.output, encoding="utf-8")
    db = tmp_path / "archive.sqlite3"
    b = runner.invoke(app, ["freeze", str(path), "--store", str(db), "--json"])
    assert b.exit_code == 0, b.output
    eid = json.loads(b.output)["edition_id"]
    c = runner.invoke(app, ["compare", eid, eid, "--store", str(db), "--json"])
    assert c.exit_code == 0 and json.loads(c.output)["terminal_p50_delta"] == 0
    d = runner.invoke(app, ["research", "uncertainty", "--json"])
    assert d.exit_code == 0 and json.loads(d.output)["mode"] == "deterministic"
    # Avoid platform-specific stdout encodings corrupting redirected Unicode JSON.
    assert d.output.isascii()
    assert "·" in json.loads(d.output)["evidence"][0]["details"]
    assert runner.invoke(app, ["simulate", "--paths", "1"]).exit_code != 0
    assert runner.invoke(app, ["serve", "--host", "0.0.0.0"]).exit_code != 0
    path.write_text(json.dumps({**record, "run_sha256": "0" * 64}), encoding="utf-8")
    assert runner.invoke(app, ["freeze", str(path), "--store", str(db)]).exit_code != 0


def test_inprocess_mcp_and_empty_archive(tmp_path):
    db = tmp_path / "archive.sqlite3"

    async def run():
        server = make_server(db)
        listing = await server.call_tool("list_editions", {})
        assert listing
        assert not db.exists()
        values = await server.call_tool("simulate_scenario", {"request": {"paths": 100, "horizon_months": 1}})
        assert values
        review = await server.call_tool("research", {"scenario": {"paths": 100, "horizon_months": 1}})
        assert review

    asyncio.run(run())
