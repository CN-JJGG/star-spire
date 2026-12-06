"""后端动作路径不许把 Kivy 拖进来：以「进入一个事件房间」的最小路径做导入 guard。

静态闭包由 web/scripts/kivy_reachability.py --actions 负责；这里证明真正跑一次
事件选择流程（桩规则/桩上下文，不连 SC2）时，kivy/kivymd 一次都没被导入。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _support import BACKEND, ROOT  # noqa: E402

RUNTIME = ROOT / "Runtime" / "Archipelago"

GUARD = r'''
import asyncio, contextlib, importlib.abc, sys, types

class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"kivy", "kivymd"}:
            raise RuntimeError("KIVY_IMPORTED " + fullname)
        return None

sys.meta_path.insert(0, Block())

from slay_web import actions
import event_copy, primal_chamber
import slay_events, slay_expedition, slay_initial_relics, slay_adventure_gear
import slay_battle_supplies, slay_run_options, slay_developer_events
import slay_launch, slay_game_init, slay_zhcn

class Emit:
    def __init__(self): self.frames = []
    def __call__(self, event, **kw): self.frames.append((event, kw))

class Rules:
    def current_frontier(self, ctx): return [7]
    def can_launch(self, ctx, mid): return mid == 7
    def node(self, ctx, mid): return {"room_type": "event"}
    def credits(self, ctx): return 800
    def _logic_owned_item_counts(self, ctx): return {}

RECORD = {"event_id": "guard_event", "title_zh": "守卫事件", "hold_on_count": 0,
          "options": [{"id": "a", "title_zh": "选项", "outcome_zh": "结果", "gain": 5}]}

class Events:
    def encounter(self, ctx, mid, preview=False): return dict(RECORD)
    def resolve(self, ctx, mid, option): return True
    def option_available(self, rules, ctx, option): return False
    def saved_event_definition(self, rec):
        return "guard", {"description": ("en", "zh"), "scene_art": ""}

env = types.SimpleNamespace(
    rules=Rules(), ctx=types.SimpleNamespace(),
    events=Events(), expedition=None, gear=None, supply_cache=None,
    emit=Emit(), running=lambda: False, report=lambda: None,
    standard_gift=lambda: False, show_briefing=lambda *a: None,
    start_practice=lambda *a: None, read_scope=lambda ctx: contextlib.nullcontext(),
    developer_enabled=False, active_developer_mid=None, free_select=False, free_ids=set())

payload = {"action": "choose", "mission": 7, "option": "a"}
asyncio.run(actions.dispatch("choose", payload)(env, payload))
assert any(event == "choices" for event, _ in env.emit.frames), env.emit.frames
assert "kivy" not in sys.modules and "kivymd" not in sys.modules
print("KIVY_GUARD_OK")
'''


class KivyFreeActions(unittest.TestCase):
    def test_event_room_path_imports_no_kivy(self):
        portable = RUNTIME.parent / "Python" / "python.exe"
        exe = str(portable) if portable.is_file() else sys.executable
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env.pop("KIVY_HOME", None)
        # 便携运行时带 ._pth，PYTHONPATH 会被忽略，路径只能自己塞进 sys.path。
        prelude = "import sys\nsys.path[:0] = [%s]\n" % ", ".join(
            json.dumps(str(path)) for path in (RUNTIME, ROOT, BACKEND))
        result = subprocess.run(
            [exe, "-X", "utf8", "-c", prelude + GUARD], cwd=str(RUNTIME), env=env,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr[-2000:])
        self.assertIn("KIVY_GUARD_OK", result.stdout)


if __name__ == "__main__":
    unittest.main()
