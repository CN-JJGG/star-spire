"""Read-only inspection of the six experimental Nova runtime maps.

Run with runtime/Runtime/Python/python.exe. Verify the map overlays and
native win triggers independently of seeded journey generation.
"""
import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from mpyq import MPQArchive


# Mission ID -> (map, owner before handoff, preplaced base, final objective).
# No-build 75/81 and mixed infiltration mission 77 are intentionally excluded.
CANDIDATES = {
    76: ("sudden_strike", 1, 62, "DefendHornersBase"),
    78: ("trouble_in_paradise", 2, 15, "DestroyTaldarimMothership"),
    79: ("night_terrors", 1, 94, "ExtractTerrazine"),
    80: ("flashpoint", 1, 6, "SearchCoordinates"),
    82: ("dark_skies", 1, 2, "DefeatTheDeathFleet"),
    83: ("end_game", 1, 1326704470, "KillDavis"),
}


def inspect_map(folder, mission):
    name, owner, base_id, objective = CANDIDATES[mission]
    mp = MPQArchive(str(folder / f"ap_{name}.SC2Map"), listfile=False)
    script = mp.read_file("MapScript.galaxy").decode("utf-8-sig").replace("\r", "")
    local = mp.read_file(r"zhCN.SC2Data\LocalizedData\GameStrings.txt").decode("utf-8-sig")
    title = re.search(r"^DocInfo/Name=(.+)$", local, re.M).group(1).strip()
    units = ET.fromstring(mp.read_file("Objects")).findall(".//ObjectUnit")
    references = {}
    wins = []
    for func, body in re.findall(r"^bool gt_(\w+?)_Func \([^\n]*\) \{(.*?)^\}", script, re.S | re.M):
        for uid in set(re.findall(r"UnitFromId\(\s*(\d+)\s*\)", body)):
            references.setdefault(uid, []).append(func)
        if "collectLocationUpdateObjective(lib5BD4895D_gv_aP_Core_locationVictory)" in body:
            wins.append(func)
    roster = {}
    for unit in units:
        if unit.get("Player") != str(owner):
            continue
        uid = unit.get("Id")
        roster.setdefault(unit.get("UnitType"), []).append({
            "id": int(uid), "point": unit.get("Position"), "referenced_by": references.get(uid, [])
        })
    if [u["id"] for u in roster.get("AP_CommandCenter", [])] != [base_id] or not roster.get("AP_SCV"):
        raise ValueError(f"{title} starting base or owner changed")
    if len(wins) != 1 or not re.search(
        rf"associateObjectiveWithLocation\(gv_objective_?{objective},\s*lib5BD4895D_gv_aP_Core_locationVictory\)",
        script, re.I
    ):
        raise ValueError(f"{title} victory chain changed, review manually")
    if script.count("SpireNovaTakeBase();") != 1 or "SpireNovaBaseReady" not in script:
        raise ValueError(f"{name}: missing race handoff")
    if "gf_SetNovaHeroUnit(" in script or "gf_SetHeroPanelUnit(1, gv_nova," in script:
        raise ValueError(f"{name}: default hero still active")
    if "SpireCheckBase" in script or "SpireTest" in script:
        raise ValueError(f"{name}: unexpected debug triggers")
    if re.search(r'"AP_(?:Stalker|Immortal)"', script):
        raise ValueError(f"{name}: non-campaign unit in race conversion")
    for expected in ('"AP_StalkerShakuras"', '"AP_ImmortalAiur"'):
        if expected not in script:
            raise ValueError(f"{name}: missing campaign unit {expected}")
    if mission == 78:
        def actions(trigger):
            return re.search(r"^bool gt_" + trigger + r"_Func [^\n]+\{(.*?)^\}", script, re.S | re.M)[1]
        init = actions("Initialization")
        if re.findall(r"TriggerExecute\(gt_(StartAI|IntroQ|Stage1Start|MidSetup|MidCleanup|Stage2Start),", init) != [
                "StartAI", "MidSetup", "MidCleanup", "Stage2Start"]:
            raise ValueError("Paradise must initialize the full base before starting defense")
        if "SpireNovaDeploy(" in script or "TriggerAddEventUnitDied(gt_DefeatNovaDead," in script:
            raise ValueError("Paradise squad still active")
        stage = actions("Stage2Start")
        for marker in ("SpireNovaTakeBase();", "gv_activePhase = 2;", "gt_ObjectiveDestroyShieldProjectorsCreate,",
                       "gt_ObjectiveCivilianCenterMustSurviveCreate,", "gt_ObjectiveDestroyRemainingZergHatcheriesCreate,",
                       "TimerStart(gv_defenseModeTimer,",
                       "gt_ZergAttackWaves,", "gf_AP_Player_findPrimaryTownHall("):
            if stage.count(marker) != 1:
                raise ValueError("Paradise defense missing: " + marker)
        bonus = actions("ObjectiveDestroyRemainingZergHatcheriesCreate")
        if bonus.count("associateObjectiveWithLocation(gv_objectiveDestroyRemainingZergHatcheries,") != 6:
            raise ValueError("Missing Paradise hatchery checkpoints")
    if mission == 76:
        dominion = {u.get("Id"): u.get("UnitType") for u in units if u.get("Player") == "2"}
        transferred = re.findall(r'SpireDomTake\(UnitFromId\((\d+)\), "(\w+)"', script)
        if len(transferred) != len(dominion) or dict(transferred) != dominion:
            raise ValueError("Dominion transfer no longer matches the starting base")
        minerals = re.findall(r"SpireDomFields\[\d+\] = (\d+);", script)
        fields = {u.get("Id") for u in units if u.get("UnitType") == "MineralField"}
        if len(set(minerals)) != 6 or not set(minerals) <= fields or list(dominion.values()).count("Refinery") != 2:
            raise ValueError("Dominion harvesting targets changed")
        if "TriggerAddEventUnitDied(gt_AlliedUnitsLostTracker," in script:
            raise ValueError("Unit losses should not be tracked")
        for check in ('(4, "AP_Medivac"', '(4, "AP_WarpPrism"', 'SpireDomTumor(Point(',
                      "gv_alliedStructuresLost <= 16", "gv_objectiveBuildingDeathCount, 16, true", "gv_objectiveBuildingDeathCount > 16",
                      "gv_objectiveBuildingDeathCount <= 16", "EventUnit() != SpireDominionHQ", "UnitGroupHasUnit(SpireDominionBuildings, EventUnit())",
                      "TriggerAddEventTimer(gt_VictoryDefendHornersBaseCompleted, gv_missionTimer)"):
            if check not in script:
                raise ValueError(f"Missing defense condition: {check}")
    if mission == 79:
        for marker, expected in (("SpirePauseField(true)", 2), ("SpirePauseField(false)", 3),
                                 ("SpireNovaMoveParty(PointFromId", 4)):
            if script.count(marker) != expected:
                raise ValueError(f"{name}: {marker}")
    return dict(mission=mission, title=title, map=name, start_owner=owner, units=roster,
                victory_trigger=wins[0], victory_objective=objective,
                has_race_override="overridePlayerRace" in script,
                uses_nova_faction="setPlayerFaction(gv_pLAYER_01_USER, lib5BD4895D_gv_aP_Core_Faction_NOVA)" in script)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maps", type=Path, default=Path(__file__).resolve().parents[2] / "Maps/SlayZhCNRuntime/NCO")
    args = parser.parse_args()
    print(json.dumps([inspect_map(args.maps, mid) for mid in CANDIDATES], ensure_ascii=False, indent=2))
