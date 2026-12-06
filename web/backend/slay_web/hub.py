"""帧的分发与回放：新客户端一上来就拿到最近的全量快照。"""
from __future__ import annotations

import asyncio
import json

from aiohttp import web

from .paths import SNAPSHOTS


class Hub:
    def __init__(self, recorder=None) -> None:
        self.clients: set[web.WebSocketResponse] = set()
        self.last: dict[str, dict] = {}
        self.port: int = 0
        self.recorder = recorder

    async def broadcast(self, frame: dict) -> None:
        event = frame.get("event", "")
        if self.recorder is not None:
            self.recorder.write(frame)
        if event in SNAPSHOTS:
            self.last[event] = frame
        if not self.clients:
            return
        payload = json.dumps(frame, ensure_ascii=False)
        dead = []
        for ws in self.clients:
            try:
                await ws.send_str(payload)
            except Exception:                     # 客户端已断开，不能影响其他人
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    async def replay(self, ws: web.WebSocketResponse) -> None:
        await ws.send_str(json.dumps({"event": "ready", "port": self.port}, ensure_ascii=False))
        for frame in list(self.last.values()):
            await ws.send_str(json.dumps(frame, ensure_ascii=False))


def read_actions(message: str) -> dict | None:
    try:
        frame = json.loads(message)
    except ValueError:
        return None
    return frame if isinstance(frame, dict) else None


async def send_line(writer, frame: dict) -> None:
    writer.write((json.dumps(frame, ensure_ascii=False) + "\n").encode())
    await writer.drain()
