"""Nightmare pickup effects. Caller owns the inventory transaction."""
import random
from slay_expedition import records
from slay_performance import invalidate


def candidates(s,c):
    from slay_commanders import definition, starting_units, BROOD_WAR_MERCS
    from slay_relic_expansion import gift_structures, units
    from slay_unit_removal import choices
    if not getattr(c,"slay_state_loaded",False) or not s.state_ready(c):
        return []
    if s.state(c).get("rooms",{}).get("unit_removal",{}).get("sacrifice"):
        return []
    commander=definition(c)
    exclude=gift_structures(s) | set(BROOD_WAR_MERCS) | set(s.PROTOSS_MERCENARY_ITEMS)
    if commander:exclude.update(starting_units(commander))
    if c.slay_config.get("commander_id")=="dehaka":
        from slay_dehaka_genetics import starting_units as primal_starters
        exclude.update(row["item"] for row in primal_starters())
    table=s._item_table()
    owned=set(units(s,c))
    return [n for n in choices(s,c) if n in owned and n not in exclude
            and not s._is_mercenary_unit(n,table.get(n))
            and n not in ("SCV","Drone","Probe","Overlord","Medic","Medivac","Observer","Warp Prism","Overseer","Hercules","Imperial Witness")]


def eligible(s,c,effect):
    return (c.slay_config.get("nightmare") and effect not in records(s,c).get("seven_pickups",{})
            and (effect!="nm_65" or bool(candidates(s,c))))


def acquired(s,c,effect):
    from slay_adventure_gear import gear, add_gear, catalog_entry
    from slay_relic_rewards import pool
    from slay_events import discard_item, loss_pool
    if not eligible(s,c,effect):return
    rng=random.Random(f"{c.slay_config.get('run_seed')}:seven:{effect}")
    log=records(s,c).setdefault("seven_pickups",{})[effect]={"grants":[]}
    if effect=="nm_65":
        from slay_unit_removal import consume_unlock
        selected=rng.choice(candidates(s,c))
        consume_unlock(s,c,selected)
        log["unit"]=selected
        s.state(c)["rooms"]["unit_removal"]["sacrifice"]=selected
        invalidate(c)
        return
    count=2
    ranks=(3,4)
    if effect=="nm_66":
        removed=[]
        for key in list(gear(s,c)["relics"]):
            row=catalog_entry("relic::"+key)
            if (row.get("quality")==1 and not row.get("initial_only") and
                not row.get("mechanics",{}).get("commander_relic") and
                key in loss_pool(s,c,"relic") and discard_item(s,c,"relic",key)):
                removed.append(key)
        log["removed"]=removed
        count=max(1,len(removed))
        ranks=(2,3) if removed else (2,)
    invalidate(c)
    options=[n for tier in ranks for n in pool(s,c,quality=tier) if effect=="nm_54" or n.startswith("nm_")]
    rng.shuffle(options)
    for key in options:
        if len(log["grants"])>=count:break
        if add_gear(s,c,"relic::"+key):
            log["grants"].append(key)
            invalidate(c)
