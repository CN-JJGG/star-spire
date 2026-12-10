"""Shutdown tests use disposable Python children, never the runtime or a Run."""
from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.request import urlopen
from unittest.mock import patch

from slay_web import session


class SessionShutdownTest(unittest.IsolatedAsyncioTestCase):
    async def start_child(self, script: str) -> session.Session:
        proc = subprocess.Popen(
            [sys.executable, "-u", "-c", script], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
        )
        self.addCleanup(self.reap, proc)
        item = session.Session("test", "test", None, None, False)
        with patch.object(session.process, "start", return_value=proc):
            await item.start()
        self.addAsyncCleanup(item.kill)
        return item

    @staticmethod
    def reap(proc: subprocess.Popen) -> None:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=3)

    async def test_shared_cleanup_survives_cancel_and_drains_both_pipes(self):
        item = await self.start_child("""
import json, sys, time
assert json.loads(sys.stdin.readline()) == {'action': 'save', 'name': 'test'}
assert json.loads(sys.stdin.readline()) == {'action': 'close'}
assert sys.stdin.read() == ''  # No duplicate close and the pipe is closed.
for index in range(400):
    print(json.dumps({'event': 'progress', 'index': index}))
    print(f'drain stderr {index}', file=sys.stderr)
time.sleep(0.2)
print('{"event":"saved"}')
print('final stderr', file=sys.stderr)
""")
        item.send({"action": "save", "name": "test"})
        first = asyncio.create_task(item.kill())
        await asyncio.sleep(0)
        shared = item.begin_shutdown()
        self.assertIs(item.begin_shutdown(), shared)
        self.assertEqual(session.SHUTDOWN_TIMEOUT, 120)
        with self.assertRaises(session.Closed):
            item.send({"action": "save"})
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.assertEqual(await asyncio.wait_for(item.kill(), 8), 0)
        self.assertFalse(item.shutdown_timed_out)
        self.assertEqual(sum(f["event"] == "progress" for f in item.frames), 400)
        self.assertIn({"event": "saved"}, item.frames)
        self.assertIn({"event": "console", "message": "final stderr"}, item.frames)
        self.assertEqual(item.frames[-1], {"event": "closed", "code": 0})
        self.assertEqual(sum(f["event"] == "closed" for f in item.frames), 1)
        self.assertEqual(await item.kill(), 0)

    async def test_natural_exit_drains_final_stderr(self):
        item = await self.start_child("""
import os, sys, time
os.close(sys.stdout.fileno())
time.sleep(0.1)
print('trailing log', file=sys.stderr)
raise SystemExit(7)
""")
        while not item.closed:
            await asyncio.wait_for(item.changed.wait(), 5)
        self.assertEqual(item.frames, [
            {"event": "console", "message": "trailing log"},
            {"event": "closed", "code": 7},
        ])
        self.assertEqual(await item.kill(), 7)
        self.assertFalse(item.shutdown_timed_out)

    async def test_blocked_stdin_does_not_prevent_timeout_or_close(self):
        item = await self.start_child("import time; time.sleep(60)")
        with patch.object(session, "PENDING_ACTIONS", 1), patch.object(session, "SHUTDOWN_TIMEOUT", 0.15):
            # More than the pipe can hold; the child never reads either line.
            item.send({"action": "console", "text": "x" * (1024 * 1024)})
            async with asyncio.timeout(3):
                while item._input.qsize():
                    await asyncio.sleep(0.01)
            item.send({"action": "refresh"})
            with self.assertRaises(session.Busy):
                item.send({"action": "refresh"})
            code = await asyncio.wait_for(item.kill(), 5)
        self.assertIsInstance(code, int)
        self.assertNotEqual(code, 0)
        self.assertTrue(item.shutdown_timed_out)
        self.assertEqual(item.proc.poll(), code)
        self.assertEqual(item.frames[-1], {"event": "closed", "code": code})

    async def test_unconfirmed_exit_keeps_session_active_until_child_exits(self):
        item = await self.start_child("import time; time.sleep(60)")
        proc = item.proc
        assert proc is not None
        with (patch.object(session, "SHUTDOWN_TIMEOUT", 0.01),
              patch.object(session, "TERMINATE_TIMEOUT", 0.01),
              patch.object(session, "KILL_TIMEOUT", 0.01),
              patch.object(proc, "terminate", side_effect=PermissionError) as soft,
              patch.object(proc, "kill", side_effect=PermissionError) as hard):
            self.assertIsNone(await asyncio.wait_for(item.kill(), 3))
            soft.assert_called_once()
            hard.assert_called_once()
        self.assertTrue(item.shutdown_timed_out)
        self.assertFalse(item.closed)
        with self.assertRaises(session.Closed):
            item.send({"action": "refresh"})
        proc.kill()
        async with asyncio.timeout(3):
            while not item.closed:
                await item.changed.wait()
        self.assertEqual(await item.kill(), proc.returncode)
        self.assertEqual(item.frames[-1], {"event": "closed", "code": proc.returncode})

    async def test_fixture_close_wakes_pollers_and_rejects_more_actions(self):
        item = session.Session("demo", "demo", None, None, True)
        await item.start()
        changed = item.changed
        item.send({"action": "close"})
        with self.assertRaises(session.Closed):
            item.send({"action": "refresh"})
        await asyncio.wait_for(changed.wait(), 1)
        self.assertEqual(await item.kill(), 0)
        self.assertEqual(item.frames, [{"event": "closed", "code": 0}])


class HostPipeShutdownTest(unittest.TestCase):
    def test_parent_eof_exits_the_backend_after_session_cleanup(self):
        child = """
import json, sys, time
assert json.loads(sys.stdin.readline()) == {'action': 'close'}
time.sleep(0.2)
print('{"event":"saved"}')
"""
        backend = """
import os, subprocess, sys
from unittest.mock import patch

# Match the desktop host: portable Python's isolated mode omits the working directory.
sys.path.insert(0, os.getcwd())
from slay_web import __main__ as cli, session

child = sys.argv.pop(1)
make_app = cli.make_app

def with_test_session(fixtures):
    app = make_app(fixtures)
    item = session.Session('test', 'test', None, None, False)

    async def start(app):
        proc = subprocess.Popen([sys.executable, '-u', '-c', child], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8')
        with patch.object(session.process, 'start', return_value=proc):
            await item.start()
        app['sessions'].items[item.sid] = item

    async def verify(app):
        assert item.closed and item.code == 0, item.frames
        assert {'event': 'saved'} in item.frames, item.frames
        print('cleanup verified')

    app.on_startup.append(start)
    app.on_cleanup.append(verify)
    return app

cli.make_app = with_test_session
cli.main()
"""
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with subprocess.Popen(
            [sys.executable, "-B", "-c", backend, child, "--port", str(port), "--parent-stdin"],
            cwd=Path(__file__).resolve().parent,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ) as proc:
            try:
                deadline = time.monotonic() + 8
                while True:
                    if proc.poll() is not None:
                        self.fail(proc.stderr.read().decode("utf-8", errors="replace"))
                    try:
                        with urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1) as response:
                            health = json.load(response)
                            self.assertEqual(health["pid"], proc.pid)
                            self.assertEqual(health["sessions"], 1)
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(0.05)
                stdout, stderr = proc.communicate(timeout=8)  # No input: close the private pipe with EOF.
                self.assertEqual(proc.returncode, 0, stderr.decode("utf-8", errors="replace"))
                self.assertIn(b"cleanup verified", stdout)
            finally:
                if proc.poll() is None:
                    proc.kill()
