import unittest

from trading_backend.agents import run_agent_team


class AgentTeamTests(unittest.TestCase):
    def signal(self, direction="long", confidence=0.72, rsi=55, adx=27):
        return {
            "symbol": "XAUUSD",
            "direction": direction,
            "summary": "trend test",
            "confidence": confidence,
            "entry": 100,
            "stop_loss": 98,
            "take_profits": [103],
            "invalidation_reason": "",
            "indicators": {
                "rsi14": rsi,
                "macd_hist": 1.2,
                "adx14": adx,
                "atr14": 2,
                "support": 95,
                "resistance": 105,
            },
        }

    def test_agents_approve_healthy_paper_trade(self):
        result = run_agent_team(self.signal(), {"positions": []})
        self.assertTrue(result["approved"])
        self.assertEqual(result["decision"], "long")
        self.assertEqual(len(result["agents"]), 4)

    def test_risk_agent_blocks_flat_low_confidence_signal(self):
        result = run_agent_team(self.signal("flat", 0.5, 77, 18), {"positions": []})
        self.assertFalse(result["approved"])
        self.assertEqual(result["decision"], "wait")
        self.assertEqual(result["agents"][2]["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
