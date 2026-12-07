#!/usr/bin/env python3
"""Kivy 原版页面离屏渲染：同进程构造 SC2Manager，在 Clock 主线程逐屏把 Window.canvas 画进 FBO。

不启动 exe、不投鼠标/键盘事件：切屏直接调 manager.screens.switch_screens(...)，
弹窗直接调 slay_display.open_settings(manager) / slay_commander_ui.open_selection(manager, ...)。

用法（项目根）：
    Runtime/Python/python.exe -X utf8 web/tests/kivy_render.py
    Runtime/Python/python.exe -X utf8 web/tests/kivy_render.py --only home
产物：dev/shots/kivy/*.png + summary.json（尺寸 / 像素标准差 / 渲染器）。
第一屏若像素标准差过低（空白/单色），脚本打印诊断并以码 2 退出，不再继续。

需要会话帧的 6 页（商店 / 背包 / 设施 / 任务简报 / 奖励 / 事件）用「桩会话」渲染：
数值全部取自 web/frontend/src/fixtures/*.json（与 React 那一侧同源），ctx 只补
slay_config / slay_state / state_ready 和会话帧会读的几个 AP 接口；页面本身仍是原版
slay_command_ui.CardConsole / slay_mission_briefing.open_briefing /
slay_battle_supplies.open_reward / slay_events.open_event 画的。
桩会话不落盘：_persist_state 在渲染进程内改成 no-op，页面只是内存快照。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import threading
import traceback
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
# 主线副本的 Kivy UI 已被 React 迁移删掉（slay_run_options.py:26「Kivy 客户端退役」），
# 完整原版在 dev/pristine_old。两个都试，源码里还有 setup_controls 的才算能起。
PRISTINE = ROOT / "dev" / "pristine_old" / "星际尖塔重构版"
OUT = ROOT / "dev" / "shots" / "kivy"

FIXTURES = WEB / "frontend" / "src" / "fixtures"

SKIPPED = [
    ("开发者房间", "Kivy 客户端没有该页面（React 的 ide.html 才叫开发者房间）；这里渲染 Kivy 的「开发者选项」段"),
    ("德哈卡进化腔", "slay_dehaka_ui.EvolutionEditor 要一个带 _slay_end_modal 的宿主与 Win32 子窗口（slay_primal_desktop.py），"
                   "离屏 FBO 里起不来；设施页渲染的是 96-facility（slay_commander_ui.build_page）"),
]


def _parse() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="离屏渲染 Kivy 原版页面")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--only", default="", help="逗号分隔的页面名（如 10-home,20-setup）；留空=全部")
    ap.add_argument("--size", default="1280x800", help="窗口逻辑像素，默认 1280x800")
    ap.add_argument("--settle", type=float, default=1.0, help="切屏后等待秒数")
    ap.add_argument("--timeout", type=float, default=240.0, help="硬超时（秒），防 Kivy 卡死")
    ap.add_argument("--source", default="", help="源码根（含 Runtime/Archipelago）；留空自动选完整 Kivy 树")
    args = ap.parse_args()
    args.width, args.height = (int(v) for v in args.size.lower().split("x", 1))
    return args


def _kivy_ui_intact(portable: Path) -> bool:
    """主线副本被 React 迁移删了 Kivy 控件函数，靠 setup_controls 作为「没被拆」的证据。"""
    try:
        text = (portable / "Runtime" / "Archipelago" / "slay_run_options.py").read_text("utf-8", errors="replace")
    except OSError:
        return False
    return "def setup_controls(" in text


def _resolve_source(args: argparse.Namespace) -> Path:
    if args.source:
        chosen = Path(args.source)
        return chosen if chosen.is_absolute() else (ROOT / chosen)
    for candidate in (ROOT, PRISTINE):
        if _kivy_ui_intact(candidate):
            return candidate
    raise SystemExit("找不到带完整 Kivy UI 的源码树（主树已删，dev/pristine_old 也不完整）")


def _env(args: argparse.Namespace, portable: Path) -> None:
    home = args.out / "_kivy_home"
    home.mkdir(parents=True, exist_ok=True)
    # 作者本地留了 slay_the_starcraft_run.json；不隔离会读进一个「已存在旅程」，
    # 没有服务端时任务表会抛 KeyError。空目录 = 全新安装、没有存档。
    run_dir = args.out / "_run_dir"
    run_dir.mkdir(parents=True, exist_ok=True)
    os.environ.update(
        SKIP_REQUIREMENTS_UPDATE="1",   # ModuleUpdate.py:64 的 input() 会 EOFError
        KIVY_HOME=str(home),
        KIVY_NO_CONSOLELOG="0" if os.environ.get("KIVY_RENDER_DEBUG") == "1" else "1",
        KIVY_NO_ARGS="1",
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
        SLAY_PORTABLE_ROOT=str(portable),
        SLAY_RUN_DIR=str(run_dir),
        SLAY_LAUNCHER_MODE="1",         # slay_launcher.install_launcher_tab 的开关
    )
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _boot(args: argparse.Namespace, portable: Path):
    """按原作者入口的顺序装好 slay 主题，但停在 manager 构造前（不走 sc2_client.launch）。"""
    runtime = portable / "Runtime" / "Archipelago"
    os.chdir(runtime)
    sys.path.insert(0, str(runtime))
    sys.path.insert(0, str(portable))
    import Utils
    cache = portable / "Runtime" / "APCache"
    cache.mkdir(parents=True, exist_ok=True)
    try:
        Utils.cache_path.cached_path = str(cache)
    except Exception:
        pass
    import slay_display
    # 作者本地配置是 borderless；为了可比的固定尺寸，进程内改成窗口模式 + 默认 terran 主题（不写回 Config）。
    slay_display.PREFERENCES.update(resolution=args.size, window_mode="windowed", theme="terran",
                                    effects=False)  # 淡入动画会让截图停在半透明帧，关掉
    slay_display.bootstrap()            # 必须早于 kvui：DPI 感知 + KCFG_GRAPHICS_*
    import slay_zhcn
    slay_zhcn.activate()                # 之后 import 的 kvui/client_gui 才会被本地化 AST 包装
    from worlds.sc2 import client as sc2_client
    import slay_messages
    slay_messages.install_parser(sc2_client.SC2JSONtoTextParser)
    from worlds.sc2 import client_gui
    import slay_theme
    # 主线副本把 client_gui 的 theme 安装删了（slay_zhcn.py:271 注释）；原版入口装的就是这一句。
    slay_theme.install(client_gui)
    return sc2_client, client_gui


def _context(sc2_client):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    box = {}

    async def make() -> None:
        box["ctx"] = sc2_client.SC2Context()

    loop.run_until_complete(make())
    # 真实入口在 Connected 时才 initialize_context；离线跑没有任何存档，这里走同一条初始化，
    # 得到「未启用旅程」的空配置（否则 build_mission_table 每 0.5s 刷一条 slay_config 的 AttributeError 进控制台）。
    try:
        from worlds.sc2 import slay_the_starcraft as slay
        slay.initialize_context(box["ctx"])
    except Exception:
        box["ctx"].slay_config = {}
        box["ctx"].slay_state_loaded = False
    return box["ctx"]


def _at_100_percent() -> None:
    """这 6 页按 96dpi（1dp = 1px）排版。

    本机 Windows 缩放 150%，Kivy 的 Metrics.density≈1.5，dp(850) 变成 1275px —— 1280 宽的窗口
    会掉进 slay_mission_briefing.py:369 的 narrow 分支、商店也只排出 2 列。React 那侧是 CSS px，
    与 dp 1:1；要对比就得让 Kivy 也按 1:1 排（这 6 页都是这一轮新渲，旧的 12 张仍是 150%）。
    """
    from kivy.metrics import Metrics
    if Metrics.density != 1.0:
        Metrics.dpi = 96


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text("utf-8"))


# fixtures 用中文显示名，Kivy 的 CardConsole 要机器名（item id）。
ITEM_IDS = {"陆战队员": "Marine", "劫掠者": "Marauder", "跳虫": "Zergling",
            "战斗补给": "potion::combat_3", "兴奋剂": "Progressive Stimpack (Marine)"}


def _stub_nodes(route: dict, brief: dict) -> dict:
    """路线节点照抄 route.json 的 chart（真实录制帧）；简报页要的字段按 briefing.json 补。"""
    nodes = {}
    for row in route["chart"]:
        mid = int(row["id"])
        node = dict(mission_name=row.get("world") or row.get("name", ""),
                    layer=int(row.get("layer", 0)), next=list(row.get("next") or []),
                    credit_reward=int(row.get("reward") or 0))
        if row.get("kind") and row["kind"] != "battle":
            node.update(room_type=row["kind"], mission_name=row.get("name", ""))
        if mid == int(brief["mission"]):
            node.update(mission_pool=0, mission_difficulty=brief["difficulty"], act=1, act_floor=0)
        nodes[str(mid)] = node
    return nodes


def _stub_session(ctx, *, chosen=(), completed=(), commander: str = "", credits=None) -> None:
    """把「一份已载入的旅程」摆进 ctx：数值来自 fixtures，算法仍是原版 slay_the_starcraft。"""
    import copy
    from types import SimpleNamespace
    from worlds.sc2 import slay_the_starcraft as s

    shop = _fixture("shop.json")
    brief = _fixture("briefing.json")
    route = _fixture("route.json")
    nodes = _stub_nodes(route, brief)
    completed = {int(mid) for mid in completed}
    wallet = int(shop["credits"] if credits is None else credits)
    earned = sum(int(nodes[str(mid)].get("credit_reward", 0)) for mid in completed)
    state = copy.deepcopy(s.DEFAULT_STATE)
    state.update(chosen=[int(mid) for mid in chosen],
                 purchases={"Marine": 2, "Progressive Stimpack (Marine)": 2,
                            "Zergling": 1, "potion::combat_3": 2},
                 shop_stock=[name for sec in shop["sections"] for name in sec["names"]],
                 shop_cycle=len(completed),
                 shop_stock_logic_version=s.SHOP_STOCK_LOGIC_VERSION,
                 rooms={})
    ctx.slay_config = dict(
        enabled=True, player_name="kivy-render", run_name=route["runName"],
        run_seed=shop["refreshToken"], game_mode="expedition", difficulty="medium",
        starting_credits=wallet - earned, races=["zerg" if commander == "dehaka" else "terran"],
        nodes=nodes, commander_mode=bool(commander), commander_id=commander or None,
        developer_mode=False, developer_events_enabled=False, developer_free_select=False)
    ctx.slay_state = state
    ctx.slay_state_loaded = True
    ctx.items_received = []
    ctx.checked_locations = set()
    ctx.missing_locations = set()
    ctx.mission_id_to_location_ids = {}
    ctx.slay_completed_missions = completed
    ctx.is_mission_completed = lambda mid: int(mid) in ctx.slay_completed_missions
    ctx.slay_completed_missions_signature = None
    ctx.locations_for_mission_id = lambda mid: [brief["checkpoints"][0][0]["id"]]
    ctx.location_names = SimpleNamespace(lookup_in_game=lambda code: "完成关卡",
                                         lookup_in_slot=lambda code: "完成关卡")
    # 页面是只读快照：别让它往 dev/shots/kivy/_run_dir 写盘 —— 而且 _sanitize_state 不保留
    # rooms，真写一次会把刚摆好的遭遇记录洗掉。
    s._persist_state = lambda _ctx: None
    try:
        from slay_performance import invalidate
        invalidate(ctx)
    except Exception:
        pass


def _seed_shop_cache(manager, *, inventory: bool = False) -> None:
    """把 fixtures 的条目灌进 manager 的商店缓存；CardConsole 仍按原版读这一份缓存。"""
    from worlds.sc2 import slay_the_starcraft as s

    ctx = manager.ctx
    s.shop_stock(ctx)                       # 让原版先把库存周期滚到当前胜利数，后面不再重摇
    signature = manager._slay_shop_cache_signature()
    cache = dict(signature=signature,
                 sale_items=set(s.shop_sale_items(ctx, preserve=True)),
                 sections=[], render_states={}, entry_data={},
                 next_reroll_stock=[], next_reroll_sections=[],
                 next_reroll_sale_items=set(), next_reroll_render_states={},
                 next_reroll_entry_data={}, inventory_rows=[])
    if inventory:
        for row in _fixture("inventory.json")["rows"]:
            canonical = ITEM_IDS.get(row["name"], row["name"])
            cache["inventory_rows"].append(dict(
                canonical_name=canonical, name=canonical,
                display_name=row.get("title", row["name"]),
                description=row.get("description", ""), icon=row.get("icon", ""),
                section=s.shop_category_for_item(canonical, ctx), ap_count=0, shop_count=1, total=1))
    else:
        shop = _fixture("shop.json")
        cache["sections"] = [(sec["title"], list(sec["names"])) for sec in shop["sections"]]
        cache["entry_data"] = {row["itemId"]: (row.get("description", ""), row.get("name", row["itemId"]),
                                               row.get("icon", "")) for row in shop["rows"]}
    manager.slay_shop_cache_signature = signature
    manager.slay_shop_cache = cache
    pending = getattr(manager, "slay_shop_prewarm_event", None)
    if pending is not None:
        pending.cancel()
        manager.slay_shop_prewarm_event = None


def _behind_route(manager) -> None:
    """弹窗背后停在「当前航线」，和玩家点开它时的真实上下文一致。"""
    _switch(manager, manager.slay_mission_tab)


def _redraw_console(manager, attr: str):
    """CardConsole 在 Popup 拿到真实尺寸之前就排过版；尺寸签名不变时它不会自己重排。"""
    def post() -> None:
        console = getattr(getattr(manager, attr, None), "slay_console", None)
        if console is None:
            raise RuntimeError("%s 上没有 slay_console" % attr)
        console.render()
    return post


def _dismiss(manager, *attrs):
    def cleanup() -> None:
        for attr in attrs:
            popup = getattr(manager, attr, None)
            if popup is not None and getattr(popup, "_is_open", False):
                popup.dismiss()
            setattr(manager, attr, None)
        manager._slay_end_modal()
    return cleanup


def _open_shop(manager) -> None:
    _at_100_percent()
    _stub_session(manager.ctx)
    _seed_shop_cache(manager)
    from slay_command_ui import open_console
    open_console(manager, True)


def _open_inventory(manager) -> None:
    _at_100_percent()
    _stub_session(manager.ctx)
    _seed_shop_cache(manager, inventory=True)
    from slay_command_ui import open_console
    open_console(manager, False)


def _open_briefing(manager) -> None:
    _at_100_percent()
    _stub_session(manager.ctx)
    _behind_route(manager)
    from slay_mission_briefing import open_briefing
    open_briefing(manager, int(_fixture("briefing.json")["mission"]), lambda: None)


def _open_reward(manager) -> None:
    _at_100_percent()
    _stub_session(manager.ctx, chosen=(2,), completed=(2,))
    from slay_expedition import records
    from worlds.sc2 import slay_the_starcraft as s
    reward = _fixture("reward.json")
    items = [ITEM_IDS.get(option["title"], option["title"]) for option in reward["options"]]
    items = [name for name in items if name in s._item_table()]
    records(s, manager.ctx)["battle_supplies"] = {
        "claimed": [], "offers": {"2": dict(items=items, potion=None, relic=None,
                                            offer_version=3, recruiter=None, recruit_kind=None)}}
    from slay_battle_supplies import open_reward
    open_reward(manager)


def _open_event(manager) -> None:
    _at_100_percent()
    _stub_session(manager.ctx)
    from slay_events import open_event
    # 节点 3「迷雾中的呼救」来自 route.json 的 chart（event 房间）；遭遇选项由原版 encounter() 现场摇。
    mid = next(int(row["id"]) for row in _fixture("route.json")["chart"] if row.get("kind") == "event")
    open_event(manager, mid)


def _open_facility(manager) -> None:
    _at_100_percent()
    _stub_session(manager.ctx, commander="dehaka")
    import slay_dehaka_ui
    if slay_dehaka_ui.open_panel(manager) is None:
        raise RuntimeError("slay_dehaka_ui.open_panel 没有打开（德哈卡未启用或状态未就绪）")


def _switch(manager, tab) -> None:
    if tab is None:
        raise RuntimeError("目标 tab 为 None")
    refused = manager.screens.switch_screens(tab)
    if refused is False:
        raise RuntimeError("switch_screens(%r) 被 Slay 导航拒绝（settings_accessible=False）" % getattr(tab, "text", tab))
    content = getattr(tab, "content", None)
    if content is not None:
        content.opacity = 1  # 动画被关掉了，这里兜底清掉残留的 0.72


def _scroll_view(root_widget):
    from kivy.uix.scrollview import ScrollView
    return next((w for w in root_widget.walk() if isinstance(w, ScrollView)), None)


def _settings_prepare(manager, key: str):
    def prepare() -> None:
        # 统一设置页对无存档也开放，但要求「自定义难度」勾选，否则 switch 被拒。
        manager.slay_custom_difficulty.active = True
        _switch(manager, manager.slay_settings_tabs["difficulty"])
    return prepare


def _settings_scroll(manager, key: str):
    from kivy.metrics import dp

    def post() -> None:
        tab = manager.slay_settings_tabs["difficulty"]
        view = _scroll_view(tab.content)
        group = manager.slay_settings_groups[key]
        if view is None:
            raise RuntimeError("Slay Settings 页内没有 ScrollView")
        # 段标题和 grid 是先后 add_widget 的；children 是倒序，所以标题在 grid 的后一位。
        target = group
        parent = group.parent
        if parent is not None:
            siblings = list(parent.children)
            index = siblings.index(group)
            if index + 1 < len(siblings):
                target = siblings[index + 1]
        # scroll_to() 只保证「可见」，会把标题停在视口底部；这里直接按 scroll_y 把标题顶到视口顶。
        content = view.children[0] if view.children else None
        span = (content.height - view.height) if content is not None else 0
        if span > dp(1):
            top = target.top
            ancestor = target.parent
            while ancestor is not None and ancestor is not content:
                top += ancestor.y
                ancestor = ancestor.parent
            view.scroll_y = max(0.0, min(1.0, (top - view.height) / span))
    return post


def _open_commander(manager) -> None:
    from slay_commander_ui import open_selection
    open_selection(manager, lambda: None)


def _open_console(manager) -> None:
    tab = getattr(manager, "slay_console_tab", None)
    if tab is None:
        tab = next((t for t in manager.tabs.children if getattr(t, "text", "") == "Archipelago"), None)
    _switch(manager, tab)


def _open_launcher_settings(manager) -> None:
    from slay_display import open_settings
    _switch(manager, manager.slay_home_tab)
    open_settings(manager)


def _launcher_page(manager, key: str):
    def prepare() -> None:
        pop = getattr(manager, "slay_display_popup", None)
        if pop is None or not getattr(pop, "_is_open", False):
            raise RuntimeError("启动器设置弹窗未打开")
        view = _scroll_view(pop.content)
        pages = getattr(manager, "slay_display_pages", {})
        if view is None or key not in pages:
            raise RuntimeError("启动器设置里没有 %r 页" % key)
        # slay_display.open_settings 里的 show_page() 闭包不可达，这里等价地换页并重绘 tab。
        view.clear_widgets()
        view.add_widget(pages[key])
        for code, tab in getattr(manager, "slay_display_tabs", {}).items():
            tab.slay_active = code == key
            paint = getattr(tab, "_slay_button_paint", None)
            if callable(paint):
                paint()
    return prepare


def _close_launcher_settings(manager) -> None:
    pop = getattr(manager, "slay_display_popup", None)
    if pop is not None and getattr(pop, "_is_open", False):
        pop.dismiss()


def _steps(manager, only=()):
    steps = []

    def add(name, label, prepare, switch, post=None, cleanup=None, settle=1.0):
        steps.append(dict(name=name, label=label, prepare=prepare, switch=switch, post=post,
                          cleanup=cleanup, settle=settle))

    add("10-home", "主菜单", lambda: _switch(manager, manager.slay_home_tab),
        "manager.screens.switch_screens(manager.slay_home_tab)")
    add("20-setup", "旅程设置", lambda: _switch(manager, manager.slay_setup_tab),
        "manager.screens.switch_screens(manager.slay_setup_tab)")
    for name, label, key in (("30-difficulty", "难度设定", "difficulty"),
                             ("40-extra", "附加设置", "extra"),
                             ("50-developer", "开发者选项", "developer")):
        add(name, label, _settings_prepare(manager, key),
            "manager.slay_custom_difficulty.active=True; "
            "manager.screens.switch_screens(manager.slay_settings_tabs['difficulty']); "
            "scroll_y -> slay_settings_groups['%s'] 段标题" % key,
            post=_settings_scroll(manager, key))
    add("60-commander", "选择指挥官", lambda: _open_commander(manager),
        "slay_commander_ui.open_selection(manager, lambda: None) -> add_client_tab('Slay Commander') + switch_screens",
        settle=1.4)
    add("70-route", "当前航线", lambda: _switch(manager, manager.slay_mission_tab),
        "manager.screens.switch_screens(manager.slay_mission_tab)", settle=1.2)
    add("80-console", "控制台", lambda: _open_console(manager),
        "manager.screens.switch_screens(manager.slay_console_tab)  # attach_console 包好的 Archipelago 日志页")
    add("90-launcher-video", "启动器设置·画面", lambda: _open_launcher_settings(manager),
        "manager.screens.switch_screens(manager.slay_home_tab); slay_display.open_settings(manager)")
    for name, label, key in (("91-launcher-audio", "启动器设置·音量", "audio"),
                             ("92-launcher-hotkeys", "启动器设置·快捷键", "hotkeys"),
                             ("93-launcher-console", "启动器设置·控制台", "console")):
        add(name, label, _launcher_page(manager, key),
            "manager.slay_display_pages['%s'] 换进弹窗 ScrollView（show_page 闭包不可达）" % key,
            settle=0.6)
    steps[-1]["cleanup"] = lambda: _close_launcher_settings(manager)
    # 需要会话帧的 6 页：ctx 由 _stub_session 注入（数值取自 fixtures），页面走原版入口函数。
    add("94-shop", "商店", lambda: _open_shop(manager),
        "slay_command_ui.open_console(manager, shop=True)  # 桩 ctx: shop.json 的 sections/条目/军费",
        settle=1.6, post=_redraw_console(manager, "slay_shop_popup"),
        cleanup=_dismiss(manager, "slay_shop_popup"))
    add("95-inventory", "背包", lambda: _open_inventory(manager),
        "slay_command_ui.open_console(manager, shop=False)  # 桩 ctx: inventory.json 的行",
        settle=1.6, post=_redraw_console(manager, "slay_inventory_popup"),
        cleanup=_dismiss(manager, "slay_inventory_popup"))
    add("96-facility", "设施·原始进化腔", lambda: _open_facility(manager),
        "slay_dehaka_ui.open_panel(manager)  # 桩 ctx: commander_id=dehaka + 记录里的 purchases",
        settle=2.0, cleanup=_dismiss(manager, "slay_dehaka_popup"))
    add("97-briefing", "任务简报", lambda: _open_briefing(manager),
        "slay_mission_briefing.open_briefing(manager, 2, lambda: None)  # 桩 ctx: briefing.json 的节点",
        settle=1.6, cleanup=_dismiss(manager, "slay_briefing_popup"))
    add("98-reward", "奖励·战后军需补给", lambda: _open_reward(manager),
        "slay_battle_supplies.open_reward(manager)  # 桩 ctx: reward.json 的三张卡 + rooms.battle_supplies.offers",
        settle=1.6, cleanup=_dismiss(manager, "slay_battle_supply_popup"))
    add("99-event", "事件", lambda: _open_event(manager),
        "slay_events.open_event(manager, 3)  # 桩 ctx: route.json 的 event 节点，encounter() 现场生成选项",
        settle=1.6, cleanup=_dismiss(manager, "slay_event_popup"))
    wanted = {v.strip() for v in only if v.strip()}
    if wanted:
        steps = [s for s in steps if s["name"] in wanted or s["label"] in wanted]
    return steps


def _gl_info() -> dict:
    try:
        from kivy.graphics.opengl import glGetString, GL_VENDOR, GL_RENDERER, GL_VERSION
        keys = (("vendor", GL_VENDOR), ("renderer", GL_RENDERER), ("version", GL_VERSION))
        out = {}
        for name, key in keys:
            raw = glGetString(key)
            out[name] = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        return out
    except Exception as exc:  # 渲染器信息只用于诊断
        return {"error": repr(exc)}


def _analyse(path: Path) -> dict:
    from PIL import Image, ImageStat
    with Image.open(path) as im:
        im.load()
        rgb = im.convert("RGB")
        stat = ImageStat.Stat(rgb)
        alpha = None
        if im.mode in ("RGBA", "LA"):
            alpha = list(im.getchannel("A").getextrema())
        return dict(
            width=im.width, height=im.height, mode=im.mode, bytes=path.stat().st_size,
            stddev=[round(v, 3) for v in stat.stddev],
            mean=[round(v, 2) for v in stat.mean],
            max_stddev=round(max(stat.stddev), 3),
            alpha_extrema=alpha,
        )


def _grab(target: Path) -> str:
    """把 Window 的整棵 canvas（含根控件与 ModalView）重画进 FBO 再读回。

    Window.screenshot() 的 glReadPixels 在交换后的默认帧缓冲上实测全黑（stddev=0），
    所以走 Kivy 自己的 FBO 路径，和 Widget.export_to_png 同一原理，但包含窗口级弹窗。
    """
    from kivy.core.window import Window
    from kivy.graphics import ClearBuffers, ClearColor, Color
    from kivy.graphics.fbo import Fbo

    width, height = int(Window.size[0]), int(Window.size[1])
    fbo = Fbo(size=(width, height), with_stencilbuffer=True)
    with fbo:
        ClearColor(0.012, 0.025, 0.045, 1)
        ClearBuffers()
        Color(1, 1, 1, 1)
    fbo.add(Window.canvas)
    fbo.draw()
    fbo.remove(Window.canvas)
    fbo.texture.save(str(target), flipped=True)
    return "fbo"


def _render(manager, steps, args, result: dict) -> None:
    from kivy.clock import Clock
    from kivy.core.window import Window

    state = {"index": 0, "first": True}

    def finish(status: str) -> None:
        result["status"] = status
        manager.stop()

    def next_step() -> None:
        Clock.schedule_once(lambda _dt: begin(state["index"]), 0.25)

    def begin(i: int) -> None:
        if i >= len(steps):
            finish("ok")
            return
        step = steps[i]
        try:
            step["prepare"]()
        except Exception as exc:
            result["screens"].append(dict(name=step["name"], label=step["label"],
                                          switch=step.get("switch", ""), ok=False,
                                          error="%s: %s" % (type(exc).__name__, exc),
                                          traceback=traceback.format_exc()))
            state["index"] = i + 1
            next_step()
            return
        Clock.schedule_once(lambda _dt: after_prepare(i), step["settle"])

    def after_prepare(i: int) -> None:
        step = steps[i]
        post = step.get("post")
        if post is not None:
            try:
                post()
            except Exception as exc:
                step["post_error"] = "%s: %s" % (type(exc).__name__, exc)
            Clock.schedule_once(lambda _dt: capture(i), 0.35)
        else:
            capture(i)

    def capture(i: int) -> None:
        step = steps[i]
        target = args.out / (step["name"] + ".png")
        record = dict(name=step["name"], label=step["label"],
                      switch=step.get("switch", ""), ok=False)
        if "gl" not in result:
            result["gl"] = _gl_info()
        try:
            method = _grab(target)
            if not target.exists() or target.stat().st_size == 0:
                raise RuntimeError("FBO 截图没有落盘")
            record.update(_analyse(target))
            record["method"] = method
            record["size"] = [record["width"], record["height"]]
            record["path"] = str(target.relative_to(ROOT))
            record["screenshot"] = {"window_size": [int(v) for v in Window.size],
                                    "system_size": [int(v) for v in Window.system_size]}
            if step.get("post_error"):
                record["post_error"] = step["post_error"]
            record["ok"] = True
            if state["first"]:
                state["first"] = False
                blank = record["max_stddev"] < 2.0 or record["width"] < 100 or record["height"] < 100
                result["feasibility"] = dict(
                    ok=not blank, max_stddev=record["max_stddev"],
                    window_size=record["screenshot"]["window_size"], gl=result["gl"])
                if blank:
                    record["ok"] = False
                    record["error"] = "首屏看起来是空白/单色（max_stddev=%.3f）" % record["max_stddev"]
                    result["screens"].append(record)
                    finish("blank-first-screen")
                    return
        except Exception as exc:
            record["error"] = "%s: %s" % (type(exc).__name__, exc)
            record["traceback"] = traceback.format_exc()
            if state["first"]:
                result["feasibility"] = dict(ok=False, error=record["error"], gl=result.get("gl"))
        result["screens"].append(record)
        cleanup = step.get("cleanup")
        if cleanup is not None:
            try:
                cleanup()
            except Exception:
                pass
        state["index"] = i + 1
        next_step()

    def resize(_dt: float = 0.0) -> None:
        try:
            if tuple(Window.size) != (args.width, args.height):
                Window.size = (args.width, args.height)
        except Exception:
            pass

    Clock.schedule_once(resize, 0.35)
    Clock.schedule_once(lambda _dt: begin(0), 1.6)


def _write_summary(args, result: dict) -> None:
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def _report(result: dict) -> None:
    ok = [s for s in result["screens"] if s.get("ok")]
    bad = [s for s in result["screens"] if not s.get("ok")]
    print("\n== Kivy 离屏渲染 ==")
    print("status=%s  ok=%d  failed=%d  window=%s  source=%s  gl=%s"
          % (result.get("status"), len(ok), len(bad),
             result.get("window"), result.get("source"), (result.get("gl") or {}).get("renderer")))
    for s in result["screens"]:
        if s.get("ok"):
            print("  OK   %-20s %-12s %4dx%-4d max_std=%7.2f bytes=%7d"
                  % (s["name"], s["label"], s["width"], s["height"], s["max_stddev"], s["bytes"]))
        else:
            print("  FAIL %-20s %-12s %s" % (s["name"], s["label"], s.get("error", "")))
    for name, why in result.get("skipped", []):
        print("  SKIP %-20s %s" % (name, why))
    print("summary:", result.get("summary"))


def main() -> int:
    args = _parse()
    args.out.mkdir(parents=True, exist_ok=True)
    portable = _resolve_source(args)
    _env(args, portable)
    result = {"status": "boot", "size": [args.width, args.height],
              "source": str(portable.relative_to(ROOT)),
              "skipped": [list(row) for row in SKIPPED], "screens": []}

    def watchdog() -> None:
        result["status"] = "timeout"
        _write_summary(args, result)
        print("TIMEOUT: %.0fs 内没有跑完，已强制退出（页面可能卡在某个 Clock 回调）" % args.timeout,
              file=sys.stderr, flush=True)
        os._exit(5)

    timer = threading.Timer(args.timeout, watchdog)
    timer.daemon = True
    timer.start()
    try:
        sc2_client, client_gui = _boot(args, portable)
        ctx = _context(sc2_client)
        manager = client_gui.SC2Manager(ctx)
        from kivy.lang import Builder
        import pkgutil
        Builder.load_string(pkgutil.get_data(client_gui.SC2World.__module__, "starcraft2.kv").decode())
        steps = _steps(manager, [v for v in args.only.split(",")] if args.only else [])
        result["window"] = [args.width, args.height]
        _render(manager, steps, args, result)
        manager.run()
    except BaseException:
        detail = traceback.format_exc()
        result["status"] = "boot-error"
        result["error"] = detail
        print(detail, file=sys.stderr, flush=True)
    finally:
        timer.cancel()
        result["title"] = "Slay the StarCraft (Kivy)"
        result["summary"] = str((args.out / "summary.json").relative_to(ROOT))
        _write_summary(args, result)
        _report(result)
    code = 0
    if result["status"] == "blank-first-screen":
        code = 2
    elif result["status"] == "boot-error":
        code = 3
    elif result["status"] == "timeout":
        code = 5
    elif any(not s.get("ok") for s in result["screens"]):
        code = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
    return code


if __name__ == "__main__":
    sys.exit(main())
