"""1.3.0 compatibility fixes, independent of upstream economy and difficulty."""
CRUCIBLE = {'tower_defense', 'drakken_laser_drill_enemy', 'viking_raids', 'dark_templar', 'odin_delayed_assault', 'enemy_spear_of_adun', 'diamondback_wanderers', 'heroes_of_the_storm', 'marauder_kill_teams', 'nuclear_structures', 'hybrid_research', 'another_gorgon_mutation', 'torrasque', 'taldarim_reinforcements', 'leviathan_outside_base', 'true_golden_armada', 'zagaras_banelings', 'combined_raids', 'drop_pods', 'brakk_primal_army', 'hellion_run_by', 'purifier', 'golden_armada', 'nexus_shield', 'heavily_defended_drakken_laser_drill', 'raynors_raiders', 'tosh_and_his_boys', 'point_defense_drones', 'conga_line', 'dehakas_pack'}

def coop_exclusions(name):
    # Shared by route generation, saved-node activation and future-node rerolls.
    base = str(name).split(" (", 1)[0].strip().casefold()
    if base == "haven's fall":
        return {"coop_black_fog"}
    if base in {"waking the ancient", "welcome to the jungle"}:
        return {"coop_lazy_workers"}
    return set()

def exclusions(name, timed_defense=False, island=False):
 name=str(name).casefold().split(' (')[0].strip()
 bad=coop_exclusions(name)
 if name.startswith('the crucible'):bad.update(CRUCIBLE)
 if name in ('evacuation','the evacuation'):bad.add('nuclear_annihilation')
 if name.startswith("templar's charge"):bad.add('nydus_worms')
 if timed_defense:bad.update(('point_defense_drones','hybrid_research'))
 return bad,({'covert_assistance'} if island else set())

def install(s):
 old_flags=s.mission_flags_for_mission
 def flags(ctx,mid):
  value=old_flags(ctx,mid);data=s.node(ctx,int(mid)) or {};name=s._mission_base_name(data.get('mission_name','')).casefold()
  # The existing any-player-picker compatibility bit also repairs Nafash's
  # corpse: its native region trigger otherwise demands the replaced hero handle.
  return value | {'all-in':8,'domination':268435456,'harvest of screams':268435456,'engine of destruction':536870912,"devil's playground":1073741824}.get(name,0)
 s.mission_flags_for_mission=flags
 old_mut=s._mutation_allowed_for_mission;old_bless=s._blessing_allowed_for_mission
 def allowed(ctx,mid,effect):
  data=s.node(ctx,int(mid)) or {};name=s._mission_base_name(data.get('mission_name',''))
  return effect not in exclusions(name,data.get('timed_defense',False))[0] and old_mut(ctx,mid,effect)
 def blessing(ctx,mid,effect):
  data=s.node(ctx,int(mid)) or {};name=s._mission_base_name(data.get('mission_name',''))
  return not (effect=='covert_assistance' and name.casefold() in s.ISLAND_MISSION_NAMES) and old_bless(ctx,mid,effect)
 s._mutation_allowed_for_mission=allowed;s._blessing_allowed_for_mission=blessing
