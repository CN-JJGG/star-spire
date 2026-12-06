"""Standard commander routes, indexed by zero-based floor and native mission ID."""
import random
from collections import defaultdict


def supply_floors(last, seed):
    interior = list(range(1, last))
    rng = random.Random(f"{seed}:standard:supply-floors")
    # Nine guaranteed resupplies distributed across the whole campaign.
    return {rng.choice(interior[i * len(interior) // 9:(i + 1) * len(interior) // 9])
            for i in range(9)}


def supply_nodes(rows, seed):
    floors = defaultdict(list)
    for row in rows:
        floors[int(row["layer"])].append(int(row["mission_id"]))
    last = max(floors)
    required = supply_floors(last, seed)
    result = {mid for floor in required for mid in floors[floor]}
    rng = random.Random(f"{seed}:standard:optional-resupply")
    # Two more detours let players trade a fight for supplies, one per half.
    for start, end in ((1, last // 3 + 1), (last * 2 // 3, last)):
        candidates = [f for f in range(start, end) if f not in required and len(floors[f]) >= 2]
        if candidates:
            result.add(rng.choice(sorted(floors[rng.choice(candidates)])))
    return result


def route_edges(last, capacity, rng, seed):
    required = supply_floors(last, seed)
    widths = [3] + [1] * last
    spare = capacity - sum(widths)
    if spare < 0:
        raise ValueError("Insufficient distinct missions for the Standard route")
    splits = [f for f in range(1, last) if f not in required]
    rng.shuffle(splits)
    for floor in splits[:spare]:
        widths[floor] = 2
    spare = capacity - sum(widths)
    for floor in [f for f in splits if widths[f - 1] >= 2][:spare]:
        widths[floor] = 3

    rows = [[1] if width == 1 else [1, 2] if width == 2 else [0, 1, 2] for width in widths]
    edges = {}
    for floor, lanes in enumerate(rows[:-1]):
        targets = rows[floor + 1]
        # Every lane continues. At equal-width junctions one lane also opens
        # an adjacent path. Only one crossover direction is drawn per junction.
        direction = rng.choice((-1, 1))
        for index, lane in enumerate(lanes):
            if len(lanes) == len(targets):
                exits = [lane]
                if 0 <= index + direction < len(targets):
                    exits.append(targets[index + direction])
            elif len(targets) <= 2:
                exits = [t for t in targets if abs(t - lane) <= 1] or [min(targets, key=lambda t: abs(t - lane))]
            else:
                exits = targets[index:index + 2]
            edges[floor, lane] = [(floor + 1, t) for t in sorted(exits)]
    edges[last, 1] = []
    return edges
