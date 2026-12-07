"""L2：事件场景 / 检查点奖励帧的控件级 parity（清单见 dev/build/parity-battle.md）。

Kivy 侧：
* slay_events.py:332-408 —— 选项效果行（effect()）与事件记录（record_text()）；
* slay_events.py:413-537 —— resolve() 的两条分支：keep_open 的「再撑一会儿」循环（:426-450）与
  终局（:451-557，写 record['selected'] 后由 UI 画 resolved 状态）；
* slay_checkpoint_cards.py:273-307 —— 抽取卡由 token/charges 驱动，卡片字段（标题/说明/品质/类别）
  见 rewards.py:card_fields（slay_checkpoint_cards.card_icon + slay_item_quality.grade）。

React 侧读的正是这几帧：screens/story/Choices.tsx 的 title/story/options[].description/available，
screens/story/Supplies.tsx 的 title/options[].badge/refresh。

这里跑真 handler（web/backend/slay_web/actions/battle.py 的 room()），只把 slay_events 与
event_copy 换成替身 —— 断言的是「帧里必须有什么键、值怎么拼」，不是替身的行为。
"""
from __future__ import annotations

import asyncio
import sys
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from _env import Ctx, Rules, make_env  # noqa: E402
from slay_web import actions  # noqa: E402

MID = Rules.MID


def call(action, env, payload):
    return actions.dispatch(action, payload)(env, payload)


class FakeEvents:
    """slay_events 的替身：encounter/option_available/saved_event_definition/resolve 四个入口。"""

    def __init__(self, record):
        self.record = record
        self.resolved_choice = None
        self.selected_after_resolve = None

    def encounter(self, ctx, mid, preview=False):
        return self.record

    def option_available(self, rules, ctx, option):
        return True

    def saved_event_definition(self, record):
        return record["event_id"], {"description": ("An encounter.", "一个事件。"),
                                    "scene_art": "events/guard.png", "type": "exchange"}

    def resolve(self, ctx, mid, option_id):
        self.resolved_choice = option_id
        if self.selected_after_resolve is not None:
            self.record["selected"] = self.selected_after_resolve
        return True


def record(**fields):
    row = dict(key="event", event_id="guard", title="Guard Event", title_zh="守卫事件",
               event_type="exchange", selected=None,
               options=[dict(id="a", title="A", title_zh="选项甲", outcome="Done.", outcome_zh="办完了。", gain=5),
                        dict(id="b", title="B", title_zh="选项乙", outcome="Nope.", outcome_zh="没办成。", gain=0)])
    row.update(fields)
    return row


class EventScene(unittest.TestCase):
    """slay_room_ui.event_shell 的标题/叙事/选项三块，以及 resolved 与「再撑一会」。"""

    def room(self, kind="event", events=None, node=None):
        rules = Rules(node=node or {"room_type": kind}, path=(MID,))
        rules.shop_entry_display_name = lambda name: {"Marine": "陆战队员"}.get(name, name)
        ctx = Ctx()
        ctx.mission_id_to_location_ids = {MID: {0: "Victory"}}
        self.events = events or FakeEvents(record())
        copy = SimpleNamespace(narrative=lambda text, event_id=None: "<叙事:" + str(text) + ">",
                               option_markup=lambda option, ctx=None: "<效果:" + option["id"] + ">")
        patches = mock.patch.dict(sys.modules, {"event_copy": copy})
        patches.start()
        self.addCleanup(patches.stop)
        return make_env(rules=rules, ctx=ctx, events=self.events, expedition=SimpleNamespace(),
                        developer_enabled=False, standard_gift=lambda: False,
                        read_scope=lambda ctx: nullcontext(), show_briefing=lambda *a, **k: None,
                        start_practice=lambda *a, **k: None)

    def test_launch_builds_the_event_shell_from_the_saved_definition(self):
        env = self.room()
        asyncio.run(call("launch", env, {"action": "launch", "mission": MID}))
        frame = env.emit.one("choices")
        self.assertEqual((frame["scene"], frame["title"], frame["mission"]), ("event", "守卫事件", MID))
        self.assertEqual(frame["art"], "events/guard.png",
                         "插画取 definition 的 scene_art/illustration（battle.py:222 对应 event_shell 的插画位）")
        self.assertEqual(frame["story"], "<叙事:一个事件。>",
                         "叙事取 definition['description'][1] 并过 event_copy.narrative（[ref]/[color] 标记）")
        self.assertEqual([option["id"] for option in frame["options"]], ["a", "b"])
        self.assertEqual(frame["options"][0]["description"], "<效果:a>",
                         "选项说明 = event_copy.option_markup(...) + unavailable_reason(...)；不可用时后面接红字原因")
        self.assertTrue(all(option["available"] for option in frame["options"]),
                        "Choices.tsx 用 available 决定卡片可点")
        self.assertEqual(env.report.count, 0, "开事件场景不刷新星图")

    def test_keep_open_loop_puts_the_retry_banner_and_the_lost_tech_on_the_frame(self):
        env = self.room(events=FakeEvents(record(hold_on_count=2, last_outcome_zh="你抓住又滑了下去。",
                                                 last_lost_name="Marine")))
        asyncio.run(call("choose", env, {"action": "choose", "option": "a", "mission": MID}))
        frame = env.emit.one("choices")
        self.assertEqual(frame["scene"], "event", "keep_open 未结算：仍是同一场事件，不是 outcome 帧")
        self.assertEqual(frame["title"], "守卫事件 · 再撑一会 2",
                         "标题后缀是 Kivy 的「再撑一会 N」（battle.py:215）")
        self.assertIn("【第 2 次再撑一会】", frame["story"])
        self.assertIn("已失去科技：陆战队员", frame["story"],
                      "本轮失去的科技要写进正文（slay_zhcn.tr(rules.shop_entry_display_name)）")
        self.assertIn("<叙事:一个事件。>", frame["story"], "本轮结果之后要接事件原文")
        self.assertEqual(len(frame["options"]), 2, "选项重新发一遍，玩家继续选")

    def test_final_choice_emits_outcome_without_options(self):
        events = FakeEvents(record())
        events.selected_after_resolve = "a"
        env = self.room(events=events)
        asyncio.run(call("choose", env, {"action": "choose", "option": "a", "mission": MID}))
        frame = env.emit.one("choices")
        self.assertEqual(events.resolved_choice, "a", "选中的 option id 原样交给 slay_events.resolve")
        self.assertEqual(frame["scene"], "outcome")
        self.assertEqual(frame["options"], [],
                         "resolved 帧没有选项 —— Choices.tsx 据此把页脚换成「继续航行」")
        self.assertEqual(frame["title"], "守卫事件", "resolved 帧的标题不带「再撑一会」")
        self.assertIn("<叙事:办完了。>", frame["story"], "outcome_zh 走 narrative（保留 [ref]/[color]）")
        self.assertIn("<效果:a>", frame["story"], "resolved 帧正文末段是这次选择的选项效果")


class GiftScene(unittest.TestCase):
    """gift 房间：GIFT_TEXT 正文 + 三件初始遗物（slay_initial_relics.py:12-13、:144-155）。"""

    def test_gift_scene_carries_the_flavor_text_and_the_options(self):
        from slay_web.actions import events as events_actions
        env = make_env(tr=lambda text: text,
                       rules=SimpleNamespace(credits=lambda ctx: 800),
                       gear=SimpleNamespace(effect_description=lambda rules, name: "说明",
                                            catalog_entry=lambda name: {"icon": "icons/x.png"},
                                            RELIC="relic::"))
        options = [dict(id="initial_silver_furnace", title="白银熔炉", relic="silver_furnace")]
        events_actions.gift_scene(env, MID, options)
        frame = env.emit.one("choices")
        from slay_initial_relics import GIFT_TEXT
        self.assertEqual((frame["scene"], frame["title"]), ("gift", "初始馈赠"))
        self.assertEqual(frame["story"], GIFT_TEXT[1], "正文就是 GIFT_TEXT 的中文侧（奥鲁斯那段）")
        self.assertIn("ancient", frame,
                      "帧里带 ancient（ouros/tassadar/overmind）；前端 Choices.tsx 目前不读这个键 —— 见 parity-battle.md")
        self.assertEqual(frame["options"][0]["id"], "initial_silver_furnace")


if __name__ == "__main__":
    unittest.main()
