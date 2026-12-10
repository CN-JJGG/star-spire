#!/usr/bin/env python3
"""Build and verify the portable Windows x64 ZIP under release/."""
from __future__ import annotations

import argparse
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "release"
EXE = "星际尖塔.exe"
NAME = "star-spire-win-x64"
WEB = "apps/web/dist"
AP = "runtime/Runtime/Archipelago"
PYTHON = "runtime/Runtime/Python/python.exe"
TACTICAL_FILES = (
    f"{AP}/SpireTacticalSupplies.galaxy", f"{AP}/SpireTacticalSupplies.xml",
    f"{AP}/SpireSpearSupplies.galaxy",
    f"{AP}/SpireProtossSupplies.galaxy", f"{AP}/SpireProtossSupplies.xml",
    f"{AP}/slay_tactical_supplies.py", f"{AP}/slay_tactical_supplies.json",
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in range(2801, 2821) if index != 2813),
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in range(2851, 2863)),
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in range(2871, 2880)),
)
STATE_PREFIXES = (
    "runtime/Config/", "runtime/Runs/", "runtime/Saves/", "runtime/Runtime/Logs/",
    f"{AP}/logs/", f"{AP}/SlayTheStarCraftPlayers/",
)
LICENSES = {
    "LICENSE": "LICENSE",
    "apps/host/Vendor/WebView2/LICENSE.txt": "licenses/WebView2-LICENSE.txt",
    "vendor/monohud/LICENSE": "licenses/monohud-LICENSE.txt",
}
REQUIRED = (
    EXE, "启动网页版.bat", "apps/host/Program.cs", "apps/web/src/App.tsx",
    f"{WEB}/index.html", f"{WEB}/VERSION.txt", "server/slay_web/__main__.py",
    "server/slay_web/fixtures/session.jsonl", PYTHON, "runtime/VERSION.txt",
    "runtime/session.py", "runtime/generate.py", "runtime/BattleUI/effects.py",
    f"{AP}/Generate.py", f"{AP}/SlayTheStarCraft.py", *TACTICAL_FILES,
)

SMOKE = '''
import asyncio, sys
from pathlib import Path

server = Path(sys.argv[1])
sys.path.insert(0, str(server))
sys.path.insert(1, str(server.parent / 'runtime'))
from aiohttp.test_utils import TestClient, TestServer
from slay_web.app import make_app
from slay_web import layout, process
import primal_chamber

assert layout.is_complete(layout.portable_root())
for script in ('session.py', 'generate.py'):
    assert process.resolve_script(script)[1] == layout.portable_root() / script

async def main():
    async with TestClient(TestServer(make_app(True))) as client:
        paths = ['/', '/VERSION.txt', '/api/health', '/theme/Blizzard/mainmenustars.png',
                 '/assets/commanders/raynor_icon.png', '/assets/wiki/index.html']
        paths.extend(sys.argv[2:])
        for path in paths:
            async with client.get(path) as response:
                assert response.status == 200, (path, response.status)
        async with client.post('/api/sessions', json={'run': '', 'fixtures': True}) as response:
            assert response.status == 200, response.status
            sid = (await response.json())['sid']
        async with client.get(f'/api/sessions/{sid}/frames?after=0&timeout=500') as response:
            frames = (await response.json())['frames']
            assert frames[0]['event'] == 'ready' and any(f['event'] == 'route' for f in frames)
        async with client.delete(f'/api/sessions/{sid}') as response:
            assert response.status == 200, response.status

asyncio.run(main())
'''


def runtime_file(path: str) -> bool:
    return (
        not path.startswith(STATE_PREFIXES)
        and path != f"{AP}/slay_the_starcraft_run.json"
        and not {"__pycache__", ".pytest_cache", ".mypy_cache"}.intersection(path.split("/"))
        and not path.endswith((".pyc", ".pyo", ".log"))
    )


def tracked_files(root: Path, *paths: str) -> list[str]:
    raw = subprocess.check_output(["git", "ls-files", "-z", "--", *paths], cwd=root)
    return sorted({path for path in raw.decode("utf-8").split("\0") if path})


def copy_sources(stage: Path) -> None:
    paths = tracked_files(ROOT, "apps", "server", "scripts", "docs", ".github", ".gitignore",
                          "AGENTS.md", "SOURCE-GUIDE.md", "README.md", "build-launcher.cmd")
    for path in paths:
        if path.startswith(("apps/web/public/audio/", "apps/web/public/commander-stage/")):
            # 大体积资源已有 dist 副本，源目录保留脚本及页面。
            if Path(path).suffix.lower() not in {".js", ".mjs", ".html", ".css"}:
                continue
        copy(ROOT / path, stage / path)
    copy(ROOT / "scripts/package-release.py", stage / "scripts/package-release.py")
    copy(ROOT / "启动网页版.bat", stage / "启动网页版.bat")
    monohud = ROOT / "vendor/monohud"
    for path in tracked_files(monohud, "packages", "LICENSE"):
        copy(monohud / path, stage / "vendor/monohud" / path)


def copy(source: Path, target: Path) -> None:
    if not source.is_file() or source.is_symlink():
        raise ValueError(f"缺少普通文件：{source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def build(work: Path) -> Path:
    if not shutil.which("npm.cmd"):
        raise ValueError("找不到 npm，请先安装 Node.js 和前端构建依赖")
    print("构建 Web 前端与 Windows x64 启动器", flush=True)
    subprocess.run(["cmd.exe", "/d", "/c", "npm.cmd", "run", "build"], cwd=ROOT / "apps/web", check=True)
    publish = work / "publish"
    subprocess.run([
        "dotnet", "publish", "apps/host/Launcher.csproj", "-c", "Release", "-r", "win-x64",
        "--self-contained", "false", "-p:RepositoryLauncher=true", "-p:CopyLauncherToRepository=false",
        "--artifacts-path", str(work / "dotnet"), "-o", str(publish),
    ], cwd=ROOT, check=True)
    return publish / EXE


def stage_release(stage: Path, launcher: Path) -> None:
    print("复制运行时、HTTP 服务和前端产物", flush=True)
    for path in sorted(set(tracked_files(ROOT, "runtime")) | set(TACTICAL_FILES)):
        if runtime_file(path):
            copy(ROOT / path, stage / path)
    copy_sources(stage)
    for source, destination in LICENSES.items():
        copy(ROOT / source, stage / destination)
    copy(launcher, stage / EXE)
    dist = ROOT / WEB
    for path in ("index.html", "VERSION.txt"):
        copy(dist / path, stage / WEB / path)
    for folder in ("static", "audio", "commander-stage"):
        shutil.copytree(dist / folder, stage / WEB / folder)
    public = "apps/web/public"
    for folder in ("theme", "assets"):
        shutil.copytree(ROOT / public / folder, stage / public / folder, dirs_exist_ok=True)
    for path in REQUIRED:
        if not (stage / path).is_file():
            raise ValueError(f"发行物缺少 {path}")
    if (stage / WEB / "VERSION.txt").read_text("utf-8-sig").strip() != (
        stage / "runtime/VERSION.txt"
    ).read_text("utf-8-sig").strip():
        raise ValueError("前端和运行时版本不一致，请同步 VERSION.txt 后重新构建前端")


def verify(stage: Path) -> None:
    dist = stage / WEB
    files = [next((dist / "static").glob("index-*.js")), next((dist / "audio").glob("*.wav")),
             dist / "commander-stage/v1/Commanders/stage.js"]
    env = {key: value for key, value in os.environ.items() if key.upper() not in {
        "SLAY_PORTABLE_ROOT", "SLAY_DIST", "SLAY_PYTHON", "PYTHONPATH", "PYTHONHOME",
    }}
    print("用包内 Python 验证 HTTP、离线回放及静态资源", flush=True)
    subprocess.run([
        str(stage / PYTHON), "-B", "-X", "utf8", "-c", SMOKE, str(stage / "server"),
        *("/" + file.relative_to(dist).as_posix() for file in files),
    ], cwd=stage, env=env, timeout=60, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-build", action="store_true", help="用现有 apps/web/dist 与仓库根启动器")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("请在 Windows 上运行，以验证包内解释器")
    OUTPUT.mkdir(exist_ok=True)
    try:
        with TemporaryDirectory(prefix=".package-", dir=OUTPUT) as tmp:
            work = Path(tmp)
            stage = work / NAME
            launcher = ROOT / EXE if args.no_build else build(work)
            stage_release(stage, launcher)
            verify(stage)
            print("生成 ZIP", flush=True)
            pending = work / f"{NAME}.zip"
            with ZipFile(pending, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
                for path in sorted(stage.rglob("*")):
                    if path.is_file():
                        archive.write(path, PurePosixPath(NAME, *path.relative_to(stage).parts).as_posix())
            target = OUTPUT / pending.name
            pending.replace(target)
        print(f"{target} ({target.stat().st_size / 2**20:.1f} MiB)")
    except (OSError, ValueError, StopIteration, subprocess.SubprocessError) as error:
        print(f"打包失败：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
