"""Campaign player slots named in map scripts and localized MapInfo player names.
A denotes a generic or Aiur slot; existing specialized units keep their identity there.
"""
VOID_FACTIONS = {
    "ap_amon_s_reach": "AAAANAAAAAAAAAA",
    "ap_dark_skies": "AAATAAAAAAAAAAA",
    "ap_enemy_within": "ANAAAAAAAAAAAAA",
    "ap_evil_awoken": "ATAAAAAAAAAAAAA",
    "ap_forbidden_weapon": "ATTAAAATAAAAAAA",
    "ap_ghosts_in_the_fog": "ATTTTTAAAAAAAAA",
    "ap_hand_of_darkness": "AAAAAAAAAATAAAA",
    "ap_harbinger_of_oblivion": "AATAAAAAAAAAAAA",
    "ap_harvest_of_screams": "AANNNNAAAAAAAAA",
    "ap_last_stand": "NAAAAAAAAAAAAAA",
    "ap_maw_of_the_void": "ATTTAAAAAAAAAAA",
    "ap_night_terrors": "ATATAAAAAAAAAAA",
    "ap_phantoms_of_the_void": "AATTTAAAAAAAAAA",
    "ap_purification": "AAAAAPPPPAAAAAA",
    "ap_rak_shir": "ATTTTAAAAAAAAAA",
    "ap_salvation": "AAAAAATNPAAAAAA",
    "ap_shoot_the_messenger": "ANNNAAAAAAAAAAA",
    "ap_smash_and_grab": "AATTTTAAAAAAAAA",
    "ap_steps_of_the_rite": "ATTTTAAAAATAAAA",
    "ap_supernova": "ATTTAAAAAAAAAAA",
    "ap_temple_of_unification": "ATAAAAAAAAAAAAA",
    "ap_the_dig": "ATTTTTAAAAAAAAA",
    "ap_the_growing_shadow": "AAAAANAAAAAAAAA",
    "ap_the_host": "AAAAAAANTPAAAAA",
    "ap_the_infinite_cycle": "AAATAAAAAAAAAAA",
    "ap_trouble_in_paradise": "AAAATAAAAAAAAAA",
    "ap_welcome_to_the_jungle": "ATTTAAAAAAAAAAA",
}

VOID_ADAPTIVE_WAVE_MAPS = frozenset({
    "ap_dark_skies",
    "ap_the_crucible",
    "ap_in_utter_darkness",
    "ap_last_stand",
    "ap_into_the_void",
    "ap_the_essence_of_eternity",
    "ap_amon_s_fall",
})


def _void_curse_config(s, ctx, mid):
    node = s.node(ctx, mid) or {}
    act = int(node.get("act", 0))
    if getattr(ctx,'slay_config',{}).get('nightmare'):
        from slay_boss_factors import nightmare_act
        act = nightmare_act(node,ctx.slay_config)
        if act == 2 and (node.get('boss') or node.get('high_risk')):
            act = 3
    if act < 2:
        return None
    from worlds.sc2.mission_tables import lookup_id_to_mission

    mission = lookup_id_to_mission.get(int(node.get("launch_mission_id", mid)))
    map_file = mission.map_file if mission else ""
    factions = VOID_FACTIONS.get(map_file, "A" * 15)
    adaptive = act >= 3 and map_file in VOID_ADAPTIVE_WAVE_MAPS
    return factions, act, adaptive


def void_factions(s, ctx, mid):
    """Keep the faction lookup available to older launcher modules."""
    config = _void_curse_config(s, ctx, mid)
    return config[0] if config else None


def void_curse_command(s, ctx, mid):
    config = _void_curse_config(s, ctx, mid)
    if config is None:
        return None
    factions, act, adaptive = config
    return f"?SlayHelp voidcurse {factions} {act} {int(adaptive)}"
