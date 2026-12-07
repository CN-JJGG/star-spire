"""Slay web 后端：把既有的 app/session.py 会话包在 WebSocket 后面。

这个包**不引入新依赖**（aiohttp 随便携运行时一起发布），也不改游戏逻辑。
规范化（把 671 行的 session() 拆成 action 模块）在 actions/ 下独立演进，
传输层只认"一行一个 JSON"这个既有约定。
"""

import sys
from pathlib import Path

# 战役逻辑在 app/、引擎与 slay_*.py 在 Runtime/Archipelago：后端进程只加了 backend 目录，
# 这里补上（entry.py 给会话子进程单独摆一次同款路径）。
_ROOT = Path(__file__).resolve().parents[3]
for _p in (_ROOT / "app", _ROOT / "assets", _ROOT / "Runtime" / "Archipelago"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

__all__ = ["server"]
