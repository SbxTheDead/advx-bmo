from __future__ import annotations

import argparse
import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .engine import SYMBOLS, TradingEngine


class TradingAPI(BaseHTTPRequestHandler):
    engine: TradingEngine
    api_token = os.getenv("PANDA_API_TOKEN", "")

    def _json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        if not self.api_token or self.path.startswith("/health"):
            return True
        return self.headers.get("Authorization") == f"Bearer {self.api_token}"

    def _static(self, relative: str) -> None:
        root = Path(__file__).with_name("static").resolve()
        target = (root / relative).resolve()
        if root not in target.parents or not target.is_file():
            self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            return
        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self) -> None:
        if not self._authorized():
            self._json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
            return
        parsed = urlparse(self.path)
        if parsed.path in {"/signal", "/analysis", "/candles", "/portfolio", "/orders"} and "text/html" in self.headers.get("Accept", ""):
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", "/")
            self.end_headers()
            return
        query = parse_qs(parsed.query)
        try:
            if parsed.path == "/":
                self._static("index.html")
            elif parsed.path.startswith("/static/"):
                self._static(parsed.path.removeprefix("/static/"))
            elif parsed.path == "/health":
                self._json({"ok": True, "service": "panda-paper-trader", "mode": "paper"})
            elif parsed.path == "/market/status":
                symbol = query.get("symbol", ["XAUUSD"])[0]
                self._json(self.engine.market_status(symbol))
            elif parsed.path == "/symbols":
                self._json({"symbols": ["XAUUSD", "EURUSD", "GBPUSD", "US30"]})
            elif parsed.path in {"/signal", "/analysis"}:
                symbol = query.get("symbol", ["XAUUSD"])[0]
                self._json(self.engine.signal(symbol))
            elif parsed.path == "/candles":
                symbol = query.get("symbol", ["XAUUSD"])[0]
                n = int(query.get("n", ["48"])[0])
                self._json({"symbol": symbol.upper(), "tf": query.get("tf", ["15min"])[0], "c": self.engine.candles(symbol, n)})
            elif parsed.path == "/backtest":
                symbol = query.get("symbol", ["XAUUSD"])[0]
                self._json(self.engine.backtest(symbol))
            elif parsed.path == "/agent/decision":
                symbol = query.get("symbol", ["XAUUSD"])[0]
                self._json(self.engine.agent_decision(symbol))
            elif parsed.path == "/agent/history":
                limit = int(query.get("limit", ["20"])[0])
                self._json({"decisions": self.engine.recent_agent_decisions(limit)})
            elif parsed.path == "/portfolio":
                self._json(self.engine.broker.snapshot(self.engine.prices()))
            elif parsed.path == "/orders":
                self._json({"mode": "paper", "orders": self.engine.broker.orders[-100:]})
            else:
                self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        except (ValueError, KeyError) as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def do_POST(self) -> None:
        if not self._authorized():
            self._json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
            return
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            if parsed.path == "/paper/tick":
                symbol = payload.get("symbol", "XAUUSD")
                count = max(1, min(int(payload.get("count", 1)), 200))
                signal = None
                for _ in range(count):
                    signal = self.engine.tick(symbol, execute=True)
                self._json({"signal": signal, "portfolio": self.engine.broker.snapshot(self.engine.prices())})
            elif parsed.path == "/paper/reset":
                self.engine.broker.reset()
                self._json({"ok": True, "portfolio": self.engine.broker.snapshot(self.engine.prices())})
            else:
                self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def log_message(self, message: str, *args: object) -> None:
        print(f"[panda-api] {self.address_string()} {message % args}")


def serve(host: str, port: int, data_dir: Path, interval: float, market_mode: str) -> None:
    engine = TradingEngine(data_dir, market_mode=market_mode)
    engine.start(interval)
    TradingAPI.engine = engine
    server = ThreadingHTTPServer((host, port), TradingAPI)
    print(f"PandaAI paper trader listening on http://{host}:{port} (paper mode)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        engine.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="PandaAI paper-trading API")
    parser.add_argument("--host", default=os.getenv("PANDA_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PANDA_PORT", "8100")))
    parser.add_argument("--data-dir", type=Path, default=Path(os.getenv("PANDA_DATA_DIR", "data")))
    parser.add_argument("--interval", type=float, default=float(os.getenv("PANDA_TICK_SECONDS", "2")))
    parser.add_argument("--market-mode", choices=("real", "synthetic"), default=os.getenv("PANDA_MARKET_MODE", "real"))
    args = parser.parse_args()
    serve(args.host, args.port, args.data_dir, args.interval, args.market_mode)


if __name__ == "__main__":
    main()

