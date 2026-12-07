"""契约门禁：session.py 与 actions/ 的 emit/action 名字必须与前端 protocol/*.ts 一致。

与启动器的 scripts/check-ipc.py 同一个思路：名字对不上就红，不做语义判断。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
# 协议名可能住在 session.py，也可能已拆到 web/backend/slay_web/actions/*.py —— 两处都扫。
APP = ROOT / "app"
SESSION = APP / "session.py"
ACTIONS_DIR = WEB / "backend" / "slay_web" / "actions"
EVENTS_TS = WEB / "frontend" / "src" / "protocol" / "events.ts"
ACTIONS_TS = WEB / "frontend" / "src" / "protocol" / "actions.ts"

# 传输层自有、游戏侧没有的事件
TRANSPORT_ONLY = {"ready"}
# 已知尚未接进前端 UI 的动作（后端有、前端故意没做）
NOT_YET = {"developer_play", "event_detail"}

# 用变量 emit 的事件（正则看不见）：emit(target_event, ...)，见 actions/facility.py
DYNAMIC_EVENTS = {"mengsk_fiscal", "mengsk_policy"}


def python_names(text: str, kind: str) -> set[str]:
    if kind == "event":
        return set(re.findall(r'emit\(\s*"([a-z_]+)"', text))
    found: set[str] = set(re.findall(r'action\s*==\s*"([a-z_]+)"', text))
    for block in re.findall(r"action\s+in\s*\(([^)]*)\)", text):
        found.update(re.findall(r'"([a-z_]+)"', block))
    return found


def table_names(text: str) -> set[str]:
    """dispatch 表的键就是全部 action 名（session.py 的 if 链已搬进 actions/）。"""
    return set(re.findall(r'^\s{4}"([a-z_]+)":', text, re.M))


def ts_names(path: Path, marker: str) -> set[str]:
    text = path.read_text("utf-8")
    if marker == "event":
        block = re.search(r"export const EVENTS\s*=\s*\[(.*?)\]\s*as const", text, re.S)
        return set(re.findall(r'"([a-z_]+)"', block.group(1))) if block else set()
    found: set[str] = set()
    for chunk in re.findall(r"action:\s*([^}]+)", text, re.S):
        found.update(re.findall(r'"([a-z_]+)"', chunk))
        found.update(re.findall(r'action:\s*"([a-z_]+)"', chunk))
    return found


def report(label: str, py: set[str], ts: set[str]) -> bool:
    missing_ts = sorted(py - ts)
    missing_py = sorted((ts - py) - TRANSPORT_ONLY - NOT_YET - DYNAMIC_EVENTS)
    if not missing_ts and not missing_py:
        print(f"[ok] {label}: {len(py)} 项对齐")
        return True
    if missing_ts:
        print(f"[FAIL] {label}: 后端有、前端契约缺 -> {', '.join(missing_ts)}")
    if missing_py:
        print(f"[FAIL] {label}: 前端有、后端没有 -> {', '.join(missing_py)}")
    return False


def main() -> int:
    for path in (SESSION, EVENTS_TS, ACTIONS_TS):
        if not path.is_file():
            print(f"[FAIL] 缺文件 {path}")
            return 1
    sources = [SESSION, *sorted(ACTIONS_DIR.glob("*.py"))]
    text = "".join(path.read_text("utf-8-sig") for path in sources)
    table = (ACTIONS_DIR / "__init__.py").read_text("utf-8-sig")
    py_actions = python_names(text, "action") | table_names(table)
    ok = report("events", python_names(text, "event"), ts_names(EVENTS_TS, "event"))
    ok &= report("actions", py_actions, ts_names(ACTIONS_TS, "action"))

    sys.path.insert(0, str(WEB / "backend"))
    from slay_web import protocol  # noqa: E402
    ok &= report("protocol.py events", python_names(text, "event"), set(protocol.EVENTS))
    ok &= report("protocol.py actions", py_actions, set(protocol.ACTIONS))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
