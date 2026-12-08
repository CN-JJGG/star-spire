"""Independent Elite Armory Quake Beast items and short native configuration."""
from pathlib import Path

UNIT = 'Quake Beast'
TECH = {
    'Bile Spines (Quake Beast)': ('QUAKE_BEAST_BILE_SPINES', 392, 19,
        'Quake Beast attacks reduce enemy movement and attack speed by 50% for 2 seconds.'),
    'Seismic Expansion (Quake Beast)': ('QUAKE_BEAST_SEISMIC_EXPANSION', 393, 20,
        'Increases Quake Beast weapon range by 2 and expands its entire radial spine attack by 2.'),
    'Rapid Tremors (Quake Beast)': ('QUAKE_BEAST_RAPID_TREMORS', 394, 21,
        'Increases Quake Beast attack speed by 20%.'),
    'Subterranean Concealment (Quake Beast)': ('QUAKE_BEAST_SUBTERRANEAN_CONCEALMENT', 395, 22,
        'Quake Beasts become cloaked while burrowed. Does not cloak unburrowed Quake Beasts.'),
}
DESCRIPTION = 'Burrow to release radial waves of spines, damaging ground enemies around the Quake Beast.\n\nMorph from the Larva advanced morph menu. Requires: Hydralisk Den.'

def patch_archipelago(root):
    folder = Path(root) / 'worlds/sc2/item'
    specs = {UNIT: ('QUAKE_BEAST', 30, 29, DESCRIPTION, 'Unit')}
    specs.update({name: (*row, 'Mutation_5') for name, row in TECH.items()})
    names = folder / 'item_names.py'
    before = content = names.read_text(encoding='utf-8-sig')
    for name, (key, code, bit, desc, kind) in specs.items():
        if key + ' = ' not in content:
            content += '\n' + key + ' = ' + repr(name) + '\n'
    if content != before: names.write_text(content, encoding='utf-8')
    table = folder / 'item_tables.py'
    before = content = table.read_text(encoding='utf-8-sig')
    for name, (key, code, bit, desc, kind) in specs.items():
        if 'item_names.' + key + ':' not in content:
            parent = ', parent=item_names.QUAKE_BEAST' if kind != 'Unit' else ', classification=ItemClassification.progression'
            entry = f'    item_names.{key}: ItemData({code} + SC2HOTS_ITEM_ID_OFFSET, ZergItemType.{kind}, {bit}, SC2Race.ZERG{parent}),\n'
            content = content.replace('item_table = {', 'item_table = {\n' + entry, 1)
    if content != before: table.write_text(content, encoding='utf-8')
    target = folder / 'item_descriptions.py'
    before = content = target.read_text(encoding='utf-8-sig')
    for name, (key, code, bit, desc, kind) in specs.items():
        entry = '    item_names.' + key + ': ' + repr(desc) + ','
        lines = content.splitlines()
        existing = [i for i, line in enumerate(lines) if line.lstrip().startswith('item_names.' + key + ':')]
        if existing:
            assert len(existing) == 1
            lines[existing[0]] = entry
            content = '\n'.join(lines) + '\n'
        else: content = content.replace('item_descriptions = {', 'item_descriptions = {\n' + entry, 1)
    if content != before: target.write_text(content, encoding='utf-8')

def native_command(s, ctx):
    counts = s._logic_owned_item_counts(ctx)
    owned = int(counts.get(UNIT, 0) > 0)
    flags = [owned] + [int(owned and counts.get(name, 0) > 0) for name in TECH]
    return '?SlayQuake ' + ' '.join(map(str, flags))

def install(s):
    import slay_gear_rules as rules
    icons = Path(__file__).with_name('slay_assets') / 'icons'
    s._AP_ITEM_DOCS.setdefault(UNIT, {}).update(icon=str(icons / 'btn-unit-zerg-lurkertremor-izshabrood.png'), description=DESCRIPTION)
    for (name, row), icon in zip(TECH.items(), ['potentbile_coop.png', 'btn-upgrade-zerg-groovedspines.png', 'btn-upgrade-zerg-adrenaloverload.png', 'btn-ability-zerg-burrow-color.png']):
        s._AP_ITEM_DOCS.setdefault(name, {}).update(icon=str(icons / icon), description=row[3])
    previous = rules.mission_native_commands
    def commands(module, ctx, mid):
        return previous(module, ctx, mid) + [native_command(module, ctx)]
    rules.mission_native_commands = commands
    previous_can = s.can_buy_shop_item
    def can_buy(ctx, name, *args, **kwargs):
        if name in TECH and not __import__('slay_developer_mode').enabled(ctx) and s._logic_owned_item_counts(ctx).get(UNIT, 0) <= 0:
            return False
        return previous_can(ctx, name, *args, **kwargs)
    s.can_buy_shop_item = can_buy
    previous_candidates = s.shop_candidates
    def candidates(ctx, *args, **kwargs):
        return [name for name in previous_candidates(ctx, *args, **kwargs) if name not in TECH or can_buy(ctx, name)]
    s.shop_candidates = candidates

def install_native_production(feature, player_mod, trigger_mod):
    """Merge production into the same typed catalogs as the existing larva units."""
    import copy
    import xml.etree.ElementTree as E
    E.register_namespace('xsi', 'http://www.w3.org/2001/XMLSchema-instance')
    feature = E.parse(feature).getroot()
    player_mod, trigger_mod = Path(player_mod), Path(trigger_mod)
    moved = {
        ('CUnit', 'AP_Larva'): 'UnitData.xml',
        ('CAbilTrain', 'AP_LarvaTrain'): 'AbilData.xml',
        ('CRequirementAllowUnit', 'APRogueQuakeBeastAllowed'): 'RequirementNodeData.xml',
        ('CRequirementAnd', 'APRogueQuakeBeastReady'): 'RequirementNodeData.xml',
        ('CRequirement', 'APRogueQuakeBeastAvailable'): 'RequirementData.xml',
    }
    documents = {}
    remaining = E.Element('Catalog')
    for node in feature:
        filename = moved.get((node.tag, node.get('id')))
        if filename is None:
            remaining.append(copy.deepcopy(node))
            continue
        path = player_mod / 'Base.SC2Data/GameData' / filename
        if path not in documents:
            parser = E.XMLParser(target=E.TreeBuilder(insert_comments=True))
            documents[path] = E.parse(path, parser=parser)
        root = documents[path].getroot()
        old = next((n for n in root if n.tag == node.tag and n.get('id') == node.get('id')), None)
        if old is None:
            root.append(copy.deepcopy(node))
        elif node.tag in ('CUnit', 'CAbilTrain'):
            for field in node:
                if field.tag == 'CardLayouts':
                    cards = old.findall('CardLayouts')
                    index = int(field.get('index', 0))
                    previous = cards[index] if index < len(cards) else None
                else:
                    previous = next((n for n in old if n.tag == field.tag and n.get('index') == field.get('index')), None)
                if previous is not None:
                    position = list(old).index(previous)
                    old.remove(previous)
                    old.insert(position, copy.deepcopy(field))
                else:
                    old.append(copy.deepcopy(field))
        else:
            position = list(root).index(old)
            root.remove(old)
            root.insert(position, copy.deepcopy(node))
    changed = []
    for path, document in documents.items():
        E.indent(document, space='    ')
        content = E.tostring(document.getroot(), encoding='utf-8', xml_declaration=True)
        if path.read_bytes() != content:
            path.write_bytes(content)
        changed.append(path.name)
    E.indent(remaining, space='    ')
    (trigger_mod / 'Base.SC2Data/GameData/SlayQuakeBeast.xml').write_bytes(E.tostring(remaining, encoding='utf-8'))
    return sorted(changed)
