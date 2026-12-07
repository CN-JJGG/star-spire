"""后端回归测试：按模块分片、多进程并行。

用法（web/ 下）：
    Runtime/Python/python.exe -X utf8 scripts/test.py        # 默认 min(8, cpu) 个进程
    Runtime/Python/python.exe -X utf8 scripts/test.py -j 1   # 串行（每个模块一个进程）
    Runtime/Python/python.exe -X utf8 scripts/test.py -j 8

跑的是 tests/test_*.py（与 `python -m unittest discover -s tests` 同一集合，按模块切分）。
返回码与 unittest 一致：全绿 0，有失败/错误 1。
引擎（Runtime/Archipelago/Utils.py）不在时，导入不起来或因为缺模块而报错的模块记
SKIP(no engine) —— CI 没有引擎；本地有引擎时必须全跑。
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import multiprocessing
import os
import sys
import time
import traceback
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
TESTS = WEB / "tests"
ENGINE = WEB.parent / "Runtime" / "Archipelago" / "Utils.py"
for _path in (TESTS, WEB / "backend"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))


def modules() -> list[str]:
    return sorted(path.stem for path in TESTS.glob("test_*.py"))


def run_module(name: str) -> dict:
    """一个模块一个进程：导入 + 跑完，结果交回父进程汇总。"""
    buffer = io.StringIO()
    started = time.perf_counter()
    try:
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            module = importlib.import_module(name)
    except ImportError:
        return {"name": name, "status": "import-error", "seconds": time.perf_counter() - started,
                "tests": 0, "detail": traceback.format_exc()}
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        result = unittest.TextTestRunner(stream=buffer, verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromModule(module))
    bad = result.failures + result.errors
    return {"name": name, "status": "ok" if not bad else "fail",
            "seconds": time.perf_counter() - started, "tests": result.testsRun,
            "detail": "\n".join(text for _, text in bad)}


def verdict(result: dict, engine: bool) -> str:
    """OK / FAIL；引擎缺失时把「缺模块」的失败算跳过（CI 没有引擎，本地有就一个都不许跳）。"""
    if result["status"] == "ok":
        return "OK"
    if not engine and (result["status"] == "import-error"
                       or "ModuleNotFoundError" in result["detail"]):
        return "SKIP"
    return "FAIL"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="按模块分片跑后端回归测试")
    parser.add_argument("-j", "--jobs", type=int, default=min(8, os.cpu_count() or 1),
                        help="并行进程数（默认 min(8, cpu)）")
    args = parser.parse_args(argv)
    names = modules()
    jobs = max(1, min(args.jobs, len(names)))
    engine = ENGINE.is_file()
    if not engine:
        print(f"引擎缺失（{ENGINE} 不存在）：跳过依赖它的模块。")
    started = time.perf_counter()
    with multiprocessing.Pool(jobs, maxtasksperchild=1) as pool:
        results = list(pool.imap_unordered(run_module, names, chunksize=1))
    total = time.perf_counter() - started

    results.sort(key=lambda row: row["name"])
    marks = {row["name"]: verdict(row, engine) for row in results}
    for row in results:
        print(f"{marks[row['name']]:<4} {row['seconds']:7.2f}s {row['tests']:>4} tests  {row['name']}")
    for row in results:
        if marks[row["name"]] == "FAIL":
            print(f"\n--- {row['name']} ---\n{row['detail']}")
    skipped = [row["name"] for row in results if marks[row["name"]] == "SKIP"]
    print(f"SKIP(no engine): {len(skipped)}" + (f"（{', '.join(skipped)}）" if skipped else ""))
    failed = [row["name"] for row in results if marks[row["name"]] == "FAIL"]
    print(f"合计：{len(results)} 个模块 / {sum(row['tests'] for row in results)} 条测试 / "
          f"{total:.2f}s（-j {jobs}）")
    if failed:
        print(f"FAIL {len(failed)} 个模块：{', '.join(failed)}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
