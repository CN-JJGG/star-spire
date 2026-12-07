"""静态路由与 dist 缺失时的 503（临时服务器，端口 0）。"""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

import _support  # noqa: F401
from slay_web.hub import Hub
from slay_web.paths import EXTRA_ASSETS
from slay_web.server import RESOURCES, build_app

# /assets/extra/<slug>：slay_assets 之外的贴图目录（paths.EXTRA_ASSETS），由 RESOURCES 挂出来。
EXPECTED_ROUTES = {"/ws", "/", "/static", "/assets", "/fonts", "/stage", "/theme", "/model-preview", "/wiki",
                   "/wiki/", "/commanders"} | {f"/assets/extra/{slug}" for slug, _folder in EXTRA_ASSETS}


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


class WikiRouteTest(unittest.IsolatedAsyncioTestCase):
    """Wiki：静态路由不接目录，/wiki 与 /wiki/ 都得能开；首页靠相对路径取样式、数据与图。"""

    async def test_wiki_home_and_data_assets(self) -> None:
        client = TestClient(TestServer(build_app(Hub(), asyncio.Queue())))
        await client.start_server()
        try:
            async with client.get("/wiki", allow_redirects=False) as home:
                self.assertEqual(home.status, 302, "GET /wiki 应跳到 /wiki/，否则相对路径会落到根")
                self.assertEqual(home.headers.get("Location"), "/wiki/")
            async with client.get("/wiki/") as page:
                self.assertEqual(page.status, 200, "GET /wiki/ 应返回 200")
                self.assertIn("text/html", page.headers.get("Content-Type", ""))
                self.assertIn("data/wiki-bundle.js", await page.text(), "首页应引 data/wiki-bundle.js")
            async with client.get("/wiki/data/wiki-data.json") as data:
                self.assertEqual(data.status, 200, "GET /wiki/data/wiki-data.json 应返回 200")
                self.assertEqual(data.headers.get("Content-Type"), "application/json",
                                 "wiki 数据的 Content-Type 应是 application/json")
            async with client.get("/wiki/assets/icons/AP_PE_Reaffirmer.png") as icon:
                self.assertEqual(icon.status, 200, "GET /wiki/assets/icons/*.png 应返回 200")
                self.assertEqual(icon.headers.get("Content-Type"), "image/png",
                                 "图标的 Content-Type 应是 image/png")
        except asyncio.TimeoutError:
            self.fail("请求 /wiki 超过等待时间无响应")
        finally:
            await client.close()

class MimeGuardTest(unittest.IsolatedAsyncioTestCase):
    """注册表把 .js 记成 text/plain 时，静态产物仍必须按 JavaScript 发（否则白屏）。"""

    async def test_static_js_is_javascript_even_when_mimetypes_is_wrong(self) -> None:
        import mimetypes

        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / "dist"
            (dist / "static" / "assets").mkdir(parents=True)
            (dist / "index.html").write_text("<html></html>", encoding="utf-8")
            (dist / "static" / "assets" / "index-abc.js").write_text("export {};", encoding="utf-8")
            (dist / "static" / "assets" / "index-abc.css").write_text("body{}", encoding="utf-8")
            saved_js = mimetypes.types_map.get(".js")
            saved_css = mimetypes.types_map.get(".css")
            mimetypes.types_map[".js"] = "text/plain"   # 模拟被写坏的注册表
            mimetypes.types_map[".css"] = "text/plain"
            try:
                client = TestClient(TestServer(build_app(Hub(), asyncio.Queue(), dist=dist)))
                await client.start_server()
                try:
                    js = await client.get("/static/assets/index-abc.js")
                    css = await client.get("/static/assets/index-abc.css")
                    self.assertEqual(js.headers["Content-Type"], "text/javascript")
                    self.assertEqual(css.headers["Content-Type"], "text/css")
                finally:
                    await client.close()
            finally:
                mimetypes.types_map[".js"] = saved_js if saved_js is not None else "application/javascript"
                mimetypes.types_map[".css"] = saved_css if saved_css is not None else "text/css"
