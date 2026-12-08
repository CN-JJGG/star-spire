"""Install the independent, typed catalogs for four adapted co-op factors."""
from pathlib import Path
import json
import xml.etree.ElementTree as E


def native_files(source):
    """Return validated installation paths without mutating the destination."""
    source = Path(source)
    root = source / 'slay_coop_four/native'
    if not root.is_dir():
        raise ValueError('Missing adapted co-op native bundle: ' + str(root))
    from slay_scavengers import _catalog_family
    result, names, objects = {}, {}, {}
    catalog_count = 0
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
            rel = Path('Base.SC2Data/GameData/CoopFour') / Path(*rel.parts[2:])
        content = file.read_bytes()
        folded = rel.as_posix().casefold()
        if folded in names:
            raise ValueError('Duplicate adapted co-op path: ' + str(rel))
        names[folded] = rel.as_posix()
        if catalog:
            doc = E.fromstring(content)
            if doc.tag != 'Catalog':
                raise ValueError('Adapted co-op XML must be a Catalog: ' + str(file))
            count = 0
            for node in doc:
                identity = node.get('id')
                if not identity:
                    continue
                if not identity.startswith('AP_CM4_'):
                    raise ValueError('Adapted co-op ID without AP_CM4 prefix: ' + identity)
                typed = (_catalog_family(node.tag), identity)
                if typed in objects:
                    raise ValueError('Duplicate adapted co-op object: ' + repr((typed, objects[typed], str(rel))))
                objects[typed] = str(rel)
                count += 1
            if not count:
                raise ValueError('Empty adapted co-op Catalog: ' + str(file))
            catalog_count += 1
        result[rel.as_posix()] = content
    if not catalog_count:
        raise ValueError('Adapted co-op native bundle has no catalogs')
    script = 'Base.SC2Data/Scripts/APAdaptedCoop.galaxy'
    if script not in result:
        authored = source / 'APAdaptedCoop.galaxy'
        if not authored.is_file():
            raise ValueError('Missing APAdaptedCoop.galaxy native script')
        result[script] = authored.read_bytes()
    return result


def _localization(root, locale):
    tables = {'GameStrings.txt': {}, 'GameHotkeys.txt': {}, 'ObjectStrings.txt': {}}
    manifest = root / 'strings.json'
    if manifest.is_file():
        tables['GameStrings.txt'].update(json.loads(manifest.read_text('utf-8')).get(locale, {}))
    localized = root / f'{locale}.SC2Data/LocalizedData'
    for file in sorted(localized.glob('*.txt')):
        table = tables['ObjectStrings.txt' if file.name == 'ObjectStrings.txt' else
                       'GameHotkeys.txt' if file.name == 'GameHotkeys.txt' else 'GameStrings.txt']
        for line in file.read_text('utf-8-sig').splitlines():
            key, separator, value = line.partition('=')
            if separator:
                if key in table and table[key] != value:
                    raise ValueError('Conflicting adapted co-op locale anchor: ' + key)
                table[key] = value
    for key in list(tables['GameStrings.txt']):
        if key.startswith('Button/Hotkey/'):
            tables['GameHotkeys.txt'][key] = tables['GameStrings.txt'].pop(key)
    return tables


def install_native(source, player_mod, trigger_mod):
    """Prepare all content before writing; preserve unrelated catalogs/assets."""
    from slay_scavengers import _write
    from slay_boss_native import _merge
    source, trigger_mod = Path(source), Path(trigger_mod)
    files = native_files(source)
    root = source / 'slay_coop_four/native'
    locales = {locale: _localization(root, locale) for locale in ('enUS', 'zhCN')}
    path = trigger_mod / 'Base.SC2Data/GameData.xml'
    doc = E.parse(path)
    for rel, content in files.items():
        target = trigger_mod / rel
        if rel.startswith('Base.SC2Assets/') and target.is_file() and target.read_bytes() != content:
            raise ValueError('Refusing to replace an unrelated native asset: ' + rel)
        if rel.startswith('Base.SC2Data/GameData/') and rel.endswith('.xml'):
            name = rel.removeprefix('Base.SC2Data/')
            if not any(node.get('path') == name for node in doc.getroot()):
                E.SubElement(doc.getroot(), 'Catalog', path=name)
    for rel, content in files.items():
        _write(trigger_mod / rel, content)
    E.indent(doc, space='    ')
    _write(path, E.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True))
    for locale, tables in locales.items():
        localized = trigger_mod / f'{locale}.SC2Data/LocalizedData'
        for filename, rows in tables.items():
            if rows:
                _merge(localized / filename, rows)
