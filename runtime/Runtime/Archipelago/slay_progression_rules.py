"""Reward prerequisites, optional opening inventory and recurring Endless rooms."""
import copy,random
from functools import lru_cache
from pathlib import Path
import json,csv

OPENING_UNITS=('Marine','Stalker','Hydralisk')

@lru_cache(maxsize=4096)
def prerequisites(s,name):
    """Morph-source parents come from AP's actual item parent rules."""
    table=s._item_table();item=table.get(name)
    if item is None:return ()
    if name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS|s.REDUNDANT_BASIC_STAT_UPGRADE_ITEMS:return ()
    if s._is_general_upgrade_item(name) or s._is_explicit_race_global_upgrade(name):return ()
    parent=getattr(item,'parent',None)
    rules=getattr(s,'_AP_ITEM_PARENTS',None)
    rule=getattr(rules,'parent_present',{}).get(parent)
    sources=tuple(rule.parent_items()) if rule and hasattr(rule,'parent_items') else ()
    type_name=getattr(getattr(item,'type',None),'name','').lower()
    morph=('morph' in type_name or 'Morphling' in type(rule).__name__)
    special={'Primal Zergling':('Zergling',),'Primal Roach':('Roach',),'Primal Hydralisk':('Hydralisk',),
             'Primal Mutalisk':('Mutalisk',),'Primal Ultralisk':('Ultralisk',),
             'Ravasaur':('Roach',),'Primal Igniter':('Roach',),
             'Primal Guardian':('Primal Mutalisk',),'Primal Host':('Swarm Host',),
             'Creeper Host':('Swarm Host',),'Tyrannozor':('Ultralisk',)}
    if name in special:return tuple(n for n in special[name] if n in table)
    if morph and sources:return tuple(n for n in sources if n in table and n!='Morphling')
    parents=s._unit_specific_parent_names(name,table)
    # Technologies of prerequisite-bound morphs must also see that morph itself.
    return tuple(n for n in parents if n in special or 'morph' in getattr(getattr(table.get(n),'type',None),'name','').lower())

def current_stock(s,ctx):
    return set(s.state(ctx).get('shop_stock',[]))

def allowed(s,ctx,name,stock=None,*,owned=None):
    required=prerequisites(s,name)
    if not required:return True
    if owned is None:owned=s._logic_owned_item_counts(ctx)
    if name in ("Primal Zergling", "Primal Hydralisk"):
        return any(owned.get(n,0)>0 for n in required)
    if stock is None:
        visible = current_stock(s,ctx)
    else:
        visible = stock if isinstance(stock, (set, frozenset)) else set(stock)
    return any(owned.get(n,0)>0 or n in visible for n in required)

def sample_units(s,ctx,rng,pool,count,stock=()):
    remaining = sorted(set(pool))
    if not remaining or count <= 0:
        return []
    owned = s._logic_owned_item_counts(ctx)
    visible = set(stock)
    picked = []
    while remaining and len(picked) < count:
        eligible = [n for n in remaining if allowed(s, ctx, n, visible, owned=owned)]
        if not eligible:
            break
        name = rng.choice(eligible)
        picked.append(name)
        remaining.remove(name)
        visible.add(name)
    return picked

def initialize_opening(s,ctx):
    if not s.state_ready(ctx):return
    rooms=s.state(ctx).setdefault('rooms',{})
    if __import__('slay_commanders').definition(ctx):
        __import__('slay_commanders').initialize(s,ctx)
        return
    if 'opening_three_units_processed' in rooms:return
    # Existing runs keep their inventory; this option is an opening gift.
    fresh=not s.state(ctx).get('chosen') and not rooms.get('completed') and not rooms.get('expedition',{}).get('awarded')
    all_units=ctx.slay_config.get("developer_all_units") is True
    selected=all_units or __import__('slay_expedition').enabled(ctx) or ctx.slay_config.get('adventure_start_three_units',False)
    rooms['opening_three_units_processed']=bool(fresh and selected)
    if fresh and selected:
        from slay_features import award
        counts=s._logic_owned_item_counts(ctx)
        names=OPENING_UNITS
        if all_units:
            from slay_balance import unit, removed
            from slay_commanders import BUILDING_TECH
            from worlds.sc2.item.item_tables import key_item_table
            from BaseClasses import ItemClassification
            races=set(ctx.slay_config.get("races", ()))
            names=sorted(n for n,item in s._item_table().items()
                         if item.code is not None and n not in key_item_table
                         and not item.classification & ItemClassification.trap
                         and item.race.name.lower() in races and n not in BUILDING_TECH and not removed(n)
                         and (unit(s,n) or n in s.DEFENSIVE_STRUCTURE_ITEMS or n in s.DETECTOR_ITEMS))
        award(s,ctx,[n for n in names if not counts.get(n,0)])
    s._persist_state(ctx)

def general_boon_qualities():
    catalog=json.loads((Path(__file__).parent/'slay_assets/adventure_gear_catalog.json').read_text('utf-8'))
    return {e:int(row.get('quality',2)) for e,row in catalog['relic'].items()
            if e!='boon_chaos_blessings' and row.get('source_boon') and not row.get('relic_races') and int(row.get('quality',2))<5}

def sync_tool_rewards(s,ctx,data):
    if getattr(ctx,'_slay_tools_syncing',False):return
    ctx._slay_tools_syncing=True
    try:
        permanent='boon_single_use_tools' in s.state(ctx).get('permanent_boons',[])
        if s.endless_mode(ctx):
            completed=[n for n in s.state(ctx).get('endless',{}).get('history',[]) if not n.get('room_type')]
        else:
            completed=[s.node(ctx,mid) or {} for mid in s.chosen_path(ctx) if ctx.is_mission_completed(mid) and not (s.node(ctx,mid) or {}).get('room_type')]
        if not permanent and not any('boon_single_use_tools' in n.get('blessings',[]) for n in completed):return
        count=len(completed);last=int(data.get('single_use_tools_seen',0))
        if count<=last:return
        from slay_adventure_gear import available_catalog,consumable_room,add_gear
        data['single_use_tools_seen']=count
        for victory in range(last+1,count+1):
            if not permanent and 'boon_single_use_tools' not in completed[victory-1].get('blessings',[]):continue
            pool=sorted(e for e in available_catalog(ctx,'potion') if consumable_room(s,ctx,e))
            if pool:
                rng=random.Random(f"{ctx.slay_config.get('run_seed')}:tools-consumables:{victory}")
                add_gear(s,ctx,'potion::'+rng.choice(pool))
        s._persist_state(ctx)
    finally:ctx._slay_tools_syncing=False

def endless_battles(s,ctx):
    return [n for n in s.state(ctx).get('endless',{}).get('history',[]) if not n.get('room_type') and not n.get('boss')]

def pending_signals(s,ctx):
    if not s.endless_mode(ctx):return 0
    claimed=s.state(ctx).get('rooms',{}).get('endless_signals_claimed',0)
    return max(0,len(endless_battles(s,ctx))//2-int(claimed))

def bonus_signal_node(s,ctx,choices):
    if not choices:return None
    number=int(s.state(ctx).get('rooms',{}).get('endless_signals_claimed',0))
    original=next(iter(choices.values()));mid=int(original['mission_id'])
    row=copy.deepcopy(original)
    row.update(room_type='event',mission_name='Unknown Signal',event_key=f'endless-bonus-signal:{number}',
               bonus_signal=True,mutators=[],blessings=[],credit_reward=0,high_risk=False,boss=False)
    return mid,row

def enhance_endless_boss(run,progress,choices):
    """Insert a separate boss after each five ordinary battles."""
    battles=sum(not n.get('room_type') and not n.get('boss') for n in progress.get('history',[]))
    bosses=sum(bool(n.get('boss')) for n in progress.get('history',[]))
    if not battles or bosses>=battles//5:return choices
    from SlayTheStarCraft import MUTATORS,mutation_compatible
    result=copy.deepcopy(choices)
    rng=random.Random(f"{run.get('run_seed')}:endless-boss:{bosses}")
    # Select from effects already valid for each map, preserving exclusions.
    from SlayTheStarCraft import _effect_exclusions_for_mission,DEFERRED_EFFECTS
    from slay_boss_factors import FACTORS,apply_node
    for row in result:
        forbidden,_=_effect_exclusions_for_mission(row)
        valid=[e for e in MUTATORS if e not in forbidden and e not in DEFERRED_EFFECTS and e not in FACTORS]
        ranked=sorted(valid,key=lambda e:MUTATORS[e],reverse=True)
        top=ranked[:max(12,len(ranked)//2)]
        minimum=max(int(run.get('minimum_mutators',0))+2,len(row.get('mutators',[]))+2,4+bosses//2)
        count=min(len(top),minimum)
        weights=[max(1,float(MUTATORS[e]))**2 for e in top];selected=[]
        while len(selected)<count and top:
            index=rng.choices(range(len(top)),weights=weights,k=1)[0]
            selected.append(top.pop(index));weights.pop(index)
            pairs=[(e,w) for e,w in zip(top,weights) if mutation_compatible(e,selected)]
            top=[e for e,w in pairs];weights=[w for e,w in pairs]
        row.update(boss=True,high_risk=True,blessings=[],blessing_value=0,mutators=selected,
                   mutation_value=sum(MUTATORS[e] for e in selected),
                   credit_reward=__import__('SlayTheStarCraft').credit_reward(int(row.get('mission_pool',row.get('pool',0))),0,sum(MUTATORS[e] for e in selected),0,False,rng,victory_credit_reward_multiplier=float(run.get('victory_credit_reward_multiplier',1))),commander_hero_index=-1,commander_hero_name='')
        row.update(apply_node(row,MUTATORS,run))
    return result

def install(s):
    if getattr(s,'_progression_rules_installed',False):return
    s._progression_rules_installed=True
    # The installer deploys the native catalog next to the SC2 world module.
    with (Path(s.__file__).parent/'BOON_CATALOG.csv').open(encoding='utf-8-sig') as stream:
        rows={r['Boon Title']:r for r in csv.DictReader(stream)}
    catalog=json.loads((Path(__file__).parent/'slay_assets/adventure_gear_catalog.json').read_text('utf-8'))
    for effect,entry in catalog['relic'].items():
        if not entry.get('source_boon'):continue
        title=entry['name']['enUS'];row=rows.get(title,{})
        s.EFFECT_DISPLAY_NAMES.setdefault(effect,title)
        if row.get('Description'):s.EFFECT_DESCRIPTIONS.setdefault(effect,row['Description'])
    s.BLESSING_SEVERITY.update(general_boon_qualities())
    s.SHOP_DESCRIPTION_OVERRIDES.update({'Primal Zergling': 'Fast, durable melee attacker. Can attack ground units. Created by merging two Zerglings.'})
    s._AP_ITEM_DOCS.setdefault('Primal Zergling', {})["icon"] = 'btn-unit-collection-primal-zergling.png'
    s.SHOP_DESCRIPTION_OVERRIDES.update({'Primal Hydralisk': 'Durable, high-damage ranged attacker. Can attack ground and air units. Created by merging two Hydralisks.'})
    s._AP_ITEM_DOCS.setdefault('Primal Hydralisk', {})["icon"] = 'btn-unit-collection-primal-hydralisk.png'
    old_init=s.initialize_context
    def init(ctx):
        old_init(ctx);initialize_opening(s,ctx)
        if s.endless_mode(ctx) and s.state_ready(ctx):
            rooms=s.state(ctx).setdefault('rooms',{})
            if 'endless_signals_claimed' not in rooms:
                rooms['endless_signals_claimed']=len(endless_battles(s,ctx))//2
                s._persist_state(ctx)
    s.initialize_context=init
    old_candidates=s.shop_candidates
    def candidates(ctx,*args,**kwargs):
        result=old_candidates(ctx,*args,**kwargs)
        return [n for n in result if n not in ("Primal Zergling", "Primal Hydralisk") or allowed(s,ctx,n)]
    s.shop_candidates=candidates
    old_buy=s.can_buy_shop_item
    def can_buy(ctx,name):
        return old_buy(ctx,name) and (getattr(ctx,'_slay_building_stock',False) or allowed(s,ctx,name))
    s.can_buy_shop_item=can_buy
    old_roll=s._roll_shop_stock
    def roll(ctx,*args,**kwargs):
        ctx._slay_building_stock=True
        try:result=old_roll(ctx,*args,**kwargs)
        finally:ctx._slay_building_stock=False
        valid=[]
        # A prerequisite and its dependent may share the same shop refresh.
        for name in result:
            if allowed(s,ctx,name,result):valid.append(name)
        return valid
    s._roll_shop_stock=roll
    old_stock=s.shop_stock
    def stock(ctx):
        if s.enabled(ctx) and s.state_ready(ctx):
            rooms=s.state(ctx).setdefault('rooms',{})
            if rooms.get('progression_shop_version')!=2:
                rooms['progression_shop_version']=2;s.state(ctx)['shop_stock_logic_version']=0
        return old_stock(ctx)
    s.shop_stock=stock
    old_tools=s._single_use_tools_grant
    def tools(ctx,slots):
        from slay_adventure_gear import enabled
        return slots if enabled(ctx) else old_tools(ctx,slots)
    s._single_use_tools_grant=tools
    import slay_features
    old_award=slay_features.award
    def award(module,ctx,names):
        names=list(names);old_award(module,ctx,names)
        from slay_initial_relics import on_units
        on_units(module,ctx,names)
    slay_features.award=award
    old_nodes=s.nodes
    def nodes(ctx):
        result=old_nodes(ctx)
        if s.enabled(ctx) and s.state_ready(ctx):
            from slay_initial_relics import sync_battles
            sync_battles(s,ctx)
        if pending_signals(s,ctx):
            from slay_run_options import pending_supplies
            if not pending_supplies(s,ctx):
                bonus=bonus_signal_node(s,ctx,result)
                if bonus:return {bonus[0]:bonus[1]}
        return result
    s.nodes=nodes
    old_launch=s.can_launch
    def can_launch(ctx,mid):
        if s.endless_mode(ctx):
            from slay_run_options import pending_supplies
            if pending_supplies(s,ctx):return False
            if pending_signals(s,ctx):return int(mid) in nodes(ctx)
        return old_launch(ctx,mid)
    s.can_launch=can_launch
