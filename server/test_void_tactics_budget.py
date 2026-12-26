"""Void-curse caster scheduling, including the shipped Night Terrors clock adapter."""
from pathlib import Path
import re
import runpy
import unittest


AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
SOURCE = (AP / "SpireVoidCurse.galaxy").read_text("utf-8-sig")
SLICES = int(re.search(r"const int c_spireVoidTacticSlices = (\d+);", SOURCE)[1])
BUDGET = int(re.search(r"const int c_spireVoidTacticBudget = (\d+);", SOURCE)[1])


def body(name, source=SOURCE):
    signature = re.search(rf"^(?:bool|void) {name}\([^()]*\) \{{", source, re.M)
    return source[signature.end():].split("\n}", 1)[0]


def rotation(group, ticks, dead=()):
    """Model the one-based Galaxy group, including compaction after removal."""
    credit = cursor = 0
    for _ in range(ticks):
        if not group:
            credit = cursor = 0
        quota, credit = divmod(credit + len(group), SLICES)
        visited = []
        for _ in range(min(quota, BUDGET)):
            cursor %= len(group)
            if group[cursor] in dead:
                group.pop(cursor)
            else:
                visited.append(group[cursor])
                cursor += 1
        yield visited


class VoidTacticsBudgetTest(unittest.TestCase):
    def test_cadence_and_limit(self):
        tick = body("SpireVoidPulseTactics")
        self.assertIn("spireVoidTacticCredit += count;", tick)
        self.assertIn("MinI(c_spireVoidTacticBudget,spireVoidTacticCredit / c_spireVoidTacticSlices)", tick)
        self.assertIn("spireVoidTacticCredit % c_spireVoidTacticSlices", tick)
        self.assertIn("spireVoidTacticCursor % count", tick)
        self.assertIn("UnitGroupUnit(spireVoidCasters,spireVoidTacticCursor + 1)", tick)
        self.assertIn("while (remaining > 0 && count > 0)", tick)
        self.assertIn("remaining -= 1;", tick)
        self.assertEqual((SLICES, BUDGET), (8, 24))
        for size in range(SLICES * BUDGET + 1):
            group = list(range(size))
            batches = list(rotation(group, SLICES * 2))
            self.assertEqual(sum(batches, []), group * 2)
            self.assertLessEqual(max(map(len, batches)), BUDGET)

    def test_overload_has_no_starvation_or_catch_up_spike(self):
        group = list(range(1003))
        batches = rotation(group, 42 + SLICES)
        first = sum((next(batches) for _ in range(42)), [])
        self.assertEqual(first[:len(group)], group)
        group[:] = [10]
        self.assertEqual(sum(batches, []), [10])

    def test_dead_units_do_not_skip_their_immediate_successor(self):
        tick = body("SpireVoidPulseTactics")
        for group in ("spireVoidGarrison", "spireVoidAttackers", "spireVoidCasters"):
            self.assertIn(f"UnitGroupRemove({group},u)", tick.split("else {")[0])
        self.assertIn("spireVoidTacticCursor += 1;", tick.split("else {")[1])
        death = body("SpireVoidForgetSpawnType")
        self.assertLess(death.index("!EventUnitDamageDeathCheck(c_deathTypeMorph)"),
                        death.index('DataTableValueRemove(true,"SpireVoidAdvance"'))
        group = list(range(24))
        dead = {0, 1, 4, 7, 8, 23}
        live = [n for n in group if n not in dead]
        visits = sum(rotation(group, SLICES * 2, dead), [])
        self.assertEqual(group, live)
        self.assertEqual(visits[:len(live)], live)

    def test_initialized_once_and_paused_with_the_field(self):
        adapt = runpy.run_path(str(AP / "slay_nova_clocks.py"))["adapt"]
        shipped = adapt("Base.SC2Data/Scripts/SpireVoidCurse.galaxy", SOURCE.encode()).decode()
        start = body("SpireVoidStart", shipped)
        for init in ("spireVoidCasters=UnitGroupEmpty()", "spireVoidTacticCredit=0", "spireVoidTacticCursor=0"):
            self.assertLess(start.index("if (spireVoidActive)"), start.index(init))
            self.assertLess(start.index(init), start.index("spireVoidActive=true"))
        self.assertIn('TriggerCreate("SpireVoidPulse"),0.25,SpireFieldClock()', start)
        self.assertIn("if (SpireNightPaused) { return false; }", body("SpireVoidPulse", shipped))
        self.assertIn("\n    SpireVoidPulseTactics();", body("SpireField_SpireVoidPulse", shipped))
        self.assertIn("SpireVoidTactics(u);", body("SpireVoidWaveSent"))
        self.assertNotIn("spireVoidCasters", body("SpireVoidPulse"))

    def test_avoid_redundant_target_searches(self):
        cast = body("SpireVoidLegionCast")
        self.assertLess(cast.index("!strikeReady && !blastReady && !guardReady"), cast.index("SpireVoidSeen("))
        self.assertLess(cast.index("if (guardReady &&"), cast.index("SpireVoidNearby("))
        tactics = body("SpireVoidTactics")
        self.assertLess(tactics.index('k != "AP_ImpalerBurrowed"'), tactics.index("RegionCircle("))
        self.assertIn('Ground;Dead,Hidden,Missile,Invulnerable"),1),c_unitCountAlive) > 0', tactics)
