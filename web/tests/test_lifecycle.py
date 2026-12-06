"""L2：server 在转发给会话之前拦下 generate/load_save/close_run，并让 Runner 换代或回到 idle。"""
from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aiohttp.test_utils import TestClient, TestServer

import _support  # noqa: F401
from slay_web import server
from slay_web.actions import journey
from slay_web.hub import Hub


class FakeRunner:
    """桩：只记 server 调了哪几处（真 Runner 的软关闭见 test_close_run.py）。"""

    def __init__(self, running: bool = True):
        self.switched: list[Path] = []
        self.running = running
        self.stops = 0

    async def switch(self, run_dir, checkpoint=None):
        self.switched.append(Path(run_dir))

    async def stop(self):
        self.stops += 1
        if not self.running:
            return False
        self.running = False
        return True


class LifecycleWireTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.hub = Hub()
        self.queue: asyncio.Queue = asyncio.Queue()
        self.runner = FakeRunner()
        app = server.build_app(
            self.hub, self.queue, dist=Path(self.tmp.name) / "dist-missing", runner=self.runner
        )
        self.client = TestClient(TestServer(app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def _notice(self, ws):
        return json.loads(await asyncio.wait_for(ws.receive_str(), 5))

    async def test_load_save_switches_the_runner_and_skips_the_queue(self):
        target = Path("C:/tmp/run-x")
        with mock.patch.object(journey, "resolve", lambda payload: target):
            ws = await self.client.ws_connect("/ws")
            self.assertEqual((await self._notice(ws))["event"], "ready")
            await ws.send_json({"action": "load_save", "name": "run-x"})
            notice = await self._notice(ws)
            self.assertEqual(notice["event"], "notice")
            self.assertIn("载入", notice["message"])
            self.assertEqual(self.runner.switched, [target], "读档成功必须换代")
            self.assertTrue(self.queue.empty(), "旅程动作不能再转发给会话进程")
            await ws.close()

    async def test_generate_forwards_the_request_and_switches(self):
        target = Path("C:/tmp/new-run")
        seen = {}

        def fake_generate(request):
            seen.update(request)
            return target

        with mock.patch.object(journey, "generate", fake_generate):
            ws = await self.client.ws_connect("/ws")
            await self._notice(ws)
            await ws.send_json({"action": "generate", "request": {"version": 1}})
            notice = await self._notice(ws)
            self.assertIn("创建", notice["message"])
            self.assertEqual(seen, {"version": 1})
            self.assertEqual(self.runner.switched, [target])
            self.assertTrue(self.queue.empty())
            await ws.close()

    async def test_journey_error_becomes_a_notice_without_switching(self):
        def boom(payload):
            raise journey.JourneyError("存档不存在：nope")

        with mock.patch.object(journey, "resolve", boom):
            ws = await self.client.ws_connect("/ws")
            await self._notice(ws)
            await ws.send_json({"action": "load_save", "name": "nope"})
            notice = await self._notice(ws)
            self.assertEqual(notice["message"], "存档不存在：nope")
            self.assertEqual(self.runner.switched, [])
            self.assertTrue(self.queue.empty())
            await ws.close()

    async def test_close_run_soft_stops_and_skips_the_queue(self):
        ws = await self.client.ws_connect("/ws")
        await self._notice(ws)
        await ws.send_json({"action": "close_run"})
        notice = await self._notice(ws)
        self.assertEqual(notice["event"], "notice", f"关闭不该报错帧：{notice}")
        self.assertIn("已关闭", notice["message"])
        self.assertEqual(self.runner.stops, 1, "close_run 必须走 Runner 的软关闭")
        self.assertTrue(self.queue.empty(), "关闭动作不能转发给会话进程（它马上就不在了）")
        await ws.close()

    async def test_close_run_without_a_session_is_a_notice_not_an_error(self):
        self.runner.running = False
        ws = await self.client.ws_connect("/ws")
        await self._notice(ws)
        await ws.send_json({"action": "close_run"})
        notice = await self._notice(ws)
        self.assertEqual(notice["event"], "notice", f"没有会话时必须是 notice：{notice}")
        self.assertIn("没有运行中的旅程", notice["message"])
        self.assertNotEqual(notice["event"], "error", "没有会话不算错误")
        self.assertTrue(self.queue.empty())
        await ws.close()

    async def test_normal_actions_still_reach_the_session_queue(self):
        ws = await self.client.ws_connect("/ws")
        await self._notice(ws)
        await ws.send_json({"action": "shop"})
        frame = await asyncio.wait_for(self.queue.get(), 5)
        self.assertEqual(frame, {"action": "shop"})
        await ws.close()

    async def test_journeys_endpoint_returns_the_list(self):
        rows = [{"name": "a", "save_name": "旅程 A"}]
        with mock.patch.object(journey, "list_saves", lambda: rows):
            response = await self.client.get("/journeys")
            self.assertEqual(response.status, 200)
            self.assertEqual((await response.json())["runs"], rows)


if __name__ == "__main__":
    unittest.main(verbosity=2)
