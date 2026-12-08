"""Keep retired elite contracts as protocol tombstones, with no acquire routes."""
from pathlib import Path
import json
import re

from lxml import etree as E

SOURCES = ('BrocktheHERC', 'ZaGara')
NAMES = tuple('stukov_heart::mercenary::' + x for x in SOURCES)
UNITS = ('AP_SH_BrocktheHERC', 'AP_SH_ZaGara', 'AP_SH_ZaGaraBurrowed')
SLOTS = ('Train1', 'Train3')


def put(path, raw):
    if path.read_bytes() != raw:
        path.write_bytes(raw)


def retire_metadata(data):
    assert len(data['protocol_order']) == 108
    assert [data['protocol_order'].index(n) for n in NAMES] == [105, 107]
    for name in NAMES:
        data['items'][name].update(retired=True, retired_production=True,
                                   protocol_tombstone=True, shop_available=False,
                                   reward_available=False, category='Retired',
                                   retirement_reason='removed_unfinished_elite_mercenary')
    data['mercenaries'] = [name for name in data['mercenaries'] if name not in NAMES]
    data['retired_products'] = list(NAMES)
    policy = data.setdefault('availability_policy', {})
    policy['retired'] = list(NAMES)
    policy['development_only'] = [n for n in policy.get('development_only', []) if n not in NAMES]
    policy['existing_owned_records'] = 'Only the two retired elite contracts are removed or ignored; all other owned records are preserved.'


def remove_braced_if(text, statement):
    start = text.find(statement)
    if start < 0:
        return text
    assert text.find(statement, start + 1) < 0, statement
    cursor = text.index('{', start)
    depth = 0
    for end in range(cursor, len(text)):
        if text[end] == '{':
            depth += 1
        elif text[end] == '}':
            depth -= 1
            if depth == 0:
                line = text.rfind('\n', 0, start) + 1
                finish = end + 1
                if text[finish:finish + 2] == '\r\n':
                    finish += 2
                elif text[finish:finish + 1] == '\n':
                    finish += 1
                return text[:line] + text[finish:]
    raise ValueError('Unterminated retired spawn branch')


def clear_empty_retired_pages(tree):
    removed = []
    for uid in ('AP_ZergMercenaryCompound', 'AP_SH_InfestedMercCompound'):
        unit = tree.find("CUnit[@id='" + uid + "']")
        if unit is None:
            continue
        for card in list(unit.findall('CardLayouts')):
            page = card.get('CardId')
            if page not in ('SHME', 'SHEL'):
                continue
            active = [button for button in card.findall('LayoutButtons')
                      if button.get('removed') != '1' and button.get('Type') != 'CancelSubmenu'
                      and any(button.get(key) for key in ('Face', 'AbilCmd', 'SubmenuCardId'))]
            if active:
                continue
            unit.remove(card)
            for parent in unit.findall('CardLayouts'):
                for button in list(parent.findall('LayoutButtons')):
                    if button.get('Type') == 'Submenu' and button.get('SubmenuCardId') == page:
                        parent.remove(button)
            removed.append({'unit': uid, 'page': page})
    return removed


def apply(module):
    module = Path(module).resolve()
    path = module / 'products.json'
    data = json.loads(path.read_text('utf-8-sig'))
    retire_metadata(data)
    put(path, (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    path = module / 'integration/ProductAbilData.xml'
    tree = E.parse(str(path))
    ability = tree.find("CAbilTrain[@id='AP_SH_ProductEliteMercenaries']")
    assert ability is not None
    for slot in SLOTS:
        info = ability.find("InfoArray[@index='" + slot + "']")
        if info is None:
            info = E.SubElement(ability, 'InfoArray', index=slot)
        button = info.find('Button')
        if button is None:
            button = E.SubElement(info, 'Button')
        button.set('DefaultButtonFace', '')
        button.set('Requirements', 'AP_SH_ProductNeverRequirement')
        button.set('State', 'Restricted')
        for unit in list(info.findall('Unit')):
            info.remove(unit)
        E.SubElement(info, 'Unit', index='0', removed='1')
    E.indent(tree, space='    ')
    put(path, E.tostring(tree, encoding='utf-8', xml_declaration=True, pretty_print=True))
    path = module / 'integration/ProductUnitData.xml'
    tree = E.parse(str(path))
    faces = {'AP_SH_ProductRecruit_' + x for x in SOURCES}
    commands = {'AP_SH_ProductEliteMercenaries,' + x for x in SLOTS}
    removed_faces = 0
    for node in tree.getroot().findall('CUnit'):
        for card in node.findall('CardLayouts'):
            for button in card.findall('LayoutButtons'):
                if button.get('Face') in faces or button.get('AbilCmd') in commands:
                    # Keep the old array position as a deletion marker so the
                    # install merge also removes a button from older components.
                    index = button.get('index')
                    assert index is not None
                    location = {key: button.get(key) for key in ('Row', 'Column') if button.get(key) is not None}
                    button.attrib.clear()
                    button.attrib.update(location)
                    button.set('index', index)
                    button.set('removed', '1')
                    button.set('Face', '')
                    button.set('AbilCmd', '')
                    removed_faces += 1
    removed_pages = clear_empty_retired_pages(tree)
    E.indent(tree, space='    ')
    put(path, E.tostring(tree, encoding='utf-8', xml_declaration=True, pretty_print=True))
    path = module / 'integration/APStukovHeartProducts.galaxy'
    raw = path.read_bytes()
    text = raw.decode('utf-8')
    newline = '\r\n' if '\r\n' in text else '\n'
    for index in (105, 107):
        text = remove_braced_if(text, 'if (g_apshProductCounts[player][' + str(index) + '] > 0) {')
        text = text.replace(' || g_apshProductCounts[player][' + str(index) + '] > 0', '')
        text = text.replace('level = MinI(1, values[' + str(index) + ']);', 'level = 0;')
    if 'if (i == 105 || i == 107)' not in text and not ('if (i == 105)' in text and 'if (i == 107)' in text):
        marker = '        values[i] = StringToInt(word);' + newline
        assert text.count(marker) == 1
        text = text.replace(marker, marker + '        if (i == 105 || i == 107) { values[i] = 0; }' + newline)
    for uid in UNITS:
        text = re.sub(r'TechTreeUnitAllow\(player, "' + re.escape(uid) + r'", [^;]+\);',
                      'TechTreeUnitAllow(player, "' + uid + '", false);', text)
    marker = '        TechTreeUnitAllow(player, "AP_SH_ZaGaraBurrowed", false);' + newline
    deny = ('        TechTreeAbilityAllow(player, AbilityCommand("AP_SH_ProductEliteMercenaries", 0), false);' + newline +
            '        TechTreeAbilityAllow(player, AbilityCommand("AP_SH_ProductEliteMercenaries", 2), false);' + newline)
    if 'AbilityCommand("AP_SH_ProductEliteMercenaries", 0), false)' not in text:
        assert text.count(marker) == 1
        text = text.replace(marker, marker + deny)
    put(path, text.encode('utf-8'))
    return dict(protocol_length=108, retired_indices=[105, 107], retired_units=list(UNITS),
                removed_card_faces=removed_faces, removed_empty_pages=removed_pages,
                native_spawn_routes_removed=True)


if __name__ == '__main__':
    print(json.dumps(apply(Path(__file__).resolve().parents[1]), ensure_ascii=False))
