"""Build reviewed launcher product metadata from the read-only donor inventory.

This tool only writes this package's products/localization/evidence files.
The bilingual prose below is authored in context; it is not machine translated.
"""
from pathlib import Path
import json
import re
from lxml import etree as ET
import sys

HERE = Path(__file__).resolve().parent
PAYLOAD = HERE.parent
ROOT = PAYLOAD.parents[1]
DONOR = ROOT / '星际尖塔工作区/斯托科夫之心(最终优化版之版中版中版)/Mods/HeartoftheStukovBase.SC2Mod'
REPORT = ROOT / '星际尖塔工作区/翻译准备/1.3.0验证/斯托科夫之心检查-20261027/斯托科夫之心机读清单.json'


def load(path):
    return json.loads(path.read_text('utf-8-sig'))


def write(name, data):
    path = HERE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', 'utf-8')


def apply_product_structure(items, coverage):
    """Keep shop pool, automatic facilities and real detail links reproducible.

    This mutates only structure/presentation policy. Prices, levels, canonical
    item identities, native upgrade families and authored prose stay separate.
    """
    unit_rows={n:r for n,r in items.items() if r['kind'] in ('unit','worker','building','defense','mercenary')}
    by_source={r['source_unit']:n for n,r in unit_rows.items()}
    groups={
        'SICommandCenter':list(unit_rows),'SIRefinery':list(unit_rows),
        'SIBarracks':['InfestedMarineStukov','InfestedReaper','InfestedMarauder','InfestedHERC'],
        'SIFactory':['InfestedVulture','InfestedDiamondback','InfestedGoliath','StukovInfestedSiegeTank','InfestedThor','InfestedAbomination','ScourgeNest'],
        'SIStarport':['NovaInfestedBanshee','InfestedLiberator','InfestedRaven','InfestedBattlecruiser'],
        'SIEngineeringBay':['SICivilianStructure','SIInfestedBunker','SIMissileTurret','InfestedPerditionTurret'],
        'SIArmory':['InfestedGoliath','StukovInfestedSiegeTank','InfestedThor','InfestedBattlecruiser'],
        'InfestedFusionCore':['InfestedBattlecruiser'],
        'SITechLab':['InfestedReaper','InfestedMarauder','InfestedGoliath','InfestedDiamondback','StukovInfestedSiegeTank','InfestedThor','NovaInfestedBanshee','InfestedRaven','InfestedBattlecruiser'],
        'InfestedMercCompound':[],
        'NydusNetworkStukov':[r['source_unit'] for r in unit_rows.values() if r['kind'] in ('unit','worker','mercenary')],
    }
    associated={source:list(dict.fromkeys(by_source.get(n,n) for n in [source,*dependencies] if by_source.get(n,n) in items)) for source,dependencies in groups.items()}
    associated['SIBarracks']=list(dict.fromkeys([*associated['SIBarracks'],*associated['SIFactory'],*associated['SIStarport'],*associated['SITechLab']]))
    for source in ('SIEngineeringBay','SIArmory'):
        associated[source]=list(dict.fromkeys([*associated[source],*(n for n,r in items.items() if r['kind']=='progressive_technology')]))
    automatic=[]
    for name,row in unit_rows.items():
        if row['kind'] in ('unit','worker','defense','mercenary'):
            row['gameplay_race']=row.get('gameplay_race',row['race'])
            row['race']='zerg'
            if row['kind']=='defense':row['category']='Defensive Structures & Detectors'
            elif row['kind']!='mercenary':row['category']='Zerg Units'
        if row['source_unit']=='InfestedSCV':
            # Keep the committed SKU/index for old saves; the real AP worker
            # is a starting permission, never a second purchasable prototype.
            row.update(unit_id='AP_SISCV',gameplay_race='zerg',starting_loadout=True,shop_visibility='starting_loadout')
            for covered in coverage:
                if covered['source_id']=='InfestedSCV':
                    covered.update(native_id='AP_SISCV',reason='Existing AP worker is unlocked at commander start; no donor worker replacement.')
        if row['kind']=='building':
            automatic.append(name)
            row['automatic_infrastructure']=True
            row['shop_visibility']='hidden_infrastructure'
            row['auto_unlock_from']=[n for n in associated[row['source_unit']] if n!=name]
            if row['source_unit']=='InfestedMercCompound':
                row['retired_production']=True
                row['existing_contract_structure']='AP_ZergMercenaryCompound'
    compatibility=load(HERE/'compat/compatibility.json')
    mercenary=load(HERE/'compat/mercenary-compatibility.json')
    weapon_rows=load(HERE/'native/evidence/unit-weapon-damage-map.json')['units']
    weapons={r['unit_id']:r.get('weapons',[]) for r in weapon_rows}
    forms={name:{row['unit_id']} for name,row in unit_rows.items() if row['kind']!='building'}
    for row in coverage:
        if row.get('product') in forms and row['disposition'] in ('product','linked_form'):
            forms[row['product']].add(row['native_id'])
    for contract in mercenary['contracts']:
        for name,row in unit_rows.items():
            if row['unit_id']==contract['unit']:forms[name].update(contract['forms'])
    families={'biological_weapons':('Biological',True),'biological_armor':('Biological',False),
              'biomechanical_weapons':('Biomechanical',True),'biomechanical_armor':('Biomechanical',False)}
    for name,row in items.items():
        if name in unit_rows:continue
        if row.get('commander')=='stukov':
            row.update(race='zerg',category='Zerg Upgrades')
        family=families.get(name.rsplit('::',1)[-1])
        if family:
            group,weapon=family
            row['related_units']=[unit for unit,ids in forms.items() if any(group in compatibility['profiles'].get(uid,{}).get('source_groups',[]) and (not weapon or weapons.get(uid)) for uid in ids)]
        else:row['related_units']=list(row.get('requires_any',()))
    return dict(automatic=automatic,
                production_policy=dict(infrastructure='Build permissions follow associated unit unlocks; buildings are constructed normally, never granted as free shop items.',
                    infrastructure_items=automatic,existing_zerg_contract='PROGRESSION::zerg_contracts',existing_mercenary_structure='AP_ZergMercenaryCompound',retired_private_mercenary_structure='AP_SH_InfestedMercCompound'),
                related_technology_policy='Detail relationships use reviewed native source-family/form profiles and original compatibility beneficiaries; purchase prerequisites remain unchanged.')


# source, existing canonical product (or blank), English unit, Chinese unit,
# kind, source command-card icon button, original uninfected unit association.
UNITS = '''
InfestedMarineStukov|Infested Marine|Infested Marine|被感染的陆战队员|unit|SpawnInfestedMarine|Marine
StukovCivilian||Infested Civilian|被感染的平民|unit|SpawnInfestedCivilian|
InfestedReaper||Infested Reaper|被感染的收割者|unit|SpawnInfestedReaper|Reaper
InfestedMarauder||Infested Marauder|被感染的劫掠者|unit|SpawnInfestedMarauder|Marauder
InfestedAbomination|Aberration|Aberration|畸变体|unit|InfestedAbomination|Aberration
InfestedGoliath||Infested Goliath|被感染的歌利亚|unit|SpawnInfestedGoliath|Goliath
InfestedVulture||Infested Vulture|被感染的秃鹫|unit|SpawnInfestedVulture|Vulture
InfestedDiamondback|Infested Diamondback|Infested Diamondback|被感染的响尾蛇战车|unit|SpawnInfestedDiamondback|Diamondback
InfestedRaven||Infested Raven|被感染的铁鸦|unit|SpawnInfestedRaven|Raven
InfestedLiberator|Infested Liberator|Infested Liberator|被感染的解放者|unit|SpawnInfestedLiberator|Liberator
NovaInfestedBanshee|Infested Banshee|Infested Banshee|被感染的女妖|unit|TrainInfestedBanshee|Banshee
InfestedBattlecruiser||Infested Battlecruiser|被感染的战列巡航舰|unit|SpawnInfestedBattlecruiser|Battlecruiser
InfestedHERC||Infested HERC|被感染的赫克|unit|TrainHERC|HERC
StukovInfestedSiegeTank|Infested Siege Tank|Infested Siege Tank|被感染的攻城坦克|unit|MorphtoInfestedSiegeTank|Siege Tank
InfestedThor||Infested Thor|被感染的雷神|unit|MorphtoInfestedThor|Thor
InfestedSCV||Infested SCV|被感染的SCV|worker|SpawnInfestedSCV|SCV
SICommandCenter||Infested Command Center|被感染的指挥中心|building|SICommandCenter|Command Center
SIRefinery||Infested Refinery|被感染的精炼厂|building|SIRefinery|Refinery
SIBarracks||Infested Barracks|被感染的兵营|building|SIBarracks|Barracks
SIEngineeringBay||Infested Engineering Bay|被感染的工程站|building|SIEngineeringBay|Engineering Bay
SIFactory||Infested Factory|被感染的重工厂|building|SIFactory|Factory
SIStarport||Infested Starport|被感染的星港|building|SIStarport|Starport
SIArmory||Infested Armory|被感染的军械库|building|SIArmory|Armory
InfestedFusionCore||Infested Fusion Core|被感染的聚变芯体|building|BuildInfestedFusionCore|Fusion Core
SITechLab||Infested Tech Lab|被感染的科技实验室|building|TechLab|Tech Lab
SICivilianStructure||Infested Colonist Compound|被感染的移民营|defense|SICivilianStructure|
SIInfestedBunker|Infested Bunker|Infested Bunker|被感染的地堡|defense|SIInfestedBunker|Bunker
SIMissileTurret|Infested Missile Turret|Infested Missile Turret|被感染的导弹塔|defense|SIMissileTurret|Missile Turret
InfestedPerditionTurret||Infested Perdition Turret|被感染的末日炮塔|defense|PerditionTurret|Perdition Turret
NydusNetworkStukov||Infested Nydus Canal|被感染的坑道网络|building|NydusNetwork|Nydus Worm
InfestedMercCompound||Infested Mercenary Compound|被感染的佣兵营|building|BuildInfestedMercCompound|
ScourgeNest||Scourge Nest|爆蚊巢|defense|ScourgeNest|
'''

# branch, source upgrade(s), button, English name, Chinese name, English effect, Chinese effect.
TECH = '''
Marine|MarineAgeSerum|StabilizationCompoundMarine|Stabilization Compound|稳定化合物|Infested Marines live 30 seconds longer.|被感染的陆战队员的持续时间延长30秒。
Marine|MineralReclamation|MineralReclamation|Mineral Reclamation|矿物回收|Consuming an Infested Marine for biomass refunds 10 minerals.|吞噬被感染的陆战队员获取生物质时，返还10点晶体矿。
Marine|BattleReady|RapidMetamorphosis|Rapid Metamorphosis|急速蜕变|Infested Marine charge replenishment interval is reduced by 50% (5 to 2.5 seconds). Maximum stock increases by 5 (10 to 15). Applies to both production paths.|被感染的陆战队员的充能补充间隔缩短50%（5秒降至2.5秒），库存上限增加5次（10次增至15次）。两条生产入口同时生效。
Marine|PlaguebringerStrain|PlaguebringerStrain|Plaguebringer Strain|瘟疫使者变种|Infested Marine attacks apply stacking damage over time. Each Marine contributes one stack per target.|被感染的陆战队员的攻击附带可叠加的持续伤害；每名陆战队员对同一目标提供一层效果。
Marine|EndlessHordeStrain|EndlessHordeStrain|Endless Horde Strain|无尽尸群变种|Infested Marines hatch in pairs for 23 minerals per batch (15 x 1.5, rounded half up). Each Marine uses half as much supply. Both production paths use one payment and the same 10-second hatch.|被感染的陆战队员成对孵化，每批消耗23晶体矿（基础15矿乘1.5倍，四舍五入），每名陆战队员的人口消耗减半。两条生产入口均只付费一次，孵化时间同为10秒。
Civilian|CivilianAgeSerum|StabilizationCompound|Stabilization Compound|稳定化合物|Infested Civilians live 30 seconds longer.|被感染的平民的持续时间延长30秒。
Civilian|UnstableFormula|UnstableFormula|Unstable Formula|不稳定配方|Infested Civilians can morph into Volatile Infested.|被感染的平民可以变异为易爆感染体。
Civilian|CivilianSpeed|MuscularAugmentation|Muscular Augmentation|肌腱扩增|Infested Civilians gain 50% movement speed. Infested HERCs also benefit from the source upgrade.|被感染的平民移动速度提高50%；被感染的赫克也获得源科技对应的移速加成。
Civilian|RapidGestationStrain|RapidGestationStrain|Rapid Gestation Strain|极速孕育变种|The Infested Colonist Compound can pay resources to create an additional wave immediately.|被感染的移民营可以消耗资源，立即生成额外一波被感染的步兵。
Civilian|RelentlessSwarmStrain|RelentlessSwarmStrain|Relentless Swarm Strain|冷血虫群变种|Infested Civilians leap toward nearby targets and spawn a Broodling on death.|被感染的平民可以短距离跳向目标，死亡时生成一只巢虫。
Reaper|ReaperD8Charge|D8ChargeInfested|Infested D-8 Charges|被感染的D-8炸药|Infested Reaper attacks deal heavy damage to structures.|被感染的收割者的攻击对建筑造成额外伤害。
Reaper|ReaperU238Rounds|U238RoundsInfested|U-238 Rounds|U-238子弹|Infested Reapers gain 1 range and 3 bonus damage against light units.|被感染的收割者射程增加1，对轻甲单位额外造成3点伤害。
Reaper|VolatileRevenge|VolatileRevenge|Volatile Revenge|烈性复仇|On death, an Infested Reaper throws a Bile Bomb at its killer regardless of cooldown. Its vespene cost is reduced by 30%.|被感染的收割者死亡时，无视冷却时间向击杀者投掷胆汁炸弹；其高能瓦斯消耗降低30%。
Reaper|BioShrapnelStrain|BioShrapnelStrain|Bio-Shrapnel Strain|生物弹片变种|Bile Bomb deals 30 additional damage in its initial explosion.|胆汁炸弹的首次爆炸额外造成30点伤害。
Reaper|SepticInfectionStrain|SepticInfectionStrain|Protective Carapace Strain|保护层变种|Infested Reapers gain 40 life and 1 armor, but lose 20% movement speed.|被感染的收割者生命值增加40、护甲增加1，移动速度降低20%。
Marauder|CellularDivision|CellularDivision|Cellular Division|细胞分裂|An Infested Marauder spawns two half-strength Marauderlings on death.|被感染的劫掠者死亡时生成两个属性减半的劫掠者寄生体。
Marauder|HealingBile|HealingBile|Regenerative Carapace|再生甲壳|Infested Marauders gain 25 life and regenerate 1.5 life per second. Their Marauderlings receive proportional bonuses.|被感染的劫掠者生命值增加25，每秒恢复1.5点生命值；劫掠者寄生体获得相应比例的加成。
Marauder|KineticFoam|KineticFoam|All-Purpose Launchers|全面升级发射器|Infested Marauders and Marauderlings can attack air units.|被感染的劫掠者及其寄生体可以攻击空中单位。
Marauder|MitosisStrain|MitosisStrain|Kinetic Mitosis Strain|动能分裂变种|Every 40 damage taken creates a half-strength Marauderling.|每承受40点伤害，生成一个属性减半的劫掠者寄生体。
Marauder|VileMarauder|VileMarauder|Vile Strain|秽型变种|Infested Marauder attacks reduce movement and attack speed by 25%, stacking twice per target.|被感染的劫掠者的攻击使目标的移动和攻击速度降低25%，同一目标最多叠加两层。
Aberration|TissueAssimilation|TissueAssimilation2|Tissue Assimilation|组织同化|Aberrations restore life equal to 25% of damage dealt.|畸变体将造成伤害的25%转化为自身生命值。
Aberration|ToweringShield|ProtectiveCover|Protective Cover|肉身掩体|Units directly underneath an Aberration take 50% less damage.|直接位于畸变体下方的单位受到的伤害降低50%。
Aberration|StrandEfficiency|StrandEfficiency|Strand Efficiency|链段效率|Aberration training cost becomes 150 minerals and 50 vespene (from 200 minerals and 75 vespene). Shares the existing Resource Efficiency purchase and applies once to both production paths.|畸变体训练费用由200晶体矿、75高能瓦斯降至150晶体矿、50高能瓦斯。复用现有资源效率商品，两条生产入口均只计算一次减费。
Aberration|EndlessReconstitutionStrain|EndlessReconstitutionStrain|Endless Reconstitution Strain|无尽重构变种|Aberrations recover to full life after lethal damage, once every 180 seconds.|畸变体受到致命伤害时恢复至满生命值，每180秒最多触发一次。
Aberration|AbominationStrain|AbominationStrain|Abomination Strain|憎恶变种|Aberrations can consume Infested Infantry to gain permanent life and damage.|畸变体可以吞噬被感染的步兵，永久提高生命值和伤害。
Goliath|CatalystCompound|CatalystCompound|Catalyst Compound|催化剂化合物|Scourge Hive Pack damage is increased by 50%.|爆蚊巢武器的伤害提高50%。
Goliath|NeosteelFrameGoliath|NeosteelFrame|Neosteel Frame|精钢框架|Infested Goliaths gain 25 life and 1 armor.|被感染的歌利亚生命值增加25，护甲增加1。
Goliath|AresClassTargetingSystem|AresClassWeaponsSystem|Ares-Class Targeting System|阿瑞斯级瞄准系统|Infested Goliath ground weapons gain 1 range and Scourge Hive Packs gain 3 range.|被感染的歌利亚的对地武器射程增加1，爆蚊巢武器射程增加3。
Goliath|InfestedTankMorph|MorphtoInfestedSiegeTank|Infested Siege Tank Strain|被感染的攻城坦克变种|Infested Goliaths can morph into Infested Siege Tanks and gain 10% damage. Can coexist with the Thor strain.|被感染的歌利亚可以变异为被感染的攻城坦克，伤害提高10%；可与雷神变种同时保留。
Goliath|InfestedThorMorph|MorphtoInfestedThor|Infested Thor Strain|被感染的雷神变种|Infested Goliaths can morph into Infested Thors and gain 25 life. Can coexist with the Siege Tank strain.|被感染的歌利亚可以变异为被感染的雷神，生命值增加25；可与攻城坦克变种同时保留。
Vulture|BiomassSynthesizer|BiomassSynthesizer|Biomass Synthesizer|生物质合成器|Infested Vultures start with 6 biomass.|被感染的秃鹫初始携带6点生物质。
Vulture|CarrionThrusterPack|CarrionThrusterPack|Carrion Thruster Pack|腐肉推进包|Infested Vultures gain 25% movement speed and can cross cliffs.|被感染的秃鹫移动速度提高25%，并可跨越悬崖。
Vulture|CreepAbsorption|CreepAbsorption|Creep Absorption|菌毯吸收|On creep, Infested Vultures gain 30% attack speed and additional life regeneration.|被感染的秃鹫在菌毯上攻击速度提高30%，并获得额外生命恢复。
Vulture|CerberusMines,BiomechanicalInstabilityStrain|CerberusStrain|Cerberus Strain|赛布鲁斯变种|Spider Mine trigger and explosion radii increase by 33%. Their explosions stun enemies for 2 seconds.|蜘蛛雷的触发及爆炸半径增加33%，爆炸使敌人眩晕2秒。
Vulture|VultureReconstitutionStrain|ScavengerStrain|Scavenger Strain|拾荒者变种|Infested Vultures drop scrap on death. Collecting three scraps creates a free Vulture at the nearest Infested Factory.|被感染的秃鹫死亡时掉落废料。每收集三份废料，在最近的被感染的重工厂免费生成一辆被感染的秃鹫。
Diamondback|AngledCannons|AngledFunnels|Angled Funnels|斜角漏斗|Infested Diamondbacks gain 1 weapon range.|被感染的响尾蛇战车武器射程增加1。
Diamondback|SaturatedCultures|SaturatedCultures|Saturated Cultures|浸水培育|Fungal Snare cooldown is reduced by 50%.|真菌诱捕的冷却时间缩短50%。
Diamondback|BiomassCapacity|AggressiveDeployment|Aggressive Deployment|侵略性部署|The first Infested Factory built creates two free Infested Diamondbacks that use no supply.|首次建造被感染的重工厂时，免费生成两辆不占人口的被感染的响尾蛇战车。
Diamondback|FungalBarrageStrain|FungalAmmunition|Reanimator Strain|复活者变种|Infested Diamondbacks can spend biomass to reanimate up to five nearby mechanical corpses for 120 seconds. Massive units return with reduced statistics.|被感染的响尾蛇战车可消耗生物质，复活附近最多五个机械单位，持续120秒；巨型单位复活后的属性降低。
Diamondback|SiphoningBulwarkStrain|SiphoningBulwarkStrain|Siphoning Bulwark Strain|虹吸壁垒变种|Infested Diamondbacks gain 60 maximum shields and restore 20 shields when they kill an enemy.|被感染的响尾蛇战车最大护盾增加60，每次击杀敌人恢复20点护盾。
Raven|AdvancedImpalementTechniques|AdvancedImpalementTechniques|Advanced Impalement Techniques|进阶穿刺技术|Auto-Spines deal 20% more damage and last 50% longer.|自动脊针伤害提高20%，持续时间延长50%。
Raven|DefensiveCloakingModule|DefensiveCloakingModule|Defensive Cloaking Module|隐形防御模块|When damaged below 50% life, Infested Ravens cloak and gain 35% damage resistance for 10 seconds. This can trigger once every 60 seconds.|生命值低于50%时受到伤害，被感染的铁鸦自动隐形，并获得35%伤害减免，持续10秒；每60秒最多触发一次。
Raven|ShredderMissiles|SuperiorTrackingSystem|Superior Tracking System|优越追踪系统|Hunter-Seeker Missiles lock onto enemies 50% faster.|猎杀飞弹锁定敌人的速度加快50%。
Raven|SpineStabilizationStrain|UraniumCoreStrain|Uranium Core Strain|铀核心变种|Infested Ravens gain Irradiate.|被感染的铁鸦获得辐照技能。
Raven|AdvancedWeaponryRaven|HunterSeekerStrain|Hunter-Seeker Strain|猎杀者变种|Hunter-Seeker Missile becomes an automatic weapon that costs no biomass. Irradiate remains available with the Uranium Core strain.|猎杀飞弹变为不消耗生物质的自动武器；与铀核心变种共存时仍保留辐照技能。
Liberator|DefensiveBioShields|DefensiveBioShield|Defensive Bio-Shields|生物防御护盾|Infested Liberators gain 60 shields and 3 shield armor in Defender Mode.|被感染的解放者在防御模式下获得60点护盾和3点护盾护甲。
Liberator|ViralContamination|ViralContamination|Viral Dissemination|病毒散播|Viral Swarm direct damage effects gain 5 damage each (base 10 to 15). Its primary-target damage over time becomes 2.5 every 0.5 seconds for 4 seconds. Compatible with the original Viral Contamination direct-damage upgrade.|病毒虫群的每次直接伤害效果增加5点（基础10点增至15点）；主目标上的周期伤害改为每0.5秒2.5点，持续4秒。可与现有病毒污染的直接伤害升级同时生效。
Liberator|MicrobicInfection|MicrobicInfection|Microbic Infection|细菌感染|Infested Liberator attacks reduce the target's armor to zero for 10 seconds.|被感染的解放者的攻击使目标护甲在10秒内降至0。
Liberator|DispersionStrain|VaporDischargeStrain|Vapor Discharge Strain|蒸汽排放变种|Cloud Dispersal cooldown is reduced by 50%. Leaving it deals 60 damage to nearby enemies.|云雾散化的冷却时间缩短50%，退出散化时对附近敌人造成60点伤害。
Liberator|BacteriumSyndicateStrain|BateriumSyndicateStrain|Bacterium Syndicate Strain|菌群融合体变种|Infested Liberators can use both weapons in Defender Mode.|被感染的解放者在防御模式下可以同时使用两种武器。
Banshee|DistortionMissiles|DistortionMissiles|Distortion Missiles|扭曲飞弹|Infested Banshees gain 2 range while cloaked.|被感染的女妖在隐形时射程增加2。
Banshee|ClusterWarheads|ShockwaveMissileBattery|Shockwave Missile Battery|冲击波导弹巢|Infested Banshee attacks fire a volley of missiles along a line.|被感染的女妖的攻击沿直线发射多发导弹齐射。
Banshee|OrganicTransmission|OrganicTransmission|Organic Transmission|有机传输|Bio-Growth can target friendly units.|生物生长可以对友方单位施放。
Banshee|PhantasmalStrain|PhantasmalStrain|Phantasmal Strain|幻影变种|Infested Banshees are permanently cloaked. Bio-Growth increases the next attack's damage by 75% instead of restoring energy.|被感染的女妖永久隐形；生物生长使下次攻击伤害提高75%，替代恢复能量的效果。
Banshee|PestilenceStrain|PestilenceStrain|Pestilence Strain|瘟疫变种|Infested Banshees gain Infect and Bolster. Bolster grants 25% movement speed and regeneration. Infect reduces damage dealt by 25%, deals damage over time, and spreads to two nearby enemies when the target dies.|被感染的女妖获得感染和强化。强化提高25%移动速度和生命恢复；感染使敌人伤害降低25%并受到持续伤害，目标死亡后传播给附近两个敌人。
Battlecruiser|DefensiveTranfusion|DefensiveTransfusionDummy|Defensive Transfusion|防御性哺液|Infested Battlecruisers can restore 75 life immediately and another 75 life over 10 seconds.|被感染的战列巡航舰获得防御性哺液，立即恢复75点生命值，并在随后10秒内再恢复75点。
Battlecruiser|MutaliskSpawn|SpawnMutaliskFighter|Mini-Mutalisk Fighters|孵化异龙战斗机|Infested Battlecruisers can create weaker Mini-Mutalisks that last 60 seconds.|被感染的战列巡航舰可生成较弱的迷你异龙，持续60秒。
Battlecruiser|AdvancedRadar|ScanDummy|Advanced Radar|高级雷达|Infested Battlecruisers gain 1 weapon range and Scanner Sweep.|被感染的战列巡航舰射程增加1，并获得扫描析像技能。
Battlecruiser|PsionicSporeStrain|MobileFortressStrain|Mobile Fortress Strain|移动堡垒变种|Infested Battlecruisers can transport units and allow their passengers to fire from inside.|被感染的战列巡航舰可以运输单位，并允许搭载的单位从内部开火。
Battlecruiser|ScattershotYamatoStrain|ScattershotStrain|Scattershot Strain|散弹变种|Yamato fires two additional shots at nearby enemies for 50% damage. Biomass capacity is increased by 50%.|大和炮额外向附近敌人发射两枚造成50%伤害的炮弹，生物质容量提高50%。
'''

def build():
    report = load(REPORT)
    interface = load(HERE / 'native-interface.json')
    native_units = {r['source_id']: r for r in interface['units']}
    cats = {}
    buttons = {}
    official_buttons = {}
    official_root = HERE / 'native/evidence/official'
    for path in official_root.rglob('buttondata.xml'):
        for node in ET.parse(str(path)).getroot():
            if isinstance(node.tag, str) and node.tag == 'CButton' and node.get('id'):
                official_buttons.setdefault(node.get('id'), []).append(node)
    for path in (DONOR / 'Base.SC2Data/GameData').glob('*.xml'):
        for node in ET.parse(str(path)).getroot():
            if isinstance(node.tag, str) and node.get('id'):
                cats[node.get('id')] = node
                if node.tag == 'CButton': buttons[node.get('id')] = node
    icon_files = {p.name.lower(): str(p.relative_to(PAYLOAD)).replace('\\', '/') for p in (PAYLOAD / 'slay_assets/icons').glob('*.png')}
    icons = []
    bundled = Path('C:/Users/80465/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages')
    if bundled.is_dir(): sys.path.append(str(bundled))
    try:
        from PIL import Image
    except ImportError:
        Image = None
    donor_assets = {str(p.relative_to(DONOR)).replace('\\','/').lower(): p for p in DONOR.rglob('*') if p.is_file()}
    def source_icon(button, seen=()):
        button = {'TechLab':'BuildSITechLabBarracks','ScourgeNest':'PlaceScourgeNest',
                  'MitosisStrain':'KineticMitosisStrain','VileMarauder':'VileStrain',
                  'StukovSummonApocalisk':'SummonApocalisk',
                  'EndlessReconstitutionStrain':'FungalAmmunition'}.get(button,button)
        if button in seen:return ''
        nodes = ([buttons[button]] if button in buttons else []) + list(reversed(official_buttons.get(button, [])))
        for node in nodes:
            field = node.find('Icon')
            if field is not None and field.get('value'): return field.get('value')
        for node in nodes:
            if node.get('parent'):
                value = source_icon(node.get('parent'), (*seen, button))
                if value:return value
        return ''
    def icon(button, fallback='btn-unit-zerg-infestedmarine.png'):
        source = source_icon(button)
        stem = source.replace('\\', '/').split('/')[-1].rsplit('.', 1)[0] + '.png'
        path = icon_files.get(stem.lower())
        dds = donor_assets.get(source.replace('\\','/').lower())
        if not path and dds and Image:
            target = HERE / 'icons' / stem.lower()
            target.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(dds) as im: im.convert('RGBA').save(target)
            path = str(target.relative_to(PAYLOAD)).replace('\\','/')
        generated = HERE / 'icons' / stem.lower()
        if not path and generated.is_file():path = str(generated.relative_to(PAYLOAD)).replace('\\','/')
        exact = bool(path)
        path = path or icon_files.get(fallback.lower()) or 'slay_assets/commanders/stukov_icon.png'
        icons.append({'button': button, 'source_icon': source, 'launcher_icon': path, 'exact_existing_icon': exact})
        return path, source

    items, by_source = {}, {}
    for raw in UNITS.strip().splitlines():
        source, existing, en, zh, kind, button, base = raw.split('|')
        name = existing or 'stukov_heart::unit::' + source
        ui, sc2 = icon(button)
        desc_en = 'Unlocks ' + en + ' with its native weapons, abilities and production options.'
        desc_zh = '解锁' + zh + '，保留其完整的原生武器、技能和生产功能。'
        if source == 'SICivilianStructure':
            desc_en = 'Unlocks the Infested Colonist Compound, a defensive structure that periodically spawns Infested Infantry and supports a psionic rally beacon.'
            desc_zh = '解锁被感染的移民营。这座防御建筑会周期性生成被感染的步兵，并支持灵能集结信标。'
        row = dict(kind=kind, rarity=1, quality=1, price=150, max_level=1, race='terran',
                   category='Defensive Structures & Detectors' if kind == 'defense' else 'Terran Units',
                   commander=None if existing == 'Aberration' else 'stukov', name={'enUS': en, 'zhCN': zh}, description={'enUS': desc_en, 'zhCN': desc_zh},
                   ui_icon=ui, source_icon=sc2, source_button=button, source_unit=source, unit_id='AP_SH_' + source,
                   requires_any=[], source_upgrades=[], native_upgrades=[], original_unit=base or None,
                   existing_product=bool(existing), existing_ap_id=native_units[source].get('existing_ap_id') or {'SIInfestedBunker':'AP_SIInfestedBunker','SIMissileTurret':'AP_SIMissileTurret'}.get(source),
                   stack_rule='permanent_unlock', conflict_group=None)
        items[name] = row
        if existing == 'Aberration':row.update(race='zerg',category='Zerg Units')
        by_source[source] = name

    accepted_training = {
        'InfestedMarineStukov': (15, 0, 10), 'InfestedAbomination': (200, 75, 30),
        'StukovInfestedSiegeTank': (200, 125, 32), 'InfestedDiamondback': (225, 100, 32),
        'NovaInfestedBanshee': (150, 100, 43), 'InfestedLiberator': (150, 125, 43),
        'SIInfestedBunker': (400, 0, 45), 'SIMissileTurret': (100, 0, 25),
    }
    for source, (minerals, vespene, seconds) in accepted_training.items():
        row = items[by_source[source]]
        row['normal_training'] = dict(minerals=minerals, vespene=vespene, seconds=seconds,
            basis='accepted AP Train/Build/egg order', shared_by_both_production_paths=True)
        row['description']['enUS'] += f' Normal production: {minerals} minerals, {vespene} vespene; {seconds} seconds. Both production paths use the same cost and time.'
        row['description']['zhCN'] += f' 常规生产消耗{minerals}晶体矿、{vespene}高能瓦斯，耗时{seconds}秒；两条生产入口的费用和时间相同。'

    branches = {r['branch']: r for r in report['unit_branches']}
    for index, raw in enumerate(TECH.strip().splitlines()):
        branch, upgrades, button, en, zh, desc_en, desc_zh = raw.split('|')
        source = branches[branch]['id']
        parent = by_source[source]
        is_strain = index % 5 >= 3
        ids = upgrades.split(',')
        name = 'stukov_heart::upgrade::' + ids[0]
        ui, sc2 = icon(button)
        suffix = items[parent]['name']
        requires = [parent]
        if branch == 'Civilian':
            requires += [by_source['SICivilianStructure']]
        items[name] = dict(kind='strain' if is_strain else 'technology', quality=3 if is_strain else 2,
            rarity=3 if is_strain else 2, price=150 if is_strain else 100, max_level=1, race='terran',
            category='Terran Upgrades', commander='stukov', name={'enUS': en + ' (' + suffix['enUS'] + ')', 'zhCN': zh + '（' + suffix['zhCN'] + '）'},
            ingame_name={'enUS': en, 'zhCN': zh}, description={'enUS': desc_en, 'zhCN': desc_zh},
            ui_icon=ui, source_icon=sc2, source_unit=source, unit_id='AP_SH_' + source,
            requires_any=requires, source_upgrades=ids, native_upgrades=['AP_SH_' + x for x in ids],
            stack_rule='independent_permanent_upgrade', conflict_group=None, coexists_with_branch_alternatives=True)

    items['stukov_heart::upgrade::PlaguebringerStrain']['description'] = {
        'enUS':'Infested Marine attacks deal 2 additional damage every 0.5 seconds for 10 seconds. Each Marine contributes one stack per target, up to 10 stacks.',
        'zhCN':'被感染的陆战队员的攻击每0.5秒额外造成2点伤害，持续10秒；每名陆战队员对同一目标提供一层，最多叠加10层。'}

    # Identical established upgrades keep their item identity and AP code.
    shared = {
        'ReaperU238Rounds': ('U-238 Rounds (Reaper)', 'U-238 Rounds', 'U-238子弹', 'Reaper', '收割者'),
        'ToweringShield': ('Protective Cover (Aberration)', 'Protective Cover', '肉身掩体', 'Aberration', '畸变体'),
        'StrandEfficiency': ('Resource Efficiency (Aberration)', 'Resource Efficiency', '资源效率', 'Aberration', '畸变体'),
        'ClusterWarheads': ('Shockwave Missile Battery (Banshee)', 'Shockwave Missile Battery', '冲击波导弹巢', 'Banshee', '女妖'),
        'AdvancedWeaponryRaven': ('Hunter-Seeker Weapon (Raven)', 'Hunter-Seeker Weapon', '猎杀飞弹武器', 'Raven', '铁鸦'),
    }
    for source, (existing, en, zh, base, base_zh) in shared.items():
        row = items.pop('stukov_heart::upgrade::' + source)
        row.update(existing_product=True, commander=None, shared_technology=True)
        infected = row['requires_any'][0]
        row['requires_any'] = list(dict.fromkeys([base, *row['requires_any']]))
        row['name'] = {'enUS':en+' ('+base+' / '+items[infected]['name']['enUS']+')', 'zhCN':zh+'（'+base_zh+' / '+items[infected]['name']['zhCN']+'）'}
        if base == 'Aberration': row['name'] = {'enUS':en+' (Aberration)', 'zhCN':zh+'（畸变体）'}
        row['description']['enUS'] += ' Also applies to its compatible original unit.'
        row['description']['zhCN'] += ' 同时保留对相容原单位的效果。'
        items[existing] = row

    # Its source 15-second snare is the same final effect as the established
    # progressive item. Rename in place so all 105 protocol indices stay fixed.
    snare_alias='stukov_heart::upgrade::SaturatedCultures'
    snare_name='Progressive Fungal Snare (Infested Diamondback)'
    row=items[snare_alias]
    row.update(existing_product=True,commander=None,shared_technology=True,
        existing_max_level=2,stukov_max_level=1)
    row['name']={'enUS':'Progressive Fungal Snare (Infested Diamondback)','zhCN':'渐进式真菌诱捕（被感染的响尾蛇）'}
    row['description']={
        'enUS':'For Stukov, one purchase reduces Fungal Snare cooldown from 30 to 15 seconds. Reuses the existing progressive item and owned levels; other commanders retain their original progression.',
        'zhCN':'斯托科夫购买一次即可将真菌诱捕的冷却时间由30秒降至15秒。复用现有渐进式商品及已拥有等级；其他指挥官沿用原有渐进流程。'}
    items={snare_name if name==snare_alias else name:value for name,value in items.items()}

    viral_alias='stukov_heart::upgrade::ViralContamination'
    viral_name='Viral Contamination (Infested Liberator)'
    row=items[viral_alias]
    row.update(existing_product=True,commander=None,shared_technology=True)
    row['name']={'enUS':viral_name,'zhCN':'病毒污染（被感染的解放者）'}
    row['description']={
        'enUS':'For Stukov, Viral Swarm direct hits gain 10 damage each (base 10 to 20), and primary-target damage over time becomes 2.5 every 0.5 seconds for 4 seconds. Reuses the existing Viral Contamination purchase and owned flag.',
        'zhCN':'斯托科夫的病毒虫群每次直接命中的伤害增加10点（基础10点增至20点），主目标上的周期伤害改为每0.5秒2.5点，持续4秒。复用现有病毒污染商品及已拥有旗标。'}
    items={viral_name if name==viral_alias else name:value for name,value in items.items()}

    # Four unique source-wide tracks are retained as progressive supplies.
    general = [
        ('biological_weapons', 'Biological Weapons', '生物武器', ['StukovBiologicalWeapons1', 'StukovBiologicalWeaponsLevel2', 'StukovBiologicalWeaponsLevel3'], 'UpgradeBiologicalWeaponsLevel1', 'Infested infantry and other biological troops gain the source biological weapon upgrades.', '被感染的步兵及其他生物部队获得源模组的生物武器升级。'),
        ('biological_armor', 'Biological Carapace', '生物甲壳', ['StukovBiologicalArmorLevel1', 'StukovBiologicalArmorLevel2', 'StukovBiologicalArmorLevel3'], 'UpgradeBiologicalArmorLevel1', 'Infested infantry and other biological troops gain the source biological armor upgrades.', '被感染的步兵及其他生物部队获得源模组的生物护甲升级。'),
        ('biomechanical_weapons', 'Biomechanical Weapons', '生物机械武器', ['StukovBiomechanicalWeaponsLevel1', 'StukovBiomechanicalWeaponsLevel2', 'StukovBiomechanicalWeaponsLevel3'], 'UpgradeBiomechanicalWeaponsLevel1', 'Infested vehicles and ships gain the source biomechanical weapon upgrades, including Viral Swarm damage.', '被感染的战车与战舰获得源模组的生物机械武器升级，包括病毒虫群的伤害加成。'),
        ('biomechanical_armor', 'Biomechanical Plating', '生物机械装甲', ['StukovBiomechanicalArmorLevel1', 'StukovBiomechanicalArmorLevel2', 'StukovBiomechanicalArmorLevel3'], 'UpgradeBiomechanicalPlatingLevel1', 'Infested vehicles and ships gain the source biomechanical armor upgrades.', '被感染的战车与战舰获得源模组的生物机械护甲升级。'),
        ('colonist_compound', 'Progressive Colonist Compound', '渐进式移民营强化', ['InfestedColonistCompoundLevel1', 'InfestedColonistCompoundLevel2', 'InfestedColonistCompoundLevel3'], 'UpgradeColonistCompound1', 'Upgrades the Infested Colonist Compound through three levels, adding life and stronger spawn waves. Each purchase grants the next level.', '逐级强化被感染的移民营，增加生命值并改善生成波次。每次购买提升一级，最多三级。'),
    ]
    for key, en, zh, ids, button, den, dzh in general:
        ui, sc2 = icon(button)
        units = [by_source['SICivilianStructure']] if key == 'colonist_compound' else [n for n, r in items.items() if r['kind'] in ('unit', 'worker')]
        items['stukov_heart::upgrade::' + key] = dict(kind='progressive_technology', rarity=3, quality=3, price=150,
            max_level=3, race='terran', category='Terran Upgrades', commander='stukov',
            name={'enUS': en + ' (Infested Army)', 'zhCN': zh + '（被感染的部队）'},
            ingame_name={'enUS': en, 'zhCN': zh}, description={'enUS': den, 'zhCN': dzh},
            source_upgrades=ids, native_upgrades=['AP_SH_' + x for x in ids], upgrade_mode='cumulative_tiers',
            requires_any=units, ui_icon=ui, source_icon=sc2, stack_rule='next_tier_up_to_3', conflict_group=None)

    merc_abil = cats['SummonInfestedMercenaries']
    merc_names = {
        'TheUndying': ('The Undying', '不死者'), 'InfestedFirebat': ('Perdition Walkers', '末日行者'),
        'Ravager': ('Enthralled Ravagers', '被奴役的破坏者'), 'InfestedGhost': ('Infested Ghosts', '被感染的幽灵'),
        'EnthralledInfestor': ('Enthralled Infestors', '被奴役的感染者'), 'EnthralledMutalisk': ('Enthralled Mutalisks', '被奴役的异龙'),
        'InfestedColonistTransportNova': ('Infested Supply Truck', '被感染的补给卡车'), 'QueenMP': ('Brood Queens', '巢群女王')}
    mercenaries = []
    for slot in merc_abil.findall('InfoArray'):
        source_units = [n.get('value') for n in slot.findall('Unit')]
        if not source_units: continue
        source = source_units[0];en, zh = merc_names[source]
        name = 'stukov_heart::mercenary::' + source
        button = slot.find('Button').get('DefaultButtonFace')
        ui, sc2 = icon(button)
        cooldown = slot.find('Cooldown'); charge = slot.find('Charge')
        row = dict(kind='mercenary', rarity=3, quality=3, price=300, max_level=1, race='zerg',
            category='Mercenaries', commander='stukov', contract='zerg', source_unit=source,
            unit_id='AP_SH_' + source, source_units=source_units,
            name={'enUS':en, 'zhCN':zh}, ingame_name={'enUS':en, 'zhCN':zh},
            description={'enUS':f'Unlocks a squad of {len(source_units)} {en} in the Zerg mercenary structure. Stukov only. Retains native recruitment charges, cooldowns and abilities.',
                         'zhCN':f'在异虫佣兵建筑中解锁{len(source_units)}个单位组成的{zh}小队。仅斯托科夫可解锁，保留原生招募次数、冷却时间与技能。'},
            ui_icon=ui, source_icon=sc2, source_ability='SummonInfestedMercenaries', source_slot=slot.get('index'),
            native_ability='AP_SH_SummonInfestedMercenaries', source_resources={n.get('index'):int(float(n.get('value'))) for n in slot.findall('Resource')},
            charges={n.tag:n.get('value') for n in charge} if charge is not None else {},
            cooldown={n.tag:n.get('value') for n in cooldown} if cooldown is not None else {},
            requires_any=[], source_upgrades=[], native_upgrades=[], stack_rule='permanent_mercenary_unlock', conflict_group=None)
        items[name] = row;by_source[source] = name;mercenaries.append(name)

    # Append after the committed 105 rows. These are native infected characters,
    # sold as single-use-per-mission elite mercenary contracts, not commanders.
    actors=ET.parse(str(HERE/'native/Base.SC2Data/GameData/AP_SH_ActorData.xml')).getroot()
    for i,(source,en,zh,quality,minerals,vespene,seconds,supply) in enumerate([
        ('BrocktheHERC','BROCK','布洛克',3,200,75,45,2),
        ('Adrian','Adrian','阿德里亚娜',4,500,300,90,3),
        ('ZaGara','Morton','莫顿',4,300,200,75,3)],1):
        actor=next(n for n in actors if n.tag=='CActorUnit' and n.get('unitName')=='AP_SH_'+source)
        image=actor.find('UnitIcon')
        if image is None:image=actor.find('HeroIcon')
        if image is None:raise ValueError('Elite has no native unit icon: '+source)
        asset=image.get('value')
        dds=HERE/'native/Base.SC2Assets'/asset.replace('\\','/')
        if not dds.is_file() or Image is None:raise ValueError('Elite packaged icon cannot be read: '+str(dds))
        png=HERE/'icons'/('elite_'+source.lower()+'.png')
        with Image.open(dds) as im:im.convert('RGBA').save(png)
        ui=str(png.relative_to(PAYLOAD)).replace('\\','/')
        icons.append(dict(button='actor:'+actor.get('id'),source_icon=asset,launcher_icon=ui,exact_existing_icon=True))
        name='stukov_heart::mercenary::'+source
        role={
            'BrocktheHERC':('An infested assault elite with a cone-firing infestation cannon and a grapple.', '装备扇形感染炮和抓钩的感染突击精英。'),
            'Adrian':('An infiltration specialist who spawns infested troops, burrows and grows by spending biomass.', '可召出感染步兵、潜地并消耗生物质成长的渗透专家。'),
            'ZaGara':('An infested faction leader with rifle and talon weapons, Deep Tunnel and native spawning abilities.', '配有步枪与爪击，可使用深度潜行及原生孵化、召军技能的感染派系领袖。'),
        }[source]
        row=dict(kind='mercenary',rarity=quality,quality=quality,price=300,price_model='existing_mercenary_contract',
            max_level=1,race='zerg',category='Mercenaries',commander='stukov',contract='zerg',source_unit=source,
            unit_id='AP_SH_'+source,source_units=[source],elite_contract=True,development_only=True,
            name={'enUS':en,'zhCN':zh},ingame_name={'enUS':en,'zhCN':zh},
            description={'enUS':role[0]+f' Unlocks {en} as a Stukov-exclusive elite mercenary. Recruits one unit for {minerals} minerals and {vespene} vespene in {seconds} seconds; uses {supply} supply. Starts with one recruitment per mission and never replenishes. Retains all native weapons and abilities.',
                'zhCN':role[1]+f'解锁斯托科夫专属精英佣兵{zh}。每次招募1名，消耗{minerals}晶体矿、{vespene}高能瓦斯，耗时{seconds}秒，占用{supply}人口。每场任务初始可招募1次，用完后不补充；保留完整原生武器与技能。'},
            ui_icon=ui,source_icon=asset,source_ability=None,source_slot='Train'+str(i),
            native_ability='AP_SH_ProductEliteMercenaries',source_resources={'Minerals':minerals,'Vespene':vespene},
            recruitment=dict(minerals=minerals,vespene=vespene,seconds=seconds,supply=supply,squad_size=1,
                stock_max=1,stock_start=1,stock_use=1,replenishes=False),
            charges={'CountMax':'1','CountStart':'1','CountUse':'1','Location':'Player'},cooldown={},
            requires_any=[],source_upgrades=[],native_upgrades=[],stack_rule='permanent_mercenary_unlock',conflict_group=None)
        items[name]=row;by_source[source]=name;mercenaries.append(name)

    consumables = {}
    for effect, idx, source, en, zh, button in [
        ('stukov_apocalisk',2701,'StukovApocalisk','Apocalisk Deployment','末日巨兽部署信标','StukovSummonApocalisk'),
        ('stukov_aleksander',2702,'MZAleksander','Aleksander Deployment','亚历山大号部署信标','MZSummonAleksander')]:
        ui, sc2 = icon(button)
        unit_en = 'the Apocalisk' if idx == 2701 else 'the Aleksander'
        unit_zh = '末日巨兽' if idx == 2701 else '亚历山大号'
        desc = {'enUS':f'Summons {unit_en} at the target location with its native timed lifetime. Consumed only after the in-game cast succeeds. Stukov only.',
                'zhCN':f'在目标位置召唤{unit_zh}。仅在游戏内成功施放后消耗，仅斯托科夫可用。'}
        consumables[effect] = dict(kind='consumable', commander='stukov', quality=4, display_quality=4, rarity=4, price=225,
            consumable_kind='support', name={'enUS':en,'zhCN':zh}, description=desc, combat_description=desc,
            quality_name={'enUS':'Epic','zhCN':'史诗'}, authored_description=True, native_consumable='slay_potion::'+str(idx),
            native_index=idx, target='point', source_unit=source, unit_id='AP_SH_'+source,
            ui_icon=ui, icon=ui.removeprefix('slay_assets/') if ui.startswith('slay_assets/') else '../'+ui, source_icon=sc2,
            consume_effect={'function':'APRG_SH_UseBossPotion','arguments':['player',idx,'target_point'], 'acknowledgement':'existing_game_bank_serial'},
            stack_rule='one_charge_per_bottle_existing_six_support_slots')

    # Every donor unit has an explicit destination or a scoped exclusion.
    aliases = {
        'InfestedLiberatorAG':'InfestedLiberator', 'StukovInfestedSiegeTankUprooted':'StukovInfestedSiegeTank',
        'InfestedAbominationBurrowed':'InfestedAbomination', 'RavagerBurrowed':'Ravager',
        'EnthralledInfestorBurrowed':'EnthralledInfestor', 'InfestedGhostClone':'InfestedGhost',
        'SIPerditionTurretUnderground':'InfestedPerditionTurret', 'Marauderling':'InfestedMarauder',
        'InfestedExploder':'StukovCivilian', 'AutoSpine':'InfestedRaven', 'MiniMutalisk':'InfestedBattlecruiser',
        'InfestationSite':'SICivilianStructure', 'InfestedBeaconDummy':'SICivilianStructure',
        'SIBarracksTechLab':'SITechLab', 'SIFactoryTechLab':'SITechLab', 'SIStarportTechLab':'SITechLab',
        'MZAleksanderCrashed':'MZAleksander', 'InfestedSiegeTankCocoon':'StukovInfestedSiegeTank',
        'AdrianBurrowed':'Adrian','ZaGaraBurrowed':'ZaGara'}
    for source in native_units:
        if source.endswith('Flying') and source[:-6] in by_source: aliases[source] = source[:-6]
        if source == 'SIInfestedBunkerUprooted':aliases[source] = 'SIInfestedBunker'
    existing = {'Infestor':'Infestor', 'Queen':'Swarm Queen', 'Overlord':'Overlord'}
    coverage = []
    for source, src in native_units.items():
        if source in by_source:
            disposition, dest, reason = 'product', by_source[source], 'Native unit or building is registered once; existing product identity is preserved when present.'
        elif source == 'InfestedStukov':
            disposition, dest, reason = 'hero', 'slay_stukov_hero::unlock', 'Handled by the dedicated purchased-hero and talent module.'
        elif source in ('StukovApocalisk','MZAleksander'):
            disposition, dest, reason = 'consumable', 'potion::' + ('stukov_apocalisk' if source == 'StukovApocalisk' else 'stukov_aleksander'), 'Commander-exclusive purple timed summon.'
        elif source in aliases:
            base = aliases[source]
            disposition, dest, reason = 'linked_form', by_source.get(base, 'potion::stukov_aleksander'), 'Alternate form, summoned child or support entity is included with its owner; no duplicate product.'
        elif source in existing:
            disposition, dest, reason = 'merge_existing', existing[source], 'Source only overrides an existing shared unit; preserve the established common product.'
        elif src['role'] == 'campaign_character':
            disposition, dest, reason = 'exclude_campaign_character', None, 'Named campaign character is not an infested-army unlock.'
        else:
            disposition, dest, reason = 'native_support', None, 'Projectile, cocoon, pickup, inherited patch or technical helper is retained in native closure; it is not an independent army product.'
        coverage.append(dict(source_id=source,native_id=src['native_id'],source_role=src['role'],disposition=disposition,product=dest,reason=reason))

    structure=apply_product_structure(items,coverage)
    tech_to_products = {}
    for name, row in items.items():
        for up in row.get('source_upgrades', []):tech_to_products.setdefault(up,[]).append(name)
    hero_upgrades = {'MassInfestation','VolunteerRecruits','Inspire','AdrenalPathogen','IndignantCreep','SpawnInfestedTerrans','Aleksander','MZInfestedAleksanderMindControl','BewilderingCombo','BiomassRecovery','DynamicAssault','ImprovedOverlords','RegenerationAura','SummonApocalisk','FieldPromotion','CorrosiveBlast','AssimilationStrike','AcidWave','TacticalRetreat','ResearchGrants','MassFrenzy','VespeneEfficiency'}
    helper = {'MechanicalCorpseNoDraw','RevealBiomass','ShowReanimatedCorpse','StukovEnergySiphonCost100','StukovEnergySiphonCost35','StukovEnergySiphonCost20','MasteryStukovApocaliskCDR'}
    boss = {'StukovApocaliskUpgrades','MZInfestedAleksanderTacticalJump','MZInfestedAleksanderInfestedMissilePods','MZInfestedAleksanderCorruptedYamatoCannon','MZInfestedAleksanderMindControl'}
    policy = []
    for up in report['all_local_upgrades']:
        uid = up['id']
        if uid in tech_to_products:
            merged = any(items[n].get('shared_technology') for n in tech_to_products[uid])
            status, destination, reason = ('merge_existing' if merged else 'retain'),tech_to_products[uid],('Shared effect reuses the established product identity; infected unit parents and donor native upgrade are appended without duplicating the shop card.' if merged else 'Distinct donor effect retained. Independent mutations and both strains may coexist; source tier levels remain cumulative.')
            if uid=='SaturatedCultures':reason='Merge the existing Progressive Fungal Snare final 15-second cooldown. Stukov needs one purchase because the source grants the base snare innately; old level-two saves remain valid.'
            if uid=='StrandEfficiency':reason='Merge existing Resource Efficiency and retain its accepted 150 minerals / 50 vespene result. Integration adapts donor 55 gas to 50 and compatibility forwards the flag without a second subtraction.'
            if uid=='ViralContamination':reason='Merge old Viral Contamination item/save identity. Old AP_SILiberatorImprovedAoeAttack adds 10 to direct damage and never unlocked or enlarged its existing splash. Source contributes +5 direct damage and periodic target damage 2.5; compatibility contributes only the remaining +5, preserving accepted total +10 per direct hit without selling a duplicate SKU.'
        elif uid in ('SummonApocalisk','Aleksander'):
            status,destination,reason = 'converted_to_commander_consumable',['potion::stukov_apocalisk' if uid=='SummonApocalisk' else 'potion::stukov_aleksander'],'Converted to the exclusive purple timed support consumable. No permanent hero summon product remains.'
        elif uid in boss:
            status,destination,reason = 'merge_boss_consumable',['potion::stukov_apocalisk','potion::stukov_aleksander'],'Native boss loadout feature retained with the boss summon rather than duplicated as an unrelated technology.'
        elif uid in hero_upgrades:
            status,destination,reason = 'merge_hero_talent',['slay_stukov_hero'],'Retained by the dedicated hero talent module; no duplicate ordinary technology product.'
        elif uid in helper:
            status,destination,reason = 'exclude_internal',[],'Internal presentation, toggle, talent resource-cost conversion or campaign mastery helper; not a separately purchasable technology.'
        elif uid == 'InfestedDominance':
            status,destination,reason = 'merge_hero_talent',['slay_stukov_hero'],'Hero ability retained by the purchased Stukov module.'
        elif uid == 'InfestedFrenzy':
            status,destination,reason = 'merge_hero_talent',['slay_stukov_hero::K5WildMutation'],'Temporary activation flag granted and removed by Mass Frenzy visual behavior. It is not an independent permanent research or setup upgrade.'
        else:
            raise ValueError('Unreviewed source upgrade: '+uid)
        policy.append(dict(source_upgrade=uid,native_upgrade='AP_SH_'+uid,disposition=status,destinations=destination,reason=reason,
            source_definition=up['definition']))
    # Source ordinary ship research merges with existing global technology.
    for row in report['native_research_wiring']:
        if row['upgrade'].startswith('TerranShip'):
            policy.append(dict(source_upgrade=row['upgrade'],disposition='merge_existing',destinations=['Progressive Terran Ship Armor' if 'Armors' in row['upgrade'] else 'Progressive Terran Ship Weapon'],
                reason='Already represented by the existing Terran ship weapon/armor track; native compatibility supplies its effects to imported units.'))

    old_order=load(HERE/'protocol-v1-order.json')
    if list(items)[:len(old_order)]!=old_order:raise ValueError('Committed 105-row protocol prefix moved')
    data = dict(schema_version=1,protocol='SlayStukovHeartProducts',protocol_version=3,commander='stukov',
        purchase_model='Existing launcher purchases and inventory; native counts are a stable named registry with a versioned order.',
        production_policy=structure['production_policy'],related_technology_policy=structure['related_technology_policy'],
        items=items,consumables=consumables,mercenaries=mercenaries,unit_coverage=coverage,technology_policy=policy,
        source_corrections=interface['source_wiring_corrections'],
        protocol_order=list(items),hero_module='slay_stukov_hero',
        product_aliases={**{'stukov_heart::upgrade::'+source:row[0] for source,row in shared.items()},snare_alias:snare_name,viral_alias:viral_name},
        aliases=aliases,existing_unit_replacements=[dict(product=n,source_unit=r['source_unit'],old_ap_id=r.get('existing_ap_id'),native_unit=r['unit_id']) for n,r in items.items() if r.get('existing_product') and not r.get('shared_technology')])
    data['availability_policy']=dict(normal_products=sum(not r.get('automatic_infrastructure') and not r.get('starting_loadout') and not r.get('development_only') for r in items.values()),protocol_rows=108,development_only=[n for n,r in items.items() if r.get('development_only')],developer_config='developer_mode',ordinary_unlock_all_reveals_preview=False,existing_owned_records='retained without modification',automatic_infrastructure=structure['automatic'],starting_loadout=[n for n,r in items.items() if r.get('starting_loadout')])
    # Retain the 108-row ABI while removing both unfinished contracts from all
    # acquisition modes. The native finalizer also clears old installed slots.
    sys.path.insert(0, str(HERE / 'tools'))
    from retire_elite_products import retire_metadata
    retire_metadata(data)
    # Gameplay prose is shared by launcher cards and native tooltips.
    descriptions = load(HERE / 'descriptions.json')
    for row in items.values():
        source = row.get('source_unit')
        if source in descriptions:
            row['description'] = descriptions[source]
    write('products.json',data)
    write('localization.json',{locale:{n:{'name':r['name'][locale],'description':r['description'][locale]} for n,r in {**items,**{'potion::'+e:r for e,r in consumables.items()}}.items()} for locale in ('enUS','zhCN')})
    write('products-evidence.json',dict(source=str(DONOR),icons=icons,counts={'products':len(items),'mutations':36,'strains':24,'progressive_technologies':5,'mercenaries':len(mercenaries),'consumables':len(consumables),'unit_coverage':len(coverage),'source_upgrade_policy':len(policy)},runtime_tested=False))
    print(json.dumps({'products':len(items),'coverage':len(coverage),'technology_policy':len(policy),'consumables':len(consumables)}))


if __name__ == '__main__':
    build()
