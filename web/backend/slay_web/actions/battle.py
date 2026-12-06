"""战斗与房间流程：任务简报、启动、跳关，以及 select/preview/choose 的连续流程。

房间流程的每一步都读上一步算出的 kind/preview，不能按 action 切开，整段进 room()，
分支顺序与 session() 里逐字一致。
"""
import asyncio
import sys

from .events import gift_catalog, gift_scene, unavailable_reason

BATTLE_LOCK_NOTICE = "本关已开始。商店和指挥官设施仅供查看，胜利进入下一层后可调整。"


def battle_committed(rules, ctx):
    path = rules.chosen_path(ctx)
    if not path:
        return False
    mid = path[-1]
    if (rules.node(ctx, mid) or {}).get("room_type") not in (None, "", "battle"):
        return False
    # Endless floors can reuse the same mission ID. Advancing clears the selection.
    if rules.endless_mode(ctx):
        return True
    return not (ctx.is_mission_completed(mid) or (ctx.finished_game and mid in ctx.final_mission_ids))


async def skip_battle(rules, ctx, mid, floor_token):
    from NetUtils import ClientStatus
    from worlds.sc2.client import get_location_id, VICTORY_CACHE_OFFSET, VICTORY_MODULO

    floor = rules.state(ctx).get("endless", {}).get("floor", -1)
    if (ctx.slay_config.get("developer_skip_battles") is not True
            or type(mid) is not int or type(floor_token) is not int or floor_token != floor
            or (ctx.sc2_run_task is not None and not ctx.sc2_run_task.done())
            or mid not in ctx.mission_id_to_location_ids or mid not in rules.current_frontier(ctx)
            or ((rules.node(ctx, mid) or {}).get("room_type") or "battle") != "battle"
            or not rules.can_launch(ctx, mid)):
        return "当前无法跳过这场战斗。"
    if ctx.slot is None or not ctx.server or not ctx.server.socket.open:
        return "旅程尚未连接，请在连接恢复后重试。"

    victory = get_location_id(mid, 0)
    endless = rules.endless_mode(ctx)
    goal = (not endless and mid in ctx.final_mission_ids
            and set(ctx.final_locations) <= ctx.checked_locations | {victory})
    if not rules.commit_mission(ctx, mid):
        return "路线已变化，请重新选择关卡。"
    messages = []
    if not goal or ctx.slot_data_version >= 4:
        locations = [victory] + sorted(get_location_id(mid, obj) for obj in ctx.mission_id_to_location_ids[mid]
                                       if obj % VICTORY_MODULO >= VICTORY_CACHE_OFFSET)
        mode = ctx.slay_config.get("game_mode")
        if mode == "expedition":
            from slay_expedition import checkpoint
            checkpoint(ctx, mid, locations)
        elif mode == "adventure":
            from slay_checkpoint_cards import standard_checks
            standard_checks(rules, ctx, mid, locations)
        messages.append({"cmd": "LocationChecks", "locations": locations})
    if goal:
        messages.append({"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL})
    await ctx.send_msgs(messages)
    if messages[0]["cmd"] == "LocationChecks":
        try:
            async with asyncio.timeout(8):
                while victory not in ctx.checked_locations:
                    await asyncio.sleep(.05)
        except TimeoutError:
            return "尚未收到胜利结算回执，请刷新航线查看进度。"
    from slay_adventure_shop import record_victory
    record_victory(rules,ctx,mid,floor,played=False)
    if endless:
        rules.complete_endless_mission(ctx, mid, floor)
    if goal:
        ctx.finished_game = True
    return ""


async def room(env, payload):
    command = payload
    action = command.get("action")
    rules, ctx = env.rules, env.ctx
    events, expedition, gear = env.events, env.expedition, env.gear
    supply_cache = env.supply_cache
    emit, running, report = env.emit, env.running, env.report
    standard_gift = env.standard_gift
    show_briefing, start_practice = env.show_briefing, env.start_practice
    mid = command.get("mission")
    if action == "developer_play":
        if not env.free_select or type(mid) is not int or mid not in env.free_ids or running():
            emit("notice",message="当前无法试玩该关卡。")
            return
        start_practice(mid,bool(command.get("windowed")),mid)
        ctx.sc2_run_task.add_done_callback(lambda task: report() if not ctx.exit_event.is_set() else None)
        emit("launch",accepted=True)
        return
    developer_room = env.developer_enabled and env.active_developer_mid is not None and mid == env.active_developer_mid and action == "choose"
    if action == "start_developer_event":
        ident = command.get("option")
        if not env.developer_enabled or running() or not isinstance(ident,str) or ident not in events.EVENTS:
            emit("notice",message="当前无法触发该开发者事件。")
            return
        mid = env.developer_events.prepare(ctx,ident)
        if mid is None:
            emit("notice",message="请在战斗结束后从星图触发事件。")
            return
        env.active_developer_mid = mid
        developer_room = True
        action = "launch"
    free_battle=(env.free_select and type(mid) is int and mid in ctx.mission_id_to_location_ids and
                 mid in rules.nodes(ctx) and (rules.node(ctx,mid) or {}).get("room_type") in (None,"","battle"))
    if not (developer_room or free_battle) and standard_gift() and not running():
        from slay_initial_relics import gift_options,record_gift
        options=gift_options(rules,ctx,-1)
        if mid==-1 and action=="choose" and any(o["id"]==command.get("option") for o in options):
            selected=command["option"]
            def claim_opening():
                if not gear.add_gear(rules,ctx,gear.RELIC+selected):return False
                rules.state(ctx).setdefault("rooms",{})["standard_initial_gift"]=selected
                record_gift(rules,ctx,-1,options,selected)
                return True
            if expedition.transaction(rules,ctx,claim_opening):
                report()
                return
        gift_scene(env,-1,options)
        return
    with env.read_scope(ctx):
        preview=(action=="preview" and mid in ctx.mission_id_to_location_ids and
                 __import__("slay_tassadar").has(rules,ctx,"vision") and
                 (rules.node(ctx,mid) or {}).get("room_type") in (None,"battle","event","chest"))
        replay=free_battle and ctx.is_mission_completed(mid)
        if running() or (not preview and not developer_room and not replay and
                         ((not free_battle and mid not in rules.current_frontier(ctx)) or not rules.can_launch(ctx,mid))):
            emit("notice", message="节点状态已变化，请重新选择。")
            report()
            return
        kind = "event" if developer_room else (rules.node(ctx,mid) or {}).get("room_type") or "battle"
    if not preview and action in ("select","launch","skip_battle"):
        env.focused_mid=mid
    if action == "skip_battle":
        try:
            message = await skip_battle(rules, ctx, mid, command.get("floorToken"))
        except Exception:
            import logging
            logging.exception("Developer battle skip")
            message = "跳关结算失败，可在运行日志中查看详情。"
        if message:
            emit("notice", message=message)
        report()
        return
    if preview:action="inspect" if kind=="battle" else "launch"
    if action == "select":
        action = "inspect" if kind == "battle" else "launch"
    if action == "launch" and kind == "mystery":
        from slay_adventure_shop import reveal
        reveal(rules,ctx,mid)
        kind = (rules.node(ctx,mid) or {}).get("room_type") or "battle"
        if kind == "battle":
            action = "inspect"
    if kind == "battle" and (action == "inspect" or action == "launch" and "windowed" not in command):
        try:
            show_briefing(mid,preview)
        except Exception:
            import traceback
            traceback.print_exc(file=sys.stderr)
            emit("notice", message="无法读取该关卡的任务简报。可在运行日志查看详情并重新选择。")
            report()
        return
    if action == "launch" and kind == "battle":
        if "windowed" in command:
            from worlds.sc2 import SC2World
            SC2World.settings.game_windowed_mode = bool(command["windowed"])
        if replay:
            start_practice(mid,bool(command.get("windowed")))
            accepted=True
        else:
            accepted = ctx.play_mission(mid)
        emit("launch", accepted=accepted)
        if not accepted:
            # play_mission 的几种 False（client.py:1160-1196）：游戏还在跑、服务端未连上、关卡不在航线上。
            # Kivy 那边是 route_notice 的「航线状态」弹窗（slay_mission_briefing.py:344-349），Web 用 notice。
            emit("notice", message="无法开始任务：游戏仍在运行、旅程尚未连接，或这条航线已经变化。请回到航线确认后重试。")
        if accepted and ctx.sc2_run_task:
            ctx.sc2_run_task.add_done_callback(lambda task: report() if not ctx.exit_event.is_set() else None)
    elif action == "launch" and kind == "gift":
        if gear.gift_choice_items(rules,ctx,mid):gift_catalog(env,mid)
        else:gift_scene(env,mid,expedition.gift_options(rules,ctx,mid))
        return
    elif action == "launch" and kind == "merchant":
        if running() or battle_committed(rules, ctx):
            emit("notice", message=BATTLE_LOCK_NOTICE)
            return
        if expedition.enter_merchant(rules,ctx,mid):
            emit("shop",**env.shop.snapshot(),running=False)
            return
    elif action == "launch" and kind == "chest":
        # 页头军费：与 route 快照同源（session.py:316 的 rules.credits(ctx)），Kivy 的 event_shell 读实时值。
        emit("choices",credits=rules.credits(ctx),**supply_cache.cards(rules,ctx,mid,preview))
        return
    elif action == "choose" and kind == "chest":
        key = command.get("option")
        if not supply_cache.claim(rules,ctx,mid,key):
            emit("notice",message="该物品当前无法领取。")
        elif key == "@reroll":
            emit("choices",credits=rules.credits(ctx),**supply_cache.cards(rules,ctx,mid,preview))
            return
    elif action == "launch" and kind == "event":
        record = events.encounter(ctx,mid,preview=True) if preview else events.encounter(ctx,mid)
        if record:
            def emit_event_scene(rec):
                eid = rec.get("event_id")
                choices = [dict(id=o["id"], title=o["title_zh"], description=__import__("event_copy").option_markup(o,ctx)+unavailable_reason(env,o),available=not preview and events.option_available(rules,ctx,o))
                           for o in rec["options"]]
                definition=events.saved_event_definition(rec)[1]
                title=rec["title_zh"]+(f" · 再撑一会 {rec['hold_on_count']}" if rec.get("hold_on_count") else "")
                ec=__import__("event_copy")
                story=ec.narrative(definition["description"][1],eid)
                if rec.get("last_outcome_zh"):
                    lost=rec.get("last_lost_name")
                    lost_line=f"\n[color=EF8580]已失去科技：{__import__('slay_zhcn').tr(rules.shop_entry_display_name(lost))}[/color]" if lost else ""
                    story=f"[color=E9C987]【第 {rec.get('hold_on_count',1)} 次再撑一会】[/color]\n"+ec.narrative(rec["last_outcome_zh"],eid)+lost_line+"\n\n"+story
                emit("choices",mission=mid,credits=rules.credits(ctx),title=title,scene="event",preview=preview,art=definition.get("scene_art") or definition.get("illustration",""),story=story,options=choices)
            emit_event_scene(record)
            return
    elif action == "choose" and kind in ("gift","event"):
        option=command.get("option","")
        if kind=="gift" and any(o["id"]=="choice" for o in expedition.gift_options(rules,ctx,mid)):
            if option=="choice" or option.startswith("page:"):
                page=option[5:] if option.startswith("page:") else ""
                gift_catalog(env,mid,int(page) if page.isdigit() else 0)
                return
            if option.startswith("take:"):
                if gear.claim_gift_choice(ctx,mid,option[5:]) and mid not in rules.current_frontier(ctx):report()
                else:gift_catalog(env,mid)
                return
        record=events.encounter(ctx,mid) if kind=="event" else None
        choose = expedition.claim_gift if kind == "gift" else events.resolve
        if not choose(ctx,mid,command.get("option")):
            emit("notice",message="此选择当前不可领取。")
        elif record:
            latest=events.encounter(ctx,mid) or record
            if not latest.get("selected"):
                eid=latest.get("event_id")
                choices=[dict(id=o["id"],title=o["title_zh"],description=__import__("event_copy").option_markup(o,ctx)+unavailable_reason(env,o),available=not preview and events.option_available(rules,ctx,o)) for o in latest["options"]]
                definition=events.saved_event_definition(latest)[1]
                title=latest["title_zh"]+(f" · 再撑一会 {latest['hold_on_count']}" if latest.get("hold_on_count") else "")
                ec=__import__("event_copy")
                lost=latest.get("last_lost_name")
                lost_line=f"\n[color=EF8580]已失去科技：{__import__('slay_zhcn').tr(rules.shop_entry_display_name(lost))}[/color]" if lost else ""
                story=f"[color=E9C987]【第 {latest.get('hold_on_count',1)} 次再撑一会】[/color]\n"+ec.narrative(latest.get("last_outcome_zh",""),eid)+lost_line+"\n\n"+ec.narrative(definition["description"][1],eid)
                emit("choices",mission=mid,credits=rules.credits(ctx),title=title,scene="event",preview=preview,art=definition.get("scene_art") or definition.get("illustration",""),story=story,options=choices)
                return
            picked=next(o for o in latest["options"] if o["id"]==command["option"])
            if developer_room:
                env.active_developer_mid = None
            definition=events.saved_event_definition(latest)[1]
            emit("choices",mission=mid,credits=rules.credits(ctx),title=latest["title_zh"],scene="outcome",art=definition.get("scene_art") or definition.get("illustration",""),story=__import__("event_copy").narrative(picked["outcome_zh"].replace("*砰咚*","砰咚"),latest.get("event_id"))+"\n\n"+__import__("event_copy").option_markup(picked,ctx),options=[])
            return
    else:
        emit("notice",message="该房间的交互尚未接入。")
    report()
