"""Relic acquisition, mission-scoped technologies and deterministic reward hooks."""
import random
from functools import lru_cache
from collections import Counter
from slay_expedition import records

# The bit order is the wire contract with APRogueRelicExpansion.galaxy.
NATIVE=('ship_deck','helm','armguard','goblin_horn','gold_paper','pen_nib',
        'shiny_lipstick','mini_cannon','candlestick','chandelier','permafrost',
        'ice','orichalcum','anchor','lantern','backpack','happy_flower',
        'centennial_blocks','red_mask','marble_bag','striking_dummy')

NATIVE2=('empty_bottle','light_pack','stopwatch','whistle','black_box',
         'anvil','old_compass','lightning_rod','gilded_pocket_watch','single_ticket')

NATIVE3=('oil_can','bandage','searchlight','rivets','backup_battery','pacemaker',
         'bronze_bell','twin_dagger','telescope','goggles','flare','gold_medal',
         'hourglass','balance_scale','windup_frog','worn_oar','the_boot','paperclip',
         'broken_watch','countdown_bomb','red_blue_glasses','hard_hat','old_shoelace',
         'lucky_clover','piggy_stamp','full_lunchbox')

NATIVE4=('heat_pack','old_gloves','knee_pad','copper_bell','glass_marble',
         'storm_lantern','iron_chain','hand_warmer','folding_fan','tin_bucket',
         'copper_weight','broken_pencil','empty_birdcage','old_dog_tag','signal_lamp',
         'old_molt','spore_sac','refractor_lens','psi_hilt','old_canteen',
         'rusty_badge','mycelium_jar','megaphone','brass_epaulet','artillery_rule',
         'broken_fang','amber_chunk')

PICKUPS={'whetstone','war_paint','vajra','smooth_stone'}

def pickup_pending(s,c,key):
    if key not in PICKUPS or not owned(s,c,key) or key in data(s,c).get('pickup_applied',{}):return False
    if key in ('vajra','smooth_stone'):
        from slay_initial_relics import data as initial_data
        state=initial_data(s,c)
        if any(row.get('relic')==key for row in state.get('pending',[])+state.get('selections',[])):return False
    return True

def data(s,c):return records(s,c).setdefault('relic_expansion',{})

def owned(s,c,key):
    from slay_run_options import disabled_items
    return key in records(s,c).get('gear',{}).get('relics',[]) and 'relic::'+key not in disabled_items(s,c)

def rng(s,c,key):return random.Random(f"{c.slay_config.get('run_seed')}:relic-expansion:{key}")

def units(s,c,unowned=False):
    from slay_balance import unit
    counts=s._logic_owned_item_counts(c)
    if unowned:
        from slay_initial_relics import units as available
        return available(s,c)
    return sorted(n for n in counts if counts[n]>0 and unit(s,n))

def gift_structures(s):
    from slay_commanders import MENGSK_STRUCTURES, RAYNOR_STRUCTURES, PROTOSS_STRUCTURES, RACIAL_DEFENSES
    from slay_stukov_culture import BUILDINGS
    return set(s.DEFENSIVE_STRUCTURE_ITEMS).union(MENGSK_STRUCTURES,RAYNOR_STRUCTURES,
        PROTOSS_STRUCTURES,BUILDINGS,*RACIAL_DEFENSES.values(),('Nydus Worm','Echidna Worm'))


def unowned_gift_units(s,c):
    from slay_reward_roster import roster
    allowed = roster(s,c)
    if allowed is None:
        from slay_initial_relics import UNIT_TIERS
        races = set(c.slay_config.get('races') or ('terran','zerg','protoss'))
        table = s._item_table()
        allowed = {n for n in UNIT_TIERS if n in table and table[n].code is not None
                   and table[n].race.name.lower() in races}
    counts = s._logic_owned_item_counts(c)
    awarded = set(records(s,c).get('awarded',[]))
    return sorted(n for n in set(allowed)-gift_structures(s) if not counts.get(n,0) and n not in awarded)

def stage(s,name):
    """Production building, never rarity. Variants inherit their base family."""
    from worlds.sc2.item import item_groups as g
    from slay_balance import associated
    family=associated(s,{name})
    family|={n.split(' (',1)[0] for n in family}
    for level,groups in ((3,('starport_units','stargate_units')),(2,('factory_units','robo_units')),(1,('barracks_units','gateway_units'))):
        if any(family&set(getattr(g,key,())) for key in groups):return level
    zerg={1:{'Zergling','Roach','Swarm Queen','Baneling','Primal Zergling','Primal Roach'},
          2:{'Hydralisk','Aberration','Swarm Host','Infestor','Mutalisk','Corruptor','Scourge','Lurker','Impaler','Ravager','Primal Igniter','Brood Queen','Pygalisk','Primal Hydralisk','Primal Mutalisk','Primal Guardian'},
          3:{'Ultralisk','Tyrannozor','Brood Lord','Viper','Guardian','Devourer','Primal Ultralisk','Defiler'}}
    return next((level for level,pool in zerg.items() if family&pool),None)

def airborne(s,name):
    from worlds.sc2.item import item_groups as g
    from slay_balance import associated
    pool=set(g.starport_units)|set(g.stargate_units)|set(g.zerg_air_units)
    pool|={'Viper','Brood Lord','Guardian','Devourer','Primal Mutalisk','Primal Guardian','Overlord','Overseer'}
    family=associated(s,{name});family|={n.split(' (',1)[0] for n in family}
    return bool(family&pool)

def technologies(s,c,parents=None,air=None):
    from slay_initial_relics import technologies as available
    from slay_balance import related
    names=set(units(s,c) if parents is None else parents)
    if air is not None:names={n for n in names if airborne(s,n)==air}
    counts=s._logic_owned_item_counts(c);table=s._item_table()
    return [n for n in available(s,c,include_owned=True) if n in technologies_catalog(s) and related(s,n,names)
            and counts.get(n,0)<int(s._duplicate_owned_cap(n,table[n]) or 1)]

def grant_tech(s,c,key,count=1,parents=None,air=None):
    from slay_initial_relics import sample,grant_items
    chosen=[]
    for serial in range(count):
        pool=[n for n in technologies(s,c,parents,air) if n not in chosen]
        pick=sample(rng(s,c,f'{key}:{serial}'),pool,1)
        grant_items(s,c,pick);chosen+=pick
        __import__('slay_performance').invalidate(c)
    return chosen

def choice(s,c,key,names):
    # Use the existing persisted reward queue, including launch/shop gates.
    from slay_initial_relics import data as initial_data
    if names:initial_data(s,c).setdefault('pending',[]).append({'relic':key,'options':[[n] for n in names]})

def acquired(s,c,key):
    d=data(s,c)
    if key in PICKUPS:
        applied=d.setdefault('pickup_applied',{})
        if key in applied:return
        from slay_initial_relics import pending
        if key in ('vajra','smooth_stone') and any(row.get('relic')==key for row in pending(s,c)):
            applied[key]='choice_already_queued';return
        applied[key]='applied' 
    from slay_battle_supplies import completed_battles
    if key in ('prayer_wheel','white_beast','endless_candy','magnifying_glass','iou_note','empty_bottle','rusty_pocket_watch','piggy_bank','abacus','ammo_crate','blank_medal','piggy_stamp','whistle_candy'):
        d.setdefault('battle_seen',{})[key]=list(completed_battles(s,c))
        d.setdefault('battle_count',{})[key]=0
    if key=='magnifying_glass':
        cp_ledger=__import__('slay_checkpoint_cards').ledger(s,c)
        cp_ledger['bonus_charges']=int(cp_ledger.get('bonus_charges',0))+3
    elif key=='old_key':
        d['old_key_seen']=list(s.chosen_path(c))
    elif key=='mirror':
        gdata=__import__('slay_adventure_gear').gear(s,c)
        sup=gdata.get('support',[])
        if sup and len(sup)<6:
            sup.append(sup[0])
        else:
            rooms_state=s.state(c).setdefault('rooms',{})
            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+200
    elif key=='empty_lunchbox':
        d['lunchbox_seen']=[m for m in s.chosen_path(c) if (s.node(c,m) or {}).get('room_type')]
        d.setdefault('lunchbox_count',0)
    elif key=='blank_medal':
        d.setdefault('blank_medal_wins',0)
    elif key=='whistle_candy':
        d.setdefault('candy_no_shop_wins',0)
    elif key=='piggy_bank':
        d['piggy_bank_last_path_len']=len(s.chosen_path(c))
        d['piggy_bank_last_spent']=int(s.state(c).get('spent',0))
        d.setdefault('piggy_bank_stacks',0)
    elif key=='empty_bottle':
        d['empty_bottle_seen_serials']=sorted(s._potion_bank_uses(c))
    elif key=='rusty_pocket_watch':
        d['rusty_watch_seen_serials']=sorted(s._potion_bank_uses(c))
        d['rusty_watch_wins']=0
    if key in ('whetstone','war_paint'):
        # Ground/air pickup rewards can include technologies of not-yet-owned units.
        from slay_balance import unit
        parents=[n for n in s._item_table() if unit(s,n)]
        grant_tech(s,c,'pickup:'+key,3,parents,air=key=='war_paint')
    elif key in ('vajra','smooth_stone'):
        pool=[n for n in unowned_gift_units(s,c) if airborne(s,n)==(key=='smooth_stone')]
        choice(s,c,key,rng(s,c,key).sample(pool,min(3,len(pool))))
    elif key=='book_five_rings':
        # Existing technologies are the baseline; only later acquisitions count.
        d['book_progress']={}

def on_items(s,c,names,before):
    from slay_balance import unit,related
    from slay_performance import invalidate
    invalidate(c);d=data(s,c)
    for name in names:
        if owned(s,c,'plastic_fish') and (unit(s,name) or name in technologies_catalog(s)):
            rooms_state=s.state(c).setdefault('rooms',{})
            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+20
        if owned(s,c,'jukebox') and unit(s,name) and before.get(name,0)==0:
            rooms_state=s.state(c).setdefault('rooms',{})
            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+65
        if owned(s,c,'bone_shard') and name in technologies_catalog(s):
            rooms_state=s.state(c).setdefault('rooms',{})
            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+35
            cnt_bs=int(d.get('bone_shard_count',0))+1
            d['bone_shard_count']=cnt_bs
            if cnt_bs%4==0:
                d['bone_shard_minerals']=int(d.get('bone_shard_minerals',0))+500
        if owned(s,c,'thick_scale') and (str(name).startswith('dehaka_organ::') or str(name).startswith('dehaka_gene::')):
            rooms_state=s.state(c).setdefault('rooms',{})
            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+60
        if unit(s,name) and before.get(name,0)==0:
            egg={1:'molten_egg',2:'toxic_egg',3:'frozen_egg'}.get(stage(s,name))
            if egg and owned(s,c,egg):
                d['unit_serial']=int(d.get('unit_serial',0))+1
                grant_tech(s,c,f'egg:{d["unit_serial"]}:{name}',2,[name])
        elif owned(s,c,'book_five_rings') and not getattr(c,'_slay_book_grant',False):
            if name not in technologies_catalog(s):continue
            progress=d.setdefault('book_progress',{})
            for parent in units(s,c):
                if not related(s,name,{parent}):continue
                progress[parent]=int(progress.get(parent,0))+1
                if progress[parent]%4==0:
                    c._slay_book_grant=True
                    try:grant_tech(s,c,f'book:{parent}:{progress[parent]}',1,[parent])
                    finally:c._slay_book_grant=False

@lru_cache(maxsize=4)
def technologies_catalog(s):
    # Includes progressive copies, excludes race-wide weapon/armor/default abilities.
    from slay_balance import removed
    return {n for n in s._item_table() if not removed(n) and s._unit_specific_parent_names(n)
            and n not in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS|s.REDUNDANT_BASIC_STAT_UPGRADE_ITEMS
            and not __import__('slay_balance').unit(s,n)}

def sync(s,c):
    if not s.enabled(c) or not s.state_ready(c) or getattr(c,'_slay_expansion_sync',False):return
    c._slay_expansion_sync=True
    try:
        from slay_battle_supplies import completed_battles
        from slay_adventure_gear import effect_parts
        battles=completed_battles(s,c);d=data(s,c)
        from slay_performance import invalidate, persist_batch
        # Shop quotes also synchronize rewards. Only a settlement changes their inputs.
        with persist_batch(s,c,invalidate_on_exit=False):
            changed=__import__('slay_relic_rewards50').sync(s,c)
            piggy_bank_updated=False
            try:
                if __import__('slay_mengsk_statecraft').sync_progression(s,c,persist=False):
                    changed=True
            except Exception:
                invalidate(c)
                __import__('logging').getLogger('Starcraft2').exception('Mengsk statecraft sync failed')
                d = data(s,c)
            try:
                if __import__('slay_raynor_bounty').sync_victory(s,c):
                    changed=True
            except Exception:
                invalidate(c)
                # Log once per victory count while keeping failed settlements retryable.
                cycle = s.victory_count(c)
                if getattr(c, '_slay_bounty_error_cycle', None) != cycle:
                    __import__('logging').getLogger('Starcraft2').exception('Bounty settlement failed at victory %s', cycle)
                    c._slay_bounty_error_cycle = cycle
                d = data(s,c)
            if owned(s,c,'spoils_map') and not d.get('spoils_map_cashed'):
                if s.endless_mode(c):cur_act=1+int(s.state(c).get('endless',{}).get('floor',0))//4
                else:cur_act=max([int((s.node(c,m) or {}).get('act',1)) for m in [*s.current_frontier(c),*s.chosen_path(c)]],default=1)
                if cur_act>=2:
                    d['spoils_map_cashed']=True
                    rooms_state=s.state(c).setdefault('rooms',{})
                    rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+800
                    changed=True
            if owned(s,c,'stone_sword'):
                seen=d.setdefault('stone_sword_seen',list(battles))
                wins=int(d.get('stone_sword_wins',0))
                for mid in battles:
                    if mid in seen:continue
                    seen.append(mid);changed=True
                    node=(next((h for h in s.state(c).get('endless',{}).get('history',[]) if h.get('mission_id')==mid),{}) if s.endless_mode(c) else (s.node(c,mid) or {}))
                    if node.get('high_risk') or node.get('kind')=='boss' or node.get('boss'):
                        wins+=1
                d['stone_sword_wins']=wins
                if wins>=3:
                    gdata=records(s,c).get('gear',{})
                    relics=gdata.get('relics',[])
                    if 'stone_sword' in relics:
                        idx=relics.index('stone_sword')
                        relics[idx]='jade_sword'
                        gdata.get('relic_effect_ownership',{}).pop('stone_sword',None)
                        permanent=s.state(c).setdefault('permanent_blessings',[])
                        boons=s.state(c).setdefault('permanent_boons',[])
                        parts=effect_parts('jade_sword')
                        gdata.setdefault('relic_effect_ownership',{})['jade_sword']=[e for e in parts if e not in permanent and e not in boons]
                        for e in parts:
                            if e.startswith('boon_') and e not in boons:boons.append(e)
                            elif not e.startswith('boon_') and e not in permanent:permanent.append(e)
                        d['stone_sword_awakened']=True
                        changed=True
            if owned(s,c,'piggy_bank'):
                chosen=list(s.chosen_path(c))
                cur_spent=int(s.state(c).get('spent',0))
                last_len=int(d.get('piggy_bank_last_path_len',len(chosen)))
                last_spent=int(d.get('piggy_bank_last_spent',cur_spent))
                if len(chosen)>last_len:
                    if cur_spent<=last_spent:
                        d['piggy_bank_stacks']=int(d.get('piggy_bank_stacks',0))+(len(chosen)-last_len)
                    d['piggy_bank_last_path_len']=len(chosen)
                    d['piggy_bank_last_spent']=cur_spent
                    piggy_bank_updated=True
                elif cur_spent!=last_spent:
                    d['piggy_bank_last_spent']=cur_spent
                    piggy_bank_updated=True
            if owned(s,c,'rusty_pocket_watch'):
                seen=d.setdefault('battle_seen',{}).setdefault('rusty_pocket_watch',list(battles))
                prev_uses=set(d.setdefault('rusty_watch_seen_serials',sorted(s._potion_bank_uses(c))))
                cur_uses=set(s._potion_bank_uses(c))
                wins=int(d.get('rusty_watch_wins',0))
                for mid in battles:
                    if mid in seen:continue
                    seen.append(mid);changed=True
                    if not (cur_uses - prev_uses):
                        wins+=1
                    prev_uses=set(cur_uses)
                d['rusty_watch_seen_serials']=sorted(cur_uses)
                d['rusty_watch_wins']=wins
                if wins>=3:
                    gdata=records(s,c).get('gear',{})
                    relics=gdata.get('relics',[])
                    if 'rusty_pocket_watch' in relics:
                        relics[relics.index('rusty_pocket_watch')]='gilded_pocket_watch'
                        d['rusty_watch_awakened']=True
                        changed=True
            if owned(s,c,'empty_lunchbox'):
                seen_lb=d.setdefault('lunchbox_seen',[])
                lb_cnt=int(d.get('lunchbox_count',0))
                for m in s.chosen_path(c):
                    if m in seen_lb:continue
                    if (s.node(c,m) or {}).get('room_type'):
                        seen_lb.append(m);lb_cnt+=1;changed=True
                d['lunchbox_count']=lb_cnt
                if lb_cnt>=5:
                    relics=records(s,c).get('gear',{}).get('relics',[])
                    if 'empty_lunchbox' in relics:
                        relics[relics.index('empty_lunchbox')]='full_lunchbox'
                        d['lunchbox_awakened']=True;changed=True
            if owned(s,c,'old_key'):
                seen_ok=d.setdefault('old_key_seen',[])
                for m in s.chosen_path(c):
                    if m in seen_ok:continue
                    rt_kind=(s.node(c,m) or {}).get('room_type')
                    if rt_kind in ('chest','supply'):
                        seen_ok.append(m);changed=True
                        _grant_old_key(s,c,m)
            if owned(s,c,'blank_medal'):
                seen=d.setdefault('battle_seen',{}).setdefault('blank_medal',list(battles))
                wins=int(d.get('blank_medal_wins',0))
                for mid in battles:
                    if mid in seen:continue
                    seen.append(mid);changed=True
                    node=(next((h for h in s.state(c).get('endless',{}).get('history',[]) if h.get('mission_id')==mid),{}) if s.endless_mode(c) else (s.node(c,mid) or {}))
                    if node.get('high_risk'):wins+=1
                d['blank_medal_wins']=wins
                if wins>=2:
                    relics=records(s,c).get('gear',{}).get('relics',[])
                    if 'blank_medal' in relics:
                        relics[relics.index('blank_medal')]='gold_medal'
                        d['blank_medal_awakened']=True;changed=True
            active=[key for key in ('prayer_wheel','white_beast','endless_candy','magnifying_glass','iou_note','empty_bottle','piggy_bank','abacus','ammo_crate','piggy_stamp','whistle_candy') if owned(s,c,key)]
            for key in active:
                seen=d.setdefault('battle_seen',{}).setdefault(key,list(battles))
                for mid in battles:
                    if mid in seen:continue
                    seen.append(mid);changed=True
                    count=d.setdefault('battle_count',{}).get(key,0)+1;d['battle_count'][key]=count
                    if key=='prayer_wheel':grant_tech(s,c,f'prayer:{mid}')
                    elif key=='endless_candy' and count%2==0:
                        pool=technologies(s,c);choice(s,c,key,rng(s,c,f'candy:{mid}').sample(pool,min(4,len(pool))))
                    elif key=='magnifying_glass' and count%2==0:
                        cp_ledger=__import__('slay_checkpoint_cards').ledger(s,c)
                        cp_ledger['bonus_charges']=int(cp_ledger.get('bonus_charges',0))+1
                    elif key=='abacus':
                        bal=s.credits(c)
                        if bal>=500:
                            rooms_state=s.state(c).setdefault('rooms',{})
                            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+min(150,bal*13//100)
                    elif key=='ammo_crate' and count%3==0:
                        _grant_random_support(s,c,f'ammo:{mid}')
                    elif key=='whistle_candy':
                        d['candy_no_shop_wins']=int(d.get('candy_no_shop_wins',0))+1
                    elif key=='piggy_stamp':
                        if _bank_minerals_over_4000(s,c):
                            rooms_state=s.state(c).setdefault('rooms',{})
                            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+200
                    elif key=='piggy_bank':
                        stacks=int(d.get('piggy_bank_stacks',0))
                        if stacks>0:
                            rooms_state=s.state(c).setdefault('rooms',{})
                            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+55*stacks
                            d['piggy_bank_stacks']=0
                    elif key=='iou_note' and s.credits(c)<0:
                        r=rng(s,c,f'iou:{mid}')
                        from slay_adventure_gear import available_catalog,add_gear
                        pool=sorted(p for p in available_catalog(c,'potion') if p not in ('combat_20','combat_21'))
                        if pool:
                            effect=r.choice(pool)
                            received=add_gear(s,c,'potion::'+effect)
                            if not received:
                                records(s,c).setdefault('battle_supplies',{'claimed':[],'offers':{}}).setdefault('stored_potions',{})[f'{mid}:iou']=effect
                    elif key=='empty_bottle':
                        prev_uses=set(d.setdefault('empty_bottle_seen_serials',[]))
                        cur_uses=set(s._potion_bank_uses(c))
                        used_support=len(cur_uses - prev_uses)
                        d['empty_bottle_seen_serials']=sorted(cur_uses)
                        if used_support>0:
                            rooms_state=s.state(c).setdefault('rooms',{})
                            rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+40*used_support
                    elif key=='white_beast':
                        r=rng(s,c,f'statue:{mid}')
                        from slay_adventure_gear import available_catalog,add_gear
                        pool=sorted(p for p in available_catalog(c,'potion') if p not in ('combat_20','combat_21'))
                        if r.randrange(100)<70 and pool:
                            effect=r.choice(pool)
                            received=add_gear(s,c,'potion::'+effect)
                            if not received:
                                records(s,c).setdefault('battle_supplies',{'claimed':[],'offers':{}}).setdefault('stored_potions',{})[f'{mid}:statue']=effect
                            d.setdefault('statue_rewards',{})[str(mid)]=effect
            if changed:
                __import__('slay_adventure_shop').defer_reward_stock(s,c)
            if changed or piggy_bank_updated:
                s._persist_state(c)
    finally:c._slay_expansion_sync=False

def temporary(s,c,mid):
    from slay_gear_rules import mission_snapshot
    snapshot=mission_snapshot(s,c,mid)
    return snapshot.get('expansion_tech',[]) if snapshot else []

def mutation_severity(s,c,mid):
    return sum(int(s.GOLDEN_GOOSE_MUTATIONS.get(str(m),1)) for m in s._effective_mutations(c,mid))

def _grant_random_support(s,c,seed_key):
    r=rng(s,c,seed_key)
    from slay_adventure_gear import available_catalog,add_gear
    pool=sorted(p for p in available_catalog(c,'potion') if p not in ('combat_20','combat_21'))
    if not pool:return None
    effect=r.choice(pool)
    received=add_gear(s,c,'potion::'+effect)
    if not received:
        records(s,c).setdefault('battle_supplies',{'claimed':[],'offers':{}}).setdefault('stored_potions',{})[seed_key]=effect
    return effect

def _grant_old_key(s,c,mid):
    rooms_state=s.state(c).setdefault('rooms',{})
    rooms_state['credit_bonus']=int(rooms_state.get('credit_bonus',0))+160
    if rng(s,c,f'oldkey:{mid}').randrange(100)<50:
        _grant_random_support(s,c,f'oldkey:{mid}:sup')

def _bank_minerals_over_4000(s,c):
    import os
    import xml.etree.ElementTree as ET
    from pathlib import Path
    token=s.test_potion_run_token(c) if hasattr(s,'test_potion_run_token') else 0
    if not token:return False
    roots=[Path.home()/'Documents'/'StarCraft II']
    for env in ('USERPROFILE','OneDrive','OneDriveConsumer'):
        base=os.environ.get(env,'')
        if base:roots.append(Path(base)/'Documents'/'StarCraft II')
    for root in roots:
        if not root.is_dir():continue
        try:
            for bank in root.rglob('APTestPotion.SC2Bank'):
                try:
                    tree=ET.parse(bank)
                    for sec in tree.getroot().findall('Section'):
                        if sec.attrib.get('name')=='RelicStats':
                            for key in sec.findall('Key'):
                                if key.attrib.get('name')=='MineralsOver4000':
                                    val=key.find('Value')
                                    if val is not None and int(val.attrib.get('int',0))==token:
                                        return True
                except Exception:continue
        except Exception:continue
    return False

def full_tech_units(s,c,mid=None):
    from slay_commanders import recruit_roster, recruitment_id
    from slay_features import related_tech
    from slay_local_item_ids import RESEARCH_NAMES
    # Match the armory's owned icons, including commander-specific tech links.
    roster = set(recruit_roster(s, recruitment_id(c.slay_config)))
    owned = set(units(s,c))
    owned.update(n for n,count in s._logic_owned_item_counts(c).items() if count > 0 and n in roster)
    from slay_raynor_bar import armory_grants
    extra = armory_grants(s,c,mid)
    if mid is not None:
        extra.update(temporary(s,c,mid))
    for parent in sorted(owned - gift_structures(s)):
        rows = [(name, level) for name,level in related_tech(c,parent) if name not in RESEARCH_NAMES]
        if rows and all(level > 0 or name in extra for name,level in rows):
            yield parent


def full_tech_unit_count(s,c,mid=None):
    return sum(1 for _ in full_tech_units(s,c,mid))

def combat_unit_count(s,c):
    from slay_balance import unit
    from slay_commanders import recruit_roster, recruitment_id
    from slay_run_options import disabled_items
    counts=s._logic_owned_item_counts(c)
    disabled=set(disabled_items(s,c))
    structures=gift_structures(s)
    roster=set(recruit_roster(s,recruitment_id(getattr(c,'slay_config',{}))))
    return sum(1 for name,count in counts.items() if count>0 and name not in disabled and name not in structures
               and (name in roster or unit(s,name)))

def specimen_sets(s,c,keys=None):
    from slay_adventure_gear import effect_quality
    if keys is None:
        keys={key for key in records(s,c).get('gear',{}).get('relics',()) if owned(s,c,key)}
    counts=Counter(effect_quality(s,key) for key in set(keys))
    return min(4,counts[1],counts[2],counts[3])


def punch_card(s,c,previous=None,current=None):
    if not owned(s,c,'spire_16'):return
    d=data(s,c)
    count=1
    if current is not None:
        # A copy already stamped on another host cannot be farmed by dragging it back.
        def totals(groups):
            return Counter(key for slots in groups.values() for key in slots.values() if key)
        peak=d.setdefault('organ_peak',{})
        before=totals(previous)
        after=totals(current)
        count=0
        for key in before.keys() | after.keys():
            old=max(before[key],int(peak.get(key,0)))
            count+=max(0,after[key]-old)
            peak[key]=max(old,after[key])
    if count:d['punches']=int(d.get('punches',0))+count


def rerolled(s,c):
    if owned(s,c,'spire_13'):
        d=data(s,c)
        d['notepad']=min(3+d.get('field_spent',{}).get('notepad',0),int(d.get('notepad',0))+1)


def settle50(s,c,mid,rerolls=0):
    # Only consume the stacks actually frozen for this launch. Post-victory
    # checkpoint redraws and recruiting can be processed before the next sync.
    d=data(s,c)
    pending=d.pop('field_spent',{})
    for key,count in pending.items():
        d[key]=max(0,int(d.get(key,0))-count)


def field_command(s,c,mid,keys,freeze=False):
    if not any(key.startswith('spire_') for key in keys):return ''
    from slay_relic_shop50 import lamp_minerals
    d=data(s,c)
    notes=min(3,int(d.get('notepad',0))) if 'spire_13' in keys else 0
    punches=int(d.get('punches',0)) if 'spire_16' in keys else 0
    if freeze:
        d['field_spent']={'notepad':notes,'punches':punches}

    minerals=notes*130+punches*260+(lamp_minerals(s,c) if 'spire_10' in keys else 0)
    gas=punches*130
    active={i for i in (15,17,18,20,21,*range(23,45),48,49,50) if f'spire_{i:02}' in keys}
    if 17 in active and len(set(filter(None,records(s,c).get('gear',{}).get('support',[])[:6])))<3:active.remove(17)
    sets=specimen_sets(s,c,keys) if 20 in active else 0
    if 'spire_45_plus' in keys:active.add(45)
    if 'spire_46_plus' in keys:
        minerals+=520
        gas+=260
        node=s.node(c,mid) or {}
        from slay_boss_factors import is_boss
        if node.get('high_risk') or node.get('kind')=='boss' or is_boss(node,c.slay_config):active.add(46)
    if not active and not minerals and not gas:return ''
    # Character N is relic N. No signed integer overflow or dependence on pool sorting.
    flags=''.join('1' if i in active else '0' for i in range(1,51))
    return f'?SpireField {flags} {minerals} {gas} {sets}'


def prepare(s,c,mid):
    __import__('slay_relic_rewards50').prepare(s,c,mid)
    from slay_gear_rules import mission_snapshot,mission_scope
    snapshot=mission_snapshot(s,c,mid)
    if snapshot is None:return
    keys={e['name'][7:] for e in snapshot.get('sources',[]) if e['name'].startswith('relic::')}
    d=data(s,c)
    if 'field50' not in snapshot:
        snapshot['field50']=field_command(s,c,mid,keys,freeze=True)
    if 'expansion_tech' not in snapshot:
        from slay_gear_rules import launch_mission
        race=launch_mission(c,mid).race.name.lower()
        table=s._item_table()
        parents=[n for n in units(s,c) if table[n].race.name.lower()==race]
        pool=technologies(s,c,parents)
        # Flint Drill grants random unit technologies for the mission only.
        picks=rng(s,c,f'drill:{mid}:{mission_scope(s,c,mid)}').sample(pool,min(3,len(pool))) if 'gravel_drill' in keys else []
        snapshot['drill_tech']=list(picks)
        candy_stacks=min(3,int(d.get('candy_no_shop_wins',0))//2) if 'whistle_candy' in keys else 0
        candy_pool=[n for n in pool if n not in picks]
        candy_picks=rng(s,c,f'wcandy:{mid}:{mission_scope(s,c,mid)}').sample(candy_pool,min(candy_stacks,len(candy_pool))) if candy_stacks>0 else []
        snapshot['candy_tech']=list(candy_picks)
        picks+=candy_picks
        if 'ice' in keys:
            picks+= [n for n in pool if 'stim' in n.lower()]
        snapshot['expansion_tech']=list(dict.fromkeys(picks))
    if 'old_compass' in keys and d.get('old_compass_pending') and 'old_compass' not in snapshot:
        d['old_compass_pending']=False
        snapshot['old_compass']=True
    if 'light_pack' in keys and 'light_pack_empty' not in snapshot:
        from slay_adventure_gear import gear
        gdata=gear(s,c)
        snapshot['light_pack_empty']=min(6,max(0,6-len(gdata.get('support',[]))))
    if 'relic4_frozen' not in snapshot:
        from slay_adventure_gear import gear as _gear_fn
        gdata=_gear_fn(s,c)
        sup=list(gdata.get('support',[]))
        snapshot['copper_weight_full']=(len(sup)>=6)
        snapshot['old_dog_tag_active']=('combat_5' in sup)
        b_min=0;b_gas=0
        if 'abacus_bead' in keys and int(s.credits(c))>=500:
            b_min+=500;b_gas+=200
        if 'warp_stone' in keys:
            from slay_commanders import unity
            uc=unity(s,c,mid)
            sets=min(10,min(uc.get('aiur',0),uc.get('nerazim',0),uc.get('taldarim',0),uc.get('purifier',0)))
            b_min+=100*sets;b_gas+=50*sets
        if 'red_inkpad' in keys and int(d.get('red_inkpad_minerals',0))>0:
            b_min+=int(d.get('red_inkpad_minerals',0))
            d['red_inkpad_minerals']=0
        if 'bone_shard' in keys and int(d.get('bone_shard_minerals',0))>0:
            b_min+=int(d.get('bone_shard_minerals',0))
            d['bone_shard_minerals']=0
        rg_cnt=0
        if 'artillery_rule' in keys:
            from slay_commanders import imperial_permissions
            owned_map=s._logic_owned_item_counts(c)
            rg_cnt=min(5,sum(1 for gname in imperial_permissions() if owned_map.get(gname,0)>0))
        dh_org=0
        if 'amber_chunk' in keys:
            try:
                import slay_dehaka_genetics as _dg
                dg_data=_dg.state(s,c)
                eq=_dg.equipped_module_counts(dg_data)
                mods=_dg.modules_by_id()
                dh_org=min(10,sum(int(cnt) for mid_k,cnt in eq.items() if cnt>0 and mods.get(mid_k,{}).get('kind')=='organ'))
            except Exception:
                dh_org=0
        snapshot['relic4_bonus_minerals']=b_min
        snapshot['relic4_bonus_vespene']=b_gas
        snapshot['relic4_rg_count']=rg_cnt
        snapshot['relic4_dh_organs']=dh_org
        snapshot['relic4_frozen']=True
    d['signpost_last_was_event']=False
    records(s,c)['expansion_active']={'mid':int(mid),'scope':mission_scope(s,c,mid)}

def native_commands(s,c,mid):
    from slay_gear_rules import mission_snapshot,sources
    snap=mission_snapshot(s,c,mid)
    entries=snap['sources'] if snap else sources(s,c,mid)
    keys={e['name'][7:] for e in entries if e['name'].startswith('relic::')}
    mask=sum(1<<i for i,key in enumerate(NATIVE) if key in keys)
    commands=[f'?SlayRelics {mask}']
    mask2=sum(1<<i for i,key in enumerate(NATIVE2) if key in keys)
    if mask2:
        d=data(s,c)
        empty_slots=int(snap.get('light_pack_empty',0)) if snap and 'light_pack_empty' in snap else 0
        if 'light_pack' in keys and not (snap and 'light_pack_empty' in snap):
            from slay_adventure_gear import gear
            gdata=gear(s,c)
            empty_slots=min(6,max(0,6-len(gdata.get('support',[]))))
        anvil_count=min(8,full_tech_unit_count(s,c,mid)) if 'anvil' in keys else 0
        mut_sev=mutation_severity(s,c,mid) if 'lightning_rod' in keys else 0
        compass=1 if ('old_compass' in keys and (snap.get('old_compass') if snap else d.get('old_compass_pending'))) else 0
        ticket_buff=1 if ('single_ticket' in keys and combat_unit_count(s,c)<=8) else 0
        commands.append(f'?SlayRelics2 {mask2} {empty_slots} {anvil_count} {mut_sev} {compass} {ticket_buff} 0')
    mask3=sum(1<<i for i,key in enumerate(NATIVE3) if key in keys)
    if mask3:
        commands.append(f'?SlayRelics3 {mask3}')
    def _n4_active(key):
        if key not in keys:return False
        if key=='copper_weight':
            if snap and 'copper_weight_full' in snap:return bool(snap['copper_weight_full'])
            from slay_adventure_gear import gear as _g4
            return len(_g4(s,c).get('support',[]))>=6
        if key=='old_dog_tag':
            if snap and 'old_dog_tag_active' in snap:return bool(snap['old_dog_tag_active'])
            from slay_adventure_gear import gear as _g4
            return 'combat_5' in _g4(s,c).get('support',[])
        return True
    mask4=sum(1<<i for i,key in enumerate(NATIVE4) if _n4_active(key))
    b_min=int(snap.get('relic4_bonus_minerals',0)) if snap else 0
    b_gas=int(snap.get('relic4_bonus_vespene',0)) if snap else 0
    rg_cnt=int(snap.get('relic4_rg_count',0)) if snap else 0
    dh_org=int(snap.get('relic4_dh_organs',0)) if snap else 0
    if mask4 or b_min or b_gas:
        commands.append(f'?SlayRelics4 {mask4} {b_min} {b_gas} {rg_cnt} {dh_org}')
    field=snap['field50'] if snap and 'field50' in snap else field_command(s,c,mid,keys)
    if field:commands.append(field)
    if c.slay_config.get('nightmare'):
        if not field:commands.append('?SpireField '+'0'*50+' 0 0 0')
        commands.extend(__import__('slay_seven').commands(s,c,mid,keys))
    if 'mini_cannon' in keys:
        full=[]
        for parent in full_tech_units(s,c,mid):
            full.extend(native_types(parent))
        chunk='?SlayRelicFull'
        for link in sorted(set(full)):
            if len((chunk+' '+link).encode('utf-8'))>210:
                commands.append(chunk);chunk='?SlayRelicFull'
            chunk+=' '+link
        if chunk!='?SlayRelicFull':commands.append(chunk)
    return commands

def native_types(name):
    import re
    import json
    from pathlib import Path
    mapping=json.loads((Path(__file__).parent/'slay_assets/relic_unit_types.json').read_text('utf-8'))
    aliases={'Siege Tank':['SiegeTank','SiegeTankSieged'],'Viking':['VikingFighter','VikingAssault'],
        'Hellion':['Hellion','HellionTank'],'Swarm Queen':['Queen','SwarmQueen'],
        'Brood Lord':['BroodLord'],'Battlecruiser':['Battlecruiser'],
        'Zealot':['Zealot'],'Hydralisk':['Hydralisk','HydraliskImpaler','HydraliskLurker'],
        'Baneling (Zergling)':['Baneling'],'Lurker (Hydralisk)':['LurkerMP'],
        'ZZ-14 "Zealot"':['APRogueMercZZ14'],'RI-13 "Immortal"':['APRogueMercRI13'],
        'HS-16 "Stalker"':['APRogueMercHS16']}
    values=aliases.get(name,[re.sub(r'[^A-Za-z0-9]','',name.split(' (')[0])])
    return sorted(set(mapping.get(name,[])+mapping.get(name.split(' (')[0],[])+values+['AP_'+v for v in values]))

def install(s):
    if getattr(s,'_relic_expansion_installed',False):return
    s._relic_expansion_installed=True
    import slay_adventure_gear as gear,slay_features as features,slay_initial_relics as initial
    old_award=features.award
    def award(module,c,names):
        names=list(names);before=module._logic_owned_item_counts(c).copy()
        old_award(module,c,names);on_items(module,c,names,before)
        notified=getattr(c,'_slay_expansion_purchase_awards',None)
        if notified is not None:notified.update(names)
    features.award=award
    old_purchase=s.purchase
    def purchase(c,name,**kw):
        before=s._logic_owned_item_counts(c).copy()
        previous=getattr(c,'_slay_expansion_purchase_awards',None);notified=set()
        c._slay_expansion_purchase_awards=notified
        try:result=old_purchase(c,name,**kw)
        finally:c._slay_expansion_purchase_awards=previous
        if result[0] and (name in s._item_table() or __import__('slay_balance').unit(s,name)) and name not in notified:
            on_items(s,c,[name],before);s._persist_state(c)
        if result[0] and owned(s,c,'jukebox'):
            try:
                from slay_commanders import mercenary_contracts
                if name in mercenary_contracts(s):
                    rooms_jb=s.state(c).setdefault('rooms',{})
                    extra_jb=35 if (__import__('slay_balance').unit(s,name) and before.get(name,0)==0) else 100
                    rooms_jb['credit_bonus']=int(rooms_jb.get('credit_bonus',0))+extra_jb
                    s._persist_state(c)
            except Exception:
                pass
        return result
    s.purchase=purchase
    old_sync=initial.sync_battles
    def battles(module,c):
        old_sync(module,c);sync(module,c)
    initial.sync_battles=battles
    old_commit=s.commit_mission
    def commit(c,mid):
        result=old_commit(c,mid)
        if result and not (s.node(c,mid) or {}).get('room_type'):prepare(s,c,mid);s._persist_state(c)
        return result
    s.commit_mission=commit
    old_inject=s.augment_network_items
    def inject(c,items,table):
        old_inject(c,items,table)
        active=records(s,c).get('expansion_active')
        if not active:return
        from slay_gear_rules import mission_scope
        mid=active['mid']
        if active['scope']!=mission_scope(s,c,mid):return
        counts=Counter(i.item for i in items)
        for name in temporary(s,c,mid):
            item=table.get(name)
            if item is None or item.code is None:continue
            cap=int(s._duplicate_owned_cap(name,item) or 1)
            if counts[item.code]<cap:
                items.append(s.NetworkItem(item.code,0,0,int(item.classification)));counts[item.code]+=1
    s.augment_network_items=inject
    import slay_adventure_shop as shop
    old_reveal=shop.reveal
    def reveal(module,c,mid):
        node=module.node(c,mid) or {};is_unknown=node.get('room_type') in ('mystery','merchant')
        old_reveal(module,c,mid)
        shown=records(module,c).get('encounters',{})
        # The reveal ledger is populated only on actual node entry.
        if is_unknown and str(mid) in shown:
            changed_reveal=__import__('slay_relic_rewards50').enter(module,c,mid,unknown=True)
            if owned(module,c,'prayer_beads'):
                seen=data(module,c).setdefault('beads_seen',[])
                if mid not in seen:
                    seen.append(mid)
                    from slay_balance import unit
                    grant_tech(module,c,f'beads:{mid}',parents=[n for n in module._item_table() if unit(module,n)])
                    changed_reveal=True
            if owned(module,c,'old_compass') and shown.get(str(mid))=='chest':
                seen=data(module,c).setdefault('compass_seen',[])
                if mid not in seen:
                    seen.append(mid)
                    data(module,c)['old_compass_pending']=True
                    changed_reveal=True
            if owned(module,c,'old_key') and shown.get(str(mid))=='chest':
                seen=data(module,c).setdefault('old_key_seen',[])
                if mid not in seen:
                    seen.append(mid)
                    _grant_old_key(module,c,mid)
                    changed_reveal=True
            if changed_reveal:
                module._persist_state(c)
    shop.reveal=reveal



def grant_cache_item(s,c,item):
    from slay_adventure_gear import add_gear
    inkpad=item.startswith('relic::') and owned(s,c,'red_inkpad')
    if not add_gear(s,c,item):return False
    if inkpad:inkpad_reward(s,c,1)
    return True


def inkpad_reward(s,c,count):
    if count<=0:return
    rooms=s.state(c).setdefault('rooms',{})
    d=data(s,c)
    rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+125*count
    d['red_inkpad_minerals']=int(d.get('red_inkpad_minerals',0))+200*count


def on_event_resolved(s,c,mid,record,option,rooms):
    d=data(s,c)
    act=int((s.node(c,mid) or {}).get('act',record.get('act',0)) or 0)
    if owned(s,c,'signpost'):
        rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+100
        if d.get('signpost_last_was_event') and int(d.get('signpost_last_act',-1))==act and int(d.get('signpost_relic_act',-1))!=act:
            from slay_relic_rewards import pool as _rpool
            from slay_adventure_gear import add_gear as _add_g
            cands=_rpool(s,c,quality=1)
            if cands:
                pick=rng(s,c,f'signpost:{act}:{mid}').choice(cands)
                if _add_g(s,c,'relic::'+pick):
                    d['signpost_relic_act']=act
        d['signpost_last_was_event']=True
        d['signpost_last_act']=act
    if owned(s,c,'red_inkpad'):
        gained_relics=0
        for item_n in list(option.get('items') or ()):
            if isinstance(item_n,str) and item_n.startswith('relic::'):gained_relics+=1
        if isinstance(option.get('item'),str) and option.get('item').startswith('relic::'):gained_relics+=1
        if option.get('event_relic'):gained_relics+=1
        for ex in (option.get('resolved_extra_rewards') or ()):
            if isinstance(ex.get('item'),str) and ex.get('item').startswith('relic::'):gained_relics+=1
        inkpad_reward(s,c,gained_relics)
