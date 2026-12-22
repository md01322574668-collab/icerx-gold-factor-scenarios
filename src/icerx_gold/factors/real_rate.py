"""U.S. ten-year Treasury inflation-indexed constant-maturity yield (DFII10)."""

from ..domain.models import FactorDefinition
from .rolling import RollingFactor

REAL_RATE = RollingFactor(FactorDefinition("real_rate", "DFII10", "10-year U.S. real yield", "percent", -1))
