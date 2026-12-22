"""Official SDK stdio server; tool callers cannot set paths, URLs or LLM mode."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from icerx_gold.cli._local import edition_path, open_edition_store
from icerx_gold.domain.research import Language
from icerx_gold.scenarios import ScenarioRequest, simulate

EditionID = Annotated[str, Field(pattern=r"^ed-[0-9a-f]{64}$")]
PageSize = Annotated[int, Field(ge=1, le=50)]
Rounds = Annotated[int, Field(ge=1, le=3)]
Question = Annotated[str, Field(max_length=1000)]


def make_server(store_path: str | Path | None = None) -> FastMCP:
    """Construct a stdio transport around the one path set by its operator."""
    path = edition_path(store_path)
    result = FastMCP(
        "ICERX GoldMind",
        instructions=(
            "Bounded local, offline analysis. Scenario prices and factors are hypotheses or "
            "operator assumptions, not observations or advice. Tools do not execute trades, "
            "browse, run shell commands, make model calls, or archive mutable reports."
        ),
    )

    @result.tool()
    def simulate_scenario(request: ScenarioRequest) -> dict[str, Any]:
        """Run the bounded, seed-reproducible GoldMind scenario over explicit assumptions."""
        return simulate(request).model_dump(mode="json")

    @result.tool()
    def list_editions(limit: PageSize = 20) -> dict[str, Any]:
        """List metadata from the operator's local scenario archive, not price history."""
        # A missing archive is an empty list, with no implicit file or directory creation.
        try:
            editions = open_edition_store(path, read_only=True).list(limit) if path.is_file() else []
        except sqlite3.Error as exc:
            raise ValueError("Local scenario archive could not be read.") from exc
        return {"editions": [row.model_dump(mode="json") for row in editions]}

    @result.tool()
    def compare_editions(from_edition: EditionID, to_edition: EditionID) -> dict[str, Any]:
        """Compare two local scenario editions without promising comparability across bases."""
        if not path.is_file():
            raise ValueError("Scenario edition not found.")
        try:
            comparison = open_edition_store(path, read_only=True).compare(from_edition, to_edition)
        except KeyError as exc:
            raise ValueError("Scenario edition not found.") from exc
        except sqlite3.Error as exc:
            raise ValueError("Local scenario archive could not be read.") from exc
        return comparison.model_dump(mode="json")

    @result.tool()
    async def research(
        scenario: ScenarioRequest | None = None,
        debate_rounds: Rounds = 1,
        question: Question = "",
        language: Language = "en",
    ) -> dict[str, Any]:
        """Return deterministic bull/bear review and approved evidence; no provider call."""
        from icerx_gold.cli._research import offline_research

        return await offline_research(scenario, debate_rounds, question, language=language)

    return result


def run(store_path: str | Path | None = None) -> None:
    make_server(store_path).run(transport="stdio")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, help="Operator-owned local scenario edition database")
    run(parser.parse_args().store)


if __name__ == "__main__":
    main()
