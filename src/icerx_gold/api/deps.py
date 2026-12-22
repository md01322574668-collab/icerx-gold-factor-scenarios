"""Application-owned dependencies; configuration is never supplied by callers."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request

from icerx_gold.agents import ResearchEvent, research_events
from icerx_gold.agents.checkpoints import CheckpointStore
from icerx_gold.cli._local import edition_path as default_edition_path
from icerx_gold.providers import LocalCsvProvider, ProviderRegistry, configured_fred
from icerx_gold.providers.policy import FederalReservePolicyProvider
from icerx_gold.scenarios.editions import EditionStore


def configure_dependencies(app: FastAPI, edition_path: Path | None) -> None:
    path = edition_path if edition_path is not None else default_edition_path()
    app.state.goldmind_editions = EditionStore(path)
    checkpoint_path = os.environ.get("ICERX_GOLD_CHECKPOINT_DB")
    app.state.goldmind_checkpoints = CheckpointStore(path=Path(checkpoint_path) if checkpoint_path else None)
    app.state.goldmind_policy = FederalReservePolicyProvider()


def get_edition_store(request: Request) -> EditionStore:
    return request.app.state.goldmind_editions


def get_checkpoint_store(request: Request) -> CheckpointStore:
    return request.app.state.goldmind_checkpoints


def get_policy_provider(request: Request) -> FederalReservePolicyProvider:
    return request.app.state.goldmind_policy


def configured_sources() -> dict[str, bool]:
    """Describe configuration presence only; no file or provider access."""
    return {
        "csv": bool(os.environ.get("ICERX_GOLD_FACTORS_CSV")),
        "fred": bool(os.environ.get("ICERX_GOLD_FRED_API_KEY")),
    }


Source = Literal["csv", "fred", "public_macro"]


def effective_source(source: Source | None) -> Source | None:
    return source if source is not None else ("csv" if os.environ.get("ICERX_GOLD_FACTORS_CSV") else None)


def get_provider_registry(source: Source | None = None) -> ProviderRegistry:
    """Construct exclusively the operator-selected providers; no fallback."""
    registry = ProviderRegistry()
    selected = effective_source(source)
    try:
        if selected == "csv" and (path := os.environ.get("ICERX_GOLD_FACTORS_CSV")):
            registry.register("csv", LocalCsvProvider(Path(path)))
        if selected == "fred" and (key := os.environ.get("ICERX_GOLD_FRED_API_KEY")):
            registry.register("fred", configured_fred(key, os.environ.get("ICERX_GOLD_FRED_CACHE")))
        if selected == "public_macro":
            from icerx_gold.providers import configured_macro_provider

            if os.environ.get("ICERX_GOLD_ENABLE_PUBLIC_MACRO") != "1":
                raise HTTPException(503, "Public macro sources require explicit operator configuration.")
            key = os.environ.get("ICERX_GOLD_FRED_API_KEY")
            fred = configured_fred(key, os.environ.get("ICERX_GOLD_FRED_CACHE")) if key else None
            registry.register(
                "public_macro",
                configured_macro_provider(
                    fred=fred, enable_public=True, cache_path=os.environ.get("ICERX_GOLD_PUBLIC_CACHE")
                ),
            )
    except (ValueError, OSError) as exc:
        raise HTTPException(503, "Factor observations unavailable from the selected source.") from exc
    return registry


ResearchGraph = Callable[..., AsyncIterator[ResearchEvent]]


def get_research_graph() -> ResearchGraph:
    return research_events


Providers = Annotated[ProviderRegistry, Depends(get_provider_registry)]
Editions = Annotated[EditionStore, Depends(get_edition_store)]
Checkpoints = Annotated[CheckpointStore, Depends(get_checkpoint_store)]
Policy = Annotated[FederalReservePolicyProvider, Depends(get_policy_provider)]
Graph = Annotated[ResearchGraph, Depends(get_research_graph)]
