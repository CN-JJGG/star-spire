"""行数门禁（告警不拦路）：单份源码超过上限就打印，永远 exit 0。

沿用启动器 scripts/check-file-size.py 的约定：只报，不卡。
"""
from __future__ import annotations

import sys
from pathlib import Path

SKIP = {"node_modules", "dist", ".git", "__pycache__", "target"}
EXTS = {".py": 800, ".ts": 800, ".tsx": 800, ".css": 900, ".json": 1200}
DEFAULT = 800


def main() -> int:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    root = Path(__file__).resolve().parents[1]
    rows = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix not in EXTS:
            continue
        if SKIP & set(path.parts):
            continue
        try:
            count = sum(1 for _ in path.open("rb"))
        except OSError:
            continue
        cap = limit or EXTS[path.suffix] or DEFAULT
        if count > cap:
            rows.append((count, path.relative_to(root).as_posix()))
    for count, rel in sorted(rows, reverse=True):
        print(f"{count:6d}  {rel}")
    print(f"\n{len(rows)} 个文件超过上限（告警，不拦路）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
