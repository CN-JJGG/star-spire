"""Check the compiled field overrides, including the legacy Stukov merge."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(AP))
import slay_mapcache as cache


class SnipeAutoCastTest(unittest.TestCase):
    def test_snipe_overrides(self):
        data = cache._STUKOV_EXPERIMENTS / "Base.SC2Data/GameData"
        legacy = AP / "slay_stukov_heart/native" / cache._LAB_WORKER_ABIL.replace("StukovHeart/", "")
        roots = [
            ET.fromstring(cache._field_catalog(legacy.read_bytes(), cache._LAB_WORKER_ABIL)),
            ET.fromstring(cache._field_catalog((data / "ZStukovFieldFixes.xml").read_bytes(), cache._FIELD_FIXES)),
            ET.parse(data / "GraftMatrixAbilData.xml").getroot(),
        ]
        regular = {"AP_Snipe", "AP_SH_Snipe", "AP_SH_DOMSnipe", "AP_SnipeMengsk",
                   "SpireExperiment_SEInfestedGhostSnipe2", "SpireExperiment_SEInfestedGhostSnipe5"}
        feedback = "SpireExperiment_SEInfestedGhostSnipe4"
        acid = "SpireExperiment_SEAberrantSnipe"
        for key in regular | {feedback, acid, "AP_NovaWeaponCanisterRifleSnipe"}:
            with self.subTest(key=key):
                rows = [v for doc in roots for v in doc.findall(f"CAbilEffectTarget[@id='{key}']")]
                self.assertEqual(len(rows), 1)
                row = rows[0]
                for flag in ("AutoCast", "AutoCastOn"):
                    self.assertEqual([f.get("value") for f in row.findall(f"Flags[@index='{flag}']")], ["1"])
                self.assertEqual(row.find("AutoCastRange").get("value"), "8")
                required, denied = row.find("AutoCastFilters").get("value").split(";")
                self.assertTrue({"Visible", "Enemy"} <= set(required.split(",")))
                self.assertEqual("Biological" in required, key in regular)
                self.assertTrue({"Player", "Ally", "Neutral", "Worker", "Structure"} <= set(denied.split(",")))
                checks = [c.get("value") for c in row.findall("AutoCastValidatorArray")]
                if key == feedback:
                    self.assertEqual(checks, ["SlayFeedbackTargetEnergyGT25"])
                else:
                    self.assertIn("SlaySnipeTargetLifeGE45", checks)
                    self.assertEqual("SlaySnipeCasterEnergyGE50" in checks, key != acid)
                if key.startswith("AP_") and not key.startswith("AP_SH_"):
                    self.assertTrue(all(node.tag in {"Flags", "AutoCastRange", "AutoCastFilters",
                                                     "AutoCastValidatorArray"} for node in row))
