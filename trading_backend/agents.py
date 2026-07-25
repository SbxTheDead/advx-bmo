from __future__ import annotations

from datetime import datetime, timezone


def run_agent_team(signal: dict, portfolio: dict) -> dict:
    """Run a deterministic, auditable four-agent decision conference."""
    indicators = signal["indicators"]
    direction = signal["direction"]
    evidence = [
        f"EMA momentum: {indicators['macd_hist']:.5f}",
        f"RSI14: {indicators['rsi14']:.1f}",
        f"ADX14: {indicators['adx14']:.1f}",
        f"ATR14: {indicators['atr14']:.5f}",
        f"support/resistance: {indicators['support']:.5f} / {indicators['resistance']:.5f}",
    ]
    research = {
        "agent": "Research Agent",
        "status": "completed",
        "title": "市场证据收集完成",
        "detail": evidence,
    }

    strategy = {
        "agent": "Strategy Agent",
        "status": "completed",
        "title": f"建议 {direction.upper()}",
        "detail": [
            signal["summary"],
            f"confidence: {signal['confidence']:.0%}",
            f"entry / stop / target: {signal['entry']} / {signal['stop_loss']} / {signal['take_profits'][0]}",
        ],
    }

    risk_score = 15
    risk_reasons: list[str] = []
    if direction == "flat":
        risk_score += 55
        risk_reasons.append("当前没有明确方向，禁止创建新仓位")
    if signal["confidence"] < 0.53:
        risk_score += 25
        risk_reasons.append("置信度低于 53% 审批阈值")
    if indicators["rsi14"] > 72 or indicators["rsi14"] < 28:
        risk_score += 20
        risk_reasons.append("RSI 进入极端区域，存在追涨杀跌风险")
    if indicators["adx14"] < 20:
        risk_score += 10
        risk_reasons.append("ADX 偏低，趋势强度不足")
    if len(portfolio["positions"]) >= 3:
        risk_score += 25
        risk_reasons.append("当前持仓数量已达到风险上限")
    risk_score = min(100, risk_score)
    risk_approved = risk_score < 65 and direction in {"long", "short"}
    risk = {
        "agent": "Risk Agent",
        "status": "approved" if risk_approved else "blocked",
        "title": f"风控{'通过' if risk_approved else '否决'} · {risk_score}/100",
        "detail": risk_reasons or ["仓位风险为账户权益的 1%", "止损和止盈均已定义"],
    }

    counterarguments = []
    if direction == "long":
        counterarguments.append("多头判断可能在阻力位附近失效")
    elif direction == "short":
        counterarguments.append("空头判断可能在支撑位附近反转")
    else:
        counterarguments.append("等待也是决策：避免在不确定状态强行交易")
    if signal["confidence"] < 0.7:
        counterarguments.append("模型置信度不足 70%，需要更多确认")
    review_approved = risk_approved and signal["confidence"] >= 0.53
    review = {
        "agent": "Review Agent",
        "status": "approved" if review_approved else "challenged",
        "title": "反证检查完成",
        "detail": counterarguments,
    }

    approved = risk_approved and review_approved
    decision = direction if approved else "wait"
    return {
        "goal": f"在 1% 风险上限内评估 {signal['symbol']} 的 15 分钟交易机会",
        "plan": ["收集市场证据", "生成交易假设", "独立风控审核", "反证检查", "执行或等待"],
        "decision": decision,
        "approved": approved,
        "confidence": signal["confidence"],
        "risk_score": risk_score,
        "invalidation": signal["invalidation_reason"] or "价格触及止损或指标结构反转",
        "next_action": "提交 Paper Broker 模拟成交" if approved else "等待下一根 K 线后重新评估",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "agents": [research, strategy, risk, review],
    }

