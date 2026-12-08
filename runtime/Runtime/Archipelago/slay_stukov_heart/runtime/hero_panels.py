"""Build Stukov's native command cards without changing ability mechanics."""
from copy import deepcopy
import json
from pathlib import Path
import xml.etree.ElementTree as E


PAGES = {'APRogueSHAbilityPage': 'SHAB', 'APRogueSHPassivePage': 'SHPV'}
STORY = {'APRogueSHCrystalPage', 'AP_SH_StukovCrystalChannel', 'AP_SH_StukovBossBlast'}
HERO_HOTKEYS = ('Q', 'W', 'E', 'R', 'Z', 'X', 'C', 'V', 'Q', 'W', 'E')


def hero_face(face):
    return 'APRogueSHHero' + face.removeprefix('AP_SH_')
ACTIVE = (
    ('AP_SH_DevastatingShot', 'AP_SH_DevastatingShot,Execute'),
    ('AP_SH_StukovInfestedTerrans', 'AP_SH_StukovInfestedTerrans,Execute'),
    ('AP_SH_DynamicAssault', 'AP_SH_DynamicAssault,Execute'),
    ('AP_SH_AssimilationStrike', 'AP_SH_AssimilationStrike,Execute'),
    ('AP_SH_DeployRevitalizer', 'AP_SH_DeployRevitalizer,Execute'),
    ('AP_SH_AcidWave', 'AP_SH_AcidWave,Execute'),
    ('AP_SH_MassFrenzy', 'AP_SH_MassFrenzy,Execute'),
    ('AP_SH_TacticalNydusWorm', 'AP_SH_TacticalNydusDummy,Execute'),
    ('AP_SH_FieldPromotion', 'AP_SH_FieldPromotion,Execute'),
    ('AP_SH_MassInfestation', 'AP_SH_MassInfestation,Build1'),
    ('AP_SH_InfestedDominance', 'AP_SH_InfestedDominance,Execute'),
)


def write_xml(path, root):
    path.parent.mkdir(parents=True, exist_ok=True)
    E.indent(root, space='    ')
    E.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)


def field(node, name, fallback=''):
    child = node.find(name)
    return node.get(name, child.get('value', fallback) if child is not None else fallback)


def update_values(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text('utf-8-sig').splitlines() if path.is_file() else []
    seen = set()
    output = []
    for line in lines:
        key = line.split('=', 1)[0] if '=' in line else ''
        if key in values:
            if key not in seen:
                output.append(key + '=' + values[key])
                seen.add(key)
        else:
            output.append(line)
    output.extend(key + '=' + value for key, value in values.items() if key not in seen)
    path.write_text('\n'.join(output) + '\n', 'utf-8')


def build_hero_panels(feature):
    feature = Path(feature)
    native = feature / 'native/Base.SC2Data/GameData'
    runtime = feature / 'runtime'
    unit = next(n for n in E.parse(native / 'AP_SH_UnitData.xml').getroot()
                if n.get('id') == 'AP_SH_InfestedStukov')
    source_buttons = {n.get('id'): n for n in E.parse(native / 'AP_SH_ButtonData.xml').getroot()}
    passives = [deepcopy(n) for n in unit.findall('CardLayouts/LayoutButtons')
                if field(n, 'Type') == 'Passive']
    if len(passives) != 9:
        raise ValueError('Expected all nine donor passive commands')
    talents = [n for n in json.loads((feature / 'hero-interface.json').read_text('utf-8'))['items'].values()
               if n['kind'] == 'ability']
    by_upgrade = {u: n for n in talents for u in n['upgrades']}
    requirements = {n.get('id'): n for n in E.parse(native / 'AP_SH_RequirementData.xml').getroot()}
    req_nodes = {n.get('id'): n for n in E.parse(native / 'AP_SH_RequirementNodeData.xml').getroot()}

    cards = E.Element('HeroCommandCards')
    main = E.SubElement(cards, 'CardLayouts', index='0')
    extra = E.SubElement(cards, 'CardLayouts', index='1', CardId='SHAB')
    passive = E.SubElement(cards, 'CardLayouts', index='2', CardId='SHPV')
    for face, cmd, column in (('Move', 'move,Move', 0), ('Stop', 'stop,Stop', 1),
                              ('MoveHoldPosition', 'move,HoldPos', 2), ('MovePatrol', 'move,Patrol', 3),
                              ('Attack', 'attack,Execute', 4)):
        E.SubElement(main, 'LayoutButtons', Face=face, Type='AbilCmd', AbilCmd=cmd,
                     Row='0', Column=str(column))
    for index, (face, command) in enumerate(ACTIVE):
        page = main if index < 8 else extra
        slot = index if index < 8 else index - 8
        E.SubElement(page, 'LayoutButtons', Face=hero_face(face), Type='AbilCmd', AbilCmd=command,
                     Row=str(1 + slot // 4), Column=str(slot % 4))
    for row, (face, card_id) in enumerate(PAGES.items()):
        E.SubElement(main, 'LayoutButtons', Face=face, Type='Submenu', SubmenuCardId=card_id,
                     SubmenuIsSticky='1', SubmenuFullSubCmdValidation='0', Row=str(row + 1), Column='4')
    for index, button in enumerate(passives):
        button.attrib.pop('index', None)
        button.set('Row', str(index // 4))
        button.set('Column', str(index % 4))
        passive.append(button)
    for page in (extra, passive):
        E.SubElement(page, 'LayoutButtons', Face='APRogueSHMainPage', Type='CancelSubmenu',
                     Row='2', Column='4')
    for page in cards:
        for index, button in enumerate(page.findall('LayoutButtons')):
            button.set('index', str(index))
    write_xml(runtime / 'hero-command-card.xml', cards)

    path = runtime / 'Base.SC2Data/GameData/SlayStukovHeartRuntime.xml'
    catalog = E.parse(path).getroot()
    override_ids = set(PAGES) | {'APRogueSHMainPage'}
    override_ids.update(field(n, 'Face') for n in passives)
    override_ids.update(face for face, _ in ACTIVE)
    for n in list(catalog):
        if (n.tag == 'CButton' and (n.get('id') in override_ids | STORY or n.get('id', '').startswith('APRogueSHHero'))
                or n.tag == 'CUnit' and n.get('id') == 'APRogueSHRallyCaster'):
            catalog.remove(n)
    icons = {
        'APRogueSHAbilityPage': field(source_buttons['AP_SH_DevastatingShot'], 'Icon'),
        'APRogueSHPassivePage': field(source_buttons['AP_SH_StukovRegenAura'], 'Icon'),
        'APRogueSHMainPage': 'AP_SH\\Official\\8b04c27bdbbe\\btn-command-cancel.dds',
    }
    for ident in sorted(override_ids):
        button = E.SubElement(catalog, 'CButton', id=ident)
        icon = icons.get(ident) or field(source_buttons[ident], 'Icon')
        E.SubElement(button, 'Icon', value=icon)
        E.SubElement(button, 'Name', value='Button/Name/' + ident)
        E.SubElement(button, 'Tooltip', value='Button/Tooltip/' + ident)
        if ident in PAGES:
            E.SubElement(button, 'HotkeyAlias', value=ident)
        elif ident == 'APRogueSHMainPage':
            E.SubElement(button, 'HotkeyAlias', value='Cancel')
    for (face, _), key in zip(ACTIVE, HERO_HOTKEYS):
        button = E.SubElement(catalog, 'CButton', id=hero_face(face), parent=face)
        E.SubElement(button, 'Icon', value=field(source_buttons[face], 'Icon'))
        E.SubElement(button, 'Name', value='Button/Name/' + face)
        E.SubElement(button, 'Tooltip', value='Button/Tooltip/' + face)
        E.SubElement(button, 'HotkeyAlias', value=hero_face(face))
    emitter = next(n for n in catalog if n.tag == 'CAbilEffectTarget' and n.get('id') == 'AP_SH_PlaceInfestedBeacon')
    for command in emitter.findall('CmdButtonArray'):
        command.attrib.pop('Requirements', None)
        for child in list(command):
            if child.tag == 'Requirements': command.remove(child)
    for flag, value in (('Smart', '0'), ('Transient', '1')):
        node = next((n for n in emitter.findall('Flags') if n.get('index') == flag), None)
        if node is None: node = E.SubElement(emitter, 'Flags', index=flag)
        node.set('value', value)
    caster = E.SubElement(catalog, 'CUnit', id='APRogueSHRallyCaster')
    E.SubElement(caster, 'Race', value='Zerg')
    E.SubElement(caster, 'LifeMax', value='1')
    E.SubElement(caster, 'LifeStart', value='1')
    E.SubElement(caster, 'Radius', value='0')
    E.SubElement(caster, 'SeparationRadius', value='0')
    E.SubElement(caster, 'Sight', value='0')
    for flag, value in (('Uncommandable', '0'), ('Unselectable', '1'), ('Untargetable', '1'),
                        ('Invulnerable', '1'), ('KillCredit', '0'), ('ArmySelect', '0'), ('PreventDefeat', '0'),
                        ('Missile', '1'), ('AIMakeIgnore', '1'), ('NoScore', '1'), ('NoDeathEvent', '1'),
                        ('AIThreatAir', '0'), ('AIThreatGround', '0'), ('Undetectable', '1'), ('Unradarable', '1')):
        E.SubElement(caster, 'FlagArray', index=flag, value=value)
    E.SubElement(caster, 'AbilArray', index='0', Link='AP_SH_PlaceInfestedBeacon')
    command_card = E.SubElement(caster, 'CardLayouts', index='0')
    E.SubElement(command_card, 'LayoutButtons', index='0', Face='AP_SH_DeployPsiEmitter', Type='AbilCmd',
                 AbilCmd='AP_SH_PlaceInfestedBeacon,Execute', Row='0', Column='0')
    E.SubElement(caster, 'Name', value='Unit/Name/APRogueSHRallyCaster')
    write_xml(path, catalog)

    passive_meta = {}
    for button in passives:
        req_id = field(button, 'Requirements')
        show = next(n for n in requirements[req_id].findall('NodeArray') if n.get('index') == 'Show')
        upgrade = req_nodes[show.get('Link')].find('Count').get('Link')
        passive_meta[field(button, 'Face')] = (req_id, upgrade, by_upgrade[upgrade])
    active_meta = {row['native_ability']: row for row in talents if row.get('native_ability')}
    for locale in ('enUS', 'zhCN'):
        zh = locale == 'zhCN'
        values = {}
        terms = {
            'APRogueSHAbilityPage': ('更多技能', '打开斯托科夫的其他主动技能。') if zh else ('More Abilities', "Open Stukov's other active abilities."),
            'APRogueSHPassivePage': ('被动技能', '查看已解锁的被动技能。') if zh else ('Passive Abilities', 'View unlocked passive abilities.'),
            'APRogueSHMainPage': ('主要指令', '返回主要指令面板。') if zh else ('Main Commands', 'Return to the main command card.'),
        }
        for ident, (_, _, row) in passive_meta.items():
            desc = row['description'][locale].split(' 需要等级', 1)[0].split(' Requires level', 1)[0]
            name = row['name'][locale].replace('（斯托科夫技能）', '').replace(' (Stukov Ability)', '')
            terms[ident] = (name, desc)
        for face, command in ACTIVE:
            row = active_meta[command.split(',')[0]]
            name = row['name'][locale].replace('（斯托科夫技能）', '').replace(' (Stukov Ability)', '')
            # Preserve complete native dynamic tooltips; fill only absent ones.
            source_values = dict(line.split('=', 1) for line in (feature / f'native/{locale}.SC2Data/LocalizedData/GameStrings.txt').read_text('utf-8-sig').splitlines() if '=' in line)
            tooltip = source_values.get('Button/Tooltip/' + face)
            if not tooltip:
                tooltip = row['description'][locale].split(' 需要等级', 1)[0].split(' Requires level', 1)[0]
                tooltip = tooltip.split(' 能量消耗', 1)[0].split(' Energy:', 1)[0]
            terms[face] = (name, tooltip)
        for ident, (name, tooltip) in terms.items():
            values['Button/Name/' + ident] = name
            values['Button/Tooltip/' + ident] = tooltip
        values.update({'Button/Hotkey/' + hero_face(face): key for (face, _), key in zip(ACTIVE, HERO_HOTKEYS)})
        values['Button/Hotkey/APRogueSHAbilityPage'] = 'G'
        values['Button/Hotkey/APRogueSHPassivePage'] = 'B'
        values['Unit/Name/APRogueSHRallyCaster'] = '灵能发射器指令端' if zh else 'Psi-Emitter Command Proxy'
        for filename in ('GameStrings.txt', 'ObjectStrings.txt'):
            old_path = runtime / f'{locale}.SC2Data/LocalizedData/{filename}'
            if old_path.is_file():
                retained = [line for line in old_path.read_text('utf-8-sig').splitlines()
                            if line.split('=', 1)[0].rsplit('/', 1)[-1] not in STORY]
                old_path.write_text('\n'.join(retained) + '\n', 'utf-8')
        update_values(runtime / f'{locale}.SC2Data/LocalizedData/GameStrings.txt', values)
        object_values = {}
        for ident, (name, _) in terms.items():
            object_values['Button/Name/' + ident] = name
            object_values['Button/EditorPrefix/' + ident] = 'Stukov Heart'
        for face, _ in ACTIVE:
            object_values['Button/Name/' + hero_face(face)] = terms[face][0]
            object_values['Button/EditorPrefix/' + hero_face(face)] = 'Stukov Heart Hero'
        object_values['Unit/Name/APRogueSHRallyCaster'] = values['Unit/Name/APRogueSHRallyCaster']
        object_values['Unit/EditorPrefix/APRogueSHRallyCaster'] = 'Stukov Heart Internal'
        update_values(runtime / f'{locale}.SC2Data/LocalizedData/ObjectStrings.txt', object_values)
    report = {
        'status': 'source fixed',
        'purchased_active_commands': len(ACTIVE),
        'passive_commands': len(passives),
        'submenus': PAGES,
        'sticky': True,
        'passive_gates': {ident: {'requirement': req, 'upgrade': upgrade, 'bit': row['bit'], 'required_level': row['required_level']}
                          for ident, (req, upgrade, row) in passive_meta.items()},
        'mechanics_policy': 'Hero story commands removed. Combat costs, upgrades, effects and purchase bits remain unchanged. Emitter uses explicit commands with Smart disabled.',
        'boss_consumables': 'Apocalisk and Aleksander remain support consumables 2701 and 2702.',
        'validation_boundary': 'Native XML source fix only; Editor and game verification remain pending.',
    }
    (runtime / 'hero-panel-evidence.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    return report


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('feature', type=Path)
    print(json.dumps(build_hero_panels(parser.parse_args().feature), ensure_ascii=False, indent=2))
