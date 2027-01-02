"""Compile editable components into separate API-compatible MPQ map files."""
from pathlib import Path
import ctypes as C
import json
import os
import re
import struct
import hashlib
import slay_nova_campaign
import slay_nova_clocks
import logging
import shutil
import tempfile
from contextlib import contextmanager
import textwrap
from functools import lru_cache

_ACTIVE_PROGRESS = None


@contextmanager
def progress_sink(progress):
    """Route compile progress to the current launch without changing compile logic."""
    global _ACTIVE_PROGRESS
    previous = _ACTIVE_PROGRESS
    _ACTIVE_PROGRESS = progress
    try:
        yield
    finally:
        _ACTIVE_PROGRESS = previous


def _notify_progress(message):
    callback = _ACTIVE_PROGRESS
    if callback is None:
        return
    try:
        callback(message)
    except Exception:
        logging.getLogger('Starcraft2').exception('Runtime package progress callback failed: %s', message)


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

def _purification_circuits(text):
    """Keep the native morph, AP location and chamber sequence on one per-site latch."""
    def change(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError(f'Unexpected Purification circuit script near {old[:75]!r}')
        text = text.replace(old, new)

    change('unit[13] gv_nullCircuits;', '''unit[13] gv_nullCircuits;
point[13] spCircuitSite;
fixed[13] spCircuitFacing;
trigger[13] spCircuitReward;
bool[13] spCircuitDone;
int[13] spCircuitRecovery;''')
    # South-East is unit 2 (slot 1). The original binds both it and West to slot 2.
    # Route AP through the normal map handler so a replacement never needs an
    # event bound to a destroyed handle, and two simultaneous kills cannot double-pay.
    bindings = re.findall(
        r'    TriggerAddEventUnitAbility\((gt_\w+Sector\w+NullCircuit), '
        r'UnitRefFromVariable\("gv_nullCircuits\[(\d+)\]"\), AbilityCommand\("PowerConductorLockMorph", 0\), '
        r'c_abilMorphStageUnitStart, false\);', text)
    slots = set()
    for trigger, original in bindings:
        index = 1 if trigger == 'gt_SouthSectorEastNullCircuit' else int(original)
        slots.add(index)
        start = text.index(f'    TriggerAddEventUnitAbility({trigger},')
        change(text[start:text.index(';', start) + 1], f'    spCircuitReward[{index}] = {trigger};')
    if len(bindings) != 12 or slots != set(range(1, 13)):
        raise ValueError('Unexpected Purification circuit locations')

    for index in range(1, 13):
        unit = f'gv_nullCircuits[{index}]'
        start = text.index(f'    {unit} = UnitFromId(')
        init = text[start:text.index(';', start) + 1]
        change(init, init + f'''
    if (UnitIsValid({unit}) && UnitIsAlive({unit}) && UnitGetType({unit}) == "NullCircuit") {{
        spCircuitSite[{index}] = UnitGetPosition({unit});
        spCircuitFacing[{index}] = UnitGetFacing({unit});
    }}''')

    # A normal lethal hit morphs the lock instead of killing it. Execute/Remove
    # effects bypass that response. Reuse the original count, light and win actions.
    handler = text.index('bool gt_NullCircuitDestroyed_Func (bool testConds, bool runActions) {')
    count = text.index('    gv_objectiveNullCircuitsCount += 1;', handler)
    lookup = text.index('    lv_i = 1;', count)
    pipes = text.index('    if ((lv_powerInhibitorIndex < 10))', lookup)
    end = text.index('    return true;\n}', pipes)
    actions = (text[count:lookup] + text[pipes:end]).replace('EventUnit()', 'circuit')
    # Hitting the global unit limit may prevent even the scenery from being
    # recreated. The destroyed objective must still count in that case.
    start = actions.index('    UnitSetOwner(circuit,')
    end_unit = actions.index('    if ((lv_powerInhibitorIndex < 10))')
    actions = (actions[:start].replace('PingDestroy(libHots_gf_PingStoredForUnit(circuit, 1));',
                                      'if (UnitIsValid(circuit)) { PingDestroy(libHots_gf_PingStoredForUnit(circuit, 1)); }')
               + '    if (UnitIsValid(circuit)) {\n'
               + ''.join('    ' + line for line in actions[start:end_unit].splitlines(keepends=True))
               + '    }\n' + actions[end_unit:])
    actions, checks = re.subn(r'UnitGetType\(gv_nullCircuits\[(\d+)\]\) == "NullCircuitActivated"',
                              r'spCircuitDone[\1]', actions)
    if checks != 12:
        raise ValueError('Unexpected Purification chamber conditions')

    helpers = '''void SpCircuitComplete (unit circuit, int lv_powerInhibitorIndex) {
    if (lv_powerInhibitorIndex < 1 || lv_powerInhibitorIndex > 12 || spCircuitDone[lv_powerInhibitorIndex]) {
        return;
    }
    spCircuitDone[lv_powerInhibitorIndex] = true;
    TriggerExecute(spCircuitReward[lv_powerInhibitorIndex], true, false);
''' + actions + '''}

// Called by the existing objective ping pass. Never use low HP, fog or
// proximity as evidence of destruction. A site must have existed at init.
void SpCircuitCheck (int i) {
    unit u = gv_nullCircuits[i];
    if (spCircuitDone[i] || spCircuitSite[i] == null || libVCMI_gf_GameIsOver()) {
        return;
    }
    if (UnitIsValid(u) && UnitIsAlive(u)) {
        if (UnitGetType(u) == "NullCircuitActivated") {
            SpCircuitComplete(u, i);
            return;
        }
        if (spCircuitRecovery[i] == 0) {
            return;
        }
    }
    if (spCircuitRecovery[i] == 0) {
        PingDestroy(libHots_gf_PingStoredForUnit(u, 1));
        spCircuitRecovery[i] = 1;
        u = UnitGroupUnit(UnitCreate(1, "NullCircuit", c_unitCreateIgnorePlacement, gv_pLAYER_02_DOMINION5, spCircuitSite[i], spCircuitFacing[i]), 1);
        gv_nullCircuits[i] = u;
        if (UnitIsValid(u)) {
            UnitIssueOrder(u, Order(AbilityCommand("PowerConductorLockMorph", 0)), c_orderQueueReplace);
        }
        return;
    }
    // If the original ability was disabled, restore its final form once.
    spCircuitRecovery[i] += 1;
    if (spCircuitRecovery[i] == 3) {
        if (UnitIsValid(u) && UnitIsAlive(u)) {
            UnitRemove(u);
        }
        u = UnitGroupUnit(UnitCreate(1, "NullCircuitActivated", c_unitCreateIgnorePlacement, gv_pLAYER_02_DOMINION6, spCircuitSite[i], spCircuitFacing[i]), 1);
        gv_nullCircuits[i] = u;
        SpCircuitComplete(u, i);
    }
}

'''
    text = (text[:handler] + helpers + text[handler:count] + text[lookup:pipes]
            + '    SpCircuitComplete(EventUnit(), lv_powerInhibitorIndex);\n' + text[end:])
    change('                lv_nullCircuit = gv_nullCircuits[lv_i];', '''                SpCircuitCheck(lv_i);
                lv_nullCircuit = gv_nullCircuits[lv_i];
                if (!UnitIsValid(lv_nullCircuit) || !UnitIsAlive(lv_nullCircuit)) {
                    continue;
                }''')
    change('    unit lp_inhibitorUnit = auto_gf_TrackNullCircuitReticleAndTextTag_lp_inhibitorUnit;',
           '''    unit lp_inhibitorUnit = auto_gf_TrackNullCircuitReticleAndTextTag_lp_inhibitorUnit;
    actor spCircuitReticle = libHots_gf_ActorForUnit(lp_inhibitorUnit, 1);
    int spCircuitLabel = libHots_gf_TextTagForUnit(lp_inhibitorUnit, 1);''')
    change('libNtve_gf_KillModel(libHots_gf_ActorForUnit(lp_inhibitorUnit, 1));', 'libNtve_gf_KillModel(spCircuitReticle);')
    change('TextTagDestroy(libHots_gf_TextTagForUnit(lp_inhibitorUnit, 1));', 'TextTagDestroy(spCircuitLabel);')
    change('while (!((UnitGetType(lp_inhibitorUnit) == "NullCircuitActivated")))',
           'while (UnitIsValid(lp_inhibitorUnit) && UnitIsAlive(lp_inhibitorUnit) && UnitGetType(lp_inhibitorUnit) != "NullCircuitActivated")')
    return text


def _growing_shadow_base(text):
    # RaceSwapUnits replaces the preplaced Nexus before the rescue. Its handle
    # remains non-null but invalid. Do not operate on that dead handle or on an
    # unrelated LastReplacedUnit for the other races.
    pattern = r'(?m)^    [^\n]*UnitFromId\(254\)[^\n]*(?:\n    UnitBehaviorAdd\(libNtve_gf_LastReplacedUnit\(\), "AP_SOARadar"[^\n]*)?'
    text, count = re.subn(pattern, lambda match:
        '    if (UnitIsValid(UnitFromId(254)) && UnitGetType(UnitFromId(254)) == "AP_Nexus") {\n'
        + '        ' + match.group().strip().replace('\n    ', '\n        ') + '\n    }', text)
    if count != 8:
        raise ValueError('Growing Shadow Nexus actions changed')
    return text


def _echoes_rescue(text):
    # RaceSwapUnits removes two of each preplaced trio. Never use an invalid
    # unit as an actor scope or kill an unrelated ActorLastCreated on failure.
    if 'bool SpireEchoPresent(' in text:
        return text

    def change(old, new, count=1):
        nonlocal text
        if text.count(old) != count:
            raise ValueError('Echoes rescue anchor changed: ' + old[:70])
        text = text.replace(old, new)

    change('UnitGetPosition(UnitFromId(2))', 'SpireEchoBasePosition()', 3)
    first = 'bool gt_FactionSwapInit_Func ('
    change(first, '''bool SpireEchoPresent(int id) {
    unit u = UnitFromId(id);
    return u != null && UnitIsValid(u) && UnitIsAlive(u);
}

unit SpireEchoSurvivor(int prot, int terr, int zerg) {
    if (SpireEchoPresent(prot)) { return UnitFromId(prot); }
    if (SpireEchoPresent(terr)) { return UnitFromId(terr); }
    if (SpireEchoPresent(zerg)) { return UnitFromId(zerg); }
    return null;
}

point SpireEchoBasePosition() {
    if (SpireEchoPresent(2)) { return UnitGetPosition(UnitFromId(2)); }
    return Point(57.5,36.5);
}

''' + first)
    change('setPlayerFaction(gv_p02_ZERG_LOW_GROUND_AI, lib5BD4895D_gv_aP_Core_Faction_RAYNORS_RAIDERS)',
           'setPlayerFaction(gv_p01_USER, lib5BD4895D_gv_aP_Core_Faction_RAYNORS_RAIDERS)')
    change('    gv_overseer = UnitFromId(1542887170);', '    gv_overseer = null;')
    change('    libNtve_gf_KillModel(gv_overseerTutorial);\n    TextTagDestroy(gv_overseerTutorial2);',
           '''    if (gv_overseerTutorial != null) {
        libNtve_gf_KillModel(gv_overseerTutorial);
        gv_overseerTutorial = null;
    }
    if (gv_overseerTutorial2 != c_textTagNone) {
        TextTagDestroy(gv_overseerTutorial2);
        gv_overseerTutorial2 = c_textTagNone;
    }''')
    rescue = 'bool gt_ZeratulFindsObserver_Func (bool testConds, bool runActions) {'
    change(rescue, rescue + '\n    unit detector;')
    start = text.index('    SoundPlayOnUnit(SoundLink("Observer_Pissed"', text.index(rescue))
    end = text.index('    return true;', start)
    text = text[:start] + '''    detector = SpireEchoSurvivor(355,1427529222,1945346625);
    if (detector == null) { return true; }
    if (SpireEchoPresent(1427529222)) { libNtve_gf_ShowHideUnit(detector, true); }
    UnitSetOwner(detector, gv_p01_USER, true);
    UnitFlashSelection(detector, 1.0);
    if (SpireEchoPresent(355)) {
        SoundPlayOnUnit(SoundLink("Observer_Pissed", 3), PlayerGroupAll(), detector, 0.0, 100.0, 0.0);
        gv_observerPingModel = libNtve_gf_AttachModelToUnit(detector, "BriefingUnitSelectProtossSmall", "Ref_Origin");
    }
    else if (SpireEchoPresent(1427529222)) {
        UnitBehaviorAdd(detector, "AP_MercAirDrop", detector, 1);
    }
    else {
        gv_overseer = detector;
        TriggerExecute(gt_OverseerTutorial, true, false);
    }
    UIAlertUnit("Trigger", gv_p01_USER, StringExternal("Param/Value/DFB5B538"), null, detector);
    TriggerExecute(gt_TransmissionZeratulFindsObserverQ, true, false);
    Wait(6.0, c_timeGame);
    if (gv_observerPingModel != null) { libNtve_gf_KillModel(gv_observerPingModel); }
''' + text[end:]
    for side, gate, barracks, infested in (('North', 88, 1843174687, 639999698),
                                            ('South', 173, 877091283, 573290656)):
        found = f'bool gt_WarpGate{side}Found_Func (bool testConds, bool runActions) {{'
        change(found, found + '\n    unit site;')
        start = text.index('        MinimapPing(', text.index(found))
        end = text.index('        TriggerExecute(gt_ObjectivePowerTheObelisksCreateQ', start)
        model = f'gv_{side.lower()}GatePingModel'
        ping = text[start:text.index('        libNtve_gf_AttachModelToUnit(', start)]
        ping = ping.replace(f'UnitFromId({gate})', 'site')
        text = (text[:start] + f'        site = SpireEchoSurvivor({gate},{barracks},{infested});\n'
                '        if (site != null) {\n' + ''.join('    ' + line for line in ping.splitlines(True)) +
                f'            {model} = libNtve_gf_AttachModelToUnit(site, "BriefingUnitSelectProtoss", "Ref_Origin");\n'
                '        }\n' + text[end:])
        change(f'        libNtve_gf_KillModel({model});',
               f'        if ({model} != null) {{ libNtve_gf_KillModel({model}); {model} = null; }}', 3)
    # A second race's Pylon/Tumor can fire the generic construction event. Only
    # the building that survived the initial faction swap may award a rescue.
    for trigger, target in (
        ('WarpGateNorthPowered', 88), ('BarracksNorthTumor', 639999698), ('BarracksNorthRepaired', 1843174687),
        ('WarpGateSouthPowered', 173), ('BarracksSouthTumor', 573290656), ('BarracksSouthRepaired', 877091283),
        ('RoboFacNorthPowered', 29), ('FactoryNorthTumor', 451138147), ('FactoryNorthRepaired', 2045466318),
        ('RoboFacSouthPowered', 170), ('FactorySouthTumor', 1866505017), ('FactorySouthRepaired', 846607238),
        ('RoboBayPowered', 174), ('HydraliskDenTumor', 569006741), ('ArmoryRepaired', 1764275339),
    ):
        anchor = f'bool gt_{trigger}_Func (bool testConds, bool runActions) {{'
        change(anchor, anchor + f'\n    if (!SpireEchoPresent({target})) {{ return false; }}')
    # Skip only the missing race's staging actions. Keep dialogue, timing,
    # rescues, and objective updates independent of optional units.
    staged = (154,455,449308468,907421424,1859332548,1846237655,1366525272,1146706286,310653054,1402702505,
              90,1427529222,1079859270,1542887170,1843174687,877091283,2045466318,846607238,1764275339,
              639999698,573290656,451138147,1866505017,569006741)
    acts = r'libNtve_gf_(?:ShowHideUnit|PauseUnit|RescueUnit)|ActorCreate|Unit(?:IssueOrder|SetPosition|SetState|SetOwner|SetPropertyFixed|BehaviorRemove)'
    return re.sub(r'(?m)^( +)((?:' + acts + r')\([^\n]*?UnitFromId\((' + '|'.join(map(str, staged)) + r')\)[^\n]*;)$',
                  r'\1if (SpireEchoPresent(\3)) { \2 }', text)


def _fix_side_objective_script(text, map_name):
    if map_name == 'ap_echoes_of_the_future.sc2map':
        return _echoes_rescue(text)
    if map_name == 'ap_the_growing_shadow.sc2map':
        return _growing_shadow_base(text)
    if map_name == 'ap_the_great_train_robbery.sc2map':
        # A train car's native 50,000 HP is overwritten on the instance only.
        # VitalMaxFractionArray still uses that catalog value (12% gave +6005).
        # Seed the train owner's base stats from the map's own difficulty table
        # before any car exists. Keep the conjoined life pools and spawn code.
        anchor = re.search(r'(?m)^    lv_trainMaxLife = libNtve_gf_DifficultyValueFixed\([^;]+\);', text)
        if anchor is None or text.count('lv_trainMaxLife = ') != 1:
            raise ValueError('Train difficulty life initialization changed')
        bases = ''.join(
            f'\n    CatalogFieldValueSet(c_gameCatalogUnit, "{car}", "{stat}", '
            'gv_pLAYER_06_TRAIN, FixedToString(lv_trainMaxLife, 0));'
            for car in ('TarsonisEngine', 'TarsonisEngineFast', 'FreightCar', 'Caboose')
            for stat in ('LifeStart', 'LifeMax')
        )
        return text[:anchor.end()] + bases + text[anchor.end():]
    if map_name == 'ap_purification.sc2map':
        return _purification_circuits(text)
    if map_name == 'ap_evacuation.sc2map':
        # The native AP load event deletes every Chrysalis when the reward
        # locations are unavailable. Keep the map objective on journey retries.
        remove_on_load = ('    TriggerAddEventGeneric(gt_ResearchObjectiveChrysalisRemove, '
                          'lib5BD4895D_gv_aP_Core_LOAD_FINISHED_EVENT);')
        if text.count(remove_on_load) != 1:
            raise ValueError('Unexpected Evacuation chrysalis cleanup trigger')
        text = text.replace(remove_on_load, '    TriggerEnable(gt_ResearchObjectiveChrysalisRemove, false);')
        # Player 6 is the Zerg ambush roster. Isolate the three pickups
        # before enemy modifiers run, retaining the original handles for AP.
        for uid in (2010,397,612):
            marker = f'    UnitSetState(UnitFromId({uid}), c_unitStateTargetable, false);'
            if text.count(marker)!=1:
                raise ValueError('Unexpected Evacuation pickup owner')
            text = text.replace(marker, f'    UnitSetOwner(UnitFromId({uid}),0,false);\n'+marker)
        # After a variant morph the original Zergling command no longer
        # belongs to the unit. Use its actual up command before AI handoff.
        helper = """void SpireEvacuationUnburrow(unit u,bool lc_toggle) {
    string kind=UnitGetType(u);
    string link="BurrowZerglingUp";
    if (kind=="AP_ImpalerBurrowed") { link="AP_UnburrowImpaler"; }
    else if (kind=="AP_LurkerBurrowed") { link="AP_BurrowLurkerUp"; }
    else if (kind=="AP_ZerglingBurrowed" || kind=="AP_RoachBurrowed" ||
             kind=="AP_HydraliskBurrowed" || kind=="AP_BanelingBurrowed" || kind=="AP_UltraliskBurrowed") {
        link="AP_Burrow"+StringSub(kind,4,StringLength(kind)-8)+"Up";
    }
    else if (kind=="UltraliskBurrowed") { link="BurrowUltraliskUp"; }
    else if (kind=="RoachBurrowed") { link="BurrowRoachUp"; }
    else if (kind=="HydraliskBurrowed") { link="BurrowHydraliskUp"; }
    else if (kind=="BanelingBurrowed") { link="BurrowBanelingUp"; }
    if (!UnitAbilityExists(u,link)) {
        if (!UnitAbilityExists(u,"BurrowZerglingUp")) { return; }
        link="BurrowZerglingUp";
    }
    if (lc_toggle) { UnitIssueOrder(u,OrderSetAutoCast(AbilityCommand(link,0),true),c_orderQueueReplace); }
    else { UnitIssueOrder(u,Order(AbilityCommand(link,0)),c_orderQueueReplace); }
}

"""
        anchor = 'void gf_AttackwithUnburrowingUnits (int lp_player, unitgroup lp_units) {'
        if text.count(anchor) != 1:
            raise ValueError('Unexpected Evacuation ambush')
        text = text.replace(anchor, helper+anchor)
        for u in ('lv_u', 'UnitLastCreated()', 'autoE1052B09_var'):
            auto = u=='autoE1052B09_var'
            command = 'AbilityCommand("BurrowZerglingUp", 0)'
            order = f'OrderSetAutoCast({command}, true)' if auto else f'Order({command})'
            marker = f'UnitIssueOrder({u}, {order}, c_orderQueueReplace);'
            if text.count(marker)!=1:
                raise ValueError('Unexpected Evacuation unburrow command')
            text = text.replace(marker,f'SpireEvacuationUnburrow({u},{str(auto).lower()});')
        # Snapshot both handles before the seven-second wait. Other actors
        # can be created and another tip can fire before this one finishes.
        start = text.index('bool gt_ChrysalisPing_Func (')
        end = text.index('\n}',start)
        ping = (text[start:end].replace('    unit lv_unit;', '    unit lv_unit;\n    actor lv_eggMarker;')
                .replace('    for (auto9777FDD0_i', '    lv_eggMarker=libNtve_gf_ActorLastCreated();\n    for (auto9777FDD0_i')
                .replace('UnitIsAlive(gv_chrysalisPingUnit)', 'UnitIsAlive(lv_unit)')
                .replace('libNtve_gf_KillModel(libNtve_gf_ActorLastCreated());',
                         'if (lv_eggMarker!=null) { libNtve_gf_KillModel(lv_eggMarker); }'))
        text = text[:start]+ping+text[end:]
        # The original tip grants vision for just ten seconds and only fires once.
        # Keep sight on the discovered item itself, not on the surrounding route.
        text = text.replace('void InitGlobals () {', 'revealer[3] spireEggSight;\nvoid InitGlobals () {', 1)
        for index, uid in enumerate((2010, 397, 612)):
            marker = f'    gv_chrysalisPingUnit = UnitFromId({uid});'
            if text.count(marker) != 1:
                raise ValueError('Missing Evacuation tip '+str(uid))
            text = text.replace(marker, marker + f'''
    if (!UnitIsAlive(gv_chrysalisPingUnit)) {{ return true; }}
    spireEggSight[{index}]=VisRevealerCreate(gv_p1_USER,RegionCircle(UnitGetPosition(gv_chrysalisPingUnit),1.25));''')
            anchor = '    UnitKill(EventUnit());\n    gv_bonusObjectiveCollectChrysalisFound += 1;'
            if text.count(anchor) != 1:
                raise ValueError('Unexpected chrysalis collection')
            text = text.replace(anchor, f'''    if (EventUnit()==UnitFromId({uid}) && spireEggSight[{index}]!=null) {{
        VisRevealerDestroy(spireEggSight[{index}]);
        spireEggSight[{index}]=null;
    }}
''' + anchor)
        return text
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
        # Attach before the AI consumes the batch, including buildingless lanes.
        attach = '        auto541CD92D_g = UnitLastCreatedGroup();'
        if body.count(attach) != 1:
            raise ValueError('Essence wave handoff changed')
        body = body.replace(attach, '''        if (spireVoidActive && spireVoidAct == 3 && spireVoidTick >= spireEssenceNextEscort && SpireVoidHostile(lp_pLAYER)) {
            SpireVoidReinforceWave(null, spireRiftBatch);
        }
''' + attach)
        body = body.replace(dispatch, '        SpireVoidWatchAssault(spireRiftBatch,APRG_GetPrimaryPlayer(),'
                            'gv_kERRIGAN,null,MaxI(8,FixedToInt(lp_dELAY) + 5));\n' + dispatch)
        return (match['head'] + '    unitgroup spireRiftStock;\n    unitgroup spireRiftBatch;\n'
                + body.replace(old, new).replace('UnitLastCreatedGroup()', 'spireRiftBatch'))

    updated = _VOID_FUNCTION.sub(patch, text)
    if updated == text:
        raise ValueError('The Essence of Eternity stream trigger missing')
    # The layout animation can leave the panel visible after its flag changes.
    anchor = 'lib5BD4895D_gf_AP_Core_MapConfig_setChatboxPosition(c_anchorTopRight, 500, 350, 0, 175);'
    if updated.count(anchor) != 1 or updated.count('void InitTriggers () {') != 1:
        raise ValueError('Essence chat controls changed')
    updated = updated.replace(anchor, anchor.replace('0, 175);', '32, 215);'))
    updated = updated.replace('void InitTriggers () {', '''bool SpireEssenceChatClick(bool testConds, bool runActions) {
    if (!runActions) { return true; }
    if (EventDialogControl() == lib5BD4895D_gv_aP_Core_chatbox.lv_hidebutton) {
        lib5BD4895D_gf_AP_Core_showHideChatbox(EventPlayer(), false);
    }
    else if (EventDialogControl() == lib5BD4895D_gv_aP_Core_chatbox.lv_showbutton) {
        lib5BD4895D_gf_AP_Core_showHideChatbox(EventPlayer(), true);
    }
    return true;
}

void InitTriggers () {
    spireVoidEssenceLanes = true;
    TriggerAddEventDialogControl(TriggerCreate("SpireEssenceChatClick"), c_playerAny, c_invalidDialogControlId, c_triggerControlEventTypeClick);''')
    return updated


def _void_amon_chasms(text):
    # The trigger catalog no longer attaches the legacy story-to-K5 morph.
    # Never rebuild a live command card on spawn or revival.
    if 'SpireEpilogueStoryHero_' in text:
        text = text.replace('UnitAbilityRemove(gv_kerrigan, "AP_PS_AmonNormalKerrigan");', '')
        text = text.replace('''if (UnitAbilityExists(hero, "AP_PS_AmonNormalKerrigan")) {
                    UnitAbilityRemove(hero, "AP_PS_AmonNormalKerrigan");
                }''', '')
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
            # Other armies can already consume the entire AI supply budget.
            cap = 'PlayerGetPropertyInt(gv_pLAYER_ZERG_MAIN, c_playerPropSuppliesUsed) >= 300'
            body = replace_once(body, ' || (' + cap + ')', '')
            new = '''    if (!UnitIsAlive(lp_nydus) || gv_gameOver) { return; }
    spireNydusStock = SpireVoidNydusStock(lp_nydus);
    if (PlayerGetPropertyInt(gv_pLAYER_ZERG_MAIN, c_playerPropSuppliesUsed) >= 300) {
        lp_qty = MinI(lp_qty, 6 - SpireVoidLiveStock(spireNydusStock,gv_pLAYER_ZERG_MAIN));
        if (lp_qty <= 0) { Wait(lp_time, lp_timeType); return; }
    }
    if (spireVoidActive) {
        lp_qty = SpireVoidSpecialSpawnRoom(SpireVoidLimitSpawnBatch(lp_qty,29,spireNydusStock));
        if (lp_qty <= 0) { Wait(lp_time, lp_timeType); return; }
    }
    auto56D3AD49_g = SpireVoidCreateFacingPointBatch(lp_qty, lp_type, 0, gv_pLAYER_ZERG_MAIN, libNtve_gf_PointOffsetTowardsPoint(UnitGetPosition(lp_nydus), 1.0, UnitGetPosition(gv_artifact)), UnitGetPosition(gv_artifact), true);
    if (spireNydusStock != null) {
        UnitGroupAddUnitGroup(spireNydusStock,auto56D3AD49_g);
        if (spireVoidActive) { SpireVoidTrackSpecialGroup(auto56D3AD49_g); }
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


# Act III NCO: seconds after macro control, interval, squad size, hostile base slots.
# Dark Skies has no stable hostile town: join the Tal'darim lane waves instead.
_VOID_NOVA_ASSAULTS = {
    'ap_trouble_in_paradise': (210, 105, 2, (5, 6, 7)),
    'ap_night_terrors': (180, 105, 2, (2, 4, 8)),
    'ap_flashpoint': (180, 90, 2, (2, 3)),
    'ap_dark_skies': (180, 40, 3, (4,)),
    'ap_end_game': (210, 120, 3, (2, 3, 6)),
}

_VOID_TIMED_ASSAULT_MAPS = frozenset({
    'ap_the_host', 'ap_death_from_above', 'ap_planetfall', 'ap_steps_of_the_rite',
    'ap_rak_shir', 'ap_salvation', 'ap_old_soldiers', 'ap_hand_of_darkness',
    'ap_forbidden_weapon', 'ap_harbinger_of_oblivion', 'ap_temple_of_unification',
    'ap_shatter_the_sky', 'ap_domination', 'ap_the_spear_of_adun',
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


# These are the post-expansion cleanup handlers shared by watched and
# skipped cutscenes. Rendezvous is intentionally active from its holdout.
_COMBAT_PHASE_CLEANUP = {
    # The escort trigger waits for the phase change; it is already running
    # during the approach. Use the actual handover after the rescue instead.
    'ap_evacuation': 'SwitchtoEscortPhase',
    'ap_echoes_of_the_future': 'MidCineCleanup',
    'ap_maw_of_the_void': 'BaseMidCleanup',
    'ap_supernova': 'MidCleanup',
    'ap_harvest_of_screams': 'MidRecoverBroodCleanup',
    'ap_infested': 'MidCleanup',
    'ap_lab_rat': 'MidCleanup',
    'ap_phantoms_of_the_void': 'MidCleanup',
    'ap_the_crucible': 'MidCleanup',
    'ap_into_the_void': 'MidCleanup',
    'ap_the_essence_of_eternity': 'MidCleanup',
    'ap_the_growing_shadow': 'MidPlayerBaseCleanup',
    'ap_unsealing_the_past': 'MidCleanup',
}


# These playable-area changes have no macro-base handoff. Keep the original
# player setup and wait for the first actual play area, including both choices
# of district in Flashpoint. Bonus rooms and briefing-only resets do not count.
_VOID_EXPANSION_CLEANUP = {
    'ap_flashpoint': ('Top1Cleanup', 'Right1Cleanup'),
    'ap_end_game': ('MidCleanup',),
    'ap_trouble_in_paradise': ('MidCleanup',),
    'ap_the_escape': ('MidCleanup',),
    'ap_enemy_intelligence': ('MidCleanup',),
    'ap_in_the_enemy_s_shadow': ('MidCleanup',),
    'ap_back_in_the_saddle': ('MidCleanupStage2',),
    'ap_conviction': ('CinematicElevatorTransitionMidCleanup',),
    'ap_with_friends_like_these': ('MidCleanup',),
    'ap_evil_awoken': ('MidVoidCatalystDestroyedCleanup',),
    'ap_templar_s_return': ('MidCitadelTempleCleanup',),
    'ap_the_infinite_cycle': ('MidShrine1Cleanup',),
    'ap_ghost_of_a_chance': ('P1DoneSwitchtoPlatform2',),
    'ap_belly_of_the_beast': ('_2InitBroodchamber',),
    'ap_supreme': ('YagdraIntroCleanupSkipped', 'YagdraIntroCleanupNotSkipped'),
}


# One-stage missions already have workers and buildings while their intro
# still controls the player. Use the native gameplay dispatch, shared by the
# watched and skipped intro, not an elapsed-time guess. Liberation Day has
# separate skip/watch dispatches. These never replace expansion handoffs.
_START_GAME_DISPATCH = re.compile(
    r'(?m)^([ \t]*)TriggerExecute\(gt_StartGame(?:Q|Stage01|Stage1Q?|Warehouse|TacticalPhase)?, true, (?:true|false)\);'
)


def _combat_phase(text, map_id):
    cleanup = _COMBAT_PHASE_CLEANUP.get(map_id)
    entry = 'void InitMap () {'
    if not cleanup:
        phases = _VOID_EXPANSION_CLEANUP.get(map_id)
        if not phases:
            if map_id == 'ap_rendezvous' or not _START_GAME_DISPATCH.search(text):
                return text
            if text.count(entry) != 1:
                raise ValueError('Unexpected mission initialization in ' + map_id)
            text = _START_GAME_DISPATCH.sub(r'\1APRG_OpenCombatPhase();\n\g<0>', text)
            return text.replace(entry, entry + '\n    g_aprgRequiresCombatPhase = true;')
        if text.count(entry) != 1:
            raise ValueError('Unexpected expansion initialization in ' + map_id)
        for handler in phases:
            start = text.index('bool gt_' + handler + '_Func (')
            end = text.index('\n}', start)
            pos = text.rindex('    return true;', start, end)
            if text[pos:end].strip() != 'return true;':
                raise ValueError('Unexpected expansion handoff in ' + map_id)
            text = text[:pos] + '    SpireVoidOpenPhase();\n' + text[pos:]
        return text.replace(entry, entry + '\n    spireVoidAwaitingExpansion = true;')
    start = text.index('bool gt_' + cleanup + '_Func (')
    end = text.index('\n}', start)
    pos = text.rindex('    return true;', start, end)
    if text.count(entry) != 1 or text[pos:end].strip() != 'return true;':
        raise ValueError('Unexpected combat phase anchors in ' + map_id)
    text = text[:pos] + '    APRG_OpenCombatPhase();\n' + text[pos:]
    setup = '\n    g_aprgRequiresCombatPhase = true;'
    if map_id == 'ap_evacuation':
        setup += '\n    g_aprgHansonEscort = true;'
    return text.replace(entry, entry + setup)


_QUEST_MAPS = {'ap_echoes_of_the_future', 'ap_fire_in_the_sky', 'ap_into_the_void', 'ap_devils_playground'}
_QUEST_SWEEPS = {
    'ap_into_the_void': ('E088AAFB', '043C884C', '16090407', 'gv_cinematicHiddenUnits'),
    'ap_devils_playground': ('00000058', '1ADD92CE', 'AF7E985D', 'gv_victoryHiddenUnitGroup'),
}


def _quest_gui(data, mission):
    """Amend the mission's GUI actions in the private copy only."""
    from copy import deepcopy
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    nodes = {(e.get('Type'), e.get('Id')): e for e in root.findall('Element')}

    def make(kind, template=None):
        uid = hashlib.sha256(f'{mission}:quest:{len(nodes)}'.encode()).hexdigest()[:8].upper()
        if (kind, uid) in nodes:
            raise ValueError('Campaign GUI identifier collision')
        elem = ET.Element('Element', Type=kind) if template is None else deepcopy(template)
        elem.set('Id', uid)
        nodes[kind, uid] = elem
        root.append(elem)
        for edge in elem:
            if edge.get('Type') in ('FunctionCall', 'Param') and not edge.get('Library'):
                edge.set('Id', make(edge.get('Type'), nodes[edge.get('Type'), edge.get('Id')]).get('Id'))
        return elem

    def call(func, *params):
        elem = make('FunctionCall')
        ET.SubElement(elem, 'FunctionDef', Type='FunctionDef', Library='Ntve', Id=func)
        for param, variable, library in params:
            arg = make('Param')
            ET.SubElement(arg, 'ParameterDef', Type='ParamDef', Library='Ntve', Id=param)
            ET.SubElement(arg, 'Variable', Type='Variable', Id=variable, **({'Library': library} if library else {}))
            ET.SubElement(elem, 'Parameter', Type='Param', Id=arg.get('Id'))
        return elem.get('Id')

    if mission == 'ap_echoes_of_the_future':
        # Reuse the nested Triggering Unit expression, removing only Unit Type.
        nodes['Param', '4BCAD8F1'].find('FunctionCall').set('Id', '88D0E98F')
        root.remove(nodes['FunctionCall', 'CC35E79A'])
        root.remove(nodes['Param', '3137A5C8'])
        right = nodes['Param', '11B12BC2']
        if right.findtext('Value') != 'Zeratul':
            raise ValueError('Unexpected Zeratul defeat condition')
        for tag in ('Value', 'ValueType', 'ValueGameType'):
            right.remove(right.find(tag))
        ET.SubElement(right, 'Variable', Type='Variable', Id='F2C77C45')
    elif mission == 'ap_fire_in_the_sky':
        # A shot from outside a nest skips both the launch scheduler and
        # the +1 paired with the next ship's -1. Restore both on destruction.
        trigger = nodes['Trigger', 'D23039EF']
        lock = make('FunctionCall', nodes['FunctionCall', 'AE82D352'])
        left, right = [nodes['Param', p.get('Id')] for p in lock.findall('Parameter')]
        left.find('Variable').set('Id', 'FE682514')
        right.find('Value').text = '1'
        branch = deepcopy(nodes['FunctionCall', 'CF960CEA'])
        branch.remove(branch.find('SubFunctionType'))
        guard = branch.find("FunctionCall[@Id='26284E1E']")
        guard.set('Id', 'C1846624')
        start = make('FunctionCall', branch)
        condition = nodes['FunctionCall', start.findall('FunctionCall')[1].get('Id')]
        condition.find('SubFunctionType').set('Id', '00000003')
        pos = list(trigger).index(trigger.find("Action[@Id='AE82D352']"))
        for offset, node in enumerate((lock, start), 1):
            trigger.insert(pos + offset, ET.Element('Action', Type='FunctionCall', Id=node.get('Id')))
        # A launch bookmark need not fire (e.g. when skipping cinematics).
        # The existing launch action rejects duplicates while a ship is alive.
        launch = nodes['Trigger', 'C299F9AE']
        delay = make('FunctionCall', nodes['FunctionCall', '5DAF151F'])
        nodes['Param', delay.find('Parameter').get('Id')].find('Value').text = '10.0'
        ET.SubElement(launch, 'Action', Type='FunctionCall', Id=delay.get('Id'))
        retry = deepcopy(nodes['FunctionCall', '970DC834'])
        retry.remove(retry.find("FunctionCall[@Id='F2C21FEF']"))
        retry.find("FunctionCall[@Id='304890AD']").set('Id', 'C4E10699')
        retry = make('FunctionCall', retry)
        execute = nodes['FunctionCall', retry.find('FunctionCall').get('Id')]
        target = next(nodes['Param', p.get('Id')].find('ValueElement') for p in execute.findall('Parameter')
                      if nodes['Param', p.get('Id')].find('ValueElement') is not None)
        target.set('Id', '1C617A66')
        ET.SubElement(launch, 'Action', Type='FunctionCall', Id=retry.get('Id'))
        # Reissue the original route after the launch lock, in case the
        # ship was stunned as it emerged and rejected its first move order.
        cruiser = nodes['Trigger', '1C617A66']
        move = make('FunctionCall', nodes['FunctionCall', '20BD4133'])
        alive = make('FunctionCall', nodes['FunctionCall', '4F0FCE6D'])
        alive.find('SubFunctionType').set('Id', '00000003')
        nodes['Param', alive.findall('Parameter')[2].get('Id')].find('Value').text = 'true'
        move.insert(1, ET.Element('SubFunctionType', Type='SubFuncType', Library='Ntve', Id='00000004'))
        action = make('FunctionCall')
        ET.SubElement(action, 'FunctionDef', Type='FunctionDef', Library='Ntve', Id='00000137')
        for child in (alive, move):
            ET.SubElement(action, 'FunctionCall', Type='FunctionCall', Id=child.get('Id'))
        pos = list(cruiser).index(cruiser.find("Action[@Id='330C8AAC']"))
        cruiser.insert(pos, ET.Element('Action', Type='FunctionCall', Id=action.get('Id')))
    else:
        if mission == 'ap_into_the_void':
            event = call('00000090', ('00000159', 'C8AD8BF0', None))
            nodes['Trigger', 'AE1EA5C5'].insert(1, ET.Element('Event', Type='FunctionCall', Id=event))
            # The cinematic's Stukov order may be interrupted. Use the same
            # bounded Wait Until as Fire in the Sky's scourge hit sequence.
            wait = nodes['FunctionCall', '3021CD9F']
            wait.find("FunctionDef[@Id='E89F1335']").set('Id', '01DD8AFF')
            nodes['Param', '33B3AC74'].find('ParameterDef').set('Id', '87841E09')
            nodes['Param', '462B50A0'].find('ParameterDef').set('Id', '8832229B')
            nodes['FunctionCall', 'AD08CDD4'].find('SubFunctionType').set('Id', '60A877ED')
            limit = make('Param', nodes['Param', '33B3AC74'])
            limit.find('ParameterDef').set('Id', '4ECD6D66')
            limit.find('Value').text = '10.0'
            wait.insert(3, ET.Element('Parameter', Type='Param', Id=limit.get('Id')))
        trigger, loop, group, _ = _QUEST_SWEEPS[mission]
        owner = nodes['Trigger', trigger]
        pos = list(owner).index(owner.find(f"Action[@Id='{loop}']"))
        for index, unit in enumerate(('BDB6AADE', 'C60D2412')):
            remove = call('90CBEC01', ('834C89B2', unit, '5BD4895D'), ('3CACD790', group, None))
            owner.insert(pos + index, ET.Element('Action', Type='FunctionCall', Id=remove))
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _quest_script(data, mission):
    """Project _quest_gui into the launcher's precompiled mission script."""
    text = data.decode('utf8').replace('\r\n', '\n')
    if mission == 'ap_echoes_of_the_future':
        text = slay_nova_campaign._patch_trigger(text, 'DefeatZeratulDies',
            'UnitGetType(EventUnit()) == "Zeratul"', 'EventUnit() == gv_zeratul')
    elif mission == 'ap_fire_in_the_sky':
        marker = '    gv_gorgonAttacker = 0;'
        text = slay_nova_campaign._patch_trigger(text, 'GorgonDestroyed', marker, marker + '''
    gv_clear2FireCheckCount = 1;
    if ((gv_cinematicSkipCheck == false)) {
        gv_cinematicSkipCheck = true;
        TriggerExecute(gt_GorgonLaunchSchedule, true, false);
    }''')
        marker = '    CutscenePlay(gv_scene_GorgonLaunch);'
        text = slay_nova_campaign._patch_trigger(text, 'GorgonLaunchPlay', marker, marker + '''
    Wait(10.0, c_timeGame);
    if ((gv_gorgonPing != c_invalidPingId)) {
        TriggerExecute(gt_GorgonFirstCruiser02, true, false);
    }''')
        marker = '    gv_gorgonBeingSpawned = false;'
        text = slay_nova_campaign._patch_trigger(text, 'GorgonFirstCruiser02', marker, '''
    if ((UnitIsAlive(gv_tHE_ONE_GORGON) == true)) {
        UnitIssueOrder(gv_tHE_ONE_GORGON, OrderTargetingPoint(AbilityCommand("move", 0), PointFromId(13)), c_orderQueueReplace);
    }
''' + marker)
    else:
        if mission == 'ap_into_the_void':
            event = '    TriggerAddEventPlayerEffectUsed(gt_VictoryDefeatNarudCompleted, c_playerAny, "NarudEpilogueLowHPSet");'
            if text.count(event) != 1:
                raise ValueError('Unexpected Narud victory event')
            text = text.replace(event, event + '\n    TriggerAddEventUnitDied(gt_VictoryDefeatNarudCompleted, UnitRefFromVariable("gv_narud"));')
            patch = slay_nova_campaign._patch_trigger
            declaration = '    unit lv_fakeNarudTarget;'
            text = patch(text, 'VictoryCinematic', declaration, declaration + '\n    fixed auto3021CD9F_at;')
            text = patch(text, 'VictoryCinematic', '''    while (!((UnitIsAlive(gv_cinematicNarud) == false))) {
        Wait(0.1, c_timeGame);
    }''', '''    auto3021CD9F_at = 0;
    while (!((UnitIsAlive(gv_cinematicNarud) == false)) && auto3021CD9F_at <= 10.0) {
        Wait(0.1, c_timeGame);
        auto3021CD9F_at = auto3021CD9F_at + 0.1;
    }''')
        _, loop, _, group = _QUEST_SWEEPS[mission]
        marker = f'    auto{loop}_g = {group};'
        keep = ''.join(f'    UnitGroupRemove({group}, lib5BD4895D_gv_aP_Core_controller{suffix});\n'
                       for suffix in ('', '2'))
        text = slay_nova_campaign._patch_trigger(text, 'VictorySetup', marker, keep + marker)
    return text.encode('utf8')


def _dark_skies_gui(data):
    """Rewire the existing Death Fleet GUI nodes in the cached map only."""
    from copy import deepcopy
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    nodes = {(e.get('Type'), e.get('Id')): e for e in root.findall('Element')}
    calls = {k: v for (kind, k), v in nodes.items() if kind == 'FunctionCall'}

    def clone(node):
        # GUI actions, expressions and their parameters must have one parent.
        new = deepcopy(node)
        uid = hashlib.sha256(f'dark-skies:{len(nodes)}'.encode()).hexdigest()[:8].upper()
        key = new.get('Type'), uid
        if key in nodes:
            raise ValueError('Dark Skies GUI identifier collision')
        nodes[key] = new
        new.set('Id', uid)
        root.append(new)
        for edge in new:
            if edge.get('Type') in ('FunctionCall', 'Param') and not edge.get('Library'):
                edge.set('Id', clone(nodes[edge.get('Type'), edge.get('Id')]).get('Id'))
        return new

    # Copy the map's Count Alive expression for EnemyGroups[0]. Leave the
    # three native counter writes alone; it no longer controls spawning.
    guards = set()
    for uid, call in calls.items():
        if call.find("FunctionDef[@Id='C439C375']") is None:
            continue
        args = [nodes['Param', e.get('Id')] for e in call.findall('Parameter')]
        counter = args[0].find("Variable[@Id='E608C4F2']")
        if counter is None or args[2].find("Variable[@Id='A3E2760B']") is None:
            continue
        guards.add(uid)
        counter.tag = 'FunctionCall'
        counter.set('Type', 'FunctionCall')
        counter.set('Id', clone(calls['B400F85C']).get('Id'))
    exits = {uid: call for uid, call in calls.items()
             if call.find("SubFunctionType[@Id='DAF49931']") is not None and
             any(e.get('Id') in guards for e in call.findall('FunctionCall'))}
    if len(guards) != 69 or len(exits) != 8:
        raise ValueError('Dark Skies GUI fleet guards changed')
    for loop in calls.values():
        for edge in loop.findall('FunctionCall'):
            branch = exits.get(edge.get('Id'))
            if branch is None:
                continue
            # Terminate on zero, otherwise just stop the current lane pass.
            check = deepcopy(branch)
            check.findall('FunctionCall')[1].set('Id', '8DDBC506')
            check_id = clone(check).get('Id')
            check_edge = deepcopy(edge)
            check_edge.set('Id', check_id)
            loop.insert(list(loop).index(edge), check_edge)
            action = calls[branch.find('FunctionCall').get('Id')]
            action.find('FunctionDef').set('Id', '7B4A4D9D')
    target = calls['769E6EAF'].find('FunctionDef')
    for ref in nodes['Trigger', '0222B0C5'].findall('Action')[:4]:
        arg = calls[ref.get('Id')].find('Parameter')
        event = nodes['Param', arg.get('Id')].find('FunctionCall')
        calls[event.get('Id')].find('FunctionDef').attrib.update(target.attrib)
    finish = clone(calls['9FF60454'])
    finish.remove(finish.find('SubFunctionType'))
    ET.SubElement(nodes['Trigger', '0C61D10B'], 'Action', Type='FunctionCall', Id=finish.get('Id'))
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _dark_skies_fleet(text):
    """Project Dark Skies' editable fleet checks into the private mission copy."""
    # Tracking is by unit handle. Removal (including replacements) does not emit
    # UnitDied, so CurrentEnemyUnits can exceed both the live group and the
    # outstanding quota. Use the map's own counted group, never all of player 4.
    # At quota, break the lane loop and wait the normal wave interval. Only
    # finishing the fleet should terminate the entire ambient trigger chain.
    left = 'gv_enemyUnitsRemaining'
    current = 'gv_currentEnemyUnits'
    live = 'UnitGroupCount(gv_enemyGroups[0], c_unitCountAlive)'
    gate = f'            if (({current} >= {left})) {{\n                return true;\n            }}'
    if text.count(gate) != 8 or text.count(current + ' >= ' + left) != 59 or text.count(current + ' < ' + left) != 10:
        raise ValueError('Dark Skies fleet guards changed')
    text = text.replace(gate, gate.replace(current + ' >= ' + left, left + ' <= 0') +
                        '\n' + gate.replace('return true;', 'break;'))
    for op in (' >= ', ' < '):
        text = text.replace(current + op + left, live + op + left)
    # Generic control events have their own event target. Use the same unit
    # that the map tested for membership, including in the per-lane groups.
    for lane in range(4):
        old = f'UnitGroupRemove(gv_enemyGroups[{lane}], EventUnitTargetUnit());'
        text = slay_nova_campaign._patch_trigger(text, 'ProtossUnitMindControlled', old,
            old.replace('EventUnitTargetUnit()', 'lib15EF4C78_gf_AP_Player_UnitMindControlledEventTarget()'))
    # The second Ji'nara sets remaining to zero. If her escort already died,
    # no further kill will fire the original one-shot completion trigger.
    finish = '    TriggerExecute(gt_VictoryDefeattheDeathFleetCompleted, true, false);'
    tail = '        UnitKill(auto892ED817_var);\n    }'
    return slay_nova_campaign._patch_trigger(text, 'JinaraDies2', tail, tail + '\n' + finish)


def _void_assault_policy(text, map_id):
    if map_id in _VOID_PHASE_ASSAULT_MAPS:
        return _void_phase_assault(text, map_id)
    scripted = map_id in _VOID_SCRIPTED_DEFENSE_WAVES
    if map_id in _VOID_NOVA_ASSAULTS:
        start, interval, size, owners = _VOID_NOVA_ASSAULTS[map_id]
        lanes = 'true' if map_id == 'ap_dark_skies' else 'false'
        if map_id == 'ap_dark_skies':
            text = text.replace('    InitTriggers();', '    DataTableSetBool(true,"SpireDarkLanes",true);\n    InitTriggers();')
            # The map builds the party before sending it to the AI. A sent
            # event may arrive while that wave is still gathering.
            text = re.sub(
                r'(?m)^([ \t]*)(AIAttackWaveUseGroup\(gv_pLAYER_04_TAL_DARIM, (lv_currentWave[123]?)\);)',
                r'\1if (spireVoidActive && spireVoidNovaLanes && spireVoidAct == 3) { SpireVoidReinforceWave(null,\3); }\n\1\2',
                text)
        mask = sum(1 << slot for slot in owners)
        entry = '    InitTriggers();'
        if text.count(entry) != 1:
            raise ValueError('NCO assault initialization changed in ' + map_id)
        return text.replace(entry, f'    SpireVoidNovaPolicy({start}, {interval}, {size}, {mask}, {lanes});\n' + entry)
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
        if map_id == 'ap_trouble_in_paradise':
            # Intro Banshee Target 3/4. 4612 and 4613 are ash doodads.
            text = text.replace('PointFromId(4612)', 'PointFromId(268)').replace('PointFromId(4613)', 'PointFromId(269)')
        elif map_id == 'ap_dark_skies':
            text = _dark_skies_fleet(text.replace('\r\n', '\n'))
        elif map_id == 'ap_ghost_of_a_chance':
            # The actual silo marker (17) is already cleaned up before dialogue.
            text = text.replace('UnitKill(UnitFromId(802));', '// 802 is a scenery hose, not a unit.')
        # A leave result can be Victory before the map's objective has fired.
        # Keep the actual objective and explicit scripted skip paths independent.
        text = re.sub(r'(?m)^[ \t]*TriggerAddEventPlayerLeft\(gt_VictoryCheat,\s*\w+,\s*c_gameResultVictory\);[ \t]*\r?$', '', text)
        text = _void_assault_policy(_combat_phase(text, map_id), map_id)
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
        # Publish before the queued transmission and game-over transition.
        signal = '    lib5BD4895D_gf_AP_Core_collectLocationUpdateObjective(lib5BD4895D_gv_aP_Core_locationVictory);'
        objective = '    lib5BD4895D_gf_AP_Core_setObjectiveCompleted(gv_objective_DestroyCrystals);'
        if text.count(signal) != 1 or text.count(objective) != 1:
            raise ValueError("Amon's Fall victory trigger changed")
        text = text.replace(signal + '\n', '').replace(objective, objective + '''
    if ((gv_crystalsDestroyed == gv_crystalsNeeded) && (libVCMI_gf_GameIsOver() == false)) {
    ''' + signal + '''
    }''')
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
    candidates = [mod for mod in sorted(mods.glob('Archipelago*.SC2Mod')) if mod.is_dir()]
    _notify_progress(f'准备地图 {source.name}：需要编译 {len(candidates)} 个模组')
    for index, mod in enumerate(candidates, 1):
        _notify_progress(f'模组 {index}/{len(candidates)} {mod.name}')
        _compiled_document(mod, mods / 'SlayZhCNRuntime' / mod.name)
    _notify_progress(f'地图 {source.name}')
    return _compiled_document(source, target)

_PLAYER_UNITS = 'Base.SC2Data/GameData/UnitData.xml'
_PLAYER_ACTORS = 'Base.SC2Data/GameData/ActorData.xml'
_PLAYER_MODELS = 'Base.SC2Data/GameData/ModelData.xml'
_VOID_TURRETS = Path(__file__).with_name('SpireVoidTurrets.xml')
_BUILD_VISUALS = Path(__file__).with_name('SpireBuildVisuals.xml')


def _construction_actors(data):
    """Attach finish events to the original actors, preserving inherited On slots."""
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    # Keep the native construction cocoon and progress animation. When the
    # main actor also uses the finished model during construction, SC2 can
    # transfer its hidden state into the completed building until the original
    # build time expires. Do not change morph-only or emerging worm actors.
    cocoons = {b.get('id') for b in root.findall('CActorModel')
                if b.get('parent') == 'ZergBuildingBuild' or
                (b.get('parent') == 'ModelConstruction' and
                 b.find("Aliases[@value='_ZergBuildModel']") is not None)}
    zerg, powered = set(), set()
    for actor in root.findall('CActorUnit'):
        uid = actor.get('unitName', '')
        if not uid.startswith('AP_') or uid != actor.get('id'):
            continue
        if actor.get('parent') in ('ZergBuilding', 'ZergBuildingEx') and uid + 'Build' in cocoons:
            if actor.find("BuildModel[@value='Invisible']") is None:
                zerg.add(uid.encode())
        macros = {item.get('value') for item in actor.findall('Macros')}
        if 'ProtossBuildingPowerUp' in macros and 'SpirePowerVisualFinish' not in macros:
            powered.add(uid.encode())
    if not zerg and not powered:
        return data

    # Keep the original byte order, PI tokens, comments and indexed On events.
    def attach(match):
        header, uid, body = match.groups()
        if uid in zerg:
            body = re.sub(rb'<BuildModel\b[^>]*/>', b'', body)
            return header + b'<BuildModel value="Invisible"/>' + body
        if uid in powered:
            return header + b'<Macros value="SpirePowerVisualFinish"/>' + body
        return match[0]

    data = re.sub(rb'(<CActorUnit\b[^>]*?\bid="([^"]+)"[^>]*?(?<!/)>)(.*?</CActorUnit>)',
                  attach, data, flags=re.DOTALL)
    if not powered:
        return data
    existing = {macro.get('id') for macro in root.findall('CActorEventMacro')}
    definitions = b''.join(ET.tostring(macro, encoding='utf-8')
                           for macro in ET.parse(_BUILD_VISUALS).findall('CActorEventMacro')
                           if macro.get('id') not in existing)
    return data.replace(b'</Catalog>', definitions + b'</Catalog>')


def _kerrigan_portrait_anims(data):
    # Both primal portrait additions reference a missing Player animation.
    # ArchipelagoTriggers already supplies this facial track for the same T1 model.
    return data.replace(
        rb'<RequiredAnims value="AP\Assets\StoryModeCharacters\Zerg\SMX1_KerriganInfested_FacialAnims\SMX1_KerriganInfested_FacialAnims.m3a"',
        rb'<RequiredAnims value="AP_SH\Official\0efe464bd302\smx1_kerriganinfested_facialanims.m3a"')


def _reserve_turret_actors(data):
    """A preloaded turret must not drive the original chassis before morph."""
    import xml.etree.ElementTree as ET
    sources = {}
    for unit in ET.parse(_VOID_TURRETS).findall('CUnit'):
        for turret in unit.findall('TurretArray'):
            sources.setdefault(turret.get('value'), set()).add(unit.get('id'))
    # Keep unrelated unit actors, defaults, token instructions and byte order.
    rules = {}
    for actor in ET.fromstring(data).findall('CActorTurret'):
        for event in actor.findall('On'):
            terms = event.get('Terms', '')
            if not terms.startswith('TurretEnable.') or event.get('Send') != 'Create':
                continue
            owners = sources.get(terms.split('.', 1)[1])
            if not owners:
                continue
            checks = []
            for uid in sorted(owners):
                validator = 'SpireReserveNot' + uid
                rules[validator] = uid
                checks.append('ValidateUnit ' + validator)
            old = ('Terms="' + terms + '"').encode()
            new = ('Terms="' + terms + '; ' + '; '.join(checks) + '"').encode()
            if data.count(old) != 1:
                raise ValueError('Ambiguous turret owner ' + terms)
            data = data.replace(old, new)
    if not rules:
        return data
    guards = ''.join(
        f'<CValidatorUnitType id="{key}"><Find value="0"/><Value value="{uid}"/></CValidatorUnitType>\n'
        for key, uid in rules.items())
    return data.replace(b'</Catalog>', guards.encode() + b'</Catalog>')

_IRON_NEST_CARD = b'<LayoutButtons Face="SpireBuildIronNest" Type="AbilCmd" AbilCmd="SpireIronNestConstruction,Build1" Row="0" Column="4"/>'
_IMPERIAL_STRINGS = {f'{locale}.SC2Data/LocalizedData/GameStrings.txt': f'IronNest.{locale}.txt' for locale in ('zhCN', 'enUS')}
_MERC_SCV = 'Base.SC2Data/GameData/HTXLMercUnitData.xml'
_SUPPLY_CATALOG = 'Base.SC2Data/GameData/SlayIronNestGuard.xml'
_ROGUE_CATALOG = 'Base.SC2Data/GameData/APRogueData.xml'
_GROUND_BOSSES = {
    'Base.SC2Data/GameData/BossMutations/madzerg/AP_BM_MADUnitData.xml': 'AP_BM_MADZERG',
    'Base.SC2Data/GameData/BossMutations/tarrasque/AP_BM_TarrasqueUnitData.xml': 'AP_BM_Tarrasque',
}


_TARRASQUE_STATS = {
    'Base.SC2Data/GameData/BossMutations/tarrasque/AP_BM_Tarrasque' + suffix + 'Data.xml'
    for suffix in ('Abil', 'Weapon', 'Effect', 'Behavior')
}


def _ground_boss(name, data):
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    def scale(node, field='value', factor=0.5):
        node.set(field, format(float(node.attrib[field]) * factor, 'g'))

    if name in _TARRASQUE_STATS:
        # Previously TimeUse was scaled by 0.5. Preserve native values for
        # exactly twice the shipped cooldown on all five abilities.
        for skill, windup in [('DevoursChildrenConsume','4'), ('HeadbuttTarrasque','1.25'),
                              ('SymbioteCarapace','1'), ('SymbioteSpikeBurst','1.5'), ('SymbioteStab','0.75')]:
            ability = root.find(f"*[@id='AP_BM_Tarrasque_{skill}']")
            if ability is None or not ability.tag.startswith('CAbilEffect'):
                continue
            # New AI orders and sister autocasts must not restart the cast
            # every frame. The telegraph stays centered for the windup.
            ET.SubElement(ability,'UninterruptibleArray',index='Cast',value='1')
            if skill == 'DevoursChildrenConsume':
                ability.find('AutoCastRange').set('value','8')
            for flag in ability.findall('Flags'):
                if flag.get('index') not in ('Transient','AllowMovement','ReExecutable'):
                    continue
                flag.set('value','0')
            intro = ability.find('CastIntroTime')
            if intro is None:
                intro = ET.SubElement(ability,'CastIntroTime')
            intro.set('value',windup)
        for circle in root.findall("CEffectEnumArea[@id='AP_BM_Tarrasque_DevoursChildrenConsumeSearch']/AreaArray"):
            circle.set('Radius','8')
        for pulses in root.findall("CEffectCreatePersistent[@id='AP_BM_Tarrasque_DevoursChildrenConsumeCreatePersistent']/PeriodCount"):
            pulses.set('value','3')
        for buff, duration in [('HeadbuttDazeTorrasque','2'),('SymbioteCarapace','5'),
                               ('SymbioteCarapaceTaunt','3'),('SymbioteCarapaceTauntInvul','1.5')]:
            for node in root.findall(f"CBehaviorBuff[@id='AP_BM_Tarrasque_{buff}']/Duration"):
                node.set('value',duration)
        for period in root.findall("CWeaponLegacy[@id='AP_BM_Tarrasque_TarrasqueAutocratBlades']/Period"):
            scale(period, factor=2)
        for dmg in root.findall('CEffectDamage'):
            if dmg.get('id','').endswith(('CleaveAttackDamageTarrasque','HeadbuttDamageTarrasque','DevoursChildrenConsumeDamage','SymbioteSpikeBurstDamage','SymbioteStabDamage')):
                scale(dmg.find('Amount'),factor=0.35)
        return ET.tostring(root,encoding='utf-8',xml_declaration=True)
    unit = root.find(f"CUnit[@id='{_GROUND_BOSSES[name]}']")
    if _GROUND_BOSSES[name] == 'AP_BM_MADZERG':
        for key in ('LifeStart','LifeMax'):
            stat = unit.find(key)
            if stat is None:
                stat = ET.SubElement(unit,key)
            stat.set('value','20000')
    if _GROUND_BOSSES[name] == 'AP_BM_Tarrasque':
        for key in ('LifeStart','LifeMax','LifeArmor','LifeRegenRate','Speed'):
            for stat in unit.findall(key):
                scale(stat)
    if unit is None or unit.find('Mover') is None:
        raise ValueError('Missing boss chassis: ' + name)
    unit.find('Mover').set('value','Ground')
    # Use the campaign ultralisk's navigation footprint, without scaling its model.
    for tag, value in [('Radius','1'),('SeparationRadius','1'),('InnerRadius','0.75'),
                       ('AlliedPushPriority','1'),('PushPriority','1')]:
        entry = unit.find(tag)
        if entry is None:
            entry = ET.SubElement(unit, tag)
        entry.set('value', value)
    for tag, index, value in [('PlaneArray','Ground','1'),('PlaneArray','Air','0'),
                              ('Collide','Land2','1'),('Collide','Land6','1'),('Collide','Land9','1')]:
        entry = unit.find(f"{tag}[@index='{index}']")
        if entry is None:
            entry = ET.SubElement(unit, tag, index=index)
        entry.set('value',value)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


_COMBAT_FIXES = 'Base.SC2Data/GameData/SlayCombatCorrections.xml'
_TALENT_CARDS = {
    'Base.SC2Data/GameData/SpireZergTalents.xml': ('AP_Hatchery', 'AP_Lair', 'AP_Hive'),
    'Base.SC2Data/GameData/SpireRogueUnitTalents.xml': ('AP_Hydralisk', 'AP_NydusWorm'),
}
_TALENT_MEMBERS = {_ROGUE_CATALOG, *_TALENT_CARDS}


def _talent_cards(data, name, members):
    """Put abilities and their command cards on the first unit record in the mod."""
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    if name in _TALENT_CARDS:
        for unit in root.findall('CUnit'):
            if unit.get('id') in _TALENT_CARDS[name]:
                root.remove(unit)
    else:
        for catalog, units in _TALENT_CARDS.items():
            source = ET.parse(members[catalog])
            for uid in units:
                selector = f"CUnit[@id='{uid}']"
                unit, patch = root.find(selector), source.find(selector)
                if unit is None or patch is None:
                    raise ValueError(f'Missing talent command card for {uid} in {catalog} or {_ROGUE_CATALOG}')
                card = unit.find("CardLayouts[@index='0']")
                for item in patch:
                    if item.tag != 'CardLayouts':
                        unit.append(item)
                        continue
                    for button in item:
                        if uid == 'AP_Hydralisk':
                            # Keep the primal merge command accessible. Give the
                            # active cast priority over the range passive.
                            passive = card.find("LayoutButtons[@Face='AP_GroovedSpines']")
                            button.set('Row', '1')
                            button.set('Column', '2')
                            button.set('index', passive.attrib.pop('index'))
                            card.remove(passive)
                            card.extend((button, passive))
                        else:
                            card.append(button)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


# A stock face can be used by several unrelated commands. Keep stock bindings
# intact, including the ordinary Stalker blink and the larva's Drone command.
_COMMAND_FACES = {
    b'APRogueBlink,Execute': (b'Blink', b'SpireRelicBlink'),
    b'APRogueWorkerArchonWarp,SelectedUnits': (b'AWrp', b'SpireWorkerMerge'),
    b'SpireExperiment_SELoadUnloadProduction,UnloadAll': (b'HerculesUnloadAll', b'SpireProductionUnload'),
    b'SpireExperiment_WorkerLarvaTransport,UnloadAll': (b'HerculesUnloadAll', b'SpireProductionUnload'),
    b'SpireExperiment_SEFactoryAddOns,255': (b'SITechLabFactory', b'AP_SH_SITechLabFactory'),
    b'SpireExperiment_SEStarportAddOns,255': (b'SITechLabStarport', b'AP_SH_SITechLabStarport'),
    b'SpireExperiment_SEScienceVesselHangar,Ammo1': (b'BuildScienceVessel', b'SpireVesselHangar'),
    b'AP_SH_NarudEpilogueTrain,Train5': (b'Carrier', b'SpireNarudCarrier'),
    b'AP_SH_NarudEpilogueTrain,Train6': (b'Zergling', b'SpireNarudZergling'),
    b'AP_SH_NarudEpilogueTrain,Train12': (b'SiegeTank', b'SpireNarudTank'),
    b'SpireInfestedCCTrain,Train1': (b'AP_Drone', b'SpireCCDrone'),
    b'SpireExperiment_SENeuralParasite,Execute': (b'NeuralParasite', b'SpireGraftParasite'),
    b'SpireExperiment_SEGuardianShield,Execute': (b'GuardianShield', b'SpireGraftShield'),
    b'APRogueIronNestStop,Stop': (b'Stop', b'SpireNestStop'),
}
_COMMAND_CARDS = {'Base.SC2Data/GameData/' + name + '.xml' for name in (
    'UnitData', 'APRogueData', 'HTXLMercUnitData', 'NovaRomanceUnitData',
    'SlayCoopExtra', 'SlayImperial', 'SlayImperialSniper', 'SlayIronNestGuard',
    'SlayMengsk', 'SlayRelicUnits', 'SpireSwarmInfestation',
    'SpireStukovExperiments/GraftMatrixUnitData', 'SpireStukovExperiments/UnitData',
    'StukovHeart/AP_SH_UnitData',
)}


_HOTKEY_OVERRIDES = Path(__file__).with_name('slay_stukov_experiments') / 'Base.SC2Data/GameData/ZZCommandHotkeys.xml'
_BUTTON_OWNERS = {'Base.SC2Data/GameData/' + name + '.xml' for name in (
    'ButtonData', 'SlayStukovCompat', 'APRogueData', 'HTXLMercButtonData',
    'NovaRomanceButtonData', 'SlayBugfixes', 'SlayImperial', 'SlayMengsk',
    'SlayQuakeBeast', 'SlayRoyalDisplayButtons', 'SlayRoyalUnitsB',
    'SlayScavengerProduction', 'SlayStukovHeartRuntime', 'SpireRogueUnitTalents',
    'SpireZergTalents', 'Dehaka/ButtonData', 'StukovHeart/AP_SH_ButtonData',
    'SpireStukovExperiments/AscensionThreeSupportButtonData',
    'SpireStukovExperiments/CombatGraftProduction',
    'SpireStukovExperiments/GraftMatrixButtonData', 'SpireStukovExperiments/HeroButtonData',
    'ProtossExpansion/integration/APProtossExpansionProduction',
)}


def _primal_unit_icons(data):
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    for unit in ('Zergling', 'Roach', 'Hydralisk'):
        button = root.find(f"CButton[@id='AP_DH_Dehaka{unit}']")
        if button is not None:
            for field in ('Icon', 'AlertIcon'):
                node = button.find(field)
                if node is not None:
                    node.set('value', rf'Assets\Textures\btn-unit-collection-primal-{unit}.dds')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _button_hotkeys(data):
    # SC2 can resolve aliases from the original definition before reading a
    # later catalog. Apply the same keys there, preserving all other fields.
    from xml.etree import ElementTree as ET
    ids = {n.get('id').encode() for n in ET.parse(_HOTKEY_OVERRIDES).findall('CButton')
           if not n.get('parent')}

    def bind(match):
        tag, body = match.groups()
        uid = re.search(rb'\bid="([^"]+)"', tag)
        if not uid or uid[1] not in ids:
            return match.group()
        body = re.sub(rb'<Hotkey(?:Alias)?\b[^>]*/>', b'', body)
        return (tag + body + b'<Hotkey value="Button/Hotkey/' + uid[1] +
                b'"/><HotkeyAlias value="' + uid[1] + b'"/></CButton>')

    return re.sub(rb'(<CButton\b[^>]*?(?<!/)>)((?:(?!<CButton\b).)*?)</CButton>', bind, data, flags=re.S)


def _command_faces(data):
    def replace(match):
        tag = match.group()
        cmd = re.search(rb'\bAbilCmd="([^"]+)"', tag)
        if not cmd or cmd[1] not in _COMMAND_FACES:
            return tag
        old, new = _COMMAND_FACES[cmd[1]]
        return tag.replace(b'Face="' + old + b'"', b'Face="' + new + b'"')
    return re.sub(rb'<LayoutButtons\b[^>]*>', replace, data)


_BATTLE_HOTKEYS = {
    'SpireRyEscort': 'J',
    'APRogueIM_PatriotOn': 'D', 'APRogueIM_PatriotOff': 'D',
    'APRogueIM_Requisition': 'Control+Q', 'APRogueIM_Overload': 'Control+D',
    'APRogueIM_Pollution': 'Control+F',
    **{f'APRogueIronNestDogs{i}': 'Control+R' for i in range(1, 5)},
    **{f'APRogueMS_Edict{edict}': f'Control+{key}' for edict, key in zip(
        ('Drop', 'Mules', 'EMP', 'Broadcast', 'Salvo', 'Laser', 'Fleet', 'Nuke'), 'ASEGTYUI')},
}


def _kh_strings(locale='zhCN'):
    from slay_kerrigan_swarm import strings as swarm
    from slay_kerrigan_combat import strings as talents
    return ''.join(f'{k}={v}\n' for k, v in (swarm(locale) | talents(locale)).items()).encode('utf8')


def _field_strings(locale):
    from slay_relic_catalog50 import native_strings
    strings = native_strings(locale)
    strings.update(__import__('slay_seven').strings(locale))
    strings['Behavior/Name/SpireDrillWarmup'] = '激光钻机预热' if locale == 'zhCN' else 'Laser Drill Warmup'
    strings['Behavior/Tooltip/SpireDrillWarmup'] = '激光钻机正在预热，180秒内无法攻击。' if locale == 'zhCN' else 'This laser drill cannot attack during its 180-second warmup.'
    for suffix, zh, en in [
        ('LightPackProd', '每个支援栏空位使建造和训练速度提高4%，最多计6格。', 'Gain 4% build and training speed per empty support slot, up to 6 slots.'),
        ('StopwatchWorker', '战斗前3分钟，工人移速与工作速度提高20%。', 'Workers move and work 20% faster for the first 3 minutes.'),
        ('WhistleProd', '应急战备期间，生产建筑出兵速度提高80%。', 'Production structures train 80% faster during the alert.'),
        ('BlackBox', '本场战斗该兵种的矿气造价每层降低15%，至多2层。', 'Mineral and gas costs are reduced by 15% per stack this battle, up to 2 stacks.'),
    ]:
        strings['Behavior/Tooltip/APRogueRelic'+suffix] = zh if locale == 'zhCN' else en
    return ''.join(f'{k}={v}\n' for k, v in strings.items()).encode('utf8')

_BATTLE_HOTKEYS.update({k.removeprefix('Button/Hotkey/'):v for k,v in __import__('slay_kerrigan_combat').hotkeys().items()})

_BATTLE_HOTKEYS.update({k.removeprefix('Button/Hotkey/'):v for k,v in __import__('slay_kerrigan_field').hotkeys().items()})

def _battle_hotkeys(data):
    prefix = 'Button/Hotkey/'
    lines = data.decode('utf-8-sig').splitlines()
    lines = [line for line in lines if line.partition('=')[0].removeprefix(prefix) not in _BATTLE_HOTKEYS]
    lines.extend(f'{prefix}{key}={hotkey}' for key, hotkey in _BATTLE_HOTKEYS.items())
    return ('\n'.join(lines) + '\n').encode('utf-8-sig')

_PLAYER_LIB = 'Base.SC2Data/Lib15EF4C78.galaxy'


def _commander_revive(data):
    """Support copies share the hero type, never the native revive slot."""
    guard = b'DataTableGetBool(true, "APRG_KerriganSupport_" + IntToString(UnitGetTag('
    begin = data.index(b'bool lib15EF4C78_gf_AP_Player_isKerriganAlive (')
    end = data.index(b'trigger auto_lib15EF4C78_gf_StartKerriganReviveCooldown', begin)
    block = data[begin:end]
    alive = b'return (UnitGroupCount(lv_unitsToQuery, c_unitCountAlive) >= 1);'
    stop = b'if (lv_currentUnit == null) { break; }'
    if block.count(alive) != 1 or block.count(stop) != 1:
        raise ValueError("Unexpected Kerrigan query")
    block = block.replace(alive, b'while (UnitGroupCount(lv_unitsToQuery, c_unitCountAlive) > 0) {'
        b' if (!' + guard + b'UnitGroupUnit(lv_unitsToQuery,1))))) { return true; }'
        b' UnitGroupRemove(lv_unitsToQuery,UnitGroupUnit(lv_unitsToQuery,1)); } return false;')
    block = block.replace(stop, stop + b' if (' + guard + b'lv_currentUnit)))) { lv_currentUnit=null; continue; }')
    data = data[:begin] + block + data[end:]
    death = data.index(b'bool lib15EF4C78_gt_AP_Player_ZS_KerriganDied_Func (')
    insert = data.index(b'lv_player = UnitGetOwner(EventUnit());', death)
    return data[:insert] + b'if (' + guard + b'EventUnit())))) { return true; } ' + data[insert:]

_PLAYER_ZH_STRINGS = 'zhCN.SC2Data/LocalizedData/GameStrings.txt'

def _player_tooltips(data):
    # Legacy zhCN sheets translated five deliberately empty enUS anchors to
    # a lone 又. Preserve the anchors, file encoding, line endings and any
    # authored replacement text (including other uses of this character).
    return re.sub(
        rb'(?m)^((?:\xef\xbb\xbf)?(?:Weapon/Tip/AP_(?:AcidSpines|Talons)|'
        rb'Behavior/Tooltip/AP_ScoutNerazimPilotBuff|'
        rb'Button/Tooltip/AP_(?:HaveNovaGadgetDefensiveDroneSummon|KerriganUltimateAbilites))=)'
        + '又'.encode() + rb'(?=\r?$)', rb'\1', data)

def _opening_base_overlay(source):
    if source.name.lower() == 'archipelagoplayer.sc2mod':
        return Path(__file__).resolve().parents[2] / 'BattleUI/Imperial/StartingTownHall.galaxy'

def _lab_rat_resources(data):
    # Set the baseline before AP grants bonuses. Race swaps used to get an extra 100.
    prefix = b'PlayerModifyPropertyInt(gv_pLAYER_01_USER, c_playerProp'
    for old, new in (
        (b'Minerals, c_playerPropOperSetTo, 300);', b'Minerals, c_playerPropOperSetTo, 600);'),
        (b'Vespene, c_playerPropOperSetTo, 0);', b'Vespene, c_playerPropOperSetTo, 200);'),
        (b'Minerals, c_playerPropOperAdd, 100);', b''),
    ):
        if data.count(prefix + old) != 1:
            raise ValueError(f'Unexpected Lab Rat resource setup: {old!r}')
        data = data.replace(prefix + old, prefix + new if new else b'')
    return data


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
    data = data[:start] + handler + data[end:]
    # The original map may contain a legacy in-game victory draft.
    # Unpicked cards stay in the journey ledger for the launcher.
    if b'bool HarvestCardsSignal(' in data:
        begin = data.index(b'    // The victory cinematic takes over input.')
        end = data.index(b'    TriggerExecute(gt_ObjectiveDestroyPsiLinkSpiresComplete', begin)
        data = data[:begin] + data[end:]
        begin = data.index(b'bool HarvestCardsSignal(')
        end = data.index(b'    gt_VictorySequence = TriggerCreate(', begin)
        data = data[:begin] + b'void gt_VictorySequence_Init () {\n' + data[end:]
        data = data.replace(b'bool harvestCardsReady;\nbool harvestCardsDone;\n', b'')
        data = data.replace(b'    int deliveryTicks = 0;\n', b'')
    start = data.index(b'bool gt_VictorySequence_Func (')
    pos = data.index(b'    gv_gameOver = true;', start)
    return data[:pos] + b'    ST_Close();\n' + data[pos:]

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

def _crucible_holdout(data):
    # The mission consumes the story Kerrigan at the pool. Only keep the
    # existing hero if the commander service actually adopted that same unit.
    data = data.replace(b'\r\n', b'\n')
    removal = b'    UnitRemove(gv_kerrigan);'
    header = b'bool gt_MidCleanup_Func (bool testConds, bool runActions) {'
    cleanup = b'    gv_inCinematic = false;\n    Wait(lv_fadeDuration, c_timeGame);\n    TriggerExecute(gt_StartGameMainHoldoutQ, true, false);'
    signal = b'    lib5BD4895D_gf_AP_Core_collectLocationUpdateObjective(lib5BD4895D_gv_aP_Core_locationVictory);'
    film = b'''    CinematicFade(false, 1.0, c_fadeStyleNormal, Color(0.00, 0.00, 0.00), 0.0, true);
    UnitPauseAll(true);
    UISetWorldVisible(PlayerGroupAll(), false);
    libSwaC_gf_PlayCinematic("Zerg08 - Wings", true);'''
    for marker in (removal, header, cleanup, signal, film):
        if data.count(marker) != 1:
            raise ValueError('Unexpected The Crucible holdout sequence')
    data = data.replace(removal, b'''    if (APRG_HasProgression(APRG_PROGRESSION_KERRIGAN) && gv_kerrigan == g_aprgShopKerrigan) {
        libNtve_gf_ShowHideUnit(gv_kerrigan, false);
    } else {
        UnitRemove(gv_kerrigan);
    }''')
    # At this point the defender's base has been restored. The chrysalis
    # remains the mission objective and keeps its own hero panel in slot 1.
    data = data.replace(header, header + b'\n    point lv_phaseHome;')
    data = data.replace(cleanup, b'''    if (APRG_HasProgression(APRG_PROGRESSION_KERRIGAN) && gv_kerrigan == g_aprgShopKerrigan
        && UnitIsValid(gv_kerrigan) && UnitIsAlive(gv_kerrigan) && UnitGetOwner(gv_kerrigan) == gv_pLAYER_01_USER) {
        lv_phaseHome = APRG_KerriganSafeHomePoint(gv_pLAYER_01_USER);
        if (lv_phaseHome != null) { UnitSetPosition(gv_kerrigan, lv_phaseHome, false); }
        UnitBehaviorRemove(gv_kerrigan, "AP_ImmortalShakurasAntiAirMissileDisableAttack", c_unitBehaviorCountAll);
        libNtve_gf_ShowHideUnit(gv_kerrigan, true);
        libNtve_gf_PauseUnit(gv_kerrigan, false);
        libNtve_gf_MakeUnitUncommandable(gv_kerrigan, false);
        libNtve_gf_MakeUnitInvulnerable(gv_kerrigan, false);
        UnitSetState(gv_kerrigan, c_unitStateSelectable, true);
        lib15EF4C78_gf_SetHeroPanelUnit(2, gv_kerrigan, gv_pLAYER_01_USER);
    }
''' + cleanup)
    # The stock finale hides the entire world even when cutscenes are off.
    # Keep both the real timer's victory signal and the native victory trigger.
    return (data.replace(signal, b'    ST_Close();\n' + signal)
            .replace(film, b'    if (!libABFE498B_gv_aP_Triggers_skipCutscenes) {\n' +
                     b'\n'.join(b'    ' + line for line in film.splitlines()) + b'\n    }'))

def _waking_ancient_victory(data):
    # The AP controllers carry both the victory bit and the collected locations.
    # Keep them observable through the Brakk cutscene and both victory sweeps.
    eol = b'\r\n' if b'\r\n' in data else b'\n'
    signal = b'    lib5BD4895D_gf_AP_Core_collectLocationUpdateObjective(lib5BD4895D_gv_aP_Core_locationVictory);'
    if data.count(signal) != 1:
        raise ValueError('Unexpected Waking the Ancient victory signal')
    # A checkpoint draft can still own the camera and time scale at the last kill.
    if b'    ST_Close();' + eol + signal not in data:
        data = data.replace(signal, b'    ST_Close();' + eol + signal)
    for loop, group in ((b'FF04E733', b'gv_cinematicHiddenUnits'),
                        (b'B206B562', b'gv_victoryHiddenUnitGroup'),
                        (b'1C90CE50', b'gv_victoryHiddenUnitGroup')):
        marker = b'    auto' + loop + b'_g = ' + group + b';'
        if data.count(marker) != 1:
            raise ValueError('Unexpected Waking the Ancient cinematic group')
        preserve = b''.join(
            b'    UnitGroupRemove(' + group + b', lib5BD4895D_gv_aP_Core_controller' + suffix + b');' + eol
            for suffix in (b'', b'2'))
        if preserve + marker not in data:
            data = data.replace(marker, preserve + marker)
    return data


def _infested_progress(data):
    """Keep the eight capture points independent of their cosmetic beacons."""
    text = data.decode('utf-8').replace('\r\r\n', '\n').replace('\r\n', '\n')

    def once(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError('Infested layout changed: ' + old[:68])
        text = text.replace(old, new)

    once('    unit lv_beacon;', '    unit lv_beacon;\n    point lv_capturePoint;')
    text, count = re.subn(r'    (gv_virophageRecord\[\w+\])\.lv_beacon = UnitFromId\(\d+\);',
        r'\g<0>\n    \1.lv_capturePoint = UnitGetPosition(\1.lv_beacon);', text)
    if count != 8:
        raise ValueError('Expected eight Infested beacons')
    once('    UnitSetCustomValue(lp_beacon, lv_unitHandled, 100.0);\n    while (true) {',
         '    if (lv_recordIndex == 0 || !UnitIsAlive(lp_beacon)) { return true; }\n'
         '    UnitSetCustomValue(lp_beacon, lv_unitHandled, 100.0);\n'
         '    while (UnitIsAlive(lp_beacon) && !gv_gameOver) {')
    # The marker is hidden on capture. Do not wait forever on a dead marker.
    for alive in ('true', 'false'):
        old = f'while (!((UnitIsAlive(gv_virophageRecord[lv_recordIndex].lv_virophage) == {alive})))'
        once(old, old.replace('while (', 'while (!gv_gameOver && UnitIsAlive(lp_beacon) && '))
    rec = 'gv_virophageRecord[auto91E56966_var]'
    pos = f'UnitGetPosition({rec}.lv_beacon)'
    if text.count(pos) != 13:
        raise ValueError('Infested capture unit list changed')
    text = text.replace(pos, rec + '.lv_capturePoint')
    once('    auto91E56966_ae = gv_virophageMaxIndex;', """
    if (gv_sneakAttackDone) {
        for (auto91E56966_var=1; auto91E56966_var<=gv_virophageMaxIndex; auto91E56966_var+=1) {
            if (UnitIsAlive(row.lv_virophage)) { continue; }
            if (UnitGroupCount(UnitGroup(null, gv_pLAYER_01_USER, RegionCircle(row.lv_capturePoint,5.0),
                UnitFilterStr("-;Dead,Hidden,Missile"),1),c_unitCountAlive)==0) { continue; }
            if (!UnitIsAlive(row.lv_beacon)) {
                row.lv_beacon=UnitGroupUnit(UnitCreate(1,"Beacon_Zerg",c_unitCreateIgnorePlacement,0,row.lv_capturePoint,270.0),1);
            }
            if (UnitIsAlive(row.lv_beacon) && UnitGetCustomValue(row.lv_beacon,0)!=100.0) {
                gf_BeaconSwap(row.lv_beacon);
            }
        }
    }
    auto91E56966_ae = gv_virophageMaxIndex;""".replace('row.', rec+'.'))
    # Instant Terran/Protoss completion can fire before the map assigns the
    # slot. Bind before finishing, then credit the registered unit only once.
    once('    string autoA3C448CB_val;', '    string autoA3C448CB_val;\n    unit spirePost;')
    begin = text.index('            if (('+rec+'.lv_checkSent == false))')
    create = text.index('            autoA3C448CB_val =', begin)
    assign = text.index('            '+rec+'.lv_virophage = UnitLastCreated();', create)
    done = text.index('\n        }\n',assign)
    setup = text[create:assign].replace('                UnitSetProgressComplete(UnitLastCreated(), 1, 100);\n','')
    setup = setup.replace('                libSwaC_gf_SetUnitInfoTextCampaign(UnitLastCreated(),',
                          '                spirePost = UnitLastCreated();\n                libSwaC_gf_SetUnitInfoTextCampaign(spirePost,')
    if setup.count('spirePost =') != 3:
        raise ValueError('Unexpected garrison race branches')
    setup = setup.replace('if (autoA3C448CB_val == "Neut")', 'if (autoA3C448CB_val == "Neut" || autoA3C448CB_val == "Zerg")')
    text = (text[:begin]+'            spirePost = null;\n'+setup+
            '            if (!UnitIsAlive(spirePost)) { continue; }\n'+
            text[assign:done].replace('UnitLastCreated()', 'spirePost')+'\n'+text[begin:create]+
            '            if (autoA3C448CB_val == "Terr" || autoA3C448CB_val == "Prot") {\n'
            '                UnitSetProgressComplete(spirePost, 1, 100);\n            }\n'+text[done:])
    start = text.index('bool gt_InfestGarrisons_Func (')
    body = text.index('    gv_virophage_Count += 1;',start)
    end = text.index('\n}',body)
    credit = text[body:end].replace('EventUnitProgressUnit()', 'post')
    # gf_InfestBuilding applies the infestation behavior to each building.
    credit = credit.replace('            gf_InfestBuilding(post);\n','')
    text = (text[:start]+"""bool SpireFinishPost(unit post) {
    int auto88D8013B_ae;
    int auto88D8013B_var;
    if (!UnitIsAlive(post) || !UnitGroupHasUnit(gv_virophages,post) ||
        UnitGroupHasUnit(gv_virophagesFinished,post) || libNtve_gf_UnitIsUnderConstruction(post)) { return false; }
"""+credit+'\n}\n\n'+text[start:body]+'    return SpireFinishPost(EventUnitProgressUnit());'+text[end:])

    # Only accept completed, owned structures, including buildings finished
    # before the tip was activated and those that skipped Construct.Start.
    start = text.index('bool gt_BonusObjectiveCreepTumorPlaced_Func (')
    end = text.index('\n}',start)
    award = text[text.index('                gv_objective_TumorActivated[lv_i] = true;',start):
                 text.index('                return true;',text.index('                auto6377AF60_val = lv_i;',start))]
    remove = text[text.index('            PingDestroy(gv_objective_BonusPings[lv_i]);',start):
                  text.index('            autoF4C42D6A_at = 0;',start)]
    # Finish the AP notification before transmissions or other delayed work.
    delay = award.index('                Wait(1.0, c_timeGame);')
    send = award.index('                auto6377AF60_val = lv_i;')
    award = award[:delay] + award[send:] + award[delay:send]
    text = text[:start]+"""bool SpireScienceBuilding(unit u) {
    string k=UnitGetType(u);
    string race=libABFE498B_gv_aP_Triggers_Option_overridePlayerRace;
    if (!UnitIsAlive(u) || UnitGetOwner(u)!=gv_pLAYER_01_USER || libNtve_gf_UnitIsUnderConstruction(u)) { return false; }
    if (race=="Terr") {
        return k=="AP_SupplyDepot" || k=="AP_SupplyDepotDrop" || k=="AP_SupplyDepotLowered"
            || k=="AP_SH_SupplyDepot" || k=="AP_SH_SupplyDepotDrop" || k=="AP_SH_SupplyDepotLowered";
    }
    if (race=="Prot") { return k=="AP_Pylon" || k=="AP_PylonOvercharged"; }
    return k=="CreepTumorBurrowed" || k=="AP_CreepTumorBurrowed";
}

bool gt_BonusObjectiveCreepTumorPlaced_Func (bool testConds, bool runActions) {
    int lv_i;
    int auto6377AF60_val;
    unit lv_tumor;
    unitgroup candidates;
    int n;
    if (gv_gameOver || gv_inCinematic || !runActions) { return false; }
    for (lv_i=1; lv_i<=3; lv_i+=1) {
        if (gv_objective_TumorActivated[lv_i]) { continue; }
        candidates=UnitGroup(null,gv_pLAYER_01_USER,gv_objective_TumorRegion[lv_i],UnitFilterStr("-;Dead,Hidden,Missile"),0);
        for (n=UnitGroupCount(candidates,c_unitCountAlive); n>0; n-=1) {
            lv_tumor=UnitGroupUnit(candidates,n);
            if (!SpireScienceBuilding(lv_tumor)) { continue; }
"""+remove+textwrap.indent(textwrap.dedent(award),'            ')+"""            break;
        }
    }
    return true;"""+text[end:]
    once('    TriggerAddEventUnitConstructProgress(gt_BonusObjectiveCreepTumorPlaced, null, c_unitProgressStageStart);',
         '    TriggerAddEventTimePeriodic(gt_BonusObjectiveCreepTumorPlaced, 1.0, c_timeGame);')
    once('    TriggerEnable(gt_BonusObjectiveCreepTumorPlaced, true);','')
    first_line = '    libSwaC_gf_SendTransmissionCampaign(null, "zMission_Hybrid01|Line00130"'
    once(first_line, '    TriggerEnable(gt_BonusObjectiveCreepTumorPlaced, true);\n' + first_line)

    # The native counter is event-based. Some instantaneous completions have
    # no Construct.Complete event. Reconcile only this mission's eight handles,
    # and only while the objective is open. A lost post still needs recapture.
    once('timer gv_mainTimer;', """timer gv_mainTimer;
bool spireInfestedStageTwo;
fixed spireGasRemaining=-1.0;
int spireGasStalls;
bool spireLabWasAlive;""")
    once('    TimerStart(gv_mainTimer, 180.0, false, c_timeAI);', """
    spireLabWasAlive=UnitIsAlive(gv_labEntranceUnit);
    spireInfestedStageTwo=true;
    TimerStart(gv_mainTimer, 180.0, false, c_timeGame);""")
    for period in ('gv_gasOn_DURATION', 'gv_gasOff_DURATION'):
        once(f'TimerStart(gv_mainTimer, {period}, false, c_timeAI);',
             f'TimerStart(gv_mainTimer, {period}, false, c_timeGame);')
    # The script destroys the old timer window before cycle 1. Only the HotS
    # gauge is in use. Do not send subsequent calls to an invalid window ID.
    text, count=re.subn(r'(?m)^    +TimerWindow\w+\(gv_mainTimerWindow[^\n]*\n', '', text)
    if count != 7:
        raise ValueError('Infested timer window changed')
    # Replace the long-lived gauge thread (including its recursive restart)
    # with independent ticks. Recovery never runs in a cinematic or on defeat.
    start=text.index('    while (!((gv_inCinematic == false)))',text.index('bool gt_UpdateGauge_Func ('))
    display=text.index('        autoFE5A62DA_val =',start)
    end=text.index('        Wait(0.5, c_timeGame);',display)
    tail=text.index('\n}',end)
    text=text[:start]+"""    if (!spireInfestedStageTwo || gv_gameOver || gv_inCinematic) { return false; }
"""+textwrap.indent(textwrap.dedent(text[display:end]), '    ')+'    return true;'+text[tail:]
    once('void gt_UpdateGauge_Init () {', """bool SpireInfestedTick(bool testConds, bool runActions) {
    int j;
    int count=0;
    unit post;
    fixed remaining;
    if (!runActions || gv_gameOver || gv_inCinematic || !spireInfestedStageTwo) { return false; }
    if (spireLabWasAlive && !UnitIsAlive(gv_labEntranceUnit) && TriggerIsEnabled(gt_VictorySequence)) {
        TriggerExecute(gt_VictorySequence,true,false);
        return true;
    }
    remaining=TimerGetRemaining(gv_mainTimer);
    if (remaining!=spireGasRemaining) { spireGasStalls=0; }
    else { spireGasStalls+=1; }
    spireGasRemaining=remaining;
    if (spireGasStalls>=2) {
        spireGasStalls=0;
        if (remaining>0.0) { TimerPause(gv_mainTimer,false); }
        else if (TriggerIsEnabled(gt_TimerCycling)) { TriggerExecute(gt_TimerCycling,true,false); }
    }
    if (!TriggerIsEnabled(gt_ObjectiveInfestAllGarrisonsUpdatePhageBorn)) { return true; }
    for (j=1;j<=gv_virophageMaxIndex;j+=1) {
        post=gv_virophageRecord[j].lv_virophage;
        if (!UnitIsAlive(post) || libNtve_gf_UnitIsUnderConstruction(post)) { continue; }
        if (!UnitGroupHasUnit(gv_virophagesFinished,post)) { SpireFinishPost(post); }
        if (UnitGroupHasUnit(gv_virophagesFinished,post)) { count+=1; }
    }
    if (gv_virophage_Count!=count) {
        gv_virophage_Count=count;
        TriggerExecute(gt_ObjectiveInfestAllGarrisonsUpdatePhageBorn,true,false);
    }
    return true;
}

void gt_UpdateGauge_Init () {
    TriggerAddEventTimePeriodic(TriggerCreate("SpireInfestedTick"),1.0,c_timeGame);""")
    once('    gt_UpdateGauge = TriggerCreate("gt_UpdateGauge_Func");',
         '    gt_UpdateGauge = TriggerCreate("gt_UpdateGauge_Func");\n'
         '    TriggerAddEventTimePeriodic(gt_UpdateGauge,0.5,c_timeGame);')
    return text.encode('utf-8')


def _infested_victory(data):
    # Mark registered mission objects only. The garrison changes owners twice
    # and the replacement for a virophage depends on the player's race.
    for pattern, expected in (
        (rb'UnitGroupAdd\(gv_virophageRecord\[\w+\]\.lv_garrisonBuildings, (UnitFromId\(\d+\))\);', 24),
        (rb'gv_objective_ScienceFacilities\[\d+\] = (UnitFromId\(\d+\));', 3),
        (rb'(gv_virophageRecord\[\w+\]\.lv_virophage) = UnitLastCreated\(\);', 1),
    ):
        data, count = re.subn(
            rb'(?m)^([ \t]*)' + pattern,
            rb'\g<0>\n\1UnitBehaviorAdd(\2, "SpireInfestedDrillObjective", \2, 1);',
            data,
        )
        if count != expected:
            raise ValueError('Infested drill objective registrations changed')
    data = _infested_progress(data)
    eol = b'\r\r\n' if b'\r\r\n' in data else (b'\r\n' if b'\r\n' in data else b'\n')
    sequence = b'bool gt_VictorySequence_Func ('
    signal = b'    lib5BD4895D_gf_AP_Core_collectLocationUpdateObjective(lib5BD4895D_gv_aP_Core_locationVictory);'
    preserve = [b'    UnitGroupRemove(gv_cinematicHiddenUnits, lib5BD4895D_gv_aP_Core_controller);',
                b'    UnitGroupRemove(gv_cinematicHiddenUnits, lib5BD4895D_gv_aP_Core_controller2);']
    if data.count(sequence) != 1 or data.count(signal) not in (1, 2):
        raise ValueError('Unexpected Infested victory sequence')
    # Mengsk can give the recreated AP beacons +25% life.  The reader
    # identifies these units by the exact max life, and reads lost HP as
    # a bitfield.  Re-encode *only* the genuine AP state, never infer a win.
    refresh = b'    lib5BD4895D_gf_AP_Core_refreshController();'
    if data.count(refresh) != 1:
        raise ValueError('Unexpected Infested controller refresh')
    for anchor in (refresh, signal):
        lines = [anchor]
        for suffix, maximum in (('', 38281), ('2', 38282)):
            unit = 'lib5BD4895D_gv_aP_Core_controller' + suffix
            lines.extend(line.encode('ascii') for line in (
                f'    if ({unit} != null && UnitIsAlive({unit})) {{',
                f'        UnitSetPropertyFixed({unit}, c_unitPropLifeMax, {maximum}.0);',
                f'        UnitSetPropertyFixed({unit}, c_unitPropLife, {maximum}.0 - IntToFixed({unit}Status));',
                '    }',
            ))
        data = data.replace(anchor, eol.join(lines))
    # Keep native victory reporting, including the alternate victory path.
    # Do not wait for the desktop reward screen inside the cinematic.
    pos = data.index(b'    gv_gameOver = true;', data.index(sequence))
    data = data[:pos] + b'    ST_Close();' + eol + data[pos:]
    for marker, lines in (
        (b'    auto1C164BA2_g = gv_cinematicHiddenUnits;', preserve),
        (b'    auto63CD3108_g = gv_cinematicHiddenUnits;', preserve),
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
    Wait(StringToFixed(CatalogFieldValueGet(c_gameCatalogBehavior, lv_timeStop, "Duration", EventPlayer())) + 4.2, c_timeGame);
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

_TIMER_CREATE = re.compile(
    r'^([ \t]*)(?:TimerWindowCreate|libSwaC_gf_TimerWindowCreate2|lib(?:VC|NC)UI_gf_TimerWindowCreate)\([^\n]*\);(?=\r?$)', re.M)
_TIMER_DESTROY = re.compile(r'^([ \t]*)TimerWindowDestroy\((.+)\);(?=\r?$)', re.M)


def _commander_timers(text, map_id):
    # Keep bespoke placements (Zagara's timer below the hero portrait and
    # the top-right windows in The Infinite Cycle and The Devil's Playground).
    if map_id in {'ap_domination', 'ap_the_infinite_cycle', 'ap_devils_playground'} or not _TIMER_CREATE.search(text):
        return text
    nl = '\r\n' if '\r\n' in text else '\n'
    text = _TIMER_CREATE.sub(lambda m: m[0] + nl + m[1] + 'SpireTimerCreated(TimerWindowLastCreated());', text)
    return _TIMER_DESTROY.sub(lambda m: m[1] + 'SpireTimerClosed(' + m[2] + ');' + nl + m[0], text)


def _domination_timers(data):
    old = (b'    if ((lib15EF4C78_gf_AP_Player_isSoaEnabledForPlayer(gv_pLAYER_01_USER) == true)) {\n'
           b'        TimerWindowSetAnchor(TimerWindowLastCreated(), c_anchorTopLeft, 320, 0);\n    }')
    anchor = b'    TimerWindowSetAnchor(TimerWindowLastCreated(), c_anchorTopLeft, 320, 156);'
    data = data.replace(b'\r\n', b'\n')
    if data.count(old) + data.count(anchor) != 2:
        raise ValueError('Unexpected Zagara respawn timer layout')
    return data.replace(old, anchor)

_SUMMON_WEAPONS = 'Base.SC2Data/GameData/PlayerSummons/WeaponData.xml'


def _summon_drill_weapon(data):
    # The summon keeps its weapon, MapBoss exclusion and player-specific upgrades.
    # Route its channel through the same AP persistent/beam as the mini drill.
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    weapon = root.find("CWeaponLegacy[@id='AP_PS_LaserDrillTripodLaserBeam']")
    if weapon is not None:
        effect = weapon.find('Effect')
        if effect is not None and effect.get('value') == 'AP_PS_LaserDrillTripodCreatePersistent':
            effect.set('value', 'AP_LaserDrillTripodCreatePersistent')
            return ET.tostring(root, encoding='utf-8', xml_declaration=True)
    return data


def _summon_actor_audio(data):
    # This catalog is loaded after combat corrections and explicitly blanks VO.
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    unit = root.find("CActorUnit[@id='AP_Hyperion']")
    for slot in ('Ready', 'Help', 'What', 'Yes', 'Attack', 'Pissed', 'Movement'):
        node = unit.find(f"SoundArray[@index='{slot}']")
        if node is None:
            node = ET.SubElement(unit, 'SoundArray', index=slot)
        node.set('value', 'Hyperion_' + slot)
    for mode in ('', 'Direct', 'Air'):
        action = root.find(f"CActorAction[@id='AP_PS_Hyperion{mode}Attack']")
        sound = 'HyperionAirAttack' if mode == 'Air' else 'HyperionAttack'
        launch = action.find('LaunchAssets')
        if launch is None:
            launch = ET.SubElement(action, 'LaunchAssets')
        launch.set('Sound', sound + 'Launch')
        impact = action.find("ImpactMap[@index='None']")
        if impact is None:
            impact = ET.SubElement(action, 'ImpactMap', index='None')
        impact.set('Sound', sound + 'Impact')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _rite_shrines(data):
    """Keep simultaneous lethal hits independent, including direct kills."""
    text = data.decode('utf8')
    start = text.index('bool gt_ShrineDestroyed_Func (bool testConds, bool runActions) {')
    end = text.index('void gt_ShrineDestroyed_Init ()', start)
    body = text[start:end]
    body = body.replace('bool gt_ShrineDestroyed_Func (bool testConds, bool runActions)',
                        'bool[4] spireRiteCredited;\nbool SpireRiteCredit(unit shrine, bool testConds, bool runActions)')
    body = body.replace('    unit lv_ascendant;', '    int slot;\n    unit lv_ascendant;')
    body = body[:body.index('        if (!((libVCMI_gf_PlayerInCinematicModeCampaign()')] + """    }
    if (!runActions) { return true; }
    if (shrine == null || gv_shrinesDestroyed >= 4) { return false; }
    if (shrine == gv_shrineNorthUnit) { slot = 0; }
    else if (shrine == gv_shrineSouthUnit) { slot = 1; }
    else if (shrine == gv_shrineEastUnit) { slot = 2; }
    else if (shrine == gv_shrineWestUnit) { slot = 3; }
    else { return false; }
    if (spireRiteCredited[slot]) { return false; }
    spireRiteCredited[slot] = true;
    gv_shrinesDestroyed += 1;
    if (gv_shrinesDestroyed < 4 && UnitIsAlive(shrine)) { UnitKill(shrine); }
""" + body[body.index('    PingDestroy('):]
    body = body.replace('EventPlayerEffectUsedUnit(c_effectUnitCaster)', 'shrine')
    body = body.replace('TriggerEnable(TriggerGetCurrent(), false);', 'TriggerEnable(gt_ShrineDestroyed, false);')
    body += """bool gt_ShrineDestroyed_Func (bool testConds, bool runActions) {
    return SpireRiteCredit(EventPlayerEffectUsedUnit(c_effectUnitCaster), testConds, runActions);
}
bool SpireRiteDeath(bool testConds, bool runActions) {
    return SpireRiteCredit(EventUnit(), testConds, runActions);
}

"""
    init = text[end:].replace('void gt_ShrineDestroyed_Init () {', """void gt_ShrineDestroyed_Init () {
    trigger deaths = TriggerCreate("SpireRiteDeath");
    TriggerAddEventUnitDied(deaths, UnitRefFromUnit(UnitFromId(524)));
    TriggerAddEventUnitDied(deaths, UnitRefFromUnit(UnitFromId(383)));
    TriggerAddEventUnitDied(deaths, UnitRefFromUnit(UnitFromId(286)));
    TriggerAddEventUnitDied(deaths, UnitRefFromUnit(UnitFromId(441)));""", 1)
    return (text[:start] + body + init).encode('utf8')


def _media_base(data):
    # RecreateBase runs before the cinematic repositions Odin. Reserve the
    # mineral-line anchor before placing the auxiliary buildings.
    start = data.index(b'bool gt_RecreateBase_Func (bool testConds, bool runActions) {')
    first = data.index(b'            libNtve_gf_CreateUnitsWithDefaultFacing(1, "AP_Armory"', start)
    hq = data.index(b'            libNtve_gf_CreateUnitsWithDefaultFacing(1, "AP_CommandCenter"', first)
    end = data.index(b'            libNtve_gf_CreateUnitsWithDefaultFacing(1, "AP_MercCompound"', hq)
    clear = b"""            autoFA2FD761_g = UnitGroup(null, c_playerAny, RegionCircle(PointFromId(34), 4.0), UnitFilter((1 << c_targetFilterGround), 0, (1 << c_targetFilterStructure) | (1 << c_targetFilterMissile), (1 << (c_targetFilterDead - 32)) | (1 << (c_targetFilterHidden - 32))), 0);
            for (autoFA2FD761_u = UnitGroupCount(autoFA2FD761_g, c_unitCountAlive); autoFA2FD761_u > 0; autoFA2FD761_u -= 1) {
                autoFA2FD761_var = UnitGroupUnitFromEnd(autoFA2FD761_g, autoFA2FD761_u);
                if (UnitGetOwner(autoFA2FD761_var) == lv_player || UnitGetOwner(autoFA2FD761_var) == gv_p01_USER) {
                    UnitSetPosition(autoFA2FD761_var, PointWithOffsetPolar(PointFromId(34), 5.5, 45.0), true);
                }
            }
"""
    center = data[hq:end].replace(b'"AP_CommandCenter", 0, lv_player, RegionGetCenter(RegionFromId(22))',
                                  b'"AP_CommandCenter", c_unitCreateIgnorePlacement, lv_player, PointFromId(34)')
    return data[:first] + clear + center + data[first:hq] + data[end:]


_BROTHERS_FAILURES = {
    'zhCN.SC2Data/LocalizedData/GameStrings.txt': {
        'A3BCD7B0': '雷诺的指挥中心已被摧毁。',
        '1A289CC5': '瓦伦里安的指挥中心已被摧毁。',
    },
    'enUS.SC2Data/LocalizedData/GameStrings.txt': {
        'A3BCD7B0': "Raynor's Command Center has been destroyed.",
        '1A289CC5': "Valerian's Command Center has been destroyed.",
    },
}


def _brothers_ally_defeat(data, member):
    # PKorhal02Primary02/03 protect two specific Command Centers, not the
    # armies or all structures. Keep the native text keys and event bindings.
    if member in _BROTHERS_FAILURES:
        for key, message in _BROTHERS_FAILURES[member].items():
            prefix = f'Param/Value/{key}='.encode()
            data, count = re.subn(rb'(?m)^' + prefix + rb'[^\r\n]*', prefix + message.encode(), data)
            if count != 1:
                raise ValueError(f'Unexpected Brothers in Arms message {member}: {key}')
        return data
    start = data.index(b'bool gt_DefeatAllyDead_Func (')
    end = data.index(b'void gt_DefeatAllyDead_Init (', start)
    body = data[start:end]
    anchor = b'    if (testConds) {'
    if body.count(anchor) != 1:
        raise ValueError('Unexpected Brothers in Arms ally defeat conditions')
    # A replacement can fire UnitDied for the old handle. Filter before the
    # vanilla trigger disables itself or commits the campaign defeat.
    guard = b'''    if ((EventUnit() != gv_raynorCC && EventUnit() != gv_valerianCC) ||
        !APRG_GameplayDeathAllowed(EventUnit())) { return false; }
'''
    return data[:start] + body.replace(anchor, guard + anchor) + data[end:]


def _phantoms_duel_hud(data):
    """Keep the native mission's duel and replace its Flash progress display."""
    text = data.decode('utf-8').replace('\r\n', '\n')
    # Report only from the actual duel win, before the outro hides the map.
    start = text.index('        if ((gv_templesDeactivated >= 5)) {', text.index('gv_templesDeactivated);'))
    early = text.index('            if ((gv_victorySent == false)) {', start)
    end = text.index('            gv_templesDeactivated = 5;', early)
    if 'locationVictory' not in text[early:end] or 'TriggerExecute' in text[early:end]:
        raise ValueError('Unexpected temple victory signal')
    # Five temples lock forward movement. Fall back to the same one-shot
    # region trigger if the moving objective stalls or misses its enter event.
    text = text[:early] + (
        '            TriggerAddEventTimePeriodic(gt_VictoryDuelWin, 30.0, c_timeGame);\n'
    ) + text[end:]
    # The duel can reach Narud during an early push. Keep its enter event
    # armed and never synthesize outstanding checkpoints during the outro.
    count = '        gv_templesDeactivated += 1;'
    if text.count(count) != 1:
        raise ValueError('Unexpected Phantoms temple counter')
    text = text.replace(count, '        if (gv_templeSent[lv_location - gv_tEMPLE_LOCATION_OFFSET]) { return true; }\n' + count)
    guard = ('    if (gv_gameOver || gv_templesDeactivated < 5 || ' +
             ' || '.join(f'!gv_templeSent[{i}]' for i in range(5)) +
             ') { return false; }\n')
    duel = text.index('bool gt_VictoryDuelWin_Func (')
    disable = text.index('    TriggerEnable(TriggerGetCurrent(), false);', duel)
    seq = text.index('bool gt_VictorySequence_Func (', duel)
    win = text.index('    gv_gameOver = true;', seq)
    fill = text.index('    lv_index = 0;', win)
    complete = text.index('    TriggerExecute(gt_ObjectiveDeactivateTemplesComplete', fill)
    if not disable < seq or 'gv_templeSent[lv_index]' not in text[fill:complete]:
        raise ValueError('Unexpected Phantoms victory sequence')
    text = (text[:disable] + guard + text[disable:win] + guard + '    ST_Close();\n' +
            text[win:fill] + text[complete:])
    marker = '    autoEB1786C7_g = gv_cinematicHiddenUnits;'
    text = text.replace(marker, ''.join(
        f'    UnitGroupRemove(gv_cinematicHiddenUnits, lib5BD4895D_gv_aP_Core_controller{suffix});\n'
        for suffix in ('', '2')) + marker)
    original_fade = '    DialogControlFadeTransparency(gv_nullZoneBarPanel, PlayerGroupAll(), 1.0, 100.0);'
    if text.count(original_fade) != 1:
        raise ValueError('Unexpected Phantoms duel HUD cinematic hook')
    text = text.replace(original_fade, '    TriggerExecute(gt_DestoryTugWarBar, false, true);')

    def replace_trigger(name, body):
        nonlocal text
        pattern = rf'(?ms)^bool {name}_Func \(bool testConds, bool runActions\) \{{\n.*?^\}}'
        text, count = re.subn(pattern, lambda _: body.strip(), text)
        if count != 1:
            raise ValueError(f'Unexpected Phantoms duel HUD trigger: {name}')

    replace_trigger('gt_CreateTugWarBar', r'''
bool gt_CreateTugWarBar_Func (bool testConds, bool runActions) {
    playergroup players;
    int label;
    if (!runActions || gv_nullZoneBarPanel != c_invalidDialogControlId) { return true; }
    TriggerEnable(TriggerGetCurrent(), false);
    players = PlayerGroupAll();
    gv_nullZoneBarPanel = DialogCreate(488, 70, c_anchorTop, 0, 244, false);

    gv_nullZoneBarPortraitKerrigan = DialogControlCreate(gv_nullZoneBarPanel, c_triggerControlTypeImage);
    DialogControlSetSize(gv_nullZoneBarPortraitKerrigan, players, 44, 44);
    DialogControlSetPosition(gv_nullZoneBarPortraitKerrigan, players, c_anchorTopLeft, 14, 13);
    libNtve_gf_SetDialogItemImage(gv_nullZoneBarPortraitKerrigan, "Assets\\Textures\\btn-hero-kerriganqueenofblades.dds", players);
    DialogControlSetVisible(gv_nullZoneBarPortraitKerrigan, players, true);

    gv_nullZoneBarPortraitNarud = DialogControlCreate(gv_nullZoneBarPanel, c_triggerControlTypeImage);
    DialogControlSetSize(gv_nullZoneBarPortraitNarud, players, 44, 44);
    DialogControlSetPosition(gv_nullZoneBarPortraitNarud, players, c_anchorTopRight, 14, 13);
    libNtve_gf_SetDialogItemImage(gv_nullZoneBarPortraitNarud, "Assets\\Textures\\btn-boss-narud.dds", players);
    DialogControlSetVisible(gv_nullZoneBarPortraitNarud, players, true);

    label = DialogControlCreate(gv_nullZoneBarPanel, c_triggerControlTypeLabel);
    DialogControlSetSize(label, players, 158, 24);
    DialogControlSetPosition(label, players, c_anchorTopLeft, 70, 12);
    libNtve_gf_SetDialogItemText(label, UnitTypeGetName(UnitGetType(gv_kerrigan)), players);
    DialogControlSetVisible(label, players, true);

    label = DialogControlCreate(gv_nullZoneBarPanel, c_triggerControlTypeLabel);
    DialogControlSetSize(label, players, 120, 24);
    DialogControlSetPosition(label, players, c_anchorTopRight, 70, 12);
    libNtve_gf_SetDialogItemText(label, UnitTypeGetName(UnitGetType(gv_kerrigan2)), players);
    DialogControlSetVisible(label, players, true);

    gv_nullZoneTugOfWar = DialogControlCreate(gv_nullZoneBarPanel, c_triggerControlTypeProgressBar);
    DialogControlSetSize(gv_nullZoneTugOfWar, players, 348, 17);
    DialogControlSetPosition(gv_nullZoneTugOfWar, players, c_anchorTopLeft, 70, 40);
    libNtve_gf_SetDialogItemMaximumValue(gv_nullZoneTugOfWar, 100.0, players);
    libNtve_gf_SetDialogItemCurrentValue(gv_nullZoneTugOfWar, 50.0, players);
    DialogControlSetVisible(gv_nullZoneTugOfWar, players, true);
    DialogSetVisible(gv_nullZoneBarPanel, players, true);
    TriggerExecute(gt_UpdateTugWarBar, false, false);
    return true;
}
''')
    replace_trigger('gt_UpdateTugWarBar', '''
bool gt_UpdateTugWarBar_Func (bool testConds, bool runActions) {
    fixed distanceK;
    fixed distanceN;
    fixed progress;
    playergroup players;
    if (!runActions) { return true; }
    players = PlayerGroupAll();
    progress = 50.0;
    while (gv_nullZoneBarPanel != c_invalidDialogControlId) {
        if (!UnitIsAlive(gv_kerrigan)) {
            progress = 0.0;
        }
        else if (!UnitIsAlive(gv_kerrigan2)) {
            progress = 100.0;
        }
        else if (UnitIsAlive(gv_kerrigan22)) {
            distanceK = MaxF(0.0, DistanceBetweenPoints(UnitGetPosition(gv_kerrigan), UnitGetPosition(gv_kerrigan22)) - 1.5);
            distanceN = MaxF(0.0, DistanceBetweenPoints(UnitGetPosition(gv_kerrigan2), UnitGetPosition(gv_kerrigan22)) - 2.0);
            if (distanceK + distanceN > 0.0) {
                progress = 100.0 * (distanceK / (distanceK + distanceN));
            }
        }
        libNtve_gf_SetDialogItemCurrentValue(gv_nullZoneTugOfWar, progress, players);
        Wait(0.125, c_timeGame);
    }
    return true;
}
''')
    replace_trigger('gt_DestoryTugWarBar', '''
bool gt_DestoryTugWarBar_Func (bool testConds, bool runActions) {
    if (!runActions || gv_nullZoneBarPanel == c_invalidDialogControlId) { return true; }
    TriggerStop(gt_UpdateTugWarBar);
    DialogDestroy(gv_nullZoneBarPanel);
    gv_nullZoneBarPanel = c_invalidDialogControlId;
    gv_nullZoneTugOfWar = c_invalidDialogControlId;
    return true;
}
''')
    lose = '    UnitRemove(gv_kerrigan22);\n    Wait(2.0, c_timeReal);'
    if text.count(lose) != 1:
        raise ValueError('Unexpected Phantoms duel defeat hook')
    return text.replace(lose, lose + '\n    TriggerExecute(gt_DestoryTugWarBar, false, true);').encode('utf-8')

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
    if b'fixed SpireDialogueDuration(' in script:
        return script
    timing = b'''
fixed SpireDialogueDuration(soundlink soundToPlay, fixed extra) {
    fixed length = 0.0;
    if (soundToPlay != null) { length = SoundLengthSync(soundToPlay); }
    if (length <= 0.0) { return -1.0; }
    return MaxF(2.5, length + extra + 0.25);
}
'''
    wrappers = []
    def wrap(name, parameters, arguments, voice):
        nonlocal script
        original = name.encode()
        if original + b'(' not in script:
            return
        wrapper = b'SpireDialogue_' + original
        script = script.replace(original + b'(', wrapper + b'(')
        wrappers.append(b'void ' + wrapper + b'(' + parameters.encode() + b') {\n'
                        b'    fixed duration;\n'
                        b'    if (timing == c_transmissionDurationAdd && extra >= 0.0) {\n'
                        b'        duration = SpireDialogueDuration(' + voice.encode() + b', extra);\n'
                        b'        if (duration >= 0.0) {\n'
                        b'            timing = c_transmissionDurationSet;\n'
                        b'            extra = duration;\n'
                        b'        } else { extra = MaxF(extra, 5.0); }\n'
                        b'    }\n    ' + original + b'(' + arguments.encode() + b');\n}\n')

    for library in ('libSwaC', 'libVCMI', 'libNCMI', 'libA3DDD02B'):
        wrap(library + '_gf_SendTransmissionCampaign',
             'unit speaker, string line, int timing, fixed extra, bool wait, int portraitOption, int cue',
             'speaker, line, timing, extra, wait, portraitOption, cue',
             'SoundLink(ConversationDataGetSound(line, true), c_soundIndexAny)')
    wrap('libCamp_gf_SendTransmissionCampaign',
         'unit speaker, soundlink voice, int timing, fixed extra, bool wait',
         'speaker, voice, timing, extra, wait', 'voice')
    wrap('libNtve_gf_SendTransmissionSimple',
         'transmissionsource source, int portrait, soundlink voice, fixed extra, int timing, bool wait',
         'source, portrait, voice, extra, timing, wait', 'voice')
    wrap('TransmissionSendForPlayerSelect',
         'playergroup players, transmissionsource source, int portrait, string actorName, string animation, soundlink voice, text speaker, text subtitle, fixed extra, int timing, bool wait, int player, bool selected',
         'players, source, portrait, actorName, animation, voice, speaker, subtitle, extra, timing, wait, player, selected', 'voice')
    if wrappers:
        include = list(re.finditer(rb'^include "[^"\r\n]+"', script, re.M))[-1]
        script = script[:include.end()] + b'\n' + timing + b''.join(wrappers) + script[include.end():]
    return script

_ROOTED_TUNNEL_UNIT_DATA = 'Base.SC2Data/GameData/UnitData.xml'


def _has_rooted_tunnel_overlay(source):
    info = source / 'DocumentInfo'
    return source.suffix.lower() == '.sc2map' and info.is_file() and b'ArchipelagoTriggers.SC2Mod' in info.read_bytes()


def _campaign_hotkeys(catalog, void_cards, wol_cards=False):
    """Only change the face on the conflicting native slot, never the shared button."""
    from xml.etree import ElementTree as ET
    slots = [
        ('Leviathan', 0, 8, 'SpireLeviathanSpawn'),
        ('PrimalTownHall', 0, 0, 'SpirePrimalUproot'),
        ('SuperWarpGate', 0, 14, 'SpireGateScout'),
        ('SuperWarpGate', 0, 15, 'SpireGateColossus'),
    ]
    if wol_cards:
        # WoL uses A for both Wraith and Hel's Angels in the Mengsk submenu.
        slots.append(('Starport', 2, 2, 'SpireMercWraith'))
    if void_cards:
        slots.extend((
            ('SuperWarpGate', 1, 4, 'SpireGateProbe'),
            ('SuperWarpGate', 2, 4, 'SpireGateColossus'),
            ('SuperWarpGate', 2, 6, 'SpireGatePurifier'),
        ))
    for link, page, index, face in slots:
        unit = catalog.find(f"CUnit[@id='{link}']")
        if unit is None:
            unit = ET.SubElement(catalog, 'CUnit', id=link)
        card = unit.find(f"CardLayouts[@index='{page}']")
        if card is None:
            card = ET.SubElement(unit, 'CardLayouts', index=str(page))
        if card.find(f"LayoutButtons[@index='{index}']") is None:
            ET.SubElement(card, 'LayoutButtons', index=str(index), Face=face)


# (unit, ability index, main-card button index) in the mission's loaded
# campaign. Void supplies slots 0..9 on KerriganEpilogue03. Reserve 10 for
# Ice in the last mission, including upgrades from a legacy map catalog.
_STORY_ICE_SLOTS = {
    'ap_amon_s_fall': (('KerriganEpilogue03', 10, 11),),
    'ap_the_essence_of_eternity': (('KerriganEpilogue02', 4, 6),),
    'ap_phantoms_of_the_void': (('InfestedStukov', 6, 8),),
    'ap_death_from_above': (('Dehaka', 7, 10), ('DehakaBurrowed', 5, 3),
                            ('DehakaMirrorImage', 5, 8), ('DehakaMirrorImageBurrowed', 2, 3)),
}


def _isolate_kerrigan_morphs(data):
    """The unused epilogue morph merges both heroes' ability sets on every map.

    SC2 drops the last K5 spells on that shared chain, and adding them to
    a live hero can crash the client. Keep the story hero's own abilities
    separate from the player's burrow and psi-strike forms at load time.
    """
    return re.sub(
        rb'<Catalog\s+path=["\']GameData[/\\]PlayerSummons[/\\]AmonKerriganOverride\.xml["\']\s*/>',
        b'', data, flags=re.IGNORECASE)


def _story_ice_cards(catalog, map_id):
    """Give Ice a stable slot. Inserting a default button on selection can crash SC2."""
    from xml.etree import ElementTree as ET

    def indexed(parent, tag, index):
        item = parent.find(f"{tag}[@index='{index}']")
        if item is None:
            item = ET.SubElement(parent, tag, index=str(index))
        return item

    for link, ability, button in _STORY_ICE_SLOTS.get(map_id, ()):
        hero = catalog.find(f"CUnit[@id='{link}']")
        if hero is None:
            hero = ET.SubElement(catalog, 'CUnit', id=link)
        slot = indexed(hero, 'AbilArray', ability)
        if slot.get('Link') not in (None, 'APRogueRelicIceStim', 'AP_PS_AmonNormalKerrigan'):
            raise ValueError(f'Unexpected story ability in {link} slot {ability}')
        slot.attrib = dict(index=str(ability), Link='APRogueRelicIceStim')
        card = indexed(hero, 'CardLayouts', 0)
        # AP explicitly removes slot 11 on the last map. Drop removed="1".
        stim = indexed(card, 'LayoutButtons', button)
        if stim.get('Face') not in (None, 'APRogueRelicIceStim'):
            raise ValueError(f'Unexpected story command in {link} slot {button}')
        stim.attrib = dict(index=str(button), Face='APRogueRelicIceStim', Type='AbilCmd',
                           AbilCmd='APRogueRelicIceStim,Execute', Requirements='APRogueRelicIceRequirement',
                           Row='1', Column='1')
        if link == 'KerriganEpilogue03':
            # AP moves these commands onto slots that used to be K5 passives.
            for index, face, column in ((5, 'KerriganEpilogue03QuantumRay', 0),
                                        (6, 'KerriganEpilogue03Heal', 1),
                                        (7, 'KerriganEpilogue03Extinction', 3),
                                        (9, 'KerriganEpilogue03CreepTeleport', 2),
                                        (10, 'Cancel', 4)):
                command = 'KerriganEpilogue03QuantumRay,Cancel' if face == 'Cancel' else face + ',Execute'
                indexed(card, 'LayoutButtons', index).attrib = dict(
                    index=str(index), Face=face, Type='AbilCmd', AbilCmd=command,
                    Requirements='', Row='2', Column=str(column))
            indexed(card, 'LayoutButtons', 8).attrib = dict(
                index='8', Face='KerriganEpilogueDamageAura', Type='Passive',
                AbilCmd='', Requirements='', Row='1', Column='0')


def _rooted_tunnel_map_catalog(path, void_cards=False, wol_cards=False, map_id=''):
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
    # The campaign map also resolves the effective worker submenus in this layer.
    from xml.etree import ElementTree as ET

    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    catalog = ET.fromstring(raw, parser=parser)
    from slay_kerrigan_field import command_cards
    catalog.extend(command_cards())
    _story_ice_cards(catalog, map_id)
    _campaign_hotkeys(catalog, void_cards, wol_cards)
    if map_id == 'ap_waking_the_ancient':
        # AP's mind-control validator respects this marker. The native mission
        # can still change ownership on harvest, carrier death and handover.
        for link in ('SpaceCowMedium', 'SpaceCowSmall', 'SpaceCowCorpse', 'MediumTastyCorpse'):
            entry = catalog.find(f"CUnit[@id='{link}']")
            if entry is None:
                entry = ET.SubElement(catalog, 'CUnit', id=link)
            if entry.find("BehaviorArray[@Link='AP_MindControlImmune']") is None:
                ET.SubElement(entry, 'BehaviorArray', Link='AP_MindControlImmune')
    if wol_cards:
        # Liberty predates Heroic. Preserve existing hero UI flags and abilities.
        for link in ('Zeratul', 'Artanis', 'Urun', 'Mohandar', 'Selendis', 'Tassadar',
                     'Mothership', 'Hyperion', 'Raynor01', 'RaynorCommando', 'TychusCommando',
                     'TychusChaingun', 'Swann', 'Stetmann', 'Tosh', 'Nova', 'Odin',
                     'Kerrigan', 'KerriganChar', 'AP_Zeratul', 'AP_Mohandar', 'AP_Selendis',
                     'AP_Urun', 'AP_RaynorCommando', 'AP_TychusCommando', 'AP_Swann',
                     'AP_Tosh', 'AP_Hyperion', 'AP_SOAMothershipv4', 'AP_Mothership'):
            entry = catalog.find(f"CUnit[@id='{link}']")
            if entry is None:
                entry = ET.SubElement(catalog, 'CUnit', id=link)
            flag = entry.find("Attributes[@index='Heroic']")
            if flag is None:
                flag = ET.SubElement(entry, 'Attributes', index='Heroic')
            flag.set('value', '1')
    catalog.extend(ET.parse(Path(__file__).with_name("SpireCommandAndOdin.xml")).getroot())
    catalog.extend(ET.fromstring(b'<Catalog>' + b''.join(parts) + b'</Catalog>'))
    production = ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml')
    address = "CUnit[@id='AP_SISCV']"
    worker = production.find(address)
    if worker is None:
        raise ValueError('Missing the Stukov worker command card')
    existing = catalog.find(address)
    if existing is None:
        catalog.append(worker)
    else:
        # Preserve any mission commands, for example quillgor carcass collection.
        existing.extend(worker)
    return ET.tostring(catalog, encoding='utf-8', xml_declaration=True)



# Only changes of stance. Keep the price of evolutions, equipment and construction.
_FREE_STANCE = re.compile(
    r'Burrow|Siege(?!Tank)|Mode|Reaper(?:Fly|Land)Morph|Liberator(?:Mengsk)?MorphtoA[AG]|'
    r'InstantAAMorph|SupplyDepot(?:Lower|Raise)|LiftOff|Land$|Root$|Rooted$|'
    r'MorphTo(?:Primal)?SwarmHost|MorphToHellion|MorphBackTo|'
    r'UpgradeTo(?:WarpGate|RoboticsFacilityWarp|StargateWarp)|MorphTo(?:Air|Ground)$|'
    r'Patriot(?:On|Off)|VulcanBlaster|UltraliskLanded|PerditionWalker|PerditionTurretMorphPlacement|'
    r'PurificationNovaMorph|K5KerriganPsiStrikeMorph|GhostDetetorCone|HybridChannel|QuakeBeast(?:Down|Up)|MorphTo(?:Cinerator|VastatorTankHellion)', re.I)
_MORPH_FILES = frozenset({
    'AP_SH_AbilData.xml', 'AbilData.xml', 'AmonKerriganOverride.xml',
    'AscensionThreeSupportAbilData.xml', 'DehakaRuntimeTransitionData.xml',
    'GraftMatrixAbilData.xml', 'GraftRecoveredAbilData.xml', 'HTXLHybridMercTech.xml',
    'ProductAbilData.xml', 'RosterData.xml', 'SlayBugfixes.xml', 'SlayImperial.xml',
    'SlayImperialSniper.xml', 'SlayIronNestGuard.xml', 'SlayMengsk.xml', 'SlayMengskStatecraft.xml',
    'SlayQuakeBeast.xml', 'SlayRoyalUnitsB.xml', 'SlayScavengerUnitsA.xml', 'SlayStukovCompat.xml',
    'SlayStukovCompatAbilities.xml', 'SpireEconomyBehaviorData.xml',
})

def _stance_costs(data):
    from xml.etree import ElementTree as ET
    if b'<CAbilMorph' not in data:
        return data
    root = ET.fromstring(data)
    changed = False
    for ability in root:
        if ability.tag not in ('CAbilMorph', 'CAbilMorphPlacement'):
            continue
        link = ability.get('id', '')
        if not link.startswith(('AP_', 'APRogue', 'Spire')) or not _FREE_STANCE.search(link):
            continue
        if not len(ability):
            continue
        flag = ability.find("Flags[@index='IgnoreUnitCost']")
        if flag is None:
            flag = ET.SubElement(ability, 'Flags', index='IgnoreUnitCost')
        if flag.get('value') != '1':
            flag.set('value', '1')
            changed = True
    return ET.tostring(root, encoding='utf-8', xml_declaration=True) if changed else data



_BROOD = Path(__file__).with_name("SpireBrood.galaxy")
_BROOD_MEMBERS = ('MapScript.galaxy', 'Base.SC2Data/GameData/BehaviorData.xml',
                  'zhCN.SC2Data/LocalizedData/GameStrings.txt','enUS.SC2Data/LocalizedData/GameStrings.txt')


def _templar_cores(data):
    # The victory cinematic already kills the remaining core before the camera cut.
    # Use the three preplaced death subscriptions even for the last hit.
    edits = (
        (b'UnitBehaviorAdd(gv_powerCores[lv_iter], "GenericDontDie", gv_powerCores[lv_iter], 1);', b'// Final core remains destructible.'),
        (b'if (!((gv_coresDestroyed < 2)))', b'if (!((gv_coresDestroyed < 3)))'),
        (b'TriggerAddEventPlayerEffectUsed(gt_CoreDestroyedFinalCore, gv_pLAYER_02_DOMINION2, "GenericDontDieDummy");', b'// Death event owns the final checkpoint.'),
        (b'UnitKill(gv_powerCores[lv_i]);', b'if (UnitIsAlive(gv_powerCores[lv_i])) { UnitKill(gv_powerCores[lv_i]); }'),
    )
    for old, new in edits:
        if data.count(old) != 1:
            raise ValueError(f"Unexpected Templar core script: {old!r}")
        data = data.replace(old, new)
    return data


def _haven_fleet(data):
    text = data.decode('utf8').replace('\r', '')
    # A replacement move used to flush the preceding power-down order.
    def depart(match):
        return match[1] + "c_orderQueueReplace" + match[2] + "c_orderQueueAddToEnd"
    text, count = re.subn(
        r'(UnitIssueOrder\(gv_purifier, Order\(AbilityCommand\("PurifierTogglePower", 1\)\), )c_orderQueueAddToEnd'
        r'(\);\n    UnitIssueOrder\(gv_purifier, OrderTargetingPoint\(AbilityCommand\("move", 0\), .+?, )c_orderQueueReplace',
        depart, text)
    if count != 4:
        raise ValueError("Safe Haven departure sequence changed")
    # The previous outpost has already fallen. A transmission must not discard
    # the one-shot transition or the fleet dispatch.
    for wave, base in zip(("Alpha", "Beta", "Gamma"), ("Beta", "Gamma", "Omega")):
        for name in ("PurifierAfter" + wave, "Send" + base + "BaseTerrorFleet"):
            i = text.index("bool gt_" + name + "_Func (")
            j = text.index("    // Actions", i)
            conditions = text[i:j].replace("if (!((gv_inCinematic == false))) {", "while (gv_inCinematic && !gv_gameOver) { Wait(0.25, c_timeGame); }\n        if (gv_gameOver || !UnitIsAlive(gv_purifier)) {")
            text = text[:i] + conditions + text[j:]
    return text.encode('utf8')


def _brood_member(name, data):
    if name.endswith('.xml'):
        if data.count(b'</Catalog>') != 1:
            raise ValueError('Char behaviors')
        return data.replace(b'</Catalog>', _BROOD.with_suffix('.xml').read_bytes().split(b'<Catalog>')[1])
    if name.endswith('.txt'):
        skills = ('粉碎勒握、动能冲击', '跳击、愈合', '孵化爆虫、野性突变') if name.startswith('zh') else (
            'Psionic Lift, Kinetic Blast', 'Leaping Strike, Mend', 'Spawn Banelings, Wild Mutation')
        title = '刚毅护盾' if name.startswith('zh') else 'Hardened Shields'
        tip = '单次非技能伤害最多为6点。' if name.startswith('zh') else 'Caps non-spell damage at 6 per hit. '
        return data + ''.join(f'\nBehavior/Name/SpireBladeShield{i}={title}\nBehavior/Tooltip/SpireBladeShield{i}={tip}<n/>{skill}' for i,skill in enumerate(skills)).encode() + b'\n'
    text = data.decode('utf8').replace('\r','')
    # Burst damage can kill the queen between two low-life polls. Rebuild
    # only the hidden reserve, leaving the attack schedule to the mission.
    dead = """        if ((UnitIsAlive(gv_kerrigan) == false)) {
            return true;
        }"""
    if text.count(dead) != 1:
        raise ValueError("Char queen retreat hook")
    text = text.replace(dead, """        if (gv_gameOver) { return true; }
        if (!UnitIsAlive(gv_kerrigan)) {
            PingSetVisible(gv_kerriganPing, false);
            gv_kerriganHasRetreated = false;
            gv_kerrigan = UnitGroupUnit(UnitCreate(1, "KerriganChar", c_unitCreateIgnorePlacement, 0, PointFromId(132), 315.0), 1);
            if (gv_kerrigan == null) { continue; }
            UnitSetState(gv_kerrigan, c_unitStateTargetable, false);
            UnitSetState(gv_kerrigan, c_unitStateSelectable, false);
            UnitSetState(gv_kerrigan, c_unitStateStatusBar, false);
            libNtve_gf_MakeUnitInvulnerable(gv_kerrigan, true);
            libNtve_gf_ShowHideUnit(gv_kerrigan, false);
            libNtve_gf_PauseUnit(gv_kerrigan, true);
            gv_kerriganHasRetreated = true;
            continue;
        }""")
    text = text.replace("        PingSetPosition(gv_kerriganPing,", """        if (!UnitIsAlive(gv_kerrigan) || gv_kerriganHasRetreated) {
            PingSetVisible(gv_kerriganPing, false);
            continue;
        }
        PingSetPosition(gv_kerriganPing,""")
    for marker, addition, after in (
        ('void gf_SetAttackWaveParameters (region lp_location) {', _BROOD.read_text('utf8'), False),
        ('void InitMap () {', '    SpireBroodInit();', True),
        ('    UnitAbilityEnable(gv_kerrigan, "OmegaStorm", true);', '    SpireBroodSpawn();', True),
        ('    AIAttackWaveUseUnit(gv_pLAYER_ZERG_MAIN, gv_kerrigan);', '    SpireBroodJoin();', False),
        ('AIRemoveUnitFromAnyWaves(gv_kerrigan);', '            broodQueen[0]=null;', True)):
        if marker not in text:
            raise ValueError('Char hook missing: '+marker)
        text = text.replace(marker, marker+'\n'+addition if after else addition+'\n'+marker, 1)
    text, sites = re.subn(r'AIAttackWaveSetGatherPoint\(gv_nextWavePlayer, (.+?)\);$',
                          r'broodSite=\1; \g<0>', text, flags=re.M)
    marker = 'AIAttackWaveSend(gv_nextWavePlayer,'
    if sites != 10 or text.count(marker) != 37:
        raise ValueError(f'Char wave hooks: {sites}/{text.count(marker)}')
    return text.replace(marker,'SpireBroodReinforce(gv_nextWavePlayer); '+marker).encode()


_HOST = Path(__file__).with_name('SpireHost.galaxy')
_HOST_MAPS = ('ap_salvation', 'ap_into_the_void', 'ap_the_essence_of_eternity', 'ap_amon_s_fall')


def _host_member(stem, data):
    text = data.decode('utf8').replace('\r','')
    def insert(marker, code, count=1):
        nonlocal text
        if text.count(marker) != count:
            raise ValueError(f'{stem}: expected {count} {marker}, got {text.count(marker)}')
        text = text.replace(marker, code + '\n' + marker)
    insert('void InitGlobals () {', _HOST.read_text('utf8'))
    insert('    InitTriggers();', '    SpireHostInit();')
    if stem == 'ap_salvation':
        insert('        Wait(lp_delay, c_timeAI);', '        SpireHostWave(lp_player,lp_spawnPoint,false,UnitGetPosition(gv_keystone),null);')
        insert('AIAttackWaveUseUnit(gv_pLAYER_05_PROTOSS_ARMADA, lv_lv_EscortTargetUnit);',
               'SpireHostWave(gv_pLAYER_05_PROTOSS_ARMADA,lv_lv_SpawnPoint,true,null,gv_armadaUnitGroup);',13)
        # Only replace escorts, never the mission leader or the prism.
        text, n = re.subn(r'"(Scout|Phoenix|Oracle|Carrier|Tempest)"(?=, 0, gv_pLAYER_05_PROTOSS_ARMADA, lv_lv_SpawnPoint(?:, 0\.0, 1, false)?\);\s+AIAttackWaveAddEscortUnit)',r'SpireHostWing("\1")',text)
        if n < 90:
            raise ValueError(f'Armada escort hooks: {n}')
    elif stem == 'ap_the_essence_of_eternity':
        insert('AIAttackWaveSend(lp_pLAYER, FixedToInt(lp_dELAY), false);',
               'if (lp_pLAYER==4 || lp_pLAYER==5 || lp_pLAYER==6) { SpireHostGroup(lp_pLAYER,auto541CD92D_g); }')
        insert('AIAttackWaveSend(gv_pLAYER_02_DOMINION4, 0, false);','SpireHostGroup(gv_pLAYER_02_DOMINION4,gv_introDirectionalWave);',2)
    else:
        narud = stem == 'ap_into_the_void'
        owner = 'gv_pLAYER_04_NARUD' if narud else 'gv_pLAYER_04_AMON'
        insert(f'AIAttackWaveUseGroup({owner}, lv_attackGroup);',f'SpireHostGroup({owner},lv_attackGroup);',2 if narud else 1)
    return text.encode()


_COURT_SCRIPT = Path(__file__).with_name("SpireCourt.galaxy")


_PALACE = _COURT_SCRIPT.with_name("slay_palace")
_ROYAL_STATUS = _COURT_SCRIPT.with_name("slay_mengsk_layout") / "APRogueIronNestStatus.SC2Layout"
_ROYAL_STATUS_MEMBER = "base.sc2data/ui/layout/aprogueironneststatus.sc2layout"


def _palace_members():
    for folder in ("Base.SC2Assets", "Base.SC2Data"):
        for path in sorted((_PALACE / folder).rglob("*")):
            if path.is_file():
                yield path.relative_to(_PALACE).as_posix(), path


def _reckoning_member(name, data):
    from xml.etree import ElementTree as ET
    if name == 'MapScript.galaxy':
        marker = b'void InitMap () {'
        if data.count(marker) != 1:
            raise ValueError('Unexpected Reckoning initialization')
        hook = b'bool gt_Init03Units_Func ('
        cargo = b'SpireVoidCreateCargo(autoF1E171DC_var, "MengskMarine", 4);'
        if data.count(hook) != 1 or data.count(cargo) != 1:
            raise ValueError('Unexpected Reckoning bunker setup')
        data = data.replace(hook, b'void SpireCourtFill(unit bunker);\n' + hook)
        data = data.replace(cargo, b'SpireCourtFill(autoF1E171DC_var);')
        # Both skip and full cinematic finish via MidCleanup. Never remove
        # units by their initial owner/type once the campaign has replaced them.
        edits = (
            (hook, b'unitgroup SpireLandingTargets();\nvoid SpireClearLanding();\nvoid SpireLandingReady();\n' + hook),
            (b'autoA51FF24F_g = gv_cinematicHiddenUnits;', b'gv_hyperionVictims = SpireLandingTargets();\n    autoA51FF24F_g = gv_cinematicHiddenUnits;'),
            (b'auto5B15553C_var, true);\n    }', b'auto5B15553C_var, true);\n    }\n    SpireClearLanding();'),
            (b'libNtve_gf_ShowHideUnit(gv_hYPERION, true);', b'libNtve_gf_ShowHideUnit(gv_hYPERION, true);\n        SpireLandingReady();'),
        )
        start = data.index(b'auto589B28E9_g = ')
        end = data.index(b'UnitRemove(gv_midHyperion);', start)
        if b'auto4C8082DC_g = gv_hyperionVictims;' not in data[start:end]:
            raise ValueError('Unexpected Reckoning landing cleanup')
        data = data[:start] + data[end:]
        data = data.replace(b'\r\r\n', b'\n').replace(b'\r\n', b'\n')
        for before, after in edits:
            if data.count(before) != 1:
                raise ValueError(f'Unexpected Reckoning landing hook: {before!r}')
            data = data.replace(before, after)
        return data.replace(marker, _COURT_SCRIPT.read_bytes() + b'\n' + marker + b'\n    SpireCourtInit();')
    root = ET.fromstring(data)
    root.extend(ET.parse(_PALACE / _PLAYER_UNITS).getroot())
    for kind in ('HyperionKorhal', 'Hyperion'):
        unit = root.find(f"CUnit[@id='{kind}']")
        if unit is None:
            unit = ET.SubElement(root, "CUnit", id=kind)
        if kind == 'HyperionKorhal':
            for node in list(unit.findall('WeaponArray')):
                if node.get('index') in ('0', '1'):
                    unit.remove(node)
            for index, weapon in enumerate(('AP_PS_Hyperion3', 'AP_PS_HyperionAir')):
                ET.SubElement(unit, 'WeaponArray', index=str(index), Link=weapon, Turret='AP_PS_Battlecruiser')
            for ability in ('attack', 'AP_PS_HyperionYamatoSpecial'):
                ET.SubElement(unit, 'AbilArray', Link=ability)
            for field, value in (('EnergyStart','200'), ('EnergyMax','200'), ('EnergyRegenRate','0.5625')):
                ET.SubElement(unit, field, value=value)
        for flag in ('MapBoss', 'Heroic'):
            node = unit.find(f"Attributes[@index='{flag}']")
            if node is None:
                node = ET.SubElement(unit, 'Attributes', index=flag)
            node.set('value', '1')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _rendezvous_stages(data):
    """Rendezvous is playable during the holdout. Both cutscene paths share cleanup."""
    text = data.decode('utf-8')
    edits = {
        'void InitMap () {': 'void InitMap () {\n    g_aprgRendezvous = true;',
        '    TriggerExecute(gt_MidQ, true, true);':
            '    g_aprgRendezvousLive = false;\n    TriggerExecute(gt_MidQ, true, true);',
    }
    # Refresh only patrol coordinates. Do not restart one-shot mutations or timers.
    for trigger in ('IntroCleanup', 'MidCleanup'):
        start = text.index('bool gt_' + trigger + '_Func (')
        end = text.index('\n}', start)
        body = text[start:end]
        marker = '    gv_inCinematic = false;'
        if body.count(marker) != 1:
            raise ValueError('Unexpected Rendezvous cleanup: ' + trigger)
        text = text[:start] + body.replace(marker, marker +
            '\n    g_aprgRendezvousLive = true;\n    APRG_CacheFixedPatrolPoints(gv_pLAYER_01_USER);') + text[end:]
    for unit in ('auto152307FB_var', 'auto203B2E85_var'):
        edits[f'        UnitRemove({unit});'] = (
            f'        if (g_aprgSlaySpawnedEnemies == null || !UnitGroupHasUnit(g_aprgSlaySpawnedEnemies, {unit})) {{ UnitRemove({unit}); }}')
    for old, new in edits.items():
        if text.count(old) != 1:
            raise ValueError('Rendezvous phase hook changed: ' + old)
        text = text.replace(old, new)
    # The side armies also own mutation spawns. Only count mission troops
    # for early relief and the optional Dominion structure objective.
    marker = 'bool gt_HoldOutFinishedEarly_Func ('
    helper = """unitgroup SpireRendezvousNative(unitgroup units) {
    int i = UnitGroupCount(units, c_unitCountAll);
    unit u;
    if (g_aprgSlaySpawnedEnemies == null) { return units; }
    while (i > 0) {
        u = UnitGroupUnit(units, i);
        if (UnitGroupHasUnit(g_aprgSlaySpawnedEnemies, u)) { UnitGroupRemove(units, u); }
        i -= 1;
    }
    return units;
}

"""
    start = text.index(marker)
    end = text.index('\n}', start)
    body = text[start:end]
    if body.count('UnitGroupCount(UnitGroup(null, gv_pLAYER_') != 4:
        raise ValueError('Unexpected Rendezvous holdout checks')
    body = body.replace('UnitGroupCount(UnitGroup(null, gv_pLAYER_',
                        'UnitGroupCount(SpireRendezvousNative(UnitGroup(null, gv_pLAYER_')
    for limit in ('0', 'lv_countThreashold'):
        body = body.replace('))), ' + limit + '), c_unitCountAlive)', '))), 0)), c_unitCountAlive)')
    text = text[:start] + helper + body + text[end:]
    def native_objective(match):
        return match[0].replace('UnitCount(', 'UnitGroupCount(SpireRendezvousNative(UnitGroup(').replace(
            '))), 0)', '))), 0)), c_unitCountAlive)')
    text, count = re.subn(r'    gv_terranRemainingCount = \(UnitCount[^\n]+', native_objective, text)
    if count != 2 or text.count('SpireRendezvousNative(UnitGroup(') != 10:
        raise ValueError('Unexpected Rendezvous objective checks')
    return text.encode()

def _south_guardians(data):
    # Use the placed units throughout the reveal, even if displaced or hidden.
    text = data.decode('utf-8')
    for key in ('auto06E5CB5F', 'autoDC337D76', 'autoBCAA4503'):
        pattern = rf'    {key}_g = (?:SpireVoidMissionGroup|UnitGroup)\("StoneZealot", [^\n]+;'
        if key == 'auto06E5CB5F':
            lines = ['    ' + key + '_g = UnitGroupEmpty();']
            for uid in (149,150,151):
                lines.append(f'    UnitGroupAdd({key}_g, UnitFromId({uid}));')
        else:
            lines = ['    ' + key + '_g = gv_artifactGuardiansSouth;']
        text, count = re.subn(pattern, '\n'.join(lines), text)
        if count != 1:
            raise ValueError('Unexpected south guardian group ' + key)
    return text.replace('    UnitGroupAdd(gv_artifactGuardiansSouth, autoBCAA4503_var);','').replace(
        '        UnitSetTeamColorIndex(autoDC337D76_var, 11);',
        '        UnitSetState(autoDC337D76_var, c_unitStateHidden, false);\n        UnitSetTeamColorIndex(autoDC337D76_var, 11);').encode()

# Adjust only the original technology delta, never the final weapon range.
_RANGE_TECHS = {
    b'AP_LiberatorImprovedAARange', b'AP_LurkerRange', b'AP_TempestGravitySling',
    b'AP_TempestInterplanetaryRange', b'AP_BileLauncherArtilleryDucts',
    b'AP_PE_ReaverScarabPeregrination', b'SpireMZSpineCrawlerWhimsy',
}


def _range_tech_catalog(data):
    if not any(key in data for key in _RANGE_TECHS):
        return data

    def upgrade(match):
        if match[1] not in _RANGE_TECHS:
            return match[0]

        def effect(row):
            tag = row[0]
            if not re.search(rb'Reference="(?:Weapon,[^",]+,(?:Range|MinScanRange)|Actor,[^",]+,Range)"', tag):
                return tag
            if b'Operation="' in tag and b'Operation="Add"' not in tag:
                return tag
            return re.sub(rb'Value="([468])(?:[.]0+)?"',
                          lambda m: b'Value="' + {b'4': b'3', b'6': b'5', b'8': b'6'}[m[1]] + b'"', tag)
        return re.sub(rb'<EffectArray\b[^>]*>', effect, match[0])
    return re.sub(rb'<CUpgrade\b[^>]*\bid="([^"]+)"[^>]*(?<!/)>(?s:.*?)</CUpgrade>', upgrade, data)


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
        production = _STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml'
        if b'archipelagoplayerwol.sc2mod' in (source / 'DocumentInfo').read_bytes().lower():
            signature.setdefault(_ROOTED_TUNNEL_UNIT_DATA, []).append('liberty-heroic-1')
        if source.stem.lower() == 'ap_waking_the_ancient':
            signature.setdefault(_ROOTED_TUNNEL_UNIT_DATA, []).append('quillgor-guard-1')
        signature.setdefault(_ROOTED_TUNNEL_UNIT_DATA, []).extend(
            ('rooted-crawler-tunnel-4', _file_digest(Path(__file__).with_name("slay_kerrigan_field.py")).hex(),
             _file_digest(Path(__file__).with_name("slay_kerrigan_feedback.py")).hex(), 'stukov-worker-cards-6', _file_digest(production).hex(),
             'campaign-card-ice-1' if source.stem.lower() in _STORY_ICE_SLOTS else 'campaign-card-2', _file_digest(Path(__file__).with_name('SpireCommandAndOdin.xml')).hex(), _file_digest(source / 'DocumentInfo').hex())
        )
    if source.suffix.lower() == '.sc2map' and 'MapScript.galaxy' in signature:
        import slay_capture_objectives as capture
        if source.stem.lower() in capture._HANDLERS:
            signature['MapScript.galaxy'].append(_file_digest(Path(capture.__file__)).hex())
        signature['MapScript.galaxy'].extend(['campaign-subtitle-duration-2', 'void-wave-production-15', 'commander-timers-1'])
        if source.stem.lower() == 'ap_the_essence_of_eternity':
            signature['MapScript.galaxy'].append('essence-escort-chat-3')
        if source.stem.lower() == 'ap_amon_s_fall':
            signature['MapScript.galaxy'].append('amon-crystal-victory-1')
        if source.stem.lower() in slay_nova_campaign.HANDOFF:
            signature['MapScript.galaxy'].append(_file_digest(Path(slay_nova_campaign.__file__)).hex())
            signature['MapScript.galaxy'].append(repr(_VOID_NOVA_ASSAULTS.get(source.stem.lower())))
        if source.stem.lower() in _VOID_TIMED_ASSAULT_MAPS | _VOID_SCRIPTED_DEFENSE_WAVES.keys() | {'ap_in_utter_darkness'}:
            signature['MapScript.galaxy'].append('void-assault-start-policy-1')
        if source.stem.lower() in _COMBAT_PHASE_CLEANUP:
            signature['MapScript.galaxy'].append('combat-phase-clock-2')
        if source.stem.lower() in _VOID_EXPANSION_CLEANUP:
            signature['MapScript.galaxy'].append('void-expansion-1:' + ','.join(_VOID_EXPANSION_CLEANUP[source.stem.lower()]))
        if source.stem.lower() in _VOID_PHASE_ASSAULT_MAPS:
            signature['MapScript.galaxy'].append('void-assault-phase-1')
        if 'Objects' in signature:
            signature['MapScript.galaxy'].append(signature['Objects'][:2])
        for member in signature:
            if _VOID_MAP_COMPANION.fullmatch(member):
                signature[member].append('void-wave-production-14')
    if source.name.lower() == 'ap_lab_rat.sc2map':
        signature['Objects'].append('lab-rat-free-flight-1')
        signature['MapScript.galaxy'].append('lab-rat-opening-600-200-v1')
    if source.name.lower() == 'ap_the_growing_shadow.sc2map':
        signature['MapScript.galaxy'].append('shadow-rescued-town-hall-3')
    if source.name.lower() == 'ap_echoes_of_the_future.sc2map':
        signature['MapScript.galaxy'].append('echoes-race-rescue-2')
    if source.name.lower() == 'ap_purification.sc2map':
        signature['MapScript.galaxy'].append('purification-circuits-3')
    if source.name.lower() == 'ap_the_great_train_robbery.sc2map':
        signature['MapScript.galaxy'].append('train-catalog-life-1')
    if source.name.lower() in {'ap_outbreak.sc2map', 'ap_the_spear_of_adun.sc2map', 'ap_the_dig.sc2map', 'ap_evacuation.sc2map'}:
        signature['MapScript.galaxy'].append('egg-owner-ambush-4' if source.stem.lower() == 'ap_evacuation' else 'side-objective-progress-1')
    if source.stem.lower() in _VOID_CAP_READS:
        signature['MapScript.galaxy'].append('void-replenishment-cap-3')
    if source.name.lower() == 'ap_supernova.sc2map':
        signature['MapScript.galaxy'].append('supernova-spear-panel-2')
    if source.name.lower() == 'ap_harvest_of_screams.sc2map':
        signature['MapScript.galaxy'].extend(['harvest-postbattle-3', 'harvest-commander-kerrigan-2'])
    if source.name.lower() in _KERRIGAN_PHASE_MAPS:
        signature['MapScript.galaxy'].append('campaign-commander-kerrigan-1')
    if source.name.lower() in _KERRIGAN_PHASE_REMOVALS:
        signature['MapScript.galaxy'].append('campaign-kerrigan-phase-removals-1')
    if source.name.lower() == 'ap_infested.sc2map':
        signature['MapScript.galaxy'].append('infested-capture-science-clock-1')
    if source.name.lower() == 'ap_waking_the_ancient.sc2map':
        signature['MapScript.galaxy'].append('waking-ancient-victory-1')
    if source.name.lower() == 'ap_the_crucible.sc2map':
        signature['MapScript.galaxy'].append('crucible-holdout-1')
    if source.name.lower() == 'ap_safe_haven.sc2map':
        signature['MapScript.galaxy'].append('purifier-objective-shield-2')
    if source.name.lower() in {'ap_salvation.sc2map', 'ap_into_the_void.sc2map'}:
        signature['MapScript.galaxy'].append('campaign-time-stop-2')
    if source.name.lower() == 'ap_domination.sc2map':
        signature['MapScript.galaxy'].append('zagara-timer-below-hud-1')
    if source.stem.lower() == 'ap_steps_of_the_rite':
        signature['MapScript.galaxy'].append('rite-credit-1')
    if source.stem.lower() == 'ap_media_blitz':
        signature['MapScript.galaxy'].append('media-base-anchor-1')
    if source.name.lower() == 'ap_brothers_in_arms.sc2map':
        for member in ('MapScript.galaxy', *_BROTHERS_FAILURES):
            if member in signature:
                signature[member].append('brothers-ally-defeat-1')
    if source.name.lower() == 'ap_phantoms_of_the_void.sc2map':
        signature['MapScript.galaxy'].append('phantoms-five-temples-4')
    ui = _hud_assets(source)
    if ui:
        from slay_zerg_research import CATALOG_LIMITS
        for member, limits in CATALOG_LIMITS.items():
            if member in signature:
                signature[member].append(limits)
        for member in _GROUND_BOSSES.keys() | _TARRASQUE_STATS:
            signature[member].append('ground-boss-7-cast')
        tactical = _file_digest(Path(__file__).with_name('slay_tactical_supplies.json')).hex()
        tactical += _file_digest(Path(__file__).with_name('slay_raynor_bar.py')).hex()
        # A running launcher may still have the previous generator in sys.modules.
        # Fingerprint its actual output so a restart cannot reuse that stale build.
        tactical += _tactical_output_digest()
        tactical_text = _file_digest(Path(__file__).with_name('slay_tactical_supplies.py')).hex()
        announcement_code = _file_digest(Path(__file__).with_name('slay_trigger_messages.py')).hex()
        for name in _TACTICAL_STRINGS:
            signature[name].extend((tactical, tactical_text, announcement_code))
        signature['Base.SC2Data/GameData.xml'].extend(('tactical-supplies-catalog-5-seven-shell',
                                                       'k5-isolate-epilogue-1'))
        for name, extra in _IMPERIAL_STRINGS.items():
            signature[name].append(_file_digest(ui / 'Imperial' / extra).hex())
        signature[_SUPPLY_CATALOG].extend((
            _file_digest(ui / 'Imperial/SupplyBunkerCard.xml').hex(),
            _file_digest(Path(__file__).with_name('SlayIronNestGuard.xml')).hex(),
            'shrike-display-v1', _has_shrike_assets(source)))
        signature[_ROGUE_CATALOG].extend(['worker-merge-3', 'flying-land-2', _file_digest(Path(__file__).with_name('APRogueData.xml')).hex(), _file_digest(Path(__file__).with_name('SlayCombatCorrections.xml')).hex()])
        for locale in ('zhCN', 'enUS'):
            name = f'{locale}.SC2Data/LocalizedData/GameHotkeys.txt'
            if name in signature:
                signature[name].append(_BATTLE_HOTKEYS)
        signature[_MERC_SCV].append('spire-basic-shortcut-2')
        script = 'Base.SC2Data/APRogue.galaxy'
        signature[script].extend([_file_digest(Path(__file__).with_name('APRogue.galaxy')).hex(),
                                  _file_digest(ui / 'Hud.galaxy').hex(), "battle-hud-6-panel-casters",
                                  'tactical-supplies-script-21', tactical, tactical_text, announcement_code,
                                  _file_digest(source / 'enUS.SC2Data/LocalizedData/GameStrings.txt').hex()])
        signature['Base.SC2Data/UI/Layout/DescIndex.SC2Layout'].append('spire-coop-notice')
        signature['Base.SC2Data/UI/FontStyles.SC2Style'].append(_file_digest(ui / 'NoticeStyle.xml').hex())
        for name in _TACTICAL_STRINGS.keys() | {
            f'{locale}.SC2Data/LocalizedData/GameHotkeys.txt' for locale in ('enUS', 'zhCN')
        }:
            signature[name].extend(('experiment-strings-3', _file_digest(_STUKOV_EXPERIMENTS / name).hex()))
        signature['Base.SC2Data/GameData.xml'].extend(_experiment_catalog_order(name for name, _ in _trigger_overlay_members(ui)))
        lab_production = _file_digest(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml').hex()
        for name in _STUKOV_NEST_CATALOGS:
            signature[name].append('stukov-nest-and-build22-2')
        signature[_ROYAL_RELICS].extend(('training-3-k5-static', 'flying-land-2'))
        signature[_ROGUE_CATALOG].append('training-3-k5-static')
        signature[_ROYAL_RELICS].append(_file_digest(_STUKOV_EXPERIMENTS / 'Base.SC2Data/Scripts/HeroTrainingCards.xml').hex())
        signature['Base.SC2Data/GameData/PlayerSummons/UnitData.xml'].append(_file_digest(_STUKOV_EXPERIMENTS / 'Base.SC2Data/Scripts/HeroTrainingCards.xml').hex())
        for name in _LAB_UNIT_OVERLAYS:
            signature[name].extend((lab_production, 'retire-stukov-overlord-1', ','.join(sorted(_LAB_UNIT_OVERLAYS[name]))))
        signature[_SCV_FACE_CATALOG].append('drone-morph-cost-1')
        signature[_SCV_FACE_CATALOG].append(_file_digest(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/WorkerGraftProduction.xml').hex())
        signature[_SH_PRODUCTION_BUTTONS].extend(('native-morph-training-time-1', lab_production))
        signature[_SH_MARINE_REQUIREMENTS].extend(('grafted-plague-1', lab_production))
        signature[_LAB_WORKER_ABIL].extend((lab_production, 'stukov-construction-orders-7'))
        for name, path in _trigger_overlay_members(ui):
            signature[name] = [path.stat().st_size, _file_digest(path).hex()]
            if path.parent.name == 'slay_tactical_icons' and name.endswith('/' + path.name):
                signature[name].append('tactical-button-states-1')
        signature[_EXPERIMENTS_CATALOG + 'LabProduction.xml'].append('filter-map-worker-cards-and-stock')
        signature[_COMBAT_FIXES].append('worker-merge-1')
        for catalog in _DH_CATALOGS:
            signature[catalog].extend(('dehaka-combat-9', signature[_COMBAT_FIXES][1]))
        signature[_SH_ACTORS].extend(('liberator-voice-5', 'crawler-legs-1', signature[_COMBAT_FIXES][1]))
        signature[_SH_ACTORS].append('targeting-tokens-1')
        signature['Base.SC2Data/GameData/PlayerSummons/PlayerSummonActorData.xml'].append('stukov-native-portrait-hyperion-audio-2')
        if _SUMMON_WEAPONS in signature:
            signature[_SUMMON_WEAPONS].append('drill-ap-channel-1')
        for member in (*_AUTOCAST_OWNERS, _AUTOCAST):
            signature[member].extend(('combat-autocast-1', signature[_AUTOCAST][1]))
        for member in (*_FIELD_OWNERS, _FIELD_FIXES):
            signature[member].extend(('field-owners-4', signature[_FIELD_FIXES][1]))
        signature[_ROGUE_CATALOG].append(_file_digest(source / _ROYAL_RELICS).hex())
        signature['Base.SC2Data/GameData/SlayRoyalUnitsB.xml'].append(_file_digest(source / _ROYAL_TRANSPORT).hex())
        for member in _ROYAL_CARDS:
            signature[member].extend(('royal-command-cards-4', signature[_ROYAL_EXPANSION][1]))
        signature[_BIOMASS_VALIDATORS].extend(('grafted-biomass-1', _BIOMASS_GROUPS))
        for member in _SHARED_MEMBERS | {_SHARED_CHASSIS}:
            signature[member].extend(('shared-chassis-2', signature[_SHARED_CHASSIS][1]))
    opening = _opening_base_overlay(source)
    if opening:
        if _PLAYER_ZH_STRINGS in signature:
            signature[_PLAYER_ZH_STRINGS].append('empty-player-tips-1')
        for key in signature:
            if key.lower() == _ROYAL_STATUS_MEMBER:
                signature[key].append(_file_digest(_ROYAL_STATUS).hex())
        signature[_PLAYER_ACTORS].extend(('reserved-turret-1', _file_digest(_VOID_TURRETS).hex()))
        signature[_PLAYER_ACTORS].extend(('construction-visuals-5', _file_digest(_BUILD_VISUALS).hex()))
        if _PLAYER_MODELS in signature:
            signature[_PLAYER_MODELS].append('kerrigan-portrait-anims-1')
        signature[_PLAYER_UNITS].extend(('spire-worker-merge-6','raynor-command-center-2','training-3-k5-static',_file_digest(_STUKOV_EXPERIMENTS / 'Base.SC2Data/Scripts/HeroTrainingCards.xml').hex()))
        signature[_PLAYER_UNITS].extend(('larva-advanced-1', _file_digest(_LARVA_ADVANCED_CARDS).hex()))
        signature[_SI_MARINE_REQUIREMENTS].extend(('grafted-plague-1', _file_digest(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml').hex()))
        signature[_EQUIPMENT_FILE].extend(('infested-barracks-stock-1-scv-ability-gate-3', _file_digest(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml').hex()))
        signature[_PLAYER_LIB].extend((_file_digest(opening).hex(), 'commander-revive-1'))
    if source.suffix.lower() == '.sc2map':
        import slay_campaign_dialogue
        slay_campaign_dialogue.signature(source, signature)
    if source.name.lower() == 'archipelagotriggers.sc2mod':
        clock_version = _file_digest(Path(slay_nova_clocks.__file__)).hex()
        for name in slay_nova_clocks.MEMBERS.intersection(signature):
            signature[name].append(clock_version)
    if ui or opening:
        hotkey_digest = _file_digest(_HOTKEY_OVERRIDES).hex()
        for member in _BUTTON_OWNERS.intersection(signature):
            signature[member].extend(('button-owner-1', hotkey_digest))
            if member.endswith('/Dehaka/ButtonData.xml'):
                signature[member].append('primal-collection-1')
        for member in _COMMAND_CARDS.intersection(signature):
            signature[member].append('command-faces-2')
        if _TALENT_MEMBERS <= signature.keys():
            for member in _TALENT_CARDS:
                signature[member].append('talent-cards-1')
                signature[_ROGUE_CATALOG].extend(('talent-cards-1', _file_digest(source / member).hex()))
    if source.stem.lower() in _HOST_MAPS:
        signature['MapScript.galaxy'].extend(('host-1', _file_digest(_HOST).hex()))
    if source.stem.lower() == 'ap_templar_s_charge':
        signature['MapScript.galaxy'].append('templar-core-death-1')
    if source.stem.lower() == 'ap_safe_haven':
        signature['MapScript.galaxy'].append('haven-fleet-1')
    if source.stem.lower() == 'ap_all_in':
        signature['Base.SC2Data/GameData/UnitData.xml'].append('artifact-repair-1')
        for member in _BROOD_MEMBERS:
            signature[member].extend(('brood-queen-2', _file_digest(_BROOD).hex(), _file_digest(_BROOD.with_suffix('.xml')).hex()))
    if source.stem.lower() == 'ap_the_reckoning':
        signature['MapScript.galaxy'].append(_file_digest(_COURT_SCRIPT).hex())
        for name, path in _palace_members():
            digest = _file_digest(path).hex()
            if name == _PLAYER_UNITS:
                signature[name].extend(['court-hyperion-2', digest])
            else:
                if name in signature:
                    raise ValueError('Unexpected Palace member conflict: ' + name)
                signature[name] = [path.stat().st_size, digest]
        for locale in ('zhCN', 'enUS'):
            signature[locale+'.SC2Data/LocalizedData/GameStrings.txt'].append(_file_digest(_PALACE / (locale+'.txt')).hex())
    if source.stem.lower() == 'ap_rendezvous':
        signature['MapScript.galaxy'].append('rendezvous-holdout-3')
    if source.stem.lower() in ('ap_all_in', 'ap_smash_and_grab'):
        signature['MapScript.galaxy'].append('campaign-spawns-2')
    if source.suffix.lower() == '.sc2mod':
        for member in signature:
            if Path(member).name in _MORPH_FILES:
                signature[member].append('stance-cost-2')
    if source.suffix.lower() == '.sc2map' and 'MapScript.galaxy' in signature:
        signature['MapScript.galaxy'].append('objective-exit-1')
        if source.stem.lower() in _QUEST_MAPS:
            for name in ('Triggers', 'MapScript.galaxy'):
                if name in signature:
                    signature[name].append('campaign-quest-3')
        if source.stem.lower() in ('ap_trouble_in_paradise', 'ap_ghost_of_a_chance'):
            signature['MapScript.galaxy'].append('placed-object-1')
        if source.stem.lower() == 'ap_dark_skies':
            signature['MapScript.galaxy'].append('nova-lane-2')
            if 'Triggers' in signature:
                signature['Triggers'].append('nova-lane-2')
    signature['__runtime_format'] = 3
    if ui:
        for member, stamp in signature.items():
            if member.startswith("Base.SC2Data/GameData/") and member.endswith(".xml"):
                signature[member] = [*stamp, "range-tech-5"]
    return files, signature

def _hud_assets(source):
    if source.name.lower() == 'archipelagotriggers.sc2mod':
        return Path(__file__).resolve().parents[2] / 'BattleUI'

_TACTICAL_STRINGS = {
    f'{locale}.SC2Data/LocalizedData/GameStrings.txt': locale for locale in ('zhCN', 'enUS')
}


def _tactical_output_digest():
    from slay_raynor_bar import dispatch
    from slay_tactical_supplies import entries, game_strings
    from slay_night_supplies import native_inventory
    digest = hashlib.sha256(dispatch())
    digest.update(native_inventory(entries()))
    for index, row in entries():
        digest.update(f"{index}:{row['target']};".encode('ascii'))
    for locale in ('zhCN', 'enUS'):
        digest.update(_kh_strings(locale))
        digest.update(_field_strings(locale))
        digest.update(game_strings(locale))
    return digest.hexdigest()


def _tactical_supplies_script(data):
    from slay_tactical_supplies import entries
    from slay_raynor_bar import dispatch
    from slay_night_supplies import native_inventory
    data = data.replace(b'bool APRG_PotionNeedsTarget(int kind) {',dispatch() + native_inventory(entries()) + b'bool APRG_PotionNeedsTarget(int kind) {',1)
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
         b'    NSAim(kind, location, target);\n'
         b'    if (' + tactical + b') { return SpireTacticalUse(player, kind, location, target); }\n'
         + b'    if (kind == 2701 || kind == 2702) {\n        return APRG_SH_UseBossPotion(player, kind, location);'),
        (b'    target = OrderGetTargetUnit(issued);\n    pos = OrderGetTargetPosition(issued);',
         b'    target = OrderGetTargetUnit(issued);\n    pos = OrderGetTargetPosition(issued);\n'
         b'    if (pos == null && target != null) { pos = UnitGetPosition(target); }'),
        (b'    SFSupport(slot);', b'    NSCommit(player, slot);\n    SFSupport(slot);'),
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


_STUKOV_EXPERIMENTS = Path(__file__).with_name('slay_stukov_experiments')
_LARVA_ADVANCED_CARDS = _STUKOV_EXPERIMENTS / 'Base.SC2Data/Scripts/LarvaAdvancedCards.xml'
_EXPERIMENTS_CATALOG = 'Base.SC2Data/GameData/SpireStukovExperiments/'

# SC2 keeps the first row of a catalog ID in a single mod. Fold corrections
# into those rows before archiving, leaving only new and cross-mod IDs here.
# A second CAbil in the same SC2Mod is ignored by the game. Apply the
# automatic fields at their first declaration, after normal catalog edits.
_AUTOCAST_FILE = 'ZZZZCombatAutocast.xml'
_AUTOCAST = _EXPERIMENTS_CATALOG + _AUTOCAST_FILE
_AUTOCAST_OWNERS = {
    'Base.SC2Data/GameData/' + path: links for path, links in {
        'Dehaka/AbilData.xml': (
            'AP_DH_DehakaConsume',
            'AP_DH_MammothBreath',
            'AP_DH_NydusDestroyerBeam',
            'AP_DH_DehakaNydusDestroyerTimedNoFoodBeam',
            'AP_DH_DehakaIntimidatingRoar',
        ),
        'NovaRomanceAbilData.xml': (
            'APRogueBoyfriend_MindBlast',
            'APRogueBoyfriend_VoodooShield',
        ),
        'PlayerSummons/AbilData.xml': (
            'AP_PS_ZaGaraSpawnLarva',
            'AP_PS_HyperionYamatoSpecial',
            'AP_PS_Reclamation',
            'AP_PS_SwarmQueenParasiticInvasion',
            'AP_PS_GravitonBeam',
            'AP_PS_GravitonBeamUrun',
            'AP_PS_ZeratulStun',
            'AP_PS_BioPlasmidDischarge',
            'AP_PS_RaynorSnipe',
            'AP_PS_Drag',
            'AP_PS_MindBlast',
            'AP_PS_BioStasis',
            'AP_PS_BonesTossGrenade',
            'AP_PS_OdinBarrage',
            'AP_PS_KarassPsiStorm',
            'AP_PS_VortexPurifier',
            'AP_PS_AlarakKnockback',
            'AP_PS_DestructionWaveNoOffset',
            'AP_PS_LeviathanSpawnBroodLord',
            'AP_PS_LeviathanSpawnMutalisk',
            'AP_PS_HydraliskFrenzy',
            'AP_PS_DehakaHeal',
            'AP_PS_ArtanisAstralWind',
            'AP_PS_Transfusion',
            'AP_PS_KarassPlasmaSurge',
            'AP_PS_VoodooShield',
            'AP_PS_PurifierPlanetCracker',
            'AP_PS_DehakaMirrorImage',
        ),
        'ProtossExpansion/nebula/AP_PE_NebulaAbilData.xml': (
            'AP_PE_NebulaMovingStorm',
        ),
        'SlayCombatCorrections.xml': (
            'AP_DH_DehakaConsume',
            'AP_GhostSCBWLockdown',
        ),
        'SlayRoyalTechnologies.xml': (
            'AP_RG_BulawrkCompanyArmorBuff',
            'AP_RG_BulwarkCompanyAttackSpeedBuff',
        ),
        'SlayScavengerUnitsA.xml': (
            'AP_SC_A_CineratorNitrous',
        ),
        'SpireStukovExperiments/GraftHeavyAbilData.xml': (
            'SpireExperiment_SE330mmStormCannon',
        ),
        'SpireStukovExperiments/GraftMatrixAbilData.xml': (
            'SpireExperiment_NPSwarm2',
            'SpireExperiment_SEYamato',
            'SpireExperiment_SEYamato2',
            'SpireExperiment_SEInfested250mmStrikeCannons',
            'SpireExperiment_SECorrosiveRain',
            'SpireExperiment_SEGuardianShield',
        ),
        'SpireStukovExperiments/ZCastIndicators.xml': (
            'AP_NPSwarm',
            'AP_BattlecruiserMengskYamato',
            'AP_BattlecruiserMengskYamatoTwoCharges',
            'AP_ParasiticBomb',
            'AP_RavenShredderMissile',
            'AP_SeekerMissile',
            'AP_Irradiate',
            'AP_IrradiateMedicMengsk',
            'AP_SH_Compat_ZaGaraInfestedTerrans',
        ),
        'SpireSwarmDefense.xml': (
            'SpireSummonMagMine',
        ),
        'StukovHeart/AP_SH_AbilData.xml': (
            'AP_SH_NPSwarm',
            'AP_SH_NeuralParasite',
            'AP_SH_SpawnLarva',
            'AP_SH_InfestedYamato',
            'AP_SH_Yamato',
            'AP_SH_YamatoScattershot',
            'AP_SH_MZAleksanderYamatoCannon',
            'AP_SH_330mmBarrageCannons',
            'AP_SH_EMP',
            'AP_SH_DOMEMP',
            'AP_SH_Infect',
            'AP_SH_InfestedDominance',
            'AP_SH_AssimilationStrike',
            'AP_SH_DevastatingShot',
            'AP_SH_DefensiveTransfusion',
            'AP_SH_BioGrowth',
            'AP_SH_Restock',
            'AP_SH_Mitosis',
            'AP_SH_InfestedMarines',
            'AP_SH_InfestedCiviliansAdrian',
            'AP_SH_InfestedMarauder',
            'AP_SH_Bolster',
            'AP_SH_BioGrowthTargeted',
            'AP_SH_ZHybridPlasmaBlast',
            'AP_SH_ConcussiveRocket',
            'AP_SH_InjectParasite',
            'AP_SH_GravitonPrison',
            'AP_SH_ZHybridGravitonPrison',
            'AP_SH_QueenMPSpawnBroodlings',
            'AP_SH_SwarmQueenParasiticInvasion',
            'AP_SH_Contaminate',
            'AP_SH_MZAleksanderInfestedMissilePods',
            'AP_SH_FungalGrowth',
            'AP_SH_FungalGrowthBiomass',
            'AP_SH_VoidThrasherLightningAoE',
            'AP_SH_VoidThrasherLightningAoEExtra',
            'AP_SH_RavagerCorrosiveBile',
            'AP_SH_SeekerMissileSIRaven',
            'AP_SH_InfestedTerrans',
            'AP_SH_LocustLaunch',
            'AP_SH_Stimpack',
            'AP_SH_HydraliskFrenzy',
            'AP_SH_ZHybridPsionicShockwave',
            'AP_SH_ZHybridPsychicClones',
            'AP_SH_HybridFAoEStun',
            'AP_SH_LeviathanSpawnMutalisk',
            'AP_SH_MassFrenzy',
            'AP_SH_DOMGhostPersonalDefensiveMatrix',
            'AP_SH_CloudDispersal',
            'AP_SH_SummonReinforcements',
            'AP_SH_KaiserWormScourgeMissile',
            'AP_SH_RapidGestation',
        ),
    }.items()
}


def _autocast_catalog(data, name):
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_pis=True, insert_comments=True)))
    if name == _AUTOCAST:
        merged = {key for keys in _AUTOCAST_OWNERS.values() for key in keys}
        for entry in list(root):
            if entry.get("id") in merged or entry.tag == ET.Comment:
                root.remove(entry)
    else:
        spec = ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData' / _AUTOCAST_FILE)
        by_id = {entry.get('id'): entry for entry in spec.getroot() if entry.tag.startswith('CAbil')}
        for key in _AUTOCAST_OWNERS[name]:
            patch = by_id[key]
            ability = root.find(f"{patch.tag}[@id='{key}']")
            if ability is None:
                raise ValueError(f'Missing autocast target {key} in {name}')
            for node in patch:
                for old in ability.findall(node.tag):
                    if old.get('index', '0') == node.get('index', '0'):
                        ability.remove(old)
                ability.append(node)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


_FIELD_FIXES = _EXPERIMENTS_CATALOG + 'ZStukovFieldFixes.xml'
_FIELD_OWNERS = {
    'Base.SC2Data/GameData/' + file + '.xml': ids for file, ids in {
        'APRogueData': (
            'AP_Overlord', 'Overlord', 'AP_SupplyDepot', 'AP_SupplyDepotLowered',
            'AP_SIInfestedMarine', 'AP_SIInfestedMarineBurrowed',
            'AP_SIInfestedTrooper', 'AP_SIInfestedTrooperBurrowed',
            'AP_SIVolatileInfested', 'AP_SIVolatileInfestedBurrowed',
            'AP_InfestorTerran', 'AP_InfestorTerranBurrowed',
        ),
        'SlayRoyalUnitsB': (
            'AP_RG_HellionMengskTarBomb',
            'AP_RG_ReaperMengskKD8Charge',
        ),
        'Dehaka/AbilData': ('AP_DH_DehakaGuardianMineCharge',),
        'HTXLHybridMercAbilData': ('APRogueHybrid_HydraliskBlinkMultipleG',),
        'UnitData': ('SupplyDepot',),
        'ProductRequirementData': (
            'AP_SH_V6_Production_AP_SH_ProductBarracksTrain_Train1',
            'AP_SH_V6_Production_AP_SH_InfestedStarportTrain_Train4',
            'AP_SH_V6_Production_AP_SH_ProductLegacyStarportTrain_Train4',
        ),
        'ButtonData': ('OdinBarrage',),
        'PlayerSummons/ButtonData': ('AP_PS_StukovInfestedTerrans',),
        'PlayerSummons/AbilData': (
            'AP_PS_StukovInfestedTerrans',
            'AP_PS_HyperionYamatoSpecial',
            'AP_PS_Transfusion',
        ),
        'StukovHeart/AP_SH_ButtonData': ('AP_SH_StukovInfestedTerrans', 'AP_SH_Overlord'),
        'SlayStukovHeartRuntime': ('APRogueSHHeroStukovInfestedTerrans',),
        'StukovHeart/AP_SH_RequirementData': ('AP_SH_HaveMicroFiltering', 'AP_SH_HaveAutomatedRefinery',
                                              'AP_SH_DontHaveCommandCenter'),
        'StukovHeart/AP_SH_ActorData': ('AP_SH_AutomatedRefinery',),
        'StukovHeart/AP_SH_UnitData': (
            'AP_SH_AutomatedRefinery',
            'AP_SH_Overlord', 'AP_SH_SupplyDepotLowered', 'AP_SH_QueenMP',
            'AP_SH_EnthralledMutalisk',
            'AP_SH_InfestedHERC',
            'AP_SH_MiniMutalisk',
            'AP_SH_TheUndying',
            'AP_SH_InfestedMarineStukov',
            'AP_SH_StukovCivilian',
            'AP_SH_InfestedExploderBurrowed',
            'AP_SH_InfestedCivilianBurrowed',
            'AP_SH_InfestedTerranCampaignBurrowed',
            'AP_SH_StukovInfestedTerran',
        ),
        'StukovHeart/AP_SH_AbilData': (
            'AP_SH_ZHybridPlasmaBlast', 'AP_SH_HybridDominatorVoidPlasmaBlast',
            'AP_SH_Transfusion', 'AP_SH_DropPodsNuke',
            'AP_SH_Snipe', 'AP_SH_DOMSnipe',
            'AP_SH_BiomassHarvestInfestor',
            'AP_SH_StukovInfestedTerrans',
            'AP_SH_DeployRevitalizer',
            'AP_SH_IrradiateInfestedRaven',
            'AP_SH_SeekerMissileSIRaven',
            'AP_SH_VoidThrasherLightningAoE',
            'AP_SH_VoidThrasherLightningAoEExtra',
            'AP_SH_MZAleksanderInfestedMissilePods',
        ),
    }.items()
}


def _field_catalog(data, name):
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_pis=True)))
    if name == _FIELD_FIXES:
        owned = {uid for ids in _FIELD_OWNERS.values() for uid in ids}
        for row in list(root):
            if row.get('id') in owned:
                root.remove(row)
    else:
        patch = ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/ZStukovFieldFixes.xml')
        if name == _ROGUE_CATALOG:
            # The normal Queen uses (2, 3) for Ensnare.
            for blink in root.findall("CUnit[@id='AP_SIQueen']/CardLayouts/LayoutButtons[@AbilCmd='APRogueBlink,Execute']"):
                blink.set('Row', '1')
        updates = {(e.tag, e.get('id')): e for e in patch.getroot()}
        targets = {e.get('id'): e for e in root if (e.tag, e.get('id')) in updates}
        for uid in _FIELD_OWNERS[name]:
            if uid not in targets:
                raise ValueError(f'Missing field update or target {uid} in {name}')
            target = targets[uid]
            update = updates[target.tag, uid]
            for item in update:
                if item.tag == 'CardLayouts':
                    card = target.find(f"CardLayouts[@index='{item.get('index')}']")
                    if card is None:
                        raise ValueError(f'Missing card for {uid}')
                    card.extend(item)
                    continue
                if item.tag == 'FlagArray':
                    for old in target.findall(f"FlagArray[@index='{item.get('index')}']"):
                        target.remove(old)
                elif item.tag == 'NodeArray':
                    for old in target.findall(f"NodeArray[@index='{item.get('index')}']"):
                        target.remove(old)
                elif item.tag in ('Hotkey', 'HotkeyAlias', 'CursorEffect', 'TooltipTimeOverrideAbilCmd'):
                    for old in target.findall(item.tag):
                        target.remove(old)
                if not any(old.attrib == item.attrib for old in target.findall(item.tag)):
                    target.append(item)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


_SH_ACTORS = 'Base.SC2Data/GameData/StukovHeart/AP_SH_ActorData.xml'
_SHARED_CHASSIS = _EXPERIMENTS_CATALOG + 'ZSharedChassis.xml'
_SHARED_MEMBERS = {'Base.SC2Data/GameData/' + name + '.xml' for name in (
    'SlayBugfixes', 'SlayMengsk', 'SlayScavengerTech', 'SlayRoyalUnitsA', 'SlayRoyalUnitsB',
    'SlayRoyalExpansion', 'StukovHeart/AP_SH_UnitData', 'StukovHeart/AP_SH_ActorData',
    'SpireStukovExperiments/RosterData', 'SpireStukovExperiments/GraftMatrixUnitData',
    'SpireStukovExperiments/GraftMatrixActorData',
)}
_SHARED_UPGRADES = {'AP_ResourceEfficiencyGhost', 'AP_MultiTaskMAFServosHellion',
                    *(f'AP_TerranInfantryArmorsLevel{i}' for i in range(1, 4))}


_BIOMASS_VALIDATORS = 'Base.SC2Data/GameData/StukovHeart/AP_SH_ValidatorData.xml'
_BIOMASS_GROUPS = {'AP_SH_IsInfestedTimedInfantry': 'SpireHordeEligible',
                   'AP_SH_IsInfestedInfantry': 'SpireFoodEligible'}


def _biomass_catalog(data):
    # SC2 resolves these combine arrays in their original catalog.
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    for group, marker in _BIOMASS_GROUPS.items():
        node = root.find(f"CValidatorCombine[@id='{group}']")
        if node is None:
            raise ValueError('Missing biomass validator ' + group)
        if node.find(f"CombineArray[@value='{marker}']") is None:
            ET.SubElement(node, 'CombineArray', value=marker)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _shared_chassis_catalog(data, name):
    """Fold same-mod array edits into their owners before SC2 resolves catalog indices."""
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    if name == _SHARED_CHASSIS:
        for node in list(root):
            if node.tag in ('CUnit', 'CActorUnit') or node.get('id') in _SHARED_UPGRADES:
                root.remove(node)
    else:
        patch = ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/ZSharedChassis.xml')
        index = {(node.tag, node.get('id')): node for node in root}
        if name == _SH_ACTORS:
            # ElementTree drops token declarations during the chassis merge.
            # Bind imported cursor/range events to their own ability explicitly.
            for actor in root.findall("*[@abil]"):
                for event in actor.findall('On'):
                    terms = event.get('Terms', '')
                    if '##abil##' in terms:
                        event.set('Terms', terms.replace('##abil##', actor.attrib['abil']))
            # Older merged Heart catalogs retained unqualified model arguments
            # and host operations inside Send strings. Keep per-building scales.
            for event in root.iter('On'):
                send = event.get('Send', '')
                if send.startswith('Create AP_SH_StukovBuildingCrawlerLegs SI'):
                    event.set('Send', send.replace(' SI', ' AP_SH_SI', 1))
                elif send == 'HostSiteOpsSet ::Host SOpAttachLegs':
                    event.set('Send', 'HostSiteOpsSet ::Host AP_SH_SOpAttachLegs')
            # Grafts swap the world model on this actor. Keep acknowledgements and
            # the portrait on its actual owner for both flight modes.
            fixes = ET.parse(Path(__file__).with_name('SlayCombatCorrections.xml'))
            for uid in ('AP_SH_InfestedLiberator', 'AP_SH_InfestedLiberatorAG'):
                actor = index['CActorUnit', uid]
                actor.set('parent', 'GenericUnitStandard')
                # Keep combat, morph and biomass events. Do not inherit the old
                # portrait handler or actor startup overrides on the clean owner.
                for node in list(actor):
                    if node.tag == 'On':
                        if node.get('Terms') != 'UnitPortrait.*.Configure':
                            continue
                    elif node.tag not in ('Aliases', 'Macros', 'HostSiteOps', 'ModelFlags', 'SoundArray'):
                        continue
                    actor.remove(node)
                # Play the transition on the selected graft itself. The old world-only
                # replacement left no owner for the wireframe while morphing.
                start = 'AbilMorph.*.Start; MorphFrom ' + uid
                destroy = actor.find(f"On[@Terms='{start}'][@Send='Destroy']")
                destroy.set('Terms', 'AbilMorph.*.Finish; MorphFrom ' + uid)
                anim = 'Work,End' if uid.endswith('AG') else 'Work,Start'
                ET.SubElement(actor, 'On', Terms=start, Send='AnimPlay Transition ' + anim)
                ET.SubElement(actor, 'On', Terms='AbilMorph.*.Cancel; MorphFrom ' + uid, Send='AnimClear Transition')
                transition = 'AP_SH_SILiberator' + ('AG' if uid.endswith('AG') else '') + 'MorphModel'
                extra = index['CActorModel', transition]
                for event in list(extra.findall('On')):
                    if event.get('Send') == 'Create' and event.get('Terms', '').startswith('AbilMorph.*.Start; MorphTo '):
                        extra.remove(event)
                for part in fixes.find(f"CActorUnit[@id='{uid}']"):
                    if part.tag not in ('PortraitModel', 'SoundArray', 'GroupSoundArray', 'LifeArmorIcon', 'Model'):
                        continue
                    for old in list(actor.findall(part.tag)):
                        if old.get('index') == part.get('index'):
                            actor.remove(old)
                    actor.append(part)
        expansion = name.endswith('/SlayRoyalExpansion.xml')
        for update in patch.getroot():
            target = index.get((update.tag, update.get('id')))
            if target is None:
                continue
            for part in update:
                if part.tag == 'WeaponArray':
                    target.find('WeaponArray').set('Turret', part.attrib['Turret'])
                elif part.tag != 'CardLayouts':
                    if not expansion:
                        target.append(part)
                elif not name.endswith(('SlayRoyalUnitsA.xml', 'SlayRoyalUnitsB.xml')):
                    # Grafted ships have a separate biomass command page.
                    cards = target.findall('CardLayouts')
                    card = cards[int(part.get('index', '0'))]
                    for button in part.findall('LayoutButtons'):
                        buttons = card.findall('LayoutButtons')
                        if expansion:
                            button.set('index', str(max(int(b.attrib['index']) for b in buttons) + 1))
                        elif 'index' in button.attrib:
                            old = buttons[int(button.attrib.pop('index'))]
                            if old.get('Face') != button.get('Face').removeprefix('AP_'):
                                raise ValueError('Unexpected Viking button on ' + target.attrib['id'])
                            card.insert(list(card).index(old), button)
                            card.remove(old)
                            continue
                        card.append(button)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


_ROYAL_EXPANSION = 'Base.SC2Data/GameData/SlayRoyalExpansion.xml'
_ROYAL_RELICS = 'Base.SC2Data/GameData/SlayRelicUnits.xml'
_ROYAL_UNITS = {'Base.SC2Data/GameData/SlayRoyalUnitsA.xml', 'Base.SC2Data/GameData/SlayRoyalUnitsB.xml'}
_ROYAL_TRANSPORT = 'Base.SC2Data/GameData/SlayRoyalTransport.xml'
_ROYAL_CARDS = _ROYAL_UNITS | {_ROGUE_CATALOG, _ROYAL_RELICS, _ROYAL_EXPANSION, _ROYAL_TRANSPORT}
_AIRLIFT_OVERRIDES = {
    ('CEffectApplyBehavior', 'AP_RG_MedivacMengskLoadAB'),
    ('CEffectSet', 'AP_RG_MedivacMengskLoadSet'),
    ('CEffectSet', 'AP_RG_MedivacMengskUnloadSet'),
    ('CUnit', 'AP_RG_MedivacMengsk'),
    ('CActorUnit', 'AP_RG_MedivacMengsk'),
}


_LIFTABLE_STRUCTURES = {
    f'AP_{base}{suffix}'
    for base in ('CommandCenter', 'OrbitalCommand', 'PlanetaryFortress', 'Barracks',
                 'Factory', 'Starport', 'BarracksMengsk', 'FactoryMengsk', 'StarportMengsk')
    for suffix in ('', 'Flying')
}


def _royal_command_cards(data, name, source):
    """Keep one command card source per chassis, including the two relic commands."""
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    if name == _ROYAL_TRANSPORT:
        for node in list(root):
            if (node.tag, node.get('id')) in _AIRLIFT_OVERRIDES:
                root.remove(node)
    elif name == _ROYAL_EXPANSION:
        for unit in root.findall('CUnit'):
            if unit.get('id', '').startswith('AP_') and unit.find('CardLayouts') is not None:
                root.remove(unit)
    else:
        src = Path(__file__).with_name('slay_royal_guard') / 'expansion' / _ROYAL_EXPANSION
        cards = ET.fromstring(_shared_chassis_catalog(src.read_bytes(), _ROYAL_EXPANSION))
        overrides = {u.get('id'): u for u in cards.findall('CUnit') if u.find('CardLayouts') is not None}
        # The first record also needs the later relic file's abilities, including
        # the move command for transporting a deployed Shock Division tank.
        relics = {}
        if name == _ROGUE_CATALOG:
            relics = {u.get('id'): u for u in ET.parse(source / _ROYAL_RELICS).findall('CUnit')}
        for unit in root.findall('CUnit'):
            link = unit.get('id')
            if name in (_ROGUE_CATALOG, _ROYAL_RELICS) and link in _LIFTABLE_STRUCTURES:
                # Neither unit-only relic applies to structures. Leave both morph
                # forms' abilities and the native Lift/Land button to their owner.
                for ability in unit.findall('AbilArray'):
                    if ability.get('Link') in ('APRogueBlink', 'APRogueRelicIceStim'):
                        unit.remove(ability)
                for card in unit.findall('CardLayouts'):
                    for button in card.findall('LayoutButtons'):
                        if button.get('AbilCmd', '').partition(',')[0] in ('APRogueBlink', 'APRogueRelicIceStim'):
                            card.remove(button)
                    if not len(card) and card.attrib == {'index': '0'}:
                        unit.remove(card)
                if not len(unit) and unit.attrib == {'id': link}:
                    root.remove(unit)
                    continue
            overlay = overrides.get(link)
            if overlay is None:
                continue
            if name == _ROYAL_RELICS and link not in (
                    'AP_GhostMengskResourceEfficiency', 'AP_SiegeTankMengskSiegedTransportable'):
                root.remove(unit)
                continue
            for card in unit.findall('CardLayouts'):
                unit.remove(card)
            if link in relics:
                owned = {a.get('Link') for a in unit.findall('AbilArray')}
                unit.extend(a for a in relics[link].findall('AbilArray') if a.get('Link') not in owned)
            unit.extend(overlay)
        if name.endswith('/SlayRoyalUnitsB.xml'):
            transport = ET.parse(source / _ROYAL_TRANSPORT)
            for tag, link in sorted(_AIRLIFT_OVERRIDES):
                query = f"{tag}[@id='{link}']"
                target, patch = root.find(query), transport.find(query)
                if target is None or patch is None:
                    raise ValueError('Missing Royal Guard airlift data: ' + link)
                for entry in patch:
                    if entry.tag == 'ValidatorArray':
                        target.find("ValidatorArray[@index='0']").set('value', entry.attrib['value'])
                    else:
                        target.append(entry)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


_LAB_UNIT_OVERLAYS = {
    'Base.SC2Data/GameData/SlayRelicUnits.xml': {'AP_SIBarracks', 'AP_SIFactory', 'AP_SIStarport'},
    'Base.SC2Data/GameData/StukovHeart/AP_SH_UnitData.xml': {
        'AP_SH_SIBarracks', 'AP_SH_InfestedGoliath', 'AP_SH_SIFactory', 'AP_SH_SIStarport',
        'AP_SH_SICivilianStructure', 'AP_SH_SIArmory', 'AP_SH_SIEngineeringBay',
        'AP_SH_SICommandCenter', 'AP_SH_SupplyDepot',
    },
    'Base.SC2Data/GameData/PlayerSummons/UnitData.xml': {'AP_InfestedStukov'},
}
# SC2 subtracts the consumed Drone's current value from the target cost.
# Carry the same delta through the entire morph chain (as AP_K5TwoDrones does).
_DRONE_BUILDINGS = (
    'Hatchery', 'Lair', 'Hive', 'Extractor', 'ExtractorRich', 'AutomatedExtractor',
    'AutomatedExtractorRich', 'SpawningPool', 'EvolutionChamber', 'NydusNetwork',
    'SporeCrawler', 'SporeCrawlerUprooted', 'SporeCrawlerRootableAnywhere',
    'SpineCrawler', 'SpineCrawlerUprooted', 'SpineCrawlerRootableAnywhere',
    'BileLauncher', 'RoachWarren', 'BanelingNest', 'HydraliskDen', 'LurkerDen',
    'InfestationPit', 'Spire', 'GreaterSpire', 'UltraliskCavern', 'ZergMercenaryCompound',
)


def _balance_drone_morphs(root):
    from xml.etree import ElementTree as ET
    for tier in root.findall('CUpgrade'):
        if not tier.get('id', '').startswith('APRogueStukovCostTier'):
            continue
        refs = {e.get('Reference'): e for e in tier.findall('EffectArray')}
        delta = refs.get('Unit,AP_Drone,CostResource[Minerals]')
        if delta is None:
            continue
        for building in _DRONE_BUILDINGS:
            ref = f'Unit,AP_{building},CostResource[Minerals]'
            if ref not in refs:
                ET.SubElement(tier, 'EffectArray', dict(delta.attrib, Reference=ref))


_SCV_FACE_CATALOG = 'Base.SC2Data/GameData/SlayStukov.xml'
_SH_PRODUCTION_BUTTONS = 'Base.SC2Data/GameData/StukovHeart/AP_SH_ButtonData.xml'
_SH_MARINE_REQUIREMENTS = 'Base.SC2Data/GameData/StukovHeart/AP_SH_RequirementData.xml'
_SI_MARINE_REQUIREMENTS = 'Base.SC2Data/GameData/RequirementData.xml'
_MARINE_GATES = {
    _SH_MARINE_REQUIREMENTS: 'AP_SH_HavePlaguebringerStrain',
    _SI_MARINE_REQUIREMENTS: 'AP_HaveSIPlaguedMunitions',
}
_LAB_WORKER_ABIL = 'Base.SC2Data/GameData/StukovHeart/AP_SH_AbilData.xml'


def _experiment_catalog_order(members):
    # Production faces inherit icons from these catalogs. SC2 skips children
    # whose parents have not been loaded yet, even if the parent loads later.
    return sorted((m for m in members if m.startswith(_EXPERIMENTS_CATALOG)),
                  key=lambda m: (not m.endswith(('ButtonData.xml', 'GraftRecoveredAbilData.xml')), m))


def _merge_experiment_strings(data, extra):
    # Replace native keys in place of shipping competing definitions to SC2.
    extra = extra.removeprefix(b'\xef\xbb\xbf')
    keys = {line.partition(b'=')[0] for line in extra.splitlines() if b'=' in line}
    bom = b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b''
    base = [line for line in data[len(bom):].splitlines()
            if line.partition(b'=')[0] not in keys]
    return bom + b'\n'.join(base) + b'\n' + extra


_STUKOV_NEST_CATALOGS = {
    _ROGUE_CATALOG, _ROYAL_RELICS,
    'Base.SC2Data/GameData/StukovHeart/AP_SH_UnitData.xml',
    'Base.SC2Data/GameData/ProductRequirementData.xml',
}


_K5_FORMS = ('AP_K5Kerrigan', 'AP_K5KerriganBurrowed', 'AP_K5KerriganPsiStrike')
_K5_RELICS = ('APRogueBlink', 'APRogueRelicIceStim')


def _k5_relic_overlay(doc, hero):
    # Leave the gated buttons in Triggers. Player now owns all ability
    # slots, so neither the load order nor a late overlay can change them.
    unit = doc.find(f"CUnit[@id='{hero}']")
    if unit is None:
        raise ValueError(f'Missing Kerrigan overlay: {hero}')
    for ability in unit.findall('AbilArray'):
        if ability.get('Link') in (*_K5_RELICS, 'move', 'stop'):
            unit.remove(ability)
    return unit


def _stukov_nest_catalog(data, name):
    if name==_ROGUE_CATALOG:
        from xml.etree import ElementTree as ET
        doc=ET.fromstring(data)
        for hero in _K5_FORMS:
            unit = _k5_relic_overlay(doc, hero)
            for btn in unit.findall("CardLayouts/LayoutButtons[@AbilCmd='APRogueBlink,Execute']"):
                btn.set('Column','3')
        data=ET.tostring(doc,encoding='utf-8',xml_declaration=True)
    from xml.etree import ElementTree as ET

    if b'InfestedBuildSCV,Build22' not in data and not name.endswith('ProductRequirementData.xml'):
        return data
    tree = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    for card in tree.iter('CardLayouts'):
        for button in card.findall('LayoutButtons'):
            if button.get('AbilCmd') == 'AP_SH_InfestedBuildSCV,Build22':
                card.remove(button)
    if name.endswith('ProductRequirementData.xml'):
        if tree.find("*[@id='SpireNestRecruitment']") is None:
            gate = ET.SubElement(tree, 'CRequirementOr', id='SpireNestRecruitment')
            ET.SubElement(gate, 'OperandArray', index='0', value='AP_SH_CountExistingZergContracts')
            ET.SubElement(gate, 'OperandArray', index='1', value='SpireOwnedMercenaryNests')
        for node in tree.findall('CRequirementAnd'):
            if node.get('id', '').endswith(('MercTabVisible', 'MercTabUsable')) or node.get('id') == 'AP_SH_InfestedEliteVisible':
                for operand in node.findall("OperandArray[@value='AP_SH_CountExistingZergContracts']"):
                    operand.set('value', 'SpireNestRecruitment')
    return ET.tostring(tree, encoding='utf-8', xml_declaration=True)


def _training_kerrigan(data):
    from xml.etree import ElementTree as ET
    cards=ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/Scripts/HeroTrainingCards.xml')
    shared = set()
    for link in _K5_FORMS:
        start=data.index(f'<CUnit id="{link}">'.encode())
        end=data.index(b'</CUnit>',start)+8
        unit=ET.fromstring(data[start:end])
        main=unit.find('CardLayouts')
        original=main.findall('LayoutButtons')
        for edit in cards.findall(f"CUnit[@id='{link}']"):
            for item in edit:
                if item.tag=='CardLayouts' and item.get('index')=='0':
                    for btn in item:
                        idx=btn.get('index')
                        if idx is None:main.append(btn)
                        elif int(idx)<len(original):
                            original[int(idx)].attrib.update({k:v for k,v in btn.attrib.items() if k!='index'})
                else:unit.append(item)
        # Morph-linked forms share 32 distinct ability IDs. Testing just
        # one form misses the extra unburrow and return-from-strike links.
        abilities = unit.findall('AbilArray')
        for ability in abilities:
            unit.remove(ability)
        links = [a.get('Link') for a in abilities]
        links.extend(_K5_RELICS)
        if link == 'AP_K5KerriganBurrowed':
            links.extend(('move', 'stop'))
        shared.update(links)
        if not all(links) or len(set(links)) != len(links) or len(shared) > 32:
            raise ValueError(f'Invalid Kerrigan ability layout: {link}')
        for i, ability in enumerate(links):
            ET.SubElement(unit, 'AbilArray', index=str(i), Link=ability)
        data=data[:start]+ET.tostring(unit,encoding='utf8',xml_declaration=False)+data[end:]
    return data


def _stukov_lab_units(data, name):
    from xml.etree import ElementTree as ET

    tree = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    patch = ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml')
    # Installed trigger mods can still contain the retired passive on both hero cards.
    for card in tree.findall('CUnit/CardLayouts'):
        for button in card.findall("LayoutButtons[@Face='AP_SH_K5ImprovedOverlords']"):
            card.remove(button)
    for unit_id in sorted(_LAB_UNIT_OVERLAYS[name]):
        unit = tree.find(f"CUnit[@id='{unit_id}']")
        update = patch.find(f"CUnit[@id='{unit_id}']")
        if unit is None or update is None:
            raise ValueError(f'Missing lab unit edit for {unit_id}')
        for item in update:
            if item.tag not in {'AbilArray', 'WeaponArray'}:
                continue
            index = item.get('index')
            if unit.find(f"{item.tag}[@index='{index}']") is not None:
                raise ValueError(f'Lab {item.tag} slot is already used: {unit_id}[{index}]')
            unit.append(item)
        for behavior in update.findall('BehaviorArray'):
            link = behavior.get('Link')
            if unit.find(f"BehaviorArray[@Link='{link}']") is None:
                unit.append(behavior)
        for card_update in update.findall('CardLayouts'):
            index = card_update.get('index')
            card = unit.find(f"CardLayouts[@index='{index}']")
            if card is None:
                raise ValueError(f'Missing lab command card {unit_id}[{index}]')
            for button_update in card_update.findall('LayoutButtons'):
                index = button_update.get('index')
                button = card.find(f"LayoutButtons[@index='{index}']")
                if button is None:
                    card.append(button_update)
                else:
                    button.attrib.update(button_update.attrib)
        if unit_id=='AP_InfestedStukov':
            # The old summon is issued by the support panel, never by the hero.
            # Reuse its dormant slot to stay below the engine's 32-ability limit.
            unit.remove(unit.find("AbilArray[@Link='AP_SH_MZSummonAleksander']"))
            training=ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/Scripts/HeroTrainingCards.xml')
            for edit in training.findall("CUnit[@id='AP_InfestedStukov']"):
                for item in edit:
                    if item.tag=='AbilArray':
                        unit.append(item)
                    elif item.get('index')=='0':
                        main=unit.find("CardLayouts[@index='0']")
                        for btn in item:
                            idx=btn.get('index')
                            if idx is None:main.append(btn)
                            else:main.find(f"LayoutButtons[@index='{idx}']").attrib.update(btn.attrib)
                    else:unit.append(item)
    if name==_ROYAL_RELICS:
        for hero in _K5_FORMS:
            unit = _k5_relic_overlay(tree, hero)
            unit.find("CardLayouts/LayoutButtons[@Face='APRogueRelicIceStim']").set("Requirements","HTLegacyStim")


    return ET.tostring(tree, encoding='utf-8', xml_declaration=True)


def _stukov_train_button(entry):
    return entry.tag == 'CButton' and entry.get('id', '').startswith('AP_SH_') and entry.find('TooltipTimeOverrideAbilCmd') is not None


def _stukov_train_tooltips(data):
    from xml.etree import ElementTree as ET

    tree = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    for entry in ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml').getroot():
        if not _stukov_train_button(entry):
            continue
        face = entry.get('id')
        original = tree.find(f"CButton[@id='{face}']")
        if original is None:
            raise ValueError(f'Missing production button: {face}')
        for item in entry:
            selector = item.tag
            if 'index' in item.attrib:
                selector += f"[@index='{item.get('index')}']"
            old = original.find(selector)
            if old is not None:
                original.remove(old)
            original.append(item)
    return ET.tostring(tree, encoding='utf-8', xml_declaration=True)


def _stukov_marine_gate(data, member):
    # The engine can keep the old Show/Use nodes when this is left to a
    # second CRequirement entry. Bind both paths in the owning catalog.
    from xml.etree import ElementTree as ET

    tree = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    path = f"CRequirement[@id='{_MARINE_GATES[member]}']"
    original = tree.find(path)
    patch = ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml').find(path)
    if original is None or patch is None:
        raise ValueError(f'Missing Stukov marine requirement: {path}')
    for node in original.findall('NodeArray'):
        original.remove(node)
    original.extend(patch.findall('NodeArray'))
    return ET.tostring(tree, encoding='utf-8', xml_declaration=True)


def _stukov_marine_stock(data, ability_id):
    # The editable component and the late experiment catalog may define the
    # same train command. Patch the original charge without touching its
    # requirements, egg, effect, costs or autocast flags.
    from xml.etree import ElementTree as ET

    path = f"CAbilTrain[@id='{ability_id}']/InfoArray[@index='Train1']/Charge"
    patch = ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml').find(path)
    tree = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    stock = tree.find(path)
    if stock is None or patch is None:
        raise ValueError(f'Missing Stukov marine stock definition: {ability_id}')
    for field in patch:
        current = stock.find(field.tag)
        if current is None:
            stock.append(field)
        else:
            current.attrib.update(field.attrib)
    return ET.tostring(tree, encoding='utf-8', xml_declaration=True)


def _stukov_worker_cost(data):
    from xml.etree import ElementTree as ET

    tree = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    # The command center pays for the egg. Hatching must not pay for it again.
    morph = tree.find("CAbilTrain[@id='AP_SIMorphtoInfestedSCV']/InfoArray[@index='Train1']")
    mineral = morph.find("Resource[@index='Minerals']")
    if mineral is not None and mineral.get('value') == '50':
        morph.remove(mineral)
    train = tree.find("CAbilTrain[@id='AP_SICommandCenterTrain']/InfoArray[@index='Train1']")
    # A requirement on LayoutButtons suppresses the native resource and supply rows.
    train.find('Button').set('Requirements', 'SpireInfestedWorkerTrain')
    train.find('Button').set('State', 'Available')
    if train.find("Display[@index='Minerals']") is None:
        ET.SubElement(train, 'Display', index='Minerals', value='1')
    return ET.tostring(tree, encoding='utf-8', xml_declaration=True)


def _stukov_lab_build(data):
    from xml.etree import ElementTree as ET

    tree = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    patch = ET.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/LabProduction.xml')
    # Keep the infested command center's stock, paid cocoon and rally.
    # The egg must hatch the same unit as AP_LarvaTrain,Train3.
    overlord = tree.find("CAbilTrain[@id='AP_SH_MorphtoInfestedUnit']/InfoArray[@index='Train2']/Unit")
    if overlord is None or overlord.get('value') not in ('AP_SH_Overlord', 'AP_Overlord'):
        raise ValueError('Unexpected Stukov Overlord morph slot')
    overlord.set('value', 'AP_Overlord')
    # Keep the train command and card on the same face. The emerging
    # cocoon retains its own button and supplies the morph duration.
    for train, slot, face in (
        ('AP_SH_InfestedBarracksTrain', 'Train1', 'SpireExperiment_TrainInfestedMarine'),
        ('AP_SH_InfestedFactoryTrain', 'Train4', 'SpireExperiment_TrainAberration'),
    ):
        button = tree.find(f"CAbilTrain[@id='{train}']/InfoArray[@index='{slot}']/Button")
        if button is None:
            raise ValueError(f'Missing Stukov training command: {train},{slot}')
        button.set('DefaultButtonFace', face)
    ability = "CAbilBuild[@id='AP_SH_InfestedBuildSCV']"
    worker = tree.find(ability)
    build = patch.find(ability + "/InfoArray[@index='Build24']")
    if worker is None or build is None or worker.find("InfoArray[@index='Build24']") is not None:
        raise ValueError('Expected a free slot for the Stukov wild compound')
    worker.append(build)
    ghost = tree.find("CAbilTrain[@id='AP_SH_SummonInfestedMercenaries']/InfoArray[@index='Train4']/Button")
    if ghost is not None:
        ghost.set("State", "Suppressed")
    depot = worker.find("InfoArray[@index='Build2']")
    depot_patch = patch.find(ability + "/InfoArray[@index='Build2']")
    if depot is None or depot_patch is None or depot.get("Unit") or depot.find("Button[@State='Suppressed']") is None:
        raise ValueError('Expected a reserved Stukov supply depot order')
    depot.attrib.update(depot_patch.attrib)
    depot.find('Button').attrib.update(depot_patch.find('Button').attrib)
    refinery = worker.find("InfoArray[@index='Build19']/Button")
    refinery_patch = patch.find(ability + "/InfoArray[@index='Build19']/Button")
    if refinery is None or refinery_patch is None:
        raise ValueError('Missing the Stukov automated refinery order')
    refinery.attrib.update(refinery_patch.attrib)
    nest = worker.find("InfoArray[@index='Build21']/Button")
    if nest is None:
        raise ValueError('Missing the Stukov scourge nest order')
    nest.set('State', 'Suppressed')
    nest.set('Requirements', 'AP_SH_ProductsDisabledRequirement')
    turret = worker.find("InfoArray[@index='Build22']/Button")
    if turret is not None:
        turret.attrib.update(State='Suppressed', Requirements='AP_SH_ProductsDisabledRequirement')
    bunker = worker.find("InfoArray[@index='Build7']/Button")
    if bunker is None:
        raise ValueError('Missing the Stukov infested bunker order')
    bunker.set('Requirements', 'SpireExperiment_BuildInfestedBunker')
    return ET.tostring(tree, encoding='utf-8', xml_declaration=True)


def _merge_larva_advanced_card(larva):
    # SC2 keeps the Player mod's original advm layout when Triggers reopens
    # AP_Larva. Extend the owning card here, leaving training rules in Triggers.
    from xml.etree import ElementTree as ET

    page = larva.find("CardLayouts[@CardId='advm']")
    if page is None:
        raise ValueError('Missing AP_Larva advanced morph card')
    patch = ET.parse(_LARVA_ADVANCED_CARDS).find("CUnit[@id='AP_Larva']/CardLayouts[@CardId='advm']")
    for button in patch.findall('LayoutButtons'):
        index = button.get('index')
        old = page.find(f"LayoutButtons[@index='{index}']")
        if old is not None and old.attrib == button.attrib:
            continue
        cell = f"LayoutButtons[@Row='{button.get('Row')}'][@Column='{button.get('Column')}']"
        if old is not None or page.find(cell) is not None:
            raise ValueError(f"AP_Larva advanced morph slot occupied: {button.get('Face')}")
        page.append(button)


def _stukov_worker_cards(data):
    from xml.etree import ElementTree as ET

    root = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    larva = root.find("CUnit[@id='AP_Larva']")
    if larva is not None:
        _merge_larva_advanced_card(larva)
    unit = root.find("CUnit[@id='AP_SISCV']")
    # Keep Zerg bases on the independent TechTreeAbilityAllow path.
    for producer in ('AP_Hatchery', 'AP_Lair', 'AP_Hive'):
        base = root.find(f"CUnit[@id='{producer}']")
        if base is not None and base.find("BehaviorArray[@Link='SpireWorkerZergProducer']") is None:
            ET.SubElement(base, 'BehaviorArray', Link='SpireWorkerZergProducer')
    for producer in ('AP_CommandCenter', 'AP_OrbitalCommand', 'AP_PlanetaryFortress'):
        base = root.find(f"CUnit[@id='{producer}']")
        if base is None:
            continue
        # The active Imperial script replaces the starting HQ in-place. Its
        # retired morph would pull every Iron Nest ability into the lift/land
        # morph graph and crowd out the native Command Center Land instance.
        for legacy in base.findall("AbilArray[@Link='APRogueIronNestMorph']"):
            base.remove(legacy)
        if base.find("AbilArray[@Link='SpireRyEscort']") is None:
            ET.SubElement(base, "AbilArray", Link="SpireRyEscort")
            ET.SubElement(base.find("CardLayouts"), "LayoutButtons", Face="SpireRyEscort",
                          Type="AbilCmd", AbilCmd="SpireRyEscort,Execute", Row="0", Column="2")
        for button in root.findall(f"CUnit[@id='{producer}']/CardLayouts/LayoutButtons[@AbilCmd='AP_SICommandCenterTrain,Train1']"):
            if button.get('Requirements') == 'APRogueStukovHave':
                del button.attrib['Requirements']
    basic = unit.find("CardLayouts[@index='1']")
    advanced = unit.find("CardLayouts[@index='2']")
    for button in list(basic.findall('LayoutButtons')):
        if button.get('AbilCmd', '').startswith('AP_SIAdvancedBuild,'):
            basic.remove(button)
    for card in (basic, advanced):
        for button in card.findall('LayoutButtons'):
            if button.get('AbilCmd') in ('AP_SH_InfestedBuildSCV,Build21', 'AP_SH_InfestedBuildSCV,Build22'):
                card.remove(button)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _trigger_overlay_members(ui):
    bundled = Path(__file__).resolve().parent
    yield 'Base.SC2Assets/AP_DH_/ExternalOrgans/TriSpine.m3', bundled / 'TriSpine.m3'
    yield 'Base.SC2Data/Scripts/APRogueDehakaModules.galaxy', bundled / 'APRogueDehakaModules.galaxy'
    for name in ("SpireKerrigan","SpireKerriganTalents","SpireKerriganSwarm"):
        yield f'Base.SC2Data/Scripts/{name}.galaxy', bundled / (name+'.galaxy')
        if name!="SpireKerrigan":
            yield f'Base.SC2Data/GameData/{name}.xml', bundled / (name+'.xml')
    yield 'Base.SC2Data/Scripts/SpireRaynor.galaxy', bundled / 'SpireRaynor.galaxy'
    yield 'Base.SC2Data/Scripts/SpireTacticalSupplies.galaxy', bundled / 'SpireTacticalSupplies.galaxy'
    yield 'Base.SC2Data/Scripts/SpireNightSupplies.galaxy', bundled / 'SpireNightSupplies.galaxy'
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
    yield 'Base.SC2Data/GameData/SevenShell.xml', bundled / 'SevenShell.xml'
    for name in ('APAdaptedCoop.galaxy', 'APRogueCoop.galaxy', 'APRogueCoopExtra.galaxy', 'APRogueEraUnchanged.galaxy', 'APRogueMengskStatecraft.galaxy',
                 'APRogueStukov.galaxy', 'APRogueNovaRomance.galaxy', 'APRogueRelicExpansion.galaxy', 'SevenShell.galaxy', 'SpireFieldRelics.galaxy'):
        yield f'Base.SC2Data/Scripts/{name}', bundled / name
    for name in ('SlayBugfixes.xml', 'SlayCoopMutators.xml', 'SlayImperial.xml', 'SlayImperialSniper.xml', 'SlayCombatCorrections.xml', 'SlayMengskStatecraft.xml'):
        yield f'Base.SC2Data/GameData/{name}', bundled / name
    for folder, name in (('expansion', 'SlayRoyalExpansion.xml'), ('units_b', 'SlayRoyalUnitsB.xml')):
        member = f'Base.SC2Data/GameData/{name}'
        yield member, bundled / 'slay_royal_guard' / folder / member
    yield 'Base.SC2Data/GameData/SpireEconomyBehaviorData.xml', bundled / 'SpireEconomyBehaviorData.xml'
    heart = bundled / 'slay_stukov_heart'
    yield 'Base.SC2Data/Scripts/APBossMutations.galaxy', bundled / 'slay_boss_mutations/integration/Base.SC2Data/Scripts/APBossMutations.galaxy'
    yield 'Base.SC2Data/Scripts/APOmenRebuild.galaxy', bundled / 'slay_boss_mutations/integration/Base.SC2Data/Scripts/APOmenRebuild.galaxy'
    yield 'Base.SC2Data/Scripts/APStukovHeartProducts.galaxy', heart / 'integration/APStukovHeartProducts.galaxy'
    native = heart / 'runtime'
    for member in (
        'Base.SC2Data/UI/Layout/APRogueSHRallyHud.SC2Layout',
        'Base.SC2Data/GameData/SlayStukovHeartRuntime.xml',
        'Base.SC2Data/Scripts/SlayStukovHeart.galaxy',
        'Base.SC2Data/Scripts/SlayStukovHeartTalents.galaxy',
    ):
        yield member, native / member
    for path in sorted((_STUKOV_EXPERIMENTS / 'Base.SC2Data/Scripts').glob('*.galaxy')):
        yield 'Base.SC2Data/Scripts/' + path.name, path
    for path in sorted((_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData').glob('*.xml')):
        yield _EXPERIMENTS_CATALOG + path.name, path
    for path in sorted((_STUKOV_EXPERIMENTS / 'Assets').rglob('*')):
        if path.is_file():
            yield 'Base.SC2Assets/' + path.relative_to(_STUKOV_EXPERIMENTS).as_posix(), path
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


_HASH_CHUNK = 256 * 1024


def _file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        block = memoryview(bytearray(min(_HASH_CHUNK, max(1, os.fstat(stream.fileno()).st_size))))
        while count := stream.readinto(block):
            digest.update(block[:count])
    return digest.digest()


def _archive_digest(lib, archive, name):
    handle = C.c_void_p()
    if not lib.SFileOpenFileEx(archive, _member_name(name), 0, C.byref(handle)):
        raise OSError('Cannot read packaged member: ' + name)
    try:
        high = C.c_uint32()
        remaining = lib.SFileGetFileSize(handle, C.byref(high)) + (high.value << 32)
        digest = hashlib.sha256()
        buffer = C.create_string_buffer(min(_HASH_CHUNK, remaining))
        view = memoryview(buffer)
        while remaining:
            count = min(remaining, len(buffer))
            actual = C.c_uint32()
            if not lib.SFileReadFile(handle, buffer, count, C.byref(actual), None) or actual.value != count:
                raise OSError('Cannot read complete packaged member: ' + name)
            digest.update(view[:count])
            remaining -= count
        return digest.digest()
    finally:
        if not lib.SFileCloseFile(handle):
            raise OSError('Cannot close packaged member: ' + name)


_SHRIKE_ASSETS = (
    'Units/Terran/ShrikeTurret/BunkerShrikeTurret_Mengsk.m3',
    'Textures/BunkerPerditionUpgradeMengsk_Diffuse.dds',
    'Textures/BunkerPerditionUpgradeMengsk_Emissive.dds',
)


def _has_shrike_assets(source):
    assets = source / 'Base.SC2Assets/Assets'
    return all((assets / name).is_file() for name in _SHRIKE_ASSETS)


def _supply_bunker_visuals(data, custom_model):
    # Keep local unit/card edits. Only synchronize the two display actors.
    bundled = Path(__file__).with_name('SlayIronNestGuard.xml').read_bytes()
    for tag, ident in ((b'CActorUnit', b'APRogueIG_BunkerDepotMengsk'),
                       (b'CActorModel', b'APRogueIG_ShrikeTurretMengsk')):
        header = b'<' + tag + b' id="' + ident + b'"'
        end = b'</' + tag + b'>'
        start = bundled.index(header)
        body = bundled[start:bundled.index(end, start)]
        if tag == b'CActorUnit':
            # Preserve local model swaps, sounds and selection UI.
            events = re.compile(rb'<On\b[^>]*(?:ShrikeTurret|BunkerBuilt)[^>]*/>')
            new_events = b'\n        '.join(events.findall(body))
            start = data.index(header)
            stop = data.index(end, start)
            body = events.sub(b'', data[start:stop])
            pos = body.index(b'>') + 1
            body = body[:pos] + b'\n        ' + new_events + body[pos:]
        elif not custom_model:
            body = body.replace(b'<Model value="APRogueIG_ShrikeTurretMengsk"', b'<Model value="AP_ShrikeTurret"')
        start = data.index(header)
        data = data[:start] + body + data[data.index(end, start):]
    return data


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



_DH_CATALOGS = {_ROGUE_CATALOG, _COMBAT_FIXES, *(
    'Base.SC2Data/GameData/Dehaka/DehakaModulesV7' + part + 'Data.xml'
    for part in ('Stat', 'Proc', 'Trait'))}


def _rogue_catalog_overrides(data):
    """Older trigger mods inherit AP_Archon without a dedicated unit actor."""
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    source = ET.parse(Path(__file__).with_name('APRogueData.xml'))
    # Replace the definitions in the active trigger mod itself. The underlying
    # campaign copy links both lines to a mission-specific cinematic portrait.
    for line in ('THorner02Orlan00012', 'THorner02Orlan00019'):
        sound = f"CSound[@id='APRogueVO_{line}']"
        for old in root.findall(sound):
            root.remove(old)
        root.append(source.find(sound))
    selector = "CActorUnit[@id='APRogueMiniArchon']"
    for actor in root.findall(selector):
        root.remove(actor)
    root.append(source.find(selector))
    # Old installs keep the old 255-stack definitions in the base trigger archive.
    for key in ('APRogueKerriganRecklessPower','APRogueKerriganRecklessSpeed'):
        path = f"CBehaviorBuff[@id='{key}']"
        for old in root.findall(path):
            root.remove(old)
        root.append(source.find(path))
    for buff in ('APRogueStretchySpines',):
        path = f"CBehaviorBuff[@id='{buff}']/Modification"
        if root.find(path) is not None and source.find(path) is not None:
            root.find(path).set('WeaponRange', source.find(path).get('WeaponRange'))
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _dehaka_combat_catalog(data, name):
    # SC2 ignores later duplicate entries in the same mod. Edit the owner.
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    if name == _ROGUE_CATALOG:
        for key in ('APRoguePrimalZerglingAttack', 'APRoguePrimalHydraliskImpact',
                    'APRoguePrimalHydraliskExplosiveImpact', 'APRoguePrimalHydraliskMeleeHit'):
            attack = root.find(f"CEffectSet[@id='{key}']")
            ET.SubElement(attack, 'EffectArray', value='SpireDHWeaponOnHit')
            if 'Hydralisk' in key:
                ET.SubElement(attack, 'EffectArray', value='SpireDHCountSpine')
    elif name.endswith('ProcData.xml'):
        ET.SubElement(root.find("CBehaviorBuff[@id='AP_DH_Proc_48_AntiHeal']/Modification"), 'VitalRegenMultiplier', index='Life', value='-0.5')
        for key in ('AP_DH_Proc_43_Reveal', 'AP_DH_Proc_44_Reveal'):
            apply = root.find(f"CEffectApplyBehavior[@id='{key}Apply']")
            if apply is not None:
                apply.set('id', key + 'Native')
                both = ET.SubElement(root, 'CEffectSet', id=key + 'Apply')
                ET.SubElement(both, 'EffectArray', value=key + 'Native')
                ET.SubElement(both, 'EffectArray', value='SpireDHDecloak')
        # Carry the hit list across delayed searches even when the previous
        # target reference is lost. Only secondary hops consult this marker.
        for idx in range(3):
            hit = root.find(f"CEffectSet[@id='AP_DH_Proc_50_ChainHit{idx}']")
            if idx:
                ET.SubElement(hit, 'ValidatorArray', value='SpireDHArcFresh')
            if idx < 2:
                hit.insert(0, ET.Element('EffectArray', value='SpireDHArcMark'))
        for key in ('AP_DH_Proc_44_RevealSearch', 'AP_DH_Proc_44_Reveal'):
            filt = root.find(f"*[@id='{key}']/SearchFilters")
            filt.set('value', filt.get('value').replace('Visible;', '-;'))
        root.find("CEffectEnumArea[@id='AP_DH_Proc_94_NthSearch']/AreaArray").set('Effect', 'SpireDHSpineSplash')
    elif name.endswith('TraitData.xml'):
        root.find("CEffectSet[@id='AP_DH_Module17_ChargeExecute']/EffectArray[@index='1']").set('value', 'SpireDHDelayedCharge')
    elif name.endswith('StatData.xml'):
        fixes = ET.parse(Path(__file__).with_name('SlayCombatCorrections.xml'))
        marker = root.find("CBehaviorBuff[@id='AP_DH_Module_23_Equipped']")
        marker.append(fixes.find("CBehaviorBuff[@id='AP_DH_Module_23_Equipped']/DamageResponse"))
    else:
        root.remove(root.find("CBehaviorBuff[@id='AP_DH_Module_23_Equipped']"))
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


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
    from slay_zerg_research import CATALOG_LIMITS, limit_catalog
    files, signature = _source_signature(source)
    manifest = target.with_suffix('.source.json')
    previous = None
    if target.is_file() and manifest.is_file():
        try:
            previous = json.loads(manifest.read_text(encoding='utf-8'))
        except (ValueError, OSError):
            logging.getLogger('Starcraft2').exception('Invalid runtime package manifest; rebuilding %s', target)
        if isinstance(previous, dict):
            # Only v4 manifests for package 3 share the native v3 member stamps.
            version = previous.get('__runtime_format')
            package = previous.get('__package')
            if (type(version) is int and version == 4 and type(package) is int and package == 3
                    and isinstance(previous.get('__hashes', {}), dict)):
                previous['__runtime_format'] = previous.pop('__package')
                previous.pop('__hashes', None)
            elif type(version) is not int or version != 3 or '__package' in previous or '__hashes' in previous:
                previous = None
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
    if source.stem.lower() == 'ap_the_reckoning':
        for key, path in _palace_members():
            members.setdefault(key, path)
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
            dialogue = {}
            if source.suffix.lower() == '.sc2map':
                import slay_campaign_dialogue
                dialogue = slay_campaign_dialogue.prepare(source, set(names) - prepared.keys(), work)
            for name in names:
                if name in prepared:
                    continue
                local_source = dialogue.get(name, members[name])
                if source.stem.lower() in _QUEST_MAPS and name in ('Triggers', 'MapScript.galaxy'):
                    adapted = work / ('Quest-' + name)
                    transform = _quest_gui if name == 'Triggers' else _quest_script
                    adapted.write_bytes(transform(local_source.read_bytes(), source.stem.lower()))
                    local_source = adapted
                if source.stem.lower() == 'ap_dark_skies' and name == 'Triggers':
                    adapted = work / 'DeathFleetTriggers'
                    adapted.write_bytes(_dark_skies_gui(local_source.read_bytes()))
                    local_source = adapted
                if ui and local_source.parent.name == 'slay_tactical_icons' and name.endswith('/' + local_source.name):
                    data = local_source.read_bytes()
                    if len(data) != 128 + 64 * 64 * 4 or data[:4] != b'DDS ' or struct.unpack_from('<II', data, 12) != (64, 64):
                        raise ValueError(f'Invalid tactical button texture: {local_source}')
                    # SC2 dialog buttons sample two vertically stacked states.
                    local_source = work / local_source.name
                    local_source.write_bytes(data[:12] + struct.pack('<I', 128) + data[16:] + data[128:])
                if rooted_tunnel_overlay and name == _ROOTED_TUNNEL_UNIT_DATA:
                    info = (source / 'DocumentInfo').read_bytes().lower()
                    void_cards = b'archipelagoplayerlotv.sc2mod' in info or b'archipelagoplayernco.sc2mod' in info
                    wol_cards = b'archipelagoplayerwol.sc2mod' in info
                    catalog = _rooted_tunnel_map_catalog(local_source, void_cards, wol_cards, source.stem.lower())
                    local_source = work / 'CrawlerUnitData.xml'
                    local_source.write_bytes(catalog)
                if source.name.lower() == 'ap_lab_rat.sc2map' and name == 'MapScript.galaxy':
                    script = _lab_rat_resources(local_source.read_bytes())
                    local_source = work / 'LabRatOpening.galaxy'
                    local_source.write_bytes(script)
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
                if source.name.lower() == 'ap_waking_the_ancient.sc2map' and name == 'MapScript.galaxy':
                    script = _waking_ancient_victory(local_source.read_bytes())
                    local_source = work / 'WakingTheAncient.galaxy'
                    local_source.write_bytes(script)
                if source.name.lower() == 'ap_the_crucible.sc2map' and name == 'MapScript.galaxy':
                    script = _crucible_holdout(local_source.read_bytes())
                    local_source = work / 'TheCrucible.galaxy'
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
                if source.stem.lower() == 'ap_steps_of_the_rite' and name == 'MapScript.galaxy':
                    credited = _rite_shrines(local_source.read_bytes())
                    local_source = work / 'Rite.galaxy'
                    local_source.write_bytes(credited)
                if source.stem.lower() == 'ap_media_blitz' and name == 'MapScript.galaxy':
                    anchored = _media_base(local_source.read_bytes())
                    local_source = work / 'MediaBase.galaxy'
                    local_source.write_bytes(anchored)
                if source.name.lower() == 'ap_brothers_in_arms.sc2map' and (name == 'MapScript.galaxy' or name in _BROTHERS_FAILURES):
                    data = _brothers_ally_defeat(local_source.read_bytes(), name)
                    local_source = work / ('Brothers-' + name.replace('/', '-'))
                    local_source.write_bytes(data)
                if source.name.lower() == 'ap_phantoms_of_the_void.sc2map' and name == 'MapScript.galaxy':
                    duel_script = _phantoms_duel_hud(local_source.read_bytes())
                    local_source = work / 'PhantomsDuelHud.galaxy'
                    local_source.write_bytes(duel_script)
                if source.name.lower() in {'ap_outbreak.sc2map', 'ap_the_spear_of_adun.sc2map', 'ap_the_dig.sc2map', 'ap_evacuation.sc2map', 'ap_purification.sc2map', 'ap_the_great_train_robbery.sc2map', 'ap_the_growing_shadow.sc2map', 'ap_echoes_of_the_future.sc2map'} and name == 'MapScript.galaxy':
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
                    if source.stem.lower() in slay_nova_campaign.HANDOFF:
                        script = slay_nova_campaign.adapt(script.replace('\r\n', '\n'), source.stem.lower())
                    script = _commander_timers(script, source.stem.lower())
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
                    from slay_trigger_messages import game_strings as announce_strings
                    locale = _TACTICAL_STRINGS[name]
                    data = announce_strings(local_source.read_bytes(), locale) + game_strings(locale)
                    data = _merge_experiment_strings(data, _kh_strings(locale) + _field_strings(locale))
                    data = _merge_experiment_strings(data, (_STUKOV_EXPERIMENTS / name).read_bytes())
                    data = data.replace("幽灵与元首鬼影伤害提高 25%。".encode(), "元首鬼影伤害提高 25%。".encode())
                    data = data.replace(b"Ghost and Emperor's Shadow damage +25%.", b"Emperor's Shadow damage +25%.")
                    local_source = work / f'{_TACTICAL_STRINGS[name]}-TacticalStrings.txt'
                    local_source.write_bytes(data)
                if ui and (name in _GROUND_BOSSES or name in _TARRASQUE_STATS):
                    data = _ground_boss(name, local_source.read_bytes())
                    local_source = work / Path(name).name
                    local_source.write_bytes(data)
                if ui and name == 'Base.SC2Data/GameData.xml':
                    data = _isolate_kerrigan_morphs(local_source.read_bytes())
                    closing = b'</Includes>'
                    if data.count(closing) != 1:
                        raise ValueError('Invalid tactical supplies GameData index')
                    local_source = work / 'TacticalGameData.xml'
                    experiments = b''.join(
                        f'    <Catalog path="{member.removeprefix("Base.SC2Data/")}"/>\n'.encode('utf-8')
                        for member in _experiment_catalog_order(members)
                    )
                    local_source.write_bytes(data.replace(closing, b'    <Catalog path="GameData/SpireTacticalSupplies.xml"/>\n    <Catalog path="GameData/SpireZergSupplies.xml"/>\n    <Catalog path="GameData/SpireProtossSupplies.xml"/>\n' + experiments + b'    <Catalog path="GameData/SpireKerriganTalents.xml"/>\n    <Catalog path="GameData/SevenShell.xml"/>\n    <Catalog path="GameData/SpireKerriganSwarm.xml"/>\n' + closing))
                if ui and name.endswith('/LocalizedData/GameHotkeys.txt'):
                    data = _battle_hotkeys(local_source.read_bytes())
                    extra = _STUKOV_EXPERIMENTS / name
                    if extra.is_file():
                        data = _merge_experiment_strings(data, extra.read_bytes())
                    local_source = work / f'{name[:4]}-GameHotkeys.txt'
                    local_source.write_bytes(data)
                if ui and name in _LAB_UNIT_OVERLAYS:
                    data = _stukov_lab_units(local_source.read_bytes(), name)
                    local_source = work / local_source.name
                    local_source.write_bytes(data)
                if ui and name == _SCV_FACE_CATALOG:
                    # Installed mods may still hide native costs under a synthetic tooltip.
                    from xml.etree import ElementTree as SCVXml
                    root = SCVXml.fromstring(local_source.read_bytes())
                    _balance_drone_morphs(root)
                    selector = "CButton[@id='AP_SISCV']"
                    face = SCVXml.parse(_STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/WorkerGraftProduction.xml').find(selector)
                    root.remove(root.find(selector))
                    root.append(face)
                    local_source = work / local_source.name
                    local_source.write_bytes(SCVXml.tostring(root, encoding='utf-8', xml_declaration=True))
                if ui and name == _SH_PRODUCTION_BUTTONS:
                    data = _stukov_train_tooltips(local_source.read_bytes())
                    local_source = work / local_source.name
                    local_source.write_bytes(data)
                if (ui and name == _SH_MARINE_REQUIREMENTS) or (name == _SI_MARINE_REQUIREMENTS and _opening_base_overlay(source)):
                    data = _stukov_marine_gate(local_source.read_bytes(), name)
                    local_source = work / local_source.name
                    local_source.write_bytes(data)
                if ui and name == _LAB_WORKER_ABIL:
                    data = _stukov_lab_build(local_source.read_bytes())
                    data = _stukov_marine_stock(data, 'AP_SH_InfestedBarracksTrain')
                    local_source = work / local_source.name
                    local_source.write_bytes(data)
                if ui and name == _EXPERIMENTS_CATALOG + 'LabProduction.xml':
                    from xml.etree import ElementTree as ET

                    catalog = ET.parse(local_source).getroot()
                    for entry in list(catalog):
                        if (entry.tag in {'CUnit', 'CAbilBuild'} or _stukov_train_button(entry) or entry.get('id') in _MARINE_GATES.values()
                                or entry.get('id') in {'AP_SH_InfestedBarracksTrain', 'AP_SIBarracksTrain'}):
                            catalog.remove(entry)
                    local_source = work / 'LabProduction.xml'
                    local_source.write_bytes(ET.tostring(catalog, encoding='utf-8', xml_declaration=True))
                if ui and name in (_ROGUE_CATALOG,_COMBAT_FIXES):
                    data = _worker_merge_catalog(local_source.read_bytes(), members[_COMBAT_FIXES].read_bytes(), name == _ROGUE_CATALOG)
                    if name == _ROGUE_CATALOG:
                        data = _rogue_catalog_overrides(data)
                    local_source = work / local_source.name
                    local_source.write_bytes(data)
                if ui and name in _DH_CATALOGS:
                    data = _dehaka_combat_catalog(local_source.read_bytes(), name)
                    local_source = work / local_source.name
                    local_source.write_bytes(data)
                if ui and name in _STUKOV_NEST_CATALOGS:
                    data = _stukov_nest_catalog(local_source.read_bytes(), name)
                    local_source = work / local_source.name
                    local_source.write_bytes(data)
                if ui and name == _SUPPLY_CATALOG:
                    data = _supply_bunker_visuals(local_source.read_bytes(), _has_shrike_assets(source))
                    data = _supply_bunker_card(data, ui / 'Imperial/SupplyBunkerCard.xml')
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
                if name == _EQUIPMENT_FILE and _opening_base_overlay(source):
                    data = _stukov_marine_stock(local_source.read_bytes(), 'AP_SIBarracksTrain')
                    data = _stukov_worker_cost(data)
                    # Smart assist resolves the finished unit type, not BuildOnAs.
                    # Expose the rich variant to worker AI without a duplicate card.
                    start = data.find(b'<CAbilBuild id="AP_TerranBuild">')
                    if start >= 0:
                        stop = data.index(b'</CAbilBuild>', start)
                        block = data[start:stop]
                        if b'Unit="AP_AutomatedRefineryRich"' not in block and b'index="Build30"' not in block:
                            data = data[:stop] + b'<InfoArray index="Build30" Unit="AP_AutomatedRefineryRich" Time="30"><Button DefaultButtonFace="AP_AutomatedRefinery" Requirements="AP_UseAutomatedRefinery"/></InfoArray>' + data[stop:]
                    local_source = work / 'PlayerAbilData.xml'
                    local_source.write_bytes(data)
                if name.lower() == _ROYAL_STATUS_MEMBER and _opening_base_overlay(source):
                    local_source = _ROYAL_STATUS
                if name == _PLAYER_ACTORS and _opening_base_overlay(source):
                    data = _reserve_turret_actors(local_source.read_bytes())
                    local_source = work / 'SpirePlayerActors.xml'
                    local_source.write_bytes(_construction_actors(data))
                if name == _PLAYER_MODELS and _opening_base_overlay(source):
                    data = _kerrigan_portrait_anims(local_source.read_bytes())
                    local_source = work / 'SpirePlayerModels.xml'
                    local_source.write_bytes(data)
                if name == _PLAYER_UNITS and _opening_base_overlay(source):
                    data = local_source.read_bytes()
                    # Expose the same construction commands as the manual refinery.
                    for refinery in (b'AP_AutomatedRefinery', b'AP_AutomatedRefineryRich'):
                        begin = data.find(b'<CUnit id="' + refinery + b'">')
                        if begin < 0:
                            continue
                        stop = data.index(b'</CUnit>', begin)
                        block = data[begin:stop]
                        if b'BuildInProgress,Halt' not in block:
                            block = block.replace(b'<LayoutButtons Face="Cancel" Type="AbilCmd" AbilCmd="BuildInProgress,Cancel"',
                                b'<LayoutButtons Face="Halt" Type="AbilCmd" AbilCmd="BuildInProgress,Halt" Row="2" Column="3"/>'
                                b'<LayoutButtons Face="SelectBuilder" Type="SelectBuilder" Row="1" Column="3"/>'
                                b'<LayoutButtons Face="CancelBuilding" Type="AbilCmd" AbilCmd="BuildInProgress,Cancel"')
                            data = data[:begin] + block + data[stop:]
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
                    local_source.write_bytes(_training_kerrigan(_stukov_worker_cards(data[:start] + unit + data[end:])))
                if name == _PLAYER_ZH_STRINGS and _opening_base_overlay(source):
                    data = _player_tooltips(local_source.read_bytes())
                    local_source = work / 'PlayerStrings.txt'
                    local_source.write_bytes(data)
                if name == _PLAYER_LIB and _opening_base_overlay(source):
                    data = _commander_revive(local_source.read_bytes())
                    anchor = b'        if ((lp_desiredFaction == "Terr") && (UnitGetType(lp_townHall) != "AP_CommandCenter")) {'
                    if data.count(anchor) != 1:
                        raise ValueError('Unexpected starting town hall implementation: ' + name)
                    opening = _opening_base_overlay(source).read_bytes().rstrip()
                    local_source = work / 'ImperialPlayer.galaxy'
                    local_source.write_bytes(data.replace(anchor, opening + b' else ' + anchor.lstrip()))
                if ui and name == _SUMMON_WEAPONS:
                    data = _summon_drill_weapon(local_source.read_bytes())
                    local_source = work / 'SummonWeapons.xml'
                    local_source.write_bytes(data)
                if ui and name == 'Base.SC2Data/GameData/PlayerSummons/PlayerSummonActorData.xml':
                    portrait = local_source.read_bytes().replace(b'SpireCampaignStukovPortrait', b'AP_SH_InfestedStukovPortrait')
                    local_source = work / 'StukovPortrait.xml'
                    local_source.write_bytes(_summon_actor_audio(portrait))
                if ui and name == 'Base.SC2Data/APRogue.galaxy':
                    from slay_trigger_messages import localize_script
                    english = (source / 'enUS.SC2Data/LocalizedData/GameStrings.txt').read_text('utf-8-sig')
                    # The launcher ships the matching production rules and Stukov helpers.
                    # Normalize the Windows checkout before applying LF-based script edits.
                    rogue = Path(__file__).with_name('APRogue.galaxy').read_bytes().replace(b'\r\n', b'\n')
                    data = localize_script(_commander_starting_halls(rogue), english)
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
                if ui and name == _BIOMASS_VALIDATORS:
                    data = _biomass_catalog(local_source.read_bytes())
                    local_source = work / ('Biomass-' + Path(name).name)
                    local_source.write_bytes(data)
                if ui and (name == _SHARED_CHASSIS or name in _SHARED_MEMBERS):
                    data = _shared_chassis_catalog(local_source.read_bytes(), name)
                    local_source = work / ('Shared-' + Path(name).name)
                    local_source.write_bytes(data)
                if ui and name in _ROYAL_CARDS:
                    data = _royal_command_cards(local_source.read_bytes(), name, source)
                    local_source = work / ('Royal-' + Path(name).name)
                    local_source.write_bytes(data)
                if ui and (name == _FIELD_FIXES or name in _FIELD_OWNERS):
                    data = _field_catalog(local_source.read_bytes(), name)
                    local_source = work / ('Field-' + name.replace('/', '-'))
                    local_source.write_bytes(data)
                if name in {'DocumentInfo', 'DocumentHeader'}:
                    data = local_source.read_bytes()
                    local_source = work / (name + '.runtime')
                    local_source.write_bytes(_runtime_header(data, source) if name == 'DocumentHeader' else _runtime_dependencies(data))
                if ui and name in slay_nova_clocks.MEMBERS:
                    clock_data = slay_nova_clocks.adapt(name, local_source.read_bytes())
                    local_source = work / ('FieldClock-' + Path(name).name)
                    local_source.write_bytes(clock_data)
                if (name in _COMMAND_CARDS or name in _BUTTON_OWNERS) and (ui or _opening_base_overlay(source)):
                    cards = local_source.read_bytes()
                    if name in _BUTTON_OWNERS:
                        cards = _button_hotkeys(cards)
                        if name.endswith("/Dehaka/ButtonData.xml"):
                            cards = _primal_unit_icons(cards)
                    if name in _COMMAND_CARDS:
                        cards = _command_faces(cards)
                    if name in _TALENT_MEMBERS and _TALENT_MEMBERS <= members.keys():
                        cards = _talent_cards(cards, name, members)
                    local_source = work / ('CommandCard-' + name.replace('/', '-'))
                    local_source.write_bytes(cards)
                if source.stem.lower() == 'ap_the_reckoning' and name in ('zhCN.SC2Data/LocalizedData/GameStrings.txt','enUS.SC2Data/LocalizedData/GameStrings.txt'):
                    data = local_source.read_bytes() + b'\n' + (_PALACE / (name[:4]+'.txt')).read_bytes()
                    local_source = work / ('Palace-' + name[:4] + '.txt')
                    local_source.write_bytes(data)
                if source.stem.lower() in _HOST_MAPS and name == 'MapScript.galaxy':
                    data = _host_member(source.stem.lower(), local_source.read_bytes())
                    local_source = work / 'Host.galaxy'
                    local_source.write_bytes(data)
                if source.stem.lower() == 'ap_all_in' and name == 'Base.SC2Data/GameData/UnitData.xml':
                    # UnitFromId(42) uses Artifact, not the unused Val03Artifact.
                    data = local_source.read_bytes().replace(
                        b'</Catalog>', b'  <CUnit id="Artifact"><Attributes index="Mechanical" value="1"/>'
                        b'<RepairTime value="120"/></CUnit></Catalog>')
                    local_source = work / 'AllInArtifact.xml'
                    local_source.write_bytes(data)
                if source.stem.lower() == 'ap_templar_s_charge' and name == 'MapScript.galaxy':
                    cores = _templar_cores(local_source.read_bytes())
                    local_source = work / 'TemplarCores.galaxy'
                    local_source.write_bytes(cores)
                if source.stem.lower() == 'ap_safe_haven' and name == 'MapScript.galaxy':
                    fleet = _haven_fleet(local_source.read_bytes())
                    local_source = work / 'HavenFleet.galaxy'
                    local_source.write_bytes(fleet)
                if source.stem.lower() == 'ap_all_in' and name in _BROOD_MEMBERS:
                    data = _brood_member(name, local_source.read_bytes())
                    local_source = work / ('Brood-' + name[:4] + Path(name).name)
                    local_source.write_bytes(data)
                if source.stem.lower() == 'ap_the_reckoning' and name in ('MapScript.galaxy', 'Base.SC2Data/GameData/UnitData.xml'):
                    data = _reckoning_member(name, local_source.read_bytes())
                    local_source = work / ('Court-' + Path(name).name)
                    local_source.write_bytes(data)
                if source.stem.lower() == 'ap_rendezvous' and name == 'MapScript.galaxy':
                    data = _rendezvous_stages(local_source.read_bytes())
                    local_source = work / 'Rendezvous.galaxy'
                    local_source.write_bytes(data)
                if source.stem.lower() == 'ap_smash_and_grab' and name == 'MapScript.galaxy':
                    data = _south_guardians(local_source.read_bytes())
                    local_source = work / 'SouthGuardians.galaxy'
                    local_source.write_bytes(data)
                if source.suffix.lower() == '.sc2map' and name == 'MapScript.galaxy':
                    import slay_capture_objectives as capture
                    if source.stem.lower() in capture._HANDLERS:
                        data = capture.apply(local_source.read_bytes().decode('utf-8'), source.stem.lower())
                        local_source = work / 'Capture.galaxy'
                        local_source.write_bytes(data.encode('utf-8'))
                if source.suffix.lower() == '.sc2mod' and Path(name).name in _MORPH_FILES:
                    data = _stance_costs(local_source.read_bytes())
                    local_source = work / ('Stance-' + name.replace('/', '-'))
                    local_source.write_bytes(data)
                if ui and name.startswith("Base.SC2Data/GameData/") and name.endswith(".xml"):
                    original = local_source.read_bytes()
                    tuned = _range_tech_catalog(original)
                    if name in CATALOG_LIMITS:
                        tuned = limit_catalog(tuned, name)
                    if tuned != original:
                        local_source = work / ("research-" + str(len(prepared)) + ".xml")
                        local_source.write_bytes(tuned)
                if ui and (name == _AUTOCAST or name in _AUTOCAST_OWNERS):
                    data = _autocast_catalog(local_source.read_bytes(), name)
                    local_source = work / ('autocast-' + str(len(prepared)) + '.xml')
                    local_source.write_bytes(data)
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
        # Leave room for an atomic incremental copy. Small disks and very large
        # source trees keep the original compressed format.
        media_bytes = sum(row[0] for key, row in signature.items()
                          if not key.startswith('__') and isinstance(row, list) and row and isinstance(row[0], int))
        store_media = (source.suffix.lower() == '.sc2mod' and media_bytes < 4_000_000_000
                       and shutil.disk_usage(work).free > 2 * media_bytes + 2**30)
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
                    # Store media directly on the cold mod build. Recompressing thousands
                    # of textures and sounds blocks SC2 startup for minutes on Windows.
                    store = store_media and name.lower().endswith(('.dds', '.ogg', '.m3', '.m3a', '.wav'))
                    flags, codec = (0x80000000, 0) if store else (0x80000200, 2)
                    if not lib.SFileAddFileEx(handle, str(prepared[name]), _member_name(name), flags, codec, codec):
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
