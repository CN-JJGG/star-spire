"""命令帮助的参数签名：后端从 inspect.signature 现取（与 slay_console.py:56-63 同一套规则）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import make_env  # noqa: E402
from slay_web import actions  # noqa: E402


class Processor:
    """桩掉 session.py:126 的 ctx.command_processor()：真实现是带 .commands 的 CommandProcessor。"""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.commands = {
            "connect": self.cmd_connect,
            "ready": self.cmd_ready,
            "option": self.cmd_option,
            "span": self.cmd_span,
        }

    def __call__(self, text: str) -> None:
        self.calls.append(text)

    def cmd_connect(self, address: str = "") -> bool:
        return True

    def cmd_ready(self) -> bool:
        return True

    def cmd_option(self, option_name: str = "", option_value: str = "") -> None:
        return None

    def cmd_span(self, step: int, note: str = "") -> bool:
        return True


def call(env, text):
    """按 session.py:333 派发 console 动作（处理器是 actions/console.py 的原代码）。"""
    payload = {"action": "console", "text": text}
    return actions.dispatch("console", payload)(env, payload)


class ConsoleHelpTest(unittest.TestCase):
    def test_empty_text_returns_the_signature_table(self):
        env = make_env()
        env.processor = Processor()
        call(env, "")
        frame = env.emit.one("console")
        self.assertEqual(frame["commands"], [
            {"name": "connect", "signature": "[服务器地址]"},
            {"name": "ready", "signature": ""},
            {"name": "option", "signature": "[选项名称] [选项值]"},
            {"name": "span", "signature": "<step> [note]"},
        ], "签名直取 inspect.signature：有默认值用方括号，没有用尖括号，PARAM_ZH 只换中文名")
        self.assertEqual(env.processor.calls, [], "取命令表不该把空命令交给处理器")
        self.assertNotIn("message", frame, "命令表帧不是日志行")

    def test_help_command_gets_the_table_and_still_runs(self):
        env = make_env()
        env.processor = Processor()
        call(env, "/help")
        self.assertEqual(env.processor.calls, ["/help"], "/help 仍要交给处理器打印帮助正文")
        self.assertEqual(env.emit.names(), ["console"], "/help 同时把命令表带给前端")

    def test_a_plain_command_emits_no_frame(self):
        env = make_env()
        env.processor = Processor()
        call(env, "?hint")
        self.assertEqual(env.processor.calls, ["?hint"])
        self.assertEqual(env.emit.names(), [], "普通命令只走处理器，不夹带命令表")
