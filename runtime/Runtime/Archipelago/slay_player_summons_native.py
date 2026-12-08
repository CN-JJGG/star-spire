"""Install the independent, typed catalogs for AP player summons."""
from pathlib import Path
import json
import xml.etree.ElementTree as E


EXPECTED_PLAYER_UNITS = frozenset(('AP_AlarakChampion', 'AP_ArtanisVoid', 'AP_Dehaka', 'AP_DrakkenLaserDrill', 'AP_FenixChampion', 'AP_FlamingBetty', 'AP_GehennaCruiser', 'AP_Hyperion', 'AP_InfestedCivilian', 'AP_InfestedStukov', 'AP_Karass', 'AP_KaraxChampion', 'AP_Mohandar', 'AP_Niadra', 'AP_Odin', 'AP_OverlordTransport', 'AP_Purifier', 'AP_RaynorCommando', 'AP_Selendis', 'AP_Swann', 'AP_Tosh', 'AP_TychusCommando', 'AP_Urun', 'AP_VorazunChampion', 'AP_WoLLeviathan', 'AP_ZaGara', 'AP_Zeratul'))

# Exact source-only exceptions: the player relic build target and the original
# Amon's Fall hero/actor receive only the approved morph connection.
BOUNDED_EXISTING_OVERRIDES = frozenset({
    ('Abil', 'APRogueBuildDrakkenLaserDrill'),
    ('Unit', 'KerriganEpilogue03'), ('Actor', 'KerriganEpilogue03'),
})


def _node_shape(node):
    return (node.tag, tuple(sorted(node.attrib.items())),
            (node.text or '').strip(), tuple(_node_shape(child) for child in node))


def _validate_amon_existing_override(node, typed):
    expected = {
        ('Unit', 'KerriganEpilogue03'): '<CUnit id="KerriganEpilogue03"><AbilArray Link="AP_PS_AmonNormalKerrigan" /></CUnit>',
        ('Actor', 'KerriganEpilogue03'): '<CActorMissile id="KerriganEpilogue03"><On Terms="AbilMorph.AP_PS_AmonNormalKerrigan.Finish; MorphFrom KerriganEpilogue03" Send="Destroy" /></CActorMissile>',
    }
    if typed in expected and _node_shape(node) != _node_shape(E.fromstring(expected[typed])):
        raise ValueError('Amon hero override exceeds its approved morph-only fields: ' + repr(typed))


def native_files(source):
    """Return validated installation paths without mutating the destination."""
    source = Path(source)
    root = source / 'slay_player_summons/native'
    if not root.is_dir():
        raise ValueError('Missing player-summon native bundle: ' + str(root))
    from slay_scavengers import _catalog_family
    result, names, objects = {}, {}, {}
    catalog_count = 0
    found_player_units = set()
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
            rel = Path('Base.SC2Data/GameData/PlayerSummons') / Path(*rel.parts[2:])
        content = file.read_bytes()
        folded = rel.as_posix().casefold()
        if folded in names:
            raise ValueError('Duplicate player-summon path: ' + str(rel))
        names[folded] = rel.as_posix()
        if catalog:
            doc = E.fromstring(content)
            if doc.tag != 'Catalog':
                raise ValueError('Player-summon XML must be a Catalog: ' + str(file))
            count = 0
            for node in doc:
                identity = node.get('id')
                if not identity:
                    continue
                family = 'Texture' if node.tag.startswith('CTexture') else _catalog_family(node.tag)
                typed = (family, identity)
                if not identity.startswith('AP_') and typed not in BOUNDED_EXISTING_OVERRIDES:
                    raise ValueError('Player-summon ID without AP prefix: ' + identity)
                if typed == ('Abil', 'APRogueBuildDrakkenLaserDrill'):
                    children = list(node)
                    if (node.tag != 'CAbilBuild' or node.attrib != {'id': identity} or
                            len(children) != 1 or children[0].tag != 'InfoArray' or
                            children[0].attrib != {'index': 'Build1', 'Unit': 'AP_DrakkenLaserDrill'} or
                            len(children[0])):
                        raise ValueError('Player drill override exceeds its approved target-only field')
                _validate_amon_existing_override(node, typed)
                if node.tag == 'CUnit':
                    found_player_units.add(identity)
                if typed in objects:
                    raise ValueError('Duplicate player-summon object: ' + repr((typed, objects[typed], str(rel))))
                objects[typed] = str(rel)
                count += 1
            if not count:
                raise ValueError('Empty player-summon Catalog: ' + str(file))
            catalog_count += 1
        result[rel.as_posix()] = content
    if not catalog_count:
        raise ValueError('Player-summon native bundle has no catalogs')
    missing = EXPECTED_PLAYER_UNITS - found_player_units
    if missing:
        raise ValueError('Missing approved AP player units: ' + ', '.join(sorted(missing)))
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
                    raise ValueError('Conflicting player-summon locale anchor: ' + key)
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
    root = source / 'slay_player_summons/native'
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
