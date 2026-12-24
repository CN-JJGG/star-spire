"""Nerazim reinforcements: native catalogs, shop relationships and purchase sync."""
from functools import lru_cache
from pathlib import Path
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
GROUPS = ('reaffirmer', 'clamor', 'nebula', 'integration')


@lru_cache(maxsize=1)
def catalog():
    path = ROOT / 'slay_protoss_expansion/catalog.json'
    return json.loads(path.read_text('utf-8')) if path.is_file() else {'items': {}, 'shared': {}}


def specs():
    return catalog()['items']


@lru_cache(maxsize=1)
def item_aliases():
    """Resolve client item keys and their authored native/display identities."""
    aliases = {}
    for name, row in specs().items():
        identities = (name, row.get('unit_id'), row.get('actor_id'),
                      row.get('native_upgrade'), *row.get('forms', ()),
                      *row.get('name', {}).values())
        for identity in identities:
            if identity:
                aliases.setdefault(str(identity).casefold(), name)
    return aliases


def canonical_item(name):
    return item_aliases().get(str(name).casefold(), str(name))


def native_command(s, ctx, mid=None):
    from slay_run_options import disabled_items
    disabled = set(disabled_items(s, ctx))
    counts = s._logic_owned_item_counts(ctx)
    return '?SlayProtossExpansion ' + ' '.join(str(
        0 if name in disabled else min(row['max_level'], max(0, int(counts.get(name, 0))))
    ) for name, row in specs().items())


def install(s):
    if getattr(s, '_protoss_expansion_installed', False) or not specs():
        return
    s._protoss_expansion_installed = True
    s.SHOP_STOCK_LOGIC_VERSION = max(s.SHOP_STOCK_LOGIC_VERSION, 121)
    from worlds.sc2.item import ItemData, ProtossItemType
    from worlds.sc2.mission_tables import SC2Race
    from slay_expedition import lang
    from slay_adventure_shop import remaining
    import slay_balance as balance
    import slay_gear_rules as gear_rules
    import slay_commanders as commanders
    rows, shared = specs(), catalog().get('shared', {})
    units = {name for name, row in rows.items() if row['kind'] == 'unit'}
    technologies = set(rows) - units
    mercenaries = {name for name in units if rows[name].get('mercenary')}
    s.PROTOSS_MERCENARY_ITEMS = tuple(dict.fromkeys((*s.PROTOSS_MERCENARY_ITEMS, *sorted(mercenaries))))
    table = dict(s._item_table())
    for name, row in rows.items():
        table[name] = ItemData(None, ProtossItemType.Unit_2 if name in units else ProtossItemType.Forge_5,
                               -1, SC2Race.PROTOSS, quantity=row['max_level'],
                               parent=(row.get('requires_any') or [None])[0])
        s.PROGRESSION_DISPLAY_NAMES[name] = row['name']['enUS']
        s.PROGRESSION_DESCRIPTIONS[name] = row['description']['enUS']
        balance.rules()['items'][name] = {'quality': row['quality']}
        s._AP_ITEM_DOCS.setdefault(name, {}).update(description=row['description']['enUS'],
                                                   icon=str(ROOT / row['ui_icon']))
    @lru_cache(maxsize=1)
    def item_table():
        return table
    s._item_table = item_table
    factions = commanders.unit_metadata()['protoss_factions']
    factions.update({name: rows[name]['faction'] for name in units})
    biological = commanders.unit_metadata().get('biological_units', [])
    for name in units:
        if rows[name].get('biological') and name not in biological:
            biological.append(name)
    old_parents = s._unit_specific_parent_names
    def parents(name, *args, **kwargs):
        if name in rows:
            return tuple(rows[name].get('requires_any', ()))
        return tuple(dict.fromkeys((*old_parents(name, *args, **kwargs),
                                    *shared.get(name, {}).get('requires_any', ()))))
    s._unit_specific_parent_names = parents
    old_contract = s._effective_mercenary_contract_for_item
    def contract(ctx, name, data=None, owned_unlocks=None, table=None):
        if name in shared:
            table = s._item_table() if table is None else table
            owned = s._owned_unlock_names(ctx) if owned_unlocks is None else owned_unlocks
            # A shared High Templar research keeps its ordinary-unit route.
            if any(s._specific_parent_is_owned(ctx, parent, owned, table)
                   for parent in old_parents(name, table)):
                return None
            if any(parent in owned for parent in shared[name].get('requires_any', ())):
                return s.PROTOSS_CONTRACTS
            return None
        return old_contract(ctx, name, data, owned_unlocks, table)
    s._effective_mercenary_contract_for_item = contract
    old_specific = s._is_unit_specific_upgrade
    s._is_unit_specific_upgrade = lambda name, *a, **k: name in technologies or old_specific(name, *a, **k)
    old_category = s.shop_category_for_item
    def category(name, *args, **kwargs):
        if name in rows:
            return 'Mercenaries' if name in mercenaries else ('Protoss Units' if name in units else 'Protoss Upgrades')
        return old_category(name, *args, **kwargs)
    s.shop_category_for_item = category
    old_description, old_name, old_icon = s.shop_entry_description, s.shop_entry_display_name, s.shop_entry_icon
    def description(name):
        row = rows.get(name) or shared.get(name)
        return lang(row['description']['enUS'], row['description']['zhCN']) if row and 'description' in row else old_description(name)
    def display(name):
        row = rows.get(name) or shared.get(name)
        if row and 'name' in row:
            return lang(row['name']['enUS'], row['name']['zhCN'])
        text = old_name(name)
        if name in shared:
            label = lang('Nebula Templar', '星云圣堂武士')
            if label not in text:
                text = text[:-1] + lang(', ', '、') + label + text[-1] if text.endswith((')', '）')) else text + lang(' (', '（') + label + lang(')', '）')
        return text
    s.shop_entry_description, s.shop_entry_display_name = description, display
    s.shop_entry_icon = lambda name: str(ROOT / rows[name]['ui_icon']) if name in rows else old_icon(name)
    old_price = s._price_for_item_before_track_discount
    def price(name, ctx=None):
        if name not in rows:
            return old_price(name, ctx)
        row = rows[name]
        base = row.get('shop_price', 300 if name in mercenaries else 150 if name in units else
                       __import__('slay_balance').tech_prices(ctx)[row['quality'] - 1])
        return s._same_shop_50_percent_price(base, s._shop_cycle_purchase_count(ctx, name)) if ctx is not None and row['max_level'] > 1 else base
    s._price_for_item_before_track_discount = price
    old_can = s.can_buy_shop_item
    def can(ctx, name, *args, **kwargs):
        if name not in rows:
            return old_can(ctx, name, *args, **kwargs)
        row = rows[name]
        if __import__('slay_developer_mode').enabled(ctx):
            return s.state_ready(ctx) and s.purchased_count(ctx, name) < row['max_level']
        if not s.enabled(ctx) or not s.state_ready(ctx):
            return False
        if ctx.slay_config.get('game_mode') == 'expedition' and remaining(s, ctx) <= 0:
            return False
        from slay_run_options import selected_shop_races, disabled_items
        if name in set(disabled_items(s, ctx)) or 'protoss' not in selected_shop_races(ctx):
            return False
        if s.purchased_count(ctx, name) >= row['max_level']:
            return False
        owned = s._logic_owned_item_counts(ctx)
        if not ctx.slay_config.get('unlock_all'):
            if name in mercenaries and not s._progression_owned(ctx, s.PROTOSS_CONTRACTS):
                return False
            if row.get('requires_any') and not any(owned.get(parent, 0) > 0 for parent in row['requires_any']):
                return False
        return True
    s.can_buy_shop_item = can
    old_eligible = s._eligible_to_buy
    s._eligible_to_buy = lambda ctx, name: can(ctx, name) if name in rows else old_eligible(ctx, name)
    old_candidates = s.shop_candidates
    def candidates(ctx, *args, **kwargs):
        result = list(old_candidates(ctx, *args, **kwargs))
        result.extend(name for name in rows if name not in result and can(ctx, name))
        return result
    s.shop_candidates = candidates
    old_inventory = s.inventory_rows
    def inventory(ctx):
        result = old_inventory(ctx)
        for entry in result:
            name = entry.get('canonical_name')
            if name in rows:
                entry.update(name=s.shop_entry_display_name(name), description=s.shop_entry_description(name),
                             race='Protoss', category='Unit Unlocks' if name in units else 'Upgrades & Abilities',
                             section=s.shop_category_for_item(name), type='Unit' if name in units else 'Forge')
                if name in units:
                    entry['faction'] = commanders.faction_text(s, name)
                    if commanders.active(s, ctx, 'commander_unity'):
                        entry['description'] = commanders.faction_description(s, name, entry['description'])
        return result
    s.inventory_rows = inventory
    old_commands = gear_rules.mission_native_commands
    gear_rules.mission_native_commands = lambda module, ctx, mid: old_commands(module, ctx, mid) + [native_command(module, ctx, mid)]
    import slay_protoss_presentation
    slay_protoss_presentation.install(s)


async def sync(bot):
    if not (bot.setup_done and bot.slay_engine_ready and bot.slay_extensions_ready):
        return
    revision = getattr(bot.ctx, 'slay_item_revision', 0)
    if revision == getattr(bot, 'slay_protoss_expansion_revision', None):
        return
    import time
    now = time.monotonic()
    if now < getattr(bot, 'slay_protoss_expansion_retry_after', 0.0):
        return
    try:
        from worlds.sc2 import slay_the_starcraft as s
        from slay_performance import read_scope
        if not s.enabled(bot.ctx) or not s.state_ready(bot.ctx):
            return
        from slay_checkpoint_attempt import battle_view
        with battle_view(s, bot), read_scope(bot.ctx):
            command = native_command(s, bot.ctx, bot.mission_id)
        if command != getattr(bot, 'slay_protoss_expansion_command', None):
            await bot.chat_send(command)
        bot.slay_protoss_expansion_command = command
        bot.slay_protoss_expansion_revision = revision
        bot.slay_protoss_expansion_retry_after = 0.0
    except Exception:
        bot.slay_protoss_expansion_retry_after = now + 2.0
        __import__('logging').getLogger('Starcraft2').exception('Protoss purchase synchronization failed; retained for retry')


def native_files(source):
    """Return one collision-checked map of component members to authored bytes."""
    source = Path(source)
    files, keys, owners = {}, {}, {}
    for group in GROUPS:
        folder = source / 'slay_protoss_expansion' / group
        for path in sorted(folder.rglob('*')):
            if not path.is_file():
                continue
            rel = path.relative_to(folder)
            if rel.parts[0] not in ('Base.SC2Data', 'Base.SC2Assets'):
                continue
            if rel.as_posix() == 'Base.SC2Data/GameData.xml':
                continue
            if rel.parts[:2] == ('Base.SC2Data', 'GameData') and path.suffix == '.xml':
                rel = Path('Base.SC2Data/GameData/ProtossExpansion') / group / Path(*rel.parts[2:])
            key = rel.as_posix().casefold()
            content = path.read_bytes()
            if key in keys:
                if files[keys[key]] != content:
                    raise ValueError('Conflicting Protoss resource: ' + str(rel))
                continue
            keys[key] = rel.as_posix()
            if rel.parts[:2] == ('Base.SC2Data', 'GameData') and path.suffix == '.xml':
                doc = ET.fromstring(content)
                for node in doc:
                    identity = node.get('id')
                    if identity:
                        from slay_scavengers import _catalog_family
                        typed = (_catalog_family(node.tag), identity)
                        if typed in owners:
                            raise ValueError('Duplicate Protoss catalog object: ' + str(typed))
                        owners[typed] = str(rel)
            files[rel.as_posix()] = content
    return files


def install_native(source, player_mod, trigger_mod):
    from slay_scavengers import _write
    source, player_mod, trigger_mod = map(Path, (source, player_mod, trigger_mod))
    bundle = source / 'slay_protoss_expansion'
    if not (bundle / 'catalog.json').is_file():
        return
    data = json.loads((bundle / 'catalog.json').read_text('utf-8'))
    files = native_files(source)
    for rel, content in files.items():
        _write(trigger_mod / rel, content)
    index = trigger_mod / 'Base.SC2Data/GameData.xml'
    doc = ET.parse(index)
    for rel in files:
        if rel.startswith('Base.SC2Data/GameData/') and rel.endswith('.xml'):
            name = rel.removeprefix('Base.SC2Data/')
            if not any(n.get('path') == name for n in doc.getroot()):
                ET.SubElement(doc.getroot(), 'Catalog', path=name)
    ET.indent(doc, space='    ')
    _write(index, ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True))
    strings = {'enUS': {}, 'zhCN': {}}
    for group in GROUPS:
        path = bundle / group / 'strings.json'
        if path.is_file():
            for locale, rows in json.loads(path.read_text('utf-8')).items():
                for key, value in rows.items():
                    if key in strings[locale] and strings[locale][key] != value:
                        raise ValueError('Conflicting localization: ' + key)
                    strings[locale][key] = value
    for locale, rows in strings.items():
        hotkeys = {k: v for k, v in rows.items() if k.startswith('Button/Hotkey/')}
        for name, entries in (('GameStrings.txt', {k: v for k, v in rows.items() if k not in hotkeys}), ('GameHotkeys.txt', hotkeys)):
            path = trigger_mod / f'{locale}.SC2Data/LocalizedData' / name
            lines = path.read_text('utf-8-sig').splitlines() if path.exists() else []
            replaced = rows if name == 'GameStrings.txt' else entries
            _write(path, ('\n'.join([line for line in lines if line.partition('=')[0] not in replaced]
                                  + [k + '=' + v for k, v in entries.items()]) + '\n').encode('utf-8'))
        editor = {}
        for group in GROUPS:
            path = bundle / group / f'{locale}.SC2Data/LocalizedData/ObjectStrings.txt'
            if path.is_file():
                for line in path.read_text('utf-8-sig').splitlines():
                    key, separator, value = line.partition('=')
                    if separator:
                        if key in editor and editor[key] != value:
                            raise ValueError('Conflicting Editor localization: ' + key)
                        editor[key] = value
        if editor:
            path = trigger_mod / f'{locale}.SC2Data/LocalizedData/ObjectStrings.txt'
            lines = path.read_text('utf-8-sig').splitlines() if path.exists() else []
            _write(path, ('\n'.join([line for line in lines if line.partition('=')[0] not in editor]
                                  + [key + '=' + value for key, value in editor.items()]) + '\n').encode('utf-8'))
    path = player_mod / 'Base.SC2Data/GameData/UnitData.xml'
    doc = ET.parse(path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    for row in data['items'].values():
        if row['kind'] != 'unit':
            continue
        if row.get('recruit_ability'):
            obsolete = set(row.get('obsolete_production_abilities', ()))
            for unit in doc.getroot().findall('CUnit'):
                for entry in list(unit.findall('AbilArray')):
                    if entry.get('Link') in obsolete:
                        unit.remove(entry)
                for card in unit.findall('CardLayouts'):
                    for button in list(card.findall('LayoutButtons')):
                        if (button.get('AbilCmd', '').partition(',')[0] in obsolete
                                or button.get('Face') == row['train_button']):
                            card.remove(button)
            continue
        for producer in row['producers']:
            unit = next(n for n in doc.getroot() if n.tag == 'CUnit' and n.get('id') == producer)
            ability = row['warp_ability'] if producer in ('AP_WarpGate', 'AP_RoboticsFacilityWarp', 'AP_StargateWarp') else row['train_ability']
            if not any(n.get('Link') == ability for n in unit.findall('AbilArray')):
                ET.SubElement(unit, 'AbilArray', Link=ability)
            page = unit.find('CardLayouts[@CardId="Nera"]')
            if page is None:
                raise ValueError('Missing Nerazim production card: ' + producer)
            for old in list(page.findall('LayoutButtons')):
                if old.get('Face') == row['train_button']:
                    page.remove(old)
            location = tuple(map(str, row['card_slot']))
            if any((n.get('Row'), n.get('Column')) == location for n in page.findall('LayoutButtons')):
                raise ValueError('Occupied Nerazim production slot: ' + producer)
            ET.SubElement(page, 'LayoutButtons', Face=row['train_button'], Type='AbilCmd', AbilCmd=ability + ',Train1',
                          Row=location[0], Column=location[1])
            for card in unit.findall('CardLayouts'):
                for button in card.findall('LayoutButtons'):
                    if button.get('SubmenuCardId') == 'Nera':
                        button.set('SubmenuIsSticky', '1')
    ET.indent(doc, space='    ')
    _write(path, ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True))
    # Add mercenaries to the spire's authoritative card, once per install.
    recruits = [row for row in data['items'].values() if row.get('recruit_ability')]
    if recruits:
        path = trigger_mod / 'Base.SC2Data/GameData/HTXLMercUnitData.xml'
        doc = ET.parse(path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
        for row in recruits:
            ability = row['recruit_ability']
            for producer in row['producers']:
                unit = next(n for n in doc.getroot() if n.tag == 'CUnit' and n.get('id') == producer)
                if not any(n.get('Link') == ability for n in unit.findall('AbilArray')):
                    ET.SubElement(unit, 'AbilArray', Link=ability)
                page = unit.find('CardLayouts[@index="0"]')
                if page is None:
                    raise ValueError('Missing mercenary recruitment card: ' + producer)
                previous_index = None
                for old_button in list(page.findall('LayoutButtons')):
                    if (old_button.get('Face') == row['train_button']
                            or old_button.get('AbilCmd', '').partition(',')[0] == ability):
                        previous_index = old_button.get('index')
                        page.remove(old_button)
                location = tuple(map(str, row['card_slot']))
                if any((n.get('Row'), n.get('Column')) == location for n in page.findall('LayoutButtons')):
                    raise ValueError('Occupied mercenary recruitment slot: ' + producer)
                occupied = {int(n.get('index')) for n in page.findall('LayoutButtons') if n.get('index', '').isdigit()}
                slot = previous_index if previous_index is not None else str(max(occupied, default=-1) + 1)
                ET.SubElement(page, 'LayoutButtons', index=slot, Face=row['train_button'], Type='AbilCmd',
                              AbilCmd=ability + ',Train1', Row=location[0], Column=location[1])
        ET.indent(doc, space='    ')
        _write(path, ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True))
    # Extend existing native upgrades in their authoritative object, once.
    path = player_mod / 'Base.SC2Data/GameData/UpgradeData.xml'
    doc = ET.parse(path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    for patch in data.get('native_upgrade_extensions', []):
        unit = next(n for n in doc.getroot() if n.tag == 'CUpgrade' and n.get('id') == patch['upgrade'])
        effect = patch['effect']
        existing = next((n for n in unit.findall('EffectArray') if n.get('Reference') == effect['Reference']
                         and n.get('Operation') == effect['Operation']), None)
        if existing is None:
            ET.SubElement(unit, 'EffectArray', **effect)
        elif any(existing.get(k) != v for k, v in effect.items()):
            raise ValueError('Conflicting shared upgrade field: ' + patch['upgrade'] + '/' + effect['Reference'])
        family, identity, _field = effect['Reference'].split(',', 2)
        unit_ids = [identity] if family == 'Unit' else [r['unit_id'] for r in data['items'].values()
                                                       if r['kind'] == 'unit' and r.get('actor_id') == identity]
        for identity in unit_ids:
            if not any(n.get('value') == identity for n in unit.findall('AffectedUnitArray')):
                ET.SubElement(unit, 'AffectedUnitArray', value=identity)
    ET.indent(doc, space='    ')
    _write(path, ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True))
    _write(trigger_mod / 'Base.SC2Data/APRogue.galaxy', (source / 'APRogue.galaxy').read_bytes())
