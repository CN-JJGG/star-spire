"""Launch the installed Outlaws map directly for manual save/load testing."""
import argparse
import asyncio
from datetime import datetime
import os
from pathlib import Path
import sys
from types import SimpleNamespace

RUNTIME = Path(__file__).resolve().parents[1] / 'runtime'


async def play(base, game_map, log):
    from slay_launch import install_process_runtime
    from slay_launch_api import bind_installation, launch_scope, validate_map_install
    from worlds._sc2common.bot.client import Client
    from worlds._sc2common.bot.data import Race
    from worlds._sc2common.bot.player import Human
    from worlds._sc2common.bot.sc2process import SC2Process

    installation = bind_installation()
    settings = SimpleNamespace(path=game_map, name=game_map.stem,
                               relative_path=game_map.relative_to(base / 'Maps'))
    validate_map_install(settings, installation['base'])
    install_process_runtime()
    with launch_scope(log, installation, game_map):
        async with SC2Process(fullscreen=False, resolution=(1280, 720), placement=(32, 32)) as server:
            await server.ping()
            await server.create_game(settings, [Human(Race.Terran)], realtime=True)
            client = Client(server._ws)
            player = await client.join_game(name='SaveLoadTest', race=Race.Terran)
            await client.get_game_info()
            log(f'Joined map={game_map} player={player}')
            previous = None
            while True:
                response = await client.observation()
                loop = response.observation.observation.game_loop
                if previous is None or loop < previous:
                    log(f'Observed game_loop={loop} previous={previous}')
                for event in response.observation.chat:
                    log(f'Chat player={event.player_id} {event.message}')
                if response.observation.player_result:
                    log(str(response.observation.player_result))
                    break
                previous = loop
                await asyncio.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=Path('D:/Game/BLZ/StarCraft II'))
    parser.add_argument('--map', type=Path, default=Path('Maps/SlayZhCNRuntime/WoL/ap_the_outlaws.SC2Map'))
    args = parser.parse_args()
    base = args.base.resolve()
    game_map = (base / args.map).resolve(strict=True)
    os.environ.update(SC2PATH=str(base), SLAY_PORTABLE_ROOT=str(RUNTIME), SKIP_REQUIREMENTS_UPDATE='1')
    sys.path.insert(0, str(RUNTIME / 'Runtime/Archipelago'))
    logs = RUNTIME / 'Runtime/Logs'
    logs.mkdir(exist_ok=True)
    with (logs / f'direct-map-{datetime.now():%Y%m%d-%H%M%S-%f}.log').open('x', encoding='utf-8') as stream:
        def log(message):
            line = f'{datetime.now().astimezone().isoformat()} {message}'
            print(line, file=stream, flush=True)
            print(line, flush=True)

        log(f'Opening {game_map}')
        try:
            asyncio.run(play(base, game_map, log))
        except Exception as exc:
            log(f'{type(exc).__name__}: {exc}')
            raise


if __name__ == '__main__':
    main()
