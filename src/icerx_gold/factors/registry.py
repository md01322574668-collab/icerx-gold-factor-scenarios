"""Explicit factor registration; no request-driven imports or composite signal."""

from ..domain.interfaces import BaseFactor
from .dollar_index import BROAD_DOLLAR
from .geopolitics import GEOPOLITICS
from .inflation import BREAKEVEN_INFLATION
from .positioning import POSITIONING
from .real_rate import REAL_RATE


class FactorRegistry:
    """An operator-created plugin set with stable, unique IDs."""

    def __init__(self, factors: tuple[BaseFactor, ...] = ()):
        self._factors: dict[str, BaseFactor] = {}
        for factor in factors:
            self.register(factor)

    def register(self, factor: BaseFactor) -> BaseFactor:
        name = factor.definition.factor_id
        if not name or name in self._factors:
            raise ValueError("Factor ID must be nonempty and unique.")
        if len(self._factors) >= 12:
            raise ValueError("At most 12 factor plugins may be registered.")
        self._factors[name] = factor
        return factor

    def select(self, *names: str) -> tuple[BaseFactor, ...]:
        if len(set(names)) != len(names):
            raise ValueError("Choose unique factor IDs.")
        return tuple(self._factors[name] for name in names) if names else tuple(self._factors.values())


# The legacy public/default dashboard retains its three original dimensions, IDs,
# directional semantics and source choices. The extended profile is opt-in.
DEFAULT_FACTORS: tuple[BaseFactor, ...] = (REAL_RATE, BROAD_DOLLAR, BREAKEVEN_INFLATION)
FIVE_FACTORS: tuple[BaseFactor, ...] = (*DEFAULT_FACTORS, GEOPOLITICS, POSITIONING)


def register_factor(registry: FactorRegistry, factor: BaseFactor) -> BaseFactor:
    """Register an explicitly instantiated plugin and return it."""
    return registry.register(factor)
