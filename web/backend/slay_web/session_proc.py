"""真实模式：原样启动 session.py，把它的 JSON 行桥到 WebSocket。

session.py 在**项目根**（它导入同目录的 shop/inventory/facility/…），
依赖的 Archipelago 引擎与 slay_*.py 在 Runtime/Archipelago，所以：
  cwd = Runtime/Archipelago，PYTHONPATH 同时含 RUNTIME 与根目录。
session.py 自己把 stdout 让给协议（其余输出走 stderr），这里不需要解析技巧。

Runner 管着这一个会话子进程：generate/load_save 成功后换 run 目录 = 关旧进程
（stdin EOF 让它走自己的 finally，优雅收掉本地 MultiServer）再起新进程。
session.py 的 run 目录是 argv 绑定的、进程内没有重新 initialize 的入口，
所以换代比重造 env 小。
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
from pathlib import Path

from .hub import Hub
from .paths import PYTHON, ROOT, RUNTIME


def _python() -> str:
    return str(PYTHON) if PYTHON.is_file() else sys.executable


ENTRY = Path(__file__).resolve().with_name("entry.py")


def command(run_dir: Path, checkpoint: str | None) -> list[str]:
    args = [_python(), "-X", "utf8", str(ENTRY), str(run_dir)]
    if checkpoint:
        args.append(checkpoint)
    return args


def environment() -> dict[str, str]:
    env = dict(os.environ)
    path = os.pathsep.join([str(RUNTIME), str(ROOT)])
    env["PYTHONPATH"] = path + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.update(SLAY_PORTABLE_ROOT=str(ROOT), PYTHONIOENCODING="utf-8", SLAY_DESKTOP_RUN="1")
    # ModuleUpdate.update() 的官方开关：跳过 pip 依赖检查。缺 cython 时它会在 stdin 上
    # 等「按回车安装」而永久挂住，或尝试联网装包（见 ModuleUpdate.py:20-25）。
    env["SKIP_REQUIREMENTS_UPDATE"] = "1"
    env.pop("KIVY_HOME", None)
    return env


class Runner:
    """单个会话子进程；switch() 让它优雅退出后换到新 run 目录。"""

    def __init__(self, hub: Hub, queue: asyncio.Queue[dict], shutdown_timeout: float = 45.0) -> None:
        self.hub = hub
        self.queue = queue
        self.shutdown_timeout = shutdown_timeout
        self.proc: asyncio.subprocess.Process | None = None
        self._target: tuple[Path, str | None] | None = None
        self._wake = asyncio.Event()
        self._closing = False

    async def switch(self, run_dir: Path, checkpoint: str | None = None) -> None:
        self._target = (Path(run_dir), checkpoint)
        self._wake.set()

    async def stop(self) -> bool:
        """软关闭当前会话：关 stdin 让 session.py 走自己的 finally（收掉本地 MultiServer），不 kill。

        没有运行中的会话时返回 False —— 调用方给一句 notice，不算错误。
        返回 True 时子进程已经退出，serve() 回到等待里，下一条 switch 照常换代。

        shortcut: 换代进程起来前的那几十毫秒里 proc 还是 None，这次关闭会被当成「没有会话」；
        玩家再点一次即可。要收紧就让 _cycle 起进程后复查一个「关闭待办」标志。
        """
        proc = self.proc
        if proc is None or proc.returncode is not None:
            return False
        self._closing = True
        await self._close_stdin(proc)
        await self._await_exit(proc)
        return True

    async def serve(self, run_dir: Path | None = None, checkpoint: str | None = None) -> None:
        """起会话并守住队列；会话自然结束后保持空闲，等下一条 switch。"""
        if run_dir is not None:
            await self.switch(run_dir, checkpoint)
        pump_in = asyncio.create_task(self._pump_in())
        try:
            while True:
                await self._wake.wait()
                self._wake.clear()
                target, self._target = self._target, None
                if target is not None:
                    await self._cycle(*target)
        finally:
            pump_in.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await pump_in
            await self._stop()

    async def _cycle(self, run_dir: Path, checkpoint: str | None) -> None:
        proc = await asyncio.create_subprocess_exec(
            *command(run_dir, checkpoint),
            cwd=str(RUNTIME),
            env=environment(),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=None,          # 日志直接落到终端，便于看到 SC2/AP 的原始输出
        )
        assert proc.stdout and proc.stdin
        self.proc = proc
        # 新会话起来了：清空「idle 下已提示过的动作」，否则下一段 idle 里这些动作会重新静默。
        type(self)._idle_notified = set()
        out = asyncio.create_task(self._pump_out(proc))
        exited = asyncio.create_task(proc.wait())
        switched = asyncio.create_task(self._wake.wait())
        await asyncio.wait({exited, switched}, return_when=asyncio.FIRST_COMPLETED)
        next_target = self._target is not None
        if not exited.done() or next_target:
            await self._close_stdin(proc)
            await self._await_exit(proc)
        await out
        self.proc = None
        closing, self._closing = self._closing, False
        for task in (exited, switched):          # 没赢的那一只不能留着等点
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        if not next_target and not closing:      # 用户主动关闭不算「会话报错结束」
            # 退出码区分正常结束与崩溃：close 动作是 session.py 自己返回（退出码 0），
            # 以前也发 error，前端把整页打成错误页（sm-frontend 的 E2）。
            if proc.returncode:
                await self.hub.broadcast({"event": "error",
                                          "message": f"会话异常结束（退出码 {proc.returncode}）。"})
            else:
                await self.hub.broadcast({"event": "notice", "message": "旅程已结束。"})

    async def _pump_out(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stdout
        while line := await proc.stdout.readline():
            text = line.decode("utf-8", "replace").strip()
            if not text:
                continue
            try:
                frame = json.loads(text)
            except ValueError:
                print(f"[session] {text}")
                continue
            await self.hub.broadcast(frame)

    # 每个 action 各自只提示一次（同一句文案）。用 set 而不是单个字符串：
    # 单值会让「第一个动作拿到提示、其后 48 个一个字节都不回」（实测 sm-actions 报的 P0）。
    # 换代起进程后 clear()，见 _cycle。
    _idle_notified: set[str] = set()

    async def _pump_in(self) -> None:
        while True:
            frame = await self.queue.get()
            proc = self.proc
            if proc is None or proc.stdin is None or proc.returncode is not None:
                # idle（桌面入口不预载会话）时没有子进程可转发：不吭声会让界面「点了没反应」
                # （面板由帧推导，50 个动作会永远等帧）。回一条 notice，同一句只发一次。
                action = frame.get("action")
                if action and action != "close":     # 退出不需要回声
                    if action not in self._idle_notified:
                        self._idle_notified.add(action)
                        await self.hub.broadcast({"event": "notice",
                                                  "message": "还没有旅程：请先「开始新的冒险」或「读取旅程」。"})
                continue
            try:
                proc.stdin.write((json.dumps(frame, ensure_ascii=False) + "\n").encode())
                await proc.stdin.drain()
            except (BrokenPipeError, ConnectionResetError, RuntimeError):
                pass

    @staticmethod
    async def _close_stdin(proc: asyncio.subprocess.Process) -> None:
        if proc.stdin is None or proc.stdin.is_closing():
            return
        proc.stdin.close()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(proc.stdin.wait_closed(), 5)

    async def _await_exit(self, proc: asyncio.subprocess.Process) -> None:
        try:
            await asyncio.wait_for(proc.wait(), self.shutdown_timeout)
            return
        except asyncio.TimeoutError:
            pass
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(proc.wait(), 10)

    async def _stop(self) -> None:
        proc = self.proc
        if proc is None:
            return
        await self._close_stdin(proc)
        await self._await_exit(proc)
        self.proc = None
