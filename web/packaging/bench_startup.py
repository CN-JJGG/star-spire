"""测冷启动：解释器起、四个包 import、后端就绪（fixtures）各要多久。方案表里的数字由它产出。

  python -X utf8 web/packaging/bench_startup.py --python web/_build/release/Runtime/Python/python.exe
  python -X utf8 web/packaging/bench_startup.py --python Runtime/Python/python.exe   # 对比瘦身前
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
READY = "SLAY_WEB_READY "
IMPORTS = "import aiohttp, websockets, orjson, yaml"


def median(values: list[float]) -> float:
    return sorted(values)[len(values) // 2]


def _run(python: Path, args: list[str]) -> float:
    start = time.perf_counter()
    subprocess.run([str(python), "-B", "-X", "utf8", "-s", *args], capture_output=True, check=True,
                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return (time.perf_counter() - start) * 1000


def _stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        else:
            proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def backend_ready(python: Path, runs: int) -> tuple[float, int]:
    dev = ROOT / "web" / "scripts" / "dev.py"
    env = dict(os.environ, PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONIOENCODING="utf-8")
    env.pop("PYTHONPATH", None)
    times, port = [], 0
    for _ in range(runs):
        start = time.perf_counter()
        proc = subprocess.Popen([str(python), "-X", "utf8", "-s", str(dev), "--fixtures", "--port", "0"],
                                cwd=str(ROOT / "web"), env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                errors="replace")
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if line.startswith(READY):
                    times.append((time.perf_counter() - start) * 1000)
                    port = int(json.loads(line[len(READY):])["port"])
                    break
        finally:
            _stop(proc)
    if not times:
        raise SystemExit("后端没吐出 SLAY_WEB_READY")
    return median(times), port


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="冷启动测量")
    parser.add_argument("--python", type=Path, required=True, help="要测的 python.exe")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args(argv)
    if not args.python.is_file():
        raise SystemExit(f"没有这个解释器：{args.python}")
    interp = median([_run(args.python, ["-c", "pass"]) for _ in range(args.runs)])
    imports = median([_run(args.python, ["-c", IMPORTS]) for _ in range(args.runs)])
    ready, port = backend_ready(args.python, args.runs)
    print(f"COLD_START {args.python}  ({args.runs} runs, median)")
    print(f"  interpreter    {interp:7.0f} ms")
    print(f"  imports        {imports:7.0f} ms   ({IMPORTS})")
    print(f"  backend ready  {ready:7.0f} ms   (fixtures, port {port})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
