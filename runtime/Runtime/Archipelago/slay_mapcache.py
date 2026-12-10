"""Compile editable components into separate API-compatible MPQ map files."""
from pathlib import Path
import ctypes as C
import json
import os
import re
import struct
import hashlib
import logging
import shutil
import tempfile
from functools import lru_cache

_EQUIPMENT_FILE = 'Base.SC2Data/GameData/AbilData.xml'
_EQUIPMENT = (
    ('AP_TrooperMengskSpecializeImproved', 75), ('AP_TrooperMengskSpecializeAA', 75),
    ('AP_TrooperMengskSpecializeFlamethrower', 75), ('APRogueIM_EquipSonic', 100),
    ('APRogueIM_EquipSniper', 100), ('APRogueIM_EquipVanguard', 100),
)
_BUDGET_PERCENT = {1:200, 2:150, 3:125, 7:75, 8:50, 9:35}

def _equipment_prices(data, percent):
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    for ability, base in _EQUIPMENT:
        node = root.find(f"CAbilMorph[@id='{ability}']")
        if node is None:
            node = ET.SubElement(root, 'CAbilMorph', id=ability)
        cost = node.find('Cost')
        if cost is None:
            cost = ET.SubElement(node, 'Cost')
        minerals = cost.find("Resource[@index='Minerals']")
        if minerals is None:
            minerals = ET.SubElement(cost, 'Resource', index='Minerals')
        minerals.set('value', str((base * percent + 50) // 100))
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)

def priced_mission_map(game_map, budget):
    """Keep the exact budget variant available for native save and restart."""
    from worlds._sc2common.bot.maps import Map
    percent = _BUDGET_PERCENT.get(budget)
    if percent is None:
        return game_map

    source = Path(game_map.path)
    with source.open("rb") as original_map:
        digest = hashlib.file_digest(original_map, "sha256").hexdigest()[:20]
        # A distinct filename keeps normal mission lookup from finding this variant.
        target = source.with_name(f"{source.stem}_budget_v1_{percent}_{digest}.SC2Map")
        if target.is_file():
            return Map(target)
        with tempfile.TemporaryDirectory(prefix=".mengsk-", dir=source.parent) as work:
            staged_map = Path(work) / source.name
            original_map.seek(0)
            with staged_map.open("wb") as output:
                shutil.copyfileobj(original_map, output)
            _write_equipment_prices(staged_map, percent)
            try:
                # Never replace a published map that a native save may already reference.
                os.link(staged_map, target)
            except FileExistsError:
                pass
    return Map(target)


def _write_equipment_prices(staged_map, percent):
    import mpyq

    member = _member_name(_EQUIPMENT_FILE)
    with staged_map.open("rb") as stream:
        archive = mpyq.MPQArchive(stream, listfile=False)
        original = archive.read_file(member)
    xml = _equipment_prices(original if original is not None else b"<Catalog/>", percent)
    catalog = staged_map.with_name("AbilData.xml")
    catalog.write_bytes(xml)
    lib = _stormlib()
    handle = C.c_void_p()
    if not lib.SFileOpenArchive(str(staged_map), 0, 0, C.byref(handle)):
        raise OSError("Cannot open mission map for trooper equipment prices")
    try:
        if not lib.SFileAddFileEx(handle, str(catalog), member, 0x80000200, 2, 2):
            raise OSError("Cannot write trooper equipment prices")
    finally:
        if not lib.SFileCloseArchive(handle):
            raise OSError("Cannot finalize trooper equipment prices")
    with staged_map.open("rb") as stream:
        if mpyq.MPQArchive(stream, listfile=False).read_file(member) != xml:
            raise OSError("Mission map equipment prices failed verification")


def _runtime_dependencies(data):
    return re.sub(rb'Mods[\\/]((?:Archipelago)[A-Za-z0-9_]*\.SC2Mod)', rb'Mods\\SlayZhCNRuntime\\\1', data)


# Version 8 component headers store localized loading metadata separately from GameStrings.
# Preserve every existing locale and append/update zhCN entries in the derived package only.
_HEADER_LOCALES = {x[::-1].encode('ascii') for x in ('enUS','zhCN','zhTW','koKR','deDE','enGB','esES','esMX','frFR','itIT','plPL','ptBR','ruRU')}
def _parse_header_locales(blob):
    if blob[:8] != b'H2CS\x08\x00\x00\x00':
        raise ValueError('unsupported DocumentHeader version')
    count = struct.unpack_from('<I', blob, 44)[0]
    if count > 64:
        raise ValueError('invalid dependency count')
    cursor = 48
    for _ in range(count):
        end = blob.index(b'\x00', cursor)
        if not blob[cursor:end].startswith((b'file:', b'bnet:')):
            raise ValueError('invalid dependency')
        cursor = end + 1
    if blob[cursor:] == b'\x00\x00\x00\x00':
        return (cursor, [])
    candidates = []
    for key in (b'DocInfo/Name', b'DocInfo/Author', b'DocInfo/DescLong', b'DocInfo/DescShort', b'LoadingScreen/Tip', *(f'MapInfo/Player{i:02}/Name'.encode('ascii') for i in range(32))):
        pos = 0
        while True:
            i = blob.find(key, pos)
            if i < 0:
                break
            pos = i + 1
            start = i - 6
            if start < 0 or blob[i - 2:i] != struct.pack('<H', len(key)):
                continue
            count = int.from_bytes(blob[start:start + 4], 'little')
            if not 0 < count < 10000:
                continue
            cursor = start + 4
            rows = []
            try:
                for _ in range(count):
                    keysize = struct.unpack_from('<H', blob, cursor)[0]
                    cursor += 2
                    if not 1 <= keysize <= 256:
                        raise ValueError()
                    name = blob[cursor:cursor + keysize].decode('utf-8')
                    cursor += keysize
                    if '/' not in name:
                        raise ValueError()
                    locale = blob[cursor:cursor + 4]
                    cursor += 4
                    if locale not in _HEADER_LOCALES:
                        raise ValueError()
                    size = struct.unpack_from('<H', blob, cursor)[0]
                    cursor += 2
                    value = blob[cursor:cursor + size].decode('utf-8')
                    cursor += size
                    rows.append((name, locale.decode('ascii')[::-1], value))
                if cursor == len(blob):
                    candidates.append((start, rows))
            except (ValueError, UnicodeError, struct.error):
                continue
    unique = {start: rows for start, rows in candidates}
    if len(unique) != 1:
        raise ValueError(f'localized header block: {len(unique)} candidates')
    return next(iter(unique.items()))

def _runtime_header(blob, source):
    p = Path(source) / 'zhCN.SC2Data/LocalizedData/GameStrings.txt'
    if not p.is_file():
        return _runtime_dependencies(blob)
    translations = dict(line.split('=', 1) for line in p.read_text(encoding='utf-8-sig').splitlines() if '=' in line)
    offset, entries = _parse_header_locales(blob)
    # Add only fields which the original document caches; do not turn all strings into metadata.
    keys = dict.fromkeys(key for key, locale, value in entries)
    entries = [(key, locale, translations.get(key, value) if locale == 'zhCN' else value) for key, locale, value in entries]
    existing = {(key, locale) for key, locale, value in entries}
    for key in keys:
        if key in translations and (key, 'zhCN') not in existing:
            entries.append((key, 'zhCN', translations[key]))
    data = bytearray(struct.pack('<I', len(entries)))
    for key, locale, value in entries:
        key, value = key.encode('utf-8'), value.encode('utf-8')
        if len(key) > 65535 or len(value) > 65535:
            raise ValueError('DocumentHeader localized entry exceeds format limits')
        data.extend(struct.pack('<H', len(key)) + key + locale[::-1].encode('ascii') + struct.pack('<H', len(value)) + value)
    return _runtime_dependencies(blob[:offset] + data)

def _fix_side_objective_script(text, map_name):
    if map_name == 'ap_evacuation.sc2map':
        # The native AP load event deletes every Chrysalis when the reward
        # locations are unavailable. Keep the map objective on journey retries.
        remove_on_load = ('    TriggerAddEventGeneric(gt_ResearchObjectiveChrysalisRemove, '
                          'lib5BD4895D_gv_aP_Core_LOAD_FINISHED_EVENT);')
        if text.count(remove_on_load) != 1:
            raise ValueError('Unexpected Evacuation chrysalis cleanup trigger')
        return text.replace(remove_on_load, '    TriggerEnable(gt_ResearchObjectiveChrysalisRemove, false);')
    if map_name == 'ap_the_dig.sc2map':
        old = ('    gv_masteryObjectiveBasesDestroyed += 1;\n'
               '    TriggerExecute(gt_MasteryObjectiveDestroyProtossCreate, true, false);')
        if text.count(old) != 3:
            raise ValueError('Unexpected Dig base destruction handlers')
        return text.replace(old, old.replace('true, false','true, true') + '\n'
                            '    lib5BD4895D_gf_AP_Core_setObjectiveCounter(gv_masteryObjectiveDestroyProtossBases, gv_masteryObjectiveBasesDestroyed);')
    if map_name == 'ap_outbreak.sc2map':
        start = text.index('bool gt_ResearchObjectiveKilltheInfestorsUpdate_Func')
        end = text.index('void gt_ResearchObjectiveKilltheInfestorsUpdate_Init', start)
        block = text[start:end]
        old = '((UnitGetType(EventUnit()) == "Infestor") || (UnitGetType(EventUnit()) == "InfestorBurrowed"))'
        if block.count(old) != 1:
            raise ValueError('Outbreak infestor objective anchor changed')
        block = block.replace(old, '((EventUnit() == gv_infestor1) || (EventUnit() == gv_aP_Infestor))')
        text = text[:start] + block + text[end:]
        return text.replace('EventUnit() == UnitFromId(1110)', 'EventUnit() == gv_infestor1').replace(
            'EventUnit() == UnitFromId(927)', 'EventUnit() == gv_aP_Infestor')
    start = text.index('bool gt_WarpGatePowered_Func')
    end = text.index('void gt_WarpGatePowered_Init', start)
    block = text[start:end]
    old = '    }\n    else {\n        if ((lv_localWarpGatePoweredBool == true)) {'
    if block.count(old) != 1:
        raise ValueError('Spear of Adun warp gate objective anchor changed')
    block = block.replace(old, '    }\n    {\n        if ((lv_localWarpGatePoweredBool == true)) {')
    return text[:start] + block + text[end:]


def _supernova_spear_panel(text):
    stage_one = 'bool gt_StartGameStage1_Func ('
    first_objective = '    Wait(2.0, c_timeGame);\n    TriggerExecute(gt_ObjectiveCleartheLZCreateQ, true, false);'
    stage_two = '    UISetFrameVisible(PlayerGroupAll(), c_syncFrameTypeSupply, true);'
    if any(text.count(anchor) != 1 for anchor in (stage_one, first_objective, stage_two)):
        raise ValueError('Unexpected Supernova phase anchors')
    restore = """
void SupernovaRestoreSpearPanel (bool noBuild) {
    int player = gv_pLAYER01_USER;
    unit caster;
    if (!libABFE498B_gf_AP_Triggers_checkSoA(player, 0, noBuild)) { return; }
    caster = lib15EF4C78_gv_pM_SoAUnit[player];
    if (!UnitIsValid(caster) || !UnitIsAlive(caster)) {
        lib15EF4C78_gf_AP_Player_CreateSoAUnit(player);
    } else {
        lib15EF4C78_gf_PU_GPSetUnit(caster);
        lib15EF4C78_gf_ShowSpearofAdunUI(true, c_transitionDurationImmediate);
    }
}

"""
    text = text.replace(stage_one, restore + stage_one)
    text = text.replace(first_objective, first_objective.replace('\n', '\n    SupernovaRestoreSpearPanel(true);\n', 1))
    return text.replace(stage_two, stage_two + '\n    SupernovaRestoreSpearPanel(false);')



# Only patch active enemy replenishment. Narrative checks and allied groups keep their original semantics.
_VOID_TRACKED_SPAWN_GROUPS = {
    'ap_the_crucible': r'lv_(?:brakk|yagdra)AttackGroup',
    'ap_last_stand': r'gv_zergWanderers\.lv_unitGroups\[lv_index\]',
    'ap_evil_awoken': r'gv_s3FinalStretchEnemyGroup[12]',
    'ap_enemy_intelligence': r'gv_s3_FinalRoomZerg',
    'ap_night_terrors': r'gv_nydusUnloadedUnits|gv_terrazineTankLocations\[lp_terrazineTankIndex\]\.lv_protossClaimerWaveUnitGroup',
    'ap_trouble_in_paradise': r'gv_retaliationWave_WarpedInInfantry',
    'ap_the_moebius_factor': r'lv_spawnedUnits|lv_spawnGroup',
}
_VOID_CAP_READS = {
    'ap_the_crucible': r'\(lv_zerglingAmount - 4\)|lv_hydraRoachAmount|lv_ultraAmount|2',
    'ap_last_stand': r'gv_zergWanderers\.lv_\w+Counts\[lv_index\]',
    'ap_evil_awoken': r'gv_s2_GauntletUnitGroup_MaxCount|gv_s3ShadowIslandUnitCap|lv_(?:hybrid|zealot|stalker|archon)Cap',
    'ap_enemy_intelligence': r'40|4',
    'ap_night_terrors': r'lp_maxCount|lp_warpUnitMaxCount',
    'ap_trouble_in_paradise': r'gv_retaliationPrismZealotMax',
    'ap_the_moebius_factor': r'\((?:lv_qty[12]|1|libNtve_gf_DifficultyValueInt\([^()]+\)) \* lv_maxPacks\)',
    'ap_the_spear_of_adun': r'lp_maxCount',
    'ap_sudden_strike': r'lp_maxCount',
    'ap_dark_skies': r'lv_laneCaps\[lv_i\]',
    'ap_shatter_the_sky': r'gv_mutaSpawnMax',
    'ap_the_essence_of_eternity': r'gv_rageWaveUnitCap',
    'ap_amon_s_reach': r'lv_(?:zergling|hydralisk|roach)Cap',
    'ap_into_the_void': r'gv_narudRiftSpawnCap|gv_voidThrasherSummonedUnitCap',
    'ap_amon_s_fall': r'gv_voidChasm\[lv_index\]\.lv_unitCounts\[[1-5]\]',
    'ap_lab_rat': r'lp_limit',
    'ap_whispers_of_doom': r'50|3|2',
    'ap_supreme': r'4|7',
    'ap_in_utter_darkness': r'350',
    'ap_piercing_the_shroud': r'10',
    'ap_smash_and_grab': r'250',
}

def _void_spawn_overlay(text, map_id):
    groups = _VOID_TRACKED_SPAWN_GROUPS.get(map_id)
    if groups:
        filtered = re.compile(
            rf'UnitGroupCount\(UnitGroupFilter\(("[^"]+"|\w+|libNtve_gf_DifficultyValueUnitType\([^)]*\)), '
            rf'([^,]+), ({groups}), (UnitFilter\([^\n]+?\)), 0\), c_unitCountAlive\)'
        )
        text, replaced = filtered.subn(r'SpireVoidTrackedSpawnCount(\1, \2, \3, \4)', text)
        if not replaced:
            raise ValueError('Enemy replenishment groups changed in ' + map_id)
    if map_id == 'ap_whispers_of_doom':
        text, replaced = re.subn(
            r'UnitGroupCount\(UnitGroup\(("(?:Zergling|ZerglingBurrowed|Hydralisk|HydraliskBurrowed|Overseer|Mutalisk)"), '
            r'gv_p3_ZERG, RegionEntireMap\(\), (UnitFilter\([^\n]+?\)), 0\), c_unitCountAlive\)(?= < (?:50|3|2)\))',
            r'SpireVoidTrackedRegionSpawnCount(\1, gv_p3_ZERG, RegionEntireMap(), \2)', text
        )
        if replaced != 7:
            raise ValueError('Whispers of Doom replenishment groups changed')
    caps = _VOID_CAP_READS[map_id]
    if map_id == 'ap_last_stand':
        policy = re.compile(rf'({caps})(?= - SpireVoidTrackedSpawnCount\()')
        text, scaled = policy.subn(r'SpireVoidSpawnCap(\1)', text)
    else:
        def scale_line(line):
            scoped = {
                'ap_whispers_of_doom': 'SpireVoidTrackedRegionSpawnCount(',
                'ap_supreme': 'RegionFromId(66)',
                'ap_in_utter_darkness': 'gv_gGWavesUnitGroup',
                'ap_piercing_the_shroud': 'gv_zerglingUnitGroupPen01',
                'ap_smash_and_grab': 'gv_p2_ZERG, RegionEntireMap()',
            }.get(map_id)
            if scoped and scoped not in line:
                return line
            if map_id in {'ap_the_crucible', 'ap_enemy_intelligence'} and 'SpireVoidTrackedSpawnCount(' not in line:
                return line
            if not any(call in line for call in ('c_unitCountAlive)', 'SpireVoidTrackedSpawnCount(', 'SpireVoidTrackedRegionSpawnCount(', 'gf_VoidChasmSpawnedCount(')):
                return line
            policy = rf'(?P<op>(?<![=])<=|>=|<) (?P<cap>{caps})(?=[) ;])'
            def scale(match):
                op, cap = match['op'], match['cap']
                if op == '<=' and not line.strip().startswith('if (!'):
                    return f'< SpireVoidSpawnCap({cap} + 1)'
                return f'{op} SpireVoidSpawnCap({cap})'
            line = re.sub(policy, scale, line)
            if map_id == 'ap_amon_s_reach':
                line = re.sub(rf'({caps})(?= - UnitGroupCount)', r'SpireVoidSpawnCap(\1)', line)
            return line
        lines = [scale_line(line) for line in text.splitlines(keepends=True)]
        scaled = sum('SpireVoidSpawnCap(' in line for line in lines)
        text = ''.join(lines)
    if not scaled:
        raise ValueError('Enemy replenishment caps changed in ' + map_id)
    return text

# If the next statement consumes the whole group, pass the combined batch directly.
# Other triggers rely on the engine's last-created state and must make one native call.
_VOID_MAP_CREATE = (
    r'(?m)^(?P<indent>[ \t]*)(?P<create>UnitCreate|libNtve_gf_CreateUnitsWithDefaultFacing|'
    r'libNtve_gf_CreateUnitsAtPoint2|libNtve_gf_UnitCreateFacingPoint)\((?P<args>[^\r\n]*)\);\r?\n'
)
_VOID_GROUP_CREATION = re.compile(
    _VOID_MAP_CREATE + r'(?P<gap>(?:[ \t]*(?://[^\r\n]*)?\r?\n)*)'
    r'(?P<use>(?P=indent)(?!//)[^\r\n]*\bUnitLastCreatedGroup\(\)[^\r\n]*;)'
)
_VOID_GROUP_RECEIVER = re.compile(
    r'^\s*(?:\w+(?:\[[^\]]+\]|\.\w+)*\s*(?:\+?=)(?!=)|'
    r'(?:AIAttackWaveUseGroup|AISetGroup\w*|UnitGroup\w+|lib\w+_gf_(?:CreateDropPod|AddUnitGroupToUnitGroup)|'
    r'gf_AttackwithUnburrowingUnits)\()'
)
_VOID_NEXT_STATEMENT = re.compile(r'(?:\s|//[^\n]*\n)*([^\r\n]*)')
_VOID_MAP_COMPANION = re.compile(r'^(?:ai[0-9a-f]{8}|SpireEssenceRace)\.galaxy$', re.IGNORECASE)
_VOID_FUNCTION = re.compile(r'(?ms)^(?P<head>(?:bool|void) \w+\s*\([^\n]*\) \{\n)(?P<body>.*?)(?=^\})')


def _void_native_rift_waves(text):
    def patch(match):
        body = match['body']
        if 'auto_gf_IntroVoidRiftEventSpawning_TriggerFunc' in match['head']:
            first = '    UnitGroupAdd(gv_cinematicTempUnits, UnitLastCreated());'
            if body.count(first) != 1:
                raise ValueError('The Host introduction rift changed')
            return match['head'] + body.replace('UnitLastCreated()', 'lv_unit').replace(
                first.replace('UnitLastCreated()', 'lv_unit'), '    lv_unit = UnitLastCreated();\n' +
                first.replace('UnitLastCreated()', 'lv_unit'))
        requests = r'(?m)^(\s*)AIAttackWaveAddUnits(4?)\(([^\r\n]+)\);'
        if not re.search(requests, body):
            return match[0]
        sends = r'(?m)^([ \t]*)AIAttackWaveSend\((\w+), ([^\r\n]+)\);'
        owners = set(re.findall(r'AIAttackWaveSend\((\w+),', body))
        if len(owners) != 1:
            raise ValueError('Void rift wave owner changed: ' + match['head'].strip())
        owner = owners.pop()
        body = re.sub(requests, lambda m: (
            f"{m[1]}SpireVoidHostRiftAdd{'Four' if m[2] else 'Difficulty'}({owner}, {m[3]}, spireRiftBatch);"
        ), body)
        if 'WaveLastCreated()' in body:
            local = '    wave spireRiftWave;\n'
            lhs = 'spireRiftWave = '
            body = body.replace('WaveLastCreated()', 'spireRiftWave')
        else:
            local = lhs = ''
        destination = 'PointFromId(1521)' if 'gf_AddUnitsAndSendBigWave' in match['head'] else 'null'
        body = re.sub(sends, lambda m: (
            f"{m[1]}{lhs}SpireVoidHostRiftSend({m[2]}, {m[3]}, spireRiftBatch, {destination});"
            f"\n{m[1]}spireRiftBatch = UnitGroupEmpty();"
        ), body)
        return match['head'] + '    unitgroup spireRiftBatch = UnitGroupEmpty();\n' + local + body

    text = _VOID_FUNCTION.sub(patch, text)
    shade = '    UnitBehaviorAdd(EventUnitProgressUnit(), "VoidShade", EventUnit(), 1);'
    return text.replace(shade, '    if (UnitIsAlive(EventUnitProgressUnit())) {\n' +
                        '    ' + shade + '\n        SpireVoidHostRiftRemember(EventUnitProgressUnit());\n    }')


def _void_into_rift_spawns(text):
    create = re.compile(
        r'(?m)^(?P<indent>[ \t]*)libNtve_gf_CreateUnitsWithDefaultFacing'
        r'\(1, (?P<args>[^\n]+)\);\n(?P=indent)'
        r'UnitCreateEffectUnit\((?P<anchor>[^,]+), "VoidRiftTrainSet", UnitLastCreated\(\)\);\n'
        r'(?P<follow>(?:(?P=indent)[^\n]*UnitLastCreated(?:Group)?\(\)[^\n]*\n)+)'
    )

    def patch(match):
        body, count = create.subn(
            lambda m: (
                f"{m['indent']}spireRiftBirth = SpireVoidSpawnFromNativeRift({m['anchor']}, {m['args']});\n"
                + m['follow'].replace(
                    'gf_S1ActivateGenericEnemyScriptedAI(UnitLastCreated());',
                    'if (UnitGroupCount(spireRiftBirth,c_unitCountAlive) > 0) { '
                    'if (spireVoidActive) { SpireVoidWatchAssault(spireRiftBirth,gv_pLAYER_01_USER,null,null,3); } '
                    'else { gf_S1ActivateGenericEnemyScriptedAI(UnitGroupUnitFromEnd(spireRiftBirth,1)); } }'
                ).replace('UnitLastCreatedGroup()', 'spireRiftBirth')
            ), match['body']
        )
        if match['head'].startswith('void gf_NarudRiftSpawnUnitType '):
            launch = ('        AIAttackWaveUseGroup(gv_pLAYER_04_NARUD, lv_attackGroup);')
            if body.count(launch) != 1:
                raise ValueError('Narud rift dispatch changed')
            body = body.replace('            AIAttackWaveSetTargetPoint(gv_pLAYER_04_NARUD, PointFromId(444));',
                '            AIAttackWaveSetTargetPoint(gv_pLAYER_04_NARUD, PointFromId(444));\n'
                '            SpireVoidWatchAssault(lv_attackGroup,gv_pLAYER_01_USER,null,PointFromId(444),8);')
            body = body.replace('            AIAttackWaveSetTargetPoint(gv_pLAYER_04_NARUD, PointFromId(445));',
                '            AIAttackWaveSetTargetPoint(gv_pLAYER_04_NARUD, PointFromId(445));\n'
                '            SpireVoidWatchAssault(lv_attackGroup,gv_pLAYER_01_USER,null,PointFromId(445),8);')
            create_group = ('            libNtve_gf_CreateUnitsWithDefaultFacing(1, lp_unitType, 0, gv_pLAYER_04_NARUD, lv_attackGatherPoint);\n'
                            '            UnitGroupAdd(lv_attackGroup, UnitLastCreated());\n'
                            '            UnitGroupAdd(gv_narudRiftSpawnGroup, UnitLastCreated());')
            if body.count(create_group) != 1:
                raise ValueError('Narud rift spawn changed')
            body = body.replace(create_group,
                '            spireRiftBirth = SpireVoidCreateCappedWaveBatch(1,lp_unitType,gv_pLAYER_04_NARUD,lv_attackGatherPoint,gv_narudRiftSpawnGroup,gv_narudRiftSpawnCap);\n'
                '            UnitGroupAddUnitGroup(lv_attackGroup,spireRiftBirth);\n'
                '            UnitGroupAddUnitGroup(gv_narudRiftSpawnGroup,spireRiftBirth);')
            count += 1
        if not count:
            return match[0]
        return match['head'] + '    unitgroup spireRiftBirth;\n' + body

    return _VOID_FUNCTION.sub(patch, text)


def _void_gates_nydus(text):
    guards = re.compile(
        r'libNtve_gf_CreateUnitsAtPoint2\(1, ("\w+"), 0, gv_p10_ZERG_WHITEHIVE, '
        r'UnitGetPosition\((gv_nydusOBJ0[123])\)\);\r?\n'
        r'[ \t]*AISetUnitScriptControlled\(UnitLastCreated\(\), true\);'
    )
    text, count = guards.subn(lambda m: (
        f'SpireVoidNydusBatch({m[2]}, {m[1]}, 1, libNtve_gf_DifficultyValueInt(9, 9, 11, 12), true);'
    ), text)
    if count != 9:
        raise ValueError('Gates of Hell objective worm production changed')
    legacy_gate = (
        r'if \(!\(\(UnitGroupCount\(UnitGroup\("Zergling", gv_p10_ZERG_WHITEHIVE, '
        r'RegionFromId\((?:74|73|61)\), [^\r\n]+ <= libNtve_gf_DifficultyValueInt\(4, 4, 6, 6\)\)\)\) \{'
    )
    text, gates = re.subn(legacy_gate, lambda m: 'if (!spireVoidActive && ' + m[0][4:], text)
    if gates != 3:
        raise ValueError('Gates of Hell objective worm formation gates changed')
    original = ('libNtve_gf_CreateUnitsAtPoint2(lv_packSize, lv_type, 0, lv_player, UnitGetPosition(lv_nydusWorm));\n'
                '                libNtve_gf_AddUnitGroupToUnitGroup(UnitLastCreatedGroup(), lv_waveUnits);')
    updated = ('UnitGroupAddUnitGroup(lv_waveUnits, SpireVoidNydusBatch(lv_nydusWorm, lv_type, '
               'lv_packSize, 2 * lv_packs * lv_packSize, false));')
    if text.count(original) != 1:
        raise ValueError('Gates of Hell roaming worm production changed')
    send = ('        AIAttackWaveSetTargetPlayer(gv_p10_ZERG_WHITEHIVE, PlayerGroupSingle(gv_p01_USER));\n'
            '        AIAttackWaveUseGroup(gv_p10_ZERG_WHITEHIVE, lv_waveUnits);\n'
            '        AIAttackWaveSend(gv_p10_ZERG_WHITEHIVE, 0, false);')
    if text.count(send) != 1:
        raise ValueError('Gates of Hell roaming worm dispatch changed')
    return text.replace(original, updated).replace(send,
        '        if (UnitGroupCount(lv_waveUnits, c_unitCountAlive) > 0) {\n'
        '            SpireVoidWatchAssault(lv_waveUnits,gv_p01_USER,null,null,6);\n'
        + ''.join('    ' + line + '\n' for line in send.splitlines()) + '        }')


def _void_essence_stream(text):
    def patch(match):
        if 'auto_gf_S2_SpawnStreamingWaveUnit_TriggerFunc' not in match['head']:
            return match[0]
        body = match['body']
        old = '        libNtve_gf_CreateUnitsAtPoint2(lp_qTY, lp_uNIT_TYPE, 0, lp_pLAYER, lp_sPAWN_POINT);'
        if body.count(old) != 1 or body.count('UnitLastCreatedGroup()') != 5:
            raise ValueError('The Essence of Eternity stream production changed')
        new = '''        if (spireVoidActive) {
            if (lp_sPAWN_POINT == PointFromId(358)) { spireRiftStock = gv_rageWaveGroup[1]; }
            else if (lp_sPAWN_POINT == PointFromId(359)) { spireRiftStock = gv_rageWaveGroup[2]; }
            else if (lp_sPAWN_POINT == PointFromId(357)) { spireRiftStock = gv_rageWaveGroup[3]; }
            else if (lp_sPAWN_POINT == PointFromId(356)) { spireRiftStock = gv_rageWaveGroup[4]; }
            if (spireRiftStock != null) {
                lp_qTY = MinI(lp_qTY, SpireVoidSpawnCap(gv_rageWaveUnitCap) - SpireVoidLiveStock(spireRiftStock, c_playerAny));
            }
            if (SpireVoidHostile(lp_pLAYER)) { lp_qTY = SpireVoidSpecialSpawnRoom(lp_qTY); }
            if (lp_qTY <= 0) { return true; }
        }
        spireRiftBatch = SpireVoidCreateWaveBatch(lp_qTY, lp_uNIT_TYPE, 0, lp_pLAYER, lp_sPAWN_POINT, 0.0, 2, true);
        if (SpireVoidHostile(lp_pLAYER)) { SpireVoidTrackSpecialGroup(spireRiftBatch); }'''
        dispatch = '        AIAttackWaveSend(lp_pLAYER, FixedToInt(lp_dELAY), false);'
        body = body.replace(dispatch, '        SpireVoidWatchAssault(spireRiftBatch,APRG_GetPrimaryPlayer(),'
                            'gv_kERRIGAN,null,MaxI(8,FixedToInt(lp_dELAY) + 5));\n' + dispatch)
        return (match['head'] + '    unitgroup spireRiftStock;\n    unitgroup spireRiftBatch;\n'
                + body.replace(old, new).replace('UnitLastCreatedGroup()', 'spireRiftBatch'))

    updated = _VOID_FUNCTION.sub(patch, text)
    if updated == text:
        raise ValueError('The Essence of Eternity stream trigger missing')
    return updated


def _void_amon_chasms(text):
    remember = '    UnitGroupAdd(spireAmonRiftStock[index][role], u);'
    stock = 'unitgroup[8][13] spireAmonRiftStock;'
    if text.count(remember) != 1 or text.count(stock) != 1:
        raise ValueError("Amon's Fall chasm stock registration changed")
    text = text.replace(stock, stock + '\nunitgroup[8][13] spireAmonRiftLive;')
    text = text.replace('SpireAmonRiftRole(UnitGetType(', 'SpireAmonRiftRole(SpireVoidMissionOriginalType(')
    text = text.replace(remember, remember + '''
    if (spireAmonRiftLive[index][role] == null) { spireAmonRiftLive[index][role] = UnitGroupEmpty(); }
    UnitGroupAdd(spireAmonRiftLive[index][role],u);''')
    entry = 'void gf_OrderVoidChasmtoSpawnUnit (int lp_index, int lp_unitType) {'
    helper = '''void SpireAmonChasmCreate(int index, int role, string kind) {
    unit chasm = gv_voidChasm[index].lv_unit;
    int owner = UnitGetOwner(chasm);
    int cap = 1;
    int slot = 1;
    unitgroup waveUnits;
    unit created;
    point at;
    if (!UnitIsAlive(chasm)) { return; }
    if (role != ge_PRESET_ShadowUnit_ShadowOverseer) {
        cap = 0;
        while (slot <= 5 && cap == 0) {
            if (gv_voidChasm[index].lv_unitTypes[slot] == role) {
                cap = SpireVoidSpawnCap(gv_voidChasm[index].lv_unitCounts[slot]);
            }
            slot = slot + 1;
        }
    }
    if (cap == 0 || (spireAmonRiftLive[index][role] != null && SpireVoidLiveStock(spireAmonRiftLive[index][role],owner) >= cap)) { return; }
    if (SpireVoidSpecialSpawnRoom(1) == 0) { return; }
    at = RegionRandomPoint(gv_voidChasm[index].lv_spawnRegion);
    waveUnits = SpireVoidCreateWaveBatch(1,kind,0,owner,at,0.0,2,false);
    created = UnitGroupUnitFromEnd(waveUnits,1);
    if (created == null) { return; }
    SpireVoidTrackSpecialGroup(waveUnits);
    SpireAmonRiftRemember(index,role,created);
    UnitSetCustomValue(created,0,2.0);
    AISetUnitScriptControlled(created,true);
    UnitGroupAdd(gv_voidChasm[index].lv_spawnedUnits,created);
    UnitCreateEffectUnit(chasm,"UmbraSpireSpawnShadowOfTheVoidCUSet",created);
    if (UnitHasBehavior(created,"Precursor")) { UnitBehaviorSetDurationRemaining(created,"Precursor",4.0); }
    libNtve_gf_AICast(created,OrderTargetingPoint(AbilityCommand("attack",0),RegionRandomPoint(gv_voidChasm[index].lv_spawnRegion)));
}

'''
    if text.count(entry) != 1:
        raise ValueError("Amon's Fall chasm entry changed")
    text = text.replace(entry, helper + entry)
    native = (
        r'(?m)^        (UnitIssueOrder\(gv_voidChasm\[lp_index\]\.lv_unit, '
        r'OrderTargetingPoint\(AbilityCommand\("UmbraSpireSpawnShadowOfTheVoid(\w+)",[^\r\n]+);$'
    )
    text, count = re.subn(native, lambda m: (
        '        if (spireVoidActive && SpireVoidHostile(UnitGetOwner(gv_voidChasm[lp_index].lv_unit))) {\n'
        f'            SpireAmonChasmCreate(lp_index, lp_unitType, "{m[2]}");\n'
        '        }\n        else {\n'
        f'            {m[1]};\n'
        '        }'
    ), text)
    if count != 13:
        raise ValueError("Amon's Fall native chasm spells changed")
    dispatch = '    AIAttackWaveUseGroup(gv_pLAYER_04_AMON, lv_attackGroup);'
    if text.count(dispatch) != 1:
        raise ValueError("Amon's Fall chasm dispatch changed")
    return text.replace(dispatch,
        '    SpireVoidWatchAssault(lv_attackGroup,gv_voidChasm[lp_index].lv_currentTarget,null,null,10);\n' + dispatch)


def _void_campaign_nydus(text, map_id):
    def replace_once(source, anchor, value):
        if source.count(anchor) != 1:
            raise ValueError('Nydus spawn anchor changed in ' + map_id)
        return source.replace(anchor, value)

    if map_id == 'ap_all_in':
        def all_in(match):
            if not match['head'].startswith('void gf_SpawnUnitsFromNydus '):
                return match[0]
            body = match['body']
            create = ('    libNtve_gf_UnitCreateFacingPoint(lp_qty, lp_type, 0, gv_pLAYER_ZERG_MAIN, '
                      'libNtve_gf_PointOffsetTowardsPoint(UnitGetPosition(lp_nydus), 1.0, UnitGetPosition(gv_artifact)), UnitGetPosition(gv_artifact));')
            new = '''    if (!UnitIsAlive(lp_nydus)) { return; }
    if (spireVoidActive) {
        spireNydusStock = SpireVoidNydusStock(lp_nydus);
        lp_qty = SpireVoidSpecialSpawnRoom(SpireVoidLimitSpawnBatch(lp_qty,29,spireNydusStock));
        if (lp_qty <= 0) { return; }
    }
    auto56D3AD49_g = SpireVoidCreateFacingPointBatch(lp_qty, lp_type, 0, gv_pLAYER_ZERG_MAIN, libNtve_gf_PointOffsetTowardsPoint(UnitGetPosition(lp_nydus), 1.0, UnitGetPosition(gv_artifact)), UnitGetPosition(gv_artifact), true);
    if (spireNydusStock != null) {
        UnitGroupAddUnitGroup(spireNydusStock,auto56D3AD49_g);
        SpireVoidTrackSpecialGroup(auto56D3AD49_g);
    }'''
            body = replace_once(body, create + '\n    auto56D3AD49_g = UnitLastCreatedGroup();', new)
            body = replace_once(body, 'AISetGroupSuicide(UnitLastCreatedGroup(), true);',
                                'AISetGroupSuicide(auto56D3AD49_g, true);\n'
                                '    SpireVoidWatchAssault(auto56D3AD49_g,APRG_GetPrimaryPlayer(),gv_artifact,null,5);')
            return match['head'] + '    unitgroup spireNydusStock;\n' + body

        updated = _VOID_FUNCTION.sub(all_in,text)
        if updated == text:
            raise ValueError('All In Nydus production missing')
        return updated
    if map_id == 'ap_belly_of_the_beast':
        text = replace_once(text, 'UnitGroupCount(gv_nydusSpawnedCreatures, c_unitCountAlive) < 60',
                            'UnitGroupCount(gv_nydusSpawnedCreatures, c_unitCountAlive) < SpireVoidSpawnCap(60)')
        text = replace_once(text, 'UnitGroupCount(gv__2NydusKillTeamSwarmlings, c_unitCountAlive) < 40',
                            'UnitGroupCount(gv__2NydusKillTeamSwarmlings, c_unitCountAlive) < SpireVoidSpawnCap(40)')
        text = replace_once(text, 'autoABAA533D_n = gv__2NydusKillTeamSwarmlingSpawnAmt;',
                            'autoABAA533D_n = SpireVoidLimitSpawnBatch(gv__2NydusKillTeamSwarmlingSpawnAmt,40,gv__2NydusKillTeamSwarmlings);')
        anchor = ('libNtve_gf_CreateUnitsAtPoint2(lv_countperpack, lv_type, 0, gv_p2_ZERG, PointWithOffsetPolar(UnitGetPosition(lv_unit), 0.5, 270.0));'
                  '\n                auto641429F7_g = UnitLastCreatedGroup();')
        return replace_once(text, anchor,
                            'auto641429F7_g = SpireVoidCreateCappedWaveBatch(lv_countperpack, lv_type, gv_p2_ZERG, '
                            'PointWithOffsetPolar(UnitGetPosition(lv_unit), 0.5, 270.0), gv_nydusSpawnedCreatures, 60);\n'
                            '                SpireVoidWatchAssault(auto641429F7_g,gv_p1_USER,null,null,8);')
    if map_id == 'ap_whispers_of_doom':
        def whispers(match):
            if not match['head'].startswith('bool gt_NydusSpawnRumble_Func '):
                return match[0]
            body = match['body'].replace('UnitLastCreatedGroup()', 'spireNydusBatch')
            pattern = (r'libNtve_gf_CreateUnitsAtPoint2\((7, "Zergling"|1, "Roach"), 0, gv_p3_ZERG, '
                       r'(PointWithOffsetPolar\(UnitGetPosition\(lv_nydusUnit\), 0.5, 270.0\))\);')
            body, count = re.subn(pattern, r'spireNydusBatch = SpireVoidCreateCappedWaveBatch(\1, gv_p3_ZERG, \2, gv_nydusTotalSpawnlings, 50);', body)
            if count != 2:
                raise ValueError('Whispers of Doom Nydus reinforcement changed')
            launch = '            libNtve_gf_AddUnitGroupToUnitGroup(spireNydusBatch, gv_nydusTotalSpawnlings);'
            body = body.replace(launch, launch + '\n'
                '            SpireVoidWatchAssault(spireNydusBatch,APRG_GetPrimaryPlayer(),null,RegionGetCenter(RegionFromId(127)),7);')
            return match['head'] + '    unitgroup spireNydusBatch;\n' + body

        updated = _VOID_FUNCTION.sub(whispers,text)
        if updated == text:
            raise ValueError('Whispers of Doom Nydus production missing')
        return updated
    transport = (r'gv_nydusWorms\[lv_i\]\.lv_unit' if map_id == 'ap_flashpoint' else r'lv_nydusWorm')
    pattern = (rf'(?m)^(?P<indent>[ \t]*)UnitCargoCreate\((?P<args>{transport}, [^\r\n]+)\);\n'
               r'(?P<groups>(?:(?P=indent)UnitGroupAddUnitGroup\([^\n]+, UnitCargoLastCreatedGroup\(\)\);\n)+)')

    def nydus_cargo(match):
        args = match['args']
        if map_id == 'ap_flashpoint':
            start = args.index('libNtve_gf_DifficultyValueInt(')
            args = args[:start] + 'SpireVoidSpawnCap(' + args[start:] + ')'
        group_lines = match['groups'].splitlines(keepends=True)
        if len(group_lines) == 1:
            return group_lines[0].replace('UnitCargoLastCreatedGroup()', f'SpireVoidCreateNydusCargo({args})')
        first = re.fullmatch(r'\s*UnitGroupAddUnitGroup\((\w+), UnitCargoLastCreatedGroup\(\)\);\n', group_lines[0])
        if first is None or len(group_lines) != 2:
            raise ValueError('Unexpected Nydus cargo group readers in ' + map_id)
        return (f"{match['indent']}spireNydusCargo = SpireVoidCreateNydusCargo({args});\n"
                + match['groups'].replace('UnitCargoLastCreatedGroup()', 'spireNydusCargo'))

    text, count = re.subn(pattern, nydus_cargo, text)
    if map_id == 'ap_flashpoint':
        if count != 2:
            raise ValueError('Flashpoint Nydus cargo changed')
    else:
        if count != 3:
            raise ValueError("Amon's Reach Nydus cargo changed")
        anchor = 'bool auto_gf_CreateNydusWormAtPoint_TriggerFunc (bool testConds, bool runActions) {'
        text = replace_once(text, anchor, anchor + '\n    unitgroup spireNydusCargo;')
        unload = '            UnitIssueOrder(lv_nydusWorm, Order(AbilityCommand("NydusWormTransport", 1)), c_orderQueueReplace);'
        text = replace_once(text, unload, unload + '\n'
            '            SpireVoidWatchAssault(lv_attackGroup,gv_pLAYER_01_USER,null,RegionGetCenter(lp_cargoAttackTarget),7);')
    return text


_VOID_CAMPAIGN_NYDUS = frozenset({'ap_all_in','ap_belly_of_the_beast','ap_whispers_of_doom','ap_flashpoint','ap_amon_s_reach'})


def _void_leviathan_spawns(text, map_id):
    if map_id == 'ap_shatter_the_sky':
        old = 'auto628E72CC_n = lv_mutaSpewSize;'
        new = ('auto628E72CC_n = SpireVoidLimitSpawnBatch(lv_mutaSpewSize, gv_mutaSpawnMax, '
               'gv_mutaDefenders[FixedToInt(UnitGetCustomValue(lp_spawner, 0))]);')
        if text.count(old) != 1:
            raise ValueError('Shatter the Sky vent burst size changed')
        text = text.replace(old,new)
    groups = r'gv_leviathan(?:Mutas|BLords|MutaGroup)'
    text, count = re.subn(
        rf'(UnitGroupCount\({groups}, c_unitCountAlive\) < )(libNtve_gf_DifficultyValueInt\([^()]+\))',
        r'\1SpireVoidSpawnCap(\2)', text,
    )
    if count != (1 if map_id == 'ap_shatter_the_sky' else 2):
        raise ValueError('Leviathan summon caps changed in ' + map_id)
    return text


def _void_register_ai_stock(text, objects):
    from xml.etree import ElementTree as ET

    if not objects.is_file():
        return text
    roles = set()
    for placed in ET.parse(objects).iter('ObjectUnit'):
        owner, kind = placed.get('Player', '0'), placed.get('UnitType', '')
        if owner.isdecimal() and 0 < int(owner) < 16 and re.fullmatch(r'[A-Za-z0-9_]+', kind):
            if any(entry.get('Value', '0') != '0' for entry in placed.findall('AIRebuild')):
                roles.add((int(owner), kind))
    if not roles:
        return text
    return re.sub(
        r'(?m)^([ \t]*)InitCustomAI\(\);',
        lambda m: '\n'.join(
            [f'{m[1]}SpireVoidRegisterAIStock({owner}, "{kind}");' for owner, kind in sorted(roles)] + [m[0]]
        ), text, count=1
    )


_VOID_TIMED_ASSAULT_MAPS = frozenset({
    'ap_the_host', 'ap_death_from_above', 'ap_planetfall', 'ap_steps_of_the_rite',
    'ap_rak_shir', 'ap_salvation', 'ap_old_soldiers', 'ap_hand_of_darkness',
    'ap_forbidden_weapon', 'ap_harbinger_of_oblivion', 'ap_temple_of_unification',
    'ap_shatter_the_sky',
})

_VOID_SCRIPTED_DEFENSE_WAVES = {
    'ap_the_crucible': ('    lv_attackGroup = lp_attackGroup;', 'lv_attackGroup'),
    'ap_last_stand': ('    autoCBCCB96B_g = gv_nextAttackWave[lp_region];', 'gv_nextAttackWave[lp_region]'),
}


_VOID_PHASE_ASSAULT_MAPS = {
    'ap_maw_of_the_void': (
        'gt_ObjectiveRipFieldGeneratorsUpdate_Func', '    TriggerExecute(gt_ObjectiveRipFieldGeneratorsCreateQ, true, false);',
        '    if (gv_destroyedRipGenerators > 0) { SpireVoidUnlockAssaultAfter(90); }', False),
    'ap_supernova': (
        'gt_TransmissionP04BaseDestroyedQ_Func',
        '    lib5BD4895D_gf_AP_Core_collectLocationUpdateObjective(gv_LOCATION_ID_MIDDLE_BASE);',
        '    SpireVoidUnlockAssaultAfter(120);', False),
    'ap_engine_of_destruction': (
        'gt_P04BaseDestroyed_Func', '        gv_baseDestroyedP04 = true;',
        '        SpireVoidUnlockAssaultAfter(90);', False),
    'ap_templar_s_charge': (
        'gt_IntroCleanup_Func', '    return true;',
        '    SpireVoidUnlockAssaultAfter(180);', True),
    'ap_unsealing_the_past': (
        'gt_MidCleanup_Func', '    libVCMI_gf_CinematicModeCampaign(false, lv_fadeDuration, false);',
        '    SpireVoidUnlockAssaultAfter(180);', False),
}


def _void_phase_assault(text, map_id):
    function, anchor, action, air_only = _VOID_PHASE_ASSAULT_MAPS[map_id]
    text = text.replace('\r\n', '\n')

    def patch(match):
        if not match['head'].startswith(f'bool {function} '):
            return match[0]
        body = match['body']
        if anchor == '    return true;':
            if not body.rstrip().endswith(anchor.strip()):
                raise ValueError('Void Curse intro cleanup exit changed in ' + map_id)
            before, _, after = body.rpartition(anchor)
            body = before + action + '\n' + anchor + after
        else:
            if body.count(anchor) != 1:
                raise ValueError('Void Curse assault unlock anchor changed in ' + map_id)
            body = body.replace(anchor, anchor + '\n' + action)
        return match['head'] + body

    patched = _VOID_FUNCTION.sub(patch, text)
    if patched == text or patched.count('    InitTriggers();') != 1:
        raise ValueError('Void Curse assault phase initialization changed in ' + map_id)
    return patched.replace('    InitTriggers();',
                           f'    SpireVoidSetAssaultPhase({str(air_only).lower()});\n    InitTriggers();')


def _void_assault_policy(text, map_id):
    if map_id in _VOID_PHASE_ASSAULT_MAPS:
        return _void_phase_assault(text, map_id)
    scripted = map_id in _VOID_SCRIPTED_DEFENSE_WAVES
    if map_id in _VOID_TIMED_ASSAULT_MAPS:
        policy = '180, false, false'
    elif scripted:
        policy = '0, true, true'
    elif map_id == 'ap_in_utter_darkness':
        policy = '0, true, false'
    else:
        return text
    entry = '    InitTriggers();'
    if text.count(entry) != 1:
        raise ValueError('Void Curse assault policy initialization changed in ' + map_id)
    text = text.replace(entry, f'    SpireVoidSetAssaultPolicy({policy});\n' + entry)
    if scripted:
        dispatch, group = _VOID_SCRIPTED_DEFENSE_WAVES[map_id]
        if text.count(dispatch) != 1:
            raise ValueError('Void Curse defense dispatch changed in ' + map_id)
        reinforcement = f'    SpireVoidReinforceScriptedDefense({group});'
        if map_id == 'ap_the_crucible':
            text = text.replace(dispatch, dispatch + '\n' + reinforcement)
        else:
            text = text.replace(dispatch, reinforcement + '\n' + dispatch)
    return text


def _void_wave_production(text, map_id, *, companion=False):
    if not companion:
        text = _void_assault_policy(text, map_id)
    if map_id == 'ap_the_host' or (map_id == 'ap_into_the_void' and companion):
        text = _void_native_rift_waves(text.replace('\r\n', '\n'))
    if map_id == 'ap_into_the_void' and not companion:
        text = _void_into_rift_spawns(text.replace('\r\n', '\n'))
    if map_id == 'ap_gates_of_hell' and not companion:
        text = _void_gates_nydus(text.replace('\r\n', '\n'))
    if map_id == 'ap_the_essence_of_eternity' and not companion:
        text = _void_essence_stream(text.replace('\r\n', '\n'))
    if map_id == 'ap_amon_s_fall' and not companion:
        text = _void_amon_chasms(text.replace('\r\n', '\n'))
    if map_id in _VOID_CAMPAIGN_NYDUS and not companion:
        text = _void_campaign_nydus(text.replace('\r\n', '\n'), map_id)
    if map_id in {'ap_shatter_the_sky', 'ap_all_in'} and not companion:
        text = _void_leviathan_spawns(text, map_id)
    def batch(match, mixed):
        args = match['args']
        if match['create'] == 'libNtve_gf_UnitCreateFacingPoint':
            return f'SpireVoidCreateFacingPointBatch({args}, {str(mixed).lower()})'
        if match['create'] == 'libNtve_gf_CreateUnitsWithDefaultFacing':
            args += ', 0.0, 1'
        elif match['create'] == 'libNtve_gf_CreateUnitsAtPoint2':
            args += ', 0.0, 2'
        else:
            args += ', 0'
        return f'SpireVoidCreateWaveBatch({args}, {str(mixed).lower()})'

    def group(match):
        use = match['use']
        if (use.count('UnitLastCreatedGroup()') != 1 or 'UnitLastCreated()' in use
                or not _VOID_GROUP_RECEIVER.match(use)):
            return match[0]
        # A second nearby reader still needs the engine's original last-created group.
        pos = match.end()
        while (line := _VOID_NEXT_STATEMENT.match(text, pos))[1]:
            statement = line[1].strip()
            if statement.startswith(('}', 'UnitCreate(', 'libNtve_gf_CreateUnits', 'libNtve_gf_UnitCreateFacingPoint')):
                break
            if 'UnitLastCreated' in statement:
                return match[0]
            if '(' in statement:
                break
            pos = line.end()
        return match['gap'] + use.replace('UnitLastCreatedGroup()', batch(match, True))

    text = _VOID_GROUP_CREATION.sub(group, text)
    text = re.sub(_VOID_MAP_CREATE, lambda m: f"{m['indent']}{batch(m, False)};\n", text)
    text = re.sub(r'(?m)^([ \t]*)UnitCargoCreate\(', r'\1SpireVoidCreateCargo(', text)
    text = re.sub(r'(?m)^([ \t]*)AIAddBully\(', r'\1SpireVoidAddAIBully(', text)
    text = re.sub(r'(?m)^([ \t]*)UnitIssueOrder\((?=[^\r\n]*AbilityCommand\("(?:SuperWarpGateTrain(?:Void)?|VoidRiftTrain)",)',
                  r'\1SpireVoidProductionOrder(', text)
    if map_id == 'ap_outbreak':
        empty = '    gv_infestedStructureGroup = UnitGroupEmpty();'
        opening = '    TriggerEnable(gt_ShowRemainingInfestedStructures, true);'
        register = '    SpireVoidSetRiftMissionBuildings(gv_infestedStructureGroup);'
        if text.count(empty) != 1 or text.count(opening) != 1:
            raise ValueError('Outbreak initial infestation trigger changed')
        text = text.replace(empty, empty + '\n' + register, 1)
        text = text.replace(opening, register + '\n' + opening, 1)
        text, changed = re.subn(
            r'(?m)^(    gv_infestedStructureGroup = UnitGroup\([^\r\n]+;)\r?$',
            r'\1\n    SpireVoidSetRiftMissionBuildings(gv_infestedStructureGroup);', text
        )
        if changed != 1:
            raise ValueError('Outbreak infestation building group changed')
    # Mission counters and scripted orders may still look up the original type.
    text = re.sub(r'\bUnitGroup(Filter)?\((?!null\s*,)',
                  lambda m: 'SpireVoidMissionGroup' + (m[1] or '') + '(', text)
    text = re.sub(r'\bUnitGetType\((\w+|\w+\(\w*\))\)\s*(==|!=)\s*("[^"\n]+")',
                  lambda m: ('!' if m[2] == '!=' else '') + f'SpireVoidMissionTypeMatches({m[1]}, {m[3]})',
                  text)
    return text

def compiled_map(source, maps_root):
    source, maps_root = Path(source).resolve(), Path(maps_root).resolve()
    assert source.is_relative_to(maps_root / 'ArchipelagoCampaign')
    relative = source.relative_to(maps_root / 'ArchipelagoCampaign')
    target = maps_root / 'SlayZhCNRuntime' / relative
    assert target.is_relative_to(maps_root / 'SlayZhCNRuntime')
    mods = maps_root.parent / 'Mods'
    for mod in sorted(mods.glob('Archipelago*.SC2Mod')):
        if mod.is_dir():
            _compiled_document(mod, mods / 'SlayZhCNRuntime' / mod.name)
    return _compiled_document(source, target)

_PLAYER_UNITS = 'Base.SC2Data/GameData/UnitData.xml'
_IRON_NEST_CARD = b'<LayoutButtons Face="SpireBuildIronNest" Type="AbilCmd" AbilCmd="SpireIronNestConstruction,Build1" Row="0" Column="4"/>'
_IMPERIAL_STRINGS = {f'{locale}.SC2Data/LocalizedData/GameStrings.txt': f'IronNest.{locale}.txt' for locale in ('zhCN', 'enUS')}
_MERC_SCV = 'Base.SC2Data/GameData/HTXLMercUnitData.xml'
_SUPPLY_CATALOG = 'Base.SC2Data/GameData/SlayIronNestGuard.xml'
_ROGUE_CATALOG = 'Base.SC2Data/GameData/APRogueData.xml'
_COMBAT_FIXES = 'Base.SC2Data/GameData/SlayCombatCorrections.xml'
_BATTLE_HOTKEYS = {
    'APRogueIM_PatriotOn': 'D', 'APRogueIM_PatriotOff': 'D',
    'APRogueIM_Requisition': 'Control+Q', 'APRogueIM_Overload': 'Control+D',
    'APRogueIM_Pollution': 'Control+F',
    **{f'APRogueIronNestDogs{i}': 'Control+R' for i in range(1, 5)},
    **{f'APRogueMS_Edict{edict}': f'Control+{key}' for edict, key in zip(
        ('Drop', 'Mules', 'EMP', 'Broadcast', 'Salvo', 'Laser', 'Fleet', 'Nuke'), 'ASEGTYUI')},
}


def _battle_hotkeys(data):
    prefix = 'Button/Hotkey/'
    lines = data.decode('utf-8-sig').splitlines()
    lines = [line for line in lines if line.partition('=')[0].removeprefix(prefix) not in _BATTLE_HOTKEYS]
    lines.extend(f'{prefix}{key}={hotkey}' for key, hotkey in _BATTLE_HOTKEYS.items())
    return ('\n'.join(lines) + '\n').encode('utf-8-sig')

_PLAYER_LIB = 'Base.SC2Data/Lib15EF4C78.galaxy'

def _opening_base_overlay(source):
    if source.name.lower() == 'archipelagoplayer.sc2mod':
        return Path(__file__).resolve().parents[2] / 'BattleUI/Imperial/StartingTownHall.galaxy'

def _lab_rat_objects(data):
    from xml.etree import ElementTree as ET
    document = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    zones = document.findall('./ObjectPoint[@Type="NoFlyZone"]')
    if not zones:
        return data
    for zone in zones:
        document.remove(zone)
    return ET.tostring(document, encoding='utf-8', xml_declaration=True)

def _harvest_spire_victory(data):
    data = data.replace(b'\r\n', b'\n')
    start = data.index(b'bool gt_PsiLinkSpireDestroyed_Func (')
    end = data.index(b'void gt_PsiLinkSpireDestroyed_Init', start)
    handler = data[start:end]
    guard = b'        if (!((gv_inCinematic == false))) {\n            return false;\n        }'
    win = b'        TriggerExecute(gt_VictoryPsiLinkSpiresDestroyed, true, false);'
    if handler.count(guard) != 1 or handler.count(win) != 1:
        raise ValueError('Unexpected Harvest of Screams spire triggers')
    # Death events do not replay after the cutscene. Record them immediately,
    # then let the last spire wait for the current cinematic before ending play.
    handler = handler.replace(guard, b'').replace(win,
        b'        while (gv_inCinematic && !gv_gameOver) { Wait(0.25, c_timeGame); }\n' + win)
    return data[:start] + handler + data[end:]

def _harvest_commander_kerrigan(data):
    data = data.replace(b'\r\n', b'\n')
    setup = b'    if ((libABFE498B_gv_aP_Triggers_skipCutscenes == false) && (libABFE498B_gv_aP_Triggers_Option_overridePlayerRace == "Neut")) {\n        TriggerExecute(gt_MidRecoverBroodSetup, true, true);'
    removal = b'        UnitRemove(autoBDCEE4FE_var);'
    cleanup = b'    gf_HideKerrigan();\n    if ((gv_cinematicCompleted == true)) {'
    hide = (b'        libNtve_gf_PauseUnit(gv_kerrigan, true);\n'
            b'        libNtve_gf_ShowHideUnit(gv_kerrigan, false);\n'
            b'        UnitSelect(gv_kerrigan, 1, false);\n'
            b'        UnitBehaviorAdd(gv_kerrigan, "AP_ImmortalShakurasAntiAirMissileDisableAttack", gv_kerrigan, 1);')
    for marker in (setup, removal, cleanup, hide):
        if data.count(marker) != 1:
            raise ValueError('Unexpected Harvest of Screams Kerrigan transition')
    return (data.replace(b'void gf_HideKerrigan ()', b'void gf_HideKerrigan (bool lp_keepCommander)')
            .replace(b'    gf_HideKerrigan();', b'    gf_HideKerrigan(false);')
            .replace(hide, b'        if (!lp_keepCommander) {\n' +
                     b'\n'.join(b'    ' + line for line in hide.splitlines()) + b'\n        }')
            .replace(setup, b'''    // Use the tracked commander for the phase transition and hero panel.
    if (APRG_HasProgression(APRG_PROGRESSION_KERRIGAN) && UnitIsValid(g_aprgShopKerrigan)
        && UnitGetOwner(g_aprgShopKerrigan) == gv_pLAYER_01_USER) {
        gv_kerrigan = g_aprgShopKerrigan;
    }
''' + setup)
            .replace(removal, b'''        if (autoBDCEE4FE_var != gv_kerrigan || !APRG_HasProgression(APRG_PROGRESSION_KERRIGAN)) {
            UnitRemove(autoBDCEE4FE_var);
        }''')
            .replace(cleanup.replace(b'gf_HideKerrigan()', b'gf_HideKerrigan(false)'), b'''    gf_HideKerrigan(APRG_HasProgression(APRG_PROGRESSION_KERRIGAN));
    if (APRG_HasProgression(APRG_PROGRESSION_KERRIGAN) && UnitIsValid(gv_kerrigan)
        && UnitIsAlive(gv_kerrigan) && UnitGetOwner(gv_kerrigan) == gv_pLAYER_01_USER) {
        // The stock option is disabled for the commander system, but the
        // live commander must return to play after the campaign transition.
        UnitBehaviorRemove(gv_kerrigan, "AP_ImmortalShakurasAntiAirMissileDisableAttack", c_unitBehaviorCountAll);
        libNtve_gf_ShowHideUnit(gv_kerrigan, true);
        libNtve_gf_PauseUnit(gv_kerrigan, false);
        libNtve_gf_MakeUnitUncommandable(gv_kerrigan, false);
        UnitSetState(gv_kerrigan, c_unitStateSelectable, true);
        if (!RegionContainsPoint(RegionPlayableMap(), UnitGetPosition(gv_kerrigan))) {
            UnitSetPosition(gv_kerrigan, PointFromId(428), false);
        }
        lib15EF4C78_gf_SetHeroPanelUnit(1, gv_kerrigan, gv_pLAYER_01_USER);
    }
    if ((gv_cinematicCompleted == true)) {'''))

_KERRIGAN_PHASE_MAPS = {
    'ap_old_soldiers.sc2map': ('gt_MidCleanup_Func', 'gv_tHEONEKERRIGAN'),
    'ap_planetfall.sc2map': ('gt_MidCleanup_Func', 'gv_kerrigan'),
    'ap_waking_the_ancient.sc2map': ('gt_MidCleanup_Func', 'gv_kerrigan'),
    'ap_infested.sc2map': ('gt_MidCleanup_Func', 'gv_kerrigan'),
    'ap_phantoms_of_the_void.sc2map': ('gt_MidCleanup_Func', None),
}

_KERRIGAN_PHASE_REMOVALS = {
    'ap_back_in_the_saddle.sc2map': ('1217D780', '54F03E51', 'F8F81449'),
    'ap_death_from_above.sc2map': ('8CF3E54C',),
    'ap_enemy_within.sc2map': ('5E705884',),
    'ap_the_growing_shadow.sc2map': ('E8FE61A5',),
    'ap_the_infinite_cycle.sc2map': ('848ECB29', 'A2BDD77F', 'E542B6E1'),
    'ap_end_game.sc2map': ('24AF580A',),
    'ap_enemy_intelligence.sc2map': ('A3F09016',),
    'ap_piercing_the_shroud.sc2map': ('C881B46F',),
}

def _protect_commander_from_phase_removal(data, map_name):
    data = data.replace(b'\r\n', b'\n')
    for unit_id in _KERRIGAN_PHASE_REMOVALS[map_name]:
        mark = f'        if (auto{unit_id}_var == null) {{ break; }}'.encode()
        if data.count(mark) != 1:
            raise ValueError('Unexpected phase removal loop: ' + map_name)
        data = data.replace(mark, mark + f'''
        if (auto{unit_id}_var == g_aprgShopKerrigan && APRG_HasProgression(APRG_PROGRESSION_KERRIGAN)) {{ continue; }}'''.encode())
    return data

def _campaign_commander_kerrigan(data, map_name):
    data = data.replace(b'\r\n', b'\n')
    handler, hero = _KERRIGAN_PHASE_MAPS[map_name]
    start = data.index(('bool ' + handler + ' (').encode())
    end = data.index(b'\n}', start)
    cleanup = data[start:end]
    if hero:
        restore_at = b'    gf_HideKerrigan();'
        fallback = hero.encode()
    else:
        restore_at = b'    gv_inCinematic = false;'
        fallback = b'null'
    if cleanup.count(restore_at) != 1:
        raise ValueError('Unexpected Kerrigan phase cleanup: ' + map_name)
    body = b'''
    if (APRG_HasProgression(APRG_PROGRESSION_KERRIGAN)) {
        lv_phaseKerrigan = g_aprgShopKerrigan;
        if (!UnitIsValid(lv_phaseKerrigan)) { lv_phaseKerrigan = FALLBACK; }
        if (UnitIsValid(lv_phaseKerrigan) && UnitIsAlive(lv_phaseKerrigan)
            && UnitGetOwner(lv_phaseKerrigan) == gv_pLAYER_01_USER) {
            UnitBehaviorRemove(lv_phaseKerrigan, "AP_ImmortalShakurasAntiAirMissileDisableAttack", c_unitBehaviorCountAll);
            libNtve_gf_ShowHideUnit(lv_phaseKerrigan, true);
            libNtve_gf_PauseUnit(lv_phaseKerrigan, false);
            libNtve_gf_MakeUnitUncommandable(lv_phaseKerrigan, false);
            UnitSetState(lv_phaseKerrigan, c_unitStateSelectable, true);
            if (!RegionContainsPoint(RegionPlayableMap(), UnitGetPosition(lv_phaseKerrigan))) {
                lv_phaseHome = APRG_KerriganSafeHomePoint(gv_pLAYER_01_USER);
                if (lv_phaseHome != null) { UnitSetPosition(lv_phaseKerrigan, lv_phaseHome, false); }
            }
            lib15EF4C78_gf_SetHeroPanelUnit(1, lv_phaseKerrigan, gv_pLAYER_01_USER);
        }
    }'''.replace(b'FALLBACK', fallback)
    cleanup = cleanup.replace(b'{', b'{\n    unit lv_phaseKerrigan;\n    point lv_phaseHome;', 1)
    data = data[:start] + cleanup.replace(restore_at, restore_at + body) + data[end:]
    if hero is None:
        removal = b'    UnitRemove(gv_kerrigan);\n    libSwaC_gf_CreateHero2(PointFromId(250),'
        if data.count(removal) != 1:
            raise ValueError('Unexpected Narud cinematic hero setup')
        data = data.replace(removal, b'''    if (APRG_HasProgression(APRG_PROGRESSION_KERRIGAN) && gv_kerrigan == g_aprgShopKerrigan) {
        libNtve_gf_ShowHideUnit(gv_kerrigan, false);
    } else {
        UnitRemove(gv_kerrigan);
    }
    libSwaC_gf_CreateHero2(PointFromId(250),''')
    return data

def _infested_victory(data):
    eol = b'\r\r\n' if b'\r\r\n' in data else (b'\r\n' if b'\r\n' in data else b'\n')
    sequence = b'bool gt_VictorySequence_Func ('
    init = b'void InitTriggers () {'
    cinematic = b'    libSwaC_gf_RunMissionVictorySequence(gt_VictoryQ);'
    finish = b'    GameOver(gv_pLAYER_01_USER, c_gameOverVictory, false, false);'
    signal = b'    lib5BD4895D_gf_AP_Core_collectLocationUpdateObjective(lib5BD4895D_gv_aP_Core_locationVictory);'
    preserve = [b'    UnitGroupRemove(gv_cinematicHiddenUnits, lib5BD4895D_gv_aP_Core_controller);',
                b'    UnitGroupRemove(gv_cinematicHiddenUnits, lib5BD4895D_gv_aP_Core_controller2);']
    if b'void InfestedWaitForCards ()' in data:
        return data
    helper = b'''bool infestedCardsReady;
bool infestedCardsDone;

bool InfestedVictoryCardsSignal (bool testConds, bool runActions) {
    if (runActions) {
        if (EventChatMessage(false) == "?InfestedCardsReady") {
            infestedCardsReady = true;
        } else if (EventChatMessage(false) == "?InfestedCardsDone") {
            infestedCardsDone = true;
        }
    }
    return true;
}

void InfestedVictoryCardsInit () {
    trigger signal = TriggerCreate("InfestedVictoryCardsSignal");
    TriggerAddEventChatMessage(signal, 1, "?InfestedCardsReady", true);
    TriggerAddEventChatMessage(signal, 1, "?InfestedCardsDone", true);
}

void InfestedWaitForCards () {
    if (infestedCardsDone) { return; }
    lib5BD4895D_gf_AP_Core_collectLocationUpdateObjective(lib5BD4895D_gv_aP_Core_locationVictory);
    while (infestedCardsReady && !infestedCardsDone) {
        Wait(0.25, c_timeReal);
    }
    infestedCardsDone = true;
}

'''
    if data.count(sequence) != 1 or data.count(init) != 1 or data.count(signal) not in (1, 2):
        raise ValueError('Unexpected Infested victory sequence')
    data = data.replace(signal + eol, b'')
    data = data.replace(sequence, helper.replace(b'\n', eol) + sequence)
    data = data.replace(init, init + eol + b'    InfestedVictoryCardsInit();')
    for marker, lines in (
        (b'    auto1C164BA2_g = gv_cinematicHiddenUnits;', preserve),
        (b'    auto63CD3108_g = gv_cinematicHiddenUnits;', preserve),
        (cinematic, [b'    InfestedWaitForCards();']),
        (finish, [b'    InfestedWaitForCards();']),
    ):
        if data.count(marker) != 1:
            raise ValueError('Unexpected Infested victory triggers')
        block = eol.join([*lines, marker])
        if block not in data:
            data = data.replace(marker, block)
    return data

def _safe_haven_shield(data):
    data = data.replace(b'\r\n', b'\n')
    counter = b'    gv_nexusDestroyed += 1;'
    boss_setup = b'    UnitGroupAdd(gv_purifierGroup, UnitFromId(765));'
    grant = b'UnitBehaviorAdd(gv_purifier, "InvulnerabilityShield", gv_purifier, 1);'
    release = b'        UnitBehaviorRemove(gv_purifier, "InvulnerabilityShield", 1);'
    if data.count(counter) != 1 or data.count(boss_setup) != 1 or data.count(grant) != 1 or data.count(release) != 2:
        raise ValueError('Unexpected Safe Haven shield triggers')
    # Release the mission ship immediately, before waits and boss-bar calls.
    clear = (b'        UnitBehaviorRemove(gv_purifier, "InvulnerabilityShield", c_unitBehaviorCountAll);\n'
             b'        UnitBehaviorRemove(gv_purifier, "AP_PS_InvulnerabilityShield", c_unitBehaviorCountAll);')
    return (data.replace(release, clear)
            .replace(boss_setup, boss_setup + b'\n    UnitBehaviorAdd(gv_purifier, "AP_TimeStopImmune", gv_purifier, 1);')
            .replace(counter, counter + b'\n    if (gv_nexusDestroyed >= 3) {\n' + clear
                     + b'\n        UnitSetState(gv_purifier, c_unitStateInvulnerable, false);\n    }')
            .replace(grant, b'if (gv_nexusDestroyed < 3) { ' + grant + b' }'))

def _campaign_time_stop(data, map_name):
    data = data.replace(b'\r\n', b'\n')
    declaration = b'trigger gt_PerformanceHandleTimeStopApply;'
    listener = b'    TriggerAddEventPlayerEffectUsed(gt_PerformanceHandleTimeStopApply, 1, "SOATimeFreeze");'
    wait = (b'    Wait(IntToFixed(CatalogFieldValueGetAsInt(c_gameCatalogBehavior, "SOATimeFreeze", "Duration", c_playerAny)), c_timeGame);\n'
            b'    Wait(3.0, c_timeGame);\n'
            b'    TriggerExecute(gt_PerformancePauseAll, true, false);')
    if any(data.count(marker) != 1 for marker in (declaration, listener, wait)):
        raise ValueError('Unexpected campaign Time Stop triggers: ' + map_name)
    data = (data.replace(declaration, declaration + b'\nint spireTimeStopPauseGeneration;')
            .replace(listener, listener + b'\n' + listener.replace(b'"SOATimeFreeze"', b'"AP_SOATimeFreeze"'))
            .replace(wait, b'''    spireTimeStopPauseGeneration += 1;
    lv_pauseGeneration = spireTimeStopPauseGeneration;
    lv_timeStop = EventPlayerEffectUsed();
    // The sweep can apply its last freeze 1.2 + 3 seconds after casting.
    Wait(CatalogFieldValueGetAsFixed(c_gameCatalogBehavior, lv_timeStop, "Duration", EventPlayer()) + 4.2, c_timeGame);
    if (lv_pauseGeneration == spireTimeStopPauseGeneration) {
        TriggerExecute(gt_PerformancePauseAll, true, false);
    }'''))
    anchor = b'bool gt_PerformanceHandleTimeStopApply_Func (bool testConds, bool runActions) {'
    if data.count(anchor) != 1:
        raise ValueError('Missing campaign Time Stop handler: ' + map_name)
    data = data.replace(anchor, anchor + b'\n    int lv_pauseGeneration;\n    string lv_timeStop;')
    if map_name == 'ap_salvation.sc2map':
        marker = b'    TriggerAddEventUnitBehaviorChange(gt_StatSoAHitsonGoldenArmada, null, "SOATimeFreeze", c_unitBehaviorChangeActivate);'
        addition = marker.replace(b'"SOATimeFreeze"', b'"AP_SOATimeFreeze"')
    else:
        marker = b'    UnitBehaviorRemove(gv_cinematicNarud, "SOATimeFreeze", 1);'
        addition = b'    UnitBehaviorRemove(gv_cinematicNarud, "AP_SOATimeFreeze", c_unitBehaviorCountAll);'
    if data.count(marker) != 1:
        raise ValueError('Missing campaign Time Stop compatibility anchor: ' + map_name)
    return data.replace(marker, marker + b'\n' + addition)

def _domination_timers(data):
    old = (b'    if ((lib15EF4C78_gf_AP_Player_isSoaEnabledForPlayer(gv_pLAYER_01_USER) == true)) {\n'
           b'        TimerWindowSetAnchor(TimerWindowLastCreated(), c_anchorTopLeft, 320, 0);\n    }')
    anchor = b'    TimerWindowSetAnchor(TimerWindowLastCreated(), c_anchorTopLeft, 320, 156);'
    data = data.replace(b'\r\n', b'\n')
    if data.count(old) + data.count(anchor) != 2:
        raise ValueError('Unexpected Zagara respawn timer layout')
    return data.replace(old, anchor)

def _commander_starting_halls(data):
    # Morph in place so the campaign's objective and rally handles stay valid.
    start = b'bool APRG_DehakaHQType(string unitType) {'
    guard = b'DataTableGetBool(true, "SpirePrimalCommander" + IntToString(player))'
    companion = b'== 0 && !APRG_IsZergTownHallType(UnitGetType(home)))'
    if data.count(start) != 1 or data.count(companion) != 2:
        raise ValueError('Unexpected Dehaka starting hall implementation')
    data = data.replace(start, b'bool APRG_DehakaHQType(int player, string unitType) {\n'
        b'    if (' + guard + b' && (unitType == "CommandCenter" || unitType == "AP_CommandCenter" || '
        b'unitType == "OrbitalCommand" || unitType == "AP_OrbitalCommand" || unitType == "PlanetaryFortress" || '
        b'unitType == "AP_PlanetaryFortress" || unitType == "Nexus" || unitType == "AP_Nexus")) { return true; }')
    data = data.replace(b'APRG_DehakaHQType(UnitGetType', b'APRG_DehakaHQType(player, UnitGetType')
    data = data.replace(b'if (APRG_DehakaHQType(unitType))', b'if (APRG_DehakaHQType(player, unitType))')
    return data.replace(companion, b'== 0 && !' + guard + b' && !APRG_IsZergTownHallType(UnitGetType(home)))')

def _campaign_dialogue(script):
    """Keep the campaign's own voice, portrait, waits and skip handling."""
    if b'fixed SpireDialogueExtra(' in script:
        return script
    timing = b'''
fixed SpireDialogueExtra(soundlink soundToPlay, int timing, fixed extra) {
    fixed length = 0.0;
    if (timing != c_transmissionDurationAdd || extra < 0.0) { return extra; }
    if (soundToPlay != null) { length = SoundLengthSync(soundToPlay); }
    if (length <= 0.0) { return MaxF(extra, 5.0); }
    return extra;
}
'''
    wrappers = []
    def wrap(name, parameters, arguments):
        nonlocal script
        original = name.encode()
        if original + b'(' not in script:
            return
        wrapper = b'SpireDialogue_' + original
        script = script.replace(original + b'(', wrapper + b'(')
        wrappers.append(b'void ' + wrapper + b'(' + parameters.encode() + b') {\n    ' +
                        original + b'(' + arguments.encode() + b');\n}\n')

    for library in ('libSwaC', 'libVCMI', 'libNCMI', 'libA3DDD02B'):
        wrap(library + '_gf_SendTransmissionCampaign',
             'unit speaker, string line, int timing, fixed extra, bool wait, int portraitOption, int cue',
             'speaker, line, timing, SpireDialogueExtra(SoundLink(ConversationDataGetSound(line, true), c_soundIndexAny), timing, extra), wait, portraitOption, cue')
    wrap('libCamp_gf_SendTransmissionCampaign',
         'unit speaker, soundlink voice, int timing, fixed extra, bool wait',
         'speaker, voice, timing, SpireDialogueExtra(voice, timing, extra), wait')
    wrap('libNtve_gf_SendTransmissionSimple',
         'transmissionsource source, int portrait, soundlink voice, fixed extra, int timing, bool wait',
         'source, portrait, voice, SpireDialogueExtra(voice, timing, extra), timing, wait')
    wrap('TransmissionSendForPlayerSelect',
         'playergroup players, transmissionsource source, int portrait, string actorName, string animation, soundlink voice, text speaker, text subtitle, fixed extra, int timing, bool wait, int player, bool selected',
         'players, source, portrait, actorName, animation, voice, speaker, subtitle, SpireDialogueExtra(voice, timing, extra), timing, wait, player, selected')
    if wrappers:
        include = list(re.finditer(rb'^include "[^"\r\n]+"', script, re.M))[-1]
        script = script[:include.end()] + b'\n' + timing + b''.join(wrappers) + script[include.end():]
    return script

_ROOTED_TUNNEL_UNIT_DATA = 'Base.SC2Data/GameData/UnitData.xml'


def _has_rooted_tunnel_overlay(source):
    info = source / 'DocumentInfo'
    return source.suffix.lower() == '.sc2map' and info.is_file() and b'ArchipelagoTriggers.SC2Mod' in info.read_bytes()


def _rooted_tunnel_map_catalog(path):
    raw = path.read_bytes() if path.is_file() else b'<Catalog/>'
    # The engine resolves the stationary command in the map's catalog layer.
    # Keep its effect and the corresponding unit command bindings together.
    parts = [b'''
  <CEffectCreatePersistent id="SpireRootedDeepTunnelDelay">
    <Location Value="TargetPoint" />
    <ValidatorArray value="SpireCrawlerDeepTunnelReady" />
    <ValidatorArray value="TargetPointIsCreep" />
    <ValidatorArray value="SpireKRD26DaggothDeepTunnelTargetVisible" />
    <PeriodCount value="1" />
    <PeriodicPeriodArray value="2" />
    <PeriodicEffectArray value="SpireKRD26DaggothDeepTunnelTeleport" />
  </CEffectCreatePersistent>
  <CAbilEffectTarget id="SpireRootedDeepTunnel" parent="SpireSummonMagMine">
    <Effect index="0" value="SpireRootedDeepTunnelDelay" />
    <Flags index="AutoCast" value="0" />
    <Flags index="AutoCastOn" value="0" />
    <Range value="500" />
    <TargetFilters value="-;-" />
    <Cost><Cooldown Link="Abil/SpireKRD26DaggothDeepTunnel" Location="Unit" TimeUse="2.0625" /></Cost>
    <CmdButtonArray index="Execute" DefaultButtonFace="SpireKRD26DaggothDeepTunnelButton" Requirements="SpireKRD26DaggothDeepTunnelUnlockOwned" />
  </CAbilEffectTarget>
''']
    for unit in ('AP_SpineCrawler', 'AP_SporeCrawler', 'AP_SpineCrawlerRootableAnywhere', 'AP_SporeCrawlerRootableAnywhere'):
        parts.append(f'''  <CUnit id="{unit}">
    <AbilArray Link="SpireRootedDeepTunnel" />
    <CardLayouts index="0">
      <LayoutButtons Face="SpireKRD26DaggothDeepTunnelButton" Type="AbilCmd" AbilCmd="SpireRootedDeepTunnel,Execute" Row="2" Column="1" />
    </CardLayouts>
  </CUnit>
'''.encode('ascii'))
    if b'</Catalog>' in raw:
        return raw.replace(b'</Catalog>', b''.join(parts) + b'</Catalog>', 1)
    return raw.replace(b'<Catalog/>', b'<Catalog>' + b''.join(parts) + b'</Catalog>', 1)


def _source_signature(source):
    signature = {}
    directories = [source]
    while directories:
        with os.scandir(directories.pop()) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    if not entry.is_symlink() and not (hasattr(entry, 'is_junction') and entry.is_junction()):
                        directories.append(entry.path)
                elif entry.is_file():
                    stat = entry.stat()
                    name = os.path.relpath(entry.path, source).replace(os.sep, '/')
                    signature[name] = [stat.st_size, stat.st_mtime_ns]
    files = [source / name for name in sorted(signature)]
    if _has_rooted_tunnel_overlay(source):
        signature.setdefault(_ROOTED_TUNNEL_UNIT_DATA, []).append('rooted-crawler-tunnel-3')
    if source.suffix.lower() == '.sc2map' and 'MapScript.galaxy' in signature:
        signature['MapScript.galaxy'].extend(['campaign-subtitle-duration-1', 'void-wave-production-13'])
        if source.stem.lower() in _VOID_TIMED_ASSAULT_MAPS | _VOID_SCRIPTED_DEFENSE_WAVES.keys() | {'ap_in_utter_darkness'}:
            signature['MapScript.galaxy'].append('void-assault-start-policy-1')
        if source.stem.lower() in _VOID_PHASE_ASSAULT_MAPS:
            signature['MapScript.galaxy'].append('void-assault-phase-1')
        if 'Objects' in signature:
            signature['MapScript.galaxy'].append(signature['Objects'][:2])
        for member in signature:
            if _VOID_MAP_COMPANION.fullmatch(member):
                signature[member].append('void-wave-production-13')
    if source.name.lower() == 'ap_lab_rat.sc2map':
        signature['Objects'].append('lab-rat-free-flight-1')
    if source.name.lower() in {'ap_outbreak.sc2map', 'ap_the_spear_of_adun.sc2map', 'ap_the_dig.sc2map', 'ap_evacuation.sc2map'}:
        signature['MapScript.galaxy'].append('side-objective-progress-1')
    if source.stem.lower() in _VOID_CAP_READS:
        signature['MapScript.galaxy'].append('void-replenishment-cap-3')
    if source.name.lower() == 'ap_supernova.sc2map':
        signature['MapScript.galaxy'].append('supernova-spear-panel-2')
    if source.name.lower() == 'ap_harvest_of_screams.sc2map':
        signature['MapScript.galaxy'].extend(['harvest-spire-victory-1', 'harvest-commander-kerrigan-2'])
    if source.name.lower() in _KERRIGAN_PHASE_MAPS:
        signature['MapScript.galaxy'].append('campaign-commander-kerrigan-1')
    if source.name.lower() in _KERRIGAN_PHASE_REMOVALS:
        signature['MapScript.galaxy'].append('campaign-kerrigan-phase-removals-1')
    if source.name.lower() == 'ap_infested.sc2map':
        signature['MapScript.galaxy'].append('infested-victory-cards-2')
    if source.name.lower() == 'ap_safe_haven.sc2map':
        signature['MapScript.galaxy'].append('purifier-objective-shield-2')
    if source.name.lower() in {'ap_salvation.sc2map', 'ap_into_the_void.sc2map'}:
        signature['MapScript.galaxy'].append('campaign-time-stop-1')
    if source.name.lower() == 'ap_domination.sc2map':
        signature['MapScript.galaxy'].append('zagara-timer-below-hud-1')
    if _hud_assets(source):
        ui = _hud_assets(source)
        tactical = _file_digest(Path(__file__).with_name('slay_tactical_supplies.json')).hex()
        tactical_text = _file_digest(Path(__file__).with_name('slay_tactical_supplies.py')).hex()
        for name in _TACTICAL_STRINGS:
            signature[name].extend((tactical, tactical_text))
        signature['Base.SC2Data/GameData.xml'].append('tactical-supplies-catalog-3')
        for name, extra in _IMPERIAL_STRINGS.items():
            signature[name].append(_file_digest(ui / 'Imperial' / extra).hex())
        signature[_SUPPLY_CATALOG].append(_file_digest(ui / 'Imperial/SupplyBunkerCard.xml').hex())
        signature[_ROGUE_CATALOG].extend(['worker-merge-3', _file_digest(Path(__file__).with_name('SlayCombatCorrections.xml')).hex()])
        for locale in ('zhCN', 'enUS'):
            name = f'{locale}.SC2Data/LocalizedData/GameHotkeys.txt'
            if name in signature:
                signature[name].append(_BATTLE_HOTKEYS)
        signature[_MERC_SCV].append('spire-basic-shortcut-2')
        script = 'Base.SC2Data/APRogue.galaxy'
        signature[script].extend([_file_digest(ui / 'Hud.galaxy').hex(), "battle-hud-6-panel-casters",
                                  'tactical-supplies-script-20', tactical])
        signature['Base.SC2Data/UI/Layout/DescIndex.SC2Layout'].append('spire-coop-notice')
        signature['Base.SC2Data/UI/FontStyles.SC2Style'].append(_file_digest(ui / 'NoticeStyle.xml').hex())
        for name, path in _trigger_overlay_members(ui):
            signature[name] = [path.stat().st_size, _file_digest(path).hex()]
            if path.parent.name == 'slay_tactical_icons' and name.endswith('/' + path.name):
                signature[name].append('tactical-button-states-1')
        signature[_COMBAT_FIXES].append('worker-merge-1')
    opening = _opening_base_overlay(source)
    if opening:
        signature[_PLAYER_UNITS].append('spire-worker-merge-2')
        signature[_PLAYER_LIB].append(_file_digest(opening).hex())
    signature['__runtime_format'] = 3
    return files, signature

def _hud_assets(source):
    if source.name.lower() == 'archipelagotriggers.sc2mod':
        return Path(__file__).resolve().parents[2] / 'BattleUI'

_TACTICAL_STRINGS = {
    f'{locale}.SC2Data/LocalizedData/GameStrings.txt': locale for locale in ('zhCN', 'enUS')
}


def _tactical_supplies_script(data):
    from slay_tactical_supplies import entries
    active = entries()
    point_kinds = ' || '.join(
        f'kind == {index}' for index, row in active
        if row['target'] in ('point', 'unit'))
    ids = tuple(index for index, _ in active)
    checks = [f'kind >= {min(ids)}', f'kind <= {max(ids)}']
    checks.extend(f'kind != {index}' for index in range(min(ids), max(ids) + 1) if index not in ids)
    tactical = ' && '.join(checks).encode('ascii')
    edits = (
        (b'bool APRG_PotionNeedsTarget(int kind) {',
         b'include "Scripts/SpireTacticalSupplies"\n\nbool APRG_PotionNeedsTarget(int kind) {\n'
         + f'    if ({point_kinds}) {{ return true; }}'.encode('ascii')),
        (b'    if (kind == 2701 || kind == 2702) {\n        return APRG_SH_UseBossPotion(player, kind, location);',
         b'    if (' + tactical + b') { return SpireTacticalUse(player, kind, location, target); }\n'
         + b'    if (kind == 2701 || kind == 2702) {\n        return APRG_SH_UseBossPotion(player, kind, location);'),
        (b'    target = OrderGetTargetUnit(issued);\n    pos = OrderGetTargetPosition(issued);',
         b'    target = OrderGetTargetUnit(issued);\n    pos = OrderGetTargetPosition(issued);\n'
         b'    if (pos == null && target != null) { pos = UnitGetPosition(target); }'),
        (b'    APRG_TickPotions(player, now);', b'    APRG_TickPotions(player, now);\n    SpireTacticalTick(player, now);'),
        (b'void APRG_PotionEndNativeTarget(int player) {\n    UISetTargetingOrder',
         b'void APRG_PotionEndNativeTarget(int player) {\n    SpireTacticalEndSelection();\n    if (g_aprgPotionTargetCasterGroup == null) { return; }\n    UISetTargetingOrder'),
        (b'        g_aprgPotionArmedAt = GameGetMissionTime();',
         b'        SpireTacticalShowPreview(player, kind);\n        g_aprgPotionArmedAt = GameGetMissionTime();'),
        (b'        TriggerAddEventMouseClicked(g_aprgPotionCancelTrigger, player, c_mouseButtonRight, true);',
         b'        TriggerAddEventMouseClicked(g_aprgPotionCancelTrigger, player, c_mouseButtonRight, true);\n'
         b'        TriggerAddEventKeyPressed(g_aprgPotionCancelTrigger, player, c_keyEscape, true, 0, 0, 0);'),
        (b'        if (!APRG_PotionArmNativeTarget(player)) {\n            return true;\n        }\n'
         b'        g_aprgPotionPendingSlot = slot;',
         b'        APRG_PotionEndNativeTarget(player);\n'
         b'        g_aprgPotionPendingSlot = slot;\n'
         b'        if (!SpireTacticalHandlesPoint(kind) && !APRG_PotionArmNativeTarget(player)) {\n'
         b'            g_aprgPotionPendingSlot = -1;\n'
         b'            APRG_PotionRefreshButtons(player);\n'
         b'            if (' + tactical + b') {\n'
         b'                UIDisplayMessage(PlayerGroupSingle(player), c_messageAreaError, StringExternal("Slay/Tactical/InvalidTarget"));\n'
         b'            }\n'
         b'            return true;\n        }'),
        (b'        APRG_PotionConsume(player, slot);\n    }\n    return true;\n}\n\nbool APRG_PotionCancel_Func',
         b'        APRG_PotionConsume(player, slot);\n'
         b'    } else if (' + tactical + b') {\n'
         b'        UIDisplayMessage(PlayerGroupSingle(player), c_messageAreaError, StringExternal("Slay/Tactical/NoEligibleUnits"));\n'
         b'    }\n    return true;\n}\n\nbool APRG_PotionCancel_Func'),

    )
    for old, new in edits:
        if data.count(old) != 1:
            raise ValueError('Unexpected tactical supplies hook: ' + old.decode('ascii'))
        data = data.replace(old, new, 1)
    return data


def _trigger_overlay_members(ui):
    bundled = Path(__file__).resolve().parent
    yield 'Base.SC2Data/Scripts/SpireTacticalSupplies.galaxy', bundled / 'SpireTacticalSupplies.galaxy'
    yield 'Base.SC2Data/GameData/SpireTacticalSupplies.xml', bundled / 'SpireTacticalSupplies.xml'
    yield 'Base.SC2Data/Scripts/SpireZergSupplies.galaxy', bundled / 'SpireZergSupplies.galaxy'
    yield 'Base.SC2Data/Scripts/SpireSpearSupplies.galaxy', bundled / 'SpireSpearSupplies.galaxy'
    yield 'Base.SC2Data/GameData/SpireZergSupplies.xml', bundled / 'SpireZergSupplies.xml'
    yield 'Base.SC2Data/Scripts/SpireProtossSupplies.galaxy', bundled / 'SpireProtossSupplies.galaxy'
    yield 'Base.SC2Data/GameData/SpireProtossSupplies.xml', bundled / 'SpireProtossSupplies.xml'
    for icon in sorted((bundled / 'slay_tactical_icons').glob('slay-consumable-button-*.dds')):
        yield 'Base.SC2Assets/Assets/Textures/' + icon.name, icon
        yield 'Base.SC2Assets/Assets/Textures/' + icon.name.replace('slay-consumable-button-', 'slay-tactical-info-'), icon
    yield 'Base.SC2Data/Scripts/SpireVoidCurse.galaxy', bundled / 'SpireVoidCurse.galaxy'
    yield 'Base.SC2Data/GameData/SpireVoidCurse.xml', bundled / 'SpireVoidCurse.xml'
    yield 'Base.SC2Data/GameData/SpireVoidLegion.xml', bundled / 'SpireVoidLegion.xml'
    for name in ('APRogueCoop.galaxy', 'APRogueCoopExtra.galaxy', 'APRogueEraUnchanged.galaxy', 'APRogueMengskStatecraft.galaxy'):
        yield f'Base.SC2Data/Scripts/{name}', bundled / name
    for name in ('SlayCoopMutators.xml', 'SlayImperial.xml', 'SlayCombatCorrections.xml', 'SlayMengskStatecraft.xml'):
        yield f'Base.SC2Data/GameData/{name}', bundled / name
    for folder, name in (('expansion', 'SlayRoyalExpansion.xml'), ('units_b', 'SlayRoyalUnitsB.xml')):
        member = f'Base.SC2Data/GameData/{name}'
        yield member, bundled / 'slay_royal_guard' / folder / member
    native = Path(__file__).with_name('slay_stukov_heart') / 'runtime'
    for member in ('Base.SC2Data/GameData/SlayStukovHeartRuntime.xml', 'Base.SC2Data/Scripts/SlayStukovHeart.galaxy'):
        yield member, native / member
    for name in ('APRogueMengsk.galaxy','APRogueImperial.galaxy','SlayMengsk.xml'):
        folder = 'Scripts' if name.endswith('.galaxy') else 'GameData'
        yield f'Base.SC2Data/{folder}/{name}', ui / 'Imperial' / name
    for name in ('Assets.txt', 'AssetsProduct.txt'):
        yield 'Base.SC2Data/GameData/' + name, ui / 'Imperial' / name
    for path in sorted((ui / 'Imperial/Cards').glob('*.dds')):
        yield 'Base.SC2Assets/Assets/Textures/SpireCards/' + path.name, path
    yield 'Base.SC2Data/UI/Layout/SpireCoopEffects.SC2Layout' , ui / 'SpireCoopEffects.SC2Layout'
    for path in sorted((ui / 'Icons').glob('*.dds')):
        yield 'Base.SC2Assets/Assets/Textures/SpireEffects/' + path.name, path


@lru_cache(maxsize=1)
def _stormlib():
    lib = C.WinDLL(str(Path(__file__).with_name('slay_native') / 'StormLib.dll'))
    bindings = {
        'SFileCreateArchive': ([C.c_wchar_p, C.c_uint32, C.c_uint32, C.POINTER(C.c_void_p)], C.c_bool),
        'SFileOpenArchive': ([C.c_wchar_p, C.c_uint32, C.c_uint32, C.POINTER(C.c_void_p)], C.c_bool),
        'SFileAddFileEx': ([C.c_void_p, C.c_wchar_p, C.c_char_p, C.c_uint32, C.c_uint32, C.c_uint32], C.c_bool),
        'SFileRemoveFile': ([C.c_void_p, C.c_char_p, C.c_uint32], C.c_bool),
        'SFileSetMaxFileCount': ([C.c_void_p, C.c_uint32], C.c_bool),
        'SFileOpenFileEx': ([C.c_void_p, C.c_char_p, C.c_uint32, C.POINTER(C.c_void_p)], C.c_bool),
        'SFileGetFileSize': ([C.c_void_p, C.POINTER(C.c_uint32)], C.c_uint32),
        'SFileReadFile': ([C.c_void_p, C.c_void_p, C.c_uint32, C.POINTER(C.c_uint32), C.c_void_p], C.c_bool),
        'SFileHasFile': ([C.c_void_p, C.c_char_p], C.c_bool),
        'SFileCloseFile': ([C.c_void_p], C.c_bool),
        'SFileCloseArchive': ([C.c_void_p], C.c_bool),
    }
    for name, (args, result) in bindings.items():
        function = getattr(lib, name)
        function.argtypes, function.restype = args, result
    return lib


def _member_name(name):
    return name.replace('/', '\\').encode('utf-8')


def _file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.digest()


def _archive_digest(lib, archive, name):
    handle = C.c_void_p()
    if not lib.SFileOpenFileEx(archive, _member_name(name), 0, C.byref(handle)):
        raise OSError('Cannot read packaged member: ' + name)
    try:
        high = C.c_uint32()
        remaining = lib.SFileGetFileSize(handle, C.byref(high)) + (high.value << 32)
        digest = hashlib.sha256()
        buffer = C.create_string_buffer(1024 * 1024)
        while remaining:
            count = min(remaining, len(buffer))
            actual = C.c_uint32()
            if not lib.SFileReadFile(handle, buffer, count, C.byref(actual), None) or actual.value != count:
                raise OSError('Cannot read complete packaged member: ' + name)
            digest.update(buffer.raw[:count])
            remaining -= count
        return digest.digest()
    finally:
        if not lib.SFileCloseFile(handle):
            raise OSError('Cannot close packaged member: ' + name)


def _supply_bunker_card(data, card_path):
    # Replace only this unit's imported labor/equipment controls in the generated MPQ.
    from xml.etree import ElementTree as ET
    header = b'<CUnit id="APRogueIG_BunkerDepotMengsk">'
    start = data.index(header)
    end = data.index(b'</CUnit>', start) + len(b'</CUnit>')
    unit = ET.fromstring(data[start:end])
    template = ET.parse(card_path).getroot()
    if template.get('id') != unit.get('id'):
        raise ValueError("Supply Bunker command card targets a different unit")
    removed = {'APRogueIG_SCVMengskEnlistNearby', 'APRogueIG_TrooperMengskEnlistNearby',
               'APRogueIG_B2LMGMorphRedirect', 'APRogueIG_FlamethrowerMorphRedirect',
               'APRogueIG_HailstormMorphRedirect', 'APRogueIG_SonicMorphRedirect'}
    for child in list(unit):
        if child.tag == 'CardLayouts' or (child.tag == 'AbilArray' and child.get('Link') in removed):
            unit.remove(child)
    unit.extend(template)
    return data[:start] + ET.tostring(unit, encoding='utf-8') + data[end:]


def _worker_merge_catalog(data, fixes, original):
    # Install the merge definition alongside the worker cards that expose it.
    # The old cards invoked the templar command without granting a worker ability.
    from xml.etree import ElementTree as ET
    first = fixes.index(b'<CUpgrade id="APRogueWorkerArchonEnabled"')
    last = fixes.index(b'<CAbilEffectTarget id="AP_DH_DehakaConsume"', first)
    if not original:
        return fixes[:first] + fixes[last:]
    group = ET.fromstring(b'<Catalog>' + fixes[first:last] + b'</Catalog>')
    root = ET.fromstring(data)
    for unit in group.findall('CUnit'):
        name = unit.get('id')
        # Boss construction crews have their own unit definitions and build cards.
        if name.startswith('AP_BM_LB_'):
            group.remove(unit)
            continue
        if name == 'AP_SCV':
            card = unit.find('CardLayouts')
            card.attrib = {'index':'0'}
            button = card.find('LayoutButtons')
            button.attrib.update(Row='2', Column='3')
            button.attrib.pop('index', None)
        built_in = root.find(f"CUnit[@id='{name}']")
        if built_in is not None:
            for card in built_in.findall('CardLayouts'):
                for button in card.findall('LayoutButtons'):
                    if button.get('AbilCmd') == 'ArchonWarp,SelectedUnits':
                        card.remove(button)
        for button in unit.iter('LayoutButtons'):
            button.set('Requirements','APRogueWorkerArchonRequired')
        if built_in is not None:
            built_in.extend(unit)
            group.remove(unit)
    for unit in root.findall('CUnit'):
        for button in unit.iter('LayoutButtons'):
            if button.get('AbilCmd') == 'ArchonWarp,SelectedUnits':
                button.set('AbilCmd','APRogueWorkerArchonWarp,SelectedUnits')
                button.set('Requirements','APRogueWorkerArchonRequired')
                ET.SubElement(unit,'AbilArray',Link='APRogueWorkerArchonWarp')
    root.extend(group)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def _compiled_document(source, target, *, clean=False):
    source, target = Path(source), Path(target)
    files, signature = _source_signature(source)
    manifest = target.with_suffix('.source.json')
    previous = None
    if target.is_file() and manifest.is_file():
        try:
            previous = json.loads(manifest.read_text(encoding='utf-8'))
        except (ValueError, OSError):
            logging.getLogger('Starcraft2').exception('Invalid runtime package manifest; rebuilding %s', target)
        if previous == signature and not clean:
            return target
    target.parent.mkdir(parents=True, exist_ok=True)
    lib = _stormlib()
    ignored = {'(listfile)', '(attributes)', '(signature)'}
    members = {p.relative_to(source).as_posix(): p for p in files if p.relative_to(source).as_posix() not in ignored}
    rooted_tunnel_overlay = _has_rooted_tunnel_overlay(source)
    if rooted_tunnel_overlay:
        members.setdefault(_ROOTED_TUNNEL_UNIT_DATA, source / _ROOTED_TUNNEL_UNIT_DATA)
    ui = _hud_assets(source)
    if ui:
        members.update(_trigger_overlay_members(ui))
    incremental = not clean and isinstance(previous, dict) and previous.get('__runtime_format') == 3 and target.is_file()
    old_members = {n for n in previous if not n.startswith('__') and n not in ignored} if isinstance(previous, dict) else set()
    changed = {n for n in members if not incremental or previous.get(n) != signature[n]}
    removed = old_members - members.keys() if incremental else set()
    if removed:
        incremental = False
    # Header localization also depends on the zhCN table, not just its own mtime.
    if 'zhCN.SC2Data/LocalizedData/GameStrings.txt' in changed | removed and 'DocumentHeader' in members:
        changed.add('DocumentHeader')
    with tempfile.TemporaryDirectory(prefix=target.name + '.build-', dir=target.parent) as work:
        work = Path(work)
        stage = work / target.name
        prepared = {}
        expected = {}
        def prepare(names):
            for name in names:
                if name in prepared:
                    continue
                local_source = members[name]
                if ui and local_source.parent.name == 'slay_tactical_icons' and name.endswith('/' + local_source.name):
                    data = local_source.read_bytes()
                    if len(data) != 128 + 64 * 64 * 4 or data[:4] != b'DDS ' or struct.unpack_from('<II', data, 12) != (64, 64):
                        raise ValueError(f'Invalid tactical button texture: {local_source}')
                    # SC2 dialog buttons sample two vertically stacked states.
                    local_source = work / local_source.name
                    local_source.write_bytes(data[:12] + struct.pack('<I', 128) + data[16:] + data[128:])
                if rooted_tunnel_overlay and name == _ROOTED_TUNNEL_UNIT_DATA:
                    catalog = _rooted_tunnel_map_catalog(local_source)
                    local_source = work / 'CrawlerUnitData.xml'
                    local_source.write_bytes(catalog)
                if source.name.lower() == 'ap_lab_rat.sc2map' and name == 'Objects':
                    objects = _lab_rat_objects(local_source.read_bytes())
                    local_source = work / 'LabRatObjects'
                    local_source.write_bytes(objects)
                if source.name.lower() == 'ap_harvest_of_screams.sc2map' and name == 'MapScript.galaxy':
                    script = _harvest_commander_kerrigan(_harvest_spire_victory(local_source.read_bytes()))
                    local_source = work / 'Harvest.galaxy'
                    local_source.write_bytes(script)
                if source.name.lower() == 'ap_infested.sc2map' and name == 'MapScript.galaxy':
                    script = _infested_victory(local_source.read_bytes())
                    local_source = work / 'Infested.galaxy'
                    local_source.write_bytes(script)
                if source.name.lower() in _KERRIGAN_PHASE_MAPS and name == 'MapScript.galaxy':
                    script = _campaign_commander_kerrigan(local_source.read_bytes(), source.name.lower())
                    local_source = work / 'CampaignKerrigan.galaxy'
                    local_source.write_bytes(script)
                if source.name.lower() in _KERRIGAN_PHASE_REMOVALS and name == 'MapScript.galaxy':
                    script = _protect_commander_from_phase_removal(local_source.read_bytes(), source.name.lower())
                    local_source = work / 'CampaignPhaseRemoval.galaxy'
                    local_source.write_bytes(script)
                if source.name.lower() == 'ap_safe_haven.sc2map' and name == 'MapScript.galaxy':
                    script = _safe_haven_shield(local_source.read_bytes())
                    local_source = work / 'SafeHaven.galaxy'
                    local_source.write_bytes(script)
                if source.name.lower() in {'ap_salvation.sc2map', 'ap_into_the_void.sc2map'} and name == 'MapScript.galaxy':
                    script = _campaign_time_stop(local_source.read_bytes(), source.name.lower())
                    local_source = work / 'CampaignTimeStop.galaxy'
                    local_source.write_bytes(script)
                if source.name.lower() == 'ap_domination.sc2map' and name == 'MapScript.galaxy':
                    timer_script = _domination_timers(local_source.read_bytes())
                    local_source = work / 'Domination.galaxy'
                    local_source.write_bytes(timer_script)
                if source.name.lower() in {'ap_outbreak.sc2map', 'ap_the_spear_of_adun.sc2map', 'ap_the_dig.sc2map', 'ap_evacuation.sc2map'} and name == 'MapScript.galaxy':
                    script = _fix_side_objective_script(local_source.read_text('utf-8'), source.name.lower())
                    local_source = work / 'SideObjectives.galaxy'
                    local_source.write_text(script, encoding='utf-8')
                if source.name.lower() == 'ap_supernova.sc2map' and name == 'MapScript.galaxy':
                    script = _supernova_spear_panel(local_source.read_text('utf-8'))
                    local_source = work / 'SupernovaSpearPanel.galaxy'
                    local_source.write_text(script, encoding='utf-8')
                if source.stem.lower() in _VOID_CAP_READS and name == 'MapScript.galaxy':
                    script = _void_spawn_overlay(local_source.read_text('utf-8'), source.stem.lower())
                    local_source = work / 'VoidReplenishment.galaxy'
                    local_source.write_text(script, encoding='utf-8')
                if source.suffix.lower() == '.sc2map' and name == 'MapScript.galaxy':
                    script = _campaign_dialogue(local_source.read_bytes())
                    script = _void_wave_production(script.decode('utf-8'), source.stem.lower())
                    script = _void_register_ai_stock(script, source / 'Objects').encode('utf-8')
                    local_source = work / 'CampaignDialogue.galaxy'
                    local_source.write_bytes(script)
                if source.suffix.lower() == '.sc2map' and _VOID_MAP_COMPANION.fullmatch(name):
                    script = _void_wave_production(local_source.read_text('utf-8'), source.stem.lower(), companion=True)
                    local_source = work / name
                    local_source.write_text(script, encoding='utf-8')
                if ui and name in _IMPERIAL_STRINGS:
                    extra = ui / 'Imperial' / _IMPERIAL_STRINGS[name]
                    data = local_source.read_bytes().rstrip(b'\r\n') + b'\n' + extra.read_bytes()
                    local_source = work / extra.name
                    local_source.write_bytes(data)
                if ui and name in _TACTICAL_STRINGS:
                    from slay_tactical_supplies import game_strings
                    data = local_source.read_bytes().rstrip(b'\r\n') + b'\n' + game_strings(_TACTICAL_STRINGS[name])
                    local_source = work / f'{_TACTICAL_STRINGS[name]}-TacticalStrings.txt'
                    local_source.write_bytes(data)
                if ui and name == 'Base.SC2Data/GameData.xml':
                    data = local_source.read_bytes()
                    closing = b'</Includes>'
                    if data.count(closing) != 1:
                        raise ValueError('Invalid tactical supplies GameData index')
                    local_source = work / 'TacticalGameData.xml'
                    local_source.write_bytes(data.replace(closing, b'    <Catalog path="GameData/SpireTacticalSupplies.xml"/>\n    <Catalog path="GameData/SpireZergSupplies.xml"/>\n    <Catalog path="GameData/SpireProtossSupplies.xml"/>\n' + closing))
                if ui and name.endswith('/LocalizedData/GameHotkeys.txt'):
                    data = _battle_hotkeys(local_source.read_bytes())
                    local_source = work / f'{name[:4]}-GameHotkeys.txt'
                    local_source.write_bytes(data)
                if ui and name in (_ROGUE_CATALOG,_COMBAT_FIXES):
                    data = _worker_merge_catalog(local_source.read_bytes(), members[_COMBAT_FIXES].read_bytes(), name == _ROGUE_CATALOG)
                    local_source = work / local_source.name
                    local_source.write_bytes(data)
                if ui and name == _SUPPLY_CATALOG:
                    data = _supply_bunker_card(local_source.read_bytes(), ui / 'Imperial/SupplyBunkerCard.xml')
                    local_source = work / 'SupplyBunkerCatalog.xml'
                    local_source.write_bytes(data)
                if ui and name == _MERC_SCV:
                    data = local_source.read_bytes()
                    anchor = b'AbilCmd="APRogueBuildMercenaryContracts,Build1" Row="0" Column="4"'
                    if data.count(anchor) != 1:
                        raise ValueError('Unexpected mercenary building shortcut layout')
                    local_source = work / 'MercenaryStructures.xml'
                    start = data.index(anchor)
                    end = data.index(b'/>', start) + 2
                    data = data[:end] + b'\n            ' + _IRON_NEST_CARD + data[end:]
                    local_source.write_bytes(data.replace(anchor, anchor + b' Requirements="SpireBasicMercShortcut"'))
                if name == _PLAYER_UNITS and _opening_base_overlay(source):
                    data = local_source.read_bytes()
                    start = data.index(b'<CUnit id="AP_SCV">')
                    end = data.index(b'</CUnit>', start)
                    unit = data[start:end]
                    ability = b'<AbilArray Link="AP_TerranBuild"'
                    cards = b'<CardLayouts CardId="TBl1">'
                    if unit.count(ability) != 1 or unit.count(cards) != 1:
                        raise ValueError('Unexpected SCV command card in player data')
                    unit = unit.replace(b'<AbilArray Link="AP_Repair" />', b'<AbilArray Link="APRogueWorkerArchonWarp" /><AbilArray Link="AP_Repair" />')
                    # Keep the passive jump-jet indicator on the advanced card.
                    passive = b'<LayoutButtons Face="AP_SCVCliffJump" Type="Passive" Requirements="AP_HaveSCVCliffJump" Row="2" Column="3" />'
                    if unit.count(passive)!=1:raise ValueError('SCV main card changed')
                    merge = b'<LayoutButtons Face="AWrp" Type="AbilCmd" AbilCmd="APRogueWorkerArchonWarp,SelectedUnits" Requirements="APRogueWorkerArchonRequired" Row="2" Column="3" />'
                    unit = unit.replace(passive, merge).replace(b'<CardLayouts CardId="TBl2">', b'<CardLayouts CardId="TBl2">' + passive.replace(b'Row="2" Column="3"',b'Row="1" Column="4"'))
                    unit = unit.replace(ability, b'<AbilArray Link="SpireIronNestConstruction"/>\n        ' + ability)
                    unit = unit.replace(cards, cards + b'\n            ' + _IRON_NEST_CARD)
                    local_source = work / 'ImperialWorker.xml'
                    local_source.write_bytes(data[:start] + unit + data[end:])
                if name == _PLAYER_LIB and _opening_base_overlay(source):
                    data = local_source.read_bytes()
                    anchor = b'        if ((lp_desiredFaction == "Terr") && (UnitGetType(lp_townHall) != "AP_CommandCenter")) {'
                    if data.count(anchor) != 1:
                        raise ValueError('Unexpected starting town hall implementation: ' + name)
                    opening = _opening_base_overlay(source).read_bytes().rstrip()
                    local_source = work / 'ImperialPlayer.galaxy'
                    local_source.write_bytes(data.replace(anchor, opening + b' else ' + anchor.lstrip()))
                if ui and name == 'Base.SC2Data/APRogue.galaxy':
                    data = _commander_starting_halls(local_source.read_bytes())
                    data = _tactical_supplies_script(data)
                    casters = b'    if (unitType == "SpireImperialCaster" || unitType == "APRogueImperialEdictCaster" || unitType == "AP_SoACaster" || unitType == "AP_SoAAutonomousCaster") { return false; }\n'
                    structural_filter = b'bool APRG_IsSlayStructureEffectEligibleType(string unitType) {\n'
                    if data.count(structural_filter) != 1:
                        raise ValueError('Unexpected factor structure filter')
                    data = data.replace(structural_filter, structural_filter + casters)
                    damage_filter = b'    return unitType == "GehennaCruiser" || unitType == "AP_GehennaCruiser" ||'
                    if data.count(damage_filter) != 1:
                        raise ValueError('Unexpected factor damage filter')
                    data = data.replace(damage_filter, damage_filter.replace(b'    return ', b'    return unitType == "SpireImperialCaster" || unitType == "APRogueImperialEdictCaster" || unitType == "AP_SoACaster" || unitType == "AP_SoAAutonomousCaster" || '))
                    if '选择器官'.encode() not in data:
                        button='libNtve_gf_CreateDialogItemButton(d,225,60,c_anchorBottom,0,78,StringToText(stFields[i][1]),StringToText("选择科技"),"");'
                        data=data.replace(button.encode(),('if (stFields[i][3] == "器官") { '+button.replace('选择科技','选择器官')+' } else { '+button+' }').encode())
                    # The macro-base timer used to emit two English chat lines
                    # after the localized HUD was already on screen.
                    data = data.replace(b'APRG_DisplayActiveEffects(player);', b'')
                    anchor = b'bool APRG_Help_Func('
                    dispatch = b'operation = StringWord(message, 2);'
                    start = data.index(anchor)
                    pos = data.index(dispatch, start) + len(dispatch)
                    data = data[:pos] + b'\n    if (SpireHudCommand(operation, message, player)) { return true; }' + data[pos:]
                    local_source = work / 'HUD-APRogue.galaxy'
                    local_source.write_bytes(data[:start] + (ui / 'Hud.galaxy').read_bytes() + b'\n' + data[start:])
                if ui and name in {'Base.SC2Data/UI/Layout/DescIndex.SC2Layout', 'Base.SC2Data/UI/FontStyles.SC2Style'}:
                    if name.endswith('.SC2Layout'):
                        closing, extra = b'</Desc>', b'<Include path="UI/Layout/SpireCoopEffects.SC2Layout"/>'
                    else:
                        closing, extra = b'</StyleFile>', (ui / 'NoticeStyle.xml').read_bytes()
                    data = local_source.read_bytes()
                    if data.count(closing) != 1:
                        raise ValueError('Invalid UI document: ' + name)
                    local_source = work / local_source.name
                    local_source.write_bytes(data.replace(closing, extra + b'\n' + closing))
                if name in {'DocumentInfo', 'DocumentHeader'}:
                    data = local_source.read_bytes()
                    local_source = work / (name + '.runtime')
                    local_source.write_bytes(_runtime_header(data, source) if name == 'DocumentHeader' else _runtime_dependencies(data))
                prepared[name] = local_source
                expected[name] = _file_digest(local_source)
        def open_archive(path, flags=0):
            handle = C.c_void_p()
            if not lib.SFileOpenArchive(str(path), 0, flags, C.byref(handle)):
                raise OSError('Cannot open runtime package: ' + str(path))
            return handle
        def close_archive(handle):
            if not lib.SFileCloseArchive(handle):
                raise OSError('Cannot finalize runtime package: ' + str(stage))
        def update(in_place, names):
            if in_place:
                shutil.copyfile(target, stage)
                handle = open_archive(stage)
            else:
                handle = C.c_void_p()
                if stage.exists():
                    stage.unlink()
                if not lib.SFileCreateArchive(str(stage), 0x00300000, len(members) + 16, C.byref(handle)):
                    raise OSError('Cannot create runtime package: ' + str(stage))
            try:
                if in_place and members.keys() - old_members:
                    if not lib.SFileSetMaxFileCount(handle, len(members) + 16):
                        raise OSError('Cannot expand runtime package file table')
                for name in sorted(removed if in_place else ()):
                    if lib.SFileHasFile(handle, _member_name(name)) and not lib.SFileRemoveFile(handle, _member_name(name), 0):
                        raise OSError('Cannot remove runtime member: ' + name)
                for name in sorted(names):
                    if not lib.SFileAddFileEx(handle, str(prepared[name]), _member_name(name), 0x80000200, 2, 2):
                        raise OSError('Cannot package runtime member: ' + name)
            finally:
                close_archive(handle)
            handle = open_archive(stage, 0x100)
            try:
                for name in names:
                    if _archive_digest(lib, handle, name) != expected[name]:
                        raise OSError('Runtime member verification failed: ' + name)
                for name in removed:
                    if lib.SFileHasFile(handle, _member_name(name)):
                        raise OSError('Removed runtime member is still present: ' + name)
            finally:
                close_archive(handle)
        prepare(changed)
        if incremental:
            try:
                handle = open_archive(target, 0x100)
                try:
                    changed = {n for n in changed if not lib.SFileHasFile(handle, _member_name(n)) or _archive_digest(lib, handle, n) != expected[n]}
                finally:
                    close_archive(handle)
                if changed or removed:
                    update(True, changed)
            except (OSError, ValueError):
                # The existing package is untouched until a verified stage is ready.
                logging.getLogger('Starcraft2').exception('Incremental runtime package update failed; rebuilding %s', target)
                incremental = False
        if not incremental:
            prepare(members)
            update(False, members)
        current = _source_signature(source)[1]
        if current != signature:
            raise OSError('Component source changed during runtime packaging: ' + str(source))
        staged_manifest = work / 'source.json'
        staged_manifest.write_text(json.dumps(signature, ensure_ascii=False), encoding='utf-8')
        if stage.is_file():
            os.replace(stage, target)
        os.replace(staged_manifest, manifest)
    return target

def install():
    from worlds._sc2common.bot import maps
    from worlds._sc2common.bot.paths import Paths
    original = maps.get
    def get(name):
        wanted = (name + '.SC2Map').casefold()
        for folder, directories, _ in os.walk(Paths.MAPS / 'ArchipelagoCampaign'):
            for directory in directories:
                if directory.casefold() == wanted:
                    return maps.Map(compiled_map(Path(folder) / directory, Paths.MAPS))
            directories[:] = [d for d in directories if not d.lower().endswith('.sc2map')]
        return original(name)
    maps.get = get
