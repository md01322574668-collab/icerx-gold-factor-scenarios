"""Backward-compatible import for :mod:`icerx_gold._legacy.gold_workbench.freeze`."""

import sys
from importlib import import_module

_implementation = import_module("icerx_gold._legacy.gold_workbench.freeze")

if __name__ == "__main__":
    raise SystemExit(_implementation.run())

sys.modules[__name__] = _implementation
