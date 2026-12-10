"""The journey owns victory UI even when settlement finishes before SC2 exits."""
import asyncio
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(AP))
import slay_launch


class ConnectionAlreadyClosed(Exception):
    pass


class MissionCompletionNoticeTest(unittest.IsolatedAsyncioTestCase):
    async def launch_completed_mission(self, *, journey, disconnected):
        ctx = SimpleNamespace(gui_error=Mock(), exit_event=asyncio.Event())
        if journey:
            ctx.slay_settle_victory = AsyncMock(return_value=True)
        bot = SimpleNamespace(mission_completed=True, setup_done=True)
        rules = SimpleNamespace(enabled=lambda _: False, endless_mode=lambda _: False,
                                dependency_variant_for_mission=lambda *_: None)
        client = SimpleNamespace(slay=rules, DllDirectory=nullcontext, Bot=Mock(),
                                 Race=SimpleNamespace(Terran="terran"),
                                 SC2World=SimpleNamespace(settings=SimpleNamespace(game_windowed_mode=True)),
                                 ArchipelagoBot=Mock(return_value=bot))
        host_game = AsyncMock(side_effect=ConnectionAlreadyClosed if disconnected else None)
        modules = {
            "aiohttp": SimpleNamespace(ClientConnectionError=type("ClientConnectionError", (Exception,), {})),
            "worlds": SimpleNamespace(sc2=SimpleNamespace(client=client)),
            "worlds.sc2": SimpleNamespace(client=client),
            "worlds._sc2common.bot.main": SimpleNamespace(_host_game=host_game),
            "worlds._sc2common.bot.protocol": SimpleNamespace(ConnectionAlreadyClosed=ConnectionAlreadyClosed,
                                                             ProtocolError=type("ProtocolError", (Exception,), {})),
            "slay_native_transition": SimpleNamespace(NativeProcessExited=Exception,
                                                       should_reopen_restart=lambda *_: False),
            "slay_gear_rules": SimpleNamespace(launch_mission=lambda *_: SimpleNamespace(id=1)),
            "slay_performance": SimpleNamespace(read_scope=nullcontext),
            "slay_expedition": SimpleNamespace(lang=lambda english, _: english),
            "slay_checkpoint_attempt": SimpleNamespace(pending=lambda *_: False),
            "slay_mengsk_statecraft": SimpleNamespace(enabled=lambda _: False),
            "slay_battle_potions": SimpleNamespace(begin_attempt=Mock()),
            "slay_game_init": SimpleNamespace(prime_barrier=Mock()),
            "slay_launch_api": SimpleNamespace(launch_scope=lambda *_: nullcontext()),
        }
        with patch.dict(sys.modules, modules), patch.multiple(
            slay_launch, configure_launch_logging=Mock(), install_process_runtime=Mock(),
            refresh_native_feature_snapshot=Mock(), prepare_files=Mock(return_value=SimpleNamespace()),
            launcher_window_state=AsyncMock(),
        ):
            await slay_launch.launch(ctx, 1)
        host_game.assert_awaited_once()
        self.assertIsNone(ctx.slay_launch_error)
        return ctx.gui_error

    async def test_settled_journey_does_not_emit_legacy_completion_notice(self):
        for disconnected in (False, True):
            with self.subTest(disconnected=disconnected):
                notice = await self.launch_completed_mission(journey=True, disconnected=disconnected)
                notice.assert_not_called()

    async def test_launch_without_journey_callback_still_reports_completion(self):
        notice = await self.launch_completed_mission(journey=False, disconnected=False)
        notice.assert_called_once_with(
            "Current mission completed",
            "Victory progress has been recorded. Collect your battle rewards to continue.",
        )
