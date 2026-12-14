"""Regression tests for warming persistent shop stock without exposing quotes."""
from copy import deepcopy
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

    def test_tactical_supplies_can_render_in_both_shop_languages(self):
        from slay_adventure_gear import effect_description
        from slay_tactical_supplies import gear_entries

        for effect, row in gear_entries():
            for index, locale in enumerate(("enUS", "zhCN")):
                with self.subTest(effect=effect, locale=locale), patch(
                    "slay_adventure_gear.lang", side_effect=lambda *text: text[index]
                ):
                    rendered = effect_description(self.rules, "potion::" + effect)
                    self.assertEqual(rendered, row["description"][locale])


    def test_tactical_support_shop_filters_races_and_commander(self):
        from slay_adventure_gear import available_catalog, gear_race_allowed
        from slay_tactical_supplies import gear_entries

        for races, commander, expected in (
            (["terran"], None, {"terran"}),
            (["zerg"], None, {"zerg"}),
            (["protoss"], None, {"protoss"}),
            (["terran", "zerg"], None, {"terran", "zerg"}),
            (["terran", "zerg", "protoss"], "kerrigan", {"zerg"}),
            (["terran", "zerg", "protoss"], "mengsk", {"terran"}),
            (["terran", "zerg", "protoss"], "artanis", {"protoss"}),
            (["terran", "zerg"], "stukov", {"terran", "zerg"}),
        ):
            ctx = SimpleNamespace(slay_config={
                "game_mode": "adventure" if commander else "standard",
                "commander_mode": bool(commander), "commander_id": commander,
                "enable_potions": True, "races": races,
            })
            offers = available_catalog(ctx, "potion")
            for effect, row in gear_entries():
                allowed = bool(expected.intersection(row["relic_races"]))
                with self.subTest(races=races, commander=commander, effect=effect):
                    self.assertEqual(effect in offers, allowed)
                    self.assertEqual(gear_race_allowed(ctx, row["native_consumable"]), allowed)

    def test_incompatible_saved_support_stays_owned_but_is_not_sent_to_battle(self):
        from slay_battle_potions import native_slots

        self.ctx.slay_config = {"enable_potions": True, "races": ["terran"]}
        self.rules.POTION_CAPACITY = 6
        data = {
            "support": ["tactical_2821", "tactical_2801"],
            "combat_slots": [{"effect": "tactical_2821", "serial": 9}],
        }
        with patch("slay_adventure_gear.gear", return_value=data):
            slots = native_slots(self.rules, self.ctx)
            self.assertEqual([slot["id"] for slot in slots], ["slay_potion::2801"])
            self.assertIn("tactical_2821", data["support"])
            self.ctx.slay_config["races"] = ["zerg"]
            self.assertEqual(native_slots(self.rules, self.ctx), [{"id": "slay_potion::2821", "serial": 9}])


class ShopPurchaseStockTest(unittest.TestCase):
    def setUp(self):
        from worlds.sc2 import slay_the_starcraft as rules

        self.rules = rules
        self.ctx = SimpleNamespace(
            slay_config={"enabled": True, "game_mode": "expedition", "races": ["terran"],
                         "enable_potions": True, "enable_relics": True, "run_seed": 0},
            slay_state=deepcopy(rules.DEFAULT_STATE), slay_state_loaded=True,
            checked_locations=set(), locations_checked=set(), items_received=[],
            location_ids=set(), mission_id_to_location_ids={}, is_mission_completed=lambda _mid: False,
        )
        for name, value in (("credits", 9000), ("victory_count", 0),
                            ("_persist_state", True), ("_request_live_item_refresh", None)):
            self.enterContext(patch.object(rules, name, return_value=value))
        self.shop = Shop(rules, self.ctx)

    def test_shop_password_adds_only_its_new_technology_slot(self):
        from slay_meta_tech import SHOP_CODE

        def research_offers():
            return {row["itemId"]: row for row in self.shop.snapshot()["rows"]
                    if row["category"] == "technology"}

        before = research_offers()
        self.assertTrue(self.shop.buy(before[SHOP_CODE]["token"])[0])
        after = research_offers()
        self.assertLessEqual(before.keys(), after.keys())
        self.assertEqual(len(after.keys() - before.keys()), 1)
        self.assertFalse(after[SHOP_CODE]["eligible"])
        self.assertFalse(self.shop.buy(after[SHOP_CODE]["token"])[0])

    def test_support_sells_once_and_explicit_refresh_clears_sold_offers(self):
        from slay_adventure_gear import stock

        before = self.shop.snapshot()
        offer = next(row for row in before["rows"] if row["category"] == "consumable")
        self.assertTrue(self.shop.buy(offer["token"])[0])
        # Recreate the launcher shop from the same saved stock and purchase record.
        self.ctx.slay_state = deepcopy(self.ctx.slay_state)
        self.shop = Shop(self.rules, self.ctx)
        after = self.shop.snapshot()
        second = next(row for row in after["rows"] if row["itemId"] == offer["itemId"])
        self.assertFalse(second["eligible"])
        self.assertFalse(self.shop.buy(second["token"])[0])
        self.assertEqual(self.ctx.slay_state["spent"], offer["price"])
        self.assertTrue(self.shop.refresh(after["refreshToken"])[0])
        self.assertFalse(stock(self.rules, self.ctx).get("sold"))

    def test_piggy_bank_tracks_spending_without_refilling_technology(self):
        from slay_adventure_gear import gear
        from slay_relic_expansion import data

        self.ctx.slay_config["run_seed"] = 198
        gear(self.rules, self.ctx)["relics"].append("piggy_bank")
        ledger = data(self.rules, self.ctx)
        ledger["piggy_bank_last_spent"] = 0
        before = {row["itemId"]: row for row in self.shop.snapshot()["rows"]
                  if row["category"] == "technology"}
        stock = list(self.ctx.slay_state["shop_stock"])
        offer = before["Worker Thrusters"]
        self.assertTrue(self.shop.buy(offer["token"])[0])
        after = {row["itemId"] for row in self.shop.snapshot()["rows"]
                 if row["category"] == "technology"}
        self.assertEqual(after, before.keys() - {"Worker Thrusters"})
        self.assertEqual(self.ctx.slay_state["shop_stock"], stock)
        self.assertEqual(ledger["piggy_bank_last_spent"], offer["price"])


if __name__ == "__main__":
    unittest.main()
