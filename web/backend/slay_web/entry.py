"""会话子进程入口：显式摆好 sys.path，再按 __main__ 执行项目根的 session.py。

为什么要这一层：便携运行时是-embed 版 Python，带 `python313._pth` 时
**PYTHONPATH 会被忽略**，只有脚本目录与 cwd 生效。而 session.py 在项目根、
引擎与 slay_*.py 在 Runtime/Archipelago —— 两个目录都得进 sys.path。
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve()          # web/backend/slay_web/entry.py
ROOT = BACKEND.parents[3]                   # 星际尖塔重构版/
RUNTIME = ROOT / "Runtime" / "Archipelago"
APP = ROOT / "app"
ASSETS = ROOT / "assets"
SESSION = APP / "session.py"


def main() -> None:
    for path in (str(RUNTIME), str(ROOT), str(APP), str(ASSETS)):
        if path not in sys.path:
            sys.path.insert(0, path)
    runpy.run_path(str(SESSION), run_name="__main__")


if __name__ == "__main__":
    main()
