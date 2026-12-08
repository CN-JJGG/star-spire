"""Install idempotency, identity stability and active command coverage checks."""
from pathlib import Path
import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
import xml.etree.ElementTree as E

P = Path(__file__).resolve().parents[1]
R = P.parents[1]
sys.path.insert(0, str(P))
import slay_hotkeys as hotkeys
import slay_catalog_ui as ui


def digest_tree(path):
    return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob('*') if p.is_file()}


def run():
    bundle = P / 'slay_hotkeys'
    metadata = json.loads((bundle / 'metadata.json').read_text('utf-8'))
    db = Path(metadata['source_db'])
    if not db.is_file():
        from test_native_install import run as run_native
        return run_native()
    files, _ = ui.catalog_files(db, R)
    files = [x for x in files if x[0].name != 'SlayHotkeyFixes.xml']
    baseline = ui.Catalog(files)
    final = ui.Catalog(files + [(bundle / 'SlayHotkeyFixes.xml', 'local_mod', 'SlayHotkeys')])
    overlay = E.parse(bundle / 'SlayHotkeyFixes.xml').getroot()
    assert all(n.tag in ('CUnit', 'CButton') for n in overlay)
    for n in overlay:
        allowed = {'HotkeyAlias'} if n.tag == 'CUnit' else {'Hotkey', 'HotkeyAlias'}
        assert set(c.tag for c in n) <= allowed
    unit_ids = {n.get('id') for n in overlay if n.tag == 'CUnit'}
    assert unit_ids == {'AP_InfestedStukov', 'AP_DH_DehakaCoop', 'AP_RG_HellionMengskTank', 'AP_SpineCrawlerUprooted'}
    assert 'AP_DH_DehakaCoopClone' not in unit_ids
    assert hotkeys.field(final.effective('Unit', 'AP_DH_DehakaCoop'), 'HotkeyAlias') == 'AP_DH_DehakaCoop'
    assert hotkeys.field(final.effective('Unit', 'AP_RG_HellionMengskTank'), 'HotkeyAlias') == 'AP_RG_HellionMengsk'
    assert hotkeys.field(final.effective('Unit', 'AP_SpineCrawlerUprooted'), 'HotkeyAlias') == 'AP_SpineCrawler'
    for ident, alias in metadata['button_alias_overrides'].items():
        node = final.effective('Button', ident)
        if node is not None:
            assert hotkeys.field(node, 'HotkeyAlias', ident) == alias
            assert final.effective('Button', alias) is not None, (ident, alias)
    patched_buttons = {n.get('id') for n in overlay if n.tag == 'CButton'}
    # An existing valid identity is retained unless a specific, reviewed
    # different-command alias collision was explicitly corrected.
    valid_aliases_preserved = 0
    for f, ident in baseline.rows:
        if f != 'Button' or ident not in patched_buttons:
            continue
        old = hotkeys.field(baseline.effective(f, ident), 'HotkeyAlias', ident)
        if old and baseline.effective('Button', old) is not None and ident != 'AP_SH_SiegeTankJumpJet':
            assert hotkeys.field(final.effective(f, ident), 'HotkeyAlias', ident) == old
            valid_aliases_preserved += 1
    assert not metadata['new_default_conflicts']
    assert not metadata['uncovered_clickable_buttons']
    assert not metadata['empty_editor_button_aliases']
    assert metadata['submenu_identity_coverage']['covered'] == metadata['submenu_identity_coverage']['rows']
    # Real Dehaka's automatic shop passives remain noninteractive commands.
    dehaka_cards, ignored, _ = hotkeys._clickable(final, 'AP_DH_DehakaCoop')
    assert not any(x['face'] in {'AP_DH_DehakaMendingAura', 'AP_DH_DehakaDetector',
                               'AP_DH_DehakaAirAttack', 'AP_DH_DehakaArmorUpgrade'}
                   for x in dehaka_cards)
    assert sum(x['reason'] == 'IgnoreUser' for x in ignored) == 4
    manifest = json.loads(Path(str(db) + '.inputs.json').read_text('utf-8'))
    components = [Path(p) for p in manifest['dependencies']['traversal_order']]
    native_zh = hotkeys._hotkey_table(components, 'zhCN')
    additions_zh = hotkeys._string_table([bundle / 'zhCN.SC2Data/LocalizedData/GameHotkeys.txt'])
    final_native_zh = dict(native_zh, **additions_zh)
    ui_report = json.loads((db.parent.parent / 'help-alerts/catalog-ui-build-report.json').read_text('utf-8'))
    native_table_checked = 0
    for owner in ui_report['included_units']:
        actual, _, _ = hotkeys._clickable(final, owner)
        for use in actual:
            face = use['face']
            anchor = hotkeys.field(final.effective('Button', face), 'Hotkey', 'Button/Hotkey/' + face)
            if '/' in anchor:
                assert final_native_zh.get(anchor, '').strip(), (owner, face, anchor)
                native_table_checked += 1
    for locale in ('enUS', 'zhCN'):
        existing = hotkeys._hotkey_table(components, locale)
        additions = hotkeys._string_table([bundle / f'{locale}.SC2Data/LocalizedData/GameHotkeys.txt'])
        assert not any(existing.get(k, '').strip() and existing[k] != v for k, v in additions.items())

    # Actual installer exercised against a copy of current registration and
    # locale files. No profile or live game file is read or mutated.
    with tempfile.TemporaryDirectory(prefix='slay-hotkeys-test-') as temp:
        root = Path(temp)
        target = root / 'Mods/ArchipelagoTriggers.SC2Mod'
        active = R / 'Mods/ArchipelagoTriggers.SC2Mod'
        paths = ['Base.SC2Data/GameData.xml'] + [f'{loc}.SC2Data/LocalizedData/GameHotkeys.txt' for loc in ('enUS', 'zhCN')]
        for rel in paths:
            p = target / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(active / rel, p)
        for loc in ('enUS', 'zhCN'):
            p = target / f'{loc}.SC2Data/LocalizedData/GameHotkeys.txt'
            p.write_text(p.read_text('utf-8-sig') + '\nUserCustom/KeepMyBinding=K\n', encoding='utf-8')
        hotkeys.install(P, root)
        once = digest_tree(target)
        hotkeys.install(P, root)
        twice = digest_tree(target)
        assert once == twice, 'Installer changed bytes on second application'
        index = E.parse(target / 'Base.SC2Data/GameData.xml').getroot()
        assert sum(x.get('path') == hotkeys.CATALOG_PATH for x in index) == 0
        for loc in ('enUS', 'zhCN'):
            p = target / f'{loc}.SC2Data/LocalizedData/GameHotkeys.txt'
            assert 'UserCustom/KeepMyBinding=K' in p.read_text('utf-8')
            additions = hotkeys._string_table([bundle / f'{loc}.SC2Data/LocalizedData/GameHotkeys.txt'])
            lines = p.read_text('utf-8').splitlines()
            for key in additions:
                assert sum(line.startswith(key + '=') for line in lines) == 1
    result = {'status': 'static validation passed', 'new_defaults': metadata['counts']['new_defaults'],
              'clickable_rows': metadata['counts']['reachable_clickable_rows'],
              'submenu_rows': metadata['counts']['submenu_clickable_rows'],
              'valid_aliases_preserved': valid_aliases_preserved,
              'repeated_install_byte_stable': True, 'custom_sentinel_preserved': True,
              'legacy_catalog_unregistered': True, 'new_default_conflicts': 0,
              'uncovered_clickable_buttons': 0, 'automatic_dehaka_passives_excluded': 4,
              'native_GameHotkeys_command_rows_checked': native_table_checked,
              'existing_native_nonempty_defaults_preserved': True,
              'editor_accepted': False, 'game_ui_save_verified': False}
    (bundle / 'test-results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    run()
