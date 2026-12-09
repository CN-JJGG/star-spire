"""起 session.py / generate.py 子进程。环境变量照 CampaignRuntime.Start()（Desktop/CampaignRuntime.cs:26-39）。"""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

from . import job, layout


class RuntimeMissing(Exception):
    """脚本/解释器找不到：带 code 与人话，app.api 据此回结构化错误（前端直接显示）。"""

    def __init__(self, code: str, message: str, hint: str) -> None:
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


def environment(run_dir: Path | None = None) -> dict[str, str]:
    root = layout.portable_root()
    env = {k: v for k, v in os.environ.items() if k != "SLAY_DESKTOP_RUN"}
    env.update({
        "SLAY_PORTABLE_ROOT": str(root),
        "SLAY_LAUNCHER_MODE": "1",
        "SKIP_REQUIREMENTS_UPDATE": "1",
        "SLAY_MANAGED_SC2_DATA": "1",
        "KIVY_HOME": str(root / "Runtime" / "KivyHome"),
        "SC2PATH": str(game_directory(root)),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
    })
    if run_dir is not None:
        env["SLAY_DESKTOP_RUN"] = str(run_dir)
    return env


def game_directory(root: Path) -> Path:
    """CampaignRuntime.GameDirectory 的移植：Config/slay_install.json → 上级 Versions → SC2PATH → Program Files (x86)。"""
    path = root / "Config" / "slay_install.json"
    try:
        data = json.loads(path.read_bytes())
        chosen = data.get("sc2_root")
        if data.get("sc2_root_user_selected") is True and chosen and (Path(chosen) / "Versions").is_dir():
            return Path(chosen)
    except (OSError, ValueError):
        pass
    for parent in root.parents:
        if (parent / "Versions").is_dir():
            return parent
    configured = os.environ.get("SC2PATH")
    if configured and (Path(configured) / "Versions").is_dir():
        return Path(configured)
    return Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "StarCraft II"


def resolve_script(script: str) -> tuple[Path, Path]:
    """找到脚本真实所在目录。

    运行时（_素材库/Runtime/Archipelago）里只有 session.py 这类运行期脚本，
    generate.py 这类"开发期生成器"留在基线源码树里（基线是从 Desktop/ 里跑的）。
    以前写死 ap_dir()，于是点「开始游戏」直接 400：can't open file '.../generate.py'。
    """
    root = layout.portable_root()
    dev = root.parent  # …/星际尖塔-开发
    candidates = [
        # CampaignRuntime.cs:7 的 Root 与 BridgeWindow.xaml.cs:60/171 的
        # Path.Combine(AppContext.BaseDirectory, "session.py"|"generate.py") ——
        # 真实安装里**脚本就在启动器根目录**（exe 旁边），Runtime/Archipelago 只放素材。
        root,
        layout.ap_dir(),          # 发布包：Runtime/Archipelago（CampaignRuntime.cs:8）
        layout.app_dir(),         # 发布包/素材库：脚本与 slay_*.py 同放一处
        dev / "基线源代码" / "Archipelago",
        dev / "基线源代码" / "Desktop",
        dev / "基线源代码" / "Backend",
    ]
    for folder in candidates:
        path = folder / script
        if path.is_file():
            return folder, path
    raise RuntimeMissing(
        "RUNTIME_MISSING",
        f"未找到 {script}：Archipelago 运行时没有安装或安装不完整。",
        "需要一份完整安装（根目录有 session.py/generate.py，Runtime/Archipelago 有 Generate.py，"
        "Runtime/Python/python.exe 存在）。用环境变量 SLAY_PORTABLE_ROOT 指向它，"
        "或改用 --fixtures 演示模式。已查找：" + "、".join(str(c) for c in candidates),
    )


# 打包解释器是 isolated 的 _pth：sys.path 只有 Runtime/Python、Lib/site-packages 与 Runtime/Archipelago，
# 不认 PYTHONPATH、不认 cwd、不认脚本所在目录 —— 而 mod 的脚本（session.py 等）与它们互相 import 的
# 模块都在根目录。所以脚本落在根目录时必须经这层引导启动：先把根目录插进 sys.path，再 runpy 跑脚本。
BOOT = (
    "import sys,runpy; "
    "sys.path.insert(0,{folder!r}); "
    "sys.argv={argv!r}; "
    "runpy.run_path({path!r},run_name='__main__')"
)


def command(script: str, args: list[str]) -> list[str]:
    """解释器命令行：仓库/安装根目录里的脚本走引导，Archipelago 里的脚本（本身就在 sys.path）直接跑。"""
    folder, path = resolve_script(script)
    argv = [str(path), *map(str, args)]
    if folder != layout.portable_root():
        return [str(layout.python_exe()), *argv]
    return [str(layout.python_exe()), "-c",
            BOOT.format(folder=str(folder), argv=argv, path=str(path))]


def start(script: str, args: list[str], *, capture: bool, isolated: bool = False) -> subprocess.Popen:
    # 子进程进作业对象：服务端退出（关窗口/Ctrl+C/异常）时系统终止整棵进程树，
    # 否则 session.py 成为孤儿并继续持有旅程锁。
    # isolated 给生成器单建一个作业/进程组，超时只终止它自己。
    options = {"start_new_session": True} if isolated and os.name != "nt" else {}
    try:
        proc = subprocess.Popen(
            command(script, args),
            # CampaignRuntime.cs:28 —— WorkingDirectory 恒为 Runtime/Archipelago（脚本依赖该目录解析群岛资源），
            # 而脚本本身在启动器根目录。以前把 cwd 设成"脚本所在目录"，真实安装里就错位。
            cwd=str(layout.ap_dir()),
            env=environment(),
            stdin=subprocess.PIPE if capture else subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
            stderr=subprocess.PIPE if capture else subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            **options,
        )
        job.assign(proc, isolated=isolated)
        return proc
    except OSError as exc:
        raise RuntimeMissing(
            "PYTHON_FAILED",
            f"无法启动 Python 解释器 {layout.python_exe()}：{exc.strerror or exc}",
            "确认运行时自带的 Runtime/Python/python.exe 存在且可执行，或用 SLAY_PYTHON 指定解释器。",
        ) from exc


async def generate(request: dict) -> str:
    return await _run_generator([], request, stage="生成旅程", timeout=900)


async def resolve_difficulty(mode: str, index: int, custom: dict | None) -> dict:
    request = {"Mode": mode, "Index": index, "Data": custom}
    try:
        result = await _run_generator(["--resolve-difficulty"], request, stage="读取难度预设", timeout=15)
        payload = json.loads(result)
        if not isinstance(payload, dict) or not all(isinstance(payload.get(key), dict) for key in ("data", "values")):
            raise ValueError("生成器未返回预设数据和生效值。")
    except ValueError as exc:
        raise RuntimeMissing("DIFFICULTY_RESOLVE_FAILED", f"读取难度预设失败：{exc}",
                             "确认运行时的 generate.py 与 Web 后端版本一致。") from exc
    return payload


async def _run_generator(args: list[str], request: dict, *, stage: str, timeout: int) -> str:
    proc = start("generate.py", args, capture=True, isolated=True)
    out, err = await asyncio.to_thread(_feed_and_collect, proc, json.dumps(request), timeout)
    if proc.returncode != 0:
        raise child_error(stage, err)
    lines = out.strip().splitlines()
    if not lines:
        raise ValueError(f"{stage}未返回结果。")
    return lines[-1].strip()


_MODULE = re.compile(r"ModuleNotFoundError: No module named '([^']+)'")


def child_error(stage: str, err: str) -> Exception:
    """子进程失败 -> 结构化错误。缺运行库是环境问题（503），其余仍当请求问题（400）。"""
    text = err.strip()
    missing = _MODULE.search(text)
    if missing:
        return RuntimeMissing(
            "RUNTIME_INCOMPLETE",
            f"{stage}失败：Python 运行库缺少 {missing.group(1)}。",
            "当前 Archipelago 运行时安装不完整，请重新安装完整运行时；只想看界面可用 --fixtures。",
        )
    last = text.splitlines()[-1] if text else ""
    if last.startswith("ValueError: "):
        return ValueError(last.removeprefix("ValueError: "))
    return ValueError(text[-1600:] or f"{stage}失败。")


_CLEANUP_TIMEOUT = 5


def _feed_and_collect(proc: subprocess.Popen, payload: str, timeout: int) -> tuple[str, str]:
    try:
        try:
            out, err = proc.communicate(payload, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            # Descendants can hold the inherited output pipes open after the child exits.
            job.kill_tree(proc)
            try:
                proc.communicate(timeout=_CLEANUP_TIMEOUT)
            except subprocess.TimeoutExpired as cleanup_error:
                raise ValueError("操作超时，未能确认生成进程树已退出。") from cleanup_error
            raise ValueError("操作超时。") from exc
        return out or "", err or ""
    finally:
        # 成功时也要关作业句柄；失败时兜底终止仍未退出的后代。
        job.release(proc)
