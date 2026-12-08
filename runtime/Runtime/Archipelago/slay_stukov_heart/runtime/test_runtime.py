"""Focused contract checks for the Stukov mission bridge; never starts SC2."""
from pathlib import Path
import ast
from contextlib import nullcontext
import importlib.util
import json
import hashlib
import re
import shutil
import sys
import tempfile
import types
import xml.etree.ElementTree as E

HERE=Path(__file__).resolve().parent
FEATURE=HERE.parent
PAYLOAD=FEATURE.parent
SC2=PAYLOAD.parent.parent
AGENT=SC2/'StarCraftIIAgent'
sys.path.insert(0,str(PAYLOAD))
sys.path.insert(0,str(AGENT/'tools'))
spec=importlib.util.spec_from_file_location('sc2_static_validator',AGENT/'tools/validate-mod.py')
validator=importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)
import slay_stukov_hero as hero

checks=[]
def check(name,condition):
    if not condition:
        raise AssertionError(name)
    checks.append(name)

rows=hero.specs()
abilities=[row for row in rows.values() if row['kind']=='ability']
check('19 permanent talents plus dominance; two boss talents converted to consumables',len(abilities)==20 and len(rows)==24)
check('protocol has stable unique bits',sorted(r['bit'] for r in abilities)==list(range(20)))
check('same Kerrigan level packages and unlock prices',rows[hero.STUKOV_HERO_UNLOCK]['price']==225 and [rows[hero.LEVEL_ITEMS[n]]['price'] for n in (5,10,70)]==[75,125,750])
check('unbounded repeat packages match the 15-bit protocol cap',all(rows[n]['max_level']==32767 for n in hero.LEVEL_ITEMS.values()))
check('two summon talents have no permanent repeat-summon product',len({r['hero_abil'] for r in abilities if r['hero_abil']})==19 and not any(any(u in r['upgrades'] for u in ('AP_SH_SummonApocalisk','AP_SH_Aleksander')) for r in abilities))
check('source level thresholds retained',set(r['required_level'] for r in abilities)=={0,10,20,35,50,60})
native_map=json.loads((FEATURE/'catalog-id-map.json').read_text('utf-8'))['catalogs']
check('every talent upgrade resolves in imported catalog',all(upgrade in set(native_map['Upgrade'].values()) for r in abilities for upgrade in r['upgrades']))
icons=json.loads((HERE/'boss-icon-evidence.json').read_text('utf-8'))
check('boss icons are distinct real native DDS payloads',len({r['sha256'] for r in icons.values()})==2 and all(Path(r['target']).read_bytes()[:4]==b'DDS ' and Path(r['source']).read_bytes()==Path(r['target']).read_bytes() and r['width']>0 and r['height']>0 for r in icons.values()))
for locale in ('enUS','zhCN'):
    values=dict(line.split('=',1) for line in (HERE/(locale+'.SC2Data/LocalizedData/GameStrings.txt')).read_text('utf-8').splitlines() if '=' in line)
    check('all six native support-slot strings exist '+locale,all(values.get('Slay/Potion'+kind+'/'+str(index)) for index in (2701,2702) for kind in ('Name','Help','Target')))
snapshot=json.loads((HERE/'native-defaults-evidence.json').read_text('utf-8'))
check('unit defaults and model table bind current final native bytes',all(hashlib.sha256((FEATURE/'native/Base.SC2Data/GameData'/name).read_bytes()).hexdigest()==value for name,value in snapshot['sha256'].items()))
check('model fallback uses the final private Stukov wrapper',snapshot['models']['AP_SH_InfestedStukov']=='AP_SH_InfestedStukov')
model_nodes={n.get('id'):n for n in E.parse(FEATURE/'native/Base.SC2Data/GameData/AP_SH_ModelData.xml').getroot()}
for model_id in ('AP_SH_InfestedStukov','AP_SH_InfestedStukovPortrait'):
    asset=model_nodes[model_id].find('Model').get('value')
    check('private hero model resolves a real packaged M3 '+model_id,'##' not in asset and (FEATURE/'native/Base.SC2Assets'/asset.replace('\\','/')).is_file())
effect_nodes={n.get('id'):n for n in E.parse(FEATURE/'native/Base.SC2Data/GameData/AP_SH_EffectData.xml').getroot()}
weapon_nodes={n.get('id'):n for n in E.parse(FEATURE/'native/Base.SC2Data/GameData/AP_SH_WeaponData.xml').getroot()}
actor_nodes={n.get('id'):n for n in E.parse(FEATURE/'native/Base.SC2Data/GameData/AP_SH_ActorData.xml').getroot()}
attack=actor_nodes['AP_SH_InfestedStukovAttack']
check('public hero attack action launches the private Effect domain',attack.get('effectLaunch')=='AP_SH_InfestedStukov' and effect_nodes[attack.get('effectLaunch')].tag=='CEffectLaunchMissile' and weapon_nodes['AP_SH_InfestedStukov'].find('Effect').get('value')==attack.get('effectLaunch'))
check('Python source parses',all(ast.parse(p.read_text('utf-8-sig')) is not None for p in (PAYLOAD/'slay_stukov_hero.py',HERE/'build_runtime.py')))

galaxy=list((HERE/'Base.SC2Data/Scripts').glob('*.galaxy'))
issues=[issue for p in galaxy for issue in validator.validate_galaxy_file(p,HERE)]
check('Galaxy policy and local includes',not issues or print('\n'.join(issues)))
code='\n'.join(p.read_text('utf-8') for p in galaxy)
defined=set(re.findall(r'\b(?:void|bool|string|int|fixed)\s+(APRG_SH_\w+)\s*\(',code))
called=set(re.findall(r'\b(APRG_SH_\w+)\s*\(',code))
callbacks=set(re.findall(r'TriggerCreate\("(APRG_SH_\w+)"',code))
check('all owned helper calls and event callbacks exist',called<=defined and callbacks<=defined)
check('no donor Bank or campaign library identity imported','Bank' not in code.replace('// Runtime-only portions of the donor mechanics. Campaign UI and Bank code','') and 'lib63AE1DF8_' not in code and 'StukovData' not in code and 'libSwaC_' not in code and 'libHots_' not in code)
check('biomass increase event and native magazines connected','c_unitBehaviorChangeIncrease' in code and 'UnitMagazineArm' in code and 'AP_SH_RemoveAllBiomassMagazine' in code)
check('biomass cap guards unknown units and re-entry','ability == ""' in code and 'g_aprgSHBiomassUpdating' in code)
check('boss lifetime uses native expiration and owned progress window','AP_SH_MZSummonAleksanderTimedLife' in code and 'AP_SH_StukovSummonApocaliskTimedLife' in code and 'TimerWindowShowProgressBar' in code and 'TimerWindowDestroy' in code)
check('boss timer includes native birth delay without duplicate timed life','TimerStart(countdown, duration, false, c_timeGame)' in code and 'else { UnitBehaviorAdd(boss, behavior, boss, 1); }' in code and '"AP_SH_StukovSummonApocaliskBirthing", "Duration", player' in code)
check('hero follows established base and 60-second revive gates','APRG_KerriganSafeHomePoint' in code and 'now + 60.0' in code and 'g_aprgSHHeroUnlocked[player]' in code)
hero_tick=code[code.index('void APRG_SH_TickHero('):code.index('bool APRG_SH_UseBossPotion(')]
home_source=(PAYLOAD/'APRogue.galaxy').read_text('utf-8-sig')
home_start=home_source.index('point APRG_KerriganSafeHomePoint(int player) {')
home_helper=home_source[home_start:home_source.index('\n}',home_start)]
check('hero mission purchase and revival bypass the permanent macro-base gate','APRG_PlayerMacroBaseReady' not in hero_tick and '!lib5BD4895D_gv_aP_Core_initFinished' in hero_tick and 'APRG_KerriganSafeHomePoint(player)' in hero_tick and 'if (p == null) { return; }' in hero_tick)
check('safe-home helper has a playable living-unit fallback for no-townhall missions','RegionPlayableMap()' in home_helper and 'c_unitStateSelectable' in home_helper and 'APRG_PlayerSafeSpawnPoint(player, UnitGetPosition(worker))' in home_helper and 'return null;' in home_helper)
check('shared emitter entry and native effect registered','void APRG_SH_SetRally' in code and 'TriggerAddEventPlayerEffectUsed' in code)
check('synthesizer provides six initial biomass','"AP_SH_BiomassSynthesizer"' in code and 'UnitBehaviorAdd(u, "AP_SH_Biomass", u, 6)' in code)
check('vulture scrap rebuild has three-piece threshold and native hatch order','g_aprgSHScrap[player] >= 3' in code and '"AP_SH_SICocoonVulture"' in code and 'AbilityCommand("AP_SH_MorphtoInfestedUnit", 8)' in code)
check('biomass-capacity reward is once per player after completed factory','g_aprgSHDiamondbackBonusGiven[player]' in code and 'UnitCreate(2, "AP_SH_InfestedDiamondback"' in code and 'libNtve_gf_UnitIsUnderConstruction(factory)' in code)
check('mitosis damage response has an absorbed damage event and replay','"AP_SH_KineticMitosis"' in code and 'EventUnitDamageAbsorbed()' in code and 'UnitDamage(EventUnitDamageSourceUnit()' in code)
check('temporary frenzy is never sold as a permanent upgrade',not any('AP_SH_InfestedFrenzy' in r['upgrades'] for r in abilities))
native={p.stem.removeprefix('AP_SH_'):E.parse(p).getroot() for p in (FEATURE/'native/Base.SC2Data/GameData').glob('AP_SH_*Data.xml')}
def node(family,ident):
    return next(n for n in native[family+'Data'] if n.get('id')==ident)

runtime_defs=E.parse(HERE/'Base.SC2Data/GameData/SlayStukovHeartRuntime.xml').getroot()
growth=next(n for n in runtime_defs if n.get('id')=='APRogueSHHeroLevel')
armor_growth=next(n for n in runtime_defs if n.get('id')=='APRogueSHHeroArmor')
growth_values={n.get('Reference'):float(n.get('Value')) for n in growth.findall('EffectArray')}
check('hero native upgrade caps are 100',all(n.find('MaxLevel').get('value')=='100' for n in (growth,armor_growth)))
check('no obsolete split hero upgrades',not any(n.get('id') in ('APRogueSHHeroLevel200','APRogueSHHeroArmor200') for n in runtime_defs))
base_damage=float(node('Effect','AP_SH_InfestedStukovDamage').find('Amount').get('value'))
for raw,expected in [(0,(500,200,20,1)),(1,(508,200.25,20.5,1)),(70,(1060,217.5,55,4)),(100,(1300,225,70,6)),(1000,(1300,225,70,6))]:
    level=min(100,max(0,raw))
    actual=(500+level*growth_values['Unit,AP_InfestedStukov,LifeMax'],200+level*growth_values['Unit,AP_InfestedStukov,EnergyMax'],base_damage+level*growth_values['Effect,AP_SH_InfestedStukovDamage,Amount'],1+level//20)
    check('purchased-level catalog arithmetic capped at 100 '+str(raw),actual==expected)
check('native hero upgrade sync clamps to 100', 'level = MinI(100, MaxI(0, g_aprgSHLevel[player]));' in code and '"APRogueSHHeroLevel", level' in code and '"APRogueSHHeroArmor", armor' in code)
talent_code=(HERE/'Base.SC2Data/Scripts/SlayStukovHeartTalents.galaxy').read_text('utf-8')
for row in abilities:
    condition='g_aprgSHHeroUnlocked[player] && g_aprgSHLevel[player] >= '+str(row['required_level'])+' && (g_aprgSHAbilityMask[player] & '+str(1<<row['bit'])+') != 0'
    check('exact purchased talent bit and immediate level gate '+str(row['hero_abil'] or row['name']['enUS']),condition in talent_code and all('"'+u+'", enabled)' in talent_code for u in row['upgrades']))
chat=code[code.index('bool APRG_SH_Chat_Func('):code.index('void APRG_SH_Init(')]
check('purchase synchronization updates native skill gates immediately','APRG_SH_SyncTalents(player);' in chat)
tick=code[code.index('void APRG_SH_TickHero('):code.index('bool APRG_SH_UseBossPotion(')]
revive=code[code.index('void APRG_SH_FinishHeroRevive('):code.index('unit APRG_SH_EnsureReviveEgg(')]
check('chat synchronizes growth even before a hero exists',chat.index('APRG_SH_SyncPlayerGrowth(player);') < chat.index('APRG_SH_ApplyHero(player, g_aprgSHHero[player]);'))
check('birth and revive growth occur before hero creation or refill',tick.index('APRG_SH_SyncPlayerGrowth(player);') < tick.index('APRG_CreatePlayerUnitsSafe(') and revive.index('APRG_SH_ApplyHero(player, hero);') < revive.index('UnitSetPropertyFixed(hero, c_unitPropLifePercent, 100.0);') and revive.index('APRG_SH_ApplyHero(player, hero);') < revive.index('UnitSetPropertyFixed(hero, c_unitPropEnergyPercent, 100.0);'))
check('boss native active durations and Apocalisk birth timing',node('Behavior','AP_SH_StukovSummonApocaliskTimedLife').find('Duration').get('value')==node('Behavior','AP_SH_MZSummonAleksanderTimedLife').find('Duration').get('value')=='60' and node('Behavior','AP_SH_StukovSummonApocaliskBirthing').find('Duration').get('value')=='0.5')
root_code=(PAYLOAD/'APRogue.galaxy').read_text('utf-8-sig')
check('real native support slots 2701 and 2702 share dynamic DDS display and actual boss executor','kind == 2701 || kind == 2702' in root_code and 'APRG_SH_UseBossPotion(player, kind, location)' in root_code and 'slay-consumable-button-' in root_code)
def link(n,tag,value):
    return any(c.get('value')==value or c.get('Link')==value for c in n.findall(tag))
check('mineral reclamation has native harvest branch and mineral payout',
      any(c.get('Effect')=='AP_SH_MarineReclamationSet' for c in node('Effect','AP_SH_BiomassHarvestSwitch').findall('CaseArray'))
      and node('Effect','AP_SH_MarineMineralReclamation').find('Resources').get('value')=='10'
      and link(node('Effect','AP_SH_MarineReclamationSet'),'EffectArray','AP_SH_BiomassHarvestGainBiomass'))
check('cellular division has fatal response and creates two marauderlings',
      node('Behavior','AP_SH_CellularDivision').find('DamageResponse').get('Handled')=='AP_SH_Create2Marauderlings'
      and node('Effect','AP_SH_Create2Marauderlings').find('SpawnCount').get('value')=='2'
      and link(node('Unit','AP_SH_InfestedMarauder'),'BehaviorArray','AP_SH_CellularDivision'))
check('mitosis native response excludes replay effects and requires its strain',
      link(node('Behavior','AP_SH_KineticMitosis'),'Requirements','AP_SH_HaveMitosisStrain')
      and link(node('Behavior','AP_SH_KineticMitosis').find('DamageResponse'),'ExcludeEffectArray','AP_SH_DummyTriggerDamageRanged')
      and link(node('Unit','AP_SH_InfestedMarauder'),'BehaviorArray','AP_SH_KineticMitosis'))
check('frenzy source temporary upgrade activation and release both resolve',
      node('Effect','AP_SH_MassFrenzyGiveUpgrade').find('Upgrades').attrib=={'Upgrade':'AP_SH_InfestedFrenzy','Count':'1'}
      and node('Effect','AP_SH_MassFrenzyRemoveUpgrade').find('Upgrades').attrib=={'Upgrade':'AP_SH_InfestedFrenzy','Count':'-1'}
      and link(node('Behavior','AP_SH_MassFrenzyVisual'),'InitialEffect','AP_SH_MassFrenzyGiveUpgrade')
      and link(node('Behavior','AP_SH_MassFrenzyVisual'),'FinalEffect','AP_SH_MassFrenzyRemoveUpgrade'))
check('seven reviewed upgrade requirement counters use namespaced purchases',all(
      n.find('Count') is None or n.find('Count').get('Link') not in {'MineralReclamation','CellularDivision','MitosisStrain','InfestedFrenzy'}
      for n in native['RequirementNodeData'] if n.tag=='CRequirementCountUpgrade'))
check('all native calls have target reference evidence',all(
      name in set(re.findall(r'`(\w+)`',''.join(p.read_text('utf-8') for p in (AGENT/'wiki/reference/triggers-native').glob('*.md'))))
      for name in ('TimerWindowShowProgressBar','TimerWindowDestroy','TimerPause','DataTableSetTimer','DataTableSetActor','UnitFilterMatch','UnitMagazineArm')))

def stub(name,**attrs):
    mod=types.ModuleType(name)
    mod.__dict__.update(attrs)
    sys.modules[name]=mod
    return mod
stub('slay_commanders',active=lambda s,c,r: c.active)
stub('slay_run_options',disabled_items=lambda s,c:c.disabled)
gear=stub('slay_gear_rules',mission_snapshot=lambda s,c,mid:None,mission_native_commands=lambda *a:[])
stub('slay_expedition',lang=lambda en,zh:zh)
stub('slay_adventure_shop',remaining=lambda s,c:3)
stub('slay_balance',rules=lambda:{'items':{}})
stub('worlds');stub('worlds.sc2')
stub('worlds.sc2.item',ItemData=lambda *a,**k:types.SimpleNamespace(code=a[0],type=a[1],quantity=k['quantity']),ZergItemType=types.SimpleNamespace(Mutation_1='mutation'))
stub('worlds.sc2.mission_tables',SC2Race=types.SimpleNamespace(ZERG='zerg'))
s=types.SimpleNamespace(_item_table=lambda:{},PROGRESSION_DISPLAY_NAMES={},PROGRESSION_DESCRIPTIONS={},_AP_ITEM_DOCS={},
    shop_category_for_item=lambda *a,**k:'other',_unit_specific_parent_names=lambda *a,**k:[],shop_entry_description=lambda n:'old',shop_entry_display_name=lambda n:n,shop_entry_icon=lambda n:'old',
    _price_for_item_before_track_discount=lambda n,c=None:0,_same_shop_50_percent_price=lambda b,n:b,_shop_cycle_purchase_count=lambda c,n:0,
    can_buy_shop_item=lambda *a,**k:False,_eligible_to_buy=lambda *a:False,shop_candidates=lambda *a,**k:[hero.STUKOV_HERO_UNLOCK],inventory_rows=lambda c:[dict(canonical_name=n,total=v) for n,v in c.counts.items() if v],enabled=lambda c:True,state_ready=lambda c:True,_logic_owned_item_counts=lambda c:c.counts)
hero.install(s)
c=types.SimpleNamespace(active=True,counts={},disabled=[],slay_config={'game_mode':'expedition','commander_mode':True,'commander_id':'stukov'})
check('purchase gate permits only hero unlock initially',s.can_buy_shop_item(c,hero.STUKOV_HERO_UNLOCK) and not any(s.can_buy_shop_item(c,n) for n in rows if n!=hero.STUKOV_HERO_UNLOCK))
check('unbought hero sends no grant',hero.native_command(s,c,1).split()[1:]==['1','0','0','0'])
c.counts={hero.STUKOV_HERO_UNLOCK:1,hero.LEVEL_ITEMS[10]:2}
check('packages unlock source-required skill levels',any(s.can_buy_shop_item(c,n) for n,r in rows.items() if r.get('required_level')==20) and not any(s.can_buy_shop_item(c,n) for n,r in rows.items() if r.get('required_level',0)>20))
check('owned level floor serialized',hero.native_command(s,c,1).split()[1:4]==['1','1','20'])
c.disabled=[hero.LEVEL_ITEMS[10]]
check('disabled level packages cannot satisfy talent shop gates',not any(s.can_buy_shop_item(c,n) for n,r in rows.items() if r.get('required_level',0)>0) and hero.native_command(s,c,1).split()[3]=='0')
check('all hero inventory rows use the localized shop display and preserve ownership',all(r['name']==rows[r['canonical_name']]['name']['zhCN'] and r['description']==s.shop_entry_description(r['canonical_name']) and r['total']==c.counts[r['canonical_name']] for r in s.inventory_rows(c)))
c.disabled=[hero.STUKOV_HERO_UNLOCK]
check('disabled hero sends no grant',hero.native_command(s,c,1).split()[2:]==['0','0','0'])
c.disabled=[];c.active=False
check('another commander cannot purchase or receive hero',not any(s.can_buy_shop_item(c,n) for n in rows) and hero.native_command(s,c,1).split()[1:]==['0','0','0','0'])
c.active=True;c.slay_config['commander_id']='raynor'
check('owning vodka on another commander does not bypass exclusivity',not any(s.can_buy_shop_item(c,n) for n in rows))
check('stale hero stock never remains offered to another commander',not any(n in rows for n in s.shop_candidates(c)))
c.slay_config['commander_id']='stukov';c.slay_item_revision=7
sys.modules['worlds.sc2'].slay_the_starcraft=s
stub('slay_performance',read_scope=lambda c:nullcontext())
sent=[]
async def send(command):
    sent.append(command)
bot=types.SimpleNamespace(setup_done=False,slay_engine_ready=True,slay_extensions_ready=True,ctx=c,mission_id=1,chat_send=send)
def run_ready(coroutine):
    # These mocks complete synchronously; no Windows loopback socketpair or
    # network-enabled event loop is needed for the coroutine contract check.
    try:
        coroutine.send(None)
    except StopIteration:
        return
    raise AssertionError('Unexpected asynchronous suspension')
run_ready(hero.sync(bot))
check('live sync waits for setup readiness',not sent and not hasattr(bot,'slay_stukov_hero_revision'))
bot.setup_done=True
run_ready(hero.sync(bot));run_ready(hero.sync(bot))
check('live sync acknowledges a successful revision once',len(sent)==1 and bot.slay_stukov_hero_revision==7)

with tempfile.TemporaryDirectory(prefix='stukov-runtime-',suffix='.SC2Mod') as folder:
    stage=Path(folder)
    shutil.copytree(HERE/'Base.SC2Data',stage/'Base.SC2Data')
    schema_issues,backend=validator.validate_xml_catalogs(stage)
    check('runtime catalog formal XSD',not schema_issues or print('\n'.join(schema_issues)))
    player=stage/'Player.SC2Mod';trigger=stage/'Trigger.SC2Mod'
    data=player/'Base.SC2Data/GameData';data.mkdir(parents=True)
    shutil.copy2(PAYLOAD/'slay_player_summons/native/Base.SC2Data/GameData/UnitData.xml',data/'UnitData.xml')
    shutil.copy2(PAYLOAD/'slay_player_summons/native/Base.SC2Data/GameData/PlayerSummonActorData.xml',data/'PlayerSummonActorData.xml')
    shutil.copy2(FEATURE/'native/Base.SC2Data/GameData/AP_SH_UnitData.xml',data/'AP_SH_UnitData.xml')
    unit_fixture=data/'UnitData.xml'
    unit_fixture.write_text(unit_fixture.read_text('utf-8').replace('<Catalog>','<Catalog><?token id="UnrelatedSentinel" value="keep-original-token"?>',1),'utf-8')
    unrelated=data/'UnrelatedPreserved.xml';unrelated.write_text('<Catalog><?token id="Sentinel" value="keep"?><CUnit id="AP_Unrelated"><LifeMax value="7"/></CUnit></Catalog>','utf-8')
    unrelated_bytes=unrelated.read_bytes()
    loc=trigger/'zhCN.SC2Data/LocalizedData/GameStrings.txt';loc.parent.mkdir(parents=True)
    loc.write_text('OtherFeature/Preserved=keep me\n','utf-8')
    hero.install_native(player,trigger)
    check('hero materializer preserves unrelated document bytes and catalog token PIs',unrelated.read_bytes()==unrelated_bytes and b'<?token id="UnrelatedSentinel" value="keep-original-token"?>' in unit_fixture.read_bytes())
    check('existing localized strings survive installation','OtherFeature/Preserved=keep me' in loc.read_text('utf-8'))
    check('native support-slot DDS resources are installed to trigger assets',all((trigger/'Base.SC2Assets/Assets/Textures'/('slay-consumable-button-'+index+'.dds')).read_bytes()==Path(row['target']).read_bytes() for index,row in icons.items()))
    check('native support-slot localized keys survive actual installation',all('Slay/Potion'+kind+'/'+str(index)+'=' in loc.read_text('utf-8') for index in (2701,2702) for kind in ('Name','Help','Target')))
    units=E.parse(data/'UnitData.xml').getroot()
    u=next(n for n in units if n.get('id')=='AP_InfestedStukov')
    buttons=u.findall('CardLayouts/LayoutButtons')
    check('public hero keeps base HP and source energy',u.find('LifeMax').get('value')=='500' and u.find('EnergyMax').get('value')=='200')
    def field(n,key,default=None):
        child=n.find(key)
        return n.get(key,child.get('value',default) if child is not None else default)
    slots={}
    for card in u.findall('CardLayouts'):
        for b in card.findall('LayoutButtons'):
            slots.setdefault((card.get('index'),field(b,'Row'),field(b,'Column')),[]).append(field(b,'AbilCmd',''))
    check('no hero command overlap on any native page',all(len(cmds)==1 for cmds in slots.values()))
    check('normal-game hero has five base commands and no story ability', [field(b,'AbilCmd') for b in u.findall("CardLayouts[@index='0']/LayoutButtons") if field(b,'Row')=='0']==['move,Move','stop,Stop','move,HoldPos','move,Patrol','attack,Execute'] and not any('CrystalChannel' in field(b,'AbilCmd','') or 'BossBlast' in field(b,'AbilCmd','') for b in buttons) and not any('CrystalChannel' in field(a,'Link','') or 'BossBlast' in field(a,'Link','') for a in u.findall('AbilArray')))
    check('native emitter uses dedicated HUD command caster rather than the hero',not any(field(b,'AbilCmd')=='AP_SH_PlaceInfestedBeacon,Execute' for b in buttons) and not any(field(a,'Link')=='AP_SH_PlaceInfestedBeacon' for a in u.findall('AbilArray')) and any(n.tag=='CUnit' and n.get('id')=='APRogueSHRallyCaster' for n in runtime_defs) and (HERE/'Base.SC2Data/UI/Layout/APRogueSHRallyHud.SC2Layout').is_file() and 'APRG_SH_UpdateRallyHud' in code)
    imported=E.parse(data/'AP_SH_UnitData.xml').getroot()
    source_base=next(n for n in imported if n.get('id')=='AP_SH_SICommandCenter')
    check('commander base keeps rally free of duplicate emitter',not any(field(b,'AbilCmd','').startswith(('AP_SH_PlaceInfestedBeacon,','AP_SIStukovPlaceHordeRally,')) for b in source_base.findall('CardLayouts/LayoutButtons')) and not any(field(a,'Link','') in ('AP_SH_PlaceInfestedBeacon','AP_SIStukovPlaceHordeRally') for a in source_base.findall('AbilArray')))
    for ident in ('AP_SH_SIBarracksFlying','AP_SH_SIInfestedBunkerUprooted'):
        mobile=next(n for n in imported if n.get('id')==ident)
        commands={field(b,'AbilCmd','') for b in mobile.findall('CardLayouts/LayoutButtons')}
        check(ident+' keeps movement and root commands', 'move,Move' in commands and 'stop,Stop' in commands and any('Root,Execute' in cmd or 'Land,Execute' in cmd for cmd in commands))
    actors=E.parse(data/'PlayerSummonActorData.xml').getroot()
    check('exactly one established Unit actor for public hero',len([n for n in actors if n.get('unitName')=='AP_InfestedStukov'])==1)
    public_actor=next(n for n in actors if n.get('unitName')=='AP_InfestedStukov')
    check('public actor uses private official model and source aura events',public_actor.find('Model').get('value')=='AP_SH_InfestedStukov' and any(n.get('Terms')=='Behavior.AP_SH_StukovArmorAura.On' for n in public_actor.findall('On')))
    check('public hero portrait sounds and normal death use private resources',public_actor.find('PortraitModel').get('value')=='AP_SH_InfestedStukovPortrait' and all(n.get('value','').startswith('AP_SH_') for n in public_actor.findall('SoundArray') if n.get('value')) and next(n for n in public_actor.findall('DeathArray') if n.get('index')=='Normal').find('ModelLink').get('value')=='AP_SH_InfestedStukov')
    check('public portrait actor is private and the audited old PS dangling ambient event is absent',public_actor.find('PortraitActor').get('value')=='AP_SH_InfestedStukovPortrait' and 'AP_SH_InfestedStukovPortrait' in actor_nodes and not any('InfestedStukov_Ambience' in n.get('Send','') for n in public_actor.findall('On')))
    check('new public actor events never overwrite existing indexed events',len([n.get('index') for n in public_actor.findall('On')])==len({n.get('index') for n in public_actor.findall('On')}))
    before={p:p.read_bytes() for p in (data/'UnitData.xml',data/'PlayerSummonActorData.xml',data/'AP_SH_UnitData.xml')}
    hero.install_native(player,trigger)
    check('native install is idempotent',all(p.read_bytes()==value for p,value in before.items()))
    # Wrap the authored card fragment as a real CUnit for schema verification.
    cat=E.Element('Catalog');cat.append(u)
    E.ElementTree(cat).write(data/'HeroOnly.xml',encoding='utf-8',xml_declaration=True)
    (data/'UnitData.xml').unlink();(data/'PlayerSummonActorData.xml').unlink();(data/'AP_SH_UnitData.xml').unlink()
    hero_issues,_=validator.validate_xml_catalogs(player)
    check('installed hero formal XSD',not hero_issues or print('\n'.join(hero_issues)))

report={'status':'static validation passed','checks':checks,'counts':{'products':len(rows),'talents':20,'converted_to_consumables':2,'galaxy_files':len(galaxy)},'Editor_accepted':False,'packaged_runtime_passed':False,'schema_backend':backend}
(HERE/'runtime-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
print(json.dumps(report,ensure_ascii=False))
