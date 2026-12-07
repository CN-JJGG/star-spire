"""指挥官设施：进化腔、蒙斯克政务、设施页与雷诺悬赏。"""
from ..assets_url import asset_url, icons
from .battle import battle_committed

# 指挥官配色与背景贴图档名：slay_commander_ui.build_page 里的函数内常量（:92 accents / :93 backgrounds），
# 模块级取不到，这里照抄 RGB 三元组与档名；_hex 只是把 0–1 浮点换成 #RRGGBB 的表示法。
ACCENTS = {"raynor": (.32, .77, 1), "kerrigan": (.8, .59, .96), "artanis": (.98, .8, .43),
           "stukov": (.66, .82, .36), "mengsk": (.95, .46, .27), "dehaka": (.63, .82, .57)}
BACKGROUNDS = {"raynor": "nebula", "kerrigan": "swarm", "artanis": "void",
               "stukov": "swarm", "mengsk": "nebula", "dehaka": "swarm"}


class _Page:
    """snapshot() 的图标先过 icons()；变量必须叫 page，check-fixtures.py 才按 SOURCES 解析得到键。"""

    def __init__(self, page):
        self._page = page

    def __getattr__(self, name):
        return getattr(self._page, name)

    def snapshot(self):
        return icons(self._page.snapshot())


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(round(value * 255) for value in rgb[:3])


def _runtime_on_path():
    """slay_*.py 在 Runtime/Archipelago：会话进程由 entry.py 摆好，HTTP 进程要自己加（同 actions/journey.py:51-54）。"""
    import sys

    from ..paths import APP, ROOT, RUNTIME
    for path in (RUNTIME, ROOT, APP):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))


def commander_identity(commander):
    """指挥官的身份字段（立绘/种族/配色）：设施页与选择页共用，不需要会话。"""
    from slay_commanders import COMMANDERS
    from slay_expedition import lang
    definition = COMMANDERS[commander]
    races = tuple(definition.get("races") or (definition["race"],))
    return dict(
        id=commander, name=lang(definition["name"], definition["zh"]), races=list(races),
        raceLabel=lang("Race", "种族"),
        portrait="/assets/commanders/%s.png" % commander,
        icon="/assets/commanders/%s_icon.png" % commander,
        background="/assets/commanders/background_%s.png" % BACKGROUNDS.get(commander, "nebula"),
        accent=_hex(ACCENTS.get(commander, ACCENTS["raynor"])),
        raceIcons=["/assets/commanders/race_%s.png" % race for race in races])


def commander_roster():
    """选择页（screens/setup）的数据出口：GET /commanders，不需要会话。

    游戏数据里没有逐指挥官的介绍文案，description 由「初始兵种 · 初始遗物」这一行静态事实顶上。
    """
    _runtime_on_path()
    from slay_adventure_gear import catalog_entry
    from slay_commanders import COMMANDERS
    from slay_expedition import lang
    from slay_zhcn import tr
    rows = []
    for commander, definition in COMMANDERS.items():
        unit = (lang("Zergling · Hydralisk · Roach", "跳虫 · 刺蛇 · 蟑螂") if commander == "dehaka"
                else tr(definition["unit"]))
        relic = catalog_entry("relic::" + definition["relic"]).get("name", {})
        rows.append(dict(
            **commander_identity(commander),
            description=lang("%s · Relic: %s" % (unit, relic.get("enUS", "")),
                             "初始兵种 %s，初始遗物 %s" % (unit, relic.get("zhCN", "")))))
    return rows


def commander_detail(env):
    """指挥官详情：Kivy slay_commander_ui.build_page(:120-262) 的数据出口。

    立绘/背景/种族图标是 slay_assets/commanders 下的同名文件（:71-73、:176-179），经 /assets
    静态路由发给前端（server.py 的 RESOURCES）。初始遗物的名称/说明取 catalog_entry（:236-243），
    禁用军需品取 forbidden_items、特色军需品与消耗品取 supply_groups（:244-262）—— 前端不重算。
    """
    page = env.facility
    commander = page.commander
    if not commander:
        return None
    from event_copy import escape_markup
    from slay_commanders import COMMANDERS, forbidden_items, supply_groups
    from slay_expedition import lang
    from slay_item_quality import QUALITIES, grade, quality_line
    # 这一页自己的规则（Facility 构造时拿的就是 env 的那一对）；测试里两者可以不同。
    s = page.rules
    definition = COMMANDERS[commander]
    relic = "relic::" + definition["relic"]
    quality = grade(s, relic)
    unit = definition["unit"]

    def icon(name):
        # 与 inventory.item_visuals(:7-10) 同一个图标出口；Kivy 的 SupplyIcon 用 local_icon（:166）。
        from slay_adventure_gear import catalog_entry
        from slay_assets_resolver import local_item_icon
        authored = catalog_entry(name).get("icon") if str(name).startswith(("potion::", "relic::")) else None
        return asset_url(local_item_icon(name, str(authored or s.shop_entry_icon(name) or "")))

    def supply(name):
        # SupplyIcon 的 tooltip 正文（:170-172）：显示名 + 说明；链接键是 open_link 的 item:<名>。
        return dict(key="item:" + name, name=env.tr(s.shop_entry_display_name(name)),
                    description=env.tr(s.shop_entry_description(name) or ""),
                    icon=icon(name))

    # 初始兵种：:188-189。德哈卡显示三种兵，[ref=starting-unit] 仍指向 c['unit']（:190）。
    label = (lang("Zergling · Hydralisk · Roach", "跳虫 · 刺蛇 · 蟑螂") if commander == "dehaka"
             else env.tr(s.shop_entry_display_name(unit)))
    # 凯瑞甘不列禁用清单：:245 blocked=() if cid=='kerrigan' else forbidden_items(...)。
    blocked = () if commander == "kerrigan" else forbidden_items(s, commander)
    groups = supply_groups(s, commander)
    supplies = list(groups["units"]) + list(groups["technology"])
    return dict(
        **commander_identity(commander),
        unitLabel=lang("Starting Army", "初始军团") if commander == "dehaka" else lang("Starting Unit", "初始兵种"),
        startingUnit=dict(key="item:" + unit, label=label, icon=icon(unit),
                          markup="[ref=starting-unit][u]" + escape_markup(label) + "[/u][/ref]"),
        startingRelic=dict(key=relic, title=env.gear.title(s, relic),
                           icon=asset_url(env.gear.icon_path(relic)),
                           description=env.gear.effect_description(s, relic), quality=quality,
                           color="#" + QUALITIES[quality][2], qualityLine=quality_line(s, relic)),
        forbidden=dict(title=lang("Disabled Supplies", "禁用军需品"), count=len(blocked),
                       items=[supply(name) for name in blocked]),
        supplies=dict(title=lang("Commander Supplies", "特色军需品"), count=len(supplies),
                      empty=lang("None", "无"),
                      groups=[dict(id=group, label=glabel, count=len(groups[group]),
                                   items=[supply(name) for name in groups[group]])
                              for group, glabel in (("units", lang("Units & Structures", "单位与建筑")),
                                                    ("technology", lang("Technology", "科技")))
                              if groups[group]]),
        consumables=dict(title=lang("Commander Consumables", "特色消耗品"), count=len(groups["consumables"]),
                         items=[supply(name) for name in groups["consumables"]]))


def facility_detail(env):
    """盒子里的数据来自游戏存档：读坏了就只缺这一块，不让整页设施打不开。"""
    try:
        return commander_detail(env)
    except Exception:
        import logging
        logging.exception("Commander detail")
        return None


def primal_close(env, payload):
    # 我们加的防护：这段原先只改状态、一个字节都不回，客户端永远等不到回应。
    # 前端还没发送这个动作，删掉它要同时改协议与前端类型（不在本次范围），所以保留动作名、
    # 末尾补一帧 notice 作为确认（dev/build/state-actions.md §4.2）。
    if payload.get("visit") == env.chamber_visit:
        env.chamber_visit = None
        if env.chamber is not None and not env.chamber.dirty:
            env.chamber = None
        env.emit("notice", message="进化腔已关闭。")
    else:
        env.emit("notice", message="进化腔已经关闭。")


def primal(env, payload):
    command = payload
    action = command.get("action")
    if env.facility.commander != "dehaka":
        # 我们加的防护：前置不满足也回一帧，免得客户端分不清「没有这个面板」和「请求丢了」。
        env.emit("notice", message="当前指挥官没有进化腔。")
        return
    visit = command.get("visit")
    try:
        if action == "primal_open":
            from primal_chamber import PrimalChamber
            if env.chamber is None or not env.chamber.dirty:
                env.chamber = PrimalChamber(env.rules, env.ctx)
            env.chamber_visit = visit
        if env.chamber is None or visit != env.chamber_visit:
            env.emit("notice", message="进化腔尚未打开或已刷新，请重新打开。")
            return
        message = ""
        if action == "primal_edit":
            message = "战斗进行中，无法改造。" if env.running() else env.chamber.change(command)
        env.emit("primal", visit=visit, message=message, **env.chamber.snapshot())
    except Exception as exc:
        import logging
        logging.exception("Primal chamber")
        env.emit("primal_error", visit=visit, message="进化腔加载失败："+str(exc))


def mengsk(env, payload):
    command = payload
    action = command.get("action")
    ms_mod = __import__("slay_mengsk_statecraft")
    if not ms_mod.enabled(env.ctx):
        env.emit("notice", message="当前旅程未启用帝国政务。")
        return
    try:
        if action == "mengsk_slider":
            if env.running():
                env.emit("notice", message="战斗进行中，无法调整财政预算。")
            else:
                ok, msg_err = ms_mod.set_slider(env.rules, env.ctx, str(command.get("key", "")), int(command.get("level", 5)))
                if not ok and msg_err:
                    env.emit("notice", message=msg_err)
        elif action == "mengsk_slot":
            if env.running():
                env.emit("notice", message="战斗进行中，无法更换执政政策卡。")
            else:
                ok, msg_err = ms_mod.slot_policy(env.rules, env.ctx, int(command.get("slot", -1)), command.get("policy"))
                if not ok and msg_err:
                    env.emit("notice", message=msg_err)
        snap = ms_mod.ui_snapshot(env.rules, env.ctx)
        target_event = "mengsk_fiscal" if action in ("mengsk_fiscal", "mengsk_slider") else "mengsk_policy"
        env.emit(target_event, **snap, running=env.running() or battle_committed(env.rules, env.ctx))
    except Exception as exc:
        import logging
        logging.exception("Mengsk statecraft UI")
        env.emit("notice", message=f"帝国政务操作失败：{exc}")


def facility(env, payload):
    command = payload
    action = command.get("action")
    page = _Page(env.facility)
    if page.commander:
        try:
            if action!="facility" and (env.running() or not (page.buy(command.get("token")) if action=="facility_buy" else page.allocate(command.get("key"),command.get("step")))):
                env.emit("notice",message="当前无法进行该操作。")
            env.emit("facility",**page.snapshot(),running=env.running() or battle_committed(env.rules, env.ctx),
                     detail=facility_detail(env))
            if action=="facility_buy" and env.chamber_visit is not None:
                env.emit("primal",visit=env.chamber_visit,message="",**env.chamber.snapshot())
        except (ValueError, KeyError) as exc:
            env.emit("notice", message=str(exc))
    else:
        # 我们加的防护：没有指挥官时原先直接跳过（原第 217 行 if），客户端拿不到帧。
        env.emit("notice", message="本次旅程尚未选择指挥官，设施与采购不可用。")


def bounty(env, payload):
    command = payload
    action = command.get("action")
    page = _Page(env.facility)
    if page.commander == "raynor":
        try:
            rb = __import__("slay_raynor_bounty")
            if env.running():
                ok = False
            elif action == "bounty_accept":
                ok = rb.accept(env.rules, env.ctx, str(command.get("id", "")))
            elif action == "bounty_cancel":
                ok = rb.cancel(env.rules, env.ctx, str(command.get("id", "")))
            else:
                ok = rb.refresh_board(env.rules, env.ctx)
            if not ok:
                env.emit("notice", message="当前无法执行该悬赏操作。")
            env.emit("facility", **page.snapshot(), running=env.running() or battle_committed(env.rules, env.ctx),
                     detail=facility_detail(env))
        except Exception as exc:
            import logging
            logging.exception("Raynor bounty action failed")
            env.emit("notice", message=f"悬赏操作失败：{exc}")
    else:
        env.emit("notice", message="当前指挥官没有悬赏任务。")
