"""The journey owns victory UI even when settlement finishes before SC2 exits."""
import asyncio
from contextlib import nullcontext, redirect_stdout
import io
from pathlib import Path
import runpy
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(AP))
import slay_launch


class ConnectionAlreadyClosed(Exception):
    pass


class MissionCompletionNoticeTest(unittest.IsolatedAsyncioTestCase):
    async def launch_completed_mission(self, *, journey, disconnected, cancel_profile=False):
        ctx = SimpleNamespace(gui_error=Mock(), exit_event=asyncio.Event())
        profile = SimpleNamespace(finish=Mock(return_value={}))
        stages = []
        def progress(text, token, elapsed):
            stages.append((text, token))
            if cancel_profile and text == "Preparing hotkey profile":
                asyncio.get_running_loop().call_soon(slay_launch.cancel_preparation, ctx, token)
        ctx.slay_launch_progress = progress
        if journey:
            ctx.slay_settle_victory = AsyncMock(return_value=True)
        bot = SimpleNamespace(mission_completed=True, setup_done=True)
        rules = SimpleNamespace(enabled=lambda _: cancel_profile, endless_mode=lambda _: False,
                                dependency_variant_for_mission=lambda *_: None)
        client = SimpleNamespace(slay=rules, DllDirectory=nullcontext, Bot=Mock(),
                                 Race=SimpleNamespace(Terran="terran"),
                                 SC2World=SimpleNamespace(settings=SimpleNamespace(game_display_mode="borderless", game_windowed_mode=True)),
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
            "slay_abathur_parts": SimpleNamespace(enabled=lambda _: False),
            "slay_hotkey_profiles": SimpleNamespace(prepare_for_launch=lambda: profile),
            "slay_battle_potions": SimpleNamespace(begin_attempt=Mock()),
            "slay_game_init": SimpleNamespace(prime_barrier=Mock()),
            "slay_launch_api": SimpleNamespace(launch_scope=lambda *_: nullcontext()),
        }
        with patch.dict(sys.modules, modules), patch.multiple(
            slay_launch, configure_launch_logging=Mock(), install_process_runtime=Mock(),
            refresh_native_feature_snapshot=Mock(), prepare_files=Mock(return_value=SimpleNamespace()),
            launcher_window_state=AsyncMock(),
        ):
            ctx.sc2_run_task = asyncio.create_task(slay_launch.launch(ctx, 1))
            if cancel_profile:
                with self.assertRaises(asyncio.CancelledError):
                    await ctx.sc2_run_task
                profile.finish.assert_called_once_with()
                modules["slay_battle_potions"].begin_attempt.assert_not_called()
                host_game.assert_not_awaited()
                self.assertFalse(ctx.slay_game_active)
                self.assertIsNone(ctx.slay_launch_cancel_token)
                return ctx.gui_error
            await ctx.sc2_run_task
        self.assertEqual(stages[0][0], "Preparing mission files")
        self.assertTrue(stages[0][1])
        self.assertEqual(stages[-1], ("Starting SC2 and connecting to its local API", None))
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

    async def test_abort_detaches_file_waiter_but_keeps_writer_exclusive(self):
        ctx = SimpleNamespace(slay_launch_progress=Mock())
        release = threading.Event()
        entered = asyncio.Event()
        loop = asyncio.get_running_loop()
        def prepare(progress=None):
            loop.call_soon_threadsafe(entered.set)
            release.wait(5)
        launched = Mock()
        async def attempt():
            slay_launch.stage(ctx, "files", preparing=True)
            await slay_launch._prepare_map(ctx)
            launched()
        with patch.object(slay_launch, "prepare_files", prepare):
            task = ctx.sc2_run_task = asyncio.create_task(attempt())
            try:
                await asyncio.wait_for(entered.wait(), 2)
                token = ctx.slay_launch_cancel_token
                self.assertFalse(slay_launch.cancel_preparation(ctx, "stale"))
                self.assertTrue(slay_launch.cancel_preparation(ctx, token))
                self.assertFalse(slay_launch.cancel_preparation(ctx, token))
                with self.assertRaises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 1)
                self.assertTrue(slay_launch.files_pending(ctx))
            finally:
                release.set()
                await ctx.slay_file_preparation
            self.assertFalse(slay_launch.files_pending(ctx))
            launched.assert_not_called()

    async def test_cannot_cancel_after_process_stage(self):
        ctx = SimpleNamespace(sc2_run_task=Mock(done=lambda: False), slay_launch_progress=Mock())
        slay_launch.stage(ctx, "files", preparing=True)
        token = ctx.slay_launch_cancel_token
        slay_launch.stage(ctx, "SC2")
        self.assertFalse(slay_launch.cancel_preparation(ctx, token))
        ctx.sc2_run_task.cancel.assert_not_called()
        ctx.slay_launch_progress.assert_called_with("SC2", None, 0)

    async def test_profile_cancel_restores_before_return_and_never_starts_battle(self):
        notice = await self.launch_completed_mission(journey=True, disconnected=False, cancel_profile=True)
        notice.assert_not_called()

    async def test_failed_callback_releases_only_its_own_route_without_victory(self):
        with redirect_stdout(io.StringIO()):
            finish = runpy.run_path(str(AP.parents[1] / "session.py"))["finish_launch"]
        task = Mock(cancelled=lambda: False, exception=lambda: ImportError("missing launch module"))
        ctx = SimpleNamespace(sc2_run_task=task, exit_event=asyncio.Event())
        route = dict(running=True, missions=[{"id": 5}])
        report = Mock(side_effect=ValueError("snapshot error"))
        emit = Mock()
        with patch.dict(finish.__globals__, emit=emit), self.assertLogs("Starcraft2", level="ERROR"):
            finish(ctx, Mock(), report, route)
            report.assert_not_called()
            emit.assert_not_called()
            finish(ctx, task, report, route)
        self.assertEqual([c.args[0] for c in emit.call_args_list], ["notice", "route", "notice"])
        self.assertIn("missing launch module", emit.call_args_list[0].kwargs["message"])
        self.assertEqual(emit.call_args_list[1].kwargs, {**route, "running": False})
        self.assertTrue(route["running"])
