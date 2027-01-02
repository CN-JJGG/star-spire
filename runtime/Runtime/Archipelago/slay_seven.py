"""Seven curses. Row number is the persistent wire ID, independent of translated names."""
import random

_ROWS = """1碎壳片|Shell Fragment|开局获得2次守护之壳。|Start with 2 Shell charges.
1铁顶针|Iron Thimble|建筑触发守护之壳时恢复35%最大生命并获得130晶体矿。|A building saved by Shell heals 35% life and grants 130 minerals.
2白粉笔|White Chalk|战斗单位触发守护之壳时解除减速和定身，4秒内移速提高35%。|Saved troops break slows and roots and move 35% faster for 4s.
2急救哨|Rescue Whistle|守护之壳每24秒自动充能一次。|Shell recharges every 24s.
2旧钢盔|Old Helmet|英雄与人口不低于4的单位触发守护之壳时无敌延长2秒，结束时恢复30%生命和护盾。|Heroes and units costing 4+ supply gain 2s more invulnerability and recover 30% life and shields afterwards.
2玻璃保险丝|Glass Fuse|触发守护之壳时对4格内敌军造成75点无视护甲伤害。|Shell deals 75 armor-piercing damage within 4.
3铜摆锤|Brass Pendulum|守护之壳剩余至少4次时，全军伤害提高18%。|At 4+ charges, gain 18% damage.
3焊枪头|Torch Tip|守护之壳有35%概率不消耗次数。|Shell has a 35% chance to keep its charge.
3棘刺甲片|Spiked Plating|守护之壳无敌期间和结束后4秒内攻速提高40%，伤害提高30%。|Gain 40% attack speed and 30% damage during Shell and for 4s after.
3备用阀|Reserve Valve|每使用一件支援品，获得1次守护之壳。|Gain 1 Guardian Shell charge whenever you use a support item.
4黑铁砧座|Dark Anvil|主基地或防御建筑触发守护之壳后8秒内，10格内敌军承伤提高30%，攻速降低30%。|A saved base or defense weakens enemies within 10 for 8s, increasing damage taken by 30% and reducing attack speed by 30%.
1厚棉垫|Thick Padding|从边缘星区起，工人和在建建筑承伤降低30%。|From the Frontier, workers and unfinished structures take 30% less damage.
1铁护腕|Iron Bracer|战斗单位生产完成后的8秒内承伤降低25%。|Newly trained troops take 25% less damage for 8s.
2防震弹簧|Shock Spring|非建筑单位单次承伤超过生命与护盾上限之和45%的部分减半。|Halve the portion of each hit over 45% of combined maximum life and shields on units.
2石棉布|Asbestos Cloth|单位受到的溅射与技能伤害降低20%，生命低于50%时护甲提高2点。|Take 20% less spell and splash damage and gain 2 armor below 50% life.
3钢锉刀|Steel File|攻击削减敌人1点护甲与护盾护甲，持续4秒，最多3层。|Hits reduce both armors by 1 for 4s, up to 3 stacks.
4铅芯护甲|Lead Armor|单位承伤降低18%，生命跌破40%时获得4点护甲，持续4秒。每单位冷却15秒。|Take 18% less damage. Gain 4 armor for 4s upon falling below 40% life, once per unit per 15s.
3猎鲸叉|Harpoon|攻击最大生命超过1000的首领或巨型目标时，攻速提高25%，每击附加4点无视护甲伤害。|Against bosses or massive foes above 1000 maximum life gain 25% attack speed and deal 4 piercing damage per hit.
4铅封铁匣|Sealed Casket|击杀英雄或首领巨兽时，全军回满护盾、恢复40%生命，获得400矿、200气和2次守护之壳。冷却60秒。|Hero or boss kills restore all shields and 40% life, grant 400 minerals, 200 gas and 2 charges. 60s cooldown.
4碎裂星核|Cracked Star|首领关和带首领因子的高危关中，开局武器、护甲与护盾等级额外提高2级，守护之壳每20秒充能。|In boss encounters and high-risk boss fights gain 2 extra weapon, armor and shield levels and recharge Shell every 20s.
1骨哨|Bone Whistle|首个战斗单位阵亡时返还矿气造价的250%，全军移速和攻速提高30%，持续20秒。|The first fallen troop refunds 250% of its cost and grants 30% move and attack speed for 20s.
1蜡封丸|Wax Pellet|触发守护之壳的单位在无敌期间隐形并使敌军丢失目标。|Shell cloaks saved troops and breaks targeting.
2替身草人|Straw Double|无壳时，英雄或人口不低于4的单位遭致命伤，牺牲8格内生命最低的小兵，恢复40%生命并无敌2秒。冷却15秒。|With no charges, sacrifice the weakest small ally within 8 to save a hero or 4+ supply troop, healing 40% and gaining 2s immunity. 15s cooldown.
2死人牌|Dead Man's Tag|非召唤战斗单位受到致命伤时有25%概率锁定1生命，无法治疗，移速和攻速提高50%，5秒后死亡。|Non-summoned troops have a 25% chance to fight on at 1 life for 5s with no healing and 50% faster movement and attacks before dying.
3棺材钉|Coffin Nail|守护之壳触发后体型增大30%，下次攻击附加已损失生命等额真实伤害。建筑立即对6格内敌人释放。|Shell increases size by 30% and adds missing life as piercing damage on the next strike. Structures blast enemies within 6 instead.
3黑丧布|Mourning Cloth|每阵亡12个非召唤战斗单位，在阵亡处降下半径6格的黑雾，持续8秒。雾中敌军射程压至1.5，友军攻速提高40%。|Every 12 fallen non-summoned troops create fog within 6 range of the last death for 8s. Enemy range is capped at 1.5 and allies attack 40% faster inside.
4哭丧棒|Funeral Staff|取消自动充能。每击杀18个敌人或1名首领、英雄获得1次守护之壳。|Disable timed charging. Every 18 enemy kills or 1 boss or hero kill grants 1 Guardian Shell charge.
4引魂灯|Soul Lantern|己方英雄或主基地12格内每阵亡20个非召唤单位，全军生命与伤害提高3%，最多25层。|Every 20 non-summoned deaths within 12 of your heroes or bases grant 3% life and damage, up to 25 stacks.
1铁桩子|Iron Stake|已完工主基地每秒对13格内敌人造成45点伤害，使10格内敌军移速降低25%。|Completed bases deal 45 damage each second within 13 and slow enemies within 10 by 25%.
1拔钉锤|Claw Hammer|防御建筑每击杀一敌储存7晶体矿。生命低于20%时紧急拆卸，返还全部造价和赏金。|Defenses store 7 minerals per kill. Below 20% life they dismantle and refund their cost and bounty.
4黑火药|Black Powder|己方已完工建筑被摧毁时，对6格内的敌人造成相当于该建筑最大生命值50%的伤害，无视护甲并使其眩晕3秒。|When one of your completed structures is destroyed, it deals damage equal to 50% of its maximum life to enemies within 6 range, ignoring armor and stunning them for 3 seconds.
4漏底桶|Leaky Bucket|高能瓦斯上限为1000。每累计溢出75点高能瓦斯，在主基地旁免费生成1个随机已解锁的地面战斗单位。人口不足或没有可用兵种时，改为全军恢复8%最大生命值。|Vespene gas is capped at 1000. Every 75 excess gas spawns one random unlocked ground combat unit near your main base for free. If supply is insufficient or no eligible unit is available, your army recovers 8% of its maximum life instead.
2牛皮鞭|Bullwhip|工人生命翻倍，护甲提高3点，移速提高40%，近战基础伤害提高至25，每次攻击敌军获得4矿。|Workers gain double life, 3 armor, 40% move speed, 25 base melee damage and 4 minerals per hit.
3金镐头|Golden Pick|晶体矿不少于400时，战斗单位每次攻击消耗2矿，伤害提高35%。|At 400+ minerals each troop attack spends 2 minerals for 35% more damage.
3寄生种|Parasite Seed|防御建筑每90秒生长一次。每次体型增加10%、射程增加1、生命和伤害提高25%，最多4次。空间不足时暂停。|Defenses grow every 90s if space permits, gaining 10% size, 1 range and 25% life and damage, up to 4 times.
3水银瓶|Mercury Vial|建筑施工期间无敌，完工后10秒承伤提高50%。|Structures are invulnerable during construction but take 50% more damage for 10s afterwards.
4破帐篷|Tattered Tent|新主基地完工后回收旧基地，获得1000矿500气。唯一基地每秒产10矿5气，全军造价降低35%，出兵速度提高50%。|Replace the old base for 1000 minerals and 500 gas. Your sole base produces 10 minerals and 5 gas per second. Troops cost 35% less and train 50% faster.
1风向标|Weather Vane|连续移动2秒后4秒内，下3次攻击伤害提高40%、射程增加1。静止5秒后护甲提高2，攻速降低15%。|After 2s of movement the next 3 attacks in 4s gain 40% damage and 1 range. Standing still for 5s grants 2 armor but slows attacks by 15%.
1老花镜|Reading Glasses|攻击生命上限高于自身的敌人时伤害提高20%，低于自身时降低10%。|Deal 20% more damage to larger health pools and 10% less to smaller ones.
2断头锁|Guillotine Lock|近战处决生命低于20%的敌军，英雄与首领阈值为8%，处决后周围友军恢复25生命。|Melee hits execute below 20% life or 8% for bosses and heroes and heal nearby allies for 25.
2铁音叉|Tuning Fork|场上最多的两种战斗单位各至少4名且数量相差不超过2时，两种部队攻速提高30%、承伤降低25%。|When both most common troop types have at least 4 members and differ by at most 2, both gain 30% attack speed and 25% damage reduction.
2双环扣|Double Clasp|英雄或人口不低于4的巨型单位开火时，6格内人口不高于2的小兵移速与攻速提高25%，持续3秒，并协同集火。|When a hero or a massive unit costing at least 4 supply fires, allies within 6 range costing at most 2 supply focus on the same target and gain 25% movement and attack speed for 3 seconds.
3绞肉钩|Meat Hook|每生产第5名同型战斗单位时，吞噬附近一名同类，继承其生命、护盾与攻击力，体型增加30%，护甲增加2。|Every 5 units trained of the same combat type, the newest consumes a nearby unit of that type, inheriting its life, shields and attack power. Gain 30% size and 2 armor.
3人偶线|Puppet String|击杀非首领战斗单位有12%概率使其为你作战30秒，伤害提高50%，不占人口。|12% chance to animate a slain non-boss troop for 30s with 50% more damage and no supply cost.
3锈铁笼|Rusty Cage|空军移速降低20%，护甲提高4点，生命提高45%。阵亡时对4格内地面敌军造成150点伤害。|Aircraft gain 4 armor and 45% life but move 20% slower. On death deal 150 ground damage within 4.
4独眼罩|Eye Patch|战斗单位不超过12名时，体型增大25%、伤害翻倍、生命与护盾提高80%，每秒恢复3%生命。|At 12 troops or fewer gain 25% size, double damage, 80% life and shields and 3% life regeneration per second.
4玻璃蚁巢|Glass Colony|禁止生产人口不低于4的兵种。人口不高于2的单位人口减半，训练和孵化速度提高65%。|Cannot train troops costing 4+ supply. Troops costing at most 2 use half supply and train 65% faster.
1苦水壶|Bitter Flask|累计每承受3000点伤害，全军恢复15%生命并获得130矿65气。包含护盾和建筑承伤。|Every 3000 damage taken including shields and structures heals troops by 15% and grants 130 minerals and 65 gas.
1生铁胃|Iron Stomach|单位停止自然恢复生命和护盾，每次参与击杀时恢复12%生命与护盾。|Lose natural regeneration but recover 12% life and shields on kills and assists.
2铁刺圈|Spike Ring|遭到攻击时将减免前伤害的35%以无视护甲伤害反弹给攻击者。|Reflect 35% pre-mitigation damage, ignoring armor.
2烙铁头|Branding Iron|减速、定身、中毒、燃烧或生命低于35%时进入狂怒，解除并免疫减速与眩晕，移速提高25%、伤害提高30%。|While slowed, rooted, poisoned, burning or under 35% life, resist slows and stuns and gain 25% movement and 30% damage.
4断指环|Severed Ring|战斗单位出场时失去30%当前生命，生命最多恢复至70%，攻速提高45%，获得15%攻击吸血。|Lose 30% life on deployment and cap healing at 70%. Gain 45% attack speed and 15% lifesteal.
3倒流壶|Reflux Jar|每战一次，最后一座主基地遭受致命伤时回满生命，冻结全图敌军10秒，复活最近阵亡的至多20人口部队。|Once per battle save your last base, freeze enemies for 10s and revive up to 20 supply of recently lost troops.
3黑苹果|Black Apple|拾取时获得2件随机稀有或史诗遗物。第5、10、15分钟出现追击主基地的梦魇猎手，击杀奖励260矿130气。|Gain 2 rare or epic relics. Hunters assault your base at 5, 10 and 15 minutes. Each kill grants 260 minerals and 130 gas.
4血契书|Blood Pact|从边缘星区起，己方额外承伤改为50%。敌军承伤提高60%。|From the Frontier take 50% extra damage instead. Enemies take 60% more damage.
4蒙眼布|Blindfold|隐藏小地图，开局获得1000矿500气，全军生命与伤害提高30%。|Hide the minimap. Start with 1000 minerals and 500 gas and gain 30% life and damage.
3逆时针|Counterclockwise|前3分钟全军伤害降低20%，8分钟后提高25%，14分钟后提高50%且每秒恢复1.5%生命。|Deal 20% less damage for 3 minutes, 25% more after 8 minutes, then 50% more and regenerate 1.5% life per second after 14 minutes.
3捕梦网|Dreamcatcher|首领因子巨兽登场45秒内移速和攻速降低40%，承伤提高25%。|Boss mutators move and attack 40% slower and take 25% more damage for 45s after spawning.
3走马灯|Carousel|每90秒轮换。血月使双方近战伤害提高50%，浓雾使远程射程降低2、空军移速提高30%，狂热使采集和出兵速度提高40%。|Every 90s both sides cycle through 50% stronger melee, fog with -2 range and 30% faster aircraft, and 40% faster gathering and training.
4丧钟锤|Death Knell|第12分钟处决生命低于50%的非首领敌军，存活的首领与建筑永久降低4点护甲。|At minute 12, execute non-boss enemies below 50% life. Surviving enemy bosses and structures permanently lose 4 armor.
2铁药匣|Medicine Tin|每保留一件精良及以上支援品，全军伤害和生命提高6%。使用后失去对应加成。|Gain 6% life and damage per unused uncommon or better supply.
2碎镜片|Mirror Shard|随机选定一个已拥有的战斗兵种，本关造价降低40%，伤害提高35%，体型增大20%。|One random owned troop type costs 40% less, deals 35% more damage and grows by 20% this battle.
3旧留声机|Phonograph|首件支援品在90秒后原地免费重放一次。英雄与旗舰召唤改为全军恢复35%生命和护盾。|Replay the first supply after 90s at the original location. Hero and flagship calls instead restore 35% life and shields.
3双头钉|Double Nail|没有空中战斗单位时地面单位伤害提高25%、移速提高20%。没有地面战斗单位时空军伤害提高25%，每秒恢复3%生命和护盾。|Ground-only troops gain 25% damage and 20% movement. Air-only troops gain 25% damage and 3% life and shields per second.
4嫁接刀|Grafting Knife|拾取时献祭1种非初始战斗兵种。其余部队生命和伤害提高20%，每关开局获得2名造价最高的主力。|On pickup, sacrifice 1 non-starting combat unit type. The rest gain 20% life and damage. Start each mission with 2 units of the most expensive remaining type.
4黑木匣|Ebony Box|将全部普通遗物逐件重铸为随机七咒精良或稀有遗物。没有普通遗物时获得1件七咒精良遗物。|Reforge each common relic into a random uncommon or rare Nightmare relic. If you have no common relics, gain 1 uncommon Nightmare relic.""".splitlines()
assert len(_ROWS)==66

_ICONS="""btn-ability-spearofadun-guardianshell
btn-ability-terran-repair
btn-ability-dehaka-speedboost
btn-ability-dehaka-healing
btn-ability-thor-330mm
btn-ability-zerg-leech
btn-integrated-power
btn-upgrade-mengsk-trooper-flamethrower
btn-ability-zerg-dehaka-tyrannozor-barrageofspikes
btn-ability-protoss-shieldrecharge
btn-tips-armory
btn-juggernaut-plating-herc
btn-upgrade-raynor-incineratorgauntlets
btn-ability-protoss-barrier-upgraded
btn-neutron-shields
btn-upgrade-zerg-corrosiveacid
btn-upgrade-terran-infantryarmorlevel1
btn-ability-spearofadun-timestop
btn-ability-hornerhan-salvagebonus
btn-building-protoss-warpgate
btn-upgrade-nova-blink
btn-phase-cloak
btn-ability-protoss-hallucination-color
btn-ability-zerg-frenzy
btn-ability-kerrigan-leapingstrike
btn-ability-zerg-sporecloud
btn-ability-terran-load
btn-ability-zerg-dehaka-essencecollector
btn-upgrade-karax-turretattackspeed
btn-ability-zerg-abduct
btn-high-explosive-munition
btn-ability-zerg-burrow-color
btn-ability-kerrigan-twindrones
btn-ability-zerg-growth
btn-upgrade-zerg-evolvemuscularaugments
btn-ability-zerg-plague
btn-research-terran-commandcenterreactor
btn-ability-protoss-astralwind
btn-mutator-abathur-shortsighted
btn-ability-zerg-siphon
btn-upgrade-zerg-cleave
btn-ability-protoss-blink-color
btn-unit-zerg-devourerex3
btn-ability-protoss-mindcontrol
btn-unit-protoss-corsair
btn-unit-terran-medicelite
btn-unit-zerg-swarmhost
btn-ability-zerg-genemutation-lifeleech
btn-upgrade-zerg-frenzy
btn-ability-zerg-consume
btn-ability-terran-stimpack-color
btn-blood-amulet
btn-ability-protoss-massrecall
btn-unit-hunterling
btn-ability-zerg-armoraura
btn-ability-zerg-darkswarm
btn-progression-hornerhan-6-mirabuildtime
btn-upgrade-nova-jetpack
btn-upgrade-nova-shotgun
btn-unit-terran-deathhead
btn-permacloak-medivac
btn-unit-terran-cyclone
btn-upgrade-zerg-rupture
btn-upgrade-terran-hyperflightrotors
btn-upgrade-zerg-monarchblades
btn-ability-kerrigan-fury""".splitlines()

def entries():
    for i, row in enumerate(_ROWS,1):
        zh,en,desc,english=row[1:].split('|')
        key=f'nm_{i:02}'
        q=int(row[0])
        yield key,dict(name=dict(zhCN=zh,enUS=en),description=dict(zhCN=desc,enUS=english),
            quality=q,price=500+q*250,icon='icons/'+_ICONS[i-1]+'.png',nightmare_only=True,
            effects=[],unit_relic=False,authored_description=True,mechanics={'expansion_relic':key})

# Only expose effects a player can act on. Cooldown, eligibility and event
# markers stay hidden, even if they have a timed duration.
_TRIGGER_STATES = {
    'NMEmpty': (_ICONS[0], '七咒 · 守护之壳（0次）', '目前没有可用次数。所有己方单位和建筑共享次数，与亚顿之矛的守护之壳分别计算。', 'Seven Curses · Guardian Shell (0)', 'No charges available. All your units and structures share this reserve, separate from the Spear of Adun.'),
    'NMOne': (_ICONS[0], '七咒 · 守护之壳（1次）', '剩余1次。己方单位和建筑共享，抵挡致命伤害后无敌4秒。与亚顿之矛的守护之壳分别计算。', 'Seven Curses · Guardian Shell (1)', 'One shared charge remains. Prevents fatal damage and grants 4 seconds of invulnerability. Independent of the Spear of Adun.'),
    'NMReserve': (_ICONS[0], '七咒 · 守护之壳', '图标层数为全军共享的剩余次数。己方单位或建筑受到致命伤害时自动触发，抵挡伤害并无敌4秒。与亚顿之矛的守护之壳分别计算。', 'Seven Curses · Guardian Shell', 'Stacks show remaining charges shared by all your units and structures. Prevents fatal damage and grants 4 seconds of invulnerability. Independent of the Spear of Adun.'),
    'NMStun': ('btn-ability-protoss-stasistrap', '震慑', '暂时无法移动、攻击或施放技能。', 'Stunned', 'Cannot move, attack or use abilities.'),
    'NMMercury': (_ICONS[35], '水银瓶 · 施工', '施工期间免疫伤害。完工后10秒内受到的伤害提高50%。', 'Mercury Flask · Construction', 'Immune to damage until construction finishes. Takes 50% more damage for 10 seconds afterwards.'),
    'NMLead': ('btn-upgrade-terran-infantryarmorlevel0', '铅芯护甲 · 应急防护', '护甲额外提高4点，持续4秒。', 'Lead Armor · Emergency Plating', 'Gain 4 additional armor for 4 seconds.'),
    'NMBlind': ('btn-ability-zerg-blindingcloud', '黑丧布 · 失明', '身处黑雾，武器射程受到压制。每层降低0.5格。', 'Mourning Shroud · Blindness', 'Weapon range is reduced by 0.5 per stack inside the mist.'),
    'NMRush': (_ICONS[25], '黑丧布 · 狂怒', '黑雾内攻击速度提高40%。', 'Mourning Shroud · Fury', 'Attack speed increased by 40% inside the mist.'),
    'NMSlow': (_ICONS[28], '铁桩子 · 压制', '靠近敌方主基地，移动速度降低25%。', 'Iron Stake · Suppression', 'Movement speed reduced by 25% near an enemy base.'),
    'NMLast': (_ICONS[22], '替身草人', '已由友军承受致命一击，获得2秒无敌。', 'Straw Substitute', 'An ally took the fatal blow. Invulnerable for 2 seconds.'),
    'NMAlert': (_ICONS[10], '黑铁砧座 · 震荡', '周围10格内的敌人受到的伤害提高30%，攻击速度降低30%。', 'Black Iron Anvil · Shock', 'Enemies within 10 range take 30% more damage and attack 30% slower.'),
    'NMStand': (_ICONS[37], '风向标 · 驻守', '护甲提高2点，攻击速度降低15%。', 'Weather Vane · Entrenched', 'Gain 2 armor but lose 15% attack speed.'),
    'NMStart': (_ICONS[56], '逆时针 · 衰退', '战斗前3分钟，伤害降低20%。', 'Counterclockwise · Decline', 'Deal 20% less damage in the first 3 minutes.'),
    'NMMid': (_ICONS[56], '逆时针 · 复苏', '第8分钟至第14分钟，伤害提高25%。', 'Counterclockwise · Recovery', 'Deal 25% more damage from minute 8 until minute 14.'),
    'NMMoon': (_ICONS[58], '走马灯 · 血月', '近战伤害提高50%。', 'Carousel · Blood Moon', 'Melee damage increased by 50%.'),
    'NMFog': ('btn-ability-zerg-blindingcloud', '走马灯 · 浓雾', '远程武器射程降低2格。', 'Carousel · Fog', 'Ranged weapon range reduced by 2.'),
    'NMAir': (_ICONS[58], '走马灯 · 顺风', '浓雾期间空中单位移动速度提高30%。', 'Carousel · Tailwind', 'Air units gain 30% movement speed during fog.'),
    'SFFervor': (_ICONS[58], '走马灯 · 狂热', '采集和出兵速度提高40%。', 'Carousel · Frenzy', 'Harvesting and production speeds increased by 40%.'),
}


def strings(locale):
    out={}
    for i,(_,row) in enumerate(entries(),1):
        out[f'Behavior/Name/NM{i}']=row['name'][locale]
        out[f'Behavior/Tooltip/NM{i}']=row['description'][locale]
    out['Slay/Tactical/NMShell']='守护之壳' if locale=='zhCN' else 'Guardian Shell'
    out['Behavior/Name/NMShell']='坚韧' if locale=='zhCN' else 'Tenacity'
    out['Behavior/Tooltip/NMShell']='守护之壳抵挡了致命伤害。暂时无敌。' if locale=='zhCN' else 'Shell absorbed a fatal blow. Temporarily invulnerable.'
    for key, (_, zh, tip, en, help_en) in _TRIGGER_STATES.items():
        out[f'Behavior/Name/{key}'] = zh if locale == 'zhCN' else en
        out[f'Behavior/Tooltip/{key}'] = tip if locale == 'zhCN' else help_en
    return out

def roster(s,c):
    import json
    from pathlib import Path
    from slay_relic_expansion import units,gift_structures
    from slay_commanders import definition, starting_units
    from slay_dehaka_genetics import enabled as primal, unlocked_unit_ids, unit_rows
    mapping=json.loads((Path(__file__).parent/'slay_assets/relic_unit_types.json').read_text('utf8'))
    # Innate items are mostly technologies. Never synthesize a CUnit from an item label.
    commander=definition(c)
    starters=starting_units(commander) if commander else ()
    names=(set(units(s,c))|set(starters))-gift_structures(s)
    roster=set()
    if primal(c):
        rows=unit_rows()
        roster.update(k for k in unlocked_unit_ids(s,c) if k.startswith("AP_")
                      and rows[k].get("item") and k not in {"AP_DH_DehakaGlevig","AP_DH_DehakaMurvar","AP_DH_DehakaDakrun"})
    for name in sorted(names):
        short=name.split(' (')[0]
        links=mapping.get(name) or mapping.get(short) or []
        direct='AP_'+{'Swarm Queen':'Queen','Viking':'VikingFighter','Guardian':'GuardianSCBW','Devourer':'DevourerSCBW'}.get(short,short.replace(' ',''))
        if direct in links:links=[direct]
        if name=='stukov_heart::unit::StukovCivilian':links=['AP_SH_StukovCivilian']
        for k in links:
            if not k.startswith(('AP_','APRogue')) or any(t in k for t in ('Burrowed','Sieged','Missile','Cocoon','Transport','Flying','Dummy')):continue
            roster.add(k)
            break
    return sorted(roster)

def production_forms(links):
    """Alternate forms inherit economy changes but cannot be rolled as separate troops."""
    forms={
        'AP_VikingFighter':'AP_VikingAssault', 'AP_SiegeTank':'AP_SiegeTankSieged',
        'AP_Hellion':'AP_HellionTank', 'AP_Liberator':'AP_LiberatorAG',
        'AP_WarpPrism':'AP_WarpPrismPhasing', 'AP_StukovInfestedSiegeTank':'AP_StukovInfestedSiegeTankUprooted',
        'AP_DH_DehakaSwarmHost':'AP_DH_DehakaTrainEggSwarmHost',
    }
    for link in links:
        if link in forms:yield link,forms[link]
        if link in {'AP_PrimalZergling','AP_PrimalRoach','AP_PrimalHydralisk','AP_PrimalUltralisk'}:
            yield link,'AP_DH_DehakaTrainEgg'+link.removeprefix('AP_Primal')
        if link in {'AP_PrimalZergling','AP_PrimalRoach','AP_PrimalHydralisk','AP_PrimalUltralisk',
                    'AP_PrimalIgniter','AP_WidowMine','AP_Roach','AP_Hydralisk','AP_Zergling','AP_Infestor',
                    'AP_Lurker','AP_Impaler','AP_SwarmHost','AP_Ultralisk','AP_Queen','AP_Baneling'}:
            yield link,link+'Burrowed'

def commands(s,c,mid,keys):
    from slay_boss_factors import is_boss,nightmare_act,FACTORS
    if not c.slay_config.get('nightmare'):return []
    row=s.node(c,mid) or {}
    boss=is_boss(row,c.slay_config) or row.get('kind')=='boss'
    if not boss and row.get('high_risk'):
        effects=s._effective_mutations(c,mid) if hasattr(s,'_effective_mutations') else row.get('mutators',())
        boss=bool(set(effects).intersection(FACTORS))
    result=[]
    if keys.intersection({'nm_32','nm_37','nm_47','nm_62','nm_65'}):
        links=roster(s,c)
        packets=[('?NMUnits',links)]
        if keys.intersection({'nm_37','nm_47','nm_62'}):
            packets.append(('?NMForms',[' '.join(pair) for pair in production_forms(links)]))
        for command,values in packets:
            chunk=command
            for link in values:
                if len(chunk)+len(link)>196:
                    result.append(chunk)
                    chunk=command
                chunk+=' '+link
            if ' ' in chunk:result.append(chunk)
    flags=''.join('1' if k in keys else '0' for k,_ in entries())
    return result+[f'?NMShell {flags} {nightmare_act(row,c.slay_config)} {int(boss)}']


def catalog():
    out=['<?xml version="1.0" encoding="utf-8"?>','<Catalog>']
    out.append('<CBehaviorBuff id="SpireMercEliteDamage"><MaxStackCount value="255"/><InfoFlags index="Hidden" value="1"/><Modification><DamageDealtFraction index="Melee" value="0.25"/><DamageDealtFraction index="Ranged" value="0.25"/><DamageDealtFraction index="Splash" value="0.25"/><DamageDealtFraction index="Spell" value="0.25"/></Modification></CBehaviorBuff>')
    def buff(i,hp=0,dmg=0,atk=0,move=0,armor=0,t=0,taken=0,stack=1,flags='',extra='',body='',rng=0,shields=0):
        k=f'NM{i}'
        icon = (_ICONS[i-1] if isinstance(i, int) else _ICONS[0] if i == 'Shell' else
                _TRIGGER_STATES[k][0] if k in _TRIGGER_STATES else None)
        data=(fr'<Name value="Behavior/Name/{k}"/><Tooltip value="Behavior/Tooltip/{k}"/><InfoIcon value="Assets\Textures\SpireCards\{icon}.dds"/>' if icon else '<InfoFlags index="Hidden" value="1"/>')
        if t:data+=f'<Duration value="{t}"/>'
        if taken:extra+=f'<DamageResponse Chance="1" Location="Defender" ModifyFraction="{taken}"/>'
        for name,val in [('LifeArmorBonus',armor),('ShieldArmorBonus',armor),('AdditiveAttackSpeedFactor',atk),('WeaponRange',rng),('MoveSpeedMultiplier',round(1+move,3) if move else 0)]:
            if val:body+=f'<{name} value="{val}"/>'
        for name,val in [('Life',hp),('Shields',shields)]:
            if val:body+=f'<VitalMaxFractionArray index="{name}" value="{val}"/>'
        for flag in flags.split():body+=f'<StateFlags index="{flag}" value="1"/>'
        if dmg:body+=''.join(f'<DamageDealtFraction index="{x}" value="{dmg}"/>' for x in ('Melee','Ranged','Spell','Splash'))
        out.append(f'<CBehaviorBuff id="{k}"><MaxStackCount value="{stack}"/><MaxStackCountPerCaster value="{stack}"/>{data}<Modification>{body}</Modification>{extra}</CBehaviorBuff>')
    buff('Empty')
    buff('One')
    buff('Reserve',stack=65535)
    buff('Ready',extra='<DamageResponse Chance="1" Location="Defender" ModifyFraction="0" Fatal="1" Handled="NMSave" ModifyMinimumDamage="0"/>')
    out.append('<CEffectApplyBehavior id="NMSave"><WhichUnit Value="Caster"/><Behavior value="NMHit"/></CEffectApplyBehavior>')
    out.append('<CEffectDamage id="NMTrue"><Kind value="Spell"/><ArmorReduction value="0"/></CEffectDamage>')
    out.append('<CActorModel id="NMShellFX" parent="ModelAnimationStyleContinuous"><Model value="AP_Nova_Blink_Shield"/><Inherits index="BaseModelScale" value="1"/><Inherits index="Scale" value="1"/><Inherits index="Visibility" value="1"/><Host Subject="_Selectable"/><HostSiteOps Ops="SOpAttachCenter" HoldRotation="1"/><ModelFlags index="AutomateGlobalLoops" value="1"/><ModelFlags index="AllowHitTest" value="0"/><On Terms="Behavior.NMShell.On" Send="Create"/><On Terms="Behavior.NMShell.Off" Send="Destroy"/><On Terms="UnitDeath" Send="Destroy"/><On Terms="ActorOrphan" Send="Destroy"/></CActorModel>')
    out.append('<CActorRange id="NMAlertRing" parent="SpireTacticalEvacRing"><Host Subject="_Unit"/><Range value="10"/><On Terms="Behavior.NMAlert.On" Send="Create"/><On Terms="Behavior.NMAlert.Off" Send="Destroy"/><On Terms="UnitDeath" Send="Destroy"/><On Terms="ActorOrphan" Send="Destroy"/></CActorRange>')
    out.append('<CEffectCreatePersistent id="NMMist"><WhichLocation Value="TargetPoint"/><ExpireDelay value="8"/></CEffectCreatePersistent>')
    out.append('<CActorModel id="NMMistFX" parent="ModelAnimationStyleContinuous"><Model value="AP_DefilerSCBWDarkSwarm@DarkSwarm"/><HostSiteOps Ops="SOpTargetPointStationary"/><On Terms="Effect.NMMist.Start" Send="Create"/><On Terms="Effect.NMMist.Stop" Send="Destroy"/><On Terms="ActorCreation" Send="SetScale 1.6,1.6,1"/><On Terms="ActorCreation" Send="SetOpacity 0.5"/><ModelFlags index="AllowHitTest" value="0"/><On Terms="ActorCreation" Send="TimerSet 8.5 End"/><On Terms="TimerExpired; TimerName End" Send="Destroy"/><On Terms="ActorCreation" Send="Create NMMistRing"/><On Terms="ActorDestruction" Target="NMMistRing" Send="Destroy"/></CActorModel>')
    out.append('<CActorRange id="NMMistRing" parent="SpireTacticalEvacRing"><Host Subject="NMMistFX"/><Range value="6"/></CActorRange>')
    immunity='<DamageResponse Chance="1" Location="Defender" ModifyFraction="0" ModifyMinimumDamage="1"/>'
    buff('Shell',t=4,flags='Invulnerable',extra=immunity)
    buff('Hit',t=.2)
    buff('Stun',t=3,flags='Stun')
    buff('Mercury',flags='Invulnerable',extra=immunity)
    buff('Blood',taken=1.25)
    buff('Air',move=.3)
    buff('Fog',rng=-2)
    buff('Moon',body='<DamageDealtFraction index="Melee" value="0.5"/>')
    buff('AirOnly',dmg=.25)
    buff('Start',dmg=-.2)
    buff('Mid',dmg=.25)
    buff('Stand',armor=2,atk=-.15)
    buff('Lead',armor=4,t=4)
    buff('Low',armor=2)
    buff('Blind',rng=-.5,stack=80,t=1.1)
    buff('Rush',atk=.4,t=1.5)
    buff('Slow',move=-.25,t=1.5)
    buff('Last',t=2,flags='Invulnerable',extra=immunity)
    for f in ['Seen','Fallen','Charge','Young','Doom','Hunter','First','Pulse','Focus','Spent','Grown','Standby','Half','Child','Cold','Timed','Alert','Braced','Bleed','Life','Weak','Tried','Host']:
        buff(f)
    buff('Fire',t=.18)
    buff('Grace',t=15)
    buff('Fury',t=3)
    buff('Steps',stack=3)
    for i in range(1,67):
        cfg={
          3:dict(t=4,move=.35,body='<BehaviorCategoriesDisable index="Slow" value="1"/>'),
          7:dict(dmg=.18),9:dict(atk=.4,dmg=.3,t=8),11:dict(taken=1.30,atk=-.3,t=1.5),
          12:dict(taken=.7),13:dict(taken=.75,t=8),
          15:dict(extra='<DamageResponse Location="Defender" Chance="1" ModifyFraction="0.8"><Kind index="Melee" value="0"/><Kind index="Ranged" value="0"/></DamageResponse>'),
          16:dict(armor=-1,t=4,stack=3),17:dict(taken=.82),18:dict(atk=.25,t=2),21:dict(atk=.3,move=.3,t=20),
          22:dict(flags='Cloak Untargetable',t=4),24:dict(atk=.5,move=.5,flags='Invulnerable',t=5,extra=immunity),
          28:dict(hp=.03,dmg=.03,stack=25),33:dict(hp=1,armor=3,move=.4),35:dict(hp=.25,dmg=.25,rng=1,stack=4),
          36:dict(taken=1.5,t=10),38:dict(rng=1,dmg=.4,t=4),41:dict(atk=.3,taken=.75),42:dict(atk=.25,move=.25,t=3),
          43:dict(armor=2),44:dict(dmg=.5,t=30),45:dict(hp=.45,move=-.2,armor=4),46:dict(hp=.8,shields=.8,dmg=1),
          49:dict(body='<VitalRegenFractionArray index="Life" value="-1"/><VitalRegenFractionArray index="Shields" value="-1"/>'),
          51:dict(dmg=.3,move=.25,body='<BehaviorCategoriesDisable index="Slow" value="1"/><BehaviorCategoriesDisable index="Stun" value="1"/>'),
          52:dict(atk=.45),54:dict(dmg=1),55:dict(taken=1.6),56:dict(dmg=.3,hp=.3),57:dict(dmg=.5),58:dict(move=-.4,atk=-.4,taken=1.25,t=45),
          60:dict(armor=-4),61:dict(dmg=.06,hp=.06,stack=6),62:dict(dmg=.35),64:dict(dmg=.25,move=.2),65:dict(dmg=.2,hp=.2)
        }.get(i,{})
        buff(i,**cfg)
    # A loan suspends the native death handlers and the owner's seven-curse
    # bonuses without removing the unit's upgrades, cooldowns or mission flags.
    suspended = (
        'NMReady', 'NMShell', 'NMLast', 'NM24', 'NM22', 'NMStand', 'NMLow',
        'NMLead', 'NMStart', 'NMMid', 'NMAirOnly', 'NMRush',
        'AP_ThorMengskDontDie', 'AP_ThorMengskAPDontDie', 'AP_SOAHeroicShieldProcBuff',
        'AP_SOAHeroicShieldImmunity', 'APRogueEnhancedControl',
        'APRogueAutoRepair', 'APRogueDeadlyWeapons', 'APRogueEliteTrainedCore',
        'APRogueEliteRange005', 'APRogueEliteLifeArmor005', 'APRogueEliteShieldArmor005',
        'APRogueGargantuanTrainedDamage', 'APRogueGargantuanRangeQuarter',
        'APRogueKillTeamArmor', 'APRogueKillTeamBonus', 'APRogueMarauderKillTeamDamage',
    ) + tuple(f'NM{i}' for i in (3,7,9,12,13,15,17,18,21,28,33,38,41,42,43,44,45,46,49,51,52,56,57,61,62,64,65))
    # One hidden stack per original player index + 1, including neutral.
    buff('ControlPause', stack=16, body=''.join(f'<BehaviorLinkDisableArray value="{k}"/>' for k in suspended))
    # Player responses can nullify fatal damage even when no buff is present.
    # Check the *recipient* before the engine alters the original hit.
    out.append('<CValidatorUnitCompareBehaviorCount id="SpireNotBorrowed"><WhichUnit Value="Source"/><Behavior value="NMControlPause"/></CValidatorUnitCompareBehaviorCount>')
    for response in ('AP_SoAGuardianShellPlayerResponse','AP_SupplicantSacrifice'):
        out.append(f'<CPlayerResponseUnitDamage id="{response}"><ValidatorArray value="SpireNotBorrowed"/></CPlayerResponseUnitDamage>')
    return '\n'.join(out+['</Catalog>'])+'\n'

if __name__=='__main__':
    from pathlib import Path
    Path(__file__).with_name('SevenShell.xml').write_text(catalog(),'utf8')

