"""项目路径解析：只在 web/backend 里做一次。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # 星际尖塔重构版/
RUNTIME = ROOT / "Runtime" / "Archipelago"          # Archipelago 引擎 + slay_*.py + 资源
SESSION = ROOT / "session.py"                       # 会话入口（在项目根，不在 RUNTIME 里）
FRONTEND = ROOT / "web" / "frontend"
DIST = FRONTEND / "dist"
FIXTURES = FRONTEND / "src" / "fixtures"

ASSETS = RUNTIME / "slay_assets"
FONTS = RUNTIME / "slay_fonts"
STAGE = ROOT / "Theme" / "Commanders"
# /theme 只挂 Theme/Music：整个 Theme 目录里还有指挥官的模型与材质、Blizzard 贴图，别一起放出去。
# 浏览器放的是这三条曲目的 mp3；Kivy 播的是同名 ogg（slay_display.py:51 从 slay_assets/bgm 取）。
MUSIC = ROOT / "Theme" / "Music"
PYTHON = ROOT / "Runtime" / "Python" / "python.exe"

SNAPSHOTS = frozenset({"route", "shop", "inventory", "facility"})


def asset_relative(path) -> str:
    """贴图路径 → slay_assets 相对路径（前端 story/parts.assetUrl 拼成 /assets/…）。

    帧里的图标名一律是这个形状：不把本机绝对路径发出去，fixture 也不会绑死某台机器。
    """
    resolved = Path(path)
    try:
        return resolved.relative_to(ASSETS).as_posix()
    except ValueError:
        return resolved.as_posix()
