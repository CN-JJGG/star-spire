"""子进程入口契约：只断言拼装结果，绝不启动 session.py（那会连 SC2）。"""
from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
from slay_web import paths, session_proc


class SessionProcContractTest(unittest.TestCase):
    def test_command_starts_with_python_and_entry(self) -> None:
        cmd = session_proc.command(Path("某存档"), None)
        self.assertGreaterEqual(len(cmd), 5, f"command() 参数过少：{cmd}")
        python = Path(cmd[0])
        self.assertTrue(python.is_file(), f"command()[0] 必须是存在的 python：{cmd[0]!r}")
        self.assertIn("python", python.name.lower(), f"command()[0] 不像 python 可执行文件：{cmd[0]!r}")
        self.assertEqual(cmd[1:3], ["-X", "utf8"], f"command() 应显式启用 UTF-8，实际 {cmd[1:3]}")
        entry = Path(cmd[3])
        self.assertTrue(entry.is_file(), f"command()[3] 必须是存在的 entry.py：{cmd[3]!r}")
        self.assertEqual(entry.name, "entry.py", f"command()[3] 应为 entry.py，实际 {entry.name!r}")
        self.assertEqual(entry.resolve(), session_proc.ENTRY.resolve(),
                         "command() 应执行 slay_web/entry.py")
        self.assertEqual(cmd[4], "某存档", "run_dir 应作为第一个位置参数传给 entry.py")

    def test_checkpoint_is_appended(self) -> None:
        cmd = session_proc.command(Path("saves"), "checkpoint.slay")
        self.assertEqual(cmd[-1], "checkpoint.slay", f"checkpoint 应追加为最后一个参数：{cmd}")
        self.assertEqual(session_proc.command(Path("saves"), None)[-1], "saves",
                         "没有 checkpoint 时最后一段应是 run_dir")

    def test_environment_contract(self) -> None:
        with mock.patch.dict(os.environ, {"KIVY_HOME": "C:/kivy"}, clear=False):
            env = session_proc.environment()
        parts = env.get("PYTHONPATH", "").split(os.pathsep)
        self.assertIn(str(paths.RUNTIME), parts, f"PYTHONPATH 应包含 RUNTIME，实际 {parts}")
        self.assertIn(str(paths.ROOT), parts, f"PYTHONPATH 应包含 ROOT，实际 {parts}")
        self.assertEqual(env.get("PYTHONIOENCODING"), "utf-8", "子进程必须用 UTF-8 输出")
        self.assertNotIn("KIVY_HOME", env, "environment() 必须清掉 KIVY_HOME，否则会去加载 Kivy")
        self.assertEqual(env.get("SLAY_PORTABLE_ROOT"), str(paths.ROOT),
                         "SLAY_PORTABLE_ROOT 应指向项目根")
