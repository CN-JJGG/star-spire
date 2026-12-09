#!/usr/bin/env python3
"""素材同步：把仓库自带运行时里的素材挂到前端 public/ 下（PORT-CONTRACT §1）。

    python scripts/sync-assets.py            # 同步（已有就跳过）
    python scripts/sync-assets.py --force    # 重做链接
    python scripts/sync-assets.py --check    # 只报告，不落盘

来源只有一处：**仓库自带的运行时根**（默认 `runtime/`，可用 `SLAY_PORTABLE_ROOT`
指向另一份完整安装）。不再读开发机上的 `../基线源代码` 与 `../_素材库`：
那些目录不在仓库里，也不保证与 `runtime/` 同版本。

    <root>/Theme                              → apps/web/public/theme
    <root>/Runtime/Archipelago/slay_assets    → apps/web/public/assets

Windows 优先建 junction（mklink /J，不需要管理员权限），失败退回复制；
非 Windows 用符号链接，链接失败同样退回复制。

**public/theme 与 public/assets 常常本身就是指向 runtime/ 的 junction**：
此时「目标」与「源」是同一份文件，复制等于把源文件截断成自己（shutil 会抛
SameFileError，硬来则数据丢失），所以每个文件都先按 `os.path.samefile` 判定，
同一份就只报告、绝不写；`--force` 也不会绕开这条。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "apps" / "web" / "public"

# 运行时根：显式覆盖优先，否则就是随仓库入库的 runtime/（与 server/slay_web/layout.py 同一口径）。
REPO_RUNTIME = ROOT / "runtime"


def runtime_root() -> Path:
    explicit = os.environ.get("SLAY_PORTABLE_ROOT")
    return Path(explicit).resolve() if explicit else REPO_RUNTIME


# 判据不是「目录在不在」，而是「界面真正要的图在不在」：
# 早期 runtime/Theme 只收了一部分（缺 Blizzard/ 下的大半），照它建链接会让整屏背景 404。
THEME_MARKERS = ("Blizzard/mainmenustars.png", "Blizzard/coop-lobby-camera.jpg")

# 声音与 BGM 的历史位置（CommandDeck.cs:41-43 / :68 期望的布局）：
#   <assets>/sounds/*.wav、<theme>/Music/<race>.mp3
SOUND_FILES = ["ui_pushbuttonselect.wav", "ui_navbuttonselect.wav", "ui_commandcardbuttonselect.wav"]
MUSIC_FILES = ["terran.mp3", "protoss.mp3", "zerg.mp3"]

# 六位指挥官与阵营图标（CommanderScreen 的 raceIcon）：都在图集自己的 commanders/ 里。
COMMANDERS = ("raynor", "kerrigan", "artanis", "mengsk", "stukov", "dehaka")
RACES = (("terran", "terr"), ("protoss", "prot"), ("zerg", "zerg"))

# 前端按固定 URL 取的三份数据文件（HomeMenu.cs:34 / :117-121 / WikiWindow.cs:18-19）。相对公共目录。
DATA_FILES = (
    ("VERSION.txt", "VERSION.txt"),                          # <root>/VERSION.txt
    ("changelog.json", "assets/changelog.json"),             # slay_assets/changelog.json
    ("wiki/index.html", "assets/wiki/index.html"),           # slay_assets/wiki/index.html
)


def rel(path: Path) -> str:
    """显示用相对路径：源可能在另一块盘/另一棵树里，relpath 会抛 ValueError。"""
    try:
        return str(Path(os.path.relpath(path, ROOT.parent)))
    except ValueError:
        return str(path)


def is_junction(path: Path) -> bool:
    return bool(getattr(os.path, "isjunction", None) and os.path.isjunction(path))


def same_tree(a: Path, b: Path) -> bool:
    """a 与 b 是不是同一份东西（junction / 符号链接 / 同一目录都算）。"""
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


def same_content(a: Path, b: Path) -> bool:
    """内容一致就不必再落一份（VERSION.txt 这类入库文件不该因为同步而变脏）。"""
    try:
        return a.is_file() and b.is_file() and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def is_link(path: Path) -> bool:
    return path.is_symlink() or is_junction(path)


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
    return result.returncode == 0 and target.exists()


def remove(target: Path) -> None:
    """拆掉目标：链接只删链接自身（junction 上 rmtree 会报错），普通目录才递归删。"""
    if is_link(target):
        if is_junction(target):          # Windows junction：unlink 即拆，源目录不受影响
            os.rmdir(target)
        else:
            target.unlink()
        return
    shutil.rmtree(target)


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


def pairs() -> list[tuple[Path, Path, str]]:
    root = runtime_root()
    return [
        (root / "Theme", PUBLIC / "theme", "theme"),
        (root / "Runtime" / "Archipelago" / "slay_assets", PUBLIC / "assets", "assets"),
    ]


def sync(force: bool = False, check_only: bool = False) -> int:
    problems = 0
    for source, target, _ in pairs():
        if not source.is_dir():
            print(f"MISS  {rel(source)} 不存在（运行时安装不完整）")
            problems += 1
            continue
        exists = target.exists() or target.is_symlink()
        # 「存在」不等于「对着当前来源」：junction 曾经指向旧发布包，图标一直是旧的那批。
        stale = exists and not same_tree(target, source)
        if exists and not stale and not force:
            print(f"OK    {rel(target)} 已指向 {rel(source)}（--force 重做）")
            continue
        if check_only:
            why = "指向旧来源" if stale else ("需要重建" if force else "未同步")
            print(f"NEED  {rel(target)} {why}，来源 {rel(source)}")
            problems += 1
            continue
        if exists:
            remove(target)
        how = link_or_copy(source, target)
        print(f"DONE  {rel(target)} ← {rel(source)}（{how}）")
    return 0 if problems == 0 else 1


def has_markers(root: Path) -> bool:
    return all((root / marker).is_file() for marker in THEME_MARKERS)


def sync_commanders(check_only: bool = False) -> int:
    """核对指挥官立绘 / 阵营图标 / mod 数据文件；缺什么就报什么，不做替补。

    目标在 junction 之后就是图集本身：同一份文件只报告，绝不重写。
    """
    root = runtime_root()
    assets = root / "Runtime" / "Archipelago" / "slay_assets"
    problems = 0
    if not has_markers(root / "Theme"):
        print(f"MISS  theme 标记文件缺失：{rel(root / 'Theme')} 里没有 "
              + "、".join(THEME_MARKERS))
        problems += 1

    # 立绘必须来自图集本身：**不做任何替补**（曾把 artanis 换成狂热者单位图，
    # 「图缺失」被盖成「图难看」，开发期看不出来）。
    for name in COMMANDERS:
        for wanted in (f"{name}_icon.png", f"{name}.png"):
            if not (assets / "commanders" / wanted).is_file():
                print(f"MISS  assets/commanders/{wanted}（图集里没有这张，界面会显示红叉）")
                problems += 1
    for race, suffix in RACES:
        wanted = assets / "commanders" / f"race_{race}.png"
        source = assets / f"ui_battlenet_glue_campaign_floatingraceicon_{suffix}.png"
        if wanted.is_file():
            continue
        if not source.is_file():
            print(f"MISS  assets/commanders/race_{race}.png（图集里也没有 floatingraceicon_{suffix}.png）")
            problems += 1
            continue
        if check_only:
            print(f"NEED  assets/commanders/race_{race}.png ← {rel(source)}")
            problems += 1
            continue
        print(f"MISS  assets/commanders/race_{race}.png（请在运行时素材源补齐）")
        problems += 1

    for name, target_rel in DATA_FILES:
        source = (root / name) if name == "VERSION.txt" else (assets / name)
        target = PUBLIC / target_rel
        if not source.is_file():
            print(f"MISS  {target_rel}（来源 {rel(source)} 不存在）")
            problems += 1
            continue
        same_version = name == "VERSION.txt" and target.is_file() and (
            source.read_text(encoding="utf-8").strip() == target.read_text(encoding="utf-8").strip()
        )
        if same_tree(source, target) or same_content(source, target) or same_version:
            print(f"OK    {target_rel}")
            continue
        if check_only:
            print(f"NEED  {target_rel} ← {rel(source)}")
            problems += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        print(f"DONE  {target_rel} ← {rel(source)}")
    return problems


def sync_audio(check_only: bool = False) -> int:
    """UI 音效（<assets>/sounds）与 BGM（<theme>/Music）。

    public/{theme,assets} 是 junction 时，目标文件就是运行时里那份原文件：
    `os.path.samefile` 为真就只报告，**不复制、不改写**（复制同一文件会直接毁掉源）。
    只有退化成「复制」的公共目录里才真的落一份副本。
    """
    root = runtime_root()
    groups = [
        (root / "Runtime" / "Archipelago" / "slay_assets" / "sounds", SOUND_FILES, "assets/sounds"),
        (root / "Theme" / "Music", MUSIC_FILES, "theme/Music"),
    ]
    problems = 0
    for source_dir, names, target_rel in groups:
        for name in names:
            source, target = source_dir / name, PUBLIC / target_rel / name
            if not source.is_file():
                print(f"MISS  {target_rel}/{name}（来源 {rel(source_dir)} 里没有）")
                problems += 1
                continue
            if same_tree(source, target) or same_content(source, target):
                print(f"OK    {target_rel}/{name}")
                continue
            if check_only:
                print(f"NEED  {target_rel}/{name} ← {rel(source)}")
                problems += 1
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            print(f"DONE  {target_rel}/{name} ← {rel(source)}")
    return problems


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = set(sys.argv[1:])
    check_only = "--check" in args
    print(f"运行时根  {rel(runtime_root())}")
    directories_ok = sync(force="--force" in args, check_only=check_only) == 0
    validate_only = check_only or not directories_ok
    commanders = sync_commanders(check_only=validate_only)
    audio = sync_audio(check_only=validate_only)
    return int(not directories_ok or bool(commanders or audio))


if __name__ == "__main__":
    raise SystemExit(main())
