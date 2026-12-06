"""L2：分解（salvage）、练习模式（practice）与 launch 被拒的提示。

三条都是 2026-12-06 的 parity 收口项：
* 分解 —— Kivy slay_command_ui.py:546-548 的显示条件 + :558-584 的确认框；
* 练习 —— session.py:100-102 的 practice 分支（入口参数 --developer-play，session.py:379）；
* launch accepted=false —— 后端 battle.py 必须给一句人话，不许静默。

真 handler（web/backend/slay_web/actions/*.py）+ 桩 env（_env.py）；德哈卡基因模块与控制台命令
换成替身，断言的是「把哪个键交给真函数、文案是否原样带回」。
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import Ctx, Rules, make_env  # noqa: E402
from slay_web import actions  # noqa: E402


def call(action, env, payload):
    return actions.dispatch(action, payload)(env, payload)


class Genetics:
    """slay_dehaka_genetics 的替身：salvage / salvage_choices / enabled 三个入口。"""

    def __init__(self, names=("跳虫",), text="分解获得：力量器官 ×1", enabled=True) -> None:
        self.names = set(names)
        self.text = text
        self.enabled_ = enabled
        self.calls: list[str] = []

    def enabled(self, ctx) -> bool:
        return self.enabled_

    def salvage_choices(self, s, ctx):
        return sorted(self.names)

    def salvage(self, s, ctx, unit_name):
        self.calls.append(unit_name)
        return True, self.text, {"items": []}


def inventory_page(rows, tokens):
    return SimpleNamespace(snapshot=lambda: {"rows": [dict(row) for row in rows], "primal": False, "summary": ""},
                           tokens=dict(tokens))


def inv_env(page, genetics=None):
    rules = Rules()
    rules.state_ready = lambda ctx: True
    patches = mock.patch.dict(sys.modules, {"slay_dehaka_genetics": genetics or Genetics()})
    return rules, patches


class SalvageActions(unittest.TestCase):
    ROWS = [
        {"name": "跳虫", "title": "跳虫", "token": "t-unit"},
        {"name": "战斗补给", "title": "战斗补给", "token": "t-gear"},
        {"name": "战斗效果", "title": "战斗效果", "token": ""},
    ]
    TOKENS = {
        "t-unit": ("inventory", 0, "跳虫", "", None),      # inventory.py:89 的账本形状
        "t-gear": ("support", 0, "combat_1", "arm", None),
    }

    def make(self, genetics=None):
        page = inventory_page(self.ROWS, self.TOKENS)
        rules, patches = inv_env(page, genetics)
        env = make_env(inventory=page, rules=rules)
        return env, patches

    def test_rows_carry_salvage_only_when_the_unit_is_in_salvage_choices(self):
        env, patches = self.make()
        with patches:
            call("inventory", env, {"action": "inventory"})
        rows = env.emit.one("inventory")["rows"]
        self.assertEqual([row.get("salvage") for row in rows], [True, False, False],
                         "条件与 Kivy slay_command_ui.py:547 同一处：token 记的机器键在 salvage_choices 里")

    def test_disabled_genetics_leaves_the_frame_untouched(self):
        env, patches = self.make(Genetics(enabled=False))
        with patches:
            call("inventory", env, {"action": "inventory"})
        rows = env.emit.one("inventory")["rows"]
        self.assertTrue(all("salvage" not in row for row in rows),
                        "德哈卡基因没启用时，Kivy 也不显示分解（:547 的 genetics.enabled）")

    def test_salvage_passes_the_machine_key_and_returns_the_text_verbatim(self):
        genetics = Genetics(text="分解获得：尖刺器官 ×1")
        env, patches = self.make(genetics)
        with patches:
            call("salvage", env, {"action": "salvage", "token": "t-unit"})
        self.assertEqual(genetics.calls, ["跳虫"], "必须把 token 记的机器键交给 genetics.salvage")
        self.assertEqual(env.emit.names(), ["notice", "inventory"], "结果文案 + 刷新后的仓库帧")
        self.assertEqual(env.emit.one("notice")["message"], "分解获得：尖刺器官 ×1",
                         "返回值原样带给前端（Kivy :572 直接把 text 写进弹窗）")

    def test_expired_token_explains_itself(self):
        env, patches = self.make()
        with patches:
            call("salvage", env, {"action": "salvage", "token": "gone"})
        self.assertEqual(env.emit.one("notice")["message"], "这件物资已失效，请重新打开仓库。")
        self.assertIn("inventory", env.emit.names(), "失败也要重发仓库帧，按钮状态才不会卡住")


class FakeStdin:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True

    def is_closing(self) -> bool:
        return self.closed


class FakeStream:
    def __init__(self, lines) -> None:
        self.lines = [line.encode() for line in lines]

    async def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""


class FakeProc:
    """够 actions/practice.py 的 pump 用：stdout 逐行、stdin 可关、wait 立即返回。"""

    def __init__(self, lines) -> None:
        self.stdout = FakeStream(lines)
        self.stdin = FakeStdin()

    async def wait(self) -> int:
        return 0


class PracticeMode(unittest.TestCase):
    """practice 走的是 session.py:100-102 的分支：抄一份 run 目录，再带 --developer-play 起子会话。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name) / "run"
        self.run.mkdir()
        (self.run / "manifest.json").write_text('{"player_name": "p"}', "utf-8")
        (self.run / "run.json").write_text('{"developer_free_select": false}', "utf-8")
        (self.run / "seed.zip").write_bytes(b"zip")
        rules = Rules()
        rules.state_ready = lambda ctx: True
        self.ctx = Ctx()
        self.ctx.mission_id_to_location_ids = {Rules.MID: {0: "Victory"}}
        self.ctx.slay_state = {"rooms": {}}
        self.ctx.checked_locations = {101, 102}
        self.ctx.items_received = [(1, 2, 3)]
        self.rules = rules
        self.env = make_env(rules=rules, ctx=self.ctx, run=self.run, free_select=False)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def start(self, proc_lines, windowed=True):
        self.seen = {}

        async def fake_exec(*args, **kwargs):
            temp = Path(args[4])
            self.seen["args"] = list(args)
            self.seen["run"] = json.loads((temp / "run.json").read_text("utf-8"))
            self.seen["request"] = json.loads((temp / "practice.json").read_text("utf-8"))
            self.seen["state"] = json.loads((temp / "slay_state.json").read_text("utf-8"))
            return FakeProc(proc_lines)

        async def run():
            with mock.patch("asyncio.create_subprocess_exec", fake_exec):
                actions.dispatch("practice", {"action": "practice"})(
                    self.env, {"action": "practice", "mission": Rules.MID, "windowed": windowed})
                await self.env.practice_task

        asyncio.run(run())

    def test_starts_a_child_session_from_a_private_run_copy(self):
        self.start(['{"event": "notice", "message": "子会话提示"}', '{"event": "practice_done"}'])
        self.assertEqual(self.seen["args"][-1], "--developer-play",
                         "session.py:379 认的就是这个参数（slay_free_select.py:36 同一条命令）")
        self.assertTrue(self.seen["run"]["developer_free_select"],
                        "play_local 的入口门槛（slay_free_select.py:85-86）要在副本里放行，原 run 不动")
        self.assertEqual(json.loads((self.run / "run.json").read_text("utf-8")),
                         {"developer_free_select": False}, "原旅程的 run.json 一个字节都不改")
        self.assertEqual(self.seen["request"], {"mission": Rules.MID, "physical": None, "windowed": True,
                                                "checked": [101, 102], "items": [[1, 2, 3]]})
        self.assertEqual(self.seen["state"], {"rooms": {}})
        notices = [frame["message"] for frame in self.env.emit.only("notice")]
        self.assertEqual(notices, ["正在启动练习：不推进旅程，胜利也不计入航线。", "子会话提示",
                                   "练习结束，已返回旅程。"])

    def test_refused_while_a_battle_runs(self):
        self.env.running.active = True
        call("practice", self.env, {"action": "practice", "mission": Rules.MID})
        self.assertEqual(self.env.emit.one("notice")["message"], "关卡进行中，无法开始练习。")
        self.assertFalse(hasattr(self.env, "practice_task"))

    def test_refused_before_the_journey_is_ready(self):
        self.rules.state_ready = lambda ctx: False
        call("practice", self.env, {"action": "practice", "mission": Rules.MID})
        self.assertEqual(self.env.emit.one("notice")["message"], "旅程尚未载入完成，请稍后再试。")

    def test_refused_for_a_mission_outside_the_journey(self):
        call("practice", self.env, {"action": "practice", "mission": 99999})
        self.assertEqual(self.env.emit.one("notice")["message"], "该关卡不在本旅程的任务表里，无法练习。")


class LaunchFeedback(unittest.TestCase):
    """battle.py 的 launch accepted=false：Kivy 是「航线状态」弹窗（slay_mission_briefing.py:344-349），
    Web 至少要有 notice，不许静默。"""

    def room_env(self, accepted):
        ctx = Ctx()
        ctx.mission_id_to_location_ids = {Rules.MID: {0: "Victory"}}
        ctx.play_mission = lambda mid: accepted
        ctx.sc2_run_task = None      # battle.py:183 的 add_done_callback 只在成功时读
        return make_env(rules=Rules(), ctx=ctx, developer_enabled=False, expedition=SimpleNamespace(),
                        supply_cache=SimpleNamespace(), standard_gift=lambda: False,
                        read_scope=lambda ctx: nullcontext(), start_practice=lambda *args: None,
                        show_briefing=lambda *args, **kwargs: None, free_select=False)

    def test_rejected_launch_explains_why(self):
        env = self.room_env(False)
        asyncio.run(call("launch", env, {"action": "launch", "mission": Rules.MID, "windowed": False}))
        self.assertEqual(env.emit.one("launch")["accepted"], False)
        self.assertIn("无法开始任务", env.emit.one("notice")["message"])

    def test_accepted_launch_stays_quiet(self):
        env = self.room_env(True)
        asyncio.run(call("launch", env, {"action": "launch", "mission": Rules.MID, "windowed": False}))
        self.assertEqual(env.emit.only("notice"), [])
        self.assertEqual(env.emit.one("launch")["accepted"], True)


if __name__ == "__main__":
    unittest.main()
