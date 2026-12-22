"""Stable evidence construction from the verified scenario."""

from ..models import Evidence, Finding, Role, ScenarioEvidence, Stage


def _format(value: float) -> str:
    # Keep display readable without changing evidence values used by the engine.
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def _evidence(s: ScenarioEvidence) -> list[Evidence]:
    request, last = s.request, s.fan[-1]
    contributions = [
        f"{f.name}: {_format(f.shock_pct * f.elasticity)} percentage points" for f in request.factors
    ]
    explanation = "; ".join(contributions) if contributions else "No factor adjustments supplied"
    return [
        Evidence(
            id="E1",
            label="Final-period quantiles",
            title="Deterministic scenario output",
            details=f"Month {last.month} · p05 {_format(last.p05)} · p25 {_format(last.p25)} · "
            f"p50 {_format(last.p50)} · p75 {_format(last.p75)} · p95 {_format(last.p95)}. "
            "These are synthetic path quantiles, not probabilities of market outcomes.",
            source_mode="hypothetical_simulation",
            run_sha256=s.run_sha256,
        ),
        Evidence(
            id="E2",
            label="Baseline and volatility",
            title="Supplied scenario assumptions",
            details=f"Baseline {_format(request.base_price)}; annual drift assumption "
            f"{_format(request.annual_drift_pct)}%; annual volatility assumption "
            f"{_format(request.annual_volatility_pct)}%; horizon {request.horizon_months} month(s). "
            "These are inputs, not independently verified market observations.",
            source_mode="supplied_assumptions",
            run_sha256=s.run_sha256,
        ),
        Evidence(
            id="E3",
            label="Effective drift",
            title="Applied scenario formula",
            details=f"Effective annual drift {_format(s.effective_annual_drift_pct)}%. "
            f"Assumed contributions (shock × elasticity): {explanation}. "
            "The result describes an explicit sensitivity, not attribution of historical price movement.",
            source_mode="hypothetical_simulation",
            run_sha256=s.run_sha256,
        ),
        Evidence(
            id="E4",
            label="Evidence boundary",
            title="Research scope",
            details="This workflow did not fetch or verify news, positioning, policy announcements, "
            "or tradable market prices. It makes no statement about current sentiment.",
            source_mode="scope_limit",
            run_sha256=s.run_sha256,
        ),
    ]


def _finding(stage: Stage, role: Role, text: str, ids: list[str], round_no: int | None = None) -> Finding:
    return Finding(stage=stage, role=role, text=text, evidence_ids=ids, round=round_no)
