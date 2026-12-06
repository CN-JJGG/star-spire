"""L2：冒险完成总结的真帧 —— 正文是 slay_expedition.summary(s, ctx) 的原文。

Kivy 在 build_mission_table 末尾弹它（slay_command_ui.py:1617-1626）；Web 侧按同一组事实在
session.py 的 route emit 里判（adventure + 旅程已载入 + 没有前沿节点 + 没有待领的战中补给），
正文原样从 summary() 取 —— 前端不再按 missions/unclaimed 拼数字。
这里跑真 summary()，确认 route emit 声明了 summary，并确认「已完成」那条 fixture 与它同形。

跑法：Runtime/Python/python.exe -m unittest discover -s web/tests -v
"""
from __future__ import annotations

import json
import unittest
from types import SimpleNamespace

import _env  # noqa: F401  （把 web/backend 与 Runtime/Archipelago 放进 sys.path）
import _support  # noqa: E402
import slay_expedition  # noqa: E402
import slay_zhcn  # noqa: E402

FIXTURE = _support.ROOT / "web" / "frontend" / "src" / "fixtures" / "summary.json"


def sample_summary(language: str = "zhCN") -> str:
    """跑真 summary()：七个已完成节点（含六种房间）+ 一笔转卖，字面语言可指定。

    节点上的 room_type 缺省 = 战斗房（slay_expedition.py:1007 的 Counter 键），
    军费 = starting_credits + 各节点 credit_reward + rooms.credit_bonus - 转卖退款（:1009-1011）。
    """
    previous = slay_zhcn.LANGUAGE
    slay_zhcn.LANGUAGE = language
    try:
        state = {"rooms": {
            "credit_bonus": 50,
            "expedition": {"sales": [["Marine", 60]],
                           "acquired": {"items": 5, "units": 2, "upgrades": 1}},
        }}
        nodes = {
            1: {"credit_reward": 120},                       # 没有 room_type = 普通关卡
            2: {"high_risk": True, "credit_reward": 80},
            3: {"boss": True, "credit_reward": 200},
            4: {"room_type": "chest", "credit_reward": 40},
            5: {"room_type": "event"},
            6: {"room_type": "merchant"},
            7: {"credit_reward": 60},
        }
        rules = SimpleNamespace(completed_mission_ids=lambda ctx: list(nodes),
                                nodes=lambda ctx: nodes,
                                state=lambda ctx: state)
        return slay_expedition.summary(rules, SimpleNamespace(slay_config={"starting_credits": 300}))
    finally:
        slay_zhcn.LANGUAGE = previous


def label_of(line: str) -> str:
    """summary() 的行是「标签: 值」；军费行是「累计获得军费：N」（slay_expedition.py:1013-1015）。"""
    cut = [at for at in (line.find(": "), line.find("：")) if at >= 0]
    return line[: min(cut)] if cut else line


def value_of(line: str) -> str:
    cut = [at for at in (line.find(": "), line.find("：")) if at >= 0]
    return line[min(cut) + 1 :].strip() if cut else ""


class SummaryShape(unittest.TestCase):
    """真 summary() 的十一行：标题 + 累计军费 + 六种房间 + 三种获得项。"""

    def test_lines_follow_the_kivy_layout(self):
        self.assertEqual(sample_summary().split("\n"), [
            "旅程结算",
            "累计获得军费：790",          # 300 起始 + 500 关卡奖励 + 50 房间奖励 - 60 转卖退款
            "普通关卡: 2", "高危关卡: 1", "BOSS关卡: 1",
            "军需补给点: 1", "信号点: 1", "小贩站: 1",
            "获得军需品: 5", "获得单位: 2", "获得升级: 1",
        ])

    def test_language_switches_the_labels_only(self):
        english = sample_summary("enUS").split("\n")
        self.assertEqual(english[0], "Journey Results")
        self.assertEqual(english[1], "Total credits earned: 790")
        self.assertEqual([label_of(line) for line in english[2:]],
                         ["Normal battles", "High-risk battles", "Boss battles",
                          "Supply caches", "Signals", "Merchants",
                          "Items acquired", "Units acquired", "Upgrades acquired"])


class SummaryEmitPoint(unittest.TestCase):
    """route emit 必须声明 summary —— check-fixtures 扫的就是这些关键字参数。"""

    @classmethod
    def setUpClass(cls):
        cls.checker = _support.load_check_fixtures()

    def test_route_emit_declares_summary(self):
        keys = self.checker.collect()["route"]["keys"]
        self.assertIn("summary", keys, "session.py 的 route emit 缺 summary（冒险完成总结正文）")


class CompletedFixture(unittest.TestCase):
    """「已完成」那条 fixture：一局打完的 route 快照，正文与真 summary() 同一个形状。"""

    def setUp(self):
        self.frame = json.loads(FIXTURE.read_text("utf-8"))
        self.lines = self.frame.get("summary", "").split("\n")

    def test_it_is_a_finished_run(self):
        self.assertEqual(self.frame["event"], "route")
        self.assertIs(self.frame["adventureMode"], True,
                      "Kivy 只在 adventure_mode 下弹总结（slay_command_ui.py:1619）")
        self.assertEqual(self.frame["missions"], [], "没有前沿节点才会结算")
        self.assertEqual(self.frame["pending"], [])
        self.assertEqual(self.frame["unclaimed"], 0)

    def test_body_has_the_labels_the_real_summary_emits(self):
        real = sample_summary().split("\n")
        self.assertEqual(len(self.lines), len(real), "fixture 的正文行数必须与 summary() 一致")
        self.assertEqual([label_of(line) for line in self.lines],
                         [label_of(line) for line in real],
                         "fixture 的标签必须与 summary() 的同一组，别手写正文")

    def test_values_are_numbers(self):
        for line in self.lines[1:]:
            self.assertTrue(value_of(line).isdigit(), f"「{line}」的值必须是数字（summary() 只发计数）")
