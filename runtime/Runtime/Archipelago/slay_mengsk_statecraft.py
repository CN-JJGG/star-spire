"""Mengsk Statecraft: fiscal sliders, stability, floor events, governments, and 72 policy cards."""
from __future__ import annotations
import copy
import math
import random
from pathlib import Path
from typing import Any
from slay_developer_mode import enabled as developer_shop_enabled
from slay_expedition import lang, records, transaction
ROOT = Path(__file__).resolve().parent
ICONS_DIR = ROOT / "slay_assets" / "icons"
# Exact mapping of all 20 Royal Guard unlock items -> (SC2 CUnit ID, zhCN name, enUS name)
ROYAL_GUARD_MAP: dict[str, tuple[str, str, str]] = {
    "Son of Korhal": ("AP_MarineMengsk", "克哈之子", "Son of Korhal"),
    "Aegis Guard": ("AP_MarauderMengsk", "壁垒卫士", "Aegis Guard"),
    "Field Response Theta": ("AP_MedicMengsk", "塞塔战场急救队", "Field Response Theta"),
    "Emperor's Shadow": ("AP_GhostMengsk", "元首鬼影", "Emperor's Shadow"),
    "Bulwark Company": ("AP_GoliathMengsk", "布瓦克连队", "Bulwark Company"),
    "Shock Division": ("AP_SiegeTankMengsk", "冲击分队", "Shock Division"),
    "Blackhammer": ("AP_ThorMengsk", "黑色战锤", "Blackhammer"),
    "Sky Fury": ("AP_VikingMengskFighter", "天空之怒", "Sky Fury"),
    "Emperor's Guardian": ("AP_LiberatorMengsk", "帝王守护者", "Emperor's Guardian"),
    "Night Hawk": ("AP_WraithMengsk", "夜鹰", "Night Hawk"),
    "Night Wolf": ("AP_BansheeMengsk", "夜狼", "Night Wolf"),
    "Pride of Augustgrad": ("AP_BattlecruiserMengsk", "奥古斯特格勒的骄傲", "Pride of Augustgrad"),
    "PROGRESSION::royal_firebat_mengsk": ("AP_RG_FirebatMengsk", "普罗米修斯连队", "Prometheus Company"),
    "PROGRESSION::royal_h_e_r_c_mengsk": ("AP_RG_HERCMengsk", "破坏者", "Destroyer"),
    "PROGRESSION::royal_diamondback_mengsk": ("AP_RG_DiamondbackMengsk", "赤练蛇", "Crimson Serpent"),
    "PROGRESSION::royal_warhound_mengsk": ("AP_RG_WarhoundMengsk", "芬里尔连队", "Fenrir Company"),
    "PROGRESSION::royal_medivac_mengsk": ("AP_RG_MedivacMengsk", "帝国仲裁机", "Imperial Intercessor"),
    "PROGRESSION::royal_reaper_mengsk": ("AP_RG_ReaperMengsk", "死亡之子", "Sons of Death"),
    "PROGRESSION::royal_hellion_mengsk": ("AP_RG_HellionMengsk", "赫尔珀罗斯连队", "Herperos Company"),
    "PROGRESSION::royal_predator_mengsk": ("AP_RG_PredatorMengsk", "芬里尔猎手", "Fenrir Hunter"),
}
# Exact 6 Dominion Trooper weapon technologies -> (bit_index, SC2 CUnit ID, zhCN name)
TROOPER_WEAPONS: tuple[tuple[str, int, str, str], ...] = (
    ("B-2 High-Cal LMG (Dominion Trooper)", 0, "AP_TrooperMengskImproved", "B-2 大口径轻机枪"),
    ("CPO-7 Salamander Flamethrower (Dominion Trooper)", 1, "AP_TrooperMengskFlamethrower", "CPO-7 蝾螈火焰喷射器"),
    ("Hailstorm Launcher (Dominion Trooper)", 2, "AP_TrooperMengskAA", "冰雹发射器"),
    ("Sonic Cannon (Dominion Trooper)", 3, "APRogueIM_DominionSonicTrooper", "音波炮"),
    ("Flash Welder (Dominion Trooper)", 4, "APRogueIM_DominionVanguardTrooper", "先锋焊枪"),
    ("Sniper Rifle (Dominion Trooper)", 5, "APRogueIM_DominionSniperTrooper", "帝国狙击步枪"),
)
# 9-tier slider schedules (index 0..8 corresponds to level 1..9; index 4 = level 5 neutral)
# Royal Guard per-unit upkeep (base upkeep at Tier 5 = -30 per owned Royal Guard; inactive if N == 0)
ROYAL_RATES = (20, 8, -8, -18, -30, -42, -56, -72, -90)
ROYAL_LABELS = (
    "停发军饷", "严重欠薪", "大幅削减", "紧缩编制",
    "标准预算",
    "足额拨款", "优先配给", "扩编军费", "特批满额预算",
)
ROYAL_EFFECTS = (
    "生命/护盾 -35%，伤害 -30%，经验获取 -75%；每150秒在建筑附近刷出2~4名已拥有的敌对皇家卫队",
    "生命/护盾 -25%，伤害 -20%，经验获取 -50%；每240秒在建筑附近刷出1~2名已拥有的敌对皇家卫队",
    "生命/护盾 -15%，伤害 -10%，经验获取 -30%",
    "生命/护盾 -8%，经验获取 -15%",
    "皇家卫队各项属性、气耗与经验获取维持100%标准基准",
    "生命/护盾 +10%，经验获取 +25%",
    "生命/护盾 +20%，伤害 +10%，经验获取 +50%，气体造价 -10%",
    "生命/护盾 +30%，伤害 +18%，经验获取 +80%，气体造价 -20%，技能冷却 -15%",
    "生命/护盾 +40%，伤害 +25%，经验获取 +120%，气体造价 -25%，新训练皇家卫队直接以军衔1出厂",
)
TROOPER_RATES = (130, 85, 50, 25, 0, -35, -75, -120, -175)
TROOPER_LABELS = (
    "停发津贴", "拖欠军饷", "削减配给", "压缩开支",
    "标准预算",
    "足额军饷", "强化配给", "重点武装", "全面换装预算",
)
TROOPER_EFFECTS = (
    "生命 -35%，攻速/移速 -25%，换装矿耗 +100%；每110秒在建筑旁刷出6~10名敌对冲锋队（仅限已有装备）",
    "生命 -25%，攻速/移速 -15%，换装矿耗 +50%；每190秒在建筑旁刷出4~6名敌对冲锋队（仅限已有装备）",
    "生命 -15%，攻速 -10%，换装矿耗 +25%",
    "生命 -8%，训练耗时 +15%",
    "帝国冲锋队属性与武器换装价格维持100%标准基准",
    "生命 +15%，训练速度 +15%，天命皇权产出 +20%",
    "生命 +25%，攻速 +12%，武器换装矿耗 -25%，天命皇权产出 +35%",
    "生命 +35%，攻速 +20%，护甲 +1，武器换装矿耗 -50%",
    "生命 +50%，攻速 +28%，护甲 +2，武器换装矿耗 -65%，新训练冲锋队50%概率免费配发已有重武器",
)
SECURITY_RATES = (100, 70, 45, 20, 0, -35, -70, -105, -150)
SECURITY_STABILITY = (-21, -16, -12, -8, -5, 0, 5, 10, 16)
SECURITY_LABELS = (
    "撤销治安岗哨", "放任自流", "缩减巡逻", "精简警力",
    "标准治安",
    "加强巡防", "重点布控", "全城戒备", "最高安全响应",
)
SECURITY_EFFECTS = (
    "每关稳定度 -21；治安极度松弛",
    "每关稳定度 -16；治安明显下滑",
    "每关稳定度 -12；巡逻覆盖缩减",
    "每关稳定度 -8；基层警力紧缩",
    "每关稳定度 -5",
    "每关稳定度 +0；维持社会秩序",
    "每关稳定度 +5；民间支援意愿增强",
    "每关稳定度 +10；全境治安稳固",
    "每关稳定度 +16；最大幅度提升帝国稳定度",
)
TAX_RATES = (-250, -160, -80, -40, 0, 55, 115, 185, 265)
TAX_STABILITY = (10, 7, 4, 2, 0, -3, -6, -10, -15)
TAX_COST_PCT = (-28, -20, -14, -7, 0, 8, 16, 26, 38)
TAX_PROD_PCT = (45, 32, 20, 10, 0, -10, -20, -30, -40)
TAX_LABELS = (
    "免税与工业补贴", "极低税率", "减税扶持", "轻度征税",
    "标准税率",
    "小幅加税", "战时重税", "高额特别税", "极限战时征敛",
)
TAX_EFFECTS = (
    "稳定度 +10；造价 -28%，生产/研发速度 +45%；普通常规部队伤害 +28%、生命 +25%、攻速 +20%",
    "稳定度 +7；造价 -20%，生产/研发速度 +32%；普通常规部队伤害 +20%、生命 +18%、攻速 +15%",
    "稳定度 +4；造价 -14%，生产/研发速度 +20%；普通常规部队伤害 +12%、生命 +12%、攻速 +10%",
    "稳定度 +2；造价 -7%，生产/研发速度 +10%；普通常规部队伤害 +6%、生命 +6%",
    "标准税率：造价、生产速度与普通常规部队属性维持100%基准",
    "稳定度 -3；造价 +8%，生产/研发速度 -10%；普通常规部队攻速 -5%",
    "稳定度 -6；造价 +16%，生产/研发速度 -20%；普通常规部队伤害 -8%、攻速 -8%",
    "稳定度 -10；造价 +26%，生产/研发速度 -30%；普通常规部队伤害 -15%、生命 -10%",
    "稳定度 -15；造价 +38%，生产/研发速度 -40%；普通常规部队伤害 -22%、生命 -18%",
)
PEOPLE_BUFFS: tuple[tuple[int, str, str], ...] = (
    (1, "战备物资捐献", "开局额外获得 +250 晶体矿与 +125 高能瓦斯。"),
    (2, "工程班组增援", "己方 SCV 移动速度、建造与修理速度提高 30%，开局额外赠送 1 名 SCV。"),
    (3, "后方医疗补给", "己方生物单位每秒额外恢复 2.5 点生命值。"),
    (4, "军工产线提速", "己方生产与研究建筑的工作效率提高 20%。"),
    (5, "民防侦测雷达", "主基地、地堡与导弹塔视野提高 6，并获得反隐侦测能力。"),
    (6, "前线募兵热潮", "全军移动速度提高 10%，攻击速度提高 10%。"),
)
SLOT_LABELS = {
    "military": ("军事槽", "E05A52"),
    "economic": ("经济槽", "E5B84B"),
    "statecraft": ("内政槽", "A674E8"),
    "wildcard": ("通配槽", "5EC8F2"),
    "topbar": ("顶部支援", "F28C38"),
}
GOVERNMENTS: dict[str, dict[str, Any]] = {
    "act1_junta": {
        "id": "act1_junta", "code": 1, "act": 1,
        "zh": "克哈战时军管会", "en": "Korhal Martial Directorate",
        "icon": "im_hq.png",
        "slots": ["military", "economic", "wildcard"],
        "desc": "每关额外获得 +35 行政军费；治安预算军费消耗降低 20%；铁巢指挥所与主基地护甲 +2。",
    },
    "act2_royal": {
        "id": "act2_royal", "code": 2, "act": 2,
        "zh": "皇家卫戍参谋部", "en": "Royal Garrison General Staff",
        "icon": "btn-royalliberator.png",
        "slots": ["military", "military", "economic", "statecraft", "wildcard"],
        "desc": "每支皇家卫队维护费降低 25%；帝国指挥所解锁皇家卫队权限降为 350 军费；皇家卫队经验获取 +20%。",
    },
    "act2_conscript": {
        "id": "act2_conscript", "code": 3, "act": 2,
        "zh": "帝国征兵总署", "en": "Imperial Conscription Bureau",
        "icon": "btn-unit-terran-troopermengsk.png",
        "slots": ["military", "military", "economic", "economic", "wildcard"],
        "desc": "帝国冲锋队与普通常规部队训练速度 +25%；高稳定度空投每次额外增加 2 名冲锋队；开局额外获得 +16 补给上限。",
    },
    "act2_industrial": {
        "id": "act2_industrial", "code": 4, "act": 2,
        "zh": "自治联盟工业理事会", "en": "Dominion Industrial Council",
        "icon": "btn-building-terran-factory.png",
        "slots": ["military", "economic", "economic", "statecraft", "wildcard"],
        "desc": "透支授信额度提高 +150；SCV 建造与修理速度 +25%，开局赠送 2 名 SCV；减税时军费支出减半，加税时税收提高 25%。",
    },
    "act3_command": {
        "id": "act3_command", "code": 5, "act": 3,
        "zh": "奥古斯特格勒最高统帅部", "en": "Augustgrad High Command",
        "icon": "btn-unit-terran-battlecruisermengsk.png",
        "slots": ["military", "military", "military", "economic", "statecraft", "wildcard", "wildcard"],
        "desc": "天命皇权上限提高 +50；皇家卫队维护费降低 20%，全等级皇家卫队生命与伤害额外 +12%。",
    },
    "act3_moebius": {
        "id": "act3_moebius", "code": 6, "act": 3,
        "zh": "莫比斯防务联合体", "en": "Moebius Defense Consortium",
        "icon": "btn-unit-terran-sciencevessel.png",
        "slots": ["military", "economic", "economic", "economic", "statecraft", "statecraft", "wildcard"],
        "desc": "机械作战单位每秒恢复 0.3% 最大生命值（最多 2 点）；建筑研发速度提高 100%；商店科技购买价格降低 15%。",
    },
    "act3_isb": {
        "id": "act3_isb", "code": 7, "act": 3,
        "zh": "帝国安全局直辖体制", "en": "ISB Direct Administration",
        "icon": "btn-unit-terran-ghostmengsk.png",
        "slots": ["military", "military", "economic", "statecraft", "statecraft", "statecraft", "wildcard"],
        "desc": "每关稳定度额外 +8 且保底不低于 55；卫队与冲锋队预算为 1–2 时，敌对哗变部队刷新间隔延长 60% 且数量减半。",
    },
    "act4_cabinet": {
        "id": "act4_cabinet", "code": 8, "act": 4,
        "zh": "泰伦帝国元首内阁", "en": "Terran Dominion Sovereign Cabinet",
        "icon": "btn-ability-mengsk-ghost-tacticalmissilestrike.png",
        "slots": ["military", "military", "military", "economic", "economic", "statecraft", "statecraft", "wildcard", "wildcard"],
        "desc": "天命皇权上限提高 +100，开局立即获得 80 点天命皇权；顶部面板技能冷却缩短 25%；全军造成伤害 +20%。",
    },
    "act4_industrial": {
        "id": "act4_industrial", "code": 9, "act": 4,
        "zh": "环科普卢军工总局", "en": "Koprulu Armaments Directorate",
        "icon": "btn-building-terran-armory.png",
        "slots": ["military", "military", "economic", "economic", "economic", "economic", "statecraft", "wildcard", "wildcard"],
        "desc": "透支授信额度提高 +200；开局额外获得 +600 晶体矿 / +300 高能瓦斯与 4 名 SCV；完全免除高税收（税率 6–9）的造价上涨与生产减速惩罚。",
    },
    "act4_frontline": {
        "id": "act4_frontline", "code": 10, "act": 4,
        "zh": "前线集团军群司令部", "en": "Frontline Army Group HQ",
        "icon": "btn-unit-terran-siegetankmengsk.png",
        "slots": ["military", "military", "military", "military", "economic", "statecraft", "wildcard", "wildcard", "wildcard"],
        "desc": "普通常规部队与帝国冲锋队生命值 +25%、攻击速度 +20%；己方战斗单位阵亡时返还 25% 晶体矿与高能瓦斯成本。",
    },
}
# 72 Policy Cards: (id, slot_category, quality 1..4, icon_png, zh_name, desc_zh)
# Indices 0..7 are Top-Bar Support cards; 8..29 Military (22); 30..49 Economic (20); 50..67 Statecraft (18); 68..71 Wildcard Charter (4).
POLICY_SPECS: tuple[tuple[str, str, int, str, str, str], ...] = (
    # --- A. Top-Bar Support Cards (0..7) ---
    ("top_rapid_drop", "topbar", 2, "btn-ability-terran-calldownextrasupplies-color.png",
     "轨道空投：快速反应班", "解锁顶部面板技能（25皇权 / 冷却90秒）：向目标点投下空投舱，部署5名携带已解锁随机武器的帝国冲锋队。"),
    ("top_moebius_mules", "topbar", 2, "btn-unit-terran-mule.png",
     "后勤调度：莫比斯矿骡组", "解锁顶部面板技能（25皇权 / 冷却90秒）：在目标点空投3台高效矿骡，并使周围友方生产建筑训练提速100%，持续20秒。"),
    ("top_emp_barrage", "topbar", 3, "btn-ability-mengsk-ghost-staticempblast.png",
     "电子战：广域电磁弹幕", "解锁顶部面板技能（35皇权 / 冷却75秒）：对目标大范围敌军释放轨道EMP，清空护盾与能量并使敌军减速瘫痪10秒。"),
    ("top_field_broadcast", "topbar", 3, "btn-upgrade-mengsk-blimp-propagandaamplification.png",
     "战地指挥：全频段激励广播", "解锁顶部面板技能（35皇权 / 冷却90秒）：全图己方作战单位获得120点临时护盾，移速与攻速提高25%，持续15秒。"),
    ("top_tactical_salvo", "topbar", 3, "btn-ability-mengsk-ghost-tacticalmissilestrike.png",
     "精确打击：战术导弹齐射", "解锁顶部面板技能（40皇权 / 冷却80秒）：无需幽灵引导，向目标区域连续发射3枚战术导弹造成高额范围伤害。"),
    ("top_drakken_laser", "topbar", 4, "btn-upgrade-terran-lazertargetingsystem.png",
     "天基武器：德拉肯激光校准", "解锁顶部面板技能（50皇权 / 冷却110秒）：聚焦轨道高能激光持续灼烧目标区域10秒，对敌军造成持续热能伤害并削甲。"),
    ("top_whitestar_fleet", "topbar", 4, "btn-unit-terran-battlecruisermengsk.png",
     "舰队支援：白星编队轰炸", "解锁顶部面板技能（60皇权 / 冷却120秒）：对目标区域实施轨道等离子炮击，并折跃1艘限时作战45秒的支援战列巡航舰。"),
    ("top_nuclear_annihilation", "topbar", 4, "btn-ability-terran-nuclearstrike-color.png",
     "战略威慑：核弹湮灭", "解锁顶部面板技能（90皇权 / 冷却180秒）：无需引导，向目标大区域投射多枚战术弹头与中心聚变核弹，彻底夷平敌阵。"),
    # --- B. Military Cards (8..29, 22 cards) ---
    ("mil_ceramic_plates", "military", 1, "btn-techupgrade-terran-combatshield-color.png",
     "防弹陶瓷插板", "帝国冲锋队与普通陆战队员最大生命值 +15。"),
    ("mil_infantry_optics", "military", 1, "btn-techupgrade-terran-ocularimplants.png",
     "制式步兵瞄准镜", "基础冲锋队、普通陆战队员与劫掠者远程武器射程 +1。"),
    ("mil_caduceus_cells", "military", 1, "btn-ability-mengsk-medivac-doublehealbeam.png",
     "双蛇杖扩容电池", "医疗兵、塞塔急救队、医疗运输机与帝国仲裁机能量上限 +50，能量恢复速度提高 75%。"),
    ("mil_aa_fire_network", "military", 1, "btn-building-terran-missileturret.png",
     "防空火控联网", "导弹塔、地堡与防空火箭冲锋队攻击速度 +20%，视野与射程 +1。"),
    ("mil_pressurized_nozzles", "military", 1, "btn-upgrade-terran-highcapacityfueltanks.png",
     "加压燃料喷嘴", "普罗米修斯连队、火蝠、恶火与喷火冲锋队造成的伤害提高 20%，生命值 +10%。"),
    ("mil_autoloader_mechanism", "military", 2, "btn-upgrade-raynor-improvedsiegemode.png",
     "快速装弹机结构", "攻城坦克、冲击分队、歌利亚与布瓦克连队攻击速度提高 18%。"),
    ("mil_field_promotions", "military", 2, "btn-upgrade-terran-infantryweaponslevel1.png",
     "战地军功晋升制", "普通常规部队每击杀 5 名敌军获得 1 级战地资历（伤害与生命 +7%，最高叠加 4 级）。"),
    ("mil_fp19_stimpack", "military", 2, "btn-ability-terran-stimpack-color.png",
     "FP-19 改良兴奋剂配给", "步兵每秒恢复 1 点生命值。"),
    ("mil_smart_servos", "military", 2, "btn-ability-terran-goliath-jetpack.png",
     "智能变形伺服机构", "坦克、维京、解放者、雷神与恶火移动速度提高 20%，生命护甲 +1。"),
    ("mil_underbarrel_shotgun", "military", 2, "btn-upgrade-nova-shotgun.png",
     "法罗下挂霰弹模块", "普通陆战队员与基础冲锋队造成的伤害提高 25%。"),
    ("mil_combined_arms", "military", 2, "btn-unit-terran-siegetank.png",
     "装甲师协同推进条令", "重工厂机械单位周围 7 格内存在己方步兵时，机械单位移速 +15%、护甲 +2。"),
    ("mil_aircrew_rotation", "military", 2, "btn-unit-terran-vikingmengskfighter.png",
     "空勤地勤轮换制", "所有星港飞行单位最大生命值 +15%，并每秒恢复 2 点生命值。"),
    ("mil_neosteel_forts", "military", 3, "btn-building-terran-bunkerneosteel.png",
     "新钢铁城防标准", "地堡、补给地堡、行星要塞与导弹塔护甲 +3，最大生命值提高 30%。"),
    ("mil_perimeter_mines", "military", 3, "btn-ability-terran-spidermine.png",
     "周界自动布雷网", "每座已建成的导弹塔与地堡每 40 秒在周围自动部署 1 枚蜘蛛雷（周围上限 3 枚）。"),
    ("mil_royal_assessment", "military", 3, "rg-marinemengskhighvelocityrounds.png",
     "皇家实战考核条例", "皇家卫队经验获取提高 45%；每当皇家卫队首次达到军衔 3，立即返还 100 晶体矿与 50 高能瓦斯。"),
    ("mil_regenerative_biosteel", "military", 3, "btn-research-terran-vanadiumplating.png",
     "莫比斯再生生物钢", "机械作战单位每秒恢复 0.5% 最大生命值（最多 3 点）。"),
    ("mil_concussive_shells", "military", 3, "btn-ability-mengsk-marauder-superconcussiveshells.png",
     "震荡破片装药", "攻城坦克、冲击分队、劫掠者与壁垒卫士的伤害提高 15%，命中非英雄敌军附加短暂减速。"),
    ("mil_fusion_protocol", "military", 3, "btn-ability-terran-armnuke.png",
     "聚变打击简化规程", "每 120 秒在己方皇家军校/幽灵军校旁免费补给 150 晶体矿与 100 瓦斯军火补贴，元首鬼影与幽灵伤害 +25%。"),
    ("mil_mixed_fireteam", "military", 3, "btn-upgrade-mengsk-trooper-plasmarifle.png",
     "混编火力班条令", "场上每存在 1 种不同武器形态的帝国冲锋队，全体冲锋队伤害与攻速提高 5%（最高 +25%）。"),
    ("mil_blackbox_evac", "military", 4, "btn-techupgrade-terran-immortalityprotocol-color.png",
     "黑盒紧急回收协议", "皇家卫队阵亡时，在主基地旁以 40% 生命重整。每名卫队独立冷却 120 秒。"),
    ("mil_capital_shields", "military", 4, "btn-techupgrade-terran-shapedhull-colored.png",
     "主力舰护盾分流器", "战列巡航舰、奥古斯特格勒的骄傲、雷神与黑色战锤获得 200 点额外护盾与 +2 护甲。"),
    ("mil_standard_ordnance", "military", 4, "btn-research-terran-ultracapacitors.png",
     "全军标准化弹药库", "全体己方作战单位攻击速度提高 15%，最大生命值提高 12%，远程射程 +0.5。"),
    # --- C. Economic Cards (30..49, 20 cards) ---
    ("econ_prefab_depots", "economic", 1, "btn-research-terran-orbitaldepots.png",
     "预制补给舱协议", "每关开局立即获得 +24 额外补给上限（空投2座免费补给站）。"),
    ("econ_fire_retardant", "economic", 1, "btn-upgrade-terran-buildingarmor.png",
     "防火阻燃管线", "所有己方建筑护甲 +2，每秒恢复 2 点生命值。"),
    ("econ_bulk_weapons", "economic", 1, "btn-upgrade-mengsk-trooper-flamethrower.png",
     "冲锋队军械批量采购", "帝国冲锋队换装重武器时返还 25 点晶体矿，训练冲锋队耗时缩短 15%。"),
    ("econ_mining_drills", "economic", 1, "btn-unit-terran-scv.png",
     "勘探钻头改良", "每关开局额外赠送 2 名 SCV，SCV 移动与采集作业速度提高 15%。"),
    ("econ_multi_scv_build", "economic", 2, "btn-ability-mengsk-trooper-advancedconstruction.png",
     "多工位工程规程", "建筑附近有多名 SCV 时获得协同加速（最高额外提高 80% 建造速度），且 SCV 生命 +20、护甲 +2。"),
    ("econ_scheduled_mules", "economic", 2, "btn-unit-terran-merc-scv.png",
     "定期矿骡投放计划", "开局第 30 秒及之后每隔 90 秒，自动在主基地旁空投 1 台持续 60 秒的矿骡。"),
    ("econ_scrap_salvage", "economic", 2, "btn-upgrade-terran-durablematerials.png",
     "战场金属回收合同", "击毁敌方机械单位或己方机械单位阵亡时，立即回收 20 点晶体矿。"),
    ("econ_procurement_bid", "economic", 2, "btn-ability-terran-scannersweep.png",
     "军需招标议价", "商店刷新价格降低 50%（降至125军费），帝国指挥所军需品价格降低 20%。"),
    ("econ_modular_addons", "economic", 2, "btn-building-terran-techreactor.png",
     "附属建筑模块化", "每建成一座科技实验室或反应堆，立即返还 50 晶体矿与 25 高能瓦斯。"),
    ("econ_royal_logistics", "economic", 3, "btn-building-terran-supplybunkermengsk.png",
     "皇家后勤统合案", "每支皇家卫队的每关维护费降低 35%，且局内训练皇家卫队返还 15% 晶体矿。"),
    ("econ_auto_refineries", "economic", 3, "btn-building-terran-refineryautomated.png",
     "自动化精炼厂改造", "开局后每 10 秒自动向国库输送 +18 高能瓦斯（相当于2座免工自动精炼厂持续供气）。"),
    ("econ_tax_rebate_fund", "economic", 3, "btn-research-terran-microfiltering.png",
     "军工减税对冲基金", "税率为 1–4 时，免除减税带来的军费支出。"),
    ("econ_excess_profits_tax", "economic", 3, "btn-building-nova-orbitalcommand.png",
     "战时超额利润税", "税率为 6–9 时，每关税收军费额外增加 35%，且高税带来的生产减速减半。"),
    ("econ_war_bonds", "economic", 3, "btn-research-terran-commandcenterreactor.png",
     "帝国战争公债发行", "透支授信额度额外扩大 +500 军费，且军费在 -500 ~ 0 之间免收每关赤字利息与赤字惩罚。"),
    ("econ_frontier_charter", "economic", 3, "btn-building-terran-planetaryfortress.png",
     "前线拓荒工程包", "每新建成 1 座指挥中心，立即免费获得 3 名 SCV 并在其身旁部署 1 座地堡。"),
    ("econ_gas_catalysis", "economic", 3, "btn-building-nova-refinery.png",
     "高能瓦斯合成催化", "开局额外获得 +150 高能瓦斯，且每分钟额外补充 +60 高能瓦斯。"),
    ("econ_dual_assembly", "economic", 4, "btn-building-nova-barracks.png",
     "双轨生产线许可证", "己方所有兵营、重工厂与星港的生产速度提高 35%。"),
    ("econ_rolling_appropriations", "economic", 4, "btn-upgrade-terran-behemothreactor.png",
     "军费滚动拨款制", "每场战斗胜利结算时，若当前军费大于 0，额外获得当前军费 12% 的结余收益（单关上限 +180 军费）。"),
    ("econ_prepositioned_supply", "economic", 4, "btn-techupgrade-terran-rapiddeployment-color.png",
     "战备物资预投送", "每关开局额外获得 +350 晶体矿与 +200 高能瓦斯，前 45 秒内全建筑建造与生产速度提高 100%。"),
    ("econ_heavy_industry", "economic", 4, "btn-upgrade-raynor-juggernautplating.png",
     "重工产能集中制", "移除高税收（税率 6–9）的造价上涨惩罚，且重工厂与星港单位训练返还 12% 晶体矿与瓦斯。"),
    # --- D. Statecraft / Security Cards (50..67, 18 cards) ---
    ("sta_neighborhood_watch", "statecraft", 1, "btn-building-nova-bunker.png",
     "社区治安联防条例", "每关稳定度固定额外 +5，治安预算每关军费支出降低 25%。"),
    ("sta_broadcast_towers", "statecraft", 1, "btn-building-terran-sensordome.png",
     "战地广播扩音塔", "主基地、兵营与地堡周围 8 格内友军移动速度 +12%，天命皇权每秒额外恢复 +0.25。"),
    ("sta_press_control", "statecraft", 1, "btn-ability-terran-detectionconedebuff.png",
     "新闻管制令", "楼层政务事件造成的稳定度损失减半，并移除低稳定度下 SCV 的减速惩罚。"),
    ("sta_frontline_care", "statecraft", 2, "btn-ability-terran-repair.png",
     "前线慰问配给", "当稳定度 ≥ 65 时，每关开局额外多获得 1 项【民间支援随机增益】。"),
    ("sta_volunteer_regiment", "statecraft", 2, "btn-research-terran-orbitalstrikerally.png",
     "志愿兵快速整编", "高稳定度触发的【空投冲锋队】间隔缩短 25%，且空投落地的冲锋队获得额外生命与攻速加成。"),
    ("sta_witness_amplifier", "statecraft", 2, "btn-unit-terran-blimpmengsk.png",
     "帝国见证者扩频器", "帝国见证者生命值 +50%，并使其周围友军额外获得 +1 护甲与每秒 +1 生命恢复。"),
    ("sta_royal_prestige", "statecraft", 3, "btn-unit-terran-ghostmengsk.png",
     "皇家仪仗威慑", "场上每存活 1 名皇家卫队，每秒自动为铁巢指挥所额外提供 +0.08 点天命皇权（上限 +1.2/秒）。"),
    ("sta_counter_insurgency", "statecraft", 3, "btn-ability-terran-scannersweep-color.png",
     "违纪武装清剿悬赏", "每击杀 1 名因欠薪哗变或低稳定度动乱刷出的敌军，立即获得 +15 晶体矿，且单关胜利额外 +80 军费。"),
    ("sta_riot_contingency", "statecraft", 3, "btn-techupgrade-terran-titaniumhousing-color.png",
     "紧急防暴预案", "低稳定度（0~39）不再附加额外的惩罚突变因子，且动乱敌军生命值降低 25%。"),
    ("sta_provost_corps", "statecraft", 3, "btn-upgrade-nova-equipment-ghostvisor.png",
     "高压军纪督察组", "皇家卫队或冲锋队预算为 2 时不再刷出哗变敌军；预算为 1 时哗变刷新间隔延长 50%。"),
    ("sta_field_medics", "statecraft", 3, "btn-unit-terran-medic-mengsk.png",
     "随军战地医护团", "每次高稳定度空投志愿冲锋队时，空投舱内额外附带 1 名塞塔战场急救队协同作战。"),
    ("sta_air_defense_grid", "statecraft", 2, "btn-building-nova-missileturret.png",
     "防空识别区监控网", "主基地与导弹塔视野提高 +5，开局免费在主基地旁部署 2 座导弹塔。"),
    ("sta_veteran_pensions", "statecraft", 2, "btn-unit-terran-marine-mengsk.png",
     "军属优抚条例", "每拥有 1 种皇家卫队编制，每关结算稳定度额外 +1（单关上限 +8）。"),
    ("sta_psyops_broadcast", "statecraft", 3, "btn-ability-terran-psidisruption.png",
     "心理战广播攻势", "靠近铁巢指挥所、地堡或帝国见证者 10 格内的敌军攻击速度与移动速度降低 15%。"),
    ("sta_wartime_tax_exemption", "statecraft", 3, "btn-upgrade-mengsk-engineeringbay-dominionarmorlevel2.png",
     "战时特别治安税豁免", "高税收（税率 6–9）不再扣除每关稳定度。"),
    ("sta_requisition_act", "statecraft", 2, "btn-upgrade-raynor-maelstromrounds.png",
     "战区征用补偿法", "每摧毁 1 座敌方建筑，立即获得 +20 晶体矿与 +10 高能瓦斯（单关上限 30 次）。"),
    ("sta_mandate_capacitor", "statecraft", 3, "btn-tips-terran-energynova.png",
     "天命皇权蓄能阵列", "天命皇权上限额外提高 +50，自然恢复速度每秒 +0.4。"),
    ("sta_total_mobilization", "statecraft", 4, "btn-upgrade-mengsk-engineeringbay-dominionweaponslevel0.png",
     "全境动员宣传网", "当稳定度 ≥ 80 时，全军造成伤害提高 15%，且顶部面板技能天命皇权消耗返还 25%。"),
    # --- E. Wildcard Charter Cards (68..71, 4 cards) ---
    ("wild_dual_doctrine", "wildcard", 4, "btn-hero-raynor.png",
     "双轨军制协同法案", "普通常规部队享受皇家卫队预算正向属性加成的 50%；皇家卫队同时享受低税收普通部队正向加成的 50%。"),
    ("wild_korhal_veterans", "wildcard", 4, "btn-unit-terran-maraudermengsk.png",
     "克哈近卫老兵征召", "每关开局第 15 秒，免费在主基地旁空投 2 名克哈之子与 2 名壁垒卫士参战（不计入局外维护费编制）。"),
    ("wild_joint_cabinet", "wildcard", 3, "btn-commander-nova.png",
     "战时内阁联席授权", "当前每插有 1 张军事/顶部卡则全军伤害 +3%；每插 1 张经济卡则每关 +20 军费；每插 1 张内政卡则每关稳定度 +2。"),
    ("wild_prototype_weapons", "wildcard", 4, "btn-upgrade-mengsk-trooper-sonicblaster.png",
     "试验武器配发许可", "高稳定度志愿空投舱与冲锋队预算为 9 时的免费配枪，可直接从全部 6 种重武器全集中抽取配发（无视是否已解锁）。"),
)
POLICIES: dict[str, dict[str, Any]] = {
    pid: {
        "id": pid,
        "index": idx,
        "slot": slot,
        "quality": quality,
        "icon": icon,
        "zh": zh,
        "desc": desc,
    }
    for idx, (pid, slot, quality, icon, zh, desc) in enumerate(POLICY_SPECS)
}
# 24 Per-Floor Dominion Administrative Events (grounded SC2 Terran Dominion lore)
FLOOR_EVENTS: tuple[dict[str, Any], ...] = (
    {
        "id": "ev_ursa_strike", "title": "乌尔萨矿区劳资纠纷",
        "story": "乌尔萨矿业联合会向行政署递交报告，深井采掘班要求补发防护津贴，否则部分矿坑将停工检修。",
        "options": [
            {"id": "a", "title": "批准安全补贴", "cost": 80, "temporary_stability": 8, "mod": {"key": "start_minerals", "val": 200, "battles": 1, "label": "下关开局额外 +200 晶体矿"}, "desc": "支出 80 军费，下场战斗稳定度 +8；下关开局额外获得 200 晶体矿。"},
            {"id": "b", "title": "下令治安部队督工", "cost": 0, "temporary_stability": -6, "credits": 45, "desc": "获得 +45 军费，未来两场战斗稳定度 -6。"},
        ],
    },
    {
        "id": "ev_unn_interview", "title": "UNN 战地新闻专访",
        "story": "多尼·弗米利恩申请连线前线指挥部制作特别节目，宣传部门提交了两套公关方案。",
        "options": [
            {"id": "a", "title": "直播皇家卫队校阅", "cost": 60, "require_rg": True, "temporary_stability": 12, "mod": {"key": "start_mandate", "val": 40, "battles": 1, "label": "下关初始天命皇权 +40"}, "desc": "（需已拥有皇家卫队）支出 60 军费，下场战斗稳定度 +12；下关初始天命皇权 +40。"},
            {"id": "b", "title": "播放冲锋队攻坚纪实", "cost": 30, "temporary_stability": 6, "mod": {"key": "start_mandate", "val": 25, "battles": 1, "label": "下关初始天命皇权 +25"}, "desc": "支出 30 军费，下场战斗稳定度 +6；下关初始天命皇权 +25。"},
            {"id": "c", "title": "出售商业插播时段", "cost": 0, "credits": 65, "temporary_stability": -4, "desc": "获得 +65 军费，未来两场战斗稳定度 -4。"},
        ],
    },
    {
        "id": "ev_kelmorian_arms", "title": "凯莫瑞安军火商竞标",
        "story": "凯莫瑞安联合体的一支民间货运船队停靠补给港，愿意低价转让整批制式步兵军械。",
        "options": [
            {"id": "a", "title": "整批收购军械箱", "cost": 95, "mod": {"key": "free_trooper_pod", "val": 4, "battles": 2, "label": "未来2关开局免费空投4名武装冲锋队"}, "desc": "支出 95 军费；未来 2 场战斗开局免费空投 4 名武装冲锋队。"},
            {"id": "b", "title": "加征港口过境税", "cost": 0, "credits": 85, "temporary_stability": -4, "desc": "获得 +85 军费，未来两场战斗稳定度 -4。"},
        ],
    },
    {
        "id": "ev_academy_graduates", "title": "奥古斯特格勒军校授衔",
        "story": "新一届皇家军校参谋班完成学业，人事局请示本批次军官的重点分配方向。",
        "options": [
            {"id": "a", "title": "充实皇家卫队后勤处", "cost": 0, "mod": {"key": "rg_upkeep_cut", "val": 40, "battles": 2, "label": "未来2关皇家卫队维护费降低 40%"}, "desc": "未来 2 场战斗中，皇家卫队每关维护费降低 40%。"},
            {"id": "b", "title": "下放常规作战师", "cost": 0, "mod": {"key": "regular_buff", "val": 15, "battles": 2, "label": "未来2关普通常规部队伤害与生命 +15%"}, "desc": "未来 2 场战斗中，普通常规部队伤害与最大生命值 +15%。"},
        ],
    },
    {
        "id": "ev_moebius_grant", "title": "莫比斯基金会专项报告",
        "story": "莫比斯研究小组提交了最新的战术评估草案，申请追加一笔行政经费以完善政策立法。",
        "options": [
            {"id": "a", "title": "划拨专项研究经费", "cost": 110, "grant_policy": True, "desc": "支出 110 军费，立即随机获得 1 张尚未拥有的政策卡。"},
            {"id": "b", "title": "搁置提案回收预算", "cost": 0, "credits": 50, "desc": "获得 +50 军费。"},
        ],
    },
    {
        "id": "ev_colony_tax_petition", "title": "外围殖民地税务请愿",
        "story": "玛·萨拉与阿格瑞亚的联合商会联名上书，请求暂时缓征本轮工业附加税以恢复设备运转。",
        "options": [
            {"id": "a", "title": "批准短期减税", "cost": 65, "temporary_stability": 11, "mod": {"key": "prod_boost", "val": 20, "battles": 1, "label": "下关全建筑生产与研发速度 +20%"}, "desc": "支出 65 军费，下场战斗稳定度 +11；下关全建筑生产与研发速度 +20%。"},
            {"id": "b", "title": "驳回并派遣税务官", "cost": 0, "credits": 100, "temporary_stability": -9, "desc": "获得 +100 军费，未来两场战斗稳定度 -9。"},
        ],
    },
    {
        "id": "ev_quartermaster_audit", "title": "军需总局账目稽核",
        "story": "审计官在核查前线转运站时查获一批未登记的备用建材与账外周转金。",
        "options": [
            {"id": "a", "title": "悉数收缴充入国库", "cost": 0, "credits": 115, "temporary_stability": -3, "desc": "获得 +115 军费，未来两场战斗稳定度 -3。"},
            {"id": "b", "title": "调拨前线加固防线", "cost": 0, "temporary_stability": 4, "mod": {"key": "start_bunker", "val": 2, "battles": 1, "label": "下关开局在主基地旁免费部署2座地堡"}, "desc": "下场战斗稳定度 +4；下关开局在主基地旁免费部署 2 座地堡。"},
        ],
    },
    {
        "id": "ev_umojan_smugglers", "title": "尤摩扬边境走私船截获",
        "story": "海关巡逻艇在边境星域扣押了一艘伪装商船，舱内装满高纯度精炼瓦斯罐与精密仪表。",
        "options": [
            {"id": "a", "title": "移交前线星港使用", "cost": 0, "mod": {"key": "start_vespene", "val": 200, "battles": 1, "label": "下关开局额外 +200 高能瓦斯"}, "desc": "下关开局额外获得 +200 高能瓦斯。"},
            {"id": "b", "title": "公开拍卖罚没物资", "cost": 0, "credits": 90, "desc": "获得 +90 军费。"},
        ],
    },
    {
        "id": "ev_veteran_pensions_rally", "title": "伤残退伍兵抚恤请愿",
        "story": "大批在克哈战役中负伤的退伍士兵聚集在行政大厅外，要求兑现战时医疗抚恤承诺。",
        "options": [
            {"id": "a", "title": "全额兑付抚恤金", "cost": 85, "stability": 12, "desc": "支出 85 军费，基础稳定度 +12。"},
            {"id": "b", "title": "延期兑付并减免债务利息", "cost": 0, "temporary_stability": -6, "mod": {"key": "waive_interest", "val": 1, "battles": 1, "label": "下关结算免除赤字透支利息"}, "desc": "未来两场战斗稳定度 -6；下关结算时免除国库赤字透支利息。"},
        ],
    },
    {
        "id": "ev_isb_wiretap", "title": "帝国安全局反谍行动",
        "story": "安全局截获多段加密频段信号，怀疑殖民地内部存在反帝国地下联络站。",
        "options": [
            {"id": "a", "title": "批复精准侦缉预算", "cost": 70, "temporary_stability": 9, "desc": "支出 70 军费，下场战斗稳定度 +9。"},
            {"id": "b", "title": "实施大范围查抄", "cost": 0, "credits": 110, "temporary_stability": -10, "desc": "获得 +110 军费，未来两场战斗稳定度 -10。"},
        ],
    },
    {
        "id": "ev_tarsonis_salvage", "title": "塔桑尼斯废墟打捞队",
        "story": "民间拆船队从旧联邦轨道残骸中拆解出一批尚可运转的反应堆芯体，询问军方是否回购。",
        "options": [
            {"id": "a", "title": "军方溢价回购", "cost": 75, "mod": {"key": "start_minerals", "val": 300, "battles": 1, "label": "下关开局额外 +300 晶体矿"}, "desc": "支出 75 军费；下关开局额外获得 +300 晶体矿。"},
            {"id": "b", "title": "折算回收许可费", "cost": 0, "credits": 60, "temporary_stability": 2, "desc": "获得 +60 军费，下场战斗稳定度 +2。"},
        ],
    },
    {
        "id": "ev_korhal_parade", "title": "克哈胜利纪念日筹备",
        "story": "内政部提议在奥古斯特格勒举行小规模纪念检阅，以提振各殖民星系的民众信心。",
        "options": [
            {"id": "a", "title": "隆重举办检阅仪式", "cost": 90, "temporary_stability": 14, "desc": "支出 90 军费，下场战斗稳定度 +14。"},
            {"id": "b", "title": "一切从简节省军费", "cost": 0, "credits": 40, "temporary_stability": -2, "desc": "获得 +40 军费，未来两场战斗稳定度 -2。"},
        ],
    },
    {
        "id": "ev_armory_overtime", "title": "皇家兵工厂排产协调",
        "story": "重武器车间主任报告产线负荷接近极限，请求决定优先保障哪一类订单。",
        "options": [
            {"id": "a", "title": "优先保障前线备件", "cost": 50, "mod": {"key": "prod_boost", "val": 25, "battles": 1, "label": "下关全建筑生产速度 +25%"}, "desc": "支出 50 军费；下关所有建筑生产速度提高 25%。"},
            {"id": "b", "title": "承接外贸军火订单", "cost": 0, "credits": 80, "desc": "获得 +80 军费。"},
        ],
    },
    {
        "id": "ev_supply_convoy", "title": "外环补给船团护航",
        "story": "运输司令部报告海盗近期频繁袭扰补给航线，请示是否抽调护卫舰艇。",
        "options": [
            {"id": "a", "title": "增派护航编队", "cost": 55, "temporary_stability": 7, "grant_support": True, "desc": "支出 55 军费，下场战斗稳定度 +7，并随机获得 1 件支援消耗品。"},
            {"id": "b", "title": "令商船自行武装", "cost": 0, "temporary_stability": -5, "credits": 55, "desc": "获得 +55 军费，未来两场战斗稳定度 -5。"},
        ],
    },
    {
        "id": "ev_imperial_bank_credit", "title": "克哈中央银行授信评估",
        "story": "帝国财政委员会完成了季度军工偿付能力核算，可临时上调战区指挥部的透支授信。",
        "options": [
            {"id": "a", "title": "签署扩大授信备忘录", "cost": 0, "mod": {"key": "overdraft_bonus", "val": 250, "battles": 3, "label": "未来3关透支额度额外 +250"}, "desc": "未来 3 场战斗期间，国库透支额度上限额外增加 +250 军费。"},
            {"id": "b", "title": "提取现金贴息返还", "cost": 0, "credits": 70, "desc": "立即获得 +70 军费。"},
        ],
    },
    {
        "id": "ev_trooper_ration_upgrade", "title": "前线冲锋队伙食整顿",
        "story": "基层军士长联名反映合成口粮品质低劣，建议采购一批新鲜补给品改善士气。",
        "options": [
            {"id": "a", "title": "改善全军前线伙食", "cost": 60, "temporary_stability": 6, "mod": {"key": "free_trooper_pod", "val": 5, "battles": 1, "label": "下关开局免费空投5名武装冲锋队"}, "desc": "支出 60 军费，下场战斗稳定度 +6；下关开局免费空投 5 名武装冲锋队。"},
            {"id": "b", "title": "维持现有战时标准", "cost": 0, "temporary_stability": -3, "credits": 35, "desc": "获得 +35 军费，未来两场战斗稳定度 -3。"},
        ],
    },
    {
        "id": "ev_colonial_militia", "title": "殖民地自卫队收编",
        "story": "一支地方保安团撤退至我军防区，请求纳入帝国正规补给序列。",
        "options": [
            {"id": "a", "title": "发饷整编入伍", "cost": 70, "temporary_stability": 5, "mod": {"key": "start_minerals", "val": 250, "battles": 1, "label": "下关开局额外 +250 晶体矿"}, "desc": "支出 70 军费，下场战斗稳定度 +5；下关开局折算补充 +250 晶体矿。"},
            {"id": "b", "title": "遣散人员回收装备", "cost": 0, "credits": 75, "temporary_stability": -3, "desc": "获得 +75 军费，未来两场战斗稳定度 -3。"},
        ],
    },
    {
        "id": "ev_propaganda_airship", "title": "见证者广播中继站检修",
        "story": "通信兵团提议在近地轨道加装一组大功率广播转发器，以强化战区信号覆盖。",
        "options": [
            {"id": "a", "title": "加装轨道转发器", "cost": 50, "temporary_stability": 5, "mod": {"key": "start_mandate", "val": 50, "battles": 2, "label": "未来2关初始天命皇权 +50"}, "desc": "支出 50 军费，下场战斗稳定度 +5；未来 2 场战斗初始天命皇权 +50。"},
            {"id": "b", "title": "留用备用发射管", "cost": 0, "credits": 50, "desc": "获得 +50 军费。"},
        ],
    },
)

def enabled(ctx: Any) -> bool:
    cfg = getattr(ctx, "slay_config", {}) or {}
    return bool(
        cfg.get("commander_mode")
        and cfg.get("commander_id") == "mengsk"
        and cfg.get("game_mode") in ("adventure", "expedition")
    )

def state(s: Any, ctx: Any) -> dict[str, Any]:
    d = records(s, ctx).setdefault("mengsk_statecraft", {})
    if not d.get("initialized"):
        d.setdefault("sliders", {"royal": 5, "trooper": 5, "security": 5, "tax": 5})
        d.setdefault("stability", 50)
        d.setdefault("government", "act1_junta")
        d.setdefault("gov_chosen", {"1": "act1_junta"})
        d.setdefault("pending_gov_acts", [])
        if enabled(ctx) and "owned_policies" not in d:
            if developer_shop_enabled(ctx):
                d["owned_policies"] = list(POLICIES)
            else:
                common = sorted(pid for pid, policy in POLICIES.items() if policy["quality"] == 1)
                rng = random.Random(f"{ctx.slay_config.get('run_seed')}:mengsk_starting_policies")
                d["owned_policies"] = rng.sample(common, 4)
        d.setdefault("owned_policies", [])
        d.setdefault("slotted", [None, None, None])
        d.setdefault("policy_drafts_count", 0)
        d.setdefault("pending_policy_drafts", [])
        d.setdefault("event_floors_seen", 0)
        d.setdefault("pending_events", [])
        d.setdefault("recent_events", [])
        d.setdefault("active_modifiers", [])
        d.setdefault("settled_battles", [])
        d.setdefault("mission_locks", {})
        d.setdefault("history", [])
        d["initialized"] = True
    # Ensure slotted list length always matches current government slots
    gov = GOVERNMENTS.get(d.get("government", "act1_junta"), GOVERNMENTS["act1_junta"])
    slots = gov["slots"]
    slotted = list(d.get("slotted") or [])
    if len(slotted) < len(slots):
        slotted.extend([None] * (len(slots) - len(slotted)))
    elif len(slotted) > len(slots):
        slotted = slotted[: len(slots)]
    # Sanitize any invalid or unowned policy IDs
    owned_set = set(d.get("owned_policies") or ())
    seen_slotted = set()
    topbar_count = 0
    for idx, pid in enumerate(slotted):
        if not pid or pid not in POLICIES or pid not in owned_set or pid in seen_slotted:
            slotted[idx] = None
        elif not slot_accepts(slots[idx], pid):
            slotted[idx] = None
        elif POLICIES[pid]["slot"] == "topbar" and topbar_count == 4:
            slotted[idx] = None
        else:
            seen_slotted.add(pid)
            if POLICIES[pid]["slot"] == "topbar":
                topbar_count += 1
    d["slotted"] = slotted
    return d

def slot_accepts(slot_type: str, policy_id: str) -> bool:
    spec = POLICIES.get(policy_id)
    if not spec:
        return False
    p_slot = spec["slot"]
    if slot_type == "wildcard":
        return True
    if slot_type == "military":
        return p_slot in ("military", "topbar")
    return p_slot == slot_type

def active_policies(s: Any, ctx: Any, mid: int | None = None) -> list[str]:
    if not enabled(ctx):
        return []
    d = state(s, ctx)
    if mid is not None:
        locked = d.get("mission_locks", {}).get(str(mid))
        if locked and "policies" in locked:
            return [p for p in locked["policies"] if p in POLICIES]
    return [p for p in d.get("slotted", ()) if p and p in POLICIES]

def has_policy(s: Any, ctx: Any, policy_id: str, mid: int | None = None) -> bool:
    return policy_id in active_policies(s, ctx, mid)

def current_government(s: Any, ctx: Any, mid: int | None = None) -> dict[str, Any]:
    d = state(s, ctx)
    if mid is not None:
        locked = d.get("mission_locks", {}).get(str(mid))
        if locked and locked.get("government") in GOVERNMENTS:
            return GOVERNMENTS[locked["government"]]
    gid = d.get("government", "act1_junta")
    return GOVERNMENTS.get(gid, GOVERNMENTS["act1_junta"])

def owned_royal_guards(s: Any, ctx: Any) -> list[tuple[str, str, str]]:
    """Return sorted list of (item_key, sc2_unit_link, zh_name) for currently owned Royal Guards."""
    if not enabled(ctx) or not s.state_ready(ctx):
        return []
    from slay_run_options import disabled_items
    disabled = set(disabled_items(s, ctx))
    counts = s._logic_owned_item_counts(ctx)
    result = []
    for item_key, (unit_link, zh_name, _en) in ROYAL_GUARD_MAP.items():
        if item_key in disabled:
            continue
        if counts.get(item_key, 0) > 0 or s.purchased_count(ctx, item_key) > 0:
            result.append((item_key, unit_link, zh_name))
    return result

def owned_trooper_weapons(s: Any, ctx: Any) -> tuple[int, list[str]]:
    """Return (6-bit weapon mask, list of zh weapon names) owned by the player."""
    if not enabled(ctx) or not s.state_ready(ctx):
        return 0, []
    from slay_run_options import disabled_items
    disabled = set(disabled_items(s, ctx))
    counts = s._logic_owned_item_counts(ctx)
    mask = 0
    names = []
    for item_key, bit, _unit_link, zh_name in TROOPER_WEAPONS:
        if item_key not in disabled and (counts.get(item_key, 0) > 0 or s.purchased_count(ctx, item_key) > 0):
            mask |= (1 << bit)
            names.append(zh_name)
    return mask, names

def modifier_total(s: Any, ctx: Any, key: str) -> int:
    if not enabled(ctx):
        return 0
    d = state(s, ctx)
    return sum(int(m.get("val", 0)) for m in d.get("active_modifiers", ()) if m.get("key") == key and int(m.get("battles", 0)) > 0)

def overdraft_limit(s: Any, ctx: Any, *, exclude_policy: str | None = None, gov_override: str | None = None) -> int:
    """Bounded positive overdraft limit (so wallet floor = -overdraft_limit)."""
    iou = 300 if __import__("slay_relic_expansion").owned(s, ctx, "iou_note") else 0
    if not enabled(ctx):
        return iou
    d = state(s, ctx)
    limit = 300 + iou  # Mengsk base Imperial credit line = 300
    gid = gov_override or d.get("government", "act1_junta")
    if gid == "act2_industrial":
        limit += 150
    elif gid == "act4_industrial":
        limit += 200
    slotted = [p for p in d.get("slotted", ()) if p and p != exclude_policy]
    if "econ_war_bonds" in slotted:
        limit += 500
    limit += modifier_total(s, ctx, "overdraft_bonus")
    return max(0, limit)

def credit_floor(s: Any, ctx: Any) -> int:
    """Minimum allowed wallet balance (<= 0). Matches iou_note bounded overdraft semantics."""
    return -overdraft_limit(s, ctx)

def spending_power(s: Any, ctx: Any) -> int:
    return max(0, s.credits(ctx) - credit_floor(s, ctx))

def insufficient_funds(price: int, available: int) -> str:
    return lang(f"Need {price} credits; only {available} available.",
                f"军费不足。需要 {price} 军费，当前可用 {available} 军费。")

def royal_permission_price(s: Any, ctx: Any) -> int:
    if enabled(ctx) and current_government(s, ctx)["id"] == "act2_royal":
        return 350
    return 500

def deficit_penalty_preview(s: Any, ctx: Any, wallet: int | None = None) -> dict[str, Any]:
    """Compute per-battle deficit interest, stability penalty, and prod penalty for negative credits."""
    if not enabled(ctx):
        return {"tier": 0, "label": "收支正常", "interest": 0, "stability": 0, "prod_pct": 0}
    bal = s.credits(ctx) if wallet is None else int(wallet)
    if bal >= 0:
        return {"tier": 0, "label": "国库盈余（无赤字）", "interest": 0, "stability": 0, "prod_pct": 0}
    if has_policy(s, ctx, "econ_war_bonds") and bal >= -500:
        return {"tier": 0, "label": "战争公债免息区间", "interest": 0, "stability": 0, "prod_pct": 0}
    waive = modifier_total(s, ctx, "waive_interest") > 0
    debt = abs(bal)
    if bal >= -299:
        interest = 0 if waive else min(40, max(1, math.ceil(debt * 0.10)))
        return {"tier": 1, "label": "轻度赤字", "interest": interest, "stability": -2, "prod_pct": 0}
    if bal >= -599:
        interest = 0 if waive else min(90, max(1, math.ceil(debt * 0.15)))
        return {"tier": 2, "label": "中度赤字", "interest": interest, "stability": -5, "prod_pct": -10}
    interest = 0 if waive else min(150, max(1, math.ceil(debt * 0.20)))
    return {"tier": 3, "label": "重度债务违约", "interest": interest, "stability": -10, "prod_pct": -20}

def effective_stability(d: dict[str, Any]) -> int:
    temporary = sum(int(m["val"]) for m in d.get("active_modifiers", ())
                    if m.get("key") == "event_stability" and m.get("battles", 0) > 0)
    minimum = 55 if d.get("government") == "act3_isb" else 0
    return max(minimum, min(100, int(d.get("stability", 50)) + temporary))

def compute_fiscal_breakdown(s: Any, ctx: Any, sliders_override: dict[str, int] | None = None, *, mid: int | None = None) -> dict[str, Any]:
    """Calculate exact per-mission credit & stability breakdown for the 4 nine-tier sliders."""
    d = state(s, ctx)
    sl = dict(d.get("sliders", {"royal": 5, "trooper": 5, "security": 5, "tax": 5}))
    if sliders_override:
        sl.update(sliders_override)
    for k in ("royal", "trooper", "security", "tax"):
        sl[k] = max(1, min(9, int(sl.get(k, 5))))
    gov = current_government(s, ctx)
    gid = gov["id"]
    pols = set(active_policies(s, ctx))
    rgs = owned_royal_guards(s, ctx)
    rg_count = len(rgs)
    # 1. Royal Guard Budget (0 if rg_count == 0!)
    r_lvl = sl["royal"]
    if rg_count == 0:
        rg_delta = 0
        rg_active = False
    else:
        rg_active = True
        raw_rg = ROYAL_RATES[r_lvl - 1] * rg_count
        if raw_rg < 0:
            mult = 1.0
            if gid == "act2_royal":
                mult *= 0.75
            elif gid == "act3_command":
                mult *= 0.80
            if "econ_royal_logistics" in pols:
                mult *= 0.65
            ev_cut = modifier_total(s, ctx, "rg_upkeep_cut")
            if ev_cut > 0:
                mult *= max(0.25, 1.0 - ev_cut / 100.0)
            rg_delta = -int(round(abs(raw_rg) * max(0.25, mult)))
        else:
            rg_delta = raw_rg
    # 2. Trooper Budget
    t_lvl = sl["trooper"]
    from slay_legendary_research import ROWS, parents
    from slay_run_options import disabled_items
    disabled = set(disabled_items(s, ctx))
    counts = s._logic_owned_item_counts(ctx)
    weapons = {name for name, _, _, _ in TROOPER_WEAPONS}
    tech_count = 0
    for name, quantity in counts.items():
        if quantity <= 0 or name in disabled or s._is_stackable_progressive_item(name):
            continue
        if name in weapons or "Dominion Trooper" in (
            parents(s, name) if name in ROWS else s._unit_specific_parent_names(name)
        ):
            tech_count += 1
    tr_delta = round(TROOPER_RATES[t_lvl - 1] * (100 + 10 * tech_count) / 100)
    # 3. Security Budget & Stability
    s_lvl = sl["security"]
    from slay_balance import unit
    from slay_commanders import MENGSK_UNITS, MENGSK_STRUCTURES
    roster = {name for name, count in counts.items()
              if count > 0 and (name in MENGSK_UNITS or unit(s, name))}
    roster.difference_update(ROYAL_GUARD_MAP, MENGSK_STRUCTURES, s.DEFENSIVE_STRUCTURE_ITEMS, disabled)
    security_percent = 100 + 10 * len(roster)
    raw_sec = SECURITY_RATES[s_lvl - 1]
    if raw_sec < 0:
        sec_mult = security_percent / 100
        if gid == "act1_junta":
            sec_mult *= 0.80
        if "sta_neighborhood_watch" in pols:
            sec_mult *= 0.75
        sec_delta = -int(round(abs(raw_sec) * sec_mult))
    else:
        sec_delta = raw_sec
    if mid is None:
        frontier = s.current_frontier(ctx)
        if frontier:
            mid = frontier[0]
        else:
            path = s.chosen_path(ctx)
            mid = path[-1] if path else None
    act = int((s.node(ctx, mid) or {}).get("act") or 1) if mid is not None else 1
    sec_stab = SECURITY_STABILITY[s_lvl - 1] - 5 * (min(3, max(1, act)) - 1)
    # 4. Taxation Level & Stability
    x_lvl = sl["tax"]
    victories = len(d.get("settled_battles", ()))
    tax_percent = 100 + 5 * victories
    raw_tax = round(TAX_RATES[x_lvl - 1] * tax_percent / 100)
    if raw_tax < 0:
        if "econ_tax_rebate_fund" in pols:
            tax_delta = 0
        elif gid == "act2_industrial":
            tax_delta = -int(round(abs(raw_tax) * 0.50))
        else:
            tax_delta = raw_tax
    elif raw_tax > 0:
        tax_mult = 1.0
        if gid == "act2_industrial":
            tax_mult += 0.25
        if "econ_excess_profits_tax" in pols:
            tax_mult += 0.35
        tax_delta = int(round(raw_tax * tax_mult))
    else:
        tax_delta = 0
    raw_tax_stab = TAX_STABILITY[x_lvl - 1]
    if raw_tax_stab < 0 and "sta_wartime_tax_exemption" in pols:
        tax_stab = 0
    else:
        tax_stab = raw_tax_stab
    # 5. Government & Policy flat per-battle credits and stability
    gov_credits = 35 if gid == "act1_junta" else 0
    pol_credits = 0
    pol_stab = 0
    if "sta_neighborhood_watch" in pols:
        pol_stab += 5
    if "sta_veteran_pensions" in pols:
        pol_stab += min(8, rg_count)
    if gid == "act3_isb":
        pol_stab += 8
    if "wild_joint_cabinet" in pols:
        econ_cnt = sum(1 for p in pols if POLICIES[p]["slot"] == "economic")
        sta_cnt = sum(1 for p in pols if POLICIES[p]["slot"] == "statecraft")
        pol_credits += 20 * econ_cnt
        pol_stab += 2 * sta_cnt
    deficit = deficit_penalty_preview(s, ctx)
    net_credits = rg_delta + tr_delta + sec_delta + tax_delta + gov_credits + pol_credits - deficit["interest"]
    net_stability = sec_stab + tax_stab + pol_stab + deficit["stability"]
    return {
        "sliders": sl,
        "rg_count": rg_count,
        "rg_active": rg_active,
        "rg_delta": rg_delta,
        "tr_delta": tr_delta,
        "trooper_tech_count": tech_count,
        "roster_count": len(roster),
        "security_percent": security_percent,
        "tax_percent": tax_percent,
        "sec_delta": sec_delta,
        "tax_delta": tax_delta,
        "gov_credits": gov_credits,
        "pol_credits": pol_credits,
        "deficit": deficit,
        "net_credits": net_credits,
        "sec_stab": sec_stab,
        "tax_stab": tax_stab,
        "pol_stab": pol_stab,
        "net_stability": net_stability,
    }

def stability_band(stab: int) -> dict[str, Any]:
    stab = max(0, min(100, int(stab)))
    if stab >= 85:
        return {
            "code": 4, "name": "高度拥戴", "color": "6BE39B",
            "summary": "开局随机获得 2 项民间支援增益；局内每 90 秒空投 5 名不可操控的持枪志愿冲锋队，自主进攻；天命皇权每秒额外恢复 +0.6。",
            "people_buffs": 2, "drop_interval": 90, "drop_count": 5, "penalty_mutators": 0, "rebel_interval": 0,
        }
    if stab >= 65:
        return {
            "code": 3, "name": "秩序稳固", "color": "9BE580",
            "summary": "开局随机获得 1 项民间支援增益；局内每 135 秒空投 3 名不可操控的持枪志愿冲锋队，自主进攻；天命皇权每秒额外恢复 +0.3。",
            "people_buffs": 1, "drop_interval": 135, "drop_count": 3, "penalty_mutators": 0, "rebel_interval": 0,
        }
    if stab >= 40:
        return {
            "code": 2, "name": "社会平稳", "color": "98CAE4",
            "summary": "帝国社会秩序正常，无额外民间空投或动乱惩罚。",
            "people_buffs": 0, "drop_interval": 0, "drop_count": 0, "penalty_mutators": 0, "rebel_interval": 0,
        }
    if stab >= 20:
        return {
            "code": 1, "name": "治安恶化", "color": "F2B366",
            "summary": "本关额外附加 1 个无赏金惩罚突变因子；局内每 160 秒在基地周边刷出反叛骚乱武装。",
            "people_buffs": 0, "drop_interval": 0, "drop_count": 0, "penalty_mutators": 1, "rebel_interval": 160,
        }
    return {
        "code": 0, "name": "严重动乱", "color": "F26B6B",
        "summary": "本关额外附加 2 个无赏金惩罚突变因子；局内每 95 秒刷出大规模反叛武装袭击基地；SCV 作业减速 20%。",
        "people_buffs": 0, "drop_interval": 0, "drop_count": 0, "penalty_mutators": 2, "rebel_interval": 95,
    }

def set_slider(s: Any, ctx: Any, key: str, level: int) -> tuple[bool, str]:
    if not enabled(ctx):
        return False, "当前指挥官未启用帝国财政系统。"
    if key not in ("royal", "trooper", "security", "tax"):
        return False, "未知的财政预算条目。"
    level = max(1, min(9, int(level)))
    d = state(s, ctx)
    old_sliders = dict(d["sliders"])
    if key == "royal" and len(owned_royal_guards(s, ctx)) == 0:
        return False, "当前尚未解锁任何皇家卫队编制，皇家卫队预算暂不生效。"
    if old_sliders.get(key) == level:
        return True, ""
    old_calc = compute_fiscal_breakdown(s, ctx, old_sliders)
    new_sliders = dict(old_sliders, **{key: level})
    new_calc = compute_fiscal_breakdown(s, ctx, new_sliders)
    # Bounded overdraft check: disallow worsening net fiscal expenditure past credit_floor
    floor = credit_floor(s, ctx)
    wallet = s.credits(ctx)
    budget_field = {"royal": "rg_delta", "trooper": "tr_delta", "security": "sec_delta", "tax": "tax_delta"}[key]
    if (new_calc[budget_field] <= 0 and new_calc["net_credits"] < old_calc["net_credits"]
            and wallet + new_calc["net_credits"] < floor):
        return False, f"预计单关财政净收支（{new_calc['net_credits']:+d}）将超出国库透支底线（{floor} 军费），请先提高税率或缩减其他预算。"
    transaction(s, ctx, lambda: d["sliders"].__setitem__(key, level))
    return True, ""

def slot_policy(s: Any, ctx: Any, slot_index: int, policy_id: str | None) -> tuple[bool, str]:
    if not enabled(ctx):
        return False, "当前指挥官未启用帝国政策系统。"
    d = state(s, ctx)
    gov = current_government(s, ctx)
    slots = gov["slots"]
    if not (0 <= slot_index < len(slots)):
        return False, "政策槽位索引无效。"
    current_pid = d["slotted"][slot_index]
    if not policy_id:
        if not current_pid:
            return True, ""
        # Prevent unslotting econ_war_bonds if wallet is deeper in debt than floor without it
        if current_pid == "econ_war_bonds":
            new_floor = -overdraft_limit(s, ctx, exclude_policy="econ_war_bonds")
            if s.credits(ctx) < new_floor:
                return False, f"当前军费（{s.credits(ctx)}）低于卸下战争公债后的透支底线（{new_floor}），请先偿还部分赤字。"
        def _clear():
            d["slotted"][slot_index] = None
        transaction(s, ctx, _clear)
        return True, ""
    if policy_id not in POLICIES or policy_id not in d.get("owned_policies", ()):
        return False, "尚未拥有该政策卡。"
    if not slot_accepts(slots[slot_index], policy_id):
        return False, f"该政策卡无法插入【{SLOT_LABELS[slots[slot_index]][0]}】。"
    # Prevent unslotting econ_war_bonds via overwrite if in deep debt
    if current_pid == "econ_war_bonds" and policy_id != "econ_war_bonds":
        new_floor = -overdraft_limit(s, ctx, exclude_policy="econ_war_bonds")
        if s.credits(ctx) < new_floor:
            return False, f"当前军费（{s.credits(ctx)}）低于替换战争公债后的透支底线（{new_floor}）。"
    # At most 4 Top-Bar Support cards can be slotted at once
    if POLICIES[policy_id]["slot"] == "topbar":
        other_topbar = sum(
            1 for idx, p in enumerate(d["slotted"])
            if idx != slot_index and p and p != policy_id and POLICIES.get(p, {}).get("slot") == "topbar"
        )
        if other_topbar >= 4:
            return False, "顶部面板同时最多装载 4 项额外支援政策。"
    def _equip():
        for idx, p in enumerate(d["slotted"]):
            if p == policy_id:
                d["slotted"][idx] = None
        d["slotted"][slot_index] = policy_id
    transaction(s, ctx, _equip)
    return True, ""

def _completed_floor_count(s: Any, ctx: Any) -> int:
    """Count completed route floors (excluding opening Act 1 gift at layer 0)."""
    if s.endless_mode(ctx):
        return len(s.state(ctx).get("endless", {}).get("history", ()))
    completed = set(s.completed_mission_ids(ctx))
    completed.update(int(mid) for mid in s.state(ctx).get("rooms", {}).get("completed", ()) if str(mid).isdigit())
    path = [mid for mid in s.chosen_path(ctx) if mid in completed]
    floors = set()
    for mid in path:
        node = s.node(ctx, mid) or {}
        layer = int(node.get("layer", 0))
        if layer == 0 and node.get("room_type") == "gift" and int(node.get("act", 1)) == 1:
            continue
        floors.add((int(node.get("act") or 1), layer) if layer > 0 else f"m:{mid}")
    return len(floors)

def _roll_policy_draft(s: Any, ctx: Any, draft_index: int, retained=()) -> list[str]:
    d = state(s, ctx)
    owned = set(d.get("owned_policies", ()))
    queued = {p for row in d.get("pending_policy_drafts", ()) for p in row.get("cards", ())}
    remaining = [pid for pid in POLICIES if pid not in owned and pid not in retained]
    rng = random.Random(f"{ctx.slay_config.get('run_seed')}:mengsk_policy_draft:{draft_index}")
    # Quality weights: Common 38%, Uncommon 32%, Rare 20%, Epic 10% (Epic rises slightly later)
    epic_w = min(22, 8 + draft_index * 1)
    weights_by_q = {1: 38, 2: 32, 3: 22, 4: epic_w}
    picked = list(retained)
    pool = [pid for pid in remaining if pid not in queued]
    while len(picked) < 4:
        if not pool:
            pool = [pid for pid in remaining if pid not in picked]
        if not pool:
            break
        by_q: dict[int, list[str]] = {}
        for pid in pool:
            by_q.setdefault(POLICIES[pid]["quality"], []).append(pid)
        q_choices = sorted(by_q.keys())
        q_weights = [weights_by_q.get(q, 10) for q in q_choices]
        chosen_q = rng.choices(q_choices, weights=q_weights, k=1)[0]
        card = rng.choice(by_q[chosen_q])
        picked.append(card)
        pool.remove(card)
    return picked

def _repair_policy_drafts(s: Any, ctx: Any, d: dict[str, Any]) -> bool:
    changed = False
    owned = set(d["owned_policies"])
    for draft in d["pending_policy_drafts"][:]:
        cards = draft.get("cards", [])
        retained = list(dict.fromkeys(pid for pid in cards if pid in POLICIES and pid not in owned))
        if retained and retained == cards:
            continue
        draft["cards"] = _roll_policy_draft(s, ctx, draft["index"], retained)
        if not draft["cards"]:
            d["pending_policy_drafts"].remove(draft)
        changed = True
    return changed

def _roll_floor_event(s: Any, ctx: Any, floor_num: int) -> dict[str, Any]:
    d = state(s, ctx)
    recent = set((d.get("recent_events") or [])[-8:])
    rng = random.Random(f"{ctx.slay_config.get('run_seed')}:mengsk_floor_ev:{floor_num}")
    candidates = [ev for ev in FLOOR_EVENTS if ev["id"] not in recent] or list(FLOOR_EVENTS)
    chosen = rng.choice(candidates)
    recent_list = list(d.get("recent_events") or []) + [chosen["id"]]
    d["recent_events"] = recent_list[-12:]
    return {"floor": floor_num, "event_id": chosen["id"]}

def sync_progression(s: Any, ctx: Any, *, persist: bool = True) -> bool:
    """Detect completed Act 2/3/4 gifts, 3-floor policy drafts, per-floor events, and battle fiscal settlements."""
    if not enabled(ctx) or not s.state_ready(ctx):
        return False
    if getattr(ctx, "_mengsk_statecraft_syncing", False):
        return False
    ctx._mengsk_statecraft_syncing = True
    try:
        d = state(s, ctx)
        changed = _repair_policy_drafts(s, ctx, d)
        # 1. Check Act 2 / 3 / 4 completed initial gift -> queue 3-choice advanced government
        completed_ids = set(s.completed_mission_ids(ctx))
        room_completed = set(str(x) for x in s.state(ctx).get("rooms", {}).get("completed", ()))
        for mid, node in (s.nodes(ctx) or {}).items():
            act = int(node.get("act") or 0)
            if act in (2, 3, 4) and node.get("room_type") == "gift":
                if int(mid) in completed_ids or str(mid) in room_completed:
                    if str(act) not in d["gov_chosen"] and act not in d["pending_gov_acts"]:
                        d["pending_gov_acts"].append(act)
                        d["pending_gov_acts"].sort()
                        changed = True
        # 2. Check completed floor count -> per-floor random event + every-3-floors policy card 4-pick
        floors_done = _completed_floor_count(s, ctx)
        seen_ev = int(d.get("event_floors_seen", 0))
        while seen_ev < floors_done:
            seen_ev += 1
            d["pending_events"].append(_roll_floor_event(s, ctx, seen_ev))
            changed = True
        d["event_floors_seen"] = seen_ev
        target_drafts = floors_done // 3
        given_drafts = int(d.get("policy_drafts_count", 0))
        while given_drafts < target_drafts:
            given_drafts += 1
            cards = _roll_policy_draft(s, ctx, given_drafts)
            if cards:
                d["pending_policy_drafts"].append({"index": given_drafts, "floor": given_drafts * 3, "cards": cards})
            changed = True
        d["policy_drafts_count"] = given_drafts
        # 3. Settle newly completed battles (fiscal net delta, rolling appropriations, rebel bounties, stability, modifiers)
        from slay_battle_supplies import completed_battles
        settled = d.setdefault("settled_battles", [])
        settled_ids = {str(mid) for mid in settled}
        for mid in completed_battles(s, ctx):
            if str(mid) in settled_ids:
                continue
            changed = True
            cfg = build_mission_config(s, ctx, mid)
            net_c = int(cfg.get("net_credits", 0))
            net_s = int(cfg.get("net_stability", 0))
            pols = set(cfg.get("policies", ()))
            cur_bal = s.credits(ctx)
            if "econ_rolling_appropriations" in pols and cur_bal > 0:
                net_c += min(180, cur_bal * 12 // 100)
            if "sta_counter_insurgency" in pols:
                net_c += 80
            # A government change may shrink the line. Never forgive existing debt.
            floor = min(credit_floor(s, ctx), cur_bal)
            post_bal = cur_bal + net_c
            credit_delta = net_c
            default_note = ""
            if post_bal < floor:
                shortfall = floor - post_bal
                credit_delta += shortfall
                stab_hit = max(3, (shortfall // 25) * 3)
                net_s -= stab_hit
                default_note = f"（超出透支底线，违约扣减稳定度 {stab_hit} 并重置超支预算）"
            old_stab = int(d.get("stability", 50))
            new_stab = max(0, min(100, old_stab + net_s))
            if cfg.get("government") == "act3_isb":
                new_stab = max(55, new_stab)
            # Decrement temporary battle modifiers
            remaining_mods = []
            for mod in d.get("active_modifiers", ()):
                left = int(mod.get("battles", 0)) - 1
                if left > 0:
                    updated = dict(mod, battles=left)
                    remaining_mods.append(updated)
            rooms = s.state(ctx).setdefault("rooms", {})
            rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + credit_delta
            if default_note:
                for sk in ("royal", "trooper", "security"):
                    d["sliders"][sk] = min(5, d["sliders"].get(sk, 5))
                d["sliders"]["tax"] = max(5, d["sliders"].get("tax", 5))
            d["stability"] = new_stab
            d["active_modifiers"] = remaining_mods
            settled.append(mid)
            settled_ids.add(str(mid))
            d.setdefault("history", [])[:0] = [
                f"战后财政结算：军费 {credit_delta:+d}｜基础稳定度 {old_stab} → {new_stab} ({net_s:+d}){default_note}"
            ]
            d["history"] = d["history"][:15]
        if changed and persist:
            s._persist_state(ctx)
        return changed
    finally:
        ctx._mengsk_statecraft_syncing = False

def resolve_government_choice(s: Any, ctx: Any, act: int, gov_id: str) -> bool:
    if not enabled(ctx):
        return False
    d = state(s, ctx)
    if act not in d.get("pending_gov_acts", ()) or gov_id not in GOVERNMENTS or GOVERNMENTS[gov_id]["act"] != act:
        return False
    def _apply():
        old_slotted = [p for p in d.get("slotted", ()) if p]
        # Re-fitting must respect the same debt guard as manually removing a bond.
        if ("econ_war_bonds" in old_slotted and
                s.credits(ctx) < -overdraft_limit(s, ctx, exclude_policy="econ_war_bonds", gov_override=gov_id)):
            old_slotted.remove("econ_war_bonds")
            old_slotted.insert(0, "econ_war_bonds")
        d["pending_gov_acts"] = [a for a in d["pending_gov_acts"] if a != act]
        d["gov_chosen"][str(act)] = gov_id
        d["government"] = gov_id
        new_slots = GOVERNMENTS[gov_id]["slots"]
        new_slotted: list[str | None] = [None] * len(new_slots)
        # Re-fit previously slotted cards into matching slots first, then wildcard slots
        unplaced = []
        for pid in old_slotted:
            placed = False
            for idx, st in enumerate(new_slots):
                if new_slotted[idx] is None and st != "wildcard" and slot_accepts(st, pid):
                    new_slotted[idx] = pid
                    placed = True
                    break
            if not placed:
                unplaced.append(pid)
        for pid in unplaced:
            for idx, st in enumerate(new_slots):
                if new_slotted[idx] is None and slot_accepts(st, pid):
                    new_slotted[idx] = pid
                    break
        d["slotted"] = new_slotted
        if gov_id == "act3_isb" and int(d.get("stability", 50)) < 55:
            d["stability"] = 55
        d.setdefault("history", [])[:0] = [f"确立第 {act} 阶层政体：{GOVERNMENTS[gov_id]['zh']}"]
        d["history"] = d["history"][:15]
        return True
    return bool(transaction(s, ctx, _apply))

def resolve_policy_draft(s: Any, ctx: Any, draft_index: int, policy_id: str | None) -> bool:
    if not enabled(ctx):
        return False
    d = state(s, ctx)
    pending = d.get("pending_policy_drafts", [])
    target = next((row for row in pending if int(row.get("index", -1)) == int(draft_index)), None)
    if not target:
        return False
    if policy_id is not None and (policy_id not in POLICIES or policy_id in d["owned_policies"]
                                  or policy_id not in target.get("cards", ())):
        return False
    def _apply():
        d["pending_policy_drafts"] = [row for row in d["pending_policy_drafts"] if int(row.get("index", -1)) != int(draft_index)]
        if policy_id and policy_id not in d["owned_policies"]:
            d["owned_policies"].append(policy_id)
            # Auto-slot if there is an empty compatible slot for immediate convenience!
            slots = current_government(s, ctx)["slots"]
            placed = False
            if POLICIES[policy_id]["slot"] != "topbar" or sum(
                1 for p in d["slotted"] if p and POLICIES.get(p, {}).get("slot") == "topbar"
            ) < 4:
                for idx, st in enumerate(slots):
                    if d["slotted"][idx] is None and st != "wildcard" and slot_accepts(st, policy_id):
                        d["slotted"][idx] = policy_id
                        placed = True
                        break
                if not placed:
                    for idx, st in enumerate(slots):
                        if d["slotted"][idx] is None and slot_accepts(st, policy_id):
                            d["slotted"][idx] = policy_id
                            break
            d.setdefault("history", [])[:0] = [f"颁布政策法案：{POLICIES[policy_id]['zh']}"]
            d["history"] = d["history"][:15]
        return True
    return bool(transaction(s, ctx, _apply))

def floor_event_option_available(s: Any, ctx: Any, opt: dict[str, Any]) -> tuple[bool, str]:
    if opt.get("require_rg") and len(owned_royal_guards(s, ctx)) == 0:
        return False, "尚未拥有皇家卫队编制"
    cost = int(opt.get("cost", 0))
    if cost > 0 and (s.credits(ctx) - cost < credit_floor(s, ctx)):
        return False, f"超出透支额度（底线 {credit_floor(s, ctx)}）"
    return True, ""

def resolve_floor_event(s: Any, ctx: Any, floor_num: int, opt_id: str) -> bool:
    if not enabled(ctx):
        return False
    d = state(s, ctx)
    pending = d.get("pending_events", [])
    row = next((r for r in pending if int(r.get("floor", -1)) == int(floor_num)), None)
    if not row:
        return False
    ev = next((e for e in FLOOR_EVENTS if e["id"] == row.get("event_id")), None)
    if not ev:
        return False
    opt = next((o for o in ev["options"] if o["id"] == opt_id), None)
    if not opt:
        return False
    ok, _ = floor_event_option_available(s, ctx, opt)
    if not ok:
        return False
    def _apply():
        d["pending_events"] = [r for r in d["pending_events"] if int(r.get("floor", -1)) != int(floor_num)]
        rooms = s.state(ctx).setdefault("rooms", {})
        cost = int(opt.get("cost", 0))
        gain = int(opt.get("credits", 0))
        if cost > 0:
            rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) - cost
        if gain != 0:
            rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + gain
        stab_delta = int(opt.get("stability", 0))
        old_s = int(d.get("stability", 50))
        new_s = max(0, min(100, old_s + stab_delta))
        if current_government(s, ctx)["id"] == "act3_isb":
            new_s = max(55, new_s)
        d["stability"] = new_s
        bonus = int(opt.get("temporary_stability", 0))
        if bonus < 0 and has_policy(s, ctx, "sta_press_control"):
            bonus = -(abs(bonus) // 2)
        if bonus:
            d.setdefault("active_modifiers", []).append({
                "key": "event_stability", "val": bonus, "battles": 2 if bonus < 0 else 1, "source": opt["title"], "label": f"稳定度 {bonus:+d}"
            })
        if opt.get("mod"):
            d.setdefault("active_modifiers", []).append(dict(opt["mod"], source=opt["title"]))
        extra_note = ""
        if opt.get("grant_policy"):
            unowned = [pid for pid in POLICIES if pid not in d.get("owned_policies", ())]
            if unowned:
                rng = random.Random(f"{ctx.slay_config.get('run_seed')}:ev_pol:{floor_num}")
                pick = rng.choice(unowned)
                d["owned_policies"].append(pick)
                extra_note = f"，获得政策卡《{POLICIES[pick]['zh']}》"
            else:
                rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + 150
                extra_note = "（政策已集齐，折算 +150 军费）"
        if opt.get("grant_support"):
            from slay_adventure_gear import available_catalog, add_gear
            pool = sorted(p for p in available_catalog(ctx, "potion") if p not in ("combat_20", "combat_21"))
            if pool:
                rng = random.Random(f"{ctx.slay_config.get('run_seed')}:ev_sup:{floor_num}")
                eff = rng.choice(pool)
                if not add_gear(s, ctx, "potion::" + eff):
                    records(s, ctx).setdefault("battle_supplies", {"claimed": [], "offers": {}}).setdefault("stored_potions", {})[f"mengsk_ev:{floor_num}"] = eff
                extra_note += "，获得 1 件支援消耗品"
        d.setdefault("history", [])[:0] = [f"第 {floor_num} 层政务《{ev['title']}》：{opt['title']}{extra_note}"]
        d["history"] = d["history"][:15]
        return True
    return bool(transaction(s, ctx, _apply))

def pending_reward_offer(s: Any, ctx: Any, actions_map: dict[str, Any]) -> dict[str, Any] | None:
    """Hook for RewardQueue.snapshot(): surfaces pending Government 3-pick, Policy 4-pick, and Floor Event."""
    if not enabled(ctx) or not s.state_ready(ctx):
        return None
    sync_progression(s, ctx, persist=True)
    d = state(s, ctx)
    from secrets import token_hex
    from slay_item_quality import QUALITIES
    # Priority 1: Act 2 / 3 / 4 Advanced Government 3-pick (after Initial Gift)
    if d.get("pending_gov_acts"):
        act = int(d["pending_gov_acts"][0])
        gov_options = [g for g in GOVERNMENTS.values() if g["act"] == act]
        choices = []
        for g in gov_options:
            tok = token_hex(12)
            actions_map[tok] = (resolve_government_choice, (s, ctx, act, g["id"]))
            slot_summary = " / ".join(SLOT_LABELS[st][0] for st in g["slots"])
            choices.append({
                "id": tok,
                "title": g["zh"],
                "description": f"槽位配置（{len(g['slots'])}槽）：{slot_summary}\n\n{g['desc']}",
                "icon": str(ICONS_DIR / g["icon"]),
                "quality": min(4, act),
                "rarity": f"第 {act} 阶层政体",
                "color": "F4C76B",
                "group": f"共 {len(g['slots'])} 个政策卡槽",
                "unit": False,
            })
        return {
            "mission": 0, "title": "政体改组", "layout": "cards", "unit": False,
            "options": choices, "command": "reward", "refresh": None,
        }
    # Priority 2: Every-3-floors Policy Card 4-pick
    if d.get("pending_policy_drafts"):
        draft = d["pending_policy_drafts"][0]
        d_idx = int(draft["index"])
        choices = []
        for pid in draft.get("cards", ()):
            spec = POLICIES.get(pid)
            if not spec:
                continue
            q = spec["quality"]
            tok = token_hex(12)
            actions_map[tok] = (resolve_policy_draft, (s, ctx, d_idx, pid))
            s_label, _s_col = SLOT_LABELS[spec["slot"]]
            choices.append({
                "id": tok,
                "title": spec["zh"],
                "description": spec["desc"],
                "icon": str(ICONS_DIR / spec["icon"]),
                "quality": q,
                "rarity": QUALITIES[q][1],
                "color": QUALITIES[q][2],
                "group": f"政策卡 · {s_label}",
                "unit": False,
            })
        if choices:
            skip_tok = token_hex(12)
            actions_map[skip_tok] = (resolve_policy_draft, (s, ctx, d_idx, None))
            return {
                "mission": 0, "title": "政策法案颁布", "layout": "cards", "unit": False,
                "options": choices, "command": "reward", "refresh": None,
                "navigation": [{"id": skip_tok, "title": "暂不采纳（跳过）"}],
            }
    # Priority 3: Per-floor Dominion Administrative Event
    if d.get("pending_events"):
        ev_row = d["pending_events"][0]
        fl = int(ev_row["floor"])
        ev = next((e for e in FLOOR_EVENTS if e["id"] == ev_row.get("event_id")), None)
        if ev:
            choices = []
            for opt in ev["options"]:
                ok, reason = floor_event_option_available(s, ctx, opt)
                tok = token_hex(12)
                if ok:
                    actions_map[tok] = (resolve_floor_event, (s, ctx, fl, opt["id"]))
                cost = int(opt.get("cost", 0))
                gain = int(opt.get("credits", 0))
                tag = f"支出 {cost} 军费" if cost > 0 else (f"收入 +{gain} 军费" if gain > 0 else "行政指令")
                desc = opt["desc"]
                if not ok:
                    desc += f"\n\n（不可选：{reason}）"
                choices.append({
                    "id": tok,
                    "title": opt["title"],
                    "description": desc,
                    "icon": str(ICONS_DIR / ("im_hq.png" if cost == 0 else "btn-research-terran-commandcenterreactor.png")),
                    "quality": 3 if cost >= 80 else 2,
                    "rarity": tag if ok else f"不可选（{reason}）",
                    "color": "F59E8B" if not ok else ("E8C872" if cost > 0 else "85D7F2"),
                    "group": "",
                    "unit": False,
                    "disabled": not ok,
                })
            return {
                "briefingTitle": f"第 {fl} 层政务 · {ev['title']}", "briefingStory": ev["story"],
                "mission": 0, "title": "帝国政务简报", "layout": "cards", "unit": False,
                "options": choices, "command": "reward", "refresh": None,
            }
    return None

def penalty_mutations_for_mission(s: Any, ctx: Any, mid: int) -> list[str]:
    """Deterministic low-stability extra negative mutators (zero bonus credit_reward)."""
    if not enabled(ctx) or not s.state_ready(ctx):
        return []
    node = s.node(ctx, int(mid)) or {}
    if node.get("room_type") not in (None, "", "battle", "boss", "finale"):
        return []
    d = state(s, ctx)
    locked = d.get("mission_locks", {}).get(str(mid))
    if locked is not None and "penalty_mutators" in locked:
        return list(locked["penalty_mutators"])
    if has_policy(s, ctx, "sta_riot_contingency"):
        return []
    stab = effective_stability(d)
    band = stability_band(stab)
    count = int(band["penalty_mutators"])
    if count <= 0:
        return []
    existing = set(node.get("mutators", ())) | set(s.state(ctx).get("permanent_mutations", ()))
    boss_factors = set(getattr(__import__("slay_boss_factors"), "FACTORS", ()))
    candidates = sorted(
        m for m in s.GOLDEN_GOOSE_MUTATIONS
        if m in s.EFFECT_BANK_BITS
        and m not in existing
        and m not in boss_factors
        and s._mutation_allowed_for_mission(ctx, int(mid), m)
    )
    if not candidates:
        return []
    rng = random.Random(f"{ctx.slay_config.get('run_seed')}:mengsk_riot_mut:{mid}:{count}")
    return rng.sample(candidates, min(count, len(candidates)))

def _roll_people_buffs(ctx: Any, mid: int, count: int) -> list[int]:
    if count <= 0:
        return []
    rng = random.Random(f"{ctx.slay_config.get('run_seed')}:mengsk_people:{mid}")
    codes = [row[0] for row in PEOPLE_BUFFS]
    return sorted(rng.sample(codes, min(count, len(codes))))

def build_mission_config(s: Any, ctx: Any, mid: int) -> dict[str, Any]:
    """Compute or return frozen mission configuration for briefing, F12, and native ?SlayMengskPol."""
    d = state(s, ctx)
    locked = d.get("mission_locks", {}).get(str(mid))
    if locked:
        return locked
    calc = compute_fiscal_breakdown(s, ctx, mid=mid)
    sl = calc["sliders"]
    stab = effective_stability(d)
    band = stability_band(stab)
    gov = current_government(s, ctx)
    pols = active_policies(s, ctx)
    pol_set = set(pols)
    rgs = owned_royal_guards(s, ctx)
    w_mask, w_names = owned_trooper_weapons(s, ctx)
    pb_count = int(band["people_buffs"])
    if pb_count > 0 and "sta_frontline_care" in pol_set:
        pb_count += 1
    people_codes = _roll_people_buffs(ctx, mid, pb_count)
    pen_muts = penalty_mutations_for_mission(s, ctx, mid)
    has_rg_mutiny = len(rgs) > 0 and sl["royal"] in (1, 2) and not (sl["royal"] == 2 and "sta_provost_corps" in pol_set)
    has_tr_mutiny = sl["trooper"] in (1, 2) and not (sl["trooper"] == 2 and "sta_provost_corps" in pol_set)
    has_rebels = has_rg_mutiny or has_tr_mutiny or band["rebel_interval"] > 0
    # Policy 72-bit mask split into three 24-bit safe integers for SC2 Galaxy 32-bit signed int
    mask_a = mask_b = mask_c = 0
    for pid in pols:
        idx = POLICIES[pid]["index"]
        if idx < 24:
            mask_a |= (1 << idx)
        elif idx < 48:
            mask_b |= (1 << (idx - 24))
        else:
            mask_c |= (1 << (idx - 48))
    return {
        "government": gov["id"],
        "gov_code": gov["code"],
        "sliders": sl,
        "rg_count": len(rgs),
        "rg_links": [u for _, u, _ in rgs],
        "rg_names": [zh for _, _, zh in rgs],
        "trooper_weapon_mask": 63 if "wild_prototype_weapons" in pol_set else w_mask,
        "owned_rebel_weapon_mask": w_mask,  # Rebel spawns strictly use owned weapons!
        "owned_weapon_names": w_names,
        "stability": stab,
        "band_code": band["code"],
        "band_name": band["name"],
        "people_buffs": people_codes,
        "penalty_mutators": pen_muts,
        "policies": pols,
        "mask_a": mask_a,
        "mask_b": mask_b,
        "mask_c": mask_c,
        "net_credits": calc["net_credits"],
        "net_stability": calc["net_stability"],
        "deficit_tier": calc["deficit"]["tier"],
        "has_rebels": has_rebels,
        "ev_minerals": modifier_total(s, ctx, "start_minerals"),
        "ev_vespene": modifier_total(s, ctx, "start_vespene"),
        "ev_mandate": modifier_total(s, ctx, "start_mandate"),
        "ev_prod": modifier_total(s, ctx, "prod_boost"),
        "ev_regular": modifier_total(s, ctx, "regular_buff"),
        "ev_bunkers": modifier_total(s, ctx, "start_bunker"),
        "ev_pods": modifier_total(s, ctx, "free_trooper_pod"),
        "act": int((s.node(ctx, mid) or {}).get("act") or 1),
    }

def lock_mission(s: Any, ctx: Any, mid: int) -> None:
    if not enabled(ctx) or not s.state_ready(ctx):
        return
    node = s.node(ctx, int(mid)) or {}
    if node.get("room_type") not in (None, "", "battle", "boss", "finale"):
        return
    d = state(s, ctx)
    if str(mid) not in d.setdefault("mission_locks", {}):
        d["mission_locks"][str(mid)] = build_mission_config(s, ctx, int(mid))

def native_commands(s: Any, ctx: Any, mid: int) -> list[str]:
    if not enabled(ctx) or not s.state_ready(ctx):
        return []
    cfg = build_mission_config(s, ctx, int(mid))
    sl = cfg["sliders"]
    pb_mask = sum(1 << (code - 1) for code in cfg.get("people_buffs", ()))
    rg_lvl = sl["royal"] if cfg["rg_count"] > 0 else 5
    # ?SlayMengskPol gov royal trooper security tax stab rgCount ownedWeap dropWeap pbMask defTier maskA maskB maskC evMin evGas evMan evProd evReg evBunk evPods act
    cmd = (
        f"?SlayMengskPol {cfg['gov_code']} {rg_lvl} {sl['trooper']} {sl['security']} {sl['tax']} "
        f"{cfg['stability']} {cfg['rg_count']} {cfg['owned_rebel_weapon_mask']} {cfg['trooper_weapon_mask']} "
        f"{pb_mask} {cfg['deficit_tier']} {cfg['mask_a']} {cfg['mask_b']} {cfg['mask_c']} "
        f"{cfg['ev_minerals']} {cfg['ev_vespene']} {cfg['ev_mandate']} {cfg['ev_prod']} "
        f"{cfg['ev_regular']} {cfg['ev_bunkers']} {cfg['ev_pods']} {cfg['act']}"
    )
    cmds = [cmd]
    if cfg["rg_links"]:
        chunk = "?SlayMengskGuardPool"
        for link in cfg["rg_links"]:
            if len((chunk + " " + link).encode("utf-8")) > 200:
                cmds.append(chunk)
                chunk = "?SlayMengskGuardPool"
            chunk += " " + link
        if chunk != "?SlayMengskGuardPool":
            cmds.append(chunk)
    return cmds

def directive_label(mod: dict[str, Any]) -> str:
    source = mod.get("source")
    if not source:
        # Earlier saves contain the original effect label but no choice title.
        source = next((o["title"] for e in FLOOR_EVENTS for o in e["options"]
                       if o.get("mod", {}).get("label") == mod["label"]), "")
    return f"{source}：{mod['label']}" if source else mod["label"]

def briefing_rows(s: Any, ctx: Any, mid: int) -> list[dict[str, str]]:
    """Return structured event/effect rows for BattleUI/effects.py (briefing & in-game F12)."""
    if not enabled(ctx) or not s.state_ready(ctx):
        return []
    cfg = build_mission_config(s, ctx, int(mid))
    sl = cfg["sliders"]
    gov = GOVERNMENTS.get(cfg["government"], GOVERNMENTS["act1_junta"])
    rows = []
    # 1. Fiscal & Stability summary
    rg_txt = (
        f"皇家卫队：{ROYAL_LABELS[sl['royal']-1]}（{cfg['rg_count']}种在编）"
        if cfg["rg_count"] > 0
        else "皇家卫队：无在编卫队（预算未生效）"
    )
    pb_names = [zh for code, zh, _ in PEOPLE_BUFFS if code in cfg.get("people_buffs", ())]
    pb_line = f"\n民间支援增益：{'、'.join(pb_names)}" if pb_names else ""
    fiscal_desc = (
        f"当前政体：{gov['zh']}｜帝国稳定度：{cfg['stability']}/100（{cfg['band_name']}）\n"
        f"{rg_txt}｜冲锋队：{TROOPER_LABELS[sl['trooper']-1]}｜治安：{SECURITY_LABELS[sl['security']-1]}｜税收：{TAX_LABELS[sl['tax']-1]}\n"
        f"本关预计财政净收支：{cfg['net_credits']:+d} 军费｜预计稳定度变化：{cfg['net_stability']:+d}{pb_line}"
    )
    rows.append({
        "name": "帝国财政与治安法令",
        "status": f"稳定度 {cfg['stability']}",
        "description": fiscal_desc,
    })
    # 2. Active Slotted Policies
    if cfg["policies"]:
        pol_lines = [f"• 【{POLICIES[p]['zh']}】{POLICIES[p]['desc']}" for p in cfg["policies"] if p in POLICIES]
        rows.append({
            "name": f"执政法案（已激活 {len(pol_lines)} 项）",
            "status": gov["zh"],
            "description": "\n".join(pol_lines),
        })
    # 3. Temporary Floor Event Modifiers
    d = state(s, ctx)
    mods = [m for m in d.get("active_modifiers", ()) if int(m.get("battles", 0)) > 0]
    if mods:
        rows.append({
            "name": "帝国政务临时批示",
            "status": f"{len(mods)} 项生效中",
            "description": "；".join(f"{directive_label(m)}（剩余{m['battles']}战）" for m in mods),
        })
    return rows

def ui_snapshot(s: Any, ctx: Any) -> dict[str, Any]:
    """Full UI payload for both '帝国财政' and '帝国政策' primary tabs."""
    from slay_performance import read_scope
    from slay_item_quality import QUALITIES
    sync_progression(s, ctx, persist=True)
    with read_scope(ctx):
        d = state(s, ctx)
        wallet = s.credits(ctx)
        limit = overdraft_limit(s, ctx)
        floor = -limit
        calc = compute_fiscal_breakdown(s, ctx)
        sl = calc["sliders"]
        stab = effective_stability(d)
        band = stability_band(stab)
        rgs = owned_royal_guards(s, ctx)
        w_mask, w_names = owned_trooper_weapons(s, ctx)
        gov = current_government(s, ctx)
        slider_rows = [
            {
                "key": "royal",
                "title": "皇家卫队预算",
                "subtitle": f"在编皇家卫队：{len(rgs)} / 20 种（基础维护费 30/种）" if rgs else "当前无在编皇家卫队（解锁任意皇家卫队权限后生效）",
                "active": len(rgs) > 0,
                "level": sl["royal"],
                "tierName": ROYAL_LABELS[sl["royal"] - 1] if rgs else "未启用（0 编制）",
                "delta": calc["rg_delta"],
                "effect": ROYAL_EFFECTS[sl["royal"] - 1] if rgs else "当前尚未拥有任何皇家卫队，本项预算收支为 0 且不触发任何效果。",
                "mutinyWarning": len(rgs) > 0 and sl["royal"] in (1, 2),
                "ownedList": "、".join(zh for _, _, zh in rgs) if rgs else "暂无",
            },
            {
                "key": "trooper",
                "title": "帝国冲锋队预算",
                "subtitle": f"冲锋队科技 {calc['trooper_tech_count']} 项，每项使拨款与削减金额增加 10%",
                "active": True,
                "level": sl["trooper"],
                "tierName": TROOPER_LABELS[sl["trooper"] - 1],
                "delta": calc["tr_delta"],
                "effect": TROOPER_EFFECTS[sl["trooper"] - 1],
                "mutinyWarning": sl["trooper"] in (1, 2),
                "ownedList": "基础步枪" + ("、" + "、".join(w_names) if w_names else "（尚未解锁额外重武器）"),
            },
            {
                "key": "security",
                "title": "帝国治安预算",
                "subtitle": f"计费兵种 {calc['roster_count']} 种，治安支出按 {calc['security_percent']}% 计算（皇家卫队除外）。每关稳定度 {calc['sec_stab']:+d}",
                "active": True,
                "level": sl["security"],
                "tierName": SECURITY_LABELS[sl["security"] - 1],
                "delta": calc["sec_delta"],
                "effect": f"每关稳定度 {calc['sec_stab']:+d}",
                "mutinyWarning": stab < 40,
                "ownedList": "",
            },
            {
                "key": "tax",
                "title": "帝国税收等级",
                "subtitle": f"税款与补贴按基础金额的 {calc['tax_percent']}% 结算，每胜一关增加 5 个百分点，无上限（稳定度 {calc['tax_stab']:+d}/关）",
                "active": True,
                "level": sl["tax"],
                "tierName": TAX_LABELS[sl["tax"] - 1],
                "delta": calc["tax_delta"],
                "effect": TAX_EFFECTS[sl["tax"] - 1],
                "mutinyWarning": False,
                "ownedList": "",
            },
        ]
        # Build Government & Slots view
        slotted_ids = d.get("slotted", [])
        slot_views = []
        topbar_skills = []
        for idx, st in enumerate(gov["slots"]):
            pid = slotted_ids[idx] if idx < len(slotted_ids) else None
            p_spec = POLICIES.get(pid) if pid else None
            s_name, s_col = SLOT_LABELS[st]
            card_obj = None
            if p_spec:
                q = p_spec["quality"]
                card_obj = {
                    "id": pid,
                    "zh": p_spec["zh"],
                    "desc": p_spec["desc"],
                    "icon": p_spec["icon"],
                    "quality": q,
                    "rarity": QUALITIES[q][1],
                    "color": QUALITIES[q][2],
                    "slotLabel": SLOT_LABELS[p_spec["slot"]][0],
                }
                if p_spec["slot"] == "topbar":
                    topbar_skills.append(card_obj)
            slot_views.append({
                "index": idx,
                "slotType": st,
                "slotName": s_name,
                "slotColor": s_col,
                "equipped": card_obj,
            })
        slotted_set = {p for p in slotted_ids if p}
        owned_cards = []
        for pid in d.get("owned_policies", ()):
            p_spec = POLICIES.get(pid)
            if not p_spec:
                continue
            q = p_spec["quality"]
            # Find compatible slot indices for one-click equip
            compat = [i for i, st in enumerate(gov["slots"]) if slot_accepts(st, pid)]
            owned_cards.append({
                "id": pid,
                "zh": p_spec["zh"],
                "desc": p_spec["desc"],
                "icon": p_spec["icon"],
                "slot": p_spec["slot"],
                "slotName": SLOT_LABELS[p_spec["slot"]][0],
                "slotColor": SLOT_LABELS[p_spec["slot"]][1],
                "quality": q,
                "rarity": QUALITIES[q][1],
                "color": QUALITIES[q][2],
                "equipped": pid in slotted_set,
                "compatibleSlots": compat,
            })
        owned_cards.sort(key=lambda c: (not c["equipped"], -c["quality"], c["slot"], c["zh"]))
        floors_done = _completed_floor_count(s, ctx)
        next_draft_in = 3 - (floors_done % 3)
        return {
            "credits": wallet,
            "overdraftLimit": limit,
            "creditFloor": floor,
            "stability": stab,
            "band": band,
            "sliders": slider_rows,
            "breakdown": {
                "rgDelta": calc["rg_delta"],
                "trDelta": calc["tr_delta"],
                "secDelta": calc["sec_delta"],
                "taxDelta": calc["tax_delta"],
                "govPolDelta": calc["gov_credits"] + calc["pol_credits"],
                "interest": -calc["deficit"]["interest"],
                "deficitLabel": calc["deficit"]["label"],
                "netCredits": calc["net_credits"],
                "netStability": calc["net_stability"],
            },
            "modifiers": [
                {"label": f"【{POLICIES[pid]['zh']}】{POLICIES[pid]['desc']}", "battles": 0}
                for pid in active_policies(s, ctx)
            ] + [
                {"label": directive_label(m), "battles": m["battles"]}
                for m in d.get("active_modifiers", ()) if int(m.get("battles", 0)) > 0
            ],
            "history": list(d.get("history", ())),
            "government": {
                "id": gov["id"],
                "act": gov["act"],
                "zh": gov["zh"],
                "icon": gov["icon"],
                "desc": gov["desc"],
                "slotCount": len(gov["slots"]),
            },
            "slots": slot_views,
            "topbarSkills": topbar_skills,
            "ownedPolicies": owned_cards,
            "totalCatalogCount": len(POLICIES),
            "floorsDone": floors_done,
            "nextDraftIn": next_draft_in,
            "pendingCount": len(d.get("pending_gov_acts", ())) + len(d.get("pending_policy_drafts", ())) + len(d.get("pending_events", ())),
        }

def install(s: Any) -> None:
    if getattr(s, "_mengsk_statecraft_installed", False):
        return
    s._mengsk_statecraft_installed = True
    import slay_gear_rules as gear_rules
    # 1. Hook _effective_mutations to inject low-stability penalty mutators without altering credit_reward
    old_mutations = s._effective_mutations
    def effective_mutations(ctx: Any, mission_id: int) -> list[str]:
        base = list(old_mutations(ctx, mission_id))
        if enabled(ctx) and s.state_ready(ctx):
            for extra in penalty_mutations_for_mission(s, ctx, mission_id):
                if extra not in base:
                    base.append(extra)
        return base
    s._effective_mutations = effective_mutations
    # 2. Hook price_for_item for Mengsk government & policy discounts
    old_price = s.price_for_item
    def price_for_item(name: str, ctx: Any = None, **kwargs: Any) -> int:
        val = old_price(name, ctx, **kwargs)
        if ctx is None or not enabled(ctx) or not s.state_ready(ctx) or val <= 0:
            return val
        if name in getattr(__import__("slay_mengsk"), "ITEMS", ()) or name in getattr(__import__("slay_battle_potions"), "MENGSK_SUPPORT_ITEMS", ()):
            if has_policy(s, ctx, "econ_procurement_bid"):
                val = max(1, int(round(val * 0.80)))
        if current_government(s, ctx)["id"] == "act3_moebius":
            cat = s.shop_category_for_item(name, ctx)
            if cat in ("Terran Upgrades", "Zerg Upgrades", "Protoss Upgrades", "General Upgrades"):
                val = max(1, int(round(val * 0.85)))
        return val
    s.price_for_item = price_for_item
    # 4. Lock mission config at commit_mission time
    old_commit = s.commit_mission
    def commit_mission(ctx: Any, mid: int) -> bool:
        ok = old_commit(ctx, mid)
        if ok and enabled(ctx):
            lock_mission(s, ctx, mid)
            s._persist_state(ctx)
        return ok
    s.commit_mission = commit_mission
    # 5. Append native ?SlayMengskPol & ?SlayMengskGuardPool commands
    old_cmds = gear_rules.mission_native_commands
    def commands(module: Any, ctx: Any, mid: int) -> list[str]:
        res = list(old_cmds(module, ctx, mid))
        if enabled(ctx):
            res.extend(native_commands(module, ctx, mid))
        return res
    gear_rules.mission_native_commands = commands
