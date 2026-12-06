"""启动器级设置：星际2 安装目录（Config/slay_install.json）。

为什么是 HTTP 而不是 WS 动作：安装目录属于启动器偏好，不是游戏会话状态。放进
actions/ 会把启动器设置混进游戏协议（每个 action 都对应一条游戏内用户动作），
而会话进程里也没有「设置页」这个房间；新增事件又必须改 session/store.ts 才能落地。
设置页挂载时 GET 一次，改动 POST，只碰 Config/slay_install.json 这一个文件。

解析顺序照 slay_theme.installation_root()（不扫盘）：
  1. Config/slay_install.json 里 sc2_root_user_selected 且带 Versions/ 的 sc2_root；
  2. portable 上级目录里第一个带 Versions/ 的（安装目录通常与启动器同级）；
  3. SC2PATH 或默认安装位置（只展示，不保证存在）。
写入只接受绝对路径，且目录必须存在、含 Versions/ 与 Versions/Base*/SC2_x64.exe
（与 slay_theme.select_installation 同一套校验）；不创建目录、不扫描候选。
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .paths import ROOT

CONFIG = Path("Config") / "slay_install.json"
BACKUP = "slay_install.before-directory-selection.json"
DEFAULT = "C:/Program Files (x86)/StarCraft II"


def _portable() -> Path:
    """与 slay_theme 的 SLAY_PORTABLE_ROOT 对齐；没设就是项目根。"""
    return Path(os.environ.get("SLAY_PORTABLE_ROOT") or ROOT)


def config_path() -> Path:
    return _portable() / CONFIG


def _read() -> dict:
    try:
        raw = json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _latest_executable(versions: Path) -> Path | None:
    """最新 Base<build>/SC2_x64.exe（按构建号取最大，等价 latest_executeble）。"""
    latest: tuple[int, Path] | None = None
    for candidate in versions.glob("Base*/SC2_x64.exe"):
        try:
            build = int(candidate.parent.name[len("Base"):])
        except ValueError:
            continue
        if latest is None or build > latest[0]:
            latest = (build, candidate)
    return latest[1] if latest else None


def read_installation() -> tuple[Path, bool]:
    """当前安装目录 + 是否由用户选过（updated）。"""
    cfg = _read()
    selected = Path(str(cfg.get("sc2_root") or "."))
    if cfg.get("sc2_root_user_selected") and (selected / "Versions").is_dir():
        return selected, True
    for parent in _portable().parents:
        if (parent / "Versions").is_dir():
            return parent, False
    return Path(os.environ.get("SC2PATH") or DEFAULT), False


def save_installation(text: object) -> Path:
    """校验并原子写入 sc2_root；只写这一个配置文件，失败抛 ValueError（调用方回 400）。"""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("请填写星际2安装目录。")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        raise ValueError("请填写绝对路径（例如 D:/Game/StarCraft II）。")
    candidate = candidate.resolve()
    if not candidate.is_dir():
        raise ValueError(f"目录不存在：{candidate}")
    if not (candidate / "Versions").is_dir():
        raise ValueError("请选择星际2安装文件夹，目录内应包含 Versions 文件夹。")
    if _latest_executable(candidate / "Versions") is None:
        raise ValueError("找不到实际运行文件 SC2_x64.exe。")
    path = config_path()
    saved = _read()
    if path.exists():
        backup = path.with_name(BACKUP)
        if not backup.exists():
            shutil.copy2(path, backup)
    saved.update(sc2_root=str(candidate), sc2_root_user_selected=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_name(path.name + ".tmp")
    stage.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    stage.replace(path)
    return candidate
