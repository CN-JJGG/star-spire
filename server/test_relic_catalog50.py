"""Inventory, loot eligibility, purchases and both mission help paths."""
import copy
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
sys.path[:0] = [str(RUNTIME), str(RUNTIME / "Runtime" / "Archipelago")]
os.environ.setdefault("SKIP_REQUIREMENTS_UPDATE", "1")

from BattleUI import effects
from inventory import relic_progress
import slay_adventure_gear as gear
import slay_gear_rules as rules
from slay_item_quality import QUALITIES, grade
from slay_relic_catalog50 import EVOLUTIONS, relic_entries


class RelicCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Install the game's equipment adapters before isolating individual calls.
        from worlds.sc2 import slay_the_starcraft
        cls.live_rules = slay_the_starcraft

    def setUp(self):
        self.new = relic_entries()
        self.ctx = SimpleNamespace(slay_config={"game_mode": "expedition", "enable_relics": True,
                                                 "enable_potions": True})
        self.s = Mock()
        self.s.endless_mode.return_value = False
        self.s.node.return_value = {"mission_name": "Test"}
        self.s._test_override_for_mission.return_value = {"clear": False, "effects": []}
        self.s._effective_mutations.return_value = []
        self.s._effective_blessings.return_value = []
        self.s._permanent_boon_effects.return_value = []
        self.s.BLESSING_SEVERITY = {}
        self.bag = dict(support=[], potions=[], pending=[], relics=[], stock={}, bought={}, capacity=5)
        self.journey = {"gear": self.bag}
        self.state = {"rooms": {"expedition": self.journey}, "spent": 0}
        self.s.state.return_value = self.state

    def test_regular_and_nightmare_pools(self):
        base = {f"spire_{i:02}" for i in range(1, 51)}
        self.assertEqual(set(self.new), base | set(EVOLUTIONS.values()))
        self.assertEqual("".join(str(self.new[k]["quality"]) for k in sorted(base)),
                         "111222233344" "1112223344" "1111222334" "1112223334" "11223344")
        for nightmare in (False, True):
            self.ctx.slay_config["nightmare"] = nightmare
            self.assertEqual(set(gear.available_catalog(self.ctx, "relic")) & self.new.keys(), base)
        for allowed in (gear.shop_relic_allowed, gear.random_relic_allowed, gear.developer_relic_allowed):
            self.assertEqual({k for k in self.new if allowed(k)}, base)

    def test_names_icons_and_localization(self):
        catalog = gear.gear_catalog()
        old = [data for kind in ("potion", "relic") for key, data in catalog[kind].items()
               if key not in self.new]
        for locale in ("zhCN", "enUS"):
            names = {item["name"][locale] for item in self.new.values()}
            self.assertEqual(len(names), 52)
            self.assertTrue(names.isdisjoint(item["name"].get(locale) for item in old))
            with patch("slay_zhcn.LANGUAGE", locale):
                for key, entry in self.new.items():
                    name = gear.RELIC + key
                    self.assertEqual(gear.title(self.s, name), entry["name"][locale])
                    self.assertEqual(gear.effect_description(self.s, name), entry["description"][locale])
                    self.assertEqual(rules.rule_text(key), entry["description"][locale])
                for base, evolved in EVOLUTIONS.items():
                    self.assertIn(self.new[evolved]["name"][locale], rules.rule_text(base))
        self.assertEqual(catalog["relic"]["knee_pad"]["name"]["zhCN"], "护膝")
        self.assertEqual(self.new["spire_34"]["name"]["zhCN"], "防空衬板")
        self.assertEqual(len({v["icon"] for v in self.new.values()}), 52)
        for key, entry in self.new.items():
            name = gear.RELIC + key
            self.assertEqual(grade(self.s, name), entry["quality"])
            self.assertEqual(gear.icon_path(name).stem.split(".")[0], Path(entry["icon"]).stem)
            self.assertTrue(gear.icon_path(name).is_file())

    def test_evolved_forms_cannot_be_bought_or_awarded_directly(self):
        self.ctx.slay_config["developer_mode"] = True
        with patch.object(gear, "gear", return_value=self.bag), patch("slay_commanders.track_allowed", return_value=True):
            for base, evolved in EVOLUTIONS.items():
                for special in ({"allow_event": True}, {"developer_purchase": True}):
                    self.assertFalse(gear.add_gear(self.s, self.ctx, gear.RELIC + evolved, **special))
                self.bag["relics"].append(evolved)
                self.assertTrue(rules.owned_relic(self.s, self.ctx, base))
                self.assertTrue(rules.owned_relic(self.s, self.ctx, base, direct_only=True))
                self.assertFalse(gear.add_gear(self.s, self.ctx, gear.RELIC + base, developer_purchase=True))

    def test_legacy_relic_descriptions_remain_available(self):
        for key, item in gear.gear_catalog()["relic"].items():
            if key not in self.new and not item.get("disabled"):
                text = gear.effect_description(self.live_rules, gear.RELIC + key) or rules.rule_text(key)
                self.assertTrue(text.strip(), key)

    def test_cashbox_only_seals_the_post_payment_balance(self):
        self.s.credits.side_effect = lambda c: 1300 - self.state["spent"] + self.state["rooms"].get("credit_bonus", 0)
        with patch.object(gear, "gear", return_value=self.bag), patch("slay_commanders.track_allowed", return_value=True):
            self.assertTrue(gear._purchase_gear(self.s, self.ctx, "relic::spire_09", 1250))
            self.assertEqual(self.journey["spire_rewards"]["box_funds"], 50)
            self.assertEqual(self.s.credits(self.ctx), 0)
            self.assertFalse(gear._purchase_gear(self.s, self.ctx, "relic::spire_09", 1250))
            self.assertEqual(self.state["spent"], 1250)
            self.assertEqual(self.bag["stock"]["sold"], ["relic::spire_09"])

    def test_inventory_progress_is_read_only(self):
        self.journey.update(spire_rewards=dict(stamps=2, compass_nodes=3, box_battles=3, box_funds=380,
                                               lock_cooldown=1, scale_battles=3),
                            spire_market=dict(spent=710, lamp=2, floor=0, counters={"spire_05": 1}),
                            relic_expansion=dict(notepad=4, punches=7, field_spent=dict(notepad=3, punches=2)))
        self.bag.update(support=["a", "a", "b", "b", "a", "b", "ignored"],
                        relics=["spire_01", "spire_04", "spire_20", "spire_45"])
        before = copy.deepcopy(self.state)
        expected = {
            1: [(0, 2)], 2: [(2, 3)], 3: [(0, 1)], 4: [(0, 1)], 5: [(1, 2)],
            9: [(3, 4), (380, None)], 10: [(260, None)], 12: [(3, 4)], 13: [(1, 3), (130, None)],
            16: [(5, None), (1300, None), (650, None)], 17: [(2, 3)], 20: [(1, 4)],
            22: [(1, 2)], 45: [(710, 1000)], 46: [(3, 4)],
        }
        for index, pairs in expected.items():
            rows = relic_progress(self.s, self.ctx, f"spire_{index:02}")
            self.assertEqual([(r["current"], r["target"]) for r in rows], pairs)
        self.assertEqual(before, self.state)

    def test_help_text_and_packet_limits(self):
        self.bag["relics"] = list(self.new)
        self.ctx.slay_config["nightmare"] = True
        self.assertEqual([row["name"] for row in rules.sources(self.s, self.ctx, 1)],
                         [gear.RELIC + key for key in self.new])
        for locale in ("zhCN", "enUS"):
            with patch("slay_zhcn.LANGUAGE", locale):
                entries = rules.mission_help_entries(self.s, self.ctx, 1)[1:]
                _, rows, _ = effects.battle_rows(self.s, self.ctx, 1)
                self.assertEqual(len(entries), 52)
                self.assertEqual(len(rows), 52)
                for key, legacy, row in zip(self.new, entries, rows):
                    item = self.new[key]
                    self.assertIn(item["description"][locale], legacy["body"])
                    self.assertEqual(row["name"], item["name"][locale])
                    self.assertEqual(row["description"], item["description"][locale])
                    self.assertEqual(legacy["color"], QUALITIES[item["quality"]][2])
                    self.assertEqual(legacy["color"], row["color"])
                    self.assertIn(Path(item["icon"]).stem, row["native_icon"])
                    self.assertEqual(row["native_icon"], legacy["native_icon"])
                pages = list(effects.summary_pages([], rows))
                self.assertTrue(all(len(page.encode()) <= 3800 for _, page in pages))
                packets = effects.commands(self.s, self.ctx, 1, include_native=False)
                self.assertTrue(all(len(cmd.encode()) <= 220 for cmd in packets))
                legacy_packets = rules.mission_help_commands(self.s, self.ctx, 1, include_native=False)
                self.assertTrue(all(len(cmd.encode()) <= 220 for cmd in legacy_packets))
                prefix = "?SlayHelp summary "
                summary = "".join(cmd[len(prefix):] for cmd in packets if cmd.startswith(prefix))
                self.assertEqual(summary.count("<img "), 52)
                self.assertEqual(summary, "".join(body for _, body in pages))


if __name__ == "__main__":
    unittest.main()
