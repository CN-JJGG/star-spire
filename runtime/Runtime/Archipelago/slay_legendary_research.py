"""Unit-bound legendary research and its original battle effect identities."""
import json
from pathlib import Path
from functools import lru_cache

ROWS = json.loads(Path(__file__).with_suffix(".json").read_text("utf-8"))
BY_EFFECT = {spec["effect"]: name for name,spec in ROWS.items()}
AIUR = BY_EFFECT["aiur_baneling_launcher"]
RETIRED = set(BY_EFFECT) | {"aiur_baneling_launcher_mk2", "aiur_baneling_launcher_mk3"}

@lru_cache(maxsize=None)
def parents(s,name):
    values=ROWS[name]["parents"]
    if values==["@defense"]:
        from slay_commanders import RACIAL_DEFENSES
        return tuple(sorted(set(s.DEFENSIVE_STRUCTURE_ITEMS).union(*RACIAL_DEFENSES.values(),
            ("Planetary Fortress","Perdition Turret","Devastator Turret","Infested Bunker","Infested Missile Turret","Khaydarin Monolith"))))
    if values==["@infantry"]:
        return ("Marine","Firebat","Medic","Marauder","Reaper","Ghost","Spectre","HERC","Dominion Trooper")
    return tuple(values)

def eligible_grants(s,ctx,names):
    from slay_local_item_ids import REMOVED_RESEARCH_MODIFIERS
    names=[name for name in names if name not in REMOVED_RESEARCH_MODIFIERS]
    from slay_zerg_research import ROWS as zerg_rows
    from slay_zerg_research import PERCEPTION
    if PERCEPTION in names:
        from slay_commanders import allowed_for_config
        if not allowed_for_config(s,ctx.slay_config,PERCEPTION):
            names=[n for n in names if n!=PERCEPTION]
    if not any(name in ROWS or name in zerg_rows for name in names):
        return names
    from slay_balance import associated
    owned={n for n,count in s._logic_owned_item_counts(ctx).items() if count>0}
    owned.update(n for n,count in s.state(ctx).get('purchases',{}).items() if count>0)
    family=associated(s,owned.union(names))
    return [n for n in names if (n not in ROWS or family.intersection(parents(s,n)))
            and (n not in zerg_rows or not zerg_rows[n]["parents"] or family.intersection(zerg_rows[n]["parents"]))]

def active(s,ctx):
    from slay_run_options import disabled_items
    disabled=set(disabled_items(s,ctx))
    counts=s._logic_owned_item_counts(ctx)
    return {row["effect"]: counts[name] for name,row in ROWS.items() if counts.get(name,0)>0 and name not in disabled}

def migrate(s,ctx,gear):
    old={item for item in gear.get("relics",()) if item in RETIRED or item in ROWS}
    if not old:
        return
    state=s.state(ctx)
    counts=state.setdefault("purchases",{})
    for effect in old:
        rank=1
        if effect in ROWS:
            name=effect
        elif effect.startswith("aiur_baneling_launcher"):
            rank={"aiur_baneling_launcher_mk2":2,"aiur_baneling_launcher_mk3":3}.get(effect,1)
            name=AIUR
        else:
            name=BY_EFFECT[effect]
        counts[name]=max(counts.get(name,0),rank)
        gear.get("relic_effect_ownership",{}).pop(effect,None)
    gear["relics"]=[n for n in gear["relics"] if n not in old]
    # Older relic grants recorded boon_* in permanent_boons. Leaving those
    # behind re-enables the effect even when the research is disabled.
    aliases=old | {ROWS[n]["effect"] for n in old if n in ROWS}
    for track in ("permanent_blessings","permanent_boons"):
        if track in state:
            state[track]=[n for n in state[track] if n not in aliases]
    for mission in state.get("rooms",{}).get("expedition",{}).get("gear_missions",{}).values():
        if "sources" in mission:
            mission["sources"]=[r for r in mission["sources"] if r["name"].removeprefix("relic::") not in aliases]
    from slay_performance import invalidate
    invalidate(ctx)
    s._persist_state(ctx)
