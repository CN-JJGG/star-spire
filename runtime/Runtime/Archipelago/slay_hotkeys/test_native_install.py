"""Bounded native-provider install and real Stukov-card checks, without a DB."""
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import xml.etree.ElementTree as E

P = Path(__file__).resolve().parents[1]
R = P.parents[1]
O = R / '星际尖塔工作区/翻译准备/1.3.0验证/感染部队演算体实测修复-20261030/hotkeys'
sys.path.insert(0, str(P))
import slay_catalog_ui as ui
import slay_hotkeys as hotkeys


def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def gameplay_signature(target):
    """Compare every original field after removing only our seven UI fields."""
    result = {}
    for path in ui.native_catalog_paths(target):
        if path.relative_to(target / 'Base.SC2Data').as_posix() in ui.LEGACY_PRESENTATION_PATHS:
            continue
        root = E.parse(path).getroot()
        rows = []
        for node in root:
            row = deepcopy(node)
            family = 'Unit' if row.tag in ('CUnit', 'CUnitHero') else 'Button' if row.tag == 'CButton' else ''
            for name in ui.PRESENTATION_FIELDS.get(family, ()):
                row.attrib.pop(name, None)
                for child in row.findall(name):
                    row.remove(child)
            # New dependency overrides contain only controlled UI fields.
            if family and set(row.attrib) == {'id'} and not len(row):
                continue
            for child in row.iter():
                child.text = child.text.strip() if child.text and child.text.strip() else None
                child.tail = None
            rows.append(E.tostring(row, encoding='unicode'))
        if rows:
            result[path.relative_to(target).as_posix()] = rows
    return result


def copy_native_inputs(source, target):
    paths = [source / 'Base.SC2Data/GameData.xml']
    for path in ui.native_catalog_paths(source):
        data = path.read_bytes()
        if any(token in data for token in (b'<CUnit', b'<CButton', b'<CAbil')):
            paths.append(path)
    paths += [source / f'{loc}.SC2Data/LocalizedData/{name}'
              for loc in ('enUS', 'zhCN') for name in ('GameStrings.txt', 'GameHotkeys.txt')]
    for path in paths:
        if path.is_file():
            dest = target / path.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)


def official_components():
    cache = Path('C:/Users/80465/.codex/visualizations/2026/10/07/01a114c3-02ef-76f0-ba8b-03ad55b2d091/sc2-official-cache')
    return [cache / 'mods' / (name + '.sc2mod') for name in ('core', 'liberty', 'swarm')]


def real_stukov_audit(target):
    files = []
    components = official_components() + [R / 'Mods/ArchipelagoPlayer.SC2Mod', target]
    for component in components:
        for path in ui.native_catalog_paths(component):
            if path.relative_to(component / 'Base.SC2Data').as_posix() in ui.LEGACY_PRESENTATION_PATHS:
                continue
            data = path.read_bytes()
            if any(token in data for token in (b'<CUnit', b'<CButton', b'<CAbil')):
                files.append((path, 'local_mod', component.name))
    catalog = ui.Catalog(files, families={'Unit', 'Button', 'Abil'})
    product = json.loads((P / 'slay_stukov_heart/integration/native-products-interface.json').read_text('utf-8'))
    seeds = {x['unit'] for x in product['routes']}
    seeds.update('AP_SH_' + name for name in product['associated_infrastructure'])
    seeds.add('AP_InfestedStukov')
    units = {ident: catalog.effective(f, ident) for f, ident in catalog.rows if f == 'Unit'}
    reached, _ = ui.player_production(catalog, units, seeds)
    owners = {ident for ident in reached if hotkeys._stukov_unit(ident)}
    # This installation only has zhCN CASC locale data. Use the existing
    # official enUS source export solely for native-key reference, never as a
    # gameplay provider and never count an unavailable locale as 600 misses.
    reference = R / 'StarCraftIIAgent/DataEditorXML/SC2GameDataComponents/mods'
    en_reference = [reference / (name + '.sc2mod') for name in ('core', 'liberty', 'swarm')]
    tables = {loc: hotkeys._hotkey_table(en_reference if loc == 'enUS' else [], loc)
              for loc in ('zhCN', 'enUS')}
    for loc in tables:
        tables[loc].update(hotkeys._hotkey_table(components, loc))
    missing, rows, hero_rows, conflicts = [], [], [], []
    for owner in sorted(owners):
        if owner not in units:
            continue
        actual, _, _ = hotkeys._clickable(catalog, owner)
        by_page = defaultdict(lambda: defaultdict(set))
        for row in actual:
            button = catalog.effective('Button', row['face'])
            anchor = hotkeys.field(button, 'Hotkey', 'Button/Hotkey/' + row['face'])
            alias = hotkeys.field(button, 'HotkeyAlias', row['face'])
            values = {loc: tables[loc].get(anchor, '') if '/' in anchor else anchor for loc in tables}
            item = dict(row, anchor=anchor, alias=alias, defaults=values)
            rows.append(item)
            if owner == 'AP_InfestedStukov':
                hero_rows.append(item)
            if not alias or any(not value.strip() for value in values.values()):
                missing.append(item)
            if values['zhCN']:
                by_page[row['card']][hotkeys.primary(values['zhCN'])].add((row['face'], alias))
        for card, keys in by_page.items():
            for key, faces in keys.items():
                if len({alias for face, alias in faces}) > 1:
                    conflicts.append({'unit': owner, 'card': card, 'key': key, 'buttons': sorted(faces)})
    assert hotkeys.field(units['AP_InfestedStukov'], 'HotkeyAlias') == 'AP_InfestedStukov'
    assert not ui.value(units['AP_SH_InfestedStukov'], 'HotkeyCategory')
    hero_custom = {x['face'] for x in hero_rows if x['face'].startswith('APRogueSH')}
    assert len(hero_custom) == 14, sorted(hero_custom)
    assert len(hero_rows) == 20, len(hero_rows)
    prototype_rows, _, _ = hotkeys._clickable(catalog, 'AP_SH_InfestedStukov')
    return {'owners': sorted(owners), 'clickable_rows': rows, 'missing': missing,
            'actual_commander_rows': hero_rows, 'same_page_conflicts': conflicts,
            'actual_commander_alias': 'AP_InfestedStukov', 'prototype_hidden': True,
            'prototype_faces': sorted({x['face'] for x in prototype_rows}),
            'prototype_cards_currently_mirrored':
                {x['face'] for x in hero_rows} == {x['face'] for x in prototype_rows}}


def run():
    O.mkdir(parents=True, exist_ok=True)
    active = R / 'Mods/ArchipelagoTriggers.SC2Mod'
    with tempfile.TemporaryDirectory(prefix='native-hotkey-', dir=O) as temp:
        root = Path(temp)
        target = root / 'Mods/ArchipelagoTriggers.SC2Mod'
        copy_native_inputs(active, target)
        before = gameplay_signature(target)
        legacy_bytes = {name: (target / 'Base.SC2Data' / name).read_bytes()
                        for name in ui.LEGACY_PRESENTATION_PATHS}
        h = hotkeys.install(P, root)
        presentation = ui.install(P, root)
        after = gameplay_signature(target)
        assert before == after, 'Unowned gameplay/catalog fields changed'
        for name, data in legacy_bytes.items():
            assert (target / 'Base.SC2Data' / name).read_bytes() == data
        index = E.parse(target / 'Base.SC2Data/GameData.xml').getroot()
        assert not any(x.get('path') in ui.LEGACY_PRESENTATION_PATHS for x in index)
        for path in ui.native_catalog_paths(target):
            doc = E.parse(path).getroot()
            assert doc.tag != 'Catalog' or len(doc), str(path)
        audit = real_stukov_audit(target)
        prior_path = R / '星际尖塔工作区/翻译准备/1.3.0验证/感染部队攻击炮塔触须与变异修复-20261030/hotkeys/final-build-report.json'
        prior = json.loads(prior_path.read_text('utf-8'))
        known_conflicts = {(q['unit'], q['card'], q['key'], tuple(q['buttons']))
                           for q in prior['preexisting_conflicts_preserved']}
        new_conflicts = [q for q in audit['same_page_conflicts']
                         if (q['unit'], q['card'], q['key'], tuple(sorted(x[0] for x in q['buttons'])))
                         not in known_conflicts]
        assert not new_conflicts, new_conflicts
        assert not any(q['unit'] == 'AP_InfestedStukov' for q in audit['same_page_conflicts'])
        from lxml import etree as L
        schema = L.XMLSchema(L.parse(str(R / 'StarCraftIIAgent/tools/schemas/sc2-xsd/Catalog.xsd')))
        changed = set(h['native_providers']['changed_files'])
        for item in presentation['native_providers']:
            changed.update(item['changed_files'])
        for name in sorted(changed):
            document = L.parse(str(target / 'Base.SC2Data' / name))
            assert schema.validate(document), str(schema.error_log)
        once = hashes(target)
        hotkeys.install(P, root)
        ui.install(P, root)
        assert once == hashes(target), 'Second installation changed bytes'
        assert gameplay_signature(target) == before
        # A gameplay field cannot be accidentally routed through this helper.
        invalid = E.fromstring('<Catalog><CUnit id="AP_InfestedStukov"><LifeMax value="1"/></CUnit></Catalog>')
        try:
            ui.install_native_fields(target, invalid, ui.UNIT_PATH)
        except ValueError:
            pass
        else:
            raise AssertionError('Unowned gameplay patch accepted')
        report = {'status': 'static source validation; native game retest pending',
                  'game_run': False, 'repeated_install_byte_stable': True,
                  'all_unowned_fields_preserved': True, 'legacy_member_bytes_preserved': True,
                  'legacy_registrations_remaining': 0, 'empty_registered_catalogs': 0,
                  'changed_catalog_xsd_validated': len(changed), 'new_same_page_conflicts': new_conflicts,
                  'hotkey_install': h, 'ui_install': presentation, 'stukov': audit}
        (O / 'native-provider-install-tests.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf-8')
        print(json.dumps({'owner_count': len(audit['owners']), 'clickable_rows': len(audit['clickable_rows']),
                          'missing': len(audit['missing']), 'same_page_conflicts': len(audit['same_page_conflicts']),
                          'actual_commander_rows': len(audit['actual_commander_rows']),
                          'repeated_install_byte_stable': True, 'game_run': False}, ensure_ascii=False))
        assert not audit['missing'], 'Real Stukov clickable rows still lack native keys; see report'


if __name__ == '__main__':
    run()
