"""Stable evidence construction from the verified scenario and attributed context."""

from ..models import Evidence, Finding, Language, Role, ScenarioEvidence, Stage


def _format(value: float) -> str:
    # Keep display readable without changing evidence values used by the engine.
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def _evidence(
    s: ScenarioEvidence,
    language: Language = "en",
    context_details: str | None = None,
    context_evidence: list[Evidence] | None = None,
) -> list[Evidence]:
    request, last = s.request, s.fan[-1]
    if language == "zh":
        contributions = [f"{f.name}：{_format(f.shock_pct * f.elasticity)} 个百分点" for f in request.factors]
        explanation = "；".join(contributions) if contributions else "未设定因子调整"
        rows = [
            (
                "终期分位数",
                "确定性情景输出",
                f"第 {last.month} 个月 · p05 {_format(last.p05)} · p25 {_format(last.p25)} · "
                f"p50 {_format(last.p50)} · p75 {_format(last.p75)} · p95 {_format(last.p95)}。"
                "这些分位数来自模拟路径，并非市场真实结果的概率。",
                "hypothetical_simulation",
            ),
            (
                "基准值与波动率",
                "给定情景假设",
                f"基准值 {_format(request.base_price)}；年漂移率假设 {_format(request.annual_drift_pct)}%；"
                f"年波动率假设 {_format(request.annual_volatility_pct)}%；期限 {request.horizon_months} 个月。"
                "这些数值是模型输入，不是独立验证的市场观察。",
                "supplied_assumptions",
            ),
            (
                "有效漂移率",
                "情景计算公式",
                f"有效年漂移率 {_format(s.effective_annual_drift_pct)}%。"
                f"因子假设贡献（冲击 × 弹性）：{explanation}。"
                "结果说明给定敏感度，不代表历史价格变动归因。",
                "hypothetical_simulation",
            ),
            (
                "证据边界",
                "研究范围",
                context_details
                or "本流程未获取或验证新闻、持仓、政策公告或可交易市场价格；不判断当前市场情绪。",
                "scope_limit",
            ),
        ]
    else:
        contributions = [
            f"{f.name}: {_format(f.shock_pct * f.elasticity)} percentage points" for f in request.factors
        ]
        explanation = "; ".join(contributions) if contributions else "No factor adjustments supplied"
        rows = [
            (
                "Final-period quantiles",
                "Deterministic scenario output",
                f"Month {last.month} · p05 {_format(last.p05)} · p25 {_format(last.p25)} · "
                f"p50 {_format(last.p50)} · p75 {_format(last.p75)} · p95 {_format(last.p95)}. "
                "These are synthetic path quantiles, not probabilities of market outcomes.",
                "hypothetical_simulation",
            ),
            (
                "Baseline and volatility",
                "Supplied scenario assumptions",
                f"Baseline {_format(request.base_price)}; annual drift assumption "
                f"{_format(request.annual_drift_pct)}%; annual volatility assumption "
                f"{_format(request.annual_volatility_pct)}%; horizon {request.horizon_months} month(s). "
                "These are inputs, not independently verified market observations.",
                "supplied_assumptions",
            ),
            (
                "Effective drift",
                "Applied scenario formula",
                f"Effective annual drift {_format(s.effective_annual_drift_pct)}%. "
                f"Assumed contributions (shock × elasticity): {explanation}. "
                "The result describes an explicit sensitivity, not attribution of historical price movement.",
                "hypothetical_simulation",
            ),
            (
                "Evidence boundary",
                "Research scope",
                context_details
                or (
                    "This workflow did not fetch or verify news, positioning, policy announcements, "
                    "or tradable market prices. It makes no statement about current sentiment."
                ),
                "scope_limit",
            ),
        ]
    return [
        Evidence.model_validate(
            {
                "id": f"E{i}",
                "label": label,
                "title": title,
                "details": detail,
                "source_mode": source,
                "run_sha256": s.run_sha256,
            }
        )
        for i, (label, title, detail, source) in enumerate(rows, 1)
    ] + (context_evidence or [])


def _finding(stage: Stage, role: Role, text: str, ids: list[str], round_no: int | None = None) -> Finding:
    return Finding(stage=stage, role=role, text=text, evidence_ids=ids, round=round_no)
