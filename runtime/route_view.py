"""Serialize the active act while keeping concealed battle identities private."""
from functools import lru_cache
from pathlib import Path
import os
import re
import struct
import logging


ROOM_LABELS = {"gift": "初始馈赠", "mystery": "随机事件点", "event": "未知信号点",
               "chest": "军需补给点", "merchant": "神秘小贩"}
RACE_LABELS = {"terran": "人类", "zerg": "异虫", "protoss": "星灵"}




# Fog and tileset strings precede the camera rectangle in MapInfo.
_BOUNDS = re.compile(rb'[a-zA-Z0-9_]+\x00[a-zA-Z0-9_]+\x00')
_HQ = dict.fromkeys(('Hatchery', 'Lair', 'Hive', 'PrimalTownHall'), 'zerg')
_HQ.update(dict.fromkeys(('CommandCenter', 'OrbitalCommand', 'PlanetaryFortress'), 'terran'))
_HQ['Nexus'] = 'protoss'


def _relief(sync, left, bottom, right, top):
    """Read only the playable vertices. SMAP stores signed height and cliff level, south first."""
    if not sync or len(sync) < 64 or not sync.startswith(b'SMAP'):
        return None
    version, width, height = struct.unpack_from('<III', sync, 4)
    if version != 102 or width <= right or height <= top or len(sync) != 64 + 4*width*height:
        return None
    import base64
    # A single byte per vertex keeps the briefing frame small.
    row = struct.Struct('<' + 'h2x' * (right-left+1))
    samples = [value for y in range(top, bottom-1, -1)
               for value in row.unpack_from(sync, 64 + 4*(width*y+left))]
    low, high = min(samples), max(samples)
    if high <= low:
        return None
    return base64.b64encode(bytes((v-low)*255//(high-low) for v in samples)).decode('ascii')


def _terrain_intel(info, objects, pixels, races, sync=None):
    import xml.etree.ElementTree as ET
    match = _BOUNDS.search(info, 36, 160)
    if not info.startswith(b'IpaM') or not match or len(info) < match.end()+16:
        return None
    left, bottom, right, top = struct.unpack_from('<4i', info, match.end())
    width, height = right-left, top-bottom
    # Different exports use different scales. Some terrain is fully black at the edge.
    if not (0 <= left < right <= 512 and 0 <= bottom < top <= 512):
        return None
    sx, sy = pixels[0]/width, pixels[1]/height
    if not 0.5 <= sx <= 8 or abs(sx/sy - 1) > 0.015:
        return None
    sites = []
    intel = dict(width=width, height=height, sites=sites)
    relief = _relief(sync, left, bottom, right, top)
    if relief:
        intel['relief'] = relief
    if not objects:
        return intel
    try:
        root = ET.fromstring(objects)
    except ET.ParseError:
        return intel
    points = {k: [] for k in ('base', 'danger', 'watch', 'minerals', 'gas')}
    starts = []
    escort = {}
    for obj in root:
        if obj.tag not in ('ObjectUnit', 'ObjectPoint'):
            continue
        try:
            x, y = map(float, obj.get('Position', '').split(',')[:2])
        except ValueError:
            continue
        if not (left <= x <= right and bottom <= y <= top):
            continue
        if obj.tag == 'ObjectPoint':
            waypoint = re.fullmatch(r'Colonist Route (\d{3})', obj.get('Name', ''))
            if waypoint:
                escort[int(waypoint[1])] = [round(100*(x-left)/width,2), round(100*(top-y)/height,2)]
            if obj.get('Type') == 'StartLoc' and re.search(r'(?<![A-Za-z0-9])P0?1(?!\d)', obj.get('Name',''), re.I):
                starts.append((x,y))
            continue
        link = obj.get('UnitType', '').removeprefix('AP_')
        player = obj.get('Player','')
        if link in _HQ:
            if player == '1':
                points['base'].append((x,y))
            elif player.isdigit() and int(player)>1 and _HQ[link] in races:
                points['danger'].append((x,y))
        elif link.endswith('MineralField'):
            points['minerals'].append((x,y))
        elif link.endswith('Geyser') and 'Flame' not in link:
            points['gas'].append((x,y))
        elif link == 'XelNagaTower':
            points['watch'].append((x,y))
    # The Evacuation uses descending indices for the colonists' orders.
    if set(escort) == set(range(22)):
        intel['escortRoute'] = [escort[i] for i in reversed(range(22))]
    if not points['base']:
        points['base'] = starts[:1]
    for kind, entries in points.items():
        groups = []
        radius = {'minerals': 10, 'gas': 4, 'danger': 12}.get(kind, 3)
        for x, y in sorted(entries):
            for i, (cx, cy, n) in enumerate(groups):
                if (cx-x)**2 + (cy-y)**2 <= radius**2:
                    groups[i] = ((cx*n+x)/(n+1), (cy*n+y)/(n+1), n+1)
                    break
            else:
                groups.append((x,y,1))
        for x, y, _ in groups:
            sites.append(dict(kind=kind, x=round(100*(x-left)/width,2), y=round(100*(top-y)/height,2)))
    return intel


@lru_cache(maxsize=12)
def _scout(path, modified, races):
    import base64
    from io import BytesIO
    from PIL import Image
    if path.is_file():
        import mpyq
        with path.open('rb') as stream:
            archive = mpyq.MPQArchive(stream, listfile=False)
            data = archive.read_file('Minimap.tga')
            objects = archive.read_file('Objects')
            info = archive.read_file('MapInfo')
            sync = archive.read_file('t3SyncHeightMap')
    else:
        data = (path / 'Minimap.tga').read_bytes()
        objects = (path / 'Objects').read_bytes() if (path / 'Objects').is_file() else None
        info = (path / 'MapInfo').read_bytes() if (path / 'MapInfo').is_file() else None
        sync = (path / 't3SyncHeightMap').read_bytes() if (path / 't3SyncHeightMap').is_file() else None
    with Image.open(BytesIO(data)) as image:
        # The SC2 export pads the playable rectangle to a power of two.
        rgb = image.convert('RGB')
        rgb = rgb.crop(rgb.getbbox())
        intel = _terrain_intel(info or b"", objects, rgb.size, races, sync)
        rgb.thumbnail((512, 512))
        result = BytesIO()
        rgb.save(result, 'PNG')
    frame = dict(terrain='data:image/png;base64,' + base64.b64encode(result.getvalue()).decode('ascii'))
    if intel:
        frame['terrainIntel'] = intel
    return frame


def battlefield_preview(mission):
    base = os.environ.get('SC2PATH')
    name = getattr(mission, 'map_file', '')
    if not base or not name or Path(name).name != name:
        return {}
    try:
        from worlds.sc2.mission_tables import MissionFlag
        root = Path(base) / 'Maps' / 'ArchipelagoCampaign'
        path = next(root.glob('*/' + name + '.SC2Map'), None)
        if path is None:
            return {}
        races = tuple(r for r in RACE_LABELS if mission.flags & MissionFlag['Vs'+r.title()]
                      and not mission.flags & MissionFlag['Ai'+r.title()+'Ally'])
        files = [path] if path.is_file() else [path / 'Minimap.tga', path / 'Objects', path / 'MapInfo', path / 't3SyncHeightMap']
        return _scout(path, tuple(f.stat().st_mtime_ns for f in files if f.exists()), races)
    except Exception:
        logging.getLogger(__name__).warning("Cannot load terrain for %s",name,exc_info=True)
        return {}


def battle_race(mid, node):
    race = str(node.get("race", "")).lower()
    if node.get("launch_mission_id") or race not in RACE_LABELS:
        from worlds.sc2.mission_tables import MissionFlag, lookup_id_to_mission
        mission = lookup_id_to_mission.get(int(node.get("launch_mission_id") or mid))
        if mission:
            race = mission.race.name.lower()
            if race == "any":
                factions = [key for key in RACE_LABELS if mission.flags & MissionFlag[key.title()]]
                if len(factions) == 1:
                    race = factions[0]
    return RACE_LABELS.get(race)


def fog_battle_label(mid, node):
    faction = battle_race(mid, node)
    return f"战斗关卡（{faction}）" if faction else "战斗关卡"


def is_boss(node):
    return (node.get("room_type") or "battle") == "battle" and bool(node.get("boss") or node.get("act") == 4)


def can_preview(node, vision, view_act):
    kind = node.get("room_type") or "battle"
    return (vision and kind in ("battle", "event", "chest") or
            is_boss(node) and node.get("act") == view_act)


def chart_act(nodes, reachable, view_act):
    if view_act is not None:
        return view_act
    current = next((nodes[mid] for mid in sorted(reachable) if mid in nodes), {})
    return current.get("act")


def encounter_marks(rules, ctx, mid, node):
    boss = is_boss(node)
    return boss, not boss and bool(rules.mission_is_difficulty_outlier(ctx, mid))


def chart_snapshot(rules, ctx, nodes, reachable, translate, view_act=None):
    from slay_expedition import hidden
    act = chart_act(nodes, reachable, view_act)
    completed = rules.completed_mission_ids(ctx)
    vision = __import__("slay_tassadar").has(rules,ctx,"vision")
    chart = []
    for mid, node in nodes.items():
        if node.get("act") != act or mid not in ctx.mission_id_to_location_ids:
            continue
        kind = node.get("room_type") or "battle"
        free = ctx.slay_config.get("developer_free_select") is True and kind == "battle"
        boss, risk = encounter_marks(rules, ctx, mid, node) if kind == "battle" else (False, False)
        concealed = not (vision or free or boss) and hidden(rules, ctx, mid)
        if kind == "battle":
            name = fog_battle_label(mid, node) if concealed else translate(node.get("mission_name", ""))
        else:
            name = ROOM_LABELS.get(kind, "未知节点")
        chart.append(dict(id=mid, layer=node.get("layer",0), lane=node.get("lane",0),
                          x=node.get("route_x"), next=node.get("next",[]),
                          name=name,
                          playerRace=battle_race(mid, node) if kind == "battle" else None,
                          world=node.get("mission_name","") if not concealed and kind=="battle" else "",
                          preview=not free and mid not in reachable and mid not in completed and can_preview(node, vision, act),kind=kind,
                          boss=boss, risk=risk,
                          free=free,frontier=mid in reachable,
                          state="done" if free and mid in completed else "open" if mid in reachable or free else "done" if mid in completed else "locked"))
    return chart
