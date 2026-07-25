from __future__ import annotations

from dataclasses import asdict

from .agents import run_agent_team
from .engine import Candle, analyze


def run_backtest(symbol: str, candles: list[Candle], starting_equity: float = 100_000.0) -> dict:
    """Replay the live strategy and Agent gate without future data leakage."""
    if len(candles) < 80:
        raise ValueError("backtest requires at least 80 candles")
    cash = starting_equity
    position = None
    trades: list[dict] = []
    curve = []
    peak = starting_equity
    max_drawdown = 0.0

    for index in range(64, len(candles)):
        candle = candles[index]
        if position:
            exit_price = None
            reason = None
            if position["side"] == "long":
                if candle.l <= position["stop"]:
                    exit_price, reason = position["stop"], "stop_loss"
                elif candle.h >= position["target"]:
                    exit_price, reason = position["target"], "take_profit"
            else:
                if candle.h >= position["stop"]:
                    exit_price, reason = position["stop"], "stop_loss"
                elif candle.l <= position["target"]:
                    exit_price, reason = position["target"], "take_profit"
            if exit_price is not None:
                multiplier = 1 if position["side"] == "long" else -1
                pnl = (exit_price - position["entry"]) * position["quantity"] * multiplier
                cash += pnl
                trades.append({
                    "side": position["side"],
                    "entry_time": position["entry_time"],
                    "exit_time": candle.t,
                    "entry": position["entry"],
                    "exit": exit_price,
                    "pnl": round(pnl, 2),
                    "return_pct": round(pnl / max(position["risk_budget"], 1) * 100, 3),
                    "exit_reason": reason,
                })
                position = None

        window = candles[: index + 1]
        signal = analyze(symbol, window[-64:])
        decision = run_agent_team(signal, {"positions": [position] if position else []})
        if position is None and decision["approved"]:
            risk_budget = cash * 0.01
            distance = max(abs(signal["entry"] - signal["stop_loss"]), signal["entry"] * 0.0001)
            position = {
                "side": signal["direction"],
                "entry_time": candle.t,
                "entry": signal["entry"],
                "stop": signal["stop_loss"],
                "target": signal["take_profits"][0],
                "quantity": risk_budget / distance,
                "risk_budget": risk_budget,
            }

        unrealized = 0.0
        if position:
            multiplier = 1 if position["side"] == "long" else -1
            unrealized = (candle.c - position["entry"]) * position["quantity"] * multiplier
        equity = cash + unrealized
        peak = max(peak, equity)
        drawdown = (equity - peak) / peak * 100
        max_drawdown = min(max_drawdown, drawdown)
        curve.append({
            "t": candle.t,
            "equity": round(equity, 2),
            "drawdown_pct": round(drawdown, 3),
        })

    if position:
        last = candles[-1]
        multiplier = 1 if position["side"] == "long" else -1
        pnl = (last.c - position["entry"]) * position["quantity"] * multiplier
        cash += pnl
        trades.append({
            "side": position["side"],
            "entry_time": position["entry_time"],
            "exit_time": last.t,
            "entry": position["entry"],
            "exit": last.c,
            "pnl": round(pnl, 2),
            "return_pct": round(pnl / max(position["risk_budget"], 1) * 100, 3),
            "exit_reason": "end_of_test",
        })

    wins = [trade for trade in trades if trade["pnl"] > 0]
    losses = [trade for trade in trades if trade["pnl"] < 0]
    gross_profit = sum(trade["pnl"] for trade in wins)
    gross_loss = abs(sum(trade["pnl"] for trade in losses))
    return {
        "symbol": symbol,
        "starting_equity": starting_equity,
        "ending_equity": round(cash, 2),
        "total_return_pct": round((cash / starting_equity - 1) * 100, 3),
        "max_drawdown_pct": round(abs(max_drawdown), 3),
        "trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round(len(wins) / len(trades) * 100, 2) if trades else 0.0,
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else None,
        "history_points": len(candles),
        "from": candles[0].t,
        "to": candles[-1].t,
        "equity_curve": curve,
        "trade_log": trades[-50:],
        "methodology": "15m replay; same strategy and Agent risk gate; 1% equity risk; no fees/slippage",
    }

