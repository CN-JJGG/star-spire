"""L2：四组「只能显示 TODO(protocol)」的字段现在由真实现发出。

每条都按 session.py:333 的方式派发（真 handler）、跑真模块；桩只替代存档入口，
与 _env.py / test_actions_l2.py 的约定一致。

  1. shop rows[].related      —— shop.py snapshot 用 slay_features.display_related_tech
  2. route stateReady/runName —— session.py 的 emit（state_ready / manifest.save_name），
     门槛由 slay_expedition.merchant_open（:827-833）判定
  3. route chart[].event_record —— route_view.chart_snapshot 用 slay_events.record_text
  4. primal units[].compatible  —— primal_chamber.snapshot 用 slay_dehaka_genetics.compatible
  5. route chart[].remaining   —— route_view.remaining_locations 复刻 Kivy 的 sort_unfinished_locations
  6. route adventureMode / developerMode —— session.py 的 emit，对应 merchant_open 的两支
     （Kivy slay_expedition.py:827-832；adventureMode 就是 slay_command_ui.py:331 的 adventure_mode）
  7. shop rows[].holding / origin —— shop.py snapshot 的 holding_text / origin_text
     （slay_command_ui.py:219-230），行字段与 Kivy 源码逐字比对

跑法：Runtime/Python/python.exe -m unittest discover -s web/tests -v
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import _env  # noqa: F401  （把 web/backend 与 Runtime/Archipelago 放进 sys.path）
import _support  # noqa: E402
from worlds.sc2 import slay_the_starcraft as slay_rules  # noqa: E402
from _env import make_env  # noqa: E402
from slay_web import actions  # noqa: E402


def call(action, env, payload):
    """session.py:333 的派发表：处理器真跑，帧落在 env.emit。"""
    return actions.dispatch(action, payload)(env, payload)


KIVY_UI = _env.ROOT / "Runtime" / "Archipelago" / "slay_command_ui.py"


def kivy_holding_text():
    """真 holding_text / origin_text：从 slay_command_ui.py 的源码里取这四个纯函数。

    Kivy 模块一 import 就建窗口，测试不能 import 它；这里 exec 的是同一份源码字节
    （不是抄本），Kivy 那边改了 :219-230，这里的比对就会红。
    """
    import ast
    source = KIVY_UI.read_text(encoding="utf-8")
    wanted = {"leveled", "stackable", "holding_text", "origin_text"}
    segments = [ast.get_source_segment(source, node) for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef) and node.name in wanted]
    namespace: dict = {}
    exec("\n\n".join(segments), namespace)  # noqa: S102 —— 真源码，不是抄本
    return namespace["holding_text"], namespace["origin_text"]


class ShopCase(unittest.TestCase):
    """shop.Shop.snapshot 是真实现；只桩报价/资格链与服务区。

    规则侧只给物品表、已拥有计数与存档入口 —— 与 _env.Rules 的约定同一套。
    """

    def setUp(self):
        import shop as module
        import slay_features  # noqa: F401  （断言里用）
        self.module = module
        self.slay_features = __import__("slay_features")
        patches = {
            "technology_bucket": lambda s, ctx, name, table, owned, races: "terran",
            "owned_technology_pool": lambda s, ctx, pool, table, owned: set(pool),
            "removal": SimpleNamespace(price=lambda s, ctx: 150, choices=lambda s, ctx: []),
            "loss_pool": lambda s, ctx, kind: [],
            "rewards_pending": lambda s, ctx: False,
            "expansion": lambda s, ctx: 0,
            "service_price": lambda s, ctx, name: 750,
        }
        for name, value in patches.items():
            original = getattr(module, name)
            self.addCleanup(setattr, module, name, original)
            setattr(module, name, value)
        self.ctx = SimpleNamespace(slay_config={"game_mode": "classic", "commander_id": "raynor",
                                                "races": ["terran"]},
                                   is_mission_completed=lambda mid: False)
        self.rules = ShopRules()
        self.env = make_env(shop=module.Shop(self.rules, self.ctx), rules=self.rules, ctx=self.ctx)

    def frame(self):
        call("shop", self.env, {"action": "shop"})
        return self.env.emit.only("shop")[-1]

class ShopRelatedRows(ShopCase):
    """related 走真 slay_features.display_related_tech。"""

    def test_rows_carry_related_entries_with_machine_keys(self):
        frame = self.frame()
        row = next(entry for entry in frame["rows"] if entry["itemId"] == "Marine")
        techs = [tech for tech, _count in self.slay_features.display_related_tech(self.ctx, "Marine")]
        self.assertTrue(techs, "真 display_related_tech 对陆战队员应有相关科技")
        self.assertEqual([entry["key"] for entry in row["related"]], ["item:" + tech for tech in techs],
                         "related[].key 必须是 event_detail 认的 item:<AP 物品名>")
        for entry in row["related"]:
            self.assertIsInstance(entry["name"], str, "name 是显示名（shop_entry_display_name 经 tr）")
            self.assertFalse(entry["name"].startswith("item:"), "机器键不许混进显示名")
            self.assertIsInstance(entry["quality"], int, "quality 是 slay_item_quality.grade 的整数档")
            self.assertIsInstance(entry["owned"], bool)
            self.assertIn("icon", entry)

    def test_related_key_reaches_the_event_detail_handler(self):
        related = self.frame()["rows"][0]["related"]
        key = next(entry["key"] for entry in related
                   if entry["key"].removeprefix("item:") in self.rules.table)
        call("event_detail", self.env, {"action": "event_detail", "key": key})
        detail = self.env.emit.one("event_detail")
        import slay_zhcn
        self.assertEqual(detail["title"], slay_zhcn.tr(key.removeprefix("item:")),
                         "related[].key 必须被 event_detail 认成同一个物品")
        # 点回单位本身（行上的 itemId）时，详情里的相关科技就是商店 related[] 的同一份列表。
        call("event_detail", self.env, {"action": "event_detail", "key": "item:Marine"})
        unit_detail = self.env.emit.only("event_detail")[-1]
        self.assertTrue(unit_detail["related"], "单位详情应能看到相关科技")
        self.assertEqual([entry["key"] for entry in unit_detail["related"]],
                         [entry["key"] for entry in self.frame()["rows"][0]["related"]],
                         "详情与商店行必须来自同一个 display_related_tech")


class ShopHoldingText(ShopCase):
    """卡片「持有 / 等级 / 来源」：行的 holding / origin 必须与 Kivy 的逐字一致。

    比对对象是 slay_command_ui.py:219-230 的真源码（kivy_holding_text 从文件里取，不 import Kivy），
    入参 entry 的键就是 inventory_rows 的形状（slay_the_starcraft.py:5913-5935）。
    """

    def test_rows_reuse_the_kivy_texts(self):
        holding_text, origin_text = kivy_holding_text()
        entries = {row["canonical_name"]: row for row in self.rules.inventory_rows(self.ctx)}
        rows = {row["itemId"]: row for row in self.frame()["rows"]}
        self.assertGreaterEqual(len(rows), 4, "桩里给了四个条目")
        for name, row in rows.items():
            # 补上 id：Kivy 收的卡片 entry 是 RelicRow 形状（有 id），而 .get 的默认值会被求值，
            # 没有 id 时真函数自己会 KeyError（shop.py 的 leveled 用 or 绕开了这一处）。
            entry = {"id": name, **entries.get(name, {"canonical_name": name, "total": 0})}
            # 0 持有的那一支是 :124 的 Not Owned（holding_text 自己只会说「已获得」）。
            self.assertEqual(row["holding"], holding_text(entry) if entry.get("total") else "未获得",
                             f"{name} 的持有文案")
            self.assertEqual(row["origin"], origin_text(entry), f"{name} 的来源文案")

    def test_the_three_states(self):
        rows = {row["itemId"]: row for row in self.frame()["rows"]}
        self.assertEqual(rows["Marine"]["holding"], "已获得", "不可叠加且已拥有 → :222 的 Owned")
        self.assertEqual(rows["Marine"]["origin"], "来源：军需品 · 商店",
                         ":224-230 只给可叠加条目追加次数，Marine 不是可叠加的")
        self.assertEqual(rows["Progressive Stimpack (Marine)"]["holding"], "等级：2", "有等级 → :221 的 Level")
        self.assertEqual(rows["potion::combat_3"]["holding"], "持有 ×1", "可叠加 → :222 的 Owned ×")
        self.assertEqual(rows["Marauder"]["holding"], "未获得", "没持有 → :124 的 Not Owned")
        self.assertEqual(rows["Marauder"]["origin"], "", "没有来源就不写")


class InventoryHoldingText(unittest.TestCase):
    """仓库卡信息行：与商店同一份 holding_text / origin_text（actions/inventory.py 的 snapshot）。

    仓库投影（inventory.py）只给每行加 canonical；文案仍由 shop.py 的那两个函数算，
    所以两边不会各写一套。入参形状同 inventory_rows（canonical_name / ap_count / shop_count / total）。
    """

    def setUp(self):
        self.ctx = SimpleNamespace(slay_config={"game_mode": "classic", "commander_id": "raynor",
                                                "races": ["terran"]},
                                   is_mission_completed=lambda mid: False)
        self.rules = ShopRules()
        self.page = SimpleNamespace(tokens={}, snapshot=self.snapshot)
        self.env = make_env(rules=self.rules, ctx=self.ctx, inventory=self.page)

    @staticmethod
    def snapshot():
        rows = [
            dict(name="Marine", title="陆战队员", canonical="Marine", count=3),
            dict(name="Progressive Stimpack (Marine)", canonical="Progressive Stimpack (Marine)", count=2),
            dict(name="potion::combat_3", canonical="potion::combat_3", count=1),
            dict(name="Marauder", canonical="Marauder", count=0),
            dict(name="relic::commander_hyperion", canonical="relic::commander_hyperion", count=1),
        ]
        return {"rows": rows, "primal": False, "summary": ""}

    def frame(self):
        call("inventory", self.env, {"action": "inventory"})
        return self.env.emit.only("inventory")[-1]

    def test_rows_match_the_kivy_texts(self):
        holding_text, origin_text = kivy_holding_text()
        entries = {row["canonical_name"]: row for row in self.rules.inventory_rows(self.ctx)}
        rows = {row["name"]: row for row in self.frame()["rows"]}
        for name, row in rows.items():
            entry = {"id": name, **entries.get(name, {"canonical_name": name, "total": row["count"]})}
            self.assertEqual(row["holding"], holding_text(entry) if entry.get("total") else "未获得",
                             f"{name} 的持有文案")
            self.assertEqual(row["origin"], origin_text(entry), f"{name} 的来源文案")
            self.assertNotIn("canonical", row, "canonical 是投影内部字段，不进帧")

    def test_the_three_states(self):
        rows = {row["name"]: row for row in self.frame()["rows"]}
        self.assertEqual(rows["Marine"]["holding"], "已获得")
        self.assertEqual(rows["Marine"]["origin"], "来源：军需品 · 商店")
        self.assertEqual(rows["Progressive Stimpack (Marine)"]["holding"], "等级：2")
        self.assertEqual(rows["potion::combat_3"]["holding"], "持有 ×1")
        self.assertEqual(rows["potion::combat_3"]["origin"], "来源：商店 1")
        self.assertEqual(rows["Marauder"]["holding"], "未获得")
        self.assertEqual(rows["Marauder"]["origin"], "")
        self.assertEqual(rows["relic::commander_hyperion"]["holding"], "已获得")
        self.assertEqual(rows["relic::commander_hyperion"]["origin"], "")


class ShopRules:
    """shop.Shop.snapshot 读的规则入口；真实现全在存档与 AP 物品表里。"""

    SHOP_STOCK_LOGIC_VERSION = 1
    # holding_text / origin_text 的 leveled() / stackable() 读的就是这几张真表
    # （slay_command_ui.py:201-217）：桩必须与真规则一致，否则「和 Kivy 逐字比对」没意义。
    MERCENARY_CUSTOM_UPGRADE_ITEMS = slay_rules.MERCENARY_CUSTOM_UPGRADE_ITEMS
    KERRIGAN_CUSTOM_ITEMS = slay_rules.KERRIGAN_CUSTOM_ITEMS
    SPEAR_CUSTOM_ITEMS = slay_rules.SPEAR_CUSTOM_ITEMS
    NOVA_BOYFRIEND = slay_rules.NOVA_BOYFRIEND
    _is_stackable_progressive_item = staticmethod(slay_rules._is_stackable_progressive_item)
    TERRAN_CONTRACTS = ()
    ZERG_CONTRACTS = ()
    PROTOSS_CONTRACTS = ()
    RETIRED_STORE_RESEARCH = ()
    RACE_WEAPON_ARMOR_UPGRADE_ITEMS = frozenset()
    DEFENSIVE_STRUCTURE_ITEMS = frozenset()
    FIVE_X_GENERIC_UPGRADE_ITEMS = frozenset()
    RETIRED_BASIC_RESEARCH = frozenset()
    PROTOSS_MERCENARY_ITEMS = frozenset()

    def __init__(self):
        self.data = {"rooms": {}}
        self.table = slay_rules._item_table()

    def state(self, ctx): return self.data
    def state_ready(self, ctx): return True
    def enabled(self, ctx): return True
    def chosen_path(self, ctx): return []
    def _persist_state(self, ctx): return None
    def credits(self, ctx): return 800
    def victory_count(self, ctx): return 0
    def shop_sale_items(self, ctx, preserve=True): return []
    def shop_sections(self, ctx):
        return [("Human Units", ["Marine", "Marauder", "Progressive Stimpack (Marine)"]),
                ("Consumables", ["potion::combat_3"])]
    def _item_table(self): return self.table
    def _owned_unlock_names(self, ctx): return {}
    def shop_stock(self, ctx): return []
    def shop_render_states(self, ctx, names): return {name: (False, True, 120) for name in names}
    def price_for_item(self, name, ctx): return 50
    def shop_entry_display_name(self, name): return name
    def shop_entry_description(self, name): return ""
    def shop_entry_icon(self, name): return ""
    def _logic_owned_item_counts(self, ctx): return {"Combat Shield (Marine)": 1}
    def _is_general_upgrade_item(self, name): return False
    def _is_explicit_race_global_upgrade(self, name): return False
    def _unit_specific_parent_names(self, name, table=None): return ()
    def _is_unit_specific_upgrade(self, name, table=None): return False
    def purchased_count(self, ctx, name): return 0
    def basic_research_level(self, ctx, name): return 0
    def inventory_rows(self, ctx):
        """真形状同 slay_the_starcraft.py:5913-5935（canonical_name / ap_count / shop_count / total）。"""
        return [dict(canonical_name="Marine", ap_count=1, shop_count=2, total=3),
                dict(canonical_name="Progressive Stimpack (Marine)", ap_count=2, shop_count=0, total=2),
                dict(canonical_name="potion::combat_3", ap_count=0, shop_count=1, total=1)]
    def _item_race_key(self, name): return "terran"
    def shop_category_for_item(self, name, ctx, owned=None): return "Terran Units"
    def _is_kerrigan_item(self, name, item=None): return False
    def _is_spear_item(self, name, item=None): return False
    def _is_nova_campaign_item(self, name, item=None): return False
    def _is_unit_or_morph_unlock_type(self, display): return display == "Unit"
    def _is_mercenary_unit(self, name, item=None): return False


class ChartRules:
    """chart_snapshot 的判定入口；hidden()、record_text 与效果名/严重度表都是真模块。"""

    # tooltip 的严重度色与名字直接取真表（route_view.mission_effects 只做换算与过滤）。
    KERRIGAN_UNLOCK = slay_rules.KERRIGAN_UNLOCK
    GOLDEN_GOOSE_MUTATIONS = slay_rules.GOLDEN_GOOSE_MUTATIONS
    BLESSING_SEVERITY = slay_rules.BLESSING_SEVERITY
    _mission_effect_name = staticmethod(slay_rules._mission_effect_name)
    _mission_effect_description = staticmethod(slay_rules._mission_effect_description)

    def __init__(self, nodes):
        self._nodes = nodes
        self.status = "open"

    def node(self, ctx, mid): return self._nodes.get(mid)
    def node_status(self, ctx, mid): return self.status
    def completed_mission_ids(self, ctx): return set()
    def mission_is_difficulty_outlier(self, ctx, mid): return False
    def state(self, ctx): return {"rooms": {}}
    def exact_item_for_location(self, ctx, loc): return f"奖励 #{loc}"
    def item_reward_markup(self, item): return f"[color=72E09D]{item}[/color]"
    # 真实现要读 ctx 的局面；这里只证明「过滤」与「门槛」两处接线。
    def _mutation_allowed_for_mission(self, ctx, mid, effect): return effect != "disabled_mutation"
    def _progression_owned(self, ctx, item_name):
        return bool(getattr(self, "owns_kerrigan", False)) and item_name == self.KERRIGAN_UNLOCK


class LocationNames:
    """ctx.location_names.lookup_in_game 的替身（CommonClient 的 LookupDict）。"""

    def __init__(self, names):
        self.names = names

    def lookup_in_game(self, loc): return self.names[loc]


class RouteChartEventRecord(unittest.TestCase):
    """route_view.chart_snapshot 是真实现：事件房正文由 slay_events.record_text 渲染。"""

    RECORD = {
        "title": "A Cry in the Fog",
        "title_zh": "迷雾中的呼救",
        "selected": "help",
        "options": [
            {"id": "help", "title": "Answer the call", "title_zh": "伸出援手",
             "cost": 0, "gain": 150, "chance": 1},
            {"id": "leave", "title": "Walk away", "title_zh": "转身离开",
             "cost": 0, "gain": 0, "chance": 1, "discard": "upgrade"},
        ],
    }

    def setUp(self):
        import route_view
        self.route_view = route_view
        self.nodes = {
            7: {"room_type": "event", "act": 1, "layer": 0, "mission_name": "迷雾中的呼救",
                "event_record": dict(self.RECORD), "next": [8]},
            8: {"room_type": "battle", "act": 1, "layer": 1, "mission_name": "Zero Hour", "next": []},
            9: {"room_type": "event", "act": 1, "layer": 0, "mission_name": "未知信号点", "next": []},
        }
        self.ctx = SimpleNamespace(slay_config={"enabled": True, "game_mode": "expedition"},
                                   mission_id_to_location_ids={7: {0: "Victory"}, 8: {0: "Victory"}, 9: {0: "Victory"}},
                                   locations_for_mission_id=lambda mid: (),
                                   missing_locations=set(),
                                   location_names=LocationNames({}))

    def test_only_a_completed_event_room_carries_the_rendered_record(self):
        import slay_events
        chart = self.route_view.chart_snapshot(ChartRules(self.nodes), self.ctx, self.nodes, {7}, lambda text: text)
        by_id = {node["id"]: node for node in chart}
        self.assertEqual(by_id[7]["event_record"], slay_events.record_text(self.RECORD),
                         "事件房正文必须是 record_text 的输出（Kivy :868-871 的同一份正文）")
        self.assertNotIn("event_record", by_id[8], "战斗节点没有记录正文")
        self.assertNotIn("event_record", by_id[9], "没有记录的事件房不发该键")


class RouteChartRemaining(unittest.TestCase):
    """route_view.remaining_locations 复刻 client_gui.py:1774-1797，正文见 :11580-11594。"""

    def setUp(self):
        import route_view
        from worlds.sc2.locations import lookup_location_id_to_type
        self.route_view, self.type_of = route_view, lookup_location_id_to_type
        self.codes = sorted(lookup_location_id_to_type)[:3]
        self.names = {code: f"地点{index}" for index, code in enumerate(self.codes)}
        self.names[999999] = "已收集"
        self.nodes = {
            2: {"room_type": "battle", "act": 1, "layer": 1, "mission_name": "The Outlaws", "next": [],
                "credit_reward": 120, "kerrigan": True, "lotv": True,
                "mutators": ["leviathan_in_orbit", "dark_archons", "disabled_mutation"],
                "blessings": ["speedy"]},
            3: {"room_type": "event", "act": 1, "layer": 0, "mission_name": "未知信号点", "next": []},
        }
        self.ctx = SimpleNamespace(
            slay_config={"enabled": True, "game_mode": "expedition"},
            mission_id_to_location_ids={2: {0: "Victory"}, 3: {0: "Victory"}},
            missing_locations={self.codes[0], self.codes[2]},
            locations_for_mission_id=lambda mid: [self.codes[2], self.codes[0], 999999] if mid == 2 else [999999],
            location_names=LocationNames(self.names),
        )
        self.rules = ChartRules(self.nodes)

    def chart(self):
        return {node["id"]: node for node in
                self.route_view.chart_snapshot(self.rules, self.ctx, self.nodes, {2}, lambda text: text)}

    def test_only_missing_locations_and_sorted_like_kivy(self):
        expected = [dict(name=self.names[loc], item=f"[color=72E09D]奖励 #{loc}[/color]")
                    for _, _, loc in sorted((self.type_of[loc], self.names[loc], loc)
                                            for loc in (self.codes[2], self.codes[0]))]
        self.assertEqual(self.chart()[2]["remaining"], expected,
                         "只发 missing_locations，并按 client_gui.py:1797 的 sorted(locations) 排序；"
                         "item 是 item_reward_markup 的颜色 markup（slay_the_starcraft.py:11591）")
        self.assertNotIn("remaining", self.chart()[3], "事件房没有未收集清单")

    def test_tooltip_sections_follow_mission_tooltip_section(self):
        node = self.chart()[2]
        self.assertEqual(node["status"], "open", "node_status 原值直传（:11533，前端按 status_names 译）")
        self.assertEqual(node["reward"], 120, "Victory reward 取 credit_reward（:11537）")
        self.assertFalse(node["kerrigan"], "没有 KERRIGAN_UNLOCK 时不出 Kerrigan 行（:11541 的 _progression_owned 门槛）")
        self.assertTrue(node["lotv"], "Spear of Adun 取节点的 lotv（:11545）")
        self.assertEqual([(row["name"], row["color"]) for row in node["mutators"]],
                         [("Leviathan In Orbit", "FF8888"), ("Archons", None)],
                         "突变按 _mutation_allowed_for_mission 过滤（:11551），颜色取 :11477-11487 的严重度表")
        self.assertEqual(node["mutators"][0]["desc"], slay_rules.EFFECT_DESCRIPTIONS["leviathan_in_orbit"],
                         "说明取 _mission_effect_description（:3729）")
        self.assertEqual([(row["name"], row["color"]) for row in node["blessings"]],
                         [("Speedy", "BC7BEE")], "祝福颜色取 :11569 的严重度表")
        self.rules.owns_kerrigan = True
        self.assertTrue(self.chart()[2]["kerrigan"], "拥有 KERRIGAN_UNLOCK 时才出 Kerrigan 行")
        self.assertNotIn("status", self.chart()[3], "房间节点没有这些段")

    def test_hidden_battle_does_not_leak_its_locations(self):
        from unittest.mock import patch
        with patch("slay_expedition.hidden", return_value=True):
            node = self.chart()[2]
        self.assertNotIn("remaining", node, "迷雾遮住的节点只发房间名（slay_command_ui.py:1541）")

    def test_locked_battle_carries_the_node_status(self):
        """锁定节点也带 node_status 原值：前端据此分 :1416-1417（future/loading）与 :1418-1419。"""
        self.rules.status = "loading"
        chart = self.route_view.chart_snapshot(self.rules, self.ctx, self.nodes, set(), lambda text: text, 1)
        node = {entry["id"]: entry for entry in chart}[2]
        self.assertEqual(node["state"], "locked", "不在前沿、没开自由选关 → locked")
        self.assertEqual(node["status"], "loading", "battle_tooltip 的 status 就是 node_status 原值（:11533）")

    def test_nodes_carry_the_kivy_hidden_flag(self):
        """Kivy :1641-1642 的 hidden(slay,ctx,mid) 原值；雾关着时是 false（slay_expedition.py:994）。"""
        self.assertFalse(self.chart()[2]["hidden"], "fog_of_war 没开：不遮")
        from unittest.mock import patch
        with patch("slay_expedition.hidden", return_value=True):
            self.assertTrue(self.chart()[2]["hidden"], "迷雾节点发原值，前端据此拦动作（:1641-1642）")

    def test_free_select_keeps_the_fog_gate(self):
        """自由选关只放开 can_launch（slay_the_starcraft.py:3812-3816），不放开 :1641 的雾门。"""
        from unittest.mock import patch
        self.ctx.slay_config["developer_free_select"] = True
        with patch("slay_expedition.hidden", return_value=True):
            chart = self.route_view.chart_snapshot(self.rules, self.ctx, self.nodes, set(), lambda text: text, 1)
        node = {entry["id"]: entry for entry in chart}[2]
        self.assertTrue(node["free"])
        self.assertEqual(node["state"], "open", "自由选关让战斗节点可启动，所以只能靠 hidden 拦")
        self.assertTrue(node["hidden"], "hidden 不受 can_launch 旁路影响")


class RouteMerchantGate(unittest.TestCase):
    """state_ready 与 merchant_open 都是真模块；route 帧的 stateReady 就取 ctx.slay_state_loaded。"""

    def setUp(self):
        from worlds.sc2 import slay_the_starcraft as rules
        import slay_expedition
        self.expedition = slay_expedition
        self.rules = SimpleNamespace(
            state_ready=rules.state_ready,
            chosen_path=lambda ctx: list(ctx.path),
            node=lambda ctx, mid: ctx.nodes.get(mid),
            state=lambda ctx: {"rooms": {}},
        )
        self.ctx = SimpleNamespace(
            slay_config={"enabled": True, "game_mode": "expedition"}, slay_state_loaded=False,
            path=[], nodes={}, is_mission_completed=lambda mid: False,
        )

    def test_expedition_merchant_stays_closed_until_the_state_is_loaded(self):
        self.assertFalse(self.rules.state_ready(self.ctx))
        self.assertFalse(self.expedition.merchant_open(self.rules, self.ctx))
        self.ctx.slay_state_loaded = True
        self.assertTrue(self.rules.state_ready(self.ctx))
        self.assertTrue(self.expedition.merchant_open(self.rules, self.ctx))

    def test_standard_mode_needs_an_unfinished_merchant(self):
        self.ctx.slay_config["game_mode"] = "adventure"
        self.assertFalse(self.expedition.merchant_open(self.rules, self.ctx), "没站在商贩节点上")
        self.ctx.slay_state_loaded = True
        self.ctx.path = [7]
        self.ctx.nodes = {7: {"room_type": "merchant"}}
        self.assertTrue(self.expedition.merchant_open(self.rules, self.ctx))

    def test_adventure_mode_is_expedition_not_the_adventure_game_mode(self):
        """Kivy 的 adventure_mode = slay_expedition.enabled（:268-269），MODE='expedition'（:11）。"""
        self.ctx.slay_config["game_mode"] = "adventure"
        self.assertFalse(self.expedition.enabled(self.ctx),
                         "game_mode=adventure 是标准模式，不是 Kivy 的 adventure_mode")
        self.ctx.slay_config["game_mode"] = "expedition"
        self.assertTrue(self.expedition.enabled(self.ctx))

    def test_developer_mode_opens_the_merchant_without_a_merchant_node(self):
        self.ctx.slay_config["game_mode"] = "adventure"
        self.ctx.slay_config["developer_mode"] = True
        self.assertFalse(self.rules.state_ready(self.ctx), "开发者旁路不读 state_ready")
        self.assertTrue(self.expedition.merchant_open(self.rules, self.ctx),
                        "slay_expedition.py:829 的开发者旁路必须直接放行")

    def test_run_name_comes_from_the_manifest(self):
        from worlds.sc2 import slay_launcher as launcher
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "manifest.json").write_text(
                json.dumps({"player_name": "旅行者", "save_name": "冒险 1d8f6162830f6e5e"}), "utf-8")
            self.assertEqual(launcher.load_manifest(Path(tmp)).get("save_name"), "冒险 1d8f6162830f6e5e")


class RouteSemanticFlags(unittest.TestCase):
    """route emit 的两个真布尔；键由 check-fixtures 的源码扫描确认，fixture 必须带同一对键。"""

    @classmethod
    def setUpClass(cls):
        cls.checker = _support.load_check_fixtures()

    def test_route_emit_declares_adventure_and_developer_modes(self):
        keys = self.checker.collect()["route"]["keys"]
        self.assertTrue({"adventureMode", "developerMode"} <= keys,
                        "session.py 的 route emit 缺 adventureMode/developerMode")

    def test_shipped_route_fixture_carries_them(self):
        frame = json.loads((_support.ROOT / "web/frontend/src/fixtures/route.json").read_text("utf-8"))
        self.assertIs(frame["adventureMode"], False,
                      "mode=adventure 不是冒险商店（enabled 只看 game_mode == 'expedition'）")
        self.assertIs(frame["developerMode"], False)


class PrimalRules:
    """PrimalChamber 需要的存档入口；基因组本身全走真 slay_dehaka_genetics。"""

    def __init__(self):
        self.data = {"rooms": {}}

    def state(self, ctx): return self.data
    def _persist_state(self, ctx): return None
    def state_ready(self, ctx): return True
    def credits(self, ctx): return 800
    def victory_count(self, ctx): return 0
    def shop_entry_display_name(self, name): return name
    def shop_entry_description(self, name): return ""
    def shop_entry_icon(self, name): return ""


class PrimalCompatible(unittest.TestCase):
    """primal_chamber.PrimalChamber.snapshot 是真实现；compatible 由 genetics.compatible 算。"""

    def setUp(self):
        import primal_chamber
        self.primal_chamber = primal_chamber
        self.ctx = SimpleNamespace(
            slay_config={"game_mode": "expedition", "commander_id": "dehaka",
                         "commander_mode": True, "run_seed": "l2"},
            is_mission_completed=lambda mid: False,
        )

    def test_each_unit_ships_its_compatible_module_ids(self):
        import slay_dehaka_genetics as genetics
        frame = self.primal_chamber.PrimalChamber(PrimalRules(), self.ctx).snapshot()
        modules = genetics.display_modules()
        raw_units = {row["id"]: row for row in genetics.display_units()}
        self.assertTrue(frame["units"])
        for unit in frame["units"]:
            self.assertIn("compatible", unit)
            allowed = set(unit["compatible"])
            self.assertLessEqual(allowed, set(frame["inventory"]), "只能列出背包里真有货的模块")
            for slot in unit["slots"]:
                self.assertLessEqual(set(slot["choices"]), allowed, "槽位可装 = 单位可装")
            self.assertLessEqual(set(unit["choices"]), allowed, "基因槽可装也算可装")
            raw = raw_units[unit["id"]]
            expected = [mid for mid in frame["inventory"]
                        if any(genetics.compatible(raw, modules[mid], slot)
                               for slot in (*raw["slots"], {"type": "gene"}))]
            self.assertEqual(unit["compatible"], expected,
                             f"{unit['id']} 的 compatible 必须等于 genetics.compatible 的并集")


class StoryChoicesCredits(unittest.TestCase):
    """故事屏页头军费：choices 帧自己带 credits（actions/battle.py、events.py 的 emit）。

    TODO 时代是「借 route 快照」；现在帧里就是 Kivy 的 event_shell 读的同一个实时值。
    """

    @classmethod
    def setUpClass(cls):
        cls.checker = _support.load_check_fixtures()

    def test_choices_emit_declares_credits(self):
        keys = self.checker.collect()["choices"]["keys"]
        self.assertIn("credits", keys, "choices 帧必须带 credits（Kivy 的 event_shell 读 ctx 实时军费）")

    def test_gift_scene_carries_the_live_balance(self):
        from slay_web.actions import events
        env = make_env(
            rules=SimpleNamespace(credits=lambda ctx: 800, shop_entry_display_name=lambda name: name),
            ctx=SimpleNamespace(slay_config={}), tr=lambda text: text, gear=SimpleNamespace())
        events.gift_scene(env, _env.Rules.MID, [dict(id="credits", title="军费", items=[])])
        self.assertEqual(env.emit.one("choices")["credits"], 800,
                         "choices 帧的 credits 必须是 rules.credits 的实时值")


class StoryBriefingFields(unittest.TestCase):
    """简报：world（星球贴图查表键）与 credits 拆解，fixture 与 emit 必须同一个形状。"""

    @classmethod
    def setUpClass(cls):
        cls.checker = _support.load_check_fixtures()

    def test_emit_declares_world(self):
        keys = self.checker.collect()["briefing"]["keys"]
        self.assertIn("world", keys, "session.py 的 show_briefing 必须发 world（info.mission_name）")

    def test_fixtures_carry_world_credit_breakdown_and_checkpoint_rows(self):
        for name in ("briefing.json", "briefing_preview.json"):
            frame = json.loads((_support.ROOT / "web/frontend/src/fixtures" / name).read_text("utf-8"))
            self.assertTrue(frame["world"], f"{name} 缺 world：星球贴图没有查表键")
            self.assertEqual(set(frame["credits"]), {"base", "severity", "factor", "adjustment"},
                             f"{name} 的 credits 必须是拆解对象（slay_mission_briefing.py:90）")
            row = frame["checkpoints"][0][0]
            self.assertTrue({"objective", "reward", "checked", "type"} <= set(row),
                            f"{name} 的检查点必须是 checkpoint_rows 的字段（slay_mission_briefing.py:46-47）")
            self.assertNotIn("name", row, "name/done 是旧 fixture 的写法，已删")


if __name__ == "__main__":
    unittest.main()
