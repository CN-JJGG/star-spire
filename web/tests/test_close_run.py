"""L2/L3：Runner 的软关闭 —— 真子进程走 stdin EOF 自己退出，不 kill；关完停 idle，能再换代。

真 session.py 需要连本地 Archipelago（docs/testing.md 的 L3 讲怎么造），这里只把「会话脚本」
换成一段读 stdin、EOF 即退出的 Python：Runner、Hub、subprocess、stdin 管道全是真的，
被替换的只有「会话进程里跑什么」。
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
from slay_web import session_proc
from slay_web.hub import Hub

# 迷你会话：起手一帧 route（带 run 目录，用来分辨是哪一代），随后逐行回 echo；读到 quit 或 EOF 就退出。
CHILD = (
    "import json, sys\n"
    "print(json.dumps({'event': 'route', 'run': sys.argv[1]}), flush=True)\n"
    "for line in sys.stdin:\n"
    "    action = json.loads(line).get('action')\n"
    "    if action == 'quit':\n"
    "        break\n"
    "    if action == 'crash':\n"
    "        sys.exit(3)\n"
    "    print(json.dumps({'event': 'echo', 'action': action}), flush=True)\n"
)


class Collector:
    """Hub.broadcast 只认 ws.send_str：记下每一帧，代替真浏览器。"""

    def __init__(self) -> None:
        self.frames: list[dict] = []

    async def send_str(self, payload: str) -> None:
        self.frames.append(json.loads(payload))


class SoftCloseTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.hub = Hub()
        self.client = Collector()
        self.hub.clients.add(self.client)
        self.queue: asyncio.Queue = asyncio.Queue()
        patch = mock.patch.object(
            session_proc,
            "command",
            lambda run_dir, checkpoint=None: [sys.executable, "-X", "utf8", "-c", CHILD, str(run_dir)],
        )
        patch.start()
        self.addCleanup(patch.stop)
        self.runner = session_proc.Runner(self.hub, self.queue, shutdown_timeout=10)
        self.serve = asyncio.create_task(self.runner.serve())

        async def teardown() -> None:
            self.serve.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.serve

        self.addAsyncCleanup(teardown)

    async def wait_frame(self, event: str, run: str | None = None, timeout: float = 10.0) -> dict:
        end = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < end:
            for frame in list(self.client.frames):
                if frame.get("event") == event and (run is None or frame.get("run") == run):
                    return frame
            await asyncio.sleep(0.02)
        raise AssertionError(f"等不到 {event} 帧（run={run}）：{self.client.frames}")

    async def wait_idle(self, timeout: float = 5.0) -> None:
        end = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < end:
            if self.runner.proc is None:
                return
            await asyncio.sleep(0.02)
        raise AssertionError("Runner 没有回到 idle（proc 还挂着）")

    def errors(self) -> list[dict]:
        return [frame for frame in self.client.frames if frame.get("event") == "error"]

    async def test_stop_closes_stdin_and_leaves_the_runner_idle(self) -> None:
        await self.runner.switch(Path("run-a"))
        await self.wait_frame("route", "run-a")

        self.assertTrue(await self.runner.stop(), "运行中的会话必须能被软关闭")
        await self.wait_idle()
        self.assertEqual(self.errors(), [], f"用户主动关闭不该报「会话已结束」：{self.errors()}")
        self.assertEqual(self.client.frames[-1].get("event"), "route", "关闭只该留下会话自己发的帧")
        self.assertFalse(await self.runner.stop(), "没有会话时 stop() 必须回 False（server 据此回 notice）")

    async def test_stop_then_switch_starts_a_new_session(self) -> None:
        await self.runner.switch(Path("run-a"))
        await self.wait_frame("route", "run-a")
        self.assertTrue(await self.runner.stop())
        await self.wait_idle()

        await self.runner.switch(Path("run-b"))
        await self.wait_frame("route", "run-b")
        self.assertEqual([frame.get("run") for frame in self.client.frames if frame.get("event") == "route"],
                         ["run-a", "run-b"], "关闭后换代必须起的是第二个会话")
        self.assertEqual(self.errors(), [])

    async def test_a_session_that_ends_by_itself_reports_a_notice(self) -> None:
        """正常退出（退出码 0）回 notice，不再打成错误页（sm-frontend 的 E2）。"""
        await self.runner.switch(Path("run-c"))
        await self.wait_frame("route", "run-c")
        await self.queue.put({"action": "quit"})       # 让会话自己退出（close 动作走这条路）
        frame = await self.wait_frame("notice")
        self.assertIn("旅程已结束", frame["message"])
        self.assertEqual(self.errors(), [], "退出码 0 不该发 error")
        await self.wait_idle()

    async def test_a_crashed_session_is_reported_as_an_error(self) -> None:
        """反证：非零退出仍要报错，上面那条不是空断言。"""
        await self.runner.switch(Path("run-d"))
        await self.wait_frame("route", "run-d")
        await self.queue.put({"action": "crash"})
        frame = await self.wait_frame("error")
        self.assertIn("会话异常结束", frame["message"])
        self.assertIn("3", frame["message"])
        await self.wait_idle()
