"""Federal Reserve nominal broad trade-weighted dollar index (not DXY)."""

from ..domain.models import FactorDefinition
from .rolling import RollingFactor

BROAD_DOLLAR = RollingFactor(
    FactorDefinition("broad_dollar", "DTWEXBGS", "Nominal broad U.S. dollar index", "index", -1)
)
