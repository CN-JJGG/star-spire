"""fixture 回放：action → 期望帧；close 不结束会话。"""
from __future__ import annotations

import asyncio
import contextlib
import json
import time
import unittest

import _support  # noqa: F401
from slay_web import fixtures, paths


class _Hub:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    async def broadcast(self, frame: dict) -> None:
        self.frames.append(frame)


async def _until(condition, what: str, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() >= deadline:
            raise AssertionError(f"等待超时（{timeout}s）：{what}")
        await asyncio.sleep(0.01)


class FixtureReplayTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.assertTrue(paths.FIXTURES.is_dir(), f"fixture 目录不存在：{paths.FIXTURES}")
        self.hub = _Hub()
        self.queue: asyncio.Queue[dict] = asyncio.Queue()
        self.task = asyncio.create_task(fixtures.run(self.hub, self.queue))
        await _until(lambda: len(self.hub.frames) == 1, "回放开始时的 route 快照")
        self.assertEqual(self.hub.frames[0].get("event"), "route",
                         "fixtures.run 应先推一次 route 快照")

    async def asyncTearDown(self) -> None:
        self.task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self.task

    async def _send(self, action: str) -> dict:
        before = len(self.hub.frames)
        await self.queue.put({"action": action})
        await _until(lambda: len(self.hub.frames) > before, f"动作 {action!r} 的回应帧")
        return self.hub.frames[before]

    async def test_action_maps_to_expected_fixture(self) -> None:
        cases = [
            ("shop", "shop"), ("buy", "shop"),
            ("inventory", "inventory"),
            ("facility", "facility"),
            ("select", "route"),
        ]
        for action, expected in cases:
            frame = await self._send(action)
            self.assertEqual(frame.get("event"), expected,
                             f"动作 {action!r} 应回放 {expected} 帧，实际 {frame.get('event')!r}")

    async def test_route_frame_carries_the_preface(self) -> None:
        """主菜单前言：route 帧必须有 prefaceText，且与 briefing 帧的 briefingText 同文。

        两个字段是 session.py 的同一个常量 tr(ap.BRIEFING_TEXT)（route 在 report_snapshot，
        briefing 在 show_briefing:174）；这里钉住「同源」，防止有人再抄一份文本。
        """
        route = self.hub.frames[0]
        briefing = json.loads((paths.FIXTURES / "briefing.json").read_text("utf-8"))
        self.assertTrue(route.get("prefaceText"), "route 帧缺 prefaceText：主菜单前言会退回占位")
        self.assertEqual(route["prefaceText"], briefing["briefingText"],
                         "前言与简报必须是同一段文本（session.py 的 tr(ap.BRIEFING_TEXT)）")

    async def test_unknown_action_becomes_notice(self) -> None:
        frame = await self._send("definitely_not_an_action")
        self.assertEqual(frame.get("event"), "notice", "未知动作应回 notice，而不是静默或崩溃")
        self.assertIn("未接入", frame.get("message", ""), "notice 应说明该动作未接入")

    async def test_close_keeps_session_alive(self) -> None:
        frame = await self._send("close")
        self.assertEqual(frame.get("event"), "notice", "close 应回 notice 而不是结束会话")
        self.assertIn("保持连接", frame.get("message", ""), "close 的 notice 应说明会话仍保持")
        self.assertFalse(self.task.done(), "close 不应结束回放任务")
        follow = await self._send("shop")
        self.assertEqual(follow.get("event"), "shop", "close 之后仍应能响应动作")

    def test_facility_fixtures_carry_commander_detail(self) -> None:
        """6 份 facility fixture 都得带 detail（commander_detail 的输出）：旧帧没这个键，指挥官卡整块不画。"""
        files = sorted(paths.FIXTURES.glob("facility*.json"))
        self.assertTrue(files, "找不到 facility fixture")
        for path in files:
            frame = json.loads(path.read_text(encoding="utf-8"))
            detail = frame.get("detail")
            self.assertIsInstance(detail, dict, f"{path.name} 缺 detail，设施页的指挥官卡会消失")
            self.assertEqual(detail.get("id"), frame.get("commander"),
                             f"{path.name} 的 detail 与帧的 commander 不一致")
