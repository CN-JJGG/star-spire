"""Manual native-save A/B entry. No API requests or save-file edits."""
import argparse
import subprocess
from pathlib import Path

DEFAULT_ROOT = Path('D:/GAME/BLZ/StarCraft II')
DEFAULT_MAP = Path('Maps/SlayZhCNRuntime/WoL/ap_the_outlaws.SC2Map')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=DEFAULT_ROOT)
    parser.add_argument('--entry', type=Path, default=DEFAULT_MAP,
                        help='Task map or Editor-built transition map; relative to game root')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    switcher = root / 'Support64/SC2Switcher_x64.exe'
    entry = (root / args.entry).resolve()
    if not switcher.is_file():
        parser.error(f'Switcher not found: {switcher}')
    if entry.suffix.lower() != '.sc2map' or not entry.is_file():
        parser.error(f'Expected a packed .SC2Map: {entry}')
    command = [str(switcher), str(entry)]
    print(subprocess.list2cmdline(command), flush=True)
    if args.dry_run:
        return 0
    try:
        subprocess.Popen(command, cwd=root)
    except OSError as exc:
        parser.exit(2, f'Could not start Switcher: {exc}\n')
    print('Switcher started. Verify the map loaded before testing save/load manually.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
