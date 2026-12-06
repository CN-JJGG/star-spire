"""Stable AP identities for supplies synchronized through native module bridges."""
from functools import lru_cache
from pathlib import Path
import json


def install(s):
    if getattr(s, '_slay_local_item_ids_installed', False):
        return
    s._slay_local_item_ids_installed = True
    from worlds.sc2.item import item_tables

    path = Path(__file__).with_name('slay_local_item_ids.json')
    identities = json.loads(path.read_text('utf-8'))['items']
    table = dict(s._item_table())
    from slay_meta_tech import ZERG_TECH, TECH
    from worlds.sc2.mission_tables import SC2Race
    template=table["Progressive Terran Infantry Weapon"]
    for name, spec in TECH.items():
        table[name]=template._replace(code=None,number=-1,race=SC2Race.ZERG if name in ZERG_TECH else SC2Race.ANY,quantity=spec[3],parent=None)
    known_codes = {data.code: name for name, data in table.items() if data.code is not None}
    for name, code in identities.items():
        if name not in table:
            continue
        data = table[name]
        if code in known_codes and known_codes[code] != name:
            raise ValueError('Duplicate AP item code: %s / %s' % (known_codes[code], name))
        if data.code not in (None, code):
            raise ValueError('AP identity changed for ' + name)
        # Keep AP's race-specific enum identities for unit/shop classification.
        # Client.calculate_items skips these bridge codes before packing flags.
        table[name] = data._replace(code=code)
        known_codes[code] = name

    @lru_cache(maxsize=1)
    def item_table():
        return table

    s._item_table = item_table
    s.LOCAL_NATIVE_ITEM_CODES = {identities[name] for name in identities if name in table}
    native_rows = {name: table[name] for name in identities if name in table}
    item_tables.item_table.update(native_rows)
    item_tables.get_full_item_list().update(native_rows)
    item_tables.lookup_id_to_name.update({data.code: name for name, data in native_rows.items()})
    import sys
    world = getattr(sys.modules.get('worlds.sc2'), 'SC2World', None)
    if world is not None:
        world.item_name_to_id.update({name: data.code for name, data in native_rows.items()})

    install_research(s)


RESEARCH_NAMES = {
    'Progressive Terran Infantry Weapon': '人类步兵武器等级',
    'Progressive Terran Infantry Armor': '人类步兵护甲等级',
    'Progressive Terran Vehicle Weapon': '人类战车及舰船武器等级',
    'Progressive Terran Vehicle Armor': '人类战车及舰船钢板等级',
    'Progressive Zerg Melee Attack': '异虫近战攻击等级',
    'Progressive Zerg Ground Carapace': '异虫地面单位甲壳等级',
    'Progressive Zerg Flyer Attack': '异虫飞行生物攻击等级',
    'Progressive Zerg Flyer Carapace': '异虫飞行生物甲壳等级',
    'Progressive Zerg Missile Attack': '异虫喷射攻击等级',
    'Progressive Protoss Ground Weapon': '星灵地面单位武器等级',
    'Progressive Protoss Ground Armor': '星灵地面单位护甲等级',
    'Progressive Protoss Shields': '星灵护盾等级',
    'Progressive Protoss Air Weapon': '星灵空中单位武器等级',
    'Progressive Protoss Air Armor': '星灵空中单位护甲等级',
}
SHIP_PARTNERS = {n: n.replace('Vehicle', 'Ship') for n in RESEARCH_NAMES if 'Vehicle' in n}


REMOVED_RESEARCH_MODIFIERS = frozenset({"Increased Upgrade Research Speed", "Reduced Upgrade Research Cost"})


@lru_cache(maxsize=1)
def retired_research():
    from worlds.sc2.item.item_tables import upgrade_bundles
    return frozenset(upgrade_bundles) | frozenset(SHIP_PARTNERS.values())


def checkpoint_research(name, seed, location):
    """Translate an unclaimed legacy roll to one of its constituent upgrades."""
    if name not in retired_research():
        return name
    import random
    from worlds.sc2.item.item_tables import upgrade_bundles
    ship_to_vehicle = {ship: vehicle for vehicle, ship in SHIP_PARTNERS.items()}
    parts = {ship_to_vehicle.get(part, part) for part in upgrade_bundles.get(name, [name])}
    candidates = sorted(parts.intersection(RESEARCH_NAMES))
    if not candidates:
        raise ValueError(f"No replacement technology for {name}")
    return random.Random(f"{seed}:research:{location}:{name}").choice(candidates)


def install_research(s):
    from worlds.sc2.item.item_tables import upgrade_bundles
    from slay_meta_tech import ZERG_TECH, TECH, owned_level
    from slay_run_options import disabled_items, shop_race_allowed
    import slay_zhcn

    table = s._item_table()
    s.RETIRED_STORE_RESEARCH = retired_research() | {s.PROTOSS_CONTRACTS} | REMOVED_RESEARCH_MODIFIERS
    s.REDUNDANT_BASIC_STAT_UPGRADE_ITEMS.difference_update(set(RESEARCH_NAMES) | set(SHIP_PARTNERS.values()))
    for name in RESEARCH_NAMES:
        s.RACE_GLOBAL_UPGRADE_ITEMS[s._item_race_key(name)].add(name)

    s.RETIRED_BASIC_RESEARCH = retired_research()
    for items in s.RACE_GLOBAL_UPGRADE_ITEMS.values():
        items.difference_update(s.RETIRED_BASIC_RESEARCH)

    def level(ctx, name):
        if ctx is None or not s.enabled(ctx) or not s.state_ready(ctx):
            return 0
        counts = s._logic_owned_item_counts(ctx)
        bundles = {b: counts.get(b, 0) for b, parts in upgrade_bundles.items() if name in parts}
        if name == 'Progressive Protoss Shields':
            separate = max(bundles.pop('Progressive Protoss Ground Upgrade', 0),
                           bundles.pop('Progressive Protoss Air Upgrade', 0))
        else:
            separate = 0
        value = counts.get(name, 0) + sum(bundles.values()) + separate
        if name in SHIP_PARTNERS:
            partner = SHIP_PARTNERS[name]
            value = max(value, counts.get(partner, 0) + sum(counts.get(b, 0) for b, parts in upgrade_bundles.items() if partner in parts))
        return min(table[name].quantity, value)

    s.basic_research_level = level

    old_price = s.price_for_item
    def price(name, ctx=None, **kwargs):
        base = old_price(name, ctx, **kwargs)
        category = s.shop_category_for_item(name)
        if base <= 0 or not (name in RESEARCH_NAMES or category.endswith('Upgrades')
                             or name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS):
            return base
        return base + 50 + (50 * level(ctx, name) if name in RESEARCH_NAMES else 0)
    s.price_for_item = price

    from slay_zerg_research import ROWS as zerg_rows
    old_parents = s._unit_specific_parent_names
    def unit_parents(name, *args, **kwargs):
        if name in zerg_rows:
            return zerg_rows[name]["parents"]
        return old_parents(name, *args, **kwargs)
    s._unit_specific_parent_names = unit_parents
    old_can = s.can_buy_shop_item
    def can_buy(ctx, name, *args, **kwargs):
        if name in TECH:
            if name in ZERG_TECH and not shop_race_allowed(s,ctx,name): return False
            from slay_legendary_research import eligible_grants
            return (s.enabled(ctx) and s.state_ready(ctx) and name not in disabled_items(s,ctx)
                    and bool(eligible_grants(s,ctx,[name]))
                    and owned_level(s,ctx,name)<TECH[name][3] and s._shop_cycle_purchase_count(ctx,name)==0)
        if name in s.RETIRED_STORE_RESEARCH:
            return False
        if name in RESEARCH_NAMES:
            eligible = (s.enabled(ctx) and s.state_ready(ctx) and shop_race_allowed(s, ctx, name)
                        and name not in disabled_items(s, ctx)
                        and level(ctx, name) < min(table[name].quantity, getattr(ctx, 'max_upgrade_level', 5)))
        else:
            eligible = old_can(ctx, name, *args, **kwargs)
        if eligible and s._is_stackable_progressive_item(name) and not getattr(ctx, '_slay_building_stock', False):
            return s._shop_cycle_purchase_count(ctx, name) == 0
        return eligible
    s.can_buy_shop_item = can_buy

    old_candidates = s.shop_candidates
    def candidates(ctx, *args, **kwargs):
        existing = old_candidates(ctx, *args, **kwargs)
        return list(dict.fromkeys([name for name in existing if name not in s.RETIRED_STORE_RESEARCH] +
                                  [name for name in (*RESEARCH_NAMES,*TECH) if can_buy(ctx, name)]))
    s.shop_candidates = candidates

    old_render = s.shop_render_states
    def render(ctx, names, **kwargs):
        from slay_adventure_shop import rewards_pending
        from slay_performance import read_scope
        with read_scope(ctx):
            rows = old_render(ctx, names, **kwargs)
            for name in rows:
                count, allowed, cost = rows[name]
                if name in RESEARCH_NAMES or name in TECH:
                    allowed = can_buy(ctx, name) and not rewards_pending(s, ctx)
                    cost = price(name, ctx, **kwargs)
                elif allowed and s._is_stackable_progressive_item(name):
                    allowed = can_buy(ctx, name)
                rows[name] = count, allowed, cost
        return rows
    s.shop_render_states = render

    old_label = s.shop_entry_display_name
    from slay_legendary_research import ROWS
    old_description = s.shop_entry_description
    old_icon = s.shop_entry_icon
    def description(name):
        if name in TECH and slay_zhcn.LANGUAGE == 'zhCN':
            return TECH[name][1]
        return old_description(name)
    def icon(name):
        if name in TECH:
            return str(Path(__file__).parent / 'slay_assets' / 'icons' / TECH[name][4])
        return old_icon(name)
    s.shop_entry_description = description
    s.shop_entry_icon = icon
    def label(name):
        if name in TECH and slay_zhcn.LANGUAGE == 'zhCN':
            return TECH[name][0]
        if name in ROWS:
            return name.removeprefix('Legendary Research: ')
        if name in RESEARCH_NAMES and slay_zhcn.LANGUAGE == 'zhCN':
            return RESEARCH_NAMES[name]
        if name in SHIP_PARTNERS:
            return name.replace('Vehicle', 'Vehicle and Ship')
        return old_label(name)
    s.shop_entry_display_name = label

    old_augment = s.augment_network_items
    def augment(ctx, items, item_list):
        old_augment(ctx, items, item_list)
        if not s.enabled(ctx) or not s.state_ready(ctx):
            return
        from worlds.sc2.options import GenericUpgradeResearch
        ctx.generic_upgrade_research = GenericUpgradeResearch.option_always_auto
        for source, target in SHIP_PARTNERS.items():
            data = item_list[target]
            present = sum(item.item == data.code for item in items)
            limit = min(data.quantity, getattr(ctx, 'max_upgrade_level', 5))
            source_code = item_list[source].code
            combined = max(present, sum(item.item == source_code for item in items))
            copies = max(0, min(limit, combined) - present)
            items.extend(s.NetworkItem(data.code, 0, ctx.slot, int(data.classification)) for _ in range(copies))
    s.augment_network_items = augment
