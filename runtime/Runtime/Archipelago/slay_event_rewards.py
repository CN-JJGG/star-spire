"""Persisted named event rewards, using the central acquisition hook."""
from slay_balance import base_price,related,associated

def prepare(s,ctx,option,rng):
    if not option.get('units'):return
    from slay_relic_expansion import technologies_catalog
    table=s._item_table();parents=set(option.get('tech_parents',[]))
    family=associated(s,parents)
    # Expanded parent groups also include infantry-wide and mercenary-wide
    # upgrades. These rewards require a direct unit parent, not such groups.
    pool=sorted(n for n in technologies_catalog(s) if getattr(table[n],'parent',None) in family
                and related(s,n,parents) and not s._is_general_upgrade_item(n) and not s._is_explicit_race_global_upgrade(n))
    count=int(option.get('random_tech_count',0))
    selected=rng.sample(pool,min(count,len(pool)))
    names=option['units']+option.get('fixed_techs',[])+selected
    missing=[n for n in names if n not in table]
    if missing:raise ValueError('Unknown event item: '+', '.join(missing))
    option['reward_items']=list(dict.fromkeys(names))
    option['rolled_techs']=selected

def missing_requirements(s,ctx,option):
    counts=s._logic_owned_item_counts(ctx)
    return [n for n in option.get('requires_units',[]) if counts.get(n,0)<=0]

def preview(s,ctx,option):
    if option.get('resolved'):return option.get('granted_items',[]),option.get('converted_items',[]),int(option.get('conversion_credits',0))
    counts=s._logic_owned_item_counts(ctx);names=option.get('reward_items',[])
    duplicate=[n for n in names if counts.get(n,0)>0]
    return [n for n in names if n not in duplicate],duplicate,sum(int(base_price(s,n) or s.price_for_item(n,None)) for n in duplicate)

def grant(s,ctx,option):
    from slay_expedition import grant as acquire
    # resolved is marked by the caller before this transaction step; preview
    # ownership afresh so a relic acquisition while browsing cannot duplicate it.
    probe=dict(option,resolved=False)
    names,duplicate,credits=preview(s,ctx,probe)
    acquire(s,ctx,names)
    rooms=s.state(ctx).setdefault('rooms',{})
    rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+credits
    option.update(granted_items=names,converted_items=duplicate,conversion_credits=credits)

def plain_text(s,ctx,option):
    from slay_events import lang
    from slay_zhcn import tr
    names=option.get('reward_items',[])
    text=lang('Rewards: ','奖励：')+'，'.join(tr(s.shop_entry_display_name(n)) for n in names)
    if ctx is not None:
        _,duplicates,credits=preview(s,ctx,option)
        if duplicates:text+='\n'+lang('Owned rewards convert to ','已有奖励折算为 ')+str(credits)+lang(' credits',' 军费')
    return text
