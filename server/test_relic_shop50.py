"""Exercise the desktop market against an isolated journey, including live quotes."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

import test_save_durability  # Configure the portable runtime without installing packages.
from shop import Shop
from slay_adventure_gear import gear, gear_price
from slay_consumable_actions import discard_owned, owned_selection
from slay_expedition import grant, records
import slay_relic_shop50 as market


class RelicShopTest(unittest.TestCase):
    def start(self, *keys, commander="raynor", nightmare=False):
        from worlds.sc2 import slay_the_starcraft as s
        race = "terran" if commander == "raynor" else "zerg"
        c = SimpleNamespace(
            slay_config=s._normalize_config(dict(
                enabled=True, game_mode="expedition", commander_mode=True,
                commander_id=commander, races=[race], run_seed=8,
                starting_credits=10000, nightmare=nightmare,
                nodes={1: dict(mission_name="Test", race=race)})),
            slay_state_loaded=True, slay_checkpoint_preview=True,
            items_received=[], completed=set(), finished_game=False,
        )
        c.is_mission_completed = c.completed.__contains__
        if commander == "raynor":
            grant(s, c, ["Marine"])
        gear(s, c)["relics"].extend(keys)
        return s, c, Shop(s, c)

    def test_cashbag_exact_threshold_and_real_reentry(self):
        s, c, shop = self.start("spire_01", "spire_03")
        for remain, refund in ((100, 0), (99, 45), (15, 45), (10, 0)):
            row = next(r for r in shop.snapshot()["rows"] if r["category"] == "technology" and r["eligible"])
            s.state(c)["spent"] += s.credits(c) - row["price"] - remain
            self.assertTrue(shop.buy(row["token"])[0])
            self.assertFalse(shop.buy(row["token"])[0])
            self.assertEqual(s.credits(c), remain + refund)
        self.assertEqual(market.progress(s, c, "spire_01"), 2)
        self.assertEqual(shop.snapshot()["credits"], 10)
        market.enter(s, c)
        market.enter(s, c)
        self.assertEqual(s.credits(c), 90)
        s.state(c)["chosen"] = [1]
        self.assertEqual(market.progress(s, c, "spire_01"), 0)
        market.enter(s, c)
        self.assertEqual(s.credits(c), 170)

    def test_pawn_ticket_only_consumes_real_support(self):
        s, c, _ = self.start("spire_05")
        g = gear(s, c)
        g["support"] = ["combat_20"] * 3
        # An old save migrates retired materials out of the active inventory.
        g["potions"] = ["bonus_minerals"]
        material, _ = owned_selection(s, c, "potion::bonus_minerals", storage="potions")
        self.assertFalse(discard_owned(s, c, material)[0])
        self.assertEqual(s.credits(c), 10000)
        for expected in (10100, 10200, 10200):
            token, _ = owned_selection(s, c, "potion::combat_20")
            self.assertTrue(discard_owned(s, c, token)[0])
            self.assertFalse(discard_owned(s, c, token)[0])
            self.assertEqual(s.credits(c), expected)

    def test_promo_uses_visible_stock_persists_and_redeems_only_once(self):
        for commander in ("raynor", "dehaka", "abathur"):
            with self.subTest(commander=commander):
                s, c, shop = self.start("spire_04", "spire_10", "spire_11", commander=commander, nightmare=True)
                rows = shop.snapshot()["rows"]
                offers = records(s, c)["spire_market"]["offers"]
                row = next(r for r in rows if r["itemId"] == offers["tag"])
                price = row["price"]
                self.assertEqual(price, min(r["price"] for r in rows if r["eligible"]))
                self.assertEqual(price, s.price_for_item(row["itemId"], c))
                relics = [r for r in rows if r["category"] == "relic"]
                self.assertEqual(len(relics), 5)
                for relic in relics:
                    self.assertEqual(relic["price"], gear_price(s, relic["itemId"], c) * 3 // 4)
                c.slay_state = s._sanitize_state(s.state(c))
                shop = Shop(s, c)
                row = next(r for r in shop.snapshot()["rows"] if r["itemId"] == offers["tag"])
                self.assertEqual(row["price"], price)
                self.assertTrue(shop.buy(row["token"])[0])
                self.assertEqual(s.credits(c), 10000 - price + 50)
                self.assertEqual(market.lamp_minerals(s, c), 130)
                shop.snapshot()
                self.assertNotIn("tag", records(s, c)["spire_market"]["offers"])

    def test_free_refresh_and_wax_stacking_with_tag(self):
        s, c, shop = self.start("spire_04", "spire_08", "spire_10", "old_ticket")
        frame = shop.snapshot()
        self.assertEqual(frame["refreshPrice"], 0)
        self.assertFalse(market.refreshed(s, c))
        self.assertTrue(shop.refresh(frame["refreshToken"])[0])
        self.assertTrue(market.refreshed(s, c))
        self.assertEqual(s.credits(c), 10000)
        rows = shop.snapshot()["rows"]
        offers = records(s, c)["spire_market"]["offers"]
        self.assertIn("wax", offers)
        row = next(r for r in rows if r["itemId"] == offers["wax"])
        raw = deepcopy(c)
        records(s, raw)["spire_market"]["offers"] = {}
        expected = (s.price_for_item(row["itemId"], raw) * 7 + 19) // 20
        if offers["tag"] == row["itemId"]:
            expected = expected // 2
        self.assertEqual(row["price"], expected)
        self.assertTrue(shop.buy(row["token"])[0])
        self.assertEqual(market.lamp_minerals(s, c), 130)
        self.assertEqual(s.credits(c), 10000 - expected + 50)
        market.settle_lamp(s, c)
        self.assertFalse(market.refreshed(s, c))
        self.assertEqual(market.lamp_minerals(s, c), 0)

    def test_gear_counts_actual_spend_since_pickup_and_evolves_once(self):
        s, c, shop = self.start()
        self.assertTrue(shop.refresh(shop.snapshot()["refreshToken"])[0])
        shop.snapshot()
        gear(s, c)["stock"]["relics"][0] = "relic::spire_45"
        offer = next(r for r in shop.snapshot()["rows"] if r["itemId"] == "relic::spire_45")
        self.assertTrue(shop.buy(offer["token"])[0])
        self.assertIn("spire_45", gear(s, c)["relics"])
        self.assertEqual(market.progress(s, c, "spire_45"), 0)
        for expected in (400, 1000):
            token = shop.snapshot()["refreshToken"]
            self.assertTrue(shop.refresh(token)[0])
            self.assertFalse(shop.refresh(token)[0])
            self.assertEqual(market.progress(s, c, "spire_45"), expected)
        self.assertNotIn("spire_45", gear(s, c)["relics"])
        self.assertEqual(gear(s, c)["relics"].count("spire_45_plus"), 1)

    def test_promo_bonuses_stack_then_settle_once_with_copper_tally(self):
        from slay_adventure_shop import record_victory
        from slay_relic_expansion import field_command
        for refresh in (False, True):
            with self.subTest(free_refresh=refresh):
                s, c, shop = self.start("spire_04", "spire_06", "spire_08", "spire_10", "old_ticket")
                for kind in (("tag", "wax") if refresh else ("tag",)):
                    if kind == "wax":
                        self.assertTrue(shop.refresh(shop.snapshot()["refreshToken"])[0])
                    rows = shop.snapshot()["rows"]
                    name = records(s, c)["spire_market"]["offers"][kind]
                    row = next(r for r in rows if r["itemId"] == name)
                    self.assertTrue(shop.buy(row["token"])[0])
                expected_minerals = 260 if refresh else 130
                self.assertEqual(market.lamp_minerals(s, c), expected_minerals)
                command = field_command(s, c, 1, set(gear(s, c)["relics"]), freeze=True)
                self.assertEqual(int(command.split()[2]), expected_minerals)
                before = s.credits(c)
                for _ in range(2):
                    record_victory(s, c, 1, played=False, developer_victory=True)
                self.assertEqual(s.credits(c) - before, 0 if refresh else 65)
                self.assertEqual(market.lamp_minerals(s, c), 0)
                self.assertFalse(market.refreshed(s, c))


if __name__ == "__main__":
    unittest.main()
