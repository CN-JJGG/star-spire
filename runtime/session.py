"""Headless SC2 session. JSON lines over stdio, independently of the desktop UI."""
import asyncio
import json
import logging
import os
from pathlib import Path
import sys
import time

protocol = sys.stdout
sys.stdout = sys.stderr

# 启动等待上限：确认进程有输出/在工作时允许最多 240 秒；完全无输出的 60 秒判定
# 由 Web 会话进程负责（本进程一旦发出进度帧，就已经证明它开始工作了）。
STARTUP_WORKING_TIMEOUT = 240.0

_acquisition_flush = None
_acquisition_batches = 0

def bind_acquisition_flush(callback):
    """Bind (or clear) the drain that feeds the `acquired` frame."""
    global _acquisition_flush
    _acquisition_flush = callback

def flush_acquisitions():
    """Send queued acquisition notices before the next ordinary frame."""
    global _acquisition_batches
    if _acquisition_flush is None:
        return
    try:
        items = _acquisition_flush()
    except Exception:
        # A notice is cosmetic: never lose the frame that follows it.
        logging.getLogger("Starcraft2").exception("Unable to drain acquisition notices")
        return
    if not items:
        return
    _acquisition_batches += 1
    emit("acquired", batch=f"acq-{time.monotonic_ns()}-{_acquisition_batches}", items=items)

def emit(event, **fields):
    if event != "acquired":
        flush_acquisitions()
    print(json.dumps({"event": event, **fields}, ensure_ascii=True), file=protocol, flush=True)

def finish_launch(ctx, task, report, last_route):
    """Release only this attempt's UI lock. Never infer an outcome from task exit."""
    import logging
    if task is not ctx.sc2_run_task or ctx.exit_event.is_set():
        return
    if not task.cancelled() and (error := task.exception()) is not None:
        # Import errors and failures before _launch_once's own try block.
        logging.getLogger("Starcraft2").error("Unhandled launch error", exc_info=error)
        emit("notice", message=f"关卡启动异常，已返回星图。\n{error}")
    try:
        report()
    except Exception:
        logging.getLogger("Starcraft2").exception("Unable to rebuild route after launch")
        # A failed refresh must not leave the last successful route locked.
        # Do not emit a reward, change the chosen path or alter a save here.
        if last_route.get("running"):
            emit("route", **dict(last_route, running=False))
        emit("notice", message="暂时无法刷新星图，请重新载入旅程。详情见启动日志。")

def requested_display_mode(command):
    """Resolve the SC2 display mode; older clients sent a windowed boolean."""
    mode = command.get("displayMode")
    if isinstance(mode, str) and mode in ("windowed", "borderless", "fullscreen"):
        return mode
    if "windowed" in command:
        return "windowed" if bool(command["windowed"]) else "borderless"
    return None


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
_BATTLE_LOCK_NOTICE = "本关已开始。商店和指挥官设施仅供查看，胜利进入下一层后可调整。"


def battle_committed(rules, ctx):
    path = rules.chosen_path(ctx)
    if not path:
        return False
    mid = path[-1]
    if (rules.node(ctx, mid) or {}).get("room_type") not in (None, "", "battle"):
        return False
    if rules.state(ctx).get("rooms", {}).get("pending_battle_victory"):
        return True
    if str(mid) in rules.state(ctx).get("rooms", {}).get("completed", []):
        return False
    # A failed/interrupted battle is over: it stays retryable/skippable, but it
    # must not keep the facility and shop locked once the attempt has ended.
    failed = getattr(ctx, "slay_battle_failed", None)
    if type(failed) is int and failed == int(mid):
        return False
    # Endless floors can reuse the same mission ID. Advancing clears the selection.
    if rules.endless_mode(ctx):
        return True
    return not (ctx.is_mission_completed(mid) or (ctx.finished_game and mid in ctx.final_mission_ids))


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
        def reset_server_state(self):
            if self.slot is not None:
                if getattr(self, "slay_ap_items_ready", True):
                    self.slay_last_ap_items = self.items_received.copy()
                self.slay_last_ap_scouts = self.locations_info.copy()
                self.slay_last_ap_slot = self.slot
                self.slay_ap_items_ready = False
            super().reset_server_state()
            self.locations_info.update(getattr(self, "slay_last_ap_scouts", {}))

        def on_package(self, cmd, args):
            super().on_package(cmd, args)
            if cmd == "ReceivedItems" and args.get("index") == 0:
                self.slay_ap_items_ready = True
            if cmd in ("ReceivedItems", "LocationInfo") and getattr(self, "last_bot", None):
                rules._request_live_item_refresh(self)

        def on_print_json(self, args):
            if args.get("type") == "ItemSend":
                # Keep the effective reward in the launcher log without queuing
                # the network receipt for the in-game announcement panel.
                return CommonContext.on_print_json(self, rules.rewrite_print_json_for_effective_rewards(self, args))
            return super().on_print_json(args)

    return MissionContext(None, None)

async def skip_battle(rules, ctx, mid, floor_token):
    from slay_checkpoint_attempt import prepare_perfect, submit_perfect
    message = prepare_perfect(rules, ctx, mid, floor_token)
    if message:
        return message
    if not await submit_perfect(rules, ctx):
        return "胜利结算尚未完成，连接恢复后会自动重试。"
    return ""

async def retreat_battle(rules, ctx, mid, floor_token, *, reward):
    """Write off a battle that ended without a victory, without replaying the level.

    reward=True settles it as a perfect victory; reward=False only advances the route.
    """
    from slay_checkpoint_attempt import prepare_retreat, submit_perfect
    message = prepare_retreat(rules, ctx, mid, floor_token, reward=reward)
    if message:
        return message
    if not await submit_perfect(rules, ctx):
        return "胜利结算尚未完成，连接恢复后会自动重试。"
    return ""

async def session(run, practice=False):
    started_at = time.monotonic()
    def startup_progress(percent, stage, detail=""):
        fields = dict(stage=stage, percent=max(0, min(100, int(percent))),
                      elapsed=round(time.monotonic() - started_at, 1))
        if detail:
            fields["detail"] = str(detail)
        emit("loading", **fields)
    startup_progress(2, "正在加载群岛组件")
    # Embedded Python uses an isolated ._pth and omits the entry script directory.
    sys.path.insert(0,str(Path(__file__).resolve().parent))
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
    # Capture freshness before connecting: AP initialization writes local state.
    initial_stock_pending = not practice and not any(
        (run / name).exists() for name in ("slay_state.json", *journey_saves.SERVER_FILES)
    )
    startup_progress(10, "正在读取旅程配置")
    manifest = ap.load_manifest(run)
    os.environ[ap.RUN_DIR_ENV] = str(run)
    server = ap.ServerProcess()
    chamber=None
    chamber_visit=None
    ctx = create_mission_context()
    ctx.gui_error = lambda title, message: emit("notice", message=session_notice(title, message))
    def launch_status(stage, token, elapsed):
        detail = getattr(ctx, "slay_launch_progress_detail", None)
        extra = {}
        if isinstance(detail, dict):
            text = detail.get("detail")
            if isinstance(text, str) and text:
                extra["detail"] = text
            current, total = detail.get("current"), detail.get("total")
            if (isinstance(current, int) and not isinstance(current, bool)
                    and isinstance(total, int) and not isinstance(total, bool) and total > 0):
                extra["current"] = max(0, min(current, total))
                extra["total"] = total
        emit("launch_status", stage=stage, cancelToken=token, elapsed=elapsed, **extra)
    ctx.slay_launch_progress = launch_status
    import logging
    watcher = supervisor = None
    closing = False
    try:
        startup_progress(12, "正在启动群岛服务")
        seen_server_output = 0
        async def relay_server_start():
            nonlocal seen_server_output
            while True:
                await asyncio.sleep(.25)
                seq = int(getattr(server, "output_seq", 0) or 0)
                if seq != seen_server_output:
                    seen_server_output = seq
                    startup_progress(min(29, 12 + seq), "正在启动群岛服务", f"服务输出 {seq} 行")
        relay = asyncio.create_task(relay_server_start())
        try:
            port = await asyncio.to_thread(server.start, run)
        finally:
            relay.cancel()
            await asyncio.gather(relay, return_exceptions=True)
        startup_progress(35, "正在连接群岛服务器")
        ctx.auth = ctx.username = manifest["player_name"]
        ctx.server_address = f"ws://127.0.0.1:{port}"
        remaining = STARTUP_WORKING_TIMEOUT - (time.monotonic() - started_at)
        if remaining <= 0:
            raise RuntimeError(f"读取旅程超时：已等待 {int(STARTUP_WORKING_TIMEOUT)} 秒仍未完成。")
        try:
            await asyncio.wait_for(ctx.connect(ctx.server_address), remaining)
        except asyncio.TimeoutError:
            raise RuntimeError(f"读取旅程超时：已等待 {int(STARTUP_WORKING_TIMEOUT)} 秒仍未完成。") from None
        ctx.disconnected_intentionally = False
        startup_progress(52, "正在读取旅程存档")
        while not (ctx.slot is not None and ctx.custom_mission_order and rules.state_ready(ctx)):
            if time.monotonic() - started_at >= STARTUP_WORKING_TIMEOUT:
                raise RuntimeError(f"读取旅程超时：已等待 {int(STARTUP_WORKING_TIMEOUT)} 秒仍未完成。")
            await asyncio.sleep(.1)
        if practice:
            from slay_free_select import play_local
            await play_local(ctx, rules, json.loads((run/"practice.json").read_text("utf8")), emit)
            return
        startup_progress(62, "正在检查旅程状态")
        from slay_checkpoint_attempt import recover_interrupted_battle
        recover_interrupted_battle(rules, ctx)
        startup_progress(65, "正在同步旅程进度")
        if not await rules.ensure_checkpoint_rewards(ctx):
            raise RuntimeError("检查点奖励同步失败")
        startup_progress(78, "正在整理旅程数据")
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
        import slay_stukov_lab
        facility = Facility(rules,ctx)
        from rewards import RewardQueue
        rewards = RewardQueue(rules,ctx)

        from slay_initial_relics import relic_counter, sync_battles
        from slay_battle_supplies import stored, collect_potion
        processor=ctx.command_processor(ctx)
        processor.output=lambda message: emit("console",message=str(message))
        active_act=view_act=None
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
        active_developer_mid = None

        adventure = expedition.enabled(ctx)
        titles = expedition.act_titles(ctx.slay_config, gear.ACTS) if adventure else []

        from slay_performance import read_scope
        from slay_mengsk_statecraft import credit_floor

        last_wallet = None
        last_support = None

        def read_wallet():
            return dict(credits=rules.credits(ctx), creditFloor=credit_floor(rules, ctx))

        def gear_slots(data, key, prefix):
            return [dict(name=gear.title(rules, prefix+item), icon=gear.catalog_entry(prefix+item).get("icon"),
                         detail=gear.effect_description(rules, prefix+item),
                         counter=relic_counter(rules, ctx, item) if key=="relics" else None)
                    for item in data.get(key, [])]

        def read_support(data, enabled):
            return dict(support=gear_slots(data, "support", gear.POTION),
                        unclaimed=len(stored(rules, ctx)) if data else 0, gearEnabled=enabled)

        def publish_hud():
            nonlocal last_wallet, last_support
            if save_lock.locked() or pending(rules, ctx):
                return
            with read_scope(ctx):
                wallet = read_wallet()
                enabled = gear.enabled(ctx)
                support = read_support(gear.gear(rules, ctx) if enabled else {}, enabled)
            if wallet != last_wallet:
                last_wallet = wallet
                emit("wallet", **wallet)
            if support != last_support:
                last_support = support
                emit("support", **support)

        @read_scope(ctx)
        def show_briefing(mid,preview=False):
            from slay_mission_briefing import mission_model
            model = mission_model(ctx, mid)
            model["factors"],model["equipment"],model["events"] = battle_rows(rules,ctx,mid)
            from slay_gear_rules import launch_mission
            info=lookup_id_to_mission[mid]
            node=model["node"]
            act = node.get("act") or 0
            sector = titles[act-1][1] if 1 <= act <= len(titles) else "任务航线"
            boss, risk = route_view.encounter_marks(rules, ctx, mid, node)
            physical = launch_mission(ctx, mid)
            completed = ctx.is_mission_completed(mid) or (ctx.finished_game and mid in ctx.final_mission_ids)
            race_keys = slay_stukov_lab.enemy_races(ctx, mid, physical) if slay_stukov_lab.enabled(ctx) else ()
            enemy_races = [slay_stukov_lab.RACES[race] for race in race_keys]
            sample_count = slay_stukov_lab.sample_count(rules, ctx, mid) if enemy_races and not completed else 0
            research_progress = (slay_stukov_lab.protoss_research_progress(rules, ctx)
                                 if "protoss" in race_keys and not completed else None)
            emit("briefing",preview=preview,mission=mid,title=model["name"],english=info.get_short_name(),world=info.mission_name,
                 canSkip=not preview and ctx.slay_config.get("developer_skip_battles") is True and mid in rules.current_frontier(ctx),
                 failed=not preview and failed_mission(rules, ctx) == mid,
                 floorToken=rules.state(ctx).get("endless",{}).get("floor",-1),
                 race=tr(physical.race.name.title()),sector=sector,
                 enemyRaces=enemy_races, sampleRewards=[f"{race}原始样本 ×{sample_count}" for race in enemy_races] if sample_count else [],
                 protossResearchReward=research_progress is not None, protossResearchProgress=research_progress,
                 floor=node.get("act_floor",node.get("layer",0)),difficulty=node.get("mission_difficulty",""),
                 kind="已通关 · 试玩" if free_select and completed else "首领战斗" if boss else "高危战斗" if risk else "普通战斗",
                 reward=node.get("credit_reward",0),**{key:model[key] for key in ("credits","factors","equipment","events","checkpoints")})

        def running():
            return ctx.sc2_run_task is not None and not ctx.sc2_run_task.done()

        from slay_launch import cancel_preparation
        last_route = {}
        def note_battle_result(task, mid):
            """A launch that ends without a victory leaves the level skippable from its briefing."""
            if task.cancelled():
                return
            if task.exception() is not None:
                ctx.slay_battle_failed = mid
            elif pending(rules, ctx) or ctx.is_mission_completed(mid):
                ctx.slay_battle_failed = None
            else:
                # Defeat, or the game closed before the mission script reported a victory.
                ctx.slay_battle_failed = mid
        def watch_launch(task, mid):
            emit("launch_status", stage="正在准备关卡")
            def finished(done):
                if closing:
                    return
                def refresh():
                    note_battle_result(done, mid)
                    report()
                finish_launch(ctx, done, refresh, last_route)
            task.add_done_callback(finished)

        practice_task = None
        def start_practice(mid, display_mode, physical_id=None):
            nonlocal practice_task
            async def play():
                try:
                    await play_copy(run,ctx,mid,display_mode,emit,physical_id)
                except (OSError, ValueError) as exc:
                    emit("notice",message=f"无法启动试玩：{exc}")
            practice_task = ctx.sc2_run_task = asyncio.create_task(play())

        @read_scope(ctx)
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

        save_lock = asyncio.Lock()
        save_requested = asyncio.Event()
        from slay_checkpoint_attempt import failed_mission, pending, settle

        async def confirm_victory(**kwargs):
            return await journey_saves.flush_server(run, server, ctx, **kwargs)

        goal_announced = False

        def victory_summary():
            """通关结算画面用的统计（victory 帧）。"""
            from datetime import datetime, timezone
            won = victories()
            created = str(manifest.get("created_utc") or "")
            try:
                duration = max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(created)).total_seconds()))
            except ValueError:
                duration = 0
            return dict(
                commander=facility.commander or str(ctx.slay_config.get("commander_id") or ""),
                mode=str(ctx.slay_config.get("game_mode") or manifest.get("game_mode") or ""),
                name=str(manifest.get("save_name") or ""),
                seed=manifest.get("run_seed") or 0,
                difficulty=str(manifest.get("difficulty") or ""),
                battles=len(won),
                bosses=sum(1 for _, node in won if route_view.is_boss(node)),
                credits=rules.credits(ctx),
                durationSeconds=duration,
            )

        def journey_cleared():
            if rules.endless_mode(ctx):
                return False
            if getattr(ctx, "finished_game", False):
                return True
            state = rules.state(ctx)
            if state.get("rooms", {}).get("journey_cleared") is True:
                return True
            finals = {int(mid) for mid in (ctx.final_mission_ids or [])}
            return bool(finals & rules.completed_mission_ids(ctx))

        def settlement_summary(mid, *, rewarded=True):
            """单关结算页面用的数据（settlement 帧）。"""
            node = rules.node(ctx, mid) or {}
            title = node.get("mission_name") or ""
            if not title:
                try:
                    from worlds.sc2.client import lookup_id_to_mission
                    title = lookup_id_to_mission[int(mid)].mission_name
                except (KeyError, TypeError, ValueError, ImportError):
                    title = ""
            act = node.get("act") or 0
            sector = titles[act-1][1] if 1 <= act <= len(titles) else ""
            floor = int(node.get("act_floor", node.get("layer", 0)) or 0) + 1
            boss = route_view.is_boss(node)
            try:
                risk = not boss and bool(rules.mission_is_difficulty_outlier(ctx, mid))
            except Exception:
                risk = False
            try:
                mission = int(mid)
            except (TypeError, ValueError):
                mission = 0
            return dict(
                commander=facility.commander or str(ctx.slay_config.get("commander_id") or ""),
                mission=mission,
                title=str(tr(title)),
                sector=str(sector),
                floor=floor,
                boss=boss,
                risk=risk,
                reward=int(node.get("credit_reward", 0) or 0) if rewarded else 0,
                credits=rules.credits(ctx),
                battles=len(victories()),
            )

        async def finish_pending_victory():
            """在 save_lock 内调用：结算待确认的胜利。
            终局胜利（一周目通关）发一次 victory 帧；其余任意关卡胜利发一次 settlement 帧。"""
            nonlocal goal_announced
            row = pending(rules, ctx)
            goal = isinstance(row, dict) and bool(row.get("goal"))
            played = not (isinstance(row, dict) and row.get("played") is False)
            rewarded = not (isinstance(row, dict) and row.get("rewarded") is False)
            mid = row.get("mid") if isinstance(row, dict) else None
            done = await settle(rules, ctx, confirm_victory)
            if done and goal and not goal_announced:
                goal_announced = True
                emit("victory", played=played, **victory_summary())
            elif done and mid is not None:
                emit("settlement", played=played, **settlement_summary(mid, rewarded=rewarded))
            return done

        async def settle_victory():
            async with save_lock:
                done = await finish_pending_victory()
                if done:
                    save_requested.set()
                return done

        ctx.slay_settle_victory = settle_victory
        async def capture_battle_journey(mid, native_checkpoints=None):
            from worlds.sc2.mission_tables import lookup_id_to_mission
            node=rules.node(ctx,mid) or {"mission_name":lookup_id_to_mission[mid].mission_name}
            floor=int(rules.state(ctx)["endless"]["floor"])+1 if rules.endless_mode(ctx) else None
            suffix=" · 原生存档同步" if native_checkpoints is not None else " · 战中旅程快照"
            name=slot_name(node,floor)+suffix
            async with save_lock:
                if pending(rules, ctx):
                    raise ValueError("胜利正在结算，请稍后保存。")
                await journey_saves.capture(run,rules,ctx,server,name,"manual",battle_mission=mid,
                                            native_checkpoints=native_checkpoints)
            return name

        if not practice:
            ctx.slay_capture_battle_journey=capture_battle_journey

        seen_key="desktop_autosaved_victories"
        rooms=rules.state(ctx).setdefault("rooms",{})
        if seen_key not in rooms:
            rooms[seen_key]=[key for key,_ in victories() if not pending(rules, ctx)]
            rules._persist_state(ctx)
        last_failure=None
        async def autosave():
            nonlocal last_failure
            async with save_lock:
                if pending(rules, ctx):
                    if not await finish_pending_victory():
                        if last_failure != "胜利结算等待 AP 重连或确认。":
                            last_failure = "胜利结算等待 AP 重连或确认。"
                            emit("notice", message=last_failure)
                        return last_failure
                    last_failure = None
                    report()
                seen = set(rules.state(ctx)["rooms"].setdefault(seen_key,[]))
                for key,node in victories():
                    if key in seen:continue
                    try:
                        name=slot_name(node,int(key) if rules.endless_mode(ctx) else None)
                        receipt=await journey_saves.flush_server(run,server,ctx)
                        rules.state(ctx)["rooms"][seen_key].append(key)
                        try:
                            journey_saves.capture_confirmed(run,rules,ctx,receipt,name,"auto")
                        except Exception:
                            rules.state(ctx)["rooms"][seen_key].remove(key)
                            rules._persist_state(ctx)
                            raise
                    except Exception as exc:
                        if str(exc)!=last_failure:emit("notice",message=f"胜利自动存档失败，将重试。{exc}")
                        last_failure=str(exc)
                        return last_failure
                    last_failure=None
                    emit("console",message="已自动存档　"+name)
            return last_failure

        focused_mid=None
        def current_name():
            path=rules.chosen_path(ctx)
            mid=focused_mid if focused_mid is not None else (path[-1] if path else None)
            node=rules.node(ctx,mid) if mid is not None else None
            if not node:
                frontier=rules.current_frontier(ctx)
                node=rules.node(ctx,frontier[0]) if frontier else {}
            return slot_name(node or {},int(rules.state(ctx)["endless"]["floor"])+1 if rules.endless_mode(ctx) else None)

        async def watch_victories():
            while not ctx.exit_event.is_set():
                try:
                    await asyncio.wait_for(save_requested.wait(), 1)
                except TimeoutError:
                    pass
                # No new victory can be committed in combat without the
                # receipt/event above. Avoid walking the entire route every second.
                if save_requested.is_set() or last_failure or pending(rules, ctx):
                    save_requested.clear()
                    await autosave()
                if not running() and not pending(rules, ctx):
                    waiting = rules.state(ctx).get("rooms", {}).get("checkpoint_cards", {}).get("unscouted", {})
                    if any(int(key) in ctx.locations_info for key in waiting):
                        # AP scouting may complete after the battle task's final route frame.
                        from slay_checkpoint_cards import reconcile, rows
                        before = set(rows(rules, ctx))
                        reconcile(rules, ctx)
                        save_requested.set()
                        if set(rows(rules, ctx)) - before and not rewards.actions:
                            report()
                publish_hud()

        async def supervise_ap():
            attempts = 0
            while not ctx.exit_event.is_set():
                await asyncio.sleep(1)
                proc = server.process
                if proc is None or proc.poll() is None:
                    continue
                async with save_lock:
                    await ctx.disconnect()
                    while attempts < 3:
                        attempts += 1
                        try:
                            launch_ap = asyncio.create_task(asyncio.to_thread(server.start, run))
                            try:
                                port = await asyncio.shield(launch_ap)
                            except asyncio.CancelledError:
                                await asyncio.gather(launch_ap, return_exceptions=True)
                                raise
                        except (OSError, RuntimeError):
                            logging.exception("Local Archipelago restart failed")
                            await asyncio.sleep(attempts)
                        else:
                            ctx.server_address = f"ws://127.0.0.1:{port}"
                            await ctx.connect(ctx.server_address)
                            ctx.disconnected_intentionally = False
                            break
                    else:
                        emit("notice", message="本地 AP 服务无法恢复。未完成的胜利结算将保留，请重新打开旅程。")
                        return

        watcher=asyncio.create_task(watch_victories())
        supervisor=asyncio.create_task(supervise_ap())
        def report():
            """Render the route; reward choices are offered once, never required.

            A settled victory unlocks the next node by itself, so this frame can
            always be drawn with rewards still queued. Claiming continues the
            queue immediately, but returning to the route still defers it.
            """
            nonlocal initial_stock_pending
            if initial_stock_pending and not running():
                # Opening gifts can grant units/relics that change the initial shop pool.
                gift_pending = standard_gift() or any(
                    (rules.node(ctx, mid) or {}).get("room_type") == "gift"
                    for mid in rules.current_frontier(ctx)
                )
                if not gift_pending and shop.prepare_initial_stock():
                    initial_stock_pending = False
            signature, pending_rewards = rewards.pending(settle_empty=not running() and not pending(rules, ctx))
            with read_scope(ctx):
                report_snapshot(pending_rewards)
            if running() or pending(rules, ctx):
                return
            save_requested.set()
            offer = rewards.offer(signature=signature)
            if offer:
                emit("choices",**offer)

        def standard_gift():
            return (ctx.slay_config.get("game_mode")=="adventure" and facility.commander
                    and not rules.state(ctx).get("rooms",{}).get("standard_initial_gift") and not rules.completed_mission_ids(ctx))
        def gift_scene(mid,options):
            from slay_initial_relics import GIFT_TEXT
            choices=[]
            for option in options:
                relic=option.get("relic")
                choices.append(dict(id=option["id"],title=tr(option["title"]),
                    description=gear.effect_description(rules,gear.RELIC+relic) if relic else "、".join(tr(rules.shop_entry_display_name(n)) for n in option.get("items",[])),
                    icon=gear.catalog_entry(gear.RELIC+relic).get("icon","") if relic else ""))
            overmind=any(o['id'].startswith('overmind_') for o in options)
            if overmind:
                from slay_overmind import EVOLUTION
                for card in choices:
                    if card['id']=='overmind_sequence':
                        card['description']=EVOLUTION.get(ctx.slay_config.get('commander_id'),card['description'])
            ancient,story="ouros",GIFT_TEXT[1]
            if overmind:
                ancient,story="overmind","来吧，我的孩子。选择你的进化，让你的族群延续下去。"
            elif any(o["id"].startswith("tassadar_") for o in options):
                ancient,story="tassadar","我曾以为，最后一程只能独自走完。你身后还有并肩作战的人，指挥官。选一份馈赠，带他们穿过虚空。"
            elif any(o["id"]=="ouros_finale" for o in options):
                story="我们又见面了，年轻人。初见时，我让你从三件宝贝里挑一件。如今再看，你最珍贵的东西早已随你走到了这里。前方就是旅程的终点。去吧，让埃蒙看看，是谁走完了这条路。"
            emit("choices",mission=mid,title="初始馈赠",scene="gift",ancient=ancient,story=story,options=choices)

        def gift_catalog(mid,page=0):
            selected=gear.gift_choice_items(rules,ctx,mid)
            pool=sorted(set(gear.reward_pool(rules,ctx))-set(selected),key=lambda n:tr(rules.shop_entry_display_name(n)))
            from rewards import card_fields
            from slay_balance import unit
            pages=max(1,(len(pool)+2)//3)
            page=max(0,min(page,pages-1))
            options=[dict(id="take:"+name,title=tr(rules.shop_entry_display_name(name)),
                          description=tr(rules.shop_entry_description(name)),unit=unit(rules,name),
                          **card_fields(rules,ctx,name)) for name in pool[page*3:page*3+3]]
            navigation=[dict(id=f"page:{target}",title=label) for target,label in
                        ((page-1,"上一页"),(page+1,"下一页")) if 0<=target<pages]
            emit("choices",mission=mid,title=f"阶层馈赠　已领取 {len(selected)}/3　　第 {page+1}/{pages} 页",
                 layout="cards",unit=False,options=options,navigation=navigation,command="choose")

        def report_snapshot(pending_rewards=0):
            nonlocal last_wallet, last_support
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
            nonlocal active_act,view_act
            frontier=rules.current_frontier(ctx)
            current=nodes.get(frontier[0],{}) if frontier else {}
            act=current.get("act",len(titles)) if adventure else None
            if act!=active_act:
                active_act=view_act=act
            if adventure:
                sync_battles(rules,ctx)
            can_preview=free_select or gear.future_acts_visible(ctx)
            if adventure and (view_act is None or not 1<=view_act<=len(titles) or view_act>act and not can_preview):
                view_act=act
            chart=route_view.chart_snapshot(rules,ctx,nodes,{m["id"] for m in missions},tr,view_act)
            gear_enabled = gear.enabled(ctx)
            gear_data = gear.gear(rules, ctx) if gear_enabled else {}
            ms_mod = __import__("slay_mengsk_statecraft")
            ms_snap = ms_mod.ui_snapshot(rules, ctx) if ms_mod.enabled(ctx) else None
            last_wallet = read_wallet()
            last_support = read_support(gear_data, gear_enabled)
            snapshot = dict(commander=facility.commander, running=running(), **last_wallet, **last_support,
                 journeyName=str(manifest.get("save_name") or "").strip(),
                 leviathanPending=len(__import__('slay_kerrigan').ledger(rules,ctx).get('pending',())) if facility.commander=='kerrigan' else 0,
                 mengskPending=ms_snap["pendingCount"] if ms_snap else 0,
                 stukovLab=slay_stukov_lab.enabled(ctx),
                 stukovAscensionPending=slay_stukov_lab.pending_ascensions(rules,ctx),
                 stukovResearchPending=slay_stukov_lab.pending_protoss(rules,ctx),
                 missions=missions, chart=chart, cleared=journey_cleared(),
                 developerEvents=developer_catalog, developerBattles=free_battles,freeSelect=free_select,
                 race=(__import__("slay_commanders").definition(ctx) or {}).get("race") or (ctx.slay_config.get("races") or ["terran"])[0],mode=ctx.slay_config.get("game_mode",""),activeAct=act,viewAct=view_act,
                 sectors=[dict(id=i,name=pair[1],enabled=i<=act or can_preview) for i,pair in enumerate(titles,1)],
                 sector=titles[view_act-1][1] if titles and view_act else "",
                 pending=gear_slots(gear_data, "pending", gear.POTION),
                 rewardsPending=pending_rewards,
                 failedBattle=failed_mission(rules, ctx),
                 floor=current.get("act_floor",current.get("layer",0))+1,
                 supplies=gear_slots(gear_data, "potions", gear.POTION), relics=gear_slots(gear_data, "relics", gear.RELIC),
                 capacity=gear_data.get("capacity",0), prepared=len(gear_data.get("pending",[])))
            emit("route", **snapshot)
            last_route.clear()
            last_route.update(snapshot)

        # Acquisition notices: everything the opening loadout granted is dropped
        # here, so the first modal only reports what the player just earned.
        import slay_acquisitions
        slay_acquisitions.drain(rules, ctx)
        bind_acquisition_flush(lambda: slay_acquisitions.drain(rules, ctx))
        startup_progress(94, "正在生成星图")
        report()
        while True:
            publish_hud()
            line = await asyncio.to_thread(sys.stdin.readline)
            if not line:
                break
            command = json.loads(line)
            action = command.get("action")
            if action == "cancel_launch":
                if cancel_preparation(ctx, command.get("token")):
                    emit("launch_status", stage="正在取消启动并恢复设置")
                continue
            if action == "set_free_select":
                value=command.get("enabled")
                if running() or type(value) is not bool:
                    emit("notice",message="请在返回星图后调整自由选关。")
                    continue
                if free_select!=value:
                    try:
                        config_path=run/"run.json"
                        saved=json.loads(config_path.read_text("utf-8"))
                        saved["developer_free_select"]=value
                        stage=config_path.with_suffix(".free-select.tmp")
                        stage.write_text(json.dumps(saved,ensure_ascii=False,indent=2),encoding="utf-8")
                        stage.replace(config_path)
                    except (OSError, ValueError) as exc:
                        emit("notice",message=f"无法保存自由选关设置：{exc}")
                        continue
                    free_select=ctx.slay_config["developer_free_select"]=value
                    free_battles=load_battle_catalog() if value else []
                    free_ids={row["id"] for row in free_battles}
                report()
                continue
            if action in _FACILITY_AND_SHOP_ACTIONS and (running() or battle_committed(rules, ctx)):
                emit("notice", message=_BATTLE_LOCK_NOTICE)
                continue
            if action == "close":
                break
            if pending(rules, ctx) and action in ("launch", "skip_battle", "skip_failed_battle", "reward"):
                emit("notice", message="胜利结算尚未完成，连接恢复后会自动重试。")
                continue
            if action in ("save_prompt","save_slot"):
                if pending(rules, ctx):
                    emit("notice", message="胜利结算尚未完成，请稍后保存。")
                elif running():
                    emit("notice",message="请在返回旅程后保存进度。")
                elif action=="save_prompt":
                    emit("save_prompt",name=current_name())
                else:
                    try:
                        name=command.get("name","").strip() or current_name()
                        async with save_lock:
                            if pending(rules, ctx):
                                raise ValueError("胜利正在结算，请稍后保存。")
                            saved=await journey_saves.capture(run,rules,ctx,server,name,"manual")
                        emit("notice",message="已保存旅程进度　"+saved["name"])
                    except Exception as exc:
                        emit("notice",message=f"未能保存旅程进度。{exc}")
                continue
            if action=="console":
                processor(str(command.get("text","")))
                if ctx.exit_event.is_set():break
                continue
            if action=="sector":
                requested=command.get("sector")
                if type(requested) is int and active_act and 1<=requested<=len(titles) and (requested<=active_act or free_select or gear.future_acts_visible(ctx)):
                    view_act=requested
                report()
                continue
            if action=="event_detail":
                from event_copy import detail
                # source 原样回给帧：hover = 悬停取说明（story 屏的遗物提示），空串 = 点击的详情浮窗
                emit("event_detail",**detail(rules,ctx,command["key"]),source=str(command.get("source") or ""))
                continue
            if action=="effects":
                emit("effects",rows=events.effect_history(rules,ctx))
                continue
            if action in ("stored","collect"):
                if action=="collect" and not running() and not collect_potion(rules,ctx,command.get("option")):
                    emit("notice",message="暂时无法领取，请检查空余栏位。")
                options=[dict(id=key,title=gear.title(rules,gear.POTION+effect),description=gear.effect_description(rules,gear.POTION+effect)) for key,effect in stored(rules,ctx).items()]
                if options:emit("choices",mission=0,title="待领取物资",command="collect",options=options)
                else:report()
                continue
            if action == "reward":
                option=command.get("option")
                if option is None:
                    # Reopen the queue after the player left the reward scene; the
                    # victory itself is already settled and the route stays playable.
                    if running():
                        emit("notice",message="关卡进行中，无法领取奖励。")
                    else:
                        offer=rewards.offer(replay=True)
                        if offer:emit("choices",**offer)
                        else:emit("notice",message="当前没有待领取的战斗奖励。")
                    continue
                if running() or not rewards.submit(option):
                    emit("notice",message="奖励状态已变化，请重新选择。")
                    next_reward=rewards.snapshot() if not running() else None
                    if next_reward:emit("choices",**next_reward)
                    else:report()
                    continue
                report()
                continue
            if action == "refresh":
                report()
                continue
            if action == "primal_close":
                if command.get("visit") == chamber_visit:
                    chamber_visit = None
                    if chamber is not None and not chamber.dirty:
                        chamber = None
                continue
            if action in ("primal_open", "primal_edit"):
                if facility.commander != "dehaka":
                    continue
                visit = command.get("visit")
                try:
                    if action == "primal_open":
                        from primal_chamber import PrimalChamber
                        if chamber is None or not chamber.dirty:
                            chamber = PrimalChamber(rules, ctx)
                        chamber_visit = visit
                    if chamber is None or visit != chamber_visit:
                        continue
                    message = ""
                    if action == "primal_edit":
                        message = "战斗进行中，无法改造。" if running() else chamber.change(command)
                    emit("primal", visit=visit, message=message, **chamber.snapshot())
                except Exception as exc:
                    import logging
                    logging.exception("Primal chamber")
                    emit("primal_error", visit=visit, message="进化腔加载失败："+str(exc))
                continue
            if action in ("mengsk_fiscal", "mengsk_slider", "mengsk_policy", "mengsk_slot"):
                ms_mod = __import__("slay_mengsk_statecraft")
                if not ms_mod.enabled(ctx):
                    continue
                try:
                    if action == "mengsk_slider":
                        if running():
                            emit("notice", message="战斗进行中，无法调整财政预算。")
                        else:
                            ok, msg_err = ms_mod.set_slider(rules, ctx, str(command.get("key", "")), int(command.get("level", 5)))
                            if not ok and msg_err:
                                emit("notice", message=msg_err)
                    elif action == "mengsk_slot":
                        if running():
                            emit("notice", message="战斗进行中，无法更换执政政策卡。")
                        else:
                            ok, msg_err = ms_mod.slot_policy(rules, ctx, int(command.get("slot", -1)), command.get("policy"))
                            if not ok and msg_err:
                                emit("notice", message=msg_err)
                    snap = ms_mod.ui_snapshot(rules, ctx)
                    target_event = "mengsk_fiscal" if action in ("mengsk_fiscal", "mengsk_slider") else "mengsk_policy"
                    emit(target_event, **snap, running=running() or battle_committed(rules, ctx))
                except Exception as exc:
                    import logging
                    logging.exception("Mengsk statecraft UI")
                    emit("notice", message=f"帝国政务操作失败：{exc}")
                continue
            if action == "abathur_save":
                if facility.commander != "abathur":
                    continue
                from slay_abathur import save_plan
                problem = ""
                try:
                    if running() or battle_committed(rules, ctx):
                        problem = _BATTLE_LOCK_NOTICE
                    else:
                        save_plan(rules, ctx, command["plan"], command.get("slot","2"))
                except ValueError as exc:
                    problem = str(exc)
                except Exception:
                    __import__("logging").exception("Abathur plan save")
                    problem = "保存失败，原方案已保留。"
                emit("facility", **facility.snapshot(), running=running() or battle_committed(rules, ctx),
                     receipt=command.get("receipt"), problem=problem)
                continue
            if action in ("facility","facility_buy","allocate"):
                if facility.commander:
                    try:
                        if action!="facility" and (running() or battle_committed(rules, ctx) or not (facility.buy(command.get("token")) if action=="facility_buy" else facility.allocate(command.get("key"),command.get("step")))):
                            emit("notice",message="当前无法进行该操作。")
                        emit("facility",**facility.snapshot(),running=running() or battle_committed(rules, ctx))
                        if action=="facility_buy" and str(command.get('token','')).startswith('kerrigan:'):
                            save_requested.set()
                            if __import__('slay_initial_relics').pending(rules,ctx):
                                report()
                        if action=="facility_buy" and chamber_visit is not None:
                            emit("primal",visit=chamber_visit,message="",**chamber.snapshot())
                    except OSError:
                        emit("notice", message="设施保存失败，请检查磁盘空间和写入权限后重新打开。")
                    except (ValueError, KeyError) as exc:
                        emit("notice", message=str(exc))
                continue
            if action in ("bounty_accept", "bounty_cancel", "bounty_refresh"):
                if facility.commander == "raynor":
                    try:
                        rb = __import__("slay_raynor_bounty")
                        if running() or battle_committed(rules, ctx):
                            ok = False
                        elif action == "bounty_accept":
                            ok = rb.accept(rules, ctx, str(command.get("id", "")))
                        elif action == "bounty_cancel":
                            ok = rb.cancel(rules, ctx, str(command.get("id", "")))
                        else:
                            ok = rb.refresh_board(rules, ctx)
                        if not ok:
                            emit("notice", message="当前无法执行该悬赏操作。")
                        emit("facility", **facility.snapshot(), running=running() or battle_committed(rules, ctx))
                    except Exception as exc:
                        logging.exception("Raynor bounty action failed")
                        emit("notice", message=f"悬赏操作失败：{exc}")
                continue
            if action in ("developer_shop","developer_buy"):
                from slay_developer_mode import enabled as developer_shop_enabled
                if not developer_shop_enabled(ctx):
                    emit("notice",message="当前无法使用开发者商店。")
                    continue
                if action=="developer_buy":
                    ok,message=shop.developer_buy(command.get("token"))
                    if not ok:emit("notice",message=message)
                page=shop.developer_page(str(command.get("query","")),str(command.get("group","全部")),int(command.get("page",0)))
                emit("developer_shop",request=command.get("request"),**page)
                continue
            if action in ("shop","buy","lock_tech","reroll_shop","shop_service"):
                if pending(rules, ctx):
                    emit("notice", message="胜利正在结算，请先领取战后奖励。")
                    report()
                    continue
                if not running():
                    offer = rewards.snapshot()
                    if offer:
                        emit("choices", **offer)
                        continue
                initial_stock_pending = False
                if action == "shop" and not running() and not battle_committed(rules, ctx):
                    __import__("slay_relic_shop50").enter(rules, ctx)
                if action != "shop":
                    operation = {"buy":shop.buy,"lock_tech":shop.lock,"reroll_shop":shop.refresh,"shop_service":shop.service}[action]
                    ok,message = (False,"关卡进行中。") if running() else operation(command.get("token"))
                    if not ok:
                        emit("notice",message=message)
                emit("shop",**shop.snapshot(),running=running() or battle_committed(rules, ctx))
                continue
            if action in ("inventory","use_material","discard_material"):
                if action != "inventory" and (running() or not inventory.use(command.get("token"),action=="discard_material")):
                    emit("notice",message="当前状态下无法使用这件物资。")
                emit("inventory",**inventory.snapshot(),running=running())
                continue
            mid = command.get("mission")
            if action == "skip_failed_battle":
                # 战斗没打赢（失败或意外退出）后，在关卡界面直接写掉这一关，不必重开本关。
                failed = failed_mission(rules, ctx)
                if running() or failed is None or mid != failed:
                    emit("notice", message="当前没有需要放弃的关卡。")
                    report()
                    continue
                floor = rules.state(ctx).get("endless", {}).get("floor", -1)
                try:
                    message = await retreat_battle(rules, ctx, mid, floor, reward=command.get("reward") is True)
                except Exception:
                    import logging
                    logging.exception("Failed battle retreat")
                    message = "跳关结算失败，可在运行日志中查看详情。"
                if message:
                    emit("notice", message=message)
                else:
                    ctx.slay_battle_failed = None
                report()
                continue
            if action == "developer_play":
                if not free_select or type(mid) is not int or mid not in free_ids or running():
                    emit("notice",message="当前无法试玩该关卡。")
                    continue
                start_practice(mid,requested_display_mode(command) or "borderless",mid)
                watch_launch(ctx.sc2_run_task, mid)
                emit("launch",accepted=True)
                report()
                continue
            developer_room = developer_enabled and active_developer_mid is not None and mid == active_developer_mid and action == "choose"
            if action == "start_developer_event":
                ident = command.get("option")
                if not developer_enabled or running() or not isinstance(ident,str) or ident not in events.EVENTS:
                    emit("notice",message="当前无法触发该开发者事件。")
                    continue
                mid = developer_events.prepare(ctx,ident)
                if mid is None:
                    emit("notice",message="请在战斗结束后从星图触发事件。")
                    continue
                active_developer_mid = mid
                developer_room = True
                action = "launch"
            free_battle=(free_select and type(mid) is int and mid in ctx.mission_id_to_location_ids and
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
                        continue
                gift_scene(-1,options)
                continue
            with read_scope(ctx):
                node = rules.node(ctx, mid) or {}
                preview = False
                if action == "preview" and mid in ctx.mission_id_to_location_ids:
                    shown_act = route_view.chart_act(rules.nodes(ctx), rules.current_frontier(ctx), view_act)
                    preview = route_view.can_preview(node, __import__("slay_tassadar").has(rules,ctx,"vision"), shown_act)
                replay=free_battle and ctx.is_mission_completed(mid)
                if running() or (action=="preview" and not preview) or (not preview and not developer_room and not replay and
                                 ((not free_battle and mid not in rules.current_frontier(ctx)) or not rules.can_launch(ctx,mid))):
                    emit("notice", message="节点状态已变化，请重新选择。")
                    report()
                    continue
                kind = "event" if developer_room else node.get("room_type") or "battle"
            if not preview and action in ("select","launch","skip_battle"):
                focused_mid=mid
            display_mode = requested_display_mode(command)
            armed_launch = (action == "launch" and kind == "battle" and display_mode is not None
                            and not replay and rules.state(ctx).get("auto_victory_next"))
            if action == "skip_battle" or armed_launch:
                try:
                    floor = rules.state(ctx).get("endless", {}).get("floor", -1) if armed_launch else command.get("floorToken")
                    message = await skip_battle(rules, ctx, mid, floor)
                except Exception:
                    import logging
                    logging.exception("Developer battle skip")
                    message = "跳关结算失败，可在运行日志中查看详情。"
                if message:
                    emit("notice", message=message)
                else:
                    ctx.slay_battle_failed = None
                report()
                continue
            if preview:action="inspect" if kind=="battle" else "launch"
            if action == "select":
                action = "inspect" if kind == "battle" else "launch"
            if action == "launch" and kind == "mystery":
                from slay_adventure_shop import reveal
                reveal(rules,ctx,mid)
                kind = (rules.node(ctx,mid) or {}).get("room_type") or "battle"
                if kind == "battle":
                    action = "inspect"
            if kind == "battle" and (action == "inspect" or action == "launch" and display_mode is None):
                try:
                    show_briefing(mid,preview)
                except Exception:
                    import traceback
                    traceback.print_exc(file=sys.stderr)
                    emit("notice", message="无法读取该关卡的任务简报。可在运行日志查看详情并重新选择。")
                    report()
                continue
            if action == "launch" and kind == "battle":
                if display_mode is not None:
                    from worlds.sc2 import SC2World
                    SC2World.settings.game_display_mode = display_mode
                    SC2World.settings.game_windowed_mode = display_mode == "windowed"
                if replay:
                    start_practice(mid,display_mode or "borderless")
                    accepted=True
                else:
                    accepted = ctx.play_mission(mid)
                emit("launch", accepted=accepted)
                if accepted and ctx.sc2_run_task:
                    # Replaying the level hands the outcome to this attempt.
                    ctx.slay_battle_failed = None
                    watch_launch(ctx.sc2_run_task, mid)
            elif action == "launch" and kind == "gift":
                if gear.gift_choice_items(rules,ctx,mid):gift_catalog(mid)
                else:gift_scene(mid,expedition.gift_options(rules,ctx,mid))
                continue
            elif action == "launch" and kind == "merchant":
                if running() or battle_committed(rules, ctx):
                    emit("notice", message=_BATTLE_LOCK_NOTICE)
                    continue
                if expedition.enter_merchant(rules,ctx,mid):
                    initial_stock_pending = False
                    emit("shop",**shop.snapshot(),running=False)
                    continue
            elif action == "launch" and kind == "chest":
                emit("choices",**supply_cache.cards(rules,ctx,mid,preview))
                continue
            elif action == "choose" and kind == "chest":
                key = command.get("option")
                if not supply_cache.claim(rules,ctx,mid,key):
                    emit("notice",message="该物品当前无法领取。")
                elif key == "@reroll":
                    emit("choices",**supply_cache.cards(rules,ctx,mid,preview))
                    continue
            elif action == "launch" and kind == "event":
                record = events.encounter(ctx,mid,preview=True) if preview else events.encounter(ctx,mid)
                if record:
                    def emit_event_scene(rec):
                        eid = rec.get("event_id")
                        def unavailable_reason(option):
                            if events.option_available(rules,ctx,option):return ""
                            from slay_event_rewards import missing_requirements
                            from slay_events import loss_pool
                            disc = option.get("discard")
                            reason=("已拥有该遗物或未启用遗物" if option.get("event_relic") or option.get("event_relic_pool") else
                                    "暂无可失去科技" if disc=="upgrade" and not loss_pool(rules,ctx,"upgrade") else
                                    "暂无可用消耗品" if disc=="potion" and not loss_pool(rules,ctx,"potion") else
                                    "暂无可交换遗物" if disc=="relic" and not loss_pool(rules,ctx,"relic") else
                                    "暂无可移除单位" if (disc=="unit" or option.get("discard_locked_unit")) and not loss_pool(rules,ctx,"unit") else
                                    "暂无已拥有单位或英雄" if (option.get("unit_bonus") or option.get("unit_bonuses")) else
                                    "未拥有所需单位" if missing_requirements(rules,ctx,option) else "军费不足")
                            return "\n[color=EF8580]"+reason+"[/color]"
                        upkeep=events.event_upkeep(rules,ctx,mid,rec)
                        choices = [dict(id=o["id"], title=o["title_zh"], description=__import__("event_copy").option_markup(o,ctx,upkeep=upkeep)+unavailable_reason(o),available=not preview and events.option_available(rules,ctx,o))
                                   for o in rec["options"]]
                        definition=events.saved_event_definition(rec)[1]
                        title=rec["title_zh"]+(f" · 再撑一会 {rec['hold_on_count']}" if rec.get("hold_on_count") else "")
                        ec=__import__("event_copy")
                        story=ec.narrative(definition["description"][1],eid)
                        if rec.get("last_outcome_zh"):
                            lost=rec.get("last_lost_name")
                            lost_line=f"\n[color=EF8580]已失去科技：{__import__('slay_zhcn').tr(rules.shop_entry_display_name(lost))}[/color]" if lost else ""
                            story=f"[color=E9C987]【第 {rec.get('hold_on_count',1)} 次再撑一会】[/color]\n"+ec.narrative(rec["last_outcome_zh"],eid)+lost_line+"\n\n"+story
                        emit("choices",mission=mid,title=title,scene="event",preview=preview,art=definition.get("scene_art") or definition.get("illustration",""),story=story,options=choices)
                    emit_event_scene(record)
                    continue
            elif action == "choose" and kind in ("gift","event"):
                option=command.get("option","")
                if kind=="gift" and any(o["id"]=="choice" for o in expedition.gift_options(rules,ctx,mid)):
                    if option=="choice" or option.startswith("page:"):
                        page=option[5:] if option.startswith("page:") else ""
                        gift_catalog(mid,int(page) if page.isdigit() else 0)
                        continue
                    if option.startswith("take:"):
                        if gear.claim_gift_choice(ctx,mid,option[5:]) and mid not in rules.current_frontier(ctx):report()
                        else:gift_catalog(mid)
                        continue
                record=events.encounter(ctx,mid) if kind=="event" else None
                choose = expedition.claim_gift if kind == "gift" else events.resolve
                if not choose(ctx,mid,command.get("option")):
                    emit("notice",message="此选择当前不可领取。")
                elif record:
                    latest=events.encounter(ctx,mid) or record
                    if not latest.get("selected"):
                        eid=latest.get("event_id")
                        def unavailable_reason(o):
                            if events.option_available(rules,ctx,o):return ""
                            from slay_event_rewards import missing_requirements
                            from slay_events import loss_pool
                            disc = o.get("discard")
                            reason=("已拥有该遗物或未启用遗物" if o.get("event_relic") or o.get("event_relic_pool") else
                                    "暂无可失去科技" if disc=="upgrade" and not loss_pool(rules,ctx,"upgrade") else
                                    "暂无可用消耗品" if disc=="potion" and not loss_pool(rules,ctx,"potion") else
                                    "暂无可交换遗物" if disc=="relic" and not loss_pool(rules,ctx,"relic") else
                                    "暂无可移除单位" if (disc=="unit" or o.get("discard_locked_unit")) and not loss_pool(rules,ctx,"unit") else
                                    "暂无已拥有单位或英雄" if (o.get("unit_bonus") or o.get("unit_bonuses")) else
                                    "未拥有所需单位" if missing_requirements(rules,ctx,o) else "军费不足")
                            return "\n[color=EF8580]"+reason+"[/color]"
                        upkeep=events.event_upkeep(rules,ctx,mid,latest)
                        choices=[dict(id=o["id"],title=o["title_zh"],description=__import__("event_copy").option_markup(o,ctx,upkeep=upkeep)+unavailable_reason(o),available=not preview and events.option_available(rules,ctx,o)) for o in latest["options"]]
                        definition=events.saved_event_definition(latest)[1]
                        title=latest["title_zh"]+(f" · 再撑一会 {latest['hold_on_count']}" if latest.get("hold_on_count") else "")
                        ec=__import__("event_copy")
                        lost=latest.get("last_lost_name")
                        lost_line=f"\n[color=EF8580]已失去科技：{__import__('slay_zhcn').tr(rules.shop_entry_display_name(lost))}[/color]" if lost else ""
                        story=f"[color=E9C987]【第 {latest.get('hold_on_count',1)} 次再撑一会】[/color]\n"+ec.narrative(latest.get("last_outcome_zh",""),eid)+lost_line+"\n\n"+ec.narrative(definition["description"][1],eid)
                        emit("choices",mission=mid,title=title,scene="event",preview=preview,art=definition.get("scene_art") or definition.get("illustration",""),story=story,options=choices)
                        continue
                    picked=next(o for o in latest["options"] if o["id"]==command["option"])
                    if developer_room:
                        active_developer_mid = None
                    definition=events.saved_event_definition(latest)[1]
                    emit("choices",mission=mid,title=latest["title_zh"],scene="outcome",art=definition.get("scene_art") or definition.get("illustration",""),story=__import__("event_copy").narrative(picked["outcome_zh"].replace("*砰咚*","砰咚"),latest.get("event_id"))+"\n\n"+__import__("event_copy").option_markup(picked,ctx),options=[])
                    continue
            else:
                emit("notice",message="该房间的交互尚未接入。")
            report()
    finally:
        failure = sys.exc_info()[1]
        closing = True
        bind_acquisition_flush(None)
        try:
            # Stop snapshot producers before saving, while AP is still connected.
            tasks = [task for task in (watcher, supervisor, ctx.sc2_run_task) if task is not None]
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            if watcher is not None:
                try:
                    await journey_saves.finish(run, rules, ctx, server, autosave)
                except Exception as exc:
                    message = f"未能在退出前完整保存旅程进度：{exc}"
                    if failure is None:
                        raise RuntimeError(message) from exc
                    print(message, file=sys.stderr, flush=True)
        finally:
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

