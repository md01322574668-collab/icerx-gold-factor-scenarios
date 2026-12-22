"""Backward-compatible import for :mod:`icerx_gold._legacy.gold_api`."""

import sys
from importlib import import_module

_implementation = import_module("icerx_gold._legacy.gold_api")

sys.modules[__name__] = _implementation
