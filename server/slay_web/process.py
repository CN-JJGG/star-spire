"""起 session.py / generate.py 子进程。环境变量照 CampaignRuntime.Start()（Desktop/CampaignRuntime.cs:26-39）。"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path

from . import layout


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
    dev = layout.portable_root().parent  # …/星际尖塔-开发
    candidates = [
        layout.ap_dir(),
        dev / "基线源代码" / "Archipelago",
        dev / "基线源代码" / "Desktop",
        dev / "基线源代码" / "Backend",
    ]
    for folder in candidates:
        path = folder / script
        if path.is_file():
            return folder, path
    raise FileNotFoundError(f"找不到 {script}（找过：{', '.join(str(c) for c in candidates)}）")


def start(script: str, args: list[str], *, capture: bool) -> subprocess.Popen:
    folder, path = resolve_script(script)
    return subprocess.Popen(
        [str(layout.python_exe()), str(path), *map(str, args)],
        cwd=str(folder),
        env=environment(),
        stdin=subprocess.PIPE if capture else subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        stderr=subprocess.PIPE if capture else subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )


async def generate(request: dict) -> str:
    """等价 BridgeWindow.Generate：stdin 收 setup JSON，stdout 最后一行是旅程 id。"""
    proc = start("generate.py", [], capture=True)
    out, err = await asyncio.to_thread(_feed_and_collect, proc, json.dumps(request))
    await asyncio.to_thread(proc.wait)
    if proc.returncode != 0:
        raise ValueError(err[-1600:])
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    if not lines:
        raise ValueError("生成器没有返回旅程编号。")
    return lines[-1]


def _feed_and_collect(proc: subprocess.Popen, payload: str) -> tuple[str, str]:
    try:
        out, err = proc.communicate(payload, timeout=900)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        err = (err or "") + "\n生成超时。"
    return out or "", err or ""
