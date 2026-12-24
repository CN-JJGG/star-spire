"""Royal Guard supplies backed by native catalogs and a purchase-only bridge."""
from functools import lru_cache
from pathlib import Path
import json
import shutil
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
TRACK = 'Imperial Army'


@lru_cache(maxsize=1)
def specs():
    path = ROOT / 'slay_royal_guard' / 'catalog.json'
    return json.loads(path.read_text('utf-8'))['items'] if path.is_file() else {}


def purchase_prerequisites(s, ctx, name):
    """Unit associations are metadata; only explicit prerequisites gate a supply."""
    row = specs().get(name, {})
    counts = s._logic_owned_item_counts(ctx)
    if any(counts.get(other, 0) > 0 for other in row.get('excludes', ())):
        return False
    if ctx.slay_config.get('unlock_all'):
        return True
    from slay_run_options import disabled_items
    disabled = set(disabled_items(s, ctx))
    if any(max(counts.get(required, 0), s.purchased_count(ctx, required)) <= 0 or required in disabled
           for required in row.get('requires_progression', ())):
        return False
    forced = row.get('requires_owned_any', ())
    return not forced or any(counts.get(parent, 0) > 0 for parent in forced)


def native_command(s, ctx, mid):
    from slay_run_options import disabled_items
    disabled = set(disabled_items(s, ctx))
    counts = s._logic_owned_item_counts(ctx)
    values = [0 if name in disabled else min(row['max_level'], max(0, int(counts.get(name, 0))))
              for name, row in specs().items()]
    return '?SlayRoyalGuard ' + ' '.join(map(str, values))


def install(s):
    if getattr(s, '_royal_guard_supplies_installed', False) or not specs():
        return
    s._royal_guard_supplies_installed = True
    from worlds.sc2.item import ItemData, TerranItemType
    from worlds.sc2.mission_tables import SC2Race
    from slay_expedition import lang
    from slay_commanders import track_allowed
    from slay_adventure_shop import remaining
    import slay_balance as balance
    import slay_gear_rules as gear_rules
    import slay_mengsk
    rows = specs()
    units = {n for n, row in rows.items() if row['kind'] == 'unit'}
    technologies = set(rows) - units

    # These local metadata rows never consume AP's finite bitfield slots.
    table = dict(s._item_table())
    for name, row in rows.items():
        table[name] = ItemData(None, TerranItemType.Unit_2 if name in units else TerranItemType.Armory_7,
                               -1, SC2Race.TERRAN, quantity=row['max_level'],
                               parent=(row.get('requires_any') or [None])[0])
    @lru_cache(maxsize=1)
    def item_table():
        return table
    s._item_table = item_table
    s.ROYAL_GUARD_UNIT_ITEMS = set(s.ROYAL_GUARD_UNIT_ITEMS) | units
    slay_mengsk.UNITS = slay_mengsk.UNITS | {
        'Son of Korhal', 'Field Response Theta', 'Bulwark Company',
        "Emperor's Guardian", 'Night Hawk', 'Night Wolf'}
    slay_mengsk.ITEMS = tuple(dict.fromkeys((*slay_mengsk.ITEMS, *(n for n,r in rows.items() if r.get('category') == slay_mengsk.CATEGORY))))
    slay_mengsk.specialty.cache_clear()
    for name, row in rows.items():
        s.PROGRESSION_DISPLAY_NAMES[name] = row['name']['enUS']
        s.PROGRESSION_DESCRIPTIONS[name] = row['description']['enUS']
        balance.rules()['items'][name] = {'quality': row['quality']}
        s._AP_ITEM_DOCS.setdefault(name, {}).update(
            description=row['description']['enUS'], icon=str(ROOT / row['ui_icon']))
    # Correct the four pre-existing family associations before adding supplies.
    balance.ASSOCIATIONS.update({
        'Marine': {'Dominion Trooper', 'Infested Marine', 'Son of Korhal'},
        'Goliath': {'Bulwark Company'}, 'Warhound': set(),
        'Medic': {'Field Response Theta'}, 'Medivac': set(),
        'Liberator': {"Emperor's Guardian", 'Infested Liberator'},
    })
    for base, values in json.loads((ROOT / 'slay_royal_guard/associations.json').read_text('utf-8')).items():
        balance.ASSOCIATIONS.setdefault(base, set()).update(values)
    old_parents = s._unit_specific_parent_names
    def parents(name, *args, **kwargs):
        return list(rows[name].get('requires_any', ())) if name in rows else old_parents(name, *args, **kwargs)
    s._unit_specific_parent_names = parents
    old_specific = s._is_unit_specific_upgrade
    s._is_unit_specific_upgrade = lambda name, *a, **k: name in technologies or old_specific(name, *a, **k)
    old_category = s.shop_category_for_item
    s.shop_category_for_item = lambda name, *a, **k: rows[name].get('category', 'Terran Units' if name in units else 'Terran Upgrades') if name in rows else old_category(name, *a, **k)
    old_desc = s.shop_entry_description
    s.shop_entry_description = lambda name: lang(rows[name]['description']['enUS'], rows[name]['description']['zhCN']) if name in rows else old_desc(name)
    old_icon = s.shop_entry_icon
    s.shop_entry_icon = lambda name: str(ROOT / rows[name]['ui_icon']) if name in rows else old_icon(name)
    old_name = s.shop_entry_display_name
    s.shop_entry_display_name = lambda name: lang(rows[name]['name']['enUS'], rows[name]['name']['zhCN']) if name in rows else old_name(name)
    old_price = s._price_for_item_before_track_discount
    def price(name, ctx=None):
        if name not in rows: return old_price(name, ctx)
        base = 300 if name in units else __import__('slay_balance').tech_prices(ctx)[rows[name]['quality'] - 1]
        return s._same_shop_50_percent_price(base, s._shop_cycle_purchase_count(ctx, name)) if ctx is not None and rows[name]['max_level'] > 1 else base
    s._price_for_item_before_track_discount = price

    old_can = s.can_buy_shop_item
    def can(ctx, name, *args, **kwargs):
        if name not in rows:
            return old_can(ctx, name, *args, **kwargs)
        if __import__('slay_developer_mode').enabled(ctx):
            return s.state_ready(ctx) and s.purchased_count(ctx, name) < rows[name]['max_level']
        if not s.enabled(ctx) or not s.state_ready(ctx) or not track_allowed(s, ctx, name):
            return False
        if ctx.slay_config.get('game_mode') == 'expedition' and remaining(s, ctx) <= 0:
            return False
        from slay_run_options import selected_shop_races, disabled_items
        if name in set(disabled_items(s, ctx)) or 'terran' not in selected_shop_races(ctx):
            return False
        if s.purchased_count(ctx, name) >= rows[name]['max_level']:
            return False
        if rows[name].get('requires_iron_nest') and not ctx.slay_config.get('unlock_all'):
            from slay_commanders import active
            if not (active(s, ctx, slay_mengsk.RELIC) or s._progression_owned(ctx, slay_mengsk.UNLOCK)):
                return False
        return purchase_prerequisites(s, ctx, name)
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
                entry.update(name=s.shop_entry_display_name(name), description=s.shop_entry_description(name), race='Terran',
                             category='Unit Unlocks' if name in units else 'Upgrades & Abilities',
                             section=s.shop_category_for_item(name),
                             type='Unit' if name in units else 'Armory')
        return result
    s.inventory_rows = inventory
    old_commands = gear_rules.mission_native_commands
    gear_rules.mission_native_commands = lambda module, ctx, mid: old_commands(module, ctx, mid) + [native_command(module, ctx, mid)]


def install_native(source, player_mod, trigger_mod):
    """Install closed catalog bundles, preserving unrelated production entries."""
    source, player_mod, trigger_mod = map(Path, (source, player_mod, trigger_mod))
    bundle = source / 'slay_royal_guard'
    if not (bundle / 'catalog.json').is_file():
        return
    patch_files = [bundle / name for name in ('native_patches.json', 'compatible_upgrades.json', 'rank_native_patches.json', 'support_native_patches.json', 'iron_support_native_patches.json', 'expansion_native_patches.json')]
    patches = [row for path in patch_files if path.is_file() for row in json.loads(path.read_text('utf-8'))]
    if patches:
        from copy import deepcopy
        def merge(target, patch):
            target.attrib.update(patch.attrib)
            for child in patch:
                candidates = target.findall(child.tag)
                # Native array rows retain their existing positions and contents.
                if child.tag in ('EffectArray', 'AffectedUnitArray', 'TooltipAppender'):
                    if not any(ET.tostring(n) == ET.tostring(child) or n.attrib == child.attrib and len(n) == len(child) == 0 for n in candidates):
                        target.append(deepcopy(child))
                    continue
                selector = next((key for key in ('index', 'Link', 'AbilCmd', 'Face') if key in child.attrib), None)
                current = next((n for n in candidates if n.get(selector) == child.get(selector)), None) if selector else (candidates[0] if candidates else None)
                if current is None and child.tag == 'CardLayouts' and child.get('index') == '0' and candidates:
                    current = candidates[0]
                if current is None:
                    target.append(deepcopy(child))
                elif len(child):
                    merge(current, child)
                else:
                    current.attrib.update(child.attrib)
        files = {}
        for patch in patches:
            path = player_mod / 'Base.SC2Data/GameData' / patch['file']
            if path not in files:
                files[path] = ET.parse(path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
            doc = files[path]
            fragment = ET.fromstring(patch['xml'])
            current = next(n for n in doc.getroot() if n.tag == fragment.tag and n.get('id') == fragment.get('id'))
            if patch.get('replace_card_layouts'):
                for layout in list(current.findall('CardLayouts')):
                    current.remove(layout)
            for tag in patch.get('replace_fields', ()):
                for child in list(current.findall(tag)): current.remove(child)
            merge(current, fragment)
        for path, doc in files.items():
            ET.indent(doc, space='    ')
            content = ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True)
            if path.read_bytes() != content:
                path.unlink(); path.write_bytes(content)
    # Extend the existing UI index in the primary mod; a second DescIndex
    # in the trigger dependency could replace the existing status templates.
    layout = bundle / 'integration/Base.SC2Data/UI/Layout/Custom/AP_RG_RoyalStatusBars.SC2Layout'
    if layout.is_file():
        target = player_mod / 'Base.SC2Data/UI/Layout/Custom' / layout.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_bytes() != layout.read_bytes():
            if target.exists(): target.unlink()
            shutil.copy2(layout, target)
        ui_index = player_mod / 'Base.SC2Data/UI/Layout/DescIndex.SC2Layout'
        original = ui_index.read_text('utf-8-sig')
        include = 'UI/Layout/Custom/' + layout.name
        if include.lower() not in original.lower():
            updated = original.replace('</Desc>', '    <Include path="' + include + '"/>\n</Desc>')
            ui_index.unlink(); ui_index.write_text(updated, 'utf-8')
    catalogs = []
    strings = {'zhCN': {}, 'enUS': {}}
    for group in ('units_a', 'units_b', 'technologies', 'integration', 'expansion'):
        folder = bundle / group
        for path in folder.rglob('*'):
            if not path.is_file():
                continue
            relative = path.relative_to(folder)
            if relative.as_posix().lower() in ('base.sc2data/ui/layout/custom/ap_rg_royalstatusbars.sc2layout', 'base.sc2data/ui/layout/descindex.sc2layout', 'base.sc2data/gamedata/slayroyalstatusbars.xml'):
                continue
            if relative.parts[0] in ('Base.SC2Data', 'Base.SC2Assets', 'Assets', 'LocalizedData'):
                target = trigger_mod / ('Base.SC2Assets' if relative.parts[0] in ('Assets', 'LocalizedData') else '') / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() and target.read_bytes() == path.read_bytes():
                    continue
                if target.exists(): target.unlink()
                shutil.copy2(path, target)
            if len(relative.parts) >= 3 and relative.parts[:2] == ('Base.SC2Data', 'GameData') and path.suffix == '.xml':
                catalogs.append(relative.as_posix().removeprefix('Base.SC2Data/'))
        local_strings = folder / 'strings.json'
        if local_strings.is_file():
            for locale, rows in json.loads(local_strings.read_text('utf-8')).items():
                if locale in strings: strings[locale].update(rows)
        for locale in strings:
            path = folder / (locale + '.SC2Data') / 'LocalizedData' / 'GameStrings.txt'
            if path.is_file():
                strings[locale].update(line.split('=', 1) for line in path.read_text('utf-8-sig').splitlines() if '=' in line)
    index = trigger_mod / 'Base.SC2Data' / 'GameData.xml'
    text = index.read_text('utf-8-sig')
    # Status frames now bind to the body actors. Remove the retired actor
    # overlay on reinstall as well as skipping the old bundle file above.
    retired = trigger_mod / 'Base.SC2Data/GameData/SlayRoyalStatusBars.xml'
    if retired.is_file():
        retired.unlink()
    includes = ET.fromstring(text)
    obsolete = [node for node in includes if node.get('path', '').replace('\\', '/').lower() == 'gamedata/slayroyalstatusbars.xml']
    if obsolete:
        for node in obsolete:
            includes.remove(node)
        ET.indent(includes, space='    ')
        text = ET.tostring(includes, encoding='unicode') + '\n'
    # Dependency catalogs precede overlays and production gates.
    for catalog in dict.fromkeys(catalogs):
        if 'path="' + catalog + '"' not in text:
            text = text.replace('</Includes>', '    <Catalog path="' + catalog + '"/>\n</Includes>')
    if index.read_text('utf-8-sig') != text:
        index.unlink(); index.write_text(text, 'utf-8')
    for locale, rows in strings.items():
        target = trigger_mod / (locale + '.SC2Data') / 'LocalizedData' / 'GameStrings.txt'
        old = target.read_text('utf-8-sig') if target.exists() else ''
        lines = [line for line in old.splitlines() if line.partition('=')[0] not in rows]
        new = '\n'.join(lines + [key + '=' + value for key, value in rows.items()]) + '\n'
        if new != old:
            if target.exists(): target.unlink()
            target.write_text(new, 'utf-8')
    for locale in strings:
        rows = {}
        for group in ('units_a', 'units_b', 'technologies', 'integration', 'expansion'):
            path = bundle / group / (locale + '.SC2Data/LocalizedData/ObjectStrings.txt')
            if path.is_file():
                rows.update(line.split('=', 1) for line in path.read_text('utf-8-sig').splitlines() if '=' in line)
        if rows:
            target = trigger_mod / (locale + '.SC2Data/LocalizedData/ObjectStrings.txt')
            old = target.read_text('utf-8-sig') if target.exists() else ''
            lines = [line for line in old.splitlines() if line.partition('=')[0] not in rows]
            new = '\n'.join(lines + [key + '=' + value for key, value in rows.items()]) + '\n'
            if new != old:
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists(): target.unlink()
                target.write_text(new, 'utf-8')
    production = bundle / 'production.json'
    if production.is_file():
        path = player_mod / 'Base.SC2Data' / 'GameData' / 'UnitData.xml'
        doc = ET.parse(path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
        changed = False
        for row in json.loads(production.read_text('utf-8')):
            unit = next(n for n in doc.getroot() if n.tag == 'CUnit' and n.get('id') == row['unit'])
            if not any(n.get('Link') == row['ability'] for n in unit.findall('AbilArray')):
                ET.SubElement(unit, 'AbilArray', Link=row['ability']); changed = True
            card = unit.findall('CardLayouts')[0]
            for button in row['buttons']:
                ability, command = button['AbilCmd'].rsplit(',', 1)
                equivalents = {button['AbilCmd']}
                if command.startswith('Train') and command[5:].isdigit():
                    equivalents.add(ability + ',' + str(int(command[5:]) - 1))
                matches = [n for n in card.findall('LayoutButtons') if n.get('AbilCmd') in equivalents]
                current = matches[0] if matches else None
                # Numeric command aliases and TrainX denote the same order.
                # Updating either form must not append a second visible slot.
                for duplicate in matches[1:]:
                    card.remove(duplicate); changed = True
                if current is None:
                    ET.SubElement(card, 'LayoutButtons', **button); changed = True
                elif any(current.get(key) != value for key, value in button.items()):
                    current.attrib.update(button); changed = True
        if changed:
            ET.indent(doc, space='    ')
            content = ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True)
            path.unlink(); path.write_bytes(content)
    bridge = source / 'APRogueRoyalGuard.galaxy'
    if bridge.is_file():
        target = trigger_mod / 'Base.SC2Data/Scripts/APRogueRoyalGuard.galaxy'
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_bytes() != bridge.read_bytes():
            if target.exists(): target.unlink()
            shutil.copy2(bridge, target)
