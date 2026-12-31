"""End-to-end equipment snapshots, trigger packet contract and translation keys."""
from pathlib import Path
from collections import Counter
import re
from unittest.mock import patch
import xml.etree.ElementTree as ET

from test_victory_reward_optional import JourneyCase
import slay_adventure_gear as gear
import slay_gear_rules as rules
import slay_relic_expansion as expansion
from slay_relic_catalog50 import relic_entries


class FieldRelics(JourneyCase):
    async def asyncSetUp(self):
        self.s, self.c, _ = self.open_journey([], [])
        self.c.slay_config.update(game_mode="expedition", commander_mode=True, commander_id="raynor",
                                  run_seed=31, races=["terran"])
        self.enterContext(patch.object(self.s, "_persist_state", return_value=True))
        self.bag = gear.gear(self.s, self.c)

    async def test_separate_stacks_frozen_on_start(self):
        s, c = self.s, self.c
        self.bag["relics"] = ["spire_13", "spire_16", "spire_17"]
        self.bag["support"] = ["combat_5", "combat_4", "combat_3"]
        for _ in range(5):
            expansion.rerolled(s, c)
        expansion.punch_card(s, c)
        self.assertTrue(s.commit_mission(c, 1))
        packet = rules.mission_snapshot(s, c, 1)["field50"]
        self.assertEqual(packet.split()[2:4], ["650", "130"])
        self.assertEqual(packet.split()[1][16], "1")
        self.bag["support"].clear()
        expansion.rerolled(s, c)
        expansion.punch_card(s, c)
        self.assertIn(packet, expansion.native_commands(s, c, 1))
        expansion.settle50(s, c, 1)
        expansion.settle50(s, c, 1)
        next_battle = expansion.field_command(s, c, 2, set(self.bag["relics"])).split()
        self.assertEqual(next_battle[2:4], ["390", "130"])
        self.assertEqual(next_battle[1][16], "0")

    async def test_punch_card_cannot_farm_swaps(self):
        s, c = self.s, self.c
        self.bag["relics"] = ["spire_16"]
        a = {"host": {"heart": "h1"}}
        b = {"another": {"heart": "h1"}}
        for old, new in [({}, a), (a, {}), ({}, b), (b, {**a, **b})]:
            expansion.punch_card(s, c, old, new)
        self.assertEqual(expansion.data(s, c)["punches"], 2)

    async def test_payload_contract_and_specimen_sets(self):
        s, c = self.s, self.c
        self.bag["support"] = ["combat_4", "combat_4", "combat_5", "combat_4", "combat_5", "combat_5", "combat_3"]
        self.assertFalse(expansion.field_command(s, c, 1, {"spire_17"}))
        self.bag["support"][5] = "combat_3"
        keys = set(relic_entries())
        c.slay_config["nodes"]["1"]["high_risk"] = True
        packet = expansion.field_command(s, c, 1, keys).split()
        self.assertEqual(len(packet[1]), 50)
        expected = {15, 17, 18, 20, 21, *range(23, 47), 48, 49, 50}
        self.assertEqual({i for i, bit in enumerate(packet[1], 1) if bit == "1"}, expected)
        self.assertEqual(packet[-1], "4")
        self.assertEqual(expansion.specimen_sets(s, c, {"spire_01", "spire_02", "spire_05", "spire_20"}), 1)
        self.assertEqual(expansion.specimen_sets(s, c, {"spire_01", "spire_05", "spire_21"}), 0)
        self.assertEqual(expansion.field_command(s, c, 1, {"spire_45", "spire_46"}), "")

    async def test_native_tooltip_keys_and_ids(self):
        import slay_mapcache
        path = Path(slay_mapcache.__file__).parent
        root = ET.parse(path / "SpireEconomyBehaviorData.xml")
        entries = relic_entries()
        localized = {lang: dict(line.split("=", 1) for line in slay_mapcache._field_strings(lang).decode().splitlines()
                                  if "=" in line) for lang in ("zhCN", "enUS")}
        blobs = [b for b in root.findall("CBehaviorBuff") if b.get("id").startswith("SpireField")]
        self.assertGreater(len(blobs), 24)
        self.assertEqual(len(blobs), len({b.get("id") for b in blobs}))
        for buff in blobs:
            if buff.find("InfoFlags[@index='Hidden']") is not None:
                continue
            index = int(buff.get("id")[10:12])
            row = entries[f"spire_{index:02}" + ("_plus" if index in (45, 46) else "")]
            self.assertEqual(Path(row["icon"]).stem + ".dds", buff.find("InfoIcon").get("value").split(chr(92))[-1])
            for lang, strings in localized.items():
                for field, entry in [("Name", "name"), ("Tooltip", "description")]:
                    text = strings[buff.find(field).get("value")]
                    self.assertTrue(text and "Behavior/" not in text)
                    if field == "Name":
                        self.assertTrue(text.startswith("遗物：" if lang == "zhCN" else "Relic: "))
                        self.assertIn(row["name"][lang], text)
                    elif buff.get("id")[-2:].isdigit() and not buff.get("id").endswith(("Set1", "Set2", "Set3", "Set4")):
                        self.assertEqual(text, row[entry][lang].replace("\n", "<n/>"))

    async def test_native_economy_modifiers_and_payouts(self):
        import slay_mapcache
        path = Path(slay_mapcache.__file__).parent
        root = ET.parse(path / "SpireEconomyBehaviorData.xml")
        buffs = {b.get("id"): b.find("Modification") for b in root.findall("CBehaviorBuff")}
        for suffix, rate in {"17Work": 1.13, "18": 1.8, "27": 1.26,
                             "30Worker": 1.33, "45": 1.33}.items():
            mod = buffs["SpireField" + suffix]
            self.assertEqual({node.get("index"): float(node.get("value"))
                              for node in mod.findall("RateMultiplierArray")},
                             {"Progress": rate, "Queueable": rate}, suffix)
        self.assertEqual(buffs["SpireField23"].find("MoveSpeedMultiplier").get("value"), "1.27")
        self.assertEqual(buffs["SpireField25"].find("RateMultiplierArray").get("value"), "1.5")
        for lang in ("zhCN", "enUS"):
            tip = next(line for line in slay_mapcache._field_strings(lang).decode().splitlines()
                       if line.startswith("Behavior/Tooltip/SpireField17Work="))
            self.assertIn("13%", tip)
        script = (path / "SpireFieldRelics.galaxy").read_text(encoding="utf-8")
        payouts = Counter(re.findall(r"APRG_RelicResources[(](\d+),(\d+)[)]", script))
        self.assertEqual(payouts, Counter({("200", "100"): 1, ("100", "65"): 2,
                                          ("200", "0"): 1, ("325", "130"): 1,
                                          ("450", "0"): 1, ("0", "260"): 1}))
        for code in ("(n-sfMeters)*160", "sfTransformerPart/16", "sfTransformerPart%16",
                     "MinF(max,13.0+UnitGetPropertyFixed", ",0,5,UnitGetPosition(b)"):
            self.assertIn(code, script)

    async def test_bilingual_values(self):
        for name, row in relic_entries().items():
            with self.subTest(relic=name):
                cn, en = (row['description'][loc] for loc in ('zhCN', 'enUS'))
                numbers = r"\d+(?:\.\d+)?%?"
                self.assertEqual(Counter(re.findall(numbers, cn)), Counter(re.findall(numbers, en)))

    async def test_compass_counts_expedition_finale_as_boss(self):
        s, c = self.s, self.c
        node = c.slay_config["nodes"]["1"]
        node.update(high_risk=False, boss=False, act=4)
        command = expansion.field_command(s, c, 1, {"spire_46_plus"}).split()
        self.assertEqual(command[1][45], "1")
        self.assertEqual(command[2:4], ["520", "260"])
        node.update(act=1)
        command = expansion.field_command(s, c, 1, {"spire_46_plus"}).split()
        self.assertEqual(command[1][45], "0")
        self.assertEqual(command[2:4], ["520", "260"])
