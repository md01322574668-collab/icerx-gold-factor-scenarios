"""Registry for explicitly configured provider instances; never chooses a fallback."""

import asyncio
from datetime import date

from ..domain.interfaces import BaseDataProvider
from ..domain.models import HistoricalSeries


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, BaseDataProvider] = {}

    def register(self, name: str, provider: BaseDataProvider) -> None:
        if not name or name in self._providers or len(self._providers) >= 12:
            raise ValueError("Provide a unique, nonempty name (maximum 12 providers).")
        self._providers[name] = provider

    def select(self, name: str) -> BaseDataProvider:
        return self._providers[name]

    def configured(self) -> tuple[str, ...]:
        """List configured names without networking or publishing credentials."""
        return tuple(self._providers)


class RoutedProvider:
    """Explicit series-to-adapter routing with no silent fallback."""

    def __init__(self, routes: dict[str, BaseDataProvider]):
        self._routes = dict(routes)

    def _get(self, series_id: str) -> BaseDataProvider:
        from ..domain.exceptions import ProviderFetchError

        if series_id not in self._routes:
            raise ProviderFetchError("No source is configured for this observation series.")
        return self._routes[series_id]

    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        return self._get(series_id).fetch(series_id, start, end)

    async def fetch_async(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        adapter = self._get(series_id)
        # Use a native async implementation when available; otherwise move the
        # bounded, explicitly configured blocking reader out of the event loop.
        native = getattr(adapter, "fetch_async", None)
        if callable(native):
            result: HistoricalSeries = await native(series_id, start, end)
            return result
        return await asyncio.to_thread(adapter.fetch, series_id, start, end)
