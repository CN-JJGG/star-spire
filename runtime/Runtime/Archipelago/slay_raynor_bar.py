"""Raynor's contacts. Inventory is derived from the journey seed, never rerolled on read."""
import random
from slay_expedition import transaction

CONTACTS = ('马特·霍纳','罗瑞·斯旺','艾贡·斯台特曼','希尔','加布里埃尔·托什','艾蕊尔·汉森博士','瓦伦里安·蒙斯克','米拉·汉','泽拉图','阿塔尼斯','莎拉·凯瑞甘','泰凯斯·芬利','斯托科夫')
PORTRAITS = ('horner','swann','stetmann','hill','tosh','hanson','valerian','mira','zeratul','artanis','kerrigan','tychus','stukov')
FACTIONS = ('休伯利安舰队','军械库','实验室','佣兵事务所','幽魂特工','海文殖民地','帝国军','亡者之港','奈拉齐姆','达拉姆','虫群','老朋友','被感染的部队')
# Stable native ids. Each manifest is also compiled into the tactical dispatch table.
DROPS = {
 2901:(0,2,2820,'快速反应部队','Marine:16 Medic:6 Marauder:6 Medivac:2'),
 2902:(0,2,2816,'维京拦截编队','VikingFighter:8 Raven:2'),
 2903:(0,3,2810,'游骑兵远征军','Marine:24 Marauder:12 Medic:8 SiegeTank:4 Medivac:4'),
 2904:(0,3,2805,'轨道火控标定','@扫描半径 13 的区域 25 秒，提供侦测并降低敌军 3 点护甲。标定时区域内的非英雄敌军额外受到 35% 伤害，持续 20 秒。'),
 2905:(1,2,2815,'重型机械空投','SiegeTank:4 Goliath:4 Diamondback:2'),
 2906:(1,3,2820,'移动要塞','Thor:2 SiegeTank:6 Diamondback:6 ScienceVessel:4'),
 2907:(1,3,2815,'斯旺的私人收藏','SiegeBreaker:6 SpartanCompany:6 ScienceVessel:3'),
 2908:(2,2,2871,'应急能量注入','@立即为己方部队恢复全部能量，并在接下来的 30 秒内持续补充能量。'),
 2909:(2,3,2830,'战争催化剂','@己方部队攻速提高 80%，移速提高 50%，受到伤害降低 30%，持续 60 秒。'),
 2910:(3,2,2811,'战地豪猪突击支援','WarPig:16 HammerSecurity:4 Medic:4'),
 2911:(3,2,2816,'斯巴达连队支援','SpartanCompany:8 ScienceVessel:2'),
 2912:(3,3,2811,'破甲弹链','@己方部队普通攻击伤害提高 40%，持续 40 秒。'),
 2913:(3,4,2810,'王牌飞行员支援','HelsAngelFighter:12 DuskWing:10 Raven:4'),
 2914:(3,3,2815,'突围者支援','SiegeBreaker:6 SpartanCompany:8 ScienceVessel:4'),
 2915:(4,2,2805,'特工渗透','Spectre:6'),
 2916:(4,3,2814,'幽魂渗透小队','Spectre:12 Raven:3'),
 2917:(5,2,2803,'海文医疗队','Medic:12 Medivac:4'),
 2918:(5,2,2823,'强效再生药剂','@己方生物部队每秒恢复 5% 最大生命值，受到的伤害降低 20%，持续 30 秒。'),
 2919:(6,2,2811,'帝国军援','MarineMengsk:16 MedicMengsk:4'),
 2920:(6,3,2820,'皇家卫队增援','MarauderMengsk:4 SiegeTankMengsk:2 GoliathMengsk:2 MarineMengsk:8'),
 2921:(7,2,2806,'亡者之港猎兵','Vulture:8 Hellion:4'),
 2922:(7,3,2810,'亡者之港空袭','Wraith:12 Banshee:6'),
 2923:(8,2,2874,'黑暗圣堂援军','DarkTemplarShakuras:8'),
 2924:(8,3,2876,'奈拉齐姆暗影军团','DarkTemplarShakuras:12 VoidRayShakuras:4'),
 2925:(9,2,2879,'达拉姆折跃信标','ZealotAiur:12 StalkerShakuras:8'),
 2926:(9,3,2875,'达拉姆机械军团','ImmortalAiur:6 Colossus:3 StalkerShakuras:8'),
 2927:(9,3,2854,'黄金舰队援军','CarrierAiur:2 VoidRayShakuras:6 PhoenixAiur:6'),
 2928:(10,2,2836,'虫群空投','Zergling:48 Baneling:12 Roach:6'),
 2929:(10,2,2833,'刺蛇突击群','Hydralisk:16 Roach:6 Queen:2'),
 2930:(10,3,2832,'雷兽突击群','Ultralisk:5 Roach:12 Queen:4'),
 2931:(10,3,2826,'异龙风暴','Mutalisk:18 Corruptor:8'),
 2932:(11,2,2806,'爆破专家','Marauder:10 Firebat:6 Medic:4'),
 2933:(11,3,2811,'老朋友的见面礼','WarPig:16 HammerSecurity:8 Thor:2'),
 2934:(0,4,2854,'休伯利安护航舰队','Battlecruiser:4 VikingFighter:10 Raven:3'),
 2935:(9,4,2862,'黄金舰队先遣队','CarrierAiur:4 VoidRayShakuras:8 PhoenixAiur:8'),
 2936:(10,4,2836,'刀锋女王的回应','Ultralisk:6 Hydralisk:24 Mutalisk:12 Queen:4'),
 2937:(5,3,2823,'殖民地联合救援','Medic:16 Medivac:6 Marine:24'),
 2938:(0,1,2802,'游骑兵空投','Marine:8 Medic:2'),
 2939:(3,1,2811,'战地豪猪临时支援','WarPig:6'),
 2941:(12,2,2820,'感染突击队','StukovInfestedDiamondBack:6 StukovInfestedBanshee:4'),
 2942:(12,3,2815,'感染攻城纵队','InfestedSiegeBreaker:4 StukovInfestedDiamondBack:8 InfestedDuskWing:4'),
 2943:(12,4,2810,'斯托科夫的远征军','InfestedSiegeBreaker:6 StukovInfestedDiamondBack:12 InfestedDuskWing:8 SILiberator:6'),
 2940:(1,1,2804,'机械先遣队','Goliath:3 SCV:2'),
}
NAMES=dict(zip('Marine Medic Marauder Medivac VikingFighter Raven SiegeTank Battlecruiser Goliath Diamondback Thor ScienceVessel SiegeBreaker SpartanCompany WarPig HammerSecurity DuskWing HelsAngelFighter Spectre MarineMengsk MedicMengsk MarauderMengsk SiegeTankMengsk GoliathMengsk Vulture Hellion Wraith Banshee DarkTemplarShakuras VoidRayShakuras ZealotAiur StalkerShakuras ImmortalAiur Colossus CarrierAiur PhoenixAiur Zergling Baneling Roach Hydralisk Queen Ultralisk Mutalisk Corruptor Firebat SCV StukovInfestedDiamondBack StukovInfestedBanshee InfestedSiegeBreaker InfestedDuskWing SILiberator'.split(),
 '陆战队员|医疗兵|劫掠者|医疗运输机|维京战机|铁鸦|攻城坦克|战列巡航舰|歌利亚武装机器人|响尾蛇战车|雷神|科学船|突围者|斯巴达连队|战地豪猪|铁锤安保|黄昏之翼|地狱天使|幽魂|克哈之子|塞塔战场急救队|壁垒卫士|冲击分队|布瓦克连队|秃鹫|恶火|怨灵战机|女妖|黑暗圣堂武士|虚空辉光舰|狂热者|追猎者|不朽者|巨像|航母|凤凰|跳虫|爆虫|蟑螂|刺蛇|虫后|雷兽|异龙|腐化者|火蝠|SCV|被感染的响尾蛇战车|被感染的女妖|被感染的突围者|被感染的黄昏之翼|被感染的解放者'.split('|'),strict=True))
EN_UNITS=dict(zip(NAMES,"Marine|Medic|Marauder|Medivac|Viking|Raven|Siege Tank|Battlecruiser|Goliath|Diamondback|Thor|Science Vessel|Siege Breaker|Spartan Company|War Pig|Hammer Securities|Dusk Wings|Hel's Angel|Spectre|Son of Korhal|Field Response Theta|Aegis Guard|Shock Division|Bulwark Company|Vulture|Hellion|Wraith|Banshee|Dark Templar|Void Ray|Zealot|Stalker|Immortal|Colossus|Carrier|Phoenix|Zergling|Baneling|Roach|Hydralisk|Swarm Queen|Ultralisk|Mutalisk|Corruptor|Firebat|SCV|Infested Diamondback|Infested Banshee|Infested Siege Breaker|Infested Dusk Wing|Infested Liberator".split('|'),strict=True))
EN_TITLES=dict(zip(DROPS,"Rapid Response|Viking Interceptors|Raiders Expedition|Orbital Target Lock|Heavy Metal Drop|Mobile Fortress|Swann's Private Collection|Emergency Recharge|War Catalyst|War Pigs Assault Support|Spartan Company Support|Shredder Belts|Ace Pilots Support|Siege Breakers Support|Covert Insertion|Spectre Strike Team|Haven Medical Corps|Regenerative Serum|Dominion Reinforcements|Royal Guard Reinforcements|Deadman's Port Hunters|Deadman's Port Air Raid|Dark Templar Reinforcements|Nerazim Shadow Guard|Daelaam Warp Beacon|Daelaam Robotics Corps|Golden Armada Reinforcements|Swarm Drop|Hydralisk Assault|Ultralisk Stampede|Mutalisk Storm|Demolition Crew|An Old Friend's Gift|Hyperion Escorts|Golden Armada Vanguard|The Queen of Blades Answers|Colonial Rescue Team|Raiders Drop|War Pigs Support|Infested Strike Team|Infested Siege Column|Stukov’s Expedition|Mechanized Vanguard".split('|'),strict=True))
# Keep the legacy recruitment IDs separate from consumables.
EXTRA_DROPS = {
 2960:(1,2,'紧急焊接','Emergency Welding','@己方机械部队恢复 60% 最大生命值，受到的伤害降低 25%，持续 20 秒。',2804),
 2961:(1,4,'雷神破阵营','Thunderhead Battalion','Thor:5 SiegeTank:8 Goliath:10 ScienceVessel:4'),
 2962:(2,1,'实验室警卫','Lab Security','Marine:6 Medic:3'),
 2963:(2,2,'突触增幅','Synaptic Amplifier','@己方部队立即恢复 50 点能量，技能伤害提高 60%，持续 30 秒。',2871),
 2964:(2,3,'电磁压制编队','Electromagnetic Suppression','VikingFighter:10 Banshee:6 Raven:3'),
 2965:(2,4,'试验型重装军团','Prototype Heavy Division','Thor:4 Goliath:14 Diamondback:8 ScienceVessel:6'),
 2966:(4,1,'幽魂侦察组','Spectre Scouts','Spectre:2 Marine:3'),
 2967:(4,2,'幽魂撤离烟幕','Spectre Extraction','@在半径 6 的区域释放 12 秒烟幕，降低远程伤害。施放时范围内的己方部队移速提高 60%，持续 12 秒。',2808),
 2968:(4,3,'暗线破袭队','Sabotage Cell','Spectre:8 Banshee:6 Raven:2'),
 2969:(4,4,'午夜行动','Operation Midnight','Spectre:14 Wraith:12 Banshee:8 Raven:3'),
 2970:(5,1,'战地救护组','Field Medics','Medic:4 Marine:5'),
 2971:(5,3,'海文急救网络','Haven Triage Network','@净化己方生物部队并恢复全部生命值，20 秒内受到的伤害降低 35%。',2803),
 2972:(5,4,'最后撤离舰队','Last Evacuation Fleet','Battlecruiser:3 VikingFighter:8 Medivac:5 Marine:24 Medic:8'),
 2973:(6,1,'帝国巡逻队','Dominion Patrol','MarineMengsk:8 MedicMengsk:2'),
 2974:(6,2,'帝国装甲排','Dominion Armor','SiegeTankMengsk:2 MarineMengsk:10 MedicMengsk:2'),
 2975:(6,3,'帝国战时戒备','Imperial Readiness','@己方建筑恢复 50% 最大生命值，攻速提高 80%，受到的伤害降低 45%，持续 45 秒。',2817),
 2976:(6,4,'皇城近卫军','Palace Guard','MarauderMengsk:6 SiegeTankMengsk:4 GoliathMengsk:4 MarineMengsk:16 MedicMengsk:6'),
 2977:(7,1,'港口飞车党','Port Outriders','Vulture:4'),
 2978:(7,2,'走私物资','Smuggled Cargo','@立即获得 1000 晶体矿和 1000 高能瓦斯。',2801),
 2979:(7,3,'废土机动旅','Wasteland Brigade','Vulture:12 Hellion:8 Goliath:8'),
 2980:(7,4,'亡者之港大劫案',"Deadman's Port Heist",'DuskWing:8 HelsAngelFighter:8 Vulture:12 Hellion:8'),
 2981:(8,1,'暗影斥候','Shadow Scouts','StalkerShakuras:3'),
 2982:(8,2,'虚空枷锁','Void Shackles','@半径 6 内的非英雄敌军移速降低 75%，攻速降低 50%，持续 15 秒。',2874),
 2983:(8,3,'暗影追击队','Shadow Pursuit','StalkerShakuras:16 DarkTemplarShakuras:6'),
 2984:(8,4,'奈拉齐姆暮光舰队','Nerazim Twilight Fleet','VoidRayShakuras:10 StalkerShakuras:16 DarkTemplarShakuras:8'),
 2985:(9,1,'艾尔先锋','Aiur Vanguard','ZealotAiur:5'),
 2986:(9,2,'达拉姆防御矩阵','Daelaam Defense Matrix','@立即为己方部队恢复全部护盾。接下来的 20 秒内，所有己方部队受到的伤害降低 40%，包括没有护盾的单位。',2858),
 2987:(10,1,'猎食冲动','Predatory Rush','@己方生物部队攻速和移速提高 30%，持续 20 秒。',2830),
 2988:(11,1,'酒友助阵','Drinking Buddies','Marauder:3 Marine:3'),
 2989:(11,2,'重拳突击队','Heavy Hitters','HammerSecurity:6 WarPig:8'),
 2990:(11,3,'压制火力','Suppressive Fire','@半径 6 内的非英雄敌军攻速降低 65%，受到的伤害提高 35%，持续 20 秒。',2810),
 2991:(11,4,'全副武装','Armed to the Teeth','Thor:4 WarPig:20 HammerSecurity:10 Medic:8'),
 2992:(12,1,'感染侦察队','Infested Scouts','StukovInfestedDiamondBack:2'),
 2993:(12,2,'腐蚀孢子','Corrosive Spores','@半径 6 内的非英雄敌军护甲和护盾护甲降低 5 点，移速降低 35%，持续 25 秒。',2834),
 2994:(12,3,'疫云舰队','Plague Fleet','InfestedDuskWing:6 SILiberator:6'),
}
for _code,(_contact,_quality,_title,_english,_manifest,*_icon) in EXTRA_DROPS.items():
    DROPS[_code]=(_contact,_quality,_icon[0] if _icon else 2820,_title,_manifest)
    EN_TITLES[_code]=_english

POINT_OPERATIONS={2904,2967,2982,2990,2993}
EN_BUFFS={
 2904:'Scan a radius of 13 for 25 seconds, detecting enemies and lowering armor by 3. Non-hero enemies caught initially take 35% more damage for 20 seconds.',
 2912:'All troops gain 40% weapon damage for 40 seconds.',
 2960:'Mechanical troops recover 60% maximum life and take 25% less damage for 20 seconds.',
 2963:'Restore 50 energy and boost spell damage by 60% for 30 seconds.',
 2967:'Cover a radius of 6 with smoke against ranged attacks for 12 seconds. Troops inside at deployment gain 60% movement speed for 12 seconds.',
 2971:'Cleanse biological troops and restore all life. They take 35% less damage for 20 seconds.',
 2975:'Structures recover 50% maximum life, attack 80% faster and take 45% less damage for 45 seconds.',
 2978:'Immediately gain 1000 minerals and 1000 vespene gas.',
 2982:'Non-hero enemies within radius 6 lose 75% movement speed and 50% attack speed for 15 seconds.',
 2986:'Restore all shields. All troops, including unshielded troops, take 40% less damage for 20 seconds.',
 2987:'Biological troops gain 30% attack and movement speed for 20 seconds.',
 2990:'Non-hero enemies within radius 6 attack 65% slower and take 35% more damage for 20 seconds.',
 2993:'Non-hero enemies within radius 6 lose 5 life and shield armor and 35% movement speed for 25 seconds.',
 2908:'Fully recharge all friendly combat units and replenish energy for 30 seconds.',
 2909:'Friendly combat units gain 80% attack speed, 50% movement speed and 30% damage reduction for 60 seconds.',
 2918:'Friendly biological combat units regenerate 5% life per second and take 20% less damage for 30 seconds.'}
CONTRACTS = {
 2951:(9,'ZealotAiur',4,400,0,40),2952:(9,'StalkerShakuras',4,500,200,50),
 2953:(8,'DarkTemplarShakuras',3,375,375,75),2954:(9,'ImmortalAiur',2,500,200,60),
 2955:(10,'Zergling',12,300,0,30),2956:(10,'Hydralisk',4,400,200,45),
 2957:(10,'Ultralisk',2,600,400,90)}
TECH={
 'intel':('情报渠道',150,'下次刷新起，候选悬赏由 3 份增至 5 份。'),
 'broker':('赏金谈判',250,'完成悬赏额外获得该星级基础赏金的 20%。'),
 'insurance':('违约保险',180,'悬赏违约金减半，退约费不变。'),
 'arms':('军火渠道',200,'下次进货起，酒吧多提供一份支援。'),
 'liaison':('战地联络',250,'每次胜利后，首次刷新酒吧货架免费。'),
 'discount':('老客户',220,'酒吧支援品九折。'),
 'armor':('休伯利安后勤',240,'酒吧空投部队最大生命提高 20%。'),
 'bulk':('重型运输',320,'酒吧空投每种部队数量增加 25%，向下取整。'),
 'fast':('快速响应',180,'盟军招募冷却时间缩短 25%。'),
 'deal':('长期合同',240,'盟军招募矿气消耗降低 15%。'),
 'sponsorship':('游骑兵互助基金',300,'资助联系人所需的军费降低 20%。'),
 'trust':('老交情',290,'每份完成的悬赏额外获得 2 点委托人好感度。'),
 'friends':('联合作战',300,'招募的盟军获得 15% 攻速加成。')}
# Order is persisted in saves and matches the native SpireRyPledge catalog.
PLEDGES = (
    ('舰队协同', 'Fleet Coordination', '攻速提高 25%，移速提高 20%。', '+25% attack speed and +20% movement speed.'),
    ('战地改装', 'Field Retrofit', '普攻伤害提高 15%，机械单位每 2 秒恢复 4% 生命。', '+15% weapon damage. Mechanical units recover 4% life every 2 seconds.'),
    ('超载电容', 'Overcharge', '技能伤害提高 40%，每 2 秒恢复 5 点能量。', '+40% spell damage. Restores 5 energy every 2 seconds.'),
    ('王牌合约', 'Ace Contract', '普攻伤害提高 30%。', '+30% weapon damage.'),
    ('幽魂突袭', 'Spectre Assault', '移速提高 30%，技能伤害提高 50%。', '+30% movement speed and +50% spell damage.'),
    ('海文救护网', 'Haven Relief', '受到的伤害降低 10%，每 2 秒恢复 3% 生命。', '10% less damage taken. Restores 3% life every 2 seconds.'),
    ('帝国军需', 'Imperial Logistics', '受到的伤害降低 15%，每分钟获得 120 晶体矿和 60 高能瓦斯。', '15% less damage taken. Gain 120 minerals and 60 gas per minute.'),
    ('亡者之港走私线', "Deadman's Port", '移速提高 15%，每分钟获得 240 晶体矿和 120 高能瓦斯。', '+15% movement speed. Gain 240 minerals and 120 gas per minute.'),
    ('暗影猎杀', 'Shadow Hunt', '移速提高 35%，普攻伤害提高 20%。', '+35% movement speed and +20% weapon damage.'),
    ('守护者之誓', "Guardian's Oath", '受到的伤害降低 25%。', '25% less damage taken.'),
    ('虫群狂怒', 'Swarm Fury', '攻速提高 20%，技能伤害提高 25%。', '+20% attack speed and +25% spell damage.'),
    ('呼叫奥丁', 'Call Odin', '援军空投呼叫一台奥丁，继承雷神战斗科技。同时在场上限为 1 台，满好感度时为 2 台。', 'Call down one Odin with Thor combat upgrades. Limit 1 active Odin, or 2 at maximum affinity.'),
    ('共生菌株', 'Symbiotic Strain', '攻速提高 15%，每 2 秒恢复 2% 生命。', '+15% attack speed. Restores 2% life every 2 seconds.'),
)

LEVELS=(0,5,15,25,35,50)
GIFT_PRICES = tuple(150 + 25 * level for level in range(len(LEVELS) - 1)) + (0,)
QUALITY_NEED=(0,0,5,15,35)

def node_act(node):
    return int(node.get('act') or 1+int(node.get('layer') or 0)//4)

def act_number(s,c):
    if s.endless_mode(c):
        return 1+int(s.state(c).get('endless',{}).get('floor',0))//4
    return max((node_act(s.node(c,m) or {})
                for m in [*s.current_frontier(c),*s.chosen_path(c)]),default=1)

def unlocked_count(s,c):
    return len(CONTACTS) if act_number(s,c)>=2 else 6

def migrate(d):
    if d.get('trust_cap')==50:return
    for k,v in d.get('trust',{}).items():
        d['trust'][k]=min(50,max(0,round(v*50/12)))
    d['trust_cap']=50
    d.pop('day',None)
    d['revision']=d.get('revision',0)+1

def pledge_limit(s,c):
    from slay_overmind import has
    return 2 if has(s,c,'sequence') else 1

def selected_pledges(s,c,d,available):
    return list(dict.fromkeys(i for i in d.get('pledges',[]) if type(i) is int and 0<=i<available
                and d.get('trust',{}).get(str(i),0)>=35))[:pledge_limit(s,c)]

# Fixed, non-legendary catalog upgrades, applied without stacking purchased levels.
CONTACT_TECH=(
 (('战机射程','AresClassWeaponsSystemViking'),('智能伺服系统','MultiTaskMAFServosViking')),
 (('涡流炮弹','MaelstromRounds'),('激光瞄准系统','LaserTargetingSystemSiegeTank')),
 (('强化纳米修复','ScienceVesselResearchAdditionalNano'),('防御矩阵','ScienceVesselDefensiveMatrix')),
 (('战斗护盾','CombatShield'),('磁轨弹药','MagrailMunitionsMarine')),
 (('穿刺弹','ImpalerRounds'),('永久隐形','PermanentCloakSpectre')),
 (('稳定剂医疗包','StabilizerMedPacks'),('自适应医疗包','AdaptiveMedPacks')),
 (('动能泡沫','MarauderLifeBoost'),('磁轨弹药','MagrailMunitionsMarauder')),
 (('离子推进器','VultureIonThrusters'),('自动维修','VultureAutoRepair')),
 (('闪现','DarkTemplarBlinkUpgrade'),('暗影卫士训练','DarkTemplarShadowGuardTraining')),
 (('奇点充能','DragoonRange'),('护盾容量','ZealotShieldCapacity')),
 (('附属甲壳','HotSHydraliskHealth'),('神经胶质重组','HotSRoachSpeed')),
 (('激光瞄准系统','LaserTargetingSystemThor'),('快速装填','ThorRapidReload')),
 (('浓缩喷吐','InfestedDiamondbackConcentratedSpew'),('狂暴酶','InfestedDiamondbackViolentEnzymes')),
)
TECH_THRESHOLDS=(15,35)

ESCORTS=('VikingFighter:2','SiegeTank:1','ScienceVessel:1','WarPig:4','Spectre:2','Medic:4',
         'MarauderMengsk:1','Vulture:3','DarkTemplarShakuras:2','Dragoon:3 ZealotAiur:2','Hydralisk:4 Roach:2','Odin:1','StukovInfestedDiamondBack:2')
SPECIAL=(
 ('护盾容量','ZealotShieldCapacity'),('暗影恢复','VoidStalkerBlinkShieldRestore'),
 ('黑暗圣堂武士闪现','DarkTemplarBlinkUpgrade'),('强化屏障','ImmortalImprovedBarrier'),
 ('硬化甲壳','HotSZerglingHealth'),('附属甲壳','HotSHydraliskHealth'),('骨板','ChitinousPlating'))
for _idx,(_title,_upgrade) in enumerate(SPECIAL):
    TECH['ally'+str(_idx)]=(_title,160,'为'+NAMES[CONTRACTS[2951+_idx][1]]+'解锁专属科技「'+_title+'」。')
def assign(ctx,bid,count=6):
    return random.Random(f"{ctx.slay_config.get('run_seed')}:patron:{bid}").randrange(count)

def penalty(d,b):
    return int(b['penalty'])//(2 if 'insurance' in d.get('tech',[]) else 1)

def describe(ctx,d,b):
    i=b.get('patron',assign(ctx,b['id']))
    return dict(b,patron=i,contact=CONTACTS[i],portrait=PORTRAITS[i],
                trust=min(50-d.get('trust',{}).get(str(i),0),
                          2*b['tier']+2*int('trust' in d.get('tech',[]))+2*int(b.get('priority',False))),
                penalty=penalty(d,b))

def _raise_trust(s,ctx,d,k,value,rooms):
    rep=d.setdefault('trust',{})
    before=rep.get(k,0)
    rep[k]=value
    refund=0
    i=int(k)
    for j,need in enumerate(TECH_THRESHOLDS):
        if not before < need <= value:
            continue
        key=CONTACT_TECH[i][j][1]
        settled=d.setdefault('contact_tech_settled',[])
        if key in settled:
            continue
        settled.append(key)
        item=CONTACT_ITEMS[i][j]
        contract=any(item==name and 'ally'+str(n) in d.get('tech',()) for n,name in enumerate(SPECIAL_ITEMS))
        if contract or s._logic_owned_item_counts(ctx).get(item,0)>0:
            # No run modifiers, temporary sales or repeat-purchase premiums.
            refund+=s.price_for_item(item)*4//5
    if refund:
        rooms['credit_bonus']=rooms.get('credit_bonus',0)+refund
    return refund


def fulfill(s,ctx,d,b,rooms):
    from slay_raynor_bounty import CREDIT_REWARDS
    r=describe(ctx,d,b)
    rep=d.setdefault('trust',{})
    k=str(r['patron'])
    gain=min(50-rep.get(k,0),r['trust'])
    refund=_raise_trust(s,ctx,d,k,rep.get(k,0)+gain,rooms)
    bonus=CREDIT_REWARDS[b['tier']]//5 if 'broker' in d.get('tech',[]) else 0
    rooms['credit_bonus']=rooms.get('credit_bonus',0)+bonus
    return f" · {r['contact']}好感 +{gain}" + (f" · 谈判 +{bonus} 军费" if bonus else "") + (f" · 重复科技补偿 +{refund} 军费" if refund else "")

def description(manifest):
    if manifest.startswith('@'):
        return manifest[1:]
    troops = []
    for pair in manifest.split():
        unit, count = pair.split(':')
        measure = '台'
        if unit in ('Marine','Medic','Marauder','WarPig','HammerSecurity','Spectre','MarineMengsk','MedicMengsk','MarauderMengsk','DarkTemplarShakuras','ZealotAiur','Firebat'):
            measure = '名'
        elif unit in ('Zergling','Baneling','Roach','Hydralisk','Queen','Ultralisk','Mutalisk','Corruptor'):
            measure = '只'
        elif unit in ('Medivac','VikingFighter','Raven','DuskWing','HelsAngelFighter','Wraith','Banshee','PhoenixAiur','StukovInfestedBanshee','InfestedDuskWing','SILiberator'):
            measure = '架'
        elif unit in ('Battlecruiser','ScienceVessel','VoidRayShakuras','CarrierAiur'):
            measure = '艘'
        elif unit in ('Diamondback','Vulture','Hellion','StukovInfestedDiamondBack'):
            measure = '辆'
        troops.append(f'{count} {measure}{NAMES[unit]}')
    roster = '、'.join(troops[:-1]) + ('和 ' if len(troops)>1 else '') + troops[-1]
    return f'在目标位置空投 {roster}。援军不占人口，自动进攻，持续至阵亡。'


UNIT_ICONS = {
    'Shock Division': 'btn-unit-terran-siegetankmengsk.png',
    'Bulwark Company': 'btn-unit-terran-goliath-mengsk.png',
    'Void Ray': 'btn-unit-voidray-aiur.png',
    'Phoenix': 'btn-unit-protoss-phoenix.png',
    'Hammer Securities': 'btn-unit-terran-maraudermercenary.png',
    'Infested Banshee': 'btn-unit-zerg-infestedbanshee.png',
    'Infested Dusk Wing': 'btn-unit-terran-bansheemercenary.png',
    'Aegis Guard': 'btn-unit-terran-maraudermengsk.png',
    'Banshee': 'btn-unit-terran-banshee.png',
    'Battlecruiser': 'btn-unit-terran-battlecruiser.png',
    'Carrier': 'btn-unit-protoss-carrier.png',
    'Dark Templar': 'btn-unit-protoss-darktemplar.png',
    'Diamondback': 'btn-unit-terran-cobra.png',
    'Dusk Wings': 'btn-unit-terran-bansheemercenary.png',
    'Firebat': 'btn-unit-terran-firebat.png',
    'Goliath': 'btn-unit-terran-goliath.png',
    "Hel's Angel": 'btn-unit-terran-vikingmercenary-fighter.png',
    'Hellbat (Hellion Morph)': 'btn-unit-terran-hellionbattlemode.png',
    'Hellion': 'btn-unit-terran-hellion.png',
    'Hercules': 'btn-unit-terran-hercules.png',
    'Hydralisk': 'btn-unit-zerg-hydralisk.png',
    'Immortal': 'btn-unit-protoss-immortal.png',
    'Infested Diamondback': 'btn-unit-zerg-infesteddiamondback.png',
    'Infested Siege Breaker': 'btn-unit-terran-siegetankmercenary-tank.png',
    'Marauder': 'btn-unit-terran-marauder.png',
    'Marine': 'btn-unit-terran-marine.png',
    'Medic': 'btn-unit-terran-medic.png',
    'Medivac': 'btn-unit-terran-medivac.png',
    'Mutalisk': 'btn-unit-zerg-mutalisk.png',
    'Raven': 'btn-unit-terran-raven.png',
    'Reaper': 'btn-unit-terran-reaper.png',
    'Siege Breaker': 'btn-unit-terran-siegetankmercenary-tank.png',
    'Siege Tank': 'btn-unit-terran-siegetank.png',
    'Son of Korhal': 'btn-unit-terran-marine-mengsk.png',
    'Spartan Company': 'btn-unit-terran-goliathmercenary.png',
    'Spectre': 'btn-unit-terran-spectre.png',
    'Stalker': 'btn-unit-protoss-stalker.png',
    'Thor': 'btn-unit-terran-thor.png',
    'Ultralisk': 'btn-unit-zerg-ultralisk.png',
    'Viking': 'btn-unit-terran-vikingfighter.png',
    'Vulture': 'btn-unit-terran-vulture.png',
    'War Pig': 'btn-unit-terran-marinemercenary.png',
    'Widow Mine': 'btn-unit-terran-widowmine.png',
    'Wraith': 'btn-unit-terran-wraith.png',
    'Zealot': 'btn-unit-protoss-zealot.png',
    'Zergling': 'btn-unit-zerg-zergling.png',
}
TECH_ICONS = {
    'intel': 'btn-ability-terran-scannersweep.png',
    'broker': 'btn-research-terran-microfiltering.png',
    'insurance': 'btn-techupgrade-terran-combatshield-color.png',
    'arms': 'btn-research-terran-orbitaldepots.png',
    'liaison': 'btn-research-terran-commandcenterreactor.png',
    'discount': 'btn-building-nova-orbitalcommand.png',
    'armor': 'btn-research-terran-vanadiumplating.png',
    'bulk': 'btn-unit-terran-hercules.png',
    'fast': 'btn-upgrade-terran-medivacemergencythrusters.png',
    'deal': 'btn-research-terran-orbitalstrikerally.png',
    'sponsorship': 'btn-tips-mercenary.png',
    'trust': 'btn-unit-terran-medic.png',
    'friends': 'btn-research-terran-ultracapacitors.png',
    'ally0': 'btn-shield-capacity.png',
    'ally1': 'btn-ability-protoss-blinkshieldrestore.png',
    'ally2': 'btn-ability-protoss-stealth-blink.png',
    'ally3': 'btn-ability-protoss-barrier-upgraded.png',
    'ally4': 'btn-upgrade-zerg-hardenedcarapace.png',
    'ally5': 'btn-upgrade-zerg-ancillaryarmor.png',
    'ally6': 'btn-upgrade-zerg-chitinousplating.png',
}

def english_roster(manifest):
    plurals = {
        'MarineMengsk': 'Sons of Korhal', 'Colossus': 'Colossi', 'Roach': 'Roaches',
        'PhoenixAiur': 'Phoenixes', 'GoliathMengsk': 'Bulwark Companies',
    }
    collective = {'SpartanCompany', 'DarkTemplarShakuras', 'HammerSecurity',
                  'DuskWing', 'MedicMengsk', 'MarauderMengsk', 'SiegeTankMengsk'}
    troops = []
    for pair in manifest.split():
        unit, count = pair.split(':')
        name = EN_UNITS[unit]
        if count != '1' and unit not in collective:
            name = plurals.get(unit, name + 's')
        troops.append(f'{count} {name}')
    return ' and '.join([', '.join(troops[:-1]), troops[-1]]) if len(troops)>1 else troops[0]


def catalog(rows):
    icons={r['id']:r['icon'] for r in rows}
    for index,(i,q,icon,name,group) in DROPS.items():
        desc=description(group)
        english = EN_BUFFS[index] if group.startswith('@') else (
            f'Deploy {english_roster(group)}. Reinforcements cost no supply and attack independently until destroyed.')
        yield dict(id=index,name=dict(zhCN=name,enUS=EN_TITLES[index]),description=dict(zhCN=desc,enUS=english),
                   quality=q,icon=icons[icon] if group.startswith("@") else "icons/"+UNIT_ICONS[EN_UNITS[group.split(":")[0]]],target='instant' if group.startswith('@') and index not in POINT_OPERATIONS else 'point',
                   commanders=['raynor'],cantina=True,relic_races=[])


def pool(s,c,d):
    rep=d.get('trust',{})
    tech=d.get('tech',[])
    available=unlocked_count(s,c)
    from slay_commanders import RAYNOR_UNITS
    from slay_assets_resolver import item_icon_index
    from slay_zhcn import tr
    owned=s._logic_owned_item_counts(c)
    for unit in RAYNOR_UNITS:
        if owned.get(unit,0) or unit not in s._item_table():continue
        yield 'recruit:'+unit,dict(title=tr(unit),price=150,
            desc='解锁该兵种，本次旅程可在对应建筑中训练。',kind='单位',icon='assets/icons/'+item_icon_index()[unit])
    for key,(title,cost,desc) in TECH.items():
        if key in ('fast','deal','friends') and not any(k in CONTRACTS for k in d.get('contracts',[])):continue
        if key.startswith('ally') and (available==6 or 2951+int(key[4:]) not in d.get('contracts',[])):continue
        if key not in tech:
            yield key,dict(title=title,price=cost,desc=desc,kind='科技',icon='assets/icons/'+TECH_ICONS[key])
    for k,(i,q,icon,name,manifest) in DROPS.items():
        if i>=available or rep.get(str(i),0)<QUALITY_NEED[q]:continue
        price=(0,70,140,230,350)[q]
        if rep.get(str(i),0)>=50:price=price*4//5
        yield str(k),dict(title=name,price=price*9//10 if 'discount' in tech else price,kind='支援',
            quality=q,contact=CONTACTS[i],desc=description(manifest),icon=icon)

def victory_draft(s,c,mid):
    from slay_raynor_bounty import enabled,state
    from slay_adventure_gear import kind_enabled,POTION
    if not enabled(c) or not kind_enabled(c,POTION):return []
    d=state(s,c)
    choices=[int(k) for k,row in pool(s,c,d) if row['kind']=='支援']
    rng=random.Random(f"{c.slay_config.get('run_seed')}:cantina-victory:{mid}")
    result=[]
    for _ in range(3):
        weights=[(0,8,5,3,1)[DROPS[k][1]] for k in choices]
        pick=rng.choices(choices,weights=weights)[0]
        result.append(pick)
        choices.remove(pick)
    return result


def claim_draft(s,c,key,code):
    from slay_expedition import records
    from slay_adventure_gear import gear
    from slay_raynor_bounty import enabled
    if not enabled(c):return False
    def apply():
        ledger=records(s,c)['battle_supplies']
        drafts=ledger.get('cantina_drafts',{})
        if code not in drafts.get(key,()):return False
        effect='tactical_'+str(code)
        bag=gear(s,c)['support']
        if len(bag)<6:bag.append(effect)
        else:ledger.setdefault('stored_potions',{})['commander:cantina:'+key]=effect
        ledger['history'][key]['cantina']=effect
        del drafts[key]
        return True
    return transaction(s,c,apply)


def stock(s,c,d,cycle,nonce,locked):
    offers=dict(pool(s,c,d))
    keep=[k for k in locked if k in offers]
    rng=random.Random(f"{c.slay_config.get('run_seed')}:cantina:{cycle}:{nonce}")
    for kind,n in [('科技',2),('支援',3+int('arms' in d.get('tech',[])))]:
        need=n-sum(offers[k]['kind']==kind for k in keep)
        choices=[k for k,r in offers.items() if r['kind']==kind and k not in keep]
        if need>0:keep.extend(rng.sample(choices,min(len(choices),need)))
    units=[k for k,r in offers.items() if r['kind']=='单位']
    if units and not any(k in units for k in keep) and rng.random()<0.35:
        keep.append(rng.choice(units))
    return keep

# The campaign upgrade ID is the identity, including contract/trust overlaps.
CONTACT_ITEMS = (
    ("Phobos-Class Weapons System (Viking)", "Smart Servos (Viking)"),
    ("Maelstrom Rounds (Siege Tank)", "Laser Targeting System (Siege Tank)"),
    ("Improved Nano-Repair (Science Vessel)", "Defensive Matrix (Science Vessel)"),
    ("Combat Shield (Marine)", "Magrail Munitions (Marine)"),
    ("Impaler Rounds (Spectre)", "Nyx-Class Cloaking Module (Spectre)"),
    ("Stabilizer Medpacks (Medic)", "Adaptive Medpacks (Medic)"),
    ("Kinetic Foam (Marauder)", "Magrail Munitions (Marauder)"),
    ("Ion Thrusters (Vulture)", "Jerry-Rigged Patchup (Vulture)"),
    ("Blink (Dark Templar/Avenger/Blood Hunter)", "Shadow Guard Training (Dark Templar/Avenger/Blood Hunter)"),
    ("Singularity Charge (Dragoon)", "Shield Capacity (Zealot/Sentinel/Centurion)"),
    ("Ancillary Carapace (Hydralisk)", "Glial Reconstitution (Roach)"),
    ("Laser Targeting System (Thor)", "Rapid Reload (Thor)"),
    ("Concentrated Spew (Infested Diamondback)", "Violent Enzymes (Infested Diamondback)"),
)
SPECIAL_ITEMS = (CONTACT_ITEMS[9][1], "Phase Reactor (Stalker)", CONTACT_ITEMS[8][0],
                 "Improved Barrier (Immortal)", "Hardened Carapace (Zergling)",
                 CONTACT_ITEMS[10][0], "Chitinous Plating (Ultralisk)")
BAR_RESEARCH = frozenset(SPECIAL_ITEMS).union(*CONTACT_ITEMS)
FIELD_TECH = frozenset(("armor", "bulk", "fast", "deal", "friends"))


def _contact_grants(d, available):
    # A settled receipt prevents another payout but is not a second tech level.
    # Old runs can have trust without any receipts.
    trust = d.get("trust", {})
    for i in range(available):
        for j, need in enumerate(TECH_THRESHOLDS):
            if trust.get(str(i), 0) >= need:
                yield i, j


def _combat_grants(d, available):
    # Old contracts can name the same upgrade as a contact. Keep both sources
    # in the UI, but set only one of the two native research bits.
    contacts = {CONTACT_ITEMS[i][j]:(i,j) for i,j in _contact_grants(d,available)}
    contracts = {item:i for i,item in enumerate(SPECIAL_ITEMS)
                 if available > 6 and "ally"+str(i) in d.get("tech", ()) and item not in contacts}
    return contacts, contracts


def armory_grants(s, c, mid=None):
    """Combat-only unlocks applied by RyLearn, separate from paid item counts."""
    from slay_raynor_bounty import enabled, state
    if not enabled(c):
        return set()
    d = state(s, c)
    available = unlocked_count(s,c) if mid is None else (6 if _mission_act(s,c,mid) < 2 else len(CONTACTS))
    contacts, contracts = _combat_grants(d,available)
    return contacts.keys() | contracts.keys()


def technology_ledger(s, d, available):
    from slay_assets_resolver import item_icon_index
    from slay_zhcn import tr
    icons = item_icon_index()
    rows = {}
    for key in dict.fromkeys(d.get("tech", ())):
        if key not in TECH:
            continue
        title, _, desc = TECH[key]
        icon = TECH_ICONS[key]
        canonical = ""
        if key.startswith("ally"):
            if available <= 6:
                continue
            index = int(key[4:])
            key = SPECIAL[index][1]
            canonical = SPECIAL_ITEMS[index]
            desc = tr(s.shop_entry_description(canonical))
        rows[key] = dict(id=key, name=title, desc=desc, icon="assets/icons/"+icon, item=canonical,
            group="部队强化" if canonical or key in FIELD_TECH else "酒馆经营", source="游骑兵酒馆")
    for i, j in _contact_grants(d, available):
        title, key = CONTACT_TECH[i][j]
        item = CONTACT_ITEMS[i][j]
        source = CONTACTS[i]
        if key in rows:
            source = rows.pop(key)["source"]+" · "+source
        rows[key] = dict(id=key, name=title, desc=tr(s.shop_entry_description(item)),
                         icon="assets/icons/"+icons[item], item=item, group="人脉科技", source=source)
    return list(rows.values())


def armory_technologies(s, c):
    from slay_raynor_bounty import enabled, state
    if not enabled(c):
        return []
    return [r for r in technology_ledger(s, state(s,c), unlocked_count(s,c)) if r["group"] != "酒馆经营"]


def snapshot(s,c):
    from slay_raynor_bounty import state,enabled,max_active
    from slay_adventure_gear import gear,kind_enabled,POTION
    from slay_tactical_supplies import entries
    if not enabled(c):return {}
    d=state(s,c)
    cycle=int(s.victory_count(c))
    tech=d.get('tech',[])
    rep=d.get('trust',{})
    nonce=d.get('roll',0) if d.get('day')==cycle else 0
    locked=d.get('locked',[])
    keys=d['shelf'] if d.get('day')==cycle else stock(s,c,d,cycle,nonce,locked)
    offers=dict(pool(s,c,d))
    icons=dict(entries())
    count=len(gear(s,c)['support'])
    cash=s.credits(c)
    actions={}
    def button(op,k='',price=0,reason=''):
        token=f'bar:{cycle}:{d.get("revision",0)}:{op}:{k}'
        if not reason and price and cash<price:reason='军费不足'
        if not reason:actions[token]=[op,k,price]
        return dict(token=token,price=price,reason=reason)
    goods=[]
    for k in keys:
        if k not in offers: continue
        r=offers[k]
        reason=''
        if r['kind']=='支援':
            r['icon']='assets/'+icons[int(k)]['icon']
            reason='支援已满' if count>=6 else '' if kind_enabled(c,POTION) else '支援未启用'
        goods.append(dict(r,buy=button('take',k,r['price'],reason),lock=button('lock',k),locked=k in locked))
    developer=bool(c.slay_config.get('developer_mode'))
    contacts=[]
    from slay_assets_resolver import item_icon_index
    item_icons=item_icon_index()
    available=unlocked_count(s,c)
    chosen=selected_pledges(s,c,d,available)
    for i,name in enumerate(CONTACTS):
        k=str(i)
        v=rep.get(k,0)
        level=sum(v>=t for t in LEVELS)-1
        locked_reason='边缘星区解锁' if i>=available else ''
        reason=locked_reason or ('已满级' if v>=50 else '')
        pledge_reason=locked_reason or ('需要 35 好感度' if v<35 else '')
        if len(chosen)==2 and i not in chosen and not pledge_reason:pledge_reason='请先撤下一份承诺'
        focus_reason=locked_reason or ('需要 5 好感度' if v<5 else '')
        unlock=[]
        for code,(j,q,_,title,_) in DROPS.items():
            if j!=i:continue
            order=None
            if not locked_reason and v>=max(25,QUALITY_NEED[q]):
                blocked='本层已订货' if d.get('ordered')==cycle else '支援已满' if count>=6 else '' if kind_enabled(c,POTION) else '支援未启用'
                order=button('order',str(code),offers[str(code)]['price'],blocked)
            test=button('test',str(code),0,'支援已满' if count>=6 else '') if developer else None
            unlock.append(dict(name=title,quality=q,test=test,need=QUALITY_NEED[q],order=order,desc=description(DROPS[code][-1])))
        escort=[]
        for pair in ESCORTS[i].split():
            unit,n=pair.split(':')
            amount=int(n)*(2 if v>=50 and unit!='Odin' else 1)
            if 'bulk' in tech:amount+=amount//4
            label={'Dragoon':'艾尔龙骑士','ZealotAiur':'艾尔狂热者','Odin':'奥丁'}.get(unit) or NAMES[unit]
            escort.append(f'{label} ×{amount}')
        levels=[button('level',f'{i}-{value}') for value in LEVELS] if developer else []
        contacts.append(dict(testLevels=levels,pledge=button('pledge',k,0,pledge_reason),chosen=not locked_reason and i in chosen,
            research=[dict(need=need,name=item[0],icon="assets/icons/"+item_icons[CONTACT_ITEMS[i][j]])
                      for j,(need,item) in enumerate(zip(TECH_THRESHOLDS,CONTACT_TECH[i]))],
            locked=bool(locked_reason),focus=button('focus',k,0,focus_reason),focused=not locked_reason and d.get('focus')==i,
            cooldown=240 if i==11 else (180 if v>=50 else 120),odin=i==11,promise=PLEDGES[i][0],effect=PLEDGES[i][2],portrait=PORTRAITS[i],
            escort='、'.join(escort),name=name,faction=FACTIONS[i],value=v,level=level,
            unlock=sorted(unlock,key=lambda u:u['need']),giftGain=int(v<50),
            gift=button('gift',k,GIFT_PRICES[level] * (4 if 'sponsorship' in tech else 5) // 5,reason)))
    cap=max_active(s,c)
    return dict(pledgeLimit=pledge_limit(s,c),goods=goods,contacts=contacts,actions=actions,slots=cap,count=count,
        upgrades=technology_ledger(s,d,available),
        allies=[NAMES[CONTRACTS[k][1]] for k in d.get('contracts',[]) if k in CONTRACTS and CONTRACTS[k][0]<available],
        expand=button('expand','',(120,240,400,0)[cap-2],'已满级' if cap>=5 else ''),
        refresh=button('refresh','',0 if nonce==0 and 'liaison' in tech else min(160,60+nonce*20)))

def buy(s,c,token):
    from slay_raynor_bounty import state,enabled,max_active
    from slay_adventure_gear import gear
    if not enabled(c):return False
    def apply():
        quote=snapshot(s,c)['actions'].get(token)
        if not quote:return False
        op,k,cost=quote
        d=state(s,c)
        cycle=int(s.victory_count(c))
        # Clear obsolete unit offers on the next successful transaction.
        valid_keys=set(dict(pool(s,c,d)))
        for field in ('locked','shelf'):
            if field in d:
                d[field]=[key for key in d[field] if key in valid_keys]
        locked=d.setdefault('locked',[])
        if d.get('day')!=cycle:
            d.update(day=cycle,roll=0,shelf=stock(s,c,d,cycle,0,locked))
        if op=='expand':d['max_slots']=max_active(s,c)+1
        elif op=='pledge':
            chosen=selected_pledges(s,c,d,unlocked_count(s,c))
            if int(k) in chosen:chosen.remove(int(k))
            elif len(chosen)==2:return False
            else:chosen=(chosen+[int(k)])[-pledge_limit(s,c):]
            d['pledges']=chosen
        elif op=='focus':
            if d.get('focus')==int(k):d.pop('focus')
            else:d['focus']=int(k)
        elif op=='level':
            who,value=k.split('-')
            d.setdefault('trust',{})[who]=int(value)
            if int(value)<35:d['pledges']=[i for i in d.get('pledges',[]) if i!=int(who)]
            if int(value)<5 and d.get('focus')==int(who):d.pop('focus')
        elif op=='test':
            gear(s,c)['support'].append('tactical_'+k)
        elif op=='order':
            gear(s,c)['support'].append('tactical_'+k)
            d['ordered']=cycle
        elif op=='gift':
            rep=d.setdefault('trust',{})
            _raise_trust(s,c,d,k,min(50,rep.get(k,0)+1),s.state(c).setdefault('rooms',{}))
        elif op=='refresh':
            d['roll']+=1
            d['shelf']=stock(s,c,d,cycle,d['roll'],locked)
        elif op=='lock':
            if k in locked:locked.remove(k)
            else:locked.append(k)
        elif op=='take':
            if k.startswith('recruit:'):
                from slay_features import award
                unit=k.split(':',1)[1]
                award(s,c,[unit])
                if not s.state(c).get('purchases',{}).get(unit):return False
            elif k in TECH:d.setdefault('tech',[]).append(k)
            else:gear(s,c)['support'].append('tactical_'+k)
            d['shelf'].remove(k)
            if k in locked:locked.remove(k)
        else:return False
        rooms=s.state(c).setdefault('rooms',{})
        rooms['credit_bonus']=rooms.get('credit_bonus',0)-cost
        d['revision']=d.get('revision',0)+1
        return True
    return bool(transaction(s,c,apply))

def _mission_act(s,c,mid):
    return 1+int(s.state(c).get('endless',{}).get('floor',0))//4 if s.endless_mode(c) else node_act(s.node(c,mid) or {})


def commands(s,c,d,mid):
    act=_mission_act(s,c,mid)
    flags=sum(1<<i for i,k in enumerate(('armor','bulk','fast','deal','friends')) if k in d.get('tech',[]))
    roster=sum(1<<(k-2951) for k in d.get('contracts',[]) if k in CONTRACTS)
    available=6 if act<2 else len(CONTACTS)
    chosen=selected_pledges(s,c,d,available)
    if act<2:roster=0
    pledges=sum(1<<i for i in chosen)
    for i in chosen:
        if d['trust'][str(i)]>=50:flags|=32 if len(chosen)==1 else 1<<(6+i)
    contacts,contracts=_combat_grants(d,available)
    grants=sum(1<<(2*i+j) for i,j in contacts.values())
    research=sum(1<<i for i in contracts.values())
    return [f'?SlayBounty bar {max(1,min(3,act))} {flags} {roster} {pledges} {research} {grants}']


def requires_vision(kind):
    # Orbital Target Lock provides its own reconnaissance, like Scanner Sweep.
    return kind in DROPS and kind != 2904 and (
        kind in POINT_OPERATIONS or not DROPS[kind][-1].startswith('@'))


def dispatch():
    """Emit native manifests and enlistment prices from the launcher catalog."""
    lines=['include "Scripts/SpireRaynor"', 'bool RyDeploy(int p, int k, point at) {','    bool ok = false;']
    for key,(*_,group) in DROPS.items():
        if group.startswith('@'):continue
        lines.append(f'    if (k == {key}) {{')
        for pair in group.split():
            unit,n=pair.split(':')
            lines.append(f'        if (RyDrop(p,"AP_{unit}",{n},at,true, false)) {{ ok = true; }}')
        contact=DROPS[key][0]
        arrival='SpireTacticalRecallIn' if contact in (8,9) else 'SpireZergPod' if contact in (10,12) else 'SpireRyLanding'
        lines.append(f'        if (ok) {{ PlayerCreateEffectPoint(p,"SpireRySignal",at); PlayerCreateEffectPoint(p,"{arrival}",at); }}')
        lines.append('        return ok; }')
    lines+=['    return false;', '}', 'void RyEscort(int p,point at,int mask) {']
    lines.append('    int multiplier; bool sent; fixed now=GameGetMissionTime();')
    for i,group in enumerate(ESCORTS):
        gate=' && RyOdinAvailable(p)' if i==11 else ''
        lines.append(f'    if ((mask & {1<<i})!=0 && now>=ryEscortReady[{i}]{gate}) {{')
        lines.append('        sent=false; multiplier=1;')
        if i!=11:
            lines.append(f'        if (RyHas(32) || RyHas({1<<(6+i)})) {{ multiplier=2; }}')
        for pair in group.split():
            link,n=pair.split(':')
            lines.append(f'        if (RyDrop(p,"AP_{link}",{n}*multiplier,at,true,true)) {{ sent=true; }}')
        lines.append(f'        if (sent) {{ ryEscortReady[{i}]=now+RyEscortDelay({i}); }}')
        lines.append('    }')
    lines+=['}', 'void RyResearch(int p,int mask) {']
    for i,(_,key) in enumerate(SPECIAL):
        lines.append(f'    if ((mask & {1<<i})!=0) {{ RyLearn(p,"AP_{key}"); }}')
    lines.append('    mask=DataTableGetInt(true,"RyGrants");')
    for i,row in enumerate(CONTACT_TECH):
        for j,(_,key) in enumerate(row):
            lines.append(f'    if ((mask & {1<<(2*i+j)})!=0) {{ RyLearn(p,"AP_{key}"); }}')
    lines+=['}', 'void RySetup() {']
    for key,(_,unit,n,m,g,t) in CONTRACTS.items():
        lines.append(f'    RyRegister({key-2951},"AP_{unit}",{n},{m},{g},{t});')
    return ('\n'.join(lines+['}',''])).encode('utf8')
