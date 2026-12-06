"""离线模式：把 frontend/src/fixtures/*.json 当作后端回放。

与前端 VITE_FIXTURES=1 用同一批文件，避免两套假数据走偏。
"""
from __future__ import annotations

import asyncio
import json

from .hub import Hub
from .paths import FIXTURES

# action -> 回放哪一帧（只覆盖已有 fixture 的房间，其余静默）
RESPONSES: dict[str, str] = {
    "shop": "shop", "buy": "shop", "refresh": "shop", "reroll_shop": "shop",
    "shop_service": "shop", "lock_tech": "shop_locked", "developer_shop": "developer_shop", "developer_buy": "developer_shop",
    "inventory": "inventory", "use_material": "inventory", "discard_material": "inventory",
    "facility": "facility", "facility_buy": "facility", "allocate": "facility",
    "mengsk_fiscal": "mengsk", "mengsk_slider": "mengsk", "mengsk_policy": "mengsk", "mengsk_slot": "mengsk",
    "primal_open": "primal", "primal_edit": "primal",
    "select": "route", "sector": "route", "set_free_select": "route_free", "preview": "briefing_preview", "event_detail": "event_detail",
    "launch": "briefing", "choose": "choices", "reward": "reward", "stored": "choices", "collect": "choices",
    "save_prompt": "save_prompt", "save_slot": "save_done",
    "effects": "effects",
    # 空文本的 console = 只要命令表（帮助弹窗），离线也能看到参数签名
    "console": "console_help",
}


def load(name: str) -> dict | None:
    path = FIXTURES / f"{name}.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text("utf-8"))
    except ValueError as exc:
        print(f"[fixtures] 坏帧 {path.name}: {exc}")
        return None


async def run(hub: Hub, queue: asyncio.Queue[dict]) -> None:
    """先推一轮快照，然后按队列里的 action 回放。"""
    async def push(name: str) -> None:
        frame = load(name)
        if frame:
            await hub.broadcast(frame)

    # 设置类动作没有快照帧（安装目录走 HTTP 端点），离线模式静默即可，别刷「未接入」。
    silent = {"set_developer_mode", "set_developer_events", "set_developer_skip_battles"}
    for name in ("route",):
        await push(name)
    while True:
        command = await queue.get()
        action = str(command.get("action", ""))
        if action in silent:
            continue
        if action == "close":
            await hub.broadcast({"event": "notice", "message": "离线模式：会话保持连接。"})
            continue
        target = RESPONSES.get(action)
        if target:
            await push(target)
        else:
            await hub.broadcast({"event": "notice", "message": f"离线模式未接入：{action}"})
