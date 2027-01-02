"""aiohttp 应用：PORT-CONTRACT §2 的全部端点 + 静态托管。"""
from __future__ import annotations

import asyncio
import contextlib
import functools
import hmac
import io
import json
import os
import re
import time
from pathlib import Path

from aiohttp import web

from . import difficulties, layout, process, save_archive, store
from . import session as sessions
from .layout import __version__

BACKSLASH = chr(92)
MAX_TIMEOUT = 25000
DEFAULT_TIMEOUT = 20000
# Seconds since the last client request. Allow several 25 s polls and reconnect backoffs.
SESSION_IDLE_TIMEOUT = 120
SESSION_SWEEP_INTERVAL = 10
RESUME_HEADER = "X-Session-Resume-Key"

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
CACHEABLE = {".png", ".jpg", ".jpeg", ".webp", ".wav", ".mp3", ".ogg", ".glb", ".woff2", ".ttf", ".otf"}

# 受口令保护的开发者命令 → 授权 scope。只有这些需要口令；作弊类命令（/credits、/victory、
# /godmode、/boon、/addtest…）不走这里，照旧直发会话。
CONSOLE_COMMANDS = {
    "/unlock-kerrigan": "commander:kerrigan",
    "/unlock-artanis": "commander:artanis",
    "/unlock-mengsk": "commander:mengsk",
    "/abathur-lab": "experiment:abathur",
    "/unlock-abathur": "experiment:abathur",
    "/dehaka-primal": "experiment:dehaka",
    "/unlock-dehaka": "experiment:dehaka",
    "/stukov-experiments": "experiment:stukov",
    "/unlock-stukov": "experiment:stukov",
}
CONSOLE_MESSAGES = {
    "commander:kerrigan": "已解锁指挥官：凯瑞甘。",
    "commander:artanis": "已解锁指挥官：阿塔尼斯。",
    "commander:mengsk": "已解锁指挥官：蒙斯克。",
    "experiment:abathur": "已解锁实验版：阿巴瑟。",
    "experiment:dehaka": "已解锁实验版：德哈卡。",
    "experiment:stukov": "已解锁实验版：斯托科夫。",
}
# 主线指挥官的中文名：解锁链提示里点名需要通关的那一位。
COMMANDER_NAMES = {"raynor": "雷诺", "kerrigan": "凯瑞甘", "artanis": "阿塔尼斯", "mengsk": "蒙斯克"}
# 口令错与命令无授权共用同一句话：不告诉对方到底哪一项不对。
CONSOLE_AUTH_FAILED = "口令无效或无权执行该命令。"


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
        except (save_archive.SaveBusy, save_archive.SaveConflict) as exc:
            code = "SAVE_BUSY" if isinstance(exc, save_archive.SaveBusy) else "SAVE_CONFLICT"
            return error(409, str(exc), code)
        except FileNotFoundError as exc:
            return error(404, str(exc), "SAVE_NOT_FOUND")
        except sessions.Busy:
            return error(503, "会话动作队列已满。", "SESSION_BUSY")
        except OSError as exc:
            # 缺脚本/权限/磁盘：以前会漏成 500 的纯文本，前端只能显示 "Server got itself in trouble"
            return error(503, f"文件系统操作失败：{exc.strerror or exc}", "IO_FAILED",
                         "确认运行目录存在且可写。")
        except sessions.Closed:
            return error(410, "会话进程已退出")
        except sessions.Superseded:
            return error(409, "会话已由新的窗口接管。", "SESSION_SUPERSEDED")
        except KeyError:
            return error(404, "未找到")
        except difficulties.InvalidStore as exc:
            return error(503, str(exc), "DIFFICULTY_STORE_INVALID", "请备份并修复已有的自定义难度文件。")
        except difficulties.InvalidContentType as exc:
            return error(415, str(exc), "DIFFICULTY_CONTENT_TYPE")
        except difficulties.FileTooLarge as exc:
            return error(413, str(exc), "DIFFICULTY_FILE_TOO_LARGE")
        except difficulties.InvalidFile as exc:
            return error(400, str(exc), "INVALID_DIFFICULTY_FILE")
        except (ValueError, LookupError) as exc:
            return error(400, str(exc))
    return wrapper


async def difficulty_body(request: web.Request) -> bytes:
    if request.content_type != "application/json":
        raise difficulties.InvalidContentType("请使用 application/json 提交自定义难度。")
    try:
        return await request.read()
    except web.HTTPRequestEntityTooLarge as exc:
        raise difficulties.FileTooLarge("自定义难度文件不得超过 512 KiB。") from exc


class Sessions:
    def __init__(self, fixtures: bool) -> None:
        self.items: dict[str, sessions.Session] = {}
        self.fixtures = fixtures
        self.save_lock = asyncio.Lock()
        self.closing = False
        self._reaper: asyncio.Task | None = None

    def get(self, sid: str) -> sessions.Session:
        item = self.items.get(sid)
        if item is None:
            raise KeyError(sid)
        return item

    @staticmethod
    def _observe_frame(frame: dict, save_id: str | None = None) -> None:
        """终局胜利帧只做即时记录；落盘标记与存档校准负责兜底补记。

        跳关/开发者跳关（played=false）同样算通关；同一存档只计一次。
        """
        if frame.get("event") != "victory":
            return
        commander = frame.get("commander")
        if not isinstance(commander, str) or commander not in store.CHAIN_ORDER:
            commander = store.commander_for_save(save_id) if save_id else ""
        if isinstance(commander, str) and commander in store.CHAIN_ORDER:
            store.record_clear(commander, save_id=save_id)

    async def open(self, run_id: str, slot: str | None, fixtures: bool, resume_key: str | None) -> sessions.Session:
        async with self.save_lock:
            self.require_open()
            run_dir = save_archive.save_path(layout.saves_dir(), run_id)
            item = self.active(run_id)
            # Old fixture clients may run independent in-memory replays together.
            replay = fixtures and resume_key is None and item is not None and item.fixtures and item.resume_key is None
            if item is None or replay:
                if not fixtures and not (run_dir / "manifest.json").is_file():
                    raise FileNotFoundError(f"旅程不存在：{run_id}")
                observer = (None if fixtures else
                            functools.partial(self._observe_frame, save_id=run_id))
                item = sessions.Session(sessions.new_id("s"), run_id, run_dir, slot, fixtures, resume_key=resume_key,
                                        on_frame=observer)
                await item.start()
                self.items[item.sid] = item
            else:
                compatible = item.accepting and fixtures == item.fixtures and slot in (None, item.slot)
                if not compatible:
                    raise save_archive.SaveBusy("旅程正在运行，请先关闭会话。")
                # 该存档已有活动会话：刷新后的页面或新开的前端窗口直接接入。
                # 续接键不同的客户端接管会话；旧窗口后续请求因续接键不匹配，
                # 会收到 SESSION_SUPERSEDED 并停止轮询。
                owns_session = (resume_key is not None and item.resume_key is not None
                                and hmac.compare_digest(item.resume_key, resume_key))
                if not owns_session:
                    item.hand_over(resume_key)
            item.touch()
            return item

    def active_current(self) -> sessions.Session | None:
        """当前已打开且仍可接续的非 fixture 会话（新前端启动时据此直接进入存档页面）。"""
        return next((item for item in self.items.values()
                     if not item.closed and not item.fixtures and item.accepting), None)

    async def start_reaper(self, _: web.Application) -> None:
        self._reaper = asyncio.create_task(self._reap_idle())

    async def _reap_idle(self) -> None:
        while True:
            await asyncio.sleep(SESSION_SWEEP_INTERVAL)
            cutoff = time.monotonic() - SESSION_IDLE_TIMEOUT
            for sid, item in list(self.items.items()):
                if item.pending_polls or item.last_activity > cutoff:
                    continue
                if item.closed:
                    del self.items[sid]
                else:
                    # Mark closing on this loop turn. Keep the run busy until the child really exits.
                    item.begin_shutdown()

    async def close_all(self) -> None:
        self.closing = True
        if self._reaper is not None:
            self._reaper.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reaper
        async with self.save_lock:
            items = list(self.items.values())
        await asyncio.gather(*(item.kill() for item in items))

    def require_open(self) -> None:
        if self.closing:
            raise sessions.Closed()

    def active(self, save_id: str) -> sessions.Session | None:
        return next((item for item in self.items.values()
                     if not item.closed and item.run_id.casefold() == save_id.casefold()), None)

    def require_inactive(self, save_id: str) -> None:
        self.require_open()
        if self.active(save_id) is not None:
            raise save_archive.SaveBusy("旅程正在运行，请先关闭会话。")


def _synthesize_journey(body: dict) -> str:
    """fixtures 模式下造一个可用的旅程目录（manifest 只有列表页需要的字段）。

    真生成器 Desktop/generate.py 依赖完整 Archipelago 运行时（worlds.sc2.slay_launcher），
    开发机上没有；而 /setup 的「开始游戏」在开发时必须走得通，所以这里给一条本地合成路径。
    """
    import uuid

    runs = layout.saves_dir()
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
        "player_avatar": body.get("avatar"),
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
        return json_response({"ok": True, "version": __version__, "fixtures": pool.fixtures, "sessions": len(pool.items), "pid": os.getpid()})

    @api
    async def create_session(request: web.Request) -> web.Response:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("body 必须是 JSON 对象。")
        use_fixtures = bool(body.get("fixtures")) or pool.fixtures
        run_id = str(body.get("run") or "") or ("fixture" if use_fixtures else "")
        if not run_id:
            raise ValueError("缺少 run。")
        key = request.headers.get(RESUME_HEADER)
        if key is not None and not re.fullmatch(r"[0-9a-f]{32}", key):
            raise ValueError("会话续接键格式无效。")
        item = await pool.open(run_id, body.get("slot") or None, use_fixtures, key)
        return json_response({"sid": item.sid, "port": request.transport.get_extra_info("sockname")[1]})

    @api
    async def active_session(_: web.Request) -> web.Response:
        item = pool.active_current()
        return json_response({"run": item.run_id if item else None, "slot": item.slot if item else None})

    @api
    async def frames(request: web.Request) -> web.Response:
        item = pool.get(request.match_info["sid"])
        item.authorize(request.headers.get(RESUME_HEADER))
        after = int(request.query.get("after") or 0)
        timeout = min(max(int(request.query.get("timeout") or DEFAULT_TIMEOUT), 0), MAX_TIMEOUT) / 1000
        batch = await item.poll(after, timeout)
        return json_response({"next": item.next, "frames": batch})

    @api
    async def action(request: web.Request) -> web.Response:
        item = pool.get(request.match_info["sid"])
        item.authorize(request.headers.get(RESUME_HEADER))
        body = await request.json()
        if not isinstance(body, dict) or not isinstance(body.get("action"), str):
            raise ValueError("动作必须带 action 字符串。")
        pool.require_open()
        item.send(body)
        return json_response({"ok": True})

    @api
    async def delete_session(request: web.Request) -> web.Response:
        item = pool.get(request.match_info["sid"])
        item.authorize(request.headers.get(RESUME_HEADER))
        code = await item.kill()
        if item.closed:
            pool.items.pop(item.sid, None)
        if item.shutdown_timed_out:
            return error(504, "会话未在 120 秒内正常退出。", "SESSION_SHUTDOWN_TIMEOUT")
        if code != 0:
            return error(503, f"会话异常退出（退出代码 {code}）。", "SESSION_SHUTDOWN_FAILED")
        return json_response({"ok": True})

    @api
    async def journeys(_: web.Request) -> web.Response:
        return json_response({"items": store.saves()})

    @api
    async def console_command(request: web.Request) -> web.Response:
        """开发者命令的唯一入口：校验口令后签发并写入该 scope 的授权凭证。"""
        body = await request.json()
        if not isinstance(body, dict) or set(body) - {"command", "password"}:
            raise ValueError("控制台命令只接受 command 与 password 字段。")
        command = body.get("command")
        scope = CONSOLE_COMMANDS.get(command) if isinstance(command, str) else None
        if scope is None:
            raise ValueError("该指令无需解锁：雷诺始终可用。" if command == "/unlock-raynor" else "控制台指令无效。")
        password = body.get("password")
        if not isinstance(password, str):
            raise ValueError("请以字符串提交口令。")
        security = store.console_security()
        try:
            # scrypt + 验签是 CPU 活，丢到线程里跑，别卡住事件循环。
            grant = await asyncio.to_thread(security.issue_grant, password, scope)
        except security.AuthorizationError:
            return json_response({"error": CONSOLE_AUTH_FAILED, "code": "CONSOLE_AUTH_FAILED"}, status=403)
        await asyncio.to_thread(store.write_console_grant, scope, grant)
        return json_response({"ok": True, "command": command, "scope": scope,
                              "message": CONSOLE_MESSAGES[scope]})

    @api
    async def console_locked(_: web.Request) -> web.Response:
        """旧版明文解锁接口已停用：永远不解锁。"""
        return error(403, "明文解锁接口已停用：请在控制台使用开发者口令。", "CONSOLE_AUTH_REQUIRED")

    @api
    async def progression(_: web.Request) -> web.Response:
        """指挥官解锁进度：clears = 各主线指挥官通关一周目的次数，unlocked = 已解锁的主线指挥官。"""
        return json_response(store.progression())

    @api
    async def create_journey(request: web.Request) -> web.Response:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("body 必须是 JSON 对象。")
        if body.get("custom") is not None:
            body["custom"] = difficulties.validate_selection(body.get("mode"), body.get("preset"), body["custom"])
        pool.require_open()
        commander = body.get("commander")
        if not pool.fixtures and commander is not None:
            if not isinstance(commander, str):
                raise ValueError("commander 必须是字符串。")
            if commander and not store.commander_available(commander):
                if commander in store.CHAIN_ORDER:
                    need = store.UNLOCK_CHAIN.get(commander)
                    required = (need,) if isinstance(need, str) else tuple(need or ())
                    names = "、".join(COMMANDER_NAMES.get(item, item) for item in required)
                    return error(403, f"该指挥官尚未解锁：请先以{names}任意一位通关一周目。",
                                 "COMMANDER_LOCKED", f"以{names}任意一位通关一周目后即可解锁。")
                return error(403, "该指挥官尚未解锁：请在控制台输入开发者口令解锁。",
                             "COMMANDER_LOCKED", "在控制台输入开发者口令后即可解锁。")
        if pool.fixtures:
            # 真生成器（Desktop/generate.py）要完整 Archipelago 运行时；开发机上没有，
            # 但 /setup 的「开始游戏」必须走得通，所以 fixtures 模式下本地合成一个旅程目录。
            return json_response({"id": _synthesize_journey(body)})
        return json_response({"id": await process.generate(body)})

    @api
    async def import_journey(request: web.Request) -> web.Response:
        if request.content_type != "application/zip":
            return error(415, "请提交 application/zip 存档。", "INVALID_SAVE_CONTENT_TYPE")
        try:
            content = await request.clone(client_max_size=save_archive.MAX_UPLOAD_BYTES + 1).read()
        except web.HTTPRequestEntityTooLarge:
            return error(413, "存档包超过上传大小限制。", "SAVE_TOO_LARGE")
        async with pool.save_lock:
            pool.require_open()
            result = await asyncio.to_thread(save_archive.import_save, layout.saves_dir(), io.BytesIO(content))
        return json_response(result, status=201)

    @api
    async def export_journey(request: web.Request) -> web.StreamResponse:
        ident = save_archive.validate_save_id(request.match_info["id"])
        async with pool.save_lock:
            pool.require_inactive(ident)
            archive = await asyncio.to_thread(save_archive.export_save, layout.saves_dir(), ident)
        with archive:
            response = web.StreamResponse(headers={**NO_STORE, "Content-Type": "application/zip",
                "Content-Disposition": f'attachment; filename="{ident}.zip"'})
            await response.prepare(request)
            while chunk := archive.read(256 * 1024):
                await response.write(chunk)
        return response

    @api
    async def rename_journey(request: web.Request) -> web.Response:
        ident = save_archive.validate_save_id(request.match_info["id"])
        body = await request.json()
        if not isinstance(body, dict) or set(body) != {"name"} or not isinstance(body["name"], str):
            raise ValueError("请提交新的存档名称。")
        async with pool.save_lock:
            pool.require_inactive(ident)
            result = await asyncio.to_thread(save_archive.rename, layout.saves_dir(), ident, body["name"])
        return json_response(result)

    @api
    async def delete_journey(request: web.Request) -> web.Response:
        ident = save_archive.validate_save_id(request.match_info["id"])
        async with pool.save_lock:
            pool.require_inactive(ident)
            await asyncio.to_thread(save_archive.delete, layout.saves_dir(), ident)
        return web.Response(status=204, headers=NO_STORE)

    @api
    async def slots(request: web.Request) -> web.Response:
        return json_response({"items": store.slots(request.match_info["id"])})

    @api
    async def get_config(request: web.Request) -> web.Response:
        return json_response(store.read_config(request.match_info["file"]))

    @api
    async def put_config(request: web.Request) -> web.Response:
        name = request.match_info["file"]
        data = (difficulties.read_json(await difficulty_body(request))
                if name == difficulties.CONFIG_NAME else await request.json())
        store.write_config(name, data)
        return json_response({"ok": True})

    @api
    async def dehaka_lab_status(_: web.Request) -> web.Response:
        return json_response({"unlocked": store.dehaka_lab_unlocked()})

    @api
    async def stukov_lab_status(_: web.Request) -> web.Response:
        return json_response({"unlocked": store.stukov_lab_unlocked()})

    @api
    async def abathur_lab(request: web.Request) -> web.Response:
        if request.method == "GET":
            return json_response(store.abathur_lab())
        data = await request.json()
        if not isinstance(data, dict):
            return error(400, "无效的装配数据。")
        if "code" in data:
            # 明文 code 解锁分支已移除：解锁只走 POST /api/console/command。
            return error(400, "明文解锁已停用：请在控制台使用开发者口令。")
        if not store.abathur_lab()["unlocked"]:
            return error(403, "阿巴瑟尚未解锁。")
        try:
            store.save_abathur(data)
        except ValueError as exc:
            return error(400, str(exc))
        return json_response(store.abathur_lab())

    @api
    async def save_difficulty(request: web.Request) -> web.Response:
        data = difficulties.read_json(await difficulty_body(request))
        preset = difficulties.validate_preset(data)
        return json_response(store.merge_difficulties([preset], overwrite=True))

    @api
    async def resolve_difficulty(request: web.Request) -> web.Response:
        data = difficulties.read_json(await difficulty_body(request))
        if not isinstance(data, dict) or set(data) - {"Mode", "Index", "Data"}:
            raise difficulties.InvalidFile("请提交 Mode、Index 和可选的 Data。")
        mode, index, custom = data.get("Mode"), data.get("Index"), data.get("Data")
        custom = difficulties.validate_selection(mode, index, custom)
        return json_response(await process.resolve_difficulty(mode, index, custom))

    @api
    async def import_difficulties(request: web.Request) -> web.Response:
        overwrite = request.query.get("overwrite", "false")
        if overwrite not in ("true", "false"):
            raise ValueError("overwrite 须为 true 或 false。")
        items = difficulties.decode(await difficulty_body(request))
        mode = request.query.get("mode")
        if mode is not None and (mode not in difficulties.MODES or any(item["Mode"] != mode for item in items)):
            raise difficulties.InvalidFile("此文件含有其他模式的预设，请切换到对应模式后导入。")
        result = store.merge_difficulties(items, overwrite=overwrite == "true")
        if "conflicts" in result:
            return json_response({
                "error": "同一模式下已有同名且内容不同的预设。",
                "code": "DIFFICULTY_CONFLICT",
                "hint": "如需覆盖，请使用 overwrite=true 重新导入。",
                "conflicts": result["conflicts"],
            }, status=409)
        return json_response(result)

    @api
    async def delete_difficulty(request: web.Request) -> web.Response:
        mode, name = request.query.get("mode"), request.query.get("name")
        if mode not in difficulties.MODES or not name:
            raise difficulties.InvalidFile("请选择要删除的自定义难度。")
        items = store.delete_difficulty(mode, name)
        if items is None:
            return error(404, "未找到指定的自定义难度。", "DIFFICULTY_NOT_FOUND")
        return json_response({"items": items})

    @api
    async def export_difficulties(request: web.Request) -> web.Response:
        mode, name = request.query.get("mode"), request.query.get("name")
        if (mode is not None or name is not None) and (mode not in difficulties.MODES or not name):
            raise ValueError("导出单条预设时须同时填写有效的 mode 和 name。")
        items = store.difficulty_presets()
        if mode is not None:
            items = [item for item in items if item["Mode"] == mode and item["Name"] == name]
            if not items:
                return error(404, "未找到指定的自定义难度。", "DIFFICULTY_NOT_FOUND")
        return web.Response(
            text=json.dumps(difficulties.document(items), ensure_ascii=False, indent=2) + "\n",
            content_type="application/json",
            charset="utf-8",
            headers={**NO_STORE, "Content-Disposition": f'attachment; filename="{difficulties.DOWNLOAD_NAME}"'},
        )

    @api
    async def install(request: web.Request) -> web.Response:
        # 带 ?path= 时只校验候选目录，不写盘、不改变已保存路径（OptionsDialog.cs:66-72）
        return json_response(store.install(request.query.get("path") or None))

    app.router.add_get("/api/health", health)
    app.router.add_get("/api/sessions", create_session)
    app.router.add_get("/api/sessions/active", active_session)
    app.router.add_post("/api/sessions", create_session)
    # 旧版明文解锁接口全部停用（留着路由只为给出明确的中文错误，绝不解锁）。
    app.router.add_post("/api/progression/unlock", console_locked)
    app.router.add_get("/api/progression", progression)
    app.router.add_post("/api/console/command", console_command)
    app.router.add_get("/api/journeys", journeys)
    app.router.add_get("/api/journeys/{id}/slots", slots)
    app.router.add_post("/api/journeys", create_journey)
    app.router.add_post("/api/journeys/import", import_journey)
    app.router.add_get("/api/journeys/{id}/export", export_journey, allow_head=False)
    app.router.add_patch("/api/journeys/{id}", rename_journey)
    app.router.add_delete("/api/journeys/{id}", delete_journey)
    app.router.add_get("/api/install", install)
    app.router.add_get("/api/config/{file}", get_config)
    app.router.add_put("/api/config/{file}", put_config)
    app.router.add_get("/api/experiments/dehaka", dehaka_lab_status)
    app.router.add_get("/api/experiments/stukov", stukov_lab_status)
    app.router.add_post("/api/experiments/dehaka", console_locked)
    app.router.add_post("/api/experiments/stukov", console_locked)
    app.router.add_get("/api/experiments/abathur", abathur_lab)
    app.router.add_post("/api/experiments/abathur", abathur_lab)
    app.router.add_put("/api/difficulties/preset", save_difficulty)
    app.router.add_delete("/api/difficulties/preset", delete_difficulty)
    app.router.add_post("/api/difficulties/resolve", resolve_difficulty)
    app.router.add_post("/api/difficulties/import", import_difficulties)
    app.router.add_get("/api/difficulties/export", export_difficulties)
    app.router.add_get("/api/sessions/{sid}/frames", frames)
    app.router.add_post("/api/sessions/{sid}/actions", action)
    app.router.add_delete("/api/sessions/{sid}", delete_session)

    dist = layout.dist_dir()
    assets = layout.assets_dir()
    runtime = layout.portable_root() / "Runtime"
    audio_aliases = asset_aliases(dist / "audio")
    stage_aliases = asset_aliases(dist / "commander-stage")
    asset_fallback = (assets, asset_aliases(assets))
    runtime_prefix = os.path.normcase("Archipelago/slay_assets/")
    bundled_assets = runtime / "Archipelago" / "slay_assets"
    bundled_asset_fallback = (bundled_assets, asset_aliases(bundled_assets))
    runtime_aliases = {runtime_prefix + key: value for key, value in bundled_asset_fallback[1].items()}
    theme = layout.theme_dir()
    theme_fallback = (theme, asset_aliases(theme))
    # Dist aliases refer to this package's Theme, including when SLAY_PORTABLE_ROOT is overridden.
    bundled_theme = layout.REPO_RUNTIME / "Theme"
    stage = dist / "commander-stage"
    stage_local_aliases = asset_aliases(stage / "v1")
    stage_local_fallback = (stage / "v1", {os.path.normcase("v1/") + key: value
                                          for key, value in stage_local_aliases.items()})

    app.router.add_get("/", lambda r: serve(dist, "index.html"))
    # 前端产物在 dist/static（vite 的 assetsDir），/static/<file> 要落到那一层
    app.router.add_get("/static/{tail:.*}", lambda r: serve(dist / "static", r.match_info["tail"]))
    app.router.add_get("/theme/{tail:.*}", lambda r: serve(theme, r.match_info["tail"], theme_fallback))
    # 3D 页面（stage.html / scene.html）的 importmap 写的是大写 /Theme/…；
    # 没有这条时它会掉进 SPA 回退拿到 index.html，浏览器报 "expected JavaScript module, got text/html"。
    # 走同一条 serve：文件在就给，不在就 404，让宿主进兜底。
    app.router.add_get("/Theme/{tail:.*}", lambda r: serve(theme, r.match_info["tail"], theme_fallback))
    # 预处理后的音频（scripts/prepare-audio.py → public/audio）：PCM s16le，浏览器直接吃
    app.router.add_get("/audio/{tail:.*}", lambda r: serve(dist / "audio", r.match_info["tail"],
                                                          (bundled_theme / "Music", audio_aliases)))
    # 指挥官 3D 舞台资产包（public/commander-stage → dist/commander-stage）。不挂这条的话 stage.html 会掉进
    # SPA 回退拿到 index.html，舞台页永远起不来（和上面 /Theme/、/Runtime/ 是同一类坑）。
    app.router.add_get("/commander-stage/{tail:.*}", lambda r: serve(
        stage, r.match_info["tail"], stage_local_fallback, (bundled_theme / "Commanders", stage_aliases)))
    # 运行时数据（3D 预览的 manifest 等）在 <root>/Runtime 下，基线用 runtime.Ap 直接读。
    # 不挂这条的话请求会掉进 SPA 回退拿到 index.html，前端 JSON.parse 抛 "Unexpected token '<'"。
    app.router.add_get("/Runtime/{tail:.*}", lambda r: serve(runtime, r.match_info["tail"], (bundled_assets, runtime_aliases)))
    # HomeMenu.cs:34 的版本号：根目录的 VERSION.txt（不经过 SPA 回退，否则拿到的是 index.html）
    app.router.add_get("/VERSION.txt", lambda r: serve(dist, "VERSION.txt"))
    wiki = bundled_assets / "wiki"
    wiki_aliases = {key.removeprefix(os.path.normcase("wiki/")): value
                    for key, value in bundled_asset_fallback[1].items()
                    if key.startswith(os.path.normcase("wiki/"))}
    app.router.add_get("/assets/wiki/{tail:.*}", lambda r: serve(wiki, r.match_info["tail"], (bundled_assets, wiki_aliases)))
    app.router.add_get("/assets/{tail:.*}", lambda r: serve(assets, r.match_info["tail"], asset_fallback))
    # SPA 回退：前端 BrowserRouter 的深链（/session/x/route）交给 index.html。
    # /api、/static、/theme、/assets 的未知路径返回 404，不进入回退分支。
    async def spa(request: web.Request) -> web.Response:
        if request.match_info["tail"].split("/", 1)[0] in ("api", "static", "theme", "assets"):
            raise web.HTTPNotFound()
        return await serve(dist, "index.html")

    app.router.add_get("/{tail:.*}", spa)

    async def cleanup(_: web.Application) -> None:
        await pool.close_all()

    app.on_startup.append(pool.start_reaper)
    app.on_shutdown.append(cleanup)
    return app


def asset_aliases(root: Path) -> dict[str, str]:
    """Load the optional, per-tree manifest created by package-release.py."""
    manifest = root / ".asset-aliases.json"
    if not manifest.is_file():
        return {}
    aliases = json.loads(manifest.read_text(encoding="utf-8"))
    return {os.path.normcase(key): value for key, value in aliases.items()}


def static_target(root: Path, relative: str) -> Path:
    """Both the requested and canonical paths must stay inside their own roots."""
    target = (root / relative).resolve()
    if not target.is_relative_to(root.resolve()) or target.name == ".asset-aliases.json":
        raise web.HTTPNotFound()
    return target


async def serve(root: Path, relative: str, *fallbacks: tuple[Path, dict[str, str]]) -> web.Response:
    relative = relative.replace(BACKSLASH, "/")
    target = static_target(root, relative)
    if not target.is_file():
        for canonical_root, aliases in fallbacks:
            if canonical := aliases.get(os.path.normcase(relative)):
                target = static_target(canonical_root, canonical)
                break
    if not target.is_file():
        raise web.HTTPNotFound()
    # Serve in place for relative imports. Use the file's MIME even for historical PNG URLs.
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
