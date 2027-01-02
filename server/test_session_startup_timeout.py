"""Save-load startup watchdog: silent child closes at 60s, working child at 240s."""
from __future__ import annotations

import asyncio
import contextlib
import subprocess
import sys
import unittest
from unittest.mock import patch

from slay_web import session


async def wait_until(predicate, timeout: float = 5.0) -> None:
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.01)


class SessionStartupTimeoutTest(unittest.IsolatedAsyncioTestCase):
    def spawn(self, script: str) -> subprocess.Popen[str]:
        proc = subprocess.Popen(
            [sys.executable, "-B", "-u", "-c", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.addCleanup(self.cleanup_process, proc)
        return proc

    @staticmethod
    def cleanup_process(proc: subprocess.Popen[str]) -> None:
        if proc.poll() is None:
            proc.kill()
        with contextlib.suppress(Exception):
            proc.wait(timeout=5)

    async def test_silent_child_times_out_after_idle_deadline_and_reports_error(self):
        proc = self.spawn("import time; time.sleep(30)")
        item = session.Session("s", "run", None, None, False)
        with (
            patch.object(session, "STARTUP_IDLE_TIMEOUT", 0.25),
            patch.object(session, "STARTUP_WORKING_TIMEOUT", 5.0),
            patch.object(session.process, "start", return_value=proc),
        ):
            await item.start()
            await wait_until(lambda: any(f.get("event") == "error" for f in item.frames))
        error = next(f for f in item.frames if f.get("event") == "error")
        self.assertIn("没有任何输出", error["message"])
        self.assertTrue(item.startup_timed_out)
        await wait_until(lambda: item.closed is True)

    async def test_working_child_is_not_cut_at_idle_deadline_but_at_working_deadline(self):
        script = (
            "import json, time\n"
            "while True:\n"
            "    print(json.dumps({'event': 'loading', 'stage': '正在启动', 'percent': 10}), flush=True)\n"
            "    time.sleep(0.05)\n"
        )
        proc = self.spawn(script)
        item = session.Session("s", "run", None, None, False)
        with (
            patch.object(session, "STARTUP_IDLE_TIMEOUT", 0.3),
            patch.object(session, "STARTUP_WORKING_TIMEOUT", 0.9),
            patch.object(session.process, "start", return_value=proc),
        ):
            await item.start()
            await asyncio.sleep(0.45)
            self.assertFalse(item.startup_timed_out)
            self.assertFalse(item.closed)
            await wait_until(lambda: any(f.get("event") == "error" for f in item.frames))
        error = next(f for f in item.frames if f.get("event") == "error")
        self.assertIn("仍未完成", error["message"])
        self.assertTrue(item.startup_timed_out)
        await wait_until(lambda: item.closed is True)

    async def test_output_followed_by_ready_disables_watchdog(self):
        script = (
            "import json, time\n"
            "print(json.dumps({'event': 'loading', 'stage': '正在启动', 'percent': 20}), flush=True)\n"
            "time.sleep(0.35)\n"
            "print(json.dumps({'event': 'route'}), flush=True)\n"
            "time.sleep(30)\n"
        )
        proc = self.spawn(script)
        item = session.Session("s", "run", None, None, False)
        with (
            patch.object(session, "STARTUP_IDLE_TIMEOUT", 0.2),
            patch.object(session, "STARTUP_WORKING_TIMEOUT", 0.6),
            patch.object(session.process, "start", return_value=proc),
        ):
            await item.start()
            await wait_until(lambda: any(f.get("event") == "route" for f in item.frames))
            await asyncio.sleep(0.5)
            self.assertTrue(item.startup_ready)
            self.assertFalse(item.startup_timed_out)
            self.assertFalse(any(f.get("event") == "error" for f in item.frames))
        proc.kill()
        await wait_until(lambda: item.closed is True)


if __name__ == "__main__":
    unittest.main()
