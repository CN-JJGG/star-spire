"""aiohttp 应用：PORT-CONTRACT §2 的全部端点 + 静态托管。"""
from __future__ import annotations

import asyncio
import contextlib
import functools
import json
from pathlib import Path

from aiohttp import web

from . import layout, process, store
from . import session as sessions
from .layout import __version__

BACKSLASH = chr(92)
MAX_TIMEOUT = 25000
DEFAULT_TIMEOUT = 20000

MIME = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml",
    ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf", ".html": "text/html; charset=utf-8",
    ".txt": "text/plain; charset=utf-8", ".webm": "video/webm",
    ".wasm": "application/wasm", ".woff": "font/woff", ".ico": "image/x-icon",
    ".map": "application/json; charset=utf-8", ".csv": "text/csv; charset=utf-8",
    ".yaml": "text/yaml; charset=utf-8", ".yml": "text/yaml; charset=utf-8",
}
NO_STORE = {"Cache-Control": "no-store"}
CACHEABLE = {".png", ".jpg", ".jpeg", ".webp", ".wav", ".mp3", ".ogg", ".glb", ".woff2", ".ttf"}


def json_response(payload, status: int = 200) -> web.Response:
    return web.json_response(payload, status=status, dumps=lambda o: json.dumps(o, ensure_ascii=False), headers=NO_STORE)


def error(status: int, message: str, code: str | None = None, hint: str = "") -> web.Response:
    """失败一律回 JSON：error 是人话，code 给前端分支，hint 是下一步。"""
    payload = {"error": message}
    if code:
        payload["code"], payload["hint"] = code, hint
    return web.Response(status=status, text=json.dumps(payload, ensure_ascii=False),
                        content_type="application/json", headers=NO_STORE)


def api(handler):
    @functools.wraps(handler)
    async def wrapper(request: web.Request) -> web.Response:
        try:
            return await handler(request)
        except process.RuntimeMissing as exc:
            return error(503, exc.message, exc.code, exc.hint)
        except OSError as exc:
            # 缺脚本/权限/磁盘：以前会漏成 500 的纯文本，前端只能显示 "Server got itself in trouble"
            return error(503, f"文件系统操作失败：{exc.strerror or exc}", "IO_FAILED",
                         "确认运行目录存在且可写。")
        except sessions.Closed:
            return error(410, "会话进程已退出")
        except KeyError:
            return error(404, "未找到")
        except (ValueError, LookupError) as exc:
            return error(400, str(exc))
    return wrapper


class Sessions:
    def __init__(self, fixtures: bool) -> None:
        self.items: dict[str, sessions.Session] = {}
        self.fixtures = fixtures

    def get(self, sid: str) -> sessions.Session:
        item = self.items.get(sid)
        if item is None:
            raise KeyError(sid)
        return item

    async def close_all(self) -> None:
        for item in list(self.items.values()):
            await item.kill()


def _synthesize_journey(body: dict) -> str:
    """fixtures 模式下造一个可用的旅程目录（manifest 只有列表页需要的字段）。

    真生成器 Desktop/generate.py 依赖完整 Archipelago 运行时（worlds.sc2.slay_launcher），
    开发机上没有；而 /setup 的「开始游戏」在开发时必须走得通，所以这里给一条本地合成路径。
    """
    import time
    import uuid

    runs = layout.runs_dir()
    runs.mkdir(parents=True, exist_ok=True)
    run_id = time.strftime("%Y%m%d-") + uuid.uuid4().hex[:6]
    folder = runs / run_id
    folder.mkdir(parents=True, exist_ok=True)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    manifest = {
        # 字段名照 store.saves() 真实读取的那几个来（save_name / game_mode / run_seed / created_utc…）
        "save_name": str(body.get("name") or f"开发旅程 {run_id[-6:]}"),
        "game_mode": str(body.get("mode") or "expedition"),
        "commander_id": str(body.get("commander") or "raynor"),
        "player_name": str(body.get("player") or "Player"),
        "run_seed": str(body.get("seed") or ""),
        "created_utc": now,
        "last_played_utc": now,
        "fixture": True,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return run_id


def make_app(fixtures: bool = False) -> web.Application:
    app = web.Application()
    pool = Sessions(fixtures)
    app["sessions"] = pool

    @api
    async def health(_: web.Request) -> web.Response:
        return json_response({"ok": True, "version": __version__, "fixtures": pool.fixtures, "sessions": len(pool.items)})

    @api
    async def create_session(request: web.Request) -> web.Response:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("body 必须是 JSON 对象。")
        use_fixtures = bool(body.get("fixtures")) or pool.fixtures
        run_id = str(body.get("run") or "") or ("fixture" if use_fixtures else "")
        if not run_id:
            raise ValueError("缺少 run。")
        if "/" in run_id or BACKSLASH in run_id:
            raise ValueError("旅程编号无效。")
        run_dir = layout.runs_dir() / run_id
        if not use_fixtures and not (run_dir / "manifest.json").is_file():
            raise ValueError(f"旅程不存在：{run_id}")
        item = sessions.Session(sessions.new_id("s"), run_id, run_dir, body.get("slot") or None, use_fixtures)
        await item.start()
        pool.items[item.sid] = item
        return json_response({"sid": item.sid, "port": request.transport.get_extra_info("sockname")[1]})

    @api
    async def frames(request: web.Request) -> web.Response:
        item = pool.get(request.match_info["sid"])
        after = int(request.query.get("after") or 0)
        timeout = min(max(int(request.query.get("timeout") or DEFAULT_TIMEOUT), 0), MAX_TIMEOUT) / 1000
        # 有帧就立刻返回；没帧才挂起等推送（否则每次轮询都要白等一个 timeout）
        frames = item.read(after)
        if not frames:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(item.changed.wait(), timeout)
            frames = item.read(after)
        if item.closed and not frames:
            # 进程退出：先交出 closed 帧，之后一路 410（前端据此收会话）。
            raise sessions.Closed()
        return json_response({"next": item.next, "frames": frames})

    @api
    async def action(request: web.Request) -> web.Response:
        item = pool.get(request.match_info["sid"])
        body = await request.json()
        if not isinstance(body, dict) or not isinstance(body.get("action"), str):
            raise ValueError("动作必须带 action 字符串。")
        item.send(body)
        return json_response({"ok": True})

    @api
    async def delete_session(request: web.Request) -> web.Response:
        item = pool.get(request.match_info["sid"])
        await item.kill()
        pool.items.pop(item.sid, None)
        return json_response({"ok": True})

    @api
    async def journeys(_: web.Request) -> web.Response:
        return json_response({"items": store.saves()})

    @api
    async def create_journey(request: web.Request) -> web.Response:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("body 必须是 JSON 对象。")
        if pool.fixtures:
            # 真生成器（Desktop/generate.py）要完整 Archipelago 运行时；开发机上没有，
            # 但 /setup 的「开始游戏」必须走得通，所以 fixtures 模式下本地合成一个旅程目录。
            return json_response({"id": _synthesize_journey(body)})
        return json_response({"id": await process.generate(body)})

    @api
    async def slots(request: web.Request) -> web.Response:
        return json_response({"items": store.slots(request.match_info["id"])})

    @api
    async def get_config(request: web.Request) -> web.Response:
        return json_response(store.read_config(request.match_info["file"]))

    @api
    async def put_config(request: web.Request) -> web.Response:
        store.write_config(request.match_info["file"], await request.json())
        return json_response({"ok": True})

    @api
    async def install(request: web.Request) -> web.Response:
        # 带 ?path= 时只校验候选目录，不写盘、不改变已保存路径（OptionsDialog.cs:66-72）
        return json_response(store.install(request.query.get("path") or None))

    app.router.add_get("/api/health", health)
    app.router.add_get("/api/sessions", create_session)
    app.router.add_post("/api/sessions", create_session)
    app.router.add_get("/api/journeys", journeys)
    app.router.add_get("/api/journeys/{id}/slots", slots)
    app.router.add_post("/api/journeys", create_journey)
    app.router.add_get("/api/install", install)
    app.router.add_get("/api/config/{file}", get_config)
    app.router.add_put("/api/config/{file}", put_config)
    app.router.add_get("/api/sessions/{sid}/frames", frames)
    app.router.add_post("/api/sessions/{sid}/actions", action)
    app.router.add_delete("/api/sessions/{sid}", delete_session)

    app.router.add_get("/", lambda r: serve(layout.dist_dir(), "index.html"))
    # 前端产物在 dist/static（vite 的 assetsDir），/static/<file> 要落到那一层
    app.router.add_get("/static/{tail:.*}", lambda r: serve(layout.dist_dir() / "static", r.match_info["tail"]))
    app.router.add_get("/theme/{tail:.*}", lambda r: serve(layout.theme_dir(), r.match_info["tail"]))
    # 3D 页面（stage.html / scene.html）的 importmap 写的是大写 /Theme/…；
    # 没有这条时它会掉进 SPA 回退拿到 index.html，浏览器报 "expected JavaScript module, got text/html"。
    # 走同一条 serve：文件在就给，不在就 404，让宿主进兜底。
    app.router.add_get("/Theme/{tail:.*}", lambda r: serve(layout.theme_dir(), r.match_info["tail"]))
    # 预处理后的音频（scripts/prepare-audio.py → public/audio）：PCM s16le，浏览器直接吃
    app.router.add_get("/audio/{tail:.*}", lambda r: serve(layout.dist_dir() / "audio", r.match_info["tail"]))
    # 运行时数据（3D 预览的 manifest 等）在 <root>/Runtime 下，基线用 runtime.Ap 直接读。
    # 不挂这条的话请求会掉进 SPA 回退拿到 index.html，前端 JSON.parse 抛 "Unexpected token '<'"。
    app.router.add_get("/Runtime/{tail:.*}", lambda r: serve(layout.portable_root() / "Runtime", r.match_info["tail"]))
    # HomeMenu.cs:34 的版本号：根目录的 VERSION.txt（不经过 SPA 回退，否则拿到的是 index.html）
    app.router.add_get("/VERSION.txt", lambda r: serve(layout.dist_dir(), "VERSION.txt"))
    app.router.add_get("/assets/{tail:.*}", lambda r: serve(layout.assets_dir(), r.match_info["tail"]))
    # SPA 回退：前端 BrowserRouter 的深链（/session/x/route）交给 index.html。
    # /api、/static、/theme、/assets 的未知路径仍然 404，不能被回退吞掉。
    async def spa(request: web.Request) -> web.Response:
        if request.match_info["tail"].split("/", 1)[0] in ("api", "static", "theme", "assets"):
            raise web.HTTPNotFound()
        return await serve(layout.dist_dir(), "index.html")

    app.router.add_get("/{tail:.*}", spa)

    async def cleanup(_: web.Application) -> None:
        await pool.close_all()

    app.on_cleanup.append(cleanup)
    return app


async def serve(root: Path, relative: str) -> web.Response:
    """路径穿越在这里挡：拼接、resolve（会解开 .. 与链接）之后必须仍在 root 之内。"""
    target = (root / relative.replace(BACKSLASH, "/")).resolve()
    if not target.is_relative_to(root.resolve()) or not target.is_file():
        raise web.HTTPNotFound()
    suffix = target.suffix.lower()
    # **不使用系统 MIME 注册表**：有的机器把 .js 注册成 text/plain，浏览器会拒绝执行模块脚本
    # （"Expected a JavaScript module script but the server responded with text/plain"）。
    # 这里只认上面的白名单，未登记的一律 application/octet-stream + nosniff，绝不让浏览器猜。
    content_type = MIME.get(suffix, "application/octet-stream")
    base, _, params = content_type.partition(";")
    headers = {"X-Content-Type-Options": "nosniff"}
    headers.update({} if suffix in CACHEABLE else NO_STORE)
    return web.Response(
        body=target.read_bytes(),
        content_type=base.strip(),
        charset="utf-8" if "charset=utf-8" in params else None,
        headers=headers,
    )
