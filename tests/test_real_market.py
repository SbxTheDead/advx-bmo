import unittest
from unittest.mock import patch

from trading_backend.engine import SyntheticMarket
from trading_backend.real_market import RealMarket


class RealMarketTests(unittest.TestCase):
    def test_network_failure_is_explicitly_marked_as_fallback(self):
        market = RealMarket(SyntheticMarket(seed=2), refresh_seconds=60)
        with patch("trading_backend.real_market.urlopen", side_effect=OSError("offline")):
            candles = market.candles("XAUUSD", 48)
        self.assertEqual(len(candles), 48)
        self.assertEqual(market.status("XAUUSD")["mode"], "synthetic_fallback")
        self.assertFalse(market.status("XAUUSD")["fresh"])

    def test_symbol_aliases_are_supported(self):
        market = RealMarket(SyntheticMarket(seed=3), refresh_seconds=60)
        with patch("trading_backend.real_market.urlopen", side_effect=OSError("offline")):
            self.assertEqual(len(market.candles("GOLD", 12)), 12)


if __name__ == "__main__":
    unittest.main()
