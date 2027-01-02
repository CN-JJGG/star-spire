"""一局会话：子进程 + 帧缓冲 + 长轮询唤醒。"""
from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import queue
import subprocess
import threading
import time
import uuid
from pathlib import Path

from . import layout, process

BUFFER_LIMIT = 5000
SHUTDOWN_TIMEOUT = 120
TERMINATE_TIMEOUT = 1
KILL_TIMEOUT = 2
DRAIN_TIMEOUT = 3
PENDING_ACTIONS = 64
# 启动等待：进程完全没有输出时按 60 秒判定；确认有输出/在工作后最多等 240 秒。
STARTUP_IDLE_TIMEOUT = 60.0
STARTUP_WORKING_TIMEOUT = 240.0
_CLOSE = '{"action":"close"}\n'
# 瞬时帧仅在生成时对在线客户端有效；新接入的客户端回放状态快照时不含这些帧，避免重复弹出提示或浮窗。
SNAPSHOT_SKIP = frozenset({
    "notice", "error", "event_detail", "settlement", "save_prompt",
    "primal_error", "launch", "closed", "acquired",
})


class Closed(Exception):
    pass


class Busy(Exception):
    pass


class Superseded(Exception):
    """会话已移交给新的客户端窗口。"""


class Session:
    def __init__(self, sid: str, run_id: str, run_dir: Path | None, slot: str | None, fixtures: bool,
                 *, resume_key: str | None = None, on_frame=None) -> None:
        self.sid, self.run_id, self.slot = sid, run_id, slot
        self.run_dir = run_dir
        self.fixtures = fixtures
        self.resume_key = resume_key
        self.on_frame = on_frame
        self.last_activity = time.monotonic()
        self.pending_polls = 0
        self.frames: list[dict] = []
        self.latest: dict[str, dict] = {}   # 每种 event 的最近一帧（最久未更新的在前）
        self.next = 0                       # 下一帧的 seq；只增不减
        self.closed = False
        self.code: int | None = None
        self.changed = asyncio.Event()
        self.proc: subprocess.Popen | None = None
        self._input: queue.Queue[str | None] = queue.Queue(PENDING_ACTIONS + 1)
        self._input_closed = threading.Event()
        self._readers: list[asyncio.Future] = []
        self._exited = asyncio.Event()
        self._watcher: asyncio.Task | None = None
        self._shutdown: asyncio.Task[int | None] | None = None
        self.shutdown_timed_out = False
        self.startup_output = False
        self.startup_ready = False
        self.startup_timed_out = False
        self._startup_started = 0.0
        self._startup_watch: asyncio.Task | None = None
        self._replay = _load_fixture(run_dir) if fixtures and run_dir else []

    # ---- 帧 ----
    def push(self, frame: dict) -> None:
        if self.closed:
            return
        self.frames.append(frame)
        del self.frames[: max(0, len(self.frames) - BUFFER_LIMIT)]
        event = frame.get("event")
        if self._startup_started and isinstance(event, str) and event not in ("loading", "console"):
            self.startup_ready = True
        if isinstance(event, str):
            self.latest.pop(event, None)
            self.latest[event] = frame
        self.next += 1
        if self.on_frame is not None and not self.fixtures:
            try:
                self.on_frame(frame)
            except Exception:
                # 进度记录失败不能拖垮帧转发（结算画面照常显示，下次通关会再记）。
                import logging
                logging.getLogger(__name__).exception("Frame observer failed")
        self.changed.set()
        self.changed = asyncio.Event()

    def read(self, after: int) -> list[dict]:
        # 缓冲满时丢掉最旧的帧，但 seq 不回退：after 落在丢失区之前就从现有最早的帧开始。
        return self.frames[max(after - (self.next - len(self.frames)), 0):]

    def acknowledge(self, after: int) -> None:
        """释放客户端已确认读取的帧（after 为本次轮询使用的游标）。

        after 表示客户端已处理到的帧位置，seq ≤ after 的帧不会再被读取。
        稳态下缓冲仅保留未读取的帧，并以 BUFFER_LIMIT 为上限。
        """
        base = self.next - len(self.frames)
        drop = min(len(self.frames), max(0, after - base))
        if drop:
            del self.frames[:drop]

    def snapshot(self) -> list[dict]:
        """返回当前状态快照：每种事件保留最近一帧，按最近更新顺序排列。

        刷新页面或新开窗口接入时用于重建前端状态。帧缓冲中已确认的帧会被
        acknowledge 释放，但界面仍需恢复当前屏幕与资源数据。
        """
        return [frame for event, frame in self.latest.items() if event not in SNAPSHOT_SKIP]

    def authorize(self, key: str | None) -> None:
        """带续接键的请求须与会话当前的续接键一致，否则视为已被新窗口接管。"""
        if key is not None and not (self.resume_key is not None and hmac.compare_digest(self.resume_key, key)):
            raise Superseded()

    def hand_over(self, resume_key: str | None) -> None:
        """将会话移交给接续的客户端（刷新后的页面或新开的前端窗口）。"""
        self.resume_key = resume_key
        self.touch()

    async def poll(self, after: int, timeout: float) -> list[dict]:
        if not self.fixtures and after == 0 and self.next > 0:
            # 新接入的客户端：直接返回状态快照，不重放历史帧，避免瞬时帧重复生效。
            self.touch()
            return self.snapshot()
        self.acknowledge(after)
        frames = self.read(after)
        if not self.closed:
            self.touch()
            if not frames:
                self.pending_polls += 1
                try:
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(self.changed.wait(), timeout)
                finally:
                    self.pending_polls -= 1
                    self.touch()
                frames = self.read(after)
        if self.closed and not frames:
            raise Closed()
        return frames

    # ---- 生命周期 ----
    async def start(self) -> None:
        if self._shutdown is not None:
            raise Closed()
        if self.fixtures:
            for frame in self._replay:
                self.push(frame)
            return
        args = [str(self.run_dir)] + ([self.slot] if self.slot else [])
        self._startup_started = time.monotonic()
        self.startup_output = False
        self.startup_ready = False
        self.startup_timed_out = False
        proc = self.proc = process.start("session.py", args, capture=True)
        for stream, protocol in ((proc.stdout, True), (proc.stderr, False)):
            self._readers.append(self._read_pipe(stream, protocol))
        threading.Thread(target=self._write_pipe, args=(proc.stdin,), daemon=True).start()
        self._watcher = asyncio.create_task(self._watch_process(proc))
        self._startup_watch = asyncio.create_task(self._watch_startup(proc))

    def _read_pipe(self, stream, protocol: bool) -> asyncio.Future:
        loop = asyncio.get_running_loop()
        drained = loop.create_future()
        slots = threading.Semaphore(32)

        def publish(frame: dict) -> None:
            try:
                self.push(frame)
            finally:
                slots.release()

        def read() -> None:
            # A descendant may keep an inherited pipe open after the child exits.
            # A daemon reader avoids making asyncio's executor teardown wait for that EOF.
            with contextlib.suppress(OSError, ValueError, RuntimeError), stream:
                for raw in stream:
                    raw = raw.strip() if protocol else raw.rstrip()
                    if protocol and not raw:
                        continue
                    if raw and self._startup_started:
                        self.startup_output = True
                    frame = None
                    if protocol:
                        with contextlib.suppress(ValueError, RecursionError):
                            frame = json.loads(raw)
                    if not isinstance(frame, dict) or "event" not in frame:
                        frame = {"event": "console", "message": raw}
                    slots.acquire()
                    loop.call_soon_threadsafe(publish, frame)
                    if self.closed:
                        break
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(drained.set_result, None)

        threading.Thread(target=read, daemon=True).start()
        return drained

    def _write_pipe(self, stream) -> None:
        with contextlib.suppress(OSError, ValueError), stream:
            while (line := self._input.get()) is not None:
                stream.write(line)
                stream.flush()
                if line == _CLOSE:
                    break
        self._input_closed.set()

    def _fail_startup(self, message: str) -> None:
        if self.closed or self.startup_timed_out:
            return
        self.startup_timed_out = True
        self.startup_ready = True
        self.push({"event": "error", "message": message})
        proc = self.proc
        if proc is not None and proc.poll() is None:
            with contextlib.suppress(OSError):
                proc.kill()

    async def _watch_startup(self, proc: subprocess.Popen) -> None:
        while not self.closed and not self.startup_ready:
            if proc.poll() is not None:
                return
            elapsed = time.monotonic() - self._startup_started
            if not self.startup_output:
                if elapsed >= STARTUP_IDLE_TIMEOUT:
                    self._fail_startup(
                        f"读取旅程超时：启动 {int(STARTUP_IDLE_TIMEOUT)} 秒内没有任何输出，已关闭本次会话。"
                    )
                    return
            elif elapsed >= STARTUP_WORKING_TIMEOUT:
                self._fail_startup(
                    f"读取旅程超时：已等待 {int(STARTUP_WORKING_TIMEOUT)} 秒仍未完成，已关闭本次会话。"
                )
                return
            await asyncio.sleep(0.1)

    async def _watch_process(self, proc: subprocess.Popen) -> None:
        while proc.poll() is None:
            await asyncio.sleep(0.05)
        self._exited.set()
        with contextlib.suppress(queue.Full):  # A full queue already contains the close command.
            self._input.put_nowait(None)
        await asyncio.wait(self._readers, timeout=DRAIN_TIMEOUT)
        self._finish(proc.returncode)

    def _finish(self, code: int | None) -> None:
        if self.closed:
            return
        self.code = code
        self.push({"event": "closed", "code": code})
        self.closed = True
        if self._startup_watch is not None:
            self._startup_watch.cancel()
            self._startup_watch = None

    @property
    def accepting(self) -> bool:
        return (not self.closed and self._shutdown is None and not self._input_closed.is_set()
                and (self.proc is None or self.proc.poll() is None))

    def touch(self) -> None:
        self.last_activity = time.monotonic()

    def send(self, action: dict) -> None:
        if not self.accepting:
            raise Closed()
        if action.get("action") == "close":
            self.begin_shutdown()
        elif self.fixtures:
            self._fixture_action(action)
        else:
            assert self.proc is not None
            if self._input.qsize() >= PENDING_ACTIONS:
                raise Busy()
            self._input.put_nowait(json.dumps(action, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.touch()

    def _fixture_action(self, action: dict) -> None:
        """fixture 模式下用一个最小模拟器应答动作。

        原先只认 close/refresh，「点星图节点 → 无响应」「买完不回星图」——
        现象与功能故障相同，实际原因是回放脚本不对动作作出反应。
        这里按 event 建索引，把每个动作映射到脚本里对应的那一帧。
        """
        kind = action.get("action")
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

    def begin_shutdown(self) -> asyncio.Task[int | None]:
        if self._shutdown is None:
            self._shutdown = asyncio.create_task(self._close())
        return self._shutdown

    async def kill(self) -> int | None:
        """Disconnecting an HTTP caller must not cancel the shared cleanup."""
        await asyncio.shield(self.begin_shutdown())
        return self.code

    async def _close(self) -> int | None:
        if self.closed:
            return self.code
        proc, watcher = self.proc, self._watcher
        if proc is None:
            self._finish(0)
            return self.code
        assert watcher is not None
        if proc.poll() is None:
            self._input.put_nowait(_CLOSE)
            try:
                await asyncio.wait_for(self._exited.wait(), SHUTDOWN_TIMEOUT)
            except TimeoutError:
                if proc.poll() is None:
                    self.shutdown_timed_out = True
                    for stop, timeout in ((proc.terminate, TERMINATE_TIMEOUT), (proc.kill, KILL_TIMEOUT)):
                        with contextlib.suppress(OSError):
                            stop()
                        try:
                            await asyncio.wait_for(self._exited.wait(), timeout)
                            break
                        except TimeoutError:
                            pass
        if proc.poll() is None:
            return None  # Keep watching; the child may still hold the save lock.
        await watcher
        return self.code


def _load_fixture(run_dir: Path) -> list[dict]:
    source = run_dir / "fixture.jsonl"
    if not source.is_file():
        source = layout.fixtures_dir() / "session.jsonl"
    return [json.loads(line) for line in source.read_text("utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("//")]


def new_id(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"
