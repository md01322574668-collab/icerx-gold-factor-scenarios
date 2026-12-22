"""Compatibility imports for the former monolithic route module."""

from icerx_gold.scenarios import simulate as simulate

from .app import install_goldmind as install_goldmind
from .routers.editions import FreezeRequest as FreezeRequest
from .routers.research import ResearchBody as ResearchBody
from .routers.research import RouterMode as RouterMode
