"""目录约定：SLAY_PORTABLE_ROOT 与 CampaignRuntime.cs 的 Root 同构（Root/Runtime、Root/Saves、Root/Config）。

安装根只有一个来源：仓库自带的 `runtime/`（完整安装，随仓库入库），
或环境变量 `SLAY_PORTABLE_ROOT` 显式指向的另一份安装。
**不再探测开发机上的旧副本 / 素材库 / 发布包**：那样做等于让一个运行时
从另一棵树里混载脚本（与 `process.resolve_script` 的约束是同一条）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import __version__
SERVER_ROOT = Path(__file__).resolve().parent.parent          # star-spire/server
REPO_ROOT = SERVER_ROOT.parent                                # star-spire

# 一份"完整安装"的标志：Archipelago 根里有生成器，且自带解释器。
# 只搬了素材的目录不具备这两样，拿它跑真实模式必然在建旅程这一步失败
# （worlds/sc2/slay_launcher.py:459-467 硬性要求 Generate.py / SlayTheStarCraft.py）。
_COMPLETE_MARKERS = ("Runtime/Archipelago/Generate.py", "Runtime/Python/python.exe")

# 仓库自带的完整运行时（随仓库提供，启动器不依赖任何额外安装）。
REPO_RUNTIME = REPO_ROOT / "runtime"


def is_complete(root: Path) -> bool:
    return all((root / marker).exists() for marker in _COMPLETE_MARKERS)


def portable_root() -> Path:
    """安装根：SLAY_PORTABLE_ROOT 显式覆盖 → 仓库自带的 runtime/。

    两者都没有时仍返回 runtime/（可能不完整）：由 /api/install 的 runtime:false
    与建旅程的 RUNTIME_MISSING 报出来，而不是静默挑一台机器上的旧安装。
    """
    explicit = os.environ.get("SLAY_PORTABLE_ROOT")
    if explicit:
        return Path(explicit).resolve()
    return REPO_RUNTIME.resolve()


def python_exe() -> Path:
    override = os.environ.get("SLAY_PYTHON")
    if override and Path(override).is_file():
        return Path(override)
    candidate = portable_root() / "Runtime" / "Python" / "python.exe"
    return candidate if candidate.is_file() else Path(sys.executable)


def ap_dir() -> Path:
    """Runtime/Archipelago（CampaignRuntime.cs:8）。子进程的工作目录也是它。"""
    return portable_root() / "Runtime" / "Archipelago"


def data_root() -> Path:
    """可写数据根：SLAY_DATA_DIR 显式覆盖 → 安装根。

    外部启动器可将数据根指向独立目录，更新安装目录时保留存档与配置。
    """
    explicit = os.environ.get("SLAY_DATA_DIR", "").strip()
    if explicit:
        return Path(explicit).resolve()
    return portable_root()


def saves_dir() -> Path:
    return data_root() / "Saves"


def config_dir() -> Path:
    return data_root() / "Config"


def dist_dir() -> Path:
    """SLAY_DIST 可覆盖（自检用临时目录，部署时可指向其他位置的构建产物）。"""
    return Path(os.environ["SLAY_DIST"]) if os.environ.get("SLAY_DIST") else REPO_ROOT / "apps" / "web" / "dist"


def theme_dir() -> Path:
    public = REPO_ROOT / "apps" / "web" / "public" / "theme"
    return public if public.is_dir() else portable_root() / "Theme"


def assets_dir() -> Path:
    public = REPO_ROOT / "apps" / "web" / "public" / "assets"
    return public if public.is_dir() else ap_dir() / "slay_assets"


def fixtures_dir() -> Path:
    return SERVER_ROOT / "slay_web" / "fixtures"


CONFIG_FILES = (
    "slay_display",
    "slay_language",
    "slay_install",
    "slay_hotkeys",
    # 选角页（CommanderLobby.cs:315 / CustomDifficulty.cs:25）写到这两个文件
    "desktop_profile",
    "desktop-difficulties",
    "desktop-journey-defaults",
)
