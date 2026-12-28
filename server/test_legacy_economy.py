"""Existing economy relics, with real shop/roster rules in disposable runs."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import test_relic_shop50 as fixture
from slay_adventure_gear import gear, add_gear
from slay_adventure_shop import economy
from slay_gear_rules import mechanics, rule_text, income
from slay_relic_expansion import data, on_event_resolved, prepare, acquired
from slay_meta_tech import shop_slots
from slay_mengsk_statecraft import credit_floor
from slay_unit_removal import price
import slay_initial_relics as initial
import slay_dehaka_genetics as genetics


def start(*keys, **options):
    return fixture.RelicShopTest().start(*keys, **options)


class LegacyEconomy(TestCase):
    def test_dividends_and_conch(self):
        keys = ("consortium_seal", "salvage_license", "amethyst_eggplant", "gold_medal")
        factor, bonus = income([dict(mechanics=mechanics(k)) for k in keys])
        self.assertAlmostEqual(factor, 1.25 * 1.2 * 1.3)
        self.assertEqual(bonus, 200)
        self.assertEqual(rule_text("initial_roaring_conch").count("650"), 2)
        script = Path(initial.__file__).with_name("APRogue.galaxy").read_text(encoding="utf8")
        bonus = script.split("&& !g_aprgInitialConchBonusGiven) {", 1)[1].split("}", 1)[0]
        self.assertEqual(bonus.count("c_playerPropOperAdd, 650)"), 2)

    def test_wallet_and_pearls(self):
        s,c,_ = start("iou_note","scissors")
        self.assertEqual(credit_floor(s,c), -400)
        self.assertEqual(price(s,c), 250)
        initial.acquired(s,c,"initial_golden_pearl")
        self.assertEqual(s.credits(c), 15000)
        initial.acquired(s,c,"initial_cursed_pearl")
        self.assertEqual(s.credits(c), 16250)
        acquired(s,c,"mirror")
        self.assertEqual(s.credits(c), 16450)

    def test_old_ticket_stacks_and_migrates(self):
        for held, used, fees in (((), False, [0,0,250]), ((), True, [0,250]),
                                (("membership_card",), 0, [0,0,0])):
            s,c,shop = start("old_ticket", *held)
            economy(s,c)["old_ticket_used"] = used
            for expected in fees:
                view = shop.snapshot()
                self.assertEqual(view["refreshPrice"], expected)
                self.assertTrue(shop.refresh(view["refreshToken"])[0])
            self.assertEqual(s.credits(c), 10000 - sum(fees))
            self.assertEqual(economy(s,c)["old_ticket_used"], 2)

    def test_more_slots_and_overflow_in_both_modes(self):
        for mode in (False, True):
            s,c,_ = start("supply_manifest", nightmare=mode)
            slots = shop_slots(s,c,0)
            gear(s,c)["relics"].append("order_form")
            self.assertEqual(shop_slots(s,c,0), slots + 2)
            inventory = gear(s,c)["support"]
            inventory.extend(["combat_1"] * 6)
            self.assertTrue(add_gear(s,c,"potion::combat_1"))
            self.assertEqual(s.credits(c), 10080)
            self.assertEqual(len(inventory), 6)

    def test_module_grant_pays_on_success(self):
        s,c,_ = start("thick_scale",commander="dehaka")
        for kind in ("gene","organ"):
            key = next(k for k,m in genetics.module_rows().items() if m["kind"]==kind)
            self.assertTrue(genetics.acquire(s,c,key,"checkpoint")[0])
        self.assertFalse(genetics.acquire(s,c,"not-a-module","checkpoint")[0])
        self.assertEqual(s.credits(c), 10120)

    def test_cache_pays_only_for_a_successful_relic_claim(self):
        from supply_cache import claim
        s,c,_ = start("red_inkpad")
        with patch.object(s,"can_launch",return_value=True), patch.object(s,"node",return_value={"room_type":"chest"}), \
             patch("slay_adventure_gear.supply_offers",return_value={"offers":["relic::spire_02"]}), \
             patch("slay_expedition.complete_room"):
            self.assertTrue(claim(s,c,1,"relic::spire_02"))
            self.assertFalse(claim(s,c,1,"relic::spire_02"))
        self.assertEqual(s.credits(c),10125)
        self.assertEqual(data(s,c)["red_inkpad_minerals"],200)

    def test_event_and_battle_resources_freeze_once(self):
        keys = ("signpost","red_inkpad","abacus_bead","bone_shard")
        s,c,_ = start(*keys)
        rooms = s.state(c).setdefault("rooms", {})
        on_event_resolved(s,c,1,{},dict(items=["relic::old_key","relic::mirror"]),rooms)
        self.assertEqual(s.credits(c), 10350)
        data(s,c)["bone_shard_minerals"]=500
        snapshot = dict(sources=[{"name":"relic::"+k,"mechanics":mechanics(k),"effects":[]} for k in keys], expansion_tech=[])
        with patch("slay_gear_rules.mission_snapshot", return_value=snapshot):
            for _ in range(2):
                prepare(s,c,1)
                self.assertEqual(snapshot["relic4_bonus_minerals"], 1400)
                self.assertEqual(snapshot["relic4_bonus_vespene"], 200)
                self.assertEqual(data(s,c)["red_inkpad_minerals"], 0)
