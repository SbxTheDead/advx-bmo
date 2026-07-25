import unittest

from trading_backend.backtest import run_backtest
from trading_backend.engine import SyntheticMarket


class BacktestTests(unittest.TestCase):
    def test_backtest_returns_equity_drawdown_and_metrics(self):
        market = SyntheticMarket(seed=19)
        for _ in range(220):
            market.advance("XAUUSD")
        result = run_backtest("XAUUSD", market.candles("XAUUSD", 256))
        self.assertEqual(result["symbol"], "XAUUSD")
        self.assertGreater(len(result["equity_curve"]), 100)
        self.assertIn("total_return_pct", result)
        self.assertGreaterEqual(result["max_drawdown_pct"], 0)
        self.assertEqual(result["trades"], result["wins"] + result["losses"])

    def test_backtest_rejects_short_history(self):
        market = SyntheticMarket(seed=20)
        with self.assertRaises(ValueError):
            run_backtest("EURUSD", market.candles("EURUSD", 50))


if __name__ == "__main__":
    unittest.main()
