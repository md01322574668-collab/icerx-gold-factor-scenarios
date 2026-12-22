"""Operator-configured descriptive factor observations and official context."""

from __future__ import annotations

import asyncio
import os
from datetime import date
from pathlib import Path
from typing import Annotated, Literal, cast

from fastapi import APIRouter, HTTPException, Query
from starlette.concurrency import run_in_threadpool

from icerx_gold.domain.exceptions import ProviderFetchError
from icerx_gold.domain.interfaces import AsyncDataProvider, BaseDataProvider
from icerx_gold.domain.models import HistoricalSeries, PolicyFeed
from icerx_gold.factors import DEFAULT_FACTORS, FactorDashboard, dashboard, dashboard_async
from icerx_gold.providers import FredProvider, ProviderRegistry
from icerx_gold.providers.market import LocalMarketProvider

from ..deps import Policy, Providers, Source, effective_source

router = APIRouter(prefix="/api/v2", tags=["GoldMind factors and context"])
Profile = Literal["core", "five"]


def _check_range(start: date, end: date) -> None:
    if end < start or (end - start).days > 3660:
        raise HTTPException(422, "Provide an ordered observation range of at most ten years.")


def _selected_provider(registry: ProviderRegistry, source: Source | None) -> BaseDataProvider:
    selected = effective_source(source)
    if selected is not None and selected in registry.configured():
        return registry.select(selected)
    raise HTTPException(
        503, "Selected factor provider is not configured; no alternative source was substituted."
    )


def _factor_profile(profile: Profile):
    if profile == "five":
        from icerx_gold.factors import FIVE_FACTORS

        return FIVE_FACTORS
    return DEFAULT_FACTORS


@router.get("/factors/latest", response_model=FactorDashboard)
@router.get("/factors/dashboard", response_model=FactorDashboard)
async def factors(
    start: date,
    end: date,
    registry: Providers,
    window: Annotated[int, Query(ge=3, le=252)] = 60,
    source: Source | None = None,
    profile: Profile = "core",
):
    """Read only the operator-configured provider; never silently substitute a source."""
    _check_range(start, end)
    try:
        provider = _selected_provider(registry, source)
        chosen = _factor_profile(profile)
        if isinstance(provider, FredProvider) or source == "public_macro":
            return await asyncio.wait_for(
                dashboard_async(cast(AsyncDataProvider, provider), start, end, window=window, factors=chosen),
                timeout=35,
            )
        return await asyncio.wait_for(
            run_in_threadpool(dashboard, provider, start, end, window=window, factors=chosen), timeout=35
        )
    except (ValueError, OSError, TimeoutError) as exc:
        raise HTTPException(503, "Factor observations unavailable from the selected source.") from exc


@router.get("/factors/history", response_model=HistoricalSeries)
async def history(
    start: date,
    end: date,
    registry: Providers,
    series_id: Annotated[str, Query(min_length=1, max_length=32)],
    source: Source | None = None,
    profile: Profile = "core",
):
    """Return the bounded, provenance-tagged historical observations for one enabled series."""
    _check_range(start, end)
    if series_id not in {factor.definition.series_id for factor in _factor_profile(profile)}:
        raise HTTPException(422, "Choose an enabled factor series in the requested profile.")
    try:
        provider = _selected_provider(registry, source)
        if isinstance(provider, FredProvider) or source == "public_macro":
            return await asyncio.wait_for(
                cast(AsyncDataProvider, provider).fetch_async(series_id, start, end), timeout=35
            )
        return await asyncio.wait_for(run_in_threadpool(provider.fetch, series_id, start, end), timeout=35)
    except (ProviderFetchError, ValueError, OSError, TimeoutError) as exc:
        raise HTTPException(503, "Factor observations unavailable from the selected source.") from exc


@router.get("/context/policy-releases", response_model=PolicyFeed)
async def policy_releases(provider: Policy, limit: Annotated[int, Query(ge=1, le=20)] = 10):
    """Opt-in network read of recent official monetary-policy release metadata."""
    if os.environ.get("ICERX_GOLD_ENABLE_FED_POLICY") != "1":
        raise HTTPException(503, "The official policy release feed is not enabled.")
    try:
        return await asyncio.wait_for(run_in_threadpool(provider.fetch, limit), timeout=12)
    except (ProviderFetchError, TimeoutError) as exc:
        raise HTTPException(503, "Official Federal Reserve release metadata is unavailable.") from exc


@router.get("/context/market-history", response_model=HistoricalSeries)
async def market_history(
    start: date,
    end: date,
    series_id: Literal["GOLD_SPOT_USD", "GOLD_FUTURES_USD"],
):
    """Dated, operator-supplied spot or futures observations; not a live quote."""
    _check_range(start, end)
    path = os.environ.get("ICERX_GOLD_MARKET_CSV")
    if not path:
        raise HTTPException(503, "An operator-provided market observations file is not configured.")
    try:
        provider = LocalMarketProvider(Path(path))
        return await asyncio.wait_for(run_in_threadpool(provider.fetch, series_id, start, end), timeout=12)
    except (ProviderFetchError, ValueError, OSError, TimeoutError) as exc:
        raise HTTPException(503, "Configured market observations unavailable.") from exc
