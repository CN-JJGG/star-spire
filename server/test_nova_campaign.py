"""Check default map selection without launching SC2 or touching saves."""
from pathlib import Path
import unittest

import test_save_durability  # sets the embedded Archipelago import paths
from generate import difficulty_options
import SlayTheStarCraft as slay
from worlds.sc2.locations import DEFAULT_LOCATION_LIST
from worlds.sc2.mission_tables import NOVA_RACE_VARIANTS, SC2Campaign, SC2Mission, nova_playable


class NovaCampaignTest(unittest.TestCase):
    def test_void_assaults_use_physical_map_and_act(self):
        from types import SimpleNamespace
        import slay_mapcache as cache
        import slay_void_curse as curse

        maps = {m.map_file for m in NOVA_RACE_VARIANTS if m.id != 76}
        self.assertEqual(set(cache._VOID_NOVA_ASSAULTS), maps)
        for original, variants in NOVA_RACE_VARIANTS.items():
            source = '    InitTriggers();'
            patched = cache._void_assault_policy(source, original.map_file)
            self.assertEqual(patched.count('SpireVoidNovaPolicy('), int(original.id != 76))
            for mission in (original, *variants):
                node = dict(launch_mission_id=mission.id, act=1)
                rules = SimpleNamespace(node=lambda *_: node)
                self.assertIsNone(curse.void_curse_command(rules, None, 9999))
                for act in (2, 3):
                    node['act'] = act
                    factions, tier, adaptive = curse._void_curse_config(rules, None, 9999)
                    self.assertEqual(len(factions), 15)
                    self.assertEqual(tier, act)
                    self.assertEqual(adaptive, act == 3 and original.id == 82)

    def test_legacy_switch_ignored(self):
        for mode in ("adventure", "expedition", "endless"):
            key = "developer_nova_campaign"
            self.assertFalse(difficulty_options(mode, 2, None)["content_options"].get(key))
            for enabled in (False, True):
                options = difficulty_options(mode, 2, {"difficulty": "hard", key: enabled})
                self.assertNotIn(key, options["content_options"])
        for mission in SC2Mission:
            if mission.campaign == SC2Campaign.NCO:
                for flag in (False, None, "true", 1):
                    self.assertEqual(nova_playable(mission, flag), nova_playable(mission))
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
            self.assertEqual(selected(True), expected)
            self.assertEqual(selected(True, False), expected)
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
