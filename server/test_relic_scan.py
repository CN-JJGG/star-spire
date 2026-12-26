"""Regression contracts for the scope and cost of relic aura lookups."""
from pathlib import Path
import re
import unittest


SOURCE = (Path(__file__).resolve().parents[1] /
          "runtime/Runtime/Archipelago/APRogueRelicExpansion.galaxy").read_text("utf8")


def body(name):
    start = re.search(r"^\w+ " + name + r"\([^;\n]*\) \{\n", SOURCE, re.M)
    return SOURCE[start.end():].split("\n}", 1)[0]


class RelicScanTests(unittest.TestCase):
    def test_lookup_results_are_local_to_one_tick(self):
        tick = body("APRG_RelicTick_Func")
        scan = tick.index("while (player <= 15)", tick.index("APRG_RelicStopwatchLarva("))
        for kind, var, bit, lookup in (("point", "basePoint", 5, "APRG_RelicBasePoint"),
                                       ("unitgroup", "nests", 22, "APRG_RelicIronNests")):
            self.assertIn(f"{kind} {var} = null;", tick[:scan])
            self.assertIn(f"if (APRG_Relic4Has({bit})) {{ {var} = {lookup}(", tick[:scan])
            self.assertNotIn(lookup + "(", tick[scan:])
        self.assertIn("APRG_RelicApply(u,false,basePoint,nests);", tick[scan:])
        self.assertEqual(body("APRG_RelicApply").count(
            "APRG_Relic4Apply(u, born, basePoint, nests);"), 2)

    def test_birth_paths_resolve_live_positions_even_in_the_opening_two_seconds(self):
        self.assertIn("APRG_RelicApply(u,GameGetMissionTime() > 2.0,null,null);",
                      body("APRG_RelicCreated_Func"))
        self.assertIn("APRG_RelicApply(u,true,null,null);", body("APRG_RelicTrained_Func"))
        apply = body("APRG_Relic4Apply")
        self.assertIn("if (basePoint == null) { basePoint = APRG_RelicBasePoint(player); }", apply)
        self.assertIn("if (nests == null) { nests = APRG_RelicIronNests(player); }", apply)
        self.assertNotIn("RegionEntireMap()", apply)
        self.assertIn('UnitGroup("APRogueIronNest", player, RegionEntireMap()', body("APRG_RelicIronNests"))
        self.assertIn("DistanceBetweenPoints(UnitGetPosition(u), basePoint) <= 14.0", apply)
        self.assertIn("UnitGetPosition(hq)) <= 15.0) { nearNest = true; break; }", apply)

    def test_optional_properties_are_only_read_for_interested_relics(self):
        apply = body("APRG_Relic4Apply")
        self.assertRegex(apply, r"if \(!isStruct && \(APRG_Relic4Has\(14\) \|\| APRG_Relic4Has\(15\) "
                                r"\|\| APRG_Relic4Has\(17\)\)\) \{\s+race = CatalogFieldValueGet")
        self.assertIn("isWorker = (APRG_Relic4Has(1) || (APRG_Relic4Has(8) && born && !isStruct)) &&", apply)
        self.assertRegex(apply, r"if \(APRG_Relic4Has\(12\) && !isStruct\) \{\s+isAir = UnitFilterMatch")
        self.assertIn("onCreep = !isStruct && (APRG_Relic4Has(15) || APRG_Relic4Has(19)) && CreepIsPresent", apply)
