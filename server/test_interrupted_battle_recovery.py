"""Loading a journey never stays in a battle: an unfinished attempt is a failed level."""
import asyncio
import sys
from unittest.mock import patch

from test_victory_reward_optional import JourneyCase
import slay_checkpoint_attempt as battle
from worlds.sc2.client import get_location_id

with patch.object(sys, "stdout"):
    from session import battle_committed


class InterruptedBattleRecoveryTest(JourneyCase):
    async def asyncSetUp(self):
        self.s, self.c, _ = self.open_journey([1], [])
        c = self.c
        c.slay_config.update(game_mode="expedition", commander_mode=True,
                             commander_id="kerrigan", races=["zerg"], run_seed=77)
        c.sc2_run_task = None
        c.final_mission_ids = set()
        self.enterContext(patch.object(self.s, "_persist_state", return_value=True))

    async def test_reload_marks_unfinished_battle_failed_and_unlocks_kerrigan_points(self):
        s, c = self.s, self.c
        # Before recovery the committed incomplete node locks the facility.
        self.assertTrue(battle_committed(s, c))
        self.assertIsNone(battle.failed_mission(s, c))

        self.assertEqual(battle.recover_interrupted_battle(s, c), 1)
        self.assertEqual(c.slay_battle_failed, 1)
        self.assertEqual(battle.failed_mission(s, c), 1)
        self.assertFalse(battle_committed(s, c))

        from facility import Facility
        from slay_commanders import data
        self.assertTrue(Facility(s, c).allocate("life", 1))
        self.assertEqual(data(s, c).get("traits", {}).get("life"), 1)

    async def test_pending_victory_keeps_its_lock_and_is_not_turned_into_failure(self):
        s, c = self.s, self.c
        s.state(c).setdefault("rooms", {})[battle.KEY] = dict(
            mid=1, floor=-1, locations=[], goal=False, played=True, before={}, after={})
        self.assertIsNone(battle.recover_interrupted_battle(s, c))
        self.assertIsNone(getattr(c, "slay_battle_failed", None))
        self.assertTrue(battle_committed(s, c))

    async def test_live_battle_task_is_not_recovered(self):
        s, c = self.s, self.c
        task = asyncio.get_running_loop().create_future()
        c.sc2_run_task = task
        try:
            self.assertIsNone(battle.recover_interrupted_battle(s, c))
            self.assertIsNone(getattr(c, "slay_battle_failed", None))
        finally:
            task.cancel()

    async def test_completed_node_is_not_recovered(self):
        s, c = self.s, self.c
        c.checked_locations.add(get_location_id(1, 0))
        self.assertIsNone(battle.recover_interrupted_battle(s, c))
        self.assertIsNone(getattr(c, "slay_battle_failed", None))
        self.assertFalse(battle_committed(s, c))


if __name__ == "__main__":
    import unittest
    unittest.main()
