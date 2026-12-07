"""L2：装备档案（slay_room_ui.gear_collection）与指挥官详情（slay_commander_ui.build_page）的字段契约。

真 action 处理器（web/backend/slay_web/actions/{inventory,facility}.py）+ 桩 env（_env.py）：
装备账本换成定值（真账面要整份存档），标题/说明/图标/品质/计数仍走真 slay_* 模块，
所以断言的是「字段从哪个函数来、按钮落到哪个函数」，与 check-fixtures 的 fixture 互相印证。

跑法：Runtime/Python/python.exe -m unittest discover -s web/tests -v
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import make_env  # noqa: E402
from slay_web import actions  # noqa: E402

TOKEN = re.compile(r"^[0-9a-f]{24}$")

# 四个槽都取真目录里的条目；遗物覆盖「普通 / 单位 / 初始」三档筛选（Kivy :262）。
LEDGER = {
    "capacity": 5,
    "relics": ["commander_hyperion", "air_support", "boon_heavy_armor", "initial_roaring_conch"],
    "potions": ["air_support", "assembly_line"],
    "pending": ["blink_blessing"],
    "support": ["combat_1", "combat_5"],
}


class GearModule:
    """slay_adventure_gear 的替身：只有账本与 use_potion 是桩，其余函数全用真模块。"""

    def __init__(self, ledger=None, enabled=True):
        import slay_adventure_gear as real
        self._real = real
        self._ledger = dict(LEDGER if ledger is None else ledger)
        self._enabled = enabled
        self.used = []
        self.RELIC = real.RELIC
        self.POTION = real.POTION

    def __getattr__(self, name):
        return getattr(self._real, name)

    def enabled(self, ctx):
        return self._enabled

    def gear(self, s, ctx):
        return {key: list(value) if isinstance(value, list) else value for key, value in self._ledger.items()}

    def use_potion(self, ctx, index):
        self.used.append(index)
        return True


class HashableRules(SimpleNamespace):
    """SimpleNamespace 定义了 __eq__ 因而不可哈希；slay_item_quality.grade 是 lru_cache，键里带 rules。"""

    __hash__ = object.__hash__
    __eq__ = object.__eq__


def rules_stub(**overrides):
    """装备档案与指挥官详情读到的规则入口；与 _env.Rules 同一约定，缺的字段这里补齐。"""
    from worlds.sc2 import slay_the_starcraft as slay_rules
    below = dict(
        state=lambda ctx: {"rooms": {}},
        chosen_path=lambda ctx: [],
        current_frontier=lambda ctx: [],
        _item_table=lambda: {},
        PROTOSS_MERCENARY_ITEMS=frozenset(),
        ROYAL_GUARD_UNIT_ITEMS=frozenset(),
        _is_mercenary_unit=lambda name, item=None: False,
        shop_entry_display_name=lambda name: name,
        shop_entry_description=lambda name: "",
        shop_entry_icon=lambda name: "",
        # slay_gear_rules.effect_quality 只按这张严重度表折算品质；
        # slay_adventure_gear.effect_description 对未著书的效果读 EFFECT_DESCRIPTIONS。
        BLESSING_SEVERITY=slay_rules.BLESSING_SEVERITY,
        EFFECT_DESCRIPTIONS=slay_rules.EFFECT_DESCRIPTIONS,
    )
    below.update(overrides)
    return HashableRules(**below)


class InventoryPage:
    """inventory.Inventory 的替身：快照是定值，use() 只记录调用（档案令牌不走它）。"""

    def __init__(self):
        self.calls = []

    def snapshot(self):
        return {"rows": [], "primal": False, "summary": ""}

    def use(self, token, discard=False):
        self.calls.append((token, discard))
        return False


def archive_env(running=False, gear=None):
    rules = rules_stub()
    ctx = SimpleNamespace(slay_config={"game_mode": "classic"})
    page = InventoryPage()
    env = make_env(running=running, rules=rules, ctx=ctx, inventory=page,
                   gear=gear if gear is not None else GearModule())
    return env, page


def call(action, env, payload):
    """session.py:333 的派发表：处理器真跑，帧落在 env.emit。"""
    return actions.dispatch(action, payload)(env, payload)


def archive_frame(env, action="inventory", payload=None):
    call(action, env, payload or {"action": action})
    return env.emit.only("inventory")[-1]


def entry(frame, key):
    return next(row for row in frame["archive"]["entries"] if row["key"] == key)


class GearArchiveFields(unittest.TestCase):
    """inventory 帧的 archive：四个槽、品质色表、遗物计数、筛选键与一次性令牌。"""

    def test_four_slots_with_the_kivy_tab_labels(self):
        env, _ = archive_env()
        frame = archive_frame(env)
        archive = frame["archive"]
        self.assertEqual([tab["id"] for tab in archive["tabs"]],
                         ["relics", "potions", "pending", "support"],
                         "槽位就是 slay_adventure_gear.gear() 账本的四个列表")
        self.assertEqual([row["id"] for row in archive["filters"]],
                         ["all", "general", "unit", "initial"], "四档筛选照 Kivy :262")
        self.assertEqual(len(archive["entries"]), 9, "4 遗物 + 2 消耗品 + 1 已准备 + 2 战斗支援")

    def test_relic_row_carries_quality_colour_and_counter(self):
        env, _ = archive_env()
        row = entry(archive_frame(env), "relic::commander_hyperion")
        self.assertEqual(row["storage"], "relics")
        self.assertEqual(row["action"], "toggle", "遗物的按钮是临时禁用/恢复（Kivy :224-231）")
        self.assertFalse(row["canDiscard"], "遗物没有丢弃（Kivy :232 只对 potion 前缀给按钮）")
        self.assertEqual(row["counter"], "0/5", "relic_counter 的计数徽章（Kivy :152-163）")
        self.assertEqual((row["quality"], row["color"]), (8, "#FFE29A"),
                         "指挥官遗物的档位与颜色来自 slay_item_quality.QUALITIES")
        self.assertEqual(row["title"], "休伯利安已抵达", "标题来自 catalog_entry 的名字表")
        self.assertIn("独特 · 指挥官遗物", row["description"], "说明尾部是 quality_line 的品质行")
        self.assertTrue(row["initialOnly"], "catalog_entry 的 initial_only 决定初始遗物筛选")
        self.assertTrue(TOKEN.match(row["token"]), "令牌是 token_hex(12) 的 24 位小写 hex")

    def test_potion_row_can_be_prepared_and_discarded(self):
        env, _ = archive_env()
        row = entry(archive_frame(env), "potion::air_support")
        self.assertEqual((row["storage"], row["action"]), ("potions", "use"))
        self.assertTrue(row["canDiscard"])
        self.assertIsNone(row["counter"], "消耗品没有计数徽章")

    def test_prepared_and_combat_rows_only_match_the_kivy_buttons(self):
        env, _ = archive_env()
        frame = archive_frame(env)
        pending = entry(frame, "potion::blink_blessing")
        self.assertEqual((pending["storage"], pending["action"]), ("pending", ""),
                         "已准备的那份不能再准备（Kivy :214 只认 storage in (None,'potions')）")
        self.assertFalse(pending["canDiscard"], "已准备项连丢弃按钮都没有（owned_selection 只认 potions/support）")
        support = entry(frame, "potion::combat_1")
        self.assertEqual((support["storage"], support["action"]), ("support", ""),
                         "战斗支援在战斗里点，详情页不给准备按钮")
        self.assertTrue(support["canDiscard"])

    def test_disabled_potions_hide_the_archive(self):
        env, _ = archive_env(gear=GearModule(enabled=False))
        self.assertIsNone(archive_frame(env)["archive"], "装备未启用时不发档案（gear.enabled）")


class GearArchiveActions(unittest.TestCase):
    """档案行的按钮：准备 / 禁用与恢复 / 丢弃，落在 Kivy 用的同一批函数上。"""

    def test_relic_row_toggles_the_disable_list(self):
        env, _ = archive_env()
        token = entry(archive_frame(env), "relic::commander_hyperion")["token"]
        env.emit.items.clear()
        with mock.patch("slay_run_options.toggle_disabled", return_value=True) as toggle:
            archive_frame(env, "use_material", {"action": "use_material", "token": token})
        toggle.assert_called_once_with(env.rules, env.ctx, "relic::commander_hyperion")
        self.assertEqual(env.emit.names(), ["inventory"], "成功后只回物资快照，不夹通知")

    def test_potion_row_prepares_for_the_next_battle(self):
        env, _ = archive_env()
        gear = env.gear
        token = entry(archive_frame(env), "potion::air_support")["token"]
        archive_frame(env, "use_material", {"action": "use_material", "token": token})
        self.assertEqual(gear.used, [0], "准备 = slay_adventure_gear.use_potion(ctx, index)")

    def test_combat_row_arms_the_native_slot(self):
        env, _ = archive_env()
        token = entry(archive_frame(env), "potion::combat_5")["token"]
        with mock.patch("slay_battle_potions.select_combat", return_value=True) as select:
            archive_frame(env, "use_material", {"action": "use_material", "token": token})
        select.assert_called_once_with(env.ctx, 1)

    def test_prepared_row_cannot_be_used_again(self):
        env, _ = archive_env()
        token = entry(archive_frame(env), "potion::blink_blessing")["token"]
        env.emit.items.clear()
        call("use_material", env, {"action": "use_material", "token": token})
        self.assertEqual(env.emit.names(), ["notice", "inventory"])
        self.assertEqual(env.emit.one("notice")["message"], "当前状态下无法使用这件物资。")
        self.assertEqual(env.gear.used, [], "已准备项不能再次 use_potion")

    def test_discard_works_on_the_frozen_instance(self):
        env, _ = archive_env()
        token = entry(archive_frame(env), "potion::air_support")["token"]
        with mock.patch("slay_consumable_actions.owned_selection", return_value=("frozen", "")) as selection, \
                mock.patch("slay_consumable_actions.discard_owned", return_value=(True, "")) as discard:
            archive_frame(env, "discard_material", {"action": "discard_material", "token": token})
        self.assertEqual(selection.call_args.args[:3], (env.rules, env.ctx, "potion::air_support"))
        self.assertEqual(selection.call_args.kwargs, {"index": 0, "storage": "potions"})
        discard.assert_called_once_with(env.rules, env.ctx, "frozen")

    def test_running_battle_blocks_the_archive_buttons(self):
        env, _ = archive_env(running=True)
        token = entry(archive_frame(env), "relic::commander_hyperion")["token"]
        with mock.patch("slay_run_options.toggle_disabled", return_value=True) as toggle:
            call("use_material", env, {"action": "use_material", "token": token})
        toggle.assert_not_called()
        self.assertEqual(env.emit.one("notice")["message"], "当前状态下无法使用这件物资。")


def detail_env(commander):
    """facility 帧的环境：真 slay_zhcn.tr + 真 slay_adventure_gear 的标题/说明/图标。"""
    import slay_zhcn
    rules = rules_stub()
    ctx = SimpleNamespace(slay_config={"game_mode": "expedition", "commander_mode": True,
                                       "commander_id": commander, "run_seed": "l2"})
    page = SimpleNamespace(
        commander=commander, rules=rules, ctx=ctx,
        snapshot=lambda: {"commander": commander, "credits": 800, "creditFloor": 0,
                          "permissions": [], "offers": [], "services": []},
        buy=lambda token: True, allocate=lambda key, step: True,
    )
    env = make_env(facility=page, rules=rules, ctx=ctx, gear=GearModule(enabled=False), tr=slay_zhcn.tr)
    return env, rules, ctx


def detail_frame(env):
    call("facility", env, {"action": "facility"})
    return env.emit.one("facility")


GROUPS = {"units": ("Zergling",), "technology": ("Combat Shield (Marine)",),
          "consumables": ("potion::combat_1",)}


class CommanderDetail(unittest.TestCase):
    """facility 帧的 detail：build_page 的立绘/初始遗物/禁用清单/特色军需品与消耗品。"""

    def setUp(self):
        import slay_zhcn
        self.tr = slay_zhcn.tr
        patches = {"forbidden_items": ("Marine",), "supply_groups": GROUPS}
        for name, value in patches.items():
            patcher = mock.patch(f"slay_commanders.{name}", return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_identity_assets_and_accent(self):
        env, _, _ = detail_env("raynor")
        detail = detail_frame(env)["detail"]
        self.assertEqual(detail["portrait"], "/assets/commanders/raynor.png")
        self.assertEqual(detail["icon"], "/assets/commanders/raynor_icon.png")
        self.assertEqual(detail["background"], "/assets/commanders/background_nebula.png",
                         "背景档名照 slay_commander_ui.py:93")
        self.assertEqual(detail["accent"], "#52C4FF", "配色照 slay_commander_ui.py:92 的 accents")
        self.assertEqual(detail["raceIcons"], ["/assets/commanders/race_terran.png"])
        self.assertEqual(detail["races"], ["terran"])
        self.assertEqual(detail["unitLabel"], self.tr_name("initial", "初始兵种"))

    def tr_name(self, key, fallback):
        # 语言可能是 enUS（Config/slay_language.json）：用 lang 的同一个出口算期望值。
        from slay_expedition import lang
        return {"initial": lang("Starting Unit", "初始兵种")}.get(key, fallback)

    def test_starting_relic_comes_from_the_catalog(self):
        env, _, _ = detail_env("raynor")
        relic = detail_frame(env)["detail"]["startingRelic"]
        self.assertEqual(relic["key"], "relic::commander_hyperion")
        self.assertEqual(relic["title"], "休伯利安已抵达")
        self.assertEqual((relic["quality"], relic["color"]), (8, "#FFE29A"))
        self.assertEqual(relic["qualityLine"], "独特 · 指挥官遗物", "Kivy :240 的那一行")
        self.assertEqual(relic["icon"], "/assets/icons/btn-unit-terran-battlecruiser.png",
                         "帧里的图标一律 /assets/…（Icon.tsx:12-13 只认 /、http 或裸名）")

    def test_starting_unit_keeps_the_kivy_ref_key(self):
        env, _, _ = detail_env("raynor")
        unit = detail_frame(env)["detail"]["startingUnit"]
        self.assertEqual(unit["key"], "item:Marine", "点下去落到 open_link 的 item:<名>")
        self.assertEqual(unit["markup"],
                         "[ref=starting-unit][u]" + self.tr("Marine") + "[/u][/ref]",
                         "键照 Kivy :188-191 的 [ref=starting-unit]，名称走 escape_markup")

    def test_disabled_supplies_and_groups(self):
        env, _, _ = detail_env("raynor")
        detail = detail_frame(env)["detail"]
        self.assertEqual(detail["forbidden"]["count"], 1)
        self.assertEqual([row["key"] for row in detail["forbidden"]["items"]], ["item:Marine"])
        self.assertEqual(detail["supplies"]["count"], 2, "特色军需品 = units + technology（Kivy :251-252）")
        self.assertEqual([(group["id"], group["count"]) for group in detail["supplies"]["groups"]],
                         [("units", 1), ("technology", 1)])
        self.assertEqual(detail["consumables"]["count"], 1)
        self.assertEqual(detail["consumables"]["items"][0]["key"], "item:potion::combat_1")

    def test_kerrigan_has_no_disabled_list(self):
        env, _, _ = detail_env("kerrigan")
        detail = detail_frame(env)["detail"]
        self.assertEqual(detail["forbidden"]["count"], 0,
                         "Kivy :245 明写 kerrigan 不列禁用清单（forbidden_items 真跑会给出几百项）")
        self.assertEqual(detail["supplies"]["count"], 2, "清单本身仍照 supply_groups 发")

    def test_unreadable_data_only_drops_the_card(self):
        env, _, _ = detail_env("raynor")
        # facility_detail 会把异常记进日志（生产里要能查），这里顺手把日志收走，别刷测试输出。
        with mock.patch("slay_commanders.forbidden_items", side_effect=RuntimeError("坏存档")), \
                self.assertLogs(level="ERROR"):
            frame = detail_frame(env)
        self.assertIsNone(frame["detail"], "读坏了只缺这一块，设施页其余字段照发")
        self.assertEqual(frame["commander"], "raynor")


class CommanderDetailMissing(unittest.TestCase):
    def test_no_commander_still_answers(self):
        env = make_env(facility=SimpleNamespace(commander=None))
        call("facility", env, {"action": "facility"})
        self.assertEqual(env.emit.names(), ["notice"], "没有指挥官只少了详情，请求仍必须有回声")
        self.assertEqual(env.emit.one("notice")["message"], "本次旅程尚未选择指挥官，设施与采购不可用。")
