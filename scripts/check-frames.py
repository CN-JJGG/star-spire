
"""逐行校验 docs/frames/*.jsonl：合法 JSON、含 event 键、事件名在 frames.ts 的帧清单里、帧带 sources。"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRAMES = ROOT / "docs" / "frames"
NEEDS_READY = {"ready", "route", "message", "notice", "console", "save_prompt", "launch", "error"}


def contract_events():
    # Current contract document only records decisions. Read the actual union.
    text = (ROOT / "apps/web/src/protocol/frames.ts").read_text(encoding="utf-8")
    names = set()
    for decl in re.findall(r"\bevent\s*:\s*([^;]+);", text):
        names.update(re.findall(r'"([a-z_]+)"', decl))
    if not names:
        raise SystemExit("无法读取 frames.ts 的事件名")
    return names


def main():
    allowed = contract_events()
    failures = []
    rows = 0
    for path in sorted(FRAMES.glob("*.jsonl")):
        frames = []
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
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
            if frame["event"] not in allowed:
                failures.append(where + f" 事件 {frame['event']!r} 不在 frames.ts")
            if not isinstance(frame.get("sources"), list) or not frame["sources"]:
                failures.append(where + " 缺 sources（来源行号）")
            frames.append(frame)
            rows += 1
        if not frames:
            failures.append(path.name + ": 没有帧")
        elif frames[0]["event"] != "ready":
            failures.append(path.name + ": 第 1 行不是 ready 帧")
        print(f"{path.name:<22}{len(frames):>2} 帧  " + " ".join(f["event"] for f in frames))
    print()
    if failures:
        print(f"FAIL {len(failures)} 处：")
        for item in failures:
            print("  " + item)
        return 1
    print(f"OK {rows} 帧全部通过（合法 JSON / 含 event / 事件名在 frames.ts / 第 1 行 ready / 带 sources）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
