"""Reviewed native hotkey defaults and stable customization identities.

The installer consumes a small static bundle. --build is an offline audit step
and uses the shared active catalog DB; installs never require that database.
Categories and glossary identities belong to slay_catalog_ui, not this module.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import hashlib
import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as E

BUNDLE = 'slay_hotkeys'
CATALOG_PATH = 'GameData/SlayHotkeyFixes.xml'
LETTERS = 'QWERTASDFGZXCVBYUIOPHJKLNM'
GRID = ('QWERT', 'ASDFG', 'ZXCVB')
UNIT_ALIASES = {
    # The live commander owns its identity independently of the donor prototype.
    'AP_InfestedStukov': 'AP_InfestedStukov',
    'AP_DH_DehakaCoop': 'AP_DH_DehakaCoop',
    'AP_RG_HellionMengskTank': 'AP_RG_HellionMengsk',
    'AP_SpineCrawlerUprooted': 'AP_SpineCrawler',
}
BUTTON_ALIASES = {
    'AP_WidowMineAttack': 'AP_WidowMineAttack',
    'AP_SH_SiegeTankJumpJet': 'AP_SH_SiegeTankJumpJet',
}
REVIEWED_NEW_DEFAULTS = {
    # The new Vile-train fallback yields A to the ordinary Attack command.
    'AP_PS_SwarmQueenVile': ('T', 'reviewed_basic_attack_conflict_resolution', 'Button/Hotkey/Attack'),
}
STUKOV_COMMANDER = 'AP_InfestedStukov'
STUKOV_COMMANDER_BUTTON_PREFIX = 'APRogueSH'


def _stukov_unit(ident):
    return ident == STUKOV_COMMANDER or ident.startswith(('AP_SH_', 'AP_Stukov', 'AP_SI'))


def field(row, name, default=''):
    if row is None:
        return default
    child = row.find(name)
    result = child.get('value', default) if child is not None else row.get(name, default)
    return result.replace('##id##', row.get('id', ''))


def primary(key):
    return key.split('///', 1)[0].strip().upper() if key else ''


def _basic_command_default(catalog, uses):
    """Recognize ordinary commands by ability semantics, not copied face IDs."""
    matches = set()
    for use in uses:
        aid, _, cmd = use['abil_cmd'].partition(',')
        ability = catalog.effective('Abil', aid)
        tag = ability.tag if ability is not None else ''
        if tag == 'CAbilMove' and cmd in ('Move', 'HoldPos', 'Patrol'):
            role, key = {'Move': ('Move', 'M'), 'HoldPos': ('MoveHoldPosition', 'H'),
                         'Patrol': ('MovePatrol', 'P')}[cmd]
        elif tag == 'CAbilStop' and cmd == 'Stop':
            role, key = 'Stop', 'S'
        elif tag == 'CAbilAttack' and cmd in ('0', 'Execute'):
            role, key = 'Attack', 'A'
        elif use['type'] == 'CancelSubmenu' or cmd in ('Cancel', 'CancelLast'):
            role, key = 'Cancel', 'Escape'
        else:
            return None
        matches.add((key, 'native_basic_command', 'Button/Hotkey/' + role))
    return next(iter(matches)) if len(matches) == 1 else None


def _write(path, data):
    path = Path(path)
    if isinstance(data, str):
        data = data.encode('utf-8')
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def _xml(rows):
    root = E.Element('Catalog')
    root.extend(rows)
    E.indent(root, space='    ')
    return E.tostring(root, encoding='utf-8', xml_declaration=True)


def _string_table(paths):
    result = {}
    for path in paths:
        if path.is_file():
            for line in path.read_text('utf-8-sig').splitlines():
                key, sep, value = line.partition('=')
                if sep:
                    result[key] = value
    return result


def _localization(components, locale):
    files = []
    for component in components:
        for loc in (['enUS', locale] if locale != 'enUS' else ['enUS']):
            files.extend(component / f'{loc}.SC2Data/LocalizedData/{name}'
                         for name in ('GameStrings.txt', 'GameHotkeys.txt'))
    return _string_table(files)


def _hotkey_table(components, locale):
    files = []
    for component in components:
        for loc in (['enUS', locale] if locale != 'enUS' else ['enUS']):
            files.append(component / f'{loc}.SC2Data/LocalizedData/GameHotkeys.txt')
    return _string_table(files)


def _command_flags(ability, command):
    candidates = []
    for node in ability.findall('CmdButtonArray'):
        index = node.get('index')
        if index == command or (index is None and command in ('0', 'Execute')):
            candidates.append(node)
    for node in ability.findall('InfoArray'):
        if node.get('index') == command and node.find('Button') is not None:
            candidates.append(node.find('Button'))
    for candidate in candidates:
        if field(candidate, 'State') == 'Passive':
            return 'Passive'
        for flag in candidate.findall('Flags'):
            if flag.get('index') == 'IgnoreUser' and field(flag, 'value') == '1':
                return 'IgnoreUser'
    return ''


def _clickable(catalog, unit_id):
    """Follow only command-card pages reachable through real submenu links."""
    unit = catalog.effective('Unit', unit_id)
    links = {field(x, 'Link') or field(x, 'value') for x in unit.findall('AbilArray')}
    cards = unit.findall('CardLayouts')
    by_name = {field(c, 'CardId'): i for i, c in enumerate(cards) if field(c, 'CardId')}
    main = next((i for i, c in enumerate(cards) if c.get('index', str(i)) == '0'), 0)
    pending = deque([main]) if cards else deque()
    visited = set()
    result, excluded = [], []
    while pending:
        ci = pending.popleft()
        if ci in visited:
            continue
        visited.add(ci)
        card = cards[ci]
        for bi, button in enumerate(card.findall('LayoutButtons')):
            typ = field(button, 'Type', 'AbilCmd')
            face = field(button, 'Face')
            reason = ''
            command = field(button, 'AbilCmd')
            if typ in ('Passive', 'Undefined') or not face:
                reason = 'passive_or_empty'
            elif typ == 'Submenu':
                target = field(button, 'SubmenuCardId')
                if target in by_name:
                    pending.append(by_name[target])
                else:
                    reason = 'orphan_submenu'
            elif typ == 'AbilCmd':
                aid, _, cmd = command.partition(',')
                ability = catalog.effective('Abil', aid)
                if aid not in links or ability is None:
                    reason = 'ability_not_installed_on_unit'
                else:
                    reason = _command_flags(ability, cmd)
            if catalog.effective('Button', face) is None and not reason:
                reason = 'button_not_in_active_catalog'
            entry = {'unit': unit_id, 'card': card.get('index', str(ci)),
                     'card_id': field(card, 'CardId'), 'index': button.get('index', str(bi)),
                     'face': face, 'type': typ, 'abil_cmd': command,
                     'row': field(button, 'Row'), 'column': field(button, 'Column'),
                     'requirements': field(button, 'Requirements')}
            if reason:
                excluded.append(dict(entry, reason=reason))
            else:
                result.append(entry)
    return result, excluded, [cards[i].get('index', str(i)) for i in range(len(cards)) if i not in visited]


def build(db_path, workspace, source=None, ui_report_path=None):
    import slay_catalog_ui as ui
    workspace = Path(workspace).resolve()
    source = Path(source or Path(__file__).resolve().parent)
    bundle = source / BUNDLE
    files, build_id = ui.catalog_files(Path(db_path), workspace)
    files = [x for x in files if x[0].name != 'SlayHotkeyFixes.xml']
    catalog = ui.Catalog(files)
    report_path = Path(ui_report_path) if ui_report_path else Path(db_path).parent.parent / 'help-alerts/catalog-ui-build-report.json'
    if not report_path.is_file():
        raise ValueError('Build the reviewed catalog UI roster before hotkeys')
    ui_report = json.loads(report_path.read_text('utf-8'))
    if ui_report['build_id'] != build_id:
        raise ValueError('UI roster and active catalog DB have different build IDs')
    owners = {ident for ident, info in ui_report['included_units'].items()
              if info.get('configurable', True)}
    # Forms share their real root; no clone, dummy, or UI carrier is promoted.
    for ident in ui_report['hidden_non_config']:
        row = catalog.effective('Unit', ident)
        alias = field(row, 'HotkeyAlias')
        if alias in owners and not ui.exclusion(ident, row):
            owners.add(ident)
    cards, excluded, orphan_pages = [], [], {}
    for ident in sorted(owners):
        if catalog.effective('Unit', ident) is None:
            continue
        rows, ignored, orphaned = _clickable(catalog, ident)
        cards.extend(rows)
        excluded.extend(ignored)
        if orphaned:
            orphan_pages[ident] = orphaned
    uses = defaultdict(list)
    pages = defaultdict(list)
    for row in cards:
        uses[row['face']].append(row)
        pages[row['unit'], row['card']].append(row['face'])
    manifest = json.loads(Path(str(db_path) + '.inputs.json').read_text('utf-8'))
    components = [Path(p) for p in manifest['dependencies']['traversal_order']]
    tables = {loc: _localization(components, loc) for loc in ('zhCN', 'enUS')}
    native_tables = {loc: _hotkey_table(components, loc) for loc in tables}
    authored_components = [p for p in components if p.name.lower().startswith('archipelago')]
    authored_tables = {loc: _localization(authored_components, loc) for loc in tables}
    donor = workspace / '星际尖塔工作区/斯托科夫之心(最终优化版之版中版中版)/Mods/HeartoftheStukovBase.SC2Mod'
    donor_tables = {loc: _localization([donor], loc) for loc in tables}
    # A bounded original co-op reference is used only to recover key intent;
    # it is not treated as an active gameplay dependency or indexed again.
    official_reference = workspace / 'StarCraftIIAgent/DataEditorXML/SC2GameDataComponents/CM/CM_Core_Base.SC2Mod'
    reference_tables = {loc: _localization([official_reference], loc) for loc in tables}
    values, aliases, anchors = {}, {}, {}
    rows = {}
    explicit_native_anchors = []
    button_alias_overrides = dict(BUTTON_ALIASES)
    alias_repairs = []
    inspect_aliases = deque(uses)
    inspected = set()
    while inspect_aliases:
        face = inspect_aliases.popleft()
        if face in inspected:
            continue
        inspected.add(face)
        button = catalog.effective('Button', face)
        if button is None:
            continue
        alias = button_alias_overrides.get(face, field(button, 'HotkeyAlias', face))
        if not alias:
            button_alias_overrides[face] = face
            alias_repairs.append({'button': face, 'before': '', 'after': face,
                                  'reason': 'clickable user command has empty customization identity'})
            alias = face
        if alias and alias != face and catalog.effective('Button', alias) is None:
            candidates = [prefix + alias for prefix in
                          ('AP_SH_', 'AP_DH_', 'AP_RG_', 'APRogueIG_', 'APRogueIM_',
                           'APRogueHTXL_', 'APRogueMerc', 'APRogue', 'AP_')
                          if face.startswith(prefix)]
            target = next((x for x in candidates if catalog.effective('Button', x) is not None), face)
            button_alias_overrides[face] = target
            alias_repairs.append({'button': face, 'before': alias, 'after': target,
                                  'reason': 'old alias target absent from active Button catalog'})
            alias = target
        if alias and alias != face:
            inspect_aliases.append(alias)

    def canonical(face):
        seen = set()
        while face and face not in seen:
            seen.add(face)
            button = catalog.effective('Button', face)
            alias = button_alias_overrides.get(face, field(button, 'HotkeyAlias', face))
            if not alias or alias == face:
                return alias
            face = alias
        return face

    for face in uses:
        node = catalog.effective('Button', face)
        anchor = field(node, 'Hotkey', 'Button/Hotkey/' + face)
        alias = canonical(face)
        aliases[face], anchors[face] = alias, anchor
        # Literal key forms already present in source are valid intent, not
        # failed localization lookups. Keep them and their identities intact.
        values[face] = (anchor if '/' not in anchor else
                        (native_tables['zhCN'].get(anchor) or tables['zhCN'].get(anchor, ''))).strip()
        # Native child buttons must carry the authored anchor explicitly. A
        # parent/default ##id## link is not evidence that the actual commander's
        # face uses that child anchor in the native hotkey configuration.
        authored_anchor = 'Button/Hotkey/' + face
        if face.startswith(STUKOV_COMMANDER_BUTTON_PREFIX) and any(
                x['unit'] == STUKOV_COMMANDER for x in uses[face]):
            authored = (authored_tables['zhCN'].get(authored_anchor) or
                        authored_tables['enUS'].get(authored_anchor, '')).strip()
            raw = catalog.rows.get(('Button', face))
            if authored and not field(raw, 'Hotkey'):
                anchors[face] = authored_anchor
                values[face] = authored
                E.SubElement(rows.setdefault(face, E.Element('CButton', id=face)),
                             'Hotkey', value=authored_anchor)
        if (values[face] and '/' in anchors[face]
                and any(_stukov_unit(x['unit']) for x in uses[face])):
            node = rows.setdefault(face, E.Element('CButton', id=face))
            if node.find('Hotkey') is None:
                E.SubElement(node, 'Hotkey', value=anchors[face])
            explicit_native_anchors.append({'button': face, 'anchor': anchors[face],
                                            'value': values[face]})
    pending = {face for face in uses if not values[face]}
    chosen = []
    written_strings = {}
    for face in sorted(pending, key=lambda f: (-len(uses[f]), f)):
        occupied = {primary(values[x]) for use in uses[face]
                    for x in pages[use['unit'], use['card']]
                    if x != face and values.get(x) and aliases.get(x) != aliases[face]}
        suggestions = []
        other_locale_default = native_tables['enUS'].get(anchors[face]) or tables['enUS'].get(anchors[face], '')
        if other_locale_default.strip():
            suggestions.append((other_locale_default, 'existing_author_default_other_locale', anchors[face]))
        basic = _basic_command_default(catalog, uses[face])
        if basic:
            suggestions.append(basic)
        if face in REVIEWED_NEW_DEFAULTS:
            suggestions.append(REVIEWED_NEW_DEFAULTS[face])
        alias = aliases[face]
        visited = set()
        while alias and alias not in visited:
            visited.add(alias)
            button = catalog.effective('Button', alias)
            if button is None:
                break
            anchor = field(button, 'Hotkey', 'Button/Hotkey/' + alias)
            candidate = (native_tables['zhCN'].get(anchor) or tables['zhCN'].get(anchor, '')) if '/' in anchor else anchor
            if candidate.strip():
                suggestions.append((candidate, 'existing_alias_default', anchor))
            next_alias = field(button, 'HotkeyAlias', alias)
            if next_alias == alias:
                break
            alias = next_alias
        candidates = []
        for prefix in ('AP_SH_', 'AP_DH_', 'AP_RG_', 'APRogueIG_', 'APRogueIM_',
                       'APRogueHTXL_', 'APRogueMerc', 'APRogue', 'AP_'):
            if face.startswith(prefix):
                candidates.append(face[len(prefix):])
        if face.startswith('AP_SH_ProductTrain_'):
            stem = face.removeprefix('AP_SH_ProductTrain_')
            candidates.extend(['Spawn' + stem, 'Train' + stem.removeprefix('Infested'), stem])
        for ident in candidates:
            anchor = 'Button/Hotkey/' + ident
            candidate = reference_tables['zhCN'].get(anchor) or reference_tables['enUS'].get(anchor)
            if candidate:
                suggestions.append((candidate, 'official_original_hotkey_reference', anchor))
        source_id = face.removeprefix('AP_SH_') if face.startswith('AP_SH_') else ''
        if source_id:
            anchor = 'Button/Hotkey/' + source_id
            candidate = donor_tables['zhCN'].get(anchor) or donor_tables['enUS'].get(anchor)
            if candidate:
                suggestions.append((candidate, 'original_donor_hotkey', anchor))
        for ident in candidates:
            original = catalog.effective('Button', ident)
            anchor = field(original, 'Hotkey', 'Button/Hotkey/' + ident) if original is not None else 'Button/Hotkey/' + ident
            candidate = tables['zhCN'].get(anchor) or tables['enUS'].get(anchor)
            if candidate:
                suggestions.append((candidate, 'existing_original_default', anchor))
        if all(x['type'] == 'CancelSubmenu' for x in uses[face]):
            suggestions.insert(0, ('Escape', 'submenu_back', ''))
        for use in (() if basic else uses[face]):
            try:
                key = GRID[int(use['row'])][int(use['column'])]
                suggestions.append((key, 'free_command_card_position', ''))
            except (ValueError, IndexError):
                pass
        suggestions.extend((letter, 'free_same_page_letter', '') for letter in LETTERS)
        selection = next((x for x in suggestions if primary(x[0]) not in occupied), None)
        if selection is None:
            raise ValueError('No free letter without modifying an existing binding: ' + face)
        value, basis, reference = selection
        anchor = anchors[face]
        if not anchor or '/' not in anchor:
            anchor = 'Button/Hotkey/' + face
        # Retain valid existing anchor names, including intentionally shared
        # standard command anchors. Never rename a user's alias en masse.
        if anchor in written_strings and written_strings[anchor] != value:
            value = written_strings[anchor]
        if any(primary(value) == primary(values.get(x, '')) and aliases.get(x) != aliases[face]
               for use in uses[face] for x in pages[use['unit'], use['card']] if x != face):
            # A shared missing anchor cannot encode incompatible per-button
            # defaults. Only this previously unbound button gets a new anchor;
            # its stable HotkeyAlias remains unchanged.
            anchor = 'Button/Hotkey/' + face
        values[face] = value
        written_strings[anchor] = value
        node = rows.setdefault(face, E.Element('CButton', id=face))
        E.SubElement(node, 'Hotkey', value=anchor)
        chosen.append({'button': face, 'anchor': anchor, 'value': value,
                       'basis': basis, 'reference': reference,
                       'alias_before': field(catalog.effective('Button', face), 'HotkeyAlias', face),
                       'alias_after': aliases[face], 'uses': uses[face]})
    for face, alias in button_alias_overrides.items():
        if face in inspected:
            node = rows.setdefault(face, E.Element('CButton', id=face))
            E.SubElement(node, 'HotkeyAlias', value=alias)
    unit_nodes = []
    for ident, alias in UNIT_ALIASES.items():
        if ident in owners and catalog.effective('Unit', alias) is not None:
            node = E.Element('CUnit', id=ident)
            E.SubElement(node, 'HotkeyAlias', value=alias)
            unit_nodes.append(node)
    overlay = _xml(unit_nodes + [rows[k] for k in sorted(rows)])
    _write(bundle / 'SlayHotkeyFixes.xml', overlay)
    locale_additions = {}
    migrated_existing_defaults = {}
    for locale in ('enUS', 'zhCN'):
        locale_additions[locale] = {k: v for k, v in written_strings.items()
                                    if not native_tables[locale].get(k, '').strip()}
        migrated_existing_defaults[locale] = {}
        for face in uses:
            anchor = field(rows.get(face), 'Hotkey') or anchors[face]
            if '/' not in anchor or native_tables[locale].get(anchor, '').strip() or anchor in locale_additions[locale]:
                continue
            original = authored_tables[locale].get(anchor, '')
            if not original.strip() and anchor.startswith(('Button/Hotkey/AP_', 'Button/Hotkey/APRogue')):
                original = authored_tables['zhCN'].get(anchor, '')
            if original.strip():
                locale_additions[locale][anchor] = original
                migrated_existing_defaults[locale][anchor] = original
        text = ''.join(k + '=' + v + '\n' for k, v in sorted(locale_additions[locale].items()))
        _write(bundle / f'{locale}.SC2Data/LocalizedData/GameHotkeys.txt', text)
    # Validate only newly supplied defaults against existing valid bindings;
    # preserve pre-existing conditional/toggle conflicts in a separate list.
    new_conflicts, existing_conflicts = [], []
    for (owner, card), faces in pages.items():
        by_key = defaultdict(set)
        for face in faces:
            if values.get(face):
                by_key[primary(values[face])].add(face)
        for key, group in by_key.items():
            if len({aliases[f] for f in group}) > 1:
                item = {'unit': owner, 'card': card, 'key': key, 'buttons': sorted(group)}
                (new_conflicts if group & pending else existing_conflicts).append(item)
    if new_conflicts:
        raise ValueError('New default hotkey collision: ' + json.dumps(new_conflicts[:3]))
    submenu = [dict(row, unit_hotkey_root=UNIT_ALIASES.get(row['unit'], field(catalog.effective('Unit', row['unit']), 'HotkeyAlias', row['unit'])), button_hotkey_alias=aliases[row['face']]) for row in cards if row['card'] != '0']
    metadata = {'version': 1, 'build_id': build_id, 'source_db': str(Path(db_path).resolve()),
                'counts': {'units': len({r['unit'] for r in cards}), 'reachable_clickable_rows': len(cards),
                           'unique_buttons': len(uses), 'new_defaults': len(chosen),
                           'button_patches': len(rows), 'unit_alias_patches': len(unit_nodes),
                           'submenu_clickable_rows': len(submenu)},
                'defaults': chosen, 'unit_alias_overrides': UNIT_ALIASES,
                'button_alias_overrides': button_alias_overrides,
                'invalid_alias_repairs': alias_repairs,
                'explicit_native_hotkey_anchors': explicit_native_anchors,
                'submenu_editor_identities': submenu, 'excluded': excluded,
                'orphan_pages_excluded': orphan_pages,
                'preexisting_conflicts_preserved': existing_conflicts,
                'new_default_conflicts': new_conflicts,
                'locale_added_anchors': {loc: len(table) for loc, table in locale_additions.items()},
                'existing_authored_defaults_copied_to_native_GameHotkeys': {loc: len(table) for loc, table in migrated_existing_defaults.items()},
                'migrated_existing_default_values': migrated_existing_defaults,
                'existing_nonempty_locale_defaults_preserved': True,
                'uncovered_clickable_buttons': [f for f in uses if not values[f]],
                'empty_editor_button_aliases': [f for f in uses if not aliases[f]],
                'modified_fields': ['CButton.Hotkey', 'CButton.HotkeyAlias', 'CUnit.HotkeyAlias'],
                'preserved_fields': ['CButton.HotkeySet', 'CButton.Universal', 'CUnit.HotkeyCategory', 'CUnit.GlossaryCategory', 'CUnit.SelectAlias'],
                'scope': 'Reviewed UI roster and its real forms, only reachable command-card pages and installed user commands.',
                'runtime_validated': False}
    metadata['original_hotkey_reference'] = str(official_reference / 'zhCN.SC2Data/LocalizedData/GameHotkeys.txt')
    report = Path(db_path).parent.parent / 'hotkeys/final-build-report.json'
    _write(report, json.dumps(metadata, ensure_ascii=False, indent=2))
    compact = {k: v for k, v in metadata.items() if k not in
               {'defaults', 'excluded', 'orphan_pages_excluded', 'preexisting_conflicts_preserved', 'submenu_editor_identities', 'migrated_existing_default_values'}}
    compact['defaults'] = [{k: v for k, v in x.items() if k != 'uses'} for x in chosen]
    compact['excluded_counts'] = dict(Counter(x['reason'] for x in excluded))
    compact['orphan_page_count'] = sum(len(x) for x in orphan_pages.values())
    compact['preexisting_conflict_count_preserved'] = len(existing_conflicts)
    compact['submenu_identity_coverage'] = {'rows': len(submenu), 'covered': sum(bool(x['button_hotkey_alias']) for x in submenu)}
    compact['audit_report'] = str(report.resolve())
    _write(bundle / 'metadata.json', json.dumps(compact, ensure_ascii=False, indent=2))
    return metadata


def install(source, sc2_root):
    """Install last after authored gameplay; preserve unrelated catalog and keys."""
    source, sc2_root = Path(source), Path(sc2_root)
    bundle = source / BUNDLE
    metadata = json.loads((bundle / 'metadata.json').read_text('utf-8'))
    target = sc2_root / 'Mods/ArchipelagoTriggers.SC2Mod'
    from slay_catalog_ui import install_native_fields
    native_result = install_native_fields(target, E.parse(bundle / 'SlayHotkeyFixes.xml').getroot(), CATALOG_PATH)
    index_path = target / 'Base.SC2Data/GameData.xml'
    doc = E.parse(index_path)
    root = doc.getroot()
    # This bundle is input for native field merges, not another same-mod
    # declaration layer. Retain any existing archive member without loading it.
    for entry in list(root):
        if entry.get('path', '').casefold() == CATALOG_PATH.casefold():
            root.remove(entry)
    E.indent(doc, space='    ')
    _write(index_path, E.tostring(root, encoding='utf-8', xml_declaration=True))
    for locale in ('enUS', 'zhCN'):
        additions = _string_table([bundle / f'{locale}.SC2Data/LocalizedData/GameHotkeys.txt'])
        path = target / f'{locale}.SC2Data/LocalizedData/GameHotkeys.txt'
        current = path.read_text('utf-8-sig').splitlines() if path.is_file() else []
        kept = [line for line in current if line.partition('=')[0] not in additions]
        result = '\n'.join(kept).rstrip('\n') + '\n'
        result += ''.join(k + '=' + v + '\n' for k, v in sorted(additions.items()))
        _write(path, result)
    return {'new_defaults': metadata['counts']['new_defaults'],
            'catalog': CATALOG_PATH, 'identities_stable': True,
            'native_providers': native_result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--build', action='store_true')
    parser.add_argument('--db', type=Path)
    parser.add_argument('--workspace', type=Path)
    parser.add_argument('--ui-report', type=Path)
    args = parser.parse_args()
    if not args.build or args.db is None or args.workspace is None:
        parser.error('--build requires --db and --workspace; installs call install(source, sc2_root)')
    result = build(args.db, args.workspace, ui_report_path=args.ui_report)
    print(json.dumps(result['counts'], ensure_ascii=False))


if __name__ == '__main__':
    main()
