"""组装可分发的 web/_build/release/，并自检。

release 是**盖在安装根上**的增量目录：解压到与 session.py / Theme / Runtime/Archipelago 同级的
目录，Slay.cmd（或冻出来的 星际尖塔.exe）就能双击。资源不复制，MANIFEST 里只记相对路径与大小。

  python -X utf8 web/packaging/build_release.py                 # 全量（含运行时瘦身）
  python -X utf8 web/packaging/build_release.py --skip-runtime   # 复用 web/_build/python
  python -X utf8 web/packaging/build_release.py --no-selfcheck    # 只组装

自检：起 release 自带的后端（fixtures）-> urllib 拉 / -> 手搓 /ws 握手 -> 末行 RELEASE_SELFCHECK_OK。
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# 便携运行时带 python313._pth：sys.path 里没有脚本目录，同目录的模块要自己插
sys.path.insert(0, str(Path(__file__).resolve().parent))

from slim_runtime import copy_runtime  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]            # web/packaging/build_release.py -> 星际尖塔重构版/
WEB = ROOT / "web"
BUILD = WEB / "_build"
RELEASE = BUILD / "release"
SLIM = BUILD / "python"
PACKAGING = Path(__file__).resolve().parent
DIST = WEB / "frontend" / "dist"
VERSION_FILE = ROOT / "VERSION.txt"
READY = "SLAY_WEB_READY "

# 不复制的东西（体积大头）：装到安装根后由 slay_web.paths 按相对路径解析
RESOURCES = (
    "Theme",
    "Runtime/Archipelago",
    "Runtime/Archipelago/slay_assets",
    "Runtime/Archipelago/slay_fonts",
    "session.py",
)
# 复制的负载；目录会递归带上
PAYLOAD = (
    "web/host/launcher.py",
    "web/scripts/dev.py",
    "web/backend/slay_web",
    "web/frontend/dist",
    "web/frontend/src/fixtures",
)

SLAY_PY = '''"""发布入口：Slay.cmd / 星际尖塔.exe / python -X utf8 Slay.py 都落到这里。

真正的监督逻辑在 web/host/launcher.py（原样拷贝，不在这里重写一遍）：
起后端 -> 等 SLAY_WEB_READY -> 开 Chrome/Edge app 窗口 -> 退出时互相收尸。

  Slay.py --fixtures                    # 离线演示（不要存档、不要 SC2）
  Slay.py --run "Runtime/Archipelago/SlayTheStarCraftPlayers/<存档>"
  Slay.py --self-check
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# 玩家 %APPDATA% 里的包不能顶掉自带运行时（子进程也继承这两个变量）
os.environ.setdefault("PYTHONNOUSERSITE", "1")
os.environ.setdefault("PYTHONUTF8", "1")
sys.path.insert(0, str(ROOT / "web" / "host"))
# 发布目录里连自检都不该留 .pyc：否则产物文件数与 MANIFEST 对不上。
sys.dont_write_bytecode = True

from launcher import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
'''

SLAY_CMD = "\r\n".join([
    "@echo off",
    "rem 没有 exe 时的兜底：双击 = 最小化起启动器（pythonw 不弹控制台）。",
    "rem 要看日志，在本目录执行：Runtime\\Python\\python.exe -X utf8 Slay.py --fixtures",
    "setlocal",
    "set PYTHONNOUSERSITE=1",
    "set PYTHONUTF8=1",
    'cd /d "%~dp0"',
    'start /min "" "%~dp0Runtime\\Python\\pythonw.exe" -X utf8 -s "%~dp0Slay.py" %*',
    "",
])

SPEC = '''# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：把 launcher_stub.py 冻成「星际尖塔.exe」—— 只做入口，不打包后端。

  pyinstaller pyinstaller.spec        # 构建机自己 pip install pyinstaller（本仓库不联网装包）

只有入口进 exe（约 7 MB），后端仍在安装根的 Runtime/Python 里跑：session.py 与 SC2 需要用同一个
解释器拉起子进程，冻进 exe 之后「谁解释 session.py」会变成第二个运行时问题。
onedir（exclude_binaries + COLLECT）而不是 onefile：onefile 每次启动解压到 %TEMP%，被杀软拦过。
"""
import os
from pathlib import Path

ROOT = Path(globals().get("SPECPATH", os.getcwd()))

# 与 web/packaging/slim_runtime.py 的排除清单一致
EXCLUDES = [
    "kivy", "kivymd", "kivy_deps", "pygments", "docutils",
    "win32", "win32com", "win32comext", "pythonwin",
    "setuptools", "wheel", "pkg_resources",
    "PIL", "tkinter", "unittest", "test", "tests", "pydoc_data", "lib2to3", "idlelib",
]

a = Analysis(
    [str(ROOT / "launcher_stub.py")],
    pathex=[str(ROOT)],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True,
          name="星际尖塔", console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="星际尖塔")
'''


def tree_size(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    if path.is_file():
        return path.stat().st_size, 1
    total = files = 0
    for dirpath, _dirs, names in os.walk(path):
        for name in names:
            try:
                total += (Path(dirpath) / name).stat().st_size
            except OSError:
                continue
            files += 1
    return total, files


def copy_path(src: Path, dst: Path) -> None:
    if src.is_dir():
        for dirpath, _dirs, names in os.walk(src):
            for name in names:
                if name.endswith((".pyc", ".pyo")) or "__pycache__" in Path(dirpath).parts:
                    continue
                target = dst / Path(dirpath).relative_to(src) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(dirpath) / name, target)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def _stop(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def _recv_exact(sock: socket.socket, buf: bytes, n: int) -> tuple[bytes, bytes]:
    while len(buf) < n:
        chunk = sock.recv(4096)
        if not chunk:
            raise RuntimeError("WS 连接提前结束")
        buf += chunk
    return buf[:n], buf[n:]


def ws_first_frame(port: int, timeout: float = 15.0) -> str:
    """标准库手搓的 WS 握手：只证明 /ws 真能升级并吐第一帧（不开浏览器、不依赖 websockets）。"""
    key = base64.b64encode(os.urandom(16)).decode()
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.sendall((
            f"GET /ws HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise RuntimeError("握手没有响应")
            buf += chunk
        head, buf = buf.split(b"\r\n\r\n", 1)
        status = head.split(b"\r\n")[0].decode("latin-1")
        if " 101" not in status:
            raise RuntimeError(f"WS 握手失败：{status}")
        head, buf = _recv_exact(sock, buf, 2)
        opcode, length = head[0] & 0x0F, head[1] & 0x7F
        if length == 126:
            ext, buf = _recv_exact(sock, buf, 2)
            length = int.from_bytes(ext, "big")
        elif length == 127:
            ext, buf = _recv_exact(sock, buf, 8)
            length = int.from_bytes(ext, "big")
        payload, _ = _recv_exact(sock, buf, length)
        if opcode != 0x1:
            raise RuntimeError(f"首帧不是文本帧（opcode={opcode}）")
        return payload.decode("utf-8", "replace")


def self_check() -> dict:
    """起 release 自己的后端（fixtures）-> GET / -> /ws 首帧 ready -> 收掉。"""
    python = RELEASE / "Runtime" / "Python" / "python.exe"
    dev = RELEASE / "web" / "scripts" / "dev.py"
    env = dict(os.environ, PYTHONNOUSERSITE="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    proc = subprocess.Popen([str(python), "-X", "utf8", "-s", str(dev), "--fixtures", "--port", "0"],
                            cwd=str(RELEASE / "web"), env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", bufsize=1)
    ready: dict = {}
    event = threading.Event()

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip("\r\n")
            if not line:
                continue
            print(f"  [backend] {line}")
            if line.startswith(READY):
                try:
                    ready.update(json.loads(line[len(READY):]))
                except ValueError:
                    pass
                event.set()

    threading.Thread(target=pump, name="backend", daemon=True).start()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if event.wait(0.2):
            break
        if proc.poll() is not None:
            break
    try:
        if not ready:
            raise RuntimeError(f"60s 内没有 SLAY_WEB_READY（exit={proc.poll()}）")
        port = int(ready.get("port") or 0)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=15) as resp:
            status = resp.status
            body = resp.read()
        if status != 200 or b"<div" not in body:
            raise RuntimeError(f"GET / 不正常：status={status} bytes={len(body)}")
        frame = json.loads(ws_first_frame(port))
        if frame.get("event") != "ready":
            raise RuntimeError(f"/ws 首帧不是 ready：{frame}")
        return {"port": port, "http": status, "http_bytes": len(body), "ws": frame["event"]}
    finally:
        _stop(proc)


def prune_bytecode(root: Path) -> int:
    """自检的子进程可能落 .pyc；产物里不留 —— 否则每跑一次文件数与大小都变。"""
    removed = 0
    for dirpath, dirs, names in os.walk(root):
        for name in list(names):
            if name.endswith((".pyc", ".pyo")):
                (Path(dirpath) / name).unlink(missing_ok=True)
                removed += 1
        for name in list(dirs):
            if name == "__pycache__":
                shutil.rmtree(Path(dirpath) / name, ignore_errors=True)
                dirs.remove(name)
    return removed


def build(skip_runtime: bool) -> dict:
    if RELEASE.exists():
        shutil.rmtree(RELEASE)          # 只动 web/_build
    RELEASE.mkdir(parents=True)

    if skip_runtime and (SLIM / "python.exe").is_file():
        print(f"RUNTIME 复用 {SLIM}")
        copy_path(SLIM, RELEASE / "Runtime" / "Python")
    else:
        print("RUNTIME 从 Runtime/Python 瘦身复制（源目录只读）")
        copy_runtime(RELEASE / "Runtime" / "Python", quiet=True)

    for rel in PAYLOAD:
        copy_path(ROOT / rel, RELEASE / rel)
    for name, text in (("Slay.py", SLAY_PY), ("Slay.cmd", SLAY_CMD), ("pyinstaller.spec", SPEC)):
        (RELEASE / name).write_text(text, encoding="utf-8", newline="")
    copy_path(PACKAGING / "launcher_stub.py", RELEASE / "launcher_stub.py")
    return {"version": VERSION_FILE.read_text("utf-8").strip()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="组装 web/_build/release 并自检")
    parser.add_argument("--skip-runtime", action="store_true", help="复用 web/_build/python（已瘦身）")
    parser.add_argument("--no-selfcheck", action="store_true", help="只组装，不起后端验证")
    args = parser.parse_args(argv)

    if not DIST.is_dir():
        print(f"前端还没构建：{DIST} 不存在（pnpm --dir web/frontend build）")
        return 1
    meta = build(args.skip_runtime)

    check = {}
    if not args.no_selfcheck:
        print("SELFCHECK 起 release 自带后端（fixtures）")
        try:
            check = self_check()
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"RELEASE_SELFCHECK_FAILED {exc}")
            return 1

    pruned = prune_bytecode(RELEASE)
    if pruned:
        print(f"CLEAN 清掉 {pruned} 个 .pyc（自检子进程落下的）")

    py_bytes, py_files = tree_size(RELEASE / "Runtime" / "Python")
    total_bytes, total_files = tree_size(RELEASE)
    version = subprocess.run([str(RELEASE / "Runtime" / "Python" / "python.exe"), "-V"],
                             capture_output=True, text=True).stdout.strip().replace("Python ", "")
    index = DIST / "index.html"
    dist_bytes, dist_files = tree_size(DIST)
    original, _ = tree_size(ROOT / "Runtime" / "Python")
    distlib = ROOT / "Runtime" / "Python" / "Lib" / "site-packages" / "distlib"

    manifest = {
        "name": "星际尖塔（Slay the StarCraft）Web 客户端",
        "version": meta["version"],
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "built_by": "web/packaging/build_release.py",
        "install": "把本目录内容解压到安装根（与 session.py / Theme / Runtime/Archipelago 同级）",
        "python": {
            "dir": "Runtime/Python", "version": version, "bytes": py_bytes, "files": py_files,
            "original_bytes": original,
            "saved_ratio": round(1 - py_bytes / original, 4) if original else None,
        },
        "payload": {"bytes": total_bytes - py_bytes, "files": total_files - py_files},
        "total": {"bytes": total_bytes, "files": total_files},
        "frontend": {
            "dir": "web/frontend/dist", "bytes": dist_bytes, "files": dist_files,
            "built_at": datetime.fromtimestamp(index.stat().st_mtime).astimezone()
                                 .isoformat(timespec="seconds"),
        },
        "resources_not_copied": [
            {"path": rel, "bytes": tree_size(ROOT / rel)[0], "files": tree_size(ROOT / rel)[1],
             "present": (ROOT / rel).exists(), "note": "装到安装根后按相对路径解析"}
            for rel in RESOURCES
        ],
        "launch": {
            "entry": "Slay.py",
            "fallback": "Slay.cmd",
            "exe": {
                "spec": "pyinstaller.spec",
                "name": "星际尖塔.exe",
                "mode": "onedir（onefile 会解压到 %TEMP%，被杀软拦）",
                "distlib": (
                    f"可用：{distlib}" if distlib.is_dir()
                    else "缺席：site-packages 里没有 distlib，无法用它的 t.exe/w.exe 模板合成 exe；"
                         "本仓库不联网装包，所以给的是 Slay.cmd + pyinstaller.spec 两条路"
                ),
            },
        },
        "selfcheck": check,
    }
    # 打包期间的自检会 import 出 __pycache__；先把它们清掉再算大小，MANIFEST 才等于产物。
    for cache in RELEASE.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    (RELEASE / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest_bytes, manifest_files = tree_size(RELEASE)

    print("RELEASE_SIZE（MANIFEST.json 不计入）")
    print(f"  Runtime/Python   {py_bytes / 1e6:8.2f} MB  {py_files:5d} files")
    print(f"  应用负载          {(total_bytes - py_bytes) / 1e6:8.2f} MB  {total_files - py_files:5d} files")
    print(f"  合计              {total_bytes / 1e6:8.2f} MB  {total_files:5d} files")
    print(f"  含 MANIFEST       {manifest_bytes / 1e6:8.2f} MB  {manifest_files:5d} files")
    print("RESOURCES_NOT_COPIED（装到安装根后按相对路径解析）")
    for item in manifest["resources_not_copied"]:
        flag = "" if item["present"] else "  (缺失)"
        print(f"  {item['path']:<40} {item['bytes'] / 1e6:8.2f} MB{flag}")
    print(f"ARTIFACT {RELEASE}")
    if check:
        print(f"RELEASE_SELFCHECK_OK version={meta['version']} port={check['port']} "
              f"http={check['http']} ws={check['ws']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
