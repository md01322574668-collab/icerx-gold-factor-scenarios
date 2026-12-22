"""Small, explicit plugin contracts. Plugins are selected by the host, never downloaded."""

from datetime import date
from typing import Protocol

from .models import HistoricalSeries


class BaseDataProvider(Protocol):
    def fetch(self, series_id: str, start: date, end: date) -> HistoricalSeries:
        """Return one audited historical series in ascending date order."""
