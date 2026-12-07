"""Headless SC2 session. JSON lines over stdio, independently of the desktop UI."""
import asyncio
import inspect
import json
import logging
import os
from pathlib import Path
import sys
from types import SimpleNamespace

protocol = sys.stdout
sys.stdout = sys.stderr

def emit(event, **fields):
    print(json.dumps({"event": event, **fields}, ensure_ascii=True), file=protocol, flush=True)

def session_notice(title, message):
    # SC2 can give the same response after a menu exit and a lost game session.
    exit_responses = {"['A game has not been started yet']", "Game has already ended", "Connection already closed."}
    message = str(message)
    if title in {"关卡启动失败", "Mission launch failed"} and exit_responses.intersection(message.splitlines()):
        if title == "关卡启动失败":
            title = "与当前关卡的连接已结束"
            hint = "如果你在关卡结束前从游戏菜单正常退出，也会看到这条提示。若游戏自行关闭，可以在运行日志中查看错误详情。"
            message = message.removeprefix("失败阶段：")
            return f"{title}\n{hint}\n\n最后记录的阶段：{message}"
        hint = "Leaving through the game menu before the mission ends also shows this notice. If the game closed unexpectedly, check the log for details."
        return f"Mission connection ended\n{hint}\n\n{message}"
    return f"{title}\n{message}"

_FACILITY_AND_SHOP_ACTIONS = frozenset({
    "buy", "lock_tech", "reroll_shop", "shop_service", "developer_buy",
    "facility_buy", "allocate", "primal_edit",
    "mengsk_slider", "mengsk_slot",
    "bounty_accept", "bounty_cancel", "bounty_refresh",
})


def create_mission_context():
    from CommonClient import CommonContext
    from worlds.sc2 import slay_the_starcraft as rules
    from worlds.sc2.client import SC2Context
    from worlds._sc2common.bot.client import Client
    from worlds._sc2common.bot.proto import sc2api_pb2
    import logging

    # This process hosts a single desktop journey. Keep the upstream bot's
    # translations and message formatting before changing the wire transport.
    original_chat = Client.chat_send
    async def send(client, message, team_only):
        if not message.startswith("?"):
            return await original_chat(client, message, team_only)
        result = await client._execute(map_command=sc2api_pb2.RequestMapCommand(trigger_cmd=message))
        if result.map_command.HasField("error"):
            # Some commands are optional on individual campaign maps. Like an
            # unmatched chat trigger they have no effect, but remain diagnosable.
            logging.getLogger("Starcraft2").warning("Map command %s: %s", message.partition(" ")[0], result.map_command)
    Client.chat_send = send

    class MissionContext(SC2Context):
        def on_print_json(self, args):
            if args.get("type") == "ItemSend":
                # Keep the effective reward in the launcher log without queuing
                # the network receipt for the in-game announcement panel.
                return CommonContext.on_print_json(self, rules.rewrite_print_json_for_effective_rewards(self, args))
            return super().on_print_json(args)

    return MissionContext(None, None)

async def session(run, practice=False):
    # Embedded Python uses an isolated ._pth and omits the entry script directory.
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    # 本文件在 app/ 下，backend 在它的上一级；旧写法拼成 app/web/backend，
    # 会话子进程一 import slay_web 就 No module named（真实会话与 close_run_cdp.py 全被挡）。
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"web"/"backend"))
    import journey_saves
    import supply_cache
    import route_view
    from BattleUI.effects import battle_rows, commands as battle_help_commands
    import slay_gear_rules
    slay_gear_rules.mission_help_commands = battle_help_commands
    import slay_mapcache
    slay_mapcache.install()
    from worlds.sc2 import slay_launcher as ap
    from worlds.sc2 import slay_the_starcraft as rules
    from worlds.sc2.client import lookup_id_to_mission
    from CommonClient import server_loop
    from slay_web.actions import dispatch
    from slay_web.actions.battle import BATTLE_LOCK_NOTICE, battle_committed
    from slay_web.assets_url import icons
    manifest = ap.load_manifest(run)
    os.environ[ap.RUN_DIR_ENV] = str(run)
    server = ap.ServerProcess()
    ctx = create_mission_context()
    ctx.gui_error = lambda title, message: emit("notice", message=session_notice(title, message))
    try:
        port = await asyncio.to_thread(server.start, run)
        ctx.auth = ctx.username = manifest["player_name"]
        ctx.server_task = asyncio.create_task(server_loop(ctx))
        await ctx.connect(f"127.0.0.1:{port}")
        async with asyncio.timeout(45):
            while not (ctx.slot is not None and ctx.custom_mission_order and rules.state_ready(ctx)):
                await asyncio.sleep(.1)
        if practice:
            from slay_free_select import play_local
            await play_local(ctx, rules, json.loads((run/"practice.json").read_text("utf8")), emit)
            return
        if not await rules.ensure_checkpoint_rewards(ctx):
            raise RuntimeError("检查点奖励同步失败")
        import slay_expedition as expedition
        import slay_adventure_gear as gear
        import slay_events as events
        import slay_developer_events as developer_events
        from slay_zhcn import tr

        from slay_overmind import migrate_stone
        migrate_stone(rules,ctx)
        from inventory import Inventory
        inventory = Inventory(rules,ctx)
        from shop import Shop
        shop = Shop(rules,ctx)
        from facility import Facility
        facility = Facility(rules,ctx)
        from rewards import RewardQueue
        rewards = RewardQueue(rules,ctx)

        from slay_initial_relics import relic_counter, sync_battles
        from slay_battle_supplies import stored, collect_potion, pending as pending_battle_rewards
        processor=ctx.command_processor(ctx)
        processor.output=lambda message: emit("console",message=str(message))
        developer_enabled = ctx.slay_config.get("developer_events_enabled") is True
        free_select = ctx.slay_config.get("developer_free_select") is True
        from slay_free_select import catalog as battle_catalog, play_copy
        def load_battle_catalog():
            try:
                return battle_catalog()
            except (OSError, RuntimeError) as exc:
                emit("notice",message=f"未能读取已安装的关卡：{exc}")
                return []
        free_battles = load_battle_catalog() if free_select else []
        free_ids = {row["id"] for row in free_battles}
        developer_catalog = [dict(id=key,title=entry["zh"]) for key,entry in events.EVENTS.items()] if developer_enabled else []

        adventure = expedition.enabled(ctx)
        titles = expedition.act_titles(ctx.slay_config, gear.ACTS) if adventure else []

        from slay_performance import read_scope

        env = SimpleNamespace(
            run=run, rules=rules, ctx=ctx, server=server, emit=emit,
            events=events, developer_events=developer_events, expedition=expedition, gear=gear, tr=tr,
            inventory=inventory, shop=shop, facility=facility, rewards=rewards,
            journey_saves=journey_saves, route_view=route_view, supply_cache=supply_cache,
            supply_stored=stored, collect_potion=collect_potion, processor=processor,
            read_scope=read_scope, developer_enabled=developer_enabled,
            developer_catalog=developer_catalog, free_select=free_select,
            free_battles=free_battles, free_ids=free_ids, adventure=adventure, titles=titles,
            active_act=None, view_act=None, focused_mid=None, active_developer_mid=None,
            chamber=None, chamber_visit=None, stop=False)

        @read_scope(ctx)
        def show_briefing(mid,preview=False):
            from slay_mission_briefing import mission_model
            model = mission_model(ctx, mid)
            # 装备留 mission_model 的（含 kind/status/count，slay_mission_briefing.py:66-79）；
            # battle_rows 的遗物行只有 name/description/icon（BattleUI/effects.py:136-137）。
            model["factors"],_,model["events"] = battle_rows(rules,ctx,mid)
            from slay_gear_rules import launch_mission
            info=lookup_id_to_mission[mid]
            node=model["node"]
            act = node.get("act") or 0
            sector = titles[act-1][1] if 1 <= act <= len(titles) else "任务航线"
            boss, risk = route_view.encounter_marks(rules, ctx, mid, node)
            emit("briefing",preview=preview,mission=mid,title=model["name"],english=info.get_short_name(),world=info.mission_name,
                 canSkip=not preview and ctx.slay_config.get("developer_skip_battles") is True and mid in rules.current_frontier(ctx),
                 floorToken=rules.state(ctx).get("endless",{}).get("floor",-1),
                 race=tr(launch_mission(ctx,mid).race.name.title()),sector=sector,
                 floor=node.get("act_floor",node.get("layer",0)),difficulty=node.get("mission_difficulty",""),
                 kind="已通关 · 试玩" if env.free_select and ctx.is_mission_completed(mid) else "首领战斗" if boss else "高危战斗" if risk else "普通战斗",
                 reward=node.get("credit_reward",0),briefingText=tr(ap.BRIEFING_TEXT),**{key:model[key] for key in ("credits","factors","equipment","events","checkpoints")})

        def running():
            return ctx.sc2_run_task is not None and not ctx.sc2_run_task.done()

        launch_mark=[None,None]
        def launching():
            # Kivy 的 manager.launching（worlds/sc2/client_gui.py:153）：play_mission 成功后置位
            # （:1695），任务结束或 bot 连上（setup_done）后由 finish_launching 看门狗清掉
            # （slay_command_ui.py:1479-1488），launch 协程的 finally 再兜一次（slay_launch.py:380）。
            # 上一关的 bot 还挂在 ctx.last_bot 上时不算「已连上」：任务刚出现（≤1s）就 setup_done 的
            # 只可能是旧 bot —— 新 bot 要等 slay_launch.py 把文件准备完才创建。
            task=ctx.sc2_run_task
            if task is None or task.done():return False
            bot=getattr(ctx,"last_bot",None)
            if launch_mark[0] is not task:
                launch_mark[0]=task
                launch_mark[1]=bot if bot is not None and getattr(bot,"setup_done",False) else None
            return bot is None or bot is launch_mark[1] or not getattr(bot,"setup_done",False)

        practice_task = None
        def start_practice(mid, windowed, physical_id=None):
            nonlocal practice_task
            async def play():
                try:
                    await play_copy(run,ctx,mid,windowed,emit,physical_id)
                except (OSError, ValueError) as exc:
                    emit("notice",message=f"无法启动试玩：{exc}")
            practice_task = ctx.sc2_run_task = asyncio.create_task(play())

        def victories():
            if rules.endless_mode(ctx):
                return [(str(i),n) for i,n in enumerate(rules.state(ctx)["endless"]["history"],1)
                        if n.get("room_type") in (None,"","battle")]
            path=rules.chosen_path(ctx)
            return [(str(mid),rules.node(ctx,mid) or {}) for mid in path
                    if (ctx.is_mission_completed(mid) or (ctx.finished_game and mid in ctx.final_mission_ids))
                    and (rules.node(ctx,mid) or {}).get("room_type") in (None,"","battle")]

        def slot_name(node, endless_floor=None):
            kind=node.get("room_type")
            title={"gift":"初始馈赠","event":"未知信号点","merchant":"神秘小贩","chest":"军需补给点"}.get(kind)
            title=title or tr(node.get("mission_name") or "旅程起点")
            floor=endless_floor or int(node.get("layer") or 0)+1
            act=node.get("act")
            if act and "act_floor" in node:
                return f"第{act}区域 第{int(node['act_floor'])+1}层 · {title}"
            return f"第{floor}层 · {title}"

        def capture_battle_journey(mid, native_checkpoints=None):
            from worlds.sc2.mission_tables import lookup_id_to_mission
            node=rules.node(ctx,mid) or {"mission_name":lookup_id_to_mission[mid].mission_name}
            floor=int(rules.state(ctx)["endless"]["floor"])+1 if rules.endless_mode(ctx) else None
            suffix=" · 原生存档同步" if native_checkpoints is not None else " · 战中旅程快照"
            name=slot_name(node,floor)+suffix
            journey_saves.capture(run,rules,ctx,server,name,"manual",battle_mission=mid,
                                  native_checkpoints=native_checkpoints)
            return name

        if not practice:
            ctx.slay_capture_battle_journey=capture_battle_journey

        seen_key="desktop_autosaved_victories"
        rooms=rules.state(ctx).setdefault("rooms",{})
        if seen_key not in rooms:
            rooms[seen_key]=[key for key,_ in victories()]
            rules._persist_state(ctx)
        last_failure=None
        def autosave():
            nonlocal last_failure
            for key,node in victories():
                seen=rules.state(ctx)["rooms"].setdefault(seen_key,[])
                if key in seen:continue
                seen.append(key)
                try:
                    name=slot_name(node,int(key) if rules.endless_mode(ctx) else None)
                    journey_saves.capture(run,rules,ctx,server,name,"auto")
                except Exception as exc:
                    rules.state(ctx)["rooms"][seen_key].remove(key)
                    rules._persist_state(ctx)
                    if str(exc)!=last_failure:emit("notice",message=f"胜利自动存档失败，将重试。{exc}")
                    last_failure=str(exc)
                    return
                last_failure=None
                emit("console",message="已自动存档　"+name)

        def current_name():
            path=rules.chosen_path(ctx)
            mid=env.focused_mid if env.focused_mid is not None else (path[-1] if path else None)
            node=rules.node(ctx,mid) if mid is not None else None
            if not node:
                frontier=rules.current_frontier(ctx)
                node=rules.node(ctx,frontier[0]) if frontier else {}
            return slot_name(node or {},int(rules.state(ctx)["endless"]["floor"])+1 if rules.endless_mode(ctx) else None)

        async def watch_victories():
            shown_launch=launching()
            while not ctx.exit_event.is_set():
                await asyncio.sleep(1)
                state=launching()
                if state!=shown_launch:
                    # 启动遮罩的收起帧：不发这一帧，遮罩就一直挂到本关结束那次 route 快照
                    # （battle.py 只在 launch 任务 done 时补一帧）。
                    shown_launch=state
                    with read_scope(ctx):
                        report_snapshot()
                if running() or last_failure:autosave()

        watcher=asyncio.create_task(watch_victories())
        def report():
            with read_scope(ctx):
                report_snapshot()
            if not running():
                offer = rewards.snapshot()
                autosave()
                if offer:
                    emit("choices",**offer)

        def standard_gift():
            return (ctx.slay_config.get("game_mode")=="adventure" and facility.commander
                    and not rules.state(ctx).get("rooms",{}).get("standard_initial_gift") and not rules.completed_mission_ids(ctx))

        def report_snapshot():
            missions = []
            nodes = rules.nodes(ctx)
            for mid in rules.current_frontier(ctx):
                if mid not in ctx.mission_id_to_location_ids or not rules.can_launch(ctx, mid):
                    continue
                node = nodes.get(mid, {})
                kind = node.get("room_type") or "battle"
                labels = {"gift":"初始馈赠", "event":"未知信号点", "merchant":"神秘小贩", "chest":"军需补给点"}
                name = labels.get(kind) or tr(node.get("mission_name") or lookup_id_to_mission[mid].mission_name)
                missions.append(dict(id=mid, kind=kind, name=name))
            if standard_gift():missions.insert(0,dict(id=-1,kind="gift",name="初始馈赠"))
            frontier=rules.current_frontier(ctx)
            current=nodes.get(frontier[0],{}) if frontier else {}
            act=current.get("act",len(titles)) if adventure else None
            if act!=env.active_act:
                env.active_act=env.view_act=act
            if adventure:
                sync_battles(rules,ctx)
            can_preview=env.free_select or gear.future_acts_visible(ctx)
            if adventure and (env.view_act is None or not 1<=env.view_act<=len(titles) or env.view_act>act and not can_preview):
                env.view_act=act
            chart=route_view.chart_snapshot(rules,ctx,nodes,{m["id"] for m in missions},tr,env.view_act)
            gear_data = gear.gear(rules, ctx) if gear.enabled(ctx) else {}
            def slots(key, prefix):
                return icons([dict(name=gear.title(rules, prefix+item), icon=gear.catalog_entry(prefix+item).get("icon"),
                             detail=gear.effect_description(rules,prefix+item),counter=relic_counter(rules,ctx,item) if key=="relics" else None)
                        for item in gear_data.get(key, [])])
            ms_mod = __import__("slay_mengsk_statecraft")
            ms_snap = ms_mod.ui_snapshot(rules, ctx) if ms_mod.enabled(ctx) else None
            # 冒险完成总结的正文：Kivy 在 build_mission_table 末尾按同一组条件弹一次
            # （slay_command_ui.py:1617-1626：adventure_mode + state_ready + 没有前沿节点 +
            # 没有待领的战中补给 slay_battle_supplies.pending）。正文原样取
            # slay_expedition.summary(s, ctx)（slay_expedition.py:1004-1015），后端不重算任何一行。
            # route 是全量快照，所以完成后每帧都带（少发一帧就会把已打开的面板撤回）；
            # 「同一局只弹一次」在前端按 runName 记，等于 Kivy 的 manager.slay_results_run。
            # 未完成时是空串：前端只看它有没有内容，不再自己按 missions/unclaimed 拼判定。
            results = (expedition.summary(rules, ctx)
                       if adventure and getattr(ctx, "slay_state_loaded", False)
                       and not frontier and not pending_battle_rewards(rules, ctx) else "")
            # 主菜单「前言」正文：Kivy 的 manager.slay_briefing_text（slay_home.py:226-236）取自
            # setup 的指挥官简报（slay_theme.py:466），源是 slay_launcher.BRIEFING_TEXT；与
            # show_briefing 的 briefingText（:174）同一个常量，不另存一份文本。
            # stateReady 来源：worlds/sc2/slay_the_starcraft.py:2665-2671 state_ready = ctx.slay_state_loaded；
            # 门槛在 slay_expedition.py:827-828 merchant_open（前端 screens/route/panels.ts）。
            # runName 来源：slay_launcher.py:1682 manager.slay_run_name = manifest["save_name"]
            #（缺省「冒险 <run 目录名>」，与 Kivy 的兜底同一写法）。
            # adventureMode 来源：slay_expedition.py:268-269 enabled(ctx) = game_mode == MODE，
            # MODE = 'expedition'（:11）。Kivy 的别名 adventure_mode 就是它（slay_command_ui.py:331，
            # :332/:335 决定商店图标与标题），不是 game_mode 的 "adventure"（那是标准模式）；
            # 前端 screens/shop/index.tsx 的商店标题用它。
            # developerMode 来源：slay_expedition.py:829 merchant_open 的开发者旁路，
            # 与 slay_command_ui.py:1554/:1574 的商店按钮同一条件；前端 screens/route/panels.ts 用它。
            # 启动遮罩的收起帧：Kivy 的 manager.launching，见 launching() 的注释。
            emit("route", commander=facility.commander, running=running(), launching=launching(), credits=rules.credits(ctx),
                 creditFloor=ms_mod.credit_floor(rules, ctx),
                 mengskPending=ms_snap["pendingCount"] if ms_snap else 0,
                 missions=missions, chart=chart,
                 developerEvents=developer_catalog, developerBattles=env.free_battles,freeSelect=env.free_select,
                 race=(__import__("slay_commanders").definition(ctx) or {}).get("race") or (ctx.slay_config.get("races") or ["terran"])[0],mode=ctx.slay_config.get("game_mode",""),adventureMode=adventure,developerMode=bool(ctx.slay_config.get("developer_mode")),activeAct=act,viewAct=env.view_act,
                 stateReady=bool(getattr(ctx,"slay_state_loaded",False)),
                 runName=str(manifest.get("save_name") or "冒险 "+run.name),
                 summary=results,
                 sectors=[dict(id=i,name=pair[1],enabled=i<=act or can_preview) for i,pair in enumerate(titles,1)],
                 sector=titles[env.view_act-1][1] if titles and env.view_act else "",
                 support=slots("support",gear.POTION),pending=slots("pending",gear.POTION),
                 unclaimed=len(stored(rules,ctx)) if gear_data else 0,gearEnabled=gear.enabled(ctx),
                 outdated=bool(getattr(ctx,"data_out_of_date",False)), dataIssue=getattr(ctx,"slay_data_issue",""),
                 floor=current.get("act_floor",current.get("layer",0))+1,
                 supplies=slots("potions",gear.POTION), relics=slots("relics",gear.RELIC),
                 capacity=gear_data.get("capacity",0), prepared=len(gear_data.get("pending",[])),
                 prefaceText=tr(ap.BRIEFING_TEXT))

        env.report=report
        env.autosave=autosave
        env.running=running
        env.standard_gift=standard_gift
        env.show_briefing=show_briefing
        env.start_practice=start_practice
        env.current_name=current_name
        env.load_battle_catalog=load_battle_catalog
        report()
        while line := await asyncio.to_thread(sys.stdin.readline):
            command = json.loads(line)
            action = command.get("action")
            if action in _FACILITY_AND_SHOP_ACTIONS and (running() or battle_committed(rules, ctx)):
                emit("notice", message=BATTLE_LOCK_NOTICE)
                continue
            try:
                frames = dispatch(action, command)(env, command)
                if inspect.isawaitable(frames):
                    frames = await frames
            except Exception as exc:
                # 我们加的防护：单个动作失败只回一条 notice，会话继续跑。
                # 原实现让异常穿到文件末尾的顶层 except：emit(error) 后 re-raise，
                # 子进程退出，后端再补一条「会话已结束。」—— 一个缺字段的 payload
                # 就能结束整局（dev/build/state-actions.md §5）。范式同 actions/facility.py
                # 各处理器的兜底（日志 + 一帧 notice，不把异常放出去）。
                logging.exception("action %s failed", action)
                emit("notice", message=f"动作执行失败（{action}）：{exc}")
                continue
            for frame in frames or ():
                event = frame["event"]
                emit(event, **{key: value for key, value in frame.items() if key != "event"})
            if env.stop:
                break
    finally:
        if "practice_task" in locals() and practice_task and not practice_task.done():
            ctx.exit_event.set()
            practice_task.cancel()
            await asyncio.gather(practice_task,return_exceptions=True)
        if "watcher" in locals():
            watcher.cancel()
            await asyncio.gather(watcher,return_exceptions=True)
        ctx.exit_event.set()
        try:
            await ctx.shutdown()
        finally:
            await asyncio.to_thread(server.stop)

if __name__ == "__main__":
    try:
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import journey_saves
        run=Path(sys.argv[1]).resolve(strict=True)
        with journey_saves.exclusive(run):
            practice=sys.argv[2:]==["--developer-play"]
            if not practice:
                journey_saves.restore(run,sys.argv[2] if len(sys.argv)>2 else None)
            asyncio.run(session(run,practice))
    except Exception as exc:
        emit("error", message=str(exc))
        raise
