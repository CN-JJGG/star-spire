"""NCO runtime overlays. Only patch private map copies, never the editor scripts."""
import re

HANDOFF = {
    "ap_sudden_strike": "StartGameQ",
    "ap_trouble_in_paradise": "Stage2Start",  # after Reigel transfers his base
    "ap_night_terrors": "StartGameQ",  # after IntroCleanup lands production
    "ap_flashpoint": "StartGameQ",
    "ap_dark_skies": "StartGameQ",
    "ap_end_game": "StartGame",
}

# Convert only the opening roster. Nova, transports, neutral objectives,
# allies, mercenary access and all later reinforcements keep their references.
ROSTER = {
    "SupplyDepot": ("Overlord", "Pylon"),
    "Barracks": ("SpawningPool", "Gateway"),
    "Factory": ("HydraliskDen", "RoboticsFacility"),
    "Starport": ("Spire", "Stargate"),
    "Bunker": ("SpineCrawler", "PhotonCannon"),
    "GhostAcademy": ("EvolutionChamber", "CyberneticsCore"),
    "Marine": ("Hydralisk", "StalkerShakuras"),
    "Marauder": ("Roach", "ZealotAiur"),
    "Reaper": ("Roach", "StalkerShakuras"),
    "Goliath": ("Hydralisk", "StalkerShakuras"),
    "SiegeTank": ("Lurker", "ImmortalAiur"),
    "Liberator": ("Mutalisk", "VoidRayAiur"),
    "Raven": ("Overseer", "Observer"),
}

_INIT = """
    // Spire NCO: the campaign hero is independent of the player's faction.
    if (libABFE498B_gv_aP_Triggers_Option_overridePlayerRace == "Zerg") {
        PlayerSetRace(gv_pLAYER_01_USER, "Zerg");
        lib5BD4895D_gf_AP_Core_MapConfig_setPlayerFaction(gv_pLAYER_01_USER, lib5BD4895D_gv_aP_Core_Faction_KERRIGAN_SWARM);
        lib5BD4895D_gf_AP_Core_Util_FixPlayerMaxSupplyAfterRaceSwap(gv_pLAYER_01_USER);
    }
    if (libABFE498B_gv_aP_Triggers_Option_overridePlayerRace == "Prot") {
        PlayerSetRace(gv_pLAYER_01_USER, "Prot");
        lib5BD4895D_gf_AP_Core_MapConfig_setPlayerFaction(gv_pLAYER_01_USER, lib5BD4895D_gv_aP_Core_Faction_DAELAAM);
        lib5BD4895D_gf_AP_Core_Util_FixPlayerMaxSupplyAfterRaceSwap(gv_pLAYER_01_USER);
    }
"""

_HELPERS = """
bool SpireNovaBaseReady = false;

// Seed the footprint immediately. The building, not a permanent terrain
// edit, sustains the creep after the race swap.
void SpireNovaCreep (unit u) {
    if (u == null || PlayerRace(1) != "Zerg" || !UnitTypeTestAttribute(UnitGetType(u), c_unitAttributeStructure)) { return; }
    CreepModify(UnitGetPosition(u), 4.0, true, false);
    if (UnitBehaviorCount(u, "AP_makeCreep4x4") == 0) {
        UnitBehaviorAdd(u, "AP_makeCreep4x4", u, 1);
    }
    if (UnitBehaviorCount(u, "AP_makeCreep4x4Enhanced") == 0) {
        UnitBehaviorAdd(u, "AP_makeCreep4x4Enhanced", u, 1);
    }
}

void SpireNovaSwapGroup (string oldType, string newType, string race, bool power) {
    unitgroup group;
    unit u;
    int i;
    group = UnitGroup(oldType, gv_pLAYER_01_USER, RegionEntireMap(), UnitFilter(0, 0, 0, (1 << (c_targetFilterDead - 32))), 0);
    i = UnitGroupCount(group, c_unitCountAll);
    while (i > 0) {
        u = UnitGroupUnit(group, i);
        i -= 1;
        if (oldType == "AP_CommandCenter") {
            lib15EF4C78_gf_ReplaceTownHall(u, race, false);
        }
        else if (oldType == "AP_Refinery") {
            lib15EF4C78_gf_ReplaceGasStructure(u, race);
        }
        else if (oldType == "AP_SCV") {
            lib15EF4C78_gf_ReplaceWorker(u, race);
        }
        else if (newType == "") {
            UnitRemove(u);
        }
        else {
            libNtve_gf_ReplaceUnit(u, newType, libNtve_ge_ReplaceUnitOptions_OldUnitsRelative);
            u = libNtve_gf_LastReplacedUnit();
            SpireNovaCreep(u);
            if (power && UnitGroupCount(UnitGroup("AP_Pylon", gv_pLAYER_01_USER, RegionCircle(UnitGetPosition(u), 6.0), UnitFilter(0, 0, 0, (1 << (c_targetFilterDead - 32))), 1), c_unitCountAll) == 0) {
                libNtve_gf_CreateUnitsWithDefaultFacing(1, "AP_Pylon", 0, gv_pLAYER_01_USER, UnitGetPosition(u));
            }
        }
    }
}

void SpireNovaTakeBase () {
    string race;
    race = libABFE498B_gv_aP_Triggers_Option_overridePlayerRace;
    if (SpireNovaBaseReady) {
        return;
    }
    SpireNovaBaseReady = true;
    if (race != "Prot" && race != "Zerg") { return; }
    SpireNovaSwapGroup("AP_StarportTechLab", "", race, false);
    SpireNovaSwapGroup("AP_BarracksTechLab", "", race, false);
    SpireNovaSwapGroup("AP_FactoryTechLab", "", race, false);
    SpireNovaSwapGroup("AP_TechLab", "", race, false);
    SpireNovaSwapGroup("AP_CommandCenter", "", race, false);
    SpireNovaSwapGroup("AP_Refinery", "", race, false);
    SpireNovaSwapGroup("AP_SCV", "", race, false);
    // ROSTER
    lib15EF4C78_gf_AP_Player_UtilTownHallAutoRally(gv_pLAYER_01_USER);
}
"""


def _patch_trigger(text, name, anchor, insert):
    match = re.search(r"^bool gt_" + name + r"_Func \([^\n]+\) \{.*?^\}", text, re.M | re.S)
    if not match or match[0].count(anchor) != 1:
        raise ValueError(f"NCO trigger changed: {name}")
    return text[:match.start()] + match[0].replace(anchor, insert) + text[match.end():]


def adapt(text, map_id):
    if map_id not in HANDOFF or "void SpireNovaTakeBase" in text:
        return text
    blocks = []
    for idx, race in enumerate(("Zerg", "Prot")):
        blocks.append(f'    if (race == "{race}") {{')
        for old, targets in ROSTER.items():
            power = race == "Prot" and old in ("Barracks", "Factory", "Starport", "Bunker", "GhostAcademy")
            blocks.append(f'        SpireNovaSwapGroup("AP_{old}", "AP_{targets[idx]}", race, {str(power).lower()});')
        blocks.append("    }")
    marker = "bool gt_Initialization_Func (bool testConds, bool runActions) {"
    if text.count(marker) != 1:
        raise ValueError(f"NCO initialization changed: {map_id}")
    helpers = _FIELD
    if map_id == 'ap_night_terrors':
        helpers += _CAVES
    if map_id == "ap_end_game":
        helpers += _SQUAD
    text = text.replace(marker, (_HELPERS + helpers).replace("    // ROSTER", "\n".join(blocks)) + marker)
    tech = "TriggerExecute(gt_Init01Technology, true, false);"
    text = _patch_trigger(text, "Initialization", tech, _INIT.strip("\n") + "\n    " + tech)
    guard = "if (!runActions) {\n        return true;\n    }"
    text = _patch_trigger(text, HANDOFF[map_id], guard, guard + "\n    SpireNovaTakeBase();")
    if map_id == "ap_sudden_strike":
        text = _dominion(text, marker)
    if map_id == "ap_flashpoint":
        # The Terran-only fly-in destroys the preplaced factory and starport,
        # then lands their replacements after the opening race handoff.
        text = _patch_trigger(text, "IntroBaseFlyIn", guard, guard + '\n    if (PlayerRace(1) == "Zerg" || PlayerRace(1) == "Prot") { return true; }')
    return _no_default_hero(text, map_id, guard)

_FIELD = """
unitgroup SpireNovaGround (region area, int limit) {
    unitgroup candidates;
    unitgroup result;
    int i;
    unit u;
    candidates = UnitGroup(null, gv_pLAYER_01_USER, area, UnitFilter(1 << c_targetFilterGround, 0, (1 << c_targetFilterWorker) | (1 << c_targetFilterStructure) | (1 << c_targetFilterMissile), (1 << (c_targetFilterDead - 32)) | (1 << (c_targetFilterHidden - 32))), 0);
    result = UnitGroupEmpty();
    i = UnitGroupCount(candidates, c_unitCountAll);
    while (i > 0) {
        u = UnitGroupUnit(candidates, i);
        if (UnitWeaponCount(u) > 0 && !DataTableGetBool(true, "APRG_Uncommandable_" + IntToString(UnitGetTag(u)))) {
            UnitGroupAdd(result, u);
            if (limit == 1) { return result; }
        }
        i -= 1;
    }
    return result;
}
"""

_SQUAD = """
unitgroup SpireNovaTeam;
bool SpireNovaDeployed = false;

unit SpireNovaSurvivor () {
    int i;
    unit u;
    i = UnitGroupCount(SpireNovaTeam, c_unitCountAll);
    while (i > 0) {
        u = UnitGroupUnit(SpireNovaTeam, i);
        if (UnitIsAlive(u) && UnitGetOwner(u) == gv_pLAYER_01_USER) {
            return u;
        }
        i -= 1;
    }
    return null;
}

void SpireNovaDeploy (point pos) {
    string troop;
    int i;
    troop = "AP_Marauder";
    if (libABFE498B_gv_aP_Triggers_Option_overridePlayerRace == "Zerg") {
        troop = "AP_Roach";
    }
    if (libABFE498B_gv_aP_Triggers_Option_overridePlayerRace == "Prot") {
        troop = "AP_StalkerShakuras";
    }
    SpireNovaTeam = UnitGroupEmpty();
    i = 6;
    while (i > 0) {
        libNtve_gf_CreateUnitsWithDefaultFacing(1, troop, 0, gv_pLAYER_01_USER, pos);
        UnitGroupAdd(SpireNovaTeam, UnitLastCreated());
        i -= 1;
    }
    gv_nova = SpireNovaSurvivor();
    SpireNovaDeployed = true;
    UnitGroupSelect(SpireNovaTeam, gv_pLAYER_01_USER, true);
}
"""

_CAVES = """
bool SpireNovaInside = false;
unitgroup SpireNovaParty;
unitgroup SpireNovaBlocked;
timer SpireNovaSettle;
region SpireNovaBlockedGate;

// Both exits are only two tiles from the arrival point. Collision pushes
// an idle squad onto the beacon. Require a fresh crossing after they spread.
void SpireNovaBlockGate (region gate) {
    SpireNovaBlockedGate = gate;
    SpireNovaBlocked = SpireNovaGround(gate, 0);
    if (SpireNovaSettle == null) { SpireNovaSettle = TimerCreate(); }
    TimerStart(SpireNovaSettle, 2.5, false, c_timeGame);
}

bool SpireNovaCrossed (unit u, region gate) {
    if (SpireNovaBlocked == null || gate != SpireNovaBlockedGate) { return true; }
    if (TimerGetRemaining(SpireNovaSettle) > 0.0) {
        return false;
    }
    return !UnitGroupHasUnit(SpireNovaBlocked, u);
}

void SpireNovaClearGate (region gate) {
    int i;
    unit u;
    if (SpireNovaBlocked == null || gate != SpireNovaBlockedGate) { return; }
    if (TimerGetRemaining(SpireNovaSettle) > 0.0) {
        UnitGroupAddUnitGroup(SpireNovaBlocked, SpireNovaGround(gate, 0));
        return;
    }
    i = UnitGroupCount(SpireNovaBlocked, c_unitCountAll);
    while (i > 0) {
        u = UnitGroupUnit(SpireNovaBlocked, i);
        if (!UnitIsAlive(u) || !libNtve_gf_UnitInRegion(u, gate)) {
            UnitGroupRemove(SpireNovaBlocked, u);
        }
        i -= 1;
    }
}

bool SpireNovaEnter (region gate) {
    unit lead = null;
    unitgroup arrivals;
    int i;
    if (!SpireNovaBaseReady || SpireNovaInside || AITimeIsPaused()) {
        return false;
    }
    SpireNovaClearGate(gate);
    arrivals = SpireNovaGround(gate, 0);
    i = UnitGroupCount(arrivals, c_unitCountAll);
    while (i > 0) {
        lead = UnitGroupUnit(arrivals, i);
        if (SpireNovaCrossed(lead, gate)) { break; }
        lead = null;
        i -= 1;
    }
    if (lead == null) {
        return false;
    }
    gv_nova = lead;
    SpireNovaParty = SpireNovaGround(RegionCircle(UnitGetPosition(lead), 4.0), 0);
    SpireNovaInside = true;
    return true;
}

bool SpireNovaPartyAt (region gate) {
    int i;
    unit u;
    if (!SpireNovaInside) {
        return false;
    }
    // The death poll must not replace a living cinematic actor during waits.
    if (gate == null && UnitIsAlive(gv_nova) && UnitGetOwner(gv_nova) == gv_pLAYER_01_USER &&
        UnitGroupHasUnit(SpireNovaParty,gv_nova)) { return true; }
    if (gate != null) { SpireNovaClearGate(gate); }
    i = UnitGroupCount(SpireNovaParty, c_unitCountAll);
    while (i > 0) {
        u = UnitGroupUnit(SpireNovaParty, i);
        if (UnitIsAlive(u) && UnitGetOwner(u) == gv_pLAYER_01_USER) {
            if (gate == null || (libNtve_gf_UnitInRegion(u, gate) && SpireNovaCrossed(u, gate))) {
                gv_nova = u;
                return true;
            }
        }
        i -= 1;
    }
    return false;
}

void SpireNovaMoveParty (point pos, bool leaving) {
    int i;
    unit u;
    i = UnitGroupCount(SpireNovaParty, c_unitCountAll);
    while (i > 0) {
        u = UnitGroupUnit(SpireNovaParty, i);
        if (UnitIsAlive(u) && UnitGetOwner(u) == gv_pLAYER_01_USER) {
            UnitSetPosition(u, pos, false);
            UnitIssueOrder(u, Order(AbilityCommand("stop", 0)), c_orderQueueReplace);
        }
        i -= 1;
    }
    if (leaving) {
        UnitGroupSelect(SpireNovaParty, gv_pLAYER_01_USER, true);
        SpireNovaInside = false;
    }
}
"""


def _guard(text, name, check):
    return _patch_trigger(text, name, "if (testConds) {", "if (" + check + ") { return false; }\n    if (testConds) {")


def _field_interactions(text):
    init = "void InitMap () {"
    if text.count(init) != 1:
        raise ValueError("Night Terrors map initialization changed")
    text = text.replace(init, init + "\n    SpireNightMap = true;")
    for suffix in ("EntersMines", "LeavesMines", "EntersScienceFacility", "LeavesScienceFacility", "DiesInside"):
        flag = "true" if suffix.startswith("Enters") else "false"
        anchor = f"libComC_gf_PauseAITimeCampaign({flag});"
        text = _patch_trigger(text, "BonusObjectiveNova" + suffix, anchor,
                              "SpirePauseField(" + flag + ");\n    " + anchor)
    for site, door, exit_id, entry, back in (("Mines", 32, 81, 866, 869), ("ScienceFacility", 80, 83, 868, 871)):
        for entering, gate, dest in ((True, door, entry), (False, exit_id, back)):
            name = "BonusObjectiveNova" + ("Enters" if entering else "Leaves") + site
            check = "SpireNovaEnter" if entering else "SpireNovaPartyAt"
            text = _patch_trigger(text, name, f'libNtve_gf_UnitInRegion(gv_nova, RegionFromId({gate}))',
                                  f'{check}(RegionFromId({gate}))')
            text = _patch_trigger(text, name, f'UnitSetPosition(gv_nova, PointFromId({dest}), false);',
                                  f'SpireNovaMoveParty(PointFromId({dest}), {str(not entering).lower()});\n    SpireNovaBlockGate(RegionFromId({exit_id if entering else door}));')
            if entering:
                text = _patch_trigger(text, name, 'UnitSelect(gv_nova, gv_pLAYER_01_USER, true);',
                                      'UnitGroupSelect(SpireNovaParty, gv_pLAYER_01_USER, true);')
    death = "BonusObjectiveNovaDiesInside"
    text = _patch_trigger(text, death, "UnitIsAlive(gv_nova) == false", "SpireNovaInside && !SpireNovaPartyAt(null)")
    resume = "libComC_gf_PauseAITimeCampaign(false);"
    text = _patch_trigger(text, death, resume, "SpireNovaInside = false;\n    " + resume +
                          "\n    libABFE498B_gf_AP_Triggers_pauseBuild(gv_pLAYER_01_USER, false);")
    text = text.replace("gf_BonusObjectivePauseUnpauseUnitGroup(false, libNtve_gf_ConvertUnitToUnitGroup(gv_nova));", "")
    text = text.replace('gt_PlayerEntersTerrazineBeacon, UnitRefFromVariable("gv_nova"),', 'gt_PlayerEntersTerrazineBeacon, null,')
    text = _guard(text, 'PlayerEntersTerrazineBeacon', 'UnitGetOwner(EventUnit()) != gv_pLAYER_01_USER || SpireNovaInside')
    # The original room seals behind one hero. Keep the corridor open for
    # stragglers and let any living squad member initiate the native scene.
    text = _patch_trigger(text, "BonusObjectiveEradicatorNovaEntersRoom",
                          'UnitIssueOrder(UnitFromId(896), Order(AbilityCommand("UmojanLabDoorsThinLeft", 0)), c_orderQueueReplace);', '')
    text = _patch_trigger(text, "BonusObjectiveSpawnEradicatorScene",
                          "libNtve_gf_UnitInRegion(gv_nova, RegionFromId(96))",
                          "(gv_bonusObjectiveNovaInScienceFacility && SpireNovaPartyAt(RegionFromId(96)))")
    # Resume AI orders, retaining the same restrictions as APRG_MakeGroupUncommandable.
    unit = "auto725FFC0D_var"
    ai = f'DataTableGetBool(true, "APRG_Uncommandable_" + IntToString(UnitGetTag({unit})))'
    for old, new in ((f"UnitSetState({unit}, c_unitStateSelectable, true);",
                      f"UnitSetState({unit}, c_unitStateSelectable, !{ai});"),
                     (f"libNtve_gf_MakeUnitUncommandable({unit}, false);",
                      f"libNtve_gf_MakeUnitUncommandable({unit}, {ai});")):
        if text.count(old) != 1:
            raise ValueError("Night Terrors unit resume changed")
        text = text.replace(old, new)
    for k in ("Blightbringer", "EradicatorNovaEntersRoom", "PlayerReturnsToEradicatorEntrance", "PlayerLeftEradicatorEntrance"):
        name = "BonusObjective" + k
        text = text.replace(name + ', UnitRefFromVariable("gv_nova"),', name + ', null,')
        text = _guard(text, name, '!SpireNovaInside || !UnitGroupHasUnit(SpireNovaParty, EventUnit())')
    return text


def _no_default_hero(text, map_id, guard):
    # Keep the actor during cinematics only. No native panel or revival for
    # the old hero handle, which later tracks ordinary squad members.
    text = re.sub(r'(?m)^    (?:lib15EF4C78_gf_SetHeroPanelUnit\(1, gv_(?:nova|artanis),|libNCMI_gf_(?:SetNovaHeroUnit|EnableDisableHeroReviveSystem)\().*?;\s*$', '', text)
    handoff = HANDOFF[map_id]
    ref = 'gv_artanis' if map_id == 'ap_flashpoint' else 'gv_nova'
    if map_id != "ap_trouble_in_paradise":
        text = _patch_trigger(text, handoff, 'SpireNovaTakeBase();',
                              f'UnitRemove({ref});\n    SpireNovaTakeBase();')
    if map_id == "ap_flashpoint":
        text = _patch_trigger(text, 'BeaconChecks', 'UnitIsAlive(gv_artanis) == true', 'SpireNovaBaseReady')
        text = _patch_trigger(text, 'BeaconChecks', 'libNtve_gf_UnitInRegion(gv_artanis, RegionFromName(("Evidence " + IntToString(lv_i)))) == true',
                              'UnitGroupCount(SpireNovaGround(RegionFromName(("Evidence " + IntToString(lv_i))), 1), c_unitCountAlive) > 0')
    if map_id == "ap_night_terrors":
        text = _field_interactions(text)
        text = _patch_trigger(text, handoff, "SpireNovaTakeBase();", """SpireNovaTakeBase();
    TriggerEnable(gt_NovaLeavesSoulsOnGround, false);
    TriggerEnable(gt_NovaRetrievesSouls, false);
    UIDisplayMessage(PlayerGroupAll(), c_messageAreaSubtitle, StringToText("地面战斗单位进入矿井或科研设施时，周围 4 格内的地面战斗单位全部同行。任一队员抵达出口即可撤回全队。"));""")
    if map_id == "ap_trouble_in_paradise":
        return _paradise_base_start(text)
    if map_id == "ap_end_game":
        # Transition through the original cinematic with a normal scout.
        text = _patch_trigger(text, 'XanthosDies', 'TriggerExecute(gt_CleanUpSection01, true, true);',
                              '''libNtve_gf_CreateUnitsWithDefaultFacing(1, "AP_Marine", 0, gv_pLAYER_01_USER, PointFromId(528));
    gv_nova = UnitLastCreated();
    TriggerExecute(gt_CleanUpSection01, true, true);''')
        text = _patch_trigger(text, "StartGame02KillDavis", guard, guard + """
    UnitRemove(gv_nova);
    SpireNovaDeploy(PointFromId(528));""")
        for room in ("S2RoomTrigger1", "S2RoomTrigger2", "S2RoomTrigger3"):
            text = text.replace(room + ', UnitRefFromVariable("gv_nova"),', room + ', null,')
            text = _guard(text, room, '!SpireNovaDeployed || !UnitGroupHasUnit(SpireNovaTeam, EventUnit())')
        text = text.replace('TriggerAddEventUnitDied(gt_DefeatNovaDead, UnitRefFromVariable("gv_nova"));',
                            'TriggerAddEventTimePeriodic(gt_DefeatNovaDead, 0.25, c_timeGame);')
        text = _patch_trigger(text, 'DefeatNovaDead', guard, guard + """
    if (!SpireNovaDeployed) { return false; }
    gv_nova = SpireNovaSurvivor();
    if (gv_nova != null) { return false; }
    SpireNovaDeployed = false;""")
        text = re.sub(r'StringExternal\("Param/Value/(?:CC281FAF|103BEBCD)"\)', 'StringToText("突击队全军覆没")', text)
    return text

def _paradise_base_start(text):
    # MidSetup builds the real base. MidCleanup transfers it, restores resources,
    # releases the map and places the camera. The preplaced HQ (15) is removed.
    opening = """TriggerEnable(gt_Stage1FirstOrder, false);
    TriggerEnable(gt_DebugStage2, false);
    TriggerEnable(gt_DefeatNovaDead, false);
    TriggerEnable(gt_CloakReminderQ, false);
    TriggerEnable(gt_ReigelBaseReminderQ, false);
    TriggerEnable(gt_ReigelUntargetable, false);
    TriggerEnable(gt_ReigelNukeArmer, false);
    TriggerEnable(gt_ReigelSCVStopper, false);
    TriggerEnable(gt_ReigelSupplyDepotBuilder, false);
    TriggerExecute(gt_StartAI, true, false);
    AIToggleBulliesInRegion(gv_pLAYER_06_ZERG, RegionFromId(7), true);
    AIToggleBulliesInRegion(gv_pLAYER_07_ZERG, RegionFromId(7), true);
    gv_cinematicCompleted = false;
    TriggerExecute(gt_MidSetup, true, true);
    TriggerExecute(gt_MidCleanup, true, true);
    TriggerExecute(gt_Stage2Start, true, false);"""
    text = _patch_trigger(text, "Initialization",
                          "TriggerExecute(gt_IntroQ, true, true);\n    TriggerExecute(gt_Stage1Start, true, false);", opening)
    # No temporary Nova, hero death listener, or stage-one survival objective.
    text = text.replace('TriggerAddEventUnitDied(gt_DefeatNovaDead, UnitRefFromVariable("gv_nova"));', '')
    for name, calls in (("MidSetup", ("UnitSetPropertyFixed", "UnitSetPosition", "UnitIssueOrder")),
                        ("MidCleanup", ("UnitSetPosition", "UnitSetFacing")),
                        ("Stage2Start", ("libNtve_gf_ChangeUnitDamage",)),
                        ("VictorySequence", ("libNtve_gf_ChangeUnitDamage",))):
        for call in calls:
            match = re.search(r"^bool gt_" + name + r"_Func \([^\n]+\) \{.*?^\}", text, re.M | re.S)
            line = match and re.search(r"^ +" + call + r"\(gv_nova,.*?;\n", match[0], re.M)
            if not line:
                raise ValueError(f"Paradise hero action changed: {name}.{call}")
            text = _patch_trigger(text, name, line[0], "")
    text = _patch_trigger(text, "MidSetup", "CinematicFade(false, 1.0,", "CinematicFade(false, 0.0,")
    text = _patch_trigger(text, "Stage2Start",
                          "lib15EF4C78_gf_AP_Player_setPrimaryTownHall(gv_pLAYER_01_USER, UnitFromId(15));",
                          "lib15EF4C78_gf_AP_Player_findPrimaryTownHall(gv_pLAYER_01_USER);")
    # Register the six bonus checks with the main objectives. The original
    # reveal dialogue may finish later, and the Create trigger is one-shot.
    text = _patch_trigger(text, "Stage2Start", "TriggerExecute(gt_Stage2IntroQ, true, false);",
                          "TriggerExecute(gt_ObjectiveDestroyRemainingZergHatcheriesCreate, true, false);\n    TriggerExecute(gt_Stage2IntroQ, true, false);")
    # Keep the native four returning aircraft at their Stage 2 landing spots.
    text = _patch_trigger(text, "Stage2Start", "    // Automatic Variable Declarations",
                          "    int spireIndex;\n    string spireAircraft;\n    // Automatic Variable Declarations")
    return _patch_trigger(text, "Stage2Start", "SpireNovaTakeBase();", """SpireNovaTakeBase();
    spireAircraft = "AP_Banshee";
    if (PlayerRace(1) == "Prot") { spireAircraft = "AP_VoidRayAiur"; }
    if (PlayerRace(1) == "Zerg") {
        spireAircraft = "AP_Mutalisk";
        // The converted 10 workers and eight combat units otherwise start at 26/26.
        libNtve_gf_CreateUnitsWithDefaultFacing(1, "AP_Overlord", 0, gv_pLAYER_01_USER, PointFromId(410));
    }
    spireIndex = 1;
    while (spireIndex <= 4) {
        UnitCreate(1, spireAircraft, 0, gv_pLAYER_01_USER, PointFromName("S2 Banshee " + IntToString(spireIndex)), 135.0);
        if (spireAircraft == "AP_Banshee") { UnitSetPropertyFixed(UnitLastCreated(), c_unitPropEnergyPercent, 100.0); }
        spireIndex += 1;
    }
    CinematicFade(true, 1.0, c_fadeStyleNormal, ColorWithAlpha(0.00, 0.00, 0.00, 0.00), 0.0, false);""")

# Keep player 3's two rescue sites and the cinematic fleet separate from
# player 2's fortress. References are the native Sudden Strike object IDs.
_DOMINION = (
    ((164,), "PlanetaryFortress", "Hive", "Nexus"),
    ((9, 314), "Refinery", "Extractor", "Assimilator"),
    ((326, 327, 328, 329, 573), "SupplyDepot", "Overlord", "Pylon"),
    ((2, 330), "Barracks", "SpawningPool", "Gateway"),
    ((4,), "Factory", "RoachWarren", "RoboticsFacility"),
    ((323,), "FactoryTechLab", "", ""),
    ((324, 331), "BarracksTechLab", "", ""),
    ((340, 363, 333, 364, 16, 7, 6, 206), "Bunker", "SpineCrawler", "PhotonCannon"),
    ((352, 557, 351, 353, 558), "MissileTurret", "SporeCrawler", "PhotonCannon"),
    ((357,), "SiegeTankSieged", "Lurker", "ImmortalAiur"),
    ((316, 321, 318, 154, 3, 320, 153, 317, 322, 155, 319), "SCV", "Drone", "Probe"),
    ((362, 359, 405, 360, 375, 384, 406, 376, 403, 361, 404, 383), "Marauder", "Roach", "StalkerShakuras"),
    ((338, 402, 398, 382, 400, 346, 339, 381, 401, 358), "Medic", "Queen", "SentryAiur"),
)

_DOM_SCRIPT = """
unit SpireDominionHQ;
unitgroup SpireDominionBuildings;
bool SpireDominionReady = false;
int SpireDomMineral = 0;
int[6] SpireDomFields;

void SpireDomTake (unit u, string terr, string swarm, string prot, int ring) {
    string kind;
    point pos;
    if (!UnitIsAlive(u) || UnitGetOwner(u) != gv_pLAYER_02_DOMINION) { return; }
    kind = terr;
    if (PlayerRace(1) == "Zerg") { kind = swarm; }
    if (PlayerRace(1) == "Prot") { kind = prot; }
    if (kind == "") { UnitRemove(u); return; }
    UnitSetOwner(u, gv_pLAYER_01_USER, true);
    if (terr == "Refinery") {
        lib15EF4C78_gf_ReplaceGasStructure(u, PlayerRace(1));
    }
    else {
        libNtve_gf_ReplaceUnit(u, "AP_" + kind, libNtve_ge_ReplaceUnitOptions_OldUnitsRelative);
    }
    u = libNtve_gf_LastReplacedUnit();
    if (u == null) { return; }
    pos = UnitGetPosition(u);
    if (UnitTypeTestAttribute(UnitGetType(u), c_unitAttributeStructure)) {
        UnitGroupAdd(SpireDominionBuildings, u);
        if (terr != "PlanetaryFortress" && terr != "Refinery") { SpireNovaCreep(u); }
    }
    if (terr == "PlanetaryFortress") {
        SpireDominionHQ = u;
    }
    if (ring > 0) {
        if (ring == 1) { UnitGroupAdd(gv_innerBunkers, u); }
        else { UnitGroupAdd(gv_outerBunkers, u); }
        if (kind == "Bunker") {
            UnitCargoCreate(u, "AP_Marine", 4);
        }
        if (kind == "SpineCrawler") {
            libNtve_gf_CreateUnitsWithDefaultFacing(4, "AP_Zergling", 0, 1, pos);
        }
        if (kind == "PhotonCannon") {
            libNtve_gf_CreateUnitsWithDefaultFacing(2, "AP_ZealotAiur", 0, 1, pos);
        }
    }
    if (kind == "Gateway" || kind == "PhotonCannon" || kind == "RoboticsFacility") {
        if (UnitGroupCount(UnitGroup("AP_Pylon", 1, RegionCircle(pos, 6.0), UnitFilter(0, 0, 0, 0), 1), c_unitCountAlive) == 0) {
            libNtve_gf_CreateUnitsWithDefaultFacing(1, "AP_Pylon", 0, 1, pos);
        }
    }
    if (terr == "SCV") {
        UnitIssueOrder(u, OrderTargetingUnit(AbilityCommand("AP_" + kind + "Harvest", 0), UnitFromId(SpireDomFields[SpireDomMineral])), c_orderQueueReplace);
        SpireDomMineral = (SpireDomMineral + 1) % 6;
    }
}

void SpireDomTumor (point site) {
    CreepModify(site, 5.0, true, false);
    UnitCreate(1, "AP_CreepTumorBurrowed", c_unitCreateIgnoreBirth, gv_pLAYER_01_USER, site, 0.0);
}

void SpireDomHandoff () {
    int needed;
    string supply;
    if (SpireDominionReady) { return; }
    SpireDominionBuildings = UnitGroupEmpty();
    gv_innerBunkers = UnitGroupEmpty();
    gv_outerBunkers = UnitGroupEmpty();
    SpireDomFields[0] = 1; SpireDomFields[1] = 5; SpireDomFields[2] = 8;
    SpireDomFields[3] = 313; SpireDomFields[4] = 10; SpireDomFields[5] = 315;
    // TAKE_UNITS
    if (PlayerRace(1) == "Zerg") {
        // Cover the starting base and each line of defense. Tumors are
        // supplemental, never counted as lost Dominion objective buildings.
        SpireDomTumor(Point(70.5, 71.5));
        SpireDomTumor(Point(30.5, 26.5));
        SpireDomTumor(Point(34.5, 38.5));
        SpireDomTumor(Point(44.5, 29.5));
        SpireDomTumor(Point(46.5, 52.5));
        SpireDomTumor(Point(58.5, 40.5));
    }
    else if (PlayerRace(1) == "Prot") {
        libNtve_gf_CreateUnitsWithDefaultFacing(4, "AP_WarpPrism", 0, 1, Point(31.0, 26.0));
    }
    else {
        libNtve_gf_CreateUnitsWithDefaultFacing(4, "AP_Medivac", 0, 1, Point(31.0, 26.0));
    }
    SpireDominionReady = true;
    lib15EF4C78_gf_AP_Player_UtilTownHallAutoRally(1);
    // Garrisoned infantry count against supply once they belong to the player.
    supply = "AP_SupplyDepot";
    if (PlayerRace(1) == "Prot") { supply = "AP_Pylon"; }
    if (PlayerRace(1) == "Zerg") { supply = "AP_Overlord"; }
    Wait(0.125, c_timeGame);
    needed = PlayerGetPropertyInt(1, c_playerPropSuppliesUsed) - PlayerGetPropertyInt(1, c_playerPropSuppliesMade) + 4;
    if (needed > 0) {
        libNtve_gf_CreateUnitsWithDefaultFacing((needed + 7) / 8, supply, 0, 1, Point(33.0, 27.0));
    }
}
"""


def _dominion(text, marker):
    steps = []
    # Removing the host first morphs its add-on into an untracked neutral
    # TechLab. Detach before conversion, while the original ID still exists.
    for ids, terr, zerg, prot in _DOMINION:
        if terr.endswith("TechLab"):
            for uid in ids:
                steps.append(f'    if (PlayerRace(1) != "Terr") {{ UnitRemove(UnitFromId({uid})); }}')
    for ids, terr, zerg, prot in _DOMINION:
        for uid in ids:
            ring = 2 if uid in (340, 363, 333, 364) else int(terr == "Bunker")
            steps.append(f'    SpireDomTake(UnitFromId({uid}), "{terr}", "{zerg}", "{prot}", {ring});')
    text = text.replace(marker, _DOM_SCRIPT.replace("    // TAKE_UNITS", "\n".join(steps)) + marker)
    # Delay garrison creation instead of dropping four owner-2 marines per bunker.
    text = _patch_trigger(text, "Init03Units", 'SpireVoidCreateCargo(autoB5C31E77_var, "Marine", 4);', '')
    text = _patch_trigger(text, "StartGameQ", "SpireNovaTakeBase();", "SpireNovaTakeBase();\n    SpireDomHandoff();")
    # The original trigger captured object 164 before the new HQ existed.
    text = text.replace("gt_DefeatHornersBaseDestroyed, UnitRefFromUnit(UnitFromId(164))", "gt_DefeatHornersBaseDestroyed, null")
    text = _guard(text, "DefeatHornersBaseDestroyed", "!SpireDominionReady || EventUnit() != SpireDominionHQ")
    for direction in ("Outer", "Inner"):
        key = direction + "DefensesQ"
        text = _patch_trigger(text, key, "EventPlayer() == gv_pLAYER_02_DOMINION", "SpireDominionReady")
        text = _patch_trigger(text, key, 'SpireVoidMissionTypeMatches(EventUnit(), "Bunker")',
                              f'UnitGroupHasUnit(gv_{direction.lower()}Bunkers, EventUnit())')
    # Only the original fortress structures count. Neither reinforcements,
    # rescue parties, player-built structures nor extra power/creep count.
    text = text.replace("TriggerAddEventUnitDied(gt_AlliedUnitsLostTracker, null);", "")
    text = _patch_trigger(text, "AlliedStructuresLostTracker", "EventPlayer() == gv_pLAYER_02_DOMINION)",
                          "SpireDominionReady && UnitGroupHasUnit(SpireDominionBuildings, EventUnit()))")
    for trigger, predicate in (("ObjectiveProtectBuildingsCreate", "gv_objectiveBuildingDeathCount, 5, true"),
                               ("ObjectiveProtectBuildingsUpdate", "gv_objectiveBuildingDeathCount > 5"),
                               ("ObjectiveProtectBuildingsComplete", "gv_objectiveBuildingDeathCount <= 5"),
                               ("Victory", "gv_alliedStructuresLost <= 5")):
        text = _patch_trigger(text, trigger, predicate, predicate.replace("5", "16"))
    old = re.search(r'UnitFilterMatch\(EventUnit\(\), gv_pLAYER_02_DOMINION, UnitFilter\(.*?\)\) == true', text)
    if not old:
        raise ValueError("Dominion protection predicate changed")
    text = _patch_trigger(text, "ObjectiveProtectBuildingsUpdate", old[0],
                          "SpireDominionReady && UnitGroupHasUnit(SpireDominionBuildings, EventUnit())")
    text = _patch_trigger(text, "VictoryDefendHornersBaseCompleted", "UnitGroup(null, gv_pLAYER_02_DOMINION,",
                          "UnitGroup(null, gv_pLAYER_01_USER,")
    for key, variable, title in (
        ("ObjectiveDefendHornersBaseCreate", "gv_objectiveDefendHornersBase", "坚守西南基地，保护接管的主基地直至增援抵达"),
        ("ObjectiveProtectBuildingsCreate", "gv_objectiveProtectBuildings", "接管的帝国军建筑损失不超过 16 座"),
    ):
        line = variable + " = ObjectiveLastCreated();"
        text = _patch_trigger(text, key, line, line + f'\n    ObjectiveSetName({variable}, StringToText("{title}"));')
    return text.replace('StringExternal("Param/Value/D41A9ED5")', 'StringToText("西南基地的主建筑已被摧毁。")')
