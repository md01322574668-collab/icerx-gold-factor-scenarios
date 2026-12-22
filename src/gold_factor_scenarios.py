"""Backward-compatible import for :mod:`icerx_gold._legacy.gold_factor_scenarios`."""

import sys
from importlib import import_module

_implementation = import_module("icerx_gold._legacy.gold_factor_scenarios")

if __name__ == "__main__":
    raise SystemExit(_implementation.main())

sys.modules[__name__] = _implementation
