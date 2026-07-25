from __future__ import annotations

import json
import math
import random
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .agents import run_agent_team


SYMBOLS = {
    "XAUUSD": 2380.0,
    "GOLD": 2380.0,
    "EURUSD": 1.0850,
    "GBPUSD": 1.2740,
    "US30": 39800.0,
}


@dataclass
class Candle:
    t: str
    o: float
    h: float
    l: float
    c: float


class SyntheticMarket:
    """Deterministic offline market used for demos and automated tests."""

    def __init__(self, seed: int = 7):
        self._rng = random.Random(seed)
        self._step = 0
        self._candles: dict[str, list[Candle]] = {}
        for symbol, price in SYMBOLS.items():
            self._candles[symbol] = []
            for _ in range(80):
                self.advance(symbol, price if not self._candles[symbol] else None)

    def advance(self, symbol: str, initial: float | None = None) -> Candle:
        symbol = normalize_symbol(symbol)
        rows = self._candles.setdefault(symbol, [])
        previous = initial if initial is not None else (rows[-1].c if rows else SYMBOLS[symbol])
        scale = 0.00045 if previous < 10 else 0.0012
        wave = math.sin((self._step + len(rows)) / 8.0) * scale * 0.65
        drift = scale * (0.16 if (self._step // 28) % 2 == 0 else -0.14)
        shock = self._rng.gauss(0, scale * 0.32)
        close = max(previous * (1 + drift + wave + shock), 0.0001)
        spread = abs(close - previous) + previous * scale * (0.35 + self._rng.random() * 0.4)
        candle = Candle(
            t=datetime.now(timezone.utc).isoformat(),
            o=round(previous, 5),
            h=round(max(previous, close) + spread, 5),
            l=round(max(0.0001, min(previous, close) - spread), 5),
            c=round(close, 5),
        )
        rows.append(candle)
        del rows[:-256]
        self._step += 1
        return candle

    def candles(self, symbol: str, n: int = 48) -> list[Candle]:
        return self._candles[normalize_symbol(symbol)][-max(1, min(n, 256)) :]


def normalize_symbol(symbol: str) -> str:
    value = symbol.upper().strip()
    if value not in SYMBOLS:
        raise ValueError(f"unsupported symbol: {symbol}")
    return "XAUUSD" if value == "GOLD" else value


def _ema(values: list[float], period: int) -> float:
    alpha = 2 / (period + 1)
    value = values[0]
    for item in values[1:]:
        value = alpha * item + (1 - alpha) * value
    return value


def _rsi(values: list[float], period: int = 14) -> float:
    changes = [b - a for a, b in zip(values[-period - 1 : -1], values[-period:])]
    gains = sum(max(change, 0) for change in changes) / period
    losses = sum(max(-change, 0) for change in changes) / period
    if losses == 0:
        return 100.0
    return 100 - 100 / (1 + gains / losses)


def analyze(symbol: str, candles: list[Candle]) -> dict:
    closes = [row.c for row in candles]
    fast, slow = _ema(closes[-24:], 9), _ema(closes[-40:], 21)
    rsi = _rsi(closes)
    tr = [max(row.h - row.l, abs(row.h - row.c), abs(row.l - row.c)) for row in candles[-14:]]
    atr = sum(tr) / len(tr)
    momentum = (fast - slow) / max(atr, 1e-9)
    direction = "long" if momentum > 0.18 and rsi < 74 else "short" if momentum < -0.18 and rsi > 26 else "flat"
    confidence = min(0.94, 0.5 + abs(momentum) * 0.16) if direction != "flat" else 0.5
    price = closes[-1]
    stop = price - atr * 1.5 if direction == "long" else price + atr * 1.5
    target = price + atr * 2.25 if direction == "long" else price - atr * 2.25
    support = min(row.l for row in candles[-20:])
    resistance = max(row.h for row in candles[-20:])
    regime_ok = atr > 0 and confidence >= 0.55
    return {
        "symbol": symbol,
        "direction": direction,
        "last_price": price,
        "entry": price,
        "stop_loss": round(stop, 5),
        "take_profits": [round(target, 5)],
        "risk_reward": 1.5,
        "confidence": round(confidence, 4),
        "regime_ok": regime_ok,
        "invalidation_reason": "signal is flat or confidence is below 55%" if not regime_ok else "",
        "summary": f"{direction}: EMA9/EMA21 momentum {momentum:.2f}, RSI {rsi:.1f}",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "indicators": {
            "rsi14": round(rsi, 3),
            "macd_hist": round(fast - slow, 5),
            "adx14": round(min(60.0, 18 + abs(momentum) * 8), 3),
            "atr14": round(atr, 5),
            "ema_fast": round(fast, 5),
            "ema_slow": round(slow, 5),
            "support": round(support, 5),
            "resistance": round(resistance, 5),
        },
        "position_size": {"risk_pct": 1.0, "note": "paper account, 1% equity risk cap"},
    }


class PaperBroker:
    def __init__(self, ledger_path: Path, starting_cash: float = 100_000.0):
        self.starting_cash = starting_cash
        self.cash = starting_cash
        self.positions: dict[str, dict] = {}
        self.orders: list[dict] = []
        self.ledger_path = ledger_path
        ledger_path.parent.mkdir(parents=True, exist_ok=True)

    def reset(self) -> None:
        self.cash = self.starting_cash
        self.positions.clear()
        self.orders.clear()
        self.ledger_path.unlink(missing_ok=True)

    def execute(self, signal: dict) -> dict | None:
        symbol, side = signal["symbol"], signal["direction"]
        if side not in {"long", "short"} or not signal["regime_ok"]:
            return None
        price, stop = signal["entry"], signal["stop_loss"]
        risk_budget = self.equity({symbol: price}) * 0.01
        quantity = risk_budget / max(abs(price - stop), price * 0.0001)
        current = self.positions.get(symbol)
        if current and current["side"] == side:
            return None
        if current:
            self._close(symbol, price, "opposite signal")
        order = {
            "id": len(self.orders) + 1,
            "symbol": symbol,
            "side": side,
            "quantity": round(quantity, 6),
            "price": price,
            "status": "filled",
            "mode": "paper",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.positions[symbol] = {
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "entry": price,
            "stop_loss": stop,
            "take_profit": signal["take_profits"][0],
        }
        self._record(order)
        return order

    def mark(self, prices: dict[str, float]) -> None:
        for symbol, position in list(self.positions.items()):
            price = prices.get(symbol)
            if price is None:
                continue
            if position["side"] == "long" and (price <= position["stop_loss"] or price >= position["take_profit"]):
                self._close(symbol, price, "risk exit")
            elif position["side"] == "short" and (price >= position["stop_loss"] or price <= position["take_profit"]):
                self._close(symbol, price, "risk exit")

    def _close(self, symbol: str, price: float, reason: str) -> None:
        position = self.positions.pop(symbol)
        multiplier = 1 if position["side"] == "long" else -1
        pnl = (price - position["entry"]) * position["quantity"] * multiplier
        self.cash += pnl
        self._record({
            "id": len(self.orders) + 1,
            "symbol": symbol,
            "side": "close",
            "quantity": round(position["quantity"], 6),
            "price": price,
            "pnl": round(pnl, 2),
            "reason": reason,
            "status": "filled",
            "mode": "paper",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

    def _record(self, order: dict) -> None:
        self.orders.append(order)
        with self.ledger_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(order, ensure_ascii=False) + "\n")

    def equity(self, prices: dict[str, float]) -> float:
        unrealized = 0.0
        for symbol, position in self.positions.items():
            price = prices.get(symbol, position["entry"])
            multiplier = 1 if position["side"] == "long" else -1
            unrealized += (price - position["entry"]) * position["quantity"] * multiplier
        return self.cash + unrealized

    def snapshot(self, prices: dict[str, float]) -> dict:
        return {
            "mode": "paper",
            "cash": round(self.cash, 2),
            "equity": round(self.equity(prices), 2),
            "positions": list(self.positions.values()),
            "order_count": len(self.orders),
        }


class TradingEngine:
    def __init__(self, data_dir: Path | None = None, seed: int = 7, market_mode: str = "synthetic"):
        self.lock = threading.RLock()
        synthetic = SyntheticMarket(seed)
        if market_mode == "real":
            from .real_market import RealMarket
            self.market = RealMarket(synthetic)
        else:
            self.market = synthetic
        self.market_mode = market_mode
        self.broker = PaperBroker((data_dir or Path("data")) / "paper_ledger.jsonl")
        self.signals: dict[str, dict] = {}
        self.agent_decisions: dict[str, dict] = {}
        self.agent_history: list[dict] = []
        self.backtest_cache: dict[str, tuple[str, dict]] = {}
        self._running = False
        self._thread: threading.Thread | None = None
        self.tick_all(execute=True)

    def tick(self, symbol: str, execute: bool = True) -> dict:
        symbol = normalize_symbol(symbol)
        self.market.advance(symbol)
        market_candles = self.market.candles(symbol, 64)
        market_status = self.market_status(symbol)
        with self.lock:
            signal = analyze(symbol, market_candles)
            signal["market_data"] = market_status
            self.signals[symbol] = signal
            prices = {key: rows[-1].c for key, rows in self.market._candles.items() if rows}
            self.broker.mark(prices)
            portfolio = self.broker.snapshot(prices)
            decision = run_agent_team(signal, portfolio)
            decision["symbol"] = symbol
            self.agent_decisions[symbol] = decision
            self.agent_history.append(decision)
            del self.agent_history[:-100]
            if execute and decision["approved"]:
                self.broker.execute(signal)
            return signal

    def tick_all(self, execute: bool = True) -> None:
        for symbol in ("XAUUSD", "EURUSD", "GBPUSD", "US30"):
            self.tick(symbol, execute)

    def start(self, interval: float = 2.0) -> None:
        if self._running:
            return
        self._running = True

        def loop() -> None:
            while self._running:
                self.tick_all(execute=True)
                time.sleep(interval)

        self._thread = threading.Thread(target=loop, name="paper-engine", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)

    def signal(self, symbol: str) -> dict:
        symbol = normalize_symbol(symbol)
        with self.lock:
            signal = self.signals.get(symbol)
        if signal is None:
            self.tick(symbol)
        with self.lock:
            return dict(self.signals[symbol])

    def agent_decision(self, symbol: str) -> dict:
        symbol = normalize_symbol(symbol)
        with self.lock:
            decision = self.agent_decisions.get(symbol)
        if decision is None:
            self.tick(symbol, execute=False)
        with self.lock:
            return dict(self.agent_decisions[symbol])

    def recent_agent_decisions(self, limit: int = 20) -> list[dict]:
        with self.lock:
            return list(self.agent_history[-max(1, min(limit, 100)):])
    def candles(self, symbol: str, n: int) -> list[dict]:
        symbol = normalize_symbol(symbol)
        return [asdict(row) for row in self.market.candles(symbol, n)]

    def backtest(self, symbol: str) -> dict:
        from .backtest import run_backtest
        symbol = normalize_symbol(symbol)
        candles = self.market.candles(symbol, 480)
        market_status = self.market_status(symbol)
        cache_key = candles[-1].t if candles else ""
        with self.lock:
            cached = self.backtest_cache.get(symbol)
            if cached and cached[0] == cache_key:
                return cached[1]
        result = run_backtest(symbol, candles)
        result["market_data"] = market_status
        with self.lock:
            self.backtest_cache[symbol] = (cache_key, result)
        return result
    def market_status(self, symbol: str) -> dict:
        symbol = normalize_symbol(symbol)
        if hasattr(self.market, "status"):
            return self.market.status(symbol)
        rows = self.market.candles(symbol, 1)
        return {
            "symbol": symbol,
            "mode": "synthetic",
            "source": "deterministic simulator",
            "fresh": False,
            "last_market_timestamp": rows[-1].t if rows else None,
        }
    def prices(self) -> dict[str, float]:
        with self.lock:
            return {symbol: rows[-1].c for symbol, rows in self.market._candles.items() if rows}

