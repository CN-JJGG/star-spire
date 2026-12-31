"""Journey-scoped component designs, catalysis and native specimen stats."""
import random

# Each blueprint has its own mass budget. Duplicated back components take
# two sockets. Apply the base effect once and the dedicated twin bonus once.
SLOTS = "head crown arms extra back spine flanks legs".split()
GROUPS = {"head":"口器", "crown":"头冠", "arms":"前肢", "extra":"副肢",
          "back":"前背", "spine":"后背", "flanks":"体侧", "legs":"步足"}
#                    name        sockets  mass hp  mineral gas food time speed armor
FRAMES = {
    "drone":     ("工蜂",       "0247",   65,  40,  50,   0, 1, 12, 2.81, 0),
    "overlord":  ("王虫",       "1456",   90, 200, 100,   0,-8, 20, 0.90, 0),
    "roach":     ("蟑螂",       "0123467",135, 120,  75,  25, 2, 24, 2.25, 1),
    "hydralisk": ("刺蛇",       "012467",120,  95,  90,  40, 2, 23, 2.65, 0),
    "ravager":   ("破坏者",     "0134567",150,165, 110,  75, 3, 29, 2.35, 1),
    "mutalisk":  ("异龙",       "02456", 105, 120,  90,  70, 2, 25, 3.45, 0),
    "broodlord": ("巢虫领主",   "01456", 125, 240, 150, 100, 4, 37, 1.80, 2),
    "viper":     ("飞蛇",       "01345", 100, 145,  90,  90, 2, 26, 3.20, 0),
    "guardian":  ("守卫",       "0146",  105, 170, 100,  80, 3, 29, 2.25, 1),
    "devourer":  ("吞噬者",     "12346", 110, 190, 125,  80, 3, 30, 2.70, 2),
    "lurker":    ("潜伏者",     "023567",125, 165, 115,  65, 3, 28, 2.60, 1),
    "leviathan": ("利维坦",     "01234567",190,490, 300, 180, 7, 55, 1.95, 3),
    "brutalisk": ("莽兽",       "1234567",165,380, 220, 125, 5, 44, 2.40, 3),
    "swarmhost": ("虫群宿主",   "024567",145, 195, 120,  60, 3, 30, 2.30, 1),
}
AIR = {"mutalisk","broodlord","viper","guardian","devourer","leviathan","overlord"}


def sockets(body):
    return [SLOTS[int(i)] for i in FRAMES[body][1]]


def part(slot, name, icon, mesh, cost, price, trait, bonus, **effects):
    return dict(slot=slot, name=name, icon=icon, mesh=mesh, cost=cost, price=price,
                trait=trait, bonus=bonus, effects=dict.fromkeys(bonus,0) | effects)


PARTS = {
    "jaws": part("head","蟑螂酸颚","unit-zerg-roach","jaws",10,0,"远程攻击，近战和远程伤害 +10%",{"damage":5},damage=10),
    "spit": part("head","破坏者喷管","unit-zerg-ravager","jaws",30,170,"远程攻击，对重甲额外造成 8 点伤害",{"heavy":4},heavy=8),
    "siphon": part("head","飞蛇吸管","unit-zerg-viper","jaws",25,150,"远程攻击，每次命中为自身回复 5 点生命",{"drain":3},drain=5),
    "crest": part("crown","刺蛇头冠","unit-zerg-hydralisk","crest",20,0,"远程攻击，护甲 +1",{"range":0.5},armor=1),
    "sonar": part("crown","眼虫复眼","unit-zerg-overseer","crest",25,160,"远程攻击，获得 9 格反隐和视野 +2",{"sight":2},detector=9,sight=2),
    "needle": part("crown","潜伏者脊刺","unit-zerg-lurker","crest",30,180,"远程攻击，射程 +2，攻击速度 −10%",{"ranged":10},range=2,haste=-10),
    "claws": part("arms","工蜂螯钳","unit-zerg-drone","claws",15,0,"近战攻击，护甲 +1，攻速 +10%",{"hp":12},armor=1,haste=10),
    "sickles": part("arms","蟑螂镰肢","upgrade-zerg-hotstunnelingclaws","sickles",15,0,"近战攻击，近战距离 +0.5，攻速 +10%",{"melee":8},reach=0.5,haste=10),
    "hooks": part("arms","跳虫钩爪","unit-zerg-zergling","hooks",20,0,"近战攻击，攻速 +20%",{"haste":6},haste=20),
    "crusher": part("arms","畸变体重锤","unit-zerg-aberration","claws",30,165,"近战攻击，对建筑额外造成 18 点伤害",{"siege":9},siege=18),
    "tusks": part("extra","雷兽巨刃","unit-zerg-ultralisk","tusks",30,170,"近战攻击，近战伤害 +25%",{"melee":12},melee=25),
    "blades": part("extra","刺蛇双镰","upgrade-zerg-adaptivetalons","blades",25,150,"近战攻击，攻速 +25%",{"haste":7},haste=25),
    "fang": part("extra","剧毒獠牙","unit-zerg-ultralisk-noxious","tusks",25,155,"近战攻击，每击额外造成 4 点伤害并减速 20%，持续 2 秒",{"toxin":2},toxin=4,slow=20),
    "legs": part("legs","蟑螂步足","upgrade-zerg-hotsmetabolicboost","legs",15,0,"地面移动，移速 +10%。同时装有双翼时取较高值",{"hp":10},speed=10),
    "raptor": part("legs","迅猛虫弹足","unit-zerg-zergling-raptor","legs",25,125,"地面移动，移速 +35%，护甲 −1",{"speed":5},speed=35,armor=-1),
    "anchor": part("legs","雷兽支足","upgrade-zerg-chitinousplating","legs",25,145,"地面移动，生命 +50，移速 −10%",{"hp":20},hp=50,speed=-10),
    "optic": part("back","王虫感知囊","ability-zerg-overlord-oversight","optic",15,0,"视野 +3。感知囊本身不提供反隐",{"sight":1},sight=3),
    "wings": part("back","异龙双翼","unit-zerg-mutalisk","wings",30,0,"移速 +30%。无步足时升空，仅对空",{"speed":5},speed=30),
    "brood": part("spine","虫群孵化囊","unit-zerg-swarmhost","brood",35,165,"每秒额外回复 3 点生命",{"regen":1},regen=3),
    "shell": part("back","守卫背盾","unit-zerg-primalguardian","brood",30,180,"护甲 +2，生命 +20",{"hp":18},armor=2,hp=20),
    "chill": part("spine","感染者菌囊","unit-zerg-infestor","optic",25,155,"攻击减速 35%，持续 2 秒。与獠牙取较高值",{"slow":5},slow=35),
    "acid": part("flanks","双侧酸囊","ability-zerg-abathur-corrosivebilelarge","acid",20,130,"远程伤害 +20%，需口器或头冠",{"ranged":10},ranged=20),
    "volatile": part("flanks","爆虫反应囊","unit-zerg-baneling","acid",35,220,"攻击对目标周围 1.5 格的其他同层敌人造成 35% 伤害",{"splash":10},splash=35),
    "plating": part("flanks","不朽甲片","unit-zerg-ultralisk-torrasque","acid",30,185,"获得 45 点可再生护盾，脱战 5 秒后每秒恢复 3 点",{"shield":20},shield=45),
    "maw": part("head","潜伏者裂颚","unit-zerg-lurkertremor-izshabrood","maw",25,170,"远程攻击，对生物额外造成 7 点伤害",{"bio":3},bio=7),
    "beak": part("head","异龙钩喙","upgrade-zerg-viciousglaive","beak",20,155,"远程攻击，对轻甲额外造成 6 点伤害，攻速 +10%",{"light":2},light=6,haste=10),
    "horn": part("crown","破坏者棘角","upgrade-zerg-groovedspines","horn",30,190,"远程攻击，对机械额外造成 10 点伤害，射程 +0.5",{"mech":4},mech=10,range=.5),
    "diadem": part("crown","雷兽头盾","unit-zerg-ultralisk-remastered","diadem",30,170,"远程攻击，护甲 +2，射程 −1",{"shield":15},armor=2,range=-1),
    "rippers": part("arms","莽兽撕裂爪","unit-zerg-brutalisk","rippers",35,210,"近战攻击，附带 30% 溅射，攻击速度 −10%",{"cleave":10},cleave=30,haste=-10),
    "pincers": part("arms","巢虫领主翼钳","upgrade-zerg-monarchblades","pincers",20,160,"近战攻击，每次命中回复 3 点生命，近战距离 +0.5",{"drain":2},drain=3,reach=.5),
    "lances": part("extra","雷兽突刺","ability-zerg-dehaka-ultralisk-impalingstrike","lances",30,180,"近战攻击，近战距离 +1.5，攻击速度 −10%",{"melee":10},reach=1.5,haste=-10),
    "barbs": part("extra","潜伏者折镰","upgrade-zerg-tunnelingjaws","barbs",20,155,"近战攻击，每击额外造成 6 点伤害，护甲 −1",{"toxin":3},toxin=6,armor=-1),
    "greaves": part("legs","雷兽胫甲","upgrade-zerg-hardenedcarapace","greaves",30,160,"地面移动，护甲 +2，每秒额外回复 1 点生命",{"regen":.5},armor=2,regen=1),
    "spurs": part("legs","跳虫趾刺","ability-zerg-cliffjump-zergling","spurs",20,145,"地面移动，移速 +20%，攻速 +10%。与双翼取较高移速",{"haste":5},speed=20,haste=10),
    "vents": part("flanks","破坏者侧鳃","upgrade-zerg-explosiveglaive","vents",25,165,"射程 +1，攻击速度 +10%，生命 −10",{"ranged":8},range=1,haste=10,hp=-10),
    "mantle": part("flanks","莽兽侧甲","upgrade-zerg-ancillaryarmor","mantle",30,185,"生命 +30，护盾 +20，脱战 5 秒后每秒恢复 3 点护盾",{"hp":18},hp=30,shield=20),
    "sail": part("back","巢虫领主翼帆","unit-zerg-broodlord","sail",20,145,"攻击速度 +15%，视野 +1。翼帆不提供飞行",{"haste":5},haste=15,sight=1),
    "bulwark": part("back","雷兽背铠","unit-zerg-ultralisk-rcz","bulwark",35,195,"护甲 +1，生命 +70，攻击速度 −15%",{"hp":25},armor=1,hp=70,haste=-15),
    "tendrils": part("spine","王虫触须","unit-zerg-overlord@scbw","tendrils",20,160,"获得 6 格反隐，命中减速 15%，持续 2 秒。减速取最高值",{"sight":1},detector=6,slow=15),
    "rudder": part("spine","异龙尾槌","upgrade-zerg-pneumatizedcarapace","rudder",25,170,"近战距离 +0.5，近战和远程伤害 +12%",{"damage":5},reach=.5,damage=12),
    "proboscis": part("head","飞蛇蚀心吻","upgrade-zerg-abathur-abduct","proboscis",20,150,"远程攻击，对灵能单位额外造成 15 点伤害，视野 +1",{"psi":6},psi=15,sight=1),
    "salvo": part("head","刺蛇散棘颚","upgrade-zerg-concentrated-spew","salvo",30,180,"远程攻击，附带 22% 溅射，射程 −1",{"burst":8},burst=22,range=-1),
    "miner": part("head","工蜂筛食颚","upgrade-zerg-rapidgenesis","miner",15,115,"远程攻击，孵化节省 10 晶体矿，远程伤害 −15%",{"discount":5},discount=10,ranged=-15),
    "fan": part("crown","刺蛇扇冠","upgrade-zerg-hotsgroovedspines","fan",20,145,"远程攻击，射程 +1，近战距离 +0.5",{"ranged":8},range=1,reach=.5),
    "antenna": part("crown","王虫听须","upgrade-zerg-ventralsacs","antenna",20,155,"远程攻击，获得 7 格反隐，孵化时间缩短 10%",{"incubation":5},detector=7,incubation=10),
    "tiara": part("crown","利维坦骨冕","upgrade-zerg-pressurizedglands","tiara",35,210,"远程攻击，对建筑额外造成 18 点伤害，攻速 −10%",{"bombard":8},bombard=18,haste=-10),
    "reavers": part("arms","吞噬者裂腕","upgrade-zerg-abathur-devourer-corrosivespray","reavers",25,160,"近战攻击，对重甲额外造成 11 点伤害",{"pierce":5},pierce=11),
    "clamps": part("arms","守卫锁钳","upgrade-zerg-corrosiveacid","clamps",25,160,"近战攻击，命中减速 30%，持续 2 秒，生命 +15",{"hp":16},slow=30,hp=15),
    "reapers": part("arms","宿主割爪","upgrade-zerg-cleave","reapers",20,145,"近战攻击，对轻甲额外造成 9 点伤害，攻速 +5%",{"rend":4},rend=9,haste=5),
    "scythes": part("extra","刺蛇剥刃","upgrade-zerg-tissueassimilation","scythes",20,145,"近战攻击，对生物额外造成 8 点伤害，每秒回复 1 点生命",{"carve":4},carve=8,regen=1),
    "prongs": part("extra","利维坦长须","upgrade-zerg-abathur-castrange","prongs",30,175,"近战攻击，近战距离 +1，获得 25 点护盾",{"shield":15},reach=1,shield=25),
    "augers": part("extra","宿主钻锥","upgrade-zerg-demolition","augers",25,165,"近战攻击，对机械额外造成 14 点伤害",{"drill":6},drill=14),
    "shins": part("legs","宿主掘足","upgrade-zerg-rapidincubation","shins",20,145,"地面移动，孵化时间缩短 20%，生命 +10",{"incubation":5},incubation=20,hp=10),
    "skids": part("legs","飞蛇滑足","upgrade-zerg-muscularaugments","skids",15,130,"地面移动，移速 +15%，视野 +2。与双翼取较高移速",{"sight":1},speed=15,sight=2),
    "stirrups": part("legs","守卫支架","upgrade-zerg-buildingarmor","stirrups",25,170,"地面移动，护甲 +1，射程 +1，移速 −15%",{"ranged":10},armor=1,range=1,speed=-15),
    "vanes": part("flanks","飞蛇滤鳍","upgrade-zerg-peristalsis","vanes",15,140,"孵化时多用 15 晶体矿，少用 20 瓦斯，最低为 0",{"gasSaving":10},discount=-15,gasSaving=20),
    "spines": part("flanks","守卫肩棘","upgrade-zerg-adaptivecarapace","spines",25,165,"护甲 +1，近战溅射 +20%，需前肢或副肢",{"cleave":8},armor=1,cleave=20),
    "chambers": part("flanks","宿主育房","upgrade-zerg-abathur-incubationchamber","chambers",30,185,"孵化时间缩短 15%，每秒回复 2 点生命",{"regen":1},incubation=15,regen=2),
    "streamers": part("back","利维坦尾缨","upgrade-zerg-abathur-symbiote","streamers",25,175,"获得 25 点护盾，每秒护盾恢复量 +3。尾缨不提供飞行",{"shieldRegen":2},shield=25,shieldRegen=3),
    "petals": part("spine","工蜂振片","upgrade-zerg-adrenalglands","petals",15,135,"攻击速度 +20%，生命 −10。振片不提供飞行",{"haste":5},haste=20,hp=-10),
}


def fits(slot,key):
    target = PARTS.get(key,{}).get("slot")
    return target == slot or (slot in ("back","spine") and target in ("back","spine"))


# Shape in the bind pose (X across, -Y forward, Z up). The launcher uses
# the same values. The last three numbers are the pivot, mirrored on X.
SHAPES = {
    "spit":    (1.34,1.28,1.18, 0,-.45,.36),
    "siphon":  (.74,1.94,.79, 0,-.45,.36),
    "sonar":   (1.32,.81,1.06, 0,-.32,.49),
    "needle":  (.77,1.21,1.52, 0,-.33,.48),
    "crusher": (1.36,1.19,1.57, .24,-.25,.44),
    "fang":    (.85,.74,1.20, .22,-.17,.46),
    "raptor":  (.91,1.23,1, .18,-.12,0),
    "anchor":  (1.25,.90,1, .18,-.12,0),
    "shell":   (1.48,1,.72, 0,0,.64),
    "chill":   (.78,1,1.30, 0,0,.55),
    "volatile":(1.30,1.28,1.48, .21,.06,.47),
    "plating": (1.12,1.66,1.04, .21,.06,.47),
}


# A pair may be discovered on multiple bodies. Effects compose across recipes.
def pair(a,b,name,text,**effects):
    return dict(id=a+"+"+b,needs=[a,b],name=name,text=text,effects=effects)


PAIRS = [
    pair("jaws","optic","复眼瞄准","远程射程 +1",range=1),
    pair("claws","legs","筑巢本能","生命 +15，每秒回复 +0.5",hp=15,regen=0.5),
    pair("hooks","wings","掠空扑杀","近战距离 +1，近战伤害 +15%",reach=1,melee=15),
    pair("crest","sickles","反曲甲刃","护甲 +1，近战伤害 +12%",armor=1,melee=12),
    pair("spit","acid","溶甲齐射","对重甲额外伤害 +8，附带 25% 溅射",heavy=8,splash=25),
    pair("spit","crusher","攻城分泌","对建筑额外伤害 +18，射程 +1",siege=18,range=1),
    pair("siphon","brood","循环供血","每次命中额外回复 6 点生命",drain=6),
    pair("siphon","plating","虹吸屏障","命中时恢复 8 点护盾",flux=8),
    pair("needle","volatile","破片雨","溅射半径从 1.5 格扩大至 2.25 格",radius=0.75),
    pair("sonar","chill","神经封锁","命中减速延长至 4 秒，额外减速 10%",duration=2,slow=10),
    pair("blades","raptor","狂猎","攻速 +15%，移动速度 +10%",haste=15,speed=10),
    pair("tusks","anchor","撼地","近战附带 50% 溅射",cleave=50),
    pair("shell","plating","双层甲壳","额外获得 35 护盾，护盾恢复速度翻倍",shield=35,shieldRegen=3),
    pair("fang","chill","败血","每次近战额外造成 8 点伤害",toxin=8),
    pair("wings","brood","空中育巢","生命 +35，额外恢复 1 点生命/秒",hp=35,regen=1),
    pair("wings","wings","双翼共振","额外移速 +15%，攻击速度 +10%",speed=15,haste=10),
    pair("optic","optic","立体感知","获得 7 格反隐能力，与其他反隐取较高值",detector=7),
    pair("shell","shell","重叠护板","额外生命 +45，护甲 +1",hp=45,armor=1),
    pair("brood","brood","共生菌床","额外生命 +30，每秒额外回复 2 点生命",hp=30,regen=2),
    pair("chill","chill","低温休眠","命中减速延长 1 秒，并额外减速 15%",duration=1,slow=15),
    pair("optic","sonar","深层扫描","反隐范围扩大至 13 格，远程伤害 +10%",detector=4,ranged=10),
    pair("maw","barbs","交错咬合","每击回复 4 点生命，对生物的远程额外伤害 +5",drain=4,bio=5),
    pair("beak","sail","振翅掠食","远程攻击对轻甲额外伤害 +5，攻速 +10%",light=5,haste=10),
    pair("horn","vents","高压酸炮","远程攻击对机械额外伤害 +6，附带 20% 溅射",mech=6,splash=20),
    pair("diadem","greaves","重甲推进","护盾 +40，射程 +1",shield=40,range=1),
    pair("rippers","rudder","回旋横扫","近战溅射半径 +0.75，近战距离 +0.5",radius=.75,reach=.5),
    pair("pincers","tendrils","拖网捕食","额外减速 15%，每击额外回复 3 点生命",slow=15,drain=3),
    pair("lances","spurs","蓄力突击","近战伤害 +20%，攻速 +10%",melee=20,haste=10),
    pair("mantle","bulwark","活体堡垒","每秒额外回复 3 点生命，护盾 +25",regen=3,shield=25),
    pair("maw","chill","冻土伏击","远程射程 +1，减速延长 1 秒",range=1,duration=1),
    pair("beak","hooks","急袭","攻速 +10%，每击回复 2 点生命",haste=10,drain=2),
    pair("siphon","mantle","血肉熔炉","每击恢复 5 点护盾，护盾上限 +15",flux=5,shield=15),
    pair("spit","lances","贯穿骨矛","近战附伤 +6，远程射程 +0.5",toxin=6,range=.5),
    pair("sail","sail","共振翼帆","额外攻速 +15%，射程 +1",haste=15,range=1),
    pair("bulwark","bulwark","叠甲蜕生","生命 +65，额外每秒回复 2 点生命",hp=65,regen=2),
    pair("tendrils","tendrils","交织须网","反隐范围扩大至 11 格，视野 +3",detector=5,sight=3),
    pair("rudder","rudder","双尾夹击","攻击附带 25% 溅射，近战距离 +0.5",splash=25,reach=.5),
    pair("proboscis","antenna","心智回声","远程攻击附带 25% 溅射，反隐范围 +2",burst=25,detector=2),
    pair("salvo","fan","散棘风暴","远程溅射 +18%，溅射半径 +0.5 格",burst=18,radius=.5),
    pair("miner","shins","应急孵化","孵化时间额外缩短 10%，生命 +10",incubation=10,hp=10),
    pair("miner","vanes","废料回收","孵化再节省 10 晶体矿，恢复 15% 远程伤害",discount=10,ranged=15),
    pair("tiara","stirrups","活体攻城台","射程 +1，远程对建筑伤害 +12",range=1,bombard=12),
    pair("reavers","augers","拆解专家","近战攻击附带 25% 溅射，命中回复 3 点生命",cleave=25,drain=3),
    pair("clamps","prongs","擒抱","近战距离 +0.5，减速延长 1 秒",reach=.5,duration=1),
    pair("reapers","scythes","收割季","近战对轻甲伤害 +6，攻击速度 +15%",rend=6,haste=15),
    pair("skids","hooks","伏地猎手","近战距离 +1，视野 +1",reach=1,sight=1),
    pair("spines","crusher","攻城冲击","近战溅射 +25%，护甲 +1",cleave=25,armor=1),
    pair("chambers","brood","分裂育巢","孵化时间额外缩短 10%，生命 +30",incubation=10,hp=30),
    pair("streamers","siphon","回流","命中回复 5 点护盾，护盾上限 +20",flux=5,shield=20),
    pair("petals","jaws","酸液速射","远程攻击对轻甲伤害 +5，射程 +0.5",light=5,range=.5),
    pair("vanes","spit","浓缩胆汁","远程对重甲伤害 +6，射程 +0.5",heavy=6,range=.5),
    pair("tiara","lances","穿城","近战对建筑伤害 +16，攻击速度 +10%",siege=16,haste=10),
    pair("salvo","petals","密集散射","攻击速度 +15%，射程 +0.5",haste=15,range=.5),
    pair("streamers","streamers","潮汐护幕","护盾上限 +45，护盾每秒额外回复 2 点",shield=45,shieldRegen=2),
    pair("petals","petals","翅振共鸣","额外攻速 +15%，近战与远程伤害 +10%",haste=15,damage=10),
]
LABELS = dict(psi="远程对灵能伤害",burst="远程溅射",discount="节省晶体矿",incubation="孵化时间缩减",bombard="远程对建筑伤害",
              pierce="近战对重甲伤害",rend="近战对轻甲伤害",carve="近战对生物伤害",drill="近战对机械伤害",gasSaving="节省瓦斯",shieldRegen="每秒回盾",
              bio="远程对生物伤害",light="远程对轻甲伤害",mech="远程对机械伤害",cleave="近战溅射",damage="伤害",heavy="对重甲伤害",drain="命中回血",range="射程",sight="视野",ranged="远程伤害",
              hp="生命",melee="近战伤害",haste="攻速",siege="对建筑伤害",toxin="近战附伤",speed="移速",
              regen="每秒回血",slow="减速",splash="溅射伤害",shield="护盾")


def bonus_text(row):
    key, value = next(iter(row["bonus"].items()))
    return f"{LABELS[key]} +{value}" + ("%" if key in {"damage","ranged","melee","haste","speed","slow","splash","cleave","burst","incubation"} else "")

def inventory(state):
    known = {k for k,row in PARTS.items() if not row["price"]}
    known.update(k for k in state.get("ab_components",[]) if k in PARTS)
    # Retain anything used by an existing journey when upgrading the editor.
    for plan in [state.get("abathur_plan"), *state.get("abathur_roster",{}).values()]:
        if plan:
            known.update(k for k in plan.get("parts",{}).values() if k in PARTS)
    return known


def levels(state):
    return {k:min(2,max(0,int(v))) for k,v in state.get("ab_catalysts",{}).items() if k in PARTS}


def cost(parts):
    return sum(PARTS[v]["cost"] for v in parts.values())


def validate(state,body,parts):
    for slot, key in parts.items():
        if not isinstance(key,str) or not fits(slot,key):
            raise ValueError("组件与安装节点不匹配。")
        if slot not in sockets(body):
            raise ValueError(f"{FRAMES[body][0]}没有{GROUPS[slot]}节点。")
        if key not in inventory(state):
            raise ValueError("请先在军需商店解锁"+PARTS[key]["name"]+"。")
    if cost(parts)>FRAMES[body][2]:
        raise ValueError(f"超出躯体容量 {cost(parts)-FRAMES[body][2]} 生物质，请更换组件。")


def power(body):
    return {"drone":5,"overlord":7,"leviathan":30,"brutalisk":25,"guardian":21,
            "broodlord":23,"devourer":21,"ravager":19,"lurker":18}.get(body,16)


def base_range(body):
    return 5 if body in ("guardian","broodlord") else 4


def matches(pair, parts):
    a,b = pair["needs"]
    return a in parts.values() and b in parts.values() and (a!=b or parts.get("back")==parts.get("spine")==a)


def discoveries(state):
    # Only committed designs count. Exclude the automatic economy presets.
    seen = set(state.get("ab_discoveries", []))
    plans = [state.get("abathur_plan"), *(p for i,p in state.get("abathur_roster",{}).items() if i not in ("0","1"))]
    for plan in filter(None,plans):
        seen.update(pair["id"] for pair in PAIRS if matches(pair,plan.get("parts",{})))
    return [pair["id"] for pair in PAIRS if pair["id"] in seen]


def workshop(state):
    return dict(library=[dict(id=k,**v,boost=bonus_text(v),shape=SHAPES.get(k)) for k,v in PARTS.items()],
                profiles={k:dict(slots=sockets(k),mass=v[2],hp=v[3],minerals=v[4],gas=v[5],
                                supply=v[6],time=v[7],speed=v[8],armor=v[9],power=power(k),range=base_range(k)) for k,v in FRAMES.items()},
                owned=sorted(inventory(state)),ranks=levels(state),pairs=PAIRS,discoveries=discoveries(state))


def stats(body,parts,ranks):
    owned = set(parts.values())
    _,_,_,hp,minerals,gas,supply,time,speed,armor = FRAMES[body]
    values = dict(hp=hp,armor=armor,sight=9,range=4,reach=0.5,shield=0,shieldRegen=3,damage=0,
                  melee=0,ranged=0,slow=0,haste=0,speed=0,regen=0,radius=1.5,duration=2)
    for key in sorted(owned):
        part = PARTS[key]
        for field, amount in part["effects"].items():
            amount += part["bonus"].get(field,0)*ranks.get(key,0)
            if field in ("slow","detector") or (field=="speed" and "wings" in owned):
                values[field] = max(amount,values.get(field,0))
            else:
                values[field] = values.get(field,0)+amount
    activated = []
    for pair in PAIRS:
        if matches(pair,parts):
            activated.append(pair)
            for field, amount in pair["effects"].items():
                values[field] = values.get(field,0)+amount
    if values.get("detector"):
        values["detector"]=min(13,values["detector"])
    flying = (body in AIR or "wings" in owned) and "legs" not in parts
    worker = body=="drone" and not flying
    # Small economy bodies shouldn't double as cheap high-damage war beasts.
    strength = power(body)
    values["range"]+=base_range(body)-4
    load = max(0, cost(parts)-50)
    # Ensure a usable ranged band even with long melee limbs and a short jaw.
    if "arms" in parts or "extra" in parts:
        values["range"]=max(values["range"],values["reach"]+.5)
    time=max(5,(time*(100-values.get("incubation",0))+50)//100)
    minerals=max(0,minerals+5*(load//15)-values.get("discount",0))
    gas=max(0,gas+5*(load//25)-values.get("gasSaving",0))
    values.update(speed=round(speed*(100+values["speed"])/100,3),armor=max(0,values["armor"]),
                  minerals=minerals,gas=gas,supply=supply,time=time,
                  worker=worker,flying=flying,pairs=activated,
                  rangedHit=round(strength*(100+values["damage"]+values["ranged"])/100,2),
                  meleeHit=round(strength*(100+values["damage"]+values["melee"])/100,2)+values.get("toxin",0))
    return values


def enabled(ctx):
    from slay_commanders import recruitment_id
    return recruitment_id(getattr(ctx, "slay_config", None) or {}) == "abathur"


def available(state):
    acquired, ranks = inventory(state), levels(state)
    return [("ab_boost" if k in acquired else "ab_part")+"::"+k for k in PARTS if ranks.get(k,0)<2]


def entry(name,state):
    kind,key=name.split("::")
    p=PARTS[key]
    if kind=="ab_boost":
        tier=levels(state).get(key,0)+1
        return dict(name=p["name"]+" · "+("Ⅰ" if tier==1 else "Ⅱ"),category="catalyst",
                    group="组件强化",quality=tier+1,price=85+50*tier,
                    description=f"催化剂 · {bonus_text(p)}。本次旅程内，所有装配该组件的方案同步生效。每件最多强化两次。")
    label=GROUPS[p["slot"]] if p["slot"] not in ("back","spine") else "前背 / 后背"
    mates=[next(x for x in p["needs"] if x!=key) for p in PAIRS if key in p["needs"] and len(set(p["needs"]))==2]
    other=next((m for m in mates if m in inventory(state)),mates[0])
    hint = "同款双装另有联动。" if p["slot"] in ("back","spine") else ""
    return dict(name=p["name"],group=label+" · "+str(p["cost"])+" 生物质",category="component",
                price=p["price"],quality=1+int(p["price"]>=150)+int(p["price"]>=180),
                description=f'{p["trait"]}。可反复装配。试试搭配{PARTS[other]["name"]}。{hint}')


def shelf(s,ctx,limit,hold):
    """Freeze the offers until a victory or paid refresh. Never refill on purchase."""
    if not enabled(ctx):
        return []
    from slay_commanders import data
    state = data(s,ctx)
    generation = [s.victory_count(ctx), int(s.state(ctx).get("shop_reroll_nonce",0))]
    prev = state.get("ab_market",{})
    if prev.get("generation")==generation:
        # Slot upgrades extend the frozen stock. A sold design must not
        # immediately reappear as a catalyst in the added slot.
        stock=prev["stock"]
        if limit>prev.get("limit",len(stock)):
            ids={name.split("::")[1] for name in stock}
            pool=[n for n in available(state) if n.split("::")[1] not in ids]
            random.Random(f"{ctx.slay_config.get('run_seed')}:extend:{generation}").shuffle(pool)
            pool.sort(key=lambda n:n.startswith("ab_boost::"))
            stock.extend(pool[:limit-len(stock)])
            prev["limit"]=limit
            s._persist_state(ctx)
        return stock
    options = available(state)
    keep = [hold.get(k) for k in ("pending","second") if hold.get(k) in options]
    rng=random.Random(f"{ctx.slay_config.get('run_seed')}:assembly:{generation}")
    pool = [n for n in options if n not in keep]
    rng.shuffle(pool)
    pool.sort(key=lambda n:n in prev.get("stock",[]))
    target = min(limit,max(0,limit-2))
    stock = keep[:limit]
    for prefix,quota in (("ab_part::",target),("ab_boost::",limit-target),("",limit)):
        need = quota-sum(n.startswith(prefix) for n in stock)
        stock += [n for n in pool if n.startswith(prefix) and n not in stock][:max(0,min(need,limit-len(stock)))]
    state["ab_market"] = dict(stock=stock,generation=generation,sold=[],limit=limit)
    hold.update(generation=sum(generation),used=keep)
    for key in ("pending","second"):
        hold.pop(key,None)
    s._persist_state(ctx)
    return stock


def quote(s,ctx,name,state):
    from slay_expedition import enabled as expedition
    if expedition(ctx):
        return s.price_for_item(name,ctx)
    from slay_relic_shop50 import discounted
    return discounted(s,ctx,name,entry(name,state)["price"])


def purchase(s,ctx,name,quoted,hold):
    from slay_adventure_shop import rewards_pending
    from slay_commanders import data
    from slay_expedition import enabled as expedition, merchant_open
    if not enabled(ctx) or rewards_pending(s,ctx) or (expedition(ctx) and not merchant_open(s,ctx)):
        return False,"当前无法购买组件。"
    state=data(s,ctx)
    market=state.get("ab_market",{})
    if (market.get("generation")!=[s.victory_count(ctx),int(s.state(ctx).get("shop_reroll_nonce",0))]
            or name not in market.get("stock",[]) or name in market["sold"] or name not in available(state)):
        return False,"该商品已下架。"
    price=quote(s,ctx,name,state)
    if quoted!=price or price>s.credits(ctx):
        return False,"军费不足或报价已更新。"
    key=name.split("::")[1]
    # Make legacy components permanent before the last old plan is changed.
    state["ab_components"]=sorted(inventory(state)|{key})
    if name.startswith("ab_boost::"):
        state.setdefault("ab_catalysts",{})[key]=levels(state).get(key,0)+1
    market["sold"].append(name)
    for field in ("pending","second"):
        if hold.get(field)==name:
            hold.pop(field,None)
    ledger=s.state(ctx)
    ledger["spent"]=int(ledger.get("spent",0))+price
    if expedition(ctx):
        from slay_adventure_shop import apply_purchase_relics
        apply_purchase_relics(s,ctx,name,price,price==0)
    return True,""
