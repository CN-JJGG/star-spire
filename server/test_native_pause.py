"""Regression checks for pauses on the same StarCraft II timeline."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(AP))

import slay_native_transition as transition
from worlds._sc2common.bot.data import Status
from worlds._sc2common.bot.proto import sc2api_pb2 as pb
from worlds._sc2common.bot.protocol import ConnectionAlreadyClosed


class NativePauseTest(unittest.IsolatedAsyncioTestCase):
    async def test_ended_frame_with_objective_but_no_result(self):
        from worlds.sc2.client import CONTROLLER_HEALTH, ArchipelagoBot
        from worlds._sc2common.bot.data import Result
        bridge = SimpleNamespace(player_id=1, mission_id=74, setup_done=True, can_read_game=True,
                                 mission_completed=False, slay_checkpoint_attempt=object(),
                                 _observe_checkpoints=AsyncMock())
        async def settle():
            bridge.mission_completed = True
        bridge._report_mission_victory = AsyncMock(side_effect=settle)
        bridge.on_end = lambda *args: ArchipelagoBot.on_end(bridge, *args)
        response = pb.Response(observation=pb.ResponseObservation())
        frame = response.observation.observation
        frame.game_loop = 101
        frame.raw_data.units.add(owner=1, health_max=CONTROLLER_HEALTH, health=CONTROLLER_HEALTH-7)
        client = SimpleNamespace(_status=Status.ended, slay_active_ai=bridge,
                                 _execute=AsyncMock(return_value=response))
        owner = SimpleNamespace(_process=SimpleNamespace(poll=lambda: None))
        await transition.read_frame(client, owner, 108, 100)
        bridge._observe_checkpoints.assert_awaited_once_with(7)
        bridge._report_mission_victory.assert_awaited_once()
        self.assertEqual(client._game_result, {1: Result.Victory})

    async def test_final_frame_before_target_and_reload_cache(self):
        from worlds.sc2.client import CONTROLLER_HEALTH
        bridge = SimpleNamespace(player_id=1, slay_checkpoint_attempt=object())
        client = SimpleNamespace(_status=Status.in_game, slay_active_ai=bridge)
        owner = SimpleNamespace(_process=SimpleNamespace(poll=lambda: None))
        calls = []
        observations = iter([(45, 1), (46, 127), (2, 1)])

        async def execute(**request):
            if "game_info" in request:
                calls.append(1)
                info = pb.Response(game_info=pb.ResponseGameInfo(map_name="fixture"))
                info.game_info.start_raw.SetInParent()
                return info
            response = pb.Response(observation=pb.ResponseObservation())
            frame = response.observation.observation
            frame.game_loop, bits = next(observations)
            frame.raw_data.units.add(owner=1, health_max=CONTROLLER_HEALTH, health=CONTROLLER_HEALTH-bits)
            return response

        client._execute = execute
        _, info, _ = await transition.read_frame(client, owner, 45, 40)
        state, reused, reset = await transition.read_frame(client, owner, 53, 45)
        self.assertIs(reused, info)
        self.assertFalse(reset)
        self.assertEqual(state.observation.observation.game_loop, 46)
        _, fresh, reset = await transition.read_frame(client, owner, 54, 46)
        self.assertTrue(reset)
        self.assertIsNot(info, fresh)
        self.assertEqual(len(calls), 2)

    async def test_paused_match_stays_connected_past_transition_timeout(self):
        elapsed = 0

        async def tick(_):
            nonlocal elapsed
            elapsed += 1

        async def execute(**request):
            if "game_info" in request:
                response = pb.Response(game_info=pb.ResponseGameInfo(map_name="fixture"))
                response.game_info.start_raw.SetInParent()
                return response
            response = pb.Response(observation=pb.ResponseObservation())
            frame = response.observation.observation
            frame.game_loop = 41 if elapsed < 65 else 44
            frame.raw_data.SetInParent()
            return response

        client = SimpleNamespace(_status=Status.in_game, _execute=execute)
        owner = SimpleNamespace(_process=SimpleNamespace(poll=lambda: None))
        with patch.object(transition.asyncio, "sleep", AsyncMock(side_effect=tick)), \
                patch.object(transition, "time", SimpleNamespace(monotonic=lambda: elapsed)):
            state, _, transitioned = await transition.read_frame(client, owner, 44, 41)

        self.assertEqual(state.observation.observation.game_loop, 44)
        self.assertGreaterEqual(elapsed, 65)
        self.assertFalse(transitioned)

    async def test_invalid_frames_do_not_extend_transition_timeout(self):
        elapsed = 0

        async def tick(_):
            nonlocal elapsed
            elapsed += 1

        client = SimpleNamespace(_status=Status.in_game, _execute=AsyncMock(return_value=pb.Response()))
        owner = SimpleNamespace(_process=Mock())
        owner._process.poll.return_value = None
        with patch.object(transition.asyncio, "sleep", AsyncMock(side_effect=tick)), \
                patch.object(transition, "time", SimpleNamespace(monotonic=lambda: elapsed)):
            with self.assertRaises(ConnectionAlreadyClosed):
                await transition.read_frame(client, owner, 44, 41)

        self.assertEqual(elapsed, transition.TRANSITION_RESPONSE_TIMEOUT)
