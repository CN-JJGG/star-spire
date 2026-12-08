"""V7 native production tooltip repair recipe; never launch SC2 or its API.

Apply after production_v6 to an isolated Payload or slay_stukov_heart folder.
Prices, output batches, stock charges and elapsed training times are preserved.
"""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
from lxml import etree as E

R = Path(r'C:/Program Files (x86)/StarCraft II')
P = R / 'Slay the StarCraft v1.3.0/Payload'
FORMAL = P / 'slay_stukov_heart'
PLAYER = R / 'Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData'
ROLES = ('Barracks', 'Factory', 'Starport')
LAB_TOOLTIP = 'RequirementNode/Tooltip/AP_SH_V7_OwnProducerTechLab'
PAID_PRODUCERS = (
    'AP_SH_InfestedBarracksTrain', 'AP_SH_InfestedFactoryTrain',
    'AP_SH_InfestedStarportTrain', 'AP_SH_ProductLegacyBarracksTrain',
    'AP_SH_ProductLegacyFactoryTrain', 'AP_SH_ProductLegacyStarportTrain',
    'AP_SH_ProductBarracksTrain', 'AP_SH_ProductFactoryTrain',
    'AP_SH_ProductCivilianTrain', 'AP_SIBarracksTrain',
    'AP_SIFactoryTrain', 'AP_SIStarportTrain', 'AP_SH_InfestedCommandTrain',
)


def parse(path): return E.parse(str(path))
def objects(path): return {n.get('id'): n for n in parse(path).getroot() if isinstance(n.tag, str) and n.get('id')}
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def node_data(node):
    return {'tag': node.tag, 'attributes': dict(node.attrib), 'children': [node_data(n) for n in node if isinstance(n.tag, str)]}
def slot(value):
    return str(int(value[5:]) - 1) if value.startswith(('Train', 'Build')) and value[5:].isdigit() else value
def field(node, name, default=None):
    child = node.find(name)
    return node.get(name, child.get('value', default) if child is not None else default)
def put(path, tree):
    E.indent(tree, space='    ')
    Path(path).write_bytes(E.tostring(tree, encoding='utf-8', xml_declaration=True))
def scalar(node, name, value, index=None):
    existing = next((n for n in node.findall(name) if n.get('index') == index), None)
    if existing is None: existing = E.SubElement(node, name, **({'index': index} if index is not None else {}))
    existing.set('value', str(value))
    return existing


def overlay(base, patch):
    """Bounded catalog field overlay; arrays used here have stable indices."""
    result = deepcopy(base); result.attrib.update(patch.attrib)
    for child in patch:
        if not isinstance(child.tag, str): continue
        siblings = [n for n in result if n.tag == child.tag]
        index = child.get('index')
        if index is not None:
            previous = next((n for n in siblings if slot(n.get('index', '')) == slot(index)), None)
        elif child.tag in ('AbilArray', 'TechAliasArray', 'BehaviorArray', 'OperandArray', 'Unit'):
            previous = next((n for n in siblings if dict(n.attrib) == dict(child.attrib)), None)
        else: previous = next(iter(siblings), None)
        if previous is None: result.append(deepcopy(child))
        else:
            position = list(result).index(previous)
            result.remove(previous); result.insert(position, overlay(previous, child))
    return result


def load_merged(paths):
    result = {}
    for path in paths:
        for uid, node in objects(path).items():
            result[uid] = overlay(result[uid], node) if uid in result else deepcopy(node)
    return result


def role_for(aid):
    for role in ROLES:
        if aid in ('AP_SI' + role + 'Train', 'AP_SH_Infested' + role + 'Train',
                   'AP_SH_ProductLegacy' + role + 'Train', 'AP_SH_Product' + role + 'Train'):
            return role
    return None


def closure(uid, table):
    result = set()
    def visit(link):
        if not link or link.isdigit() or link in result: return
        assert link in table, 'Unresolved requirement node ' + link
        result.add(link)
        for operand in table[link].findall('OperandArray'): visit(operand.get('value'))
    visit(uid)
    return result


def apply(payload_or_module, allow_formal=False):
    supplied = Path(payload_or_module).resolve()
    module = supplied / 'slay_stukov_heart' if (supplied / 'slay_stukov_heart').is_dir() else supplied
    assert allow_formal or module != FORMAL.resolve(), 'Use an isolated candidate'
    integration = module / 'integration'
    previous_report = integration / 'production-v7-evidence.json'
    prior = json.loads(previous_report.read_text('utf-8')) if previous_report.is_file() else {}
    native = module / 'native/Base.SC2Data/GameData'
    if not native.is_dir(): native = FORMAL / 'native/Base.SC2Data/GameData'
    paths = {name: integration / ('Product' + name + 'Data.xml') for name in ('Abil', 'Button', 'Unit', 'Requirement')}
    trees = {name: parse(path) for name, path in paths.items()}
    local = {name: {n.get('id'): n for n in tree.getroot() if n.get('id')} for name, tree in trees.items()}
    before = {name: sha(path) for name, path in paths.items()}
    abilities = load_merged([PLAYER / 'AbilData.xml', native / 'AP_SH_AbilData.xml', paths['Abil']])
    units = load_merged([PLAYER / 'UnitData.xml', native / 'AP_SH_UnitData.xml', paths['Unit']])

    def patch(family, uid):
        if uid not in local[family]:
            source = abilities[uid] if family == 'Abil' else None
            node = deepcopy(source) if source is not None else E.Element('C' + family, id=uid)
            trees[family].getroot().append(node); local[family][uid] = node
        return local[family][uid]

    node_paths = sorted((R / 'StarCraftIIAgent/DataEditorXML').glob('* Requirement Nodes.txt'))
    node_paths += [PLAYER / 'RequirementNodeData.xml', native / 'AP_SH_RequirementNodeData.xml',
                   R / 'Mods/ArchipelagoTriggers.SC2Mod/Base.SC2Data/GameData/HTXLMercRequirementNodeData.xml', paths['Requirement']]
    req_table = load_merged(node_paths)
    original_table = deepcopy(req_table)
    own = {role: 'AP_SH_V6_Own' + role + 'TechLab' for role in ROLES}
    aliases = {}
    def unit_aliases(uid, seen=None):
        seen = set() if seen is None else seen
        assert uid in units and uid not in seen, 'Missing/cyclic lab ' + uid
        seen.add(uid); node = units[uid]
        values = unit_aliases(node.get('parent'), seen) if node.get('parent') in units else set()
        return values | {n.get('value') for n in node.findall('TechAliasArray')}
    for role, uid in own.items():
        node = local['Requirement'][uid]
        assert node.tag == 'CRequirementOr'
        scalar(node, 'Tooltip', LAB_TOOLTIP)
        req_table[uid] = node
        for operand in node.findall('OperandArray'):
            leaf = req_table[operand.get('value')]
            count = leaf.find('Count')
            assert leaf.tag == 'CRequirementCountUnit' and count.get('State') == 'CompleteOnlyAtUnit'
            lab = count.get('Link'); aliases[lab] = sorted(unit_aliases(lab))
            assert 'Alias_TechLab' in aliases[lab], 'Cannot replace generic lab predicate without alias proof: ' + lab

    def add_req(node):
        uid = node.get('id')
        previous = local['Requirement'].get(uid)
        if previous is not None: trees['Requirement'].getroot().remove(previous)
        trees['Requirement'].getroot().append(node); local['Requirement'][uid] = node; req_table[uid] = node
        return uid

    rewrite_cache = {}
    replaced_generic = set()
    def rewrite(uid, role):
        if not uid or uid.isdigit() or uid == own[role]: return uid
        identity = (uid, role)
        if identity in rewrite_cache: return rewrite_cache[identity]
        node = req_table[uid]
        count = node.find('Count')
        if node.tag == 'CRequirementCountUnit' and count is not None and count.get('State') == 'CompleteOnlyAtUnit' and 'TechLab' in count.get('Link', ''):
            replaced_generic.add(uid); rewrite_cache[identity] = own[role]; return own[role]
        operands = [n.get('value') for n in node.findall('OperandArray')]
        if not operands: rewrite_cache[identity] = uid; return uid
        revised = [rewrite(value, role) for value in operands]
        if node.tag in ('CRequirementAnd', 'CRequirementOr'):
            flattened = []
            for value in revised:
                nested = req_table.get(value)
                tooltip = nested.find('Tooltip') if nested is not None else None
                if nested is not None and nested.tag == node.tag and (tooltip is None or not tooltip.get('value')):
                    flattened.extend(n.get('value') for n in nested.findall('OperandArray'))
                else: flattened.append(value)
            revised = list(dict.fromkeys(flattened))
        if revised == operands: rewrite_cache[identity] = uid; return uid
        if len(revised) == 1 and node.tag in ('CRequirementAnd', 'CRequirementOr'):
            result = revised[0]
        else:
            digest = hashlib.sha256((node.tag + role + '|'.join(revised)).encode()).hexdigest()[:16]
            result = 'AP_SH_V7_' + role + '_' + digest
            clone = deepcopy(node); clone.set('id', result)
            for operand in list(clone.findall('OperandArray')): clone.remove(operand)
            for i, value in enumerate(revised): E.SubElement(clone, 'OperandArray', index=str(i), value=value)
            add_req(clone)
        rewrite_cache[identity] = result
        return result

    gate_changes = []
    def rewrite_requirement(req_id, role, source):
        if not role or req_id not in local['Requirement']: return
        node = local['Requirement'][req_id]
        use = node.find("NodeArray[@index='Use']")
        if use is None or not use.get('Link'): return
        old = use.get('Link'); new = rewrite(old, role)
        if old == new: return
        use.set('Link', new)
        gate_changes.append({'source': source, 'requirement': req_id, 'role': role, 'previous_use': old, 'use': new})

    for aid, ability in list(local['Abil'].items()):
        for info in ability.findall('InfoArray'):
            button = info.find('Button')
            if button is not None: rewrite_requirement(button.get('Requirements'), role_for(aid), aid + ',' + info.get('index', '0'))
    for uid, unit in local['Unit'].items():
        for row in unit.findall('CardLayouts/LayoutButtons'):
            command = row.get('AbilCmd', '')
            if ',' in command: rewrite_requirement(row.get('Requirements'), role_for(command.split(',')[0]), uid + ':' + command)

    # Find the true hatch order through the actual cocoon card. Do not turn
    # replenishment TimeUse into train Time, or charge the free hatch twice.
    time_overrides = {}; routes = []; touched_buttons = set(); touched_units = set()
    def all_info(ability, index):
        return next((n for n in ability.findall('InfoArray') if slot(n.get('index', '0')) == slot(index)), None)
    def resolve_time(egg):
        node = units[egg]
        cards = node.findall('CardLayouts/LayoutButtons')
        candidates = []
        for row in cards:
            command = row.get('AbilCmd', '')
            if ',' not in command: continue
            aid, index = command.split(',', 1)
            ability = abilities.get(aid)
            if ability is None or ability.tag != 'CAbilTrain': continue
            info = all_info(ability, index)
            if info is not None and float(field(info, 'Time', '0')) > 0:
                candidates.append((command, field(info, 'Time'), info))
        # Some established AP eggs issue their hatch through Create effects
        # and expose no hatch button. Their one attached timed Train ability
        # is still the real native order used for completion.
        if not candidates:
            for entry in node.findall('AbilArray'):
                aid = entry.get('Link'); ability = abilities.get(aid)
                if ability is None or ability.tag != 'CAbilTrain': continue
                for info in ability.findall('InfoArray'):
                    if float(field(info, 'Time', '0')) > 0:
                        candidates.append((aid + ',' + info.get('index', '0'), field(info, 'Time'), info))
        assert len(candidates) == 1, 'Ambiguous/missing timed hatch for ' + egg
        return candidates[0]
    def effective_cost(uid):
        node = units[uid]
        result = effective_cost(node.get('parent')) if node.get('parent') in units else {'Minerals': 0, 'Vespene': 0, 'Food': '0'}
        result = dict(result)
        for cost in node.findall('CostResource'): result[cost.get('index')] = int(cost.get('value'))
        result['Food'] = field(node, 'Food', result['Food'])
        return result
    for aid in PAID_PRODUCERS:
        if aid not in abilities: continue
        effective = abilities[aid]
        assert effective.tag == 'CAbilTrain'
        ability = patch('Abil', aid)
        # Explicit false pins the native unit-price path without adding any
        # Resource surcharge and leaves the separate free hatch unchanged.
        scalar(ability, 'Flags', 0, 'IgnoreUnitCost')
        for info in effective.findall('InfoArray'):
            targets = [n.get('value') for n in info.findall('Unit') if n.get('value') and n.get('removed') != '1']
            if not targets: continue
            pin = next((n for n in ability.findall('InfoArray') if slot(n.get('index', '0')) == slot(info.get('index', '0'))), None)
            if pin is None: pin = E.SubElement(ability, 'InfoArray', index=info.get('index', '0'))
            for resource in ('Minerals', 'Vespene'): scalar(pin, 'Display', 1, resource)
            button = info.find('Button'); face = button.get('DefaultButtonFace') if button is not None else None
            assert face, 'No native face for ' + aid + ',' + info.get('index', '0')
            btn = patch('Button', face); touched_buttons.add(face)
            for flag in ('ShowResources', 'ShowSupply', 'ShowTime', 'ShowCooldown'): scalar(btn, 'TooltipFlags', 1, flag)
            time = None
            if len(targets) == 1 and 'Cocoon' in targets[0]:
                command, seconds, hatch_info = resolve_time(targets[0])
                override = btn.find('TooltipTimeOverrideAbilCmd')
                if override is None: override = E.SubElement(btn, 'TooltipTimeOverrideAbilCmd')
                override.set('AbilCmd', command)
                previous = time_overrides.setdefault(face, command)
                assert previous == command, 'Shared button would report two different hatch times: ' + face
                time = {'command': command, 'seconds': seconds}
            costs = {uid: effective_cost(uid) for uid in targets}
            for target in targets:
                scalar(patch('Unit', target), 'FlagArray', 1, 'ShowResources'); touched_units.add(target)
            routes.append({'ability': aid, 'slot': info.get('index', '0'), 'face': face, 'targets': targets,
                           'prices': costs, 'outer_time': field(info, 'Time', '0'),
                           'charge': node_data(info.find('Charge')) if info.find('Charge') is not None else None,
                           'resource_surcharge': [dict(n.attrib) for n in info.findall('Resource')], 'native_time_override': time})

    live_nodes = set()
    for node in trees['Requirement'].getroot():
        if node.tag != 'CRequirement': continue
        for root in node.findall('NodeArray'): live_nodes.update(closure(root.get('Link'), req_table))
    for node in list(trees['Requirement'].getroot()):
        if node.get('id', '').startswith('AP_SH_V7_') and node.get('id') not in live_nodes:
            trees['Requirement'].getroot().remove(node)
    for locale, text in [('enUS', 'Completed Infested Tech Lab attached to this structure'), ('zhCN', '当前建筑附加已完成的被感染科技实验室')]:
        for filename in ('GameStrings.txt', 'ObjectStrings.txt'):
            path = integration / (locale + '.SC2Data/LocalizedData') / filename
            rows = dict(line.split('=', 1) for line in path.read_text('utf-8-sig').splitlines() if '=' in line)
            rows = {key: value for key, value in rows.items() if not key.startswith(
                ('RequirementNode/Name/AP_SH_V7_', 'RequirementNode/EditorPrefix/AP_SH_V7_'))}
            rows[LAB_TOOLTIP] = text
            for node in trees['Requirement'].getroot():
                if node.get('id', '').startswith('AP_SH_V7_'):
                    rows['RequirementNode/Name/' + node.get('id')] = 'Infested technology' if locale == 'enUS' else '感染科技'
                    rows['RequirementNode/EditorPrefix/' + node.get('id')] = '[AP SH]'
            path.write_text(''.join(k + '=' + v + '\n' for k, v in rows.items()), 'utf-8')
    for family, path in paths.items(): put(path, trees[family])

    stable_gates = {row['source']: row for row in prior.get('gate_changes', [])}
    for row in gate_changes:
        if row['source'] in stable_gates: row['previous_use'] = stable_gates[row['source']]['previous_use']
        stable_gates[row['source']] = row
    replaced_generic.update(prior.get('replaced_generic_lab_nodes', []))
    evidence = {'status': 'source fixed', 'gate_changes': list(stable_gates.values()), 'replaced_generic_lab_nodes': sorted(replaced_generic),
                'own_lab_tooltip': LAB_TOOLTIP, 'lab_alias_proof': aliases, 'paid_production_routes': routes,
                'native_time_overrides': time_overrides, 'buttons': sorted(touched_buttons), 'units': sorted(touched_units),
                'policy': 'Preserve all prices, Resource surcharges, elapsed Time, charges and output batches. Show native price/supply and read true hatch Time via native CButton override.',
                'resource_display_root_cause': 'Explicit native display flags pin intended resource rendering; source prices already existed. No game UI claim without runtime verification.',
                'requirement_precedent': 'Liberty Campaign Requirement Nodes.txt: OrUnitStarportTechLabCompleteOnlyAtUnitUnitStarportTechReactorCompleteOnlyAtUnit uses aggregate Tooltip.',
                'time_precedent': 'CM_Core_Base.SC2Mod ButtonData.xml: SISiegeTank/SIInfestedMarine/SIBanshee use TooltipTimeOverrideAbilCmd.',
                'editor_accepted': False, 'packaged_runtime_passed': False, 'game_api_used': False}
    report = integration / 'production-v7-evidence.json'
    # Stable source evidence supports repeatable candidate comparison.
    report.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    tools = module / 'tools'; tools.mkdir(exist_ok=True)
    if (tools / 'production_v7.py').resolve() != Path(__file__).resolve(): (tools / 'production_v7.py').write_bytes(Path(__file__).read_bytes())
    generator = tools / 'build_products_native.py'
    if generator.is_file():
        source = generator.read_text('utf-8-sig')
        hook = '    from production_v7 import apply as apply_production_v7\n    apply_production_v7(HERE, allow_formal=True)\n'
        anchor = '    apply_production_v6(HERE, allow_formal=True)\n'
        if hook not in source:
            assert anchor in source, 'V7 generator hook requires V6 first'
            generator.write_text(source.replace(anchor, anchor + hook, 1), 'utf-8')
    return evidence


if __name__ == '__main__':
    import sys
    result = apply(sys.argv[1])
    print(json.dumps({'status': result['status'], 'routes': len(result['paid_production_routes']),
                      'native_time_overrides': len(result['native_time_overrides']), 'gate_changes': len(result['gate_changes'])}, ensure_ascii=False))
