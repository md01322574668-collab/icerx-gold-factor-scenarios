"""Validated, deterministic assumption-led simulation."""

from fastapi import APIRouter, HTTPException

from icerx_gold.scenarios import ScenarioRequest, ScenarioResult, simulate

router = APIRouter(prefix="/api/v2", tags=["GoldMind scenarios"])


@router.post("/scenarios/simulate", response_model=ScenarioResult)
def scenario(body: ScenarioRequest) -> ScenarioResult:
    try:
        return simulate(body)
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail="Invalid scenario assumptions.") from exc
