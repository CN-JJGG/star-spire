"""Lazy Workers must never reach Waking the Ancient, including race swaps."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_save_durability  # configure the embedded runtime
import SlayTheStarCraft as gen
from slay_coop_mutators import EXTRA_BITS
from worlds.sc2 import slay_the_starcraft as game
from worlds.sc2.mission_tables import SC2Mission

EFFECT = "coop_lazy_workers"
MISSIONS = (SC2Mission.WAKING_THE_ANCIENT, SC2Mission.WAKING_THE_ANCIENT_T,
            SC2Mission.WAKING_THE_ANCIENT_P, SC2Mission.WELCOME_TO_THE_JUNGLE,
            SC2Mission.WELCOME_TO_THE_JUNGLE_Z, SC2Mission.WELCOME_TO_THE_JUNGLE_P, SC2Mission.FIRE_IN_THE_SKY)


class WakingAncientTest(unittest.TestCase):
    def test_haven_generation_and_saved_nodes(self):
        for mission in (SC2Mission.HAVENS_FALL, SC2Mission.HAVENS_FALL_Z, SC2Mission.HAVENS_FALL_P):
            ctx = SimpleNamespace(slay_config={"game_mode": "adventure"})
            row = dict(mission_name=mission.mission_name, race=mission.race.name,
                       mutators=["coop_black_fog"], layer=8, act=2)
            forbidden, _ = gen._effect_exclusions_for_mission(dict(row, name=mission.mission_name, game_mode="adventure"))
            self.assertIn("coop_black_fog", forbidden)
            with patch.object(game, "node", return_value=row):
                self.assertFalse(game._mutation_allowed_for_mission(ctx, mission.id, "coop_black_fog"))
                self.assertTrue(game._mutation_allowed_for_mission(ctx, mission.id, "coop_fear"))

    def test_route_and_saved_nodes(self):
        for mission in MISSIONS:
            allowed = mission == SC2Mission.FIRE_IN_THE_SKY
            for mode in ("adventure", "expedition", "endless"):
                with self.subTest(mission=mission, mode=mode):
                    ctx = SimpleNamespace(slay_config={"game_mode": mode})
                    row = dict(mission_name=mission.mission_name, race=mission.race.name,
                               mutators=[EFFECT], layer=8, act=2)
                    for name in (mission.get_short_name(), mission.mission_name):
                        forbidden, _ = gen._effect_exclusions_for_mission(
                            dict(row, name=name, game_mode=mode))
                        self.assertEqual(EFFECT not in forbidden, allowed)
                    with patch.object(game, "node", return_value=row):
                        flags = game.coop_extra_flags_for_mission(ctx, mission.id)
                        self.assertEqual(bool(flags & EXTRA_BITS[EFFECT]), allowed)
                        self.assertEqual(game._mutation_allowed_for_mission(ctx, mission.id, EFFECT), allowed)
                        self.assertTrue(game._mutation_allowed_for_mission(ctx, mission.id, "coop_fear"))

    def test_future_reroll(self):
        for mission in MISSIONS:
            with self.subTest(mission=mission):
                ctx = SimpleNamespace(slay_config={"game_mode": "adventure"},
                                      locations_for_mission_id=lambda _: [])
                row = dict(mission_name=mission.mission_name, layer=8, mission_pool=2,
                           race=mission.race.name, mutators=[], blessings=[])
                state = {}
                with (patch.object(game, "nodes", return_value={mission.id: row}),
                      patch.object(game, "state", return_value=state),
                      patch.object(game, "node_status", return_value="future"),
                      patch.object(game, "_generator_module", return_value=gen),
                      patch.object(gen, "roll_effects", wraps=gen.roll_effects) as roll):
                    self.assertEqual(game._reroll_future_nodes(ctx, 1), 1)
                    self.assertEqual(EFFECT in roll.call_args.kwargs["forbidden_mutators"],
                                     mission != SC2Mission.FIRE_IN_THE_SKY)
