"""Market-implied ten-year breakeven (neither CPI nor a pure expectation)."""

from ..domain.models import FactorDefinition
from .rolling import RollingFactor

BREAKEVEN_INFLATION = RollingFactor(
    FactorDefinition("breakeven_inflation", "T10YIE", "10-year breakeven inflation", "percent")
)
