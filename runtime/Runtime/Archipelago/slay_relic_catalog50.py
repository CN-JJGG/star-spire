"""Cross-commander relics. Keys are part of the save format, independent of display order."""

EVOLUTIONS = {"spire_45": "spire_45_plus", "spire_46": "spire_46_plus"}

# Quality, launcher icon, names, descriptions. Evolved forms only enter play via
# their base relics. They have their own data for inventory and linked tooltips.
_RELICS = {
    "spire_01": (1, "btn-tips-resourcecaches", "零钱袋", "Coin Purse",
        "在商店购买商品后，若军费不足100，立即返还45军费。每层最多触发2次。",
        "After a shop purchase, receive 45 credits if you have less than 100 left. Triggers up to 2 times per floor."),
    "spire_02": (1, "btn-upgrade-mengsk-engineeringbay-dominionweaponslevel0", "旧邮票", "Old Stamp",
        "普通战斗胜利后，收集1枚邮票。每集齐3枚，消耗邮票并获得160军费。",
        "Each normal victory grants 1 stamp. Every 3 stamps are exchanged for 160 credits."),
    "spire_03": (1, "btn-research-terran-ultracapacitors", "牛皮纸袋", "Paper Bag",
        "进入商店时，若军费不足200，立即获得80军费。每层限1次。",
        "Enter the shop with less than 200 credits to receive 80 credits. Limited to 1 use per floor."),
    "spire_04": (2, "icon-bargain-bin-prices", "价签枪", "Pricing Gun",
        "每批商品中，售价最低的商品额外降价50%，最低1军费。可与促销叠加，每层限购1次。",
        "The cheapest item in each stock costs an extra 50% less, down to 1 credit. Stacks with sales. Limit of 1 discounted purchase per floor."),
    "spire_05": (2, "btn-tips-sellzergbiosamples", "典当票", "Pawn Ticket",
        "每次主动丢弃支援栏中的支援品，获得100军费。每层最多触发2次。",
        "Gain 100 credits for discarding a support item from your support bar. Triggers up to 2 times per floor."),
    "spire_06": (2, "btn-magellan-computation-systems", "铜算筹", "Copper Tally",
        "战斗胜利时，若本层尚未刷新过商店，额外获得65军费。",
        "Gain 65 extra credits after each victory if you have not refreshed the shop on this floor."),
    "spire_07": (2, "btn-ability-hornerhan-raven-analyzetarget", "旧地图", "Old Map",
        "进入高危战斗节点时，立即获得110军费。赢得该场战斗后，再获得1次检查点重抽机会。",
        "Gain 110 credits on entering a high-risk battle node. Win that battle to gain 1 checkpoint reroll."),
    "spire_08": (3, "btn-upgrade-mengsk-blimp-propagandaamplification", "封蜡印", "Wax Seal",
        "每次刷新商店时，有50%概率额外选中1件商品降价65%出售。",
        "Each shop refresh has a 50% chance to put 1 additional item on sale at 65% off."),
    "spire_09": (3, "btn-tips-missioncase", "铁皮钱箱", "Tin Cashbox",
        "获得时存入最多200军费。此后每完成一场战斗，箱中增加80军费。完成4场后自动开箱，取回全部军费。",
        "Deposit up to 200 credits on pickup. Each battle adds 80 credits to the box. After 4 battles, collect its entire contents."),
    "spire_10": (3, "btn-upgrade-nova-equipment-ghostvisor", "验钞灯", "Banknote Detector",
        "每次购买促销商品，立即返还50军费，下一场战斗开局额外获得130晶体矿。可叠加。",
        "Each sale purchase refunds 50 credits and grants 130 extra starting minerals in the next battle. Stacks."),
    "spire_11": (4, "btn-rogue-forces", "黑市通行证", "Black Market Pass",
        "每次刷新商店，额外上架1件遗物。商店内所有遗物售价降低25%。",
        "Each shop refresh adds 1 extra relic. All relics in the shop cost 25% less."),
    "spire_12": (4, "btn-argus-talisman", "金秤杆", "Golden Steelyard",
        "每进入一个新星区或完成4场战斗，若军费超过600，获得一件随机稀有遗物（稀有已空时改为精良），否则获得325军费。同场只结算一次。",
        "On entering a new sector or completing 4 battles, gain a random rare relic (uncommon if no rares remain) if you have more than 600 credits. Otherwise gain 325 credits. At most once per battle."),
    "spire_13": (1, "btn-research-terran-orbitalstrikerally", "便签本", "Memo Pad",
        "每次使用检查点重抽，下一场战斗开局额外获得130晶体矿。每场最多叠加3次。",
        "Each checkpoint reroll grants 130 extra starting minerals in the next battle. Up to 3 stacks per battle."),
    "spire_14": (1, "btn-ability-terran-load", "旧夹子", "Old Clip",
        "拾取时获得一件随机精良或稀有支援品。此后每获得一件遗物，获得1次检查点重抽机会。",
        "Receive a random uncommon or rare support item on pickup. Each subsequent relic grants 1 checkpoint reroll."),
    "spire_15": (1, "btn-upgrade-raynor-incineratorgauntlets", "牛皮手套", "Leather Gloves",
        "战斗中使用支援栏最右侧的支援品时，立即获得200晶体矿和100高能瓦斯。无需装满，每场限1次。",
        "Use the rightmost occupied support slot to gain 200 minerals and 100 vespene gas. Works with a partially filled bar. Limit 1 per battle."),
    "spire_16": (2, "btn-techupgrade-terran-rapiddeployment-color", "打孔卡", "Punch Card",
        "每次战后招募单位，下一场战斗开局额外获得260晶体矿和130高能瓦斯。德哈卡改为每次装配新器官时触发，重复装卸同一件不计。",
        "Each post-battle unit recruitment grants 260 extra starting minerals and 130 vespene gas in the next battle. Dehaka triggers this on first equipping each new organ. Re-equipping it does not count."),
    "spire_17": (2, "btn-upgrade-terran-optimizedlogistics", "工具腰带", "Tool Belt",
        "开战时，若支援栏前6格中有至少3种不同的支援品，本场己方所有单位移动速度提高8%，建造和训练速度提高13%。",
        "Start with at least 3 distinct support items in the first 6 slots to gain 8% movement speed and 13% construction and training speed for the battle."),
    "spire_18": (2, "btn-upgrade-reducedupgraderesearchcost", "旧磁带", "Old Cassette",
        "每场战斗首次使用支援品后，己方训练、孵化与折跃速度提高80%，持续25秒。",
        "The first support item used each battle increases training, hatching and warp-in speed by 80% for 25 seconds."),
    "spire_19": (3, "btn-upgrade-terran-highcapacityfueltanks", "真空罐", "Vacuum Canister",
        "战斗胜利时，若本场未使用支援品，随机获得一件精良或稀有支援品。支援栏已满时改为获得120军费。",
        "Win without using a support item to receive a random uncommon or rare one. Gain 120 credits instead if your support bar is full."),
    "spire_20": (3, "icon-biomass-zerg", "标本盒", "Specimen Case",
        "每集齐1件普通、1件精良和1件稀有遗物，己方所有单位最大生命值和伤害提高4%。每件遗物只计入一组，最多4组。",
        "Each set of 1 common, 1 uncommon and 1 rare relic grants your units 4% maximum life and damage. Each relic counts once. Up to 4 sets."),
    "spire_21": (4, "btn-iconic-wavelength-flux", "万花筒", "Kaleidoscope",
        "每场战斗首次使用支援品时，场上所有己方战斗单位随机获得同一种加成，持续25秒。攻击速度提高25%、移动速度提高25%或护甲提高3点。",
        "The first support item used each battle grants all your combat units currently on the field one random bonus for 25 seconds, either 25% attack speed, 25% movement speed or 3 armor."),
    "spire_22": (4, "btn-abilty-terran-lockdown@scbw", "密码锁", "Combination Lock",
        "未使用检查点重抽便获胜时，额外获得1次战后科技或器官抽取和50军费。触发后间隔2场战斗。仍受每关抽取上限限制，七咒之梦魇下科技仍为二选一。",
        "Win without a checkpoint reroll to gain 1 extra technology or organ draw and 50 credits if the mission draw cap allows it. Wait 2 battles before it can trigger again. Nightmare still offers a choice of two technologies."),
    "spire_23": (1, "btn-ability-mengsk-trooper-advancedconstruction", "旧铁锹", "Old Shovel",
        "每场战斗开局额外获得1名工人。前2分钟，己方工人的移动速度提高27%。",
        "Start each battle with 1 extra worker. Your workers move 27% faster for the first 2 minutes."),
    "spire_24": (1, "btn-atx-batteries", "保温杯", "Thermos",
        "每场战斗进行至3分钟时，立即获得325晶体矿和130高能瓦斯。",
        "At the 3-minute mark of each battle, gain 325 minerals and 130 vespene gas."),
    "spire_25": (1, "btn-upgrade-terran-durablematerials", "卷尺", "Tape Measure",
        "己方补给建筑与防御建筑的建造时间缩短三分之一。",
        "Your supply and defensive structures take one third less time to build."),
    "spire_26": (1, "btn-progression-hornerhan-6-mirabuildtime", "粉笔盒", "Chalk Box",
        "每场战斗建成首座采气建筑和首座出兵建筑时，各返还100晶体矿和65高能瓦斯。每类限1次。",
        "Complete your first gas structure and your first production structure to receive 100 minerals and 65 vespene gas for each. Limit 1 per category per battle."),
    "spire_27": (2, "talent-artanis-level14-startingmaxsupply", "水平仪", "Spirit Level",
        "剩余人口空间不少于16时，己方所有生产建筑的训练、孵化与折跃速度提高26%。",
        "With at least 16 spare supply, your production structures train, hatch and warp in units 26% faster."),
    "spire_28": (2, "btn-stabilized-electrodes", "手摇发电机", "Hand Crank Generator",
        "每建成一座建筑，所有带能量的己方单位和建筑立即恢复13点能量。每10秒最多触发一次。",
        "Completing a structure restores 13 energy to all your units and structures that use energy. At most once every 10 seconds."),
    "spire_29": (2, "btn-upgrade-terran-trilithium-power-cell", "旧电表", "Old Power Meter",
        "每累计采集2000晶体矿，额外获得160高能瓦斯。每场战斗最多触发8次。",
        "Gain 160 vespene gas for every 2000 minerals gathered. Up to 8 times per battle."),
    "spire_30": (3, "btn-research-terran-commandcenterreactor", "千斤顶", "Hydraulic Jack",
        "己方所有主基地建筑最大生命值提高35%，护甲提高3点，生产工人的速度提高33%。",
        "Your town halls gain 35% maximum life and 3 armor, and train workers 33% faster."),
    "spire_31": (3, "btn-research-terran-microfiltering", "变压器", "Transformer",
        "己方所有采气建筑每次采集额外获得1高能瓦斯。每累计采集16高能瓦斯，再获得1高能瓦斯。",
        "Your gas harvesting structures yield 1 extra vespene gas per harvest. Gain 1 more gas for every 16 gathered."),
    "spire_32": (4, "btn-ability-kerrigan-twindrones", "备用矿车", "Spare Mine Cart",
        "建成新基地使己方主基地数量增加时，在新基地旁免费获得5名工人，并返还200晶体矿。每场战斗最多触发3次。",
        "When completing a new base increases your town hall count, gain 5 free workers beside it and recover 200 minerals. Up to 3 times per battle."),
    "spire_33": (1, "talent-raynor-level14-infantryattackspeed", "发令枪", "Starting Pistol",
        "每场战斗前4分钟，己方轻甲单位攻击速度提高15%，移动速度提高10%。",
        "For the first 4 minutes of each battle, your light units gain 15% attack speed and 10% movement speed."),
    "spire_34": (1, "btn-juggernaut-plating-herc", "防空衬板", "Anti-Air Plating",
        "己方地面单位受到来自空中单位的伤害降低12%。",
        "Your ground units take 12% less damage from air units."),
    "spire_35": (1, "btn-upgrade-raynor-stabilizermedpacks", "止血带", "Tourniquet",
        "己方单位生命值低于40%时，每秒额外恢复2点生命值。",
        "Your units below 40% life regenerate 2 extra life per second."),
    "spire_36": (2, "btn-upgrade-terran-magfieldaccelerator", "磁铁", "Magnet",
        "己方单位对敌方机械单位造成的伤害提高15%。",
        "Your units deal 15% more damage to enemy mechanical units."),
    "spire_37": (2, "btn-techupgrade-terran-ocularimplants", "滤镜片", "Lens Filter",
        "己方单位对敌方灵能或重甲单位造成的伤害提高10%。己方侦测单位视野增加2格。",
        "Your units deal 10% more damage to psionic or armored enemies. Your detectors gain 2 sight range."),
    "spire_38": (2, "btn-techupgrade-terran-nano-botinjectors", "冷敷袋", "Cold Pack",
        "己方带能量的单位施放技能后，护甲提高2点，移动速度提高15%，持续4秒。每个单位的冷却时间为8秒。",
        "After casting an ability, your units with energy gain 2 armor and 15% movement speed for 4 seconds. Each unit has an 8-second cooldown."),
    "spire_39": (3, "btn-upgrade-nova-equipment-rangefinderoculus", "测距仪", "Rangefinder",
        "己方远程单位攻击距离自身超过6格的敌人时，造成的伤害提高15%。",
        "Your ranged units deal 15% more damage when attacking enemies more than 6 units away."),
    "spire_40": (3, "btn-techupgrade-terran-combatshield-color", "防爆盾", "Blast Shield",
        "己方近战单位首次受到攻击后，受到的伤害降低35%，持续3秒。每个单位每15秒最多触发一次。",
        "When first attacked, your melee units take 35% less damage for 3 seconds. Each unit can trigger this once every 15 seconds."),
    "spire_41": (3, "btn-high-voltage-capacitors", "蓄能电容", "Storage Capacitor",
        "己方单位每累计击杀25名敌人，场上所有己方单位立即恢复15%最大生命值和15%最大护盾值。冷却时间为20秒。",
        "Every 25 enemy kills by your units restore 15% of maximum life and 15% of maximum shields to all your units on the field. Cooldown is 20 seconds."),
    "spire_42": (4, "icon-time-protoss", "节拍器", "Metronome",
        "每60秒交替切换全军加成。第1分钟起，奇数分钟攻击速度提高20%，偶数分钟护甲提高2点、移动速度提高15%。",
        "Army bonuses alternate every 60 seconds. Odd minutes grant 20% attack speed, starting in minute 1. Even minutes grant 2 armor and 15% movement speed."),
    "spire_43": (1, "btn-upgrade-kerrigan-assimilationaura", "旧硬币", "Old Coin",
        "每场战斗开局抛掷一次硬币。正面获得450晶体矿，反面获得260高能瓦斯。",
        "Flip a coin at the start of each battle. Heads grants 450 minerals. Tails grants 260 vespene gas."),
    "spire_44": (1, "btn-ability-mengsk-ghost-pyrokineticimmolation_orange", "半截蜡烛", "Candle Stub",
        "每场战斗前6分钟，己方所有单位视野增加3格，伤害提高10%。",
        "For the first 6 minutes of each battle, your units gain 3 sight range and 10% damage."),
    "spire_45": (2, "btn-jerry-rigged-patchjob", "毛坯齿轮", "Rough Gear",
        "初始无战斗加成。持有期间在商店购买商品和刷新累计花费1000军费（七咒之梦魇下为800军费）后，蜕变为精密齿轮。建筑建造与单位训练、孵化、折跃速度提高33%，每场前2座建筑的建造时间额外减半。",
        "No initial combat bonus. Spend 1000 credits on shop purchases and refreshes (800 in Seven Curses) to transform into Precision Gear. Gain 33% construction, training, hatching and warp-in speed. The first 2 structures each battle also take half the time to build."),
    "spire_46": (2, "btn-seismic-sonar", "生锈罗盘", "Rusty Compass",
        "初始无战斗加成。持有期间累计经过4个高危或未知节点后，蜕变为星象罗盘。每场开局额外获得520晶体矿和260高能瓦斯，高危与首领战中己方单位伤害提高12%。",
        "No initial combat bonus. Visit 4 high-risk or unknown nodes while holding this relic to transform it into the Celestial Compass. Start each battle with 520 extra minerals and 260 vespene gas. Your units deal 12% more damage in high-risk and boss battles."),
    "spire_47": (3, "btn-eye-of-wrath", "赌桌筹码", "Casino Chip",
        "战斗胜利时，若用时不超过15分钟，额外获得200军费。若用时超过20分钟，扣除50军费，最低扣至0。",
        "Win within 15 minutes to gain 200 extra credits. A victory after 20 minutes costs 50 credits, down to a minimum balance of 0."),
    "spire_48": (3, "btn-integrated-power", "弹簧秤", "Spring Scale",
        "己方占用不超过2人口的单位伤害提高15%，占用不少于4人口的单位最大生命值降低10%。",
        "Your units costing 2 supply or less deal 15% more damage. Those costing 4 supply or more lose 10% maximum life."),
    "spire_49": (4, "btn-latticed-shielding", "棱镜块", "Prism Block",
        "己方所有单位最大生命值降低15%，获得相当于降低前最大生命值30%的护盾，每秒额外恢复1点护盾。",
        "Your units lose 15% maximum life and gain shields equal to 30% of their previous maximum life, regenerating 1 extra shield per second."),
    "spire_50": (4, "btn-juggernaut-plating-marauder", "铅坠", "Lead Weight",
        "己方所有战斗单位移动速度降低10%，护甲提高3点，最大生命值提高20%，并免疫减速效果。眩晕等控制效果仍然生效。",
        "Your combat units lose 10% movement speed but gain 3 armor, 20% maximum life and immunity to slows. Stuns and other control effects still apply."),
    "spire_45_plus": (4, "btn-modernized-servos", "精密齿轮", "Precision Gear",
        "己方建筑建造与单位训练、孵化、折跃速度提高33%。每场战斗前2座建筑的建造时间额外减半。",
        "Gain 33% construction, training, hatching and warp-in speed. The first 2 structures each battle also take half the time to build."),
    "spire_46_plus": (4, "btn-ability-spearofadun-orbitalassimilator", "星象罗盘", "Celestial Compass",
        "每场战斗开局额外获得520晶体矿和260高能瓦斯。高危与首领战中，己方单位伤害提高12%。",
        "Start each battle with 520 extra minerals and 260 vespene gas. Your units deal 12% more damage in high-risk and boss battles."),
}


def relic_entries():
    entries = {}
    for key, (quality, icon, zh, en, zh_text, en_text) in _RELICS.items():
        entries[key] = {
            "name": {"zhCN": zh, "enUS": en},
            "description": {"zhCN": zh_text, "enUS": en_text},
            "icon": f"icons/{icon}.png",
            "quality": quality,
            "price": (750, 1000, 1250, 1500)[quality - 1],
            "effects": [],
            "unit_relic": False,
            "authored_description": True,
            "mechanics": {"expansion_relic": key},
        }
    for base, evolved in EVOLUTIONS.items():
        entries[evolved].update(event_only=True, evolved_from=base)
    return entries


# The equipment list explains the entire rule. A unit's status bar instead
# identifies the particular phase, target or random roll currently active.
def native_strings(locale):
    zh = locale == 'zhCN'
    rows = relic_entries()
    strings = {}

    def put(n, suffix='', status='', text=''):
        row = rows[f'spire_{n:02}' + ('_plus' if n in (45, 46) else '')]
        link = f'SpireField{n}{suffix}'
        label = ('遗物：' if zh else 'Relic: ') + row['name'][locale]
        if status:
            label += f'（{status}）' if zh else f' ({status})'
        strings['Behavior/Name/' + link] = label
        strings['Behavior/Tooltip/' + link] = (text or row['description'][locale]).replace('\n', '<n/>')

    for n in range(1, 51):
        put(n)
    for i in range(1, 5):
        put(20, 'Set'+str(i), f'{i}组' if zh else f'{i}x',
            f'最大生命值和伤害提高{i*4}%。' if zh else f'Maximum life and damage increased by {i*4}%.')
    for n, suffix, status, english, text, effect in (
        (17, 'Work', '生产', 'Production', '建造和训练速度提高13%。', 'Construction and training speed increased by 13%.'),
        (21, 'Attack', '攻速', 'Attack speed', '攻击速度提高25%，持续25秒。', 'Attack speed increased by 25% for 25 seconds.'),
        (21, 'Speed', '移速', 'Movement speed', '移动速度提高25%，持续25秒。', 'Movement speed increased by 25% for 25 seconds.'),
        (21, 'Armor', '护甲', 'Armor', '护甲提高3点，持续25秒。', 'Armor increased by 3 for 25 seconds.'),
        (42, 'Attack', '进攻', 'Offense', '攻击速度提高20%。每60秒切换一次节拍。', 'Attack speed increased by 20%. The beat changes every 60 seconds.'),
        (42, 'Guard', '防守', 'Defense', '护甲提高2点，移动速度提高15%。每60秒切换一次节拍。', 'Gain 2 armor and 15% movement speed. The beat changes every 60 seconds.'),
        (48, 'Small', '轻载', 'Light', '此单位伤害提高15%。', 'This unit deals 15% more damage.'),
        (48, 'Large', '重载', 'Heavy', '此单位最大生命值降低10%。', 'This unit has 10% less maximum life.'),
    ):
        put(n, suffix, status if zh else english, text if zh else effect)
    put(45, 'Fast', '快速施工' if zh else 'Rapid Construction',
        '前两座建筑建造时间减半。' if zh else 'The first two structures take half the usual time to build.')
    return strings
