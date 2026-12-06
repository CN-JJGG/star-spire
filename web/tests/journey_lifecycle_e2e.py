"""端到端证据（不是 unittest）：真后端 --idle → generate → 列表 → load_save → ready+route。

会话只连本地 MultiServer，不启动 SC2；route 帧能到就证明换代成功。
运行（项目根）：
  Runtime/Python/python.exe -X utf8 web/tests/journey_lifecycle_e2e.py

生成输出指到临时目录（SLAY_PORTABLE_ROOT=<temp> → runs_root=<temp>/Runs），
跑完连临时目录一起删；只留打印出来的证据。
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import websockets

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
PYTHON = ROOT / "Runtime" / "Python" / "python.exe"
BACKEND = WEB / "backend"

REQUEST = {
    "version": 1,
    "mode": "adventure",
    "preset": 2,
    "custom": None,
    "seed": "1",
    "races": ["terran", "zerg", "protoss"],
    "commander": "raynor",
    "choices": 4,
    "player": "E2E",
    "name": "E2E 旅程",
}


def start_backend(runs_root: Path) -> subprocess.Popen:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(BACKEND)
    env["SLAY_PORTABLE_ROOT"] = str(runs_root)
    env["SKIP_REQUIREMENTS_UPDATE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    code = ("import sys; sys.path.insert(0, sys.argv[1]); "
            "from slay_web import server; sys.exit(server.main(sys.argv[2:]))")
    proc = subprocess.Popen(
        [str(PYTHON), "-X", "utf8", "-c", code, str(BACKEND), "--port", "0", "--idle"],
        cwd=str(WEB), env=env, stdout=subprocess.PIPE, stderr=None, text=True,
        encoding="utf-8", errors="replace", bufsize=1,
    )
    lines: list[str] = []

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.append(line.rstrip("\n"))

    threading.Thread(target=pump, daemon=True).start()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        for line in lines:
            if line.startswith("SLAY_WEB_READY "):
                return proc, int(json.loads(line[len("SLAY_WEB_READY "):])["port"])
        if proc.poll() is not None:
            raise RuntimeError(f"后端提前退出（{proc.returncode}）：{lines[-5:]}")
        time.sleep(0.1)
    raise RuntimeError(f"30s 内没有 SLAY_WEB_READY：{lines[-5:]}")


def get_json(url: str):
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def stop_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()


async def wait_event(ws, wanted: str, timeout: float, seen: list | None = None):
    deadline = time.monotonic() + timeout
    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=max(1, deadline - time.monotonic()))
        frame = json.loads(raw)
        if seen is not None:
            seen.append(frame)
        event = frame.get("event")
        if event == wanted:
            return frame
        if event == "error":
            raise RuntimeError(f"会话报错：{frame.get('message')}")


def summary(frame: dict) -> str:
    return (f"event={frame.get('event')} missions={len(frame.get('missions') or [])} "
            f"chart={len(frame.get('chart') or [])} credits={frame.get('credits')} "
            f"mode={frame.get('mode')!r}")


async def run_checks(port: int, runs_root: Path) -> None:
    async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
        ready = json.loads(await asyncio.wait_for(ws.recv(), 10))
        print("E2E READY", json.dumps(ready), flush=True)

        await ws.send(json.dumps({"action": "generate", "request": REQUEST}))
        notices: list[dict] = []
        route1 = await wait_event(ws, "route", 180, notices)
        print("E2E GENERATE NOTICES", [n.get("message") for n in notices if n.get("event") == "notice"], flush=True)
        print("E2E ROUTE#1", summary(route1), flush=True)

        runs = get_json(f"http://127.0.0.1:{port}/journeys")["runs"]
        print("E2E LIST", json.dumps(runs, ensure_ascii=False), flush=True)
        assert runs, "generate 之后 /journeys 还是空的"
        row = runs[0]
        run_dir = runs_root / "Runs" / row["name"]
        files = sorted(path.name for path in run_dir.iterdir())
        print("E2E RUN", run_dir, flush=True)
        print("E2E FILES", files, flush=True)
        assert {"run.json", "seed.zip", "manifest.json", "player.yaml"} <= set(files)

        await ws.send(json.dumps({"action": "load_save", "name": row["name"]}))
        notices = []
        route2 = await wait_event(ws, "route", 180, notices)
        print("E2E LOAD NOTICES", [n.get("message") for n in notices if n.get("event") == "notice"], flush=True)
        print("E2E ROUTE#2", summary(route2), flush=True)
        assert route1 is not route2 and route2.get("event") == "route"

        await ws.send(json.dumps({"action": "generate", "request": REQUEST}))
        duplicate = await wait_event(ws, "notice", 90)
        print("E2E DUPLICATE", duplicate.get("message"), flush=True)
        assert "同名" in str(duplicate.get("message")), "重名必须被拒绝"
        runs_after = get_json(f"http://127.0.0.1:{port}/journeys")["runs"]
        assert len(runs_after) == len(runs), "重名拒绝不能多出 run 目录"
        print("E2E OK", flush=True)


def main() -> int:
    runs_root = Path(tempfile.mkdtemp(prefix="slay-lifecycle-e2e-"))
    proc = None
    try:
        proc, port = start_backend(runs_root)
        print(f"E2E BACKEND pid={proc.pid} port={port} runs_root={runs_root}", flush=True)
        asyncio.run(run_checks(port, runs_root))
        return 0
    finally:
        if proc is not None:
            stop_tree(proc)
        shutil.rmtree(runs_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
