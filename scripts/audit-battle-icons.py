"""Read actual battle catalogs, localization and decoded textures from a staged SC2 MPQ.

Run with runtime/Runtime/Python/python.exe. --build uses an isolated directory.
"""
from __future__ import annotations

import argparse
import ctypes as C
import io
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from PIL import Image, ImageChops, ImageStat

PROJECT = Path(__file__).resolve().parents[1]
AP = PROJECT / 'runtime/Runtime/Archipelago'
sys.path.insert(0, str(AP))
import slay_mapcache as cache
from slay_tactical_supplies import entries

CATALOGS = (
    'SpireKerriganTalents', 'SpireKerriganSwarm', 'SevenShell',
    'SpireEconomyBehaviorData', 'SpireTacticalSupplies',
    'SpireZergSupplies', 'SpireProtossSupplies', 'SlayBugfixes',
)


def audit(path):
    lib, handle = cache._stormlib(), C.c_void_p()
    if not lib.SFileOpenArchive(str(path.resolve()), 0, 0x100, C.byref(handle)):
        raise OSError(f'Cannot open {path}')

    def read(name):
        member = C.c_void_p()
        if not lib.SFileOpenFileEx(handle, cache._member_name(name), 0, C.byref(member)):
            raise FileNotFoundError(name)
        try:
            n = lib.SFileGetFileSize(member, None)
            buf = C.create_string_buffer(n)
            if not lib.SFileReadFile(member, buf, n, None, None):
                raise OSError(name)
            return buf.raw
        finally:
            lib.SFileCloseFile(member)

    try:
        check(read)
    finally:
        lib.SFileCloseArchive(handle)


def check(read):
    errors, images = [], {}
    strings = {}
    for locale in ('zhCN', 'enUS'):
        data = read(f'{locale}.SC2Data/LocalizedData/GameStrings.txt').decode('utf-8-sig')
        strings[locale] = dict(line.split('=', 1) for line in data.splitlines() if '=' in line)

    def text(key, source):
        for locale, rows in strings.items():
            value = rows.get(key, '').strip()
            if not value or value == key or '\ufffd' in value:
                errors.append(f'{source} {locale}: {key}')

    def texture(name):
        name = name.replace('\\', '/').lower()
        if name not in images:
            data = read('Base.SC2Assets/' + name)
            if not data.startswith(b'DDS '):
                raise ValueError(f'Invalid DDS header: {name}')
            pic = Image.open(io.BytesIO(data)).convert('RGBA')
            # SC2 tintable command masks have white RGB with all art in alpha.
            if not pic.getbbox() or min(pic.size) < 24 or max(ImageStat.Stat(pic).stddev) < 2:
                errors.append(f'Empty or unreadable texture: {name}')
            images[name] = pic
        return images[name]

    loaded = {Path(n.get('path', '').replace('\\', '/')).stem.lower()
              for n in ET.fromstring(read('Base.SC2Data/GameData.xml')).iter('Catalog')}
    buttons, behaviors = {}, {}
    for file in CATALOGS:
        if file.lower() not in loaded:
            errors.append(f'{file} is not included by GameData.xml')
        root = ET.fromstring(read(f'Base.SC2Data/GameData/{file}.xml'))
        for node in root:
            key = node.get('id', '')
            if file == 'SlayBugfixes' and key != 'SpireDrillWarmup' and not key.startswith('APRogueRelic'):
                continue
            if node.tag == 'CButton':
                buttons[key] = node
            if node.tag == 'CBehaviorBuff':
                behaviors[key] = node

    count = 0
    cast = set()
    for group, field in ((buttons, 'Icon'), (behaviors, 'InfoIcon')):
        for key, node in group.items():
            if node.find('InfoFlags[@index="Hidden"][@value="1"]') is not None:
                continue
            count += 1
            for tag in ('Name', 'Tooltip', field):
                current, seen = node, set()
                while current is not None and current.find(tag) is None and current not in seen:
                    seen.add(current)
                    current = group.get(current.get('parent'))
                if current is None or current.find(tag) is None:
                    errors.append(f'{key}: unresolved {tag}')
                    continue
                value = current.find(tag).get('value', '')
                if tag != field:
                    text(value, key)
                else:
                    try:
                        texture(value)
                    except OSError as exc:
                        errors.append(f'{key}: {exc}')
                    if re.fullmatch('KaCast[0-9]+', key):
                        cast.add(value.lower())
    if len(cast) != 21:
        errors.append(f'Expected 21 distinct cast icons, got {len(cast)}')
    panel = read('Base.SC2Data/Scripts/SpireKerriganSwarm.galaxy').decode('utf-8-sig')
    for face in ('leviathan', 'primalguardian'):
        icon = fr'Assets\Textures\SpireCards\btn-unit-zerg-{face}.dds'
        if icon.replace('\\', '\\\\') not in panel:
            errors.append(f'Fleet panel is not using {icon}')
        texture(icon)
    for key in re.findall(r'StringExternal\("(Slay/Kh/\w+)"\)', panel):
        text(key, 'Fleet panel')
    for key in [f'NM{i}' for i in range(1, 67)] + ['NMShell','KtPerception','SFRequisition','SpireField45Fast']:
        if key not in behaviors:
            errors.append(f'Missing behavior {key}')

    supplies = dict(entries())
    for code, info in supplies.items():
        for category in ('PotionName', 'PotionHelp'):
            text(f'Slay/{category}/{code}', str(code))
        try:
            hud = texture(f'assets/textures/slay-consumable-button-{code}.dds')
            status = texture(f'assets/textures/slay-tactical-info-{code}.dds')
            if status.size != (64, 64) or hud.size != (64, 128):
                errors.append(f'{code}: invalid dimensions {status.size} {hud.size}')
            elif any(hud.crop((0, y, 64, y + 64)).tobytes() != status.tobytes() for y in (0, 64)):
                errors.append(f'{code}: HUD normal, hover and status art differ')
            with Image.open(AP / 'slay_assets' / info['icon']) as png:
                expected = png.convert('RGBA').resize((64, 64))
            diff = ImageStat.Stat(ImageChops.difference(status, expected)).mean
            if sum(diff) / 4 > 10:
                errors.append(f"{code}: art mismatch with {info['icon']}")
        except OSError as exc:
            errors.append(f'{code}: {exc}')
    for code in (*range(3001,3017),3019):
        if code not in supplies:
            errors.append(f'Missing nightmare supply {code}')
    print(f'{len(CATALOGS)} catalogs, {count} visible behaviors/buttons, {len(cast)} army abilities, '
          f'{len(supplies)} supports, {len(images)} DDS, zhCN/enUS, {len(errors)} errors')
    if errors:
        raise SystemExit('\n'.join(errors))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--archive', type=Path)
    mode.add_argument('--build', action='store_true')
    parser.add_argument('--source', type=Path, default=PROJECT.parent / 'Mods/ArchipelagoTriggers.SC2Mod')
    opts = parser.parse_args()
    if opts.build:
        with TemporaryDirectory(prefix='battle-icons-') as tmp:
            audit(cache._compiled_document(opts.source, Path(tmp) / opts.source.name))
    else:
        audit(opts.archive)
