"""Operator-configured, no-fallback macro source routing."""

from functools import lru_cache

from ..domain.interfaces import BaseDataProvider
from ..infrastructure.cache import ObservationCache
from .geopolitical import GPR_SERIES, GeopoliticalRiskProvider
from .market import COT_SERIES, CftcPositionProvider
from .registry import RoutedProvider


@lru_cache(maxsize=4)
def _public_sources(cache_path: str | None) -> tuple[GeopoliticalRiskProvider, CftcPositionProvider]:
    cache = ObservationCache(cache_path)
    return GeopoliticalRiskProvider(cache=cache), CftcPositionProvider(cache=cache)


def configured_macro_provider(
    fred: BaseDataProvider | None = None, *, enable_public: bool = False, cache_path: str | None = None
) -> RoutedProvider:
    routes: dict[str, BaseDataProvider] = {}
    if fred is not None:
        routes.update(dict.fromkeys(("DFII10", "DTWEXBGS", "T10YIE"), fred))
    if enable_public:
        gpr, cot = _public_sources(cache_path or None)
        routes[GPR_SERIES] = gpr
        routes[COT_SERIES] = cot
    return RoutedProvider(routes)
