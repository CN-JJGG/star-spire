"""Install the private Stukov catalogs and their native integration layers."""
from pathlib import Path
import importlib.util
import json
import os
import shutil
import tempfile
import time
import xml.etree.ElementTree as ET


def _write(path, payload):
    path = Path(path)
    if path.is_file() and path.read_bytes() == payload:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.stukov-' + str(os.getpid()) + '.tmp')
    temporary.write_bytes(payload)
    for delay in (0.1, 0.3, 0.6, 1.2, None):
        try:
            os.replace(temporary, path)
            break
        except OSError as error:
            if delay is None or getattr(error, 'winerror', None) not in (5, 32, 33):
                raise
            time.sleep(delay)
    return True


def _register(path, catalogs):
    raw = path.read_bytes()
    root = ET.fromstring(raw)
    if root.tag != 'Includes':
        raise ValueError('Unexpected native GameData registration root: ' + root.tag)
    present = {node.get('path', '').replace('\\', '/').casefold()
               for node in root.findall('Catalog')}
    missing = [name for name in catalogs if name.casefold() not in present]
    if not missing:
        return False
    text = raw.decode('utf-8-sig')
    newline = '\r\n' if '\r\n' in text else '\n'
    additions = ''.join('    <Catalog path="' + name + '"/>' + newline for name in missing)
    if text.count('</Includes>') != 1:
        raise ValueError('Ambiguous native GameData registration')
    text = text.replace('</Includes>', additions + '</Includes>')
    ET.fromstring(text)
    payload = text.encode('utf-8')
    if raw.startswith(b'\xef\xbb\xbf'):
        payload = b'\xef\xbb\xbf' + payload
    return _write(path, payload)


def _merge_strings(path, incoming):
    rows = {}
    for line in incoming.read_text('utf-8-sig').splitlines():
        if '=' in line and not line.lstrip().startswith('//'):
            key, value = line.split('=', 1)
            if key in rows and rows[key] != value:
                raise ValueError('Conflicting private localization: ' + key)
            rows[key] = value
    raw = path.read_bytes() if path.is_file() else b''
    old = raw.decode('utf-8-sig')
    newline = '\r\n' if '\r\n' in old else '\n'
    pending = dict(rows)
    lines = []
    for line in old.splitlines(keepends=True):
        key = line.split('=', 1)[0]
        if key in rows:
            ending = '\r\n' if line.endswith('\r\n') else ('\n' if line.endswith('\n') else '')
            lines.append(key + '=' + rows[key] + ending)
            pending.pop(key, None)
        else:
            lines.append(line)
    result = ''.join(lines)
    if pending:
        if result and not result.endswith(('\n', '\r')):
            result += newline
        result += ''.join(key + '=' + value + newline for key, value in pending.items())
    payload = result.encode('utf-8')
    if raw.startswith(b'\xef\xbb\xbf'):
        payload = b'\xef\xbb\xbf' + payload
    return _write(path, payload)


def _module(source, name):
    path = source / (name + '.py')
    spec = importlib.util.spec_from_file_location('_native_install_' + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def copy_runtime(source, destination):
    """Copy launch-time metadata and icons without duplicating large game assets."""
    source, destination = Path(source), Path(destination)
    count = 0
    modules = ('slay_stukov_heart_products', 'slay_stukov_hero',
               'slay_stukov_factor_policy', 'slay_stukov_heart_native',
               'slay_stukov_heart_compat')
    for name in modules:
        origin = source / (name + '.py')
        if not origin.is_file():
            raise FileNotFoundError(origin)
        count += _write(destination / origin.name, origin.read_bytes())
    bundle = source / 'slay_stukov_heart'
    for origin in sorted(bundle.rglob('*')):
        if not origin.is_file():
            continue
        relative = origin.relative_to(bundle)
        if relative.parts[0] in ('native', 'tools') or '__pycache__' in relative.parts:
            continue
        if any(part == 'evidence' for part in relative.parts):
            continue
        if origin.suffix.lower() not in ('.json', '.png', '.dds', '.xml', '.galaxy', '.txt'):
            continue
        if 'validation' in origin.stem or origin.name.endswith('-test.json'):
            continue
        count += _write(destination / 'slay_stukov_heart' / relative, origin.read_bytes())
    return count


def _apply_layers(source, player_mod, trigger_mod):
    source, player_mod, trigger_mod = Path(source), Path(player_mod), Path(trigger_mod)
    native = source / 'slay_stukov_heart/native'
    interface = json.loads((source / 'slay_stukov_heart/native-interface.json').read_text('utf-8-sig'))
    catalogs = interface['install']['catalog_paths']
    registered = []
    changes = []
    for name in catalogs:
        origin = native / 'Base.SC2Data/GameData' / Path(name.replace('\\', '/')).name
        if not origin.is_file():
            raise FileNotFoundError(origin)
        document = ET.fromstring(origin.read_bytes())
        if document.tag != 'Catalog' or not len(document):
            raise ValueError('Empty or invalid Stukov catalog: ' + str(origin))
        for node in document:
            if not isinstance(node.tag, str):
                continue
            if (not node.get('id', '').startswith('AP_SH_') or
                    node.get('default') or node.get('defaultclass') or
                    node.tag in ('CGame', 'CGameUI')):
                raise ValueError('Unisolated Stukov entry: ' + str(origin) + ': ' + str(node.attrib))
        member = 'GameData/StukovHeart/' + origin.name
        target = trigger_mod / 'Base.SC2Data' / member
        if _write(target, origin.read_bytes()):
            changes.append(str(target))
        registered.append(member)
    _register(trigger_mod / 'Base.SC2Data/GameData.xml', registered)
    for locale in ('enUS', 'zhCN'):
        folder = Path(locale + '.SC2Data/LocalizedData')
        for origin in sorted((native / folder).glob('*.txt')):
            _merge_strings(trigger_mod / folder / origin.name, origin)
    products = _module(source, 'slay_stukov_heart_products')
    products.install_native(trigger_mod, player_mod)
    hero = _module(source, 'slay_stukov_hero')
    hero.install_native(player_mod, trigger_mod)
    compatibility = _module(source, 'slay_stukov_heart_compat')
    compatibility.install_native(player_mod, trigger_mod)
    return {'catalogs': len(catalogs), 'changed_private_files': len(changes),
            'layers': ['private_native', 'products', 'hero_runtime', 'compatibility'],
            'game_run': False}


def materialized_native(source, player_mod, trigger_mod):
    """Build all merged catalog bytes before touching either live component.

    Do not reset private base XML in place and then patch it again: that changes
    mtimes on every install and forces the launcher to rebuild unchanged MPQs.
    The scratch copy contains data/scripts/localization only, never gigabytes
    of presentation assets. Asset plan values remain source Paths until commit.
    """
    source, player_mod, trigger_mod = Path(source), Path(player_mod), Path(trigger_mod)
    if player_mod.name != 'ArchipelagoPlayer.SC2Mod' or trigger_mod.name != 'ArchipelagoTriggers.SC2Mod':
        raise ValueError('Expected the two Archipelago component directories')
    plan = {}
    # Keep paths short; the Windows app-container TEMP prefix is very long.
    with tempfile.TemporaryDirectory(prefix='.stsh-native-', dir=source.parent) as temporary:
        sandbox = Path(temporary)
        if not sandbox.resolve().is_relative_to(source.parent.resolve()):
            raise ValueError('Scratch directory escaped the requested source workspace')
        roots = [(player_mod, sandbox / player_mod.name),
                 (trigger_mod, sandbox / trigger_mod.name)]
        for original, staged in roots:
            staged.mkdir()
            data = original / 'Base.SC2Data'
            if not data.is_dir():
                raise FileNotFoundError(data)
            shutil.copytree(data, staged / data.name)
            for locale in ('enUS', 'zhCN'):
                localized = original / (locale + '.SC2Data/LocalizedData')
                if localized.is_dir():
                    shutil.copytree(localized, staged / localized.relative_to(original))
        result = _apply_layers(source, roots[0][1], roots[1][1])
        for original, staged in roots:
            for path in sorted(staged.rglob('*')):
                if not path.is_file():
                    continue
                target = original / path.relative_to(staged)
                payload = path.read_bytes()
                if not target.is_file() or target.read_bytes() != payload:
                    plan[target] = payload
    assets = source / 'slay_stukov_heart/native/Base.SC2Assets'
    for origin in sorted(assets.rglob('*')):
        if origin.is_file():
            if not origin.resolve().is_relative_to(assets.resolve()):
                raise ValueError('Private asset escapes its bundle: ' + str(origin))
            target = trigger_mod / 'Base.SC2Assets' / origin.relative_to(assets)
            plan[target] = origin
    result['planned_catalog_and_asset_files'] = len(plan)
    return plan, result


def install_native(source, player_mod, trigger_mod):
    source = Path(source)
    plan, result = materialized_native(source, player_mod, trigger_mod)
    roots = (Path(player_mod).resolve(), Path(trigger_mod).resolve())
    changed = []
    with tempfile.TemporaryDirectory(prefix='.stsh-rollback-', dir=source.parent) as temporary:
        backup_root = Path(temporary)
        if not backup_root.resolve().is_relative_to(source.parent.resolve()):
            raise ValueError('Rollback directory escaped the requested source workspace')
        try:
            for target, value in plan.items():
                if not target.resolve().is_relative_to(roots[0]) and not target.resolve().is_relative_to(roots[1]):
                    raise ValueError('Native output escapes target components: ' + str(target))
                payload = value.read_bytes() if isinstance(value, Path) else value
                old = target.read_bytes() if target.is_file() else None
                if old == payload:
                    continue
                backup = None
                if old is not None:
                    backup = backup_root / str(len(changed))
                    backup.write_bytes(old)
                # Record before the mutation, including the currently attempted file.
                changed.append((target, backup))
                _write(target, payload)
        except Exception:
            for target, backup in reversed(changed):
                if backup is None:
                    if target.is_file():
                        target.unlink()
                else:
                    _write(target, backup.read_bytes())
            raise
    result['changed_files'] = len(changed)
    return result
