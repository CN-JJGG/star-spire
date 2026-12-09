"""Local battle bookmarks paired with durable launcher journey checkpoints."""
import asyncio
import copy
import logging
import os
import secrets
import time


COMMANDS = {
    "保存本关": "save",
    "读取本关": "load",
    "重开本关": "restart",
    "确认重开本关": "confirm_restart",
}
LOG = logging.getLogger("Starcraft2")
NATIVE_SAVE_RECEIPT_LIFE = 38283


def native_menu_receipt(bot):
    return next((unit for unit in bot.all_own_units()
                 if unit.health_max == NATIVE_SAVE_RECEIPT_LIFE
                 and unit.name == "APRG_NativeSaveReceipt"), None)


async def restart_battle(bot):
    bot.ctx.slay_restart_battle = True
    await bot.client.leave()
    return True


async def sync_native_save(bot, capture, receipt):
    from worlds.sc2.client import get_location_id

    serial = int(NATIVE_SAVE_RECEIPT_LIFE - receipt.health)
    if serial <= getattr(bot, "slay_synced_native_save", 0):
        return
    flags = int(receipt.energy) | (int(receipt.shield) << 15)
    locations = set(bot.ctx.locations_for_mission_id(bot.mission_id))
    checkpoints = {get_location_id(bot.mission_id, bit - 1)
                   for bit in range(2, flags.bit_length()) if flags & (1 << bit)}
    checkpoints.intersection_update(locations)
    attempt = getattr(bot, "slay_checkpoint_attempt", None)
    observed = bot.ctx.checked_locations | (attempt.locations if attempt else set())
    if not checkpoints <= observed:
        return
    now = time.monotonic()
    if now < getattr(bot, "slay_native_save_retry_after", 0):
        return
    try:
        name = await capture(bot.mission_id, checkpoints)
    except (OSError, ValueError) as exc:
        bot.slay_native_save_retry_after = now + 5
        LOG.warning("Native save journey snapshot pending: %s", exc)
        return
    bot.slay_synced_native_save = serial
    await bot.chat_send("?SendMessage 原生存档已同步到旅程分档「" + name + "」。")


async def wait_for_loaded_battle(client):
    from worlds._sc2common.bot.proto import sc2api_pb2 as pb
    from worlds._sc2common.bot.protocol import ProtocolError
    # QuickLoad acknowledges the request before the engine exposes the map again.
    async with asyncio.timeout(25):
        await asyncio.sleep(0.35)
        while True:
            try:
                result = await client._execute(game_info=pb.RequestGameInfo())
                if result.game_info.HasField("start_raw"):
                    return
            except ProtocolError as exc:
                if "A game has not been started yet" not in str(exc) and "Not in a game" not in str(exc):
                    raise
            await asyncio.sleep(0.2)


def progress(bot, rules):
    ctx = bot.ctx
    from slay_checkpoint_cards import ledger
    rules._POTION_BANK_USE_CACHE.pop(rules.test_potion_run_token(ctx), None)
    attempt = getattr(bot, "slay_checkpoint_attempt", None)
    local = attempt.bookmark() if attempt else None
    return (local, frozenset(ctx.checked_locations), frozenset(ctx.locations_checked),
            copy.deepcopy(ledger(rules, ctx)), frozenset(rules._potion_bank_uses(ctx)))


async def handle(bot, rules):
    capture = getattr(bot.ctx, "slay_capture_battle_journey", None)
    if capture is None or bot.mission_completed:
        return False
    if not getattr(bot, "slay_native_transition_token", None):
        bot.slay_native_transition_token = secrets.randbelow((1 << 30) - 1) + 1
        await bot.chat_send(f"?SlayNativeTransitionToken {bot.slay_native_transition_token}")
    receipt = native_menu_receipt(bot)
    if receipt is not None:
        await sync_native_save(bot, capture, receipt)
        request = {32768: "restart", 32769: "load"}.get(int(receipt.energy_max))
        if request != getattr(bot, "slay_native_menu_request", None):
            bot.slay_native_menu_request = request
            bot.slay_native_menu_request_time = time.monotonic()
            if request:
                LOG.info("Native menu action selected: %s", request)
    experimental_load = os.environ.get("SLAY_EXPERIMENTAL_BATTLE_QUICKLOAD") == "1"
    commands = set()
    last_frame = getattr(bot, "slay_battle_chat_frame", -1)
    for frame in (bot.state.previous_observation, bot.state.response_observation):
        if frame is None or frame.observation.game_loop <= last_frame:
            continue
        last_frame = frame.observation.game_loop
        commands.update(COMMANDS[entry.message.strip()] for entry in frame.chat
                        if entry.player_id == bot.player_id and entry.message.strip() in COMMANDS)
    bot.slay_battle_chat_frame = last_frame
    if len(commands) != 1:
        return False
    action, = commands
    if action == "restart":
        bot.slay_battle_restart_until = bot.state.game_loop + 480
        await bot.chat_send("?SendMessage 输入「确认重开本关」即可从开局重打。")
        return False
    if action == "confirm_restart":
        if bot.state.game_loop > getattr(bot, "slay_battle_restart_until", -1):
            return False
        return await restart_battle(bot)

    if action == "load":
        if not experimental_load:
            await bot.chat_send("?SendMessage 当前只支持从启动器恢复旅程快照，关内读档仍在测试。")
            return False
        saved = getattr(bot, "slay_battle_bookmark", None)
        if saved is None:
            await bot.chat_send("?SendMessage 本次战斗还没有可用的战斗存档。")
            return False
        if saved != progress(bot, rules):
            await bot.chat_send("?SendMessage 存档后已领取检查点或使用消耗品，当前无法安全回档。")
            return False
        await bot.client.quick_load()
        await wait_for_loaded_battle(bot.client)
        bot.slay_battle_restart_until = -1
        bot.slay_battle_chat_frame = -1
        return True

    bot.slay_battle_bookmark = None
    try:
        if experimental_load:
            await bot.client.quick_save()
        name = await capture(bot.mission_id)
    except (OSError, ValueError) as exc:
        LOG.warning("Battle checkpoint not linked: %s", exc)
        await bot.chat_send("?SendMessage 旅程快照保存失败，请稍后重试。")
        return False
    if experimental_load:
        bot.slay_battle_bookmark = progress(bot, rules)
    await bot.chat_send("?SendMessage 启动器已保存旅程快照「" + name + "」。")
    return False
