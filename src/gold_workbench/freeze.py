"""Backward-compatible import for :mod:`icerx_gold._legacy.gold_workbench.freeze`."""

import sys
import warnings
from importlib import import_module

warnings.warn(
    "gold_workbench.freeze is a legacy compatibility import; use goldmind or the icerx_gold API. "
    "Removal will be considered no earlier than v4.0.",
    DeprecationWarning,
    stacklevel=2,
)

_implementation = import_module("icerx_gold._legacy.gold_workbench.freeze")

if __name__ == "__main__":
    raise SystemExit(_implementation.run())

sys.modules[__name__] = _implementation
