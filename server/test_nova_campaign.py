"""Check experimental map selection without launching SC2 or touching saves."""
from pathlib import Path
import unittest

import test_save_durability  # sets the embedded Archipelago import paths
from generate import difficulty_options
import SlayTheStarCraft as slay
from worlds.sc2.locations import DEFAULT_LOCATION_LIST
from worlds.sc2.mission_tables import NOVA_RACE_VARIANTS, SC2Campaign, SC2Mission, nova_playable


class NovaCampaignTest(unittest.TestCase):
    def test_opt_in(self):
        for mode in ("adventure", "expedition", "endless"):
            key = "developer_nova_campaign"
            self.assertFalse(difficulty_options(mode, 2, None)["content_options"].get(key))
            for enabled in (False, True):
                options = difficulty_options(mode, 2, {"difficulty": "hard", key: enabled})
                self.assertIs(options["content_options"][key], enabled)
        for mission in SC2Mission:
            if mission.campaign == SC2Campaign.NCO:
                for flag in (False, None, "true", 1):
                    self.assertFalse(nova_playable(mission, flag))
                if mission.id in (75, 77, 81):
                    self.assertFalse(nova_playable(mission, True))

    def test_catalog(self):
        base = Path(slay.__file__).resolve().parent
        levels = {76: 2, 78: 3, 79: 3, 80: 3, 82: 3, 83: 4}
        self.assertEqual({m.id for m in NOVA_RACE_VARIANTS}, set(levels))
        for index, race in enumerate(("terran", "zerg", "protoss")):
            def selected(*flags):
                rows = slay.load_archipelago_catalog(base, {race}, *flags)[0]
                return {m["id"]: m["pool"] for m in rows if m["campaign"] == SC2Campaign.NCO.campaign_name}
            expected = {(m, *alts)[index].id: levels[m.id] for m, alts in NOVA_RACE_VARIANTS.items()}
            self.assertEqual(selected(True), {})
            self.assertEqual(selected(True, True), expected)
            self.assertEqual(selected(False, True), expected if index == 0 else {})

    def test_campaign_unit_substitutions(self):
        import slay_nova_campaign as nova
        protoss = {source: pair[1] for source, pair in nova.ROSTER.items()}
        protoss.update({src: prot for _, src, _, prot in nova._DOMINION if src in ("Medic", "Marauder", "SiegeTankSieged")})
        for source in ("Marine", "Reaper", "Goliath", "Marauder"):
            self.assertEqual(protoss[source], "StalkerShakuras")
        for source in ("SiegeTank", "SiegeTankSieged"):
            self.assertEqual(protoss[source], "ImmortalAiur")
        self.assertIn('"AP_StalkerShakuras"', nova._SQUAD)

    def test_nova_race_targets_exist_in_campaign_production(self):
        import slay_nova_campaign as nova
        import xml.etree.ElementTree as ET
        data = Path(__file__).resolve().parents[2] / "Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData"
        if not (data / "AbilData.xml").is_file():
            self.skipTest("Requires local SC2 campaign source catalogs")
        targets = {"AP_" + target for pair in nova.ROSTER.values() for target in pair}
        targets.update("AP_" + target for _, _, zerg, protoss in nova._DOMINION
                       for target in (zerg, protoss) if target)
        targets.update(("AP_WarpPrism", "AP_Medivac", "AP_Banshee", "AP_Mutalisk", "AP_Zergling"))
        units = {unit.get("id") for unit in ET.parse(data / "UnitData.xml").findall("CUnit")}
        products = set()
        for ability in ET.parse(data / "AbilData.xml").getroot():
            if ability.tag not in ("CAbilTrain", "CAbilWarpTrain", "CAbilMorph", "CAbilBuild"):
                continue
            for slot in ability.findall("InfoArray"):
                products.add(slot.get("Unit"))
                products.update(u.get("value") for u in slot.findall("Unit"))
        self.assertEqual(targets - units, set())
        self.assertEqual(targets - products, set())

    def test_checkpoints(self):
        def checks(mission):
            return sorted((loc.code - mission.id * 100, loc.name.split(": ", 1)[1], loc.type, loc.flags)
                          for loc in DEFAULT_LOCATION_LIST if loc.region == mission.mission_name and loc.code is not None)
        for original, variants in NOVA_RACE_VARIANTS.items():
            native = checks(original)
            self.assertEqual(sum(row[1] == "Victory" for row in native), 1)
            for variant in variants:
                self.assertEqual(checks(variant), native)
