"""Suspend field progression while the Night Terrors party is underground."""
import re

# Inject once, before all includes in APRogue. Normally these clock reads
# are identical to the native ones, including in other NCO missions.
_HEADER = """bool SpireNightMap = false;
bool SpireNightPaused = false;
fixed SpireNightStarted = 0.0;
fixed SpireNightSpent = 0.0;

fixed SpireFieldTime () {
    if (SpireNightPaused) { return SpireNightStarted - SpireNightSpent; }
    return GameGetMissionTime() - SpireNightSpent;
}

int SpireFieldClock () {
    if (SpireNightMap) { return c_timeAI; }
    return c_timeGame;
}

void SpirePauseField (bool pause) {
    if (pause == SpireNightPaused) { return; }
    if (pause) { SpireNightStarted = GameGetMissionTime(); }
    else { SpireNightSpent += GameGetMissionTime() - SpireNightStarted; }
    SpireNightPaused = pause;
}
"""

# Exclude native campaign libraries, the support UI and the connection watchdog.
_SCRIPTS = set("""
APAdaptedCoop APLastBastion APBossMutations APRogueCoop APRogueCoopExtra
APRogueFastDelivery APRogueEraUnchanged APRogueDehakaModules APRogueImperial
APRogueMengsk APRogueMengskStatecraft APRogueNovaRomance APRogueRelicExpansion
APRogueStukov SlayStukovCompat SlayStukovHeart SlayStukovHeartEvents
SpireVoidCurse SpireEconomy
""".split())
MEMBERS = {"Base.SC2Data/APRogue.galaxy"} | {
    f"Base.SC2Data/Scripts/{name}.galaxy" for name in _SCRIPTS
}
_EVENTS = re.compile(
    r"APRG_(?:Death|Tick|KillTrackerDamage|FastBoonTick|OccasionalBlessing|NewBoon\w+|"
    r"ResourceSwap|MercenaryDamage|ReflectiveArmor|TorrasqueDamage|DefenderDamage|"
    r"HydraStorms|CorrosiveClaws|BansheeSwarm|ArchonCannons|EnhancedControl|"
    r"Coop\w+|Extra\w+|Relic\w+|Variety\w+|Horde\w+|Cloning|ForcedVariety|"
    r"WarpBirth\w+|ProductionCreated)_Func|APCM4_\w+|APBM_(?:Death|Tick|SpawnNow)|SpireVoidPulse"
)


def _guard(match):
    name = match[1]
    if not _EVENTS.fullmatch(name):
        return match[0]
    # A wrapper keeps declarations at the beginning of each Galaxy function.
    original = "SpireField_" + name
    return (f"bool {original}(bool a, bool b);\n"
            f"bool {name}(bool a, bool b) {{\n"
            f"    if (SpireNightPaused) {{ return false; }}\n"
            f"    return {original}(a, b);\n"
            "}\n" + match[0].replace(name, original, 1))


def adapt(name, data):
    if name not in MEMBERS:
        return data
    text = data.decode("utf-8")
    text = text.replace("GameGetMissionTime()", "SpireFieldTime()")
    # SC2 freezes AI time on both cave entries. Leave protocol and initial
    # load timeouts on the native clock so the initial pause cannot deadlock.
    def clock(match):
        if any(key in match[0] for key in ("InitTick", "Bootstrap", "Watchdog")):
            return match[0]
        return match[0].replace("c_timeGame", "SpireFieldClock()")
    text = re.sub(r"(?:TriggerAddEventTimePeriodic|TimerStart|Wait)\([^;\n]*\bc_timeGame\)", clock, text)
    text = re.sub(r"(?m)^bool (\w+)\s*\(bool \w+,\s*bool \w+\)\s*\{", _guard, text)
    if name == "Base.SC2Data/APRogue.galaxy":
        text = _HEADER + text.lstrip("\ufeff")
    return text.encode("utf-8")
