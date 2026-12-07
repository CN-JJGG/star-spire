"""回归：单个动作处理器抛异常只回一帧 notice，不结束整局（dev/build/state-actions.md §5）。

不 import app/session.py（导入时会把 stdout 换成 stderr，且它依赖 Archipelago 引擎）。
按 AST 取出 session() 里那个「读 stdin → dispatch → emit」的循环节点，用桩 dispatch/emit/env
执行它：跑的是磁盘上的真循环体，被替换的只有游戏侧。
"""
from __future__ import annotations

import ast
import asyncio
import inspect
import json
import textwrap
import unittest
from types import SimpleNamespace

import _support  # noqa: F401
from slay_web import paths


def compile_action_loop(namespace: dict) -> object:
    """把 session() 的动作循环编译成 async 函数，globals 用调用方给的桩。"""
    tree = ast.parse(paths.SESSION.read_text(encoding="utf-8-sig"))
    for node in ast.walk(tree):
        if isinstance(node, ast.While) and "to_thread" in ast.unparse(node.test):
            break
    else:
        raise AssertionError("app/session.py 里找不到读 stdin 的动作循环")
    source = "async def action_loop():\n" + textwrap.indent(ast.unparse(node), "    ")
    exec(compile(source, str(paths.SESSION), "exec"), namespace)
    return namespace["action_loop"]


class DispatchGuardTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_failing_handler_emits_a_notice_and_the_loop_continues(self) -> None:
        frames: list[dict] = []
        lines = [json.dumps({"action": "explode"}) + "\n",
                 json.dumps({"action": "after"}) + "\n", ""]

        def emit(event: str, **fields) -> None:
            frames.append({"event": event, **fields})

        def dispatch(action, payload):
            def handler(env, command) -> None:
                if action == "explode":
                    raise KeyError("key")          # events.event_detail 缺 key 的形状
                emit("notice", message="ok:" + str(action))
            return handler

        namespace = {
            "asyncio": asyncio, "inspect": inspect, "json": json,
            "logging": SimpleNamespace(exception=lambda *args, **kwargs: None),
            "sys": SimpleNamespace(stdin=SimpleNamespace(readline=lambda: lines.pop(0))),
            "emit": emit, "dispatch": dispatch, "running": lambda: False,
            "battle_committed": lambda *args: False, "BATTLE_LOCK_NOTICE": "locked",
            "_FACILITY_AND_SHOP_ACTIONS": frozenset(),
            "env": SimpleNamespace(stop=False),
        }
        await compile_action_loop(namespace)()

        self.assertEqual([frame["event"] for frame in frames], ["notice", "notice"],
                         f"失败的动作要回 notice，后面的动作照常处理：{frames}")
        self.assertIn("动作执行失败（explode）", frames[0]["message"])
        self.assertEqual(frames[1]["message"], "ok:after")
