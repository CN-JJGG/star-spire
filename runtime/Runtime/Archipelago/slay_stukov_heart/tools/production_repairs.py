"""Reviewable Stukov production repair. Writes only an explicitly supplied copy.

apply(payload_or_module) is used after the product generator. No deployment,
MPQ, gameplay or shared project configuration is changed by this module.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import re
from lxml import etree as E

INSTALL = Path(r'C:/Program Files (x86)/StarCraft II')
DONOR = INSTALL / '星际尖塔工作区/斯托科夫之心(最终优化版之版中版中版)/Mods/HeartoftheStukovBase.SC2Mod'
EXCLUDED = {'AP_SH_InfestedStukov', 'AP_InfestedStukov'}
MARKER = '// STUKOV_VARIANT_NAMES_V1'


def read_xml(path):
    return E.parse(str(path))


def save_xml(path, tree):
    E.indent(tree, space='    ')
    content = E.tostring(tree, encoding='utf-8', xml_declaration=True)
    if path.read_bytes() != content:
        path.write_bytes(content)


def normalized(value):
    return value.replace('AP_SH_', '')


def button_key(button):
    return tuple(normalized(button.get(field, '')) for field in ('Face', 'Type', 'AbilCmd', 'SubmenuCardId'))


def control_group(button):
    face = button.get('Face', '')
    command = button.get('AbilCmd', '')
    verb = command.split(',')[-1]
    if button.get('Type') == 'CancelSubmenu':
        return 'cancel_page', (2, 4)
    if face in ('Cancel', 'CancelBuilding') or verb in ('CancelLast', 'Cancel', '255'):
        return 'cancel_order', (2, 4)
    if face == 'Halt' and 'BuildInProgress,' in command:
        return 'construction', (2, 3)
    if 'LiftOff,' in command:
        return 'construction', (2, 3)
    if face == 'Rally' or ',Rally1' in command:
        return 'rally', (1, 4)
    if button.get('Type') == 'SelectBuilder':
        return 'builder', (1, 3)
    if command.split(',')[0] in ('move', 'Move'):
        positions = {'Move': (0, 0), 'HoldPos': (0, 2), 'Patrol': (0, 3)}
        if verb in positions:
            return verb, positions[verb]
    if command.split(',')[0] in ('stop', 'Stop'):
        return 'stop', (0, 1)
    if command.split(',')[0] in ('attack', 'Attack'):
        return 'attack', (0, 4)
    return None, None


def source_units(recipe_path):
    if recipe_path.is_file():
        rows = json.loads(recipe_path.read_text('utf-8-sig'))['units']
        result = {}
        for uid, cards in rows.items():
            unit = E.Element('CUnit', id=uid)
            for raw in cards:
                card = E.SubElement(unit, 'CardLayouts', **raw['attributes'])
                for button in raw['buttons']:
                    E.SubElement(card, 'LayoutButtons', **button)
            result[uid] = unit
        return result
    path = DONOR / 'Base.SC2Data/GameData/UnitData.xml'
    result = {node.get('id'): node for node in read_xml(path).getroot()
              if isinstance(node.tag, str) and node.tag == 'CUnit'}
    recipe_path.parent.mkdir(parents=True, exist_ok=True)
    recipe = {'source': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'units': {uid: [{'attributes': dict(card.attrib),
                               'buttons': [dict(button.attrib) for button in card.findall('LayoutButtons')]}
                              for card in node.findall('CardLayouts')]
                        for uid, node in result.items() if node.findall('CardLayouts')}}
    recipe_path.write_text(json.dumps(recipe, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    return result


def reflow_unit(unit, donor, manifest):
    """Restore donor control positions; move only simultaneous slot conflicts.

    The previous adapter moved every button, including context-only cancels.
    Here the original controls are restored and both strain commands survive.
    """
    cards = unit.findall('CardLayouts')
    if not cards:
        return
    by_id = {card.get('CardId', ''): card for card in cards}
    synthetic = {card.get('CardId', '') for card in cards
                 if re.fullmatch(r'(?:S\d{3}|PF\d{3})', card.get('CardId', ''))}
    donor_cards = {card.get('CardId', ''): card for card in donor.findall('CardLayouts')} if donor is not None else {}
    output = []
    used_ids = set(by_id) - synthetic
    moved = 0
    overflows = 0
    for card in cards:
        identity = card.get('CardId', '')
        if identity in synthetic:
            continue
        collected = []
        visited = set()

        def collect(current):
            card_id = current.get('CardId', '')
            if card_id in visited:
                raise ValueError('Cyclic production command page: ' + unit.get('id'))
            visited.add(card_id)
            for raw in current.findall('LayoutButtons'):
                if raw.get('Face') == 'AP_SH_MoreCommands' and raw.get('SubmenuCardId') in synthetic:
                    collect(by_id[raw.get('SubmenuCardId')])
                    continue
                if raw.get('Type') == 'CancelSubmenu':
                    continue
                if not raw.get('Type') or not raw.get('Face'):
                    continue
                collected.append(deepcopy(raw))

        collect(card)
        originals = defaultdict(list)
        if identity in donor_cards:
            for button in donor_cards[identity].findall('LayoutButtons'):
                originals[button_key(button)].append(button)
        pending = []
        occupancy = {}
        first = E.Element('CardLayouts')
        if identity:
            first.set('CardId', identity)
        for button in collected:
            button.attrib.pop('index', None)
            old = (button.get('Row'), button.get('Column'))
            group, desired = control_group(button)
            source = originals.get(button_key(button), [])
            if desired is None and source:
                desired = (int(source[0].get('Row', '0')), int(source[0].get('Column', '0')))
            if desired is None or (desired in occupancy and occupancy[desired] != group):
                pending.append(button)
                continue
            if desired in occupancy and group is None:
                pending.append(button)
                continue
            occupancy[desired] = group
            button.set('Row', str(desired[0])); button.set('Column', str(desired[1]))
            moved += old != (button.get('Row'), button.get('Column'))
            first.append(button)
        # Leave a conventional next-page slot when more buttons do not fit.
        free = [(row, col) for row in range(3) for col in range(5)
                if (row, col) not in occupancy and (row, col) != (2, 4)]
        needs_overflow = len(pending) > len(free)
        if needs_overflow and (2, 2) in free:
            free.remove((2, 2))
        for position in free:
            if not pending:
                break
            button = pending.pop(0)
            old = (button.get('Row'), button.get('Column'))
            button.set('Row', str(position[0])); button.set('Column', str(position[1]))
            moved += old != (button.get('Row'), button.get('Column'))
            first.append(button)
        pages = [first]
        while pending:
            number = 1
            while 'PF' + str(number).zfill(3) in used_ids:
                number += 1
            next_id = 'PF' + str(number).zfill(3)
            used_ids.add(next_id)
            prior = pages[-1]
            occupied = {(b.get('Row'), b.get('Column')) for b in prior.findall('LayoutButtons')}
            available = [(str(row), str(col)) for row in range(2, -1, -1) for col in range(4, -1, -1)
                         if (str(row), str(col)) not in occupied and (row, col) != (2, 4)]
            if not available:
                # Relocate the last ordinary command to make the page reachable.
                last = next(b for b in reversed(prior.findall('LayoutButtons')) if control_group(b)[0] is None)
                prior.remove(last); pending.insert(0, last)
                available = [(last.get('Row'), last.get('Column'))]
            row, col = available[0]
            E.SubElement(prior, 'LayoutButtons', Face='AP_SH_MoreCommands', Type='Submenu',
                         SubmenuCardId=next_id, Row=row, Column=col)
            page = E.Element('CardLayouts', CardId=next_id)
            # Up to thirteen commands plus next and cancel.
            take = min(13 if len(pending) > 14 else 14, len(pending))
            for i in range(take):
                button = pending.pop(0)
                button.set('Row', str(i // 5)); button.set('Column', str(i % 5))
                page.append(button)
            pages.append(page); overflows += 1
        for page in pages:
            if page.get('CardId') and (card is not cards[0] or page is not first):
                E.SubElement(page, 'LayoutButtons', Face='Cancel', Type='CancelSubmenu', Row='2', Column='4')
            output.append(page)
    for old in cards:
        unit.remove(old)
    for index, card in enumerate(output):
        card.set('index', str(index))
        for i, button in enumerate(card.findall('LayoutButtons')):
            button.set('index', str(i))
        unit.append(card)
    manifest.append({'unit': unit.get('id'), 'moved_buttons': moved, 'cards': len(output), 'overflow_pages': overflows})


def fix_worker(node):
    default = next(card for card in node.findall('CardLayouts') if not card.get('CardId'))
    default.set('index', '0')
    # Keep the single established construction button. The advanced page is
    # entered inside Basic, preserving the existing Ice Stim command at (2,1).
    for button in list(default.findall('LayoutButtons')):
        default.remove(button)
    E.SubElement(default, 'LayoutButtons', index='11', Requirements='AP_SH_ProductsDisabledRequirement')
    E.SubElement(default, 'LayoutButtons', index='13', Requirements='AP_SH_ProductsDisabledRequirement')
    E.SubElement(default, 'LayoutButtons', index='64', Face='TerranBuild', Type='Submenu', SubmenuCardId='SHB1',
                 Requirements='AP_SH_ProductsEnabledRequirement', Row='2', Column='0')
    E.SubElement(default, 'LayoutButtons', index='66', Face='Halt', Type='AbilCmd', AbilCmd='AP_SH_InfestedBuildSCV,Halt',
                 Requirements='AP_SH_ProductsEnabledRequirement', Row='2', Column='4')
    E.SubElement(default, 'LayoutButtons', index='65', removed='1')
    for index, card_id in [(20, 'SHB1'), (21, 'SHB2')]:
        card = next(card for card in node.findall('CardLayouts') if card.get('CardId') == card_id)
        card.set('index', str(index))
        for button in card.findall('LayoutButtons'):
            if button.get('Type') == 'CancelSubmenu':
                button.set('Row', '2'); button.set('Column', '4')
        for i, button in enumerate(card.findall('LayoutButtons')):
            button.set('index', str(i))
    basic = next(card for card in node.findall('CardLayouts') if card.get('CardId') == 'SHB1')
    for button in list(basic.findall('LayoutButtons')):
        if button.get('SubmenuCardId') == 'SHB2':
            basic.remove(button)
    # Standard building rows. Refinery and automated refinery have independent
    # positions; their own native requirements are retained.
    basic_positions = {'Build1': (0, 0), 'Build3': (0, 1), 'Build19': (0, 2),
                       'Build15': (0, 3), 'Build4': (1, 0), 'Build5': (1, 1),
                       'Build7': (2, 0), 'Build6': (2, 1)}
    advanced_positions = {'Build11': (0, 0), 'Build14': (0, 1), 'Build12': (1, 0),
                          'Build16': (1, 1), 'Build20': (1, 2), 'Build21': (2, 0), 'Build22': (2, 1)}
    for card in node.findall('CardLayouts'):
        if card.get('CardId') not in ('SHB1', 'SHB2'):
            continue
        positions = basic_positions if card.get('CardId') == 'SHB1' else advanced_positions
        for button in card.findall('LayoutButtons'):
            command = button.get('AbilCmd', '')
            slot = command.split(',')[-1]
            if slot in positions:
                row, col = positions[slot]; button.set('Row', str(row)); button.set('Column', str(col))
            if command == 'APRogueBuildMercenaryContracts,Build2':
                button.set('Row', '0'); button.set('Column', '2')
    E.SubElement(basic, 'LayoutButtons', index='63', Face='TerranBuildAdvanced', Type='Submenu',
                 SubmenuCardId='SHB2', Requirements='AP_SH_AdvancedBuildingPageRequirement', Row='2', Column='3')


def repair_production_controls(unit, manifest):
    queue_links = {'AP_SH_que1', 'AP_SH_que5', 'AP_SH_que5Addon', 'AP_SH_HangarQueue5'}
    attached = {row.get('Link') for row in unit.findall('AbilArray')}
    own_queues = sorted(attached & queue_links)
    for button in unit.findall('CardLayouts/LayoutButtons'):
        command = button.get('AbilCmd', '')
        if ',' not in command:
            continue
        aid, verb = command.split(',', 1)
        replacement = None
        if aid == 'AP_SH_SpineCrawlerRoot' and unit.get('id') == 'AP_SH_SIInfestedBunkerUprooted':
            replacement = 'AP_SH_SIInfestedBunkerRoot'
        elif aid == 'AP_SH_que5CancelToSelection':
            replacement = own_queues[0] if own_queues else 'AP_SH_que5'
        elif aid in queue_links and aid not in attached and own_queues:
            replacement = own_queues[0]
        if replacement:
            button.set('AbilCmd', replacement + ',' + verb)
            manifest.append({'unit': unit.get('id'), 'old_command': command,
                             'new_command': button.get('AbilCmd')})
            aid = replacement
        if aid in queue_links and aid not in attached:
            E.SubElement(unit, 'AbilArray', Link=aid)
            attached.add(aid); own_queues.append(aid)
            manifest.append({'unit': unit.get('id'), 'added_queue_ability': aid})


def patch_sparse_merge(payload):
    path = payload / 'slay_stukov_heart_products.py'
    if not path.is_file():
        return False
    text = path.read_text('utf-8-sig')
    old = """            if current is None:
                matches=[n for n in choices if all(n.get(a)==child.get(a) for a in ('Face','Type','Row','Column'))]"""
    new = """            if current is None and index is None:
                matches=[n for n in choices if all(n.get(a)==child.get(a) for a in ('Face','Type','Row','Column'))]"""
    if old in text:
        path.write_text(text.replace(old, new), 'utf-8')
        return True
    if new not in text:
        raise ValueError('Unrecognized product LayoutButtons merge implementation')
    return False


def production_button_context(module):
    native = module / 'native/Base.SC2Data/GameData/AP_SH_AbilData.xml'
    if not native.is_file():
        native = INSTALL / 'Slay the StarCraft v1.3.0/Payload/slay_stukov_heart/native/Base.SC2Data/GameData/AP_SH_AbilData.xml'
    faces = set()
    for path in (native, module / 'integration/ProductAbilData.xml'):
        for ability in read_xml(path).getroot():
            if ability.tag not in ('CAbilTrain', 'CAbilBuild', 'CAbilWarpTrain'):
                continue
            for info in ability.findall('InfoArray'):
                button = info.find('Button')
                if button is not None and (info.get('Unit') or info.findall('Unit')):
                    face = button.get('DefaultButtonFace', '')
                    if face.startswith('AP_SH_'):
                        faces.add(face)
    path = module / 'integration/ProductButtonData.xml'
    tree = read_xml(path)
    buttons = {node.get('id'): node for node in tree.getroot()}
    for face in sorted(faces):
        button = buttons.get(face)
        if button is None:
            button = E.SubElement(tree.getroot(), 'CButton', id=face)
        universal = button.find('Universal')
        if universal is None:
            universal = E.SubElement(button, 'Universal')
        universal.set('value', '1')
        for flag in ('ShowResources', 'ShowSupply', 'ShowTime', 'ShowCooldown'):
            row = button.find("TooltipFlags[@index='" + flag + "']")
            if row is None:
                row = E.SubElement(button, 'TooltipFlags', index=flag)
            row.set('value', '1')
    save_xml(path, tree)
    return sorted(faces)


def variant_names(module, data, units, report):
    groups = defaultdict(list)
    for name, row in data['items'].items():
        if row.get('kind') == 'strain' and row.get('source_unit'):
            groups[row['source_unit']].append((name, row))
    tree = read_xml(module / 'integration/ProductUpgradeData.xml')
    root = tree.getroot()
    for old in list(root):
        if old.get('id', '').startswith('AP_SH_VariantName_'):
            root.remove(old)
    entries = {'enUS': {}, 'zhCN': {}}
    index = {name: i for i, name in enumerate(data['protocol_order'])}
    lines = [MARKER, 'void APSH_ProductApplyVariantNames(int player) {', '    int state;']
    unit_rows = {row['source_unit']: (name, row) for name, row in data['items'].items()
                 if row.get('kind') in ('unit', 'worker', 'building', 'defense', 'mercenary')}
    for source, choices in groups.items():
        if len(choices) > 2:
            raise ValueError('Review a strain group with more than two branches: ' + source)
        product_name, base = unit_rows[source]
        forms = {base['unit_id']}
        forms.update(row['native_id'] for row in data['unit_coverage'] if row.get('product') == product_name
                     and row.get('disposition') in ('product', 'linked_form') and row['native_id'] in units)
        # The tank/Thor optional shells retain both Goliath branch abilities.
        if source == 'InfestedGoliath':
            forms.update('AP_SH_' + suffix for suffix in ('StukovInfestedSiegeTank', 'StukovInfestedSiegeTankUprooted', 'InfestedThor'))
        if base.get('existing_ap_id'):
            forms.add(base['existing_ap_id'])
        labels = {}
        for locale in entries:
            labels[locale] = []
            for name, row in choices:
                value = row.get('ingame_name', row['name'])[locale].split(' (', 1)[0].split('（', 1)[0]
                value = value.removesuffix(' Strain').removesuffix('变种')
                labels[locale].append(value)
        lines.append('    state = 0;')
        for bit, (name, row) in enumerate(choices):
            lines.append('    if (TechTreeUpgradeCount(player, "AP_SH_ProductsEnabled", c_techCountCompleteOnly) > 0 && g_apshProductCounts[player][' + str(index[name]) + '] > 0) { state = state + ' + str(1 << bit) + '; }')
        states = range(1, 1 << len(choices))
        for state in states:
            uid = 'AP_SH_VariantName_' + source + '_' + str(state)
            node = E.SubElement(root, 'CUpgrade', id=uid)
            E.SubElement(node, 'Name', value='Upgrade/Name/' + uid)
            E.SubElement(node, 'MaxLevel', value='1')
            key = 'UnitSubtitle/' + uid
            for form in sorted(forms):
                E.SubElement(node, 'EffectArray', Operation='Set', Reference='Unit,' + form + ',Subtitle', Value=key)
            for locale in entries:
                label = ' + '.join(label for bit, label in enumerate(labels[locale]) if state & (1 << bit))
                entries[locale][key] = label
                entries[locale]['Upgrade/Name/' + uid] = label
                entries[locale]['Upgrade/EditorPrefix/' + uid] = '[AP SH]'
            lines.append('    if (state != ' + str(state) + ') { APSH_ProductSetLevel(player, "' + uid + '", 0); }')
        for state in states:
            uid = 'AP_SH_VariantName_' + source + '_' + str(state)
            lines.append('    if (state == ' + str(state) + ') { APSH_ProductSetLevel(player, "' + uid + '", 1); }')
        report.append({'source': source, 'products': [name for name, row in choices], 'forms': sorted(forms),
                       'states': {str(state): ' + '.join(label for bit, label in enumerate(labels['zhCN']) if state & (1 << bit)) for state in states}})
    lines += ['}', '// END_STUKOV_VARIANT_NAMES_V1', '']
    save_xml(module / 'integration/ProductUpgradeData.xml', tree)
    script_path = module / 'integration/APStukovHeartProducts.galaxy'
    script = script_path.read_text('utf-8-sig')
    script = re.sub(r'// STUKOV_VARIANT_NAMES_V1\n.*?// END_STUKOV_VARIANT_NAMES_V1\n', '', script, flags=re.S)
    script = script.replace('        APSH_ProductApplyVariantNames(player);\n', '')
    insertion = script.index('bool APSH_ProductHasMercenaryFavor')
    script = script[:insertion] + '\n'.join(lines) + script[insertion:]
    needle = '        player = PlayerGroupNextPlayer(lib5BD4895D_gv_aP_Core_affectedPlayers, player);'
    position = script.rfind(needle)
    if position < 0:
        raise ValueError('Product player-loop anchor missing')
    script = script[:position] + '        APSH_ProductApplyVariantNames(player);\n' + script[position:]
    script_path.write_text(script, 'utf-8')
    for locale, additions in entries.items():
        for filename in ('GameStrings.txt', 'ObjectStrings.txt'):
            path = module / 'integration' / (locale + '.SC2Data/LocalizedData') / filename
            rows = dict(line.split('=', 1) for line in path.read_text('utf-8-sig').splitlines() if '=' in line)
            rows.update({key: value for key, value in additions.items()
                         if filename == 'GameStrings.txt' or '/Name/' in key or '/EditorPrefix/' in key})
            path.write_text(''.join(key + '=' + value + '\n' for key, value in rows.items()), 'utf-8')
    return entries


def apply(payload_or_module, donor_path=None, allow_formal=False):
    global DONOR
    if donor_path is not None:
        DONOR = Path(donor_path)
    supplied = Path(payload_or_module).resolve()
    module = supplied / 'slay_stukov_heart' if (supplied / 'slay_stukov_heart').is_dir() else supplied
    payload = module.parent
    formal = (INSTALL / 'Slay the StarCraft v1.3.0/Payload').resolve()
    if payload == formal and not allow_formal:
        raise ValueError('This review helper requires an isolated Payload copy')
    data = json.loads((module / 'products.json').read_text('utf-8-sig'))
    player_path = INSTALL / 'Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData/UnitData.xml'
    player_units = {node.get('id'): node for node in read_xml(player_path).getroot() if node.tag == 'CUnit'}
    covered = {row['native_id'] for row in data['unit_coverage'] if row['disposition'] in ('product', 'linked_form')}
    covered.add('AP_SH_InfestedSCV')
    donors = source_units(module / 'tools/production-layout-recipes.json')
    report = {'scope': 'isolated source only', 'status': 'source fixed', 'layouts': [], 'variant_names': [], 'production_controls': [],
              'runtime_validation': False, 'editor_accepted': False}
    source_hashes = {}
    units = {}
    for relative in ('native/Base.SC2Data/GameData/AP_SH_UnitData.xml', 'integration/ProductUnitData.xml'):
        path = module / relative
        source_hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        tree = read_xml(path)
        for unit in tree.getroot():
            uid = unit.get('id', '')
            if unit.tag != 'CUnit':
                continue
            units[uid] = unit
            if uid == 'AP_SISCV':
                fix_worker(unit)
            elif uid in covered and uid not in EXCLUDED:
                repair_production_controls(unit, report['production_controls'])
                reflow_unit(unit, donors.get(uid.removeprefix('AP_SH_')), report['layouts'])
            elif not uid.startswith('AP_SH_'):
                next_index = 20
                baseline = player_units.get(uid)
                old_indices = {card.get('CardId', ''): card.get('index', str(i))
                               for i, card in enumerate(baseline.findall('CardLayouts'))} if baseline is not None else {}
                for card in unit.findall('CardLayouts'):
                    identity = card.get('CardId', '')
                    if identity.startswith(('SHP', 'SHM')):
                        card.set('index', str(next_index)); next_index += 1
                        if card.get('removed') != '1' and not any(b.get('Type') == 'CancelSubmenu' for b in card.findall('LayoutButtons')):
                            E.SubElement(card, 'LayoutButtons', Face='Cancel', Type='CancelSubmenu', Row='2', Column='4')
                        for index, button in enumerate(card.findall('LayoutButtons')):
                            button.set('index', str(index))
                    else:
                        if identity in old_indices:
                            card.set('index', old_indices[identity])
                        elif not identity:
                            card.set('index', '0')
                        for i, button in enumerate(card.findall('LayoutButtons')):
                            if button.get('Face', '').startswith('AP_SH_') and button.get('index') is None and button.get('removed') != '1':
                                button.set('index', str(64 + i))
        save_xml(path, tree)
    variant_names(module, data, units, report['variant_names'])
    report['production_button_context'] = production_button_context(module)
    report['sparse_merge_fixed'] = patch_sparse_merge(payload)
    report['input_sha256'] = source_hashes
    # Keep regeneration deterministic after the repair is accepted. The hook
    # runs only when the existing product generator is explicitly invoked.
    helper_path = module / 'tools/production_repairs.py'
    if helper_path.resolve() != Path(__file__).resolve():
        helper_path.write_bytes(Path(__file__).read_bytes())
    generator = module / 'tools/build_products_native.py'
    if generator.is_file():
        generator_text = generator.read_text('utf-8-sig')
        hook = "    from production_repairs import apply as apply_production_repairs\n    apply_production_repairs(HERE, allow_formal=True)\n"
        anchor = "    print(json.dumps({'catalog_nodes':"
        if hook not in generator_text:
            position = generator_text.find(anchor)
            if position < 0:
                raise ValueError('Product generator summary anchor missing')
            generator.write_text(generator_text[:position] + hook + generator_text[position:], 'utf-8')
    interface_path = module / 'integration/native-products-interface.json'
    if interface_path.is_file():
        interface = json.loads(interface_path.read_text('utf-8-sig'))
        interface['production_repair'] = 'production-repair-evidence.json'
        for name in interface.get('source_hashes', {}):
            if name.replace('\\', '/').endswith('/native/Base.SC2Data/GameData/AP_SH_UnitData.xml'):
                interface['source_hashes'][name] = hashlib.sha256((module / 'native/Base.SC2Data/GameData/AP_SH_UnitData.xml').read_bytes()).hexdigest()
        interface_path.write_text(json.dumps(interface, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    path = module / 'integration/production-repair-evidence.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', required=True, help='Isolated Payload or slay_stukov_heart directory')
    parser.add_argument('--donor')
    args = parser.parse_args()
    result = apply(args.stage, args.donor)
    print(json.dumps({'layouts': len(result['layouts']), 'variant_groups': len(result['variant_names']), 'scope': result['scope']}))
