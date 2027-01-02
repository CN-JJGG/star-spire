"""Persisted named event rewards, using the central acquisition hook."""
from slay_balance import base_price,related,associated

CREDIT_MULTIPLIER = 2

def scale_credits(record):
    """Scale rolled awards once, including outstanding offers from earlier saves."""
    if record.get('selected') or record.get('credit_multiplier') == CREDIT_MULTIPLIER:
        return False
    for option in record['options']:
        if option.get('resolved'):
            continue
        for row in (option, *option.get('resolved_extra_rewards', ()), option.get('fallback_bonus', {})):
            for field in ('gain', 'actual_gain', 'credits', 'overflow_credits', 'potion_overflow_credits',
                          'unit_fallback_credits', 'reward_fallback_credits'):
                if row.get(field, 0) > 0:
                    row[field] *= CREDIT_MULTIPLIER
    record['credit_multiplier'] = CREDIT_MULTIPLIER
    return True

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

def repair_saved_research(s, ctx, key, options):
    """Revalidate unresolved random offers, leaving named unit packages and history intact."""
    import random
    from slay_expedition import reward_pool, UNIT_CATEGORIES
    from slay_unit_removal import orphaned_technology
    pool = None
    for option in options:
        extras = option.get('resolved_extra_rewards', ())
        slots = [(option, 'item'), (option, 'unit_fallback_item')] + [(ex, 'item') for ex in extras]
        used = {row.get(field) for row, field in slots}
        for index, (row, field) in enumerate(slots):
            if not orphaned_technology(s, ctx, row.get(field)):
                continue
            if pool is None:
                pool = sorted(n for n in reward_pool(s, ctx) if s.shop_category_for_item(n,ctx) not in UNIT_CATEGORIES)
            choices = [n for n in pool if n not in used]
            rng = random.Random(f"{ctx.slay_config.get('run_seed')}:event-research:{key}:{option['id']}:{index}")
            row[field] = rng.choice(choices) if choices else None
            if choices:
                used.add(row[field])
            elif field == 'unit_fallback_item':
                row['unit_fallback_credits'] = int(row.get('fallback_bonus', {}).get('credits', 150 * CREDIT_MULTIPLIER))
            elif row is option:
                amount = int(row.get('overflow_credits') or 120 * CREDIT_MULTIPLIER)
                row.update(gain=amount, actual_gain=amount, cost=0)
            else:
                row.update(kind='credits', credits=int(row.get('overflow_credits') or 120 * CREDIT_MULTIPLIER))
    return pool is not None


def missing_requirements(s,ctx,option):
    counts=s._logic_owned_item_counts(ctx)
    return [n for n in option.get('requires_units',[]) if counts.get(n,0)<=0]

def preview(s,ctx,option):
    if option.get('resolved'):return option.get('granted_items',[]),option.get('converted_items',[]),int(option.get('conversion_credits',0))
    counts=s._logic_owned_item_counts(ctx);names=option.get('reward_items',[])
    duplicate=[n for n in names if counts.get(n,0)>0]
    credits=sum(int(base_price(s,n) or s.price_for_item(n,None)) for n in duplicate)
    return [n for n in names if n not in duplicate],duplicate,credits * CREDIT_MULTIPLIER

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
