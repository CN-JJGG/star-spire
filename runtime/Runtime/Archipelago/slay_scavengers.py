"""Factory Scavengers: shop metadata, native research and production setup."""
from functools import lru_cache
from pathlib import Path
from copy import deepcopy
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def catalog():
    path = ROOT / 'slay_scavengers/catalog.json'
    return json.loads(path.read_text('utf-8')) if path.is_file() else {'items': {}, 'shared': {}}


def specs():
    return catalog()['items']


def native_command(s, ctx, mid=None):
    from slay_run_options import disabled_items
    disabled = set(disabled_items(s, ctx))
    counts = s._logic_owned_item_counts(ctx)
    values = [0 if name in disabled else min(row['max_level'], max(0, int(counts.get(name, 0))))
              for name, row in specs().items()]
    return '?SlayScavengers ' + ' '.join(map(str, values))


def install(s):
    if getattr(s, '_scavenger_supplies_installed', False) or not specs():
        return
    s._scavenger_supplies_installed = True
    s.SHOP_STOCK_LOGIC_VERSION = max(s.SHOP_STOCK_LOGIC_VERSION, 119)
    from worlds.sc2.item import ItemData, TerranItemType
    from worlds.sc2.mission_tables import SC2Race
    from slay_expedition import lang
    from slay_adventure_shop import remaining
    import slay_balance as balance
    import slay_gear_rules as gear_rules
    rows = specs()
    shared = catalog().get('shared', {})
    units = {n for n, row in rows.items() if row['kind'] == 'unit'}
    technologies = set(rows) - units
    table = dict(s._item_table())
    for name, row in rows.items():
        table[name] = ItemData(None, TerranItemType.Unit_2 if name in units else TerranItemType.Armory_7,
                               -1, SC2Race.TERRAN, quantity=row['max_level'],
                               parent=(row.get('requires_any') or [None])[0])
        s.PROGRESSION_DISPLAY_NAMES[name] = row['name']['enUS']
        s.PROGRESSION_DESCRIPTIONS[name] = row['description']['enUS']
        balance.rules()['items'][name] = {'quality': row['quality']}
        s._AP_ITEM_DOCS.setdefault(name, {}).update(
            description=row['description']['enUS'], icon=str(ROOT / row['ui_icon']))
    @lru_cache(maxsize=1)
    def item_table():
        return table
    s._item_table = item_table
    old_parents = s._unit_specific_parent_names
    def parents(name, *args, **kwargs):
        if name in rows:
            return tuple(rows[name].get('requires_any', ()))
        result = tuple(old_parents(name, *args, **kwargs))
        return tuple(dict.fromkeys((*result, *shared.get(name, {}).get('requires_any', ()))))
    s._unit_specific_parent_names = parents
    old_specific = s._is_unit_specific_upgrade
    s._is_unit_specific_upgrade = lambda n, *a, **k: n in technologies or old_specific(n, *a, **k)
    old_category = s.shop_category_for_item
    s.shop_category_for_item = lambda n, *a, **k: ('Terran Units' if n in units else 'Terran Upgrades') if n in rows else old_category(n, *a, **k)
    old_desc = s.shop_entry_description
    def description(n):
        row = rows.get(n) or shared.get(n)
        return lang(row['description']['enUS'], row['description']['zhCN']) if row and 'description' in row else old_desc(n)
    s.shop_entry_description = description
    old_icon = s.shop_entry_icon
    s.shop_entry_icon = lambda n: str(ROOT / rows[n]['ui_icon']) if n in rows else old_icon(n)
    old_name = s.shop_entry_display_name
    def display(n):
        row = rows.get(n) or shared.get(n)
        return lang(row['name']['enUS'], row['name']['zhCN']) if row and 'name' in row else old_name(n)
    s.shop_entry_display_name = display
    old_price = s._price_for_item_before_track_discount
    def price(n, ctx=None):
        if n not in rows:
            return old_price(n, ctx)
        base = 150 if n in units else __import__('slay_balance').tech_prices(ctx)[rows[n]['quality'] - 1]
        return s._same_shop_50_percent_price(base, s._shop_cycle_purchase_count(ctx, n)) if ctx is not None and rows[n]['max_level'] > 1 else base
    s._price_for_item_before_track_discount = price
    old_can = s.can_buy_shop_item
    def can(ctx, n, *args, **kwargs):
        if n not in rows:
            return old_can(ctx, n, *args, **kwargs)
        row = rows[n]
        if __import__('slay_developer_mode').enabled(ctx):
            return s.state_ready(ctx) and s.purchased_count(ctx, n) < row['max_level']
        if not s.enabled(ctx) or not s.state_ready(ctx):
            return False
        if ctx.slay_config.get('game_mode') == 'expedition' and remaining(s, ctx) <= 0:
            return False
        from slay_run_options import selected_shop_races, disabled_items
        if n in set(disabled_items(s, ctx)) or 'terran' not in selected_shop_races(ctx):
            return False
        if s.purchased_count(ctx, n) >= row['max_level']:
            return False
        required = row.get('requires_owned_any', ())
        if required and not ctx.slay_config.get('unlock_all'):
            owned = s._logic_owned_item_counts(ctx)
            if not any(owned.get(parent, 0) > 0 for parent in required):
                return False
        return True
    s.can_buy_shop_item = can
    old_eligible = s._eligible_to_buy
    s._eligible_to_buy = lambda c, n: can(c, n) if n in rows else old_eligible(c, n)
    old_candidates = s.shop_candidates
    def candidates(ctx, *args, **kwargs):
        result = list(old_candidates(ctx, *args, **kwargs))
        result.extend(n for n in rows if n not in result and can(ctx, n))
        return result
    s.shop_candidates = candidates
    old_inventory = s.inventory_rows
    def inventory(ctx):
        result = old_inventory(ctx)
        for entry in result:
            n = entry.get('canonical_name')
            if n in rows:
                entry.update(name=s.shop_entry_display_name(n), description=s.shop_entry_description(n), race='Terran',
                             category='Unit Unlocks' if n in units else 'Upgrades & Abilities',
                             section=s.shop_category_for_item(n), type='Unit' if n in units else 'Armory')
        return result
    s.inventory_rows = inventory
    old_commands = gear_rules.mission_native_commands
    gear_rules.mission_native_commands = lambda module, ctx, mid: old_commands(module, ctx, mid) + [native_command(module, ctx, mid)]


async def sync(bot):
    """Bridge changed local purchases after the engine load acknowledgement."""
    if not (bot.setup_done and bot.slay_engine_ready and bot.slay_extensions_ready):
        return
    revision = getattr(bot.ctx, 'slay_item_revision', 0)
    if revision == getattr(bot, 'slay_scavenger_revision', None):
        return
    import time
    now = time.monotonic()
    if now < getattr(bot, 'slay_scavenger_retry_after', 0.0):
        return
    try:
        from worlds.sc2 import slay_the_starcraft as s
        from slay_performance import read_scope
        if not s.enabled(bot.ctx) or not s.state_ready(bot.ctx):
            return
        from slay_checkpoint_attempt import battle_view
        with battle_view(s, bot), read_scope(bot.ctx):
            command = native_command(s, bot.ctx, bot.mission_id)
        if command != getattr(bot, 'slay_scavenger_command', None):
            await bot.chat_send(command)
        bot.slay_scavenger_command = command
        bot.slay_scavenger_revision = revision
        bot.slay_scavenger_retry_after = 0.0
    except Exception:
        bot.slay_scavenger_retry_after = now + 2.0
        __import__('logging').getLogger('Starcraft2').exception('Scavenger purchase synchronization failed; retained for retry')


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == content:
        return
    if path.exists():
        path.unlink()
    path.write_bytes(content)


def _same_catalog_node(left, right):
    return (left.tag == right.tag and left.attrib == right.attrib
            and (left.text or '').strip() == (right.text or '').strip()
            and len(left) == len(right)
            and all(_same_catalog_node(a, b) for a, b in zip(left, right)))


def _merge_catalog_node(target, patch):
    """Apply an authored patch before writing one actual catalog object."""
    target.attrib.update(patch.attrib)
    for child in patch:
        if not isinstance(child.tag, str):
            continue
        candidates = target.findall(child.tag)
        index = child.get('index')
        current = None
        if index is not None:
            current = next((n for n in candidates if n.get('index') == index), None)
            # Numeric positions only address an entirely unindexed source array.
            # A sparse explicit array must never be matched by list position.
            if current is None and index.isdigit() and all(n.get('index') is None for n in candidates):
                position = int(index)
                current = candidates[position] if position < len(candidates) else None
        elif child.tag in ('AbilArray', 'BehaviorArray', 'WeaponArray', 'EffectArray',
                           'AffectedUnitArray', 'LayoutButtons', 'OperandArray'):
            if not any(_same_catalog_node(n, child) for n in candidates):
                target.append(deepcopy(child))
            continue
        elif candidates:
            current = candidates[0]
        if child.get('removed') == '1':
            if current is not None:
                target.remove(current)
            else:
                # Keep a removal against a parent supplied by an active mod.
                target.append(deepcopy(child))
        elif current is None:
            target.append(deepcopy(child))
        else:
            _merge_catalog_node(current, child)


def _catalog_family(tag):
    if tag == 'CRequirement':
        return 'Requirement'
    if tag.startswith('CRequirement'):
        return 'RequirementNode'
    for prefix in ('CAbil', 'CActor', 'CBehavior', 'CEffect', 'CModel', 'CMover',
                   'CSound', 'CTurret', 'CUnit', 'CUpgrade', 'CValidator', 'CWeapon'):
        if tag.startswith(prefix):
            return prefix[1:]
    return tag


def materialized_catalogs(bundle):
    """Merge input fragments; an SC2 component cannot contain duplicate IDs."""
    documents = {}
    owners = {}
    merged = []
    for group in ('units_a', 'units_b', 'technologies', 'integration'):
        folder = Path(bundle) / group / 'Base.SC2Data'
        for path in sorted((folder / 'GameData').rglob('*.xml')):
            relative = path.relative_to(folder).as_posix()
            if relative in documents:
                raise ValueError('Duplicate Scavenger catalog path: ' + relative)
            doc = ET.parse(path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
            documents[relative] = doc
            for node in list(doc.getroot()):
                identity = node.get('id')
                if not identity:
                    continue
                key = (_catalog_family(node.tag), identity)
                if key not in owners:
                    owners[key] = (relative, node)
                    continue
                if not identity.startswith('AP_SC_'):
                    raise ValueError('Unexpected shared catalog duplicate: ' + identity)
                owner_path, owner = owners[key]
                if owner.tag != node.tag:
                    raise ValueError('Conflicting Scavenger catalog classes: ' + identity)
                _merge_catalog_node(owner, node)
                doc.getroot().remove(node)
                merged.append({'type': node.tag, 'id': identity, 'owner': owner_path, 'patch': relative})
    result = {}
    for relative, doc in documents.items():
        if not len(doc.getroot()):
            raise ValueError('Empty Scavenger catalog after merging: ' + relative)
        ET.indent(doc, space='    ')
        result[relative] = ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True)
    return result, merged


def install_native(source, player_mod, trigger_mod):
    source, player_mod, trigger_mod = map(Path, (source, player_mod, trigger_mod))
    bundle = source / 'slay_scavengers'
    if not (bundle / 'catalog.json').is_file():
        return
    catalogs, _merged_entries = materialized_catalogs(bundle)
    strings = {'zhCN': {}, 'enUS': {}}
    for group in ('units_a', 'units_b', 'technologies', 'integration'):
        folder = bundle / group
        for path in sorted(folder.rglob('*')):
            if not path.is_file():
                continue
            relative = path.relative_to(folder)
            if relative.parts[0] in ('Base.SC2Data', 'Base.SC2Assets'):
                if relative.parts[:2] != ('Base.SC2Data', 'GameData') or path.suffix != '.xml':
                    _write(trigger_mod / relative, path.read_bytes())
        local = folder / 'strings.json'
        if local.is_file():
            for locale, rows in json.loads(local.read_text('utf-8')).items():
                if locale in strings:
                    strings[locale].update(rows)
    for relative, content in catalogs.items():
        _write(trigger_mod / 'Base.SC2Data' / relative, content)
    index = trigger_mod / 'Base.SC2Data/GameData.xml'
    content = index.read_text('utf-8-sig')
    for name in dict.fromkeys(catalogs):
        if 'path="' + name + '"' not in content:
            content = content.replace('</Includes>', '    <Catalog path="' + name + '"/>\n</Includes>')
    _write(index, content.encode('utf-8'))
    for locale, rows in strings.items():
        hotkeys = {key: value for key, value in rows.items() if key.startswith('Button/Hotkey/')}
        text = {key: value for key, value in rows.items() if key not in hotkeys}
        for filename, entries in (('GameStrings.txt', text), ('GameHotkeys.txt', hotkeys)):
            path = trigger_mod / (locale + '.SC2Data/LocalizedData') / filename
            if not entries and (filename == 'GameHotkeys.txt' or not path.exists()):
                continue
            old = path.read_text('utf-8-sig') if path.exists() else ''
            # Also remove our formerly misplaced hotkeys from GameStrings.
            replaced = rows if filename == 'GameStrings.txt' else entries
            lines = [line for line in old.splitlines() if line.partition('=')[0] not in replaced]
            _write(path, ('\n'.join(lines + [key + '=' + value for key, value in entries.items()]) + '\n').encode('utf-8'))
    # Preserve existing production and make room for the four new orders.
    path = player_mod / 'Base.SC2Data/GameData/UnitData.xml'
    doc = ET.parse(path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    factory = next(n for n in doc.getroot() if n.tag == 'CUnit' and n.get('id') == 'AP_Factory')
    if not any(n.get('Link') == 'AP_SC_TrainFactory' for n in factory.findall('AbilArray')):
        ET.SubElement(factory, 'AbilArray', Link='AP_SC_TrainFactory')
    card = factory.findall('CardLayouts')[0]
    for button in list(card.findall('LayoutButtons')):
        if button.get('AbilCmd') in ('AP_FactoryTrain,12', 'AP_FactoryTrain,Train13') or button.get('SubmenuCardId') == 'SCVF':
            card.remove(button)
    ET.SubElement(card, 'LayoutButtons', Face='AP_SC_SpecialVehicles', Type='Submenu', SubmenuCardId='SCVF',
                  SubmenuIsSticky='1', Row='2', Column='2')
    page = next((n for n in factory.findall('CardLayouts') if n.get('CardId') == 'SCVF'), None)
    if page is not None:
        factory.remove(page)
    page = ET.SubElement(factory, 'CardLayouts', CardId='SCVF')
    for index, row in enumerate(row for row in specs().values() if row['kind'] == 'unit'):
        ET.SubElement(page, 'LayoutButtons', Face=row['train_button'], Type='AbilCmd',
                      AbilCmd='AP_SC_TrainFactory,Train' + str(index + 1), Row='0', Column=str(index))
    ET.SubElement(page, 'LayoutButtons', Face='AP_WarHound', Type='AbilCmd', AbilCmd='AP_FactoryTrain,Train13', Row='0', Column='4')
    ET.SubElement(page, 'LayoutButtons', Face='Cancel', Type='CancelSubmenu', Row='2', Column='4')
    ET.indent(doc, space='    ')
    _write(path, ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True))
    # APRogue.galaxy is the maintained custom source, not a generated library.
    path = trigger_mod / 'Base.SC2Data/APRogue.galaxy'
    _write(path, (source / 'APRogue.galaxy').read_bytes())
