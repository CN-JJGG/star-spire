"""Each campaign map signals its objective separately from the SC2 exit result."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import test_save_durability  # Configure portable runtime imports.
from worlds.sc2.client import ArchipelagoBot, CONTROLLER_HEALTH
from worlds._sc2common.bot.data import Result


class AllInExitTest(unittest.IsolatedAsyncioTestCase):
    async def test_native_result_needs_artifact_signal(self):
        for mid in (29, 140, 141, 1, 71, 72, 226, 227, 74, 230, 231):
            for bits in (None, 0, 1, 5, 3, 7):
                with self.subTest(mission=mid, bits=bits):
                    bot = NS(mission_id=mid, player_id=1, setup_done=True, can_read_game=True,
                             slay_checkpoint_attempt=object(), mission_completed=False,
                             _observe_checkpoints=AsyncMock(), _report_mission_victory=AsyncMock())
                    units = [NS(owner=3, health_max=CONTROLLER_HEALTH, health=CONTROLLER_HEALTH-3),
                             NS(owner=1, health_max=CONTROLLER_HEALTH, health=CONTROLLER_HEALTH-(bits or 0))]
                    obs = NS(observation=NS(raw_data=NS(units=units))) if bits is not None else None
                    await ArchipelagoBot.on_end(bot, Result.Victory, obs)
                    accepted = bits in (3, 7)
                    self.assertEqual(bot._report_mission_victory.await_count, int(accepted))
                    self.assertEqual(bot._observe_checkpoints.await_count, int(accepted and bool((bits or 0) & 1)))
                    bot.mission_completed = True
                    await ArchipelagoBot.on_end(bot, Result.Victory, obs)
                    self.assertEqual(bot._report_mission_victory.await_count, int(accepted))


    async def test_receipt_retries_before_settlement(self):
        from unittest.mock import patch
        ctx = NS(slay_settle_victory=AsyncMock())
        bot = NS(ctx=ctx, mission_id=29, slay_floor_token=1, mission_completed=False,
                 slay_checkpoint_attempt=NS(locations={10, 11}), _victory_location_ids=lambda: [12])
        with patch("slay_checkpoint_attempt.prepare", side_effect=[OSError("busy"), None]) as save, \
             patch("slay_checkpoint_attempt.is_goal", return_value=False), \
             patch("asyncio.sleep", new_callable=AsyncMock), \
             patch("worlds.sc2.client.sc2_logger.exception"):
            await ArchipelagoBot._report_mission_victory(bot)
        self.assertTrue(bot.mission_completed)
        self.assertEqual(save.call_count, 2)
        self.assertEqual(save.call_args_list[0], save.call_args_list[1])
        ctx.slay_settle_victory.assert_awaited_once()

    def test_no_leave_to_victory_trigger(self):
        from pathlib import Path
        import re
        import slay_mapcache
        root = Path(__file__).resolve().parents[2] / "Maps/ArchipelagoCampaign"
        if not root.is_dir():
            self.skipTest("Requires campaign sources")
        for source in root.glob("*/*/MapScript.galaxy"):
            with self.subTest(map=source.parent.stem):
                text = slay_mapcache._void_wave_production(source.read_text("utf-8"), source.parent.stem)
                if source.parent.stem == 'ap_dark_skies':
                    self.assertEqual(text.count('SpireVoidReinforceWave(null,lv_currentWave'), 23)
                if source.parent.stem == 'ap_trouble_in_paradise':
                    self.assertNotRegex(text, r'PointFromId\(461[23]\)')
                if source.parent.stem == 'ap_ghost_of_a_chance':
                    self.assertNotIn('UnitFromId(802)', text)
                self.assertNotRegex(text, r"TriggerAddEventPlayerLeft\([^;]+c_gameResultVictory")
                self.assertRegex(text, r"collectLocation\w*\([^;]*locationVictory")

    async def test_reject_split_or_stale_signal(self):
        from worlds.sc2.mission_tables import SC2Mission
        for mission in SC2Mission:
            for values, running in [([1, 2], True), ([3], False), ([0, 3], True), ([1], True)]:
                bot = NS(mission_id=mission.id, player_id=1, setup_done=True, can_read_game=True,
                         slay_barrier_required=True, slay_barrier_running=running,
                         slay_checkpoint_attempt=object(), mission_completed=False,
                         _observe_checkpoints=AsyncMock(), _report_mission_victory=AsyncMock())
                units = [NS(owner=1, health_max=CONTROLLER_HEALTH, health=CONTROLLER_HEALTH-v) for v in values]
                obs = NS(observation=NS(raw_data=NS(units=units)))
                await ArchipelagoBot.on_end(bot, Result.Victory, obs)
                bot._report_mission_victory.assert_not_awaited()
