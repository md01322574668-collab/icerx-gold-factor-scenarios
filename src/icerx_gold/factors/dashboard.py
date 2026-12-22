"""Descriptive dashboard over explicitly chosen factor plugins."""

from datetime import date

from ..domain.exceptions import ProviderFetchError
from ..domain.interfaces import AsyncDataProvider, BaseDataProvider, BaseFactor
from ..domain.models import FactorDashboard, FactorReading
from ..providers import validate_window
from .registry import DEFAULT_FACTORS


def _validate(start: date, end: date, window: int, factors: tuple[BaseFactor, ...]) -> None:
    validate_window(start, end)
    if type(window) is not int or not 3 <= window <= 252:
        raise ValueError("Reference window must be 3–252 preceding observations.")
    if not 1 <= len(factors) <= 12 or len({f.definition.factor_id for f in factors}) != len(factors):
        raise ValueError("Choose 1–12 unique factor plugins.")


def _unavailable(factor: BaseFactor) -> FactorReading:
    d = factor.definition
    return FactorReading(
        factor_id=d.factor_id,
        series_id=d.series_id,
        display_name=d.display_name,
        unit=d.unit,
        assumed_direction=d.direction,
        status="source_unavailable",
        note="No observations were substituted.",
    )


def _result(start: date, end: date, window: int, output: list[FactorReading]) -> FactorDashboard:
    return FactorDashboard(
        as_of=end,
        start=start,
        window=window,
        readings=output,
        limitations=[
            "Each z-score uses a fixed number of prior available observations before the latest observation; no forward filling.",
            "The signed score is an assumed descriptive direction mapping, not a learned coefficient, signal, or recommendation.",
            "The broad dollar index is not DXY. Breakeven inflation is market-implied and has no assumed gold direction here.",
            "No composite score or model drift is inferred from these historical summaries.",
            "Geopolitical risk and futures positioning are distinct proxies, not forecasts or calibrated gold effects.",
            "Observation dates may precede publication or revisions; the dashboard is not an as-known-at-the-time backtest.",
        ],
    )


def dashboard(
    provider: BaseDataProvider,
    start: date,
    end: date,
    window: int = 60,
    *,
    factors: tuple[BaseFactor, ...] = DEFAULT_FACTORS,
) -> FactorDashboard:
    _validate(start, end, window, factors)
    output = []
    for factor in factors:
        try:
            observations = provider.fetch(factor.definition.series_id, start, end)
            output.append(factor.score(observations, end, window))
        except ProviderFetchError:
            output.append(_unavailable(factor))
    return _result(start, end, window, output)


async def dashboard_async(
    provider: AsyncDataProvider,
    start: date,
    end: date,
    window: int = 60,
    *,
    factors: tuple[BaseFactor, ...] = DEFAULT_FACTORS,
) -> FactorDashboard:
    _validate(start, end, window, factors)
    output = []
    for factor in factors:
        try:
            observations = await provider.fetch_async(factor.definition.series_id, start, end)
            output.append(factor.score(observations, end, window))
        except ProviderFetchError:
            output.append(_unavailable(factor))
    return _result(start, end, window, output)
