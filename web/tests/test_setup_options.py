"""L2：旅程创建页的六个新选项 —— generate.py 收键 → run.json，非法值给人话拒绝。

真源都在 Kivy 侧：表单位于 slay_launcher.py:1341-1496，提交在 :1903-1914；
generate_run 的形参与归一在 :390-443，落到 run.json 的三个开关在 :538-540。
「随机命名」的名字池在 Runtime/Archipelago/slay_run_names.json（slay_run_names.py:5-9）。
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support
from _support import ROOT

RUNTIME = ROOT / "Runtime" / "Archipelago"
for _path in (str(RUNTIME), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import generate  # noqa: E402
from slay_web.actions import journey  # noqa: E402


def request(**overrides):
    data = {
        "version": 1,
        "mode": "adventure",
        "preset": 2,
        "custom": None,
        "seed": "1",
        "races": ["terran", "zerg", "protoss"],
        "commander": "raynor",
        "choices": 4,
        "player": "L2 选项",
        "name": "L2 选项",
    }
    data.update(overrides)
    return data


class OptionsTest(unittest.TestCase):
    """合法值进 generate_run 的形参；缺省值照抄 Kivy 表单。"""

    def test_defaults_match_the_kivy_form(self):
        options = generate.generation_options(request())
        self.assertEqual(options["game_speed"], "faster")        # slay_launcher.py:66
        self.assertEqual(options["extra_shop_slots"], 0)         # :78
        self.assertFalse(options["start_with_spear"])            # :79
        self.assertFalse(options["start_with_kerrigan"])         # :80
        self.assertFalse(options["always_multi_class"])          # :1370 复选框默认不勾
        self.assertIsNone(options["fog_of_war"])                 # :539 不传就按模式定

    def test_game_speed_is_forwarded(self):
        self.assertEqual(generate.generation_options(request(game_speed="slow"))["game_speed"], "slow")

    def test_extra_shop_slots_is_forwarded(self):
        self.assertEqual(generate.generation_options(request(extra_shop_slots=3))["extra_shop_slots"], 3)

    def test_start_with_spear_is_forwarded(self):
        self.assertIs(generate.generation_options(request(start_with_spear=True))["start_with_spear"], True)

    def test_start_with_kerrigan_is_forwarded(self):
        self.assertIs(generate.generation_options(request(start_with_kerrigan=True))["start_with_kerrigan"], True)

    def test_always_multi_class_is_forwarded(self):
        self.assertIs(generate.generation_options(request(always_multi_class=True))["always_multi_class"], True)

    def test_multi_class_alias_is_forwarded(self):
        # Kivy 的表单键名是 multi_class（slay_launcher.py:1471），生成端形参是 always_multi_class。
        self.assertIs(generate.generation_options(request(multi_class=True))["always_multi_class"], True)

    def test_fog_of_war_is_forwarded(self):
        self.assertIs(generate.generation_options(request(fog_of_war=True))["fog_of_war"], True)

    def test_invalid_game_speed_is_refused(self):
        for value in ("fastest", 5, None):
            with self.assertRaises(ValueError) as ctx:
                generate.generation_options(request(game_speed=value))
            self.assertIn("游戏速度", str(ctx.exception))

    def test_invalid_extra_shop_slots_is_refused(self):
        for value in (-1, 4, "2", True):
            with self.assertRaises(ValueError) as ctx:
                generate.generation_options(request(extra_shop_slots=value))
            self.assertIn("扩展商店栏位", str(ctx.exception))

    def test_invalid_switches_are_refused(self):
        for key, message in (("start_with_spear", "亚顿之矛"),
                             ("start_with_kerrigan", "凯瑞甘"),
                             ("always_multi_class", "工人"),
                             ("multi_class", "工人")):
            for value in ("yes", 1, None):
                with self.assertRaises(ValueError) as ctx:
                    generate.generation_options(request(**{key: value}))
                self.assertIn(message, str(ctx.exception))

    def test_invalid_fog_of_war_is_refused(self):
        for value in ("yes", 1):
            with self.assertRaises(ValueError) as ctx:
                generate.generation_options(request(fog_of_war=value))
            self.assertIn("战争迷雾", str(ctx.exception))


class RealRunTest(unittest.TestCase):
    """真跑生成器：六项各落到 run.json 的顶层字段。

    标准/冒险带指挥官时 slay_launcher.py:421 会强制关掉三项开局特权，
    所以它们只能在无尽模式里验（无尽不选指挥官，fog_of_war 反过来恒为 false）。
    """

    @classmethod
    def setUpClass(cls):
        if importlib.util.find_spec("yaml") is None:
            raise unittest.SkipTest("需要 PyYAML；请用 Runtime/Python 跑测试")
        from worlds.sc2 import slay_launcher

        cls.tmp = tempfile.TemporaryDirectory()
        patch = mock.patch.object(slay_launcher, "runs_root", lambda: Path(cls.tmp.name))
        patch.start()
        cls.addClassCleanup(patch.stop)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.adventure = cls._run("L2 冒险选项", mode="adventure", seed="1",
                                 game_speed="normal", extra_shop_slots=2, fog_of_war=True)
        cls.endless = cls._run("L2 无尽开关", mode="endless", seed="1",
                               start_with_spear=True, start_with_kerrigan=True,
                               always_multi_class=True)

    @classmethod
    def _run(cls, name, **overrides):
        run_dir = journey.generate(request(name=name, **overrides))
        return json.loads((Path(run_dir) / "run.json").read_text("utf-8"))

    def test_game_speed_lands_in_run_json(self):
        self.assertEqual(self.adventure["game_speed"], "normal")
        self.assertEqual(self.endless["game_speed"], "faster")   # 缺省 = DEFAULT_GAME_SPEED

    def test_extra_shop_slots_lands_in_run_json(self):
        self.assertEqual(self.adventure["extra_shop_slots"], 2)
        self.assertEqual(self.endless["extra_shop_slots"], 0)

    def test_fog_of_war_lands_in_run_json(self):
        self.assertIs(self.adventure["fog_of_war"], True)
        self.assertIs(self.adventure["show_future_acts"], False)  # 开迷雾就不预告后续关卡
        self.assertIs(self.endless["fog_of_war"], False)          # slay_launcher.py:539

    def test_start_with_spear_lands_in_run_json(self):
        self.assertIs(self.endless["start_with_spear"], True)

    def test_start_with_kerrigan_lands_in_run_json(self):
        self.assertIs(self.endless["start_with_kerrigan"], True)

    def test_always_multi_class_lands_in_run_json(self):
        self.assertIs(self.endless["always_multi_class"], True)


class NamePoolTest(unittest.TestCase):
    """「随机命名」的前端副本必须与后端池子逐项相同（names.ts 的注释里写了这条约束）。"""

    def test_frontend_pool_matches_backend(self):
        backend = json.loads((RUNTIME / "slay_run_names.json").read_text("utf-8"))
        frontend = json.loads((ROOT / "web" / "frontend" / "src" / "screens" / "setup" / "names.json").read_text("utf-8"))
        self.assertEqual(frontend, {"zhCN": backend["zhCN"], "enUS": backend["enUS"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
