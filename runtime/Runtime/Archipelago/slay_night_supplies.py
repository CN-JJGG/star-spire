"""Seven Curses only. Keep the wire IDs stable, including the gap before 3019."""
# number, tier, target radius, icon, localized names and help
SUPPLIES = (
    (1, 1, 0, 'ability-protoss-barrier-upgraded', '基地防卫铁幕', 'Iron Curtain',
     '使所有已完工的主基地与防御建筑免疫伤害，防御建筑攻击速度提高50%，持续20秒。',
     'Completed town halls and defensive structures become invulnerable for 20 seconds. Defenses also attack 50% faster.'),
    (2, 2, 0, 'ability-spearofadun-guardianshell', '壳层充能器', 'Shell Charger',
     '获得3次守护之壳。己方单位与建筑护甲提高3点，持续8秒。',
     'Gain 3 shell charges. All friendly units and structures gain 3 armor for 8 seconds.'),
    (3, 2, 0, 'ability-spearofadun-shieldovercharge', '阻尼减伤力场', 'Dampening Field',
     '己方单位恢复35%最大生命值与护盾，受到的伤害降低35%，持续12秒。',
     'Restore 35% of maximum life and shields to friendly units. They take 35% less damage for 12 seconds.'),
    (4, 3, 0, 'ability-hornerhan-widowmine-deathblossom', '殉道反击信标', 'Martyr Beacon',
     '接下来20秒内，己方单位或建筑触发守护之壳或阵亡时，对周围5格敌军造成80点无视护甲的伤害，眩晕普通敌军1.5秒。',
     'For 20 seconds, friendly deaths and shell triggers deal 80 damage ignoring armor within 5 range, stunning ordinary enemies for 1.5 seconds.'),
    (5, 4, 0, 'ability-spearofadun-matrixoverload', '相位缓冲矩阵', 'Phase Buffer',
     '获得3次守护之壳。接下来25秒内，每个己方单位或建筑首次触发守护之壳时不消耗次数。',
     'Gain 3 shell charges. For 25 seconds, each friendly unit and structure gets its first shell trigger free.'),
    (6, 1, 7, 'ability-zerg-abathur-corrosivebilelarge', '强酸破甲弹', 'Acid Shell',
     '使目标位置7格内敌方单位与建筑的生命护甲和护盾护甲降低5点，持续30秒。',
     'Enemies and structures within 7 range lose 5 life and shield armor for 30 seconds.'),
    (7, 2, 8, 'hunter-seeker-weapon', '猎首标记信标', 'Headhunter Beacon',
     '标记8格内生命上限最高的首领、重甲或巨型敌军。其移速降低40%，伤害降低30%，受到的伤害提高35%，持续30秒。',
     'Mark the boss, armored or massive enemy with the most maximum life within 8 range. Reduce speed by 40% and damage by 30%, and increase damage taken by 35% for 30 seconds.'),
    (8, 2, 10, 'building-nova-bunker', '重型诱饵塔', 'Decoy Tower',
     '部署一座拥有4000生命和8护甲的诱饵塔，持续35秒。嘲讽10格内敌军与首领，摧毁或到期时对周围5格造成300点伤害。',
     'Deploy a decoy with 4000 life and 8 armor for 35 seconds. It taunts enemies and bosses within 10 range and explodes for 300 damage within 5 range on death or expiry.'),
    (9, 3, 0, 'ability-terran-emp-color', '碎甲震荡波', 'Shatterwave',
     '清空所有敌军的护盾。敌军无法恢复护盾，造成的伤害降低30%，持续20秒。',
     'Remove all enemy shields. For 20 seconds enemies cannot regain shields and deal 30% less damage.'),
    (10, 4, 4, 'ability-spearofadun-solarlance', '轨道穿心矛', 'Orbital Lance',
     '1.5秒后对4格内敌军造成600点伤害。生命上限超过1500的首领或巨型目标额外受到最大生命值20%的真实伤害，最多2500点，并眩晕4秒。',
     'After 1.5 seconds deal 600 damage within 4 range. Bosses and massive enemies above 1500 maximum life take 20% of maximum life in extra true damage, capped at 2500, and are stunned for 4 seconds.'),
    (11, 1, 12, 'ability-terran-scannersweep-color', '净化照明弹', 'Purifying Flare',
     '照亮12格区域并提供侦测，持续45秒。解除敌军隐形，迫使可出土的敌军出土。区域内己方单位射程提高1格，伤害提高15%。',
     'Reveal and detect within 12 range for 45 seconds. Suppress enemy cloaking and force burrowed enemies to surface where possible. Friendly units inside gain 1 range and 15% damage.'),
    (12, 2, 6, 'ability-protoss-dualgravitonbeam', '重力锚定场', 'Gravity Anchor',
     '使6格内敌军移动速度降低60%，空军可被对地武器和近战攻击命中，持续12秒。',
     'For 12 seconds enemies within 6 range move 60% slower. Ground attacks, including melee, can hit aircraft inside.'),
    (13, 2, 5, 'ability-protoss-stasistrap', '静滞隔离墙', 'Stasis Wall',
     '冻结5格内敌军12秒，首领与英雄冻结5秒。解冻后攻击速度降低35%，持续8秒。',
     'Freeze enemies within 5 range for 12 seconds, or 5 seconds for bosses and heroes. They attack 35% slower for 8 seconds afterward.'),
    (14, 3, 0, 'ability-protoss-disruptionblast', '虚空逆流脉冲', 'Void Pulse',
     '对全图生命上限不超过160的非首领敌军造成130点伤害。每击杀1个获得15晶体矿和5高能瓦斯，最多750晶体矿和250高能瓦斯。',
     'Deal 130 damage to non-boss enemies with at most 160 maximum life. Gain 15 minerals and 5 gas per kill, up to 750 minerals and 250 gas.'),
    (15, 4, 8, 'ability-zeratul-darkarchon-maelstrom', '黑洞奇点信标', 'Singularity',
     '持续6秒，将8格内非首领敌军吸向中心，首领减速50%。每秒造成45点伤害，坍缩时再造成250点伤害。',
     'Pull non-boss enemies within 8 range inward for 6 seconds. Bosses are slowed by 50%. Deal 45 damage per second and 250 more on collapse.'),
    (16, 1, 0, 'building-terran-supplydepot', '战时征用箱', 'Requisition Crate',
     '立即获得600晶体矿和300高能瓦斯。训练、孵化与折跃速度提高50%，持续20秒。',
     'Gain 600 minerals and 300 gas. Train, hatch and warp in units 50% faster for 20 seconds.'),
    (19, 3, 0, 'ability-terran-stimpack-color', '过载血战剂', 'Overdrive Serum',
     '己方战斗单位损失25%当前生命值，不会致死。获得最大生命值50%的屏障，攻速提高40%，伤害提高30%，攻击吸血15%，持续20秒。',
     'Combat units lose 25% of current life nonlethally. Gain a barrier worth 50% of maximum life, 40% attack speed, 30% damage and 15% attack life steal for 20 seconds.'),
)
IDS = frozenset(3000 + row[0] for row in SUPPLIES)
VISION = frozenset(3000 + n for n, _, radius, *_ in SUPPLIES if radius and n != 11)


def entries():
    for n, tier, radius, art, zh, en, help_zh, help_en in SUPPLIES:
        yield dict(id=3000+n, quality=tier, target='point' if radius else 'instant',
                   relic_races=[], nightmare_only=True, icon=f'icons/btn-{art}.png',
                   name=dict(zhCN=zh, enUS=en), description=dict(zhCN=help_zh, enUS=help_en))


def native_inventory(rows):
    """Compile the rarity check from the same catalog as the launcher."""
    import json
    from pathlib import Path
    base = json.loads(Path(__file__).with_name("slay_assets").joinpath("adventure_gear_catalog.json").read_text("utf8"))
    rare = {i for i, row in rows if row['quality'] >= 2}
    for row in base['potion'].values():
        name = row.get('native_consumable', '').split('::')
        if len(name) == 2 and name[1].isdigit() and row.get('quality',1) >= 2:
            rare.add(int(name[1]))
    checks = ['bool NSFine(int k) {']
    ids = sorted(rare)
    for i in range(0, len(ids), 8):
        checks.append('    if (' + ' || '.join(f'k=={j}' for j in ids[i:i+8]) + ') { return true; }')
    return ('\n'.join(checks) + '\n    return false;\n}\n').encode('ascii')

