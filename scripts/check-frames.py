"""逐行校验 docs/frames/*.jsonl：合法 JSON、含 event 键、事件名在仓库内的帧清单里、帧带 sources。

帧清单只从仓库内取，不再读 docs/PORT-CONTRACT.md（那份契约已过期，§3 的帧段落已不存在）：

- `runtime/session.py` 的 `emit("…")` 与 `target_event` 三元表达式 —— 当前协议真源；
- `server/slay_web/session.py` 的两个传输层自造帧（ready / closed）；
- `apps/web/src/protocol/frames.ts` 里声明过的 `event:` 字面量 —— 前端认得的帧。

`sources` 里的 `基线源代码/…`、`_素材库/…` 是历史溯源标签（那两棵树不在本仓库），
只做统计并报告，不当作失败：帧本身的行为仍按基线实现，标签保留以便回溯。

退出码：0 = 全部通过；1 = 有对不上的地方（含帧清单来源缺失）。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRAMES = ROOT / "docs" / "frames"
SESSION = ROOT / "runtime" / "session.py"
TRANSPORT = ROOT / "server" / "slay_web" / "session.py"
PROTOCOL = ROOT / "apps" / "web" / "src" / "protocol" / "frames.ts"

# 传输层自己造的帧名，不是 session.py 的发射点（server/slay_web/session.py:138 等）
TRANSPORT_EVENTS = {"ready", "closed"}
# sources 里出现这些前缀的，是历史溯源（旧树不在仓库内）
HISTORICAL_PREFIXES = ("基线源代码/", "_素材库/")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def runtime_events() -> set[str]:
    """session.py 发过的帧名；target_event 这种变量名也要解出来。"""
    text = read(SESSION)
    names = set(re.findall(r'emit\(\s*"([a-z_]+)"', text))
    for a, b in re.findall(
        r'target_event\s*=\s*"([a-z_]+)"\s*if[^\n]*?else\s*"([a-z_]+)"', text
    ):
        names.update({a, b})
    return names


def protocol_events() -> set[str]:
    """protocol/frames.ts 声明过的 event 字面量（含 `event: "a" | "b"` 这种联合）。"""
    names: set[str] = set()
    for line in read(PROTOCOL).splitlines():
        if not re.search(r"\bevent\s*:", line):
            continue
        names.update(re.findall(r"""["']([a-z_]+)["']""", line))
    return names


def allowed_events() -> set[str]:
    missing = [p.relative_to(ROOT).as_posix() for p in (SESSION, TRANSPORT, PROTOCOL) if not p.is_file()]
    if missing:
        raise SystemExit("找不到帧清单来源：" + "、".join(missing))
    emitted, declared = runtime_events(), protocol_events()
    if not emitted or not declared:
        raise SystemExit("帧清单为空：请检查 runtime/session.py 与 protocol/frames.ts")
    return emitted | declared | TRANSPORT_EVENTS


def historical(sources: list) -> list[str]:
    return [s for s in sources if isinstance(s, str) and s.startswith(HISTORICAL_PREFIXES)]


def main():
    allowed = allowed_events()
    paths = sorted(FRAMES.glob("*.jsonl"))
    if not paths:
        raise SystemExit("找不到 docs/frames/*.jsonl 夹具")
    failures = []
    rows = 0
    historical_hits: list[str] = []
    for path in paths:
        frames = []
        for lineno, line in enumerate(read(path).splitlines(), 1):
            if not line.strip():
                continue
            try:
                frame = json.loads(line)
            except json.JSONDecodeError as exc:
                failures.append(f"{path.name}:{lineno} 不是合法 JSON：{exc}")
                continue
            where = f"{path.name}:{lineno}"
            if not isinstance(frame, dict) or "event" not in frame:
                failures.append(where + ' 缺 "event" 键')
                continue
            if not isinstance(frame["event"], str) or frame["event"] not in allowed:
                failures.append(where + f" 事件 {frame['event']!r} 不在仓库内的帧清单里")
                continue
            if not isinstance(frame.get("sources"), list) or not frame["sources"]:
                failures.append(where + " 缺 sources（来源行号）")
            else:
                historical_hits += historical(frame["sources"])
            frames.append(frame)
            rows += 1
        if not frames:
            failures.append(path.name + ": 没有帧")
        elif frames[0]["event"] != "ready":
            failures.append(path.name + ": 第 1 行不是 ready 帧")
        print(f"{path.name:<22}{len(frames):>2} 帧  " + " ".join(f["event"] for f in frames))
    print()
    if historical_hits:
        print(f"INFO {len(historical_hits)} 条 sources 指向仓库外的历史溯源标签"
              f"（基线源代码/、_素材库/），保留供回溯，不参与判定：")
        for label in sorted(set(historical_hits)):
            print("  " + label)
        print()
    if failures:
        print(f"FAIL {len(failures)} 处：")
        for item in failures:
            print("  " + item)
        return 1
    print(f"OK {rows} 帧全部通过（合法 JSON / 含 event / 事件名在仓库内帧清单 / 第 1 行 ready / 带 sources）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
