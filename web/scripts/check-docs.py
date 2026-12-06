"""文档数字门禁：docs/*.md 里的计数陈述必须与代码真源一致。

真源：protocol.py 的 EVENTS / ACTIONS、actions/__init__.py 的 dispatch 表、
web/tests/ 的用例数（unittest.discover 只数不跑）、frontend/src/protocol/*.ts。
只读；--fix 只改写匹配到的数字，不动句式。HANDOFF.md 是交接快照，整份跳过。
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from typing import NamedTuple

sys.dont_write_bytecode = True
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
DOCS = WEB / "docs"
BACKEND = WEB / "backend" / "slay_web"
TESTS = WEB / "tests"
RUNTIME_PY = ROOT / "Runtime" / "Python" / "python.exe"
# 2026-12-05 的交接快照，数字是当时的；文件里也有一行 skip 标记。
SKIP_DOCS = {"HANDOFF.md"}
SKIP_MARKER = "机器校验跳过本文件"
REEXEC_ENV = "CHECK_DOCS_REEXEC"

# 只认「数字 + 量词」的陈述。0 个 action 是行为断言（e2e 的「F10 全程 0 个 action」），不是计数。
PATTERNS = (
    (re.compile(r"(?<![\d.])(\d+)\s*个\s*action\b(?!\s*闭包)"), ("actions",)),
    (re.compile(r"(?<![\d.])(\d+)\s*项\s*action\b(?!\s*闭包)"), ("actions",)),
    (re.compile(r"(?<![\d.])(\d+)\s*个\s*event\b"), ("events",)),
    (re.compile(r"(?<![\d.])(\d+)\s*(?:项|个)\s*事件"), ("events",)),
    (re.compile(r"事件[^\n，,]*[，,]\s*(\d+)\s*个"), ("events",)),
    (re.compile(r"动作[^\n，,]*[，,]\s*(\d+)\s*个"), ("actions",)),
    (re.compile(r"dispatch\s*表[^\n]*?(?<![\d.])(\d+)\s*项"), ("dispatch",)),
    (re.compile(r"(?<![\d.])(\d+)\s*项\s*dispatch\s*表"), ("dispatch",)),
    (re.compile(r"(?<![\d.])(\d+)\s*项动作[^\n]*dispatch"), ("dispatch",)),
    (re.compile(r"(?<![\d.])(\d+)\s*条\s*(?:测试|用例)"), ("tests",)),
    (re.compile(r"(?<![\d.])(\d+)\s*条\s*处理器分支"), ("l2",)),
    (re.compile(r"(?<![\d.])(\d+)\s*events?\s*/\s*(\d+)\s*actions?"), ("events", "actions")),
)
LABELS = {"events": "events", "actions": "actions", "dispatch": "dispatch", "tests": "tests", "l2": "L2"}


class Claim(NamedTuple):
    path: Path
    line: int
    start: int
    end: int
    metric: str
    value: int


def read_doc(path: Path) -> str:
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def write_doc(path: Path, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def protocol_counts() -> tuple[int, int]:
    spec = importlib.util.spec_from_file_location("_check_docs_protocol", BACKEND / "protocol.py")
    if spec is None or spec.loader is None:
        raise SystemExit(f"[ERROR] 读不到 {BACKEND / 'protocol.py'}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return len(module.EVENTS), len(module.ACTIONS)


def dispatch_count() -> int:
    tree = ast.parse((BACKEND / "actions" / "__init__.py").read_text("utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "_HANDLERS" for target in node.targets
        ):
            if isinstance(node.value, ast.Dict):
                return len(node.value.keys)
    raise SystemExit("[ERROR] actions/__init__.py 里找不到 _HANDLERS 表")


def ts_counts() -> tuple[int, int]:
    events_text = (WEB / "frontend" / "src" / "protocol" / "events.ts").read_text("utf-8")
    block = re.search(r"export const EVENTS\s*=\s*\[(.*?)\]\s*as const", events_text, re.S)
    if block is None:
        raise SystemExit("[ERROR] events.ts 里找不到 export const EVENTS")
    events = len(re.findall(r'"[a-z_]+"', block.group(1)))
    actions_text = (WEB / "frontend" / "src" / "protocol" / "actions.ts").read_text("utf-8")
    names = set()
    for chunk in re.findall(r"action:\s*([^}]+)", actions_text):
        names.update(re.findall(r'"([a-z_]+)"', chunk))
    return events, len(names)


def _walk(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _walk(test)
        else:
            yield test


def test_counts() -> tuple[int, int]:
    suite = unittest.TestLoader().discover(str(TESTS))
    failed = [test for test in _walk(suite) if type(test).__name__ == "_FailedTest"]
    if failed:
        if (
            RUNTIME_PY.is_file()
            and not os.environ.get(REEXEC_ENV)
            and Path(sys.executable).resolve() != RUNTIME_PY.resolve()
        ):
            print("[info] 当前解释器缺测试依赖，改用 Runtime/Python 统计", file=sys.stderr)
            env = dict(os.environ, **{REEXEC_ENV: "1"})
            result = subprocess.run([str(RUNTIME_PY), str(Path(__file__).resolve()), *sys.argv[1:]], env=env)
            raise SystemExit(result.returncode)
        names = ", ".join(test.id() for test in failed)
        print(f"[ERROR] 测试发现不完整（{names}）；先装 aiohttp，或用 Runtime/Python/python.exe", file=sys.stderr)
        raise SystemExit(2)
    total = suite.countTestCases()
    l2 = sum(1 for test in _walk(suite) if test.id().startswith("test_actions_l2."))
    return total, l2


def collect_claims() -> list[Claim]:
    claims: list[Claim] = []
    for path in sorted(DOCS.glob("*.md")):
        if path.name in SKIP_DOCS:
            continue
        text = read_doc(path)
        if SKIP_MARKER in text[:4000]:
            continue
        in_fence = False
        for line_no, line in enumerate(text.splitlines(keepends=True), 1):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for pattern, metrics in PATTERNS:
                for match in pattern.finditer(line):
                    for index, metric in enumerate(metrics, 1):
                        raw = match.group(index)
                        if raw is None:
                            continue
                        value = int(raw)
                        if metric == "actions" and value == 0:
                            continue
                        start, end = match.span(index)
                        claims.append(Claim(path, line_no, start, end, metric, value))
    unique = {(c.path, c.line, c.start, c.end, c.metric): c for c in claims}
    return sorted(unique.values(), key=lambda c: (c.path.name, c.line, c.start))


def apply_fixes(stale: list[Claim], facts: dict[str, int]) -> None:
    by_file: dict[Path, list[Claim]] = {}
    for claim in stale:
        by_file.setdefault(claim.path, []).append(claim)
    for path, items in by_file.items():
        lines = read_doc(path).splitlines(keepends=True)
        for claim in sorted(items, key=lambda c: (c.line, c.start), reverse=True):
            line = lines[claim.line - 1]
            lines[claim.line - 1] = line[: claim.start] + str(facts[claim.metric]) + line[claim.end :]
        write_doc(path, "".join(lines))
        for claim in sorted(items, key=lambda c: (c.line, c.start)):
            print(f"[FIX] {path.name}:{claim.line} {LABELS[claim.metric]} {claim.value} -> {facts[claim.metric]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="文档数字门禁：docs/*.md 里的计数与代码真源比对")
    parser.add_argument("--fix", action="store_true", help="把匹配到的旧数字原位改成真源数字")
    args = parser.parse_args(argv)

    n_events, n_actions = protocol_counts()
    n_dispatch = dispatch_count()
    n_tests, n_l2 = test_counts()
    ts_events, ts_actions = ts_counts()
    facts = {"events": n_events, "actions": n_actions, "dispatch": n_dispatch, "tests": n_tests, "l2": n_l2}

    print(f"文档数字校验 · {WEB}")
    print(f"真源：events={n_events} actions={n_actions} dispatch={n_dispatch} tests={n_tests} L2={n_l2}")
    print(f"前端契约：events={ts_events} actions={ts_actions}")
    if (ts_events, ts_actions) != (n_events, n_actions):
        print("[ERROR] frontend/src/protocol/*.ts 与 protocol.py 不一致；先跑 check-protocol.py")
        return 2

    claims = collect_claims()
    stale = [claim for claim in claims if claim.value != facts[claim.metric]]
    if args.fix and stale:
        apply_fixes(stale, facts)
        claims = collect_claims()
        stale = [claim for claim in claims if claim.value != facts[claim.metric]]

    for claim in claims:
        expected = facts[claim.metric]
        if claim.value == expected:
            print(f"[OK] {claim.path.name}:{claim.line} {LABELS[claim.metric]} {expected}")
        else:
            print(
                f"[STALE] {claim.path.name}:{claim.line} {LABELS[claim.metric]} "
                f"期望 {expected} 实际 {claim.value}"
            )
    if stale:
        print(f"DOCS_STALE {len(stale)}")
        return 1
    print("DOCS_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
