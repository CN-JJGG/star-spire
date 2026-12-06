"""练习模式：把当前旅程的状态抄进一个临时 run 目录，用 --developer-play 起一个独立会话重打一关。

Kivy 侧没有练习入口：全仓只有 slay_free_select.play_copy(:24-49) 会带 --developer-play 起子进程，
而且要求旅程开着开发者「自由选关」(:85-86)；session.py:379 认的正是这个参数。Web 之前也只有
开发者房间的「窗口化试玩」能走到它。这里把它做成普通动作：副本 run.json 直接置真
developer_free_select（只改临时副本，不动原旅程），所以不需要先开开发者开关。
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

# 三个文件与 play_copy 抄的是同一份（slay_free_select.py:29-30），不然子进程连不上自己的本地服务端。
COPY_FILES = ("manifest.json", "run.json", "seed.zip")


async def pump(proc, emit) -> None:
    """搬子进程的帧：notice/error 原样转给界面，practice_done（slay_free_select.py:129）收尾。"""
    assert proc.stdout
    try:
        while line := await proc.stdout.readline():
            try:
                message = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                continue                    # 非协议行（引擎日志）不进界面，与 session_proc._pump_out 同一处理
            event = message.get("event")
            if event == "practice_done":
                emit("notice", message="练习结束，已返回旅程。")
                break
            if event in ("notice", "error") and message.get("message"):
                emit("notice", message=str(message["message"]))
    finally:
        if proc.stdin is not None and not proc.stdin.is_closing():
            proc.stdin.close()              # 关 stdin = 让子进程走自己的 finally 收尾
        await proc.wait()


def prepare(run: Path, ctx, mid: int, windowed: bool, temp: Path) -> None:
    """practice.json 的五个字段就是 play_local 读的（slay_free_select.py:76-104）。"""
    for name in COPY_FILES:
        shutil.copyfile(run / name, temp / name)
    config = json.loads((temp / "run.json").read_text("utf-8"))
    config["developer_free_select"] = True
    (temp / "run.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    (temp / "slay_state.json").write_text(json.dumps(ctx.slay_state), encoding="utf-8")
    request = dict(mission=mid, physical=None, windowed=windowed,
                   checked=list(ctx.checked_locations), items=list(ctx.items_received))
    (temp / "practice.json").write_text(json.dumps(request), encoding="utf-8")


def child_command(temp: Path) -> list[str]:
    """与 slay_free_select.play_copy(:35-36) 同一条命令：同一个解释器、同一个入口脚本。"""
    return [sys.executable, "-X", "utf8", str(Path(sys.argv[0]).resolve()), str(temp), "--developer-play"]


def practice(env, payload):
    command = payload
    mid = command.get("mission")
    windowed = bool(command.get("windowed"))
    if env.running():
        env.emit("notice", message="关卡进行中，无法开始练习。")
        return
    if getattr(env, "practice_task", None) is not None and not env.practice_task.done():
        env.emit("notice", message="已有一次练习在进行，请等它结束。")
        return
    if not env.rules.state_ready(env.ctx):
        env.emit("notice", message="旅程尚未载入完成，请稍后再试。")
        return
    if type(mid) is not int or mid not in env.ctx.mission_id_to_location_ids:
        env.emit("notice", message="该关卡不在本旅程的任务表里，无法练习。")
        return

    async def play() -> None:
        with tempfile.TemporaryDirectory(prefix="sc2-practice-") as folder:
            temp = Path(folder)
            try:
                prepare(env.run, env.ctx, mid, windowed, temp)
                proc = await asyncio.create_subprocess_exec(
                    *child_command(temp),
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                env.emit("notice", message=f"无法开始练习：{exc}")
                return
            await pump(proc, env.emit)

    env.emit("notice", message="正在启动练习：不推进旅程，胜利也不计入航线。")
    # shortcut: 会话退出时这只任务不被 session.py 的 finally 收（它只认自己的 practice_task），
    # 子会话靠 stdin EOF 自己收尾（slay_free_select.play_local:123）；要强杀再挂个 env 级取消。
    env.practice_task = asyncio.create_task(play())
