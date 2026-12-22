"""Backward-compatible imports for historical provider plugins."""

from ..domain.exceptions import ProviderFetchError as DataFetchError
from .common import validate_window as validate_window
from .fred import FredProvider as FredProvider
from .local_csv import LocalCsvProvider as LocalCsvProvider

__all__ = ["DataFetchError", "FredProvider", "LocalCsvProvider", "validate_window"]
