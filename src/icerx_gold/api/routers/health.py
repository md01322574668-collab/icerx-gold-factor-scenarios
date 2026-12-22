"""Process readiness and configured feature discovery (no network I/O)."""

import os

from fastapi import APIRouter

from ..deps import configured_sources

router = APIRouter(tags=["GoldMind health and capabilities"])


@router.get("/ready")
def ready():
    """The service can perform local simulation; provider health is not probed."""
    return {
        "status": "ready",
        "simulation": "hypothetical_only",
        "provider_configuration": configured_sources(),
        "public_macro_configured": os.environ.get("ICERX_GOLD_ENABLE_PUBLIC_MACRO") == "1",
        "market_history_configured": bool(os.environ.get("ICERX_GOLD_MARKET_CSV")),
        "policy_feed_configured": os.environ.get("ICERX_GOLD_ENABLE_FED_POLICY") == "1",
        "probe": "configuration only; call an explicit provider endpoint to validate observations",
    }


@router.get("/api/v2/capabilities")
def capabilities():
    return {
        "simulation": "hypothetical_only",
        "research_default": "deterministic",
        "llm_configured": bool(
            os.environ.get("ICERX_GOLD_LLM_MODEL") and os.environ.get("ICERX_GOLD_LLM_API_KEY")
        ),
        "factor_sources": configured_sources(),
        "factor_profiles": ["core", "five"],
        "public_macro_configured": os.environ.get("ICERX_GOLD_ENABLE_PUBLIC_MACRO") == "1",
        "market_history_configured": bool(os.environ.get("ICERX_GOLD_MARKET_CSV")),
        "official_news_configured": os.environ.get("ICERX_GOLD_ENABLE_OFFICIAL_NEWS") == "1",
        "history": "/workbench/",
        "notes": "No live quotes or investment advice. External providers are explicitly selected.",
    }
