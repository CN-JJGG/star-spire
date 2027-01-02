"""Local optional rooms and bundles; rewards always use native item identities."""
import copy
import random
from collections import defaultdict
from types import MethodType

BUNDLES = {
    'trooper': ('Dominion Trooper Weapons', 'Dominion Trooper', (
        'B-2 High-Cal LMG (Dominion Trooper)', 'CPO-7 Salamander Flamethrower (Dominion Trooper)', 'Hailstorm Launcher (Dominion Trooper)')),
    'marine': ('Marine Combat Kit', 'Marine', ('Combat Shield (Marine)', 'Progressive Stimpack (Marine)', 'Magrail Munitions (Marine)')),
    'tank': ('Siege Tank Artillery Kit', 'Siege Tank', ('Maelstrom Rounds (Siege Tank)', 'Graduating Range (Siege Tank)', 'Advanced Siege Tech (Siege Tank)')),
    'roach': ('Roach Survival Kit', 'Roach', ('Adaptive Plating (Roach)', 'Glial Reconstitution (Roach)', 'Tunneling Claws (Roach)')),
    'stalker': ('Stalker Combat Kit', 'Stalker', ('Disintegrating Particles (Stalker/Instigator/Slayer)', 'Particle Reflection (Stalker/Instigator/Slayer)', 'Phase Reactor (Stalker)')),
}
PREFIX = 'bundle:'

def standard_room_plans(s,ctx,groups,result):
    rooms=s.state(ctx).setdefault('rooms',{})
    if ctx.slay_config.get("standard_commander_route"):
        if rooms.get("plan_version") == 3:
            return rooms["plans"]
        from slay_standard_route import supply_nodes
        supplies = supply_nodes(result.values(), ctx.slay_config["run_seed"])
        chosen = set(map(int, s.state(ctx).get("chosen", ())))
        plans = {}
        for floor, mids in groups.items():
            key = "a:" + str(floor)
            previous = rooms.get("plans", {}).get(key, {})
            planned = {}
            for mid in mids:
                # Preserve the kind of previously played rooms and their claims.
                visited = mid in chosen or ctx.is_mission_completed(mid)
                was_supply = previous.get(str(mid)) or result[mid].get("room_type")
                if (was_supply if visited else mid in supplies):
                    planned[str(mid)] = "chest"
            plans[key] = planned
        rooms.update(plans=plans, plan_version=3)
        s._persist_state(ctx)
        return plans
    token=(bool(ctx.slay_config.get('standard_supply')),bool(ctx.slay_config.get('standard_signals')),
           int(ctx.slay_config.get('supply_count',4)),int(ctx.slay_config.get('signal_count',4)))
    if rooms.get('plan_version')==2 and rooms.get('plan_settings')==list(token):return rooms['plans']
    # Node decoration must not call chosen_path(): it validates through nodes().
    plans={};chosen={int(mid) for mid in s.state(ctx).get('chosen',[]) if str(mid).lstrip('-').isdigit()};occupied=defaultdict(list);remaining={}
    if not groups:return plans
    first,last=min(groups),max(groups)
    for floor,mids in groups.items():
        if floor in (first,last):continue
        rng=random.Random(f"{ctx.slay_config.get('run_seed')}:standard-rooms:{floor}")
        available=sorted(mid for mid in mids if mid not in chosen and not ctx.is_mission_completed(mid));rng.shuffle(available)
        old=rooms.get('plans',{}).get('a:'+str(floor),{})
        locked={mid:kind for mid,kind in old.items() if int(mid) in chosen or ctx.is_mission_completed(int(mid))}
        plans['a:'+str(floor)]=locked
        occupied[floor]=list(locked.values())
        # A battle always remains on each row, including two-choice rows.
        remaining[floor]=available[:max(0,len(mids)-1-len(locked))]
    for kind,flag,quantity in [('chest',token[0],token[2]),('event',token[1],token[3])]:
        count=max(0,quantity-sum(v==kind for p in plans.values() for v in p.values())) if flag else 0
        used={f for f,kinds in occupied.items() if kind in kinds}
        for i in range(count):
            available=[f for f,ids in remaining.items() if ids and f not in used]
            if ctx.slay_config.get('standard_commander_route'):
                # At most nine service floors on any thirty-floor route.
                service_floors={f for f,kinds in occupied.items() if kinds}
                if len(service_floors)>=9:available=[f for f in available if f in service_floors]
            if not available:break
            target=first+(i+.5)*(last-first)/max(1,count)
            floor=min(available,key=lambda f:abs(f-target)+len(occupied[f])*2)
            plans['a:'+str(floor)][str(remaining[floor].pop())]=kind
            occupied[floor].append(kind);used.add(floor)
    rooms.update(plans=plans,plan_version=2,plan_settings=list(token));s._persist_state(ctx)
    return plans

def kit_tech_allowed(s,name):
    if __import__('slay_balance').removed(name):return False
    return not (name.casefold().startswith(('progressive ', 'progression::')) or '渐进' in name or s._is_general_upgrade_item(name) or s._is_explicit_race_global_upgrade(name))

def base_unit(unit):
    """Presentation relationship only; does not grant units or alter eligibility."""
    from worlds.sc2 import slay_the_starcraft as s
    if unit.startswith("PROGRESSION::royal_"):
        from slay_balance import ASSOCIATIONS
        return next((base for base, variants in ASSOCIATIONS.items() if unit in variants), None)
    royal = {
        'Primal Zergling': 'Zergling',
        'Primal Hydralisk': 'Hydralisk',
        'Primal Igniter': 'Roach',
        'Tyrannozor': 'Ultralisk',
        'Pride of Augustgrad': 'Battlecruiser', 'Sky Fury': 'Viking',
        'Shock Division': 'Siege Tank', 'Blackhammer': 'Thor',
        'Aegis Guard': 'Marauder', "Emperor's Shadow": 'Ghost',
        'Son of Korhal': 'Marine', 'Bulwark Company': 'Goliath',
        'Field Response Theta': 'Medic', "Emperor's Guardian": 'Liberator',
        'Night Hawk': 'Wraith', 'Night Wolf': 'Banshee',
    }
    return royal.get(unit) or next((parent for parent, variants in
        s.MERCENARY_BASE_UNIT_EQUIVALENTS.items() if unit in variants), None)

def display_related_tech(ctx, unit):
    """Include the base unit itself and its upgrades in shop/inventory details."""
    from worlds.sc2 import slay_the_starcraft as s
    parent = base_unit(unit)
    own = list(related_tech(ctx, unit))
    from slay_legendary_research import ROWS,parents
    from slay_balance import associated
    chassis=associated(s,{unit,research_chassis(unit),parent or unit})
    counts=s._logic_owned_item_counts(ctx)
    known={n for n,_ in own}
    own.extend((n,counts.get(n,0)) for n in ROWS if n not in known and chassis.intersection(parents(s,n)))
    if not parent:
        return own
    counts = s._logic_owned_item_counts(ctx)
    result = [(parent, int(counts.get(parent, 0)))]
    seen = {parent}
    for name, count in related_tech(ctx, parent) + own:
        if name not in seen:
            result.append((name, count)); seen.add(name)
    return result

_CUSTOM_TECH_LINK_CACHE = None


def _custom_technology_links(s):
    """Index explicit local-upgrade parents once after the item installers finish."""
    global _CUSTOM_TECH_LINK_CACHE
    from slay_balance import removed
    table = s._item_table()
    token = (s._unit_specific_parent_names, s._is_unit_specific_upgrade, len(table))
    if _CUSTOM_TECH_LINK_CACHE is not None and _CUSTOM_TECH_LINK_CACHE[0] == token:
        return _CUSTOM_TECH_LINK_CACHE[1]
    links = defaultdict(set)
    for name, item in table.items():
        if (item.number >= 0 or not s._is_unit_specific_upgrade(name)
                or s._is_general_upgrade_item(name) or s._is_explicit_race_global_upgrade(name)
                or removed(name)):
            continue
        for parent in s._unit_specific_parent_names(name):
            links[parent].add(name)
    index = {parent: tuple(sorted(names)) for parent, names in links.items()}
    _CUSTOM_TECH_LINK_CACHE = (token, index)
    return index


def research_chassis(unit):
    if unit.startswith("dehaka_unit::"):
        from slay_dehaka_genetics import unit_rows
        native = unit.removeprefix("dehaka_unit::")
        chassis = unit_rows().get(native, {}).get("ordinary_parent")
        return chassis or {
            "AP_DH_DehakaDakrun": "Ultralisk", "AP_DH_DehakaGlevig": "Roach",
            "AP_DH_DehakaMurvar": "Swarm Host", "AP_DH_DehakaViper": "Viper",
        }.get(native, unit)
    if unit.startswith("PROGRESSION::scavenger_"):
        from slay_scavengers import specs
        if specs().get(unit, {}).get("kind") == "unit":
            return "Goliath"  # All four use the combined vehicle and ship upgrades.
    return base_unit(unit) or unit


def infested_research(unit):
    from slay_stukov_heart_compat import catalog
    from slay_stukov_heart_products import specs
    native = specs().get(unit, {}).get("unit_id")
    profile = catalog()["profiles"].get(native, {})
    tracks = {
        "TerranInfantryWeapons": "Terran Infantry Weapon", "TerranInfantryArmors": "Terran Infantry Armor",
        "TerranVehicleWeapons": "Terran Vehicle Weapon", "TerranShipWeapons": "Terran Vehicle Weapon",
        "TerranVehicleArmors": "Terran Vehicle Armor", "TerranShipArmors": "Terran Vehicle Armor",
        "ZergMeleeWeapons": "Zerg Melee Attack", "ZergMissileWeapons": "Zerg Missile Attack",
        "ZergGroundArmors": "Zerg Ground Carapace", "ZergFlyerWeapons": "Zerg Flyer Attack",
        "ZergFlyerArmors": "Zerg Flyer Carapace",
    }
    return {"Progressive " + tracks[track] for track in (*profile.get("weapons", ()), *profile.get("armor", ()))}


def basic_research_for(unit, *, stukov=False):
    from worlds.sc2.item import item_groups as groups
    from slay_commanders import PROTOSS_STRUCTURES, HELLBAT
    parent = research_chassis(unit)
    if parent == HELLBAT:
        parent = "Hellion"
    categories = (
        ("Terran Infantry Weapon", groups.barracks_wa_group),
        ("Terran Infantry Armor", groups.barracks_units),
        ("Terran Vehicle Weapon", groups.factory_wa_group + groups.starport_wa_group + ["Raven"]),
        ("Terran Vehicle Armor", groups.factory_units + groups.starport_units),
        ("Zerg Melee Attack", groups.zerg_melee_wa + ["Hunterling"]),
        ("Zerg Missile Attack", groups.zerg_ranged_wa + ["Bullfrog", "Quake Beast"]),
        ("Zerg Ground Carapace", groups.zerg_ground_units + ["Hunterling", "Bullfrog", "Quake Beast"]),
        ("Zerg Flyer Attack", groups.zerg_air_units),
        ("Zerg Flyer Carapace", groups.zerg_air_units + ["Overlord", "Overseer", "Yggdrasil"]),
    )
    ground = groups.protoss_ground_wa + ["Disruptor", "PROGRESSION::protoss_reaffirmer", "PROGRESSION::protoss_nebula_templar"]
    air = groups.protoss_air_wa + ["Warp Prism", "PROGRESSION::protoss_clamor"]
    categories += (("Protoss Ground Weapon", ground), ("Protoss Ground Armor", ground + ["Havoc"]),
                   ("Protoss Air Weapon", air), ("Protoss Air Armor", air + ["Observer"]),
                   ("Protoss Shields", ground + air + ["Havoc", "Observer", *PROTOSS_STRUCTURES]))
    from worlds.sc2.item.item_parents import parent_item_to_children
    from slay_local_item_ids import RESEARCH_NAMES, SHIP_PARTNERS
    links = set(parent_item_to_children.get(unit, ())) | set(parent_item_to_children.get(parent, ()))
    inferred = {"Progressive " + name for name, units in categories if parent in units}
    if unit == "dehaka_unit::AP_DH_DehakaUltraliskLevel3":
        inferred.add("Progressive Zerg Missile Attack")
    if stukov or unit.startswith("stukov_heart::"):
        inferred.update(infested_research(unit))
    return [name for name in RESEARCH_NAMES
            if name in inferred or name in links or SHIP_PARTNERS.get(name) in links]


def related_tech(ctx, unit):
    from slay_local_item_ids import retired_research
    # Local expansions extend the data before it reaches any unit card or kit.
    return list({name: level for name, level in _unit_tech_rows(ctx, unit)
                 if name not in retired_research()}.items())


def _unit_tech_rows(ctx, unit):
    from worlds.sc2 import slay_the_starcraft as s
    from worlds.sc2.item.item_parents import parent_item_to_children
    from slay_local_item_ids import RESEARCH_NAMES, retired_research
    # AP supplies both individual and bundled parents. Resolve combat upgrades
    # once via the chassis below so old and new identities never produce two icons.
    children = set(parent_item_to_children.get(unit, ())).difference(retired_research(), RESEARCH_NAMES)
    counts = s._logic_owned_item_counts(ctx)
    result = [(name, int(counts.get(name, 0))) for name in sorted(set(children))
            if name in s._item_table() and s._item_table()[name].code is not None
            and not s._is_general_upgrade_item(name) and not s._is_explicit_race_global_upgrade(name)]
    seen = {name for name, count in result}
    for name in _custom_technology_links(s).get(unit, ()):
        if name not in seen and name not in retired_research() and name not in RESEARCH_NAMES:
            count = counts[name] if name in counts else s.purchased_count(ctx, name)
            result.append((name, int(count))); seen.add(name)
    from slay_stukov_heart_products import commander_selected
    for name in basic_research_for(unit, stukov=commander_selected(ctx.slay_config)):
        if name not in seen:
            result.append((name, s.basic_research_level(ctx, name)))
    from slay_commanders import BUILDING_TECH
    for name,parent in BUILDING_TECH.items():
        if parent==unit and name not in {tech for tech,_ in result}:result.append((name,int(counts.get(name,0))))
    if unit=='Colossus':result.extend((n,s.purchased_count(ctx,n)) for n in s.COLOSSUS_TECH)
    return result

def missing_parts(s, ctx, key):
    if key not in BUNDLES or not s.state_ready(ctx): return []
    if key.startswith('full_') and ctx.slay_config.get('game_mode') != 'expedition':return []
    _, parent, parts = BUNDLES[key]
    table = s._item_table()
    races = ctx.slay_config.get('races')
    if races and table[parent].race.name.lower() not in races: return []
    owned = s._logic_owned_item_counts(ctx).get(parent, 0) > 0
    # A missing parent is bundled explicitly; do not require owning it to see the section.
    result = [] if owned else [parent]
    result += [name for name in parts if name in table and kit_tech_allowed(s,name) and
               (s.can_buy_shop_item(ctx, name) if owned else s._eligible_to_buy(ctx, name, alongside=(parent,)))]
    return result

def install(s):
    if getattr(s, '_features_installed', False): return
    s._features_installed = True
    native_nodes, native_sanitize = s.nodes, s._sanitize_state
    native_init = s.initialize_context
    def sanitize(value):
        result = native_sanitize(value)
        if isinstance(value, dict) and isinstance(value.get('rooms'), dict):
            result['rooms'] = copy.deepcopy(value['rooms'])
        return result
    s._sanitize_state = sanitize
    def bind_completion(ctx):
        if getattr(ctx, '_rooms_completion_bound', False): return
        original = ctx.is_mission_completed
        def completed(_ctx, mid):
            room_done=str(mid) in s.state(_ctx).get('rooms', {}).get('completed', [])
            config=getattr(_ctx,'slay_config',{})
            if (config.get('nodes',{}).get(str(mid),{}) or {}).get('room_type'):
                return room_done
            return room_done or original(mid)
        ctx.is_mission_completed = MethodType(completed, ctx)
        ctx._rooms_completion_bound = True
    def initialize_context(ctx):
        native_init(ctx)
        if s.enabled(ctx): bind_completion(ctx)
    s.initialize_context = initialize_context
    def nodes(ctx):
        result = native_nodes(ctx)
        if not s.enabled(ctx) or not s.state_ready(ctx): return result
        bind_completion(ctx)
        # Standard and Endless retain their original battle-only routes.
        # Adventure rooms are generated explicitly by slay_expedition.
        if ctx.slay_config.get('game_mode') != 'adventure' or not (ctx.slay_config.get('standard_commander_route') or ctx.slay_config.get('standard_supply') or ctx.slay_config.get('standard_signals')): return result
        rooms = s.state(ctx).setdefault('rooms', {})
        plans = rooms.setdefault('plans', {})
        groups = defaultdict(list)
        for mid, data in result.items():
            if mid > 0: groups[int(data.get('layer', 0))].append(mid)
        last = max(groups, default=0)
        chosen = set(s.state(ctx).get('chosen', []))
        eligible=sorted(f for f,mids in groups.items() if f!=min(groups) and f!=last and len(mids)>=2)
        plans=standard_room_plans(s,ctx,groups,result)
        for floor, mids in groups.items():
            # Never convert a selected battle, a sole route, or the adventure finale.
            if (len(mids) < 2 and not ctx.slay_config.get('standard_commander_route')) or floor == min(groups) or (not s.endless_mode(ctx) and floor == last): continue
            token = ('e:' if s.endless_mode(ctx) else 'a:') + str(floor)
            for raw, kind in plans.get(token,{}).items():
                mid = int(raw)
                if mid not in result: continue
                data = result[mid]
                data.update(room_type=kind, mission_name='Treasure Room' if kind == 'chest' else 'Event Room (Coming Soon)',
                            credit_reward=0, danger_credit_bonus=0, high_risk=False, mutators=[], blessings=[], mutation_value=0, blessing_value=0)
        from slay_events import room_key
        records=rooms.get('events',{})
        for mid,data in result.items():
            if data.get('room_type')!='event':continue
            key=room_key(s,ctx,data,mid);data['event_key']=key
            record=records.get(key)
            data['mission_name']=record['title'] if record and record.get('selected') else 'Unknown Signal'
            if record and record.get('selected'):data['event_record']=copy.deepcopy(record)
        return result
    s.nodes = nodes
    native_can_launch, native_commit = s.can_launch, s.commit_mission
    def can_launch(ctx, mid):
        return native_can_launch(ctx, mid)
    def commit_mission(ctx, mid):
        if (s.node(ctx, mid) or {}).get('room_type'): return False
        return native_commit(ctx, mid)
    s.can_launch, s.commit_mission = can_launch, commit_mission
    original_sections, original_price = s.shop_sections, s.price_for_item
    original_render, original_purchase = s.shop_render_states, s.purchase
    original_display, original_desc, original_icon = s.shop_entry_display_name, s.shop_entry_description, s.shop_entry_icon
    def shop_sections(ctx, stock=None):
        sections = original_sections(ctx, stock)
        if not s.enabled(ctx) or not s.state_ready(ctx): return sections
        if ctx.slay_config.get('game_mode')=='expedition':return sections
        state = s.state(ctx)
        token = f"v2:{s.victory_count(ctx)}:{state.get('shop_reroll_nonce', 0)}"
        rooms = state.setdefault('rooms', {})
        if rooms.get('bundle_cycle') != token:
            candidates = [PREFIX + key for key in BUNDLES if len(missing_parts(s, ctx, key)) >= 2]
            rng = random.Random(f"{ctx.slay_config.get('run_seed', '')}:bundles:{token}")
            rooms['bundle_stock'] = rng.sample(candidates, min(2, len(candidates)))
            rooms['bundle_cycle'] = token
            s._persist_state(ctx)
        bundles = list(s.state(ctx).get('rooms', {}).get('bundle_stock', []))
        if ctx.slay_config.get('unlock_all'):bundles=[PREFIX+key for key in BUNDLES if len(missing_parts(s,ctx,key))>=2]
        return sections + [('Talent Bundles', bundles)]
    def price_for_item(name, ctx=None, **kwargs):
        if not name.startswith(PREFIX): return original_price(name, ctx, **kwargs)
        return max(1,round(sum(original_price(n, None, **kwargs) for n in missing_parts(s, ctx, name[len(PREFIX):]))))
    def shop_render_states(ctx, names, **kwargs):
        result = original_render(ctx, [n for n in names if not n.startswith(PREFIX)], **kwargs)
        for name in names:
            if name.startswith(PREFIX):
                result[name] = (int(s.state(ctx).get('rooms', {}).get('bundles', {}).get(name, 0)),
                                len(missing_parts(s, ctx, name[len(PREFIX):])) >= 2, price_for_item(name, ctx, **kwargs))
        return result
    def purchase(ctx, name, **kwargs):
        if not name.startswith(PREFIX): return original_purchase(ctx, name, **kwargs)
        if not s.enabled(ctx) or not s.state_ready(ctx): return False, 'Run state is loading.'
        parts = missing_parts(s, ctx, name[len(PREFIX):])
        price = price_for_item(name, ctx)
        stock = dict(shop_sections(ctx)).get('Talent Bundles', [])
        if name not in stock or len(parts) < 2 or __import__("slay_mengsk_statecraft").spending_power(s, ctx) < price: return False, 'Bundle is unavailable.'
        before = copy.deepcopy(s.state(ctx))
        try:
            award(s, ctx, parts)
            s.state(ctx)['spent'] += price
            counter = s.state(ctx).setdefault('rooms', {}).setdefault('bundles', {})
            counter[name] = counter.get(name, 0) + 1
            s._persist_state(ctx)
        except Exception:
            ctx.slay_state = before
            raise
        s._request_live_item_refresh(ctx)
        return True, 'Purchased: ' + original_display(parts[0]) + ' + ' + str(len(parts)-1)
    s.shop_sections, s.price_for_item, s.shop_render_states, s.purchase = shop_sections, price_for_item, shop_render_states, purchase
    s.shop_entry_display_name = lambda n: BUNDLES[n[len(PREFIX):]][0] if n.startswith(PREFIX) else original_display(n)
    s.shop_entry_description = lambda n: ('缺失单位和专属科技的原价总和；不含渐进式科技，不参与商店通用折扣。' if __import__('slay_zhcn').LANGUAGE=='zhCN' else 'Base total of missing units and specific technologies. Excludes progressive technologies and general shop sales.') if n.startswith(PREFIX) else original_desc(n)
    s.shop_entry_icon = lambda n: original_icon(BUNDLES[n[len(PREFIX):]][2][0]) if n.startswith(PREFIX) else original_icon(n)

def award(s, ctx, names):
    from slay_adventure_gear import gear_race_allowed
    from slay_legendary_research import eligible_grants
    for name in eligible_grants(s,ctx,names):
        if not gear_race_allowed(ctx,name):continue
        purchases = s.state(ctx).setdefault('purchases', {})
        purchases[name] = purchases.get(name, 0) + 1

def current_chest_offers(s, ctx, offers, key):
    from slay_local_item_ids import checkpoint_research, retired_research, RESEARCH_NAMES
    saved = offers[key]
    if not any(name in retired_research() for name in saved):
        return saved
    seed = ctx.slay_config.get("run_seed", "")
    used = set(saved).difference(retired_research())
    current = []
    for i, name in enumerate(saved):
        if name in retired_research():
            name = checkpoint_research(name, seed, f"chest:{key}:{i}")
            if name in used:
                race = name.split()[1]
                alternatives = [tech for tech in RESEARCH_NAMES if tech.split()[1] == race and tech not in used]
                if not alternatives:
                    continue
                name = random.Random(f"{seed}:chest:{key}:{i}").choice(alternatives)
            used.add(name)
        current.append(name)
    offers[key] = current
    s._persist_state(ctx)
    return current


def chest_offers(ctx, mid):
    from worlds.sc2 import slay_the_starcraft as s
    from BaseClasses import ItemClassification
    from worlds.sc2.item.item_tables import key_item_table
    data = s.node(ctx, mid) or {}
    if data.get('room_type') != 'chest' or not s.can_launch(ctx, mid): return []
    if ctx.slay_config.get('game_mode') == 'expedition':
        from slay_expedition import enter_cache, reward_pool
        enter_cache(ctx, mid)
        key = 'expedition:' + str(mid)
        offers = s.state(ctx).setdefault('rooms', {}).setdefault('offers', {})
        if key not in offers:
            pool = reward_pool(s, ctx)
            offers[key] = random.Random(f"{ctx.slay_config['run_seed']}:cache:{mid}").sample(pool, min(3, len(pool)))
            s._persist_state(ctx)
        return current_chest_offers(s, ctx, offers, key)
    floor = data.get('layer', 0)
    key = ('e:' if s.endless_mode(ctx) else 'a:') + f'{floor}:{mid}'
    offers = s.state(ctx).setdefault('rooms', {}).setdefault('offers', {})
    saved = offers.get(key, [])
    from slay_adventure_gear import RELIC,restricted_blessing_relic
    if key not in offers or any(name in key_item_table or (name.startswith(RELIC) and
            restricted_blessing_relic(ctx,name[len(RELIC):])) for name in saved):
        pool = [name for name, item in s._item_table().items() if item.code is not None
                and name not in key_item_table
                and not item.classification & ItemClassification.trap
                and s.shop_category_for_item(name, ctx, s._owned_unlock_names(ctx)) in
                ('Terran Units', 'Zerg Units', 'Protoss Units', 'Terran Upgrades', 'Zerg Upgrades', 'Protoss Upgrades', 'General Upgrades', 'Defensive Structures & Detectors')
                and s.can_buy_shop_item(ctx, name)
                and (not ctx.slay_config.get('races') or str(getattr(item.race, 'name', '')).lower() in set(ctx.slay_config['races']) | {'any'})]
        from slay_adventure_gear import available_catalog,POTION,RELIC
        from slay_gear_rules import owned_relic
        for prefix,kind in [(POTION,'potion'),(RELIC,'relic')]:
            pool.extend(prefix+e for e in available_catalog(ctx,kind) if prefix==POTION or not owned_relic(s,ctx,e))
        rng = random.Random(f"{ctx.slay_config.get('run_seed', '')}:treasure:{key}")
        kept = [name for name in saved if name in pool]
        remaining = sorted(set(pool) - set(kept))
        offers[key] = kept + rng.sample(remaining, min(3-len(kept), len(remaining)))
        s._persist_state(ctx)
    return current_chest_offers(s, ctx, offers, key)

def claim_chest(ctx, mid, item):
    from worlds.sc2 import slay_the_starcraft as s
    if item not in chest_offers(ctx, mid): return False
    before = copy.deepcopy(s.state(ctx))
    try:
        from slay_relic_expansion import grant_cache_item
        if not grant_cache_item(s, ctx, item):return False
        if s.endless_mode(ctx):
            s.state(ctx)['endless']['selected'] = mid
            if not s.complete_endless_mission(ctx, mid, s.state(ctx)['endless']['floor']):
                ctx.slay_state = before
                return False
        else:
            s.state(ctx).setdefault('chosen', []).append(mid)
            s.state(ctx).setdefault('rooms', {}).setdefault('completed', []).append(str(mid))
            __import__('slay_adventure_shop').record_room_completion(s,ctx,mid)
            ctx.slay_completed_missions_signature = None
            s._persist_state(ctx)
    except Exception:
        ctx.slay_state = before
        raise
    s._request_live_item_refresh(ctx)
    return True
