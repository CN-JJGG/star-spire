"""Persisted Adventure victory rewards; separate from route supply rooms."""
import random

def completed_battles(s,ctx):
    if s.endless_mode(ctx):return [-(i+1) for i,n in enumerate(s.state(ctx).get('endless',{}).get('history',[])) if not n.get('room_type')]
    return [int(mid) for mid in s.chosen_path(ctx) if not (s.node(ctx,int(mid)) or {}).get('room_type') and ctx.is_mission_completed(int(mid))]

def pending(s,ctx):
    from slay_expedition import records
    if not s.enabled(ctx) or not s.state_ready(ctx):return []
    __import__('slay_initial_relics').sync_battles(s,ctx)
    data=records(s,ctx).setdefault('battle_supplies',{'claimed':[],'offers':{}})
    remaining = [mid for mid in completed_battles(s,ctx) if mid not in data['claimed']]
    from slay_commanders import recruitment_id, RECRUIT_INTERVAL
    if recruitment_id(ctx.slay_config) == 'mengsk':
        from slay_mengsk_statecraft import _completed_floor_count
        # Credit recruits already received under the battle-based rule in older journeys.
        prior = sum(1 for key, row in data.get('history', {}).items()
                    if not str(key).startswith('floor:') and row.get('item'))
        earned = _completed_floor_count(s,ctx) // RECRUIT_INTERVAL['mengsk']
        remaining.extend(key for i in range(prior + 1, earned + 1)
                         if (key := f'floor:{i}') not in data['claimed'])
    return remaining

def replacement_support(ctx, key):
    from slay_adventure_gear import available_catalog
    pool=sorted(available_catalog(ctx,'potion'))
    return random.Random(f"{ctx.slay_config.get('run_seed')}:support:{key}").choice(pool) if pool else None


def roll_drops(s,ctx):
    from slay_performance import persist_batch
    with persist_batch(s,ctx):
        return _roll_drops(s,ctx)

def _roll_drops(s,ctx):
    """Persist each roll once, in route order; opening a reward cannot reroll it."""
    from slay_expedition import records
    from slay_adventure_gear import available_catalog, random_relic_allowed
    from slay_gear_rules import owned_relic
    from slay_battle_potions import is_combat, commander_allows_potion
    data=records(s,ctx)['battle_supplies'];rolls=data.setdefault('drops',{})
    chance=int(data.get('potion_chance',30))
    for mid in completed_battles(s,ctx):
        key=str(mid)
        if mid in data['claimed']:continue
        if key in rolls:
            old=rolls[key]
            if old.get('potion') and (not is_combat(old['potion']) or not commander_allows_potion(ctx,old['potion'])):
                old['potion']=replacement_support(ctx,key)
            from slay_adventure_gear import restricted_blessing_relic
            if old.get('balance_version')!=3 or (old.get('relic') and not random_relic_allowed(old['relic'])) or restricted_blessing_relic(ctx,old.get('relic')):
                node=(s.node(ctx,mid) or {}) if mid>=0 else s.state(ctx)['endless']['history'][-mid-1]
                reserved={r.get('relic') for k,r in rolls.items() if k!=key}
                eligible=sorted(e for e,r in available_catalog(ctx,'relic').items() if random_relic_allowed(e) and e not in reserved and not owned_relic(s,ctx,e) and 2<=int(r.get('quality',1))<=4)
                old['relic']=random.Random(f"{ctx.slay_config.get('run_seed')}:risk-relic-v3:{mid}").choice(eligible) if node.get('high_risk') and eligible else None
                old['balance_version']=3
            continue
        rng=random.Random(f"{ctx.slay_config.get('run_seed')}:battle-drops:{mid}")
        hit=rng.randrange(100)<chance
        potions=sorted(available_catalog(ctx,'potion'))
        reserved={r.get('relic') for r in rolls.values()}
        relics=sorted(e for e in available_catalog(ctx,'relic') if random_relic_allowed(e) and e not in reserved and not owned_relic(s,ctx,e))
        potion=rng.choice(potions) if hit and potions else None
        node=(s.node(ctx,mid) or {}) if mid>=0 else s.state(ctx)['endless']['history'][-mid-1]
        eligible=[e for e in relics if 2<=int(__import__('slay_adventure_gear').catalog_entry('relic::'+e).get('quality',1))<=4]
        relic=rng.choice(eligible) if node.get('high_risk') and eligible else None
        rolls[key]={'potion':potion,'relic':relic,'potion_chance':chance,'balance_version':3}
        chance=30 if hit else min(100,chance+30)
    data['potion_chance']=chance
    return rolls


def victory_items(s,ctx,mid,nonce=0,previous=()):
    from slay_expedition import next_battle_races
    from slay_initial_relics import units
    from worlds.sc2.mission_tables import lookup_id_to_mission
    rng=random.Random(f"{ctx.slay_config.get('run_seed')}:battle-units-v3:{mid}:{nonce}")
    from slay_commanders import recruitment_id, recruitment, RECRUIT_INTERVAL
    cid=recruitment_id(ctx.slay_config)
    if cid:
        if cid == 'mengsk':
            if not str(mid).startswith('floor:'):return []
        else:
            won=completed_battles(s,ctx)
            if mid not in won or (won.index(mid)+1)% RECRUIT_INTERVAL[cid]:return []
        kind,pool=recruitment(s,ctx)
        count=4 if (kind=='unit' and __import__('slay_relic_expansion').owned(s,ctx,'blank_blueprint')) else 3
        from slay_shop_stock import sample
        return sample(rng,pool,count,previous)
    pool=units(s,ctx);table=s._item_table()
    if mid<0:
        successors=s.state(ctx).get('endless',{}).get('choices',[])
        races=sorted({str(n.get('race') or lookup_id_to_mission[int(n['mission_id'])].race.name).lower() for n in successors})
    else:races=next_battle_races(dict(ctx.slay_config,nodes=ctx.slay_config.get('nodes',{})),mid)
    races=[r for r in races if r in ('terran','zerg','protoss')]
    if not races:races=list(ctx.slay_config.get('races',('terran','zerg','protoss')))
    slots=races[:3] if len(races)>=2 else races*2
    chosen=[]
    for race in slots:
        candidates=[n for n in pool if table[n].race.name.lower()==race and n not in chosen]
        fresh=[n for n in candidates if n not in previous]
        if fresh or candidates:chosen.append(rng.choice(fresh or candidates))
    remaining=[n for n in pool if n not in chosen]
    fresh=[n for n in remaining if n not in previous]
    chosen+=rng.sample(fresh,min(3-len(chosen),len(fresh)))
    chosen+=rng.sample([n for n in remaining if n not in chosen],min(3-len(chosen),len([n for n in remaining if n not in chosen])))
    return chosen

def reroll(s,ctx,mid):
    if __import__('slay_dehaka_genetics').enabled(ctx):return False
    reward=offers(s,ctx,mid)
    max_rerolls=1+(1 if __import__('slay_relic_expansion').owned(s,ctx,'blank_blueprint') else 0)+(1 if __import__('slay_relic_expansion').owned(s,ctx,'wood_dice') else 0)
    used_rerolls=int(reward.get('reroll_count', 1 if reward.get('rerolled') else 0)) if reward else 0
    if reward is None or not reward['items'] or used_rerolls>=max_rerolls:return False
    from slay_expedition import transaction
    def action():
        next_nonce=used_rerolls+1
        items=victory_items(s,ctx,mid,next_nonce,reward['items'])
        from slay_expedition import records
        current=records(s,ctx)['battle_supplies']['offers'][str(mid)]
        current.update(items=items,reroll_count=next_nonce,rerolled=next_nonce>=max_rerolls)
        return True
    return transaction(s,ctx,action)


def offers(s,ctx,mid):
    from slay_performance import persist_batch
    # Saving replaces ctx.slay_state. Keep cached offers and drop rolls in the
    # same live state while nested eligibility checks initialize other ledgers.
    with persist_batch(s,ctx):
        return _offers(s,ctx,mid)

def _offers(s,ctx,mid):
    from slay_expedition import records
    if mid not in pending(s,ctx):return None
    saved=records(s,ctx)['battle_supplies']['offers'];key=str(mid)
    from slay_commanders import recruitment_id, recruitment, RECRUIT_INTERVAL
    cid=recruitment_id(ctx.slay_config)
    version=5 if cid else 3
    current=saved.get(key,{})
    floor_offer = cid == "mengsk" and key.startswith("floor:")
    due=floor_offer or cid and cid != "mengsk" and (completed_battles(s,ctx).index(mid)+1)% RECRUIT_INTERVAL[cid]==0
    kind,pool=recruitment(s,ctx) if due else (None,[])
    stale=bool(cid and (current.get('recruit_kind')!=kind or not set(current.get('items',())).issubset(pool) or (pool and not current.get('items'))))
    from slay_adventure_gear import restricted_blessing_relic
    from slay_battle_potions import is_combat, commander_allows_potion
    from slay_adventure_gear import random_relic_allowed
    invalid_potion = current.get('potion') and (not is_combat(current['potion']) or not commander_allows_potion(ctx,current['potion']))
    invalid_relic = current.get('relic') and not random_relic_allowed(current['relic'])
    if invalid_potion or invalid_relic:
        drop = {} if floor_offer else roll_drops(s,ctx)[key]
        if invalid_potion: current['potion'] = drop.get('potion')
        if invalid_relic: current['relic'] = drop.get('relic')
        s._persist_state(ctx)
    if current.get('offer_version')!=version or stale or restricted_blessing_relic(ctx,current.get('relic')):
        # Replace legacy three-way item choices without touching existing drop results.
        if floor_offer:
            existing = dict(current, potion=None, relic=None)
        else:
            drop = roll_drops(s,ctx)[key]
            existing = dict(current or drop, relic=drop.get('relic'))
            node=(s.node(ctx,mid) or {}) if mid>=0 else s.state(ctx)['endless']['history'][-mid-1]
            if not node.get('high_risk'):existing['relic']=None
        existing.update(items=victory_items(s,ctx,mid),offer_version=version,recruiter=cid,recruit_kind=kind)
        records(s,ctx)['battle_supplies']['offers'][key]=existing
        s._persist_state(ctx)
    return records(s,ctx)['battle_supplies']['offers'][key]

def discard_drop(s,ctx,mid,kind,expected):
    if kind not in ("potion","relic") or not expected:return False
    reward=offers(s,ctx,mid)
    if not reward or reward.get(kind)!=expected:return False
    from slay_expedition import records,transaction
    def remove():
        ledger=records(s,ctx)["battle_supplies"]
        for key in ("offers","drops"):
            ledger[key][str(mid)][kind]=None
        return True
    return transaction(s,ctx,remove)

def receive_drops(s,ctx,mid,reward):
    from slay_expedition import records
    from slay_adventure_gear import add_gear,POTION,RELIC
    ledger=records(s,ctx)['battle_supplies']
    key=str(mid)
    existing=ledger.get('received_drops',{}).get(key)
    if existing is not None:return existing
    potion,relic=reward.get('potion'),reward.get('relic')
    from slay_battle_potions import commander_allows_potion
    if potion and not commander_allows_potion(ctx,potion):potion=replacement_support(ctx,key)
    receipt=dict(potion=potion,potion_received=bool(potion and add_gear(s,ctx,POTION+potion)),
                 relic=relic,relic_received=bool(relic and add_gear(s,ctx,RELIC+relic)))
    ledger=records(s,ctx)['battle_supplies']
    if potion and not receipt['potion_received']:ledger.setdefault('stored_potions',{})[key]=potion
    ledger.setdefault('received_drops',{})[key]=receipt
    return receipt

def finish_victory_draw(s,ctx,mid):
    if mid not in pending(s,ctx):return
    reward=offers(s,ctx,mid)
    if reward['items']:
        receive_drops(s,ctx,mid,reward)
    else:
        claim(s,ctx,mid,None)

def claim(s,ctx,mid,name):
    from slay_expedition import records,transaction,grant,reward_pool
    from slay_adventure_gear import add_gear,gear,POTION,RELIC
    reward=offers(s,ctx,mid)
    if reward is None or (name not in reward['items'] if reward['items'] else name is not None):return False
    if name is not None:
        from slay_commanders import recruitment
        if name not in (recruitment(s,ctx)[1] if reward.get('recruiter') else reward_pool(s,ctx)):return False
    def action():
        if not str(mid).startswith('floor:'):
            __import__('slay_adventure_shop').defer_reward_stock(s,ctx)
        if name is not None:
            grant(s,ctx,[name])
            if reward.get('recruit_kind')=='technology':
                __import__('slay_overmind').free_tech(s,ctx,'recruit:'+str(mid),name)
        receipt=receive_drops(s,ctx,mid,reward)
        ledger=records(s,ctx)['battle_supplies']
        ledger['claimed'].append(mid)
        ledger.setdefault('history',{})[str(mid)]={'item':name,**receipt}
        return True
    return transaction(s,ctx,action)

def records_chance(s,ctx):
    from slay_expedition import records
    return records(s,ctx)['battle_supplies'].get('potion_chance',30)

# request_reward：Kivy 弹窗/控件入口已删除（Kivy 客户端退役），React 侧按后端 emit 帧渲染。


# open_reward：Kivy 弹窗/控件入口已删除（Kivy 客户端退役），React 侧按后端 emit 帧渲染。

def stored(s,ctx):
    from slay_expedition import records
    data=records(s,ctx).get('battle_supplies',{})
    rewards=data.get('stored_potions',{})
    from slay_battle_potions import is_combat, commander_allows_potion
    blocked=[key for key,effect in rewards.items() if not commander_allows_potion(ctx,effect)]
    if blocked:
        for key in blocked:
            replacement=replacement_support(ctx,key)
            if replacement:rewards[key]=replacement
    retired=[key for key,effect in rewards.items() if not is_combat(effect) or not commander_allows_potion(ctx,effect)]
    if retired:
        archive=data.setdefault('retired_route_consumables',{})
        for key in retired:archive[key]=rewards.pop(key)
    if blocked or retired:
        s._persist_state(ctx)
        rewards=records(s,ctx)['battle_supplies']['stored_potions']
    return rewards

def expire(s,ctx,mid):
    from slay_expedition import records
    from slay_gear_rules import expire_active_potions
    effects_expired=expire_active_potions(s,ctx,mid)
    layer=int((s.node(ctx,int(mid)) or {}).get('layer',0))
    rewards=stored(s,ctx);changed=False
    for key in list(rewards):
        # Commander relic rewards persist until collected, including full support slots.
        if str(key).startswith('commander:hyperion:'):continue
        origin=s.node(ctx,int(str(key).split(":",1)[0])) or {}
        if int(origin.get('layer',0))<layer:
            rewards.pop(key);changed=True
            records(s,ctx)['battle_supplies'].setdefault('history',{}).setdefault(key,{})['potion_expired']=True
    if changed or effects_expired:s._persist_state(ctx)

def collect_potion(s,ctx,key,discard=False):
    from slay_expedition import transaction
    from slay_adventure_gear import add_gear,POTION
    if str(key) not in stored(s,ctx):return False
    def action():
        rewards=stored(s,ctx);effect=rewards[str(key)]
        if not discard and not add_gear(s,ctx,POTION+effect,raynor_reward=str(key).startswith("commander:hyperion:")):return False
        from slay_expedition import records
        history=records(s,ctx)['battle_supplies'].setdefault('history',{}).setdefault(str(key),{})
        history['potion_received']=not discard;history['potion_abandoned']=discard
        rewards.pop(str(key));return True
    return transaction(s,ctx,action)

# open_stored：Kivy 弹窗/控件入口已删除（Kivy 客户端退役），React 侧按后端 emit 帧渲染。
