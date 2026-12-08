"""Candidate-only bridge through the existing ?SlayStukov command.

Apply after infrastructure_v8.apply. This adds explicit native permissions;
it does not rewrite command cards, costs, timing, ownership or physical Use.
"""
from pathlib import Path
import ast
import hashlib
import json
import re
from lxml import etree as E

R = Path(r'C:/Program Files (x86)/StarCraft II')
FORMAL = R / 'Slay the StarCraft v1.3.0/Payload'
HERE = Path(__file__).resolve().parent
SOURCES = (
    ('SICommandCenter', 1), ('SIRefinery', 3), ('SIBarracks', 4),
    ('SIEngineeringBay', 5), ('SIMissileTurret', 6), ('SIInfestedBunker', 7),
    ('SIFactory', 11), ('SIStarport', 12), ('SIArmory', 14),
    ('SICivilianStructure', 15), ('InfestedFusionCore', 16),
    ('SIRefinery', 19), ('NydusNetworkStukov', 20), ('ScourgeNest', 21),
    ('InfestedPerditionTurret', 22), ('SITechLab', None),
)
PY_BEGIN = '# BEGIN STUKOV CONSTRUCTION BRIDGE V8'
PY_END = '# END STUKOV CONSTRUCTION BRIDGE V8'
GAL_BEGIN = '// BEGIN STUKOV CONSTRUCTION BRIDGE V8'
GAL_END = '// END STUKOV CONSTRUCTION BRIDGE V8'


def load(path):
    return json.loads(Path(path).read_text('utf-8-sig'))


def _replace_block(text, begin, end, block, anchor):
    if begin in text:
        return re.sub(re.escape(begin) + r'.*?' + re.escape(end), lambda _: block,
                      text, count=1, flags=re.S)
    assert text.count(anchor) == 1, 'Missing or ambiguous insertion anchor ' + anchor
    return text.replace(anchor, block + '\n\n' + anchor, 1)


def _rows(payload):
    module = payload / 'slay_stukov_heart'
    data = load(module / 'products.json')
    rows = data['items']
    bysource = {r['source_unit']: n for n, r in rows.items()
                if r['kind'] in ('unit', 'worker', 'building', 'defense', 'mercenary')}
    # The reviewed fixed point is a prerequisite, not an optional default.
    assert 'Infested Bunker' in rows[bysource['SIBarracks']]['auto_unlock_from']
    assert bysource['InfestedFusionCore'] in rows[bysource['SIFactory']]['auto_unlock_from']
    abilities = {}
    for path in (R / 'Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData/AbilData.xml',
                 module / 'integration/ProductAbilData.xml'):
        for node in E.parse(str(path)).getroot():
            if node.get('id'):
                abilities[node.get('id')] = node
    worker = abilities['AP_SH_InfestedBuildSCV']
    result = []
    for source, slot in SOURCES:
        name = bysource[source]
        row = rows[name]
        forms = [x['native_id'] for x in data['unit_coverage']
                 if x.get('product') == name and x['disposition'] in ('product', 'linked_form')]
        commands = []
        if slot is not None:
            info = next(x for x in worker.findall('InfoArray') if x.get('index') == 'Build' + str(slot))
            forms.append(info.get('Unit'))
            commands.append(('AP_SH_InfestedBuildSCV', slot - 1))
        else:
            forms.extend(('AP_SITechLab', 'AP_SIFactoryTechLab', 'AP_SIStarportTechLab'))
            for aid, ability in abilities.items():
                if not str(ability.tag).startswith('CAbilBuild'):
                    continue
                for info in ability.findall('InfoArray'):
                    if info.get('Unit') in forms:
                        index = info.get('index', 'Build1')
                        assert index.startswith('Build')
                        commands.append((aid, int(index[5:]) - 1))
            assert len(set(commands)) == 6, commands
            assert len(set(forms)) == 7, forms
        result.append(dict(source=source, slot=slot, product=name,
                           upgrade='AP_SH_ProductUnlock_' + source,
                           products=list(dict.fromkeys([name, *row.get('auto_unlock_from', ())])),
                           units=sorted(set(forms)), commands=sorted(set(commands))))
    return data, result


def _python_block():
    sources = tuple(s for s, _ in SOURCES)
    return PY_BEGIN + '\n' + 'CONSTRUCTION_SOURCES = ' + repr(sources) + '''


def construction_flags_from_levels(values):
    """The same owned-product fixed point as native ProductUnlock counters."""
    order = catalog()['protocol_order']
    if len(values) != len(order):
        raise ValueError('Construction ownership vector length differs from products')
    levels = dict(zip(order, values))
    rows = specs()
    names = {r['source_unit']: n for n, r in rows.items()
             if r['kind'] in ('unit', 'worker', 'building', 'defense', 'mercenary')}
    return ''.join(str(int(any(levels.get(n, 0) > 0
                    for n in (names[source], *rows[names[source]].get('auto_unlock_from', ())))))
                   for source in CONSTRUCTION_SOURCES)


def construction_flags(s, ctx):
    from slay_run_options import disabled_items
    return construction_flags_from_levels(product_levels(
        s._logic_owned_item_counts(ctx), disabled=disabled_items(s, ctx),
        config=getattr(ctx, 'slay_config', {})))


def construction_packet(s, ctx):
    # Commander selection is independent of disabling its starting relic.
    return str(int(commander_selected(getattr(ctx, 'slay_config', {})))) + construction_flags(s, ctx)
''' + PY_END


def _native_block(rows):
    lines = [GAL_BEGIN,
             'bool APRG_StukovConstructionPacketValid(string packet) {',
             '    int i;', '    string digit;',
             '    if (StringLength(packet) != 17) { return false; }',
             '    i = 1;', '    while (i <= 17) {',
             '        digit = StringSub(packet, i, i);',
             '        if (digit != "0" && digit != "1") { return false; }',
             '        i = i + 1;', '    }',
             '    if (StringSub(packet, 1, 1) == "0" && StringSub(packet, 2, 17) != "0000000000000000") { return false; }',
             '    if (StringSub(packet, 3, 3) != StringSub(packet, 13, 13)) { return false; }',
             '    return true;', '}',
             'void APRG_StukovConstructionSetLevel(int player, string upgrade, int level) {',
             '    TechTreeUpgradeAddLevel(player, upgrade, level - TechTreeUpgradeCount(player, upgrade, c_techCountCompleteOnly));',
             '}',
             'void APRG_StukovApplyConstruction(int player, bool active, string flags) {',
             '    bool allow;',
             '    APRG_StukovConstructionSetLevel(player, "AP_SH_ProductsEnabled", BoolToInt(active));',
             '    APRG_StukovConstructionSetLevel(player, "AP_SH_ProductProductionRedirect", BoolToInt(active));']
    seen_upgrades = set()
    for i, row in enumerate(rows, 1):
        lines.append('    allow = StringSub(flags, ' + str(i) + ', ' + str(i) + ') == "1";')
        if row['upgrade'] not in seen_upgrades:
            lines.append('    APRG_StukovConstructionSetLevel(player, "' + row['upgrade'] + '", BoolToInt(allow));')
            seen_upgrades.add(row['upgrade'])
        for unit in row['units']:
            statement = 'TechTreeUnitAllow(player, "' + unit + '", allow);'
            # Canonical AP lab permissions have their own AP writer. A
            # nonselected commander packet only clears this bridge's private
            # forms, and must not overwrite that writer's current decision.
            if unit.startswith('AP_SH_'):
                lines.append('    ' + statement)
            else:
                lines.append('    if (active) { ' + statement + ' }')
        for aid, command in row['commands']:
            statement = 'TechTreeAbilityAllow(player, AbilityCommand("' + aid + '", ' + str(command) + '), allow);'
            lines.append('    ' + statement if aid.startswith('AP_SH_') else '    if (active) { ' + statement + ' }')
    lines.extend([
        '    allow = APRG_HasProgression(APRG_PROGRESSION_ZERG_CONTRACTS);',
        '    TechTreeUnitAllow(player, "AP_ZergMercenaryCompound", allow);',
        '    TechTreeAbilityAllow(player, AbilityCommand("APRogueBuildMercenaryContracts", 1), allow);',
        '}', GAL_END])
    return '\n'.join(lines)


def apply(payload, allow_formal=False):
    payload = Path(payload).resolve()
    assert allow_formal or payload != FORMAL.resolve(), 'Use an isolated candidate'
    data, rows = _rows(payload)
    paths = [payload / 'slay_stukov_heart_products.py', payload / 'slay_stukov.py', payload / 'APRogueStukov.galaxy']
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    product = paths[0].read_text('utf-8-sig')
    product = _replace_block(product, PY_BEGIN, PY_END, _python_block(), 'def related_product_names(s, unit):')
    old_return = "    return '?SlayStukov ' + ' '.join(str(b[k]) for k in ('enabled', 'terran', 'zerg', 'infested'))"
    new_return = old_return + " + ' ' + __import__('slay_stukov_heart_products').construction_packet(s, c)"
    command = paths[1].read_text('utf-8-sig')
    if new_return not in command:
        assert command.count(old_return) == 1
        command = command.replace(old_return, new_return, 1)
    native = paths[2].read_text('utf-8-sig')
    native = _replace_block(native, GAL_BEGIN, GAL_END, _native_block(rows),
                            'bool APRG_Stukov_Func(bool testConds, bool runActions) {')
    callback = native.index('bool APRG_Stukov_Func(')
    prefix, body = native[:callback], native[callback:]
    if '    string constructionPacket;' not in body:
        body = body.replace('    string message;\n', '    string message;\n    string constructionPacket;\n', 1)
    old_guard = '    if (enabled != 1 || terran < 0 || terran > 512 || zerg < 0 || zerg > 512 || infested < 0 || infested > 11) { return true; }'
    bridge = '''    // Optional extension: legacy four-integer packets keep their old behavior.
    constructionPacket = StringWord(message, 6);
    if (constructionPacket != "") {
        if (StringWord(message, 7) != "" || !APRG_StukovConstructionPacketValid(constructionPacket)) { return true; }
        if (IntToString(enabled) != StringWord(message, 2) || IntToString(terran) != StringWord(message, 3) || IntToString(zerg) != StringWord(message, 4) || IntToString(infested) != StringWord(message, 5)) { return true; }
        if ((enabled != 0 && enabled != 1) || terran < 0 || terran > 512 || zerg < 0 || zerg > 512 || infested < 0 || infested > 11) { return true; }
        player = PlayerGroupNextPlayer(lib5BD4895D_gv_aP_Core_affectedPlayers, -1);
        while (player >= 0) {
            APRG_StukovApplyConstruction(player, StringSub(constructionPacket, 1, 1) == "1", StringSub(constructionPacket, 2, 17));
            player = PlayerGroupNextPlayer(lib5BD4895D_gv_aP_Core_affectedPlayers, player);
        }
    }
'''
    if '    constructionPacket = StringWord(message, 6);' not in body:
        assert body.count(old_guard) == 1
        body = body.replace(old_guard, bridge + old_guard, 1)
    native = prefix + body
    for text in (product, command):
        ast.parse(text)
    for path, text in zip(paths, (product, command, native)):
        path.write_text(text, 'utf-8')
    evidence = dict(status='source fixed', operation='Explicit construction permissions through existing Stukov configuration command',
                    prerequisites='infrastructure_v8 fixed point already applied', flags=rows,
                    before=before, after={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
                    game_launched=False, editor_accepted=False, packaged_runtime_passed=False,
                    root_cause_claimed=False)
    out = payload / 'slay_stukov_heart/integration/construction-bridge-v8-evidence.json'
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    return evidence


if __name__ == '__main__':
    import sys
    print(json.dumps(apply(Path(sys.argv[1])), ensure_ascii=False, indent=2))
