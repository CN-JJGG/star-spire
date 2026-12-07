"""发布入口：Slay.cmd / 星际尖塔.exe / python -X utf8 Slay.py 都落到这里。

真正的监督逻辑在 web/host/launcher.py（原样拷贝，不在这里重写一遍）：
起后端 -> 等 SLAY_WEB_READY -> 开 Chrome/Edge app 窗口 -> 退出时互相收尸。

  Slay.py --fixtures                    # 离线演示（不要存档、不要 SC2）
  Slay.py --run "Runtime/Archipelago/SlayTheStarCraftPlayers/<存档>"
  Slay.py --self-check
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# 玩家 %APPDATA% 里的包不能顶掉自带运行时（子进程也继承这两个变量）
os.environ.setdefault("PYTHONNOUSERSITE", "1")
os.environ.setdefault("PYTHONUTF8", "1")
sys.path.insert(0, str(ROOT / "web" / "host"))
# 发布目录里连自检都不该留 .pyc：否则产物文件数与 MANIFEST 对不上。
sys.dont_write_bytecode = True

from launcher import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
