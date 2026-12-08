"""Build the reviewable hero catalog delta from imported donor definitions."""
from pathlib import Path
from copy import deepcopy
import json
import hashlib
import shutil
import struct
import re
import xml.etree.ElementTree as E

HERE = Path(__file__).resolve().parent
FEATURE = HERE.parent
PAYLOAD = FEATURE.parent
SC2 = PAYLOAD.parent.parent
NATIVE = FEATURE / 'native/Base.SC2Data/GameData'
OFFICIAL = SC2 / 'StarCraftIIAgent/DataEditorXML/SC2GameDataComponents/campaigns/swarmstory.sc2campaign/Base.SC2Data/GameData'


def write_xml(path, root):
    path.parent.mkdir(parents=True, exist_ok=True)
    E.indent(root, space='    ')
    E.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)


def ints(node):
    return {n.find('Field').get('Id'): int(n.get('Int', '0')) for n in node.findall('Int')}


def native_button_atlas(payload):
    """Dialog buttons consume vertically stacked normal and hover frames."""
    if payload[:4] != b'DDS ':
        raise ValueError('Expected a native DDS icon')
    height, width = struct.unpack_from('<II', payload, 12)
    if height == width * 2:
        return payload
    if height != width or len(payload) != 128 + width * height * 4 or struct.unpack_from('<I', payload, 88)[0] != 32:
        raise ValueError('Expected one uncompressed square native icon')
    header = bytearray(payload[:128])
    struct.pack_into('<I', header, 12, height * 2)
    return bytes(header) + payload[128:] + payload[128:]


def set_hero_icons(items):
    """Decode each native talent icon, retaining the portrait for hero/levels."""
    from PIL import Image
    talents = {n.get('id'): n for n in E.parse(NATIVE / 'AP_SH_HeroAbilData.xml').getroot()}
    buttons = {n.get('id'): n for n in E.parse(NATIVE / 'AP_SH_ButtonData.xml').getroot()}
    for name, row in items.items():
        if row['kind'] != 'ability':
            row['ui_icon'] = 'slay_assets/commanders/stukov_icon.png'
            continue
        # The talent catalog is authoritative for all 19 purchased talents.
        # Dominance is the additional research outside those talent slots.
        ident = row.get('hero_abil') or row['native_ability']
        catalog = 'HeroAbil' if row.get('hero_abil') else 'Button'
        node = talents[ident] if catalog == 'HeroAbil' else buttons[ident]
        asset = node.find('Icon').get('value')
        source = FEATURE / 'native/Base.SC2Assets' / asset.replace('\\', '/')
        if not source.is_file() or source.read_bytes()[:4] != b'DDS ':
            raise ValueError('Missing native hero skill DDS: ' + str(source))
        target = FEATURE / 'icons/hero' / (Path(asset.replace('\\', '/')).stem + '.png')
        target.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as image:
            image.convert('RGBA').save(target)
        row.update(source_icon=asset, source_icon_catalog=catalog + ',' + ident,
                   ui_icon=target.relative_to(PAYLOAD).as_posix())


def main():
    user = E.parse(OFFICIAL / 'UserData.xml').getroot()
    ability_meta = next(n for n in user if n.get('id') == 'KerriganAbility')
    meta = {n.get('Id'): ints(n) for n in ability_meta.findall('Instances')}
    levels = next(n for n in user if n.get('id') == 'KerriganLevels')
    level_rows = {n.get('Id'): ints(n) for n in levels.findall('Instances')}
    sums = {field: sum(level_rows.get(str(i).zfill(2), {}).get(field, 0) for i in range(1, 71)) for field in ('Life', 'Energy', 'Damage', 'Armor')}
    translations = {
        'MassInfestation': ('Mass Infestation', '群体寄生'), 'VolunteerRecruits': ('Volunteer Recruits', '志愿征召'),
        'Inspire': ('Deploy Revitalizer', '部署活化器'), 'AdrenalPathogen': ('Adrenal Pathogen', '腺体病原体'),
        'IndignantCreep': ('Indignant Creep', '愤怒菌毯'), 'SpawnInfestedTerrans': ('Spawn Infested Terrans', '召唤被感染的人类'),
        'Aleksander': ('Summon Aleksander', '召唤亚历山大号'), 'BewilderingCombo': ('Energy Siphon', '能量虹吸'),
        'BiomassRecovery': ('Biomass Recovery', '生物质回收'), 'DynamicAssault': ('Dynamic Assault', '动态突击'),
        'ImprovedOverlords': ('Improved Overlords', '强化王虫'), 'RegenerationAura': ('Regeneration Aura', '再生光环'),
        'SummonApocalisk': ('Summon Apocalisk', '召唤末日巨兽'), 'FieldPromotion': ('Field Promotion', '战场晋升'),
        'CorrosiveBlast': ('Devastating Shot', '毁灭射击'), 'AssimilationStrike': ('Assimilation Strike', '同化打击'),
        'AcidWave': ('Acid Wave', '酸液波'), 'TacticalRetreat': ('Tactical Nydus', '战术坑道'),
        'ResearchGrants': ('Research Grants', '研究补助'), 'MassFrenzy': ('Mass Frenzy', '群体狂暴'),
        'VespeneEfficiency': ('Vespene Efficiency', '瓦斯效率'),
    }
    summaries = {
        'MassInfestation': ('Creates one persistent infestation site that spawns infested infantry and damages nearby enemies. A new site replaces the previous one.', '在目标位置建立持续产出被感染的步兵、伤害附近敌人的寄生点；同时最多存在一个，新建会替换旧点。'),
        'VolunteerRecruits': ('Raises the infested colonist-compound cap to 10 and halves its supply cost.', '被感染的移民营数量上限提高至10个，人口消耗降低50%。'),
        'Inspire': ('Deploys a beacon that restores 100 life to nearby allies over 10 seconds.', '部署活化信标，在10秒内为附近友军恢复100点生命。'),
        'AdrenalPathogen': ('Kills empower nearby allies; empowered units spread the same effect when they kill enemies.', '斯托科夫击杀敌人后强化附近友军；强化中的友军取得击杀时会继续扩散强化效果。'),
        'IndignantCreep': ('Friendly creep slows enemies by 30% and reduces their healing.', '友方菌毯使敌人移动速度降低30%，并降低其受到的治疗效果。'),
        'SpawnInfestedTerrans': ('Summons four temporary infested marines at the target point.', '在目标位置召唤4名具有持续时间的被感染的陆战队员。'),
        'Aleksander': ('Summons Aleksander for 60 seconds, with tentacle control, corrupted Yamato, missile pods and tactical jump. Its crash leaves a temporary wreck.', '召唤持续60秒的亚历山大号，保留触手控制、腐化大和炮、感染导弹巢及战术跳跃；坠毁后保留临时残骸。'),
        'BewilderingCombo': ('When energy is insufficient, native switches replace the appropriate spell energy cost with life. Attacks also siphon energy from targets that have energy.', '能量不足时，按技能档位用生命值代替相应能量消耗；攻击还可从有能量的目标身上虹吸能量。'),
        'BiomassRecovery': ('Biomechanical units automatically regenerate one biomass every 30 seconds.', '生物机械单位每30秒自动生成1点生物质。'),
        'DynamicAssault': ('Damages the target and grants nearby allies +1 armor for 10 seconds, stacking up to five times. Stores three charges.', '伤害目标，并使附近友军护甲提高1点，持续10秒、最多叠加5层；最多储存3次充能。'),
        'ImprovedOverlords': ('Improves Overlord supply and greatly shortens its cocoon hatch time.', '提高王虫的人口供给，并大幅缩短其感染茧孵化时间。'),
        'RegenerationAura': ('Stukov periodically restores life to nearby allied units.', '斯托科夫周期性恢复附近友方单位的生命值。'),
        'SummonApocalisk': ('Summons a heavily armored Apocalisk for 60 seconds with landing-area damage and its attacks and charge.', '召唤持续60秒的重装末日巨兽，在着陆区造成范围伤害，拥有范围攻击与冲锋能力。'),
        'FieldPromotion': ('Permanently promotes allied units, granting +50% maximum life and damage. Up to six supply can remain promoted; the oldest promotion is removed when the cap is exceeded.', '永久晋升友军，使最大生命和伤害提高50%。最多保留6人口的晋升单位；超额时移除最早的晋升。'),
        'CorrosiveBlast': ('Deals 150 damage, plus 50 against armored targets. The target takes 50% more damage for five seconds.', '造成150点伤害，对重甲额外造成50点；使目标在5秒内受到的伤害提高50%。'),
        'AssimilationStrike': ('Deals 100 damage. If the marked target dies within five seconds, returns its mineral and gas costs to the caster.', '造成100点伤害；标记目标若在5秒内死亡，则向施法者返还其晶体矿和瓦斯消耗。'),
        'AcidWave': ('Launches an acid wave that slows movement by 75% and attack speed by 25% for eight seconds; heroic targets are affected for 3.5 seconds.', '释放酸液波，使敌人移动速度降低75%、攻击速度降低25%，持续8秒；英雄目标持续3.5秒。'),
        'TacticalRetreat': ('Creates a tactical Nydus at the target point. At most two remain active; creating another removes the oldest.', '在目标位置创建战术坑道，最多同时存在2个；再次创建会移除最早的坑道。'),
        'ResearchGrants': ('Reduces supported infested research resource costs and research time by 20%.', '使支持的感染科技研究资源消耗与研发时间降低20%。'),
        'MassFrenzy': ('Grants all temporary allied infested infantry +50% movement and attack speed for 15 seconds.', '使地图上所有临时友方被感染的步兵的攻击与移动速度提高50%，持续15秒。'),
        'VespeneEfficiency': ('Infested SCVs harvest 1 additional vespene gas per trip.', '被感染的SCV每次采集高能瓦斯时额外获得1点高能瓦斯。'),
        'InfestedDominance': ('Permanently takes control of a visible enemy unit. Cannot target structures, heroic units or invulnerable targets.', '永久夺取可见敌方单位的控制权；不能以建筑、英雄或无敌单位为目标。'),
    }
    ability_ids={'CorrosiveBlast':'DevastatingShot','DynamicAssault':'DynamicAssault','SpawnInfestedTerrans':'StukovInfestedTerrans','Inspire':'DeployRevitalizer','AssimilationStrike':'AssimilationStrike','AcidWave':'AcidWave','MassFrenzy':'MassFrenzy','TacticalRetreat':'TacticalNydusDummy','FieldPromotion':'FieldPromotion','SummonApocalisk':'StukovSummonApocalisk','Aleksander':'MZSummonAleksander','MassInfestation':'MassInfestation','InfestedDominance':'InfestedDominance'}
    ability_nodes={n.get('id'):n for n in E.parse(NATIVE/'AP_SH_AbilData.xml').getroot()}
    def describe(upgrade,required):
        en,zh=summaries[upgrade]
        native_ability=ability_ids.get(upgrade)
        stats={}
        if native_ability:
            a=ability_nodes['AP_SH_'+native_ability]
            cost=a.find('Cost')
            if cost is None:cost=a.find('InfoArray')
            if cost is not None:
                energy=next((v.get('value','0') for v in cost.findall('Vital') if v.get('index')=='Energy'),'0')
                cooldown=cost.find('Cooldown')
                cd=cooldown.get('TimeUse','0') if cooldown is not None else '0'
                initial=cooldown.get('TimeStart','0') if cooldown is not None else '0'
                stats.update(native_ability='AP_SH_'+native_ability,energy_cost=float(energy),cooldown_seconds=float(cd),initial_cooldown_seconds=float(initial))
                en+=f' Energy: {energy}. Cooldown: {cd}s.'
                zh+=f' 能量消耗：{energy}；冷却：{cd}秒。'
                if float(initial)>0:
                    en+=f' Starts on a {initial}s cooldown.'
                    zh+=f' 初始冷却：{initial}秒。'
        return {'enUS':en+f' Requires level {required}; permanently unlocks this ability.', 'zhCN':zh+f' 需要等级{required}；购买后永久解锁。'},stats
    items = {
        'slay_stukov_hero::unlock': dict(kind='unlock', max_level=1, price=225, quality=4, category='Infested Terran', unit_id='AP_InfestedStukov',
            name={'enUS':'Unlock Stukov', 'zhCN':'解锁斯托科夫'},
            description={'enUS': 'Stukov joins each mission at your base and revives after 60 seconds. Each level grants an attribute point.', 'zhCN': '斯托科夫在己方基地加入战斗，阵亡后60秒复活。每提升一级获得1个属性点，可在进化腔分配。'}),
    }
    for amount, price in ((1,15), (2,30), (5,75)):
        items['slay_stukov_hero::level_'+str(amount)] = dict(kind='level', max_level=32767, level_amount=amount, price=price, quality=3,
            category='Infested Terran', unit_id='AP_InfestedStukov',
            name={'enUS':f'{amount} Stukov Levels', 'zhCN':f'斯托科夫等级 +{amount}'},
            description={'enUS':f'Gain {amount} levels and attribute points, up to level 100.',
                         'zhCN':f'斯托科夫提升{amount}级，每级获得1个属性点，最高100级。'})
    donor = json.loads((FEATURE/'native-interface.json').read_text('utf-8'))['donor']
    hero = E.parse(Path(donor)/'Base.SC2Data/GameData/HeroAbilData.xml').getroot()
    talent_rows = []
    for index, n in enumerate(hero):
        if n.tag != 'CHeroAbil':
            continue
        source = n.get('id').removeprefix('AP_SH_')
        upgrades = ['AP_SH_'+c.get('value') for c in n.findall('UpgradeArray')]
        main_upgrade = upgrades[0].removeprefix('AP_SH_')
        if main_upgrade in ('SummonApocalisk','Aleksander'):
            continue
        en, zh = translations[main_upgrade]
        info = meta[source]
        required = info.get('Cost', 0)
        row = dict(kind='ability', max_level=1, price=225 if info['Tier'] == 7 else 125 if info['Tier'] >= 4 else 75,
                   quality=4 if info['Tier']==7 else 3, category='Infested Terran', unit_id='AP_InfestedStukov',
                   hero_abil='AP_SH_'+source, upgrades=upgrades, required_level=required, tier=info['Tier'], bit=len(talent_rows),
                   name={'enUS':en+' (Stukov Ability)', 'zhCN':zh+'（斯托科夫技能）'},
                   description={'enUS':f'Unlocks {en} for Stukov. Requires level {required}. This is an independent purchased ability, as in the Kerrigan shop.',
                                'zhCN':f'解锁斯托科夫的{zh}。需要英雄等级{required}；与凯瑞甘相同，购买后永久生效，可同时持有其他已购技能。'})
        items['slay_stukov_hero::'+source] = row
        row['description'],stats=describe(main_upgrade,required)
        row.update(stats)
        talent_rows.append(row)
    for ident, en, zh, price, required in (('InfestedDominance','Infested Dominance','感染统治',75,0),):
        row=dict(kind='ability',max_level=1,price=price,quality=3,category='Infested Terran',unit_id='AP_InfestedStukov',
                 hero_abil=None,upgrades=['AP_SH_'+ident],required_level=required,tier=0,bit=len(talent_rows),
                 name={'enUS':en+' (Stukov Ability)','zhCN':zh+'（斯托科夫技能）'},
                 description={'enUS':f'Unlocks {en} for Stukov. Requires level {required}. Preserves the donor hero research outside its 21 talent slots.',
                              'zhCN':f'解锁斯托科夫的{zh}。需要英雄等级{required}；保留源英雄21个天赋槽以外的独立研究效果。'})
        items['slay_stukov_hero::'+ident]=row
        row['description'],stats=describe(ident,required)
        row.update(stats)
        talent_rows.append(row)
    data = dict(schema_version=1, public_unit='AP_InfestedStukov', prototype='AP_SH_InfestedStukov',
                protocol='?SlayStukovHero enabled unlock level ability_mask life damage armor energy_regen life_regen attack_speed', items=items,
                comparison={'kerrigan_level_70_additions':sums, 'stukov_level_70_additions':dict(unallocated_points=70),
                            'source_stukov_base':dict(life=300, energy=200, energy_regen=1.5),
                            'target_stukov_base':dict(life=500, energy=200, energy_regen=1.5),
                            'respawn_seconds':60, 'weapon_period_scaling':0,
                            'evidence':'Official KerriganLevels UserData; canonical APRogue ApplyKerriganShopUpgrades; KERRIGAN_SHOP_CATALOG.csv; donor HeroAbilData and UnitData'},
                compatibility='Replace old AP_InfestedStukov unit at install time with complete AP_SH prototype; retain existing standard actor; append renamed spell actor events.')
    data['progression_semantics']=dict(initial_level=1, native_xp_progression=False,
        level_formula='One starting level plus completed checkpoints and purchased levels, capped at 100. Each level grants one assignable attribute point.',
        per_point=dict(life=20,damage=2,armor=1,energy_regen=0.15,life_regen=0.2,weapon_period=-0.1),speed_point_cap=14,
        talent_sync='Purchased skill bits and required level are applied immediately on the guarded chat synchronization; hero creation, revival and stat display retry on the 1-second tick.',
        boss_slots={'2701':dict(native_active_seconds=60,birth_seconds=0.5,window_seconds=60.5),'2702':dict(native_active_seconds=60,birth_seconds=0,window_seconds=60)})
    set_hero_icons(items)
    (FEATURE / 'hero-interface.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n','utf-8')
    catalog = E.Element('Catalog')
    E.SubElement(catalog,'CUpgrade',id='APRogueSHCommander')
    req=E.SubElement(catalog,'CRequirement',id='APRogueSHCommanderRequired')
    E.SubElement(req,'NodeArray',index='Use',Link='APRogueSHCommanderCount')
    E.SubElement(req,'NodeArray',index='Show',Link='APRogueSHCommanderCount')
    count=E.SubElement(catalog,'CRequirementCountUpgrade',id='APRogueSHCommanderCount')
    E.SubElement(count,'Count',Link='APRogueSHCommander',State='CompleteOnly')
    emitter=E.SubElement(catalog,'CAbilEffectTarget',id='AP_SH_PlaceInfestedBeacon')
    E.SubElement(emitter,'CmdButtonArray',index='Execute',Requirements='APRogueSHCommanderRequired')
    for ident, refs in (
        ('APRogueSHPointLife', [('Unit,AP_InfestedStukov,LifeMax', '20'), ('Unit,AP_InfestedStukov,LifeStart', '20')]),
        ('APRogueSHPointDamage', [('Effect,AP_SH_InfestedStukovDamage,Amount', '2')]),
        ('APRogueSHPointArmor', [('Unit,AP_InfestedStukov,LifeArmor', '1')]),
        ('APRogueSHPointEnergy', [('Unit,AP_InfestedStukov,EnergyRegenRate', '0.15')]),
        ('APRogueSHPointRegen', [('Unit,AP_InfestedStukov,LifeRegenRate', '0.2')]),
        ('APRogueSHPointSpeed', [('Weapon,AP_SH_InfestedStukov,Period', '-0.1')]),
        ('APRogueSHHeroLevel', [('Unit,AP_InfestedStukov,LifeMax','8'),('Unit,AP_InfestedStukov,LifeStart','8'),('Unit,AP_InfestedStukov,EnergyMax','0.25'),('Effect,AP_SH_InfestedStukovDamage,Amount','0.5')]),
        ('APRogueSHHeroArmor', [('Unit,AP_InfestedStukov,LifeArmor','1')]),
    ):
        n = E.SubElement(catalog, 'CUpgrade', id=ident)
        E.SubElement(n,'MaxLevel',value='14' if ident=='APRogueSHPointSpeed' else '100')
        E.SubElement(n,'AffectedUnitArray',value='AP_InfestedStukov')
        for ref, value in refs:
            E.SubElement(n,'EffectArray',Operation='Add',Reference=ref,Value=value)
    for ident in ('APRogueSHAbilityPage', 'APRogueSHMainPage', 'APRogueSHCrystalPage'):
        n = E.SubElement(catalog,'CButton',id=ident)
        E.SubElement(n,'Icon',value='Assets\\Textures\\btn-commander-stukov.dds')
        E.SubElement(n,'Name',value='Button/Name/'+ident)
        E.SubElement(n,'Tooltip',value='Button/Tooltip/'+ident)
    # Make source summon behavior durations visible in the native unit UI too.
    for ident in ('AP_SH_StukovSummonApocaliskTimedLife','AP_SH_MZSummonAleksanderTimedLife'):
        n=E.SubElement(catalog,'CBehaviorBuff',id=ident)
        E.SubElement(n,'DisplayDuration',index='Self',value='1')
        E.SubElement(n,'InfoFlags',index='Hidden',value='0')
    n=E.SubElement(catalog,'CBehaviorBuff',id='APRogueSHDropPodVisualTimedLife',parent='TimedLife')
    E.SubElement(n,'Duration',value='5')
    E.SubElement(n,'ExpireEffect',value='TimedLifeFate')
    apocalisk=E.SubElement(catalog,'CEffectSet',id='AP_SH_StukovSummonApocaliskSet')
    E.SubElement(apocalisk,'EffectArray',index='1',value='AP_SH_StukovSummonApocaliskTimedLifeAB')
    catalog.extend(E.parse(HERE/'mercenary-revival.xml').getroot())
    catalog.extend(E.parse(HERE/'rally-and-battlecruiser.xml').getroot())
    write_xml(HERE/'Base.SC2Data/GameData/SlayStukovHeartRuntime.xml',catalog)
    # Native command cards are assembled after catalog and locale generation.
    # The bridge reads this compact row table without touching campaign globals.
    lines=['// Hero talent order and level thresholds come from hero-interface.json.','void APRG_SH_SyncTalents(int player) {','    int enabled;',
           '    libNtve_gf_SetUpgradeLevelForPlayer(player, "AP_SH_SummonApocalisk", 0);',
           '    libNtve_gf_SetUpgradeLevelForPlayer(player, "AP_SH_Aleksander", 0);']
    for row in talent_rows:
        lines.append('    enabled = 0;')
        lines.append(f'    if (g_aprgSHHeroUnlocked[player] && g_aprgSHLevel[player] >= {row["required_level"]} && (g_aprgSHAbilityMask[player] & {1<<row["bit"]}) != 0) {{ enabled = 1; }}')
        for upgrade in row['upgrades']:
            if upgrade=='AP_SH_MZInfestedAleksanderMindControl':
                lines.append(f'    if (g_aprgSHAleksanderLoadout[player]) {{ libNtve_gf_SetUpgradeLevelForPlayer(player, "{upgrade}", 1); }}')
                lines.append(f'    else {{ libNtve_gf_SetUpgradeLevelForPlayer(player, "{upgrade}", enabled); }}')
            else:
                lines.append(f'    libNtve_gf_SetUpgradeLevelForPlayer(player, "{upgrade}", enabled);')
        if 'AP_SH_Aleksander' in row['upgrades']:
            for upgrade in ('AP_SH_MZInfestedAleksanderTacticalJump','AP_SH_MZInfestedAleksanderInfestedMissilePods','AP_SH_MZInfestedAleksanderCorruptedYamatoCannon'):
                lines.append(f'    if (g_aprgSHAleksanderLoadout[player]) {{ libNtve_gf_SetUpgradeLevelForPlayer(player, "{upgrade}", 1); }}')
                lines.append(f'    else {{ libNtve_gf_SetUpgradeLevelForPlayer(player, "{upgrade}", enabled); }}')
        if 'AP_SH_SummonApocalisk' in row['upgrades']:
            lines.append('    if (g_aprgSHApocaliskLoadout[player]) { libNtve_gf_SetUpgradeLevelForPlayer(player, "AP_SH_StukovApocaliskUpgrades", 1); }')
            lines.append('    else { libNtve_gf_SetUpgradeLevelForPlayer(player, "AP_SH_StukovApocaliskUpgrades", enabled); }')
    lines.append('}')
    (HERE/'Base.SC2Data/Scripts/SlayStukovHeartTalents.galaxy').parent.mkdir(parents=True,exist_ok=True)
    (HERE/'Base.SC2Data/Scripts/SlayStukovHeartTalents.galaxy').write_text('\n'.join(lines)+'\n','utf-8')
    # Reviewable native unit table: harvest selection and any cocoon fallback.
    units=E.parse(NATIVE/'AP_SH_UnitData.xml').getroot()
    lines=['// Generated from native unit abilities; native Create effects are retained.', 'string APRG_SH_HarvestAbility(string t) {']
    cocoon=[]
    for n in units:
        ident=n.get('id')
        for a in n.findall('AbilArray'):
            link=a.get('Link') or (a.find('Link').get('value') if a.find('Link') is not None else '')
            if link.startswith('AP_SH_BiomassHarvest'):
                lines.append(f'    if (t == "{ident}") {{ return "{link}"; }}')
                break
        if ident and ident.startswith('AP_SH_SICocoon') and ident != 'AP_SH_SICocoonInfestedSiegeTank':
            for b in n.findall('CardLayouts/LayoutButtons'):
                cmd=b.get('AbilCmd','')
                if cmd.startswith('AP_SH_MorphtoInfestedUnit,Train'):
                    cocoon.append((ident,int(cmd.rsplit('Train',1)[1])-1))
                    break
    lines.extend(['    return "";', '}', 'int APRG_SH_CocoonCommand(string t) {'])
    for ident,slot in cocoon:
        lines.append(f'    if (t == "{ident}") {{ return {slot}; }}')
    lines.extend(['    return -1;', '}'])
    lines.append('string APRG_SH_UnitModel(string t) {')
    models={}
    model_ids={n.get('id') for n in E.parse(NATIVE/'AP_SH_ModelData.xml').getroot()}
    unit_ids={n.get('id') for n in units}
    native_idmap=json.loads((FEATURE/'catalog-id-map.json').read_text('utf-8'))['catalogs']
    for a in E.parse(NATIVE/'AP_SH_ActorData.xml').getroot():
        if a.tag!='CActorUnit':continue
        unit=a.get('unitName')
        model=a.find('Model')
        if unit not in unit_ids or not unit.startswith('AP_SH_'):continue
        ident=model.get('value') if model is not None else None
        if not ident:
            ident=a.get('id') if a.get('id') in model_ids else unit if unit in model_ids else None
        if ident:
            preferred=native_idmap.get('Model',{}).get(ident,'AP_SH_'+ident)
            if unit not in models or a.get('id')==unit:
                models[unit]=preferred if preferred in model_ids else ident
    for unit,model in sorted(models.items()):
        lines.append(f'    if (t == "{unit}") {{ return "{model}"; }}')
    lines.extend(['    return CatalogFieldValueGet(c_gameCatalogActor, t, "Model", 0);','}'])
    lines.extend(['void APRG_SH_ResearchField(int player, string ability, string field, string value) {',
                  '    string key;', '    key = "APRG_SH_Research_" + IntToString(player) + ability + field;',
                  '    if (!DataTableValueExists(true, key)) { DataTableSetString(true, key, CatalogFieldValueGet(c_gameCatalogAbil, ability, field, player)); }',
                  '    if (TechTreeUpgradeCount(player, "AP_SH_ResearchGrants", c_techCountCompleteOnly) > 0) { CatalogFieldValueSet(c_gameCatalogAbil, ability, field, player, value); }',
                  '    else { CatalogFieldValueSet(c_gameCatalogAbil, ability, field, player, DataTableGetString(true, key)); }', '}',
                  'void APRG_SH_ResearchGrants(int player) {'])
    script=(Path(donor)/'Base.SC2Data/Lib63AE1DF8.galaxy').read_text('utf-8-sig')
    block=script[script.index('void lib63AE1DF8_gf_ResearchGrantsUpgrade () {'):script.index('void lib63AE1DF8_gf_GiveUnitBiomass')]
    for line in block.splitlines():
        m=re.search(r'CatalogFieldValueSet\(c_gameCatalogAbil, "([^"]+)", (.+), 1, "([^"]+)"\);',line)
        if m:
            lines.append(f'    APRG_SH_ResearchField(player, "AP_SH_{m[1]}", {m[2]}, "{m[3]}");')
    lines.append('}')
    (HERE/'Base.SC2Data/Scripts/SlayStukovHeartUnitTable.galaxy').write_text('\n'.join(lines)+'\n','utf-8')
    defaults={n.get('id'):dict(life_max=n.find('LifeMax').get('value') if n.find('LifeMax') is not None else None,
        life_start=n.find('LifeStart').get('value') if n.find('LifeStart') is not None else None,
        abilities=[a.get('Link') or (a.find('Link').get('value') if a.find('Link') is not None else '') for a in n.findall('AbilArray')],
        weapons=[a.get('Link') or (a.find('Link').get('value') if a.find('Link') is not None else '') for a in n.findall('WeaponArray')]) for n in units if n.get('id')}
    snapshot=dict(scope='Read-only snapshot of final effective private native definitions. No unit life default is patched by this table; the accepted public hero balance remains 500 base HP.',
        sha256={name:hashlib.sha256((NATIVE/name).read_bytes()).hexdigest() for name in ('AP_SH_UnitData.xml','AP_SH_AbilData.xml','AP_SH_ActorData.xml','AP_SH_ModelData.xml')},
        models=models,unit_defaults=defaults,model_usage='Only mechanical corpse visual fallback. This table does not create permanent actors for missiles, one-shot actors or any other unit.')
    (HERE/'native-defaults-evidence.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2)+'\n','utf-8')
    icons={}
    for index,actor_id in ((2701,'AP_SH_StukovApocalisk'),(2702,'AP_SH_MZAleksander')):
        actor=next(n for n in E.parse(NATIVE/'AP_SH_ActorData.xml').getroot() if n.get('id')==actor_id)
        icon=actor.find('UnitIcon').get('value')
        source=FEATURE/'native/Base.SC2Assets'/icon.replace('\\','/')
        target=HERE/'Base.SC2Assets/Assets/Textures'/('slay-consumable-button-'+str(index)+'.dds')
        payload=source.read_bytes()
        if payload[:4]!=b'DDS ':raise ValueError('Not a native DDS: '+str(source))
        height,width=struct.unpack_from('<II',payload,12)
        payload=native_button_atlas(payload)
        height,width=struct.unpack_from('<II',payload,12)
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(payload)
        icons[str(index)]=dict(source=str(source),target=str(target),width=width,height=height,sha256=hashlib.sha256(payload).hexdigest())
    (HERE/'boss-icon-evidence.json').write_text(json.dumps(icons,ensure_ascii=False,indent=2)+'\n','utf-8')
    for locale, terms in {'enUS':('More abilities','Main commands','Stukov level: ','Apocalisk','Aleksander'), 'zhCN':('更多技能','主要指令','斯托科夫等级：','末日巨兽','亚历山大号')}.items():
        a,b,c,d,e=terms
        p=HERE/(locale+'.SC2Data/LocalizedData/GameStrings.txt')
        p.parent.mkdir(parents=True,exist_ok=True)
        crystal_name='水晶引导' if locale=='zhCN' else 'Crystal channel'
        p.write_text('\n'.join(['Button/Name/APRogueSHAbilityPage='+a,'Button/Tooltip/APRogueSHAbilityPage='+a,'Button/Name/APRogueSHMainPage='+b,'Button/Tooltip/APRogueSHMainPage='+b,'Button/Name/APRogueSHCrystalPage='+crystal_name,'Button/Tooltip/APRogueSHCrystalPage='+crystal_name,'Slay/StukovHeart/Level='+c,'Slay/StukovHeart/Apocalisk='+d,'Slay/StukovHeart/Aleksander='+e])+'\n','utf-8')
        help1='Deploys an Apocalisk for 60 seconds with charge, cluster rockets and weapon upgrades. Stukov only.' if locale=='enUS' else '部署持续60秒的末日巨兽，拥有冲锋、集束火箭与武器升级。仅限斯托科夫。'
        help2='Deploys Aleksander for 60 seconds with tactical jump, corrupted Yamato cannon, infested missiles and mind control. Stukov only.' if locale=='enUS' else '部署持续60秒的亚历山大号，具备战术跃迁、腐化大和炮、感染导弹与神经控制能力。仅限斯托科夫。'
        target1='Select an Apocalisk deployment point.' if locale=='enUS' else '选择末日巨兽的部署位置。'
        target2='Select an Aleksander deployment point.' if locale=='enUS' else '选择亚历山大号的部署位置。'
        with p.open('a',encoding='utf-8') as out:
            for index,name,help_text,target in ((2701,d,help1,target1),(2702,e,help2,target2)):
                for kind,value in (('Name',name),('Help',help_text),('Target',target)):
                    out.write('Slay/Potion'+kind+'/'+str(index)+'='+value+'\n')
    from hero_panels import build_hero_panels
    panels = build_hero_panels(FEATURE)
    print(json.dumps({'items':len(items),'talents':len(talent_rows),'active_commands':panels['purchased_active_commands'],'comparison':data['comparison']},ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
