import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from trading_backend.engine import TradingEngine
from trading_backend.server import TradingAPI, ThreadingHTTPServer


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine = TradingEngine(Path(self.temp.name), seed=11)

    def tearDown(self):
        self.engine.stop()
        self.temp.cleanup()

    def test_signal_contract_matches_firmware(self):
        signal = self.engine.signal("XAUUSD")
        self.assertIn(signal["direction"], {"long", "short", "flat"})
        self.assertIn("last_price", signal)
        self.assertIn("take_profits", signal)
        self.assertIn("indicators", signal)
        self.assertIn("rsi14", signal["indicators"])

    def test_paper_cycle_generates_auditable_orders(self):
        for _ in range(80):
            self.engine.tick("EURUSD", execute=True)
        self.assertGreater(len(self.engine.broker.orders), 0)
        ledger = Path(self.temp.name) / "paper_ledger.jsonl"
        self.assertTrue(ledger.exists())
        self.assertEqual(len(ledger.read_text(encoding="utf-8").splitlines()), len(self.engine.broker.orders))

    def test_risk_mode_is_always_paper(self):
        snapshot = self.engine.broker.snapshot(self.engine.prices())
        self.assertEqual(snapshot["mode"], "paper")
        self.assertGreater(snapshot["equity"], 0)


class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        TradingAPI.engine = TradingEngine(Path(cls.temp.name), seed=13)
        TradingAPI.api_token = ""
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), TradingAPI)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        TradingAPI.engine.stop()
        cls.temp.cleanup()

    def get_json(self, path):
        with urlopen(self.base + path, timeout=3) as response:
            return json.load(response)

    def test_health_signal_candles_and_portfolio(self):
        self.assertTrue(self.get_json("/health")["ok"])
        self.assertIn("direction", self.get_json("/signal?symbol=GBPUSD"))
        self.assertEqual(len(self.get_json("/candles?symbol=GBPUSD&n=12")["c"]), 12)
        self.assertEqual(self.get_json("/portfolio")["mode"], "paper")

    def test_tick_endpoint(self):
        request = Request(
            self.base + "/paper/tick",
            data=b'{"symbol":"US30","count":3}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=3) as response:
            payload = json.load(response)
        self.assertIn("signal", payload)
        self.assertEqual(payload["portfolio"]["mode"], "paper")


if __name__ == "__main__":
    unittest.main()

