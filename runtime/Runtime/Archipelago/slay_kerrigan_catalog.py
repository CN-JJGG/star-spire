"""Stable one-based indexes shared with SpireKerrigan*.galaxy. Append, never reorder."""
from pathlib import Path

ICONS = Path(__file__).with_name('slay_assets') / 'icons'
def icon(name):
    if '/' not in name and not name.startswith('btn-'):
        name = 'btn-ability-kerrigan-' + name
    return str(ICONS / (name + '.png'))

FIRST_SUPPORT = ('30 秒','开局','55 秒','50 秒','开局','60 秒','45 秒','击杀时或 40 秒')
QUEENS = (
 ('扎加拉','每40秒派出2只爆虫，有爆虫巢穴时改为4只。尖塔每60秒派出3只爆蚊。','进化腔每90秒孵化1只畸变体。爆虫、爆蚊和畸变体移速提高20%。','每180秒增援12只跳虫、6只爆虫、4只爆蚊和2只畸变体。','btn-unit-zerg-zagara-webby-twindrone'),
 ('尼雅德拉','率3只刺蛇和2只蟑螂守卫主巢，在场时提供8人口。每90秒全队恢复25%生命，刺蛇和蟑螂各补充1只，最多补至满编。尼雅德拉阵亡120秒后重生，期间卫队继续守家。','卫队扩至4只刺蛇和3只蟑螂，主动出击。生命低于30%时撤回主巢恢复。','增派1只潜伏者和1只雷兽，每180秒补足。撤回主巢时每类卫兵各补充1只。','btn-unit-zerg-queen'),
 ('克里莎','每90秒派出1只守护者，有利维坦时额外派出1只吞噬者。花费400晶体矿和250高能瓦斯可孵化一只由你操控的永久利维坦，与召唤共享1只上限。利维坦生命提高20%，每秒恢复3点。','每批固定派出1只守护者和1只吞噬者，有利维坦时再加1只守护者。利维坦生命加成提高至40%，每秒恢复5点。','利维坦每30秒使附近至多8个普通敌人停滞3秒并受到60点伤害，孵化至多6只巢虫。','btn-unit-zerg-leviathan'),
 ('洛卡尔','每75秒派出3只异龙。','每两批加入1只腐化者，每三批加入1只巢虫领主。','每240秒增援4只异龙、2只腐化者、1只巢虫领主和1只吞噬者。','btn-unit-zerg-mutalisk'),
 ('瑞罗斯','每150秒交替发动两种意志。侵略提高10%攻速与移速，再生提高1点护甲并每秒恢复1点生命。','额外轮换一种专精意志，强化空军、防御建筑、生产或能量恢复。','可固定任意一种意志，另一类意志继续轮换。','btn-unit-zerg-overseer'),
 ('纳可图尔','首座虫道网络免费且立即完成。每120秒开辟一条坑道，4秒后派出6只跳虫和2只蟑螂。坑道失效时，援军改从主巢出发。','坑道虫生命提高50%，额外派出1只虫后和2只刺蛇。','巨型坑道虫额外派出2只蟑螂和1只雷兽。','btn-building-zerg-nydusworm'),
 ('伊兹莎','每90秒提供125晶体矿、60高能瓦斯和3只幼虫。主巢周围已有18只幼虫时暂停补虫。','每次补给提高至175晶体矿和85高能瓦斯。','补给间隔缩短至75秒。','twindrones'),
 ('凯莉莎','非巢虫击杀普通作战单位有25%几率孵化巢虫（临时召唤物不计），每秒最多触发3次。议会巢虫同时最多16只。每120秒增援3名被感染的陆战队员。','巢虫孵化几率提高至35%。','每批增援提高至7名被感染的陆战队员。','broodlingnest'),
)
# The Evolution Chamber and point shop share council IDs and unlocks.
# These offers stay out of AP items and checkpoint draws. Seat 1 starts unlocked.
QUEEN_QUALITY = (0, 4, 5, 3, 5, 3, 4, 2)
QUEEN_TECH = {f'kh_queen::{i}': i for i in range(2, len(QUEENS)+1)}

THREATS = (
 (0,'逃亡者','开局240秒后帝国空投步兵，此后每300秒一次。'),
 (20,'虫群领袖','每240秒机械化空投，每360秒幽灵引导核打击。'),
 (50,'刀锋女王','每210秒由1至2星皇家卫队领军进攻，每270秒核打击。'),
 (75,'虫群主宰','每180秒进攻，每270秒核打击，每300秒斩首。皇家卫队升至2至3星，元首鬼影加入猎杀。'),
 (100,'星区霸主','每150秒远征军进攻，每240秒斩首，每270秒核打击，每600秒帝国旗舰参战。'),
)
FORMS = (
 ('原始刀锋女王','生命提高40%，武器伤害提高30%。每10秒首次跳击免费，获得原始咆哮。','leapingstrike'),
 ('灵能刀锋女王','能量上限提高200，技能伤害提高30%，普通技能冷却缩短20%。获得灵能奇点。','apocalypse'),
 ('虫群女皇','增加1个虫母席位，异虫生命提高15%，虫母增援数量提高25%。获得虫群降临。','malignantcreep'),
 ('虚空女王','护盾上限提高300，普通攻击额外造成10点伤害，对混合体伤害提高35%。获得虚空吞噬。','btn-unit-zerg-kerriganascended'),
)
GENES = (
 ('高密度肌肉','地面异虫移速提高8%。'),('强酸血液','地面异虫死亡时对附近敌人造成20点伤害。'),
 ('复合甲壳','异虫护甲提高1点。'),('过度繁殖','每训练8只普通异虫，额外孵化1只同类。'),
 ('共生组织','异虫在己方建筑8格内每秒额外恢复1点生命。'),('掠食器官','对生命低于30%的敌人伤害提高15%。'),
 ('灵能适应','异虫施法单位能量恢复提高20%。'),('空腔骨骼','空中异虫移速提高15%。'),
 ('深层潜伏','潜地时每秒额外恢复5点生命。'),('菌毯神经','菌毯上的异虫攻速提高10%。'),
 ('虚空抗性','受到混合体的伤害降低15%。'),('巨型化','巨型异虫生命提高20%。'),
)
# name, permanent occupation effect (or income bonus), spoils, preferred gene
WORLDS = (
 ('工业星球','领地收入每战再增加10军费','额外75军费',3),
 ('农业星球','开局增加2只工蜂，最多6只','下一战开局额外300晶体矿',5),
 ('军事星球','军团增加一支感染步兵队，最多3支，计入100人口','随机一件精良进攻支援品',6),
 ('原始星球','异虫生命提高3%，最多4层','额外1点异变',4),
 ('火山星球','地面异虫伤害提高3%，最多4层','一件火力支援品「爆蚊群」',2),
 ('冰封星球','异虫移速提高3%，最多4层','一件控制支援品「霉菌囊」',1),
 ('萨尔那加遗迹','能量恢复提高10%，最多4层','2次检查点重抽',7),
 ('帝国核心星球','领地收入每战再增加15军费','额外100军费',10),
 ('虚空侵蚀星球','混合体造成的伤害降低5%，最多4层','下一战受到混合体伤害降低25%',11),
)
# Stable one-based squad codes shared with SpireKerriganSwarm.galaxy.
SQUADS = (
 ('感染步兵队','被感染的陆战队员 ×5',25),
 ('感染突击队','被感染的平民 ×3、陆战队员 ×2',15),
 ('感染爆破队','爆炸感染体 ×3、陆战队员 ×2',15),
 ('感染重装队','畸变体 ×1、陆战队员 ×2',15),
 ('感染机械队','被感染的响尾蛇 ×1、陆战队员 ×2',12),
 ('感染航空队','被感染的女妖 ×1、陆战队员 ×2',10),
 ('感染攻城队','被感染的攻城坦克 ×1、陆战队员 ×2',8),
)
RELICS = (
 ('虫母王冠',4,'增加1个虫母席位。','btn-unit-zerg-queen'),
 ('原始精华',3,'每吞噬一颗星球，凯瑞甘额外提升2级。','btn-upgrade-zerg-abathur-biomass'),
 ('阿巴瑟的样本',2,'选择星球基因时多提供一个候选项。','btn-upgrade-zerg-abathur-incubationchamber'),
 ('破碎的帝国徽章',3,'每击杀一名围剿皇家卫队获得15军费，每战最多150。','fury'),
 ('利维坦心脏',4,'利维坦阵亡180秒后在主基地旁重生。','btn-unit-zerg-leviathan'),
 ('无尽饥饿',5,'每次吞噬均可选择一种基因，集齐后改为额外获得1点异变。','broodlingnest'),
 ('星球吞噬者',5,'每毁灭一颗星球，凯瑞甘额外提升2级并获得1点异变。持有期间毁灭4颗星球后获得一次稀有遗物三选一，每次旅程限一次。','apocalypse'),
 ('蒙斯克的恐惧',4,'帝国远征军的进攻间隔缩短20%。每击杀一名围剿指挥官额外获得65军费，每战最多计5名。','btn-commander-kerrigan'),
 ('万虫之母的印记',5,'可为一位尚未进化的在任虫母赋予印记，直接激活强化和终极能力。印记可收回。','wildmutation'),
 ('感染母体',4,'感染军团最大生命和伤害提高15%。每次感染时可从两支不同的小队中选择一支。','btn-ability-zerg-infestation'),
 ('虫群版图',4,'领地收入持续12场胜利，已有领地也会延长。每占领3颗星球额外获得1点异变。','btn-building-zerg-hive'),
)

RELICS_EN = (
    ("Broodmother's Crown", "Adds one seat to the Broodmother Council."),
    ("Primal Essence", "Kerrigan gains 2 additional levels for each planet she devours."),
    ("Abathur's Sample", "Offers one additional choice when selecting a planetary gene."),
    ("Broken Dominion Insignia", "Gain 15 credits per Royal Guard killed during Dominion raids, up to 150 per mission."),
    ("Heart of the Leviathan", "The Leviathan revives near your main base 180 seconds after it dies."),
    ("Endless Hunger", "Choose a gene on every devour. After all genes are learned, gain 1 extra mutation point instead."),
    ("World Eater", "Kerrigan gains 2 additional levels and 1 extra mutation point for each planet destroyed. Destroy 4 planets while held to draft a rare relic once per journey."),
    ("Mengsk's Fear", "Dominion expeditions arrive at 20% shorter intervals. Gain 65 extra credits for each expedition commander killed, up to 5 per mission."),
    ("Mother of the Swarm's Mark", "Mark an appointed broodmother that has not evolved to activate both her enhanced and ultimate abilities. You can withdraw the mark."),
    ("Infestation Matrix", "Infested squads have 15% more life and damage. Choose between two squads when infecting a world."),
    ("Swarm Territory", "Territory income lasts 12 victories. Every third occupied world grants 1 additional mutation point."),
)

def relic_entries():
    return {'kh_swarm_'+str(i):dict(name=dict(zhCN=n,enUS=RELICS_EN[i-1][0]),description=dict(zhCN=d,enUS=RELICS_EN[i-1][1]),
            effects=[],quality=q,price=(0,100,150,250,300,400)[q],commanders=['kerrigan'],
            mechanics={'kh_swarm':i,'unique':True},icon='icons/'+Path(icon(a)).name,authored_description=True)
            for i,(n,q,d,a) in enumerate(RELICS,1)}

# name, ranks, description, icon, native training id
TALENTS = (
 ('骨刃强化',3,'每级武器伤害提高4点。','leapingstrike',0),
 ('灵巧猎手',2,'每级移速提高6%。','psychicshift',0),
 ('狂怒',3,'连续攻击提高攻速，满级每层提高21%，最多4层。','fury',35),
 ('跳击进化',1,'跳击距离提高至9，伤害提高50，武器伤害提高10。','leapingstrike',1),
 ('灵能位移',1,'冲刺伤害提高25，能耗降低10，施放后移速提高25%，持续3秒。','psychicshift',2),
 ('猎杀本能',2,'对生命低于35%的敌人每级额外造成15%伤害。','btn-unit-zerg-ultralisk',0),
 ('撕裂',2,'攻击降低目标每级1点护甲，持续5秒。','btn-ability-zerg-dehaka-ultralisk-impalingstrike',0),
 ('连续猎杀',1,'跳击击杀普通敌人返还25点能量。','leapingstrike',1),
 ('刀锋风暴',1,'每第5次攻击对附近敌人造成75%武器伤害。','btn-ability-swarm-kerrigan-chainreaction',0),
 ('血腥盛宴',2,'每击杀一个敌人每级恢复15点生命。','btn-ability-zerg-dehaka-ultralisk-healingadaptation',0),
 ('无尽猎杀',1,'击杀精英后下次跳击免费。','leapingstrike',1),
 ('刀锋化身',1,'每90秒首次攻击触发刀锋化身，20秒内攻速提高35%，攻击附带范围伤害，跳击能耗降低25。','fury',1),
 ('灵能储备',3,'每级能量上限提高25。','abilityefficiency',0),
 ('能量循环',3,'每级能量恢复提高15%。','btn-upgrade-kerrigan-assimilationaura',0),
 ('动能冲击',1,'伤害提高100，额外对周围敌人造成50%溅射伤害。','kineticblast',7),
 ('粉碎勒握',1,'被控制的敌人受到伤害提高50%，英雄效果减半。','btn-ability-swarm-kerrigan-crushinggrip',8),
 ('连锁反应',1,'最多弹射6个敌人，每次造成15点伤害。','btn-ability-swarm-kerrigan-chainreaction',31),
 ('灵能过载',2,'每级技能伤害提高10%。','btn-upgrade-kerrigan-crushinggripwave',0),
 ('灵能回收',2,'技能击杀每级返还2点能量，每次施法最多恢复20点。','abilityefficiency',0),
 ('精神崩溃',1,'粉碎勒握结束时造成80点范围伤害。','btn-ability-swarm-kerrigan-crushinggrip',8),
 ('灵能回响',1,'动能冲击、粉碎勒握、愈合和野性突变累计每施放4次，额外触发一次效果。','psychicshift',0),
 ('天启',1,'天启伤害提高200。','apocalypse',3),
 ('毁灭余波',1,'天启留下持续6秒的灵能风暴。','apocalypse',3),
 ('灵能主宰',1,'每消耗300点能量，下一次动能冲击、粉碎勒握、愈合或野性突变返还能耗并重置冷却。','btn-unit-zerg-kerriganascended',0),
 ('虫群号令',3,'每级异虫生命提高4%。','heroicfortitude',0),
 ('快速孵化',3,'每级训练速度提高8%。','twindrones',0),
 ('野性突变',1,'持续时间增加5秒。','wildmutation',10),
 ('孵化爆虫',1,'距离提高3，能耗降低10，冷却缩短5秒。','btn-unit-zerg-baneling',11),
 ('愈合',1,'瞬间恢复量提高50，获得25%减伤，持续4秒。','btn-upgrade-zerg-abathur-improvedmend',9),
 ('虫群共鸣',2,'周围10格友军每级获得8%攻速。','malignantcreep',0),
 ('母巢呼唤',2,'虫母增援周期每级缩短8%。','twindrones',0),
 ('菌毯扩张',2,'每级菌毯蔓延速度提高50%。','malignantcreep',0),
 ('空投囊',1,'空投20只噬兽、5只屠猎者和3只雷兽。','droppods',5),
 ('召唤利维坦',1,'召唤永久利维坦，同时限1只。','btn-unit-zerg-leviathan',4),
 ('虫群重生',1,'每90秒重新孵化至多8只最近阵亡的普通异虫，持续30秒。','zerglingreconstitution',0),
 ('万虫之母',1,'增加1个虫母席位，所有在任虫母获得强化。扎加拉和洛卡尔的终极增援、克里莎的护航编队及纳可图尔的坑道援军抵达时，凯瑞甘恢复50点能量。','btn-unit-zerg-queen',0),
 ('强化甲壳',3,'每级护甲提高1点。','btn-unit-zerg-ultralisk-torrasque',0),
 ('再生组织',3,'每级生命恢复提高2点。','revive',0),
 ('英勇刚毅',1,'生命提高200，基础生命恢复提高200%。','heroicfortitude',33),
 ('变异甲壳',1,'获得200点护盾，造成伤害的30%转化为护盾，脱战后快速衰减。','btn-ability-stetmann-banelingmanashield',0),
 ('适应性甲壳',2,'连续受到同一敌人攻击时逐渐减伤，最高每级10%。','heroicfortitude',0),
 ('精华吸收',2,'每级获得5%武器生命吸取。','btn-upgrade-zerg-abathur-biomass',0),
 ('巨兽猎手',1,'击杀重型或巨型敌人恢复50点生命。','btn-unit-zerg-ultralisk',0),
 ('紧急蜕皮',1,'生命低于30%时移除霉菌滋生等减速效果，并获得300点护盾，持续6秒。冷却90秒。','revive',0),
 ('生物质储存',2,'凯瑞甘每击杀20名敌人，每级提高20点生命上限。每场战斗最多叠加50次。','btn-upgrade-zerg-abathur-biomass',0),
 ('重组肉体',1,'复活时间缩短40%。','revive',0),
 ('寄生重生',1,'每关首次受到致命伤害时进入虫茧，8秒后恢复50%生命。','btn-ability-zerg-ultralisk-revive',0),
 ('完美生物',1,'每损失10%生命获得3%减伤和5%恢复。低于30%生命时提高50%攻速8秒，冷却60秒。','btn-unit-zerg-ultralisk-torrasque',0),
)
