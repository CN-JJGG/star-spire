"""一局会话：子进程 + 帧缓冲 + 长轮询唤醒。"""
from __future__ import annotations

import asyncio
import contextlib
import json
import subprocess
import uuid
from pathlib import Path

from . import layout, process

BUFFER_LIMIT = 5000


class Closed(Exception):
    pass


class Session:
    def __init__(self, sid: str, run_id: str, run_dir: Path | None, slot: str | None, fixtures: bool) -> None:
        self.sid, self.run_id, self.slot = sid, run_id, slot
        self.run_dir = run_dir
        self.fixtures = fixtures
        self.frames: list[dict] = []
        self.next = 0                       # 下一帧的 seq；只增不减
        self.closed = False
        self.code: int | None = None
        self.changed = asyncio.Event()
        self.proc: subprocess.Popen | None = None
        self._tasks: list[asyncio.Task] = []
        self._replay = _load_fixture(run_dir) if fixtures and run_dir else []

    # ---- 帧 ----
    def push(self, frame: dict) -> None:
        self.frames.append(frame)
        del self.frames[: max(0, len(self.frames) - BUFFER_LIMIT)]
        self.next += 1
        self.changed.set()
        self.changed = asyncio.Event()

    def read(self, after: int) -> list[dict]:
        # 缓冲满时丢掉最旧的帧，但 seq 不回退：after 落在丢失区之前就从现有最早的帧开始。
        return self.frames[max(after - (self.next - len(self.frames)), 0):]

    # ---- 生命周期 ----
    async def start(self) -> None:
        if self.fixtures:
            self._tasks.append(asyncio.create_task(self._play_fixture()))
            return
        args = [str(self.run_dir)] + ([self.slot] if self.slot else [])
        self.proc = process.start("session.py", args, capture=True)
        self._tasks = [asyncio.create_task(self._pump_stdout()), asyncio.create_task(self._pump_stderr())]

    async def _pump_stdout(self) -> None:
        proc = self.proc
        assert proc and proc.stdout
        while raw := await asyncio.to_thread(proc.stdout.readline):
            raw = raw.strip()
            if not raw:
                continue
            try:
                frame = json.loads(raw)
            except ValueError:
                frame = None
            if isinstance(frame, dict) and "event" in frame:
                self.push(frame)
            else:
                self.push({"event": "console", "message": raw})
        await self._finish()

    async def _pump_stderr(self) -> None:
        proc = self.proc
        assert proc and proc.stderr
        while raw := await asyncio.to_thread(proc.stderr.readline):
            # stdout 是协议，stderr 是日志；日志转成 console 帧（CommandDeck 要显示它）。
            self.push({"event": "console", "message": raw.rstrip()})

    async def _finish(self) -> None:
        if self.closed:
            return
        self.code = await asyncio.to_thread(self.proc.wait) if self.proc else 0
        self.closed = True
        self.push({"event": "closed", "code": self.code})

    async def _play_fixture(self) -> None:
        for frame in self._replay:
            self.push(frame)
        while not self.closed:
            await asyncio.sleep(3600)

    def send(self, action: dict) -> None:
        if self.closed:
            raise Closed()
        if self.fixtures:
            self._fixture_action(action)
            return
        proc = self.proc
        assert proc and proc.stdin
        with contextlib.suppress(OSError, ValueError):
            proc.stdin.write(json.dumps(action, ensure_ascii=False, separators=(",", ":")) + "\n")
            proc.stdin.flush()

    def _fixture_action(self, action: dict) -> None:
        kind = action.get("action")
        if kind == "close":
            asyncio.ensure_future(self._finish())
        elif kind == "refresh":
            for frame in self._replay:
                if frame.get("event") == "route":
                    self.push(frame)

    async def kill(self) -> None:
        """关会话：先发 close 让 session.py 自己收尾（等价 DELETE 语义），两秒不走就终止。"""
        if self.closed:
            return
        self.send({"action": "close"})
        if self.proc is not None:
            try:
                await asyncio.wait_for(asyncio.to_thread(self.proc.wait), 2)
            except TimeoutError:
                self.proc.terminate()
                await asyncio.to_thread(self.proc.wait)
        for task in self._tasks:
            task.cancel()
        await self._finish()


def _load_fixture(run_dir: Path) -> list[dict]:
    source = run_dir / "fixture.jsonl"
    if not source.is_file():
        source = layout.fixtures_dir() / "session.jsonl"
    return [json.loads(line) for line in source.read_text("utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("//")]


def new_id(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"
