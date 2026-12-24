"""Shared relic pools and supply choices."""
import random
from slay_expedition import records,transaction

def pool(s,ctx,quality=None,include_initial=False,legendary=False,race=None,minimum=0,ignore_races=False):
    from slay_adventure_gear import available_catalog,effect_parts,random_relic_allowed
    data=records(s,ctx).get('gear',{})
    owned=set(data.get('relics',[]))
    effects=set(s.state(ctx).get('permanent_blessings',[]))|set(s.state(ctx).get('permanent_boons',[]))
    result=[]
    for effect,row in available_catalog(ctx,'relic',include_initial=include_initial,include_legendary=legendary,ignore_races=ignore_races).items():
        if effect in owned or not random_relic_allowed(effect):continue
        parts=effect_parts(effect)
        if parts and all(part in effects for part in parts):continue
        q=int(row.get('quality',1))
        if quality is not None and q!=quality or q<minimum:continue
        if row.get('unit_relic') and (quality is not None or minimum or legendary):continue
        if row.get('initial_only') and not include_initial:continue
        if race and race not in row.get('relic_races',[]):continue
        result.append(effect)
    return sorted(result)

QUALITY_WEIGHTS={1:50,2:35,3:10,4:5}

def weighted_relics(rng,candidates,count):
    """Roll quality first, then a distinct relic; renormalize exhausted tiers."""
    from slay_adventure_gear import catalog_entry
    buckets={q:[] for q in QUALITY_WEIGHTS}
    for effect in dict.fromkeys(candidates):
        entry=catalog_entry('relic::'+effect)
        q=4 if entry.get('unit_relic') else int(entry.get('quality',1))
        if q in buckets:buckets[q].append(effect)
    chosen=[]
    for _ in range(count):
        tiers=[q for q,pool in buckets.items() if pool]
        if not tiers:break
        q=rng.choices(tiers,[QUALITY_WEIGHTS[q] for q in tiers],k=1)[0]
        pick=rng.choice(buckets[q]);buckets[q].remove(pick);chosen.append(pick)
    return chosen


def choose(s,ctx,key,count=3,exclude=()):
    """Persist offers before display; retain valid choices after reopening."""
    store=s.state(ctx).setdefault('rooms',{}).setdefault('relic_offers',{})
    eligible=pool(s,ctx,include_initial=False)
    from slay_adventure_gear import catalog_entry
    eligible=[e for e in eligible if not catalog_entry('relic::'+e).get('unit_relic') and catalog_entry('relic::'+e).get('quality')!=5]
    avoid={e.removeprefix('relic::') for e in exclude}
    remaining=[e for e in eligible if e not in avoid]
    if len(remaining)>=min(count,len(eligible)):eligible=remaining
    saved=store.get(key,{})
    kept=list(dict.fromkeys(e for e in saved.get('options',[]) if e in eligible))[:count]
    rng=random.Random(f"{ctx.slay_config.get('run_seed')}:relic-choice:{key}")
    remaining=[e for e in eligible if e not in kept]
    kept+=weighted_relics(rng,remaining,count-len(kept))
    if saved.get('options')!=kept:
        store[key]={'options':kept};s._persist_state(ctx)
    return ['relic::'+e for e in kept]

def cache_credits(s,ctx,mid):
    rooms=s.state(ctx).setdefault('rooms',{})
    key=f"{ctx.slay_config.get('game_mode')}:"+str(mid)
    if __import__('slay_expedition').enabled(ctx):
        if mid in records(s,ctx).get('cache_entered',[]):return
        __import__('slay_expedition').enter_cache(ctx,mid);return
    entered=rooms.setdefault('relic_cache_credits',[])
    if key not in entered:
        entered.append(key);rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+__import__('slay_expedition').cache_amount(s.node(ctx,mid) or {});s._persist_state(ctx)

def chest_offers(s,ctx,mid):
    if (s.node(ctx,mid) or {}).get('room_type')!='chest' or not s.can_launch(ctx,mid):return []
    cache_credits(s,ctx,mid)
    from slay_adventure_gear import supply_offers
    return supply_offers(s,ctx,mid)['offers']

def install(s):
    if getattr(s,'_relic_rewards_installed',False):return
    s._relic_rewards_installed=True
    import slay_features
    slay_features.chest_offers=lambda ctx,mid:chest_offers(s,ctx,mid)
    original_claim=slay_features.claim_chest
    def claim_chest(ctx,mid,name):
        if name is not None:return original_claim(ctx,mid,name)
        if (s.node(ctx,mid) or {}).get('room_type')!='chest' or not s.can_launch(ctx,mid) or chest_offers(s,ctx,mid):return False
        def action():
            if s.endless_mode(ctx):
                s.state(ctx)['endless']['selected']=mid
                return s.complete_endless_mission(ctx,mid,s.state(ctx)['endless']['floor'])
            __import__('slay_expedition').complete_room(s,ctx,mid)
            return True
        return transaction(s,ctx,action)
    slay_features.claim_chest=claim_chest
