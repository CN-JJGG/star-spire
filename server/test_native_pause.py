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
