
"""shop / inventory 帧的构造点照抄。"""
from frames_lib import STAF, SHP, INV, FCT, PRC, MSC, CMDR, BNT, DHK, GW, icon, quote_row, visuals


def shop_frame():
    """Shop.snapshot — shop.py:28-133（rows — :95-105，services — :106-124，尾部字段 — :127-133）。"""
    tech = [
        ("Marine_WeaponLevel1", "步兵武器等级 1", "人类步兵", 150, False, False, True, False,
         "所有人类步兵的武器攻击力提高 1 级。", "btn-upgrade-terran-infantryweaponslevel1.png", 1),
        ("Firebat", "火蝠", "人类单位", 200, False, True, False, False,
         "重型近战步兵，攻击对前方扇形范围内的地面单位造成溅射伤害。", "btn-unit-firebat.png", 3),
        ("Medivac", "医疗运输机", "人类单位", 275, False, True, False, False,
         "可空降地面部队并治疗生物单位的运输机。", "btn-unit-medivac.png", 3),
        ("Siege_Tank", "攻城坦克", "人类单位", 350, False, True, False, False,
         "可以架起榴弹炮的重型地面载具。", "btn-unit-siegetank.png", 4),
    ]
    rows = []
    for i, (item_id, name, group, price, locked, can_lock, eligible, bought, desc, ic, q) in enumerate(tech):
        rows.append(dict(itemId=item_id, name=name, group=group, category="technology", price=price,
                         locked=locked, lockUsed=False, canLock=can_lock, eligible=eligible,
                         bought=bought, description=desc, token="%024x" % (0x5f0000 + i), **visuals(q, ic)))
    return dict(
        event="shop", sources=[STAF + ":582-589", SHP + ":28-133", INV + ":6-10", GW + ":106"],
        developerShop=False, credits=1840, creditFloor=0, refreshPrice=250,
        rows=rows, refreshToken="1b2c3d4e5f6a7b8c9d0e1f2a", commander="raynor",
        removeOptions=[dict(token="2c3d4e5f6a7b8c9d0e1f2a3b", name="劫掠者"),
                       dict(token="3d4e5f6a7b8c9d0e1f2a3b4c", name="医疗兵")],
        discardOptions=[dict(token="4e5f6a7b8c9d0e1f2a3b4c5d", name="遗物 · 轻型护甲"),
                        dict(token="5f6a7b8c9d0e1f2a3b4c5d6e", name="消耗品 · 医疗补给")],
        removePrice=60, canRefresh=True,
    )


def inventory_frame():
    """Inventory.snapshot — inventory.py:18-92（装备行 :29-47，科技/单位行 :65-91）。"""
    rows = [
        dict(counter="2/3", name="超级大和炮", group="持有遗物", category="遗物",
             description="开场即拥有 1 艘超级大和舰；每次胜利后计数器 +1。",
             token="a1b2c3d4e5f6a7b8c9d0e1f2", action="toggle", discard=False, disabled=False,
             related=[], count=1, **visuals(4, "btn-upgrade-terran-shipplatinglevel1.png")),
        dict(counter="", name="医疗补给", group="战斗支援", category="消耗品",
             description="本关每分钟回复全军 15% 生命值。",
             token="b2c3d4e5f6a7b8c9d0e1f2a3", action="arm", discard=False, disabled=False,
             related=[], count=1, **visuals(1, "btn-ability-healthregen-color.png")),
        dict(name="火蝠", group="人类单位", category="单位",
             description="重型近战步兵，攻击对前方扇形范围内的地面单位造成溅射伤害。",
             related=[
                 dict(name="步兵武器等级 1", description="所有人类步兵的武器攻击力提高 1 级。",
                      owned=True, **visuals(1, "btn-upgrade-terran-infantryweaponslevel1.png")),
                 dict(name="步兵护甲等级 1", description="所有人类步兵的护甲提高 1 级。",
                      owned=False, **visuals(1, "btn-upgrade-terran-infantryarmorlevel1.png")),
             ],
             count=1, **visuals(3, "btn-unit-firebat.png"), token="c3d4e5f6a7b8c9d0e1f2a3b4",
             action="", discard=False, disabled=False),
        dict(name="步兵武器等级 2", group="人类升级", category="科技",
             description="所有人类步兵的武器攻击力提高 1 级。", related=[], count=2,
             **visuals(2, "btn-upgrade-terran-infantryweaponslevel2.png"),
             token="d4e5f6a7b8c9d0e1f2a3b4c5", action="toggle", discard=False, disabled=True),
    ]
    return dict(event="inventory", sources=[STAF + ":590-594", INV + ":18-92", GW + ":107-108"],
                rows=rows, primal=False, summary="战斗支援 1　持有遗物 1")

def facility_frame(commander):
    """Facility.snapshot — facility.py:89-143；分支：raynor :104-114（bounty — slay_raynor_bounty.py:441-454）、
    mengsk :115-120、stukov :121-128、kerrigan/stukov 属性 :129-133（TRAITS — slay_commanders.py:449-450，
    kerrigan_build — :452-468）、artanis :134-137（FACTIONS — slay_commanders.py:16，unity — :138-151）。"""
    base = dict(event="facility", commander=commander, credits=1840, creditFloor=0,
                permissions=[], offers=[], running=False)
    if commander == "raynor":
        base["sources"] = [STAF + ":541-546", FCT + ":89-143", FCT + ":104-114",
                           BNT + ":441-454", GW + ":102"]
        base["permissions"] = [
            quote_row("TERRAN_MERCENARY_HAMMER_SECURITY",
                      "雇佣兵：锤头安全部队，解锁后可在招募中获得 2 名突击队员。", 400, True,
                      "解锁权限", "e10000000000000000000001", 3, "btn-unit-marine.png"),
            quote_row("TERRAN_MERCENARY_KEL_MORIAN",
                      "雇佣兵：凯莫瑞安突击队，解锁后可在招募中获得 2 名劫掠者。", 400, False,
                      "需要 劫掠者", "e10000000000000000000002", 3, "btn-unit-marauder.png"),
            quote_row("TERRAN_MERCENARY_DEVILS_DOGS",
                      "雇佣兵：恶魔犬部队，解锁后可在招募中获得 2 名火蝠。", 400, False,
                      "已解锁", "e10000000000000000000003", 4, "btn-unit-firebat.png"),
        ]
        base["bounty"] = dict(
            maxActive=2, refreshCost=100, canRefresh=True, active=[],
            board=[
                dict(id="b:4:0:0", tier=2, kind="kill_units", kind_code=1, target=60, boss_idx=0,
                     unit_link="btn-unit-marine.png", title="清扫行动（60单位）",
                     description="在下一场战斗中击杀 60 个敌方单位。",
                     reward=dict(label="+160 军费", kind="credits", amount=160),
                     penalty=80, cancel_fee=30, penalties_paid=0),
                dict(id="b:4:0:1", tier=3, kind="kill_boss", kind_code=7, target=1, boss_idx=2,
                     unit_link="btn-unit-brutalisk.png", title="通缉：布鲁塔利斯克",
                     description="下一场战斗将在敌方防区刷出悬赏目标「布鲁塔利斯克」，将其击杀即可完成悬赏。",
                     reward=dict(label="稀有遗物：超级大和炮", kind="relic", amount=1),
                     penalty=120, cancel_fee=45, penalties_paid=0),
                dict(id="b:4:0:2", tier=1, kind="collect_minerals", kind_code=4, target=3000,
                     boss_idx=0, unit_link="", title="黄金矿工（3000矿）",
                     description="在下一场战斗中累计采集 3000 点晶体矿。",
                     reward=dict(label="+90 军费", kind="credits", amount=90),
                     penalty=40, cancel_fee=15, penalties_paid=0),
            ],
            history=["完成悬赏「精锐保全（阵亡≤30）」，获得 +140 军费"],
        )
        base["offers"] = [
            quote_row("Firebat", "重型近战步兵，攻击对前方扇形范围内的地面单位造成溅射伤害。",
                      200, True, "购买", "f20000000000000000000001", 3, "btn-unit-firebat.png"),
            quote_row("Medivac", "可空降地面部队并治疗生物单位的运输机。",
                      275, False, "军费不足", "f20000000000000000000002", 3, "btn-unit-medivac.png"),
            quote_row("potion::combat_1", "本关每分钟回复全军 15% 生命值。",
                      80, True, "购买", "f20000000000000000000003", 1, "btn-ability-healthregen-color.png"),
        ]
    elif commander == "kerrigan":
        base["sources"] = [STAF + ":541-546", FCT + ":89-143", FCT + ":129-133",
                           CMDR + ":449-450", CMDR + ":452-468", GW + ":102"]
        base.update(level=7, levelCap=100, remaining=2, traits=[
            dict(key="life", name="生命值", points=2, delta=40.0, step=20),
            dict(key="damage", name="伤害", points=1, delta=2.0, step=2),
            dict(key="armor", name="护甲", points=1, delta=1.0, step=1),
            dict(key="energy", name="能量恢复", points=1, delta=0.15, step=0.15),
            dict(key="regen", name="生命恢复", points=0, delta=0.0, step=0.2),
            dict(key="speed", name="攻击间隔", points=0, delta=0.0, step=-0.1),
        ])
        base["offers"] = [
            quote_row("Hydralisk", "可发射穿甲刺针的远程异虫单位。",
                      220, True, "购买", "f30000000000000000000001", 3, "btn-unit-hydralisk.png"),
            quote_row("Lurker", "可潜入地下进行范围攻击的异虫单位。",
                      390, False, "军费不足", "f30000000000000000000002", 4, "btn-unit-lurker.png"),
            quote_row("Ravager", "破坏者的腐蚀胆汁对建筑造成额外伤害。",
                      310, True, "购买", "f30000000000000000000003", 3, "btn-unit-ravager.png"),
        ]
    elif commander == "artanis":
        base["sources"] = [STAF + ":541-546", FCT + ":89-143", FCT + ":134-137",
                           CMDR + ":16", CMDR + ":138-151", GW + ":102"]
        counts = dict(aiur=4, nerazim=2, purifier=3, taldarim=1)
        base["factions"] = [
            dict(key=k, name=zh, count=counts[k], bonus=round(counts[k] * inc, 2))
            for k, zh, inc in (("aiur", "艾尔", 2), ("nerazim", "奈拉齐姆", 2),
                               ("purifier", "净化者", 0.2), ("taldarim", "塔达林", 2))
        ]
        base["offers"] = [
            quote_row("Colossus", "高大的重型突击步行机甲，可对地面单位造成范围伤害。",
                      400, True, "购买", "f40000000000000000000001", 4, "btn-unit-colossus.png"),
            quote_row("Immortal", "重型火力机甲，可对重甲单位造成额外伤害。",
                      320, True, "购买", "f40000000000000000000002", 3, "btn-unit-immortal.png"),
            quote_row("Khaydarin Monolith", "高伤害防御塔，可摧毁成群的敌方单位。",
                      150, False, "已获得", "f40000000000000000000003", 3,
                      "btn-unit-khaydarinmonolith.png"),
        ]
    elif commander == "mengsk":
        base["sources"] = [STAF + ":541-546", FCT + ":89-143", FCT + ":115-120",
                           MSC + ":673", GW + ":102"]
        base["permissions"] = [
            quote_row("SlayRoyalGuard::AegisGuard", "皇家卫队权限：解锁后可训练皇家护卫队。",
                      600, True, "解锁权限", "e50000000000000000000001", 4, "btn-unit-royalguard.png"),
            quote_row("SlayRoyalGuard::Blackhammer", "皇家卫队权限：解锁后可训练黑锤重型坦克。",
                      600, False, "需要 攻城坦克", "e50000000000000000000002", 4,
                      "btn-unit-blackhammer.png"),
        ]
        base["offers"] = [
            quote_row("Dominion Trooper", "帝国冲锋队，廉价的基础步兵。",
                      90, True, "购买", "f50000000000000000000001", 1, "btn-unit-dominion-trooper.png"),
            quote_row("Supply Bunker", "补给地堡：每层开局额外提供 8 人口。",
                      200, True, "购买", "f50000000000000000000002", 3, "btn-unit-bunker.png"),
            quote_row("potion::combat_7", "本关开局获得 2 名帝国宣传使者。",
                      120, False, "支援栏已满", "f50000000000000000000003", 2,
                      "btn-unit-imperial-witness.png"),
        ]
    elif commander == "stukov":
        base["sources"] = [STAF + ":541-546", FCT + ":89-143", FCT + ":121-128",
                           FCT + ":129-133", CMDR + ":452-468", GW + ":102"]
        base.update(used=2, capacity=4, fee=180,
                    bonuses=["感染建筑可扩散菌毯", "被感染的人类单位生命值 +20%"],
                    level=5, levelCap=100, remaining=1, traits=[
                        dict(key="life", name="生命值", points=1, delta=20.0, step=20),
                        dict(key="damage", name="伤害", points=1, delta=2.0, step=2),
                        dict(key="armor", name="护甲", points=1, delta=1.0, step=1),
                        dict(key="energy", name="能量恢复", points=0, delta=0.0, step=0.15),
                        dict(key="regen", name="生命恢复", points=1, delta=0.2, step=0.2),
                        dict(key="speed", name="攻击间隔", points=0, delta=0.0, step=-0.1),
                    ])
        base["cultures"] = [
            quote_row("infested_terran", "培养被感染的泰伦部队：解锁被感染的人类军营与 SCV。",
                      180, False, "已培养", "f60000000000000000000001", 3,
                      "btn-unit-infestedmarine.png"),
            quote_row("infested_protoss", "培养被感染的星灵部队：解锁被感染的追猎者。",
                      180, True, "感染", "f60000000000000000000002", 4,
                      "btn-unit-infesteddragoon.png"),
            quote_row("infested_zerg", "培养被感染的异虫部队：解锁被感染的刺蛇。",
                      180, False, "感染点数不足", "f60000000000000000000003", 4,
                      "btn-unit-infestedit.png"),
        ]
        base["offers"] = [
            quote_row("Infested Marine", "被感染的人类步兵，可被潜地蠕虫运送。",
                      100, True, "购买", "f70000000000000000000001", 1, "btn-unit-infestedmarine.png"),
            quote_row("Infestor", "可释放感染真菌的异虫单位。",
                      300, True, "购买", "f70000000000000000000002", 4, "btn-unit-infestor.png"),
        ]
    elif commander == "dehaka":
        base["sources"] = [STAF + ":541-546", FCT + ":89-143", FCT + ":99-103", GW + ":102"]
        base["services"] = [
            quote_row("dehaka_management::ITEM", "扩大进化腔容量：器官容量 +1。",
                      250, True, "购买", "f80000000000000000000001", 3,
                      "btn-upgrade-zerg-organismcapacity.png"),
        ]
        base["offers"] = [
            quote_row("dehaka_module::raptor_strike", "猛禽之击：德哈卡的冲锋造成额外伤害。",
                      160, True, "购买", "f80000000000000000000002", 3,
                      "btn-special-icon-dehaka-raptor.png"),
            quote_row("dehaka_module::flame_walker", "熔火行者：德哈卡攻击附带火焰伤害。",
                      240, True, "购买", "f80000000000000000000003", 4,
                      "btn-special-icon-dehaka-burning.png"),
            quote_row("dehaka_module::gestalt", "完形体：德哈卡每击杀 10 个单位生命上限 +10。",
                      180, False, "军费不足", "f80000000000000000000004", 2,
                      "btn-special-icon-dehaka-gestalt.png"),
        ]
    else:
        raise ValueError(commander)
    return base

def primal_frame():
    """PrimalChamber.snapshot — primal_chamber.py:78-127；view() — slay_dehaka_genetics.py:582-599；
    module_cost_delta — :547-558；unit_cost_delta — :561-571；gene_expressions — :106-110。"""
    def mod(quality, cost, kind, name, desc, half, details, ic, dominant):
        return dict(name=name, description=desc, half=half, details=details, kind=kind,
                    dominantCost=dominant, recessiveCost=dict(minerals=0, gas=0),
                    icon=icon(ic), quality=quality, count=1, spare=1, cost=cost)

    def calc_dom(quality, cost):
        values = dict(minerals=5 * quality * cost, gas=5 * max(0, quality - 2) * cost)
        return {k: 5 * ((v + 9) // 10) for k, v in values.items()}

    inventory = {
        "raptor_strike": mod(3, 1, "organ", "猛禽之击", "德哈卡的冲锋造成额外伤害。",
                             "德哈卡的冲锋造成一半伤害。", "冲锋伤害 +15；冲锋击退距离 +1。",
                             "btn-special-icon-dehaka-raptor.png", calc_dom(3, 1)),
        "flame_walker": mod(4, 2, "organ", "熔火行者", "德哈卡攻击附带火焰伤害。",
                            "德哈卡攻击附带少量火焰伤害。", "攻击时对目标周围的敌方单位造成 12 点伤害。",
                            "btn-special-icon-dehaka-burning.png", calc_dom(4, 2)),
        "gene_toughness": mod(2, 1, "gene", "强韧基因", "该单位生命值 +10%。",
                              "该单位生命值 +5%。", "即使未生效也能提供少量生命加成。",
                              "btn-upgrade-zerg-gene-toughness.png", calc_dom(2, 1)),
        "gene_speed": mod(3, 1, "gene", "迅捷基因", "该单位移动速度 +15%。",
                          "该单位移动速度 +7.5%。", "快速移动，适合追击。",
                          "btn-upgrade-zerg-gene-speed.png", calc_dom(3, 1)),
    }
    units = [
        dict(id="AP_DH_DehakaCoop", name="德哈卡", icon=icon("btn-unit-dehaka.png"), kind="hero",
             unlocked=True,
             core=dict(id="dehaka_coop", name="原始族群纽带",
                       description="德哈卡是原始异虫的族群领袖，可吞食生物以获取进化精华。",
                       traits=[dict(name="吞食"), dict(name="潜地", description="潜地后可快速恢复生命。")],
                       fixed=True, editable=False, zone="core"),
             slots=[dict(id="head", name="头部", zone="external", anchor="head", module="raptor_strike",
                         choices=["raptor_strike", "flame_walker"]),
                    dict(id="claws", name="爪", zone="external", anchor="claws", module="",
                         choices=["raptor_strike", "flame_walker"]),
                    dict(id="hide", name="外皮", zone="internal", anchor="organ", module="flame_walker",
                         choices=["raptor_strike", "flame_walker"])],
             expressions=["dominant", "recessive"],
             genes=[dict(module="gene_toughness", expression="dominant"),
                    dict(module="gene_speed", expression="recessive")],
             choices=["gene_toughness", "gene_speed"],
             used=3, cost=dict(minerals=45, gas=30), bonuses="生命值 +10%；移动速度 +7.5%。",
             special_bonuses=[],
             recessive_bonuses=[dict(name="迅捷基因", text="该单位移动速度 +7.5%。")]),
        dict(id="AP_DH_PrimalZergling", name="原始跳虫", kind="unit",
             icon=icon("btn-unit-primalzergling.png"), unlocked=True,
             core=dict(id="primal_zergling", name="原始跳虫", description="原始跳虫是最基础的原始异虫。",
                       traits=["跳跃"], fixed=True, editable=False, zone="core"),
             slots=[dict(id="body", name="躯干", zone="internal", anchor="organ", module="",
                         choices=["raptor_strike", "flame_walker"])],
             expressions=["dominant", "recessive"], genes=[],
             choices=["gene_toughness", "gene_speed"], used=0,
             cost=dict(minerals=0, gas=0), bonuses="", special_bonuses=[], recessive_bonuses=[]),
        dict(id="AP_DH_PrimalRoach", name="原始蟑螂", kind="unit",
             icon=icon("btn-unit-primalroach.png"), unlocked=False,
             core=dict(id="primal_roach", name="原始蟑螂", description="耐打的原始异虫，可在潜地时快速恢复。",
                       traits=[dict(name="再生")], fixed=True, editable=False, zone="core"),
             slots=[dict(id="carapace", name="甲壳", zone="external", anchor="organ", module="",
                         choices=["raptor_strike", "flame_walker"])],
             expressions=["dominant", "recessive"], genes=[],
             choices=["gene_toughness", "gene_speed"], used=0,
             cost=dict(minerals=0, gas=0), bonuses="", special_bonuses=[], recessive_bonuses=[]),
    ]
    return dict(event="primal",
                sources=[STAF + ":487-513", PRC + ":78-127", DHK + ":582-599", DHK + ":547-571"],
                visit=3, message="改造已暂存，确认后生效。",
                units=units, inventory=inventory, capacity=6, used=3, limit=5, dirty=True)