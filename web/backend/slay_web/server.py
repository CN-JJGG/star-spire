"""aiohttp：静态站点 + /ws + 资源路由（/assets /fonts /stage /theme /model-preview /wiki）。

用法：
  python web/scripts/dev.py --fixtures            # 离线模式，前端 pnpm dev 直接连
  python web/scripts/dev.py --run <存档目录>       # 真实模式，启动 SC2
  python -m slay_web.server --idle                # 不预载会话，等客户端 generate/load_save
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from aiohttp import WSMsgType, web

from . import fixtures, installation, session_proc
from .actions import journey
from .hub import Hub, read_actions
from .paths import ASSETS, BLIZZARD, DIST, EXTRA_ASSETS, FONTS, MUSIC, ROOT, RUNTIME, STAGE

INDEX = DIST / "index.html"
STATE_ROOT = ROOT
LOG_ACTIONS = "--log-actions" in sys.argv          # e2e：见 web/docs/e2e.md

# 静态产物的类型表：不信任系统注册表。`HKLM\Software\Classes\.js` 的 Content Type 被装软件写成
# text/plain 时，aiohttp 会把 ES module 当纯文本发出去，浏览器拒绝执行 → #root 空、白屏无交互。
# 同类故障在别的项目上出现过（用户级 HKCU 覆盖可修，但我们不要求用户改注册表）。
MIME_GUARD = {
    ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
    ".json": "application/json", ".svg": "image/svg+xml", ".wasm": "application/wasm",
    ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf",
}


@web.middleware
async def mime_guard(request: web.Request, handler):
    """按后缀钉死静态产物的 Content-Type（见 MIME_GUARD 的说明）。"""
    response = await handler(request)
    ctype = MIME_GUARD.get(Path(request.path).suffix.lower())
    if ctype and response.content_type != ctype:
        response.headers["Content-Type"] = ctype
    return response


# 前缀 -> 目录；/assets 留给 SC2 贴图，前端自身的产物走 /static（见 vite.config.ts 的 assetsDir）。
# /assets/extra/<slug> 是 slay_assets 之外的贴图目录（paths.EXTRA_ASSETS），必须排在 /assets 前面：
# aiohttp 的静态路由按注册顺序取第一个前缀匹配，倒过来的话 /assets 会先接住它、再去 slay_assets 里找文件。
RESOURCES = (
    *((f"/assets/extra/{slug}", folder) for slug, folder in EXTRA_ASSETS),
    ("/assets", ASSETS),
    ("/fonts", FONTS),
    ("/stage", STAGE),
    ("/theme", MUSIC),                 # BGM：只挂 Theme/Music（不可列目录，见 paths.MUSIC）
    # 进化腔底图：scene.html:7 按搬迁前的 Kivy 路径写死 /Theme/Blizzard/…；只挂贴图那一层（见 paths.BLIZZARD）。
    ("/Theme/Blizzard", BLIZZARD),
    ("/model-preview", RUNTIME / "slay_dehaka_preview" / "model-preview"),
    ("/wiki", STATE_ROOT / "assets" / "Wiki"),
)

# 面板 fixture 的数值按真模块推导（check-fixtures.py 只校键，这里写依据）：
# facility-kerrigan：level=1+0+5（slay_hero_level_caps.py:38-51 owned_levels 的「5 Kerrigan Levels」档位），
#   traits 是 TRAITS（slay_commanders.py:449-450）的 life 3 + damage 1，remaining=2，delta=每点×点数。
# facility-stukov：used=1/capacity=3/fee=125（slay_stukov_culture.py:42-47 status：容量=ZERG+BUILDINGS 已拥有数，
#   fee=100+25×used）；bonuses 是 slay_stukov.py:42-65 的计数；cultures 是 CULTURES 逐项 quote_row。
# facility-artanis：factions 是 slay_commanders.py:138-151 unity 的兵种数 × FACTIONS:16 的每兵种增益。
PANELS = ("shop", "inventory", "facility", "choices", "briefing",
          "facility-mengsk", "facility-dehaka", "facility-kerrigan", "facility-stukov",
          "facility-artanis", "primal", "reward", "developer_shop", "briefing_preview",
          # summary 是一局打完的 route 快照（带 summary 正文，missions 为空）：冒险完成总结面板的截图入口。
          "summary")
# --panel developer 是开发者房间的截图入口；帧文件按事件名 developer_shop.json 命名。
# --panel preview 直达「先知视野」只读简报（离线时点预览节点看到的是它，不是普通简报）。
# gear / gear-detail：装备档案与详情是仓库面板里的一层（screens/inventory/GearArchive.tsx），
# 深链只多推一张 inventory 快照，前端按 ?panel= 决定开不开那层（截图与 QA 用）。
PANEL_ALIASES = {"developer": "developer_shop", "preview": "briefing_preview",
                 "gear": "inventory", "gear-detail": "inventory"}


async def _send(ws: web.WebSocketResponse, frame: dict) -> None:
    await ws.send_str(json.dumps(frame, ensure_ascii=False))


async def _journey(ws: web.WebSocketResponse, hub: Hub,
                   runner: session_proc.Runner | None, frame: dict) -> None:
    """生成/读档/关闭：在转发给会话之前处理，成功后让 Runner 换代。"""
    if runner is None:
        await _send(ws, {"event": "notice", "message": "当前模式不支持旅程管理。"})
        return
    if frame.get("action") == "close_run":
        if await journey.close_run(runner):
            await hub.broadcast({"event": "notice", "message": "旅程已关闭，可以开始新的冒险或读取存档。"})
        else:
            await _send(ws, {"event": "notice", "message": "当前没有运行中的旅程，无需关闭。"})
        return
    try:
        if frame.get("action") == "generate":
            run_dir = await asyncio.to_thread(journey.generate, frame.get("request"))
            done = "旅程已创建，正在载入…"
        else:
            run_dir = await asyncio.to_thread(journey.resolve, frame)
            done = "正在载入旅程…"
    except journey.JourneyError as exc:
        await _send(ws, {"event": "notice", "message": str(exc)})
        return
    except Exception as exc:                     # 生成器/文件系统的意外失败也照实说
        await _send(ws, {"event": "notice", "message": f"旅程操作失败。{exc}"})
        return
    await hub.broadcast({"event": "notice", "message": done})
    await runner.switch(run_dir)


def build_app(hub: Hub, queue: asyncio.Queue[dict], dist: Path | None = None,
              runner: session_proc.Runner | None = None) -> web.Application:
    site_dist = dist or DIST
    app = web.Application(middlewares=[mime_guard])

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        hub.clients.add(ws)
        await hub.replay(ws)
        # 开发/截图用：?panel=shop 立即补推那块面板的帧（只发给这个连接）。
        panel = request.query.get("panel", "")
        panel = PANEL_ALIASES.get(panel, panel)
        if panel in PANELS:
            frame = fixtures.load(panel)
            if frame:
                await ws.send_str(json.dumps(frame, ensure_ascii=False))
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                frame = read_actions(msg.data)
                if frame and LOG_ACTIONS: print("ACTION " + msg.data, file=sys.stderr, flush=True)
                if frame and journey.handles(frame.get("action")):
                    await _journey(ws, hub, runner, frame)
                    continue
                if frame:
                    await queue.put(frame)
        finally:
            hub.clients.discard(ws)
        return ws

    app.router.add_get("/ws", ws_handler)

    async def journeys(request: web.Request) -> web.Response:
        if runner is None:                       # fixtures / 只读壳：没有可换代的会话
            return web.json_response({"runs": []})
        try:
            rows = await asyncio.to_thread(journey.list_saves)
        except Exception as exc:
            return web.json_response({"error": f"读取旅程列表失败。{exc}"}, status=500)
        headers = {}
        origin = request.headers.get("Origin", "")
        # pnpm dev 的后端在另一个端口（vite.config.ts 只反代了 /ws 等路径），放行本机来源。
        if origin.startswith(("http://127.0.0.1:", "http://localhost:")):
            headers["Access-Control-Allow-Origin"] = origin
        return web.json_response({"runs": rows}, headers=headers)

    app.router.add_get("/journeys", journeys)

    async def commanders(request: web.Request) -> web.Response:
        # 选择页的指挥官名册（头像/种族/一句说明）：只读、不需要会话，与 /journeys 同一条 HTTP 通道。
        from .actions.facility import commander_roster
        try:
            rows = await asyncio.to_thread(commander_roster)
        except Exception as exc:
            return web.json_response({"error": f"读取指挥官名册失败。{exc}"}, status=500)
        headers = {}
        origin = request.headers.get("Origin", "")
        # 同 /journeys：pnpm dev 不反代这个路径，放行本机来源。
        if origin.startswith(("http://127.0.0.1:", "http://localhost:")):
            headers["Access-Control-Allow-Origin"] = origin
        return web.json_response({"commanders": rows}, headers=headers)

    app.router.add_get("/commanders", commanders)

    async def get_installation(_: web.Request) -> web.Response:
        path, updated = await asyncio.to_thread(installation.read_installation)
        return web.json_response({"path": str(path), "updated": updated})

    async def save_installation(request: web.Request) -> web.Response:
        # 只收 {path}；不接受任意文件路径，只写 Config/slay_install.json（见 installation.py 头注释）。
        try:
            body = await request.json()
        except (ValueError, TypeError):
            return web.json_response({"error": "请求体必须是 JSON。"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"error": "请求体必须是 JSON 对象。"}, status=400)
        try:
            path = await asyncio.to_thread(installation.save_installation, body.get("path"))
        except (OSError, ValueError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        return web.json_response({"path": str(path), "updated": True})

    app.router.add_get("/config/install", get_installation)
    app.router.add_post("/config/install", save_installation)

    if site_dist.is_dir():
        async def index(_: web.Request) -> web.FileResponse:
            return web.FileResponse(site_dist / "index.html")

        app.router.add_get("/", index)
        app.router.add_static("/static", site_dist / "static", follow_symlinks=False)

        async def version(_: web.Request) -> web.Response:
            """版本号（Config/VERSION.txt）：选角色页的标题要显示，Kivy 是硬编码 1.3.0。"""
            text = (STATE_ROOT / "Config" / "VERSION.txt").read_text(encoding="utf-8").strip()
            return web.Response(text=text, content_type="text/plain")

        app.router.add_get("/version", version)

        async def favicon(_: web.Request) -> web.FileResponse:
            """窗口图标（Chrome 应用窗口用 favicon；见 frontend/index.html）。"""
            return web.FileResponse(site_dist / "favicon.png")

        app.router.add_get("/favicon.png", favicon)
    else:
        async def missing(_: web.Request) -> web.Response:
            return web.Response(text="前端尚未构建：pnpm --dir web/frontend build（开发时用 pnpm dev）", status=503)

        app.router.add_get("/", missing)

    for prefix, folder in RESOURCES:
        if not folder.is_dir():
            continue
        if prefix == "/wiki":
            # 静态资源不接目录（aiohttp 对 /wiki、/wiki/ 回 403）；Wiki 首页用相对路径引样式与数据，
            # 所以 /wiki 先跳到 /wiki/，再把目录交给 index.html（前端 home 菜单开的是 /wiki/index.html）。
            async def wiki_index(request: web.Request, folder: Path = folder) -> web.StreamResponse:
                if not request.path.endswith("/"):
                    raise web.HTTPFound(request.path + "/")
                return web.FileResponse(folder / "index.html")

            app.router.add_get("/wiki", wiki_index)
            app.router.add_get("/wiki/", wiki_index)
        app.router.add_static(prefix, folder, follow_symlinks=False)
    return app


async def serve(hub: Hub, queue: asyncio.Queue[dict], port: int,
                runner: session_proc.Runner | None = None) -> None:
    app = build_app(hub, queue, runner=runner)
    app_runner = web.AppRunner(app)
    await app_runner.setup()
    site = web.TCPSite(app_runner, "127.0.0.1", port)
    await site.start()
    actual = site._server.sockets[0].getsockname()[1]      # noqa: SLF001
    hub.port = actual
    print(f'SLAY_WEB_READY {{"port": {actual}, "url": "http://127.0.0.1:{actual}/"}}', flush=True)
    await asyncio.Event().wait()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Slay web 后端")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--fixtures", action="store_true")
    parser.add_argument("--idle", action="store_true", help="不预载会话；等客户端发 generate/load_save")
    parser.add_argument("--log-actions", action="store_true", help="收到客户端 action 时往 stderr 打一行 ACTION <json>")
    parser.add_argument("--run", type=Path)
    parser.add_argument("--checkpoint")
    parser.add_argument("--record", type=Path, help="把收到的帧落盘成 fixtures")
    args = parser.parse_args(argv)
    if sum((args.fixtures, args.run is not None, args.idle)) != 1:
        parser.error("--fixtures / --run <存档目录> / --idle 三选一")
    run_dir = args.run.expanduser().resolve() if args.run is not None else None
    if run_dir is not None and not run_dir.is_dir():
        parser.error(f"存档目录不存在：{run_dir}")

    from .record import Recorder
    hub = Hub(Recorder(args.record) if args.record else None)
    queue: asyncio.Queue[dict] = asyncio.Queue()
    runner = None if args.fixtures else session_proc.Runner(hub, queue)

    async def runner_main() -> None:
        serve_task = asyncio.create_task(serve(hub, queue, args.port, runner))
        if args.fixtures:
            await fixtures.run(hub, queue)
            await serve_task
        else:
            assert runner is not None
            await asyncio.gather(serve_task, runner.serve(run_dir, args.checkpoint))

    try:
        asyncio.run(runner_main())
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
