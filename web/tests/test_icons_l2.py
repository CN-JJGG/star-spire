"""L2：每帧的图标字段都是 Icon.tsx 与 assetUrl() 都直接能用的 /assets/…。

真实现发的是本机绝对路径（item_visuals → local_item_icon，如 D:\\…\\slay_assets\\icons\\x.png）、
catalog 相对路径（icons/…、events/…）、或带 slay_assets/ 前缀的写法（primal 的 ui_icon）。
Icon.tsx:12-13 只认「/」「http」或裸名 —— 不归一就拼成 /assets/icons/D:\\… 或 /assets/icons/icons/…；
assetUrl（story/parts.tsx:27-34）认 slay_assets/，却会把裸名当 /assets/icons/…。
归一在 slay_web/assets_url.py：shop / inventory / facility / route / briefing / primal / event_detail / 馈赠 choices 共用同一处。
"""
from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import RUNTIME, make_env  # noqa: E402
from slay_web import actions, paths  # noqa: E402
from slay_web.assets_url import asset_url  # noqa: E402
from slay_web.hub import Hub  # noqa: E402
from slay_web.server import build_app  # noqa: E402
from test_actions_l2 import call, facility_item, real_facility  # noqa: E402
from test_fields_l2 import ShopCase  # noqa: E402
from test_gear_l2 import GearModule, rules_stub  # noqa: E402

ASSETS = RUNTIME / "slay_assets"


def icon_urls(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "icon":
                yield value
            else:
                yield from icon_urls(value)
    elif isinstance(node, list):
        for value in node:
            yield from icon_urls(value)


def frontend_urls(url):
    """前端两种用法各自的地址：Icon.tsx:12-13 与 story/parts.tsx:27-34 的 assetUrl。"""
    path = url.replace("\\", "/")
    if path.startswith(("/", "http")):
        return path, path
    at = path.rfind("slay_assets/")
    asset = ("/assets/" + path[at + len("slay_assets/"):] if at >= 0
             else "/assets/" + path if "/" in path else "/assets/icons/" + path)
    return "/assets/icons/" + path, asset


def check_asset_urls(case, frame, label):
    """帧里每个非空 icon 都以 /assets/ 开头、不带盘符，且两种前端用法都原样可用。"""
    urls = [url for url in icon_urls(frame) if url]
    case.assertTrue(urls, f"{label} 帧里没有图标，断言会空转")
    for url in urls:
        case.assertTrue(url.startswith("/assets/"), f"{label} 图标不是 /assets/…：{url}")
        case.assertNotIn(":", url.removeprefix("/assets/"), f"{label} 图标带盘符：{url}")
        icon, asset = frontend_urls(url)
        case.assertEqual(icon, url, f"{label} 图标经 Icon 会拼成 {icon}：{url}")
        case.assertEqual(asset, url, f"{label} 图标经 assetUrl 会拼成 {asset}：{url}")


def fixture(name):
    return json.loads((paths.FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def served_path(url):
    """图标 URL → 后端真会读的文件：/assets/extra/<slug>/… 走 EXTRA_ASSETS，其余走 slay_assets。"""
    rest = url.removeprefix("/assets/")
    if not rest.startswith("extra/"):
        return ASSETS / rest
    slug, _, relative = rest.removeprefix("extra/").partition("/")
    for name, folder in paths.EXTRA_ASSETS:
        if name == slug:
            return folder / relative
    return ASSETS / rest


class AssetURLRules(unittest.TestCase):
    """归一规则本身：slay_assets 下保子目录，/ 与 http 透传，裸名落 icons/。"""

    def test_absolute_paths_keep_their_slay_assets_subdirectory(self):
        from slay_web.assets_url import asset_url
        self.assertEqual(asset_url(str(ASSETS / "events" / "war3.png")), "/assets/events/war3.png")
        self.assertEqual(asset_url(str(ASSETS / "icons" / "btn.png")), "/assets/icons/btn.png")
        self.assertEqual(asset_url("btn.png"), "/assets/icons/btn.png")
        self.assertEqual(asset_url("/assets/x.png"), "/assets/x.png")
        self.assertEqual(asset_url("https://x/y.png"), "https://x/y.png")

    def test_paths_outside_slay_assets_map_to_the_extra_mounts(self):
        # /assets 只挂 slay_assets；题材扩张模块的贴图目录另挂 /assets/extra/<slug>（paths.EXTRA_ASSETS）。
        self.assertEqual(asset_url(str(RUNTIME / "slay_stukov_heart" / "icons" / "x.png")),
                         "/assets/extra/stukov-heart/x.png")
        self.assertEqual(asset_url(str(RUNTIME / "slay_stukov_heart" / "icons" / "hero" / "x.png")),
                         "/assets/extra/stukov-heart/hero/x.png")
        self.assertEqual(asset_url(str(RUNTIME / "slay_protoss_expansion" / "ui" / "x.png")),
                         "/assets/extra/protoss-expansion/x.png")
        self.assertEqual(asset_url(str(RUNTIME / "slay_protoss_expansion" / "nebula" / "ui" / "x.png")),
                         "/assets/extra/protoss-nebula/x.png")
        self.assertEqual(asset_url(str(RUNTIME / "slay_protoss_expansion" / "reaffirmer" / "ui" / "x.png")),
                         "/assets/extra/protoss-reaffirmer/x.png")
        # 相对写法以 slay_assets 为基准归一：local_item_icon 用 ASSETS / p 拼出来的真文件就是这种形状。
        self.assertEqual(asset_url("../slay_stukov_heart/icons/x.png"),
                         "/assets/extra/stukov-heart/x.png")
        # 没挂载的本机目录仍然退回同名图标，绝不能把盘符拼进 URL。
        self.assertEqual(asset_url(str(RUNTIME / "slay_royal_guard" / "icons" / "x.png")),
                         "/assets/icons/x.png")


class ShopFrameIcons(ShopCase):
    def test_every_row_and_related_icon_is_an_asset_url(self):
        check_asset_urls(self, self.frame(), "shop")


class InventoryFrameIcons(unittest.TestCase):
    def test_rows_and_related_icons_are_asset_urls(self):
        icon = str(ASSETS / "icons" / "btn-unit-zerg-zergling.png")
        page = SimpleNamespace(
            snapshot=lambda: {"rows": [{"icon": icon, "related": [{"icon": icon}]}],
                              "primal": False, "summary": ""},
            tokens={},
            use=lambda token, discard=False: False,
        )
        env = make_env(inventory=page)
        call("inventory", env, {"action": "inventory"})
        check_asset_urls(self, env.emit.one("inventory"), "inventory")


class FacilityFrameIcons(unittest.TestCase):
    def setUp(self):
        for name, value in (("forbidden_items", ("Marine",)),
                            ("supply_groups", {"units": ("Zergling",), "technology": (),
                                               "consumables": ("potion::combat_1",)})):
            patcher = mock.patch(f"slay_commanders.{name}", return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_offer_culture_and_detail_icons_are_asset_urls(self):
        page, _state = real_facility("stukov", owned={"Zergling": 1},
                                     items={"Zergling": facility_item("Zergling", "Zerg")})
        env = make_env(facility=page, gear=GearModule(enabled=False))
        call("facility", env, {"action": "facility"})
        frame = env.emit.one("facility")
        self.assertIsNotNone(frame["detail"], "指挥官详情没算出来，detail 的图标断言会空转")
        check_asset_urls(self, frame, "facility")


class RouteFrameIcons(unittest.TestCase):
    """route 的 supplies/relics 图标：catalog 相对路径（icons/…、events/…）→ /assets/…。

    slots() 在 session.py 的 session() 闭包里（取样时没法只调它），所以两头取样：
    真 catalog 的每一条图标（route 的字段来源）与离线 fixture 的成品帧。
    """

    def test_every_catalog_relic_and_potion_icon_is_an_asset_url(self):
        import slay_adventure_gear as gear
        from slay_web.assets_url import asset_url
        catalog = gear.gear_catalog()
        rows = [(kind, key, row.get("icon"))
                for kind in ("relic", "potion") for key, row in catalog.get(kind, {}).items()]
        self.assertTrue(rows, "catalog 为空，断言会空转")
        for kind, key, icon in rows:
            url = asset_url(icon)
            self.assertTrue(url.startswith("/assets/"), f"{kind} {key} 的图标不是 /assets/…：{url}")
            self.assertNotIn(":", url.removeprefix("/assets/"), f"{kind} {key} 的图标带盘符：{url}")
            self.assertTrue(served_path(url).is_file(),
                            f"{kind} {key} 的图标文件不存在：{url}")

    def test_route_fixtures_carry_resolvable_asset_urls(self):
        for name in ("route", "route_free", "summary"):
            frame = fixture(name)
            check_asset_urls(self, frame, name)
            for url in icon_urls(frame):
                if url:
                    self.assertTrue(served_path(url).is_file(),
                                    f"{name} 的图标文件不存在：{url}")


class PrimalFrameIcons(unittest.TestCase):
    """primal 的两处 icon（units[].ui_icon、inventory[].icon）在 snapshot() 里归一。"""

    def test_snapshot_unit_and_module_icons_are_asset_urls(self):
        import primal_chamber
        from test_fields_l2 import PrimalRules
        ctx = SimpleNamespace(
            slay_config={"game_mode": "expedition", "commander_id": "dehaka",
                         "commander_mode": True, "run_seed": "l2"},
            is_mission_completed=lambda mid: False)
        frame = primal_chamber.PrimalChamber(PrimalRules(), ctx).snapshot()
        check_asset_urls(self, frame, "primal")
        self.assertIn("slay_assets/", str(__import__("slay_dehaka_genetics").display_units()[0].get("ui_icon")),
                      "genetics 的 ui_icon 是 slay_assets/… 相对写法，才需要归一")
        for url in icon_urls(frame):
            if url:
                self.assertTrue(served_path(url).is_file(),
                                f"primal 图标文件不存在：{url}")

    def test_primal_fixture_icons_are_asset_urls(self):
        frame = fixture("primal")
        check_asset_urls(self, frame, "primal")
        for url in icon_urls(frame):
            if url:
                self.assertTrue(served_path(url).is_file(),
                                f"primal 图标文件不存在：{url}")


class EventDetailIcons(unittest.TestCase):
    def test_detail_and_related_icons_are_asset_urls(self):
        icon = str(ASSETS / "icons" / "btn-unit-terran-marine.png")
        detail = {"title": "陆战队员", "icon": icon, "related": [{"key": "item:Shield", "icon": icon}]}
        env = make_env()
        with mock.patch("event_copy.detail", return_value=detail):
            call("event_detail", env, {"action": "event_detail", "key": "item:Marine"})
        frame = env.emit.one("event_detail")
        check_asset_urls(self, frame, "event_detail")
        self.assertEqual(frame["icon"], "/assets/icons/btn-unit-terran-marine.png")
        self.assertEqual(frame["related"][0]["icon"], "/assets/icons/btn-unit-terran-marine.png")


class GiftChoiceIcons(unittest.TestCase):
    def test_gift_choice_relic_icon_is_an_asset_url(self):
        # initial_roaring_conch 的 catalog 图标在 slay_assets/events/ 下（不是 icons/），
        # 正是「catalog 相对路径」会被 Icon 双拼成 /assets/icons/events/… 的那种值。
        rules = rules_stub(credits=lambda ctx: 800)
        env = make_env(gear=GearModule(), rules=rules,
                       ctx=SimpleNamespace(slay_config={"game_mode": "classic"}))
        actions.events.gift_scene(env, 3, [{"id": "pick", "title": "一件宝贝", "relic": "initial_roaring_conch"}])
        frame = env.emit.one("choices")
        check_asset_urls(self, frame, "choices")
        self.assertEqual(frame["options"][0]["icon"], "/assets/events/war3_btnhornofcenarius.png")


# ---- /assets/extra：slay_assets 之外的贴图目录（题材扩张模块自带）--------------------------
# 这些文件不在 slay_assets 下，原来的退路 /assets/icons/<basename> 一律 404。

def shop_frame():
    """商店帧：ShopCase 连同它的模块补丁一起用，doCleanups 负责还回去。"""
    case = ShopCase()
    case.setUp()
    try:
        return case.frame()
    finally:
        case.doCleanups()


def inventory_frame():
    """仓库帧：与 InventoryFrameIcons 同一份桩。"""
    icon = str(ASSETS / "icons" / "btn-unit-zerg-zergling.png")
    page = SimpleNamespace(
        snapshot=lambda: {"rows": [{"icon": icon, "related": [{"icon": icon}]}],
                          "primal": False, "summary": ""},
        tokens={}, use=lambda token, discard=False: False)
    env = make_env(inventory=page)
    call("inventory", env, {"action": "inventory"})
    return env.emit.one("inventory")


def facility_frame(commander="stukov"):
    """设施帧：真 shop_entry_icon —— 题材扩张模块注册在规则模块上的那一份。

    real_facility 桩掉它的话图标全落回 slay_assets，扩张目录就测不到了。
    """
    from worlds.sc2 import slay_the_starcraft as rules
    import slay_stukov_heart_products  # noqa: F401  （注册产品，顺带把 ui_icon 挂进规则模块）
    import slay_stukov_hero  # noqa: F401
    with mock.patch("slay_commanders.forbidden_items", return_value=("Marine",)), \
         mock.patch("slay_commanders.supply_groups",
                    return_value={"units": ("Zergling",), "technology": (),
                                  "consumables": ("potion::combat_1",)}):
        page, _state = real_facility(commander, owned={"Zergling": 1},
                                     items={"Zergling": facility_item("Zergling", "Zerg")})
        page.rules.shop_entry_icon = rules.shop_entry_icon
        env = make_env(facility=page, gear=GearModule(enabled=False))
        call("facility", env, {"action": "facility"})
        return env.emit.one("facility")


def frame_icon_urls():
    """三帧（shop / inventory / facility）里每个非空图标。"""
    return [url for frame in (shop_frame(), inventory_frame(), facility_frame())
            for url in icon_urls(frame) if url]


def fixture_icon_urls():
    """fixtures 里每个非空图标（离线回放与截图的帧）；asset_url 对已归一的帧是幂等的。"""
    urls = []
    for path in sorted(paths.FIXTURES.glob("*.json")):
        frame = json.loads(path.read_text(encoding="utf-8"))
        urls.extend(asset_url(url) for url in icon_urls(frame) if url)
    return urls


def catalog_icon_urls():
    """三张表里每个条目的 ui_icon，走真链路：shop_entry_icon → local_item_icon → asset_url。"""
    from slay_assets_resolver import local_item_icon
    from worlds.sc2 import slay_the_starcraft as rules
    import slay_protoss_expansion
    import slay_stukov_heart_products
    import slay_stukov_hero
    names = [*slay_protoss_expansion.specs(), *slay_stukov_heart_products.specs(),
             *slay_stukov_hero.specs()]
    return [asset_url(local_item_icon(name, rules.shop_entry_icon(name))) for name in names]


SAMPLE = 60


def mount_of(url):
    """/assets/extra/<slug>/… 的挂载点；其余都归 /assets。"""
    rest = url.removeprefix("/assets/extra/")
    return rest.split("/", 1)[0] if rest != url else "assets"


def sample_urls(required, rest, limit=SAMPLE):
    """三帧的图标全测；fixtures 与三张表的图标等距抽样补到 limit，每个挂载点一个不漏。

    576 条逐个 GET 要跑一分半以上（unittest 的 asyncio 调试模式把一次 GET 拖到 0.2s），
    抽 60 条；icons/、events/、extra/ 各段仍按比例留下。
    """
    picked = sorted(set(required))
    rest = sorted(set(rest) - set(picked))
    seen = {mount_of(url) for url in picked}
    for url in rest:                       # 等距抽样会整段跳过挂载点，先给每个挂载点留一条
        if len(picked) >= limit:
            break
        if mount_of(url) not in seen:
            seen.add(mount_of(url))
            picked.append(url)
    step = max(1, -(-len(rest) // limit))
    for url in rest[::step]:               # 再按等距补齐
        if len(picked) >= limit:
            break
        if url not in picked:
            picked.append(url)
    return sorted(picked[:limit])


async def served_icon_failures(urls):
    """真后端逐个 GET：一个 client 复用一条连接，返回没取到的（url → 状态）。"""
    client = TestClient(TestServer(build_app(Hub(), asyncio.Queue())))
    await client.start_server()
    try:
        failures = []
        for url in urls:
            async with client.get(url) as response:
                kind = response.headers.get("Content-Type", "")
                if response.status != 200 or kind != "image/png":
                    failures.append(f"{url} -> {response.status} {kind}")
        return failures
    finally:
        await client.close()


class ExtraAssetMounts(unittest.TestCase):
    """题材扩张模块的贴图目录：真后端抽样 GET 得 200。

    slay_stukov_heart/icons（含 hero/）与 slay_protoss_expansion/{ui,nebula/ui,reaffirmer/ui}
    都不在 slay_assets 下，所以另挂 /assets/extra/<slug>/…（paths.EXTRA_ASSETS）；
    三帧（shop / inventory / facility）的图标全测，fixtures 帧与三张表的 ui_icon 等距抽样
    补到 SAMPLE 条，四个挂载点一个不漏。用 asyncio.run 而不是 IsolatedAsyncioTestCase：
    后者开着 asyncio 调试模式，一次 GET 从 2ms 变成 200ms。
    """

    def test_sampled_frame_and_catalog_icons_return_200(self):
        frames = sorted(set(frame_icon_urls()))
        others = sorted(set(fixture_icon_urls()) | set(catalog_icon_urls()))
        self.assertTrue(frames and others, "没有图标，断言会空转")
        self.assertTrue([url for url in frames + others if url.startswith("/assets/extra/")],
                        "三帧与三张表里没有 /assets/extra 图标，挂载点没被覆盖到")
        picked = sample_urls(frames, others)
        self.assertLessEqual(set(frames), set(picked), "三帧的图标必须全测")
        self.assertEqual({mount_of(url) for url in picked},
                         {mount_of(url) for url in frames + others}, "抽样漏了挂载点")
        failures = asyncio.run(served_icon_failures(picked))
        self.assertEqual(failures, [], "这些图标没取到：\n" + "\n".join(failures))


if __name__ == "__main__":
    unittest.main(verbosity=2)
