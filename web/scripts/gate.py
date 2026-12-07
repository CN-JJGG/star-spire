"""门禁总控：一条命令按顺序跑完全部门禁，逐项报 OK/FAIL 与耗时。

用法（任意目录）：
    python web/scripts/gate.py                        # 全跑
    python web/scripts/gate.py --only check-protocol,acceptance
    python web/scripts/gate.py --skip e2e,baseline    # 跳过慢的（e2e 要真浏览器）

顺序：typecheck → build → check-protocol → check-fixtures → check-docs → acceptance →
check-pages → test → e2e → state_matrix → baseline --check。
末行 GATE_OK n/m（有失败则 GATE_FAILED n/m），退出码 0/1。
每项查什么、失败怎么修见 web/docs/gate.md。只用标准库。
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

sys.dont_write_bytecode = True
for _stream in (sys.stdout, sys.stderr):
    try:  # 行缓冲：管道里也不能让「门禁 · N 项」落到子脚本输出后面
        _stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except AttributeError:
        pass

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
SCRIPTS = WEB / "scripts"
FRONTEND = WEB / "frontend"
TESTS = WEB / "tests"
ENGINE = ROOT / "Runtime" / "Archipelago" / "Utils.py"
# 本地惯例：test / e2e 用仓库自带运行时（aiohttp / websockets 装在那份里）；干净 checkout 没有就退回。
RUNTIME_PY = ROOT / "Runtime" / "Python" / "python.exe"
PYTHON = str(RUNTIME_PY) if RUNTIME_PY.is_file() else sys.executable
TIMEOUT = 1800


def py(*args: str | Path) -> list[str]:
    return [PYTHON, "-X", "utf8", *(str(arg) for arg in args)]


def pnpm(*args: str) -> list[str]:
    """pnpm 在 Windows 上是 .cmd，CreateProcess 直接起得来；找不到就返回空表当 FAIL。"""
    exe = shutil.which("pnpm")
    return [exe, *args] if exe else []


class Gate(NamedTuple):
    name: str
    argv: list[str]
    cwd: Path = ROOT
    needs: Path | None = None   # 缺这个文件就 SKIP（干净 checkout 跑不了）


GATES = (
    Gate("typecheck", pnpm("typecheck"), cwd=FRONTEND),
    Gate("build", pnpm("build"), cwd=FRONTEND),
    Gate("check-protocol", py(SCRIPTS / "check-protocol.py")),
    Gate("check-fixtures", py(SCRIPTS / "check-fixtures.py")),
    # check-docs 用 unittest.discover 数用例，没有引擎就 import 不起来（与 CI 同条件）。
    Gate("check-docs", py(SCRIPTS / "check-docs.py"), needs=ENGINE),
    Gate("acceptance", py(SCRIPTS / "acceptance.py")),
    Gate("check-pages", py(SCRIPTS / "check-pages.py")),
    Gate("test", py(SCRIPTS / "test.py", "-j", "4")),
    Gate("e2e", py(SCRIPTS / "e2e.py")),
    # 探针在 tests/，自己起后端与浏览器；--budget 要留在 TIMEOUT 之内，否则探针还没打印结论就被收掉。
    Gate("state_matrix", py(TESTS / "state_matrix_probe.py", "--budget", "1700"),
         needs=TESTS / "state_matrix_probe.py"),
    Gate("baseline", py(SCRIPTS / "baseline.py", "--check")),
)


def split(text: str) -> list[str]:
    return [name for name in re.split(r"[,\s]+", text) if name]


def run(gate: Gate) -> str:
    started = time.perf_counter()
    try:
        code = subprocess.run(gate.argv, cwd=gate.cwd, timeout=TIMEOUT).returncode
    except subprocess.TimeoutExpired:
        print(f"[FAIL] {gate.name}  —— 超过 {TIMEOUT}s")
        return "FAIL"
    seconds = time.perf_counter() - started
    print(f"[{'OK' if code == 0 else 'FAIL'}] {gate.name}  {seconds:.1f}s"
          + ("" if code == 0 else f"（exit {code}）"))
    return "OK" if code == 0 else "FAIL"


def main() -> int:
    parser = argparse.ArgumentParser(description="按顺序跑全部门禁并汇总")
    parser.add_argument("--only", default="", help="只跑这些（逗号分隔）")
    parser.add_argument("--skip", default="", help="跳过这些（逗号分隔）")
    args = parser.parse_args()

    known = [gate.name for gate in GATES]
    only, skip = split(args.only), split(args.skip)
    unknown = sorted((set(only) | set(skip)) - set(known))
    if unknown:
        print(f"不认识的门禁：{', '.join(unknown)}\n可选：{', '.join(known)}")
        return 2
    chosen = [gate for gate in GATES
              if (not only or gate.name in only) and gate.name not in skip]
    if not chosen:
        print("没有要跑的门禁：--only / --skip 把清单清空了。")
        return 2

    print(f"门禁 · {WEB} · {len(chosen)} 项")
    marks: list[tuple[str, str]] = []
    for gate in chosen:
        if gate.needs is not None and not gate.needs.is_file():
            print(f"[SKIP] {gate.name}  —— 缺 {gate.needs.relative_to(ROOT)}")
            marks.append((gate.name, "SKIP"))
        elif not gate.argv:
            print(f"[FAIL] {gate.name}  —— 找不到 pnpm（先装 pnpm，或 --skip 跳过）")
            marks.append((gate.name, "FAIL"))
        else:
            marks.append((gate.name, run(gate)))

    ran = [name for name, mark in marks if mark != "SKIP"]
    ok = [name for name, mark in marks if mark == "OK"]
    failed = [name for name, mark in marks if mark == "FAIL"]
    skipped = [name for name, mark in marks if mark == "SKIP"]
    if skipped:
        print(f"跳过 {len(skipped)} 项：{', '.join(skipped)}")
    if failed:
        print(f"失败 {len(failed)} 项：{', '.join(failed)}")
    print(f"GATE_{'OK' if not failed else 'FAILED'} {len(ok)}/{len(ran)}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
