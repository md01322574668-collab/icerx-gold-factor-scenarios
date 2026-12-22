"""Backward-compatible package for the legacy commodity workbench."""

import warnings

warnings.warn(
    "gold_workbench is a legacy compatibility import; use goldmind or the icerx_gold API. "
    "Removal will be considered no earlier than v4.0.",
    DeprecationWarning,
    stacklevel=2,
)
