"""目录约定：SLAY_PORTABLE_ROOT 与 CampaignRuntime.cs 的 Root 同构（Root/Runtime、Root/Saves、Root/Config）。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

__version__ = "0.1.0"
SERVER_ROOT = Path(__file__).resolve().parent.parent          # star-spire/server
REPO_ROOT = SERVER_ROOT.parent                                # star-spire
ASSET_LIBRARY = REPO_ROOT.parent / "_素材库"
BASELINE = REPO_ROOT.parent / "基线源代码"


# 一份"完整安装"的标志：Archipelago 根里有生成器，且自带解释器。
# 只有素材的 _素材库 不具备这两样，用它跑真实模式必然在建旅程这一步失败
# （worlds/sc2/slay_launcher.py:459-467 硬性要求 Generate.py / SlayTheStarCraft.py）。
_COMPLETE_MARKERS = ("Runtime/Archipelago/Generate.py", "Runtime/Python/python.exe")

# 仓库自带的完整运行时（随仓库提供，启动器不依赖任何额外安装）。
REPO_RUNTIME = REPO_ROOT / "runtime"

# 其它可能存在的完整安装（按优先级）。本机没有就不列。
_DETECT = (
    REPO_RUNTIME,
    BASELINE / "星际尖塔重构版 (1)" / "星际尖塔重构版",
    BASELINE / "Desktop" / "bin" / "Release" / "net7.0-windows" / "win-x64" / "publish",
)


def is_complete(root: Path) -> bool:
    return all((root / marker).exists() for marker in _COMPLETE_MARKERS)


def portable_root() -> Path:
    """安装根：显式 env → 完整的默认根 → 自动探测到的完整安装 → 默认根（不完整，会报缺运行时）。"""
    explicit = os.environ.get("SLAY_PORTABLE_ROOT")
    if explicit:
        return Path(explicit).resolve()
    # 仓库自带的运行时优先：启动器应当"clone 下来就能跑"，不依赖机器上装过旧启动器。
    if is_complete(REPO_RUNTIME):
        return REPO_RUNTIME.resolve()
    if is_complete(ASSET_LIBRARY):
        return ASSET_LIBRARY
    for candidate in _DETECT:
        if is_complete(candidate):
            return candidate.resolve()
    return ASSET_LIBRARY


def python_exe() -> Path:
    override = os.environ.get("SLAY_PYTHON")
    if override and Path(override).is_file():
        return Path(override)
    candidate = portable_root() / "Runtime" / "Python" / "python.exe"
    return candidate if candidate.is_file() else Path(sys.executable)


def ap_dir() -> Path:
    return portable_root() / "Runtime" / "Archipelago"


def app_dir() -> Path:
    """素材库/发布包里和 slay_*.py 放在一起的脚本目录（session.py、generate.py）。"""
    return portable_root() / "app"


def saves_dir() -> Path:
    return portable_root() / "Saves"


def config_dir() -> Path:
    return portable_root() / "Config"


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
