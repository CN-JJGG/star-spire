"""Regression checks against the installed AP sources and the launcher overlays."""
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree as ET

import test_save_durability  # Configure the bundled runtime imports.
import slay_mapcache as cache


ROOT = Path(__file__).resolve().parents[2]
MAP = ROOT / "Maps/ArchipelagoCampaign/LotV/ap_purification.SC2Map/MapScript.galaxy"


@unittest.skipUnless(MAP.is_file(), "AP campaign source required")
class PurificationTests(unittest.TestCase):
    def test_circuits(self):
        base = MAP.read_text("utf-8-sig")
        script = cache._fix_side_objective_script(base, "ap_purification.sc2map")
        locations = re.findall(r"spCircuitReward\[(\d+)\] = (gt_\w+NullCircuit);", script)
        self.assertEqual(len(locations), 12)
        self.assertEqual({int(i) for i, _ in locations}, set(range(1, 13)))
        self.assertEqual(len(set(dict(locations).values())), 12)
        self.assertEqual(dict(locations)["1"], "gt_SouthSectorEastNullCircuit")
        self.assertEqual(dict(locations)["2"], "gt_SouthSectorWestNullCircuit")
        self.assertEqual(script.count('AbilityCommand("PowerConductorLockMorph", 0), c_abilMorphStageUnitStart'), 1)
        self.assertEqual(script.count("gv_objectiveNullCircuitsCount += 1;"), 1)
        self.assertLess(script.index("spCircuitDone[lv_powerInhibitorIndex] = true;"),
                        script.index("TriggerExecute(spCircuitReward[lv_powerInhibitorIndex]"))
        self.assertEqual(script.count("SpCircuitCheck(lv_i);"), 1)
        self.assertIn("spCircuitSite[i] == null", script)
        self.assertIn("if (spCircuitRecovery[i] == 0) {\n            return;", script)
        for i in range(1, 13):
            self.assertIn(f"spCircuitSite[{i}] = UnitGetPosition(gv_nullCircuits[{i}]);", script)
            self.assertEqual(script.count(f"(spCircuitDone[{i}])"), 1)
        self.assertEqual(script.count("TriggerExecute(gt_VictoryStasisChambersCompleted"),
                         base.count("TriggerExecute(gt_VictoryStasisChambersCompleted"))

    def test_no_partial_patch(self):
        base = MAP.read_text("utf-8-sig")
        with self.assertRaises(ValueError):
            cache._purification_circuits(base.replace("gt_SouthSectorEastNullCircuit", "gt_Replaced"))


class NativeAutocastTests(unittest.TestCase):
    def test_overlay(self):
        path = cache._STUKOV_EXPERIMENTS / "Base.SC2Data/GameData" / cache._AUTOCAST_FILE
        data = path.read_bytes()
        root = ET.fromstring(data)
        declarations = [node for node in root if node.tag.startswith("CAbil")]
        specs = {node.get("id"): node for node in declarations}
        self.assertEqual(len(specs), len(declarations))
        self.assertGreaterEqual(len(specs), 203)
        for node in declarations:
            self.assertIsNotNone(node.find("./Flags[@index='AutoCast'][@value='1']"), node.get("id"))
            self.assertTrue(node.find("AutoCastValidatorArray") is not None or
                            node.find("AutoCastFilters") is not None, node.get("id"))
            self.assertGreater(float(node.find("AutoCastRange").get("value")), 0)
        declared = {node.get("id") for node in root}
        for node in root.iter():
            if node.tag in {"AutoCastValidatorArray", "ValidatorArray", "CombineArray"}:
                ref = node.get("value", "")
                if ref.startswith("SpAuto"):
                    self.assertIn(ref, declared)
        merged = [k for links in cache._AUTOCAST_OWNERS.values() for k in links]
        # A spell can have both a base definition and a later balance overlay.
        for links in cache._AUTOCAST_OWNERS.values():
            self.assertEqual(len(links), len(set(links)))
        leftover = ET.fromstring(cache._autocast_catalog(data, cache._AUTOCAST))
        self.assertEqual({x.get("id") for x in leftover if x.tag.startswith("CAbil")}, set(specs) - set(merged))
        for path, links in cache._AUTOCAST_OWNERS.items():
            catalog = ET.Element("Catalog")
            for key in links:
                ab = ET.SubElement(catalog, specs[key].tag, id=key)
                ET.SubElement(ab, "Effect", value="KeepMe")
                ET.SubElement(ab, "Flags", index="AutoCast", value="0")
            result = cache._autocast_catalog(ET.tostring(catalog), path)
            self.assertEqual(result, cache._autocast_catalog(result, path))
            for ab in ET.fromstring(result):
                self.assertEqual(ab.find("Effect").get("value"), "KeepMe")
                self.assertEqual(len(ab.findall("Flags[@index='AutoCast']")), 1)
                self.assertEqual(ab.find("Flags[@index='AutoCast']").get("value"), "1")
