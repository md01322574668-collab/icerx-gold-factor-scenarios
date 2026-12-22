"""Maintainer command: regenerate the transformed offline edition from the official workbook."""

import argparse
import os
import tempfile
from pathlib import Path

from ..gold_provider import DataUnavailable, WorldBankProvider
from .compare import ASSETS
from .editions import CATALOG, TRANSFORM, FrozenArtifact, frozen_edition, frozen_path


def run():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--output",
        type=Path,
        default=frozen_path(),
        help="Destination for local use (defaults to the workbench cache)",
    )
    args = cli.parse_args()
    try:
        prepare(args.output)
    except (DataUnavailable, OSError, ValueError) as exc:
        cli.exit(2, f"Edition preparation failed: {exc}\nExisting files were not replaced.\n")
    print(f"Prepared a local edition at {args.output}.")


def prepare(output: Path):
    workbook = WorldBankProvider().fetch()
    anchor = workbook.prices["2019-01"]
    snapshot = FrozenArtifact(
        schema_version=1,
        citation=CATALOG,
        attribution="World Bank, Commodity Prices – History and Projections (Pink Sheet monthly historical workbook); indexed transformations by icerx.",
        transform=TRANSFORM,
        source=workbook.source,
        base_month="2019-01",
        levels={
            m: {a: round(100 * values[a] / anchor[a], 8) for a in ASSETS if a in values}
            for m, values in sorted(workbook.prices.items())
            if "2019-01" <= m <= "2025-12"
        },
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=output.parent, prefix=".gold-workbench-", delete=False
        ) as file:
            temporary = Path(file.name)
            file.write(snapshot.model_dump_json(indent=2) + "\n")
            file.flush()
            os.fsync(file.fileno())
        prepared = frozen_edition(temporary)
        if output.exists():
            try:
                before = frozen_edition(output)
            except (OSError, ValueError):
                before = None
            if (
                before
                and prepared.edition.source.latest_observation < before.edition.source.latest_observation
            ):
                raise ValueError("The downloaded workbook is older than the last locally prepared workbook.")
        temporary.replace(output)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    run()
