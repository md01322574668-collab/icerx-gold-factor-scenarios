"""Backward-compatible import for :mod:`icerx_gold._legacy.gold_workbench.compare`."""

import sys
from importlib import import_module

_implementation = import_module("icerx_gold._legacy.gold_workbench.compare")

sys.modules[__name__] = _implementation
