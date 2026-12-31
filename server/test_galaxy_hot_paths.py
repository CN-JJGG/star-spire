"""Keep cheap prefilters in sync with the effects they protect."""
from pathlib import Path
import re
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"


def body(script, function):
    source = (SOURCE / (script + ".galaxy")).read_text("utf8")
    match = re.search(r"^\w+ " + function + r"\([^;\n]*\) *\{", source, re.M)
    if not match:
        raise AssertionError(function)
    return source[match.end():source.index("\n}", match.end())]


class HotPathTests(unittest.TestCase):
    def test_damage_subscription_covers_every_handler_bit_and_late_packet(self):
        script = "APRogueRelicExpansion"
        gate = body(script, "APRG_RefreshRelicDamageListener")
        hits = body(script, "APRG_RelicDamage_Func") + body(script, "APRG_Relic4Damage")
        bits = re.compile(r"APRG_Relic\d?Has\(\d+\)|sfHas\[\d+\]")
        self.assertTrue(bits.search(hits))
        self.assertEqual(set(bits.findall(hits)), set(bits.findall(gate)))
        for callback, variable in (
            ("APRG_ConfigureRelicMask", "g_aprgRelicMask"),
            ("APRG_RelicConfig2_Func", "g_aprgRelicMask2"),
            ("APRG_RelicConfig3_Func", "g_aprgRelicMask3"),
            ("APRG_RelicConfig4_Func", "g_aprgRelicMask4"),
            ("SFConfig", "sfHas[i]"),
        ):
            packet = body("SpireFieldRelics" if callback == "SFConfig" else script, callback)
            self.assertLess(packet.index(variable), packet.index("APRG_RefreshRelicDamageListener();"))

    def test_boon_scan_covers_all_mobile_effects(self):
        before, scan = body("APRogue", "APRG_ApplyNewBoonStats").split("units = APRG_PlayerMobileUnits(player);")
        flags = re.compile(r"APRG_EXT4_BOON_\w+")
        self.assertTrue(flags.search(scan))
        self.assertEqual(set(flags.findall(before)), set(flags.findall(scan)))
        self.assertLess(before.index("APRG_ApplyTrueCarriersToFriendlyOwners"), before.index("return;"))

    def test_warp_listener_releases_on_completion_and_on_death(self):
        stop = body("APRogue", "APRG_StopTrackingWarpBirth")
        self.assertLess(stop.index("UnitGroupRemove"), stop.index("UnitGroupCount"))
        self.assertIn("UnitGroupCount(g_aprgWarpBirthUnits, c_unitCountAll) == 0", stop)
        self.assertIn("TriggerEnable(g_aprgWarpBirthDamageTrigger, false)", stop)
        self.assertIn("TriggerEnable(g_aprgWarpBirthDamageTrigger, true)", body("APRogue", "APRG_TrackWarpBirth"))
        for callback in ("APRG_WarpBirthDamage_Func", "APRG_FinishWarpBirth"):
            self.assertIn("APRG_StopTrackingWarpBirth(u)", body("APRogue", callback))

    def test_pierce_protected_targets_do_not_use_up_hit_budget(self):
        shot = body("SpireKerriganSwarm", "KaPierce")
        self.assertLess(shot.index("dist>length"), shot.index("APRG_IsSlayDamageProtected(u)"))
        self.assertLess(shot.index("!APRG_IsSlayDamageProtected(u)"), shot.index("limit-=1"))
