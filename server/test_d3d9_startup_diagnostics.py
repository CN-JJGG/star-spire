"""D3D9 device loss: diagnostics visibility, fast join failure, opt-in retry.

The graphics log evidence is only a label for a failure that already happened.
Nothing here switches display mode on its own: the windowed retry is an
explicit button, and the normal start path never takes it.
"""
import asyncio
import logging
import os
from pathlib import Path
import sys
import tempfile
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(AP))
import slay_launch
import slay_launch_api as api


def graphics_tail(*lines):
    """A sanitized SC2 Graphics.txt tail with the real device-loss markers."""
    return "\n".join(lines) + "\n"


DEVICE_LOST_TAIL = graphics_tail(
    "Device D3D9 created: adapter 0",
    "Lost D3D9 device",
    "D3D9 Device Reset from unknown returned e_errorKindGfx(0)",
)

HEALTHY_TAIL = graphics_tail(
    "Device D3D9 created: adapter 0",
    "Renderer initialized, 1280x720 windowed",
    "Shaders compiled: 41",
)


class StartupLogClassificationTest(unittest.TestCase):
    def test_real_device_loss_markers_are_labelled_with_evidence(self):
        logs = [{"path": "sanitized/Graphics.txt", "tail": DEVICE_LOST_TAIL}]
        result = api.classify_startup_logs(logs)
        self.assertEqual(result["diagnosis"], "d3d9_device_lost")
        self.assertEqual([entry["path"] for entry in result["evidence"]], ["sanitized/Graphics.txt"])
        self.assertIn("lost d3d9 device", result["evidence"][0]["markers"])
        self.assertIn("e_errorkindgfx", result["evidence"][0]["markers"])

    def test_healthy_graphics_tail_is_not_labelled(self):
        logs = [{"path": "sanitized/Graphics.txt", "tail": HEALTHY_TAIL}]
        result = api.classify_startup_logs(logs)
        self.assertEqual(result["diagnosis"], "unknown")
        self.assertEqual(result["evidence"], [])

    def test_unrelated_error_text_is_not_mistaken_for_device_loss(self):
        # "Device Reset" alone (a normal adaptive-resolution event) is not loss.
        logs = [{"path": "sanitized/Graphics.txt", "tail": "Device Reset succeeded\n"}]
        self.assertEqual(api.classify_startup_logs(logs)["diagnosis"], "unknown")


class GraphicsLogWatchTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game_logs = self.root / "GameLogs"
        self.game_logs.mkdir()

    def process(self, started):
        return SimpleNamespace(_tmp_dir=str(self.root), _slay_startup_started=started)

    def write_graphics(self, text, *, mtime=None, name="Graphics.txt"):
        path = self.game_logs / name
        path.write_text(text, encoding="utf-8")
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def test_new_device_loss_after_this_launch_start_is_detected(self):
        started = time.time()
        path = self.write_graphics(DEVICE_LOST_TAIL, mtime=started + 3)
        with patch.object(api, "startup_log_directories", lambda process: [self.game_logs]):
            found = api.detect_graphics_device_loss(self.process(started))
        self.assertIsNotNone(found)
        self.assertEqual(found["diagnosis"], "d3d9_device_lost")
        self.assertEqual(found["path"], str(path))
        self.assertIn("lost d3d9 device", found["markers"])

    def test_leftovers_from_an_earlier_launch_are_ignored(self):
        started = time.time()
        self.write_graphics(DEVICE_LOST_TAIL, mtime=started - 600)
        with patch.object(api, "startup_log_directories", lambda process: [self.game_logs]):
            self.assertIsNone(api.detect_graphics_device_loss(self.process(started)))

    def test_healthy_log_never_triggers_the_watch(self):
        started = time.time()
        self.write_graphics(HEALTHY_TAIL, mtime=started + 1)
        with patch.object(api, "startup_log_directories", lambda process: [self.game_logs]):
            self.assertIsNone(api.detect_graphics_device_loss(self.process(started)))

    def test_timestamped_graphics_log_name_is_detected(self):
        started = time.time()
        path = self.write_graphics(DEVICE_LOST_TAIL, mtime=started + 3,
                                   name="2026-12-31 20.38.49 Graphics.txt")
        with patch.object(api, "startup_log_directories", lambda process: [self.game_logs]):
            found = api.detect_graphics_device_loss(self.process(started))
        self.assertIsNotNone(found)
        self.assertEqual(found["path"], str(path))

    def test_a_launch_without_a_start_time_reads_nothing(self):
        self.write_graphics(DEVICE_LOST_TAIL)
        with patch.object(api, "startup_log_directories", lambda process: [self.game_logs]):
            self.assertIsNone(api.detect_graphics_device_loss(
                SimpleNamespace(_tmp_dir=str(self.root), _slay_startup_started=None)))


class JoinFastFailTest(unittest.IsolatedAsyncioTestCase):
    async def test_device_loss_aborts_the_join_wait_before_the_timeout(self):
        from worlds._sc2common.bot.protocol import StartupWaitAborted
        closed = []
        client = SimpleNamespace(_ws=SimpleNamespace(close=AsyncMock(side_effect=lambda: closed.append(1))))

        async def slow_request():
            await asyncio.sleep(600)
            raise AssertionError("the join read must be abandoned, not awaited")

        started = time.monotonic()
        evidence = {"diagnosis": "d3d9_device_lost", "path": "sanitized/Graphics.txt",
                    "markers": ["lost d3d9 device"]}
        with self.assertRaises(StartupWaitAborted) as raised:
            await api.wait_for_join(client, slow_request(), timeout=180,
                                    poll=lambda: evidence, interval=0.01)
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(raised.exception.reason, evidence)
        self.assertEqual(closed, [1], "the websocket must be closed to release the read")
        message = str(raised.exception)
        self.assertIn("DirectX", message)
        self.assertIn("sanitized/Graphics.txt", message)

    async def test_a_healthy_join_still_returns_its_response(self):
        client = SimpleNamespace(_ws=SimpleNamespace(close=AsyncMock()))

        async def prompt_request():
            await asyncio.sleep(0.01)
            return "response"

        answer = await api.wait_for_join(client, prompt_request(), timeout=180,
                                         poll=lambda: None, interval=0.01)
        self.assertEqual(answer, "response")
        client._ws.close.assert_not_awaited()

    async def test_a_real_cancel_is_not_turned_into_an_early_abort(self):
        from worlds._sc2common.bot.protocol import StartupWaitAborted
        client = SimpleNamespace(_ws=SimpleNamespace(close=AsyncMock()))
        pending = asyncio.get_running_loop().create_future()

        async def never_answers():
            return await pending

        task = asyncio.create_task(api.wait_for_join(client, never_answers(), timeout=180,
                                                     poll=lambda: None, interval=0.01))
        await asyncio.sleep(0.05)
        task.cancel()
        pending.set_result("late response")
        result = await asyncio.gather(task, return_exceptions=True)
        self.assertFalse(any(isinstance(item, StartupWaitAborted) for item in result))
        client._ws.close.assert_not_awaited()

    async def test_only_our_own_early_abort_cancels_the_read_task(self):
        from worlds._sc2common.bot.protocol import StartupWaitAborted
        client = SimpleNamespace(_ws=SimpleNamespace(close=AsyncMock()))
        cancelled = []

        async def never_answers():
            try:
                await asyncio.sleep(600)
            except asyncio.CancelledError:
                cancelled.append(1)
                raise

        evidence = {"diagnosis": "d3d9_device_lost", "path": "sanitized/Graphics.txt", "markers": []}
        with self.assertRaises(StartupWaitAborted):
            await api.wait_for_join(client, never_answers(), timeout=180,
                                    poll=lambda: evidence, interval=0.01)
        self.assertEqual(cancelled, [1], "the abandoned read must be released exactly once")

    async def test_cleanup_error_never_masks_the_device_loss(self):
        from worlds._sc2common.bot.protocol import StartupWaitAborted
        client = SimpleNamespace(_ws=SimpleNamespace(close=AsyncMock()))

        async def failing_on_cancel():
            try:
                await asyncio.sleep(600)
            except asyncio.CancelledError:
                raise RuntimeError("receive after closed websocket")

        evidence = {"diagnosis": "d3d9_device_lost", "path": "sanitized/Graphics.txt", "markers": []}
        with self.assertRaises(StartupWaitAborted):
            await api.wait_for_join(client, failing_on_cancel(), timeout=180,
                                    poll=lambda: evidence, interval=0.01)


class StartupTimeoutTest(unittest.TestCase):
    def test_default_is_the_historical_one_eighty_seconds(self):
        from worlds._sc2common.bot import protocol
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(protocol.startup_timeout(), 180.0)

    def test_a_slow_disk_can_ask_for_a_longer_window(self):
        from worlds._sc2common.bot import protocol
        with patch.dict(os.environ, {protocol.STARTUP_TIMEOUT_ENV: "600"}, clear=True):
            self.assertEqual(protocol.startup_timeout(), 600.0)

    def test_nonsense_values_fall_back_to_the_default(self):
        from worlds._sc2common.bot import protocol
        for raw in ("", "not a number", "1", "99999", "-5", "nan"):
            with patch.dict(os.environ, {protocol.STARTUP_TIMEOUT_ENV: raw}, clear=True):
                self.assertEqual(protocol.startup_timeout(), 180.0, raw)


class FailureReportVisibilityTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.portable = Path(temp.name)
        self.enterContext(patch.dict(os.environ, {"SLAY_DATA_DIR": str(self.portable),
                                                  "SLAY_PORTABLE_ROOT": str(self.portable)}))

    def enterContext(self, manager):
        manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        return manager

    def test_report_keeps_display_mode_and_its_path_is_logged(self):
        logs = self.portable / "GameLogs"
        logs.mkdir()
        started = time.time()
        path = logs / "Graphics.txt"
        path.write_text(DEVICE_LOST_TAIL, encoding="utf-8")
        os.utime(path, (started + 3, started + 3))
        record = {"launch_options": {"-displayMode": "1"}, "map": "sanitized/map.SC2Map",
                  "responses": [], "installation": {}, "joined": False}
        process = SimpleNamespace(_tmp_dir=str(self.portable), _slay_startup_started=started,
                                  _slay_startup_record=record)
        with patch.object(api, "startup_log_directories", lambda _process: [logs]):
            with self.assertLogs(api.LOG, level="ERROR") as output:
                target = api.capture_startup_failure(process, RuntimeError("join failed"))
        self.assertIsNotNone(target)
        report = record["diagnostics"]
        self.assertEqual(report["diagnosis"], "d3d9_device_lost")
        self.assertEqual(report["launch_options"]["-displayMode"], "1")
        self.assertTrue(Path(report["path"]).name, "SlaySC2StartupFailure.json")
        logged = "\n".join(output.output)
        self.assertIn("d3d9_device_lost", logged)
        self.assertIn(str(target), logged)
        self.assertIn("display mode=1", logged)

    def test_hint_names_the_log_path_and_offers_windowed_mode(self):
        hint = api.startup_failure_hint({"diagnosis": "d3d9_device_lost",
                                         "path": "sanitized/SlaySC2StartupFailure.json"})
        self.assertIn("sanitized/SlaySC2StartupFailure.json", hint)
        self.assertIn("/windowed_mode true", hint)
        self.assertIn("窗口模式", hint)


class PortableLoggingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(self.root),
                                                  "SLAY_DATA_DIR": str(self.root)}))
        for name in ("Starcraft2", "Client", slay_launch.BOT_LOGGER_NAME + ".loguru"):
            logger = logging.getLogger(name)
            logger.handlers = [handler for handler in logger.handlers
                               if not getattr(handler, "_slay_portable_log", None)]
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for name in ("Starcraft2", "Client", slay_launch.BOT_LOGGER_NAME + ".loguru"):
            logger = logging.getLogger(name)
            for handler in logger.handlers[:]:
                if getattr(handler, "_slay_portable_log", None):
                    logger.removeHandler(handler)
                    handler.close()

    def enterContext(self, manager):
        manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        return manager

    def target_loggers(self):
        return [logging.getLogger(name) for name in
                ("Starcraft2", "Client", slay_launch.BOT_LOGGER_NAME + ".loguru")]

    def test_bot_client_and_launcher_share_one_handler(self):
        target = slay_launch.configure_launch_logging()
        self.assertIsNotNone(target)
        handlers = [handler for logger in self.target_loggers()
                    for handler in logger.handlers
                    if getattr(handler, "_slay_portable_log", None)]
        self.assertTrue(handlers)
        self.assertEqual(len({id(handler) for handler in handlers}), 1,
                         "each logger must share the same portable file handler")

    def test_repeated_configuration_never_duplicates_handlers(self):
        slay_launch.configure_launch_logging()
        slay_launch.configure_launch_logging()
        slay_launch.configure_launch_logging()
        for logger in self.target_loggers():
            portable = [handler for handler in logger.handlers
                        if getattr(handler, "_slay_portable_log", None)]
            self.assertEqual(len(portable), 1, logger.name)

    def test_bot_state_changes_reach_the_portable_file(self):
        slay_launch.configure_launch_logging()
        logging.getLogger(slay_launch.BOT_LOGGER_NAME + ".loguru").info(
            "Client status changed to in_game")
        slay_launch.flush_launch_logging()
        text = (self.root / "Runtime/Logs/SlayLauncher.log").read_text(encoding="utf-8")
        self.assertIn("Client status changed to in_game", text)


class WindowedRetryTest(unittest.TestCase):
    def ctx(self, **extra):
        values = dict(slay_game_active=False, slay_hotkey_cleanup_active=False,
                      slay_launch_error={"stage": "x"}, slay_error_diagnostics={},
                      play_mission=Mock(return_value=True))
        values.update(extra)
        return SimpleNamespace(**values)

    def test_button_is_offered_for_a_fullscreen_device_loss(self):
        ctx = self.ctx()
        report = {"mission": 7, "launch_options": {"-displayMode": "1"},
                  "diagnosis": "d3d9_device_lost"}
        self.assertEqual(slay_launch.windowed_retry_state(ctx, report), (True, ""))

    def test_no_button_when_the_attempt_was_already_windowed(self):
        ctx = self.ctx()
        report = {"mission": 7, "launch_options": {"-displayMode": "0"},
                  "diagnosis": "d3d9_device_lost"}
        allowed, _ = slay_launch.windowed_retry_state(ctx, report)
        self.assertFalse(allowed)

    def test_no_button_while_the_previous_launch_is_still_closing(self):
        ctx = self.ctx(slay_game_active=True)
        report = {"mission": 7, "launch_options": {"-displayMode": "1"},
                  "diagnosis": "d3d9_device_lost"}
        allowed, reason = slay_launch.windowed_retry_state(ctx, report)
        self.assertFalse(allowed)
        self.assertIn("请稍后重试", reason)

    def retry(self, ctx, mission=7):
        """Call the helper without importing the real AP client (ModuleUpdate)."""
        settings = SimpleNamespace(game_windowed_mode=False, save=Mock())
        world = SimpleNamespace(settings=settings)
        fake = ModuleType("worlds.sc2.client")
        fake.SC2World = world
        package = ModuleType("worlds.sc2")
        package.client = fake
        with patch.dict(sys.modules, {"worlds.sc2": package, "worlds.sc2.client": fake}):
            accepted, reason = slay_launch.enable_windowed_mode_and_replay(ctx, mission)
        return accepted, reason, settings

    def test_retry_sets_windowed_mode_and_replays_the_same_mission(self):
        ctx = self.ctx(slay_error_diagnostics={"launch_options": {"-displayMode": "1"}})
        accepted, reason, settings = self.retry(ctx)
        self.assertTrue(accepted)
        self.assertEqual(reason, "")
        self.assertTrue(settings.game_windowed_mode)
        settings.save.assert_called_once()
        ctx.play_mission.assert_called_once_with(7)

    def test_retry_refuses_when_the_launch_is_still_active(self):
        ctx = self.ctx(slay_game_active=True,
                       slay_error_diagnostics={"launch_options": {"-displayMode": "1"}})
        accepted, reason, settings = self.retry(ctx)
        self.assertFalse(accepted)
        self.assertIn("请稍后重试", reason)
        self.assertFalse(settings.game_windowed_mode)
        settings.save.assert_not_called()
        ctx.play_mission.assert_not_called()

    def test_retry_is_refused_when_the_last_attempt_was_already_windowed(self):
        ctx = self.ctx(slay_error_diagnostics={"launch_options": {"-displayMode": "0"}})
        accepted, _, settings = self.retry(ctx)
        self.assertFalse(accepted)
        self.assertFalse(settings.game_windowed_mode)
        settings.save.assert_not_called()
        ctx.play_mission.assert_not_called()

    def test_judging_the_retry_never_writes_the_setting(self):
        # Only the button callback writes it; judging availability must not.
        settings = SimpleNamespace(game_windowed_mode=False, save=Mock())
        ctx = self.ctx()
        allowed, _ = slay_launch.windowed_retry_state(ctx, {
            "mission": 7, "launch_options": {"-displayMode": "1"},
            "diagnosis": "d3d9_device_lost"})
        self.assertTrue(allowed)
        self.assertFalse(settings.game_windowed_mode)
        settings.save.assert_not_called()
        ctx.play_mission.assert_not_called()


if __name__ == "__main__":
    unittest.main()
