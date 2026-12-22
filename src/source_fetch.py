"""Backward-compatible import for :mod:`icerx_gold._legacy.source_fetch`."""

import sys
from importlib import import_module

_implementation = import_module("icerx_gold._legacy.source_fetch")

sys.modules[__name__] = _implementation
