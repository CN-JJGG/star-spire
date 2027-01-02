"""First-act artifacts and production-tech tiers; choices survive reopening/restarts."""
import random
from slay_performance import module_read
from slay_expedition import enabled as adventure_enabled, records, lang, transaction


def enabled(ctx):
    return __import__('slay_adventure_gear').kind_enabled(ctx,'relic::')

PREFIX='initial_'
CONCH_FLAG=65536
GIFT_TEXT=('Young adventurer, I see great potential in you. You will surely defeat Amon one day. '
           'I have three treasures here: choose the one you want. Also, I am definitely not a Xel\'naga.',
           '年轻人，我看你骨骼惊奇，未来必能击败埃蒙，这里我有三件宝贝，你看看你想要哪个，同时，我绝对不是萨尔那加。')

# Production gates, not shop prices or the AP starter-unit/difficulty sets.
# Variants inherit the production tier of their base chassis. Morphs use their final gate.
TIER_GROUPS={
 'terran':{
  1:'Marine|Marauder|Reaper|Firebat|Medic|HERC|Dominion Trooper|Aegis Guard|Bulwark Company',
  2:'Hellion|Vulture|Predator|Widow Mine|Goliath|Diamondback|Cyclone|Siege Tank|Warhound|Shock Division|Emperor\'s Guardian|Son of Korhal',
  3:'Ghost|Spectre|Emperor\'s Shadow|Thor|Blackhammer|Wraith|Viking|Sky Fury|Medivac|Field Response Theta|Banshee|Liberator|Valkyrie|Science Vessel|Raven|Hercules|Battlecruiser|Pride of Augustgrad|Night Hawk|Night Wolf'},
 'zerg':{
  1:'Zergling|Primal Zergling|Baneling|Roach|Ravager|Primal Igniter|Swarm Queen|Infested Marine',
  2:'Hydralisk|Primal Hydralisk|Lurker|Impaler|Mutalisk|Corruptor|Scourge|Infestor|Aberration|Swarm Host|Bullfrog|Nydus Worm|Echidna Worm|Infested Diamondback|Infested Siege Tank|Infested Banshee|Infested Liberator|Brood Queen',
  3:'Ultralisk|Pygalisk|Tyrannozor|Brood Lord|Guardian|Devourer|Viper|Defiler'},
 'protoss':{
  1:'Zealot|Sentinel|Centurion|Supplicant|Adept|Stalker|Instigator|Slayer|Dragoon|Sentry|Energizer|Havoc',
  2:'Immortal|Annihilator|Vanguard|Stalwart|Warp Prism|Observer|Phoenix|Mirage|Corsair|Skirmisher|Scout|Caladrius|Mist Wing|Oracle|Oppressor|Void Ray|Destroyer|Dawnbringer|Pulsar',
  3:'High Templar|Signifier|Ascendant|Dark Templar|Avenger|Blood Hunter|Dark Archon|Colossus|Wrathwalker|Reaver|Disruptor|Carrier|Skylord|Trireme|Tempest|Arbiter|Mothership'}
}
UNIT_TIERS={name:tier for groups in TIER_GROUPS.values() for tier,names in groups.items() for name in names.split('|')}

# Royal units added by later catalog bundles share the same gift path.
from slay_royal_guard import specs as _royal_gift_specs
for _name, _row in _royal_gift_specs().items():
    if _row.get('kind') == 'unit':
        UNIT_TIERS.setdefault(_name, 1 if 'Reaper' in _row.get('unit_id', '') else 3)

RELICS=[
 ('silver_furnace','白银熔炉','Silver Furnace','下次获得单位时，额外获得该单位的一项单位科技（不含攻防升级）。随后拾取的下一个普通品质遗物将被消耗。','The next unit acquired grants one additional unit technology (excluding weapon and armor upgrades). Your next Common relic is consumed.'),
 ('heavy_tablet','沉重石板','Heavy Tablet','拾取时，从三个史诗单位中选择一个获得。','On pickup, choose one of three Epic units.'),
 ('orange_censer','橙形香盒','Orange Censer','拾取时，从五项史诗单位科技中选择一项获得（不含攻防升级），优先提供已有史诗单位的科技，不足时随机补齐。','On pickup, choose one of five Epic-unit technologies (excluding weapon and armor upgrades). Prioritize owned Epic units and fill remaining options randomly.'),
 ('fishing_rod','钓鱼竿','Fishing Rod','每完成两场战斗，随机获得一项科技，优先选择已有单位的科技。','After every two completed battles, gain a random technology, prioritizing technologies for units you own.'),
 ('roaring_conch','轰鸣海螺','Roaring Conch','进入高危战斗时，开局额外获得650晶体矿和650高能瓦斯，前三座建筑瞬间建造。','In high-risk battles, start with 650 extra minerals and 650 extra vespene gas. Your first three buildings complete instantly.'),
 ('golden_pearl','金色珍珠','Golden Pearl','拾取时，获得相当于当前军费50%的额外军费（向下取整）。','On pickup, gain additional credits equal to 50% of your current credits (rounded down).'),
 ('giant_capsule','巨大扭蛋','Giant Capsule','获得两个随机单位和一件随机遗物。优先获得精良遗物，若已抽空，则依次从稀有、普通和史诗遗物中抽取。','Gain two random units and one random relic. Prefer Uncommon, then Rare, Common, and Epic if earlier tiers are exhausted.'),
 ('small_capsule','小扭蛋','Small Capsule','拾取时，随机获得一个非初始遗物。','On pickup, gain a random non-initial relic.'),
 ('scroll_case','卷轴箱','Scroll Case','拾取时，从两套单位组合中选择一套获得。每套包含两个初级单位和一个中级单位。','On pickup, choose one of two unit bundles. Each contains two basic units and one intermediate unit.'),
 ('jade_charm','玉兽的护符','Jade Beast Charm','拾取时，随机获得一项种族通用科技和一项史诗单位科技（不含攻防升级），单位科技优先选择已有史诗单位。','On pickup, gain a random race-wide technology and a random Epic-unit technology (excluding weapon and armor upgrades), prioritizing an owned Epic unit.'),
 ('shrimp_dice','虾米的骰子','Shrimp Dice','拾取时，随机获得两个其他初始遗物（不会再获得虾米的骰子）。','On pickup, gain two other random initial relics. Shrimp Dice cannot grant itself.'),
 ('cursed_pearl','诅咒珍珠','Cursed Pearl','拾取时获得1250军费。每经过一层失去50军费，余额可为负数。','Gain 1250 credits on pickup. Lose 50 credits per completed floor, even if your balance becomes negative.'),
 ('consumable_case','消耗品收纳袋','Consumable Case','拾取时，物资栏位上限增加1（最多10格），并随机获得两件消耗品（物资或支援）。支援栏位固定为6格。','On pickup, increase supply capacity by one (maximum ten) and gain two random consumables (supplies or support). Support capacity stays at six.')
]
RELICS=[row for row in RELICS if row[0] not in {'heavy_tablet','orange_censer','scroll_case','small_capsule','consumable_case'}]
_INITIAL_TEXT=__import__('json').loads((__import__('pathlib').Path(__file__).parent/'slay_assets/adventure_gear_catalog.json').read_text('utf-8'))['relic']
RELICS=[(key,cn,en,_INITIAL_TEXT['initial_'+key]['description']['zhCN'],_INITIAL_TEXT['initial_'+key]['description']['enUS']) for key,cn,en,_,_ in RELICS]


def is_initial(effect):return effect.startswith(PREFIX) and effect in _INITIAL_TEXT

def first_gift(s,ctx,mid):
    node=s.node(ctx,mid) or {}
    return adventure_enabled(ctx) and node.get('room_type')=='gift' and node.get('act')==1

def data(s,ctx):return records(s,ctx).setdefault('initial_relics',{})

def owned(s,ctx,key):
    from slay_run_options import disabled_items
    effect=PREFIX+key
    return effect in records(s,ctx).get('gear',{}).get('relics',[]) and 'relic::'+effect not in disabled_items(s,ctx)

def rng_for(s,ctx,key):return random.Random(f"{ctx.slay_config.get('run_seed')}:initial:{key}")

@module_read
def units(s,ctx,tier=None):
    # Unit gifts must not rescan the entire technology catalog for each draw.
    table=s._item_table();counts=s._logic_owned_item_counts(ctx)
    from slay_reward_roster import roster,available
    allowed=roster(s,ctx)
    awarded=set(records(s,ctx).get('awarded',[]))
    if allowed is not None:
        candidates=allowed-awarded
        if tier is not None:candidates=[n for n in candidates if UNIT_TIERS.get(n)==tier]
        return available(s,ctx,candidates)
    races=set(ctx.slay_config.get('races') or ('terran','zerg','protoss'))
    return sorted(n for n,t in UNIT_TIERS.items() if (tier is None or t==tier)
                  and n in table and table[n].code is not None
                  and table[n].race.name.lower() in races
                  and not counts.get(n,0) and n not in awarded and s.can_buy_shop_item(ctx,n))

def epic_units(s,ctx):
    # Unit cards no longer display quality. Use their production tier for this reward.
    return units(s,ctx,3)

@module_read
def technologies(s,ctx,advanced=False,parent=None,race_global=False,exclude_attack=True,epic=False,include_owned=False):
    from slay_item_quality import grade
    table=s._item_table();counts=s._logic_owned_item_counts(ctx)
    races=set(ctx.slay_config.get('races') or ('terran','zerg','protoss'))|{'any'}
    result=[]
    for name,item in table.items():
        if item.code is None or item.race.name.lower() not in races or not s._eligible_to_buy(ctx,name):continue
        from slay_progression_rules import allowed
        if not allowed(s,ctx,name):continue
        if counts.get(name,0) and not include_owned:continue
        parents=s._unit_specific_parent_names(name,table)
        global_tech=s._is_explicit_race_global_upgrade(name)
        category=s.shop_category_for_item(name,ctx)
        if category not in ('Terran Upgrades','Zerg Upgrades','Protoss Upgrades','General Upgrades'):continue
        if exclude_attack and name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS|s.REDUNDANT_BASIC_STAT_UPGRADE_ITEMS:continue
        if parent and parent not in parents:continue
        if advanced and not any(UNIT_TIERS.get(n)==3 for n in parents):continue
        if epic and not any(n in UNIT_TIERS and grade(s,n)==4 for n in parents):continue
        if race_global and not global_tech:continue
        if not parents and not global_tech and not s._is_general_upgrade_item(name):continue
        result.append(name)
    return sorted(result)

def sample(rng,pool,count):return rng.sample(sorted(pool),min(count,len(pool)))

def sample_technologies(rng,s,ctx,count=1,**filters):
    """Fill from owned units first, then keep the original eligible fallback."""
    pool=technologies(s,ctx,**filters);owned_counts=s._logic_owned_item_counts(ctx)
    preferred=[name for name in pool if any(owned_counts.get(unit,0)>0 for unit in s._unit_specific_parent_names(name))]
    chosen=sample(rng,preferred,count)
    return chosen+sample(rng,[name for name in pool if name not in chosen],count-len(chosen))

def relic_counter(s,ctx,effect):
    """A read-only progress badge; counters are persisted by reward resolution."""
    from slay_adventure_gear import catalog_entry
    rule=catalog_entry('relic::'+effect).get('mechanics',{}).get('counter')
    if not rule:return None
    state=records(s,ctx).get('commander',{}) if rule.get('state_source')=='commander' else data(s,ctx)
    current=int(state.get(rule['state_key'],0))
    target=max(1,int(rule.get('target',1)))
    current=current%target if rule.get('cyclic') else min(current,target)
    return f'{current}/{target}'

def initial_pool(s,ctx,include_owned=False):
    from slay_adventure_gear import available_catalog
    allowed=available_catalog(ctx,'relic',include_initial=True)
    return [PREFIX+r[0] for r in RELICS if PREFIX+r[0] in allowed and (include_owned or not owned(s,ctx,r[0]))]

def gift_options(s,ctx,mid):
    from slay_adventure_gear import title
    saved=records(s,ctx).setdefault('initial_gifts',{})
    key=str(mid)
    pool=initial_pool(s,ctx,include_owned=True)
    previous=saved.get(key,[])
    kept=[n for n in previous if n in pool]
    if key not in saved or kept!=previous:
        candidates=[n for n in pool if n not in kept and not owned(s,ctx,n[len(PREFIX):])]
        saved[key]=kept+sample(rng_for(s,ctx,'gift:'+key),candidates,3-len(kept))
        s._persist_state(ctx)
    return [dict(id=effect,relic=effect,title=title(s,'relic::'+effect),initial=True) for effect in saved[key]]

def queue_choice(s,ctx,key,groups):
    groups=[list(group) for group in groups if group]
    if groups:data(s,ctx).setdefault('pending',[]).append(dict(relic=PREFIX+key,options=groups))

def grant_items(s,ctx,names):
    from slay_expedition import grant
    if names:grant(s,ctx,names)

def random_relic(s,ctx,rng,quality=None):
    from slay_adventure_gear import add_gear
    from slay_relic_rewards import pool as relic_pool
    candidates=relic_pool(s,ctx,quality=quality)
    rng.shuffle(candidates)
    return next((effect for effect in candidates if add_gear(s,ctx,'relic::'+effect)),None)

def acquired(s,ctx,effect):
    """Called within the acquisition transaction, after ownership is recorded."""
    from slay_adventure_gear import add_gear,available_catalog,gear
    if not is_initial(effect):return
    key=effect[len(PREFIX):];state=data(s,ctx)
    serial=state.setdefault('serials',{}).get(effect,0)
    state['serials'][effect]=serial+1
    rng=rng_for(s,ctx,f'{key}:{serial}')
    if key=='silver_furnace':
        state['silver_unit_pending']=True;state['silver_relic_pending']=True
    elif key=='heavy_tablet':queue_choice(s,ctx,key,[[n] for n in sample(rng,epic_units(s,ctx),3)])
    elif key=='orange_censer':queue_choice(s,ctx,key,[[n] for n in sample_technologies(rng,s,ctx,5,epic=True)])
    elif key=='fishing_rod':
        from slay_battle_supplies import completed_battles
        state['fishing_seen']=list(completed_battles(s,ctx));state['fishing_count']=0
    elif key in ('golden_pearl','cursed_pearl'):
        credits=s.credits(ctx)
        rooms=s.state(ctx).setdefault('rooms',{})
        rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+(credits*50//100 if key=='golden_pearl' else 1250)
        if key=='cursed_pearl':state['cursed_acquired_floor']=(len(s.state(ctx).get('endless',{}).get('history',[]))-1 if s.endless_mode(ctx) else max([int((s.node(ctx,m) or {}).get('layer',0)) for m in s.chosen_path(ctx) if ctx.is_mission_completed(m)]+[-1]))
    elif key=='giant_capsule':
        for quality in (2,3,1,4):
            if random_relic(s,ctx,rng,quality):
                break
        grant_items(s,ctx,sample(rng,units(s,ctx),2))
    elif key=='small_capsule':random_relic(s,ctx,rng)
    elif key=='scroll_case':
        groups=[];basic=units(s,ctx,1);middle=units(s,ctx,2)
        for _ in range(2):
            picks=sample(rng,basic,2)+sample(rng,middle,1)
            if picks and picks not in groups:groups.append(picks)
        queue_choice(s,ctx,key,groups)
    elif key=='jade_charm':
        grant_items(s,ctx,sample_technologies(rng,s,ctx,5,race_global=True))
    elif key=='shrimp_dice':
        pool=[effect for effect in initial_pool(s,ctx) if effect!=PREFIX+key]
        for pick in sample(rng,pool,1):add_gear(s,ctx,'relic::'+pick)
        random_relic(s,ctx,rng,1)
    elif key=='consumable_case':
        storage=gear(s,ctx);storage['extra_material_slots']=int(storage.get('extra_material_slots',0))+1
        storage['capacity']=min(10,storage['capacity']+1)
        from slay_battle_potions import is_combat
        catalog=available_catalog(ctx,'potion')
        for combat,slot,cap in ((False,'potions',storage['capacity']),(True,'support',6)):
            pool=[e for e in catalog if is_combat(e)==combat]
            for _ in range(max(0,cap-len(storage.get(slot,[])))):
                if pool:add_gear(s,ctx,'potion::'+rng.choice(sorted(pool)))
    state.setdefault('history',[]).append(effect)

def consume_common(s,ctx,effect):
    from slay_adventure_gear import effect_quality
    state=data(s,ctx)
    if state.get('silver_relic_pending'):
        state['silver_relic_pending']=False
        state.setdefault('consumed_relics',[]).append(effect)
        return True
    return False

def on_units(s,ctx,names):
    __import__("slay_overmind").unit_drops(s,ctx,names)
    if not enabled(ctx) or not owned(s,ctx,'silver_furnace'):return
    from slay_performance import invalidate
    from slay_balance import unit,related
    invalidate(ctx);state=data(s,ctx)
    for name in names:
        if not unit(s,name):continue
        serial=int(state.get('silver_unit_serial',0));state['silver_unit_serial']=serial+1
        available=[n for n in technologies(s,ctx) if related(s,n,{name})]
        picks=sample(rng_for(s,ctx,'silver:'+str(serial)+':'+name),available,1)
        grant_items(s,ctx,picks)
        state.setdefault('silver_unit_rewards',[]).append({'unit':name,'technology':picks[0] if picks else None})

def sync_battles(s,ctx):
    # Reward eligibility can query route completion again during the same grant.
    if getattr(ctx,'_slay_initial_syncing',False):return
    if enabled(ctx) and s.state_ready(ctx) and __import__('slay_tassadar').has(s,ctx,'call'):
        ctx._slay_initial_syncing=True
        try: __import__('slay_tassadar').refill(s,ctx)
        finally: ctx._slay_initial_syncing=False
    # Read-only route queries must not enter persist_batch: its exit invalidates
    # the route cache. Only a newly completed fishing battle changes this relic.
    if not enabled(ctx) or not s.state_ready(ctx) or not owned(s,ctx,'fishing_rod'):return
    ctx._slay_initial_syncing=True
    from slay_performance import persist_batch
    try:
        from slay_battle_supplies import completed_battles
        seen=set(data(s,ctx).get('fishing_seen',[]))
        if all(mid in seen for mid in completed_battles(s,ctx)):return
        with persist_batch(s,ctx):_sync_battles(s,ctx)
    finally:ctx._slay_initial_syncing=False

def _sync_battles(s,ctx):
    if not enabled(ctx) or not s.state_ready(ctx) or not owned(s,ctx,'fishing_rod'):return
    from slay_battle_supplies import completed_battles
    from slay_performance import invalidate
    state=data(s,ctx);seen=state.setdefault('fishing_seen',[])
    for mid in completed_battles(s,ctx):
        if mid in seen:continue
        seen.append(mid);state['fishing_count']=int(state.get('fishing_count',0))+1
        if state['fishing_count']%2==0:
            invalidate(ctx)
            picks=sample_technologies(rng_for(s,ctx,'fishing:'+str(state['fishing_count'])),s,ctx,exclude_attack=False)
            grant_items(s,ctx,picks)
            state.setdefault('fishing_rewards',{})[str(mid)]=picks
        s._persist_state(ctx)

def adjust_checkpoints(s,ctx,plan):
    return plan

def cursed_penalty(s,ctx):
    if not enabled(ctx) or not owned(s,ctx,'cursed_pearl'):return None
    initial=data(s,ctx)
    if s.endless_mode(ctx):current=len(s.state(ctx).get('endless',{}).get('history',[]))-1
    else:
        raw=ctx.slay_config.get('nodes',{})
        current=max([int(raw.get(str(mid),{}).get('layer',0)) for mid in s.chosen_path(ctx) if ctx.is_mission_completed(mid)]+[-1])
    origin=int(initial.get('cursed_acquired_floor',current))
    return max(0,current-origin)*50

@module_read
def pending(s,ctx):
    from slay_reward_roster import roster
    from slay_unit_removal import orphaned_technology
    rows=records(s,ctx).get('initial_relics',{}).get('pending',[])
    if not rows:return rows
    base_roster=roster(s,ctx)
    changed=False
    for row in list(rows):
        key=row['relic']
        groups=row['options']
        stale=[i for i,g in enumerate(groups) if any(orphaned_technology(s,ctx,n,alongside=g) for n in g)]
        if stale:
            # Repair only missing choices, retaining the source's original pool and other cards.
            rng=rng_for(s,ctx,'pending-research:'+key)
            if key=='whistle_candy':
                from slay_relic_expansion import technologies as owned_tech
                pool=owned_tech(s,ctx)
            else:
                pool=technologies(s,ctx,epic=key==PREFIX+'orange_censer')
            reserved={n for r in rows for g in r['options'] for n in g}
            replacements=sample(rng,set(pool)-reserved,len(stale))
            for i in stale:
                groups[i]=[replacements.pop()] if replacements else []
            row['options']=[g for g in groups if g]
            if not row['options']:rows.remove(row)
            changed=True
            continue
        if base_roster is None:continue
        if key not in (PREFIX+'heavy_tablet',PREFIX+'scroll_case','vajra','smooth_stone'):continue
        allowed=base_roster
        if key in ('vajra','smooth_stone'):
            from slay_relic_expansion import gift_structures
            allowed=allowed-gift_structures(s)
        if all(n in allowed for group in row['options'] for n in group):continue
        rng=rng_for(s,ctx,'pending-roster:'+key)
        groups=[]
        reserved={n for g in row['options'] for n in g if n in allowed}
        for group in row['options']:
            items=[n for n in group if n in allowed]
            for n in group:
                if n in allowed:continue
                if key in ('vajra','smooth_stone'):
                    from slay_relic_expansion import airborne, unowned_gift_units
                    pool=[v for v in unowned_gift_units(s,ctx) if airborne(s,v)==(key=='smooth_stone')]
                else:
                    pool=epic_units(s,ctx) if key==PREFIX+'heavy_tablet' else units(s,ctx,UNIT_TIERS.get(n))
                used=set(items)
                if key!=PREFIX+'scroll_case':used.update(reserved|{g[0] for g in groups})
                items.extend(sample(rng,[v for v in pool if v not in used],1))
            if items and items not in groups:groups.append(items)
        if groups:row['options']=groups
        else:rows.remove(row)
        changed=True
    if changed:
        s._persist_state(ctx)
        return records(s,ctx)['initial_relics']['pending']
    return rows

def choose_pending(s,ctx,index,expected=None):
    choices=pending(s,ctx)
    if not choices or not 0<=index<len(choices[0]['options']):return False
    if expected is not None and tuple(choices[0]['options'][index])!=expected:return False
    def action():
        row=choices.pop(0);names=row['options'][index]
        if row.get('kh') and names[0].startswith('relic::'):
            from slay_adventure_gear import add_gear
            if not add_gear(s,ctx,names[0]):
                __import__('slay_kerrigan').credits(s,ctx,150)
        elif row.get('kh') and not s._eligible_to_buy(ctx,names[0]):
            __import__('slay_kerrigan').credits(s,ctx,100)
        else:
            grant_items(s,ctx,names)
        data(s,ctx).setdefault('selections',[]).append(dict(relic=row['relic'],items=names))
        return True
    return transaction(s,ctx,action)

def request_pending(manager):
    """Wake choices after acquisition; one deferred UI event, no new polling."""
    if manager is None or not hasattr(manager, 'ctx'):return
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(manager.ctx) or not s.state_ready(manager.ctx) or not pending(s,manager.ctx):return
    from kivy.clock import Clock
    wake=getattr(manager,'_slay_initial_choice_wake',None)
    if wake is None:
        wake=Clock.create_trigger(lambda *_:open_pending(manager),0)
        manager._slay_initial_choice_wake=wake
    wake()

def open_pending(manager):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(manager.ctx) or not pending(s,manager.ctx) or getattr(manager,'launching',None):return False
    from kivy.core.window import Window
    from kivy.uix.modalview import ModalView
    current=getattr(manager,'slay_initial_choice_popup',None)
    if current is not None and getattr(current,'_is_open',False):return True
    blockers=[w for w in Window.children if isinstance(w,ModalView) and getattr(w,'_is_open',False)]
    if blockers:
        # on_dismiss fires before the closing animation removes a modal. A
        # listener added during that event misses it. Observe actual removal
        # instead, and detach this one-shot observer before waking the queue.
        if getattr(manager,'_slay_initial_modal_wait',None) is None:
            def resume(window,children):
                if any(blocker in children for blocker in blockers):return
                Window.unbind(children=resume)
                manager._slay_initial_modal_wait=None
                request_pending(manager)
            manager._slay_initial_modal_wait=resume
            Window.bind(children=resume)
        return True
    from slay_room_ui import event_shell,event_option
    from slay_adventure_gear import title,description,icon_path
    from slay_command_ui import local_icon,refresh_route
    from slay_zhcn import tr
    row=pending(s,manager.ctx)[0];name='relic::'+row['relic']
    pop,content,footer,status=event_shell(title(s,name),description(s,name))
    manager.slay_initial_choice_popup=pop
    pop.slay_choice_buttons=[]
    consumed=[False]
    def dismissed(*_):
        if getattr(manager,'slay_initial_choice_popup',None) is pop:
            manager.slay_initial_choice_popup=None
        if consumed[0]:request_pending(manager)
    pop.bind(on_dismiss=dismissed)
    for i,names in enumerate(row['options']):
        caption=lang(' + ',' ＋ ').join(tr(s.shop_entry_display_name(n)) for n in names)
        text='\n'.join(tr(s.shop_entry_description(n)) for n in names)
        def choose(_,i=i):
            if consumed[0]:return
            if choose_pending(s,manager.ctx,i):
                consumed[0]=True
                pop.dismiss();manager._slay_invalidate_shop_cache();refresh_route(manager)
        pop.slay_choice_buttons.append(event_option(content,caption,text,local_icon(names[0],s.shop_entry_icon(names[0])),choose))
    footer.text=lang('Return to Route · Selection saved','返回航线 · 保留选择')
    footer.bind(on_release=lambda *_:pop.dismiss())
    pop.open();return True

def record_gift(s,ctx,mid,options,selected):
    from slay_adventure_gear import catalog_entry,description
    from slay_events import event_battle_count
    option_rows=[dict(id=o['id'],title=catalog_entry('relic::'+o['relic'])['name']['enUS'],
                      title_zh=catalog_entry('relic::'+o['relic'])['name']['zhCN'],item='relic::'+o['relic']) for o in options]
    record=dict(event_id='initial_gift',title='Initial Gift',title_zh='初始馈赠',key='initial:'+str(mid),selected=selected,
                options=option_rows,effect_start_battle_count=event_battle_count(s,ctx),effect_records=[])
    s.state(ctx).setdefault('rooms',{}).setdefault('events',{})[record['key']]=record

def install(s):
    if getattr(s,'_initial_relics_installed',False):return
    s._initial_relics_installed=True
    original_flags=s.mission_flags_for_mission
    def flags(ctx,mid):
        result=original_flags(ctx,mid)
        if enabled(ctx) and owned(s,ctx,'roaring_conch') and (s.node(ctx,mid) or {}).get('high_risk'):
            result|=CONCH_FLAG
        return result
    s.mission_flags_for_mission=flags
    original_purchase=s.purchase
    def purchase(ctx,name,**kwargs):
        result=original_purchase(ctx,name,**kwargs)
        if result[0] and enabled(ctx) and __import__('slay_balance').unit(s,name):
            on_units(s,ctx,[name]);s._persist_state(ctx)
        return result
    s.purchase=purchase
    original_refresh=s._request_live_item_refresh
    def refresh(ctx):
        result=original_refresh(ctx)
        request_pending(getattr(ctx,'ui',None))
        return result
    s._request_live_item_refresh=refresh
    original_launch=s.can_launch
    def can_launch(ctx,mid):
        if enabled(ctx) and pending(s,ctx):return False
        return original_launch(ctx,mid)
    s.can_launch=can_launch

