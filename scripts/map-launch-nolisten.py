"""Launch a map in a plain single-player session (no -listen, no API).

Same process model as worlds/_sc2common/bot/sc2process.py::_launch (subprocess.
Popen + creationflags), minus the -listen/-port switches, with the map path
handed to the game the way SC2 opens .SC2Replay/.SC2Save files.
"""
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(r"D:/Game/BLZ/StarCraft II")
MAP = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "Maps/SlayZhCNRuntime/WoL/ap_the_outlaws.SC2Map"
EXE = BASE / "Versions/Base98370/SC2_x64.exe"

flags = int(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
args = [
    str(EXE),
    "-dataDir", str(BASE),
    "-displayMode", "0",
    "-windowwidth", "1280",
    "-windowheight", "720",
    "-windowx", "32",
    "-windowy", "32",
    str(MAP),
]
print("launch:", " ".join(args))
proc = subprocess.Popen(args, cwd=str(BASE / 'Support64'), creationflags=flags)
for _ in range(20):
    time.sleep(1)
    if proc.poll() is not None:
        print(f"exited early, code={proc.returncode}")
        sys.exit(2)
print(f"running pid={proc.pid} (single-player session, no -listen)")