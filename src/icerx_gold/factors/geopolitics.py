"""Newspaper-derived geopolitical risk: an observed proxy, not a gold forecast."""

from ..domain.models import FactorDefinition
from .rolling import RollingFactor

GEOPOLITICS = RollingFactor(
    FactorDefinition("geopolitics", "AI_GPR", "AI-GPR geopolitical risk intensity", "index", 1)
)
