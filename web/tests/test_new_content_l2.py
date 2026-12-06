"""L2：作者 1.3.0 的三项新内容能否走到 React 客户端读的帧字段。

1. Boss 变异 OmenV2（AP_BM_OmenLeviathanV2）：真 slay_boss_factors.apply_node 生成一关的因子，
   再走 BattleUI.effects.battle_rows —— 它就是 session.py:163 简报帧 factors 的来源。
   React 侧 screens/story/Briefing.tsx:169-190 读 name/description/icon/severity/blessing。
2. 帝国物品 180001-180010：slay_imperial.patch_archipelago 写 AP 物品表；shop.py snapshot
   的行（name/description/group/category/icon）用真 shop_entry_* 与真 shop_sections 分类。
   React 侧 screens/shop/index.tsx 读 rows[].name/description/group/category/icon。
3. 虚空诅咒：1.3.0 新增的分派/自适应波次只在开局 native command（?SlayHelp voidcurse …），
   不进任何帧字段；这里钉住「命令产物与帧字段互不串味」。

跑法：Runtime/Python/python.exe -X utf8 -m unittest discover -s web/tests -v
"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import _env  # noqa: F401  （把 web/backend 与 Runtime/Archipelago 放进 sys.path）
ASSETS = _env.RUNTIME / "slay_assets"
import _support  # noqa: E402
from _env import make_env  # noqa: E402
import shop as shop_module  # noqa: E402
import slay_imperial  # noqa: E402
from slay_web import actions  # noqa: E402
from test_fields_l2 import ShopCase, ShopRules  # noqa: E402  （商店快照的存档桩）
from worlds.sc2 import slay_the_starcraft as slay_rules  # noqa: E402


class OmenBriefingFactor(unittest.TestCase):
    """OmenV2 走真 boss 因子选择 → 简报帧 factors[]。

    对齐 session.py:158-176 的 show_briefing：帧里的 factors 就是 :163 的
    battle_rows(rules, ctx, mid)，这里只把「存档入口」node() 换成真 apply_node 产出的节点。
    """

    MID = 40  # ap_the_crucible：真实任务 id，last_bastion_allowed 不禁它
    BASE = dict(mission_id=MID, act=4, room_type="boss", layer=3, lane=0,
                mission_pool=0, boss=True, mission_name="Test Finale")

    def setUp(self):
        from worlds.sc2 import slay_the_starcraft as rules
        self.rules = rules
        original = rules.node
        self.addCleanup(setattr, rules, "node", original)
        self.node = self._finale_with_omen()
        rules.node = lambda ctx, mid: dict(self.node) if int(mid) == self.MID else None
        # 端局（act 4 boss）才开放 OmenV2；enabled 关掉，state 走 DEFAULT_STATE（与 _env 的约定一致）。
        self.ctx = SimpleNamespace(slay_config={"game_mode": "expedition"},
                                   is_mission_completed=lambda mid: False)

    @classmethod
    def _finale_with_omen(cls):
        import slay_boss_factors as boss
        for seed in range(1, 400):
            run = {"game_mode": "expedition", "run_seed": seed}
            row = boss.apply_node(cls.BASE, slay_rules.GOLDEN_GOOSE_MUTATIONS, run)
            if boss.OMEN_REBUILD in row.get("mutators", ()):
                return row
        raise AssertionError("真 apply_node 在 400 个种子里都没抽出 OmenV2")

    def frame(self):
        """session.py:163 的取样：model['factors'] 换成 battle_rows 的因子行。"""
        from BattleUI.effects import battle_rows
        factors, _relics, events = battle_rows(self.rules, self.ctx, self.MID)
        return {"mission": self.MID, "factors": factors, "events": events}

    def test_frame_carries_name_description_severity_and_icon(self):
        frame = self.frame()
        row = next((item for item in frame["factors"] if item.get("name") == "噩兆利维坦"), None)
        self.assertIsNotNone(row, "简报帧 factors 里没有 OmenV2：%r" % (frame["factors"],))
        self.assertIn("6分钟后", row["description"])
        self.assertEqual(row["severity"], 10)
        self.assertFalse(row["blessing"], "Boss 变异属于突变组（Briefing.tsx:171 按 blessing 分两组）")
        self.assertEqual(row["status"], "诅咒")
        self.assertTrue(row["icon"].endswith("AP_BM_OmenLeviathan.png"), row["icon"])
        # 简报图标和别的帧一样过 icons()（BattleUI/effects.py:14 的出口）；/assets 挂的是 slay_assets。
        self.assertTrue(row["icon"].startswith("/assets/"), row["icon"])
        self.assertTrue((ASSETS / row["icon"].removeprefix("/assets/")).is_file(),
                        f"图标文件不存在：{row['icon']}")

    def test_every_icon_is_an_asset_url(self):
        """factors/events 里每个非空 icon 都要能直接进 Icon 与 assetUrl。"""
        from test_icons_l2 import check_asset_urls
        check_asset_urls(self, self.frame(), "briefing")

    def test_frame_has_every_field_the_briefing_reads(self):
        # Briefing.tsx:179-186 的 Row 读 title/description/icon/status/severity；分组读 blessing。
        row = next(item for item in self.frame()["factors"] if item.get("name") == "噩兆利维坦")
        for key in ("name", "description", "icon", "status", "blessing", "severity"):
            self.assertIn(key, row, f"简报缺字段 {key}")
        self.assertIsInstance(row["severity"], int, "severity 要能进 fill('严重度 {0}') 的整数位")


class ImperialItemData(unittest.TestCase):
    """帝国物品的 AP 数据：patch_archipelago 的输出与安装后的真物品表。"""

    def test_patch_archipelago_writes_names_tables_and_descriptions(self):
        source = _env.RUNTIME / "worlds" / "sc2" / "item"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "worlds" / "sc2" / "item"
            target.mkdir(parents=True)
            for name in ("item_names.py", "item_tables.py", "item_descriptions.py", "item_groups.py"):
                shutil.copy2(source / name, target / name)
            slay_imperial.patch_archipelago(tmp)
            text = {path.name: path.read_text(encoding="utf-8-sig") for path in target.iterdir()}
            for canonical, row in slay_imperial.SPECS.items():
                key, code = row[0], row[1]
                self.assertIn(f"{key} = {canonical!r}", text["item_names.py"], key)
                self.assertIn(f"item_names.{key}: ItemData({code}, ", text["item_tables.py"], key)
                self.assertIn(f"item_names.{key}: {row[7]!r},", text["item_descriptions.py"], key)
            self.assertEqual(sorted(row[1] for row in slay_imperial.SPECS.values()),
                             list(range(180001, 180011)), "1.3.0 的帝国物品是 code 180001-180010")
            self.assertIn("starport_units.append(item_names.IMPERIAL_WITNESS)", text["item_groups.py"])
            before = {name: (target / name).read_bytes() for name in text}
            slay_imperial.patch_archipelago(tmp)
            after = {name: (target / name).read_bytes() for name in text}
            self.assertEqual(before, after, "patch_archipelago 必须幂等（作者安装器会重复调用）")

    def test_installed_item_table_has_every_code(self):
        table = slay_rules._item_table()
        for canonical, row in slay_imperial.SPECS.items():
            self.assertIn(canonical, table, canonical)
            self.assertEqual(table[canonical].code, row[1], canonical)

    def test_display_name_description_and_category(self):
        import slay_zhcn
        ctx = SimpleNamespace(slay_config={"game_mode": "classic", "races": ["terran"]})
        for canonical, row in slay_imperial.SPECS.items():
            self.assertEqual(slay_zhcn.tr(slay_rules.shop_entry_display_name(canonical)), row[6])
            self.assertTrue(slay_rules.shop_entry_description(canonical), f"{canonical} 没有描述")
            buildings = canonical in (slay_imperial.WITNESS, slay_imperial.EARTH)
            self.assertEqual(slay_rules.shop_category_for_item(canonical, ctx),
                             "Defensive Structures & Detectors" if buildings else "Terran Upgrades", canonical)


class ImperialShopRows(ShopCase):
    """shop.py 的快照行：帝国物品按真 shop_sections 分组、真 shop_entry_* 取名/描述/图标。"""

    def setUp(self):
        super().setUp()
        # 库存列表是存档入口；分类必须让真 shop_sections 算（shop_category_for_item 被
        # slay_imperial.install 包过，见 slay_imperial.py:131）。
        original_owned = slay_rules._owned_unlock_names
        self.addCleanup(setattr, slay_rules, "_owned_unlock_names", original_owned)
        slay_rules._owned_unlock_names = lambda ctx: set()
        sections = slay_rules.shop_sections(self.ctx, stock=list(slay_imperial.SPECS))
        # 10 件里有 5 件是科技；商店默认 5 个科技栏位，会把建筑挤出可见列表（与分类无关，
        # 是 slay_meta_tech.shop_slots 的规则），这里只放开栏位数量。
        meta = __import__("slay_meta_tech")
        original_slots = meta.shop_slots
        self.addCleanup(setattr, meta, "shop_slots", original_slots)
        meta.shop_slots = lambda s, ctx, extra: 99
        self.sections = sections
        self.rules = ImperialRules(sections)
        self.env = make_env(shop=self.module.Shop(self.rules, self.ctx), rules=self.rules, ctx=self.ctx)

    def rows(self):
        return {row["itemId"]: row for row in self.frame()["rows"]}

    def test_rows_use_the_imperial_display_name_and_description(self):
        rows = self.rows()
        self.assertEqual(set(rows), set(slay_imperial.SPECS), "10 件帝国物品都要出现在快照里")
        witness = rows["Imperial Witness"]
        self.assertEqual(witness["name"], "帝国见证者")
        self.assertIn("侦测", witness["description"])
        self.assertTrue(witness["icon"].endswith("btn-unit-terran-blimpmengsk.png"), witness["icon"])
        sonic = rows["Sonic Cannon (Dominion Trooper)"]
        self.assertEqual(sonic["name"], "音波炮（帝国冲锋队）")
        self.assertIn("音波炮", sonic["description"])
        # 行图标必须是 ui/Icon.tsx:12-13 能直接用的地址；绝对路径会被拼成 /assets/icons/D:\\… → 404。
        self.assertEqual(witness["icon"], "/assets/icons/btn-unit-terran-blimpmengsk.png")
        self.assertTrue((_env.RUNTIME / "slay_assets" / witness["icon"].removeprefix("/assets/")).is_file())

    def test_icon_paths_keep_their_slay_assets_subdirectory(self):
        """relic 图标有 events/ 子目录（adventure_gear_catalog.json），不能只留文件名。"""
        from slay_web.actions.shop import icons
        icon = str(_env.RUNTIME / "slay_assets" / "events" / "war3_btnringjadefalcon.png")
        row = icons({"rows": [{"icon": icon, "related": [{"icon": icon}]}]})["rows"][0]
        self.assertEqual(row["icon"], "/assets/events/war3_btnringjadefalcon.png")
        self.assertEqual(row["related"][0]["icon"], "/assets/events/war3_btnringjadefalcon.png")

    def test_rows_are_grouped_by_the_imperial_category(self):
        """帧里的分类名是 tr() 后的显示名；英文原名是 shop_sections 的 key（Kivy 同一套）。"""
        import slay_zhcn
        self.assertIn("Defensive Structures & Detectors", [title for title, _names in self.sections])
        shown = slay_zhcn.tr("Defensive Structures & Detectors")
        frame = self.frame()
        self.assertIn(shown, [section["title"] for section in frame["sections"]])
        rows = {row["itemId"]: row for row in frame["rows"]}
        for name in (slay_imperial.WITNESS, slay_imperial.EARTH):
            self.assertEqual(rows[name]["group"], shown, name)
            self.assertEqual(rows[name]["category"], "technology", name)
        self.assertEqual(rows["Sonic Cannon (Dominion Trooper)"]["group"], slay_zhcn.tr("Terran Upgrades"))


class ImperialRules(ShopRules):
    """只把库存列表与四个展示函数换成帝国物品的真实现；其余存档桩沿用 ShopRules。"""

    def __init__(self, sections):
        super().__init__()
        self.sections = sections

    def shop_sections(self, ctx): return self.sections
    def shop_stock(self, ctx): return [name for _title, names in self.sections for name in names]
    def shop_entry_display_name(self, name): return slay_rules.shop_entry_display_name(name)
    def shop_entry_description(self, name): return slay_rules.shop_entry_description(name)
    def shop_entry_icon(self, name): return slay_rules.shop_entry_icon(name)
    def shop_category_for_item(self, name, ctx, owned=None):
        return slay_rules.shop_category_for_item(name, ctx, owned)


class VoidCurseCommandOnly(unittest.TestCase):
    """1.3.0 的虚空诅咒只在开局 native command，不落任何帧字段。"""

    MID = OmenBriefingFactor.MID

    def setUp(self):
        from worlds.sc2 import slay_the_starcraft as rules
        self.rules = rules
        original = rules.node
        self.addCleanup(setattr, rules, "node", original)
        # 第 3 章、ap_the_crucible：VOID_ADAPTIVE_WAVE_MAPS 命中 → adaptive=1。
        self.node = dict(mission_id=self.MID, launch_mission_id=self.MID, act=3,
                         room_type="battle", layer=5, lane=0, mission_pool=0, mutators=[])
        rules.node = lambda ctx, mid: dict(self.node) if int(mid) == self.MID else None
        self.ctx = SimpleNamespace(slay_config={"game_mode": "expedition"},
                                   is_mission_completed=lambda mid: False)

    def test_command_is_the_only_carrier(self):
        import slay_gear_rules
        from slay_void_curse import VOID_FACTIONS, void_curse_command
        command = void_curse_command(self.rules, self.ctx, self.MID)
        self.assertIsNotNone(command, "第 3 章必须有虚空诅咒命令")
        self.assertTrue(command.startswith("?SlayHelp voidcurse "), command)
        self.assertTrue(command.endswith(" 3 1"), "第 3 章的 adaptiveWaves 必须是 1")
        factions = command.split()[2]
        self.assertNotIn(factions, VOID_FACTIONS.values(), "ap_the_crucible 不在阵营表里时用全 A 兜底")

        native = slay_gear_rules.mission_native_commands(self.rules, self.ctx, self.MID)
        self.assertIn(command, native, "命令必须由开局 native commands 发出")

        from BattleUI.effects import battle_rows
        factors, relics, events = battle_rows(self.rules, self.ctx, self.MID)
        # 简报里另外有一条旧的「虚空诅咒」展示行（BattleUI/effects.py:45-49 的 void_factions），
        # 它只有一段通用说明、没有命令产物 —— 这里钉住这条边界，别把两者混为一谈。
        self.assertIn("虚空诅咒", [row["name"] for row in factors])
        briefing = json.dumps(dict(factors=factors, relics=relics, events=events),
                              ensure_ascii=False, default=str)
        self.assertNotIn(command, briefing, "简报帧不许带命令原文")
        self.assertNotIn(factions, briefing, "简报帧不许带阵营串（命令产物）")

        from route_view import mission_effects
        mutators, blessings = mission_effects(self.rules, self.ctx, self.MID, self.node)
        tooltip = json.dumps(dict(mutators=mutators, blessings=blessings), ensure_ascii=False)
        self.assertNotIn(command, tooltip)
        self.assertNotIn(factions, tooltip)


if __name__ == "__main__":
    unittest.main(verbosity=2)