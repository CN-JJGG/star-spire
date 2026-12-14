"""Stukov's Heart products for the canonical launcher.

Metadata and count planning are pure functions. ``install`` registers local
products in the existing shop/inventory. Startup retires the removed
contracts in existing save fields; native application is owned by the Heart
runtime integration.
"""
from functools import lru_cache
from pathlib import Path
import copy
import json

ROOT = Path(__file__).resolve().parent
TRACK = 'Infested Terran'
COMMAND = '?SlayStukovHeartProducts'
QUEEN_CONTRACT = 'stukov_heart::mercenary::QueenMP'
BROOD_QUEEN = 'Brood Queen'
RETIRED_PRODUCTS = frozenset((QUEEN_CONTRACT,
                              'stukov_heart::mercenary::BrocktheHERC',
                              'stukov_heart::mercenary::ZaGara',
                              'stukov_heart::unit::InfestedPerditionTurret',
                              'stukov_heart::unit::ScourgeNest'))
RETIRED_UNIT_TYPES = frozenset(('AP_SH_BrocktheHERC', 'AP_SH_ZaGara', 'AP_SH_ZaGaraBurrowed'))
# Retired morph IDs remain aliases for previously saved ownership.
EVOLUTION_PRODUCTS = {
    'stukov_heart::upgrade::InfestedTankMorph': 'Infested Siege Tank',
    'stukov_heart::upgrade::InfestedThorMorph': 'stukov_heart::unit::InfestedThor',
}
EVOLUTION_ALIASES = {alias: name for name, alias in EVOLUTION_PRODUCTS.items()}
SHARED_TANK_PRODUCT = EVOLUTION_PRODUCTS['stukov_heart::upgrade::InfestedTankMorph']


@lru_cache(maxsize=1)
def catalog():
    return json.loads((ROOT / 'slay_stukov_heart/products.json').read_text('utf-8-sig'))


@lru_cache(maxsize=1)
def specs():
    rows=dict(catalog()['items'])
    # Match APRG_StukovGraftResearchSync. These are affected units, never
    # prerequisites for buying the four shared research lines.
    from slay_stukov_culture import WILD_HOSTS, NEW_INFECTED_HOSTS, CULTURES
    for unit in NEW_INFECTED_HOSTS.values():
        rows[unit] = dict(rows[unit], original_unit=CULTURES[unit])
    for family, units in (
        ('biological', (*WILD_HOSTS.values(), NEW_INFECTED_HOSTS['ghost'])),
        ('biomechanical', tuple(NEW_INFECTED_HOSTS[k] for k in ('hellbat', 'cyclone', 'viking'))),
    ):
        for track in ('weapons', 'armor'):
            key = f'stukov_heart::upgrade::{family}_{track}'
            related = dict.fromkeys(BROOD_QUEEN if name == QUEEN_CONTRACT else name
                                    for name in (*rows[key]['related_units'], *units))
            rows[key] = dict(rows[key], related_units=list(related))
    for tech,unit in EVOLUTION_PRODUCTS.items():
        rows[tech] = dict(rows[tech], shop_hidden=True, reward_eligible=False,
                          requires_any=[], related_units=[])
        rows[unit] = dict(rows[unit], requires_any=[])
    return rows


@lru_cache(maxsize=1)
def legacy_strain_names():
    return tuple(name for name, row in specs().items()
                 if row.get('kind') == 'strain' and name not in EVOLUTION_PRODUCTS)


def strain_moved_to_lab(config, name):
    from slay_stukov_lab import enabled_for_config

    return enabled_for_config(config) and name in legacy_strain_names()


def consumables():
    return catalog()['consumables']


def retired_product(name):
    return name in RETIRED_PRODUCTS or bool(specs().get(name, {}).get('retired'))


def retire_owned_state(s, ctx):
    """Remove retired standalone products from the established save fields."""
    state = s.state(ctx)
    changed = False
    # Keep the AP license, even if the old save only owned the mercenary.
    def replace_contract(items):
        result = []
        for item in items:
            if item == QUEEN_CONTRACT:
                item = BROOD_QUEEN
            if item in RETIRED_PRODUCTS or (item == BROOD_QUEEN and item in result):
                continue
            result.append(item)
        return result

    for key in ('purchases', 'shop_cycle_purchases'):
        entries = state.get(key, {})
        if isinstance(entries, dict):
            if entries.get(QUEEN_CONTRACT, 0):
                entries[BROOD_QUEEN] = 1
            for name in RETIRED_PRODUCTS:
                if name in entries:
                    entries.pop(name)
                    changed = True
    for key in ('shop_stock', 'shop_sale_items'):
        entries = state.get(key)
        if isinstance(entries, list):
            kept = replace_contract(entries)
            if kept != entries:
                state[key] = kept
                changed = True
    rooms = state.get('rooms', {})
    if isinstance(rooms, dict):
        for key, entries in rooms.get('offers', {}).items():
            if isinstance(entries, list):
                kept = replace_contract(entries)
                if kept != entries:
                    rooms['offers'][key] = kept
                    changed = True
        expedition = rooms.get('expedition', {})
        if isinstance(expedition, dict):
            entries = expedition.get('awarded')
            if isinstance(entries, list):
                kept = replace_contract(entries)
                if kept != entries:
                    expedition['awarded'] = kept
                    changed = True
            plans = [expedition.get('checkpoints'), expedition.get('checkpoint_rewards'),
                     getattr(ctx, 'slay_config', {}).get('checkpoint_rewards')]
            for plan in plans:
                if isinstance(plan, dict):
                    for key, reward in list(plan.items()):
                        if isinstance(reward, str) and reward in RETIRED_PRODUCTS:
                            plan[key] = BROOD_QUEEN if reward == QUEEN_CONTRACT else {'kind': 'credits', 'amount': 0, 'retired_product': reward}
                            changed = True
            for options in expedition.get('gifts', {}).values():
                if not isinstance(options, list):
                    continue
                for option in options:
                    if isinstance(option, dict) and isinstance(option.get('items'), list):
                        kept = replace_contract(option['items'])
                        if kept != option['items']:
                            option['items'] = kept
                            changed = True
    return changed


def commander_selected(config):
    return bool(config.get('commander_mode') and config.get('commander_id') == 'stukov'
                and config.get('game_mode') in ('adventure','expedition'))


def development_preview(config):
    return bool(config.get('developer_mode',False))


def evolution_product(config, name):
    return EVOLUTION_PRODUCTS.get(name, name) if commander_selected(config) else name


def evolution_count(owned, name):
    return max(int(owned.get(name, 0)), int(owned.get(EVOLUTION_PRODUCTS[name], 0)))


def hidden_for_config(config,name):
    return (retired_product(name) or strain_moved_to_lab(config, name)
            or bool(specs().get(name,{}).get('development_only') and not development_preview(config)))


def automatic_infrastructure(name):
    return bool(specs().get(name,{}).get('automatic_infrastructure'))


def shop_hidden_for_config(config,name):
    return name in EVOLUTION_PRODUCTS or automatic_infrastructure(name) or specs().get(name,{}).get('starting_loadout',False) or hidden_for_config(config,name)


def allowed_for_config(config, name):
    if name == SHARED_TANK_PRODUCT and not commander_selected(config):return True
    row = specs().get(name)
    if row is None and name.startswith('potion::'):
        row = consumables().get(name[len('potion::'):])
    return not shop_hidden_for_config(config,name) and (row is None or not row.get('commander') or commander_selected(config))


def product_levels(owned, *, disabled=(), config=None, legacy_strains=None):
    """Keep the 108 protocol slots and deliver retired mech IDs as unit permissions."""
    blocked = set(disabled)
    config = config or {}
    selected = commander_selected(config)
    result = []
    lab_strains = legacy_strain_names() if selected and config.get('stukov_experiments') is True else ()
    equipped = None if legacy_strains is None else set(legacy_strains)
    for name in catalog()['protocol_order']:
        row = specs()[name]
        if name == QUEEN_CONTRACT:
            # Preserve the slot number in both native permission packets.
            result.append(int(selected and BROOD_QUEEN not in blocked and name not in blocked
                              and bool(owned.get(BROOD_QUEEN) or owned.get(name))))
        elif name in lab_strains:
            result.append(int(name in equipped) if equipped is not None
                          else int(name not in blocked and owned.get(name, 0) > 0))
        elif (not selected or hidden_for_config(config,name) or row.get('retired_production')
              or name in EVOLUTION_PRODUCTS or name in blocked and not row.get('starting_loadout')):
            result.append(0)
        elif name in EVOLUTION_ALIASES:
            result.append(min(1, max(0, evolution_count(owned, EVOLUTION_ALIASES[name]))))
        else:
            result.append(min(int(row['max_level']),max(int(bool(row.get('starting_loadout'))),int(owned.get(name,0)))))
    return tuple(result)


def native_plan(owned, *, disabled=(), config=None):
    """Describe precisely which native objects the versioned vector enables."""
    result = []
    for name, level in zip(catalog()['protocol_order'], product_levels(owned, disabled=disabled, config=config)):
        row = specs()[name]
        tiers = row.get('upgrade_mode') == 'cumulative_tiers'
        upgrades = row.get('native_upgrades', ())
        result.append(dict(item=name, level=level, unit_id=row.get('unit_id'), kind=row['kind'],
                           upgrades={upgrade: int(level > i) if tiers else level
                                     for i, upgrade in enumerate(upgrades)},
                           source_slot=row.get('source_slot'), native_ability=row.get('native_ability')))
    return result


def native_command(s, ctx, mid=None):
    from slay_run_options import disabled_items
    from slay_stukov_lab import native_legacy_strains

    values = product_levels(s._logic_owned_item_counts(ctx), disabled=disabled_items(s, ctx),
                            config=getattr(ctx, 'slay_config', {}),
                            legacy_strains=native_legacy_strains(s, ctx, mid))
    if len(values) != 108 or any(value not in (0, 1, 2, 3) for value in values):
        raise ValueError('Stukov product packet must contain exactly 108 base4 digits')
    return COMMAND + ' 3 ' + ''.join(map(str, values))


# BEGIN STUKOV CONSTRUCTION BRIDGE V8
CONSTRUCTION_SOURCES = ('SICommandCenter', 'SIRefinery', 'SIBarracks', 'SIEngineeringBay', 'SIMissileTurret', 'SIInfestedBunker', 'SIFactory', 'SIStarport', 'SIArmory', 'SICivilianStructure', 'InfestedFusionCore', 'SIRefinery', 'NydusNetworkStukov', 'ScourgeNest', 'InfestedPerditionTurret', 'SITechLab')


def construction_flags_from_levels(values):
    """The same owned-product fixed point as native ProductUnlock counters."""
    order = catalog()['protocol_order']
    if len(values) != len(order):
        raise ValueError('Construction ownership vector length differs from products')
    levels = {name: 0 if retired_product(name) else value for name, value in zip(order, values)}
    rows = specs()
    sources = set(CONSTRUCTION_SOURCES)
    names = {r['source_unit']: n for n, r in rows.items() if r.get('source_unit') in sources}
    return ''.join(str(int(any(levels.get(n, 0) > 0
                    for n in (names[source], *rows[names[source]].get('auto_unlock_from', ())))))
                   for source in CONSTRUCTION_SOURCES)


def construction_flags(s, ctx):
    from slay_run_options import disabled_items
    return construction_flags_from_levels(product_levels(
        s._logic_owned_item_counts(ctx), disabled=disabled_items(s, ctx),
        config=getattr(ctx, 'slay_config', {})))


MERCENARY_PERMISSION_NAMES = ('stukov_heart::mercenary::TheUndying', 'stukov_heart::mercenary::InfestedFirebat', 'stukov_heart::mercenary::Ravager', None, 'stukov_heart::mercenary::EnthralledInfestor', 'stukov_heart::mercenary::EnthralledMutalisk', 'stukov_heart::mercenary::InfestedColonistTransportNova', QUEEN_CONTRACT)

def construction_packet(s, ctx):
    # Commander selection is independent of disabling its starting relic.
    from slay_run_options import disabled_items
    levels = dict(zip(catalog()['protocol_order'], product_levels(s._logic_owned_item_counts(ctx), disabled=disabled_items(s,ctx), config=getattr(ctx,'slay_config',{}))))
    mercenaries = ''.join(str(int(levels.get(name,0)>0)) for name in MERCENARY_PERMISSION_NAMES)
    return str(int(commander_selected(getattr(ctx, 'slay_config', {})))) + construction_flags(s, ctx) + mercenaries
# END STUKOV CONSTRUCTION BRIDGE V8

def related_product_names(s, unit):
    """The actual detail grid also needs local products without an AP code."""
    if unit != BROOD_QUEEN and (retired_product(unit) or specs().get(unit, {}).get('kind')
                                not in ('unit', 'worker', 'defense', 'mercenary')):
        return ()
    import slay_balance as balance
    return tuple(name for name in s._item_table() if name != unit
                 and s._is_unit_specific_upgrade(name)
                 and not s._is_general_upgrade_item(name)
                 and not s._is_explicit_race_global_upgrade(name)
                 and not balance.removed(name)
                 and unit in (specs()[name].get('related_units',specs()[name].get('requires_any',()))
                              if name in specs() else s._unit_specific_parent_names(name)))


def _install_related_technology(s):
    import slay_features as features
    old_related=features._unit_tech_rows
    def related(ctx, unit):
        config = getattr(ctx, 'slay_config', {})
        result=[row for row in old_related(ctx, unit) if not strain_moved_to_lab(config, row[0])]
        seen={name for name,count in result}
        counts=s._logic_owned_item_counts(ctx)
        for name in related_product_names(s,unit):
            if name not in seen and not strain_moved_to_lab(config, name):
                result.append((name,int(counts.get(name,0))));seen.add(name)
        return result
    features._unit_tech_rows=related


def _install_consumables(s):
    import slay_adventure_gear as ag
    for effect, row in consumables().items():
        entry = copy.deepcopy(row)
        # Native support is activated by its 2701/2702 serial, never a custom
        # blessing bit. Match the common combat potion acquisition contract.
        entry['effects'] = []
        entry.setdefault('mechanics', {})['combat_consumable'] = 1
        ag.gear_catalog()['potion'][effect] = entry
        s.POTION_CATALOG[row['native_consumable']] = dict(index=row['native_index'],
            name=row['name']['enUS'], description=row['description']['enUS'],
            rarity=4, severity=4, price=row['price'], target='point', unit=row['unit_id'])
    for function in (getattr(ag, '_available_catalog', None), getattr(ag, 'icon_path', None)):
        if hasattr(function, 'cache_clear'):function.cache_clear()
    old_eligible = s._potion_unlock_eligible
    native_names = {row['native_consumable'] for row in consumables().values()}
    def eligible(ctx, name):
        if name in native_names:return commander_selected(getattr(ctx, 'slay_config', {}))
        return old_eligible(ctx, name)
    s._potion_unlock_eligible = eligible
    old_available = ag.available_catalog
    def available(ctx, kind, *args, **kwargs):
        result = old_available(ctx, kind, *args, **kwargs)
        if kind == 'potion' and not commander_selected(getattr(ctx, 'slay_config', {})):
            result = {key: row for key, row in result.items() if key not in consumables()}
        return result
    ag.available_catalog = available


def _install_automatic_evolution_rewards(s):
    """Exclude derived tech from random catalogues and persisted reward views."""
    import slay_features as features
    import slay_expedition as expedition
    import slay_relic_expansion as expansion
    import slay_event_rewards as event_rewards
    import slay_events as events
    automatic=set(EVOLUTION_PRODUCTS)
    old_catalog=expansion.technologies_catalog
    if hasattr(old_catalog,'cache_clear'):old_catalog.cache_clear()
    expansion.technologies_catalog=lambda module:set(old_catalog(module))-automatic
    old_kit=features.kit_tech_allowed
    features.kit_tech_allowed=lambda module,name:name not in automatic and old_kit(module,name)
    old_pool=expedition.reward_pool
    expedition.reward_pool=lambda module,ctx:[name for name in old_pool(module,ctx) if name not in automatic]
    old_types=expedition.reward_pool_types
    expedition.reward_pool_types=lambda module,ctx:set(old_types(module,ctx))-automatic
    old_chest=features.chest_offers
    features.chest_offers=lambda ctx,mid:[name for name in old_chest(ctx,mid) if name not in automatic]
    old_gifts=expedition.gift_options
    def gifts(module,ctx,mid):
        result=copy.deepcopy(old_gifts(module,ctx,mid))
        for option in result:
            if 'items' in option:option['items']=[name for name in option['items'] if name not in automatic]
        return result
    expedition.gift_options=gifts
    def checkpoint_reward(reward):
        return {'kind':'credits','amount':0,'automatic_product':reward} if isinstance(reward,str) and reward in automatic else reward
    old_plan=expedition.checkpoint_plan
    expedition.checkpoint_plan=lambda module,ctx:{key:checkpoint_reward(value) for key,value in old_plan(module,ctx).items()}
    old_checkpoint_item=expedition.checkpoint_item_reward
    expedition.checkpoint_item_reward=lambda module,ctx,name,key:checkpoint_reward(name) if name in automatic else checkpoint_reward(old_checkpoint_item(module,ctx,name,key))
    def clean_option(option):
        result=copy.deepcopy(option)
        for field in ('reward_items','rolled_techs','fixed_techs','units','granted_items','converted_items'):
            if field in result:result[field]=[name for name in result[field] if name not in automatic]
        if result.get('item') in automatic:
            # An obsolete cached single-tech offer becomes the same explicit
            # exhausted-reward state used by checkpoints, without a paid item.
            result.update(item=None,reward='',cost=0,gain=0,actual_gain=0,loss=0,actual_loss=0,failure_loss=0,debt=0,
                          title='Infect the corresponding unit in the culture facility',title_zh='在感染培养处解锁对应单位')
        return result
    old_prepare=event_rewards.prepare
    def prepare(module,ctx,option,rng):
        option.update(clean_option(option))
        old_prepare(module,ctx,option,rng)
        option.update(clean_option(option))
    event_rewards.prepare=prepare
    old_preview=event_rewards.preview
    event_rewards.preview=lambda module,ctx,option:old_preview(module,ctx,clean_option(option))
    old_encounter=events.encounter
    def encounter(ctx,mid,preview=False):
        result=old_encounter(ctx,mid,preview=preview)
        if not result:return result
        result=copy.deepcopy(result)
        result['options']=[clean_option(option) for option in result.get('options',[])]
        return result
    events.encounter=encounter


def install(s):
    """Call after existing shop/commander/gear modules have installed."""
    if getattr(s, '_stukov_heart_products_installed', False):return
    s._stukov_heart_products_installed = True
    from worlds.sc2.item import ItemData, TerranItemType, ZergItemType
    from worlds.sc2.mission_tables import SC2Race
    from slay_expedition import lang
    import slay_balance as balance
    import slay_commanders as commanders
    import slay_gear_rules as gear_rules
    import slay_stukov as stukov
    from slay_stukov_culture import CULTURES, INFESTED_GHOST, NEW_INFECTED_HOSTS, WILD_HOSTS

    rows = {name: row for name, row in specs().items() if not retired_product(name)}
    for tech,unit in EVOLUTION_PRODUCTS.items():
        rows[tech]=copy.deepcopy(rows[tech])
        rows[tech]['description'] = {
            'enUS': 'Legacy permission for ' + rows[unit]['name']['enUS'] + '.',
            'zhCN': rows[unit]['name']['zhCN'] + '的旧版单位许可。',
        }
        rows[unit] = copy.deepcopy(rows[unit])
        unit_text = rows[unit]['description']
        rows[unit]['description'] = {
            'enUS': unit_text['enUS'] + ' Stukov can infect the corresponding Terran unit to unlock normal Infested Factory production.',
            'zhCN': unit_text['zhCN'] + '在感染培养处感染对应人类单位后，可由感染重工厂生产。',
        }
    old_initialize=commanders.initialize
    def initialize(module,ctx):
        old_initialize(module,ctx)
        if module.state_ready(ctx) and retire_owned_state(module, ctx):
            from slay_performance import invalidate
            invalidate(ctx)
            module._persist_state(ctx)
        if not commander_selected(getattr(ctx,'slay_config',{})) or not module.state_ready(ctx):return
        from slay_features import award
        from slay_performance import invalidate,persist_batch
        owned=module._logic_owned_item_counts(ctx)
        purchases=module.state(ctx).get('purchases',{})
        from slay_expedition import records
        lab_state = records(module, ctx).get("stukov_lab", {})
        graft_hosts = {**WILD_HOSTS, **NEW_INFECTED_HOSTS}
        inherited = {
            graft_hosts[host] for host in lab_state.get("loadout", {})
            if host in graft_hosts
        } if not lab_state.get("roster_migrated") else set()
        missing=[name for name,row in rows.items() if (row.get('starting_loadout') or name in inherited)
                 and not max(owned.get(name,0),purchases.get(name,0))]
        if inherited:
            lab_state["roster_migrated"] = True
        if missing or inherited:
            with persist_batch(module,ctx):
                if missing:
                    award(module,ctx,missing)
                invalidate(ctx)
                module._persist_state(ctx)
    commanders.initialize=initialize
    existing_shared={name for name,row in rows.items() if row.get('existing_product') and not row.get('commander')}
    old_contract = s._mercenary_contract_for_item
    # Compatibility beneficiaries may include mercenaries. They do not turn
    # an existing Roach/Ghost technology into a mercenary-contract product.
    original_contracts={name:old_contract(name,item) for name,item in s._item_table().items()}
    # The established developer stock/catalog is intentionally global and
    # bypasses ordinary candidate generation. Extend that same catalog so the
    # preserved preview contracts remain reachable in free all-items mode.
    import sys
    developer=sys.modules.get('slay_developer_mode')
    if developer is not None and hasattr(developer,'catalog'):
        old_developer_catalog=developer.catalog
        developer.catalog=lambda module,full=True:tuple(name for name in dict.fromkeys((*old_developer_catalog(module,full),*rows)) if not retired_product(name) and name not in EVOLUTION_PRODUCTS and not automatic_infrastructure(name) and not rows.get(name,{}).get('starting_loadout'))
    units = {n for n, r in rows.items() if r['kind'] in ('unit','worker','building','defense','mercenary')}
    technologies = set(rows) - units
    table = dict(s._item_table())
    for name in RETIRED_PRODUCTS:
        table.pop(name, None)
        for mapping in (s.PROGRESSION_DISPLAY_NAMES, s.PROGRESSION_DESCRIPTIONS, s._AP_ITEM_DOCS,
                        balance.rules()['items']):
            mapping.pop(name, None)
    stukov.UNIT_GAMEPLAY_RACES.update({name:row.get('gameplay_race',row['race']) for name,row in rows.items() if name in units})
    for name in RETIRED_PRODUCTS:stukov.UNIT_GAMEPLAY_RACES.pop(name, None)
    for name, row in rows.items():
        if name not in table:
            kind = (ZergItemType.Mercenary if row['kind'] == 'mercenary' else
                    TerranItemType.Building if row['kind'] in ('building','defense') else
                    ZergItemType.Unit if name in units else TerranItemType.Armory_7)
            table[name] = ItemData(None, kind, -1, SC2Race.ZERG if row['race'] == 'zerg' else SC2Race.TERRAN,
                                  quantity=row['max_level'], parent=(row.get('requires_any') or [None])[0])
        if (row['kind'] in ('unit','worker','defense','mercenary') or row.get('commander')=='stukov') and table[name].race != SC2Race.ZERG:
            # Only the local shop table changes pool. AP network bitfields keep
            # using the unmodified canonical get_full_item_list() ItemData.
            table[name]=table[name]._replace(race=SC2Race.ZERG)
        # Existing canonical ItemData/AP code is deliberately preserved.
        if name not in existing_shared:
            s.PROGRESSION_DISPLAY_NAMES[name] = row['name']['enUS']
            s.PROGRESSION_DESCRIPTIONS[name] = row['description']['enUS']
        if not row.get('existing_product'):balance.rules()['items'][name] = {'quality':row['quality']}
        if name not in existing_shared:
            s._AP_ITEM_DOCS.setdefault(name, {}).update(description=row['description']['enUS'],icon=str(ROOT / row['ui_icon']))
    s._item_table = lru_cache(maxsize=1)(lambda:table)
    s.DEFENSIVE_STRUCTURE_ITEMS = set(s.DEFENSIVE_STRUCTURE_ITEMS) | {n for n, r in rows.items() if r['kind'] == 'defense'}
    mercs = {n for n, r in rows.items() if r['kind'] == 'mercenary'}
    s.ZERG_MERCENARY_ITEMS = (set(s.ZERG_MERCENARY_ITEMS) | mercs) - RETIRED_PRODUCTS - {'Brood Queen', 'stukov_heart::mercenary::InfestedGhost'}
    for name, row in rows.items():
        if row.get('original_unit') and name != row['original_unit']:
            balance.ASSOCIATIONS.setdefault(row['original_unit'],set()).add(name)

    old_parents = s._unit_specific_parent_names
    def parents(name, *args, **kwargs):
        inherited = tuple(old_parents(name, *args, **kwargs))
        return tuple(dict.fromkeys((*inherited,*rows[name].get('requires_any',())))) if name in technologies else inherited
    s._unit_specific_parent_names = parents
    old_specific = s._is_unit_specific_upgrade
    s._is_unit_specific_upgrade = lambda name,*a,**k:name in technologies or old_specific(name,*a,**k)
    old_mercenary = s._is_mercenary_unit
    s._is_mercenary_unit = lambda name,*a,**k:False if retired_product(name) or name in {'Brood Queen', INFESTED_GHOST} else name in mercs or old_mercenary(name,*a,**k)
    s._mercenary_contract_for_item = lambda name,*a,**k:None if retired_product(name) or name in {'Brood Queen', INFESTED_GHOST} else s.ZERG_CONTRACTS if name in mercs else original_contracts[name] if name in original_contracts else old_contract(name,*a,**k)
    old_category = s.shop_category_for_item
    s.shop_category_for_item = lambda name,*a,**k:'Zerg Units' if name=='Brood Queen' else rows[name]['category'] if name in rows and name not in existing_shared else old_category(name,*a,**k)
    old_desc = s.shop_entry_description
    s.shop_entry_description = lambda name:lang(rows[name]['description']['enUS'],rows[name]['description']['zhCN']) if name in rows and (name in units or name not in existing_shared) else old_desc(name)
    old_name = s.shop_entry_display_name
    s.shop_entry_display_name = lambda name:lang(rows[name]['name']['enUS'],rows[name]['name']['zhCN']) if name in rows and name not in existing_shared else old_name(name)
    old_icon = s.shop_entry_icon
    s.shop_entry_icon = lambda name:str(ROOT / rows[name]['ui_icon']) if name in rows and name not in existing_shared else old_icon(name)
    old_price = s._price_for_item_before_track_discount
    def price(name, ctx=None):
        if name not in rows or rows[name].get('existing_product') or rows[name].get('price_model')=='existing_mercenary_contract':return old_price(name,ctx)
        base = rows[name]['price']
        return s._same_shop_50_percent_price(base,s._shop_cycle_purchase_count(ctx,name)) if ctx is not None and rows[name]['max_level'] > 1 else base
    s._price_for_item_before_track_discount = price

    old_allowed = commanders.allowed_for_config
    commanders.allowed_for_config = lambda module,cfg,name:allowed_for_config(cfg,name) and old_allowed(module,cfg,name)
    old_track = commanders.track
    commanders.track = lambda module,name:None if name == SHARED_TANK_PRODUCT else TRACK if (name in rows and rows[name].get('commander')) or (name.startswith('potion::') and name[8:] in consumables()) else old_track(module,name)
    old_specialties = commanders.specialty_items
    def specialties(module, cid):
        result = list(old_specialties(module,cid))
        if cid == 'stukov':
            result=[n for n in result if not automatic_infrastructure(n) and not rows.get(n,{}).get('starting_loadout') and not rows.get(n,{}).get('development_only')]
            result.extend(n for n,r in rows.items() if r.get('commander') and not automatic_infrastructure(n) and not r.get('starting_loadout') and not r.get('development_only') and n not in result)
            result.extend('potion::'+effect for effect in consumables() if 'potion::'+effect not in result)
            result=list(dict.fromkeys(name for name in result if name not in EVOLUTION_PRODUCTS))
        return result
    commanders.specialty_items = specialties
    # Commander bonuses count all imported army types and all infested mercs.
    stukov.INFESTED = stukov.INFESTED | {n for n,r in rows.items() if n in units and r.get('commander') and r['kind'] != 'mercenary'}
    stukov.INFESTED_TYPES = stukov.INFESTED_TYPES | stukov.INFESTED | units | mercs
    stukov.INFESTED = stukov.INFESTED - RETIRED_PRODUCTS
    stukov.INFESTED_TYPES = stukov.INFESTED_TYPES - RETIRED_PRODUCTS
    if hasattr(stukov.specialty,'cache_clear'):stukov.specialty.cache_clear()
    # Commander exclusions depend on the final imported unit/research table.
    commanders.forbidden_items.cache_clear()

    old_can = s.can_buy_shop_item
    def can(ctx, name, *args, **kwargs):
        __import__('slay_run_options').normalize_shop_races(ctx)
        config=getattr(ctx,'slay_config',{})
        if commander_selected(getattr(ctx,'slay_config',{})) and name in EVOLUTION_PRODUCTS:return False,lang('Unlock the unit in the culture facility.', '请在感染培养处解锁对应单位。')
        if commander_selected(getattr(ctx,'slay_config',{})):
            from slay_stukov_culture import CULTURES,mercenaries
            if name in CULTURES or name in mercenaries():return False
        if retired_product(name):return False
        if not s.enabled(ctx) or not s.state_ready(ctx):return False
        if not __import__('slay_run_options').shop_race_allowed(s,ctx,name):return False
        if name not in rows:return old_can(ctx,name,*args,**kwargs)
        if name == SHARED_TANK_PRODUCT and not commander_selected(config):return old_can(ctx,name,*args,**kwargs)
        row = rows[name]
        if shop_hidden_for_config(getattr(ctx,'slay_config',{}),name):return False
        if row.get('development_only') and development_preview(getattr(ctx,'slay_config',{})):
            return old_can(ctx,name,*args,**kwargs)
        if row.get('existing_product') and not row.get('commander'):
            return old_can(ctx,name,*args,**kwargs)
        if not s.enabled(ctx) or not s.state_ready(ctx):return False
        if not allowed_for_config(getattr(ctx,'slay_config',{}),name):return False
        from slay_adventure_shop import remaining
        if ctx.slay_config.get('game_mode') == 'expedition' and remaining(s,ctx) <= 0:return False
        from slay_run_options import disabled_items,selected_shop_races
        disabled=set(disabled_items(s,ctx))
        if name in disabled or row['race'] not in selected_shop_races(ctx):return False
        owned = s._logic_owned_item_counts(ctx)
        if int(owned.get(name,0)) >= int(row['max_level']):return False
        if row.get('contract') and not s._progression_owned(ctx,s.ZERG_CONTRACTS):return False
        required = row.get('requires_any',())
        return not required or bool(ctx.slay_config.get('unlock_all')) or any(owned.get(n,0)>0 for n in required)
    s.can_buy_shop_item = can
    old_eligible = s._eligible_to_buy
    def eligible(ctx, name):
        if retired_product(name) or strain_moved_to_lab(getattr(ctx, 'slay_config', {}), name):
            return False
        return can(ctx, name) if name in rows and not rows[name].get('existing_product') else old_eligible(ctx, name)
    s._eligible_to_buy = eligible
    old_candidates = s.shop_candidates
    def candidates(ctx,*args,**kwargs):
        result = [name for name in old_candidates(ctx,*args,**kwargs) if name not in rows or can(ctx,name)]
        result.extend(name for name in rows if name not in result and can(ctx,name))
        return [name for name in result if name not in EVOLUTION_PRODUCTS]
    s.shop_candidates = candidates
    def evolution_offer(ctx,name):
        config=getattr(ctx,'slay_config',{})
        return (name not in EVOLUTION_PRODUCTS and not strain_moved_to_lab(config, name)
                and not (commander_selected(config) and name in CULTURES))
    def reconcile_evolution_stock(ctx):
        # Reconcile saved offers without rerolling the shop or altering purchases.
        if not s.state_ready(ctx):return
        state=s.state(ctx)
        old=state.get('shop_stock')
        if not isinstance(old,list):return
        kept=[name for name in old if evolution_offer(ctx,name)]
        if kept!=old:
            state['shop_stock']=kept
            s._persist_state(ctx)
    if hasattr(s,'shop_stock'):
        old_stock=s.shop_stock
        def product_stock(ctx,*a,**k):
            __import__('slay_run_options').normalize_shop_races(ctx)
            reconcile_evolution_stock(ctx)
            result=[n for n in old_stock(ctx,*a,**k) if not shop_hidden_for_config(getattr(ctx,'slay_config',{}),n)
                    and evolution_offer(ctx,n) and __import__('slay_run_options').shop_race_allowed(s,ctx,n)]
            if getattr(ctx,'slay_config',{}).get('unlock_all'):
                # The AP all-items implementation enumerates only network
                # codes; include these local code=None products as well.
                result.extend(n for n,r in rows.items() if not r.get('existing_product')
                              and n not in result and evolution_offer(ctx,n) and can(ctx,n))
            return result
        s.shop_stock=product_stock
    if hasattr(s,'shop_sections'):
        old_sections=s.shop_sections
        def sections(ctx,*a,**k):
            __import__('slay_run_options').normalize_shop_races(ctx)
            result=[]
            for category,names in old_sections(ctx,*a,**k):
                names=[n for n in names if not shop_hidden_for_config(getattr(ctx,'slay_config',{}),n)
                       and evolution_offer(ctx,n) and __import__('slay_run_options').shop_race_allowed(s,ctx,n)]
                if names:result.append((category,names))
            return result
        s.shop_sections=sections
    old_render=s.shop_render_states
    def render(ctx,names,*args,**kwargs):
        names=list(names)
        result=old_render(ctx,names,*args,**kwargs)
        for name,(count,eligible,cost) in list(result.items()):
            # Native AP's fast renderer can bypass later local ownership,
            # race and commander wrappers. Every visible button must use the
            # same final predicate as its actual purchase action.
            result[name]=(count,s.can_buy_shop_item(ctx,name),cost)
        for name in names:
            if name in rows and getattr(s._item_table().get(name),'code',None) is None:
                # The AP renderer rejects local code=None entries. Purchase
                # eligibility remains owned by the final full wrapper chain.
                price=s.price_for_item(name,ctx,sale_items_override=kwargs.get('sale_items_override'))
                result[name]=(s.purchased_count(ctx,name),s.can_buy_shop_item(ctx,name),price)
        return result
    s.shop_render_states=render
    old_inventory = s.inventory_rows
    def inventory(ctx):
        result = [entry for entry in old_inventory(ctx) if not automatic_infrastructure(entry.get('canonical_name')) and not hidden_for_config(getattr(ctx,'slay_config',{}),entry.get('canonical_name'))]
        if commander_selected(getattr(ctx,'slay_config',{})):
            merged={}
            for entry in result:
                name=evolution_product(ctx.slay_config,entry.get('canonical_name'))
                if name not in EVOLUTION_ALIASES:continue
                if name not in merged:
                    merged[name]=dict(entry,canonical_name=name)
                else:
                    for key in ('ap_count','shop_count','total'):
                        merged[name][key]=max(int(merged[name].get(key,0)),int(entry.get(key,0)))
            result=[entry for entry in result if entry.get('canonical_name') not in EVOLUTION_PRODUCTS and entry.get('canonical_name') not in EVOLUTION_ALIASES]+list(merged.values())
        from slay_stukov_lab import legacy_title
        for entry in result:
            name = entry.get('canonical_name')
            if name in rows and name not in existing_shared:
                row = rows[name]
                entry.update(name=s.shop_entry_display_name(name),description=s.shop_entry_description(name),
                    icon=s.shop_entry_icon(name),race=row['race'].title(),section=row['category'],
                    category='Unit Unlocks' if name in units else 'Upgrades & Abilities',
                    type='Mercenary' if row['kind']=='mercenary' else 'Building' if row['kind'] in ('building','defense') else 'Unit' if name in units else 'Armory')
            if strain_moved_to_lab(getattr(ctx,'slay_config',{}),name):
                entry['name'] = legacy_title(rows[name])
        return result
    s.inventory_rows = inventory
    _install_related_technology(s)
    _install_consumables(s)
    # Reserve protocol slots while preventing every product acquisition entry.
    import slay_features as features
    import slay_expedition as expedition
    old_award, old_grant = features.award, expedition.grant
    def award(module, ctx, names):
        config = getattr(ctx, 'slay_config', {})
        kept = [name for name in names if not retired_product(name) and name not in EVOLUTION_PRODUCTS]
        converted = {"legacy::" + name for name in kept if strain_moved_to_lab(config, name)}
        if converted:
            from slay_stukov_lab import grant_legacy_samples
            grant_legacy_samples(module, ctx, converted)
            kept = [name for name in kept if not strain_moved_to_lab(config, name)]
        if kept:return old_award(module, ctx, kept)
    def grant(module, ctx, names):
        kept = [name for name in names if not retired_product(name) and name not in EVOLUTION_PRODUCTS]
        if kept:return old_grant(module, ctx, kept)
    features.award, expedition.grant = award, grant
    _install_automatic_evolution_rewards(s)
    old_counts = s._logic_owned_item_counts
    def owned_counts(ctx):
        counts = old_counts(ctx).copy()
        if counts.get(QUEEN_CONTRACT) and commander_selected(getattr(ctx, 'slay_config', {})):
            counts[BROOD_QUEEN] = 1
        for name in RETIRED_PRODUCTS:counts.pop(name, None)
        if commander_selected(getattr(ctx,'slay_config',{})):
            for name,alias in EVOLUTION_PRODUCTS.items():
                value=evolution_count(counts,name)
                if value:counts[name]=counts[alias]=value
        return counts
    s._logic_owned_item_counts = owned_counts
    old_purchased_count=s.purchased_count
    def purchased_count(ctx,name):
        canonical=evolution_product(getattr(ctx,'slay_config',{}),name)
        if commander_selected(getattr(ctx,'slay_config',{})) and canonical in EVOLUTION_ALIASES:
            return max(old_purchased_count(ctx,canonical),old_purchased_count(ctx,EVOLUTION_ALIASES[canonical]))
        return old_purchased_count(ctx,name)
    s.purchased_count=purchased_count
    old_deprecated = s._is_deprecated_item
    s._is_deprecated_item = lambda name,*a,**k:retired_product(name) or old_deprecated(name,*a,**k)
    old_purchase = s.purchase
    def purchase(ctx, name, *a, **k):
        __import__('slay_run_options').normalize_shop_races(ctx)
        if strain_moved_to_lab(getattr(ctx, 'slay_config', {}), name):
            return False, lang('Cultivate this graft in the gene lab.', '请在基因实验室培育该嫁接样本。')
        if commander_selected(getattr(ctx,'slay_config',{})) and name in EVOLUTION_PRODUCTS:return False,lang('Unlock the unit in the culture facility.', '请在感染培养处解锁对应单位。')
        if commander_selected(getattr(ctx,'slay_config',{})):
            from slay_stukov_culture import CULTURES,mercenaries
            if name in CULTURES:return False, lang('Unlock the unit in the culture facility.', '请在感染培养处解锁对应单位。')
            if name in mercenaries():return False, lang('Recruit this unit in the evolution chamber.', '请在进化腔招募对应感染佣兵。')
        if retired_product(name):return False, lang('This mercenary has been retired.', '该佣兵已移除。')
        if not __import__('slay_run_options').shop_race_allowed(s,ctx,name):return False,lang('Race not enabled','未启用该种族')
        return old_purchase(ctx, name, *a, **k)
    s.purchase = purchase
    old_commands = gear_rules.mission_native_commands
    def mission_commands(module, ctx, mid):
        from slay_stukov_lab import native_commands as lab_commands

        return old_commands(module, ctx, mid) + [native_command(module, ctx, mid)] + lab_commands(module, ctx, mid)

    gear_rules.mission_native_commands = mission_commands
    s.SHOP_STOCK_LOGIC_VERSION = max(s.SHOP_STOCK_LOGIC_VERSION,130)


async def sync(bot):
    """Dispatch the actual vector with three bounded replays; no native ack claimed."""
    if not (bot.setup_done and bot.slay_engine_ready and bot.slay_extensions_ready):return
    from worlds.sc2 import slay_the_starcraft as s
    from slay_performance import read_scope
    if not s.enabled(bot.ctx) or not s.state_ready(bot.ctx):return
    import time
    now = time.monotonic()
    build_signature = (getattr(bot.ctx, 'slay_item_revision', 0), repr(getattr(bot.ctx, 'slay_config', {})))
    if build_signature != getattr(bot, 'slay_stukov_heart_products_build_signature', None):
        bot.slay_stukov_heart_products_build_signature = build_signature
        bot.slay_stukov_heart_products_build_failures = 0
        bot.slay_stukov_heart_products_build_retry_after = 0.0
    if getattr(bot, 'slay_stukov_heart_products_build_failures', 0) >= 3:return
    if now < getattr(bot, 'slay_stukov_heart_products_build_retry_after', 0):return
    try:
        from slay_checkpoint_attempt import battle_view
        from slay_stukov_lab import native_commands as lab_commands
        with battle_view(s, bot), read_scope(bot.ctx):
            command = native_command(s, bot.ctx, bot.mission_id)
            graft_commands = lab_commands(s, bot.ctx, bot.mission_id)
    except Exception:
        # Packet construction has no dispatch side effects. Defer its next
        # attempt, but do not cache a revision or claim a native receipt.
        bot.slay_stukov_heart_products_build_failures += 1
        bot.slay_stukov_heart_products_build_retry_after = time.monotonic() + 2.0
        __import__('logging').getLogger('Starcraft2').exception('Stukov product packet construction failed; bounded retry pending')
        return
    bot.slay_stukov_heart_products_build_failures = 0
    bot.slay_stukov_heart_products_build_retry_after = 0.0
    if command != getattr(bot, 'slay_stukov_heart_products_pending_command', None):
        bot.slay_stukov_heart_products_pending_command = command
        bot.slay_stukov_heart_products_first_sent_at = None
        bot.slay_stukov_heart_products_replays = 0
        bot.slay_stukov_heart_products_send_failures = 0
        bot.slay_stukov_heart_products_retry_after = 0.0
    if getattr(bot, 'slay_stukov_heart_products_send_failures', 0) >= 3:return
    if now < getattr(bot, 'slay_stukov_heart_products_retry_after', 0):return
    first_sent = getattr(bot, 'slay_stukov_heart_products_first_sent_at', None)
    replays = getattr(bot, 'slay_stukov_heart_products_replays', 0)
    if first_sent is not None and (replays >= 3 or now < first_sent + (0.5, 2.0, 5.0)[replays]):return
    try:
        await bot.chat_send(command)
        for graft in graft_commands:
            await bot.chat_send(graft)
    except Exception:
        bot.slay_stukov_heart_products_send_failures += 1
        bot.slay_stukov_heart_products_retry_after = time.monotonic() + 2.0
        __import__('logging').getLogger('Starcraft2').exception('Stukov product dispatch failed; bounded retry pending')
        if bot.slay_stukov_heart_products_send_failures >= 3:
            __import__('logging').getLogger('Starcraft2').error('Stukov product dispatch stopped after three failures for this vector')
        return
    if first_sent is None:
        bot.slay_stukov_heart_products_first_sent_at = time.monotonic()
        attempt = 1
    else:
        bot.slay_stukov_heart_products_replays = replays + 1
        attempt = replays + 2
    bot.slay_stukov_heart_products_command = command
    # Compatibility bookkeeping records a dispatch, never a native receipt.
    bot.slay_stukov_heart_products_revision = getattr(bot.ctx, 'slay_item_revision', 0)
    bot.slay_stukov_heart_products_retry_after = 0.0
    __import__('logging').getLogger('Starcraft2').info('Stukov product vector dispatched (%d/4); native receipt not measured', attempt)


def _family(tag):
    if tag == 'CRequirement':return 'Requirement'
    if tag.startswith('CRequirement'):return 'RequirementNode'
    for family in ('Abil','Unit','Upgrade','Button'):
        if tag.startswith('C'+family):return family
    return tag


def _merge_native_node(target, patch):
    """Merge before serialization so each typed ID occurs once per component."""
    import xml.etree.ElementTree as E
    target.attrib.update(patch.attrib)
    children=list(patch)
    repeated = {'AbilArray':'Link','BehaviorArray':'Link','WeaponArray':'Link',
                'TechAliasArray':'value','TechTreeProducedUnitArray':'value','EffectArray':'Reference',
                'AttachProps':'Id'}
    positions={}
    for child in children:
        if not isinstance(child.tag,str):continue
        choices=target.findall(child.tag)
        current=None
        index=child.get('index')
        if child.tag=='CardLayouts':
            if child.get('CardId'):
                current=next((n for n in choices if n.get('CardId')==child.get('CardId')),None)
            else:
                current=next((n for n in choices if not n.get('CardId') and n.get('index','0')==child.get('index','0')),None)
        elif child.tag=='LayoutButtons':
            current=next((n for n in choices if n.attrib==child.attrib),None)
            if current is None and index is not None:current=next((n for n in choices if n.get('index')==index),None)
            if current is None and index is None:
                matches=[n for n in choices if all(n.get(a)==child.get(a) for a in ('Face','Type','Row','Column'))]
                if len(matches)==1:current=matches[0]
                else:current=next((n for n in matches if n.get('AbilCmd')==child.get('AbilCmd')),None)
        elif target.tag=='CEffectModifyPlayer' and child.tag=='Upgrades' and index is None and child.get('Upgrade') is not None:
            # Player upgrade deltas are keyed by upgrade identity here. Merging
            # every unindexed entry into element zero duplicates the last delta.
            current=next((n for n in choices if n.get('Upgrade')==child.get('Upgrade')),None)
        elif child.tag in ('Unit', 'On', 'Aliases', 'Image') and index is None:
            # SC2 uses positional indices for these unindexed arrays. Preserve
            # every train output, actor event and shield wireframe, rather than
            # repeatedly merging them into element zero on the next install.
            position=positions.get(child.tag,0);positions[child.tag]=position+1
            current=next((n for n in choices if n.get('index')==str(position)),None)
            if current is None and position<len(choices):current=choices[position]
        elif index is not None:
            current=next((n for n in choices if n.get('index')==index),None)
            if current is None and index.isdigit():
                position=int(index)
                # Earlier overrides can already have indexed another row in
                # this complete array. Keep the absolute original position;
                # do not append the next override or shift an explicit sparse
                # row whose authored index differs from this position.
                if (position<len(choices) and choices[position].get('index') is None
                        and (child.tag=='On' or all(n.get('index') is None for n in choices))):
                    current=choices[position]
        elif child.tag in repeated:
            attr=repeated[child.tag]
            current=next((n for n in choices if n.get(attr)==child.get(attr)),None)
        elif child.tag=='InfoArray':
            current=next((n for n in choices if n.get('index','0')=='0'),None)
        elif choices:current=choices[0]
        if current is None:target.append(copy.deepcopy(child))
        else:_merge_native_node(current,child)


def _production_button_context(patch):
    return (patch.tag=='CButton' and set(patch.attrib)=={'id'} and len(patch)>0
            and all(child.tag in ('Universal','TooltipFlags') for child in patch))


def _presentation_only(node):
    """A native UI override is not the owner of gameplay definitions."""
    allowed = {'CUnit': {'GlossaryCategory', 'HotkeyCategory', 'GlossaryAlias', 'HotkeyAlias'},
               'CButton': {'Hotkey', 'HotkeyAlias', 'AlertIcon'}}
    fields = [child for child in node if isinstance(child.tag, str)]
    return (node.tag in allowed and set(node.attrib) == {'id'} and bool(fields)
            and all(child.tag in allowed[node.tag] for child in fields))


def materialized_native(trigger_mod, player_mod):
    """Pure build: return path-to-bytes patches without writing target mods.

    Run after donor import and before the hero runtime and global technology
    adapters. Existing unknown ability/behavior additions survive this merge.
    """
    import xml.etree.ElementTree as E
    trigger_mod,player_mod=map(Path,(trigger_mod,player_mod))
    integration=ROOT/'slay_stukov_heart/integration'
    authoritative_path=integration/'production-card-replacements.json'
    authoritative_cards=set(json.loads(authoritative_path.read_text('utf-8-sig'))['units']) if authoritative_path.is_file() else set()
    documents={};owners={};files={};original_documents={};native_button_owners={}
    final_ui_catalogs={'SlayHotkeyFixes.xml','SlayCatalogUIUnitData.xml','SlayCatalogUIButtonData.xml','SlayCombatCorrections.xml'}
    for mod in (player_mod,trigger_mod):
        folder=mod/'Base.SC2Data/GameData'
        standard={'AbilData','ActorData','BehaviorData','ButtonData','EffectData','FootprintData','ModelData','MoverData','RaceData','RequirementData','RequirementNodeData','SoundData','TurretData','UnitData','UpgradeData','ValidatorData','WeaponData'}
        paths=[p for p in sorted(folder.glob('*.xml')) if p.stem in standard]
        include_file=mod/'Base.SC2Data/GameData.xml'
        if include_file.is_file():
            paths.extend(mod/'Base.SC2Data'/n.get('path').replace('\\','/') for n in E.parse(include_file).getroot() if n.tag=='Catalog' and n.get('path'))
        else:paths.extend(sorted(folder.rglob('*.xml')))
        for path in dict.fromkeys(paths):
            if not path.is_file():continue
            tree=E.parse(path,parser=E.XMLParser(target=E.TreeBuilder(insert_comments=True,insert_pis=True)))
            documents[path]=tree
            original_documents[path]=E.tostring(tree.getroot())
            # These final presentation overlays contain only UI fields. Keep
            # gameplay additions on their authored owners when reinstalling;
            # the UI installers regenerate their own catalogs afterwards.
            if path.name in final_ui_catalogs:continue
            for node in tree.getroot():
                if isinstance(node.tag,str) and node.get('id') and not _presentation_only(node):
                    # The hero layer is recopied after product materialization.
                    # Its sparse no-standalone-turret override must not become
                    # the owner of the SCV's entire build ability.
                    if (path.name == 'SlayStukovHeartRuntime.xml' and node.tag == 'CAbilBuild'
                            and node.get('id') == 'AP_SH_InfestedBuildSCV'):
                        continue
                    key=(_family(node.tag),node.get('id'))
                    # Dependency overrides in the trigger mod intentionally win.
                    owners[key]=(path,node)
                    if (node.tag=='CButton' and node.get('id','').startswith('AP_SH_')
                            and path.as_posix().casefold().endswith('/gamedata/stukovheart/ap_sh_buttondata.xml')):
                        native_button_owners[key]=(path,node)
    index_path=trigger_mod/'Base.SC2Data/GameData.xml'
    index=E.parse(index_path)
    touched=set()
    for source in sorted(integration.glob('Product*Data.xml')):
        remaining=E.Element('Catalog')
        for patch in E.parse(source).getroot():
            key=(_family(patch.tag),patch.get('id'))
            # Hero runtime overlays are copied after products. Keep production
            # display flags on their native base, rather than an overlay that
            # is replaced later and changes ownership on the second install.
            owner=native_button_owners.get(key) if _production_button_context(patch) else None
            owner=owner or owners.get(key)
            if owner is not None:
                path,target=owner
                if target.tag!=patch.tag:raise ValueError('Product catalog type changed: '+str(key))
                if key[0]=='Unit' and key[1] in authoritative_cards:
                    fields=copy.deepcopy(patch)
                    for card in list(fields.findall('CardLayouts')):fields.remove(card)
                    _merge_native_node(target,fields)
                    for card in list(target.findall('CardLayouts')):target.remove(card)
                    for card in patch.findall('CardLayouts'):target.append(copy.deepcopy(card))
                elif source.name=='ProductSoundData.xml' and patch.tag=='CSound':
                    # These are reviewed, fully materialized sound objects.
                    # Preserve exact variant counts/weights and removed assets;
                    # a recursive scalar merge would collapse their arrays.
                    target.attrib.clear();target.attrib.update(patch.attrib)
                    for child in list(target):target.remove(child)
                    for child in patch:target.append(copy.deepcopy(child))
                else:_merge_native_node(target,patch)
                touched.add(path)
            else:
                remaining.append(copy.deepcopy(patch))
        if len(remaining):
            relative='GameData/'+source.name
            path=trigger_mod/'Base.SC2Data'/relative
            if path in documents:
                # A new gate may share a registered Product* catalog with old
                # gates. Append it to that document instead of replacing the
                # whole file with only newly introduced rows.
                documents[path].getroot().extend(remaining)
                touched.add(path)
            else:
                E.indent(remaining,space='    ')
                files[path]=E.tostring(remaining,encoding='utf-8',xml_declaration=True)
            if not any(n.get('path')==relative for n in index.getroot()):E.SubElement(index.getroot(),'Catalog',path=relative)
    # STUKOV_SHARED_COMMAND_CARDS_V12
    for shared_id in ('AP_SISCV', 'AP_ZergMercenaryCompound'):
        shared_patch=next(n for n in E.parse(integration/'ProductUnitData.xml').getroot()
                          if n.tag=='CUnit' and n.get('id')==shared_id)
        for provider_path,document in documents.items():
            if provider_path.name in final_ui_catalogs:continue
            for shared in document.getroot():
                if shared.tag!='CUnit' or shared.get('id')!=shared_id or _presentation_only(shared):continue
                abilities=E.Element('CUnit')
                for ability in shared_patch.findall('AbilArray'):abilities.append(copy.deepcopy(ability))
                _merge_native_node(shared,abilities)
                for card in list(shared.findall('CardLayouts')):shared.remove(card)
                for card in shared_patch.findall('CardLayouts'):shared.append(copy.deepcopy(card))
                touched.add(provider_path)
    # Native command-card Requirements replace the cost tooltip context.
    # Keep all production gates in InfoArray/Button; clear the redundant card
    # field in every provider so a lower same-ID layer cannot restore it.
    cost_context_path=integration/'production-cost-context.json'
    if cost_context_path.is_file():
        cost_context=json.loads(cost_context_path.read_text('utf-8-sig'))
        cost_commands={(r['unit'],r['ability'],r['command_index']) for r in cost_context['commands']}
        for provider_path,document in documents.items():
            for unit in document.getroot():
                if unit.tag!='CUnit':continue
                for card in unit.findall('CardLayouts'):
                    for button in card.findall('LayoutButtons'):
                        if button.get('Type')!='AbilCmd' or ',' not in button.get('AbilCmd',''):continue
                        aid,cmd=button.get('AbilCmd').rsplit(',',1)
                        if cmd.startswith(('Train','Build')) and cmd[5:].isdigit():slot=int(cmd[5:])-1
                        elif cmd.isdigit():slot=int(cmd)
                        else:continue
                        if (unit.get('id'),aid,slot) in cost_commands and 'Requirements' in button.attrib:
                            del button.attrib['Requirements'];touched.add(provider_path)
    # Retire the old unowned tooltip abilities. An absent override restores
    # the actual command's resource, food and build-time context; do not leave
    # an empty ability command in a native button's serialized state.
    native_price_faces={n.get('id') for n in E.parse(integration/'ProductButtonData.xml').getroot()
                        if n.tag=='CButton' and n.find('TooltipTimeOverrideAbilCmd') is not None
                        and n.find('TooltipTimeOverrideAbilCmd').get('AbilCmd')==''}
    for provider_path,document in documents.items():
        for node in list(document.getroot()):
            if node.tag=='CButton' and node.get('id') in native_price_faces:
                for override in list(node.findall('TooltipTimeOverrideAbilCmd')):
                    node.remove(override);touched.add(provider_path)
            if node.tag=='CAbilTrain' and node.get('id','').startswith('AP_SH_ProductionDisplay_'):
                document.getroot().remove(node);touched.add(provider_path)
    for path in touched:
        tree=documents[path]
        if E.tostring(tree.getroot())==original_documents[path]:continue
        E.indent(tree,space='    ')
        files[path]=E.tostring(tree.getroot(),encoding='utf-8',xml_declaration=True)
    E.indent(index,space='    ')
    files[index_path]=E.tostring(index.getroot(),encoding='utf-8',xml_declaration=True)
    files[trigger_mod/'Base.SC2Data/Scripts/APStukovHeartProducts.galaxy']=(integration/'APStukovHeartProducts.galaxy').read_bytes()
    for locale in ('enUS','zhCN'):
        for filename in ('GameStrings.txt','ObjectStrings.txt'):
            source=integration/(locale+'.SC2Data/LocalizedData')/filename
            entries=dict(line.split('=',1) for line in source.read_text('utf-8-sig').splitlines() if '=' in line)
            path=trigger_mod/(locale+'.SC2Data/LocalizedData')/filename
            raw=path.read_bytes() if path.is_file() else b''
            old=raw.decode('utf-8-sig');newline='\r\n' if '\r\n' in old else '\n'
            retained=[];seen=set()
            for line in old.splitlines():
                key=line.partition('=')[0]
                if key in entries:
                    if key in seen:continue
                    retained.append(key+'='+entries[key]);seen.add(key)
                else:retained.append(line)
            retained.extend(key+'='+value for key,value in entries.items() if key not in seen)
            files[path]=(b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b'')+(newline.join(retained)+newline).encode('utf-8')
    return files


def install_native(trigger_mod, player_mod):
    """Apply the pure native patch plan to explicit installer target copies."""
    files=materialized_native(trigger_mod,player_mod)
    changed=[]
    for path,content in files.items():
        if path.is_file() and path.read_bytes()==content:continue
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(content);changed.append(str(path))
    return changed
