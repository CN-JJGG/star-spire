"""Persistent shop offers: independent race technology and general quotas."""
from contextlib import contextmanager
from functools import cache
import random

VERSION = 'shared-technology-343-iron-two-20261021'
# Keep the established RNG identity so unit offers and saved seeds stay stable.
TECHNOLOGY_QUOTA_VERSION = 'racial-research-v4'


@contextmanager
def stock_scope(ctx):
    """Offer generation ignores transaction allowances and stale stock parents."""
    before = getattr(ctx, '_slay_building_stock', False)
    ctx._slay_building_stock = True
    try:
        yield
    finally:
        ctx._slay_building_stock = before


def sample(rng, names, count, previous=()):
    names = sorted(set(names))
    count = min(max(0, count), len(names))
    fresh = [n for n in names if n not in previous]
    chosen = rng.sample(fresh, min(count, len(fresh)))
    return chosen + rng.sample([n for n in names if n not in chosen], count - len(chosen))


def sample_technology_stock(s, rng, names, count, previous=()):
    from slay_item_quality import grade
    normal, legendary = [], []
    for name in sorted(set(names)):
        (legendary if grade(s, name) == 5 else normal).append(name)
    result = []
    for _ in range(min(count, len(normal) + len(legendary))):
        bucket = legendary if legendary and (not normal or rng.randrange(100) == 0) else normal
        choices = [name for name in bucket if name not in previous]
        name = rng.choice(choices or bucket)
        result.append(name)
        bucket.remove(name)
    return result


def local_specs():
    from slay_royal_guard import specs
    from slay_scavengers import specs as scavenger_specs
    return {**specs(), **scavenger_specs(), **__import__('slay_protoss_expansion').specs()}


def royal_preview(s, ctx, name, table, specs=None):
    """Local code=None technology offers retain their real purchase parent gate."""
    from slay_commanders import track_allowed
    from slay_run_options import disabled_items, shop_race_allowed
    row = (local_specs() if specs is None else specs).get(name)
    if not row or row['kind'] == 'unit':
        return False
    from slay_royal_guard import specs as royal_specs, purchase_prerequisites
    return bool((name not in royal_specs() or purchase_prerequisites(s, ctx, name))
                and s.purchased_count(ctx, name) < row['max_level']
                and not s._is_deprecated_item(name, table.get(name))
                and name not in disabled_items(s, ctx)
                and track_allowed(s, ctx, name) and shop_race_allowed(s, ctx, name))


def offerable(s, ctx, name):
    """Eligibility for an inventory slot, independent of remaining purchases."""
    with stock_scope(ctx):
        return s.can_buy_shop_item(ctx, name) or royal_preview(s, ctx, name, s._item_table())


def technology_bucket(s, ctx, name, table, owned, races):
    """Classify research independently of the player roster for stock migration."""
    from slay_commanders import recruitment_id, facility_exclusive
    if recruitment_id(ctx.slay_config) and facility_exclusive(s,name):return None
    if name == s.PROTOSS_CONTRACTS or name in getattr(s, 'RETIRED_STORE_RESEARCH', ()):
        return None
    if (s._is_kerrigan_item(name, table.get(name)) or s._is_spear_item(name, table.get(name))
            or s._is_nova_campaign_item(name, table.get(name))):
        return None
    category = s.shop_category_for_item(name, ctx, owned)
    race = s._item_race_key(name)
    if (category=='General Upgrades' or s._is_explicit_race_global_upgrade(name)
            or name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS):return 'general'
    if race in races and (category==race.title()+' Upgrades' and s._is_unit_specific_upgrade(name,table)
                         or category=='Mercenaries' and name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS):return race
    return None


def regular_technology(s,ctx,name,table,owned,races):
    return technology_bucket(s,ctx,name,table,owned,races) is not None


def owned_technology_pool(s, ctx, pool, table, owned):
    from slay_balance import associated, unit
    from slay_commanders import definition, recruitment_id, recruit_roster, BUILDING_TECH
    roster=recruit_roster(s,recruitment_id(ctx.slay_config))
    from slay_expedition import records
    owned=set(owned)-set(records(s,ctx).get("overmind_foreign_units",()))
    units = {name for name in owned if unit(s,name) or name in s.DEFENSIVE_STRUCTURE_ITEMS or name in roster}
    races = {s._item_race_key(name) for name in units}
    races.add((definition(ctx) or {}).get('race'))
    parents = associated(s, units)
    result = set()
    from slay_meta_tech import ZERG_TECH, TECH, EXTRA_OPTION, SHOP_CODE
    for name in pool:
        if name in TECH:
            if name in (EXTRA_OPTION, SHOP_CODE) and ctx.slay_config.get("nightmare"):continue
            from slay_zerg_research import ROWS as zerg_rows, PERCEPTION
            if name == PERCEPTION and not __import__("slay_kerrigan").enabled(ctx): continue
            if name in zerg_rows and zerg_rows[name]["parents"] and not parents.intersection(zerg_rows[name]["parents"]): continue
            if name in ZERG_TECH and "zerg" not in races: continue
            from slay_legendary_research import ROWS,parents as legendary_parents
            if name in ROWS and not parents.intersection(legendary_parents(s,name)):continue
            result.add(name)
            continue
        # Native resource and supply research uses SC2Race.ANY.
        if name in s.FIVE_X_GENERIC_UPGRADE_ITEMS and s._item_race_key(name) in ('any',''):
            result.add(name)
            continue
        if name in roster:continue
        if name in BUILDING_TECH:
            if BUILDING_TECH[name] in owned:result.add(name)
            continue
        race = s._item_race_key(name)
        if s._is_explicit_race_global_upgrade(name) or name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS:
            if race in races:result.add(name)
        elif set(s._unit_specific_parent_names(name,table)) & parents:
            result.add(name)
        elif not s._is_unit_specific_upgrade(name,table) and race in races and s.shop_category_for_item(name,ctx,owned) == 'General Upgrades':
            result.add(name)
    return result


def draw_technologies(s,ctx,rng,pool,table,owned,extra,previous,keep=(),*,qualifies=None):
    eligible = owned_technology_pool(s, ctx, pool, table, owned)
    if qualifies is not None:
        eligible = {name for name in sorted(eligible) if qualifies(name)}
    from slay_meta_tech import shop_slots
    limit = shop_slots(s,ctx,extra)
    hold = s.state(ctx).get('rooms', {}).get('expedition', {}).get('desktop_shop_hold', {})
    generation = s.victory_count(ctx) + int(s.state(ctx).get('shop_reroll_nonce',0))
    if generation - hold.get('generation',generation) in (0,1):
        keep = [hold.get('pending'),hold.get('second'),*keep]
    if __import__('slay_relic_expansion').owned(s, ctx, 'order_form'):
        from slay_meta_tech import ECONOMY_TECH
        econ_pool = [n for n in sorted(ECONOMY_TECH) if n in eligible and n not in keep]
        if econ_pool:
            keep = [rng.choice(econ_pool), *keep]
    retained = list(dict.fromkeys(n for n in keep if n in eligible))[:limit]
    if len(retained) == limit:
        return retained
    return retained + sample_technology_stock(s,rng,eligible.difference(retained),limit-len(retained),previous)


def repair_technologies(s, ctx, stock, keep_existing=False):
    """Reconcile guarantees after a service merges old and new unit offers."""
    from slay_performance import read_scope
    from slay_progression_rules import allowed
    from slay_balance import track_available
    from slay_run_options import selected_shop_races, shop_race_allowed
    from slay_adventure_shop import expansion
    from slay_commanders import track_allowed
    with read_scope(ctx), stock_scope(ctx):
        stock = [name for name in dict.fromkeys(stock) if name not in getattr(s, 'RETIRED_STORE_RESEARCH', ())]
        table = s._item_table()
        counts = s._logic_owned_item_counts(ctx)
        owned = s._owned_unlock_names(ctx, counts)
        races = selected_shop_races(ctx)
        @cache
        def technology(name):
            return regular_technology(s, ctx, name, table, owned, races)

        specs = local_specs()
        can_buy = cache(lambda name: s.can_buy_shop_item(ctx, name))
        preview = cache(lambda name: royal_preview(s, ctx, name, table, specs))
        st = s.state(ctx)
        bought = st.get('shop_cycle_purchases', {}) if keep_existing else {}
        sold = {name for name in stock if bought.get(name, 0) > 0}

        @cache
        def qualified(name):
            # A sold offer still occupies its slot until the next refresh.
            return (shop_race_allowed(s, ctx, name) and track_available(s, ctx, name)
                    and allowed(s, ctx, name, stock) and (name in sold or can_buy(name) or preview(name)))

        extra = expansion(s, ctx)
        def retained_candidates():
            return [n for n in stock if technology(n) and shop_race_allowed(s, ctx, n)
                    and track_allowed(s, ctx, n)]

        # Dehaka candidate reads also initialize or migrate his purchased army.
        keep = None
        if keep_existing and not __import__('slay_dehaka_genetics').enabled(ctx):
            keep = retained_candidates()
        if keep:
            from slay_meta_tech import shop_slots
            limit = shop_slots(s, ctx, extra)
            hold = st.get('rooms', {}).get('expedition', {}).get('desktop_shop_hold', {})
            # A fresh roll already puts valid locks first; other lock orders need the full draw.
            locks = [n for n in (hold.get('pending'), hold.get('second')) if n]
            if (len(keep) >= limit and keep[:len(locks)] == locks
                    and not __import__('slay_relic_expansion').owned(s, ctx, 'order_form')):
                eligible = owned_technology_pool(s, ctx, keep, table, owned)
                retained = [n for n in keep if n in eligible and qualified(n)]
                if len(retained) >= limit:
                    return [n for n in stock if not technology(n)] + retained[:limit]

        candidates = set(s.shop_candidates(ctx, counts, owned, table)) | set(stock)
        candidates.update(n for n in specs if n not in candidates and preview(n))
        candidates.update(n for n in s.MERCENARY_CUSTOM_UPGRADE_ITEMS if n not in candidates and can_buy(n))
        pool = {n for n in candidates if technology(n)}
        if keep_existing:
            # Consumed offers must stay absent when an old quota is topped up.
            pool = {n for n in pool if n in stock or int(bought.get(n, 0)) <= 0}
        rng = random.Random(f"{ctx.slay_config.get('run_seed')}:{VERSION}:repair:"
                            f"{s.victory_count(ctx)}:{st.get('shop_reroll_nonce', 0)}")
        if keep is None:
            keep = retained_candidates() if keep_existing else ()
        chosen = draw_technologies(s,ctx,rng,pool,table,owned,extra,pool.difference(stock),
                                   keep=keep,qualifies=qualified)
        return [n for n in stock if not technology(n)] + chosen


def reconcile_technology_stock(s,ctx,current):
    """Upgrade a saved shared quota without rerolling units or purchase state."""
    if not s.enabled(ctx) or not s.state_ready(ctx) or ctx.slay_config.get('developer_mode') or ctx.slay_config.get('unlock_all'):return current
    if getattr(ctx,'_slay_reconciling_technology_stock',False):return current
    from slay_run_options import selected_shop_races
    from slay_adventure_shop import expansion
    state=s.state(ctx);rooms=state.setdefault('rooms',{})
    from slay_meta_tech import SHOP_CODE, active_level
    token=[-1 if ctx.slay_config.get("nightmare") else active_level(s,ctx,SHOP_CODE),TECHNOLOGY_QUOTA_VERSION,s.victory_count(ctx),state.get('shop_reroll_nonce',0),selected_shop_races(ctx),expansion(s,ctx)]
    from slay_unit_removal import orphaned_technology
    hold=rooms.get('expedition',{}).get('desktop_shop_hold',{})
    before=list(state.get('shop_stock',[]))
    from slay_raynor_bar import armory_grants
    granted=armory_grants(s,ctx)
    stale={n for n in (*before,hold.get('pending'),hold.get('second'))
           if n and (n in granted or orphaned_technology(s,ctx,n))}
    if not stale and rooms.get('technology_quota_version')==token:return current
    if stale:
        before=[n for n in before if n not in stale]
        current=[n for n in current if n not in stale]
        for slot in ('pending','second'):
            if hold.get(slot) in stale:hold.pop(slot)
    ctx._slay_reconciling_technology_stock=True
    try:
        repaired=repair_technologies(s,ctx,before,keep_existing=True)
        # Nontechnology stock, seed, balances and acquisition records are kept.
        state['shop_stock']=repaired
        rooms['technology_quota_version']=token
        s._persist_state(ctx)
        table=s._item_table();owned=s._owned_unlock_names(ctx);races=selected_shop_races(ctx)
        return list(dict.fromkeys([n for n in current if not regular_technology(s,ctx,n,table,owned,races)]
                                 +[n for n in repaired if regular_technology(s,ctx,n,table,owned,races)]))
    finally:ctx._slay_reconciling_technology_stock=False


def roll(s, ctx, cycle, *, reroll_nonce=None, previous_stock=None):
    from slay_performance import read_scope
    from slay_progression_rules import sample_units, allowed
    from slay_balance import track_available
    from slay_run_options import selected_shop_races, shop_race_allowed, defense_detector_stock
    from slay_adventure_shop import expansion
    with read_scope(ctx), stock_scope(ctx):
        table = s._item_table()
        counts = s._logic_owned_item_counts(ctx)
        owned = s._owned_unlock_names(ctx, counts)
        # Recheck prerequisites tied to the growing set of drawn offers below.
        can_buy = cache(lambda name: s.can_buy_shop_item(ctx, name))
        specs = local_specs()
        preview = cache(lambda name: royal_preview(s, ctx, name, table, specs))
        category_of = cache(lambda name: s.shop_category_for_item(name, ctx, owned))
        candidates = dict.fromkeys(s.shop_candidates(ctx, counts, owned, table))
        candidates.update((n, None) for n in specs if n not in candidates and preview(n))
        candidates.update((n, None) for n in s.MERCENARY_CUSTOM_UPGRADE_ITEMS if n not in candidates and can_buy(n))
        races = selected_shop_races(ctx)
        technology = cache(lambda name: regular_technology(s, ctx, name, table, owned, races))
        pools = {race.title() + ' Units': [] for race in races}
        pools.update({'Defensive Structures & Detectors': [], 'Mercenaries': []})
        for name in candidates:
            category = category_of(name)
            if category == 'Mercenaries' and (s._is_unit_specific_upgrade(name, table) or technology(name)):
                continue
            if category in pools and (can_buy(name) or preview(name)):
                pools[category].append(name)
        nonce = s.state(ctx).get('shop_reroll_nonce', 0) if reroll_nonce is None else reroll_nonce
        rng = random.Random(f"{ctx.slay_config.get('run_seed')}:{VERSION}:{cycle}:{nonce}")
        prior = set(previous_stock or ())
        extra = expansion(s, ctx)
        result = []
        for race in ('Terran', 'Zerg', 'Protoss'):
            if race.lower() in races:
                result += sample_units(s, ctx, rng, pools.get(race + ' Units', []), 5 + extra, result)
        result += defense_detector_stock(pools.get('Defensive Structures & Detectors', []),
                                        s.DEFENSIVE_STRUCTURE_ITEMS, s.DETECTOR_ITEMS, rng, extra)
        for race, category, unlock, custom in (
                ('terran', 'Nova', s.NOVA_UNLOCK, (s.NOVA_BOYFRIEND,)),
                ('zerg', 'Kerrigan', s.KERRIGAN_UNLOCK, s.KERRIGAN_CUSTOM_ITEMS),
                ('protoss', 'Spear of Adun', s.SPEAR_UNLOCK, s.SPEAR_CUSTOM_ITEMS)):
            if race not in races:
                continue
            if not s._progression_owned(ctx, unlock):
                result.append(unlock)
                continue
            track = [n for n in table if category_of(n) == category
                     and s._eligible_to_buy(ctx, n) and not s._is_deprecated_item(n, table[n])]
            track += [n for n in custom if n not in track and s._purchased_count(ctx, n) <
                      (3 if n not in (s.KERRIGAN_PRICE_DISCOUNT, s.SPEAR_PRICE_DISCOUNT) else 1)]
            result += sample(rng, [n for n in track if n not in result and can_buy(n)],
                             2 + extra, prior)
        result += [n for n in (s.TERRAN_CONTRACTS, s.ZERG_CONTRACTS)
                   if shop_race_allowed(s, ctx, n) and not s._progression_owned(ctx, n)]
        result += sample(rng, [n for n in pools['Mercenaries'] if n not in result], 2 + extra, prior)
        # Draw independent buckets after every unit offer is known.
        def qualified(name):
            return (shop_race_allowed(s, ctx, name) and track_available(s, ctx, name)
                    and allowed(s, ctx, name, result) and (can_buy(name) or preview(name)))

        pool = (n for n in candidates if technology(n))
        result += draw_technologies(s,ctx,rng,pool,table,owned,extra,prior,qualifies=qualified)
        from slay_stukov_hero import stock_offers
        result += stock_offers(s,ctx,cycle,nonce,previous=prior)
        return [n for n in dict.fromkeys(result)
                if shop_race_allowed(s, ctx, n) and track_available(s, ctx, n)]


def iron_stock(s, ctx, stock, items, cycle, reroll_nonce=None):
    """Keep two offers stable between refreshes; unlock can fill a vacant slot."""
    stock = [name for name in dict.fromkeys(stock) if name not in getattr(s, 'RETIRED_STORE_RESEARCH', ())]
    if ctx.slay_config.get('developer_mode') or ctx.slay_config.get('unlock_all'):
        return stock + [n for n in items if n not in stock and s.can_buy_shop_item(ctx, n)]
    nonce = s.state(ctx).get('shop_reroll_nonce', 0) if reroll_nonce is None else reroll_nonce
    rng = random.Random(f"{ctx.slay_config.get('run_seed')}:iron-two:{cycle}:{nonce}")
    from slay_royal_guard import specs as royal_specs, purchase_prerequisites
    present = [n for n in stock if n in items
               and (n not in royal_specs() or purchase_prerequisites(s, ctx, n))]
    chosen = present if len(present) <= 2 else sample(rng, present, 2)
    with stock_scope(ctx):
        chosen += sample(rng, [n for n in items if n not in chosen and s.can_buy_shop_item(ctx, n)],
                         2 - len(chosen))
    return [n for n in stock if n not in items] + chosen
