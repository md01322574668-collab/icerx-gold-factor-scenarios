"""Domain protocols implemented by explicit provider, factor, scenario and snapshot plugins."""

from datetime import date
from typing import Protocol

from .models import (
    EditionDiff,
    EditionMeta,
    FactorDefinition,
    FactorReading,
    HistoricalSeries,
    ScenarioRequest,
    ScenarioResult,
    StoredEdition,
)


class BaseDataProvider(Protocol):
    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries: ...


class AsyncDataProvider(Protocol):
    async def fetch_async(self, series_id: str, start: date, end: date) -> HistoricalSeries: ...


class BaseFactor(Protocol):
    @property
    def definition(self) -> FactorDefinition: ...

    def score(self, series: HistoricalSeries, as_of: date, window: int) -> FactorReading: ...


class ScenarioEngineProtocol(Protocol):
    def __call__(self, request: ScenarioRequest | dict) -> ScenarioResult: ...


class SnapshotStoreProtocol(Protocol):
    def freeze(self, result: ScenarioResult | dict) -> EditionMeta: ...
    def list(self, limit: int = 20) -> list[EditionMeta]: ...
    def get(self, edition_id: str) -> StoredEdition | None: ...
    def compare(self, a: str, b: str) -> EditionDiff: ...
