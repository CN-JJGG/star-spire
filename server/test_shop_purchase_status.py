"""Exercise shop quote status with the installed journey runtime rules."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
sys.path[:0] = [str(RUNTIME), str(RUNTIME / "Runtime" / "Archipelago")]

from shop import Shop
from slay_battle_supplies import claim
from slay_expedition import grant, records


class ShopPurchaseStatusTest(unittest.TestCase):
    technology = "Progressive Terran Infantry Armor"

    def setUp(self):
        # Importing the runtime installs rules globally. Leave test discovery side-effect free.
        from worlds.sc2 import slay_the_starcraft as rules
        self.rules = rules
        self.ctx = SimpleNamespace(
            slay_config=rules._normalize_config(dict(
                enabled=True, game_mode="expedition", commander_mode=True,
                commander_id="raynor", races=["terran"], run_seed=8,
                starting_credits=10000, nodes={1: dict(mission_name="Test", race="terran")},
            )),
            slay_state_loaded=True, slay_checkpoint_preview=True,
            items_received=[], completed={1}, finished_game=False,
        )
        self.ctx.is_mission_completed = self.ctx.completed.__contains__
        rules.state(self.ctx)["chosen"] = [1]
        records(rules, self.ctx)["battle_supplies"] = {"claimed": [], "offers": {}}
        grant(rules, self.ctx, ["Marine"])
        # Pin the reward card. Claim, grant, restock and quoting run unmocked.
        with (patch("slay_battle_supplies.offers", return_value={"items": [self.technology]}),
              patch("slay_expedition.reward_pool", return_value=[self.technology])):
            self.assertTrue(claim(rules, self.ctx, 1, self.technology))
        self.shop = Shop(rules, self.ctx)

    def row(self, name):
        return next(row for row in self.shop.snapshot()["rows"] if row["itemId"] == name)

    def test_victory_reward_gives_ownership_without_a_shop_purchase(self):
        state = self.rules.state(self.ctx)
        self.assertEqual(self.rules._logic_owned_item_counts(self.ctx)[self.technology], 1)
        self.assertEqual(state["shop_cycle_purchases"], {})
        self.assertEqual(state["spent"], 0)
        offer = self.row(self.technology)
        self.assertIs(offer["bought"], False)
        self.assertTrue(offer["eligible"])

    def test_only_a_successful_buy_marks_the_current_offer(self):
        offer = self.row(self.technology)
        self.assertFalse(self.shop.buy("invalid-token")[0])
        self.assertTrue(self.shop.buy(offer["token"])[0])
        self.assertFalse(self.shop.buy(offer["token"])[0])
        state = self.rules.state(self.ctx)
        self.assertEqual(state["spent"], offer["price"])
        self.assertEqual(state["shop_cycle_purchases"], {self.technology: 1})
        # Opening a new shop instance on the same saved state keeps the receipt.
        self.ctx.slay_state = self.rules._sanitize_state(state)
        self.shop = Shop(self.rules, self.ctx)
        purchased = self.row(self.technology)
        self.assertIs(purchased["bought"], True)
        self.assertFalse(purchased["eligible"])

    def test_reroll_requotes_a_repeatable_consumable_without_purchase_status(self):
        # Seed 8 offers this consumable on both sides of the first reroll.
        # （战术补给上线后药剂目录换成 combat_20 / tactical_*，旧 id combat_19_2 已不在池里。）
        name = "potion::combat_20"
        offer = self.row(name)
        self.assertTrue(self.shop.buy(offer["token"])[0])
        frame = self.shop.snapshot()
        self.assertIs(next(row for row in frame["rows"] if row["itemId"] == name)["bought"], True)
        self.assertTrue(self.shop.refresh(frame["refreshToken"])[0])
        fresh = self.row(name)
        self.assertIs(fresh["bought"], False)
        self.assertTrue(fresh["eligible"])


if __name__ == "__main__":
    unittest.main()
