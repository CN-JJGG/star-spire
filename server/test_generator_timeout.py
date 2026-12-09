"""Generator timeout tests spawn disposable Python children, never the runtime or a save."""
from __future__ import annotations

import asyncio
import ctypes
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from slay_web import job, layout, process

STILL_ACTIVE = 259


def alive(pid: int) -> bool:
    if sys.platform == "win32":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    state = Path(f"/proc/{pid}/stat")
    try:
        return state.read_text().split()[2] != "Z"
    except (OSError, IndexError):
        pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def wait_dead(pid: int, timeout: float = 5) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not alive(pid):
            return True
        time.sleep(0.05)
    return False


class GeneratorTimeoutTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="slay-generator-"))

    def tearDown(self) -> None:
        for path in self.tmp.iterdir():
            path.unlink()
        self.tmp.rmdir()

    def start_script(self, script: str) -> subprocess.Popen:
        """Run a throwaway child through the production launcher (isolated job/process group)."""
        with (
            patch.object(process, "command", return_value=[sys.executable, "-u", "-c", script]),
            patch.object(process, "environment", return_value=os.environ.copy()),
            patch.object(layout, "ap_dir", return_value=self.tmp),
        ):
            proc = process.start("generate.py", [], capture=True, isolated=True)
        self.addCleanup(self.reap, proc)
        return proc

    @staticmethod
    def reap(proc: subprocess.Popen) -> None:
        if proc.poll() is None:
            job.kill_tree(proc)
        try:
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        job.release(proc)

    def grandchild_script(self) -> tuple[str, Path]:
        pid_file = self.tmp / "grandchild.pid"
        script = f"""
import subprocess, sys, time
sys.stdin.readline()          # pause until the launcher has assigned this child to its job
grand = subprocess.Popen([sys.executable, "-u", "-c", "import time; time.sleep(60)"])
open({str(pid_file)!r}, "w").write(str(grand.pid))
print("grandchild", flush=True)
time.sleep(60)
"""
        return script, pid_file

    def test_timeout_kills_child_and_grandchild_without_blocking(self):
        script, pid_file = self.grandchild_script()
        proc = self.start_script(script)
        started = time.monotonic()
        with self.assertRaisesRegex(ValueError, "操作超时"):
            process._feed_and_collect(proc, "{}\n", 1.0)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 8, "timeout cleanup must be bounded")
        self.assertIsNotNone(proc.returncode)
        self.assertFalse(alive(proc.pid), "direct child survived the timeout")
        grandchild = int(pid_file.read_text())
        self.assertTrue(wait_dead(grandchild), "grandchild holding the pipes survived the timeout")

    def test_timeout_does_not_kill_a_sibling_generation(self):
        survivor = self.start_script("import time; time.sleep(60)")
        script, _ = self.grandchild_script()
        victim = self.start_script(script)
        with self.assertRaisesRegex(ValueError, "操作超时"):
            process._feed_and_collect(victim, "{}\n", 1.0)
        self.assertTrue(alive(survivor.pid), "isolated cleanup killed another generation")
        job.kill_tree(survivor)
        survivor.wait(timeout=5)
        job.release(survivor)

    def test_generator_timeout_fails_even_if_child_exits_zero(self):
        """The child finishes 0, but its grandchild keeps the pipes open: still a timeout, not a success."""
        pid_file = self.tmp / "lingering.pid"
        script = f"""
import subprocess, sys, time
sys.stdin.readline()
grand = subprocess.Popen([sys.executable, "-u", "-c", "import time; time.sleep(60)"])
open({str(pid_file)!r}, "w").write(str(grand.pid))
print("partial", flush=True)
"""
        proc = self.start_script(script)
        with patch.object(process, "start", return_value=proc):
            with self.assertRaises(ValueError) as caught:
                asyncio.run(process._run_generator([], {}, stage="生成旅程", timeout=1.0))
        self.assertIn("操作超时", str(caught.exception))
        self.assertEqual(proc.returncode, 0)
        self.assertTrue(wait_dead(int(pid_file.read_text())))

    def test_normal_completion_returns_output_and_releases_the_job(self):
        proc = self.start_script('import sys; sys.stdin.readline(); print("done", flush=True)')
        out, err = process._feed_and_collect(proc, "{}\n", 5)
        self.assertEqual(out.strip(), "done")
        self.assertEqual(err, "")
        self.assertEqual(proc.returncode, 0)
        self.assertFalse(hasattr(proc, "_slay_job"), "job handle leaked after a normal generation")


if __name__ == "__main__":
    unittest.main()
