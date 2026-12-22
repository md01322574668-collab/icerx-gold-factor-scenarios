"""COMEX gold futures managed-money net positioning relative to open interest."""

from ..domain.models import FactorDefinition
from .rolling import RollingFactor

# A crowded net-long position may represent momentum or reversal risk. Display
# the standardized exposure without assigning a directional trading signal.
POSITIONING = RollingFactor(
    FactorDefinition(
        "positioning",
        "CFTC_GOLD_MM_NET_PCT_OI",
        "CFTC COMEX gold managed-money net exposure",
        "percent of OI",
    )
)
