"""L2：真 action 处理器 + 桩 env（_env.py），不需要 SC2、不需要存档。

每条都按 session.py:333 的方式派发：dispatch(action, payload)(env, payload)，
处理器是 web/backend/slay_web/actions/*.py 的原代码。
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import RUNTIME, Ctx, Rules, make_env  # noqa: E402  （_env 负责把 web/backend 与 Runtime 放进 sys.path）
from slay_web import actions  # noqa: E402


def call(action, env, payload):
    """按 session.py:333 派发：处理器真跑，帧落在 env.emit。"""
    return actions.dispatch(action, payload)(env, payload)


def real_inventory():
    """真 inventory.Inventory：use() 真跑；snapshot() 是界面投影，换成定值（真实现要读整套装备）。"""
    import inventory
    page = inventory.Inventory(None, None)
    page.snapshot = lambda: {"rows": [], "primal": False, "summary": ""}
    return page


def real_shop():
    """真 shop.Shop：buy/lock/refresh/service 全部真跑；snapshot() 同上换成定值。"""
    import shop
    page = shop.Shop(None, None)
    page.snapshot = lambda: {"rows": [], "credits": 0}
    return page


def facility_item(name, race="Terran"):
    """桩 item：真 slay_balance.unit / inventory.item_visuals 只读 race.name 与 type.display_name。"""
    return SimpleNamespace(race=SimpleNamespace(name=race), type=SimpleNamespace(display_name="Unit"))


def real_facility(commander, *, owned=None, credits=800, data=None, items=None):
    """真 facility.Facility：snapshot() 与 kerrigan_build / unity / cultures.status / bonuses 全跑真模块。

    rules 只桩掉读存档的那几个入口（state/owned/credits/道具表），与 _env.py 的桩同一约定；
    ctx 只放 slay_config —— 三个分支的等级/特性/阵营/文化都按真逻辑从 state 算出来。
    """
    import facility as facility_module
    state = {"rooms": {"expedition": {"commander": dict(data or {})}}}
    commander_data = state["rooms"]["expedition"]["commander"]
    # stock() 只在 cycle/commander 对不上时重抽商品池；给一份当期空账，让分支字段成为断言对象。
    commander_data["facility"] = {"cycle": 0, "commander": commander, "offers": [], "sold": []}
    class HashableRules(SimpleNamespace):
        """SimpleNamespace 定义了 __eq__ 因而不可哈希；slay_item_quality.grade 是 lru_cache，键里带 rules。"""
        __hash__ = object.__hash__
        __eq__ = object.__eq__

    rules = HashableRules(
        state=lambda ctx: state,
        state_ready=lambda ctx: True,
        enabled=lambda ctx: True,
        _logic_owned_item_counts=lambda ctx: dict(owned or {}),
        _raw_logic_owned_item_counts=lambda ctx: dict(owned or {}),
        _effective_shop_copies=lambda name, count: 0,
        victory_count=lambda ctx: 0,
        credits=lambda ctx: credits,
        _persist_state=lambda ctx: None,
        _request_live_item_refresh=lambda ctx: None,   # slay_expedition.transaction 收尾要它
        _item_table=lambda: dict(items or {}),
        _is_kerrigan_level_item=lambda name, item=None: name.endswith("Kerrigan Levels"),
        _is_unit_or_morph_unlock_type=lambda display: display == "Unit",
        _is_mercenary_unit=lambda name, item=None: False,
        PROTOSS_MERCENARY_ITEMS=frozenset(),
        shop_entry_display_name=lambda name: name,
        shop_entry_description=lambda name: "",
        shop_entry_icon=lambda name: "",
    )
    # kerrigan_build 要用它数已通关的检查点（slay_commanders.py:454-456）；空航线即 0 个。
    ctx = SimpleNamespace(slay_config={"game_mode": "expedition", "commander_mode": True,
                                       "commander_id": commander, "run_seed": "l2"},
                          checked_locations=(), mission_id_to_location_ids={},
                          locations_for_mission_id=lambda mid: ())
    return facility_module.Facility(rules, ctx), state


class DispatchTable(unittest.TestCase):
    def test_every_action_reaches_its_handler(self):
        self.assertEqual(len(actions._HANDLERS), 42)
        modules = {"slay_web.actions." + name for name in
                   ("battle", "console", "events", "facility", "inventory", "practice", "route", "saves", "settings", "shop")}
        for action, handler in actions._HANDLERS.items():
            self.assertIs(actions.dispatch(action, {"action": action}), handler)
            self.assertIn(handler.__module__, modules)
        self.assertIs(actions.dispatch("no_such_action", {}), actions.battle.room)
        self.assertIs(actions.dispatch(None, {}), actions.battle.room)


class RouteActions(unittest.TestCase):
    def test_free_select_is_refused_while_a_battle_runs(self):
        env = make_env(running=True)
        call("set_free_select", env, {"action": "set_free_select", "enabled": True})
        self.assertEqual(env.emit.names(), ["notice"])
        self.assertEqual(env.emit.one("notice")["message"], "请在返回星图后调整自由选关。")
        self.assertFalse(env.free_select)
        self.assertEqual(env.report.count, 0)

    def test_free_select_rejects_non_bool(self):
        env = make_env()
        call("set_free_select", env, {"action": "set_free_select", "enabled": "true"})
        self.assertEqual(env.emit.one("notice")["message"], "请在返回星图后调整自由选关。")
        self.assertFalse(env.free_select)

    def test_free_select_persists_to_run_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "run.json").write_text(
                json.dumps({"developer_free_select": False, "player_name": "旅行者"}), "utf-8")
            env = make_env(run=run, load_battle_catalog=lambda: [{"id": 3}, {"id": 9}])
            call("set_free_select", env, {"action": "set_free_select", "enabled": True})
            saved = json.loads((run / "run.json").read_text("utf-8"))
            self.assertIs(saved["developer_free_select"], True)
            self.assertEqual(saved["player_name"], "旅行者", "run.json 其余字段必须原样保留")
            self.assertTrue(env.free_select)
            self.assertEqual(env.free_ids, {3, 9})
            self.assertIs(env.ctx.slay_config["developer_free_select"], True)
            self.assertEqual(env.report.count, 1)
            self.assertEqual(env.emit.names(), [])

    def test_free_select_write_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:      # 没有 run.json → 真 OSError
            env = make_env(run=Path(tmp))
            call("set_free_select", env, {"action": "set_free_select", "enabled": True})
            message = env.emit.one("notice")["message"]
            self.assertTrue(message.startswith("无法保存自由选关设置："), message)
            self.assertFalse(env.free_select)
            self.assertEqual(env.report.count, 0)

    def test_sector_switches_the_view_inside_reachable_acts(self):
        env = make_env(active_act=2, titles=[("a", "第一区"), ("b", "第二区")])
        env.view_act = 1
        call("sector", env, {"action": "sector", "sector": 2})
        self.assertEqual(env.view_act, 2)
        self.assertEqual(env.report.count, 1)
        self.assertEqual(env.emit.names(), [])

    def test_sector_ignores_an_unreachable_sector(self):
        env = make_env(active_act=1, titles=[("a", "第一区"), ("b", "第二区")])
        env.view_act = 1
        call("sector", env, {"action": "sector", "sector": 2})
        self.assertEqual(env.view_act, 1)
        self.assertEqual(env.report.count, 1)


class ConsoleActions(unittest.TestCase):
    def test_close_autosaves_and_stops_the_session(self):
        env = make_env()
        call("close", env, {"action": "close"})
        self.assertEqual(env.autosave.count, 1)
        self.assertTrue(env.stop)
        self.assertEqual(env.emit.names(), [])

    def test_console_forwards_the_command(self):
        env = make_env()
        call("console", env, {"action": "console", "text": "?hint"})
        self.assertEqual(env.processor.calls, ["?hint"])
        self.assertFalse(env.stop)

    def test_console_stops_when_the_exit_event_is_set(self):
        env = make_env()
        env.ctx.exit_event.set()
        call("console", env, {"action": "console", "text": "?quit"})
        self.assertTrue(env.stop)


class SavesActions(unittest.TestCase):
    def test_save_prompt_asks_for_the_current_slot_name(self):
        env = make_env(current_name=lambda: "第3层 · 军需补给点")
        call("save_prompt", env, {"action": "save_prompt"})
        self.assertEqual(env.emit.names(), ["save_prompt"])
        self.assertEqual(env.emit.one("save_prompt")["name"], "第3层 · 军需补给点")
        self.assertEqual(env.journey_saves.calls, [])

    def test_save_is_refused_while_a_battle_runs(self):
        env = make_env(running=True)
        call("save_slot", env, {"action": "save_slot", "name": "手动档"})
        self.assertEqual(env.emit.one("notice")["message"], "请在返回旅程后保存进度。")
        self.assertEqual(env.journey_saves.calls, [])

    def test_save_slot_writes_through_journey_saves(self):
        env = make_env()
        call("save_slot", env, {"action": "save_slot", "name": "手动档"})
        ((run, rules, ctx, server, name, kind),) = env.journey_saves.calls
        self.assertIs(run, env.run)
        self.assertIs(rules, env.rules)
        self.assertIs(ctx, env.ctx)
        self.assertIs(server, env.server)
        self.assertEqual((name, kind), ("手动档", "manual"))
        self.assertEqual(env.emit.one("notice")["message"], "已保存旅程进度\u3000手动档")

    def test_save_slot_falls_back_to_the_current_slot_name(self):
        env = make_env(current_name=lambda: "第2层 · 未知信号点")
        call("save_slot", env, {"action": "save_slot", "name": "   "})
        self.assertEqual(env.journey_saves.calls[0][4], "第2层 · 未知信号点")
        self.assertEqual(env.emit.one("notice")["message"], "已保存旅程进度\u3000第2层 · 未知信号点")

    def test_save_failure_is_reported_not_raised(self):
        env = make_env()
        env.journey_saves.error = ValueError("旅程连接已断开，请在连接恢复后存档。")
        call("save_slot", env, {"action": "save_slot"})
        self.assertEqual(env.emit.one("notice")["message"],
                         "未能保存旅程进度。旅程连接已断开，请在连接恢复后存档。")

    def test_menu_briefing_reuses_the_event_detail_frame(self):
        """导航菜单的「简报」读 manager.slay_briefing_text（slay_theme.py:663-666），走已有详情帧。"""
        import worlds.sc2.slay_launcher as launcher
        env = make_env(tr=lambda text: text)
        call("briefing", env, {"action": "briefing"})
        self.assertEqual(env.emit.names(), ["event_detail"])
        frame = env.emit.one("event_detail")
        self.assertEqual(frame["title"], "Briefing")
        self.assertEqual(frame["description"], launcher.BRIEFING_TEXT)


class InventoryActions(unittest.TestCase):
    """inventory.Inventory 是真模块（use() 真跑），只有界面投影 snapshot 是定值。"""

    def setUp(self):
        self.page = real_inventory()
        self.env = make_env(inventory=self.page)

    def test_page_action_emits_only_the_inventory_frame(self):
        call("inventory", self.env, {"action": "inventory"})
        self.assertEqual(self.env.emit.names(), ["inventory"])
        self.assertEqual(self.env.emit.one("inventory")["running"], False)

    def test_unknown_token_cannot_be_used(self):
        call("use_material", self.env, {"action": "use_material", "token": "过期令牌"})
        self.assertEqual(self.env.emit.names(), ["notice", "inventory"])
        self.assertEqual(self.env.emit.one("notice")["message"], "当前状态下无法使用这件物资。")

    def test_discard_on_a_token_that_is_not_discardable(self):
        self.page.tokens["t-discard"] = ("support", 0, "combat_1", "arm", None)  # frozen=None → 真 use() 返回 False
        call("discard_material", self.env, {"action": "discard_material", "token": "t-discard"})
        self.assertEqual(self.env.emit.one("notice")["message"], "当前状态下无法使用这件物资。")
        self.assertEqual(self.page.tokens, {}, "use() 会消耗令牌，哪怕这次失败")

    def test_running_battle_blocks_before_touching_the_token(self):
        self.page.tokens["t-live"] = ("support", 0, "combat_1", "arm", None)
        self.env.running.active = True
        call("use_material", self.env, {"action": "use_material", "token": "t-live"})
        self.assertEqual(self.env.emit.one("notice")["message"], "当前状态下无法使用这件物资。")
        self.assertIn("t-live", self.page.tokens, "战斗进行中时不该消耗令牌")


class StoredGear:
    """桩掉 slay_adventure_gear 里「待领取物资」真用到的三项。"""

    POTION = "potion::"          # 真值见 slay_adventure_gear.py:11

    def title(self, rules, name):
        return "物资 " + name.removeprefix(self.POTION)

    def effect_description(self, rules, name):
        return "效果 " + name.removeprefix(self.POTION)


class StoredSupplies:
    """桩掉 session.py:124 的 supply_stored / collect_potion。

    真实现（slay_battle_supplies.stored/collect_potion）读写 run 目录 slay_state.json 的
    battle_supplies.stored_potions：collect 成功就在同一个 transaction 里 add_gear 并把条目
    移出，栏位满则返回 False、条目留在表里。L2 没有那份存档，这里按同一语义用内存表代替。
    """

    def __init__(self, rewards):
        self.rewards = dict(rewards)      # key -> effect，与真函数返回的 dict 同形

    def stored(self, rules, ctx):
        return dict(self.rewards)

    def collect(self, rules, ctx, key):
        return self.rewards.pop(key, None) is not None


class StoredActions(unittest.TestCase):
    """待领取物资：真 actions/inventory.py；存档侧两个函数换成内存表。"""

    def setUp(self):
        self.supplies = StoredSupplies({"17": "combat_1", "23": "combat_2"})
        self.env = make_env(gear=StoredGear(),
                            supply_stored=self.supplies.stored,
                            collect_potion=self.supplies.collect)

    def test_collecting_the_last_item_sends_an_empty_collect_frame(self):
        self.supplies.rewards.pop("23")
        call("collect", self.env, {"action": "collect", "option": "17"})
        self.assertEqual(self.env.emit.names(), ["choices"])
        frame = self.env.emit.one("choices")
        self.assertEqual((frame["mission"], frame["title"], frame["command"]),
                         (0, "待领取物资", "collect"))
        self.assertEqual(frame["options"], [], "领完要发空帧，前端据此收起面板")
        self.assertEqual(self.env.report.count, 1, "领完要刷新星图，仓库的待领取计数才会归零")

    def test_remaining_items_come_back_in_a_fresh_collect_frame(self):
        call("collect", self.env, {"action": "collect", "option": "17"})
        frame = self.env.emit.one("choices")
        self.assertEqual([option["id"] for option in frame["options"]], ["23"])
        self.assertEqual([option["title"] for option in frame["options"]], ["物资 combat_2"])
        self.assertEqual([option["description"] for option in frame["options"]], ["效果 combat_2"])
        self.assertTrue(all(option["available"] for option in frame["options"]),
                        "剩余项必须可选：Choices 会禁用缺 available 的卡片")
        self.assertEqual(self.env.report.count, 0)


class ShopActions(unittest.TestCase):
    """shop.Shop 是真模块：四个操作的「报价/资格失效」分支都真跑了。"""

    def setUp(self):
        self.page = real_shop()
        self.env = make_env(shop=self.page)

    def test_page_action_emits_only_the_shop_frame(self):
        call("shop", self.env, {"action": "shop"})
        self.assertEqual(self.env.emit.names(), ["shop"])
        self.assertEqual(self.env.emit.one("shop")["running"], False)

    def test_buy_with_an_expired_token(self):
        call("buy", self.env, {"action": "buy", "token": "expired"})
        self.assertEqual(self.env.emit.names(), ["notice", "shop"])
        self.assertEqual(self.env.emit.one("notice")["message"], "商品报价已失效。")
        self.assertEqual(self.env.emit.one("shop")["running"], False)

    def test_buy_is_refused_while_a_battle_runs(self):
        self.env.running.active = True
        call("buy", self.env, {"action": "buy", "token": "expired"})
        self.assertEqual(self.env.emit.one("notice")["message"], "关卡进行中。")

    def test_lock_with_an_expired_token(self):
        call("lock_tech", self.env, {"action": "lock_tech", "token": "expired"})
        self.assertEqual(self.env.emit.one("notice")["message"], "该科技已下架，请重新选择。")

    def test_refresh_with_an_expired_request(self):
        call("reroll_shop", self.env, {"action": "reroll_shop", "token": "expired"})
        self.assertEqual(self.env.emit.one("notice")["message"], "刷新请求已失效。")

    def test_service_with_an_expired_token(self):
        call("shop_service", self.env, {"action": "shop_service", "token": "expired"})
        self.assertEqual(self.env.emit.one("notice")["message"], "当前选择已失效。")

    def test_frame_stays_locked_while_the_chosen_battle_is_unfinished(self):
        env = make_env(shop=self.page, rules=Rules(path=(Rules.MID,)))
        call("shop", env, {"action": "shop"})
        self.assertEqual(env.emit.one("shop")["running"], True)   # 真 battle_committed()

    def test_frame_unlocks_after_that_battle_is_completed(self):
        ctx = Ctx()
        ctx.completed = {Rules.MID}
        env = make_env(shop=self.page, rules=Rules(path=(Rules.MID,)), ctx=ctx)
        call("shop", env, {"action": "shop"})
        self.assertEqual(env.emit.one("shop")["running"], False)


class DeveloperActions(unittest.TestCase):
    """开发者房间：真 actions/shop.py + battle.py；shop 桩只提供开发者报价页。"""

    TOKEN = "0123456789abcdef01234567"

    def setUp(self):
        self.page = SimpleNamespace(
            developer_buy=lambda token: (True, "已购买"),
            developer_page=lambda query, group, page: {
                "rows": [dict(name="遗物 · 测试", category="遗物", token=self.TOKEN,
                              eligible=True, price=0, description="开发者目录条目")],
                "page": page, "pages": 2, "total": 15,
            },
        )
        self.env = make_env(shop=self.page)

    def test_shop_gate_then_page_frame_keeps_the_request(self):
        call("developer_shop", self.env, {"action": "developer_shop", "request": "req-1"})
        self.assertEqual(self.env.emit.names(), ["notice"])
        self.assertEqual(self.env.emit.one("notice")["message"], "当前无法使用开发者商店。")
        self.env.ctx.slay_config["developer_mode"] = True
        call("developer_shop", self.env, {"action": "developer_shop", "request": "req-1",
                                           "query": "遗物", "page": 1})
        frame = self.env.emit.one("developer_shop")
        self.assertEqual(frame["request"], "req-1")
        self.assertEqual((frame["page"], frame["pages"], frame["total"]), (1, 2, 15))
        self.assertEqual(frame["rows"][0]["token"], self.TOKEN)

    def test_buy_failure_reports_then_reframes_the_same_page(self):
        self.env.ctx.slay_config["developer_mode"] = True
        self.page.developer_buy = lambda token: (False, "军费不足或资格已变化。")
        call("developer_buy", self.env, {"action": "developer_buy", "token": "expired",
                                          "query": "遗物", "page": 1})
        self.assertEqual(self.env.emit.names(), ["notice", "developer_shop"])
        self.assertEqual(self.env.emit.one("notice")["message"], "军费不足或资格已变化。")
        self.assertEqual(self.env.emit.one("developer_shop")["page"], 1)

    def test_event_and_play_are_refused_without_the_developer_switches(self):
        env = make_env(developer_enabled=False, expedition=SimpleNamespace(),
                       supply_cache=SimpleNamespace(), standard_gift=lambda: False,
                       show_briefing=lambda *args: None, start_practice=lambda *args: None)
        # battle.room 是 async handler（session.py:333 会 await）；这里按同一条派发路径跑。
        asyncio.run(call("start_developer_event", env,
                         {"action": "start_developer_event", "option": "slippery_bridge"}))
        asyncio.run(call("developer_play", env, {"action": "developer_play", "mission": 2}))
        self.assertEqual([frame["message"] for frame in env.emit.only("notice")],
                         ["当前无法触发该开发者事件。", "当前无法试玩该关卡。"])


class RoomPreview(unittest.TestCase):
    """先知视野（slay_tassadar.py:9 的说明 + :12-17 的判定）：preview 只出简报，不选关。

    battle.room 是 async handler，按 session.py:333 的方式派发；这里用真 slay_tassadar.has，
    它读 rules.state(ctx) 的 rooms.expedition.gear.relics。
    """

    def setUp(self):
        self.briefings = []
        self.state = {"rooms": {"expedition": {"gear": {"relics": ["tassadar_vision"]}}}}
        rules = Rules()
        rules.state = lambda ctx: self.state
        ctx = Ctx()
        ctx.mission_id_to_location_ids = {Rules.MID: {0: "Victory"}}
        self.env = make_env(
            rules=rules, ctx=ctx, developer_enabled=False, expedition=SimpleNamespace(),
            standard_gift=lambda: False, read_scope=lambda ctx: nullcontext(),
            start_practice=lambda *args: None,
            show_briefing=lambda mid, preview=False: self.briefings.append((mid, preview)),
        )

    def test_previewed_battle_opens_the_briefing_in_read_only_mode(self):
        asyncio.run(call("preview", self.env, {"action": "preview", "mission": Rules.MID}))
        self.assertEqual(self.briefings, [(Rules.MID, True)],
                         "预览简报必须带 preview=True（canSkip 随之被后端关掉）")
        self.assertEqual(self.env.emit.names(), [], "预览只发简报帧，不推任何快照")
        self.assertEqual(self.env.report.count, 0)

        self.briefings.clear()
        self.state["rooms"]["expedition"]["gear"]["relics"] = []      # 没有先知视野
        asyncio.run(call("preview", self.env, {"action": "preview", "mission": Rules.MID}))
        self.assertEqual(self.briefings, [], "没有 vision 时 preview 不成立，走不到 show_briefing")
        self.assertEqual(self.env.emit.one("notice")["message"], "该房间的交互尚未接入。")


class EventsActions(unittest.TestCase):
    def test_effects_frame_carries_the_history_rows(self):
        rows = [{"kind": "battle", "delta": 3}]
        env = make_env(events=SimpleNamespace(effect_history=lambda rules, ctx: rows))
        call("effects", env, {"action": "effects"})
        self.assertEqual(env.emit.names(), ["effects"])
        self.assertEqual(env.emit.one("effects")["rows"], rows)

    def test_reward_is_refused_while_a_battle_runs(self):
        env = make_env(running=True)
        call("reward", env, {"action": "reward", "option": 0})
        self.assertEqual(env.emit.one("notice")["message"], "奖励状态已变化，请重新选择。")
        self.assertEqual(env.report.count, 1)

    def test_reward_with_no_offer_left_reports(self):
        env = make_env(rewards=SimpleNamespace(submit=lambda option: False, snapshot=lambda: None))
        call("reward", env, {"action": "reward", "option": 0})
        self.assertEqual(env.emit.one("notice")["message"], "奖励状态已变化，请重新选择。")
        self.assertEqual(env.report.count, 1)


class FacilityActions(unittest.TestCase):
    def test_primal_close_drops_a_clean_chamber(self):
        env = make_env(chamber=SimpleNamespace(dirty=False))
        env.chamber_visit = 5
        call("primal_close", env, {"action": "primal_close", "visit": 5})
        self.assertIsNone(env.chamber)
        self.assertIsNone(env.chamber_visit)
        self.assertEqual(env.emit.names(), ["notice"], "关闭也要回一帧，不能静默（state-actions §4.2）")
        self.assertEqual(env.emit.one("notice")["message"], "进化腔已关闭。")

    def test_primal_close_keeps_an_edited_chamber(self):
        chamber = SimpleNamespace(dirty=True)
        env = make_env(chamber=chamber)
        env.chamber_visit = 5
        call("primal_close", env, {"action": "primal_close", "visit": 5})
        self.assertIs(env.chamber, chamber)
        self.assertIsNone(env.chamber_visit)

    def test_primal_edit_is_refused_while_a_battle_runs(self):
        env = make_env(running=True)
        env.facility = SimpleNamespace(commander="dehaka")
        env.chamber = SimpleNamespace(snapshot=lambda: {"rows": []})
        env.chamber_visit = 3
        call("primal_edit", env, {"action": "primal_edit", "visit": 3})
        self.assertEqual(env.emit.one("primal")["message"], "战斗进行中，无法改造。")
        self.assertEqual(env.emit.one("primal")["visit"], 3)

    def test_facility_page_without_a_commander_reports_it(self):
        env = make_env(facility=SimpleNamespace(commander=None))
        call("facility", env, {"action": "facility"})
        self.assertEqual(env.emit.names(), ["notice"], "没有指挥官也要回声（state-actions §4.3）")
        self.assertEqual(env.emit.one("notice")["message"], "本次旅程尚未选择指挥官，设施与采购不可用。")


class FacilityPreconditionEchoes(unittest.TestCase):
    """前置不满足也要回一帧：静默会让人分不清「没有这个面板」和「请求丢了」。"""

    def test_primal_needs_dehaka(self):
        env = make_env(facility=SimpleNamespace(commander="kerrigan"))
        call("primal_open", env, {"action": "primal_open"})
        self.assertEqual(env.emit.one("notice")["message"], "当前指挥官没有进化腔。")

    def test_primal_edit_with_a_stale_visit(self):
        env = make_env(facility=SimpleNamespace(commander="dehaka"),
                       chamber=SimpleNamespace(snapshot=lambda: {}), chamber_visit=2)
        call("primal_edit", env, {"action": "primal_edit"})
        self.assertEqual(env.emit.one("notice")["message"], "进化腔尚未打开或已刷新，请重新打开。")

    def test_mengsk_needs_the_statecraft_rule(self):
        env = make_env(facility=SimpleNamespace(commander="kerrigan"))
        call("mengsk_fiscal", env, {"action": "mengsk_fiscal"})
        self.assertEqual(env.emit.one("notice")["message"], "当前旅程未启用帝国政务。")

    def test_bounty_needs_raynor(self):
        env = make_env(facility=SimpleNamespace(commander="kerrigan"))
        call("bounty_accept", env, {"action": "bounty_accept"})
        self.assertEqual(env.emit.one("notice")["message"], "当前指挥官没有悬赏任务。")


class FacilityCommanderBranches(unittest.TestCase):
    """三个分支的真字段：真 Facility.snapshot() + 真 slay_* 模块，rules 只桩存档入口。"""

    def setUp(self):
        # 指挥官详情（actions/facility.py:commander_detail）要整本物品表；这里只测设施分支，
        # 清单换成空值 —— 详情字段本身在 test_gear_l2 里单独覆盖。
        from unittest import mock
        for name, value in (("forbidden_items", ()),
                            ("supply_groups", {"units": [], "technology": [], "consumables": []})):
            patcher = mock.patch(f"slay_commanders.{name}", return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_kerrigan_reports_level_cap_remaining_and_traits(self):
        page, _ = real_facility("kerrigan",
                                owned={"5 Kerrigan Levels": 1},
                                items={"5 Kerrigan Levels": facility_item("5 Kerrigan Levels", "Zerg")},
                                data={"traits": {"life": 3, "damage": 1}})
        env = make_env(facility=page)
        call("facility", env, {"action": "facility"})
        frame = env.emit.one("facility")
        self.assertEqual(frame["commander"], "kerrigan")
        self.assertEqual((frame["level"], frame["levelCap"], frame["remaining"]), (6, 100, 2))
        self.assertEqual([(row["key"], row["points"], row["delta"]) for row in frame["traits"]],
                         [("life", 3, 60.0), ("damage", 1, 2.0), ("armor", 0, 0.0),
                          ("energy", 0, 0.0), ("regen", 0, 0.0), ("speed", 0, -0.0)])
        self.assertTrue(all(row["add"] for row in frame["traits"]), "还剩 2 点，六项都还能加")

    def test_stukov_reports_culture_capacity_fee_and_bonuses(self):
        page, state = real_facility("stukov",
                                    owned={"Zergling": 1, "Bunker": 1},
                                    items={"Zergling": facility_item("Zergling", "Zerg"),
                                           "Bunker": facility_item("Bunker", "Terran")},
                                    data={"stukov_traits": {"life": 2}, "cultures": ["Infested Bunker"]})
        state["rooms"]["expedition"]["gear"] = {"relics": ["commander_infested_vodka"]}
        env = make_env(facility=page)
        call("facility", env, {"action": "facility"})
        frame = env.emit.one("facility")
        self.assertEqual((frame["used"], frame["capacity"], frame["fee"]), (1, 2, 125))
        self.assertEqual(frame["bonuses"], {"enabled": 1, "terran": 1, "zerg": 1, "infested": 0})
        self.assertEqual(len(frame["cultures"]), 16, "slay_stukov_culture.CULTURES 的 16 项逐项报价")
        statuses = [row["status"] for row in frame["cultures"]]
        self.assertEqual(statuses.count("感染"), 1, "只有基础兵种已拥有的那一条能培养（CULTURES 的 base 判定）")
        # 只有 1 级时，投进去的 2 点也只能兑现 1 点（kerrigan_build 的 min(remaining, points)）
        life = frame["traits"][0]
        self.assertEqual((frame["level"], life["points"], life["delta"]), (1, 1, 20.0))

    def test_artanis_reports_unity_factions(self):
        page, state = real_facility("artanis",
                                    owned={"Zealot": 1, "Phoenix": 1},
                                    items={"Zealot": facility_item("Zealot", "Protoss"),
                                           "Phoenix": facility_item("Phoenix", "Protoss")})
        state["rooms"]["expedition"]["gear"] = {"relics": ["commander_unity"]}
        env = make_env(facility=page)
        call("facility", env, {"action": "facility"})
        frame = env.emit.one("facility")
        self.assertEqual([(row["key"], row["name"], row["count"], row["bonus"]) for row in frame["factions"]],
                         [("aiur", "艾尔", 2, 4), ("nerazim", "奈拉齐姆", 0, 0),
                          ("purifier", "净化者", 0, 0), ("taldarim", "塔达林", 0, 0)])

    def test_allocate_spends_refunds_and_resets_trait_points(self):
        page, _ = real_facility("kerrigan",
                                owned={"5 Kerrigan Levels": 1},
                                items={"5 Kerrigan Levels": facility_item("5 Kerrigan Levels", "Zerg")},
                                data={"traits": {"life": 3, "damage": 1}})
        env = make_env(facility=page)
        call("allocate", env, {"action": "allocate", "key": "life", "step": 1})
        self.assertEqual(env.emit.names(), ["facility"], "加点成功后只回设施快照，不夹通知")
        frame = env.emit.one("facility")
        self.assertEqual((frame["remaining"], frame["traits"][0]["points"], frame["traits"][0]["delta"]),
                         (1, 4, 80.0))

        # 0 点的项减不了（facility.py:226）：先通知，再回同一份快照
        call("allocate", env, {"action": "allocate", "key": "armor", "step": -1})
        self.assertEqual(env.emit.names(), ["facility", "notice", "facility"])
        self.assertEqual(env.emit.one("notice")["message"], "当前无法进行该操作。")
        self.assertEqual(env.emit.only("facility")[-1]["traits"][0]["points"], 4)

        # reset 不看 step（facility.py:223）：六项清零，可分配点数回到等级预算
        call("allocate", env, {"action": "allocate", "key": "reset", "step": 0})
        cleared = env.emit.only("facility")[-1]
        self.assertEqual([row["points"] for row in cleared["traits"]], [0, 0, 0, 0, 0, 0])
        self.assertEqual(cleared["remaining"], 6)


class LanguageActions(unittest.TestCase):
    """set_language：真跑 slay_zhcn.save_language，只把落盘路径换成临时目录。

    真会话里 SLAY_PORTABLE_ROOT 指向项目根（session_proc.py:38），LANGUAGE_FILE
    就是 <项目根>/Config/slay_language.json；L2 不往项目树写文件，只换路径。
    """

    def setUp(self):
        import slay_zhcn
        self.slay = slay_zhcn
        self.addCleanup(setattr, slay_zhcn, "LANGUAGE_FILE", slay_zhcn.LANGUAGE_FILE)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        slay_zhcn.LANGUAGE_FILE = self.root / "Config" / "slay_language.json"

    def test_switch_writes_the_language_file_and_asks_for_a_restart(self):
        env = make_env()
        call("set_language", env, {"action": "set_language", "lang": "enUS"})
        self.assertEqual(self.slay.LANGUAGE_FILE.read_text("utf-8"), '{"language": "enUS"}')
        self.assertEqual(env.emit.names(), ["notice"])
        self.assertEqual(env.emit.one("notice")["message"], "语言已保存。重启启动器后生效。")

    def test_invalid_language_is_refused_and_keeps_the_old_value(self):
        self.slay.save_language("zhCN")
        env = make_env()
        call("set_language", env, {"action": "set_language", "lang": "en"})
        self.assertEqual(self.slay.LANGUAGE_FILE.read_text("utf-8"), '{"language": "zhCN"}',
                         "非法取值不许覆盖已有偏好")
        self.assertEqual(env.emit.names(), ["notice"])
        self.assertIn("zhCN / enUS", env.emit.one("notice")["message"])

    def test_next_session_process_reads_the_new_language(self):
        env = make_env()
        call("set_language", env, {"action": "set_language", "lang": "enUS"})
        # 真子进程：会话进程启动时就是把这份文件读成 LANGUAGE（slay_zhcn.py:20-25）。
        code = "import sys; sys.path.insert(0, sys.argv[1]); import slay_zhcn; print(slay_zhcn.LANGUAGE)"
        done = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", code, str(RUNTIME)],
            capture_output=True, encoding="utf-8",
            env=dict(os.environ, SLAY_PORTABLE_ROOT=str(self.root), PYTHONIOENCODING="utf-8"),
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "enUS")


class DeveloperModeSwitch(unittest.TestCase):
    """设置页「开发者」分组的三个开关：模式 / 事件 / 跳过战斗。

    模式真的到达 slay_developer_mode.enabled(ctx)；另两个写 run.json 与本局 ctx.slay_config。

    真会话的 slay_config 由 slay_the_starcraft.initialize_context 从 <run>/run.json 装配一次
    （slay_the_starcraft.py:2253 → _load_local_config:1897 → _run_file:1760），所以这里用真
    run.json + 真 slay_developer_mode，断言的正是 actions/shop.py:9 那道闸门。
    """

    def setUp(self):
        import slay_developer_mode
        self.developer = slay_developer_mode
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run = Path(tmp.name)
        self.config = self.run / "run.json"
        self.config.write_text(json.dumps({"enabled": True, "developer_mode": False}), encoding="utf-8")
        previous = os.environ.get("SLAY_RUN_DIR")
        self.addCleanup(lambda: os.environ.__setitem__("SLAY_RUN_DIR", previous) if previous is not None
                        else os.environ.pop("SLAY_RUN_DIR", None))
        os.environ["SLAY_RUN_DIR"] = str(self.run)      # 真: session.py:88 把 run 目录指给引擎

    def next_session_config(self):
        """真装配点：initialize_context 就是拿 _load_local_config() 的返回值当 slay_config。"""
        from worlds.sc2 import slay_the_starcraft as rules
        return rules._load_local_config(SimpleNamespace(auth=""))

    def developer_page(self, query, group, page):
        return {"rows": [], "page": page, "pages": 1, "total": 0}

    def test_switch_opens_the_shop_and_is_persisted_for_the_next_session(self):
        env = make_env(run=self.run, shop=SimpleNamespace(developer_page=self.developer_page))
        self.assertFalse(self.developer.enabled(env.ctx))
        call("developer_shop", env, {"action": "developer_shop"})
        self.assertEqual(env.emit.one("notice")["message"], "当前无法使用开发者商店。")

        call("set_developer_mode", env, {"action": "set_developer_mode", "enabled": True})
        self.assertTrue(self.developer.enabled(env.ctx))
        self.assertEqual([frame["message"] for frame in env.emit.only("notice")],
                         ["当前无法使用开发者商店。", "开发者模式已开启。"])
        # run.json 是下次会话装配 slay_config 的真源，写不进去就只是本局生效。
        self.assertIs(json.loads(self.config.read_text("utf-8"))["developer_mode"], True)
        call("developer_shop", env, {"action": "developer_shop", "request": "req-1"})
        self.assertEqual(env.emit.one("developer_shop")["request"], "req-1")

        # 下一次会话：真 _load_local_config 从这份 run.json 装配 slay_config（SLAY_RUN_DIR 指 run 目录）。
        self.assertTrue(self.developer.enabled(SimpleNamespace(slay_config=self.next_session_config())))

    def test_non_boolean_is_refused_and_leaves_the_config_alone(self):
        env = make_env(run=self.run)
        call("set_developer_mode", env, {"action": "set_developer_mode", "enabled": "true"})
        self.assertFalse(self.developer.enabled(env.ctx))
        self.assertEqual(env.emit.one("notice")["message"], "开发者模式取值无效。")
        self.assertIs(json.loads(self.config.read_text("utf-8"))["developer_mode"], False)

    def test_events_switch_is_persisted_and_assembled_next_session(self):
        env = make_env(run=self.run)
        call("set_developer_events", env, {"action": "set_developer_events", "enabled": True})
        # 本局生效点：session.py:127 从 ctx.slay_config 读 developer_events_enabled。
        self.assertIs(env.ctx.slay_config["developer_events_enabled"], True)
        self.assertEqual(env.emit.one("notice")["message"], "开发者事件已开启。")
        self.assertIs(json.loads(self.config.read_text("utf-8"))["developer_events_enabled"], True)
        # 下一次会话：真 _load_local_config 从这份 run.json 装配 slay_config。
        self.assertIs(self.next_session_config()["developer_events_enabled"], True)
        # 设置页每次进页都会推一遍：值没变就不重复发帧。
        call("set_developer_events", env, {"action": "set_developer_events", "enabled": True})
        self.assertEqual(len(env.emit.only("notice")), 1)
        call("set_developer_events", env, {"action": "set_developer_events", "enabled": False})
        self.assertEqual([frame["message"] for frame in env.emit.only("notice")],
                         ["开发者事件已开启。", "开发者事件已关闭。"])
        self.assertIs(self.next_session_config()["developer_events_enabled"], False)

    def test_skip_battles_switch_is_persisted_and_read_by_the_run(self):
        env = make_env(run=self.run)
        call("set_developer_skip_battles", env, {"action": "set_developer_skip_battles", "enabled": True})
        # battle.py:32 与简报 canSkip 读的是本局 ctx.slay_config 的这个键。
        self.assertIs(env.ctx.slay_config["developer_skip_battles"], True)
        self.assertEqual(env.emit.one("notice")["message"], "跳过战斗已开启。")
        self.assertIs(json.loads(self.config.read_text("utf-8"))["developer_skip_battles"], True)
        self.assertIs(self.next_session_config()["developer_skip_battles"], True)
        call("set_developer_skip_battles", env, {"action": "set_developer_skip_battles", "enabled": False})
        self.assertIs(env.ctx.slay_config["developer_skip_battles"], False)
        self.assertIs(json.loads(self.config.read_text("utf-8"))["developer_skip_battles"], False)

    def test_developer_switches_reject_non_boolean_and_leave_the_config_alone(self):
        env = make_env(run=self.run)
        call("set_developer_events", env, {"action": "set_developer_events", "enabled": "true"})
        call("set_developer_skip_battles", env, {"action": "set_developer_skip_battles", "enabled": 1})
        self.assertEqual([frame["message"] for frame in env.emit.only("notice")],
                         ["开发者事件取值无效。", "跳过战斗取值无效。"])
        saved = json.loads(self.config.read_text("utf-8"))
        self.assertNotIn("developer_events_enabled", saved)
        self.assertNotIn("developer_skip_battles", saved)


if __name__ == "__main__":
    unittest.main(verbosity=2)
