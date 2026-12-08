#!/usr/bin/env python3
"""门禁：任何一份原始代码超过 800 行就告警（告警不拦路，永远 exit 0）。

移植自启动器仓库 scripts/check-file-size.py（同一套判据、同一种 GitHub 注解），
只是把线从 500 抬到 800 —— 这个仓库的分屏文件天生比启动器大
（Facility.cs 33KB / PrimalChamber.xaml.cs 46KB 是上游就这样的）。

用法：
    python scripts/check-file-size.py            # 默认 800
    python scripts/check-file-size.py 300        # 换个线看看离得远不远
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

EXTENSIONS = {".rs", ".ts", ".tsx", ".js", ".jsx", ".py", ".ps1", ".mjs", ".css", ".cs", ".xaml"}
# runtime/ 是随仓库提供的完整安装（含 site-packages 上千个第三方文件），不参与本仓的行数门禁
SKIP_DIRS = {".git", "node_modules", "dist", "bin", "obj", "__pycache__", ".venv", "public", "runtime", "vendor"}
DEFAULT_LIMIT = 800


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def tracked_files() -> list[Path]:
    try:
        listed = subprocess.run(
            ["git", "ls-files", "-z"], cwd=repo_root(), check=True, capture_output=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return [p for p in repo_root().rglob("*") if p.is_file()]
    return [repo_root() / name for name in listed.decode().split("\0") if name]


def main() -> int:
    # Windows 控制台默认 GBK：强制 UTF-8，中文提示才不会变成乱码
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LIMIT
    root = repo_root()
    offenders: list[tuple[int, Path]] = []
    for path in tracked_files():
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue
        relative = path.relative_to(root)
        if any(part in SKIP_DIRS for part in relative.parts[:-1]):
            continue
        try:
            lines = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            continue
        if lines > limit:
            offenders.append((lines, relative))
    offenders.sort(reverse=True)
    if not offenders:
        print(f"文件行数门禁：没有超过 {limit} 行的原始代码，干净。")
        return 0
    print(f"文件行数门禁：{len(offenders)} 份原始代码超过 {limit} 行 —— 高耦合风险，值得拆。")
    print("（行数只是信号：拆之前先想清楚它到底在干几件事）")
    print()
    for lines, relative in offenders:
        print(f"::warning file={relative.as_posix()}::这个文件 {lines} 行，超过 {limit} 行")
    print()
    for lines, relative in offenders:
        print(f"  {lines:>5}  {relative.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
