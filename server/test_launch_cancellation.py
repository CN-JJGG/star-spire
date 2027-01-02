"""Cancelling a launch aborts its file worker at a safe checkpoint and retries wait for it."""
import asyncio
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(AP))
import slay_launch
import slay_mapcache


class LaunchCancellationTest(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_signals_worker_and_clears_pending(self):
        ctx = SimpleNamespace(slay_launch_progress=Mock())
        entered = asyncio.Event()
        aborted = []
        loop = asyncio.get_running_loop()

        def prepare(*_args, progress=None):
            loop.call_soon_threadsafe(entered.set)
            while not slay_launch.preparation_cancelled():
                time.sleep(.005)
            aborted.append(True)
            raise slay_mapcache.PreparationCancelled("cancelled")

        with patch.object(slay_launch, "prepare_files", prepare):
            slay_launch.stage(ctx, "files", preparing=True)
            task = ctx.sc2_run_task = asyncio.create_task(slay_launch._prepare_map(ctx))
            await asyncio.wait_for(entered.wait(), 2)
            self.assertTrue(slay_launch.cancel_preparation(ctx, ctx.slay_launch_cancel_token))
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, 2)
            await asyncio.wait_for(
                asyncio.gather(ctx.slay_file_preparation, return_exceptions=True), 2)
        self.assertFalse(slay_launch.files_pending(ctx))
        self.assertEqual(aborted, [True])

    async def test_retry_waits_for_cancelled_worker_then_prepares_again(self):
        ctx = SimpleNamespace(slay_launch_progress=Mock())
        entered = asyncio.Event()
        release = threading.Event()
        calls = []
        loop = asyncio.get_running_loop()

        def prepare(*args, progress=None):
            calls.append(args)
            if len(calls) == 1:
                loop.call_soon_threadsafe(entered.set)
                release.wait(5)
                return "old"
            return "new"

        with patch.object(slay_launch, "prepare_files", prepare):
            slay_launch.stage(ctx, "files", preparing=True)
            first = ctx.sc2_run_task = asyncio.create_task(slay_launch._prepare_map(ctx, "first"))
            await asyncio.wait_for(entered.wait(), 2)
            self.assertTrue(slay_launch.cancel_preparation(ctx, ctx.slay_launch_cancel_token))
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(first, 2)
            self.assertTrue(slay_launch.files_pending(ctx))
            second = asyncio.create_task(slay_launch._prepare_map(ctx, "second"))
            await asyncio.sleep(.05)
            self.assertFalse(second.done())
            self.assertEqual(calls, [("first",)])
            release.set()
            self.assertEqual(await asyncio.wait_for(second, 2), "new")
            self.assertEqual(calls, [("first",), ("second",)])
            self.assertFalse(slay_launch.files_pending(ctx))


class MapCacheCancelTest(unittest.TestCase):
    def test_cancel_callback_aborts_compilation_and_sink_restores(self):
        with self.assertRaises(slay_mapcache.PreparationCancelled):
            with slay_mapcache.progress_sink(None, cancelled=lambda: True):
                slay_mapcache._check_cancel()
        with slay_mapcache.progress_sink(None):
            slay_mapcache._check_cancel()


if __name__ == "__main__":
    unittest.main()
