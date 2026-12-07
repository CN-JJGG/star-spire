"""旅程生命周期：生成新旅程、关闭当前旅程、列出/装载已有 run 目录。

这些动作不进入会话进程（session.py 的 dispatch 表）：生成必须发生在目标 run 目录
存在之前，装载要换掉整个会话子进程的 argv（session.py 的 run 目录是 argv 绑定的），
关闭要走 Runner 的优雅停止（关 stdin 让 session.py 自己收尾），而不是给会话发命令。
server.py 在转发给会话之前用 handles() 拦下，成功后让 session_proc.Runner 换代。

放在 actions/ 下只是为了跟协议门禁对齐：check-protocol.py 把本目录当作 action 名的
真源；本模块没有 (env, payload) 处理器，也不在 actions/__init__.py 的 dispatch 表里。
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path

from .. import paths

# ModuleUpdate.py:20-25 的官方开关：跳过 pip 依赖检查。本机缺 cython 时那一步会在
# stdin 上等「按回车安装」永久挂住（或尝试联网装包），所以生成器与会话子进程都必须带上。
_REQUIREMENTS_ENV = "SKIP_REQUIREMENTS_UPDATE"
_REQUIRED_FILES = ("run.json", "seed.zip", "manifest.json")
_TAIL_LINES = 6
_GENERATION_LOCK = threading.Lock()


class JourneyError(Exception):
    """能直接给玩家看的失败原因。"""


class _Tail(logging.Handler):
    """收集生成器子进程打到 logging 的 stderr 行，失败时原样带给界面。"""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = record.getMessage().strip()
        except Exception:
            return
        if text:
            self.lines.append(text)
            del self.lines[:-_TAIL_LINES]


def _runtime_on_path() -> None:
    for path in (paths.RUNTIME, paths.ROOT, paths.APP):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))


def _launcher():
    _runtime_on_path()
    from worlds.sc2 import slay_launcher

    return slay_launcher


def handles(action) -> bool:
    """server.py 用它把旅程动作从转发给会话的队列里摘出来。"""
    return action in ("generate", "close_run", "load_save")


async def close_run(runner) -> bool:
    """软关闭当前旅程，回到「没有会话」的 idle 状态（之后可再 generate / load_save）。

    返回 False = 本来就没有运行中的会话：server.py 回一句 notice，不报错。
    """
    return await runner.stop()


def _generate_run(options: dict):
    """可替换的生成步骤（测试与其它生成器实现都从这里接）。"""
    return _launcher().generate_run(**options)


def generate(request):
    """按 generate.py 的契约生成一个 run，返回 run 目录的绝对路径。"""
    if not isinstance(request, dict):
        raise JourneyError("旅程配置缺失。")
    _runtime_on_path()
    try:
        from generate import generation_options

        options = generation_options(request)
    except ValueError as exc:                    # 真校验器给的中文原因
        raise JourneyError(str(exc) or "旅程配置无效。") from exc
    except (KeyError, TypeError) as exc:         # 缺字段 / 类型不对，KeyError 的 repr 不适合展示
        raise JourneyError("旅程配置无效。") from exc

    launcher = _launcher()
    save_name = str(options.get("save_name") or "").strip()
    if save_name:
        for _run_dir, manifest in launcher.list_runs():
            if str(manifest.get("save_name") or "") == save_name:
                raise JourneyError(
                    f"已存在同名旅程「{save_name}」。请从「读取存档」载入，或换一个名字。"
                )

    if not _GENERATION_LOCK.acquire(blocking=False):
        raise JourneyError("正在生成另一个旅程，请稍候。")
    tail = _Tail()
    logger = logging.getLogger("Client")
    logger.addHandler(tail)
    os.environ.setdefault(_REQUIREMENTS_ENV, "1")
    try:
        run_dir, _manifest = _generate_run(options)
    except (OSError, RuntimeError, ValueError) as exc:
        raise JourneyError(_failure_message(str(exc), tail.lines)) from exc
    finally:
        logger.removeHandler(tail)
        _GENERATION_LOCK.release()
    return Path(run_dir).resolve()


def _failure_message(reason: str, tail: list[str]) -> str:
    if "already exists" in reason:
        head = "这个种子的旅程已经生成过了。请从「读取存档」载入，或换一个种子。"
    else:
        head = "生成旅程失败。" + (reason or "生成器没有给出原因。")
    if tail:
        head += "\n" + "\n".join(tail[-_TAIL_LINES:])
    return head


def list_saves():
    """列出 runs_root 下完整的 run，最近的排前面。"""
    rows = []
    for run_dir, manifest in _launcher().list_runs():
        rows.append(
            {
                "name": run_dir.name,
                "save_name": str(manifest.get("save_name") or ""),
                "mode": str(manifest.get("game_mode") or ""),
                "difficulty": str(manifest.get("difficulty") or ""),
                "player": str(manifest.get("player_name") or ""),
                "created": str(manifest.get("created_utc") or ""),
                "last_played": str(manifest.get("last_played_utc") or ""),
            }
        )
    return rows


def resolve(payload):
    """把 {dir} 或 {name} 解析成一个完整的 run 目录；失败抛 JourneyError。"""
    if not isinstance(payload, dict):
        raise JourneyError("读取存档的请求无效。")
    launcher = _launcher()
    name = payload.get("name")
    raw_dir = payload.get("dir")
    if name is not None and raw_dir is not None:
        raise JourneyError("请只指定存档名或目录之一。")
    if name is not None:
        if not isinstance(name, str) or not name or Path(name).name != name or name in (".", ".."):
            raise JourneyError("存档名无效。")
        run_dir = launcher.runs_root().resolve() / name
        if not run_dir.is_dir():
            raise JourneyError(f"存档不存在：{name}")
    elif raw_dir is not None:
        if not isinstance(raw_dir, str) or not raw_dir.strip():
            raise JourneyError("存档目录无效。")
        candidate = Path(raw_dir).expanduser()
        run_dir = (candidate if candidate.is_absolute() else paths.ROOT / candidate).resolve()
        if not run_dir.is_dir():
            raise JourneyError(f"存档目录不存在：{run_dir}")
    else:
        raise JourneyError("请指定要读取的存档。")

    if not launcher.load_manifest(run_dir) or any(not (run_dir / item).is_file() for item in _REQUIRED_FILES):
        raise JourneyError("这个目录不是完整的旅程存档（缺 manifest.json / run.json / seed.zip）。")
    return run_dir
