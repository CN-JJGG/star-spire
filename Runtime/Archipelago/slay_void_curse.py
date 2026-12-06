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

def void_factions(s, ctx, mid):
    node = s.node(ctx, mid) or {}
    if int(node.get("act", 0)) < 2:
        return None
    from worlds.sc2.mission_tables import lookup_id_to_mission
    mission = lookup_id_to_mission.get(int(node.get("launch_mission_id", mid)))
    return VOID_FACTIONS.get(mission.map_file if mission else "", "A" * 15)
