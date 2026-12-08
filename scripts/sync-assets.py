#!/usr/bin/env python3
"""素材同步：把只读基线里的贴图挂到前端 public/ 下（PORT-CONTRACT §1）。

    python scripts/sync-assets.py            # 同步（已有就跳过）
    python scripts/sync-assets.py --force    # 重做链接
    python scripts/sync-assets.py --check    # 只报告，不落盘

源（只读，不入库）：
    基线源代码/Desktop/Theme → apps/web/public/theme
    Runtime/Archipelago/slay_assets → apps/web/public/assets（真图集；缺了才退回 Backend/slay_assets）

目录只在本地存在，.gitignore 已忽略 apps/web/public/{theme,assets}；构建时 Vite 直接读链接。

Windows 优先建 junction（mklink /J，不需要管理员权限），失败退回复制。
非 Windows 用符号链接；链接失败同样退回复制。
素材本身**不复制进 git**：public/theme 与 public/assets 已在 .gitignore 里按目录忽略，
只有链接/复制出来的内容在本地可见，构建时 Vite 直接读。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 真图集在安装好的运行时里（icons 700+、planets、item_btn_icons.json）；
# 仓库旁边的 Backend/slay_assets 只有 2 张图，作为兜底。
RUNTIME_ASSETS = Path("D:/tmp/bsp1/SlayTheStarCraft_v1.3.0/slaythestracraft启动器/Runtime/Archipelago/slay_assets")
FALLBACK_ASSETS = ROOT.parent / "基线源代码" / "Backend" / "slay_assets"

# CommandDeck.cs:41-43 —— terran 的 Push/Navigation/CommandCard 读 <assets>/sounds/*.wav；
# 运行时那份 slay_assets 没有 sounds/，只有「重构版」发布包里有（已实测，见 README 的音频表）。
SOUND_SOURCE = (
    ROOT.parent / "基线源代码" / "星际尖塔重构版 (1)" / "星际尖塔重构版"
    / "Runtime" / "Archipelago" / "slay_assets" / "sounds"
)
# HomeMenu.cs:34 / :118 直接读这两份 mod 数据（VERSION.txt 与 changelog.json），缺失要出声
DATA_FILES = [
    (ROOT.parent / "基线源代码/Desktop/bin/Release/net7.0-windows/win-x64/publish/VERSION.txt",
     ROOT / "apps" / "web" / "public" / "VERSION.txt"),
    (ROOT.parent / "基线源代码/星际尖塔重构版 (1)/星际尖塔重构版/Runtime/Archipelago/slay_assets/changelog.json",
     ROOT / "apps" / "web" / "public" / "assets" / "changelog.json"),
]

SOUND_FILES = ["ui_pushbuttonselect.wav", "ui_navbuttonselect.wav", "ui_commandcardbuttonselect.wav"]
# CommandDeck.cs:68 —— Theme/Music/<race>.mp3；_素材库 那份与 Desktop/Theme 逐字节相同（md5 对过）
MUSIC_SOURCE = ROOT.parent / "_素材库" / "assets" / "Theme" / "Music"
MUSIC_FILES = ["terran.mp3", "protoss.mp3", "zerg.mp3"]

# 仓库自带完整运行时之后，素材**首先从 runtime/ 取**（那才是启动器实际用的那份），
# 基线目录只是没有 runtime/ 时的退路。这样 clone 下来不需要任何外部素材。
REPO_RUNTIME = ROOT / "runtime"
REPO_THEME = REPO_RUNTIME / "Theme"
REPO_ASSETS = REPO_RUNTIME / "Runtime" / "Archipelago" / "slay_assets"

BASELINE_THEME = ROOT.parent / "基线源代码" / "Desktop" / "Theme"

# 判据不是「目录在不在」，而是「界面真正要的图在不在」：
# runtime/Theme 曾经只有 267 张（缺 Blizzard/ 下的大半），照它建链接会让整屏背景 404。
THEME_MARKERS = ("Blizzard/mainmenustars.png", "Blizzard/coop-lobby-camera.jpg")


def _has_markers(root: Path, markers) -> bool:
    return all((root / m).exists() for m in markers)


def _theme_source() -> Path:
    for candidate in (REPO_THEME, BASELINE_THEME):
        if candidate.is_dir() and _has_markers(candidate, THEME_MARKERS):
            return candidate
    return REPO_THEME


PAIRS = [
    (_theme_source(), ROOT / "apps" / "web" / "public" / "theme"),
    (REPO_ASSETS if REPO_ASSETS.is_dir() else (RUNTIME_ASSETS if RUNTIME_ASSETS.is_dir() else FALLBACK_ASSETS),
     ROOT / "apps" / "web" / "public" / "assets"),
]


def is_link(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(os.path, "readlink", lambda p: "") and os.path.islink(path))


def junction(source: Path, target: Path) -> bool:
    """Windows：mklink /J。走 cmd 是因为 os.symlink 在无开发者模式下要管理员。"""
    if os.name != "nt":
        return False
    # 不按本地代码页解码：中文路径在 GBK 控制台下会让 text=True 直接抛 UnicodeDecodeError。
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(target), str(source)],
        capture_output=True,
        text=False,
    )
    return result.returncode == 0


def link_or_copy(source: Path, target: Path) -> str:
    target.parent.mkdir(parents=True, exist_ok=True)
    if junction(source, target):
        return "junction"
    try:
        target.symlink_to(source, target_is_directory=True)
        return "symlink"
    except OSError:
        shutil.copytree(source, target, dirs_exist_ok=True)
        return "copy"


def sync(force: bool = False, check_only: bool = False) -> int:
    problems = 0
    for source, target in PAIRS:
        # 素材可能在仓库外的发布包目录里，relpath 对不在同一条路径下的源不会炸
        rel_src = Path(os.path.relpath(source, ROOT.parent))
        rel_dst = target.relative_to(ROOT)
        if not source.is_dir():
            print(f"MISS  {rel_src} 不存在（素材没搬回来？）")
            problems += 1
            continue
        # 「存在」不等于「对着当前来源」：junction 曾经指向旧发布包，图标一直是旧的 765 张
        # （真图集 1031 张），而这里只看到目录存在就说 OK。
        stale = target.is_dir() and not target.is_symlink() and (
            target.stat().st_dev != source.stat().st_dev or target.stat().st_ino != source.stat().st_ino)
        exists = target.exists() or target.is_symlink()
        if exists and not force and not stale:
            print(f"OK    {rel_dst} 已就位（--force 重做）")
            continue
        if check_only:
            why = "指向旧来源" if stale else "未同步"
            print(f"NEED  {rel_dst} {why}，需要同步自 {rel_src}")
            problems += 1
            continue
        if exists:
            # 链接（含 Windows junction）在不同 Python 版本上 is_symlink() 的答案不一致，
            # 直接按「先当链接拆、拆不掉再当目录删」的顺序试，避免 rmtree 撞上符号链接报错。
            try:
                target.unlink()
            except OSError:
                try:
                    target.rmdir()
                except OSError:
                    shutil.rmtree(target, ignore_errors=True)
        how = link_or_copy(source, target)
        print(f"DONE  {rel_dst} ← {rel_src}（{how}）")
    return 0 if problems == 0 else 1



# 六位指挥官的立绘：真图集里没有 commanders/ 目录，Wiki 资源里有零散的原图。
COMMANDER_SOURCES = {
    "raynor": "btn-hero-raynor.png",
    "kerrigan": "btn-commander-kerrigan.png",
    "artanis": "btn-unit-protoss-zealot.png",   # 唯一可用的星灵头像原图，见 docs/parity 的风险说明
    "mengsk": "mengsk_icon.png",
    "stukov": "stukov_icon.png",
    "dehaka": "dehaka_icon.png",
}
WIKI_ICONS = ROOT.parent / "_素材库" / "assets" / "Wiki" / "assets" / "icons"


def sync_commanders(assets_dir: Path) -> int:
    """把六位指挥官的立绘补到 assets/commanders/<id>_icon.png；缺一位就留空（AssetImage 会占位）。"""
    # assets/ 是只读基线的镜像（junction / 符号链接），往里面写就是往发布包里写；
    # 退成「复制」时（比如没有开发者模式）就跳过 —— 发布包重装后这些补图会整个丢掉。
    if not assets_dir.is_symlink() and assets_dir.stat().st_dev != assets_dir.parent.stat().st_dev:
        print(f"SKIP  commanders/ —— {assets_dir.relative_to(ROOT)} 不是指向素材库的链接，别往副本里写")
        return 0
    out = assets_dir / "commanders"
    out.mkdir(parents=True, exist_ok=True)
    problems = 0
    for name, source in COMMANDER_SOURCES.items():
        src = WIKI_ICONS / source
        dst = out / f"{name}_icon.png"
        if not src.is_file():
            print(f"MISS  commanders/{name}_icon.png（{source} 不存在）")
            problems += 1
            continue
        # 只在**缺图**时补位。目标已存在就是游戏自己的 <id>_icon.png，不能覆盖：
        # wiki 图标是替补不是替身——此前按文件大小差异覆盖，把 artanis 换成了狂热者单位图、
        # raynor/kerrigan 换成了 100x100 与 76x76 的旧图。
        if not dst.exists():
            shutil.copyfile(src, dst)
        # 设施/商店的横幅要 <id>.png（Facility.cs:185 的 ShopBust），同一张原图先顶上
        bust = out / f"{name}.png"
        if not bust.exists():
            shutil.copyfile(src, bust)
    # 阵营图标：真图集根目录里有 floatingraceicon_{terr,prot,zerg}.png，
    # 选角页要的是 commanders/race_<race>.png（CommanderScreen 的 raceIcon）。
    for race, file in (("terran", "terr"), ("protoss", "prot"), ("zerg", "zerg")):
        src = assets_dir / f"ui_battlenet_glue_campaign_floatingraceicon_{file}.png"
        dst = out / f"race_{race}.png"
        if src.is_file() and not dst.exists():
            shutil.copyfile(src, dst)
    # mod 数据：VERSION.txt 与 slay_assets/changelog.json（HomeMenu.cs:34 / :118 读的就是这两份）
    # 来源是基线发布目录；界面直接使用这些文件。
    for src, dst in DATA_FILES:
        if src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        else:
            print(f"MISS  {src}")
            problems += 1

    print(f"OK    commanders/ ← {len(COMMANDER_SOURCES) - problems}/{len(COMMANDER_SOURCES)} 位 + 3 个阵营图标")
    return problems


def sync_audio(check_only: bool = False) -> int:
    """把 3 条 UI 音效与 3 首 BGM 补到 public 下（target 是 junction，落点即源目录）。

    theme/ 与 assets/ 两个 junction 是只读基线的镜像：往 public/theme/Music 写就是往
    Desktop/Theme/Music 写，往 public/assets/sounds 写就是在运行时的 slay_assets 里补一个
    子目录 —— 后者正是 CommandDeck.cs:41 期望的布局。发布包重装后重跑本脚本即可复原。
    """
    groups = [
        (SOUND_SOURCE, SOUND_FILES, "assets/sounds"),
        (MUSIC_SOURCE, MUSIC_FILES, "theme/Music"),
    ]
    problems = 0
    for source, names, rel in groups:
        target = ROOT / "apps" / "web" / "public" / rel
        for name in names:
            src, dst = source / name, target / name
            if not src.is_file():
                print(f"MISS  {rel}/{name}（{name} 在源里找不到）")
                problems += 1
                continue
            if dst.is_file() and dst.stat().st_size == src.stat().st_size:
                print(f"OK    {rel}/{name}")
                continue
            if check_only:
                print(f"NEED  {rel}/{name} 需要同步自 {src}")
                problems += 1
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            print(f"DONE  {rel}/{name} ← {Path(os.path.relpath(src, ROOT.parent))}")
    return problems


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = set(sys.argv[1:])
    code = sync(force="--force" in args, check_only="--check" in args)
    if "--check" not in args:
        code |= sync_commanders(PAIRS[1][1])
    code |= sync_audio(check_only="--check" in args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())