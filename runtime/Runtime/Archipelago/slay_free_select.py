"""Developer mission catalogue and isolated play of maps outside the seed registry."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def catalog(nova_campaign=True):
    from worlds.sc2.mission_tables import SC2Campaign, SC2Mission, nova_playable
    from slay_launch_api import bind_installation
    from slay_zhcn import tr
    root = Path(bind_installation()["maps"])
    installed = set()
    for _, dirs, files in os.walk(root, followlinks=True):
        installed.update(Path(n).stem.casefold() for n in dirs + files if n.casefold().endswith(".sc2map"))
        dirs[:] = [n for n in dirs if not n.casefold().endswith(".sc2map")]
    rows, nova = [], []
    for mission in SC2Mission:
        if mission.map_file.casefold() not in installed or not nova_playable(mission, nova_campaign):
            continue
        title = tr(mission.get_short_name())
        race = tr(mission.race.name.title())
        if mission.campaign == SC2Campaign.NCO:
            nova.append(dict(id=mission.id, title="【诺娃】" + title, race=race))
        else:
            rows.append(dict(id=mission.id, title=title, race=race))
    # Keep all three variants together and searchable in the existing picker.
    return sorted(nova, key=lambda row: row["title"]) + rows


async def play_copy(run, ctx, mid, display_mode, emit, physical_id=None):
    # The game client writes run state during a battle. Give it a private server
    # and a private save directory, including when replaying a completed node.
    with tempfile.TemporaryDirectory(prefix="sc2-free-select-") as folder:
        temp = Path(folder)
        for name in ("manifest.json", "run.json", "seed.zip"):
            shutil.copyfile(run/name, temp/name)
        (temp/"slay_state.json").write_text(json.dumps(ctx.slay_state), encoding="utf-8")
        request = dict(mission=mid, physical=physical_id, display_mode=display_mode,
                       checked=list(ctx.checked_locations), items=list(ctx.items_received))
        (temp/"practice.json").write_text(json.dumps(request), encoding="utf-8")
        proc = await asyncio.create_subprocess_exec(sys.executable, "-X", "utf8", str(Path(sys.argv[0]).resolve()),
                    str(temp), "--developer-play", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        try:
            while line := await proc.stdout.readline():
                message = json.loads(line)
                event = message.get("event")
                if event == "practice_done":
                    break
                if event == "launch_status":
                    # The child owns the process. Never forward its cancel token.
                    extra = {key: message[key] for key in ("detail", "current", "total")
                             if isinstance(message.get(key), (str, int)) and not isinstance(message.get(key), bool)}
                    emit("launch_status", stage=message["stage"], elapsed=message.get("elapsed", 0), **extra)
                if event in ("notice", "error"):
                    emit("notice", message=message["message"])
        finally:
            proc.stdin.close()
            code = await proc.wait()
            if code:
                emit("notice", message="试玩进程未能正常结束，请检查启动日志。")


def catalog_node(ctx, rules, mid, mission):
    from worlds.sc2.mission_tables import EPILOGUE_RACE_VARIANTS, SC2Campaign, lookup_id_to_mission

    data = dict(mission_id=mid, mission_name=mission.mission_name, race=mission.race.get_title(),
                mission_pool=int(mission.pool), campaign=mission.campaign.campaign_name,
                layer=0, lane=0, next=[], mutators=[], blessings=[], credit_reward=0)
    if mission.id != mid:
        data['launch_mission_id'] = mission.id
    if ctx.slay_config.get("game_mode") != "expedition" or mission.campaign != SC2Campaign.EPILOGUE:
        return data
    from slay_boss_factors import FACTORS, apply_node, is_expedition_finale

    chapter = next(i for i, base in enumerate(EPILOGUE_RACE_VARIANTS, 1) if base.map_file == mission.map_file)
    finals = [row for row in rules._merged_nodes(ctx).values() if is_expedition_finale(row, ctx.slay_config)]
    # Old single-race journeys sometimes use an earlier boss map in a finale slot.
    source = next((row for row in finals if row.get("act_floor") == chapter), {})
    for row in finals:
        physical = lookup_id_to_mission.get(row.get("launch_mission_id", row["mission_id"]))
        if physical and physical.map_file == mission.map_file:
            source = row
            break
    data.update(act=4, act_floor=chapter, layer=source.get("layer", 0),
                mutators=[factor for factor in source.get("mutators", ()) if factor in FACTORS])
    return apply_node(data, rules.GOLDEN_GOOSE_MUTATIONS, ctx.slay_config)


async def play_local(ctx, rules, request, emit):
    from NetUtils import NetworkItem
    from worlds.sc2 import SC2World
    from worlds.sc2.client import get_location_id, VICTORY_MODULO, starcraft_launch
    from worlds.sc2.locations import DEFAULT_LOCATION_LIST
    from worlds.sc2.mission_tables import lookup_id_to_mission
    mid = request["mission"]
    physical = request["physical"]
    cfg = ctx.slay_config
    if cfg.get("developer_free_select") is not True:
        raise ValueError("当前旅程未开启自由选关。")
    if physical is not None:
        from worlds.sc2.mission_tables import nova_playable
        mission = lookup_id_to_mission[physical]
        if not nova_playable(mission):
            raise ValueError("当前旅程未开放该诺娃关卡。")
        data = catalog_node(ctx, rules, mid, mission)
        if data.get("act") == 4:
            # This private session may already contain a reroll for the selected AP ID.
            rules.state(ctx).get("node_effect_overrides", {}).pop(str(mid), None)
        cfg["nodes"][str(mid)] = data
        if rules.endless_mode(ctx):
            progress = rules.state(ctx)["endless"]
            data["layer"] = progress["floor"]
            progress.update(choices=[data], selected=mid)
        # Respect the exact race variant selected in the catalogue.
        ctx.slay_catalog_mission_id = physical
    ctx.items_received = [NetworkItem(*item) for item in request["items"]]
    start = get_location_id(mid, 0)
    objectives = {loc.code for loc in DEFAULT_LOCATION_LIST if loc.code is not None and start <= loc.code < start+VICTORY_MODULO}
    ctx.mission_id_to_location_ids[mid] = sorted(loc-start for loc in objectives)
    ctx.checked_locations = set(request["checked"])-objectives
    ctx.missing_locations = (ctx.server_locations | objectives)-ctx.checked_locations
    ctx.server_locations.update(objectives)
    async def local_checks(messages):
        # Out-of-seed objective IDs have no AP owner.
        for message in messages:
            if message["cmd"] == "LocationChecks":
                ctx.checked_locations.update(message["locations"])
                ctx.missing_locations.difference_update(message["locations"])
    ctx.send_msgs = local_checks
    show_notice = ctx.gui_error
    def practice_notice(title, message):
        if title in ("当前关卡已完成", "Current mission completed"):
            emit("notice",message="试玩胜利。已返回旅程。")
        else:
            show_notice(title,message)
    ctx.gui_error = practice_notice
    SC2World.settings.game_display_mode = request["display_mode"]
    SC2World.settings.game_windowed_mode = request["display_mode"] == "windowed"
    ctx.sc2_run_task = asyncio.create_task(starcraft_launch(ctx, mid))
    stop = asyncio.create_task(asyncio.to_thread(sys.stdin.readline))
    try:
        done, _ = await asyncio.wait((stop, ctx.sc2_run_task), return_when=asyncio.FIRST_COMPLETED)
        if ctx.sc2_run_task in done:
            await ctx.sc2_run_task
    finally:
        emit("practice_done")
        if not ctx.sc2_run_task.done():
            ctx.sc2_run_task.cancel()
            await asyncio.gather(ctx.sc2_run_task, return_exceptions=True)
        stop.cancel()
