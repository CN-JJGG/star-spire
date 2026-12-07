"""目录约定：SLAY_PORTABLE_ROOT 与 CampaignRuntime.cs 的 Root 同构（Root/Runtime、Root/Runs、Root/Config）。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

__version__ = "0.1.0"
SERVER_ROOT = Path(__file__).resolve().parent.parent          # star-spire/server
REPO_ROOT = SERVER_ROOT.parent                                # star-spire
ASSET_LIBRARY = REPO_ROOT.parent / "_素材库"
BASELINE = REPO_ROOT.parent / "基线源代码"


def portable_root() -> Path:
    return Path(os.environ.get("SLAY_PORTABLE_ROOT") or ASSET_LIBRARY).resolve()


def python_exe() -> Path:
    override = os.environ.get("SLAY_PYTHON")
    if override:
        return Path(override)
    candidate = portable_root() / "Runtime" / "Python" / "python.exe"
    return candidate if candidate.is_file() else Path(sys.executable)


def ap_dir() -> Path:
    return portable_root() / "Runtime" / "Archipelago"


def runs_dir() -> Path:
    return portable_root() / "Runs"


def config_dir() -> Path:
    return portable_root() / "Config"


def dist_dir() -> Path:
    """SLAY_DIST 可覆盖（自检用临时目录，部署时也可指到别处的构建产物）。"""
    return Path(os.environ["SLAY_DIST"]) if os.environ.get("SLAY_DIST") else REPO_ROOT / "apps" / "web" / "dist"


def theme_dir() -> Path:
    return REPO_ROOT / "apps" / "web" / "public" / "theme"


def assets_dir() -> Path:
    return REPO_ROOT / "apps" / "web" / "public" / "assets"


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
)
