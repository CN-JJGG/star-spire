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
        """fixture 模式下用一个最小模拟器应答动作。

        原先只认 close/refresh，「点星图节点 → 无响应」「买完不回星图」——
        现象与功能故障相同，实际原因是回放脚本不对动作作出反应。
        这里按 event 建索引，把每个动作映射到脚本里对应的那一帧。
        """
        kind = action.get("action")
        if kind == "close":
            asyncio.ensure_future(self._finish())
            return
        by_event: dict[str, list[dict]] = {}
        for frame in self._replay:
            by_event.setdefault(str(frame.get("event")), []).append(frame)

        def first(event: str) -> dict | None:
            frames = by_event.get(event) or []
            return frames[0] if frames else None

        def last(event: str) -> dict | None:
            frames = by_event.get(event) or []
            return frames[-1] if frames else None

        def for_commander(event: str) -> dict | None:
            """回放脚本里每个指挥官各有一条 facility 帧：要挑**这一局那个指挥官**的，
            否则玩家点一次设施就会收到其他指挥官的快照（dehaka 会连带触发进化腔入口）。"""
            frames = by_event.get(event) or []
            route = last("route") or {}
            want = route.get("commander")
            for frame in frames:
                if frame.get("commander") == want:
                    return frame
            return frames[-1] if frames else None

        if kind == "select":
            frame = first("choices")
        elif kind == "preview":
            # session.py：preview 回的是 briefing（带 preview:true），不是 choices
            frame = first("briefing")
        elif kind in ("choose", "reward", "collect", "bounty_accept"):
            frame = first("route")
        elif kind == "inventory":
            frame = first("inventory")
        elif kind == "shop":
            frame = first("shop")
        elif kind == "facility":
            frame = for_commander("facility")
        elif kind == "mengsk_fiscal":
            frame = first("mengsk_fiscal")
        elif kind == "mengsk_policy":
            frame = first("mengsk_policy")
        elif kind in ("primal", "primal_open", "primal_edit"):
            # 进化腔按 visit 认帧（前端自己生成 visit，回放脚本里那条是录制时的旧值），
            # 所以回放时把这一局的 visit 盖回去；primal_close 不回帧。
            base = first("primal")
            frame = dict(base) if base is not None else None
            if frame is not None and action.get("visit"):
                frame["visit"] = action["visit"]
        elif kind == "launch":
            frame = first("briefing")
        elif kind == "refresh":
            frame = first("route")
        elif kind == "save_prompt":
            frame = {"event": "save_prompt", "name": "第 4 层 · 玛萨拉"}
        elif kind == "save_slot":
            frame = {"event": "notice", "message": "已保存旅程进度　" + str(action.get("name") or "")}
        elif kind == "console":
            text = str(action.get("text") or "").strip()
            frame = {"event": "console", "message": f"> {text}" if text else "> "}
        else:
            frame = None
        if frame is not None:
            self.push(dict(frame))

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
