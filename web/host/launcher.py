r"""桌面承载：一条命令完成「起后端 -> 等 SLAY_WEB_READY -> 开 app 窗口 -> 退出时互相收尸」。

进程关系（谁等谁）：监督者 launcher.py 起两个子进程，它们互不等待、谁也叫不动对方：
  * 窗口先退出（用户关窗）      -> 监督者收掉后端   -> 退出 0
  * 后端先退出（崩溃/会话结束） -> 监督者收掉窗口   -> 以后端退出码退出（0 记作 1）
  * Ctrl+C                     -> 监督者收掉窗口与后端 -> 退出 130
两个子进程各自开新进程组，控制台 Ctrl+C 只打到监督者；后端自己的子进程（session.py / SC2）跟后
端同组，收尸时一起收。
单实例：Windows 命名互斥 Local\SlayTheStarCraft.Host（CreateMutexW，不落盘）；
其它平台 <temp>/slay-host.lock 的 fcntl 非阻塞锁。第二个实例聚焦已有窗口后退出。
用法：
  python web/scripts/launch.py --fixtures
  python web/scripts/launch.py --run "Runtime/Archipelago/SlayTheStarCraftPlayers/<存档>"
  python web/scripts/launch.py --self-check       # 只起后端 + 连 WS，不开窗口（CI）
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import io
import json
import os
import signal
import socket
import struct
import subprocess
import sys

# 发布目录里跑自检/正常启动都不该留 .pyc，否则产物文件数与 MANIFEST 对不上（实测 96 个）。
sys.dont_write_bytecode = True
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

# pythonw.exe 没有控制台（stdout 是 None）；管道下默认 GBK + 块缓冲 —— 统一成 UTF-8 + 行缓冲
for _name in ("stdout", "stderr"):
    _stream = getattr(sys, _name) or open(os.devnull, "w", encoding="utf-8")
    _stream.reconfigure(encoding="utf-8", line_buffering=True)
    setattr(sys, _name, _stream)

HERE = Path(__file__).resolve().parent          # web/host
WEB = HERE.parent                               # web
ROOT = WEB.parent                               # 星际尖塔重构版/
DEV = WEB / "scripts" / "dev.py"
RUNTIME_PY = ROOT / "Runtime" / "Python" / "python.exe"
TITLE = "星际尖塔"                                # 页面 <title>，也是聚焦时找的窗口标题
MUTEX = "Local\\SlayTheStarCraft.Host"
READY = "SLAY_WEB_READY "
WINDOW_SIZE = "1280,800"
PROFILE = Path(tempfile.gettempdir()) / "slay-host-profile"

# 探测顺序与 scripts/shot.py 的 CHROME 一致（shortcut: 两处一起改）
BROWSERS = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def free_port(port: int) -> int:
    """固定端口被占时退回自动端口；端口变化会让界面设置的 localStorage 看起来丢失。"""
    if port == 0:
        return 0
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            print(f"[host] 端口 {port} 已被占用，改用自动端口（本次界面设置不会留存）")
            return 0
    return port


# 两个子进程各自成组：控制台 Ctrl+C 只打到监督者，收尸由监督者统一做
# CREATE_NO_WINDOW：RUNTIME_PY 是 python.exe（有控制台），而本进程是被 Slay.cmd / 星际尖塔.exe
# 以无控制台方式拉起的 —— 不加这个标志，用户双击后会多出一个黑框。
_DETACH = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name == "nt"
           else {"start_new_session": True})


def launch_backend(port: int, run_dir: Path | None, idle: bool = False) -> tuple[subprocess.Popen, dict, threading.Event]:
    """起 dev.py（后端用自带的 Runtime/Python，它才有 aiohttp），把 stdout 逐行搬过来。"""
    python = str(RUNTIME_PY) if RUNTIME_PY.is_file() else sys.executable
    # -B：不然自检会把 __pycache__ 写进发布目录，产物与 MANIFEST 对不上（实测 7 个 .pyc）。
    cmd = [python, "-B", "-X", "utf8", str(DEV), "--port", str(port)]
    # --idle：不预载会话（桌面入口默认），让主菜单的「开始新冒险 / 读取存档」能生成或装载旅程。
    cmd += ["--run", str(run_dir)] if run_dir else (["--idle"] if idle else ["--fixtures"])
    proc = subprocess.Popen(
        cmd, cwd=str(WEB), stdout=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace", bufsize=1,
        **_DETACH,
    )
    ready: dict = {}
    event = threading.Event()

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip("\r\n")
            if not line:
                continue
            if line.startswith(READY):
                try:
                    ready.update(json.loads(line[len(READY):]))
                except ValueError:
                    print(f"[backend] 坏 READY 行：{line}")
                event.set()
            else:
                print(f"[backend] {line}")

    threading.Thread(target=pump, name="backend-stdout", daemon=True).start()
    return proc, ready, event


def wait_ready(proc: subprocess.Popen, event: threading.Event, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if event.wait(0.25):
            return True
        if proc.poll() is not None:
            return False
    return False


def find_browser() -> Path | None:
    override = os.environ.get("SLAY_BROWSER")
    if override:
        path = Path(override)
        return path if path.is_file() else None
    for path in BROWSERS:
        if path.is_file():
            return path
    return None


def open_window(url: str) -> subprocess.Popen | None:
    """Chrome/Edge 的 app 模式；找不到浏览器就退回默认浏览器（返回 None，无法监视窗口）。"""
    exe = find_browser()
    if exe is None:
        print("[host] 没找到 Chrome/Edge，退回默认浏览器（窗口不归本进程管，关掉后按 Ctrl+C 退出）")
        if not webbrowser.open(url):
            print(f"[host] 打开浏览器失败，请手动访问 {url}")
        return None
    # 独立 profile：窗口进程生命周期才等于浏览器进程；界面设置（localStorage）也存在这里。
    profile = PROFILE / exe.stem
    profile.mkdir(parents=True, exist_ok=True)
    print(f"[host] 窗口 {exe.name} --app={url}")
    return subprocess.Popen([
        str(exe), f"--app={url}", f"--window-size={WINDOW_SIZE}",
        f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
    ], **_DETACH)


def stop(proc: subprocess.Popen | None, label: str) -> None:
    """整棵树收掉；已退出就什么都不做（三条退出路径共用）。"""
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        # CREATE_NO_WINDOW：taskkill 是控制台程序，从无控制台的启动器里跑会闪出一个黑框（关窗口时）
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        print(f"[host] {label} 不响应，已强杀")


class Instance:
    """单实例锁；close() 释放。第二个实例拿不到（返回 None）。"""

    def __init__(self, dll=None, handle: int | None = None, fh: io.IOBase | None = None) -> None:
        self.dll, self.handle, self.fh = dll, handle, fh

    @classmethod
    def acquire(cls) -> "Instance | None":
        if os.name == "nt":
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateMutexW.restype = ctypes.c_void_p
            kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
            kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
            handle = kernel32.CreateMutexW(None, True, MUTEX)
            exists = ctypes.get_last_error() == 183          # ERROR_ALREADY_EXISTS
            if not handle or exists:
                if handle:
                    kernel32.CloseHandle(handle)
                return None
            return cls(dll=kernel32, handle=handle)

        import fcntl
        lock = Path(tempfile.gettempdir()) / "slay-host.lock"
        fh = open(lock, "a+")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return None
        return cls(fh=fh)

    def close(self) -> None:
        if self.handle and self.dll is not None:
            self.dll.CloseHandle(self.handle)
            self.handle = None
        if self.fh is not None:
            self.fh.close()
            self.fh = None


def focus_existing() -> bool:
    """按窗口标题找已有的 app 窗口并带到前台；找不到返回 False。"""
    if os.name != "nt":
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    for name, types in {
        "IsWindowVisible": (ctypes.c_void_p,), "GetWindowTextLengthW": (ctypes.c_void_p,),
        "GetWindowTextW": (ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int),
        "ShowWindow": (ctypes.c_void_p, ctypes.c_int), "SetForegroundWindow": (ctypes.c_void_p,),
    }.items():
        getattr(user32, name).argtypes = types
    found: list[int] = []

    def visit(hwnd, _param) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        if TITLE not in buf.value:
            return True
        found.append(hwnd)
        return False

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(visit), None)
    if not found:
        return False
    user32.ShowWindow(found[0], 9)                        # SW_RESTORE
    user32.SetForegroundWindow(found[0])
    return True


# 最小 WS 客户端：只用标准库（CI 的解释器不一定装了 websockets）
def ws_connect(port: int, timeout: float) -> tuple[socket.socket, io.BufferedReader]:
    sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    key = base64.b64encode(os.urandom(16)).decode()
    request = (
        f"GET /ws HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
        "Upgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.sendall(request.encode("ascii"))
    reader = sock.makefile("rb")
    status = reader.readline()
    headers: dict[str, str] = {}
    while (line := reader.readline()) not in (b"\r\n", b"\n", b""):
        name, _, value = line.decode("latin-1").partition(":")
        headers[name.strip().lower()] = value.strip()
    accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
    if b" 101 " not in status or headers.get("sec-websocket-accept") != accept:
        reader.close()
        sock.close()
        raise RuntimeError(f"WS 握手失败：{status.strip()!r}")
    return sock, reader


def ws_recv(sock: socket.socket, reader: io.BufferedReader) -> str | None:
    """读一条文本消息；连接关闭返回 None。"""
    while True:
        head = reader.read(2)
        if len(head) < 2:
            return None
        opcode = head[0] & 0x0F
        length = head[1] & 0x7F
        if length == 126:
            length = struct.unpack("!H", reader.read(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", reader.read(8))[0]
        mask = reader.read(4) if head[1] & 0x80 else b""
        payload = reader.read(length) if length else b""
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        if opcode == 0x9:                                  # ping -> pong（aiohttp 心跳）
            sock.sendall(b"\x8a\x80" + b"\x00\x00\x00\x00")
            continue
        if opcode == 0x8:
            return None
        if opcode == 0x1:
            return payload.decode("utf-8")
        # shortcut: 服务端不分片、不压缩，续帧/二进制帧这里直接忽略


def ws_first(port: int, want: tuple[str, ...], timeout: float = 10.0) -> tuple[dict, list[str]]:
    sock, reader = ws_connect(port, timeout)
    seen: dict[str, dict] = {}
    order: list[str] = []
    deadline = time.monotonic() + timeout
    try:
        while len(seen) < len(want) and time.monotonic() < deadline:
            text = ws_recv(sock, reader)
            if text is None:
                break
            frame = json.loads(text)
            event = str(frame.get("event", ""))
            order.append(event)
            if event in want:
                seen[event] = frame
    finally:
        reader.close()
        sock.close()
    return seen, order


def self_check() -> int:
    """CI 用：只起后端 + 连一次 WS，收到 ready+route 就 SELF_CHECK_OK。不开窗口。"""
    print("[self-check] 起后端（fixtures 模式），不开窗口")
    proc, ready, event = launch_backend(0, None)
    try:
        if not wait_ready(proc, event, 20):
            print("[self-check] 20s 内没有 SLAY_WEB_READY（看上面的 backend 输出）")
            return 1
        port = int(ready.get("port", 0))
        try:
            seen, order = ws_first(port, ("ready", "route"))
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"[self-check] 连 WS 失败：{exc}")
            return 1
        missing = [name for name in ("ready", "route") if name not in seen]
        if missing:
            print(f"[self-check] 缺帧 {missing}；收到 {order[:8]}")
            return 1
        route = seen["route"]
        print(f"[self-check] port={port} 节点={len(route.get('chart', []))} 军费={route.get('credits')}")
        print("SELF_CHECK_OK")
        return 0
    finally:
        stop(proc, "backend")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="星际尖塔桌面承载（后端 + Chrome/Edge app 窗口）")
    parser.add_argument("--fixtures", action="store_true", help="离线：回放 frontend/src/fixtures")
    parser.add_argument("--run", type=Path, help="真实会话的存档目录（会启动 SC2）")
    parser.add_argument("--idle", action="store_true", help="不预载会话，等前端生成/读档（默认）")
    parser.add_argument("--port", type=int, default=8770, help="后端端口；0 = 自动，默认 8770")
    parser.add_argument("--self-check", action="store_true", help="只起后端 + 连 WS，不开窗口")
    args = parser.parse_args(argv)

    if args.self_check:
        return self_check()
    if sum(bool(x) for x in (args.run, args.fixtures, args.idle)) > 1:
        parser.error("--run <存档> / --fixtures / --idle 三者只能选一个")
    run_dir = args.run.expanduser().resolve() if args.run else None
    if run_dir is not None and not run_dir.is_dir():
        print(f"[host] 存档目录不存在：{run_dir}")
        return 2

    instance = Instance.acquire()
    if instance is None:
        if focus_existing():
            print(f"[host] 已在运行，已聚焦「{TITLE}」窗口")
        else:
            print("[host] 已在运行（没找到窗口，可能最小化或在别的桌面）")
        return 0

    backend: subprocess.Popen | None = None
    window: subprocess.Popen | None = None
    try:
        idle = not run_dir and not args.fixtures
        backend, ready, event = launch_backend(free_port(args.port), run_dir, idle=idle)
        print(f"[host] 后端 pid={backend.pid}（{run_dir or ('idle' if idle else 'fixtures')}）")
        if not wait_ready(backend, event, 30):
            print("[host] 后端没有在 30s 内输出 SLAY_WEB_READY（看上面的 backend 输出）")
            return 1
        url = str(ready.get("url") or f"http://127.0.0.1:{ready.get('port', args.port)}/")
        if not (WEB / "frontend" / "dist" / "index.html").is_file():
            print("[host] 前端还没构建：先 pnpm --dir web/frontend build（窗口会显示 503 提示）")
        window = open_window(url)
        print(f"[host] 运行中 {url}（关窗口或 Ctrl+C 都会收掉后端）")
        while True:
            code = backend.poll()
            if code is not None:
                print(f"[host] 后端退出（{code}），收掉窗口")
                return code or 1
            if window is not None and window.poll() is not None:
                print(f"[host] 窗口关闭（{window.returncode}），收掉后端")
                return 0
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("\n[host] Ctrl+C，收掉窗口与后端")
        return 130
    finally:
        stop(window, "窗口")
        stop(backend, "后端")
        instance.close()


if __name__ == "__main__":
    sys.exit(main())
