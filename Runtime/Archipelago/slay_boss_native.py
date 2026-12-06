"""Install isolated Boss-factor native catalogs and their complete media."""
from pathlib import Path
import json
import re
import xml.etree.ElementTree as E

GROUPS = ('madzerg', 'tarrasque', 'last_bastion', 'integration')


def groups(source):
    """白名单 + 目录扫描（原先是纯硬编码：作者新增组目录会被静默跳过）。"""
    root = Path(source) / 'slay_boss_mutations'
    found = sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
    return tuple(dict.fromkeys(GROUPS + tuple(found)))


def native_files(source):
    source = Path(source)
    result, names, objects = {}, {}, {}
    from slay_scavengers import _catalog_family
    for group in groups(source):
        root = source / 'slay_boss_mutations' / group
        for file in sorted(root.rglob('*')):
            if not file.is_file():
                continue
            rel = file.relative_to(root)
            if rel.parts[0] not in ('Base.SC2Data', 'Base.SC2Assets'):
                continue
            if rel.as_posix() == 'Base.SC2Data/GameData.xml':
                continue
            catalog = rel.parts[:2] == ('Base.SC2Data', 'GameData') and file.suffix == '.xml'
            if catalog:
                rel = Path('Base.SC2Data/GameData/BossMutations') / group / Path(*rel.parts[2:])
            content = file.read_bytes()
            key = rel.as_posix().casefold()
            if key in names:
                if result[names[key]] != content:
                    raise ValueError('Conflicting Boss asset: ' + str(rel))
                continue
            names[key] = rel.as_posix()
            if catalog:
                for node in E.fromstring(content):
                    identity = node.get('id')
                    if not identity:
                        continue
                    if not identity.startswith('AP_BM_'):
                        raise ValueError('Boss catalog ID without AP_BM prefix: ' + identity)
                    typed = (_catalog_family(node.tag), identity)
                    if typed in objects:
                        raise ValueError('Duplicate Boss object: ' + repr((typed, objects[typed], str(rel))))
                    objects[typed] = str(rel)
            result[rel.as_posix()] = content
    manifest = source / 'slay_boss_mutations/integration/asset-remap.json'
    if manifest.is_file():
        result = apply_asset_remaps(result, json.loads(manifest.read_text('utf-8')))
    return result


def apply_asset_remaps(files, mapping):
    """Rebase only Boss-owned resources without changing M3 byte offsets."""
    patterns = []
    for original, replacement in mapping.items():
        before = original.removeprefix('Base.SC2Assets/').replace('/', '\\').encode('ascii')
        after = replacement.removeprefix('Base.SC2Assets/').replace('/', '\\').encode('ascii')
        if len(before) != len(after):
            raise ValueError('M3 resource relocation must retain byte lengths')
        pattern = re.compile(b'[\\\\/]'.join(re.escape(part) for part in before.split(b'\\')), re.I)
        patterns.append((pattern, after))
    result = {}
    for rel, content in files.items():
        if Path(rel).suffix.lower() in ('.m3', '.m3a', '.xml'):
            original_size = len(content)
            for pattern, after in patterns:
                content = pattern.sub(lambda match, value=after: value, content)
            if len(content) != original_size:
                raise ValueError('Relocation changed native resource offsets')
        target = mapping.get(rel, rel)
        if target in result and result[target] != content:
            raise ValueError('Conflicting relocated Boss resource: ' + target)
        result[target] = content
    return result


def _merge(path, rows):
    from slay_scavengers import _write
    lines = path.read_text('utf-8-sig').splitlines() if path.exists() else []
    text = '\n'.join([line for line in lines if line.partition('=')[0] not in rows]
                     + [key + '=' + value for key, value in rows.items()]) + '\n'
    _write(path, text.encode('utf-8'))


def install_native(source, player_mod, trigger_mod):
    from slay_scavengers import _write
    source, trigger_mod = Path(source), Path(trigger_mod)
    bundle = source / 'slay_boss_mutations'
    files = native_files(source)
    if not files:
        return
    # Existing assets may be shared only when the physical bytes are equal.
    for rel, content in files.items():
        target = trigger_mod / rel
        if rel.startswith('Base.SC2Assets/') and target.is_file() and target.read_bytes() != content:
            raise ValueError('Refusing to replace an unrelated native asset: ' + rel)
    for rel, content in files.items():
        _write(trigger_mod / rel, content)
    path = trigger_mod / 'Base.SC2Data/GameData.xml'
    doc = E.parse(path)
    for rel in files:
        if rel.startswith('Base.SC2Data/GameData/') and rel.endswith('.xml'):
            name = rel.removeprefix('Base.SC2Data/')
            if not any(node.get('path') == name for node in doc.getroot()):
                E.SubElement(doc.getroot(), 'Catalog', path=name)
    E.indent(doc, space='    ')
    _write(path, E.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True))
    for locale in ('enUS', 'zhCN'):
        strings, editor = {}, {}
        for group in groups(source):
            root = bundle / group
            path = root / 'strings.json'
            if path.is_file():
                for key, value in json.loads(path.read_text('utf-8')).get(locale, {}).items():
                    if key in strings and strings[key] != value:
                        raise ValueError('Conflicting Boss localization: ' + key)
                    strings[key] = value
            localized = root / f'{locale}.SC2Data/LocalizedData'
            for filename in ('GameStrings.txt', 'BossFactorsGameStrings.txt', 'ObjectStrings.txt'):
                path = localized / filename
                if not path.is_file():
                    continue
                target = editor if filename == 'ObjectStrings.txt' else strings
                for line in path.read_text('utf-8-sig').splitlines():
                    key, separator, value = line.partition('=')
                    if separator:
                        if key in target and target[key] != value:
                            raise ValueError('Conflicting Boss locale anchor: ' + key)
                        target[key] = value
        localized = trigger_mod / f'{locale}.SC2Data/LocalizedData'
        hotkeys = {key: value for key, value in strings.items() if key.startswith('Button/Hotkey/')}
        _merge(localized / 'GameStrings.txt', {key: value for key, value in strings.items() if key not in hotkeys})
        if hotkeys:
            _merge(localized / 'GameHotkeys.txt', hotkeys)
        if editor:
            _merge(localized / 'ObjectStrings.txt', editor)
    _write(trigger_mod / 'Base.SC2Data/APRogue.galaxy', (source / 'APRogue.galaxy').read_bytes())
