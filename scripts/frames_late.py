
"""mengsk / event_detail / effects 帧的构造点照抄。"""
from frames_lib import STAF, ECP, INV, GW, MSC, DMC, EVT, visuals, icon


def mengsk_common():
    """ui_snapshot — slay_mengsk_statecraft.py:1547-1711（sliders :1564-1613、breakdown :1677-1687、
    band :848-867、SLOT_LABELS :126-132）；发射点 session.py:514-535。"""
    def slider(key, title, subtitle, active, level, tier_name, delta, effect, warn, owned):
        return dict(key=key, title=title, subtitle=subtitle, active=active, level=level,
                    tierName=tier_name, delta=delta, effect=effect, mutinyWarning=warn, ownedList=owned)

    return dict(
        sources=[STAF + ":514-535", MSC + ":1547-1711", MSC + ":848-867", MSC + ":126-132",
                 DMC + ":36-140"],
        credits=1840, overdraftLimit=600, creditFloor=-600, stability=58,
        band=dict(code=2, name="社会平稳", color="98CAE4",
                  summary="帝国社会秩序正常，无额外民间空投或动乱惩罚。",
                  people_buffs=0, drop_interval=0, drop_count=0, penalty_mutators=0, rebel_interval=0),
        sliders=[
            slider("royal", "皇家卫队预算", "在编皇家卫队：3 / 20 种（基础维护费 30/种）", True, 6,
                   "足额拨款", -126, "生命/护盾 +10%，经验获取 +25%", False,
                   "帝国护卫队、皇家坦克、皇家医疗运输机"),
            slider("trooper", "帝国冲锋队预算", "冲锋队科技 2 项，每项使拨款与削减金额增加 10%", True, 5,
                   "标准预算", 0, "帝国冲锋队属性与武器换装价格维持100%标准基准", False,
                   "基础步枪、帝国狙击步枪"),
            slider("security", "帝国治安预算",
                   "计费兵种 8 种，治安支出按 0% 计算（皇家卫队除外）。每关稳定度 +5",
                   True, 7, "重点布控", -70, "每关稳定度 +5", False, ""),
            slider("tax", "帝国税收等级",
                   "税款与补贴按基础金额的 0% 结算，每胜一关增加 5 个百分点，无上限（稳定度 0/关）",
                   True, 5, "标准税率", 0, "标准税率：造价、生产速度与普通常规部队属性维持100%基准",
                   False, ""),
        ],
        breakdown=dict(rgDelta=-126, trDelta=0, secDelta=-70, taxDelta=0, govPolDelta=35,
                       interest=0, deficitLabel="无赤字", netCredits=-161, netStability=0),
        modifiers=[dict(label="【战时征调令】每关额外获得 +35 行政军费", battles=0),
                   dict(label="乌尔萨矿区劳资纠纷：下关开局额外 +200 晶体矿", battles=1)],
        history=["颁布政策法案：战时征调令", "第 3 层：帝国税率调整至标准税率"],
        government=dict(id="act1_junta", act=1, zh="克哈战时军管会", icon="im_hq.png",
                        desc="每关额外获得 +35 行政军费；治安预算军费消耗降低 20%；铁巢指挥所与主基地护甲 +2。",
                        slotCount=3),
        slots=[
            dict(index=0, slotType="military", slotName="军事槽", slotColor="E05A52",
                 equipped=dict(id="mil_arsenal_expansion", zh="武器库扩编",
                               desc="帝国冲锋队与皇家卫队的武器与护甲科技价格 -15%。",
                               icon="btn-upgrade-terran-infantryweaponslevel1.png", quality=3,
                               rarity="稀有", color="7ACEEA", slotLabel="军事槽")),
            dict(index=1, slotType="economic", slotName="经济槽", slotColor="E5B84B", equipped=None),
            dict(index=2, slotType="wildcard", slotName="通配槽", slotColor="5EC8F2", equipped=None),
        ],
        topbarSkills=[],
        ownedPolicies=[
            dict(id="mil_arsenal_expansion", zh="武器库扩编",
                 desc="帝国冲锋队与皇家卫队的武器与护甲科技价格 -15%。",
                 icon="btn-upgrade-terran-infantryweaponslevel1.png", slot="military",
                 slotName="军事槽", slotColor="E05A52", quality=3, rarity="稀有", color="7ACEEA",
                 equipped=True, compatibleSlots=[0]),
            dict(id="econ_procurement_bid", zh="采购竞标", desc="商店刷新与帝国支援的价格降低 20%。",
                 icon="btn-ability-mengsk-supply-drop.png", slot="economic", slotName="经济槽",
                 slotColor="E5B84B", quality=2, rarity="精良", color="94D8B6", equipped=False,
                 compatibleSlots=[1, 2]),
            dict(id="wm_demanding_recruits", zh="严厉征兵", desc="帝国冲锋队造价降低 10%，稳定度每关 -2。",
                 icon="btn-unit-dominion-trooper.png", slot="military", slotName="军事槽",
                 slotColor="E05A52", quality=1, rarity="普通", color="B0B8C0", equipped=False,
                 compatibleSlots=[0, 2]),
        ],
        totalCatalogCount=32, floorsDone=4, nextDraftIn=2, pendingCount=1,
    )


def mengsk_fiscal_frame():
    return dict(event="mengsk_fiscal", **mengsk_common(), running=False)


def mengsk_policy_frame():
    return dict(event="mengsk_policy", **mengsk_common(), running=False)


def event_detail_frame():
    """event_copy.detail — event_copy.py:126-140（item: 分支）+ inventory.item_visuals。"""
    return dict(event="event_detail",
                sources=[STAF + ":463-466", ECP + ":126-140", INV + ":6-10", GW + ":97"],
                title="火蝠", description="重型近战步兵，攻击对前方扇形范围内的地面单位造成溅射伤害。",
                related=[
                    dict(key="item:Firebat_WeaponLevel1", title="步兵武器等级 1", owned=True,
                         **visuals(1, "btn-upgrade-terran-infantryweaponslevel1.png")),
                    dict(key="item:Firebat_ArmorLevel1", title="步兵护甲等级 1", owned=False,
                         **visuals(1, "btn-upgrade-terran-infantryarmorlevel1.png")),
                ],
                **visuals(3, "btn-unit-firebat.png"))


def effects_frame():
    """effect_history — Runtime slay_events.py:588-604（session.py:467-469 发射）。"""
    return dict(event="effects", sources=[STAF + ":467-469", EVT + ":588-604", GW + ":98"],
                rows=[
                    dict(event="巨大的蛇形生物", option="拔枪射击", id="tea_bitter", effect="tea_bitter",
                         lifetime="temporary", duration=3, remaining=2, affects_battle=True,
                         description="下一场战斗：我方所有单位伤害 -8%。", source="event"),
                    dict(event="老兵的建议", option="加固防线", id="defense_bonus", effect="defense_bonus",
                         lifetime="permanent", affects_battle=True,
                         description="所有己方防御建筑生命值 +20%、护甲 +1。", source="event"),
                ])
