"""Give a captured enemy credit through its original map objective callback.

Names refer to reviewed death handlers, never defeat/rescue events or a global
kill score. Keep the original UnitRef, gates and checkpoint ordering. A mission
can have separate counters, markers and AP locations for the very same unit.
"""
import re

_HANDLERS = {
    'ap_' + mission: tuple('gt_' + name for name in handlers)
    for mission, *handlers in (row.split() for row in """
a_sinister_turn NortheastNexus SouthwestNexus Prison01Destroyed Prison02Destroyed Prison03Destroyed PrisonDies
amon_s_fall VoidCrystalDies
amon_s_reach LaunchBay01Released LaunchBay02Released LaunchBay03Released LaunchBay04Released
back_in_the_saddle VictoryArchangelDestroyed
breakout CellBlockACompleted CellBlockBCompleted
conviction _1LockedDoorDestroyed
cutthroat NorthCC SouthCC WestCC OrlanExpansion01DestroyedSE OrlanExpansion02DestroyedSW OrlanExpansion03DestroyedNE
dark_skies ScienceFacilityDiesQ JinaraDies1Q
dark_whispers UnitKillsHoldingPen01 UnitKillsHoldingPen02Q VictoryPrimaryObjectiveCompleted
death_from_above ExpansionCommandCenter MainPathCommandCenter PowerLinkDestroyedQ ObjectiveDestroyCommandCentersComplete ObjectiveDestroyPsiDestroyerComplete
devils_playground ObjectiveDestroyZergComplete ResearchObjectiveKilltheBrutaliskUpdate
domination InfestedCommandCenterDestroyed InfestedCommandCenterDestroyedCenter InfestedCommandCenterDestroyedNorth
end_game ObjectiveDestroyOrbitalCommandsUpdate GorgonDies S2DavisDiesQ XanthosDies
enemy_within EscapePodDestroyed WarpDriveDestroyedStartCountdownQ
engine_of_destruction LokiDestroyed
evacuation MasteryEastBaseDestroyed MasteryWestBaseDestroyed
evil_awoken S2VoidCatalystDiesQ
fire_in_the_sky ObjectiveDestroyOrbitalNorthwest ObjectiveDestroyOrbitalSouth ObjectiveDestroyOrbitalSoutheast GorgonDestroyed
flashpoint KillBanelingNestsQ KillGreaterSpiresQ KillLurkerDensQ KillNydusNetworksQ KillSpiresQ KillUltraliskCavernsQ onExpansionHatcheryDeath HatcheryDies1 HatcheryDies2 HatcheryDies3 SubwayExitClearedQ
for_aiur Hive01Dies Hive02Dies Hive03Dies Hive04Dies HybridKilled ActivateWarpConduit01Q ActivateWarpConduit02Q
forbidden_weapon StatTaldarimGatewaysDestroyed
gates_of_hell EastSporeCannon ExpansionSporeCannon NortheastSporeCannon NorthwestSporeCannon Nydus01Dies Nydus02Dies Nydus03Dies SoutheastSporeCannon SouthwestSporeCannon SporeCannonDeaths
ghost_of_a_chance FirstSpectreIsland SecondSpectreIsland SpectreKilled ThirdSpectreIsland JoriumStockpile P1MineralDepotDestroyed P2TerrazineRefineryDestroyed TerrazineTank VictoryPsiIndoctrinatorDestroyed
ghosts_in_the_fog VictoryBreachtheTempleEntranceCompleted
hand_of_darkness HybridKilled
harbinger_of_oblivion VoidCrystal01Destroyed VoidCrystal02Destroyed VoidCrystal03Destroyed VoidCrystal04Destroyed
harvest_of_screams PsiLinkSpireDestroyed UnitDiesUpdateTargetCount
havens_fall EastHive NorthHive SouthHive VirophageDies
infested ObjectiveDominionOutpostComplete VictorySequence
into_the_void S1FirstVoidCorruptionDiesQ
lab_rat EradicatorKilled ObjectiveDestroyEradicatorComplete ObjectiveGasTurretsUpdate ZerglingRescueRoom01 ZerglingRescueRoom04 ZerglingRescueRoom05
liberation_day VictoryTowerDestroyed
maw_of_the_void ExpansionRipFieldGenerator MiddleRipFieldGenerator MothershipDeathQ NorthwestRipFieldGenerator SoutheastRipFieldGenerator SouthwestRipFieldGenerator StargateRipFieldGenerator WestRipFieldGenerator ObjectiveClearLZComplete Prisonrelease1 Prisonrelease2 Prisonrelease3 Prisonrelease4
media_blitz onBarracksDie onFactoryDie onStarportDie
night_terrors BonusObjectiveBlightbringerDies BonusObjectiveEradicatorDies
old_soldiers ScienceFacilityDestroyed ScienceFacilityDestroyedEast ScienceFacilityDestroyedNorth SouthExpansionDestroyed VictoryDestroyTacOpsCenter CitadelGateDestroyed EntranceGateDestroyed
outbreak InfestedBuildingDies LeftInfestor RightInfestor NorthInfestedBar NorthInfestedCommandCenter NorthwestInfestedBar ObjectiveDestroyInfestedBarsUpdate ObjectiveDestroyInfestedCommandCentersUpdate ResearchObjectiveKilltheInfestorsUpdate SouthInfestedBar SouthInfestedCommandCenter RemoveInfestedStructurePing DestroyPingsWhenInfestorKilled
phantoms_of_the_void CrystalDestroyed CrystalDestroyedNortheast CrystalDestroyedNorthwest CrystalDestroyedSouth
piercing_the_shroud FusionReactorDestroyed Lab01PenDies Lab02alldead ResearchObjectiveBrutaliskUpdateQ
planetfall BileLauncherKilled Gate01DestroyedZergInvadeCity Gate02DestroyedZergInvadeCity
rak_shir SlaynElemental01KilledQ SlaynElemental02KilledQ SlaynElemental03KilledQ
rendezvous ObjectiveKillAllUpdate VictoryCannonDestroyed
safe_haven EastNexus NexusDestroyed NorthNexus SouthNexus TerrorFleetBetaDestroyed TerrorFleetGammaDestroyed TerrorFleetOmegaDestroyed VictoryPurifierDestroyed
salvation ObjectiveKillBrutaliskComplete
shatter_the_sky EastHatchery LeviathanDies MidHatchery NorthHatchery CloseTower NorthwestTower SoutheastTower SouthwestTower Area01CoolantTowerKilledRedSouthEastQ Area02CoolantTowerKilledGreenSouthWestQ Area03CoolantTowerKilledPurpleNorthWestQ Area04CoolantTowerKilledWhiteCentralQ
shoot_the_messenger CenterLaunchBay EastLaunchBay WestLaunchBay ObjectiveDestroyAllProtossShuttlesUpdate StasisChamberDestroyed StasisChamberDestroyedCenter StasisChamberDestroyedEast StasisChamberDestroyedWest
sky_shield MidScrambler NorthScrambler ScramblerDestroyed SoutheastScrambler
smash_and_grab MasteryKerriganBaseDestroyed ArtifactGuardianDestroyed
steps_of_the_rite MothershipDestroyed NorthMothership SouthMothership
sudden_strike BonusObjNorthFacilityKilled BonusObjNorthWormKilled BonusObjNorthZergKilled BonusObjSouthFacilityKilled BonusObjSouthWormKilled BonusObjSouthZergKilled ObjectiveDestroyZergBaseUpdate onBrutaliskDeath
supernova SEBase VictoryDestroytheArtifactVaultCompleted
supreme KraithDies SlivanDies YagdraDies
templar_s_charge HybridStasisCell SoutheastHybridStatisChamber WestHybridStatisChamber
temple_of_unification ObjectiveDestroyProtossBaseComplete ObjectiveDestroyTerranBaseComplete
the_crucible TyrannozorDiesQ
the_dig VictoryDestroyDoor
the_essence_of_eternity ObjectiveDestroyVoidThrashersUpdate
the_great_train_robbery TrainDeathQ
the_host NorthVoidShard NorthwestVoidShard SouthVoidShard SoutheastVoidShard SouthwestVoidShard VoidShardDies
the_moebius_factor ResearchObjectiveKilltheBrutaliskUpdateQ Site1DestructionComplete Site2DestructionComplete Site3DestructionComplete
the_outlaws AICrippled BunkerDeathQ BarracksFactoryQ
the_reckoning OdinDiesQ VictoryDestroyPalaceGateCompleted
the_spear_of_adun ActivatePowerCell2 ActivatePowerCell3 ActivatePowerCell4 ActivatePowerCell5
trouble_in_paradise EastShieldProjector FleetBeacon NorthBaseEastHatchery NorthBaseNorthHatchery NorthBaseWestHatchery NorthShieldProjector ProtossBonusObjDestroyed ShieldProjectorDestroyed SouthBaseEastHatchery SouthBaseNorthWestHatchery SouthBaseSouthWestHatchery SouthShieldProjector VictoryDestroyTaldarimMothershipCompleted WestShieldProjector ZergHatcheryKilled
unsealing_the_past EastPowerCore PowerCoreHousingDestroyedQ SouthPowerCore
waking_the_ancient EastMainHive EastProxyHive SouthMainHive SouthProxyHive BrakkKilled
welcome_to_the_jungle ObjectiveMiddleBaseHandler
whispers_of_doom Hatchery01Dies Hatchery02Dies Hatchery03Dies ObjectiveHatcheriesDestroyedQ
with_friends_like_these PirateCapitalShipDestroyedQ VictoryMainObjectiveCompleted
""".strip().splitlines())
}

_HELPERS = """
bool spireClaimSeen = false;
bool SpireClaimEnemy() {
    unit u = EventUnit();
    int p = APRG_GetPrimaryPlayer();
    int fromPlayer = EventUnitOwnerOld();
    if (!g_aprgStarted || u == null || !UnitIsAlive(u) || fromPlayer <= 0 ||
        EventUnitOwnerNew() != p || fromPlayer == p ||
        !libNtve_gf_PlayerIsEnemy(fromPlayer,p,libNtve_ge_PlayerRelation_Enemy) ||
        libNtve_gf_PlayerInCinematicMode(p)) { return false; }
    spireClaimSeen = true;
    DataTableSetBool(true,"SC.claim." + IntToString(UnitGetTag(u)),true);
    return true;
}
int SpireClaimPlayer(bool taken) {
    if (taken) { return EventUnitOwnerOld(); }
    return EventPlayer();
}
int SpireClaimKiller(bool taken) {
    if (taken) { return EventUnitOwnerNew(); }
    return UnitGetOwner(libNtve_gf_KillingUnit());
}
int SpireClaimOwner(bool taken) {
    if (taken) { return EventUnitOwnerOld(); }
    return UnitGetOwner(EventUnit());
}
bool SpireClaimAlive(unit u) {
    return u != null && UnitIsAlive(u) && (!spireClaimSeen ||
        !DataTableGetBool(true,"SC.claim." + IntToString(UnitGetTag(u))));
}
int SpireClaimCount(unitgroup g) {
    int n = 0;
    int i;
    if (!spireClaimSeen) { return UnitGroupCount(g,c_unitCountAlive); }
    // Cached groups may keep dead entries mixed with the living members.
    for (i=UnitGroupCount(g,c_unitCountAll); i>0; i-=1) {
        if (SpireClaimAlive(UnitGroupUnitFromEnd(g,i))) { n+=1; }
    }
    return n;
}
bool SpireClaimOnce(bool taken, string handler) {
    string key;
    if (!spireClaimSeen || EventUnit()==null) { return true; }
    key = "SC.done."+handler+"."+IntToString(UnitGetTag(EventUnit()));
    if (DataTableGetBool(true,key)) { return false; }
    if (taken) { DataTableSetBool(true,key,true); }
    return true;
}
"""

_DEATH = re.compile(r'(?m)^[ \t]*TriggerAddEventUnitDied\((gt_\w+), ([^\n]+)\);')
_ACTIONS = re.compile(r'if \(!runActions\)\s*\{\s*return true;\s*\}')
_HEADER = re.compile(r'(?m)^bool (gt_\w+)_Func\s*\(bool testConds, bool runActions\) \{')
_CACHED = re.compile(r'UnitGroupCount\((gv_\w+), c_unitCountAlive\)')


def _body(mission, trigger, original, idx):
    # A separate callback knows this is a transfer, even when the original
    # also accepts timer events or is invoked explicitly by the campaign.
    function = f'SpireClaimResolve{idx}'
    body = original[original.index('{'):]
    body = body.replace('TriggerGetCurrent()', trigger)
    body = body.replace('UnitGetOwner(EventUnit())', 'SpireClaimOwner(spireTaken)')
    body = body.replace('UnitIsAlive(gv_', 'SpireClaimAlive(gv_')
    body = _CACHED.sub(r'SpireClaimCount(\1)', body)
    body = body.replace('EventPlayer()', 'SpireClaimPlayer(spireTaken)')
    if trigger == 'gt_VictoryDestroyDoor':
        body = body.replace('UnitRemove(EventUnit());', 'if (!spireTaken) { UnitRemove(EventUnit()); }')
    if 'UnitGetOwner(libNtve_gf_KillingUnit())' in body:
        body = body.replace('UnitGetOwner(libNtve_gf_KillingUnit())', 'SpireClaimKiller(spireTaken)')
    if mission in ('ap_temple_of_unification', 'ap_sudden_strike'):
        # Only the alliance flags refer to the obsolete owner. Preserve
        # structure, prevent-defeat, visibility and other target predicates.
        def relation(m):
            predicate = m[0]
            previous = re.sub(r'\(1 << c_targetFilter(?:Player|Ally|Neutral|Enemy)\)', '0', predicate)
            guard = 'spireTaken'
            if mission == 'ap_sudden_strike':
                guard += ' && !libNtve_gf_PlayerIsEnemy(EventUnitOwnerOld(),gv_pLAYER_02_DOMINION2,libNtve_ge_PlayerRelation_Enemy)'
            return f'((!spireTaken && {predicate}) || ({guard} && {previous}))'
        body = re.sub(r'UnitFilterMatch\(EventUnit\(\), [^\n]*?(?= == true)', relation, body)
    action = _ACTIONS.search(body)
    if not action:
        raise ValueError(f'Missing objective actions in {mission}/{trigger}')
    body = (body[:action.end()] +
            f'\n    if (!SpireClaimOnce(spireTaken,"{idx}")) {{ return false; }}' + body[action.end():])
    return f"""bool {function}(bool testConds, bool runActions, bool spireTaken) {body}

bool {trigger}_Func (bool testConds, bool runActions) {{
    return {function}(testConds,runActions,false);
}}

bool SpireClaimEvent{idx}(bool tc, bool run) {{
    if (!run || !TriggerIsEnabled({trigger}) || !SpireClaimEnemy()) {{ return false; }}
    return {function}(true,true,true);
}}"""


def apply(text, mission):
    if mission not in _HANDLERS or 'bool spireClaimSeen =' in text:
        return text
    indices = {key: i for i, key in enumerate(_HANDLERS[mission])}
    edits = []
    found = set()
    registered = set()
    for header in _HEADER.finditer(text):
        trigger = header[1]
        if trigger not in indices:
            continue
        start = header.start()
        end = text.index('\n}', header.end()) + 2
        replacement = _body(mission, trigger, text[start:end], indices[trigger])
        if not found:
            replacement = _HELPERS + replacement
        edits.append((start, end, replacement))
        found.add(trigger)
    for death in _DEATH.finditer(text):
        trigger, ref = death.groups()
        if trigger in indices:
            registered.add(trigger)
            callback = f'SpireClaimEvent{indices[trigger]}'
            new = f'\n    TriggerAddEventUnitChangeOwner(TriggerCreate("{callback}"), {ref});'
            edits.append((death.end(), death.end(), new))
    if found != indices.keys() or registered != indices.keys():
        raise ValueError(f'Objective bindings changed in {mission}: {sorted(indices.keys() - (found & registered))}')
    for a,b,value in sorted(edits, reverse=True):
        text = text[:a] + value + text[b:]
    return text
