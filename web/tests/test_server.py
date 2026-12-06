"""静态路由与 dist 缺失时的 503（临时服务器，端口 0）。"""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

import _support  # noqa: F401
from slay_web.hub import Hub
from slay_web.server import RESOURCES, build_app

EXPECTED_ROUTES = {"/ws", "/", "/static", "/assets", "/fonts", "/stage", "/theme", "/model-preview", "/wiki",
                   "/commanders"}


def _registered_paths(app) -> set[str]:
    return {route.resource.canonical for route in app.router.routes() if "GET" in route.method}


class StaticRoutesTest(unittest.TestCase):
    def test_build_app_registers_all_routes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / "dist"
            (dist / "static").mkdir(parents=True)
            (dist / "index.html").write_text("<html></html>", encoding="utf-8")
            paths = _registered_paths(build_app(Hub(), asyncio.Queue(), dist=dist))
            missing = sorted(EXPECTED_ROUTES - paths)
            self.assertEqual(missing, [], f"build_app 未注册这些路由：{missing}")
            for prefix, folder in RESOURCES:
                self.assertTrue(folder.is_dir(), f"资源目录不存在，{prefix} 路由不会被注册：{folder}")


class CommandersRouteTest(unittest.IsolatedAsyncioTestCase):
    """GET /commanders：选择页的指挥官名册（头像/种族/一句说明），不依赖会话进程。"""

    async def test_roster_needs_no_session(self) -> None:
        client = TestClient(TestServer(build_app(Hub(), asyncio.Queue())))
        await client.start_server()
        try:
            async with client.get("/commanders") as response:
                self.assertEqual(response.status, 200, "GET /commanders 应返回 200")
                data = await response.json()
        finally:
            await client.close()
        rows = data.get("commanders") or []
        self.assertEqual([row["id"] for row in rows],
                         ["raynor", "kerrigan", "artanis", "stukov", "mengsk", "dehaka"],
                         "名册应与 slay_commanders.COMMANDERS 同序同名")
        for row in rows:
            self.assertTrue(row["name"], "卡片缺名字")
            self.assertTrue(row["races"], "卡片缺种族")
            self.assertTrue(row["icon"].startswith("/assets/commanders/"), "头像应是 /assets 下的贴图")
            self.assertTrue(row["description"], "卡片的一句说明不能为空")
        stukov = next(row for row in rows if row["id"] == "stukov")
        self.assertEqual(stukov["races"], ["terran", "zerg"], "斯托科夫是双种族（slay_commanders.py:12）")


class MissingDistTest(unittest.IsolatedAsyncioTestCase):
    async def test_missing_dist_returns_503(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = build_app(Hub(), asyncio.Queue(), dist=Path(tmp) / "dist-missing")
            client = TestClient(TestServer(app))
            await client.start_server()
            try:
                response = await asyncio.wait_for(client.get("/"), 5)
                self.assertEqual(response.status, 503,
                                 f"dist 不存在时 GET / 应返回 503，实际 {response.status}")
                self.assertIn("前端尚未构建", await response.text(),
                              "503 响应应说明前端尚未构建")
            except asyncio.TimeoutError:
                self.fail("GET / 超过 5 秒无响应")
            finally:
                await client.close()


class ThemeRouteTest(unittest.IsolatedAsyncioTestCase):
    """BGM 静态路由：只挂 Theme/Music —— 不可列目录，也不许越界读仓库里的其它文件。"""

    async def test_theme_serves_music_and_rejects_escape(self) -> None:
        client = TestClient(TestServer(build_app(Hub(), asyncio.Queue())))
        await client.start_server()
        try:
            async with client.get("/theme/terran.mp3") as song:
                self.assertEqual(song.status, 200, "GET /theme/terran.mp3 应返回 200")
                self.assertEqual(song.headers.get("Content-Type"), "audio/mpeg",
                                 "BGM 的 Content-Type 应是 audio/mpeg")
            async with client.get("/theme/") as listing:
                # aiohttp 的静态路由不开目录列表：目录请求 403，越界请求 404，两者都不是「能列出文件」。
                self.assertIn(listing.status, (403, 404), "Theme/Music 不应变成可列目录")
            # Theme/Music 往上两级是项目根：越界读仓库里真实存在的文件必须是 404。
            async with client.get("/theme/%2e%2e/%2e%2e/web/backend/slay_web/paths.py") as escape:
                self.assertEqual(escape.status, 404, "越界路径必须 404")
        except asyncio.TimeoutError:
            self.fail("请求 /theme 超过等待时间无响应")
        finally:
            await client.close()
