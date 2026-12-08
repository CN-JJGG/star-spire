"""Regression tests for warming persistent shop stock without exposing quotes."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
sys.path[:0] = [str(RUNTIME), str(RUNTIME / "Runtime" / "Archipelago")]
from shop import Shop


class InitialShopStockTest(unittest.TestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(slay_state={"shop_stock": []})
        self.rules = Mock()
        self.rules.state.side_effect = lambda ctx: ctx.slay_state
        self.shop = Shop(self.rules, self.ctx)

    def test_warmup_generates_only_persistent_stock(self):
        def sections(ctx):
            ctx.slay_state["shop_stock"] = ["example"]
            return [("Technology", ["example"])]
        self.rules.shop_sections.side_effect = sections
        with patch("shop.rewards_pending", return_value=False):
            self.assertTrue(self.shop.prepare_initial_stock())
        self.rules.shop_sections.assert_called_once_with(self.ctx)
        self.assertEqual(self.ctx.slay_state["shop_stock"], ["example"])
        self.rules.shop_render_states.assert_not_called()
        self.assertEqual(self.shop.quotes, {})
        self.assertFalse(hasattr(self.shop, "refresh_token"))
        self.assertFalse(hasattr(self.shop, "services"))

    def test_pending_rewards_defer_warmup(self):
        with patch("shop.rewards_pending", return_value=True):
            self.assertFalse(self.shop.prepare_initial_stock())
        self.rules.shop_sections.assert_not_called()
        self.rules._persist_state.assert_not_called()

    def test_generation_failure_rolls_back_and_does_not_interrupt_route(self):
        def invalid_sections(ctx):
            ctx.slay_state["shop_stock"] = ["partially generated"]
            raise RuntimeError("generation failed")
        self.rules.shop_sections.side_effect = invalid_sections
        with patch("shop.rewards_pending", return_value=False), self.assertLogs(level="ERROR"):
            self.assertTrue(self.shop.prepare_initial_stock())
        self.assertEqual(self.ctx.slay_state, {"shop_stock": []})
        self.rules._persist_state.assert_not_called()
        self.assertEqual(self.shop.quotes, {})


if __name__ == "__main__":
    unittest.main()
