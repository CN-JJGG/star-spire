"""AP patrol envelope and worker repair contracts; engine probes run separately."""
import math
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree as ET


AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
SCRIPT = (AP / "APRogue.galaxy").read_text(encoding="utf-8")


def body(name):
    return SCRIPT.split(" " + name + "(", 1)[1].split("\n}", 1)[0]


class PatrolWorkerTests(unittest.TestCase):
    def test_route_bounds_include_possible_detours(self):
        route = body("APRG_DiamondbackRouteClear")
        pick = body("APRG_DiamondbackWanderDestination")
        radii = list(map(float, re.findall(r"clearance = ([\d.]+);", route)))
        self.assertEqual(len(radii), 2)
        self.assertGreater(radii[1], radii[0])
        hop = float(re.search(r"MinF\(([\d.]+),", pick)[1])
        margin = float(re.search(r"travel = .* \+ ([\d.]+);", pick)[1])
        snapshot = float(re.search(r"RegionCircle\(origin, ([\d.]+)\)", pick)[1])
        self.assertGreaterEqual(snapshot, max(radii) + hop + margin)
        self.assertIn("start + finish <= 2.0 * clearance + travel", route)
        self.assertIn("UnitPathableToPoint(u, candidate, 0.5, travel)", pick)
        self.assertIn("!APRG_DiamondbackRouteClear(origin, candidate, travel, nearby)", pick)
        self.assertNotIn("APRG_RandomFixedPatrolPointForUnit", pick)
        for radius in radii:
            # Both endpoints can be outside the exclusion circle while the
            # shortest route crosses it, or a slightly longer route clips it.
            for offset, blocked in ((-0.5, True), (0.5, True), (hop, False)):
                end_distance = math.hypot(hop / 2, radius + offset)
                self.assertGreater(end_distance, radius + 1)
                self.assertEqual(2 * end_distance <= 2 * radius + hop + margin, blocked)

    def test_spawn_and_batch(self):
        spawn = body("APRG_SpawnDiamondbackWanderers")
        tick = body("APRG_TickDiamondbackWanderers")
        self.assertIn('UnitCreate(50, "Diamondback", 0,', spawn)
        self.assertLess(spawn.index("APRG_PointNearPlayerOrAlliedBuilding"), spawn.index("UnitCreate("))
        self.assertIn("APRG_PlayerStructures(player)", tick)
        self.assertIn("c_unitAllianceAlly", tick)
        self.assertIn("UnitOrderIsAcquired(u, 0)", tick)
        self.assertIn("MinI(alive, 8)", tick)
        self.assertLess(tick.index("APRG_RandomPathableHostileBaseAnchor"), tick.index("for (attempts"))

    def test_repair_validates_the_target_not_the_caster(self):
        fixes = ET.parse(AP / "SlayBugfixes.xml")
        graft = ET.parse(AP / "slay_stukov_experiments/Base.SC2Data/GameData/GraftMatrixEffectData.xml")
        native = AP / "slay_stukov_heart/native/Base.SC2Data/GameData"
        validators = ET.parse(native / "AP_SH_ValidatorData.xml")
        for catalog, link in ((fixes, "Repair"), (fixes, "AP_Repair"), (graft, "SpireExperiment_SERepair2")):
            entry = catalog.find(f"CEffectCreateHealer[@id='{link}']")
            self.assertEqual(len(entry.findall("ValidatorArray[@value='SpireRepairAllowed']")), 1)
        gate = fixes.find("CValidatorCombine[@id='SpireRepairAllowed']")
        self.assertEqual(gate.find("Type").get("value"), "Or")
        self.assertEqual({a.get("value") for a in gate.findall("CombineArray")},
                         {"SpireRepairNonWorker", "AP_SH_Unrepairable"})
        check = fixes.find("CValidatorUnitFilters[@id='SpireRepairNonWorker']")
        self.assertEqual(check.find("WhichUnit").get("Value"), "Target")
        self.assertEqual(check.find("Filters").get("value"), "-;Worker")
        marker = validators.find("CValidatorUnitCompareBehaviorCount[@id='AP_SH_Unrepairable']/Behavior")
        self.assertEqual(marker.get("value"), "AP_SH_Unrepairable")
        worker = body("APRG_ApplyFragileWorkers")
        self.assertIn('UnitBehaviorAdd(u, "AP_SH_Unrepairable", u, 1)', worker)
        self.assertIn("UnitGroupRemoveUnitGroup(g_aprgFragileWorkers, workers)", worker)
        self.assertIn('UnitBehaviorRemove(u, "AP_SH_Unrepairable", 1)', worker)
        self.assertNotIn("UnitAbilityEnable", worker)
        self.assertNotIn("UnitIssueOrder", worker)
