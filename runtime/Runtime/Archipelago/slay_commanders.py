"""Adventure commanders: loadouts, acquisition rewards and frozen battle bonuses."""
import slay_stukov_culture as cultures
import json,random
from functools import lru_cache
from pathlib import Path
from slay_expedition import records,lang

COMMANDERS={
 'raynor':dict(name='Raynor',zh='雷诺',race='terran',unit='Marine',relic='commander_hyperion',specialty=None),
 'abathur':dict(name='Abathur',zh='阿巴瑟',race='zerg',unit='Roach',relic='commander_evolution',specialty=None),
 'kerrigan':dict(name='Kerrigan',zh='凯瑞甘',race='zerg',unit='Swarm Queen',relic='commander_swarm_fury',specialty='Kerrigan'),
 'artanis':dict(name='Artanis',zh='阿塔尼斯',race='protoss',unit='Dragoon',relic='commander_unity',specialty='Spear of Adun'),
 'stukov':dict(name='Stukov',zh='斯托科夫',race='terran',races=('terran','zerg'),unit='Infested Marine',relic='commander_infested_vodka',specialty='Infested Terran',forbidden_units=('Swarm Queen',),forbidden_items=('relic::boon_energized_queens',)),
 'mengsk':dict(name='Mengsk',zh='蒙斯克',faction='imperial',race='terran',unit='Dominion Trooper',relic='commander_mandate_seal',specialty='Imperial Army'),
 'dehaka':dict(name='Dehaka',zh='德哈卡',race='zerg',unit='dehaka_unit::AP_PrimalZergling',relic='commander_primal_genome',specialty='Primal Evolution'),
}
FACTIONS={'aiur':('Aiur','艾尔',4,4),'nerazim':('Nerazim','奈拉齐姆',5,4),'taldarim':("Tal’darim",'塔达林',6,4),'purifier':('Purifiers','净化者',7,0.4)}
# Native kind 13 requires Kerrigan progression and creates AP_K5Kerrigan.
KERRIGAN_CONSUMABLE_ITEMS=('potion::combat_13',)

def definition(ctx):
 cfg=getattr(ctx,'slay_config',{})
 return COMMANDERS.get(cfg.get('commander_id')) if cfg.get('game_mode') in ('adventure','expedition') and cfg.get('commander_mode') else None

RECRUIT_INTERVAL = {'abathur':2, 'raynor':2, 'kerrigan':2, 'artanis':1, 'mengsk':2, 'stukov':1}
STARTING_ARMY = {
 'stukov':cultures.START,
 'mengsk':('Dominion Trooper','Imperial Witness'),
 'raynor':('Marine','Firebat','Marauder','Medic'),
 'abathur':('Roach','Swarm Queen','Zergling'),
 'kerrigan':('Swarm Queen','Zergling','Hydralisk'),
 'artanis':('Dragoon','Zealot','Observer'),
}
RACIAL_DEFENSES = {'terran':('Bunker','Missile Turret'), 'zerg':('Spore Crawler','Spine Crawler'), 'protoss':('Photon Cannon',)}
HELLBAT = 'Hellbat (Hellion Morph)'
RAYNOR_UNITS = ('Marine','Medic','Firebat','Marauder','Vulture','Siege Tank','Viking','Banshee','Battlecruiser','Spectre','Hercules','Medivac','Widow Mine','Raven','Hellion','Goliath','Thor','Reaper','Diamondback')
MENGSK_UNITS = ('Dominion Trooper','Imperial Witness','Marine','Medic','Marauder','Firebat','Hellion','Siege Tank','Goliath','Thor','Predator','Warhound','Medivac','Banshee','Wraith','Viking','Ghost','Battlecruiser','Reaper','Liberator','Diamondback','HERC')
MENGSK_STRUCTURES = ('Planetary Fortress','Bunker','Missile Turret','Earthsplitter Ordnance','Hive Mind Emulator','Psi Disrupter')

@lru_cache(maxsize=1)
def imperial_permissions():
    associations = json.loads((Path(__file__).parent/'slay_royal_guard/associations.json').read_text('utf-8'))
    return {guard:base for base, guards in associations.items() for guard in guards}

RAYNOR_STRUCTURES = ('Sensor Tower','Devastator Turret','Planetary Fortress','Perdition Turret','Hive Mind Emulator','Psi Disrupter')
BUILDING_TECH = {
 'Psi Indoctrinator (Hive Mind Emulator)':'Hive Mind Emulator',
 'Argus Amplifier (Hive Mind Emulator)':'Hive Mind Emulator',
 'Sonic Disrupter (Psi Disrupter)':'Psi Disrupter',
 'Psi Screen (Psi Disrupter)':'Psi Disrupter',
}
KERRIGAN_UNITS = ('Zergling','Swarm Queen','Hydralisk','Impaler','Lurker','Nydus Worm','Echidna Worm','Quake Beast','Brood Lord','Guardian','Devourer','Mutalisk','Swarm Host','Overseer','Ultralisk','Viper','Baneling','Pygalisk')
# AP_ZergMercCompoundBroodWar command card in ArchipelagoPlayer.
BROOD_WAR_MERCS = ('Devouring Ones','Hunter Killers','Wise Old Torrasque','Yggdrasil')
PROTOSS_STRUCTURES = ('Khaydarin Monolith','Photon Cannon','Shield Battery')
RECRUIT_LABELS = {
 'Diamondback':'响尾蛇战车','HERC':'赫克',HELLBAT:'恶蝠','Devastator Turret':'毁灭炮台','Swarm Queen':'虫后','Observer':'侦测器',
 'Hive Mind Emulator':'主巢心智模拟器（对异虫）','Psi Indoctrinator (Hive Mind Emulator)':'主巢心智模拟器（对人类）',
 'Argus Amplifier (Hive Mind Emulator)':'主巢心智模拟器（对星灵）','Psi Disrupter':'灵能干扰器（对异虫）',
 'Sonic Disrupter (Psi Disrupter)':'灵能干扰器（对人类）','Psi Screen (Psi Disrupter)':'灵能干扰器（对星灵）'}

def recruitment_id(cfg):
 cid=cfg.get('commander_id')
 return cid if cfg.get('game_mode') in ('adventure','expedition') and cfg.get('commander_mode') and cid in RECRUIT_INTERVAL else None

def raynor(cfg):return recruitment_id(cfg)=='raynor'

@lru_cache(maxsize=12)
def recruit_roster(s,cid):
 from slay_balance import unit,removed
 if cid=='stukov':return cultures.TERRAN + cultures.ZERG + cultures.GRAFT_RECRUITS + tuple(cultures.WILD_HOSTS.values()) + tuple(n for n in cultures.BUILDINGS if n not in cultures.CULTURES)
 if cid=='raynor':
  return (*RAYNOR_UNITS,*RAYNOR_STRUCTURES)
 if cid=='mengsk':return MENGSK_UNITS + MENGSK_STRUCTURES
 if cid=='abathur':return ('Roach', *KERRIGAN_UNITS)
 if cid=='kerrigan':return KERRIGAN_UNITS
 if cid=='artanis':
  units=[n for n,item in s._item_table().items() if item.race.name.lower()=='protoss' and unit(s,n)
         and n not in s.PROTOSS_MERCENARY_ITEMS and not s._is_mercenary_unit(n,item) and not removed(n)]
  return tuple(dict.fromkeys((*units,'Observer',*PROTOSS_STRUCTURES)))
 return ()

def starting_units(commander):
 return STARTING_ARMY.get(commander['name'].lower(),(commander['unit'],))

def starting_defenses(commander):
 if commander is COMMANDERS['stukov']:return cultures.DEFENSES
 races=set(commander.get('races',(commander['race'],)))
 return tuple(n for race,items in RACIAL_DEFENSES.items() if races=={race} or race=='protoss' and race in races for n in items)

def grant_loadout(s,c,commander):
 from slay_features import award
 counts=s._logic_owned_item_counts(c)
 names=(*starting_units(commander),*starting_defenses(commander))
 if not data(s,c).get('initialized'):
  if commander is COMMANDERS['raynor']:
   # AP unlockCommandCenterScannerSweep also grants AP_OrbitalRelay.
   names+=('Scanner Sweep (Command Center)','War Pigs')
  if commander is COMMANDERS['kerrigan']:
   from slay_zerg_research import PERCEPTION
   names+=(PERCEPTION,)
 if commander is COMMANDERS['stukov']:names+=('slay_stukov_hero::unlock',)
 if c.slay_config.get('developer_all_units') is True and not data(s,c).get('initialized'):
  from slay_reward_roster import complete_roster
  names=sorted(set(names) | complete_roster(s,c))
 award(s,c,[n for n in names if not counts.get(n,0)])
 data(s,c)['loadout_version']=6 if commander is COMMANDERS['stukov'] else 5 if commander is COMMANDERS['mengsk'] else 4

def recruitment(s,c):
 from slay_balance import associated
 from slay_relic_expansion import technologies_catalog
 counts=s._logic_owned_item_counts(c)
 cid=recruitment_id(c.slay_config)
 roster=recruit_roster(s,cid)
 units=[n for n in roster if not counts.get(n,0)]
 if units:return 'unit',units
 owned=associated(s,{n for n,count in counts.items() if count>0 and (n in roster or n in starting_defenses(COMMANDERS[cid]))})
 table=s._item_table()
 eligible=[]
 for n in sorted(technologies_catalog(s)|set(BUILDING_TECH)):
  parents=(BUILDING_TECH[n],) if n in BUILDING_TECH else s._unit_specific_parent_names(n,table)
  if not facility_exclusive(s,n) and n not in roster and n not in s.RETIRED_STORE_RESEARCH and owned.intersection(parents) and track_allowed(s,c,n) and counts.get(n,0)<int(s._duplicate_owned_cap(n,table[n]) or 1):
   eligible.append(n)
 return 'technology',eligible

def data(s,c):return records(s,c).setdefault('commander',{})

@lru_cache(maxsize=1)
def unit_metadata():return json.loads((Path(__file__).parent/'slay_assets/commander_units.json').read_text('utf-8'))

def active(s,c,key):
 from slay_gear_rules import owned_relic
 return bool(definition(c)) and owned_relic(s,c,key)

def family(s,name):
 from slay_protoss_expansion import canonical_item
 name=canonical_item(name)
 item=s._item_table().get(name)
 if not item or item.race.name.lower()!='protoss':return None
 return unit_metadata()['protoss_factions'].get(name)

def faction_text(s,name):
 key=family(s,name)
 return lang(*FACTIONS[key][:2]) if key else lang('Unassigned','未归属')

def faction_description(s,name,description):
 lines=str(description).splitlines()
 while lines and lines[0].startswith(('Faction: ','所属派系：')):lines.pop(0)
 return lang('Faction: ','所属派系：')+faction_text(s,name)+'\n'+'\n'.join(lines)

def unity(s,c,mid=None):
 from slay_gear_rules import mission_snapshot
 snapshot=mission_snapshot(s,c,mid) if mid is not None else None
 if snapshot is not None and 'commander_unity' in snapshot:return dict(snapshot['commander_unity'])
 present=active(s,c,'commander_unity')
 if snapshot is not None:present=any(e['name']=='relic::commander_unity' for e in snapshot.get('sources',[]))
 counts={key:0 for key in FACTIONS}
 if present:
  from slay_balance import unit
  for name,count in s._logic_owned_item_counts(c).items():
   key=family(s,name)
   if count>0 and key and unit(s,name):counts[key]+=1
 if snapshot is not None:snapshot['commander_unity']=counts.copy()
 return counts

def unity_description(s,c,mid=None):
 counts=unity(s,c,mid)
 statnames={'aiur':lang('army maximum life and shields','全军最大生命值与护盾值'),'nerazim':lang('army attack speed','全军攻击速度'),'taldarim':lang('army damage','全军伤害'),'purifier':lang('army life armor and shield armor','全军生命护甲和护盾护甲')}
 return '\n'.join(lang(*FACTIONS[key][:2])+lang(': ', '：')+str(counts[key])+lang(' unit types; ',' 种兵种；')+statnames[key]+' +'+format(counts[key]*FACTIONS[key][3],'.10g')+('' if key=='purifier' else '%') for key in FACTIONS)

def grant_hyperion(s,c,serial):
 from slay_adventure_gear import add_gear
 if not add_gear(s,c,'potion::combat_5',raynor_reward=True):
  ledger=records(s,c).setdefault('battle_supplies',{'claimed':[],'offers':{}})
  ledger.setdefault('stored_potions',{})['commander:hyperion:'+str(serial)]='combat_5'

MANDATE_SEAL_CREDITS = 500

def apply_starting_credits(cfg):
 # Record the seal in the immutable run before the first wallet snapshot.
 if (cfg.get('game_mode') in ('adventure','expedition') and cfg.get('commander_mode')
     and cfg.get('commander_id')=='mengsk' and 'mandate_seal_bonus' not in cfg):
  cfg['starting_credits']=int(cfg['starting_credits'])+MANDATE_SEAL_CREDITS
  cfg['mandate_seal_bonus']=MANDATE_SEAL_CREDITS

def _legacy_seal(s,c,d):
 # Legacy saves booked the seal in the shared room ledger. A zero or
 # negative ledger is valid after spending and must never trigger a refund.
 if 'mandate_seal_bonus' in c.slay_config or d.get('seal_credited'):return
 rooms=s.state(c).setdefault('rooms',{})
 if d.get('initialized'):
  if 'credit_bonus' in rooms or not active(s,c,'commander_mandate_seal'):return
 rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+MANDATE_SEAL_CREDITS
 d['seal_credited']=True
 s._persist_state(c)

def initialize(s,c):
 commander=definition(c)
 if not commander or not s.state_ready(c):return
 d=data(s,c)
 if commander is COMMANDERS['raynor']:
  from slay_performance import invalidate
  bought=s.state(c).get('purchases',{})
  if bought.get(HELLBAT,0):
   if not s._logic_owned_item_counts(c).get('Hellion',0):bought['Hellion']=1
   bought.pop(HELLBAT)
   invalidate(c)
   s._persist_state(c)
 if commander is COMMANDERS['stukov']:
  from slay_performance import invalidate
  bought=s.state(c).get('purchases',{})
  if bought.get(HELLBAT,0) and not s._logic_owned_item_counts(c).get('Hellion',0):
   bought['Hellion']=bought.pop(HELLBAT)
   invalidate(c)
   s._persist_state(c)
 if commander is COMMANDERS['mengsk'] and d.get('initialized'):
  _legacy_seal(s,c,d)
  from slay_mengsk import SUPPLY_BUNKER
  # Older free rewards and developer grants used the same count as paid stock.
  # Facility purchases went directly to purchases, never to the reward history.
  if not d.get('supply_bunker_ownership_checked'):
   state=s.state(c)
   old_free=SUPPLY_BUNKER in records(s,c).get('awarded',()) or any(
    row.get('picked')==SUPPLY_BUNKER for row in state.get('rooms',{}).get('checkpoint_cards',{}).get('missions',{}).values())
   if old_free and SUPPLY_BUNKER not in d.get('facility',{}).get('sold',()):
    state.get('purchases',{}).pop(SUPPLY_BUNKER,None)
    from slay_performance import invalidate
    invalidate(c)
   d['supply_bunker_ownership_checked']=True
   s._persist_state(c)
 if d.get('initialized'):
  if commander is COMMANDERS['stukov'] and d.get('loadout_version',0)<6 or commander is COMMANDERS['mengsk'] and d.get('loadout_version',0)<5 or d.get('loadout_version',0)<3 or commander is COMMANDERS['kerrigan'] and d.get('loadout_version',0)<4:
   grant_loadout(s,c,commander);s._persist_state(c)
  if c.slay_config.get('commander_id')=='dehaka':
   __import__('slay_dehaka_genetics').initialize(s,c)
   if not active(s,c,'commander_primal_genome'):
    from slay_adventure_gear import add_gear
    if not add_gear(s,c,'relic::commander_primal_genome',allow_event=True):raise ValueError('Primal Genome could not be granted')
    s._persist_state(c)
  return
 from slay_adventure_gear import add_gear
 from slay_features import award
 from slay_battle_supplies import completed_battles
 from slay_performance import persist_batch,invalidate
 # A saved marker prevents restarting the launcher from granting the loadout twice.
 with persist_batch(s,c):
  d['id']=c.slay_config['commander_id'];d['battle_seen']=list(completed_battles(s,c));d['battle_count']=0
  if d['id']=='dehaka':
   __import__('slay_dehaka_genetics').initialize(s,c)
   grant_loadout(s,c,commander)
   if not add_gear(s,c,'relic::commander_primal_genome',allow_event=True):raise ValueError('Primal Genome could not be granted')
   d['initialized']=True
   s._persist_state(c)
   return
  if not add_gear(s,c,'relic::'+commander['relic'],allow_event=True):raise ValueError('Commander starting relic could not be granted')
  invalidate(c)
  grant_loadout(s,c,commander)
  if commander['relic']=='commander_hyperion':
   grant_hyperion(s,c,0)
  if commander['relic']=='commander_mandate_seal':
   _legacy_seal(s,c,d)
  d['initialized']=True
  s._persist_state(c)

def sync_battles(s,c):
 if getattr(c,'_slay_commander_syncing',False):return
 c._slay_commander_syncing=True
 try:_sync_battles(s,c)
 finally:c._slay_commander_syncing=False

def _sync_battles(s,c):
 if not definition(c) or not s.state_ready(c):return
 d=data(s,c)
 if not d.get('initialized'):return
 if c.slay_config.get('commander_id')=='dehaka':__import__('slay_dehaka_genetics').sync_battles(s,c)
 from slay_battle_supplies import completed_battles
 seen=d.setdefault('battle_seen',[]);changed=False
 for mid in completed_battles(s,c):
  if mid in seen:continue
  seen.append(mid);changed=True
  if active(s,c,'commander_hyperion'):
   d['battle_count']=int(d.get('battle_count',0))+1
   if d['battle_count']%5==0:grant_hyperion(s,c,d['battle_count']//5)
 if changed:s._persist_state(c)

def on_items(s,c,names):
 if not active(s,c,'commander_swarm_fury'):return
 from slay_balance import unit,related,removed
 from slay_relic_expansion import technologies_catalog
 from slay_performance import invalidate
 from slay_features import award
 d=data(s,c);seen=d.setdefault('unit_rewards',{})
 for name in names:
  hero=name==s.KERRIGAN_UNLOCK
  if not hero and (not unit(s,name) or name not in unit_metadata()['biological_units']):continue
  serial=int(s.state(c).get('purchases',{}).get(name,0))
  if serial<=int(seen.get(name,0)):continue
  # Record before granting: nested award callbacks cannot duplicate this reward.
  first=int(seen.get(name,0));seen[name]=serial
  for acquired in range(first+1,serial+1):
   invalidate(c);owned=s._logic_owned_item_counts(c);table=s._item_table()
   candidates=([n for n,item in table.items() if s._is_kerrigan_item(n,item) and not s._is_kerrigan_level_item(n,item)] if hero else technologies_catalog(s))
   pool=sorted(n for n in candidates if n in table and table[n].code is not None and not removed(n)
       and (hero or related(s,n,{name})) and owned.get(n,0)<int(s._duplicate_owned_cap(n,table[n]) or 1)
       and (c.slay_config.get('commander_id')!='kerrigan' or normal_offer(s,c,n)))
   if pool:
    pick=random.Random(f"{c.slay_config.get('run_seed')}:commander:swarm:{name}:{acquired}").choice(pool)
    award(s,c,[pick]);d.setdefault('talent_history',[]).append(dict(unit=name,serial=acquired,technology=pick))
  invalidate(c)

def track(s,name):
 if name in KERRIGAN_CONSUMABLE_ITEMS or name=='slay_potion::13':return 'Kerrigan'
 if name=='relic::commander_primal_genome':return 'Primal Evolution'
 if name.startswith(('dehaka_unit::','dehaka_module::')):return 'Primal Evolution'
 if name in __import__('slay_royal_guard').specs():return 'Imperial Army'
 if name in __import__('slay_battle_potions').MENGSK_SUPPORT_ITEMS:return 'Imperial Army'
 item=s._item_table().get(name)
 if name==s.KERRIGAN_UNLOCK or name in s.KERRIGAN_CUSTOM_ITEMS or s._is_kerrigan_item(name,item):return 'Kerrigan'
 if name==s.SPEAR_UNLOCK or name in s.SPEAR_CUSTOM_ITEMS or s._is_spear_item(name,item):return 'Spear of Adun'
 if __import__('slay_stukov').specialty(s,name):return 'Infested Terran'
 if __import__('slay_mengsk').specialty(s,name):return 'Imperial Army'
 return None

def raynor_permissions(s):
    return {merc for base,variants in s.MERCENARY_BASE_UNIT_EQUIVALENTS.items() if base in RAYNOR_UNITS for merc in variants if merc in s.TERRAN_MERCENARY_ITEMS} - {"Brynhilds", "Midnight Riders"}


@lru_cache(maxsize=4)
def facility_catalog(s, cid):
    from slay_hero_level_caps import level_items
    table = s._item_table()
    if cid == "stukov":
        from slay_stukov_hero import specs, STUKOV_HERO_UNLOCK
        return sorted((set(specs())-{STUKOV_HERO_UNLOCK}) | cultures.mercenaries() | {"potion::"+k for k in __import__("slay_stukov_heart_products").consumables()})
    if cid == "mengsk":
        from slay_mengsk import ITEMS, UNLOCK
        from slay_battle_potions import MENGSK_SUPPORT_ITEMS
        return sorted((set(ITEMS) - {UNLOCK}) | set(MENGSK_SUPPORT_ITEMS))
    if cid == "raynor":
        return sorted(set(s.MERCENARY_CUSTOM_UPGRADE_ITEMS) | {
            n for n, item in table.items() if item.code is not None and item.race.name == "TERRAN"
            and s._is_mercenary_general_upgrade(n,item)})
    if cid == "kerrigan":
        levels = level_items(s)
        return sorted(set(BROOD_WAR_MERCS) | (set(s.KERRIGAN_CUSTOM_ITEMS) - {s.KERRIGAN_PRICE_DISCOUNT}) | {
            n for n, item in table.items() if item.code is not None and s._is_kerrigan_item(n, item)
            and (n not in levels or levels[n] in (1, 2, 5))})
    if cid == "artanis":
        return sorted((set(s.SPEAR_CUSTOM_ITEMS) - {s.SPEAR_PRICE_DISCOUNT}) | {
            n for n, item in table.items() if item.code is not None and s._is_spear_item(n, item)})
    return []



def specialty_items(s,cid):
 """All authored supplies on this commander's track, independent of current stock."""
 from slay_balance import removed
 if cid in RECRUIT_INTERVAL:
  offers = facility_catalog(s,cid)
  if cid == 'mengsk':return sorted(imperial_permissions()) + offers
  if cid == 'raynor':return sorted(raynor_permissions(s)) + offers
  if cid in ('kerrigan','abathur'):return offers + list(KERRIGAN_CONSUMABLE_ITEMS)
  return offers
 commander=COMMANDERS.get(cid)
 if not commander or not commander['specialty']:return []
 if cid=='dehaka':return [row['item'] for row in __import__('slay_dehaka_genetics').catalog()['modules']]
 unlock={'Kerrigan':s.KERRIGAN_UNLOCK,'Spear of Adun':s.SPEAR_UNLOCK}.get(commander['specialty'])
 candidates=([unlock] if unlock else [])+[name for name,item in s._item_table().items() if item.code is not None]+list(s.KERRIGAN_CUSTOM_ITEMS)+list(s.SPEAR_CUSTOM_ITEMS)+list(__import__('slay_mengsk').ITEMS)+list(__import__('slay_battle_potions').MENGSK_SUPPORT_ITEMS)
 candidates+=list(__import__('slay_royal_guard').specs())
 candidates+=list(KERRIGAN_CONSUMABLE_ITEMS)
 return [name for name in dict.fromkeys(candidates) if track(s,name)==commander['specialty'] and not removed(name)]

def kerrigan_infested_exclusions(s):
 """Exclude infected armies and their own research, preserving shared research."""
 from slay_stukov import INFESTED
 from slay_stukov_heart_products import specs
 from worlds.sc2.item.item_tables import key_item_table
 table=s._item_table();rows=specs()
 units=set(INFESTED)
 for name,item in table.items():
  if name in key_item_table:continue
  row=rows.get(name,{})
  if row.get('commander')=='stukov' and row.get('kind') in ('unit','worker','building','defense'):
   units.add(name)
  elif name.startswith('Infested ') and not s._is_mercenary_unit(name,item) and not s._is_unit_specific_upgrade(name):
   units.add(name)
 # Infestors and existing common infested mercenary contracts are exceptions.
 units.discard('Infestor')
 units.difference_update([name for name in units if s._is_mercenary_unit(name,table.get(name))])
 result=set(units)
 ownership=getattr(s,'_AP_ITEM_PARENTS',None)
 for name,item in table.items():
  if name in units or name=='Infestor' or name in key_item_table:continue
  row=rows.get(name,{})
  if row.get('commander')=='stukov':
   result.add(name);continue
  # Expanded compatibility beneficiaries are not ownership prerequisites.
  # Marine/Infestor/general research must not be banned merely because it
  # also improves an infected counterpart.
  parents=set()
  if ownership is not None:
   parents.update(str(parent) for parent in ownership.child_item_to_parent_items.get(name,()))
   if not parents:
    rule=ownership.parent_present.get(getattr(item,'parent',None))
    if rule is not None:parents.update(str(parent) for parent in rule.parent_items())
  parent=s._parent_item_name(item)
  if parent in table:parents.add(parent)
  parents={parent for parent in parents if parent in table and
           s._is_specific_upgrade_parent_type(str(getattr(getattr(table[parent],'type',None),'display_name','')))}
  if parents and parents<=units:result.add(name)
 return result


@lru_cache(maxsize=16)
def forbidden_items(s,cid):
 d=COMMANDERS.get(cid,{})
 units=set(d.get('forbidden_units',()))
 result=set(d.get('forbidden_items',()))|units
 if cid in RECRUIT_INTERVAL:
  from slay_balance import unit
  keep=set(recruit_roster(s,cid))|set(STARTING_ARMY[cid])|set(starting_defenses(d))|set(BUILDING_TECH)
  if cid=="mengsk":
   keep.update(imperial_permissions())
   result.update(s.MERCENARY_CUSTOM_UPGRADE_ITEMS)
   result.update(n for n in s.MERCENARY_GENERAL_UPGRADE_ITEMS if '(Terran)' in n)
  if cid=="stukov":keep.update(cultures.ADVANCED | cultures.mercenaries() | {"slay_stukov_hero::unlock"})
  if cid=="raynor":keep.update(s.TERRAN_MERCENARY_ITEMS)
  if cid=="kerrigan":keep.update(BROOD_WAR_MERCS)
  restricted={n for n in s._item_table() if (unit(s,n) or n in s.DEFENSIVE_STRUCTURE_ITEMS) and n not in keep}
  if cid in ('kerrigan','abathur'):restricted.update(kerrigan_infested_exclusions(s)-keep)
  return tuple(sorted((restricted|result)-set(mercenary_contracts(s))))
 if cid=='mengsk':
  units.update(s.TERRAN_MERCENARY_ITEMS)
  result.update(units)
  result.update(s.MERCENARY_CUSTOM_UPGRADE_ITEMS)
  result.update(n for n in s.MERCENARY_GENERAL_UPGRADE_ITEMS if '(Terran)' in n)
 for name in s._item_table():
  if (units and name not in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS and name not in s.REDUNDANT_BASIC_STAT_UPGRADE_ITEMS
      and not s._is_general_upgrade_item(name) and not s._is_explicit_race_global_upgrade(name)
      and set(s._unit_specific_parent_names(name))&units):result.add(name)
 explicit=set(d.get('forbidden_items',()))
 return tuple(sorted(result-set(mercenary_contracts(s)),key=lambda name:(0 if name in units else 1 if name in explicit else 2,name)))

@lru_cache(maxsize=16)
def forbidden_set(s,cid):return frozenset(forbidden_items(s,cid))

def nova_reserved(s,cfg,name):
 """Reserve Nova's shop track while other Terran commanders are selected."""
 if not cfg.get('commander_mode'):return False
 commander=COMMANDERS.get(cfg.get('commander_id'),{})
 if commander.get('race')!='terran' or cfg.get('commander_id')=='nova':return False
 return name in (s.NOVA_UNLOCK,s.NOVA_BOYFRIEND) or s._is_nova_campaign_item(name,s._item_table().get(name))

def allowed_for_config(s,cfg,name):
 from slay_zerg_research import PERCEPTION
 if name==PERCEPTION:return recruitment_id(cfg)=="kerrigan"
 if cfg.get('nightmare'):
  from slay_meta_tech import EXTRA_OPTION, SHOP_CODE
  if name in (EXTRA_OPTION, SHOP_CODE):return False
 if name in ("slay_stukov_hero::level_10","slay_stukov_hero::level_70"):return False
 if name in s.RETIRED_BASIC_RESEARCH or nova_reserved(s,cfg,name):return False
 if cfg.get('game_mode') not in ('adventure','expedition') or not cfg.get('commander_mode'):return True
 d=COMMANDERS.get(cfg.get('commander_id'))
 if not d:return True
 if cfg.get('commander_id')=='dehaka' and not __import__('slay_dehaka_genetics').allowed_for_config(s,cfg,name):return False
 if cfg.get('commander_id')=='stukov' and (name in cultures.ADVANCED or name in cultures.mercenaries() or name in cultures.ZERG or name.startswith('slay_stukov_hero::')):return True
 if name in forbidden_set(s,cfg.get('commander_id')):return False
 kind=track(s,name)
 return not kind or d['specialty']==kind

def panel_skill_available(s,c,name):
 if recruitment_id(c.slay_config)=='kerrigan':
  from slay_hero_training import tree_skills
  if name in tree_skills():return False
 from slay_royal_guard import specs
 from slay_mengsk import BUNKER_ITEMS, BUNKER_UPGRADES, SUPPLY_BUNKER
 if name in BUNKER_ITEMS and recruitment_id(c.slay_config) != 'mengsk':return False
 parents=(SUPPLY_BUNKER,) if name in BUNKER_UPGRADES else specs().get(name,{}).get('requires_progression',())
 if not parents:return True
 from slay_run_options import disabled_items
 counts=s._logic_owned_item_counts(c)
 disabled=set(disabled_items(s,c))
 return all(max(counts.get(parent,0),s.purchased_count(c,parent))>0 and parent not in disabled for parent in parents)

def mercenary_contracts(s):
 return (s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS)

def track_allowed(s,c,name):
 if getattr(c,'slay_config',{}).get('nightmare') and (getattr(c,'slay_state',None) or {}).get('rooms',{}).get('unit_removal',{}).get('sacrifice')==name:return False
 return allowed_for_config(s,getattr(c,'slay_config',{}),name) and panel_skill_available(s,c,name)


def facility_exclusive(s,name):
 if name.startswith('slay_stukov_hero::') or name in cultures.ADVANCED or name in cultures.mercenaries():return True
 if name in __import__('slay_mengsk').ITEMS or name in __import__('slay_battle_potions').MENGSK_SUPPORT_ITEMS or name in imperial_permissions():return True
 item=s._item_table().get(name)
 return (name in (s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.SPEAR_UNLOCK,s.KERRIGAN_UNLOCK)
         or s._is_mercenary_unit(name,item) or name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS
         or s._is_mercenary_general_upgrade(name,item) or name in s.KERRIGAN_CUSTOM_ITEMS
         or name in s.SPEAR_CUSTOM_ITEMS or s._is_kerrigan_item(name,item) or s._is_spear_item(name,item))

def normal_offer(s,c,name):
 if definition(c) and name in mercenary_contracts(s):return False
 if raynor(c.slay_config):
  from slay_raynor_bar import BAR_RESEARCH, armory_grants
  if name in BAR_RESEARCH and name in armory_grants(s,c):return False
 return track_allowed(s,c,name) and not (recruitment_id(c.slay_config) and facility_exclusive(s,name))

TRAITS=(('life','生命值',20),('damage','伤害',2),('armor','护甲',1),
        ('energy','能量恢复',0.15),('regen','生命恢复',0.2),('speed','攻击间隔',-0.1))

# Heart of the Stukov, gf_UpdateAttributeButton. Both heroes use one point per rank.
TRAIT_CAPS = dict(life=10, damage=10, armor=4, energy=8, regen=10, speed=5)

KERRIGAN_TRAIT_CAPS = dict(TRAIT_CAPS, life=20)

def trait_caps(s,c,hero):
 if hero!='kerrigan':return TRAIT_CAPS
 if __import__('slay_overmind').level_cap(s,c,hero)==200:
  return {k:v*2 for k,v in KERRIGAN_TRAIT_CAPS.items()}
 return KERRIGAN_TRAIT_CAPS

def kerrigan_experience(s,c,hero='kerrigan'):
 from slay_hero_level_caps import owned_levels
 checked=set(getattr(c,'checked_locations',()))
 locations={loc for mid in c.mission_id_to_location_ids for loc in c.locations_for_mission_id(mid)}
 completed=checked & locations
 for key in records(s,c).get('checkpoints',{}):
  parts=key.split(':')
  if len(parts)==2 and parts[1].isdigit():completed.add(int(parts[1]))
 bonus=data(s,c).get("leviathan",{}).get("levels",0) if hero=="kerrigan" else 0
 return 1+len(completed)+owned_levels(s,c,hero)+bonus

def kerrigan_build(s,c,hero='kerrigan'):
 level=min(__import__("slay_overmind").level_cap(s,c,hero),kerrigan_experience(s,c,hero))
 points=data(s,c).get('stukov_traits' if hero=='stukov' else 'traits',{})
 allocations=[]
 caps=trait_caps(s,c,hero)
 from slay_hero_training import spent_points
 spent=spent_points(data(s,c).get('training',{}).get(hero,{}),hero)
 if hero=='kerrigan' and any(data(s,c).get('leviathan',{}).get(key) for key in ('doctrine','specialty')):
  from slay_kerrigan import doctrine_cost
  spent+=doctrine_cost(data(s,c)['leviathan'])[1]
 remaining=max(0,level-spent)
 for key,_,_ in TRAITS:
  value=min(remaining,caps[key],max(0,int(points.get(key,0))))
  allocations.append(value)
  remaining-=value
 return level,allocations,remaining

def kerrigan_packet(s,c):
 if recruitment_id(getattr(c,'slay_config',{}))!='kerrigan':return None
 level,points,_=kerrigan_build(s,c)
 return '?SlayKerriganBuild '+' '.join(str(n) for n in (level,*points))+(' 2' if trait_caps(s,c,'kerrigan')!=KERRIGAN_TRAIT_CAPS else '')

def install(s):
 if getattr(s,'_commanders_installed',False):return
 s._commanders_installed=True
 # The native items carry independent effect bits; their reward category and
 # ownership gate belong to the launcher, not to their AP network type.
 s.DEFENSIVE_STRUCTURE_ITEMS=set(s.DEFENSIVE_STRUCTURE_ITEMS)-set(BUILDING_TECH)
 original_progression=s._progression_owned
 def progression_owned(c,name):
  cid=recruitment_id(getattr(c,'slay_config',{}))
  if name in mercenary_contracts(s) and definition(c):return True
  if (cid=='kerrigan' and name==s.KERRIGAN_UNLOCK) or (cid=='artanis' and name==s.SPEAR_UNLOCK):return True
  return original_progression(c,name)
 s._progression_owned=progression_owned
 old_owned=s._owned_unlock_names
 def owned_unlocks(c,counts=None):
  result=old_owned(c,counts)
  if counts is None:counts=s._logic_owned_item_counts(c)
  return result|{base for base in BUILDING_TECH.values() if counts.get(base,0)>0}
 s._owned_unlock_names=owned_unlocks
 import slay_legendary_research as legendary
 old_parents=s._unit_specific_parent_names
 s._unit_specific_parent_names=lambda n,*a,**kw:legendary.parents(s,n) if n in legendary.ROWS else (BUILDING_TECH[n],) if n in BUILDING_TECH else old_parents(n,*a,**kw)
 old_specific=s._is_unit_specific_upgrade
 s._is_unit_specific_upgrade=lambda n,*a,**kw:n in legendary.ROWS or n in BUILDING_TECH or old_specific(n,*a,**kw)
 old_category=s.shop_category_for_item
 s.shop_category_for_item=lambda n,*a,**kw:'Terran Upgrades' if n in BUILDING_TECH else old_category(n,*a,**kw)
 old_requires=s._unit_upgrade_requires_locked_unit
 def requires(c,n,owned_unlocks=None,table=None):
  if n in BUILDING_TECH:return BUILDING_TECH[n] not in (s._owned_unlock_names(c) if owned_unlocks is None else owned_unlocks)
  return old_requires(c,n,owned_unlocks,table)
 s._unit_upgrade_requires_locked_unit=requires
 import slay_features as features,slay_initial_relics as initial,slay_gear_rules as gear_rules,slay_events as events
 import slay_expedition as expedition
 import slay_adventure_gear as equipment
 old_available=equipment.available_catalog
 def available(c,kind,*args,**kwargs):
  result=old_available(c,kind,*args,**kwargs)
  prefix=equipment.POTION if kind=='potion' else equipment.RELIC
  return {key:entry for key,entry in result.items() if track_allowed(s,c,prefix+key)}
 equipment.available_catalog=available
 old_plan=expedition.checkpoint_plan
 def checkpoint_plan(module,c):
  plan=old_plan(module,c)
  if definition(c):
   claimed=records(module,c).get('checkpoints',{})
   for key,pick in list(plan.items()):
    if key not in claimed and isinstance(pick,str) and not normal_offer(module,c,pick):
     plan[key]={'kind':'credits','amount':max(0,int(c.slay_config.get('item_credit_reward',50)))}
  return plan
 expedition.checkpoint_plan=checkpoint_plan
 old_award=features.award
 def award(module,c,names):
  from slay_mengsk import SUPPLY_BUNKER
  names=[n for n in names if n!=SUPPLY_BUNKER]
  names=[n for n in names if n in getattr(c,'slay_foreign_gift',()) or n not in forbidden_items(module,c.slay_config.get('commander_id'))] if definition(c) else list(names)
  if c.slay_config.get('commander_id')=='dehaka' and definition(c):names=[n for n in names if n in getattr(c,'slay_foreign_gift',()) or track_allowed(module,c,n)]
  old_award(module,c,names);on_items(module,c,names)
 features.award=award
 old_grant=expedition.grant
 def grant(module,c,names):
  from slay_mengsk import SUPPLY_BUNKER
  names=[n for n in names if n!=SUPPLY_BUNKER]
  if definition(c) and c.slay_config.get('commander_id')=='kerrigan':
   names=[n for n in names if n in getattr(c,'slay_foreign_gift',()) or track_allowed(module,c,n)]
  return old_grant(module,c,names)
 expedition.grant=grant
 old_purchase=s.purchase
 def purchase(c,name,**kwargs):
  if not normal_offer(s,c,name):return False,lang('Unavailable to this commander.','该军需品不属于当前指挥官。')
  result=old_purchase(c,name,**kwargs)
  if result[0]:on_items(s,c,[name]);s._persist_state(c)
  return result
 s.purchase=purchase
 old_sync=initial.sync_battles
 def sync(module,c):old_sync(module,c);sync_battles(module,c)
 initial.sync_battles=sync
 old_can=s.can_buy_shop_item
 s.can_buy_shop_item=lambda c,n,*a,**kw:normal_offer(s,c,n) and old_can(c,n,*a,**kw)
 old_eligible=s._eligible_to_buy
 s._eligible_to_buy=lambda c,n:normal_offer(s,c,n) and old_eligible(c,n)
 old_candidates=s.shop_candidates
 s.shop_candidates=lambda c,*a,**kw:[n for n in old_candidates(c,*a,**kw) if normal_offer(s,c,n)]
 old_stock=s.shop_stock
 s.shop_stock=lambda c:[n for n in old_stock(c) if normal_offer(s,c,n)]
 # Commander exclusivity filters stock without moving its original categories.
 old_sections=s.shop_sections
 def sections(c,stock=None):
  result=old_sections(c,stock)
  if not definition(c):return result
  ordinary=[]
  for section,names in result:
   kept=[name for name in names if normal_offer(s,c,name)]
   if kept:ordinary.append((section,kept))
  return ordinary
 s.shop_sections=sections
 old_rows=s.inventory_rows
 def rows(c):
  result=old_rows(c)
  if not definition(c):return result
  result=[row for row in result if row.get('canonical_name') not in mercenary_contracts(s)]
  for row in result:
   name=row.get('canonical_name','')
   if active(s,c,'commander_unity') and name in s._item_table() and s._item_table()[name].race.name.lower()=='protoss' and __import__('slay_balance').unit(s,name):
    row['faction']=faction_text(s,name);row['description']=faction_description(s,name,row.get('description',''))
   if name=='relic::commander_unity':row['description']+='\n\n'+unity_description(s,c)
   if name=='relic::commander_hyperion':row['description']+='\n'+lang('Battle progress: ','战斗进度：')+str(int(data(s,c).get('battle_count',0))%5)+'/5'
   if name=='relic::commander_infested_vodka':row['description']+='\n\n'+__import__('slay_stukov').description(s,c)
  return result
 s.inventory_rows=rows
 old_commands=gear_rules.mission_native_commands
 def commands(module,c,mid):
  result=old_commands(module,c,mid)
  if definition(c):
   counts=unity(module,c,mid)
   if any(counts.values()):result += [f'?SlayGuide {FACTIONS[key][2]} {counts[key]} *' for key in FACTIONS]
   result.append(__import__('slay_stukov').native_command(module,c,mid))
   result.append(__import__('slay_mengsk').native_command(module,c,mid))
   if recruitment_id(c.slay_config)=='kerrigan':
    result.append(__import__('slay_kerrigan').packet(module,c,mid))
  return result
 gear_rules.mission_native_commands=commands
 old_help=gear_rules.mission_help_entries
 def help_entries(module,c,mid):
  result=old_help(module,c,mid)
  if definition(c) and any(unity(module,c,mid).values()):result.append(dict(title=lang('Power of Unity','团结之力'),body=unity_description(module,c,mid)))
  if definition(c) and __import__('slay_stukov').bonuses(module,c,mid)['enabled']:result.append(dict(title=lang('Infested Vodka','被感染的伏特加'),body=__import__('slay_stukov').description(module,c,mid)))
  return result
 gear_rules.mission_help_entries=help_entries
 __import__('slay_dehaka_genetics').install(s)

def active_effects(s,c):
 """Persistent commander rows, evaluated by the event view on every open."""
 # Bounty generation reads mutations during starting gear sync. Raynor has no event rows.
 if definition(c) is COMMANDERS['raynor']:return []
 initialize(s,c)
 result=[]
 if active(s,c,'commander_unity'):
  result.append(dict(event=lang('Power of Unity','团结之力'),option=lang('Owned Protoss unit types','已拥有的星灵兵种'),source='relic',lifetime='permanent',description=unity_description(s,c)))
 if active(s,c,'commander_infested_vodka'):
  result.append(dict(event=lang('Infested Vodka','被感染的伏特加'),option=lang('Owned Terran, Zerg and Infested unit types','已拥有的人类、异虫与感染兵种'),source='relic',lifetime='permanent',description=__import__('slay_stukov').description(s,c)))
 return result
