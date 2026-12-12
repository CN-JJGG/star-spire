"""Stukov recruitment, permanent cultures and their out-of-mission cost."""
from functools import lru_cache

TERRAN = ("Marine", "Marauder", "HERC", "Diamondback", "Goliath", "Reaper", "Vulture",
          "Raven", "Battlecruiser", "Banshee", "Liberator", "Thor", "Siege Tank")
ZERG = ("Zergling", "Roach", "Baneling", "Aberration", "Swarm Host", "Infestor", "Mutalisk",
        "Corruptor", "Scourge", "Brood Queen", "Defiler", "Overseer", "Brood Lord")
GRAFT_RECRUITS = ("Ghost", "Hellion", "Cyclone", "Viking", "Hydralisk", "Ultralisk", "Widow Mine", "Science Vessel", "Hercules", "Viper")
UNIT = "stukov_heart::unit::"

INFESTED_GHOST = "stukov_heart::mercenary::InfestedGhost"
WILD_HOSTS = {
    "camp": UNIT + "WildKarak",
    "camp_quillgor": UNIT + "WildQuillgor",
    "camp_mitoscarab": UNIT + "WildMitoscarab",
    "camp_scantipede": UNIT + "WildScantipede",
    "camp_ravasaur": UNIT + "WildRavasaur",
    "camp_matriarch": UNIT + "WildMatriarch",
    "camp_ashworm": UNIT + "WildAshWorm",
}
NEW_INFECTED_HOSTS = {
    "ghost": INFESTED_GHOST,
    "hellbat": UNIT + "InfestedHellbat",
    "cyclone": UNIT + "InfestedCyclone",
    "viking": UNIT + "InfestedViking",
}
CIVILIAN = UNIT + "StukovCivilian"
COLONY = UNIT + "SICivilianStructure"
BUILDINGS = ("Bunker", "Missile Turret", "Spine Crawler", "Spore Crawler", "Infested Bunker",
             "Infested Missile Turret", COLONY)
CULTURES = {
    INFESTED_GHOST: "Ghost", NEW_INFECTED_HOSTS["hellbat"]: "Hellion",
    NEW_INFECTED_HOSTS["cyclone"]: "Cyclone", NEW_INFECTED_HOSTS["viking"]: "Viking",
    "Infested Bunker": "Bunker", "Infested Missile Turret": "Missile Turret",
    "Infested Marine": "Marine", UNIT+"InfestedMarauder": "Marauder", UNIT+"InfestedHERC": "HERC",
    "Infested Diamondback": "Diamondback", "Bullfrog": "Diamondback", UNIT+"InfestedGoliath": "Goliath",
    UNIT+"InfestedReaper": "Reaper", UNIT+"InfestedVulture": "Vulture", UNIT+"InfestedRaven": "Raven",
    UNIT+"InfestedBattlecruiser": "Battlecruiser", "Infested Banshee": "Banshee",
    "Infested Liberator": "Liberator", UNIT+"InfestedThor": "Thor", "Infested Siege Tank": "Siege Tank",
}
ADVANCED = frozenset((*CULTURES, CIVILIAN, COLONY))
START = ("Marine", CIVILIAN, "Zergling", "Infestor", "Overseer")
DEFENSES = ("Bunker", "Spine Crawler", COLONY)

@lru_cache(maxsize=1)
def mercenaries():
    from slay_stukov_heart_products import specs, retired_product
    common={"Infested Medics", "Infested Siege Breakers", "Infested Dusk Wings"}
    return common | frozenset(n for n,r in specs().items()
            if r["kind"]=="mercenary" and not retired_product(n) and not r.get("development_only"))

def protected(s,ctx,name):
    from slay_commanders import recruitment_id, raynor_permissions, imperial_permissions, BROOD_WAR_MERCS
    cid=recruitment_id(ctx.slay_config)
    from slay_balance import advanced
    if name in s._item_table() and advanced(s,name) and name!="Brood Queen":return True
    if name in ADVANCED or name in mercenaries():return True
    if cid=="mengsk":return name in imperial_permissions()
    if cid=="raynor":return name in raynor_permissions(s)
    return cid=="kerrigan" and name in BROOD_WAR_MERCS

def status(s,ctx):
    from slay_commanders import data
    counts=s._logic_owned_item_counts(ctx)
    ledger=data(s,ctx).get("cultures",[])
    capacity=sum(counts.get(n,0)>0 for n in (*ZERG,*BUILDINGS))
    return counts, len(ledger), capacity, 100+25*len(ledger)

def infect(s,ctx,name,quote):
    from slay_commanders import data,recruitment_id
    from slay_expedition import transaction
    from slay_features import award
    if recruitment_id(ctx.slay_config)!="stukov" or name not in CULTURES:return False
    def purchase():
        owned,used,capacity,price=status(s,ctx)
        ledger=data(s,ctx).setdefault("cultures",[])
        if (name in ledger or owned.get(name) or not owned.get(CULTURES[name])
                or price!=quote or used>=capacity or __import__("slay_mengsk_statecraft").spending_power(s, ctx) < price):return False
        state=s.state(ctx)
        before=state.get("purchases",{}).get(name,0)
        award(s,ctx,[name])
        if state.get("purchases",{}).get(name,0)!=before+1:raise ValueError("感染单位未能解锁")
        state["spent"]=state.get("spent",0)+price
        ledger.append(name)
        return True
    return transaction(s,ctx,purchase)
