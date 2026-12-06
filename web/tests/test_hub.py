"""Hub 语义：ready→快照、只缓存快照、坏客户端不影响广播。"""
from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

import _support  # noqa: F401  把 web/backend 放进 sys.path
from slay_web.hub import Hub
from slay_web.server import build_app


class _Sink:
    """假 WS：记录收到的帧；broken 时在发送时抛错，模拟已断开的连接。"""

    def __init__(self, broken: bool = False) -> None:
        self.broken = broken
        self.frames: list[dict] = []

    async def send_str(self, payload: str) -> None:
        if self.broken:
            raise ConnectionResetError("模拟客户端已断开")
        self.frames.append(json.loads(payload))


class HubServerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.hub = Hub()
        self.queue: asyncio.Queue[dict] = asyncio.Queue()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = TestServer(build_app(self.hub, self.queue, dist=Path(self.tmp.name) / "dist"))
        self.client = TestClient(self.server)
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def receive(self, ws) -> dict:
        try:
            return json.loads(await asyncio.wait_for(ws.receive_str(), 5))
        except asyncio.TimeoutError:
            self.fail("5 秒内没有收到 WebSocket 帧：连接可能挂起")

    async def test_new_client_gets_ready_before_snapshots(self) -> None:
        await self.hub.broadcast({"event": "route", "credits": 1})
        await self.hub.broadcast({"event": "shop", "rows": []})
        ws = await self.client.ws_connect("/ws")
        self.addAsyncCleanup(ws.close)
        first = await self.receive(ws)
        self.assertEqual(first.get("event"), "ready", f"新连接首帧必须是 ready，实际 {first}")
        rest = [await self.receive(ws), await self.receive(ws)]
        self.assertEqual([f.get("event") for f in rest], ["route", "shop"],
                         "ready 之后应按缓存顺序补推最近快照")

    async def test_only_snapshot_events_are_cached(self) -> None:
        await self.hub.broadcast({"event": "route"})
        await self.hub.broadcast({"event": "notice", "message": "普通事件"})
        self.assertEqual(set(self.hub.last), {"route"},
                         "只有快照事件应进 Hub.last：notice 不该被缓存")
        await self.hub.broadcast({"event": "shop"})
        self.assertEqual(set(self.hub.last), {"route", "shop"},
                         "快照事件应各自缓存一份最新帧")

    async def test_broken_client_does_not_block_broadcast(self) -> None:
        broken, good = _Sink(broken=True), _Sink()
        self.hub.clients = {broken, good}  # 直接塞假 WS，模拟发送时才发现断开
        await self.hub.broadcast({"event": "shop", "rows": [{"name": "x"}]})
        self.assertEqual([f["event"] for f in good.frames], ["shop"],
                         "一个客户端发送失败不应影响其他客户端收到广播")
        self.assertEqual(self.hub.clients, {good},
                         "发送失败的客户端应被移出 Hub.clients")
