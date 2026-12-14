#!/usr/bin/env python3
"""协议契约检查：前端发的动作 / 收的帧，后端真的认吗？

移植自启动器仓库 scripts/check-ipc.py（同样的思路：只看名字，不解析类型）。
那边查 invoke/listen 与 Tauri 命令/事件；这边查

- 前端 send({ action: "x" }) 必须在 runtime/session.py 里有 action 分支；
- 前端 applyFrame 处理的 event 必须在 session.py 里被 emit 过。

输入全在仓库内（runtime/ 是随客户端一起交付的协议真源）；
`../基线源代码/Archipelago/session.py` 是移植时的历史参照，不再被本脚本读取。

退出码：0 = 通过；1 = 有对不上的地方（含协议真源缺失）。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "apps" / "web" / "src"
SESSION = ROOT / "runtime" / "session.py"
# 传输层自己造的帧名不是 session.py 的事件，由 server/slay_web/session.py 追加
TRANSPORT = ROOT / "server" / "slay_web" / "session.py"
# ready 是会话握手的第 1 帧：session.py 没有发射点，由回放夹具（server/slay_web/fixtures/session.jsonl）
# 与 server/selfcheck.py:86 的断言一起定义，前端 connect/store 必须认它。closed 同理由传输层 push。
HANDSHAKE_EVENTS = {"ready"}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def python_actions(text: str) -> set[str]:
    names = set(re.findall(r'action\s*==\s*"([a-z_]+)"', text))
    for group in re.findall(r"action\s+in\s*\(([^)]*)\)", text):
        names.update(re.findall(r'"([a-z_]+)"', group))
    return names


def transport_events() -> set[str]:
    """server/slay_web/session.py 自己 push 的帧名（传输层没有 emit()）。"""
    names = set(re.findall(r'push\(\s*\{[^}]*?"event"\s*:\s*"([a-z_]+)"', read(TRANSPORT)))
    for a, b in re.findall(r'"event"\s*:\s*"([a-z_]+)"[^\n]*?else\s*"([a-z_]+)"', read(TRANSPORT)):
        names.update({a, b})
    return names


def python_events(text: str) -> set[str]:
    names = set(re.findall(r'emit\(\s*"([a-z_]+)"', text))
    for a, b in re.findall(
        r'target_event\s*=\s*"([a-z_]+)"\s*if[^\n]*?else\s*"([a-z_]+)"', text
    ):
        names.update({a, b})
    return names | transport_events() | HANDSHAKE_EVENTS


def ts_files() -> list[Path]:
    return [p for p in SRC.rglob("*.ts*") if "node_modules" not in p.parts]


def ts_actions() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    pattern = re.compile(r"""\baction\s*:\s*["']([a-z_]+)["'](?!\s*\|)""")
    for path in ts_files():
        for name in pattern.findall(read(path)):
            found.setdefault(name, set()).add(path.relative_to(ROOT).as_posix())
    return found


# 只看「帧分发层」：屏幕里还有大量 switch(case) 用于自己的私有消息
# （stage3d 的 ready/model/pick、音频 cue 的 hover/nav、facility 的阵营名…），
# 它们不是 session.py 的帧名，扫进来全是假阳性。
EVENT_FILES = (
    "session/store.ts",        # applyFrame 的 switch
    "shell/frameRoutes.ts",    # 帧 → 屏 的分发
)


def ts_events() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    pattern = re.compile(r"""case\s+["']([a-z_]+)["']\s*:""")
    for path in ts_files():
        if path.relative_to(SRC).as_posix() not in EVENT_FILES:
            continue
        for name in pattern.findall(read(path)):
            found.setdefault(name, set()).add(path.relative_to(ROOT).as_posix())
    return found


def report(title: str, problems: list[str], fatal: bool) -> bool:
    if not problems:
        print(f"OK    {title}")
        return False
    print(f"{'FAIL' if fatal else 'WARN'}  {title}")
    for line in problems:
        print(f"        {line}")
    return fatal


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not SESSION.exists():
        print(f"FAIL  找不到协议真源：{SESSION.relative_to(ROOT).as_posix()}")
        return 1
    text = read(SESSION)
    py_actions, py_events = python_actions(text), python_events(text)
    ui_actions, ui_events = ts_actions(), ts_events()

    failed = False
    failed |= report(
        f"前端发的动作 session.py 都认（{len(ui_actions)} 个）",
        [f"{n}（{', '.join(sorted(ui_actions[n]))}）" for n in sorted(set(ui_actions) - py_actions)],
        True,
    )
    failed |= report(
        f"前端处理的帧 session.py 都会发（{len(ui_events)} 个）",
        [f"{n}（{', '.join(sorted(ui_events[n]))}）" for n in sorted(set(ui_events) - py_events)],
        True,
    )
    report(
        f"session.py 的动作前端都接了（{len(py_actions)} 个，没接的只是还没移植）",
        sorted(py_actions - set(ui_actions)),
        False,
    )
    report(
        f"session.py 的帧前端都处理了（{len(py_events)} 个，没处理的只是还没移植）",
        sorted(py_events - set(ui_events)),
        False,
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
