"""Capture credit is scoped to the campaign's hostile objective callbacks."""
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(AP))
import slay_capture_objectives as capture
import slay_raynor_bar


_CALLBACK = """bool gt_NorthCC_Func (bool testConds, bool runActions) {
    if (testConds && UnitGetOwner(EventUnit()) != 2) { return false; }
    if (!runActions) { return true; }
    if (UnitGroupCount(gv_bases, c_unitCountAlive) == 0) { gv_done = true; }
    TriggerEnable(TriggerGetCurrent(), false);
    return true;
}
void gt_NorthCC_Init () {
    TriggerAddEventUnitDied(gt_NorthCC, UnitRefFromUnit(gv_target));
    TriggerAddEventUnitDied(gt_NorthCC, null);
}
"""


class ObjectiveCreditTests(unittest.TestCase):
    def test_source_owner_gates_and_once_per_objective(self):
        other = _CALLBACK.replace("NorthCC", "EscortDefeat")
        with patch.dict(capture._HANDLERS, {"ap_cutthroat": ("gt_NorthCC",)}):
            result = capture.apply(_CALLBACK + other, "ap_cutthroat")
            self.assertEqual(result, capture.apply(result, "ap_cutthroat"))
        self.assertIn(other, result)
        self.assertEqual(2, result.count("TriggerAddEventUnitChangeOwner("))
        self.assertIn('TriggerCreate("SpireClaimEvent0"), UnitRefFromUnit(gv_target)', result)
        self.assertIn("!TriggerIsEnabled(gt_NorthCC)", result)
        self.assertIn("EventUnitOwnerNew() != p", result)
        self.assertIn("!libNtve_gf_PlayerIsEnemy(fromPlayer,p", result)
        self.assertIn("SpireClaimOwner(spireTaken) != 2", result)
        self.assertIn("SpireClaimCount(gv_bases)", result)
        self.assertIn("i=UnitGroupCount(g,c_unitCountAll)", result)
        self.assertIn("TriggerEnable(gt_NorthCC, false)", result)
        self.assertIn("SpireClaimResolve0(testConds,runActions,false)", result)
        self.assertIn("SpireClaimResolve0(true,true,true)", result)
        self.assertLess(result.index("if (!runActions)"), result.index("if (!SpireClaimOnce"))
        self.assertIn('"SC.done."+handler+"."+IntToString(UnitGetTag(EventUnit()))', result)

    def test_unreviewed_maps_untouched_and_drift_detected(self):
        self.assertEqual(_CALLBACK, capture.apply(_CALLBACK, "unrelated"))
        with self.assertRaisesRegex(ValueError, "Objective bindings changed"):
            capture.apply(_CALLBACK, "ap_cutthroat")
        for mission, handlers in capture._HANDLERS.items():
            self.assertEqual(len(set(handlers)), len(handlers), mission)


class SupportProductTests(unittest.TestCase):
    def test_supply_units(self):
        names = re.findall(r'Ry(?:Drop|Register)\([^,]+,"([^"]+)"', slay_raynor_bar.dispatch().decode())
        self.assertGreater(len(set(names)), 40)
        self.assertEqual([], [name for name in names if not name.startswith("AP_")])
        frog = (AP / "APRogueRelicExpansion.galaxy").read_text("utf8").split(
            "string APRG_RelicFrogUnitType(", 1)[1].split("\n}", 1)[0]
        self.assertEqual({"AP_Zergling", "AP_ZealotAiur", "AP_Marine"}, set(re.findall('return "([^"]+)"', frog)))
        for src in ["APRogue.galaxy", "SpireKerriganSwarm.galaxy"]:
            script = (AP / src).read_text("utf8")
            self.assertNotRegex(script, r'UnitBehaviorAdd\([^,\n]+,\s*"QueenSpawnLarva(?:Timer)?"')

    def test_generated_products(self):
        overrides = ET.parse(AP / "SlayCombatCorrections.xml")
        for entry, target in (("SpireInfestedCCTrain", "AP_InfestedCivilian"),
                              ("AP_TrainQueen", "AP_HotSLeviathan"),
                              ("AP_SpawnChangeling", "AP_SH_Changeling"),
                              ("AP_SOAMothership", "AP_SOAMothershipv4")):
            path = "CAbilTrain[@id='%s']/InfoArray[@index='Train2']/Unit" if "Train" in entry else "CEffectCreateUnit[@id='%s']/SpawnUnit"
            self.assertEqual(target, overrides.find(path % entry).get("value"))
        base = AP / "slay_stukov_experiments/Base.SC2Data/GameData"
        for src in base.glob("*.xml"):
            if b"SpawnUnit" not in src.read_bytes():
                continue
            for create in ET.parse(src).findall("CEffectCreateUnit"):
                spawn = create.find("SpawnUnit")
                if spawn is None or create.get("id") == "SpireExperiment_SESupplyNetworkDeepTunnel":
                    continue
                self.assertTrue(spawn.get("value", "").startswith(("AP_", "Spire", "APRogue")), (src.name, create.get("id")))


if __name__ == "__main__":
    unittest.main()
