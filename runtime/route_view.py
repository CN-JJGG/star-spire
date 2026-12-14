"""Serialize the active act while keeping concealed battle identities private."""
ROOM_LABELS = {"gift": "初始馈赠", "mystery": "随机事件点", "event": "未知信号点",
               "chest": "军需补给点", "merchant": "神秘小贩"}
RACE_LABELS = {"terran": "人类", "zerg": "异虫", "protoss": "星灵"}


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
