
"""route / briefing / choices 帧的构造点照抄。"""
from frames_lib import STAF, RVT, ECP, SPC, RWD, GW, MBF, EFF, icon, card_fields


def route_frame():
    """session.report_snapshot — session.py:363-407；chart — route_view.chart_snapshot :27-53；
    missions 标签 — session.py:371；slots — session.py:388-391。"""
    missions = [
        dict(id=1011, kind="battle", name="贝尔石之战"),
        dict(id=1012, kind="chest", name="军需补给点"),
        dict(id=1013, kind="battle", name="战斗关卡（异虫）"),
    ]
    chart = [
        dict(id=1001, layer=0, lane=0, x=0.10, next=[1004, 1005], name="自由日", world="自由日",
             preview=False, kind="battle", boss=False, risk=False, free=False, frontier=False, state="done"),
        dict(id=1004, layer=1, lane=0, x=0.28, next=[1008, 1009], name="逃亡", world="逃亡",
             preview=False, kind="battle", boss=False, risk=False, free=False, frontier=False, state="done"),
        dict(id=1008, layer=2, lane=1, x=0.46, next=[1011, 1012, 1013], name="欢迎来到丛林",
             world="欢迎来到丛林", preview=False, kind="battle", boss=False, risk=True,
             free=False, frontier=False, state="done"),
        dict(id=1011, layer=3, lane=0, x=0.66, next=[1016], name="贝尔石之战", world="贝尔石之战",
             preview=False, kind="battle", boss=False, risk=False, free=False, frontier=True, state="open"),
        dict(id=1012, layer=3, lane=1, x=0.66, next=[1016], name="军需补给点", world="",
             preview=False, kind="chest", boss=False, risk=False, free=False, frontier=True, state="open"),
        dict(id=1013, layer=3, lane=2, x=0.66, next=[1016], name="战斗关卡（异虫）", world="",
             preview=False, kind="battle", boss=False, risk=False, free=False, frontier=True, state="open"),
    ]

    def slot(name, icon_name, detail, counter=None):
        return dict(name=name, icon=icon(icon_name), detail=detail, counter=counter)

    return dict(
        event="route", sources=[STAF + ":363-407", RVT + ":1-53", GW + ":67-92"],
        commander="raynor", running=False, credits=1840, creditFloor=0, mengskPending=0,
        missions=missions, chart=chart,
        developerEvents=[dict(id="tea_master", title="茶艺大师"), dict(id="snake", title="巨大的蛇形生物")],
        developerBattles=[dict(id=1008, title="欢迎来到丛林"), dict(id=1001, title="自由日")],
        freeSelect=False, race="terran", mode="adventure", activeAct=1, viewAct=1,
        sectors=[dict(id=1, name="玛·萨拉", enabled=True), dict(id=2, name="查尔", enabled=True),
                 dict(id=3, name="克哈", enabled=True), dict(id=4, name="虚空", enabled=True)],
        sector="玛·萨拉",
        support=[slot("轻型护甲", "btn-upgrade-terran-armorlevel1.png", "本关全军护甲 +1。")],
        pending=[slot("侦察协议", "btn-ability-terran-scanner-color.png", "本关开局揭示全部敌方单位。")],
        unclaimed=2, gearEnabled=True, outdated=False, dataIssue="", floor=4,
        supplies=[slot("速效兴奋剂", "btn-ability-terran-stimpack.png",
                       "本关开局我军移动与攻击速度 +30%，持续 20 秒。"),
                  slot("医疗补给", "btn-ability-healthregen-color.png", "本关每分钟回复全军 15% 生命值。")],
        relics=[slot("超级大和炮", "btn-upgrade-terran-shipplatinglevel1.png", "开场即拥有 1 艘超级大和舰。", "2/3")],
        capacity=6, prepared=1,
    )


def briefing_frame():
    """session.show_briefing — session.py:209-226；mission_model — slay_mission_briefing.py:51-93
    （equipment :66-79、credits :85-90）；battle_rows — Desktop/BattleUI/effects.py:14-152；
    checkpoint_rows 三段分组 — slay_mission_briefing.py:25-48。"""
    return dict(
        event="briefing",
        sources=[STAF + ":209-226", MBF + ":51-93", EFF + ":14-152", MBF + ":25-48", GW + ":94-96"],
        preview=False, mission=1011, title="贝尔石之战", english="The Devil's Playground",
        world="贝尔石之战 (Terran)", canSkip=False, floorToken=-1,
        race="人类", sector="玛·萨拉", floor=3, difficulty="困难", kind="高危战斗", reward=520,
        credits=dict(base=400, severity=2, factor=0, adjustment=0),
        factors=[
            dict(name="虚空诅咒", status="诅咒", blessing=False, severity=0,
                 icon=icon("voidrifts_coop.png"), description="埃蒙察觉到了你....并且加强了警备"),
            dict(name="敌方增援", description="敌方每隔 120 秒获得一支增援部队。",
                 icon=icon("btn-upgrade-zerg-groundarmorlevel1.png"), status="诅咒", blessing=False, severity=2),
            dict(name="迅捷之赐", description="本关我军移动速度 +15%。",
                 icon=icon("btn-upgrade-protoss-groundarmorlevel1.png"), status="祝福", blessing=True, severity=0),
        ],
        equipment=[
            dict(name="轻型护甲", description="本关全军护甲 +1。",
                 icon=icon("btn-upgrade-terran-armorlevel1.png"), status="本关生效", count=1, kind="potion::"),
            dict(name="超级大和炮", description="开场即拥有 1 艘超级大和舰。",
                 icon=icon("btn-upgrade-terran-shipplatinglevel1.png"), status="本关生效", count=1,
                 kind="relic::"),
        ],
        events=[
            dict(event="巨大的蛇形生物", id="snake_enemy", lifetime="permanent", affects_battle=True,
                 description="敌方所有单位生命值、伤害和护甲永久 +5%。", option="咬它一口"),
        ],
        checkpoints=[
            [dict(id=90001011, objective="完成任务：贝尔石之战", reward="超级大和炮：设计图", checked=False,
                  type="VICTORY"),
             dict(id=90001012, objective="胜利时持有 1000 军费以上", reward="PROGRESSION::贝石测试",
                  checked=False, type="VICTORY_CACHE")],
            [dict(id=90001021, objective="摧毁 3 处虫巢", reward="医疗补给：强化血清", checked=True,
                  type="SECONDARY"),
             dict(id=90001022, objective="营救全部 6 名幸存者", reward="速效兴奋剂：连续注射", checked=False,
                  type="SECONDARY")],
            [dict(id=90001031, objective="12 分钟内完成", reward="人族的钢铁意志", checked=False,
                  type="CHALLENGE"),
             dict(id=90001032, objective="零单位阵亡", reward="母舰：设计图", checked=False, type="MASTERY")],
        ],
    )


def choices_event_frame():
    """session.emit_event_scene — session.py:709-738；narrative — event_copy.py:117-124；
    option_markup — event_copy.py:14-111；不可选原因 — session.py:714-726。"""
    return dict(
        event="choices", sources=[STAF + ":709-738", ECP + ":14-111", ECP + ":117-124", GW + ":109-110"],
        mission=1004, title="巨大的蛇形生物", scene="event", preview=False, art="event_giant_snake.png",
        story="丛林深处传来一阵[shake][color=EF8580]嘶……嘶～嘶……[/color][/shake]的声响。"
              "一条[shake][color=EF8580]巨大的蛇形生物[/color][/shake]盘踞在废弃的补给箱上，"
              "它吐着信子，似乎在等待一个[color=94D8B6][u]交易[/u][/color]。\n\n"
              "你可以试着从它身边悄悄走过，也可以先动手。",
        options=[
            dict(id="a", title="悄悄走过", description="[color=E9C987]获得 150 军费[/color]", available=True),
            dict(id="b", title="拔枪射击",
                 description="[color=EF8580]下一场战斗：我方所有单位伤害 -8%[/color]\n"
                             "[ref=item:Colossus][color=7ACEEA][u]巨像[/u][/color][/ref]",
                 available=True),
            dict(id="c", title="献上一件遗物",
                 description="[color=EF8580]随机失去 1 项遗物[/color]\n"
                             "[color=94D8B6]获得事件遗物：[ref=item:relic::snake_bite]"
                             "[color=C4D96C][u]蛇咬!?[/u][/color][/ref][/color]\n"
                             "[color=94D8B6]选择所有部队也会选中工人。[/color]\n"
                             "[color=EF8580]已拥有该遗物或未启用遗物[/color]",
                 available=False),
        ],
    )


def choices_reward_frame():
    """RewardQueue.snapshot — rewards.py:23-110（session.py:316-320 发射；ShowRoom — BridgeWindow.xaml.cs:127-154）。"""
    return dict(
        event="choices", sources=[STAF + ":316-320", RWD + ":23-110", GW + ":127-154"],
        mission=0, title="战后军需补给", layout="cards", unit=True, command="reward",
        options=[
            dict(id="9f2c1d8e4b7a3c5f6d0e1a2b", title="火蝠：凝固汽油",
                 description="火蝠的攻击造成范围伤害，并能点燃敌方单位。",
                 **card_fields(2, "精良", "94D8B6", "人族单位", "btn-upgrade-terran-infernalpreigniter.png")),
            dict(id="3a8b5c9d2e1f4a6b7c8d9e0f", title="医疗兵：稳定剂",
                 description="医疗兵的治疗速度提高 30%。",
                 **card_fields(1, "普通", "B0B8C0", "人族单位", "btn-ability-terran-heal-color.png")),
            dict(id="7c1e9a4f6b2d8c3e5a0f1b7d", title="劫掠者：可携带的药剂",
                 description="劫掠者可以携带 2 瓶速效兴奋剂。",
                 **card_fields(3, "稀有", "7ACEEA", "人族单位", "btn-ability-terran-stimpack.png")),
        ],
        refresh=dict(id="5e6f7a8b9c0d1e2f3a4b5c6d", count=1),
    )


def choices_collect_frame():
    """session.py:470-476（待领取物资，options 只有 id/title/description）。"""
    return dict(
        event="choices", sources=[STAF + ":470-476"],
        mission=0, title="待领取物资", command="collect",
        options=[
            dict(id="combat_5", title="超级大和炮", description="开场即拥有 1 艘超级大和舰。"),
            dict(id="combat_9", title="轨道轰炸", description="本关可呼叫 3 次轨道轰炸。"),
        ],
    )


def choices_chest_frame():
    """supply_cache.cards — supply_cache.py:6-23（session.py:699-701 发射）；item_visuals + group 覆盖 — :15-18。"""
    return dict(
        event="choices", sources=[STAF + ":699-701", SPC + ":6-23"],
        mission=1012, title="军需补给点", layout="cards", preview=False, unit=False,
        options=[
            dict(id="relic::old_compass", title="老旧罗盘",
                 description="已由未知补给节点激活：本关开局额外获得 500 晶体矿和 250 高能瓦斯。",
                 **card_fields(3, "稀有", "7ACEEA", "遗物", "btn-upgrade-protoss-groundarmorlevel1.png")),
            dict(id="potion::combat_1", title="医疗补给", description="本关每分钟回复全军 15% 生命值。",
                 **card_fields(1, "普通", "B0B8C0", "消耗品", "btn-ability-healthregen-color.png")),
        ],
        navigation=[],
        refresh=dict(id="@reroll", count=0),
    )