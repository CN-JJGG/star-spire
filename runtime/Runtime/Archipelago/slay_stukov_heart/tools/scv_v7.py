"""V7 SCV recipe. Explicit inputs only; never starts SC2 or an API client.

apply(payload, player_mod, trigger_mod=None) patches a staged Payload. When a
staged trigger_mod is supplied it also materializes the existing native product
adapter onto explicit staged mod roots. Formal locations require allow_formal.
"""
from pathlib import Path
from copy import deepcopy
import hashlib
import importlib.util
import json
import re
from lxml import etree as E

INSTALL = Path(r'C:/Program Files (x86)/StarCraft II')
FORMAL_PAYLOAD = INSTALL / 'Slay the StarCraft v1.3.0/Payload'
FORMAL_MODS = INSTALL / 'Mods'
WORKER = 'AP_SISCV'
BUILD = 'AP_SH_InfestedBuildSCV'


def tree(path):
    return E.parse(str(path))


def rows(path):
    return {n.get('id'): n for n in tree(path).getroot()
            if isinstance(n.tag, str) and n.get('id')}


def write(path, document):
    E.indent(document, space='    ')
    data = E.tostring(document, encoding='utf-8', xml_declaration=True)
    if path.read_bytes() != data:
        path.write_bytes(data)


def guard(path, allow_formal):
    path = Path(path).resolve()
    if not allow_formal and (path == FORMAL_PAYLOAD.resolve() or
                             path.is_relative_to(FORMAL_MODS.resolve())):
        raise ValueError('Use explicit isolated candidate paths: ' + str(path))
    return path


def registered_paths(mod):
    """The same explicit standard-file/include registration as the installer.

    This enumerates raw registered providers; it does not emulate the engine's
    catalog merge or claim to prove runtime effective values.
    """
    base = Path(mod) / 'Base.SC2Data'
    standard = {'AbilData', 'ActorData', 'BehaviorData', 'ButtonData',
                'EffectData', 'FootprintData', 'ModelData', 'MoverData',
                'RaceData', 'RequirementData', 'RequirementNodeData',
                'SoundData', 'TurretData', 'UnitData', 'UpgradeData',
                'ValidatorData', 'WeaponData'}
    paths = [p for p in sorted((base / 'GameData').glob('*.xml'))
             if p.stem in standard]
    index = tree(base / 'GameData.xml').getroot()
    paths += [base / n.get('path').replace('\\', '/') for n in index
              if n.tag == 'Catalog' and n.get('path')]
    return list(dict.fromkeys(paths))


def providers(mods, unit=WORKER):
    found = []
    for mod in mods:
        for ordinal, path in enumerate(registered_paths(mod)):
            if not path.is_file():
                continue
            for node in tree(path).getroot():
                if node.tag == 'CUnit' and node.get('id') == unit:
                    found.append({'mod': str(mod), 'registered_order': ordinal,
                                  'path': str(path), 'parent': node.get('parent'),
                                  'raw': E.tostring(node, encoding='unicode')})
    return found


def apply(payload, player_mod, trigger_mod=None, allow_formal=False):
    payload = guard(payload, allow_formal)
    module = payload / 'slay_stukov_heart'
    integration = module / 'integration'
    player_mod = Path(player_mod).resolve()
    unit_path = integration / 'ProductUnitData.xml'
    abil_path = integration / 'ProductAbilData.xml'
    req_path = integration / 'ProductRequirementData.xml'
    unit_tree, abil_tree, req_tree = map(tree, (unit_path, abil_path, req_path))
    unit = next(n for n in unit_tree.getroot() if n.get('id') == WORKER)
    build = next(n for n in abil_tree.getroot() if n.get('id') == BUILD)
    evidence_path = integration / 'scv-v7-evidence.json'
    prior_evidence = json.loads(evidence_path.read_text('utf-8-sig')) if evidence_path.is_file() else {}
    before = prior_evidence.get('before', E.tostring(unit, encoding='unicode'))
    cards = unit.findall('CardLayouts')
    assert [(c.get('index'), c.get('CardId', '')) for c in cards] == [
        ('0', ''), ('1', 'TBl1'), ('2', 'TBl2'), ('3', 'V6WC')], 'Expected V6 worker recipe'
    default, basic, advanced, more = cards
    for face, card_id, column in [('TerranBuild', 'TBl1', '0'),
                                  ('TerranBuildAdvanced', 'TBl2', '1')]:
        button = next(n for n in default.findall('LayoutButtons') if n.get('Face') == face)
        # Navigation is always present. Individual commands own their existing
        # Show/Use gates, exactly as native AP construction submenus do.
        button.set('Type', 'Submenu')
        button.set('SubmenuCardId', card_id)
        button.set('Row', '2'); button.set('Column', column)
        button.set('Requirements', '')
        button.set('SubmenuAbilState', '')
        button.set('SubmenuFullSubCmdValidation', '0')
    # Restore the native AP order: civilian compound next to refinery, automatic
    # refinery in the fourth slot. No ability, worker identity or cost is copied.
    next(n for n in basic if n.get('AbilCmd') == BUILD + ',Build15').set('Column', '2')
    next(n for n in basic if n.get('AbilCmd') == BUILD + ',Build19').set('Column', '3')

    # Preserve V6 explicit clearing fields on rebound inherited rows. The XSD
    # defines CAbilCommand as xs:string, so AbilCmd="" is legal clearing data.
    for i, row in enumerate(advanced.findall('LayoutButtons')):
        row.set('index', str(i))
    for card in (basic, advanced, more):
        exits = [n for n in card if n.get('Type') == 'CancelSubmenu']
        assert len(exits) == 1
        exits[0].set('Row', '2'); exits[0].set('Column', '4')

    for path, document in [(unit_path, unit_tree), (abil_path, abil_tree), (req_path, req_tree)]:
        write(path, document)
    tools = module / 'tools'
    tools.mkdir(exist_ok=True)
    destination = tools / 'scv_v7.py'
    if destination.resolve() != Path(__file__).resolve():
        destination.write_bytes(Path(__file__).read_bytes())
    generator = tools / 'build_products_native.py'
    if generator.is_file():
        text = generator.read_text('utf-8-sig')
        hook = ('    from scv_v7 import apply as apply_scv_v7\n'
                '    apply_scv_v7(HERE.parent, PLAYER.parents[1], allow_formal=True)\n')
        if hook not in text:
            anchor = '    apply_production_v6(HERE, allow_formal=True)\n'
            assert text.count(anchor) == 1
            generator.write_text(text.replace(anchor, anchor + hook, 1), 'utf-8')
    evidence = {'status': 'source fixed', 'worker': WORKER,
                'navigation_gate_removed': 'AP_SH_ProductsEnabledRequirement',
                'preserved_navigation': ['', 'TBl1', 'TBl2', 'V6WC'],
                'ghost_academy': 'No donor prototype; empty suppressed Build10 retained',
                'before': before,
                'after': E.tostring(unit, encoding='unicode'),
                'runtime_state_inferred_not_measured': 'ProductsEnabled=0 reproduces screenshot visibility',
                'editor_accepted': False, 'packaged_runtime_passed': False}
    (integration / 'scv-v7-evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    if trigger_mod is not None:
        trigger_mod = guard(trigger_mod, allow_formal)
        guard(player_mod, allow_formal)
        spec = importlib.util.spec_from_file_location('_scv_v7_products', payload / 'slay_stukov_heart_products.py')
        adapter = importlib.util.module_from_spec(spec); spec.loader.exec_module(adapter)
        adapter.install_native(trigger_mod, player_mod)
    return evidence


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--payload', required=True)
    parser.add_argument('--player-mod', required=True)
    parser.add_argument('--trigger-mod')
    args = parser.parse_args()
    result = apply(args.payload, args.player_mod, args.trigger_mod)
    print(json.dumps({k: v for k, v in result.items() if k not in ('before', 'after')}, ensure_ascii=False, indent=2))
