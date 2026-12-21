"""Keep an Archipelago client attached while SC2 handles a native map transition."""
import asyncio
import logging
import os
import time
from contextlib import suppress
from pathlib import Path
from xml.etree import ElementTree

from aiohttp import ClientConnectionError, ClientError
from worlds._sc2common.bot.data import Result, Status
from worlds._sc2common.bot.proto import sc2api_pb2 as pb
from worlds._sc2common.bot.protocol import ConnectionAlreadyClosed, ProtocolError


LOG = logging.getLogger("Starcraft2")
TEMPORARY = ("A game has not been started yet", "Not in a game", "Game is loading")
FRAME_RESPONSE_TIMEOUT = 16
TRANSITION_RESPONSE_TIMEOUT = 35
OMEN_TYPES = {
    "AP_BM_OmenLeviathanV2": "Nemesis Enforcer",
    "AP_BM_OmenV2NativeHullUnit": "native Thrasher",
}


class OmenObservationTrace:
    """Record boss death and engine progress from observations already being read."""
    def __init__(self, game_data):
        self.models = {unit_id: OMEN_TYPES[unit.name] for unit_id, unit in game_data.units.items()
                       if unit.name in OMEN_TYPES}
        self.tag = None
        self.dead_at = None
        self.sample = None
        self.next_scan = 0.0
        self.missing_since = None

    def observe(self, observation):
        frame = observation.observation
        if not self.models or not frame.HasField("raw_data"):
            return
        now = time.monotonic()
        if self.tag is None:
            if now < self.next_scan:
                return
            self.next_scan = now + 0.75
            for unit in frame.raw_data.units:
                if unit.unit_type in self.models:
                    self.tag = unit.tag
                    self.sample = (now, frame.game_loop)
                    LOG.info("[OmenTrace] observed hull=%s loop=%d", self.models[unit.unit_type], frame.game_loop)
                    break
            return
        if self.dead_at is None and self.tag in frame.raw_data.event.dead_units:
            self.dead_at = now
            self.sample = (now, frame.game_loop)
            LOG.info("[OmenTrace] boss died loop=%d", frame.game_loop)
        elif self.dead_at is None and now >= self.next_scan:
            self.next_scan = now + 0.75
            if any(unit.tag == self.tag for unit in frame.raw_data.units):
                self.missing_since = None
            elif self.missing_since is None:
                self.missing_since = (now, frame.game_loop)
            else:
                self.dead_at, loop = self.missing_since
                self.sample = self.missing_since
                LOG.info("[OmenTrace] boss absent from consecutive observations since loop=%d", loop)
        if self.dead_at is None or now > self.dead_at + 20:
            return
        stamp, loop = self.sample
        elapsed = now - stamp
        if elapsed >= 2 or observation.player_result:
            LOG.info("[OmenTrace] after death wall=%.2fs loops=%d battle_result=%s",
                     elapsed, frame.game_loop - loop, bool(observation.player_result))
            self.sample = (now, frame.game_loop)


class NativeProcessExited(ConnectionAlreadyClosed):
    def __init__(self, exit_code):
        self.exit_code = exit_code
        super().__init__(f"星际 II 进程已退出（退出代码 {exit_code}），本地接口无法重新连接。")


def persisted_menu_request(token, roots=None):
    if not token:
        return None
    if roots is None:
        roots = {Path.home() / "Documents" / "StarCraft II"}
        for variable in ("OneDrive", "OneDriveConsumer"):
            if os.environ.get(variable):
                roots.add(Path(os.environ[variable]) / "Documents" / "StarCraft II")
    newest = 0.0
    action = None
    for root in roots:
        for path in root.rglob("SlayNativeTransition.SC2Bank"):
            try:
                modified = path.stat().st_mtime
                if modified <= newest or time.time() - modified > 60:
                    continue
                section = ElementTree.parse(path).find(".//Section[@name='Menu']")
                if section is None:
                    continue
                saved_token = section.find("Key[@name='Token']/Value")
                saved_action = section.find("Key[@name='Action']/Value")
                if saved_token is None or saved_action is None or int(saved_token.get("int", "0")) != token:
                    continue
                newest = modified
                action = {0: "cleared", 1: "restart", 2: "load"}.get(int(saved_action.get("int", "0")))
            except (OSError, ValueError, ElementTree.ParseError):
                continue
    return action


def should_reopen_restart(ctx, bot, error):
    if (not isinstance(error, NativeProcessExited) or error.exit_code in (None, 0)
            or ctx.slay_native_restart_recovered or ctx.exit_event.is_set()
            or getattr(bot, "mission_completed", False)):
        return False
    persisted = persisted_menu_request(getattr(bot, "slay_native_transition_token", None))
    if persisted is not None:
        LOG.info("Native transition receipt read after process exit: %s", persisted)
        return persisted == "restart"
    return (getattr(bot, "slay_native_menu_request", None) == "restart"
            and time.monotonic() - getattr(bot, "slay_native_menu_request_time", 0) <= 60)


def transport_closed(client, error):
    return isinstance(error, (ClientConnectionError, ConnectionAlreadyClosed)) or (
        isinstance(error, ClientError) and client._ws.closed
    )


async def reconnect(client, owner):
    process = owner._process
    if process is None:
        raise NativeProcessExited(None)
    code = process.poll()
    if code is not None:
        raise NativeProcessExited(code)
    socket = await asyncio.wait_for(owner._session.ws_connect(owner.ws_url), timeout=1.5)
    client._ws = owner._ws = socket


def _objective_finished(bridge, frame):
    # The simulation can stop advancing during the last cinematic. Wake the
    # regular handler for validation, never infer victory from a disconnect.
    if getattr(bridge, "slay_checkpoint_attempt", None) is None:
        return False
    from worlds.sc2.client import CONTROLLER_HEALTH
    return any(u.owner == bridge.player_id and u.health_max == CONTROLLER_HEALTH
               and 0 < u.health <= CONTROLLER_HEALTH and int(CONTROLLER_HEALTH - u.health) & 3 == 3
               for u in frame.raw_data.units)


async def read_frame(client, owner, target_loop, previous_loop, omen_trace=None):
    """Retry only read operations. A loading response is not a completed match."""
    deadline = time.monotonic() + TRANSITION_RESPONSE_TIMEOUT
    reconnect_needed = False
    recovery_started = False
    last_error = None
    while time.monotonic() < deadline:
        process = owner._process
        code = process.poll() if process is not None else None
        if process is None or code is not None:
            raise NativeProcessExited(code) from last_error
        try:
            if reconnect_needed:
                await reconnect(client, owner)
                reconnect_needed = False
            # A frame requested on the old timeline may be minutes away after a reload.
            state = await client._execute(
                observation=pb.RequestObservation(), _response_timeout=FRAME_RESPONSE_TIMEOUT
            )
            if omen_trace is not None and state.HasField("observation"):
                omen_trace.observe(state.observation)
            if state.HasField("observation") and state.observation.player_result:
                client._game_result = {entry.player_id: Result(entry.result) for entry in state.observation.player_result}
                return state, None, False
            frame = state.observation.observation
            # SC2 may stop before publishing player_result. Only forward a
            # confirmed final objective on the same uninterrupted timeline.
            if (client._status == Status.ended and not recovery_started
                    and frame.game_loop >= previous_loop and frame.HasField("raw_data")):
                bridge = getattr(client, "slay_active_ai", None)
                if _objective_finished(bridge, frame):
                    await bridge.on_end(Result.Victory, state.observation)
                    if bridge.mission_completed:
                        client._game_result = {bridge.player_id: Result.Victory}
                        return state, None, False
            if client._status == Status.in_game and frame.HasField("raw_data"):
                bridge = getattr(client, "slay_active_ai", None)
                if target_loop is not None and previous_loop <= frame.game_loop < target_loop and not state.observation.chat and not _objective_finished(bridge, frame):
                    # The F10 menu can pause simulation while the API keeps returning valid frames.
                    deadline = time.monotonic() + TRANSITION_RESPONSE_TIMEOUT
                    await asyncio.sleep(0.08)
                    continue
                # The AP bridge never queries dynamic pathing. Reuse GameInfo only
                # within a continuous timeline, never after a load or reconnect.
                continuous = not recovery_started and frame.game_loop >= previous_loop
                if continuous and getattr(bridge, "slay_checkpoint_attempt", None) is not None:
                    cached = getattr(bridge, "_slay_frame_info", None)
                    if cached is not None:
                        return state, cached, False
                info = await client._execute(
                    game_info=pb.RequestGameInfo(), _response_timeout=FRAME_RESPONSE_TIMEOUT
                )
                if info.game_info.HasField("start_raw"):
                    if getattr(bridge, "slay_checkpoint_attempt", None) is not None:
                        bridge._slay_frame_info = info
                    reset = state.observation.observation.game_loop < previous_loop
                    if recovery_started or reset:
                        LOG.info("SC2 observation recovered after native transition; frame=%s reset=%s",
                                 state.observation.observation.game_loop, reset)
                    return state, info, recovery_started or reset
        except asyncio.TimeoutError as exc:
            last_error = exc
            # Requests have no correlation ID here. Discard the socket so a late
            # response cannot be read as the reply to the next request.
            with suppress(ClientError, OSError, asyncio.TimeoutError):
                await asyncio.wait_for(client._ws.close(), timeout=1)
            reconnect_needed = True
        except (ClientError, ProtocolError) as exc:
            last_error = exc
            if reconnect_needed or transport_closed(client, exc):
                reconnect_needed = True
            elif not (isinstance(exc, ProtocolError) and any(message in str(exc) for message in TEMPORARY)):
                raise
        if not recovery_started:
            LOG.info("Waiting for SC2 to finish the native map transition")
            recovery_started = True
        target_loop = None
        await asyncio.sleep(1)
    raise ConnectionAlreadyClosed("星际 II 原生载入后未恢复本地接口。") from last_error


def restart_requires_setup(state, player):
    from worlds.sc2.client import CONTROLLER_HEALTH

    for unit in state.observation.observation.raw_data.units:
        if unit.owner == player and unit.health_max == CONTROLLER_HEALTH:
            return (int(unit.health_max - unit.health) & 1) == 0
    return True
