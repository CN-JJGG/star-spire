"""Exercise the generator and runtime filters with the actual race-swap IDs."""
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import sys
import unittest

AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
sys.path[:0] = [str(AP.parents[1]), str(AP)]
from slay_coop_mutators import has_resource_goal


class LimitedBankTests(unittest.TestCase):
    def test_all_campaign_variants(self):
        import SlayTheStarCraft as generator
        from worlds.sc2 import slay_the_starcraft as runtime
        from worlds.sc2.mission_tables import SC2Mission

        matched = 0
        ctx = SimpleNamespace(slay_config={})
        for mission in SC2Mission:
            mid, name, file = mission.id, mission.mission_name, mission.map_file
            expected = file in {"ap_devils_playground","ap_cutthroat","ap_lab_rat","ap_ghosts_in_the_fog"}
            matched += expected
            row = dict(mission_id=mid, mission_name=name, name=name, short_name=mission.get_short_name())
            with self.subTest(name=name), patch.object(runtime, "node", return_value=row):
                excluded, _ = generator._effect_exclusions_for_mission(row)
                self.assertEqual("limited_bank" in excluded, expected)
                self.assertEqual(runtime._mutation_allowed_for_mission(ctx, mid, "limited_bank"), not expected)
                self.assertEqual(has_resource_goal({}, mid), expected)
                self.assertEqual(has_resource_goal({"mission_name":name}), expected)
                self.assertEqual(has_resource_goal({"map_file":file}), expected)
        self.assertEqual(matched,12)

    def test_localized_and_legacy_nodes(self):
        for key in ("short_name","name","mission_name"):
            for name in ("神勇小白鼠（人类）","博弈","雾中幽灵（异虫）","恶魔游乐场","Devil’s Playground (Protoss)"):
                self.assertTrue(has_resource_goal({key:name}))
        self.assertFalse(has_resource_goal({"name":"All-In (Zerg)"}))
