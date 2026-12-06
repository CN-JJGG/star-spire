"""后端冒烟：fixture 模式下，WS 客户端能拿到 ready+route，发 action 能回 shop。

CI 直接跑这个文件；它不依赖前端构建，也不启动 SC2。
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

try:
    import websockets  # noqa: E402
    from aiohttp import web  # noqa: E402
except ModuleNotFoundError:
    # 系统的 python 可能没有 aiohttp/websockets；便携运行时里一定有，换过去重跑。
    runtime = Path(__file__).resolve().parents[2] / "Runtime" / "Python" / "python.exe"
    if runtime.is_file() and Path(sys.executable).resolve() != runtime.resolve():
        os.execv(str(runtime), [str(runtime), "-X", "utf8", *sys.argv])
    raise

from slay_web import fixtures, server  # noqa: E402
from slay_web.hub import Hub  # noqa: E402


async def frame(ws, timeout: float = 3.0) -> dict:
    return json.loads(await asyncio.wait_for(ws.recv(), timeout))


async def main() -> int:
    hub = Hub()
    queue: asyncio.Queue[dict] = asyncio.Queue()
    runner = web.AppRunner(server.build_app(hub, queue))
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    hub.port = port
    pump = asyncio.create_task(fixtures.run(hub, queue))

    failures = 0
    async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
        seen = []
        for _ in range(2):
            seen.append(await frame(ws))
        names = [f["event"] for f in seen]
        if names != ["ready", "route"]:
            print(f"[FAIL] 首帧序列 {names}")
            failures += 1
        route = seen[1]
        if len(route.get("chart", [])) < 5:
            print("[FAIL] route.chart 节点过少")
            failures += 1
        await ws.send(json.dumps({"action": "shop"}))
        while True:
            m = await frame(ws)
            if m.get("event") == "shop":
                if not m.get("rows"):
                    print("[FAIL] shop.rows 为空")
                    failures += 1
                break
        await ws.send(json.dumps({"action": "launch", "mission": 2}))
        while True:
            m = await frame(ws)
            if m.get("event") == "briefing":
                break
        print(f"[ok] WS 序列 ready→route→shop→briefing，军费={route.get('credits')}，节点={len(route['chart'])}")

    pump.cancel()
    await runner.cleanup()
    if failures:
        print(f"{failures} 项失败")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
