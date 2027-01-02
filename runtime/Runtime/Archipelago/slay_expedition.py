from slay_performance import module_read
"""Adventure rules layered on the native AP mission, item and shop systems.

Route nodes keep real AP mission identities. Noncombat nodes reserve an unused
mission slot but never launch that map or send its location checks.
"""
import copy
import random
from collections import Counter

MODE = 'expedition'
ROOM_NAMES = {'gift': ('Initial Gift', '初始馈赠'), 'merchant': ('Mysterious Merchant', '神秘小贩站'),
              'mystery': ('Unknown Encounter', '随机事件'), 'chest': ('Supply Cache', '军需补给点'), 'event': ('Unknown Signal', '未知信号点')}
UNIT_CATEGORIES = {'Terran Units', 'Zerg Units', 'Protoss Units', 'Defensive Structures & Detectors'}
REWARD_CATEGORIES = UNIT_CATEGORIES | {'Terran Upgrades', 'Zerg Upgrades', 'Protoss Upgrades', 'General Upgrades'}


# Shared Adventure/Standard tiers from the designer-approved first worksheet.
SEAN_DIFFICULTY = {
    30: 0, 142: 0, 143: 0,
    2: 0, 86: 0, 87: 0,
    54: 0, 190: 0, 191: 0,
    18: 1, 118: 1, 119: 1,
    32: 1, 147: 1, 146: 1,
    17: 1, 116: 1, 117: 1,
    37: 1, 156: 1, 157: 1,
    42: 1, 166: 1, 167: 1,
    20: 1, 123: 1, 122: 1,
    13: 1, 108: 1, 109: 1,
    8: 1, 98: 1, 99: 1,
    36: 1, 154: 1, 155: 1,
    33: 1, 148: 1, 149: 1,
    3: 1, 89: 1, 88: 1,
    65: 1, 212: 1, 213: 1,
    23: 1, 128: 1, 129: 1,
    50: 2, 182: 2, 183: 2,
    57: 2, 196: 2, 197: 2,
    56: 2, 194: 2, 195: 2,
    4: 2, 90: 2, 91: 2,
    24: 2, 130: 2, 131: 2,
    5: 2, 93: 2, 92: 2,
    55: 2, 192: 2, 193: 2,
    58: 2, 198: 2, 199: 2,
    7: 2, 96: 2, 97: 2,
    10: 2, 102: 2, 103: 2,
    39: 2, 160: 2, 161: 2,
    34: 2, 151: 2, 150: 2,
    44: 2, 170: 2, 171: 2,
    6: 2, 94: 2, 95: 2,
    9: 2, 100: 2, 101: 2,
    14: 2, 111: 2, 110: 2,
    26: 2, 134: 2, 135: 2,
    51: 2, 184: 2, 185: 2,
    19: 3, 120: 3, 121: 3,
    63: 3, 208: 3, 209: 3,
    38: 3, 158: 3, 159: 3,
    61: 3, 204: 3, 205: 3,
    48: 3, 178: 3, 179: 3,
    43: 3, 168: 3, 169: 3,
    47: 3, 176: 3, 177: 3,
    68: 3, 218: 3, 219: 3,
    28: 3, 139: 3, 138: 3,
    40: 3, 162: 3, 163: 3,
    25: 3, 132: 3, 133: 3,
    59: 3, 200: 3, 201: 3,
    64: 3, 210: 3, 211: 3,
    60: 3, 202: 3, 203: 3,
    107: 3, 12: 3, 106: 3,
    67: 3, 216: 3, 217: 3,
    66: 3, 214: 3, 215: 3,
    11: 3, 104: 3, 105: 3,
    70: 4, 222: 4, 223: 4,
    49: 4, 180: 4, 181: 4,
    29: 4, 140: 4, 141: 4,
    71: 4, 224: 4, 225: 4,
    72: 4,
    73: 4,
    74: 4,
}
INTRO_MISSION_IDS = frozenset({30, 142, 143, 2, 86, 87, 54, 190, 191})
ROUTE_FLOORS = 10
POOL_SCHEME = 'sean_progressive_v2'
ACT_DIFFICULTIES = ((0, 1, 2), (2, 3), (3, 4))
DIFFICULTY_ACT_TITLES = (('Imperial Dominion','帝国领域'),('Fringe Sector','边缘星区'),('Protoss Lands','星灵之地'),('Dark Void','黑暗虚空'))

def draw_pool(mission):
    return 3 if mission.get('id',mission.get('mission_id')) in (70,222,223) else mission['pool']


class SequentialDifficultyPool:
    """Draw map families without replacement, ascending only after exhaustion.

    Each act owns its deck. Race variants never count as additional maps.
    Capacity-constrained runs can fill within a tier after its distinct maps
    are exhausted. Once a higher tier starts, lower tiers never return.
    """
    def __init__(self, tiers, minimum_draws=None):
        self.tiers = tuple(tiers)
        self.floor = self.tiers[0]
        self.drawn = set()
        self.counts = Counter()
        self.minimum_draws = minimum_draws or {}

    def pool(self, missions, row_maps=()):
        legal = [m for m in missions if draw_pool(m) in self.tiers and draw_pool(m) >= self.floor
                 and m['short_name'] not in row_maps]
        if self.counts[self.floor] < self.minimum_draws.get(self.floor, 0):
            current = [m for m in legal if draw_pool(m) == self.floor]
            fresh = [m for m in current if m['short_name'] not in self.drawn]
            return fresh or current
        fresh = [m for m in legal if m['short_name'] not in self.drawn]
        if fresh:
            tier = min(draw_pool(m) for m in fresh)
            self.floor = tier
            return [m for m in fresh if draw_pool(m) == tier]
        if not legal:
            return []
        tier = max(draw_pool(m) for m in legal)
        self.floor = tier
        return [m for m in legal if draw_pool(m) == tier]

    def commit(self, mission):
        self.drawn.add(mission['short_name'])
        self.counts[draw_pool(mission)] += 1


def act_titles(config, legacy):
    return DIFFICULTY_ACT_TITLES if config.get('mission_pool_scheme') == POOL_SCHEME else legacy

class RouteKind(str):
    """Generation-only annotations; final route edges carry the restriction."""
    def __new__(cls, kind, band=0, role=''):
        value=super().__new__(cls,kind);value.band=band;value.role=role;value.route_x=.5
        return value


def route_rows(rng, settings, multi_race):
    """Spread ten services over six floors, with 2-4 services on every path.

    Two single-floor service choices and two two-floor detours are separated
    by battle floors. Inside each detour a path can visit at most one service.
    """
    blocks=['anchor','anchor','detour','detour'];rng.shuffle(blocks)
    gaps=[0,1,1,1,0];gaps[rng.randrange(5)]+=1
    templates=[];band=0
    for index,block in enumerate(blocks):
        for _ in range(gaps[index]):
            width=rng.choice((2,2,3)) if multi_race else rng.choice((1,1,2))
            templates.append([RouteKind('battle') for _ in range(width)])
        if block=='anchor':templates.append([RouteKind('service'),RouteKind('service')])
        else:
            band+=1
            templates.append([RouteKind('battle',band,'early'),RouteKind('service',band,'early')])
            templates.append([RouteKind('battle',band,'late'),RouteKind('service',band,'late'),RouteKind('service',band,'late')])
    for _ in range(gaps[-1]):
        width=rng.choice((2,2,3)) if multi_race else rng.choice((1,1,2))
        templates.append([RouteKind('battle') for _ in range(width)])
    # Keep the established 4 supply / 4 signal / 2 hidden offers. Different
    # kinds share a fork; the hidden offers are placed in separate segments.
    remaining={'chest':4,'event':4,'mystery':2}
    cells=[(i,j) for i,row in enumerate(templates) for j,k in enumerate(row) if k=='service']
    segments=[]
    for i,j in cells:
        k=templates[i][j];segment=('band',k.band) if k.band else ('anchor',i)
        if segment not in segments:segments.append(segment)
    placed={};hidden_segments=set();hidden_halves=set()
    def fill(index):
        if index==len(cells):return True
        i,j=cells[index];marker=templates[i][j]
        segment=('band',marker.band) if marker.band else ('anchor',i)
        half=segments.index(segment)//2
        options=list(remaining);rng.shuffle(options)
        for kind in options:
            if not remaining[kind] or kind in [v for (r,_),v in placed.items() if r==i]:continue
            if kind=='mystery' and (segment in hidden_segments or half in hidden_halves):continue
            placed[i,j]=kind;remaining[kind]-=1
            if kind=='mystery':hidden_segments.add(segment);hidden_halves.add(half)
            if fill(index+1):return True
            if kind=='mystery':hidden_segments.remove(segment);hidden_halves.remove(half)
            remaining[kind]+=1;del placed[i,j]
        return False
    if not fill(0):raise ValueError('Cannot distribute Adventure service types.')
    rows=[];detour_sides={}
    for i,row in enumerate(templates):
        values=[RouteKind(placed.get((i,j),str(k)),k.band,k.role) for j,k in enumerate(row)]
        rng.shuffle(values)
        marker=values[0]
        if marker.band:
            side=detour_sides.setdefault(marker.band,rng.randrange(2))
            # The early service and late battle share an outside lane.
            # The battle sits in the middle, so its three choices stay local.
            battles=[k for k in values if k=='battle']
            services=[k for k in values if k!='battle']
            if marker.role=='early':
                values=services+battles if side==0 else battles+services
                lanes=(0,1) if side==0 else (1,2)
            else:
                values=battles+services if side==0 else services+battles
                lanes=(0,1,2)
        else:lanes=(1,) if len(values)==1 else (0,2) if len(values)==2 else (0,1,2)
        for kind,lane in zip(values,lanes):kind.route_x=(lane+1)/4
        rows.append(values)
    return rows


def connect_route_rows(assigned, rng):
    """Planar local forks: cover each node without crossing or skipping lanes."""
    from itertools import combinations
    rows={}
    for position in sorted(assigned):rows.setdefault(position[0],[]).append(position)
    for row in rows.values():
        for pos in row:
            if len(row)==1:assigned[pos]['route_x']=.5
    for layer,sources in rows.items():
        targets=rows.get(layer+1,())
        if not targets:continue
        def crosses(edges):
            return any((a[1]-c[1])*(b[1]-d[1])<0 for (a,b),(c,d) in combinations(edges,2))
        band=assigned[sources[0]].get('service_band',0)
        detour=(band and assigned[sources[0]].get('service_role')=='early'
                and all(assigned[p].get('service_band')==band and assigned[p].get('service_role')=='late' for p in targets))
        if len(sources)==1 or len(targets)==1:
            edges={(a,b) for a in sources for b in targets}
        elif detour:
            edges={(a,b) for a in sources for b in targets
                   if not (assigned[a].get('room_type') and assigned[b].get('room_type'))}
        else:
            candidates=[(a,b) for a in sources for b in targets
                        if abs(assigned[a]['route_x']-assigned[b]['route_x'])<=.250001]
            options=[]
            for count in range(max(len(sources),len(targets)),len(candidates)+1):
                for choice in combinations(candidates,count):
                    if ({a for a,b in choice}!=set(sources) or {b for a,b in choice}!=set(targets)
                            or crosses(choice)):continue
                    cost=sum(abs(assigned[a]['route_x']-assigned[b]['route_x']) for a,b in choice)
                    options.append((cost,choice))
                if options:break
            if not options:raise ValueError('Cannot connect local Adventure lanes.')
            best=min(cost for cost,_ in options)
            edges=set(rng.choice([e for cost,e in options if cost==best]))
            # Occasional neighboring fork, never an all-to-all row.
            extras=[e for e in candidates if e not in edges and not crosses(edges|{e})
                    and sum(a==e[0] for a,b in edges)<2 and sum(b==e[1] for a,b in edges)<2]
            if extras and rng.random()<.22:edges.add(rng.choice(extras))
        if crosses(edges):raise ValueError('Crossed Adventure paths.')
        for src in sources:assigned[src]['next_positions']=sorted(b for a,b in edges if a==src)


def adventure_battle_pool(all_missions, allowed, used, excluded, row_maps, selected,
                          starting_race, act, local, lane, enemy_flag, lookup, state=None):
    """Strict act tiers; slots and physical launch variants remain independent."""
    pool=[m for m in all_missions.values() if m['id'] in allowed
          and m['race'].lower() in selected and m['short_name'] not in row_maps]
    aliases={m['short_name'] for m in all_missions.values() if m['id'] not in used}
    pool=[m for m in pool if m['short_name'] in aliases]
    state = state if state is not None else SequentialDifficultyPool(ACT_DIFFICULTIES[act])
    if act == 0:
        free = Counter(m['short_name'] for m in all_missions.values() if m['id'] not in used)
        pool = [m for m in pool if m['pool'] != 2 or m['short_name'] not in state.drawn
                or free[m['short_name']] > 1]
    pool = state.pool(pool, row_maps)
    # Recency is a preference inside the current tier, never an escape to an
    # easier tier or an excuse to skip unplayed maps in the deck.
    fresh = [m for m in pool if m['short_name'] not in excluded]
    return fresh or pool


def enabled(ctx):
    return getattr(ctx, 'slay_config', {}).get('game_mode') == MODE


def effect_counts(act,kind,risk,base_mut=1,base_bless=1,preset=2,mutation_multiplier=1,blessing_multiplier=1,*,settings=None):
    if preset is None:
        mutation=max(0,int((base_mut+(0,1,2,4)[act])*float(mutation_multiplier)+.5))+(2 if act==3 else 0)
        blessing=max(0,int(max(0,base_bless-act)*float(blessing_multiplier)+.5)) if act<2 else 0
    else:
        p=max(0,min(4,int(preset)))
        mutation=(1,2,3,7)[act]+max(0,p-2)
        blessing=((2,1,0,0) if p<2 else (1,0,0,0))[act]
    custom_mutation = None
    if settings and settings.get('custom_act_counts'):
        custom_mutation = settings.get(f'act_mutations_{act+1}')
        if custom_mutation is not None:
            mutation = max(0, int(custom_mutation))
        blessing = max(0, int(settings.get(f'act_blessings_{act+1}', blessing)))
    if kind=='boss' and act<3:mutation+=3
    if risk and kind!='boss' and (act<3 or custom_mutation is None):mutation+=1
    return mutation,blessing


def draw_route_mutators(g, rng, count, act, kind, risk, forbidden, blessings, settings):
    mutators = []
    minimum = count
    legal_mutations=sorted(set(g.MUTATORS)-set(forbidden)-set(g.DEFERRED_EFFECTS)-set(mutators))
    risky_extra=bool(kind=='boss' or risk and kind=='battle')
    if risky_extra and count:minimum=max(0,minimum-1)
    if not risky_extra:
        from slay_stukov_factor_policy import TRADEOFF_MUTATIONS
        legal_mutations = [m for m in legal_mutations if m not in TRADEOFF_MUTATIONS]
    if act==0 and kind!='boss':legal_mutations=[m for m in legal_mutations if g.MUTATORS[m]<4]
    # Preserve the existing armor/squishy incompatibility rule.
    if set(blessings)&set(g.ARMOR_GRANTING_BLESSINGS):
        legal_mutations=[m for m in legal_mutations if m!='squishy']
    while len(mutators)<minimum and legal_mutations:
        weights=[max(1,g.MUTATORS[m])**int(settings.get('mutation_quality',0))/max(1,g.MUTATORS[m]) for m in legal_mutations]
        pick=rng.choices(legal_mutations,weights=weights,k=1)[0]
        legal_mutations.remove(pick);mutators.append(pick)
        legal_mutations=[m for m in legal_mutations if g.mutation_compatible(m,mutators)]
    if risky_extra and count:
        extras=[m for m in g.MUTATORS if (4 if kind=='boss' else 5)<=g.MUTATORS[m]<=7 and m not in forbidden and m not in g.DEFERRED_EFFECTS and m not in mutators and g.mutation_compatible(m,mutators)]
        if extras:mutators.append(rng.choice(sorted(extras)))
    return mutators

def generate(g, candidates, args, seed):
    """Generate all four acts using AP flags, pools and the existing effect roller."""
    from worlds.sc2.mission_tables import EPILOGUE_RACE_VARIANTS, SC2Mission, MissionFlag, lookup_id_to_mission
    rng = random.Random(f'{seed}:expedition:v1')
    all_missions = {m['id']: dict(m, pool=SEAN_DIFFICULTY.get(m['id'], m['pool'])) for m in candidates}
    playable_ids = set(all_missions)
    # Noncombat rooms reserve off-race AP slots without launching those maps.
    # They must not deplete the playable maps of a single-race run.
    from worlds.sc2.mission_tables import SC2Campaign, SC2Race
    # Only mission identities are needed for noncombat slots. Rebuilding the
    # complete item/technology shop catalog here was the main generation cost.
    for m in SC2Mission:
        if m.campaign==SC2Campaign.GLOBAL or m.campaign.campaign_name not in g.DEFAULT_CAMPAIGNS or MissionFlag.NoBuild in m.flags:
            continue
        all_missions.setdefault(m.id, dict(id=m.id, name=m.mission_name,
            short_name=m.get_short_name(), race=m.race.get_title(), pool=int(m.pool),
            campaign=m.campaign.campaign_name, race_swap=MissionFlag.RaceSwap in m.flags,
            kerrigan=m.campaign==SC2Campaign.HOTS and m.race==SC2Race.ZERG and MissionFlag.Kerrigan in m.flags,
            lotv=m.campaign==SC2Campaign.LOTV, timed_defense=MissionFlag.TimedDefense in m.flags))
    finale_families = [(base, *variants) for base, variants in EPILOGUE_RACE_VARIANTS.items()]
    finale_ids = {m.id for family in finale_families for m in family}
    for family in finale_families:
        for m in family:
            all_missions.setdefault(m.id, dict(id=m.id, name=m.mission_name, short_name=m.get_short_name(),
                race=m.race.get_title(), pool=int(m.pool), campaign=m.campaign.campaign_name,
                race_swap=MissionFlag.RaceSwap in m.flags, kerrigan=False, lotv=False,
                timed_defense=MissionFlag.TimedDefense in m.flags))
    base_mut=2 if getattr(args,'minimum_mutators',None) is None else args.minimum_mutators
    base_bless=2 if getattr(args,'minimum_blessings',None) is None else args.minimum_blessings
    selected = set(args.races)
    settings=getattr(args,'content_settings',{})
    bosses = ('The Reckoning', 'All-In', 'Salvation')
    boss_options = []
    for title in bosses:
        options = [m for m in all_missions.values() if m['short_name'] == title and m['race'].lower() in selected]
        if not options:
            raise ValueError('No playable variant for Adventure boss: ' + title)
        boss_options.append(rng.choice(options))
    if getattr(args, 'race_swap', True):
        # Every selected race gets a chapter before a race repeats.
        finale_races = sorted(selected)
        rng.shuffle(finale_races)
        finale_plan = []
        for index, family in enumerate(finale_families):
            race = finale_races[index % len(finale_races)]
            mission = next(m for m in family if m.race.name.lower() == race)
            finale_plan.append(all_missions[mission.id])
    else:
        # Keep the original finale rule for generators that disable race swaps.
        native = [all_missions[base.id] for base in EPILOGUE_RACE_VARIANTS if base.race.name.lower() in selected]
        extra = boss_options[:2] if len(native) == 1 else rng.sample(boss_options[:2], 3 - len(native))
        finale_plan = extra + native
    reserved = {m['id'] for m in all_missions.values() if m['short_name'] in bosses} | finale_ids
    playable_ids -= reserved
    playable_titles = {m['short_name'] for m in all_missions.values()
                       if m['id'] in playable_ids and m['race'].lower() in selected}
    room_order = sorted((m for m in all_missions.values() if m['id'] not in reserved),
        key=lambda m: (m['id'] in INTRO_MISSION_IDS, m['short_name'] in playable_titles, m['id'] in playable_ids,
                       m['race'].lower() in selected, m['id']))
    used = set()
    assigned = {}
    floor = 0
    recent = []
    played_titles = Counter()
    protected_late_titles = {m['short_name'] for m in all_missions.values()
                            if m['id'] in playable_ids and m['race'].lower() in selected and m['pool'] >= 3}

    def eligible_battles(a):
        slots = Counter(m['short_name'] for m in all_missions.values() if m['id'] not in used)
        missions = [m for m in all_missions.values() if m['id'] in playable_ids
                    and m['race'].lower() in selected and draw_pool(m) in ACT_DIFFICULTIES[a]
                    and slots[m['short_name']] > 0]
        return missions, slots

    def combat_budget(a):
        missions, slots = eligible_battles(a)
        if not missions: return 0
        highest = max(draw_pool(m) for m in missions)
        early = {m['short_name'] for m in missions if draw_pool(m) < highest}
        late = {m['short_name'] for m in missions if draw_pool(m) == highest}
        capacity = len(early) + sum(slots[title] for title in late)
        if a == 0 and highest == 2:
            capacity -= len(late)
            future, _ = eligible_battles(2)
            shared = late | {m['short_name'] for m in future}
            spendable_medium = sum(slots[title] for title in shared) - 2 * (ROUTE_FLOORS - 2)
            capacity = min(capacity, len(early) + max(0, spendable_medium))
        if a == 1:
            # Leave enough independent AP slots for ten combat-bearing rows in
            # act III. Optional extra combat lanes may shrink, never the floors.
            future, _ = eligible_battles(2)
            future_titles = {m['short_name'] for m in future}
            spare = sum(slots[title] for title in future_titles) - (ROUTE_FLOORS - 2)
            medium = {m['short_name'] for m in missions if draw_pool(m) == 2}
            capacity = min(capacity, sum(slots[title] for title in medium) + max(0, spare))
        return capacity

    for act in range(4):
        enemy_flag = None
        difficulty_state = SequentialDifficultyPool(ACT_DIFFICULTIES[act]) if act < 3 else None
        # Fixed entrance/boss rooms are outside the twelve route floors.
        types = [['gift']]
        if act < 3:
            route = route_rows(rng, settings, len(selected)>1 or len(playable_titles)>25)
            budget = combat_budget(act)
            required = sum('battle' in row for row in route)
            if budget < required:
                raise ValueError('Not enough legal difficulty-pool slots for Adventure act ' + str(act + 1))
            extra = sum(row.count('battle') for row in route) - budget
            for row in reversed(route):
                while extra > 0 and row.count('battle') > 1:
                    row.remove('battle'); extra -= 1
            if act == 1:
                future, slots = eligible_battles(2)
                late_spare = sum(slots[title] for title in {m['short_name'] for m in future}) - (ROUTE_FLOORS - 2)
                difficulty_state.minimum_draws[2] = max(0, sum(row.count('battle') for row in route) - max(0, late_spare))
            types.extend(route)
            types.append(['boss'])
        else:
            types.extend([['finale']] * 3)
        encounters = []
        for local, kinds in enumerate(types):
            row_maps = set()
            for lane, kind in enumerate(kinds):
                excluded = set().union(*recent[-4:]) if recent else set()
                if kind == 'boss':
                    mission = boss_options[act]
                elif kind == 'finale':
                    mission = finale_plan[local - 1]
                elif kind != 'battle':
                    # A last family slot becomes available to rooms only after
                    # its final eligible act has drawn that family. Revisit the
                    # small fixed ordering as reservations are released.
                    free_slots = Counter(m['short_name'] for m in all_missions.values() if m['id'] not in used)
                    mission = next((m for m in room_order if m['id'] not in used
                        and m['short_name'] not in protected_late_titles
                        and not (act == 0 and m['short_name'] in playable_titles
                                 and SEAN_DIFFICULTY.get(m['id'],m['pool']) == 2)
                        and not (act == 1 and SEAN_DIFFICULTY.get(m['id'],m['pool']) == 2
                                 and difficulty_state.counts[2] < difficulty_state.minimum_draws.get(2,0))
                        and (m['short_name'] not in playable_titles or free_slots[m['short_name']] > 1
                             or act > (1 if SEAN_DIFFICULTY.get(m['id'],m['pool']) == 2 else 0)
                             or (act == (1 if SEAN_DIFFICULTY.get(m['id'],m['pool']) == 2 else 0)
                                 and difficulty_state is not None and m['short_name'] in difficulty_state.drawn))), None)
                    if mission is None:
                        raise ValueError('Not enough AP mission slots for Adventure rooms.')
                else:
                    pool = adventure_battle_pool(all_missions, playable_ids, used, excluded, row_maps,
                        selected, args.races[0], act, local, lane, enemy_flag, lookup_id_to_mission,
                        state=difficulty_state)
                    if not pool and lane > 0: continue
                    if not pool:
                        raise ValueError('Not enough unused maps for Adventure act ' + str(act + 1))
                    if act == 0 and local == 2:
                        opening = [m for m in pool if m['id'] in {30,142,143,2,86,87}]
                        pool = opening or pool
                    families = {}
                    for m in pool: families.setdefault(m['short_name'], []).append(m)
                    titles = list(families)
                    title = rng.choices(titles, weights=[1/(1+played_titles[t]*3)**2 for t in titles], k=1)[0]
                    mission = rng.choice(families[title])
                    difficulty_state.commit(mission)
                slot_id=mission['id']
                if slot_id in used:
                    # Replay the physical boss through an unused same-map AP variant.
                    # Its checks remain independent from the earlier act's victory.
                    aliases=sorted(m['id'] for m in all_missions.values() if m['short_name']==mission['short_name'] and m['id'] not in used)
                    if not aliases:raise ValueError('No independent AP slot for finale replay: '+mission['short_name'])
                    slot_id=aliases[0]
                used.add(slot_id)
                if kind in ('battle', 'boss', 'finale'):
                    row_maps.add(mission['short_name']); played_titles[mission['short_name']] += 1
                data = copy.deepcopy(mission)
                data.update(route_x=getattr(kind,'route_x',.5),service_band=getattr(kind,'band',0),service_role=getattr(kind,'role',''),next_positions=[], act=act + 1,
                            act_floor=local, boss=kind == 'boss', room_type=kind if kind in ROOM_NAMES else '',
                            cache_credits=250+50*act)
                if slot_id!=mission['id']:
                    data.update(id=slot_id,name=all_missions[slot_id]['name'],
                                launch_mission_id=mission['id'],display_mission_name=mission['name'])
                assigned[floor, lane] = data
                encounters.append((floor,kind,data))
            recent.append(row_maps)
            floor += 1
        risk_rng=random.Random(f'{seed}:high-risk:{act}')
        battle_floors={}
        for _,kind,node in encounters:
            if kind=='battle' and node['act_floor']>=4:
                battle_floors.setdefault(node['act_floor'],[]).append(node['id'])
        risk_ids=set()
        if act<3:
            count=risk_rng.randint(3,4)
            selected_floors=risk_rng.sample(sorted(battle_floors),count)
            risk_ids={risk_rng.choice(battle_floors[f]) for f in selected_floors}
        for encounter_floor,kind,mission in encounters:
            risk=kind=='boss' or mission['id'] in risk_ids
            mutators, blessings, mv, bv = [], [], 0, 0
            if kind in ('battle', 'boss', 'finale'):
                forbidden, help_forbidden = g._effect_exclusions_for_mission({**mission, "id": mission.get("launch_mission_id",mission["id"]), "act": act+1, "game_mode": "expedition"})
                minimum,blessing_minimum=effect_counts(act,kind,risk,base_mut,base_bless,
                    getattr(args,'difficulty_preset',3),args.mutation_frequency_multiplier,args.blessing_frequency_multiplier,
                    settings=settings)
                # Start empty: exact counts replace the former random count rolls.
                mutators=draw_route_mutators(g,rng,minimum,act,kind,risk,forbidden,blessings,settings)
                mv=sum(g.MUTATORS.get(m,0) for m in mutators)
                # Acts III and IV have zero base blessings; equipment remains additive.
                if 'squishy' in mutators:help_forbidden=set(help_forbidden)|set(g.ARMOR_GRANTING_BLESSINGS)
                if 'coop_propagators' in mutators:help_forbidden=set(help_forbidden)|set(g.PROPAGATOR_CONFLICT_BLESSINGS)
                legal = sorted(set(g.BLESSINGS) - set(help_forbidden) - set(blessings))
                while len(blessings) < blessing_minimum and legal:
                    pick = rng.choices(legal,weights=[max(1,g.BLESSINGS[e])**int(settings.get('blessing_quality',0)) for e in legal],k=1)[0]; legal.remove(pick); blessings.append(pick)
                bv = sum(g.BLESSINGS.get(b, 0) for b in blessings)
            reward=g.credit_reward(mission['pool'],encounter_floor,mv,bv,bool(blessings),rng,mission['short_name'],args.victory_credit_reward_multiplier) if kind in ('battle','boss','finale') else 0
            mission.update(high_risk=risk,credit_reward=reward,mutators=mutators,blessings=blessings,
                           mutation_value=mv,blessing_value=bv)
    connect_route_rows(assigned,rng)
    return assigned


def finish_config(run, assigned):
    for data in assigned.values():
        node = run['nodes'][str(data['id'])]
        for key in ('room_type', 'act', 'act_floor', 'boss', 'high_risk', 'cache_credits', 'route_x'):
            node[key] = data[key]
        if data['room_type']: node['mission_name'] = ROOM_NAMES[data['room_type']][0]
        if data.get('launch_mission_id'):
            node['launch_mission_id']=data['launch_mission_id']
            node['mission_name']=data['display_mission_name']
    length=max(n.get('layer',0) for n in run['nodes'].values())+1
    run.update(game_mode=MODE, fog_of_war=True, campaign_length=length, choice_layers=length-1,
               mission_pool_scheme=POOL_SCHEME, route_floors=10, adventure_shop_version=2)
    run['checkpoint_rewards']=generate_checkpoint_rewards(run)
    run['checkpoint_reward_version']=5


def next_battle_races(run,ident):
    """Follow every outgoing branch through rooms to its first playable mission."""
    from worlds.sc2.mission_tables import SC2Mission
    nodes=run['nodes'];pending=list(nodes[str(ident)].get('next',[]));seen=set();races=set()
    while pending:
        key=str(pending.pop())
        if key in seen:continue
        seen.add(key);node=nodes.get(key)
        if not node:continue
        if node.get('room_type'):
            pending.extend(node.get('next',[]));continue
        race=str(node.get('race','')).lower()
        if race not in ('terran','zerg','protoss'):race=SC2Mission(int(key)).race.name.lower()
        if race in ('terran','zerg','protoss'):races.add(race)
    return sorted(races)


def generate_checkpoint_rewards(run,claimed=None):
    """Reserve one unit per successor race, then weight the remaining checks."""
    from worlds.sc2 import slay_the_starcraft as s
    from worlds.sc2.locations import get_locations,SC2WOL_LOC_ID_OFFSET,SC2HOTS_LOC_ID_OFFSET
    from worlds.sc2.mission_tables import SC2Mission
    from worlds.sc2.item.item_tables import key_item_table
    from BaseClasses import ItemClassification
    from slay_legendary_research import ROWS
    races=set(run.get('races',[]))|{'any'}
    pool=sorted(name for name,item in s._item_table().items() if item.code is not None
        and name not in ROWS and name not in key_item_table and not item.classification & ItemClassification.trap
        and item.race.name.lower() in races and s.shop_category_for_item(name) in REWARD_CATEGORIES
        and s.shop_category_for_item(name) not in UNIT_CATEGORIES
        and not checkpoint_repeatable(s,name) and not s._is_deprecated_item(name,item)
        and __import__('slay_commanders').allowed_for_config(s,run,name)
        and not (__import__('slay_commanders').recruitment_id(run) and __import__('slay_commanders').facility_exclusive(s,name)))
    locations={}
    for loc in get_locations(None):
        if loc.code is None:continue
        offset=SC2WOL_LOC_ID_OFFSET if loc.code<SC2HOTS_LOC_ID_OFFSET else SC2HOTS_LOC_ID_OFFSET-SC2Mission.ALL_IN.id*100
        mid=(loc.code-offset)//100
        locations.setdefault(mid,[]).append(loc.code)
    claimed=claimed or {}
    ledger={};counts=Counter();group_counts=Counter()
    table=s._item_table()
    unit_pools={race:[name for name in pool if table[name].race.name.lower() in (race,'any')] for race in ('terran','zerg','protoss')}
    cap_names=set(pool).union(*(set(names) for names in unit_pools.values()))
    caps={name:s._duplicate_owned_cap(name,table[name]) or 1 for name in cap_names}
    amount=max(0,int(run.get('item_credit_reward',50)))
    nodes=sorted(run['nodes'].items(),key=lambda pair:(pair[1].get('layer',0),int(pair[0])))
    for ident,node in nodes:
        if node.get('room_type'):continue
        checks=sorted(set(locations.get(int(ident),[])))
        required=[race for race in next_battle_races(run,ident) if not any(
            claimed.get(f'{int(ident)}:{loc}') in unit_pools[race]
            for loc in checks if isinstance(claimed.get(f'{int(ident)}:{loc}'),str))]
        free_checks=[loc for loc in checks if f'{int(ident)}:{loc}' not in claimed]
        reserved=dict(zip(free_checks,required))
        for loc in checks:
            available=[name for name in pool if counts[name]<caps[name]]
            key=f'{int(ident)}:{loc}'
            if key in claimed:
                ledger[key]=claimed[key]
                if isinstance(claimed[key],str):counts[claimed[key]]+=1
                continue
            rng=random.Random(f"{run.get('run_seed','')}:checkpoint-v5:{key}")
            if loc in reserved:
                # Branches may outnumber unique units; never replace the guarantee with money.
                same_race_units=unit_pools[reserved[loc]]
                units=[name for name in same_race_units if counts[name]<caps[name]] or same_race_units
                pick=rng.choice(units) if units else {'kind':'credits','amount':amount};ledger[key]=pick
                if isinstance(pick,str):counts[pick]+=1
                continue
            total=sum(group_counts.values())+1
            deficits={kind:total*weight-group_counts[kind]*10 for kind,weight in [('credits',7),('item',3)]}
            kind=rng.choice([k for k in deficits if deficits[k]==max(deficits.values())])
            if not available:kind='credits'
            pick={'kind':'credits','amount':amount} if kind=='credits' else rng.choice(available)
            ledger[key]=pick;group_counts[kind]+=1
            if isinstance(pick,str):counts[pick]+=1
    return ledger


def current_checkpoint_plan(s, ctx, rec, plan):
    from slay_local_item_ids import checkpoint_research, retired_research
    claimed = rec.get('checkpoints', {})
    for key, pick in plan.items():
        if isinstance(pick, str) and pick in retired_research() and key not in claimed:
            plan[key] = checkpoint_research(pick, ctx.slay_config.get('run_seed'), key.rsplit(':', 1)[-1])
    return __import__('slay_initial_relics').adjust_checkpoints(s, ctx, plan)


def checkpoint_plan(s,ctx):
    rec=records(s,ctx)
    plan=rec.get('checkpoint_rewards')
    if isinstance(plan,dict) and rec.get('checkpoint_reward_version')==5:
        ctx.slay_config['checkpoint_rewards']=plan;ctx.slay_config['checkpoint_reward_version']=5
        return current_checkpoint_plan(s,ctx,rec,plan)
    plan=ctx.slay_config.get('checkpoint_rewards')
    if isinstance(plan,dict) and ctx.slay_config.get('checkpoint_reward_version')==5:return current_checkpoint_plan(s,ctx,rec,plan)
    # Preserve all claimed rewards; put the guarantee on a still-unclaimed check.
    config=dict(ctx.slay_config,nodes=copy.deepcopy(ctx.slay_config['nodes']))
    for mid,race in rec.get('checkpoint_races',{}).items():
        if mid in config['nodes']:config['nodes'][mid]['race']=race
    plan=generate_checkpoint_rewards(config,rec.get('checkpoints',{}))
    rec['checkpoint_rewards']=plan;rec['checkpoint_reward_version']=5
    s._persist_state(ctx)
    ctx.slay_config['checkpoint_rewards']=plan;ctx.slay_config['checkpoint_reward_version']=5
    return current_checkpoint_plan(s,ctx,rec,plan)


def align_checkpoint_unit(s,ctx,mid,race):
    """Current battle race cannot alter units reserved for successor battles."""
    if enabled(ctx):checkpoint_plan(s,ctx)


def checkpoint_reward_text(s,reward):
    if isinstance(reward,dict) and reward.get('kind')=='cards':return '科技抽取'
    if isinstance(reward,dict) and reward.get('kind')=='credits':
        return lang(f"+{reward['amount']} Credits",f"+{reward['amount']}军费")
    if isinstance(reward, str) and reward:
        return s.shop_entry_display_name(reward)
    return reward or lang('Eligible rewards exhausted','可用奖励已全部获得')



def records(s, ctx):
    return s.state(ctx).setdefault('rooms', {}).setdefault('expedition', {})


def transaction(s, ctx, action):
    before = copy.deepcopy(s.state(ctx))
    from slay_performance import persist_batch, invalidate, read_scope
    try:
        with read_scope(ctx), persist_batch(s, ctx, require_save=True):
            result = action()
            if s._persist_state(ctx) is False:
                raise OSError("Unable to persist journey state")
    except Exception:
        ctx.slay_state = before
        invalidate(ctx)
        raise
    s._request_live_item_refresh(ctx)
    return result


@module_read
def reward_pool(s, ctx):
    from BaseClasses import ItemClassification
    from worlds.sc2.item.item_tables import key_item_table
    counts = s._logic_owned_item_counts(ctx)
    awarded = set(records(s, ctx).get('awarded', []))
    owned = s._owned_unlock_names(ctx, counts)
    races = set(ctx.slay_config.get('races', [])) | {'any'}
    return sorted(name for name, item in s._item_table().items()
        if item.code is not None and name not in key_item_table and not item.classification & ItemClassification.trap
        and counts.get(name, 0) == 0 and name not in awarded
        and (len(races) == 1 or item.race.name.lower() in races)
        and s.shop_category_for_item(name, ctx, owned) in REWARD_CATEGORIES
        and s.can_buy_shop_item(ctx, name))


def grant(s, ctx, names):
    from slay_features import award
    from slay_adventure_gear import gear_race_allowed
    names = [name for name in dict.fromkeys(names) if gear_race_allowed(ctx,name)]
    from slay_legendary_research import eligible_grants
    names = eligible_grants(s,ctx,names)
    award(s, ctx, names)
    rec = records(s, ctx)
    rec.setdefault('awarded', []).extend(names)
    counters = rec.setdefault('acquired', {'items': 0, 'units': 0, 'upgrades': 0})
    for name in names:
        category = s.shop_category_for_item(name, ctx, s._owned_unlock_names(ctx))
        counters['items'] += 1
        counters['units' if category in UNIT_CATEGORIES else 'upgrades'] += 1


def checkpoint_repeatable(s, name):
    """Identify repeatable global upgrades excluded from checkpoint item rewards."""
    item = s._item_table().get(name)
    if item is None:
        return False
    from slay_local_item_ids import RESEARCH_NAMES, retired_research
    if name in retired_research():
        return True
    if name in RESEARCH_NAMES:
        return False
    cap = s._duplicate_owned_cap(name, item)
    return (s._is_general_upgrade_item(name) or s._is_explicit_race_global_upgrade(name)) and (s._is_stackable_progressive_item(name) or cap is None or cap > 1)


def checkpoint_item_reward(s, ctx, name, key):
    """Resolve a reserved reward against ownership at claim time, once only."""
    from slay_commanders import normal_offer
    from slay_local_item_ids import checkpoint_research
    name = checkpoint_research(name, ctx.slay_config.get('run_seed'), key.rsplit(':', 1)[-1])
    table = s._item_table()
    data = table.get(name)
    if data is None:
        return name
    from slay_performance import invalidate
    invalidate(ctx)
    counts = s._logic_owned_item_counts(ctx)
    cap = s._duplicate_owned_cap(name, data)
    from slay_unit_removal import orphaned_technology
    if normal_offer(s,ctx,name) and not orphaned_technology(s,ctx,name) and (cap is None or counts.get(name, 0) < cap):
        return name
    # A plan can predate a shop purchase or another reward. Use the same
    # category preference as AP duplicates, keeping checkpoint eligibility.
    owned = {n for n, count in counts.items() if count > 0}
    pool = [n for n in s._duplicate_pool(ctx, owned, name)
            if table[n].code is not None and not checkpoint_repeatable(s, n)
            and s.shop_category_for_item(n, ctx, owned) in REWARD_CATEGORIES
            and normal_offer(s, ctx, n)]
    if not pool:
        return {'kind': 'credits', 'amount': max(0, int(ctx.slay_config.get('item_credit_reward', 50)))}
    return random.Random(f"{ctx.slay_config.get('run_seed', '')}:checkpoint-duplicate:{key}:{name}").choice(sorted(pool))


def checkpoint_credits(ctx):
    return {'kind':'credits','amount':max(0,int(ctx.slay_config.get('item_credit_reward',50)))}


def checkpoint_payout(ctx, reward):
    """Multiply only newly granted credits. Persisted plans and completed receipts retain their original values."""
    if ctx.slay_config.get("nightmare") and isinstance(reward, dict):
        if reward.get("kind") == "credits":
            return dict(reward, amount=int(reward["amount"]) * 2)
        if reward.get("kind") == "dehaka_organ" and reward.get("credits"):
            return dict(reward, credits=int(reward["credits"]) * 2)
    return reward


def checkpoint(ctx, mid, location_ids):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(ctx): return []
    # Native bot reports canonical locations, including victory-cache objectives.
    rec = records(s, ctx)
    ledger = rec.setdefault('checkpoints', {})
    earned = [];completed = []
    plan=checkpoint_plan(s,ctx)
    ledger=records(s,ctx).setdefault('checkpoints',{})
    def action():
        for loc in sorted(set(map(int, location_ids))):
            key = f'{int(mid)}:{loc}'
            if key in ledger: continue
            pick = plan.get(key)
            from slay_checkpoint_cards import is_technology, reserve,victory_location,limit_reached
            from slay_legendary_research import ROWS
            original=pick
            draw = (victory_location(mid,loc) or isinstance(pick,str) and is_technology(s,ctx,pick)
                    or isinstance(pick,dict) and pick.get('kind')=='cards')
            if draw and limit_reached(s,ctx,mid):
                pick=checkpoint_credits(ctx)
            elif draw and reserve(s,ctx,mid,loc,within_transaction=True):
                completed.append(loc)
                ledger[key]={"kind":"cards"}
                continue
            elif draw and (__import__('slay_commanders').recruitment_id(ctx.slay_config)
                           or isinstance(pick,dict) and pick.get('kind')=='cards'):
                # The final research may have been claimed at another location.
                # Never feed a card receipt to the normal item grant/duplicate pool.
                if not isinstance(pick,dict) or pick.get('kind')=='cards':
                    pick=checkpoint_credits(ctx)
            if isinstance(pick,str) and pick not in ROWS:
                pick = checkpoint_item_reward(s,ctx,pick,key)
            if isinstance(pick,str) and not draw and is_technology(s,ctx,pick) and limit_reached(s,ctx,mid):
                pick={'kind':'credits','amount':max(0,int(ctx.slay_config.get('item_credit_reward',50)))}
            if isinstance(pick,str) and pick in ROWS:
                if pick!=original and not draw and reserve(s,ctx,mid,loc,within_transaction=True):
                    completed.append(loc)
                    ledger[key]={"kind":"cards"}
                    continue
                pick={'kind':'credits','amount':max(0,int(ctx.slay_config.get('item_credit_reward',50)))}
            if isinstance(pick,str) and (not __import__('slay_commanders').track_allowed(s,ctx,pick)
                    or not __import__('slay_adventure_gear').gear_race_allowed(ctx,pick)):
                pick={'kind':'credits','amount':max(0,int(ctx.slay_config.get('item_credit_reward',50)))}
            completed.append(loc)
            pick = checkpoint_payout(ctx, pick)
            ledger[key] = pick
            if isinstance(pick,dict) and pick.get('kind')=='credits':
                rooms=s.state(ctx).setdefault('rooms',{})
                rooms['credit_bonus']=rooms.get('credit_bonus',0)+int(pick['amount'])
                earned.append(pick)
            elif pick:
                grant(s, ctx, [pick]); earned.append(pick)
        return earned
    transaction(s, ctx, action)
    from slay_zhcn import tr
    for loc in completed:
        reward=ledger.get(f'{int(mid)}:{loc}')
        from worlds.sc2.locations import DEFAULT_LOCATION_LIST
        data=next((row for row in DEFAULT_LOCATION_LIST if row.code==loc),None)
        name=data.name if data is not None else ctx.location_names.lookup_in_game(loc)
        name=tr(name).split('：',1)[-1].split(': ',1)[-1]
        reward_name=s.shop_entry_display_name(reward) if isinstance(reward,str) else checkpoint_reward_text(s,reward)
        text=lang('Checkpoint complete: ','检查点完成：')+name+lang('; Acquired: ','；获得：')+tr(reward_name)
        text=' '.join(text.split())
        s._chat(ctx,text)
        announcements=getattr(ctx,'announcements',None)
        if announcements is not None:
            announcements.put(text)
            # Include earlier queued messages so this new checkpoint sends this step.
            pending=announcements.qsize()+bool(getattr(ctx,'_slay_announcement_inflight',None))
            ctx._slay_checkpoint_flush_remaining=max(pending,getattr(ctx,'_slay_checkpoint_flush_remaining',0))
    return earned


def lang(en, zh):
    from slay_zhcn import LANGUAGE
    return zh if LANGUAGE == 'zhCN' else en


def merchant_open(s, ctx):
    if enabled(ctx):return s.state_ready(ctx)
    if ctx.slay_config.get('developer_mode'):return True
    path = s.chosen_path(ctx)
    return bool(path and (s.node(ctx, path[-1]) or {}).get('room_type') == 'merchant'
                and str(path[-1]) not in s.state(ctx).get('rooms',{}).get('completed',[]))



def shop_refresh_enabled(ctx):
    # Free merchant charges were replaced by a purchased shop offer.
    return False


def shop_refresh_state(s,ctx):
    """Refresh currency belongs to an act; completed bosses expire it immediately."""
    data=records(s,ctx).setdefault('shop_refresh',{'act':1,'charges':0,'entered':[]})
    completed=[int(n.get('act',1)) for mid,n in s.nodes(ctx).items()
               if (n.get('boss') or n.get('act')==4 and n.get('act_floor')==4)
               and ctx.is_mission_completed(mid)]
    path=s.state(ctx).get('chosen',[])
    current=int((s.node(ctx,path[-1]) or {}).get('act',1)) if path else 1
    act=max(current,max(completed,default=0)+1)
    if int(data.get('act',1))!=act:
        data['act']=act;data['charges']=0;s._persist_state(ctx)
    return records(s,ctx)['shop_refresh']


def enter_merchant(s,ctx,mid):
    if not enabled(ctx) or (s.node(ctx,mid) or {}).get('room_type')!='merchant' or not s.can_launch(ctx,mid):return False
    def action():
        data=shop_refresh_state(s,ctx);st=s.state(ctx)
        if mid not in st.setdefault('chosen',[]):
            st['chosen'].append(mid);st['shop_cycle']=-1
        if shop_refresh_enabled(ctx) and str(mid) not in data.setdefault('entered',[]):
            data['entered'].append(str(mid));data['charges']=int(data.get('charges',0))+1
        return True
    return transaction(s,ctx,action)


def refresh_shop(s,ctx):
    if not shop_refresh_enabled(ctx) or not merchant_open(s,ctx) or shop_refresh_state(s,ctx).get('charges',0)<=0:return False
    def action():
        data=shop_refresh_state(s,ctx);data['charges']-=1
        st=s.state(ctx);cycle=s.victory_count(ctx);previous=list(st.get('shop_stock',[]))
        st['shop_reroll_nonce']=int(st.get('shop_reroll_nonce',0))+1
        st['shop_cycle_purchases']={};st['shop_cycle_purchase_victory_count']=cycle
        st['shop_cycle']=cycle;st['shop_stock_logic_version']=s.SHOP_STOCK_LOGIC_VERSION
        st['shop_stock']=s._roll_shop_stock(ctx,cycle,reroll_nonce=st['shop_reroll_nonce'],previous_stock=previous)
        st['shop_sale_items']=[]
        from slay_adventure_gear import stock
        stock(s,ctx);s.shop_sale_items(ctx,preserve=False)
        return True
    return transaction(s,ctx,action)


def merchant_actions(manager,popup):
    from slay_adventure_shop import footer
    return footer(manager,popup)


def complete_room(s, ctx, mid):
    from slay_battle_supplies import expire
    expire(s,ctx,mid)
    st = s.state(ctx)
    if mid not in st.setdefault('chosen', []): st['chosen'].append(mid)
    completed = st.setdefault('rooms', {}).setdefault('completed', [])
    if str(mid) not in completed:
        completed.append(str(mid))
        from slay_adventure_shop import record_room_completion
        record_room_completion(s,ctx,mid)
    ctx.slay_completed_missions_signature = None


def cache_amount(node):
    return 250 + 50 * max(0,int(node.get('act',1))-1)

def enter_cache(ctx, mid):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(ctx) or not s.can_launch(ctx, mid): return
    node = s.node(ctx, mid) or {}
    if node.get('room_type') != 'chest': return
    def action():
        entered = records(s, ctx).setdefault('cache_entered', [])
        if mid not in entered:
            __import__('slay_relic_rewards50').enter_revealed(s, ctx, mid)
            entered.append(mid)
            rooms = s.state(ctx).setdefault('rooms', {})
            rooms['credit_bonus'] = rooms.get('credit_bonus', 0) + cache_amount(node)
    transaction(s, ctx, action)


def gift_options(s, ctx, mid):
    rec = records(s, ctx).setdefault('gifts', {})
    key = str(mid)
    if key in rec: return rec[key]
    node = s.node(ctx, mid)
    counts = Counter(n.get('race', '').lower() for n in s.nodes(ctx).values()
                     if n.get('act') == node['act'] and not n.get('room_type'))
    race = counts.most_common(1)[0][0]
    table = s._item_table()
    pool = reward_pool(s, ctx)
    rng = random.Random(f"{ctx.slay_config['run_seed']}:gift:{mid}")
    units = [n for n in pool if s.shop_category_for_item(n, ctx) in UNIT_CATEGORIES]
    local = [n for n in units if table[n].race.name.lower() == race]
    bundle = rng.sample(local, min(3, len(local)))
    strong = []
    for r in ('terran', 'zerg', 'protoss'):
        options = [n for n, item in table.items() if item.code is not None and item.race.name.lower() == r
                   and s.shop_category_for_item(n, ctx) in {'Terran Units','Zerg Units','Protoss Units'}
                   and not s._logic_owned_item_counts(ctx).get(n, 0)]
        if options: strong.append(max(options, key=lambda n: s.price_for_item(n)))
    blessings = [b for b in s.BLESSING_SEVERITY if b not in s.state(ctx).get('permanent_blessings', [])]
    blessings = rng.sample(blessings, min(2, len(blessings)))
    options = [dict(id='units', title=lang('Act unit bundle', '本阶层单位礼包'), items=bundle)]
    options += [dict(id='blessing:' + b, title=lang('Permanent blessing: ', '永久赐福：') + s.EFFECT_DISPLAY_NAMES.get(b, b), blessing=b) for b in blessings]
    options.append(dict(id='strong', title=lang('All-race elite bundle', '全种族强力单位礼包'), items=strong))
    focus = ctx.slay_config['races'][0]
    options.append(dict(id='focus', title=lang('Next five floors: ', '接下来五层指定种族：') + focus.title(), focus=focus))
    rec[key] = options
    s._persist_state(ctx)
    return options


def claim_gift(ctx, mid, ident):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(ctx) or not s.can_launch(ctx, mid): return False
    option = next((o for o in gift_options(s, ctx, mid) if o['id'] == ident), None)
    if option is None: return False
    def action():
        grant(s, ctx, [n for n in option.get('items', []) if s._logic_owned_item_counts(ctx).get(n, 0) == 0])
        if option.get('blessing'):
            s.state(ctx).setdefault('permanent_blessings', []).append(option['blessing'])
            records(s,ctx).setdefault('acquired',{'items':0,'units':0,'upgrades':0})['items']+=1
        if option.get('focus'):
            n = s.node(ctx, mid)
            records(s, ctx).setdefault('focus', {})[str(n['act'])] = option['focus']
        records(s, ctx).setdefault('gift_choices', {})[str(mid)] = ident
        complete_room(s, ctx, mid)
        return True
    return transaction(s, ctx, action)


def sellable(s, ctx):
    # Only local acquisitions can be removed; AP received inventory is immutable.
    table=s._item_table();owned=s._owned_unlock_names(ctx)
    return sorted(n for n, count in s.state(ctx).get('purchases', {}).items()
                  if count > 0 and n in table and s.shop_category_for_item(n,ctx,owned) in REWARD_CATEGORIES)


def reward_pool_types(s, ctx):
    owned=s._owned_unlock_names(ctx)
    return {n for n in s._item_table() if s.shop_category_for_item(n,ctx,owned) in REWARD_CATEGORIES}


def sell(ctx, name):
    from worlds.sc2 import slay_the_starcraft as s
    if not enabled(ctx) or not merchant_open(s, ctx) or name not in sellable(s, ctx): return False
    def action():
        s.state(ctx)['purchases'][name] -= 1
        if s.shop_category_for_item(name,ctx) in UNIT_CATEGORIES:
            from slay_unit_removal import record_loss
            record_loss(s,ctx,name)
        rooms = s.state(ctx).setdefault('rooms', {})
        price = max(0, s.slay_scaled_base_price(name,ctx)//2)
        rooms['credit_bonus'] = rooms.get('credit_bonus', 0) + price
        records(s, ctx).setdefault('sales', []).append([name, price])
        return True
    return transaction(s, ctx, action)


def hidden(s, ctx, mid):
    if (s.node(ctx,mid) or {}).get('boss'):return False
    if not enabled(ctx) and ctx.slay_config.get('game_mode') == 'endless': return False
    if not ctx.slay_config.get('fog_of_war', False): return False
    from slay_gear_rules import mechanics
    from slay_run_options import disabled_items
    gear_data=records(s,ctx).get('gear',{})
    if any(mechanics(e).get('reveal_route') and 'relic::'+e not in disabled_items(s,ctx) for e in gear_data.get('relics',[])):return False
    frontier = s.current_frontier(ctx)
    layer = min((s.node(ctx, m)['layer'] for m in frontier), default=10**6)
    return (s.node(ctx, mid) or {}).get('layer', 0) > layer + 2


def summary(s, ctx):
    completed = s.completed_mission_ids(ctx)
    nodes = [n for mid, n in s.nodes(ctx).items() if mid in completed]
    counter = Counter(n.get('room_type') or ('boss' if n.get('boss') or n.get('act') == 4 else 'high_risk' if n.get('high_risk') else 'normal') for n in nodes)
    rooms = s.state(ctx).get('rooms', {})
    credits = ctx.slay_config.get('starting_credits', 0) + sum(n.get('credit_reward', 0) for n in nodes) + rooms.get('credit_bonus', 0)
    # Resale proceeds are refunds, not newly earned mission credits.
    credits -= sum(price for _, price in records(s, ctx).get('sales', []))
    acquired = records(s, ctx).get('acquired', {})
    return '\n'.join([lang('Journey Results', '旅程结算'), lang('Total credits earned: ', '累计获得军费：') + str(credits)] +
        [lang(en, zh) + ': ' + str(counter[k]) for k, en, zh in [('normal', 'Normal battles', '普通关卡'), ('high_risk', 'High-risk battles', '高危关卡'), ('boss', 'Boss battles', 'BOSS关卡'), ('chest', 'Supply caches', '军需补给点'), ('event', 'Signals', '信号点'), ('merchant', 'Merchants', '小贩站')]] +
        [lang(en, zh) + ': ' + str(acquired.get(k, 0)) for k, en, zh in [('items', 'Items acquired', '获得军需品'), ('units', 'Units acquired', '获得单位'), ('upgrades', 'Upgrades acquired', '获得升级')]])


def install(s):
    if getattr(s, '_expedition_installed', False): return
    s._expedition_installed = True
    old_exact = s.exact_item_for_location
    def location_key(ctx, ledger, location_id):
        # Route hints query every checkpoint; index once per read operation.
        cache=getattr(ctx,'_slay_read_cache',None)
        if cache is None:return next((k for k in ledger if k.endswith(':'+str(location_id))),None)
        key=('checkpoint_location_keys',tuple(ledger))
        if key not in cache:
            cache[key]={k.rsplit(':',1)[-1]:k for k in ledger}
        return cache[key].get(str(location_id))
    def checkpoint_label(ctx,key,entry):
        from slay_checkpoint_cards import victory_location,is_technology,limit_reached
        mid,loc=map(int,key.rsplit(':',1))
        if (key not in records(s,ctx).get('checkpoints',{}) and limit_reached(s,ctx,mid)
                and (victory_location(mid,loc) or isinstance(entry,str) and is_technology(s,ctx,entry)
                     or isinstance(entry,dict) and entry.get('kind') in ('dehaka_organ','dehaka_gene','cards'))):
            return checkpoint_reward_text(s,checkpoint_payout(ctx,{'kind':'credits','amount':max(0,int(ctx.slay_config.get('item_credit_reward',50)))}))
        if isinstance(entry,dict) and entry.get('kind')=='credits' and key in records(s,ctx).get('checkpoints',{}):
            return checkpoint_reward_text(s,entry)
        if __import__('slay_commanders').recruitment_id(ctx.slay_config):
            if victory_location(mid,loc) or isinstance(entry,str) and is_technology(s,ctx,entry):
                return lang('Technology draw','科技抽取')
        return checkpoint_reward_text(s,checkpoint_payout(ctx,entry) if key not in records(s,ctx).get('checkpoints',{}) else entry)
    def exact(ctx, location_id):
        if not enabled(ctx):return old_exact(ctx,location_id)
        ledger=records(s,ctx).get('checkpoints',{})
        key=location_key(ctx,ledger,location_id)
        if key is not None:return checkpoint_label(ctx,key,ledger[key])
        plan=checkpoint_plan(s,ctx)
        key=location_key(ctx,plan,location_id)
        return checkpoint_label(ctx,key,plan[key]) if key is not None else lang('No checkpoint reward assigned','该检查点没有配置奖励')
    s.exact_item_for_location=exact
    old_rewrite = s.rewrite_print_json_for_effective_rewards
    def rewrite(ctx,args):
        if not enabled(ctx) or args.get('type')!='ItemSend':return old_rewrite(ctx,args)
        item=args.get('item');location=getattr(item,'location',None)
        ledger=records(s,ctx).get('checkpoints',{})
        key = location_key(ctx, ledger, location)
        if key is None:
            ledger = checkpoint_plan(s,ctx)
            key = location_key(ctx, ledger, location)
        if key is None:return args
        rewritten=copy.deepcopy(args)
        from slay_zhcn import tr
        text=tr(checkpoint_label(ctx,key,ledger[key]))
        for part in rewritten.get('data',[]):
            kind=part.get('type')
            if kind=='item_id' or getattr(kind,'value',None)=='item_id':
                part.clear();part.update(text=text,type='color',color='green');break
        return rewritten
    s.rewrite_print_json_for_effective_rewards=rewrite
    old_augment, old_raw, old_actual = s.augment_network_items, s._raw_logic_owned_item_counts, s._actual_item_counts
    old_duplicates = s.sync_duplicate_item_replacements
    start_item_names = {v.code:n for n,v in s._item_table().items() if v.code is not None}
    def native_start_items(ctx):
        signature=tuple(item.item for item in getattr(ctx,'items_received',[]) if item.location==-2)
        if getattr(ctx,'_slay_start_items_signature',None)!=signature:
            ctx._slay_start_items_signature=signature
            ctx._slay_start_items_counts=Counter(start_item_names[code] for code in signature if code in start_item_names)
        return ctx._slay_start_items_counts.copy()
    s._raw_logic_owned_item_counts = lambda ctx: native_start_items(ctx) if enabled(ctx) else old_raw(ctx)
    s._actual_item_counts = lambda ctx: native_start_items(ctx) if enabled(ctx) else old_actual(ctx)
    s.sync_duplicate_item_replacements = lambda ctx: None if enabled(ctx) else old_duplicates(ctx)
    def augment(ctx, items, item_list):
        if not enabled(ctx): return old_augment(ctx, items, item_list)
        from NetUtils import NetworkItem
        items[:] = [item for item in items if item.location == -2]
        by_code = Counter(item.item for item in items)
        for name, count in s.state(ctx).get('purchases', {}).items():
            data = item_list.get(name)
            if data is None or data.code is None: continue
            amount = s._effective_shop_copies(name, max(0, int(count)))
            cap = s._max_owned_copies(data)
            if cap is not None: amount = max(0, min(amount, cap - by_code[data.code]))
            items.extend(NetworkItem(data.code, 0, 0, int(data.classification)) for _ in range(amount))
            by_code[data.code] += amount
    s.augment_network_items = augment
    old_nodes, old_credit, old_purchase = s.nodes, s._is_credit_replacement_location, s.purchase
    old_risk, old_commit, old_frontier = s.mission_is_difficulty_outlier, s.commit_mission, s.current_frontier
    def nodes(ctx):
        if not enabled(ctx): return old_nodes(ctx)
        result = s._merged_nodes(ctx)
        from slay_events import room_key
        events = s.state(ctx).get('rooms', {}).get('events', {})
        for mid, data in result.items():
            data['danger_credit_bonus'] = 0
            if data.get('room_type'):
                data.update(mutators=[], blessings=[], credit_reward=0)
            if data.get('room_type') == 'event':
                record = events.get(room_key(s, ctx, data, mid))
                if record and record.get('selected'):
                    data['mission_name'] = record['title']; data['event_record'] = record
        return result
    s.nodes = nodes
    s._is_credit_replacement_location = lambda ctx, loc: False if enabled(ctx) else old_credit(ctx, loc)
    s.mission_is_difficulty_outlier = lambda ctx, mid: bool((s.node(ctx, mid) or {}).get('high_risk')) if enabled(ctx) else old_risk(ctx, mid)
    def frontier(ctx):
        choices = old_frontier(ctx)
        if not enabled(ctx): return choices
        focus = records(s, ctx).get('focus', {})
        preferred = [mid for mid in choices if not (s.node(ctx, mid) or {}).get('room_type')
                     and 2 <= s.node(ctx, mid).get('act_floor', 99) <= 6
                     and s.node(ctx, mid).get('race', '').lower() == focus.get(str(s.node(ctx, mid).get('act')))]
        return [mid for mid in choices if mid in preferred or (s.node(ctx,mid) or {}).get('room_type')] if preferred else choices
    s.current_frontier = frontier
    # Native commit still consumes native blessing/boon charges and locks the route.
    def purchase(ctx, name, **kwargs):
        if enabled(ctx) and not merchant_open(s, ctx):
            return False, lang('Purchases are only available at a merchant.', '只能在神秘小贩站购买物品。')
        before = dict(s.state(ctx).get('purchases', {})) if enabled(ctx) else {}
        result = old_purchase(ctx, name, **kwargs)
        if enabled(ctx) and result[0]:
            rec = records(s, ctx); rec.setdefault('awarded', []).append(name)
            counts = rec.setdefault('acquired', {'items': 0, 'units': 0, 'upgrades': 0})
            for item, number in s.state(ctx).get('purchases', {}).items():
                gained = max(0, number - before.get(item, 0))
                if gained:
                    rec['awarded'].append(item)
                    counts['items'] += gained
                    counts['units' if s.shop_category_for_item(item, ctx) in UNIT_CATEGORIES else 'upgrades'] += gained
            if name.startswith(s.BOON_PREFIX):counts['items']+=1
            s._persist_state(ctx)
        return result
    s.purchase = purchase
    from slay_adventure_gear import install as install_gear
    install_gear(s)


def open_room(manager, mid):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_command_ui import label, control, open_console
    from slay_theme import panel
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.popup import Popup
    from kivy.metrics import dp
    kind = s.node(manager.ctx, mid).get('room_type')
    if kind == 'merchant':
        if not s.can_launch(manager.ctx, mid): return
        popup=getattr(manager,'slay_shop_popup',None)
        if popup and getattr(popup,'_is_open',False):return
        if enter_merchant(s,manager.ctx,mid):open_console(manager,True)
        return
    if kind != 'gift' or not s.can_launch(manager.ctx, mid): return
    from slay_adventure_gear import gift_choice_items
    if gift_choice_items(s,manager.ctx,mid):
        from slay_adventure_gear import open_supply
        open_supply(manager,mid,any_choice=True);return
    from slay_room_ui import event_shell,event_option,room_icon
    from slay_command_ui import local_icon
    from slay_adventure_gear import POTION,RELIC,icon_path,description
    from slay_initial_relics import first_gift,GIFT_TEXT
    initial=first_gift(s,manager.ctx,mid)
    story=lang(*GIFT_TEXT) if initial else lang('Choose one opening gift for this act.','选择当前星区的一项初始馈赠。')
    popup,content,footer,status=event_shell(lang('Initial Gift','初始馈赠'),story)
    manager.slay_gift_popup=popup;popup.gift_options=[]
    status.text=lang('Choose one of three','三选一') if initial else lang('Opening Gift','初始馈赠')
    from slay_zhcn import tr
    for option in gift_options(s,manager.ctx,mid):
        ident=option['id'];text=tr(option['title']);detail='';image=room_icon('gift')
        if option.get('items'):
            image=local_icon(option['items'][0],s.shop_entry_icon(option['items'][0]))
            detail=lang('Includes this unit and its specific technologies.','包含该单位及其专属科技。')
        elif ident=='potions':
            image=__import__('slay_theme').ASSETS/'icons/btn-building-terran-supplydepot.png'
            detail=lang('Increase supply capacity by 2 (maximum 10) and receive two random consumables. Support capacity stays at six.','物资栏位上限增加2（最多10格），随机获得两件消耗品（物资或支援）。支援栏位固定为6格。')
        elif option.get('relic'):
            image=icon_path(RELIC+option['relic']);detail=description(s,RELIC+option['relic'])
            if initial:detail=__import__('slay_adventure_gear').effect_description(s,RELIC+option['relic'])
        elif ident=='choice':
            detail=lang('Choose three different units or technologies. Each selection is saved.','累计选择三个不同的单位或科技，每次领取均会保存。')
        def choose(_,ident=ident):
            if ident=='choice':
                from slay_adventure_gear import open_supply
                popup.dismiss();open_supply(manager,mid,any_choice=True);return
            if claim_gift(manager.ctx,mid,ident):
                popup.dismiss();manager.first_check=True;__import__('slay_command_ui').refresh_route(manager)
        widget=event_option(content,text,detail,image,choose,badge=lang('INITIAL','初始') if initial else '')
        if option.get('items')==[]:widget.disabled=True
        popup.gift_options.append(widget)
    footer.bind(on_release=lambda *_:popup.dismiss())
    popup.open()



def open_sale(manager):
    from slay_command_ui import open_console
    open_console(manager,False,sale=True)
