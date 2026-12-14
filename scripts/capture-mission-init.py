"""Capture the local client's mission initialization chat without launching SC2.

From star-spire (use the bundled Python with AP dependencies):
    runtime/Runtime/Python/python.exe -B scripts/capture-mission-init.py
    runtime/Runtime/Python/python.exe -B scripts/capture-mission-init.py --mission 2 --run-dir /path/to/run

A run directory supplies run.json and slay_state.json as read-only inputs.
The CLI uses local AP defaults, not a live server's slot data or item stream.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

RUNTIME = Path(__file__).resolve().parents[1] / 'runtime'


def load_client():
    sys.path[:0] = [str(RUNTIME), str(RUNTIME / 'Runtime' / 'Archipelago')]
    os.environ['SKIP_REQUIREMENTS_UPDATE'] = '1'
    from worlds.sc2 import client
    return client


async def capture(client, ctx, mission_id):
    """Use a disposable SC2Context, optionally populated with AP slot/items."""
    from slay_game_init import apply_extensions

    class CaptureBot(client.ArchipelagoBot):
        async def chat_send(self, message):
            commands.append(message)

    ctx.slay_checkpoint_preview = True
    commands = []
    bot = CaptureBot(ctx, mission_id)
    # Only the setup branch is run. No observation, controller polling or saves.
    await bot._slay_original_on_step(0)
    if not bot.setup_done or commands[-1:] != ['?LoadFinished']:
        raise RuntimeError('Mission setup did not finish with ?LoadFinished')
    before_ack, commands = commands, []
    # In the live client the controller ready bit gates this call. We do not
    # simulate or claim a map acknowledgement; only capture what would be sent.
    await apply_extensions(bot)
    if not bot.slay_extensions_ready:
        raise RuntimeError('Post-ack extension preparation failed')
    return {
        'mission_id': mission_id,
        'before_engine_ack': before_ack,
        'after_engine_ack': commands,
    }


async def run(args):
    client = load_client()
    if args.mission not in client.lookup_id_to_mission:
        raise ValueError(f'Unknown mission ID: {args.mission}')
    ctx = client.SC2Context()
    try:
        ctx.difficulty = args.difficulty
        ctx.game_speed = 0
        # Normally supplied by the AP Connected packet; use its absent-key defaults.
        ctx.kerrigan_levels_per_mission_completed_cap = -1
        ctx.kerrigan_total_level_cap = -1
        ctx.mission_id_to_location_ids[args.mission] = []
        if args.run_dir is not None:
            rules = client.slay
            ctx.slay_config = rules._normalize_config(
                json.loads((args.run_dir / 'run.json').read_text(encoding='utf-8-sig'))
            )
            ctx.slay_state = rules._sanitize_state(
                json.loads((args.run_dir / 'slay_state.json').read_text(encoding='utf-8-sig'))
            )
            ctx.slay_state_loaded = True
        else:
            ctx.slay_config = {'enabled': True}
        return await capture(client, ctx, args.mission)
    finally:
        await ctx.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--mission', type=int, default=2, help='Canonical AP mission ID (default: Outlaws)')
    parser.add_argument('--difficulty', type=int, default=1, choices=range(4), help='AP difficulty (default: 1)')
    parser.add_argument('--run-dir', type=Path, help='Read Slay run config and state from this directory')
    args = parser.parse_args()
    try:
        transcript = asyncio.run(run(args))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
    print(json.dumps(transcript, indent=2))


if __name__ == '__main__':
    main()
