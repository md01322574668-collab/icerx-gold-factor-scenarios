"""Backward-compatible import for :mod:`icerx_gold._legacy.gold_factor_scenarios`."""

import sys
import warnings
from importlib import import_module

warnings.warn(
    "gold_factor_scenarios is a legacy compatibility import; use goldmind or the icerx_gold API. "
    "Removal will be considered no earlier than v4.0.",
    DeprecationWarning,
    stacklevel=2,
)

_implementation = import_module("icerx_gold._legacy.gold_factor_scenarios")

if __name__ == "__main__":
    raise SystemExit(_implementation.main())

sys.modules[__name__] = _implementation
