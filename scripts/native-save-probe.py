"""Drive one Archipelago/Slay map through a native save + load and watch the engine die.

This is the API-side repro harness for the in-game save/load crash
(ACCESS_VIOLATION at SC2_x64.exe+0x9D964C).  It starts SC2 in -listen mode,
creates the installed map, joins as a Human, performs the map-init chat
handshake that the real launcher performs, then asks the engine to
quick-save and quick-load while logging every observable event.

Usage:
    python native-save-probe.py                    # default: Outlaws + save/load
    python native-save-probe.py --no-save-load     # init only (black-screen check)
    python native-save-probe.py --chat "?SlayEnsureInit" --chat "?LoadFinished"

Exit codes:
    0  no crash observed
    2  engine process exited during the run
    3  API transport died while the process is still alive
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

RUNTIME = Path(__file__).resolve().parents[1] / 'runtime'
DEFAULT_BASE = Path('D:/Game/BLZ/StarCraft II')
DEFAULT_MAP = Path('Maps/SlayZhCNRuntime/WoL/ap_the_outlaws.SC2Map')
# AP_Core_mapLoadEnd fades the blocking black dialog once initFinished is set;
# in published (non-test-map) mode that flag only comes from this chat command.
CORE_INIT_HANDSHAKE = '?LoadFinished'
STATE_LOG_EVERY = 25


class Probe:
    def __init__(self, log_path: Path):
        self.started = time.monotonic()
        self._stream = log_path.open('x', encoding='utf-8')
        self.records = []

    def __call__(self, message: str) -> None:
        line = f'{datetime.now().astimezone().isoformat()} {message}'
        self._stream.write(line + '\n')
        self._stream.flush()
        print(line, flush=True)

    def event(self, kind: str, **fields) -> None:
        self.records.append({'t': round(time.monotonic() - self.started, 3), 'event': kind, **fields})


def sc2_pb():
    from worlds._sc2common.bot.proto import sc2api_pb2 as pb
    return pb


async def observe(client, probe, seconds: float, label: str, stop_loop: int | None = None):
    """Poll observations, logging chat / loop / player-result and transport failures."""
    pb = sc2_pb()
    deadline = time.monotonic() + seconds
    last_loop = -1
    last_state_log = 0.0
    while time.monotonic() < deadline:
        try:
            response = await client._execute(observation=pb.RequestObservation(), _response_timeout=6)
        except Exception as exc:  # noqa: BLE001 - the whole point is to classify failures
            probe(f'[{label}] observation failed: {type(exc).__name__}: {exc}')
            probe.event('observation_failed', label=label, error=type(exc).__name__, detail=str(exc))
            return 'transport'
        frame = response.observation.observation
        loop = frame.game_loop
        for entry in response.observation.chat:
            probe(f'[{label}] chat player={entry.player_id} {entry.message}')
            probe.event('chat', label=label, player=entry.player_id, message=entry.message)
        if loop != last_loop:
            probe.event('loop', label=label, game_loop=loop)
            last_loop = loop
        now = time.monotonic()
        if now - last_state_log >= 2.0:
            last_state_log = now
            units = len(frame.raw_data.units) if frame.HasField('raw_data') else -1
            probe(f'[{label}] loop={loop} units={units} minerals='
                  f'{frame.player_common.minerals if frame.HasField("player_common") else "-"}')
        if response.observation.player_result:
            probe(f'[{label}] player_result {[(r.player_id, r.result) for r in response.observation.player_result]}')
            probe.event('player_result', label=label)
            return 'ended'
        if stop_loop is not None and loop >= stop_loop:
            probe(f'[{label}] reached loop {loop} >= {stop_loop}')
            return 'reached'
        await asyncio.sleep(0.25)
    return 'timeout'


async def run(args, probe):
    from slay_launch import install_process_runtime
    from slay_launch_api import bind_installation, launch_scope, validate_map_install
    from worlds._sc2common.bot.data import Race
    from worlds._sc2common.bot.player import Human
    from worlds._sc2common.bot.sc2process import SC2Process

    base = args.base.resolve()
    game_map = (base / args.map).resolve(strict=True)
    installation = bind_installation()
    settings = SimpleNamespace(path=game_map, name=game_map.stem,
                               relative_path=game_map.relative_to(base / 'Maps'))
    if args.skip_validate:
        probe('skipping install preflight (component-directory map)')
    else:
        validate_map_install(settings, installation['base'])
    install_process_runtime()
    probe(f'map={game_map}')
    probe(f'base={base}')

    outcome = 'ok'
    with launch_scope(probe, installation, game_map):
        owner = SC2Process(fullscreen=False, resolution=(1280, 720), placement=(32, 32))
        controller = await owner.__aenter__()
        try:
            await controller.ping()
            process = owner._process
            probe(f'sc2 pid={process.pid} api={owner.ws_url}')
            players = [Human(Race.Terran)]
            if args.fill_observers:
                from worlds._sc2common.bot.player import Observer
                players += [Observer() for _ in range(args.fill_observers)]
                probe(f'filling {args.fill_observers} observer slots (total {len(players)})')
            if args.fill_computers:
                from worlds._sc2common.bot.data import Difficulty
                from worlds._sc2common.bot.player import Computer
                players += [Computer(Race.Terran, Difficulty.VeryEasy) for _ in range(args.fill_computers)]
                probe(f'filling {args.fill_computers} computer slots (total {len(players)})')
            probe('create_game')
            await controller.create_game(settings, players, realtime=True)
            from worlds._sc2common.bot.client import Client
            client = Client(controller._ws)
            player_id = await client.join_game(name='NativeSaveProbe', race=Race.Terran)
            game_info = await client.get_game_info()
            probe(f'map_name={game_info.map_name}')
            probe(f'joined player={player_id}')
            probe.event('joined', player=player_id, map=game_info.map_name)

            # Map-init handshake: the core mod only releases the black dialog and
            # runs APRG_Load_Func after LOAD_FINISHED, which the real client
            # raises with this chat command (published mode, non-test-map).
            await asyncio.sleep(1.5)
            for message in (args.chat or [CORE_INIT_HANDSHAKE]):
                probe(f'send chat {message!r}')
                await client.chat_send(message, team_only=False)
                await asyncio.sleep(args.chat_gap)

            state = await observe(client, probe, args.init_seconds, 'init')
            if state != 'timeout':
                probe(f'init window ended: {state}')

            if args.hold_seconds:
                if args.quiet_hold:
                    probe('>>> 现在请手动存档 / 读档；等待期间不发送任何 SC2 API 请求 <<<')
                    deadline = time.monotonic() + args.hold_seconds
                    while process.poll() is None and time.monotonic() < deadline:
                        await asyncio.sleep(0.5)
                    state = 'process-exited' if process.poll() is not None else 'timeout'
                else:
                    probe('>>> 现在请在游戏里存档 / 读档，脚本只监听事件 <<<')
                    state = await observe(client, probe, args.hold_seconds, 'manual')
                probe(f'manual window ended: {state}')
                if process.poll() is not None:
                    outcome = 'process-exited'
                    probe(f'process exited during manual testing, code={process.poll()}')

            if not args.save_load:
                probe('done (no save/load requested)')
            else:
                await asyncio.sleep(args.pre_save)
                before = None
                try:
                    before = await client._execute(observation=sc2_pb().RequestObservation())
                except Exception as exc:  # noqa: BLE001
                    probe(f'pre-save observation failed: {type(exc).__name__}: {exc}')
                    probe.event('pre_save_failed', error=type(exc).__name__)
                if before is not None:
                    probe(f'quick_save at loop={before.observation.observation.game_loop} '
                          f'units={len(before.observation.observation.raw_data.units)}')
                    probe.event('quick_save', game_loop=before.observation.observation.game_loop)
                    try:
                        await client.quick_save()
                        probe('quick_save acknowledged')
                    except Exception as exc:  # noqa: BLE001
                        probe(f'quick_save failed: {type(exc).__name__}: {exc}')
                        probe.event('quick_save_failed', error=type(exc).__name__)
                state = await observe(client, probe, args.save_seconds, 'after-save')
                probe(f'after-save window ended: {state}')

                if process.poll() is not None:
                    probe(f'process exited before load, code={process.poll()}')
                    outcome = 'process-exited'
                else:
                    probe('quick_load')
                    probe.event('quick_load')
                    t0 = time.monotonic()
                    try:
                        await client.quick_load()
                        probe('quick_load acknowledged')
                    except Exception as exc:  # noqa: BLE001
                        probe(f'quick_load failed: {type(exc).__name__}: {exc}')
                        probe.event('quick_load_failed', error=type(exc).__name__, detail=str(exc))
                    state = await observe(client, probe, args.load_seconds, 'after-load')
                    probe(f'after-load window ended: {state} elapsed={time.monotonic() - t0:.1f}s')
                    if process.poll() is not None:
                        outcome = 'process-exited'
                        probe(f'process exited after load, code={process.poll()}')
                    elif state == 'transport':
                        outcome = 'transport-lost'
        finally:
            process_after = owner._process
            await owner.__aexit__(None, None, None)
            if process_after is not None and process_after.poll() is None:
                probe('forcing sc2 exit')
                process_after.kill()
    return outcome


def newest_crash_report(base: Path) -> Path | None:
    logs = Path.home() / 'Documents' / 'StarCraft II' / 'GameLogs'
    if not logs.is_dir():
        return None
    reports = sorted((p for p in logs.iterdir() if p.is_dir() and p.name.endswith(' Crash')),
                     key=lambda p: p.stat().st_mtime, reverse=True)
    return reports[0] if reports else None


def summarize_crash(report: Path, probe) -> None:
    probe(f'crash report: {report}')
    crash = next(report.glob('*Crash.txt'), None)
    if crash is None:
        return
    text = crash.read_text(encoding='utf-8', errors='replace')
    for line in text.splitlines():
        if line.startswith(('<BlizzardError.Summary>', '<ErrorType>', '<MapName>', 'GameLoop ')) \
                or line.startswith('DBG-ADDR<') or line.startswith('DataSource') \
                or 'SC2Save' in line:
            probe(f'  {line.strip()[:200]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=DEFAULT_BASE)
    parser.add_argument('--map', type=Path, default=DEFAULT_MAP)
    parser.add_argument('--init-seconds', type=float, default=20.0)
    parser.add_argument('--pre-save', type=float, default=3.0)
    parser.add_argument('--save-seconds', type=float, default=6.0)
    parser.add_argument('--load-seconds', type=float, default=30.0)
    parser.add_argument('--chat-gap', type=float, default=1.0)
    parser.add_argument('--chat', action='append', help='chat handshake messages (repeatable)')
    parser.add_argument('--no-save-load', dest='save_load', action='store_false', default=True)
    parser.add_argument('--skip-validate', action='store_true',
                        help='skip the packed-map preflight (needed for component-directory maps)')
    parser.add_argument('--hold-seconds', type=float, default=0.0,
                        help='after init, keep the game alive for manual save/load testing')
    parser.add_argument('--quiet-hold', action='store_true',
                        help='send no API requests during the manual hold window')
    parser.add_argument('--fill-observers', type=int, default=0,
                        help='add N observers so the player_setup covers more of the 16 slots')
    parser.add_argument('--fill-computers', type=int, default=0,
                        help='add N VeryEasy computers so the create_game player_setup has that many slots')
    args = parser.parse_args()

    base = args.base.resolve()
    os.environ.update(SC2PATH=str(base), SLAY_PORTABLE_ROOT=str(RUNTIME), SKIP_REQUIREMENTS_UPDATE='1')
    sys.path.insert(0, str(RUNTIME / 'Runtime/Archipelago'))
    logs = RUNTIME / 'Runtime/Logs'
    logs.mkdir(exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    probe = Probe(logs / f'native-save-probe-{stamp}.log')
    started = time.time()

    try:
        outcome = asyncio.run(run(args, probe))
    except Exception as exc:  # noqa: BLE001
        probe(f'run aborted: {type(exc).__name__}: {exc}')
        outcome = 'harness-error'
    finally:
        report = newest_crash_report(base)
        if report is not None and report.stat().st_mtime > started:
            summarize_crash(report, probe)
            outcome = 'engine-crash'
        else:
            probe('no new crash report')
        (logs / f'native-save-probe-{stamp}.json').write_text(
            json.dumps(probe.records, ensure_ascii=False, indent=1), encoding='utf-8')
        probe(f'outcome={outcome}')
        probe._stream.close()

    sys.exit(0 if outcome == 'ok' else (2 if outcome == 'engine-crash' else 3))


if __name__ == '__main__':
    main()
