"""项目路径解析：只在 web/backend 里做一次。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # 星际尖塔重构版/
RUNTIME = ROOT / "Runtime" / "Archipelago"          # Archipelago 引擎 + slay_*.py + 资源
APP = ROOT / "app"                                   # 战役逻辑模块（session/shop/inventory/…）
SESSION = APP / "session.py"                        # 会话入口（在 app/，不在 RUNTIME 里）
FRONTEND = ROOT / "web" / "frontend"
DIST = FRONTEND / "dist"
FIXTURES = FRONTEND / "src" / "fixtures"

ASSETS = RUNTIME / "slay_assets"
FONTS = RUNTIME / "slay_fonts"
# /assets 只挂 slay_assets。题材扩张模块把贴图放在自己名下、不复制进 slay_assets，
# 这些目录另挂到 /assets/extra/<slug>（server.RESOURCES 与 assets_url.asset_url 共用这张表）。
EXTRA_ASSETS = (
    ("stukov-heart", RUNTIME / "slay_stukov_heart" / "icons"),
    ("protoss-expansion", RUNTIME / "slay_protoss_expansion" / "ui"),
    ("protoss-nebula", RUNTIME / "slay_protoss_expansion" / "nebula" / "ui"),
    ("protoss-reaffirmer", RUNTIME / "slay_protoss_expansion" / "reaffirmer" / "ui"),
)
ASSETS_ROOT = ROOT / "assets"                   # 资源根：Theme / Wiki / BattleUI
STAGE = ASSETS_ROOT / "Theme" / "Commanders"
# /theme 只挂 Theme/Music：整个 Theme 目录里还有指挥官的模型与材质、Blizzard 贴图，别一起放出去。
# 浏览器放的是这三条曲目的 mp3；Kivy 播的是同名 ogg（slay_display.py:51 从 slay_assets/bgm 取）。
MUSIC = ASSETS_ROOT / "Theme" / "Music"
# 进化腔场景把底图写死成搬迁前的 Kivy 路径 /Theme/Blizzard/…（assets/Theme/Commanders/primal/scene.html:7），
# 只放 Blizzard 贴图这一层，Theme 下的模型与材质仍不对外（理由见上一条）。
BLIZZARD = ASSETS_ROOT / "Theme" / "Blizzard"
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
        pass
    parts = resolved.as_posix().split("/")
    if "slay_assets" in parts:          # 相对写法也认（primal 的 ui_icon 是 slay_assets/icons/…）
        return "/".join(parts[parts.index("slay_assets") + 1:])
    return resolved.as_posix()


def extra_relative(path) -> str | None:
    """slay_assets 之外的贴图 → /assets/extra/<slug>/…；不属于任何挂载目录时返回 None。

    相对写法（asset_relative 认过的 slay_assets/… 与 ../slay_stukov_heart/icons/…）以 slay_assets
    为基准归一：后者是 local_item_icon 用 ASSETS / p 拼出来的真文件，不归一就会拼成 /assets/../… 404。
    """
    resolved = Path(path)
    text = os.path.normpath(str(resolved if resolved.is_absolute() else ASSETS / resolved))
    for slug, folder in EXTRA_ASSETS:
        try:
            return "/assets/extra/%s/%s" % (slug, Path(text).relative_to(folder).as_posix())
        except ValueError:
            continue
    return None
