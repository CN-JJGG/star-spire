"""极薄 CLI：参数原样交给 web/host/launcher.py（起后端 + 开 app 窗口 + 收尸都那边做）。

用法：
  python web/scripts/launch.py --fixtures
  python web/scripts/launch.py --run "Runtime/Archipelago/SlayTheStarCraftPlayers/<存档>"
  python web/scripts/launch.py --port 8780 --fixtures
  python web/scripts/launch.py --self-check        # 只起后端 + 连 WS，不开窗口（CI 可跑）
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))

from launcher import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
