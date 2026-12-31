from slay_performance import module_read
"""Adventure-only consumables and relics; native AP effects remain authoritative."""
import copy, random, hashlib, json
from functools import lru_cache
from pathlib import Path
from slay_expedition import enabled as adventure_enabled, records, transaction, lang, complete_room, merchant_open, grant, reward_pool, UNIT_CATEGORIES, act_titles

ASSETS = Path(__file__).with_name('slay_assets')

ACTS=(('Imperial Dominion','帝国领域'),('Fringe Sector','边缘星区'),('Protoss Lands','星灵之地'),('Dark Void','黑暗虚空'))
POTION='potion::'; RELIC='relic::'

def enabled(ctx):
    config=getattr(ctx,'slay_config',{})
    return adventure_enabled(ctx) or bool(config.get('developer_mode') or config.get('enable_potions') or config.get('enable_relics') or config.get('standard_supply') or config.get('game_mode')=='endless')

def kind_enabled(ctx,prefix):
    config=getattr(ctx,'slay_config',{})
    return adventure_enabled(ctx) or bool(config.get('developer_mode') or config.get('enable_potions' if prefix==POTION else 'enable_relics') or prefix==RELIC and (config.get('standard_supply') or config.get('game_mode')=='endless'))

def _entry_races(row):
    if 'relic_races' in row:return {str(r).casefold() for r in row.get('relic_races') or ()}
    # Imported commander consumables are installed at runtime rather than in
    # the static gear table. Their commander ID has an existing race prototype.
    if row.get('commander'):
        from slay_commanders import COMMANDERS
        commander=COMMANDERS.get(row['commander'],{})
        races=commander.get('races')
        if not races:races=(commander['race'],) if commander.get('race') else ()
        return set(races)
    return set()


def retired_slot_relic(effect):
    return effect in {'horde_mode','initial_consumable_case','military_warehouse'} or bool(gear_catalog()['relic'].get(effect,{}).get('mechanics',{}).get('potion_slots'))


def gear_race_allowed(ctx,name):
    """New equipment ownership follows enabled races; old items stay intact.

    Untagged gear is general. A multi-race item stays useful when any of
    its declared races is enabled. Even forced/event grants use this boundary.
    relic_races is the existing shared gear-catalog field for both kinds.
    """
    name=str(name)
    if not __import__('slay_battle_potions').commander_allows_potion(ctx,name):return False
    prefix,effect=split(name)
    if prefix==POTION and not gear_catalog()['potion'].get(effect,{}).get('native_consumable'):return False
    if prefix==RELIC and retired_slot_relic(effect):return False
    if prefix==RELIC and effect.startswith('nm_'):
        if not ctx.slay_config.get('nightmare'):return False
        if effect in ('nm_54','nm_65','nm_66'):
            from worlds.sc2 import slay_the_starcraft as rules
            if not getattr(ctx,'slay_state_loaded',False) or not rules.state_ready(ctx):return False
            if effect not in records(rules,ctx).get('gear',{}).get('relics',[]) and not __import__('slay_seven_pickup').eligible(rules,ctx,effect):return False
    if prefix:
        entries=[gear_catalog()['potion' if prefix==POTION else 'relic'].get(effect,{})]
    elif name.startswith('slay_potion::'):
        entries=[row for row in gear_catalog()['potion'].values() if row.get('native_consumable')==name]
    else:return True
    from slay_run_options import selected_shop_races
    selected = set(selected_shop_races(ctx))
    from slay_tactical_supplies import tactical_races
    return not entries or any(
        not _entry_races(row) or _entry_races(row) &
        (tactical_races(ctx, selected) if row.get('tactical_support') else selected)
        for row in entries
    )


def relic_race_allowed(ctx,name):
    """Compatibility for callers applying this rule only to relics."""
    return not str(name).startswith(RELIC) or gear_race_allowed(ctx,name)


def restricted_blessing_relic(ctx, effect):
    if not effect:
        return False
    row = gear_catalog()['relic'].get(effect)
    if row is None or row.get('event_only'):
        return False
    from worlds.sc2 import slay_the_starcraft as rules
    from slay_stukov_factor_policy import TRADEOFF_MUTATIONS, REMOVED_BLESSINGS
    return bool(row.get('source_boon') or any(part not in TRADEOFF_MUTATIONS and
                (part.startswith('boon_') or part in rules.BLESSING_SEVERITY or part in REMOVED_BLESSINGS)
                for part in row.get('effects',[effect])))


def available_catalog(ctx,kind,include_initial=False,include_legendary=False,ignore_races=False,include_units=False):
    """One eligibility rule for shops, drops, events and gifts, including saved offers."""
    prefix=POTION if kind=='potion' else RELIC
    if not kind_enabled(ctx,prefix):return {}
    config=ctx.slay_config
    from slay_run_options import selected_shop_races
    result=_available_catalog(kind,include_initial or config.get('game_mode') in ('adventure','endless'),include_legendary,False,
        tuple(selected_shop_races(ctx)),bool(config.get('fog_of_war',False)),__import__('slay_expedition').shop_refresh_enabled(ctx),include_units)
    active_cid=config.get('commander_id') if config.get('commander_mode') else None
    eligible={effect:row for effect,row in result.items() if not row.get("cantina") and effect not in ("military_warehouse","initial_consumable_case") and gear_race_allowed(ctx,prefix+effect)
            and (prefix!=RELIC or random_relic_allowed(effect))
            and (not row.get('commanders') or (active_cid and active_cid in row.get('commanders')))}
    if kind=='potion':eligible.pop('combat_5',None)
    return eligible

@lru_cache(maxsize=128)
def _available_catalog(kind,include_initial,include_legendary,ignore_races,races,fog,refresh,include_units):
    from slay_legendary_research import RETIRED
    return {effect:entry for effect,entry in gear_catalog()[kind].items() if kind!='relic' or effect not in RETIRED
            if not entry.get('disabled') and not entry.get('event_only') and (kind!='relic' or include_legendary or int(entry.get('quality',1))!=5)
            and (include_units or not entry.get('unit_relic'))
            and (include_initial or not entry.get('initial_only'))
            and (ignore_races or not entry.get('relic_races') or set(entry['relic_races']) & set(races))
            and (not entry.get('mechanics',{}).get('reveal_route') or fog)
            and (not entry.get('mechanics',{}).get('shop_refreshes') or refresh)}


def developer_relic_allowed(effect):
    row=gear_catalog()['relic'].get(effect)
    if row and row.get('evolved_from'):return False
    if not row or row.get('disabled') or retired_slot_relic(effect) or effect in __import__('slay_legendary_research').RETIRED:return False
    return shop_relic_allowed(effect) or bool(row.get('event_only') or row.get('initial_only') or row.get('mechanics',{}).get('commander_relic'))

def shop_relic_allowed(effect):
    row=gear_catalog()['relic'].get(effect,{})
    return random_relic_allowed(effect) and not row.get('initial_only') and not row.get('mechanics',{}).get('commander_relic')

def random_relic_allowed(effect):
    row=gear_catalog()['relic'].get(effect)
    from slay_legendary_research import RETIRED
    return bool(row and not retired_slot_relic(effect) and effect not in RETIRED and effect!='cartographer_lens' and not row.get('event_only')
                and not row.get('unit_relic') and not row.get('disabled') and not restricted_blessing_relic(None,effect))

def split(name):
    for prefix in (POTION,RELIC):
        if name.startswith(prefix): return prefix,name[len(prefix):]
    return '', ''

def gear(s,ctx):
    rec=records(s,ctx)
    if 'gear' not in rec:
        from slay_legendary_research import RETIRED
        legacy_relics=[effect for effect in s.state(ctx).get('permanent_blessings',[]) if effect not in RETIRED]
        rec['gear']={'capacity':5,'potions':[],'support':[],'relics':legacy_relics, 'pending':[], 'stock':{}, 'bought':{}}
        s._persist_state(ctx)
    from slay_progression_rules import sync_tool_rewards
    data=records(s,ctx)['gear']
    __import__('slay_legendary_research').migrate(s,ctx,data)
    rec=records(s,ctx)
    data=rec['gear']
    scroll='initial_arcane_scroll'
    obsolete={'initial_tri_race_covenant',scroll}
    initial=rec.get('initial_relics',{})
    blessings=s.state(ctx).get('permanent_blessings',[])
    ownership=data.get('relic_effect_ownership',{})
    if (obsolete.intersection(data.get('relics',())) or scroll in blessings or scroll in ownership
            or 'arcane_fees' in initial or scroll in initial.get('serials',{})):
        data['relics']=[effect for effect in data.get('relics',()) if effect not in obsolete]
        blessings[:]=[effect for effect in blessings if effect!=scroll]
        ownership.pop(scroll,None)
        initial.get('serials',{}).pop(scroll,None)
        initial.pop('arcane_fees',None)
        for mission in rec.get('gear_missions',{}).values():
            if 'sources' in mission:
                mission['sources']=[row for row in mission['sources'] if row.get('name')!=RELIC+scroll]
        s._persist_state(ctx)
        data=records(s,ctx)['gear']
    retired={effect for effect in data.get('relics',()) if retired_slot_relic(effect)}
    if retired:
        if 'horde_mode' in retired:
            contributed = ownership.pop('horde_mode', ['horde_mode'])
            mutations = s.state(ctx).get('permanent_mutations', [])
            if 'horde_mode' in contributed and 'horde_mode' in mutations:
                mutations.remove('horde_mode')
            for mission in rec.get('gear_missions', {}).values():
                if 'sources' in mission:
                    mission['sources'] = [r for r in mission['sources'] if r.get('name') != RELIC+'horde_mode']
        if 'extra_material_slots' not in data:
            data['extra_material_slots']=max(0,int(data.get('capacity',5))-material_capacity(data))
        data['relics']=[effect for effect in data['relics'] if effect not in retired]
        data['capacity']=material_capacity(data)
        s._persist_state(ctx)
        data=records(s,ctx)['gear']
    sync_tool_rewards(s,ctx,data)
    if ctx.slay_config.get('nightmare') and len(data.get('support',()))>6:
        del data['support'][6:]
        s._persist_state(ctx)
    return data

@module_read
def unit_kit(s,ctx,unit):
    from slay_features import related_tech,kit_tech_allowed
    owned=s._logic_owned_item_counts(ctx)
    return [n for n in [unit]+[n for n,_ in related_tech(ctx,unit) if kit_tech_allowed(s,n)] if not owned.get(n,0)]

def consumable_storage(data,effect):
    from slay_battle_potions import is_combat
    return ('support',6) if is_combat(effect) else ('potions',min(10,data['capacity']))

def material_capacity(data,excluded=None):
    from slay_gear_rules import mechanics
    relics=list(data['relics'])
    if excluded in relics:relics.remove(excluded)
    return max(1,min(10,5+sum(mechanics(e).get('potion_slots',0) for e in relics)+int(data.get('extra_material_slots',0))))

def consumable_room(s,ctx,effect):
    data=gear(s,ctx);key,capacity=consumable_storage(data,effect)
    return len(data[key])<capacity

def add_gear(s,ctx,name,ignore_races=False,allow_event=False,raynor_reward=False,developer_purchase=False):
    # Cached offers, event-only grants and developer purchases cannot bypass
    # the final ownership boundary even when they bypass pool filtering.
    if name.startswith(RELIC) and name[len(RELIC):] in __import__('slay_legendary_research').RETIRED:return False
    if not __import__('slay_battle_potions').commander_allows_potion(ctx,name):return False
    explicit_purchase = developer_purchase and bool(ctx.slay_config.get("developer_mode"))
    if name.startswith(RELIC+'nm_') and not ctx.slay_config.get('nightmare'):return False
    if name in (RELIC+'initial_tri_race_covenant',RELIC+'initial_consumable_case',RELIC+'military_warehouse'):return False
    if (not explicit_purchase or catalog_entry(name).get('tactical_support')) and not gear_race_allowed(ctx,name):return False
    if not explicit_purchase and not __import__('slay_commanders').track_allowed(s,ctx,name):return False
    prefix,effect=split(name); data=gear(s,ctx)
    if prefix==RELIC and catalog_entry(name).get('evolved_from'):return False
    if prefix==RELIC and not explicit_purchase and restricted_blessing_relic(ctx,effect):return False
    event_allowed=allow_event and prefix==RELIC and catalog_entry(name).get('event_only') and kind_enabled(ctx,RELIC)
    if name==POTION+"combat_5":
        if not explicit_purchase and (not raynor_reward or ctx.slay_config.get("commander_id")!="raynor"):return False
        event_allowed=True
    if explicit_purchase and prefix==RELIC and not developer_relic_allowed(effect):return False
    if not prefix or not (event_allowed or explicit_purchase) and effect not in available_catalog(ctx,'potion' if prefix==POTION else 'relic',include_initial=adventure_enabled(ctx),include_legendary=True,ignore_races=ignore_races,include_units=True):return False
    from slay_gear_rules import mechanics,owned_relic
    if not catalog_entry(name) or (not effect_parts(effect) and not mechanics(effect)) or any(e not in s.EFFECT_BANK_BITS for e in effect_parts(effect)): return False
    if prefix==POTION:
        key,capacity=consumable_storage(data,effect)
        if len(data[key])>=capacity:
            if not explicit_purchase and key=='support' and __import__('slay_relic_expansion').owned(s,ctx,'supply_manifest'):
                rooms=s.state(ctx).setdefault('rooms',{})
                rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+80
                return True
            if key=='support' and ctx.slay_config.get('nightmare'):
                return True  # Consume surplus after checking for the salvage reward.
            return False
        data[key].append(effect)
    elif prefix==RELIC:
        if owned_relic(s,ctx,effect,direct_only=explicit_purchase):return False
        if effect in ('nm_54','nm_65','nm_66') and not __import__('slay_seven_pickup').eligible(s,ctx,effect):return False
        from slay_initial_relics import consume_common,is_initial,acquired
        if not explicit_purchase and consume_common(s,ctx,effect):return True
        data['relics'].append(effect)
        data['capacity']=min(10,data['capacity']+mechanics(effect).get('potion_slots',0))
        from slay_stukov_factor_policy import TRADEOFF_MUTATIONS
        contributed=data.setdefault('relic_effect_ownership',{})[effect]=[]
        state=s.state(ctx)
        for part in effect_parts(effect):
            track=('permanent_mutations' if part in TRADEOFF_MUTATIONS else
                   'permanent_boons' if part.startswith('boon_') else 'permanent_blessings')
            values=state.setdefault(track,[])
            if part not in values:
                values.append(part)
                contributed.append(part)
        if 'boon_single_use_tools' in effect_parts(effect):
            data['single_use_tools_seen']=s.victory_count(ctx)
        __import__('slay_relic_rewards50').acquired(s,ctx,effect)
        if effect in ('nm_54','nm_65','nm_66'):__import__('slay_seven_pickup').acquired(s,ctx,effect)
        if is_initial(effect):acquired(s,ctx,effect)
        elif mechanics(effect).get('expansion_relic'):
            # Central entry also covers callers retaining the original function.
            __import__('slay_relic_expansion').acquired(s,ctx,effect)
    else:return False
    counts=records(s,ctx).setdefault('acquired',{'items':0,'units':0,'upgrades':0});counts['items']+=1
    return True

def use_potion(ctx,index):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(ctx) or not s.state_ready(ctx):return False
    data=gear(s,ctx)
    # No consumption during a selected, unfinished battle.
    path=s.chosen_path(ctx)
    if path and not ctx.is_mission_completed(path[-1]) and not (s.node(ctx,path[-1]) or {}).get('room_type'):return False
    if not 0<=index<len(data['potions']):return False
    from slay_gear_rules import mechanics,race_change_blocked
    if mechanics(data['potions'][index]).get('race_override') and race_change_blocked(s,ctx):return False
    refreshes=mechanics(data['potions'][index]).get('shop_refreshes',0)
    if refreshes:
        from slay_expedition import shop_refresh_enabled,shop_refresh_state
        if not shop_refresh_enabled(ctx):return False
        shop_refresh_state(s,ctx)
        data=gear(s,ctx)
        def instant():
            data['potions'].pop(index)
            shop_refresh_state(s,ctx)['charges']+=int(refreshes)
            return True
        ok=transaction(s,ctx,instant)
        popup=getattr(getattr(ctx,'ui',None),'slay_shop_popup',None)
        button=getattr(popup,'slay_refresh_button',None)
        if ok and button:
            count=shop_refresh_state(s,ctx)['charges']
            button.text=lang('Refresh stock · ','刷新商品 · ')+str(count)+lang(' charges',' 次')
            button.disabled=count<=0
        return ok
    parts=effect_parts(data['potions'][index])
    if data['potions'][index] in data['pending'] or parts and all(e in s.state(ctx).get('permanent_blessings',[]) for e in parts):return False
    def action():data['pending'].append(data['potions'].pop(index));return True
    return transaction(s,ctx,action)

# Stable packet bits, independent of the blessing bank shared with maps and supplies.
ECONOMY_RELIC_BITS = {
    'assembly_line': 1, 'bounty_kills': 2, 'compounding_interest': 4,
    'fuel_pipeline': 8, 'instant_workers': 16, 'investors': 32, 'logistics': 64,
    'resource_pickups': 128, 'rich_minerals': 256, 'boon_recycled_armor': 512,
}
ECONOMY_RELICS = frozenset(ECONOMY_RELIC_BITS) | {
    'industrial_reserve', 'crystal_resonance', 'expedition_manifest', 'capital_ledger',
}
ECONOMY_DESCRIPTIONS = {
    'assembly_line': ('Construction, production and research are 65% faster.', '建筑建造、单位生产和科技研发速度提高65%。'),
    'bounty_kills': ('Gain 5 minerals and 4 vespene per enemy killed.', '每击杀一个敌军，获得5晶体矿和4高能瓦斯。'),
    'compounding_interest': ('Every 30 seconds, gain 13% of your current minerals.', '每30秒获得相当于当前晶体矿储量13%的晶体矿。'),
    'fuel_pipeline': ('Gain 4 vespene per second.', '每秒获得4高能瓦斯。'),
    'instant_workers': ('Workers build instantly. Recover 25% of the mineral cost upon completion, up to 100 per structure.', '工人可瞬间完成建造。每座建筑完工时返还25%的晶体矿造价，最多返还100晶体矿。'),
    'investors': ('Start with 1300 additional minerals.', '开局额外获得1300晶体矿。'),
    'logistics': ('Your base supply cap is 330.', '基础人口上限提高至330。'),
    'resource_pickups': ('Scatter up to 65 mineral and vespene pickups at accessible locations.', '在地图可到达的位置随机散布最多65份晶体矿和高能瓦斯补给。'),
    'rich_minerals': ('Convert mineral fields to rich mineral fields. Gain 25 bonus minerals for every 100 mined.', '晶体矿脉替换为高产晶体矿脉。每采集100晶体矿额外获得25晶体矿。'),
    'boon_recycled_armor': ('Each of your fallen Terran infantry grants 13 minerals and 6 vespene.', '每名己方人类步兵阵亡时，获得13晶体矿和6高能瓦斯。'),
    'rapid_repair': ('SCVs repair at five times the normal speed.', 'SCV的维修速度提高至原来的5倍。'),
    'energy_overload': ('Your units regenerate energy at triple speed.', '己方单位的能量恢复速度提高至原来的3倍。'),
    'speedy': ('Your units move at double speed.', '己方单位的移动速度提高至原来的2倍。'),
}


def economy_text(parts):
    return {locale:'\n'.join(ECONOMY_DESCRIPTIONS[part][index] for part in parts)
            for index,locale in enumerate(('enUS','zhCN'))}


@lru_cache(maxsize=1)
def gear_catalog():
    catalog=json.loads((Path(__file__).resolve().parent/'slay_assets/adventure_gear_catalog.json').read_text('utf-8'))
    from slay_tactical_supplies import gear_entries
    catalog['potion'].update(gear_entries())
    catalog['relic'].update(__import__('slay_kerrigan_catalog').relic_entries())
    catalog['relic'].update(__import__('slay_relic_catalog50').relic_entries())
    catalog['relic'].update(__import__('slay_seven').entries())
    for key in ECONOMY_RELICS:
        entry=catalog['relic'][key]
        # Keep the shared blessing / consumable description at its original strength.
        if entry.get('authored_description'):
            entry['blessing_description']=entry['description']
        entry.update(authored_description=True,description=economy_text(entry.get('effects',[key])))
    from slay_overmind import GIFTS
    icons = {'sequence':'btn-building-zerg-evolutionchamber', 'stone':'btn-ability-zeratul-chargedcrystal-psionicwinds',
             'chaos':'btn-ability-zerg-genemutation-carapace', 'will':'btn-ability-protoss-mindcontrol',
             'core':'btn-ability-zerg-dehaka-essencecollector'}
    for key,(name,text) in GIFTS.items():
        catalog['relic']['overmind_'+key]=dict(name=dict(zhCN=name,enUS=name),
            description=dict(zhCN=text,enUS=text),effects=[],quality=5,event_only=True,initial_only=True,
            mechanics={'ancient_gift':True},icon='icons/'+icons[key]+'.png',authored_description=True)
    from slay_tassadar import GIFTS as third_gifts
    for key,(name,text,icon) in third_gifts.items():
        catalog['relic']['tassadar_'+key]=dict(name=dict(zhCN=name,enUS=name),
            description=dict(zhCN=text,enUS=text),effects=[],quality=5,event_only=True,initial_only=True,
            mechanics={'ancient_gift':True},icon='icons/'+icon+'.png',authored_description=True)
    return catalog

def effect_parts(effect):
    entry=gear_catalog().get('potion',{}).get(effect) or gear_catalog().get('relic',{}).get(effect,{})
    return entry.get('effects',[effect])

def available_effects(s):
    return sorted(set(s.BLESSING_SEVERITY)|set(gear_catalog().get('potion',{}))|set(gear_catalog().get('relic',{})))

def effect_quality(s,effect):
    from slay_gear_rules import metadata
    return metadata(effect).get('quality',sum(s.BLESSING_SEVERITY.get(e,1) for e in effect_parts(effect)))

def catalog_entry(name):
    prefix,effect=split(name)
    return gear_catalog().get('potion' if prefix==POTION else 'relic',{}).get(effect,{})

@lru_cache(maxsize=1024)
def icon_path(name):
    from slay_assets_resolver import asset_file

    authored=catalog_entry(name).get('icon')
    if authored and (resolved := asset_file(ASSETS / authored)) is not None:
        return resolved
    prefix,effect=split(name)
    report=json.loads((ASSETS/'adventure-art-sources.json').read_text('utf-8')) if (ASSETS/'adventure-art-sources.json').is_file() else []
    candidates=sorted(r['file'] for r in report if r.get('warcraft') and Path(r['file']).name.startswith('war3_btn') and (('potion' in r['file']) if prefix==POTION else any(key in r['file'] for key in ('amulet','ring','talisman'))))
    if candidates:
        if prefix==RELIC:
            key=('ringlionhead' if effect=='general' else 'spellshieldamulet' if any(t in effect for t in ('armor','shield','barrier')) else 'amuletofthewild' if any(t in effect for t in ('zerg','brood','infest')) else 'ringjadefalcon' if any(t in effect for t in ('spear','warp','protoss')) else 'ringskull' if any(t in effect for t in ('attack','damage','weapon')) else '')
            themed=next((p for p in candidates if key and key in p),None)
            if themed:return ASSETS/themed
        from worlds.sc2 import slay_the_starcraft as s
        effects=sorted(s.BLESSING_SEVERITY)
        return ASSETS/candidates[(effects.index(effect) if effect in effects else 0)%len(candidates)]
    return ASSETS/'icons/btn-progression-protoss-fenix-6-forgeresearch.png'

def title(s,name):
    names=catalog_entry(name).get('name',{})
    return lang(names.get('enUS','Uncatalogued Artifact'),names.get('zhCN','未编目的藏品'))

def effect_description(s,name):
    from slay_zhcn import tr
    prefix,effect=split(name)
    entry=catalog_entry(name)
    if prefix == POTION and entry.get('native_consumable'):
        text = entry['combat_description']
        return lang(text['enUS'], text['zhCN'])
    if entry.get('authored_description') or entry.get('initial_only') or entry.get('mechanics',{}).get('aiur_launcher') or entry.get('mechanics',{}).get('dragoon_battle_glory') or entry.get('mechanics',{}).get('death_whirlwind'):
        text=entry.get('description',{})
        return lang(text.get('enUS',''),text.get('zhCN',''))
    effect_text='\n'.join(tr(s.EFFECT_DESCRIPTIONS.get(e,'')) for e in effect_parts(effect))
    from slay_gear_rules import rule_text
    local_rule=rule_text(effect)
    return '\n'.join(dict.fromkeys(t for t in (effect_text,local_rule) if t))

def description(s,name):
    from slay_item_quality import quality_line
    prefix,effect=split(name);entry=catalog_entry(name)
    effect_text=effect_description(s,name)
    rule='' if entry.get('initial_only') else lang('Consume on the route: applies to the next compatible battle only.','在航线中使用：仅在下一场兼容的战斗中生效。') if prefix==POTION else lang('Permanent blessing for the remainder of this run.','获得后，在本次旅程中永久生效。')
    if entry.get('mechanics',{}).get('shop_refreshes'):rule=lang('Use immediately. Charges expire when this act is completed.','使用后立即生效，完成当前星区时刷新次数清零。')
    metadata=[quality_line(s,name)]
    if entry.get('relic_races'):
        names={'terran':lang('Terran','人类'),'zerg':lang('Zerg','异虫'),'protoss':lang('Protoss','星灵')}
        metadata.append(lang('Race relic: ','种族遗物：')+' / '.join(names[r] for r in entry['relic_races']))
    if entry.get('commanders'):
        cnames={'raynor':lang('Raynor','雷诺'),'kerrigan':lang('Kerrigan','凯瑞甘'),'artanis':lang('Artanis','阿塔尼斯'),'stukov':lang('Stukov','斯托科夫'),'mengsk':lang('Mengsk','蒙斯克'),'dehaka':lang('Dehaka','德哈卡')}
        metadata.append(lang('Commander relic: ','指挥官专属：')+' / '.join(cnames.get(c,c) for c in entry['commanders']))
    return '\n\n'.join(t for t in (effect_text,rule,'\n'.join(metadata)) if t)

def gear_price(s,name,ctx=None):
    entry=catalog_entry(name);q=max(1,min(5,int(entry.get('quality',effect_quality(s,split(name)[1])))))
    base=(125,175,200,225,250)[q-1] if split(name)[0]==POTION else 1000 if entry.get('unit_relic') else (750,1000,1250,1500,2000)[q-1]
    return max(1,(base+1)//2) if ctx is not None and s.is_shop_sale_item(ctx,name) else base

def stock(s,ctx):
    data=gear(s,ctx)
    if not __import__('slay_adventure_shop').prepare_reward_stock(s,ctx):
        visible=[n for n in data['stock'].get('relics',[]) if shop_relic_allowed(n.removeprefix(RELIC)) and gear_race_allowed(ctx,n)]
        return dict(data['stock'],potions=[n for n in data['stock'].get('potions',[]) if n!=POTION+'combat_5' and gear_race_allowed(ctx,n)],relics=visible)
    st=s.state(ctx);chosen=st.get('chosen',[])
    token=f"{s.victory_count(ctx)}:{st.get('shop_reroll_nonce',0)}:{chosen[-1] if chosen else 0}"
    effects = None
    nightmare = bool(ctx.slay_config.get('nightmare'))
    if nightmare: token += ':fortune-v1'
    from slay_gear_rules import owned_relic
    token+=f":{ctx.slay_config.get('enable_shop_refresh',True)}:{bool(ctx.slay_config.get('fog_of_war'))}:{kind_enabled(ctx,POTION)}:{kind_enabled(ctx,RELIC)}"
    if data['stock'].get('token')!=token or data['stock'].get('version')!=16:
        rng=random.Random(f"{ctx.slay_config.get('run_seed')}:gear:{token}")
        effects=sorted(e for e in available_catalog(ctx,'potion') if e!='combat_5')
        relics=[e for e in available_catalog(ctx,'relic',include_legendary=False,include_units=True) if not owned_relic(s,ctx,e) and not catalog_entry(RELIC+e).get('initial_only')]
        # The Black Market Pass adds one relic without expanding support slots.
        from slay_battle_potions import is_combat
        from slay_battle_potions import MENGSK_SUPPORT_ITEMS
        materials=[e for e in effects if not is_combat(e)]
        support=[e for e in effects if is_combat(e) and POTION+e not in MENGSK_SUPPORT_ITEMS]
        extra=__import__('slay_adventure_shop').expansion(s,ctx)
        pass_slot=__import__('slay_relic_expansion').owned(s,ctx,'spire_11')
        data['stock']={'token':token,'version':16,'potions':[POTION+e for e in rng.sample(materials,min(4+extra,len(materials)))+rng.sample(support,min((6 if nightmare else 4)+extra,len(support)))],
                       'relics':[RELIC+e for e in __import__('slay_relic_rewards').weighted_relics(rng,relics,(4 if nightmare else 2)+extra+int(pass_slot))]}
        if pass_slot:data['stock']['pass_slot']=True
        s._persist_state(ctx)
    old=data['stock'].get('relics',[])
    kept=[n for n in old if shop_relic_allowed(n.removeprefix(RELIC)) and gear_race_allowed(ctx,n)]
    if len(kept)!=len(old):
        from slay_gear_rules import owned_relic
        from slay_relic_rewards import weighted_relics
        pool=[e for e,r in available_catalog(ctx,'relic',include_units=True).items()
              if not r.get('initial_only') and RELIC+e not in kept and not owned_relic(s,ctx,e)]
        rng=random.Random(f"{ctx.slay_config.get('run_seed')}:relic-policy:{token}")
        data['stock']['relics']=kept+[RELIC+e for e in weighted_relics(rng,pool,len(old)-len(kept))]
        s._persist_state(ctx)
    result=dict(data['stock'])
    if not kind_enabled(ctx,POTION):result['potions']=[]
    if not kind_enabled(ctx,RELIC):result['relics']=[]
    if ctx.slay_config.get('unlock_all'):
        if kind_enabled(ctx,POTION):
            if effects is None:
                effects=sorted(e for e in available_catalog(ctx,'potion') if e!='combat_5')
            result['potions']=[POTION+e for e in effects]
        result['relics']=[RELIC+e for e in available_catalog(ctx,'relic',include_legendary=False,include_units=True) if not owned_relic(s,ctx,e) and not catalog_entry(RELIC+e).get('initial_only')]
    # Revalidate cached offers as well as newly rolled pools. This changes the
    # view only; owned gear and the saved stock's random seed remain untouched.
    for kind in ('potions','relics'):
        result[kind]=[name for name in result.get(kind,[]) if name!=POTION+'combat_5' and gear_race_allowed(ctx,name)]
    return result

@module_read
def gift_options(s,ctx,mid):
    from slay_initial_relics import first_gift,gift_options as initial_options
    act=(s.node(ctx,mid) or {}).get('act')
    if act==4 and not gift_choice_items(s,ctx,mid):
        return [dict(id='ouros_finale',title='全力以赴吧')]
    if act==3 and not gift_choice_items(s,ctx,mid):
        from slay_tassadar import options
        return options(s,ctx,mid)
    if act==2 and not gift_choice_items(s,ctx,mid):
        from slay_overmind import options
        return options(s,ctx,mid)
    if first_gift(s,ctx,mid):return initial_options(s,ctx,mid)
    saved=records(s,ctx).setdefault('gear_gifts',{})
    if str(mid) not in saved:
        rng=random.Random(f"{ctx.slay_config.get('run_seed')}:unit-kit:{mid}")
        pool=reward_pool(s,ctx)
        units=[n for n in pool if s.shop_category_for_item(n,ctx) in UNIT_CATEGORIES]
        unit=rng.choice(units) if units else None
        from slay_gear_rules import owned_relic
        effects=[e for e in available_catalog(ctx,'relic') if random_relic_allowed(e) and not owned_relic(s,ctx,e)]
        strong=[e for e in effects if effect_quality(s,e)>=3] or effects
        relic=rng.choice(strong) if strong else None
        saved[str(mid)]=[
            dict(id='units',title=lang('Complete unit technology package','单位及全部科技礼包'),items=unit_kit(s,ctx,unit) if unit else []),
            dict(id='potions',title=lang('+2 supply slots (up to 10) and two random consumables','物资栏位上限+2（最多10格），获得两份随机消耗品')),
            dict(id='relic',title=title(s,RELIC+relic) if relic else lang('Relics exhausted','遗物已全部获得'),relic=relic),
            dict(id='choice',title=lang('Choose any three units or technologies','任选三个可用单位或科技'))]
        s._persist_state(ctx)
    for option in saved[str(mid)]:
        if option.get('relic') and (not random_relic_allowed(option['relic']) or restricted_blessing_relic(ctx,option['relic'])):
            from slay_relic_rewards import pool
            candidates=pool(s,ctx)
            rng=random.Random(f"{ctx.slay_config.get('run_seed')}:gift-relic:{mid}")
            pick=rng.choice(candidates) if candidates else None
            option.update(relic=pick,title=title(s,RELIC+pick) if pick else lang('Relics exhausted','遗物已全部获得'))
            s._persist_state(ctx)
        if option.get('items'):
            from slay_features import kit_tech_allowed
            option['items']=[n for n in option['items'] if kit_tech_allowed(s,n)]
        if option['id']=='choice':option['title']=lang('Choose any three units or technologies','任选三个可用单位或科技')
        if option['id']=='potions':option['title']=lang('+2 supply slots (up to 10) and two random consumables','物资栏位上限+2（最多10格），获得两份随机消耗品')
    return saved[str(mid)]

def gift_choice_items(s,ctx,mid):
    return records(s,ctx).get('gift_choice_items',{}).get(str(mid),[])

def claim_gift_choice(ctx,mid,name):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(ctx) or not s.can_launch(ctx,mid) or (s.node(ctx,mid) or {}).get('room_type')!='gift':return False
    if __import__('slay_initial_relics').first_gift(s,ctx,mid) or ((s.node(ctx,mid) or {}).get('act') in (2,3,4) and not gift_choice_items(s,ctx,mid)):return False
    selected=gift_choice_items(s,ctx,mid)
    if len(selected)>=3 or name in selected or name not in reward_pool(s,ctx):return False
    def action():
        selected=records(s,ctx).setdefault('gift_choice_items',{}).setdefault(str(mid),[])
        grant(s,ctx,[name]);selected.append(name)
        records(s,ctx).setdefault('gift_choices',{})[str(mid)]='choice'
        if len(selected)==3 or not reward_pool(s,ctx):complete_room(s,ctx,mid)
        return True
    return transaction(s,ctx,action)

def claim_gift(ctx,mid,ident):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(ctx) or not s.can_launch(ctx,mid):return False
    if (s.node(ctx,mid) or {}).get("room_type")!="gift" or gift_choice_items(s,ctx,mid):return False
    option=next((o for o in gift_options(s,ctx,mid) if o['id']==ident),None)
    if option is None or ident=='choice':return False
    def action():
        if option['id'].startswith(('overmind_', 'tassadar_')):
            if not add_gear(s,ctx,RELIC+ident,allow_event=True):return False
            if ident in gear(s,ctx)['relics']:
                __import__('slay_tassadar' if ident.startswith('tassadar_') else 'slay_overmind').acquired(s,ctx,ident,mid)
            __import__('slay_initial_relics').record_gift(s,ctx,mid,gift_options(s,ctx,mid),ident)
        elif option.get('initial'):
            if not add_gear(s,ctx,RELIC+option['relic']):return False
            __import__('slay_initial_relics').record_gift(s,ctx,mid,gift_options(s,ctx,mid),ident)
        elif ident=='units':
            if not option['items']:return False
            grant(s,ctx,option['items'])
        elif ident=='potions':
            data=gear(s,ctx);data['extra_material_slots']=int(data.get('extra_material_slots',0))+2
            data['capacity']=min(10,data['capacity']+2)
            rng=random.Random(f"{ctx.slay_config.get('run_seed')}:gift-potions:{mid}")
            pool=sorted(available_catalog(ctx,'potion'))
            for e in rng.sample(pool,min(2,len(pool))):
                if not add_gear(s,ctx,POTION+e):gear(s,ctx).setdefault('inventory_overflow',[]).append(e)
        elif ident=='relic':
            if not option['relic'] or not add_gear(s,ctx,RELIC+option['relic']):return False
        records(s,ctx).setdefault('gift_choices',{})[str(mid)]=ident
        complete_room(s,ctx,mid);return True
    return transaction(s,ctx,action)

def _purchase_gear(s,ctx,name,price):
    # Pickups that use the available balance (Tin Cashbox) must see the
    # amount left after payment. A rejected purchase costs nothing.
    s.state(ctx)['spent']+=price
    if not add_gear(s,ctx,name):
        s.state(ctx)['spent']-=price
        return False
    data=gear(s,ctx)
    data['bought'][name]=data['bought'].get(name,0)+1
    data['stock'].setdefault('sold', []).append(name)
    return True

def install(s):
    if getattr(s,'_adventure_gear_installed',False):return
    s._adventure_gear_installed=True
    import slay_expedition as ex
    ex.gift_options=gift_options;ex.claim_gift=claim_gift
    old_stock=s.shop_stock
    def shop_stock(ctx):
        result=old_stock(ctx)
        return result
    s.shop_stock=shop_stock
    old_sections=s.shop_sections
    def sections(ctx,items=None):
        result=old_sections(ctx,items)
        by={cat:list(names) for cat,names in result}
        by.pop('Blessings',None)
        if adventure_enabled(ctx):by.pop('Boons',None)
        elif 'Boons' in by:
            by['Boons']=[n for n in by['Boons'] if s._parse_boon(n)[0] in ('reroll_shop','shop_expansion','reroll')]
        if not enabled(ctx):return [(cat,names) for cat,names in by.items() if names]
        # Native temporary/permanent blessing products are replaced by the gear sections.
        offers=stock(s,ctx)
        from slay_battle_potions import is_combat
        by[lang('Relics','遗物')]=offers['relics']
        by[lang('Consumables · Supplies','消耗品 · 物资')]=[n for n in offers['potions'] if not is_combat(split(n)[1])]
        by[lang('Consumables · Support','消耗品 · 支援')]=[n for n in offers['potions'] if is_combat(split(n)[1])]
        return [(cat,names) for cat,names in by.items() if names]
    s.shop_sections=sections
    old_price,old_title,old_desc,old_icon=s.price_for_item,s.shop_entry_display_name,s.shop_entry_description,s.shop_entry_icon
    s.price_for_item=lambda n,ctx=None,**kw: gear_price(s,n,ctx) if split(n)[0] else old_price(n,ctx,**kw)
    s.shop_entry_display_name=lambda n:title(s,n) if split(n)[0] else old_title(n)
    s.shop_entry_description=lambda n:description(s,n) if split(n)[0] else old_desc(n)
    s.shop_entry_icon=lambda n:str(icon_path(n)) if split(n)[0] else old_icon(n)
    # Gear IDs are local products, absent from AP's native item table. The
    # final renderer delegates to can_buy_shop_item, so all three entry points
    # must share their actual stock, ownership and consumable capacity gates.
    old_can=s.can_buy_shop_item
    def can(ctx,name,*args,**kwargs):
        prefix,effect=split(name)
        if not prefix:return old_can(ctx,name,*args,**kwargs)
        if not s.enabled(ctx) or not s.state_ready(ctx) or not kind_enabled(ctx,prefix):return False
        from slay_adventure_shop import remaining_for_item,rewards_pending
        if rewards_pending(s,ctx) or remaining_for_item(s,ctx,name)<=0:return False
        if adventure_enabled(ctx) and not merchant_open(s,ctx):return False
        if name.startswith(RELIC) and name[len(RELIC):] in __import__('slay_legendary_research').RETIRED:return False
        if name in (RELIC+'initial_tri_race_covenant',RELIC+'initial_consumable_case',RELIC+'military_warehouse') or not gear_race_allowed(ctx,name):return False
        kind='potion' if prefix==POTION else 'relic'
        if effect not in available_catalog(ctx,kind,include_units=True):return False
        offers=stock(s,ctx)
        if name not in offers['potions']+offers['relics']:return False
        if name in offers.get('sold', ()):return False
        from slay_gear_rules import owned_relic
        return consumable_room(s,ctx,effect) if prefix==POTION else not owned_relic(s,ctx,effect)
    s.can_buy_shop_item=can
    old_render=s.shop_render_states
    def render(ctx,names,**kw):
        result=old_render(ctx,[n for n in names if not split(n)[0]],**kw)
        if not enabled(ctx):return result
        data=gear(s,ctx)
        for name in names:
            prefix,effect=split(name)
            if prefix:
                from slay_gear_rules import owned_relic
                eligible=s.can_buy_shop_item(ctx,name)
                result[name]=(data['bought'].get(name,0),eligible,s.price_for_item(name,ctx))
        return result
    s.shop_render_states=render
    old_purchase=s.purchase
    def purchase(ctx,name,**kw):
        if not enabled(ctx):return old_purchase(ctx,name,**kw)
        prefix,effect=split(name)
        if not prefix:return old_purchase(ctx,name,**kw)
        if not s.can_buy_shop_item(ctx,name):return False,lang('Unavailable','当前无法购买')
        price=s.price_for_item(name,ctx)
        floor=__import__('slay_mengsk_statecraft').credit_floor(s,ctx)
        if s.credits(ctx)-price<floor:return False,lang('Insufficient credits','军费不足')
        ok=transaction(s,ctx,lambda: _purchase_gear(s,ctx,name,price))
        return ok,lang('Purchased','已购买') if ok else lang('No free slot or already owned','消耗品栏已满或已拥有该遗物')
    s.purchase=purchase
    old_commit=s.commit_mission
    def commit(ctx,mid):
        if not enabled(ctx) or (s.node(ctx,mid) or {}).get('room_type'):return old_commit(ctx,mid)
        from slay_gear_rules import mission_snapshot
        if mission_snapshot(s,ctx,mid) is not None:return old_commit(ctx,mid)
        data=gear(s,ctx)
        existing=set((s.node(ctx,mid) or {}).get('blessings',[]))|set(s.state(ctx).get('permanent_blessings',[]))
        allowed=[e for e in data['pending'] if any(p not in existing for p in effect_parts(e)) and all(s._blessing_allowed_for_mission(ctx,mid,p) for p in effect_parts(e))]
        # Leave incompatible potions queued; never silently discard them.
        before=copy.deepcopy(s.state(ctx))
        if not old_commit(ctx,mid):return False
        try:
            data=gear(s,ctx)
            assigned=s.state(ctx).setdefault('temporary_blessings',{}).setdefault(str(mid),[])
            assigned.extend(p for e in allowed for p in effect_parts(e) if p not in assigned and p not in existing)
            data['pending']=[e for e in data['pending'] if e not in allowed]
            s._persist_state(ctx)
        except Exception:ctx.slay_state=before;raise
        return True
    s.commit_mission=commit
    old_sellable,old_sell=ex.sellable,ex.sell
    def sellable(s,ctx):
        names=old_sellable(s,ctx)
        return [n for n in names if not split(n)[0]]
    def sell(ctx,name):
        if not split(name)[0]:return old_sell(ctx,name)
        return False
    ex.sellable,ex.sell=sellable,sell
    # More complete unit kits, still at most two rolling bundles per shop cycle.
    from slay_features import BUNDLES,kit_tech_allowed
    from worlds.sc2.item.item_parents import parent_item_to_children
    for unit in ('Marauder','Reaper','Firebat','Goliath','Thor','Viking','Banshee','Battlecruiser','Zergling','Hydralisk','Mutalisk','Ultralisk','Zealot','Immortal','Colossus','Carrier','Void Ray','Ghost','Spectre','Cyclone','Liberator','Medivac','Science Vessel','Raven','Swarm Host','Lurker','Swarm Queen','Viper','Corruptor','Brood Lord','Tempest','Oracle','Disruptor','Adept','Phoenix','Dark Templar','High Templar'):
        if unit in s._item_table():
            tech=tuple(sorted(n for n in parent_item_to_children.get(unit,()) if n in s._item_table() and s._item_table()[n].code is not None and kit_tech_allowed(s,n)))
            if tech:BUNDLES['full_'+unit.lower().replace(' ','_')]=(unit+' '+lang('Complete Technology Kit','全科技礼包'),unit,tech)
    for key,(name,unit,tech) in list(BUNDLES.items()):
        BUNDLES[key]=(name,unit,tuple(n for n in tech if kit_tech_allowed(s,n)))
    from slay_gear_rules import install as install_rules
    install_rules(s)
    __import__('slay_initial_relics').install(s)

def future_acts_visible(ctx):
    config=getattr(ctx,'slay_config',{}) or {}
    from worlds.sc2 import slay_the_starcraft as s
    return config.get('game_mode')=='expedition' and (__import__('slay_tassadar').has(s,ctx,'vision') or
        bool(config.get('show_future_acts',False)) and not config.get('fog_of_war',False))

def act_page(manager,s):
    from slay_expedition import shop_refresh_state
    shop_refresh_state(s,manager.ctx)
    frontier=s.current_frontier(manager.ctx)
    active=(s.node(manager.ctx,frontier[0]) or {}).get('act',4) if frontier else 4
    previous=getattr(manager,'slay_active_act',None)
    if previous!=active:manager.slay_view_act=active;manager.slay_chart_buttons=()
    manager.slay_active_act=active
    page=getattr(manager,'slay_view_act',active) or active
    if page>active and not future_acts_visible(manager.ctx):
        page=active;manager.slay_view_act=active
    return page

def attach_route_hud(manager,s):
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.anchorlayout import AnchorLayout
    from kivy.uix.button import Button
    from kivy.metrics import dp
    from slay_command_ui import control,label
    from slay_room_ui import slot,gear_details,gear_collection
    from slay_theme import panel
    from kivymd.uix.tooltip import MDTooltip
    from worlds.sc2.client_gui import HoverableButton
    from kvui import ServerToolTip
    class GearButton(HoverableButton,MDTooltip):
        def __init__(self,name,**kw):
            super().__init__(**kw)
            self._tooltip=ServerToolTip(text=title(s,name)+'\n'+description(s,name),markup=True,pos_hint={})
        def on_enter(self):self.display_tooltip()
        def on_leave(self):self.remove_tooltip()
    strip=getattr(manager,'slay_gear_strip',None)
    if strip is None:
        strip=BoxLayout(size_hint_y=None,height=dp(96),spacing=dp(6),padding=(dp(8),0),orientation='vertical')
        manager.slay_mission_tab.content.add_widget(strip,index=1);manager.slay_gear_strip=strip
    from slay_initial_relics import sync_battles,relic_counter
    if adventure_enabled(manager.ctx):sync_battles(s,manager.ctx)
    data=gear(s,manager.ctx)
    from slay_battle_supplies import stored,open_stored
    unclaimed=len(stored(s,manager.ctx))
    adventure=adventure_enabled(manager.ctx)
    support_view=getattr(manager,'slay_consumable_view','potions')=='support'
    values=data['support'] if support_view else data['potions'];capacity=6 if support_view else data['capacity']
    signature=(support_view,tuple(data['support']))+ (manager.ctx.slay_config.get('run_id'),getattr(manager,'slay_active_act',None),getattr(manager,'slay_view_act',None),data['capacity'],tuple(data['potions']),tuple(data['relics']),tuple(data['pending']),unclaimed,adventure,future_acts_visible(manager.ctx))
    signature+=tuple(relic_counter(s,manager.ctx,effect) for effect in data['relics'])
    strip.height=dp(96 if adventure else 62);strip.opacity=1;strip.disabled=False
    if getattr(manager,'slay_gear_signature',None)==signature and strip.children:return
    manager.slay_gear_signature=signature;strip.clear_widgets()
    pages=BoxLayout(size_hint_y=None,height=dp(30),spacing=dp(6))
    if adventure:strip.add_widget(pages)
    for i,(en,zh) in (enumerate(act_titles(manager.ctx.slay_config, ACTS),1) if adventure else []):
        def page(_,number=i):
            manager.slay_view_act=number;manager.slay_chart_buttons=();manager.first_check=True;__import__('slay_command_ui').refresh_route(manager)
        b=control(lang(en,zh),page);b.disabled=i>manager.slay_active_act and not future_acts_visible(manager.ctx);b.slay_active=i==manager.slay_view_act;b._slay_button_paint();pages.add_widget(b)
    row=BoxLayout(spacing=dp(10));strip.add_widget(row)
    potions=BoxLayout(spacing=dp(6),padding=(dp(8),dp(4)),size_hint_x=.60);panel(potions)
    potions.add_widget(label((lang('Support','支援') if support_view else lang('Supplies','物资'))+'\n'+str(len(values))+'/'+str(capacity),font_size=dp(11),size_hint_x=None,width=dp(52),halign='left'))
    scroll=ScrollView(do_scroll_y=False,bar_width=dp(2));potions.add_widget(scroll)
    bank=BoxLayout(size_hint=(None,None),spacing=dp(5));bank.bind(minimum_width=bank.setter('width'));scroll.add_widget(bank)
    scroll.bind(height=lambda w,h,bank=bank:setattr(bank,'height',h));bank.height=scroll.height
    for i in range(capacity):
        n=POTION+values[i] if i<len(values) else None
        b=GearButton(n,size_hint=(None,None),size=(dp(44),dp(44)),text='') if n else Button(size_hint=(None,None),size=(dp(44),dp(44)),text='',disabled=True)
        slot(b,icon_path(n) if n else None,index=i+1,empty=n is None)
        if n:b.bind(on_release=lambda _,name=n,index=i:gear_details(manager,name,index))
        anchor=AnchorLayout(size_hint_x=None,width=dp(44),anchor_y='center');anchor.add_widget(b);bank.add_widget(anchor)
    def toggle_view(*_):
        manager.slay_consumable_view='potions' if support_view else 'support';manager.slay_gear_signature=None
        attach_route_hud(manager,s)
    toggle=control(lang('Supplies / Support','物资 / 支援'),toggle_view,size_hint_x=None,width=dp(94))
    ready=control(lang('Ready','已准备')+' '+str(len(data['pending'])),lambda _:gear_collection(manager,'pending'),size_hint_x=None,width=dp(76));potions.add_widget(ready);potions.add_widget(toggle);row.add_widget(potions)
    if unclaimed:
        potions.add_widget(control(lang('Unclaimed ','待领取 ')+str(unclaimed),lambda _:open_stored(manager),size_hint_x=None,width=dp(76)))
    relics=BoxLayout(spacing=dp(6),padding=(dp(8),dp(4)),size_hint_x=.40);panel(relics)
    relics.add_widget(label(lang('RELICS','遗物')+'\n'+str(len(data['relics'])),font_size=dp(11),size_hint_x=None,width=dp(45),halign='left'))
    scroll=ScrollView(do_scroll_y=False,bar_width=dp(2));relics.add_widget(scroll)
    bank=BoxLayout(size_hint=(None,None),spacing=dp(5));bank.bind(minimum_width=bank.setter('width'));scroll.add_widget(bank)
    scroll.bind(height=lambda w,h,bank=bank:setattr(bank,'height',h));bank.height=scroll.height
    for effect in data['relics']:
        n=RELIC+effect;b=GearButton(n,size_hint=(None,None),size=(dp(44),dp(44)),text='');slot(b,icon_path(n),relic=True,counter=relic_counter(s,manager.ctx,effect))
        b.bind(on_release=lambda _,name=n:gear_details(manager,name));anchor=AnchorLayout(size_hint_x=None,width=dp(44),anchor_y='center');anchor.add_widget(b);bank.add_widget(anchor)
    if not data['relics']:bank.add_widget(label(lang('No relics yet','尚未获得'),font_size=dp(11),size_hint_x=None,width=dp(90)))
    relics.add_widget(control(lang('All','全部'),lambda _:gear_collection(manager,'relics'),size_hint_x=None,width=dp(44)));row.add_widget(relics)


def supply_offers(s,ctx,mid,preview=False):
    from slay_relic_rewards import choose,cache_credits
    if not preview:cache_credits(s,ctx,mid)
    rec=records(s,ctx);saved=rec.setdefault('supply',{}).setdefault(str(mid),{'rerolls':0})
    offers=choose(s,ctx,f"supply:{mid}:{saved['rerolls']}",exclude=saved.get("previous_offers",[]))
    current=records(s,ctx)['supply'][str(mid)]
    current['offers']=offers
    return current

def reroll_supply(ctx,mid):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(ctx) or not s.can_launch(ctx,mid):return False
    saved=supply_offers(s,ctx,mid)
    if saved['rerolls']>=1:return False
    def action():
        current=records(s,ctx)['supply'][str(mid)]
        current['previous_offers']=saved['offers'];current['rerolls']+=1;current.pop('offers',None)
        return True
    return transaction(s,ctx,action)

def open_supply(manager,mid,any_choice=False):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_command_ui import label,control,texture,local_icon
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.image import Image
    from kivy.uix.popup import Popup
    from kivy.metrics import dp
    if not s.can_launch(manager.ctx,mid):return
    if getattr(getattr(manager,'slay_treasure_popup',None),'_is_open',False):return
    saved=supply_offers(s,manager.ctx,mid) if not any_choice else None
    offers=reward_pool(s,manager.ctx) if any_choice else saved['offers']
    root=BoxLayout(orientation='vertical',padding=dp(18),spacing=dp(10))
    from slay_theme import panel
    panel(root,border=False)
    from slay_room_ui import heading,choices,reward_card,room_icon
    heading(root,'gift' if any_choice else 'chest',subtitle=lang('Choose three different units or technologies · Progress is saved','任选三个不同的单位或科技 · 自动保存领取进度') if any_choice else lang('Choose one of three non-Legendary relics · One reroll','非传说遗物三选一 · 可重抽一次'))
    progress=label('',size_hint_y=None,height=dp(26),halign='left') if any_choice else None
    if progress:root.add_widget(progress)
    from kivy.uix.textinput import TextInput
    search=None
    if any_choice:
        search=TextInput(multiline=False,hint_text=lang('Find a unit or technology…','搜索单位或科技…'),size_hint_y=None,height=dp(34))
        from slay_theme import palette
        search.background_normal=search.background_active='';search.background_color=palette()['base'];search.foreground_color=palette()['text'];search.cursor_color=palette()['accent']
        root.add_widget(search)
    cards=choices(root,minimum=280,height=180 if any_choice else 310)
    pop=Popup(title=lang('Initial Gift' if any_choice else 'Supply Cache','初始馈赠' if any_choice else '军需补给点'),content=root,size_hint=(.94,.8),auto_dismiss=False)
    def choose(name):
        if not s.can_launch(manager.ctx,mid) or (name not in offers and (offers or name is not None)):return
        if not any_choice and not adventure_enabled(manager.ctx):
            from slay_features import claim_chest
            if claim_chest(manager.ctx,mid,name):
                pop.dismiss();manager.slay_chart_buttons=();manager.first_check=True;__import__('slay_command_ui').refresh_route(manager)
            return
        if any_choice:
            if not claim_gift_choice(manager.ctx,mid,name):return
            offers[:]=reward_pool(s,manager.ctx)
            if len(gift_choice_items(s,manager.ctx,mid))<3 and s.can_launch(manager.ctx,mid):render();return
            pop.dismiss();manager.slay_chart_buttons=();manager.first_check=True;__import__('slay_command_ui').refresh_route(manager);return
        def action():
            if name is None:pass
            elif split(name)[0]:
                if not add_gear(s,manager.ctx,name):return False
            else:grant(s,manager.ctx,[name])
            complete_room(s,manager.ctx,mid);return True
        if transaction(s,manager.ctx,action):
            pop.dismiss();manager.slay_chart_buttons=();manager.first_check=True;__import__('slay_command_ui').refresh_route(manager)
    page=[0];page_size=12
    navigation=BoxLayout(size_hint_y=None,height=dp(34),spacing=dp(10)) if any_choice else None
    if navigation:
        previous=control(lang('Previous','上一页'),lambda *_:move(-1))
        count=label('')
        following=control(lang('Next','下一页'),lambda *_:move(1))
        for w in (previous,count,following):navigation.add_widget(w)
        root.add_widget(navigation)
    def move(delta):
        page[0]+=delta;render()
    def render(*_):
        if progress:progress.text=lang('Selected: ','已领取：')+str(len(gift_choice_items(s,manager.ctx,mid)))+' / 3'
        query=search.text.strip().casefold() if search else ''
        matches=[n for n in offers if not query or query in s.shop_entry_display_name(n).casefold() or query in n.casefold()]
        total=max(1,(len(matches)+page_size-1)//page_size)
        page[0]=max(0,min(page[0],total-1))
        shown=matches[page[0]*page_size:(page[0]+1)*page_size] if any_choice else matches
        cards.clear_widgets();pop.slay_rewards=shown;pop.slay_claim_buttons={}
        if navigation:
            previous.disabled=page[0]==0;following.disabled=page[0]==total-1
            count.text=f'{page[0]+1} / {total} · {len(matches)}'
        if cards.parent:cards.parent.scroll_y=1
        for index,name in enumerate(shown):
            category=lang('Relic','遗物') if not any_choice else ''
            if name:
                image=icon_path(name) if split(name)[0] else local_icon(name,s.shop_entry_icon(name))
                b=reward_card(cards,s.shop_entry_display_name(name),s.shop_entry_description(name),image,lang('Claim','领取'),lambda _,n=name:choose(n),badge=category,height=180 if any_choice else 310,item_name=name)
                pop.slay_claim_buttons[name]=b
                if split(name)[0]==POTION and not consumable_room(s,manager.ctx,split(name)[1]):b.disabled=True
            else:
                b=reward_card(cards,category,lang('No eligible reward remains.','当前没有可领取的奖励。'),room_icon('chest'),lang('Unavailable','暂不可用'),None,badge=category);b.disabled=True
    if search:
        def filter_changed(*_):page[0]=0;render()
        search.bind(text=filter_changed)
    render()
    if not any_choice and not offers:
        root.add_widget(control(lang('All eligible relics owned · Continue','可用遗物已全部拥有 · 继续'),lambda _:choose(None),size_hint_y=None,height=dp(36)))
    if saved:
        def reroll(*_):
            if not reroll_supply(manager.ctx,mid):return
            pop.dismiss();open_supply(manager,mid)
        b=control(lang('Reroll once','重新抽取（一次）'),reroll,size_hint_y=None,height=dp(36));b.disabled=saved['rerolls']>=1;root.add_widget(b)
    root.add_widget(control(lang('Return to Route','返回航线'),lambda *_:pop.dismiss(),size_hint_y=None,height=dp(36)))
    def clear(*_):
        if getattr(manager,'slay_treasure_popup',None) is pop:manager.slay_treasure_popup=None
    pop.bind(on_dismiss=clear);manager.slay_treasure_popup=pop;pop.open()
