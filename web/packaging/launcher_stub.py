"""瘦启动器（被 PyInstaller 冻成「星际尖塔.exe」）：只做一件事 —— 用安装根自带的
Runtime/Python/pythonw.exe 起 Slay.py，然后退出。

为什么不把后端冻进来：后端要跑 session.py / SC2_x64.exe，解释器必须能被 Session 子进程
复用；把 aiohttp 冻进 exe 只会让「谁解释 session.py」变成第二个运行时问题。

路径：冻结后 sys.executable 就是 exe 本身（安装根），未冻结时 __file__ 的目录就是安装根。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
PYTHON = ROOT / "Runtime" / "Python" / "pythonw.exe"
ENTRY = ROOT / "Slay.py"


def _fail(message: str) -> int:
    if getattr(sys, "frozen", False) and os.name == "nt":   # console=False 时 print 谁也看不见
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "星际尖塔", 0x10)
    else:
        print(message, file=sys.stderr)
    return 2


def main(argv: list[str]) -> int:
    if not PYTHON.is_file():
        return _fail(f"缺少解释器：{PYTHON}\n请把本程序放在安装根（与 Slay.py 同级）。")
    if not ENTRY.is_file():
        return _fail(f"缺少入口：{ENTRY}\n请确认安装根里有 Slay.py。")
    env = dict(os.environ, PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    subprocess.Popen([str(PYTHON), "-X", "utf8", "-s", str(ENTRY), *argv],
                     cwd=str(ROOT), env=env, close_fds=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
