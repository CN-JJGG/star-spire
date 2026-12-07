"""Serialize the active act without exposing hidden encounters to the desktop."""
ROOM_LABELS = {"gift": "初始馈赠", "mystery": "随机事件点", "event": "未知信号点",
               "chest": "军需补给点", "merchant": "神秘小贩"}
RACE_LABELS = {"terran": "人类", "zerg": "异虫", "protoss": "星灵"}


def fog_battle_label(mid, node):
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
    faction = RACE_LABELS.get(race)
    return f"战斗关卡（{faction}）" if faction else "战斗关卡"


def encounter_marks(rules, ctx, mid, node):
    boss = bool(node.get("boss") or node.get("act") == 4)
    return boss, not boss and bool(rules.mission_is_difficulty_outlier(ctx, mid))


def remaining_locations(rules, ctx, mid):
    """战斗节点 tooltip 的未收集清单（Kivy mission_tooltip_section 的最后一段）。

    来源：slay_command_ui.py:1542 取 manager.sort_unfinished_locations(mid)[0]，
    后者见 worlds/sc2/client_gui.py:1774-1797（只留 ctx.missing_locations，
    按 (LocationType, name, id) 排序）；正文 worlds/sc2/slay_the_starcraft.py:11577-11591
    把每条写成「地点 -> item_reward_markup(exact_item_for_location)」—— item 带奖励颜色
    markup（:11371-11449），前端用 Rich 渲染。
    """
    from worlds.sc2.locations import lookup_location_id_to_type
    rows = [(lookup_location_id_to_type[loc], ctx.location_names.lookup_in_game(loc), loc)
            for loc in ctx.locations_for_mission_id(mid) if loc in ctx.missing_locations]
    return [dict(name=name, item=rules.item_reward_markup(rules.exact_item_for_location(ctx, loc)))
            for _, name, loc in sorted(rows)]


# Kivy mission_tooltip_section 的两张严重度色表：突变见 worlds/sc2/slay_the_starcraft.py:11477-11487
# （只有 severity >= 4 才上色），祝福见 :11569。
MUTATION_DANGER_COLORS = {4: "FFB0B0", 5: "FF8888", 6: "FF5C5C", 7: "FF3333"}
BLESSING_COLORS = {1: "72E09D", 2: "65B6FF", 3: "BC7BEE"}
BLESSING_COLOR_FALLBACK = "FFD166"


def mission_effects(rules, ctx, mid, node):
    """tooltip 的突变 / 祝福两段（worlds/sc2/slay_the_starcraft.py:11551-11573）。

    突变先按 _mutation_allowed_for_mission 过滤（:11551），名字走 _mission_effect_name
    （:3715）、说明走 _mission_effect_description（:3729）；颜色按上面的表。前端只排版。
    """
    def row(effect):
        return dict(name=rules._mission_effect_name(ctx, mid, effect),
                    desc=rules._mission_effect_description(ctx, mid, effect))
    mutators = []
    for effect in node.get("mutators", []):
        if not rules._mutation_allowed_for_mission(ctx, int(mid), effect):
            continue
        severity = int(rules.GOLDEN_GOOSE_MUTATIONS.get(str(effect), 0))
        color = MUTATION_DANGER_COLORS[min(7, severity)] if severity >= 4 else None
        mutators.append(dict(row(effect), color=color))
    blessings = [dict(row(effect),
                      color=BLESSING_COLORS.get(int(rules.BLESSING_SEVERITY.get(effect, 1)),
                                                BLESSING_COLOR_FALLBACK))
                 for effect in node.get("blessings", [])]
    return mutators, blessings


def battle_tooltip(rules, ctx, mid, node, status):
    """战斗 tooltip 里除任务名与未收集清单外的各段（mission_tooltip_section, :11497-11593）。

    State（:11533）= node_status 的原值，键见 :11511-11525 的 status_names；
    Layer（:11535）= 节点自带的 layer（前端 +1 显示）；
    Victory reward（:11537）= credit_reward；
    Kerrigan（:11541，带 _progression_owned(ctx, KERRIGAN_UNLOCK) 门槛）与
    Spear of Adun（:11545）= kerrigan / lotv；突变与祝福见 mission_effects。
    """
    mutators, blessings = mission_effects(rules, ctx, mid, node)
    return dict(status=status, reward=int(node.get("credit_reward") or 0),
                kerrigan=bool(node.get("kerrigan")) and rules._progression_owned(ctx, rules.KERRIGAN_UNLOCK),
                lotv=bool(node.get("lotv")), mutators=mutators, blessings=blessings)


def chart_snapshot(rules, ctx, nodes, reachable, translate, view_act=None):
    from slay_expedition import hidden
    from slay_events import record_text
    current = next((nodes[mid] for mid in sorted(reachable) if mid in nodes), {})
    act = view_act if view_act is not None else current.get("act")
    completed = rules.completed_mission_ids(ctx)
    vision = __import__("slay_tassadar").has(rules,ctx,"vision")
    chart = []
    for mid, node in nodes.items():
        if node.get("act") != act or mid not in ctx.mission_id_to_location_ids:
            continue
        kind = node.get("room_type") or "battle"
        # 来源：slay_expedition.py:1102-1105 把已选事件记录挂到节点上（event_record）；
        # 正文用 slay_events.py:403 record_text —— Kivy 的 decorate_node :868-871 也是这么取；
        # 迷雾遮住的节点不发（:879-880 把正文换回房间名）。
        record = node.get("event_record")
        # 老存档里的记录可能缺 title_zh 等键：正文发不出去不能拖垮整帧星图。
        try:
            record_body = record_text(record) if record else ""
        except (KeyError, TypeError, IndexError):
            record_body = ""
        free = ctx.slay_config.get("developer_free_select") is True and kind == "battle"
        # 战争迷雾的判定原值：slay_expedition.py:991-1001（boss 不遮、没开雾或有揭示遗物不遮、
        # 超过当前前沿两层才遮）。Kivy 的 mission_callback 在 can_launch 之后先看它，命中只弹
        # route_notice、不进简报/房间（slay_command_ui.py:1641-1642），所以这里原样发出；
        # vision / 自由选关只放开显示（见下面的 concealed），不放开这道门。
        fogged = hidden(rules, ctx, mid)
        concealed = not (vision or free) and fogged
        boss, risk = encounter_marks(rules, ctx, mid, node) if not concealed and kind == "battle" else (False, False)
        if kind == "battle":
            name = fog_battle_label(mid, node) if concealed else translate(node.get("mission_name", ""))
        else:
            name = ROOM_LABELS.get(kind, "未知节点")
        status = rules.node_status(ctx, mid)
        chart.append(dict(id=mid, layer=node.get("layer",0), lane=node.get("lane",0),
                          lane_count=max(2,int(node.get("lane_count",3))),
                          x=node.get("route_x"), next=node.get("next",[]),
                          name=name,
                          world=node.get("mission_name","") if not concealed and kind=="battle" else "",
                          preview=not free and vision and mid not in reachable and mid not in completed and kind in ("battle","event","chest"),kind=kind,
                          boss=boss, risk=risk,
                          free=free,hidden=fogged,frontier=mid in reachable,
                          **({"remaining": remaining_locations(rules, ctx, mid),
                              **battle_tooltip(rules, ctx, mid, node, status)}
                             if kind == "battle" and not concealed and int(mid) > 0 else {}),
                          **({"event_record": record_body}
                             if kind == "event" and record and not concealed else {}),
                          state="selected" if status=="selected" else "abandoned" if status=="abandoned" else
                                "done" if free and mid in completed else "open" if mid in reachable or free else "done" if mid in completed else "locked"))
    return chart
