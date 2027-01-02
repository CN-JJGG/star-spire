"""Persisted Adventure victory rewards; separate from route supply rooms."""
import random

def completed_battles(s,ctx):
    if s.endless_mode(ctx):return [-(i+1) for i,n in enumerate(s.state(ctx).get('endless',{}).get('history',[])) if not n.get('room_type')]
    skipped = set(s.state(ctx).get('rooms',{}).get('expedition',{}).get('battle_supplies',{}).get('rewardless',()))
    return [int(mid) for mid in s.chosen_path(ctx)
            if str(mid) not in skipped and not (s.node(ctx,int(mid)) or {}).get('room_type') and ctx.is_mission_completed(int(mid))]

def pending(s,ctx):
    from slay_expedition import records
    if not s.enabled(ctx) or not s.state_ready(ctx):return []
    __import__('slay_initial_relics').sync_battles(s,ctx)
    data=records(s,ctx).setdefault('battle_supplies',{'claimed':[],'offers':{}})
    data.setdefault('offers', {})
    claimed = set(data.setdefault('claimed', []))
    remaining = [mid for mid in completed_battles(s,ctx) if mid not in claimed]
    from slay_commanders import recruitment_id, RECRUIT_INTERVAL
    if recruitment_id(ctx.slay_config) == 'mengsk':
        from slay_mengsk_statecraft import _completed_floor_count
        # Credit recruits already received under the battle-based rule in older journeys.
        prior = sum(1 for key, row in data.get('history', {}).items()
                    if not str(key).startswith('floor:') and row.get('item'))
        earned = _completed_floor_count(s,ctx) // RECRUIT_INTERVAL['mengsk']
        remaining.extend(key for i in range(prior + 1, earned + 1)
                         if (key := f'floor:{i}') not in claimed)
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
    chance=int(data.get('potion_chance',20))
    if chance in (30,60,90):chance=chance*2//3
    claimed = set(data['claimed'])
    for mid in completed_battles(s,ctx):
        key=str(mid)
        if mid in claimed:continue
        # Pre-ledger saves kept their initial roll on the offer itself.
        legacy=data.get('offers',{}).get(key) or {}
        if key not in rolls and ('potion' in legacy or 'relic' in legacy):
            rolls[key]={field:legacy.get(field) for field in ('potion','relic','potion_chance')}
            rolls[key]['balance_version']=legacy.get('balance_version',3)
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
        chance=20 if hit else min(100,chance+20)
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
        if kind=='technology' and ctx.slay_config.get('nightmare'):count=2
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

def remaining_rerolls(s,ctx,reward):
    max_rerolls=(1 if __import__('slay_relic_expansion').owned(s,ctx,'blank_blueprint') else 0)+(1 if __import__('slay_relic_expansion').owned(s,ctx,'wood_dice') else 0)
    used_rerolls=int(reward.get('reroll_count', 1 if reward.get('rerolled') else 0)) if reward else 0
    return max(0,max_rerolls-used_rerolls)

def reroll(s,ctx,mid):
    if __import__('slay_dehaka_genetics').enabled(ctx):return False
    reward=offers(s,ctx,mid)
    remaining=remaining_rerolls(s,ctx,reward)
    if not reward or not reward['items'] or not remaining:return False
    used_rerolls=int(reward.get('reroll_count',0))
    from slay_expedition import transaction
    def action():
        next_nonce=used_rerolls+1
        items=victory_items(s,ctx,mid,next_nonce,reward['items'])
        from slay_expedition import records
        current=records(s,ctx)['battle_supplies']['offers'][str(mid)]
        current.update(items=items,reroll_count=next_nonce,rerolled=remaining<=1)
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
    current=saved.get(key) or {}
    # Keep already rolled rewards when only the recruit cards were persisted.
    drop=records(s,ctx)['battle_supplies'].get('drops',{}).get(key,{})
    if current and drop:
        for field in ('potion','relic'):
            if not current.get(field) and drop.get(field):
                current[field]=drop[field]
    floor_offer = cid == "mengsk" and key.startswith("floor:")
    due=floor_offer or cid and cid != "mengsk" and (completed_battles(s,ctx).index(mid)+1)% RECRUIT_INTERVAL[cid]==0
    kind,pool=recruitment(s,ctx) if due else (None,[])
    from slay_checkpoint_cards import limit_reached
    capped=kind=='technology' and limit_reached(s,ctx,mid)
    if capped:pool=[]
    stale=bool(cid and (current.get('recruit_kind')!=kind or not set(current.get('items') or ()).issubset(pool) or (pool and not current.get('items'))))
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
    if current.get('offer_version')!=version or current.get('items') is None or stale or restricted_blessing_relic(ctx,current.get('relic')):
        # Replace legacy three-way item choices without touching existing drop results.
        if floor_offer:
            existing = dict(current, potion=None, relic=None)
        else:
            drop = roll_drops(s,ctx)[key]
            existing = dict(current or drop, potion=drop.get('potion'), relic=drop.get('relic'))
            node=(s.node(ctx,mid) or {}) if mid>=0 else s.state(ctx)['endless']['history'][-mid-1]
            if not node.get('high_risk'):existing['relic']=None
        existing.update(items=[] if capped else victory_items(s,ctx,mid),offer_version=version,recruiter=cid,recruit_kind=kind)
        records(s,ctx)['battle_supplies']['offers'][key]=existing
        s._persist_state(ctx)
    offer=records(s,ctx)['battle_supplies']['offers'][key]
    if 'cantina' not in offer and __import__('slay_raynor_bounty').enabled(ctx):
        # Snapshot eligibility with the regular reward, before the player can defer it.
        offer['cantina']=__import__('slay_raynor_bar').victory_draft(s,ctx,mid)
        s._persist_state(ctx)
    return offer

def unclaimed_drops(s,ctx,mid,reward):
    from slay_expedition import records
    ledger=records(s,ctx)['battle_supplies']
    if str(mid) in ledger.get('received_drops',{}):return {}
    return {kind:reward[kind] for kind in ('potion','relic') if reward.get(kind)}


def discard_drop(s,ctx,mid,kind,expected):
    if kind not in ("potion","relic") or not expected:return False
    reward=offers(s,ctx,mid)
    if not reward or unclaimed_drops(s,ctx,mid,reward).get(kind)!=expected:return False
    from slay_expedition import records,transaction
    def remove():
        ledger=records(s,ctx)["battle_supplies"]
        for key in ("offers","drops"):
            row=ledger.get(key,{}).get(str(mid))
            if row is not None:row[kind]=None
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
            if (reward.get('recruit_kind')=='unit' or not reward.get('recruiter')) and not __import__('slay_dehaka_genetics').enabled(ctx):
                __import__('slay_relic_expansion').punch_card(s,ctx)
            if reward.get('recruit_kind')=='technology':
                __import__('slay_overmind').free_tech(s,ctx,'recruit:'+str(mid),name)
        receipt=receive_drops(s,ctx,mid,reward)
        ledger=records(s,ctx)['battle_supplies']
        draft=reward.get('cantina')
        if draft:ledger.setdefault('cantina_drafts',{})[str(mid)]=draft
        ledger['claimed'].append(mid)
        ledger.setdefault('history',{})[str(mid)]={'item':name,**receipt}
        return True
    return transaction(s,ctx,action)

def records_chance(s,ctx):
    from slay_expedition import records
    return records(s,ctx)['battle_supplies'].get('potion_chance',20)

def request_reward(manager):
    """Resume persisted victory choices after another modal really closes."""
    if manager is None or not hasattr(manager,'ctx'):return
    from kivy.clock import Clock
    wake=getattr(manager,'_slay_battle_supply_wake',None)
    if wake is None:
        wake=Clock.create_trigger(lambda *_:open_reward(manager),0)
        manager._slay_battle_supply_wake=wake
    wake()


def open_reward(manager):
    from worlds.sc2 import slay_the_starcraft as s
    remaining=pending(s,manager.ctx)
    if not remaining or getattr(manager,'launching',None):return
    if getattr(getattr(manager,'slay_battle_supply_popup',None),'_is_open',False):return
    from kivy.core.window import Window
    from kivy.uix.modalview import ModalView
    blockers=[w for w in Window.children if isinstance(w,ModalView)]
    if blockers:
        # Completion notices and reward closing animations can still occupy
        # Window.children. Observe actual removal, including when on_dismiss
        # has already fired, rather than silently losing this reward request.
        if getattr(manager,'_slay_battle_supply_modal_wait',None) is None:
            def resume(window,children):
                if any(blocker in children for blocker in blockers):return
                Window.unbind(children=resume)
                manager._slay_battle_supply_modal_wait=None
                request_reward(manager)
            manager._slay_battle_supply_modal_wait=resume
            Window.bind(children=resume)
        return
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.popup import Popup
    from kivy.metrics import dp
    from slay_room_ui import heading,choices,reward_card
    from slay_command_ui import control,local_icon,label
    from slay_expedition import lang
    from slay_adventure_gear import title,description,icon_path,POTION,gear
    from slay_theme import panel
    mid=remaining[0];reward=offers(s,manager.ctx,mid)
    root=BoxLayout(orientation='vertical',padding=dp(14),spacing=dp(10));panel(root)
    primal=bool(reward.get('dehaka'))
    subtitle=lang('Victory supplies','战后补给')
    if primal:subtitle=lang('Primal evolution · Choose one gene','原始进化 · 选择基因')
    elif reward['items']:
        subtitle+=lang(' · Choose unit research',' · 选择单位科技') if reward.get('recruit_kind')=='technology' else lang(' · Recruit a unit',' · 招募单位')
    heading(root,'chest',subtitle=subtitle)
    potion=POTION+reward['potion'] if reward.get('potion') else None;data=gear(s,manager.ctx)
    status=lang('Slots full · Consumable saved for later collection','消耗品栏已满 · 奖励保留待领取') if potion and not __import__('slay_adventure_gear').consumable_room(s,manager.ctx,reward['potion']) else title(s,potion) if potion else ''
    if potion:root.add_widget(label(lang('Random consumable: ','随机消耗品：')+title(s,potion)+' · '+status,size_hint_y=None,height=dp(36)))
    elif not primal:root.add_widget(label(lang('No consumable this battle · Next chance: ','本关未获得消耗品 · 下次概率：')+str(records_chance(s,manager.ctx))+'%',size_hint_y=None,height=dp(36)))
    if reward.get('relic'):root.add_widget(label(lang('Random relic: ','随机遗物：')+title(s,'relic::'+reward['relic']),size_hint_y=None,height=dp(30)))
    grid=choices(root,minimum=220,height=260,max_columns=3)
    pop=Popup(title=lang('Victory Supplies','战后军需补给'),content=root,size_hint=(.92,.78),auto_dismiss=False)
    manager.slay_battle_supply_popup=pop
    def choose(name):
        if claim(s,manager.ctx,mid,name):
            pop.dismiss();manager._slay_invalidate_shop_cache();manager.slay_gear_signature=None
            from kivy.clock import Clock
            manager.slay_chart_buttons=();manager.first_check=True
            Clock.schedule_once(manager.build_mission_table,.08)
    def refresh_offers(_):
        if reroll(s,manager.ctx,mid):pop.dismiss();open_reward(manager)
    if not primal and reward["items"]:
        refresh_button=control(lang('Reroll once','刷新一次'),refresh_offers,size_hint_y=None,height=dp(36))
        refresh_button.disabled=not remaining_rerolls(s,manager.ctx,reward);root.add_widget(refresh_button)
    for name in reward['items']:
        reward_card(grid,s.shop_entry_display_name(name),s.shop_entry_description(name),local_icon(name,s.shop_entry_icon(name)),lang('Claim','领取'),lambda _,n=name:choose(n),height=260)
    if not reward['items']:root.add_widget(control(lang('No eligible item remains · Claim consumable','可用物品已全部获得 · 领取消耗品'),lambda _:choose(None),size_hint_y=None,height=dp(36)))
    def dismissed(*_):
        manager.slay_battle_supply_popup=None
        request_reward(manager)
    pop.bind(on_dismiss=dismissed);pop.open()

def stored(s,ctx):
    from slay_expedition import records
    data=records(s,ctx).get('battle_supplies',{})
    rewards=data.get('stored_potions',{})
    if rewards and ctx.slay_config.get('nightmare'):
        rewards.clear()
        s._persist_state(ctx)
        return {}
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

def _support_mission(key):
    # Relics also use their RNG seed as the stored reward key. Event floors
    # and commander serials are not mission IDs and must not expire as such.
    parts = str(key).split(":")
    if parts[0] in ("oldkey", "ammo"):
        parts = parts[1:]
    if not parts or not parts[0].isdecimal() or len(parts[0]) > 10:
        return None
    return int(parts[0])

def expire(s,ctx,mid):
    from slay_expedition import records
    from slay_gear_rules import expire_active_potions
    effects_expired=expire_active_potions(s,ctx,mid)
    layer=int((s.node(ctx,int(mid)) or {}).get('layer',0))
    rewards=stored(s,ctx);changed=False
    for key in list(rewards):
        source = _support_mission(key)
        if source is None:continue
        origin = s.node(ctx,source)
        if origin and 'layer' in origin and int(origin['layer'])<layer:
            rewards.pop(key);changed=True
            records(s,ctx)['battle_supplies'].setdefault('history',{}).setdefault(key,{})['potion_expired']=True
    if changed or effects_expired:s._persist_state(ctx)

def collect_potion(s,ctx,key,discard=False):
    from slay_expedition import transaction
    from slay_adventure_gear import add_gear,POTION
    if str(key) not in stored(s,ctx):return False
    def action():
        rewards=stored(s,ctx);effect=rewards[str(key)]
        if not discard and str(key).startswith('commander:cantina:'):
            from slay_adventure_gear import gear
            from slay_raynor_bounty import enabled
            bag=gear(s,ctx)['support']
            if not enabled(ctx) or len(bag)>=6:return False
            bag.append(effect)
        elif not discard and not add_gear(s,ctx,POTION+effect,raynor_reward=str(key).startswith("commander:hyperion:")):return False
        from slay_expedition import records
        history=records(s,ctx)['battle_supplies'].setdefault('history',{}).setdefault(str(key),{})
        history['potion_received']=not discard;history['potion_abandoned']=discard
        rewards.pop(str(key));return True
    return transaction(s,ctx,action)

def open_stored(manager):
    from worlds.sc2 import slay_the_starcraft as s
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.popup import Popup
    from kivy.metrics import dp
    from slay_expedition import lang
    from slay_adventure_gear import gear,title,POTION,use_potion,icon_path
    from slay_command_ui import control,label
    from slay_room_ui import heading,choices,reward_card
    from slay_theme import panel
    data=gear(s,manager.ctx)
    root=BoxLayout(orientation='vertical',padding=dp(14),spacing=dp(8));panel(root)
    heading(root,'chest',subtitle=lang('Free a slot to collect · Existing consumables are never replaced','腾出消耗品栏后领取 · 不会替换已有消耗品'))
    pop=Popup(title=lang('Unclaimed Consumables','待领取消耗品'),content=root,size_hint=(.88,.82))
    manager.slay_stored_potions_popup=pop
    def refresh():
        pop.dismiss();manager.slay_gear_signature=None;manager.slay_chart_buttons=();manager.build_mission_table(0)
        open_stored(manager)
    from kivy.uix.scrollview import ScrollView
    rewards_scroll=ScrollView();rewards_box=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(6));rewards_box.bind(minimum_height=rewards_box.setter('height'));rewards_scroll.add_widget(rewards_box);root.add_widget(rewards_scroll)
    for key,effect in list(stored(s,manager.ctx).items()):
        row=BoxLayout(size_hint_y=None,height=dp(40),spacing=dp(8))
        row.add_widget(label(title(s,POTION+effect),halign='left'))
        b=control(lang('Collect','领取'),lambda _,key=key:collect_potion(s,manager.ctx,key) and refresh(),size_hint_x=None,width=dp(90));b.disabled=not __import__('slay_adventure_gear').consumable_room(s,manager.ctx,effect);row.add_widget(b)
        row.add_widget(control(lang('Abandon','放弃'),lambda _,key=key:collect_potion(s,manager.ctx,key,True) and refresh(),size_hint_x=None,width=dp(90)))
        rewards_box.add_widget(row)
    if not stored(s,manager.ctx):root.add_widget(label(lang('All rewards collected','暂无待领取消耗品')))
    if len(data['potions'])>=data['capacity']:
        root.add_widget(label(lang('Prepare an existing consumable for the next compatible battle to free a slot:','可准备一瓶已有消耗品用于下一场兼容战斗，腾出栏位：'),size_hint_y=None,height=dp(40)))
        from kivy.uix.scrollview import ScrollView
        scroll=ScrollView();bank=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(6));bank.bind(minimum_height=bank.setter('height'));scroll.add_widget(bank);root.add_widget(scroll)
        for index,effect in enumerate(data['potions']):
            bank.add_widget(control(title(s,POTION+effect),lambda _,i=index:use_potion(manager.ctx,i) and refresh(),size_hint_y=None,height=dp(36)))
    root.add_widget(control(lang('Return to route · Keep unclaimed rewards','返回航线 · 保留待领取奖励'),lambda _:pop.dismiss(),size_hint_y=None,height=dp(38)))
    pop.bind(on_dismiss=lambda *_:setattr(manager,'slay_stored_potions_popup',None));pop.open()
