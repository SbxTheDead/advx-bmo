from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen

from .engine import Candle, normalize_symbol


YAHOO_SYMBOLS = {
    "XAUUSD": "GC=F",
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "US30": "^DJI",
}
PROXY_INFO = {
    "XAUUSD": {"instrument": "Gold Futures", "is_proxy": True, "note": "GC=F is a gold futures proxy, not spot XAU/USD"},
    "EURUSD": {"instrument": "EUR/USD", "is_proxy": False, "note": "Yahoo Finance currency pair"},
    "GBPUSD": {"instrument": "GBP/USD", "is_proxy": False, "note": "Yahoo Finance currency pair"},
    "US30": {"instrument": "Dow Jones Industrial Average", "is_proxy": True, "note": "^DJI is a cash-index proxy, not a US30 CFD"},
}
class RealMarket:
    """Yahoo Finance chart provider with explicit synthetic fallback."""

    def __init__(self, fallback, refresh_seconds: int = 60):
        self.fallback = fallback
        self.refresh_seconds = refresh_seconds
        self._candles: dict[str, list[Candle]] = {}
        self._updated: dict[str, float] = {}
        self._status: dict[str, dict] = {}
        self._lock = threading.RLock()
        self._symbol_locks = {symbol: threading.Lock() for symbol in YAHOO_SYMBOLS}

    def advance(self, symbol: str, initial: float | None = None) -> Candle:
        del initial
        symbol = normalize_symbol(symbol)
        with self._lock:
            stale = time.time() - self._updated.get(symbol, 0) >= self.refresh_seconds
        if stale:
            with self._symbol_locks[symbol]:
                with self._lock:
                    stale = time.time() - self._updated.get(symbol, 0) >= self.refresh_seconds
                if stale:
                    self._refresh(symbol)
        with self._lock:
            rows = self._candles.get(symbol)
        if rows:
            return rows[-1]
        return self.fallback.advance(symbol)

    def candles(self, symbol: str, n: int = 48) -> list[Candle]:
        symbol = normalize_symbol(symbol)
        self.advance(symbol)
        with self._lock:
            rows = self._candles.get(symbol)
        if rows:
            return rows[-max(1, min(n, 480)) :]
        return self.fallback.candles(symbol, n)

    def status(self, symbol: str) -> dict:
        symbol = normalize_symbol(symbol)
        with self._lock:
            return dict(self._status.get(symbol) or {
                "symbol": symbol,
                "mode": "loading",
                "source": "Yahoo Finance chart",
                "fresh": False,
            })

    def _refresh(self, symbol: str) -> None:
        provider_symbol = YAHOO_SYMBOLS[symbol]
        url = (
            "https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{quote(provider_symbol, safe='')}?interval=15m&range=5d"
        )
        request = Request(url, headers={"User-Agent": "PandaAI-Trading/1.0"})
        try:
            with urlopen(request, timeout=12) as response:
                payload = json.load(response)
            result = payload["chart"]["result"][0]
            timestamps = result["timestamp"]
            quote_data = result["indicators"]["quote"][0]
            rows = []
            for index, timestamp in enumerate(timestamps):
                values = [
                    quote_data[name][index]
                    for name in ("open", "high", "low", "close")
                ]
                if any(value is None for value in values):
                    continue
                rows.append(Candle(
                    t=datetime.fromtimestamp(timestamp, timezone.utc).isoformat(),
                    o=round(float(values[0]), 5),
                    h=round(float(values[1]), 5),
                    l=round(float(values[2]), 5),
                    c=round(float(values[3]), 5),
                ))
            if len(rows) < 40:
                raise ValueError("real provider returned fewer than 40 valid candles")
            meta = result.get("meta", {})
            last_timestamp = timestamps[-1]
            age_seconds = max(0, int(time.time() - last_timestamp))
            self._candles[symbol] = rows
            self._updated[symbol] = time.time()
            self._status[symbol] = {
                "symbol": symbol,
                "provider_symbol": provider_symbol,
                **PROXY_INFO[symbol],
                "mode": "real",
                "source": "Yahoo Finance chart",
                "exchange": meta.get("exchangeName"),
                "currency": meta.get("currency"),
                "interval": "15m",
                "history_points": len(rows),
                "last_market_timestamp": rows[-1].t,
                "age_seconds": age_seconds,
                "fresh": age_seconds <= 3600,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as exc:
            fallback_rows = self.fallback.candles(symbol, 128)
            self._candles[symbol] = list(fallback_rows)
            self._updated[symbol] = time.time()
            self._status[symbol] = {
                "symbol": symbol,
                "provider_symbol": provider_symbol,
                **PROXY_INFO[symbol],
                "mode": "synthetic_fallback",
                "source": "deterministic fallback",
                "fresh": False,
                "error": str(exc),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
