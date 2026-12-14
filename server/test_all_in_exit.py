"""All-In signals its objective separately from the SC2 exit result."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import test_save_durability  # Configure portable runtime imports.
from worlds.sc2.client import ArchipelagoBot, CONTROLLER_HEALTH
from worlds._sc2common.bot.data import Result


class AllInExitTest(unittest.IsolatedAsyncioTestCase):
    async def test_native_result_needs_artifact_signal(self):
        for mid in (29, 140, 141, 1):
            for bits in (None, 0, 1, 5, 3, 7):
                with self.subTest(mission=mid, bits=bits):
                    bot = NS(mission_id=mid, player_id=1, setup_done=True, can_read_game=True,
                             slay_checkpoint_attempt=object(), mission_completed=False,
                             _observe_checkpoints=AsyncMock(), _report_mission_victory=AsyncMock())
                    units = [NS(owner=3, health_max=CONTROLLER_HEALTH, health=CONTROLLER_HEALTH-3),
                             NS(owner=1, health_max=CONTROLLER_HEALTH, health=CONTROLLER_HEALTH-(bits or 0))]
                    obs = NS(observation=NS(raw_data=NS(units=units))) if bits is not None else None
                    await ArchipelagoBot.on_end(bot, Result.Victory, obs)
                    accepted = mid == 1 or bits in (3, 7)
                    self.assertEqual(bot._report_mission_victory.await_count, int(accepted))
                    self.assertEqual(bot._observe_checkpoints.await_count, int(accepted and bool((bits or 0) & 1)))
                    bot.mission_completed = True
                    await ArchipelagoBot.on_end(bot, Result.Victory, obs)
                    self.assertEqual(bot._report_mission_victory.await_count, int(accepted))

