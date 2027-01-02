"""python -m slay_web [--fixtures] [--host 127.0.0.1] [--port 8770] [--sc2-path DIR] [--open-browser]

启动契约（桌面外壳 Program.cs 与 启动网页版.bat 都按这个读）：

1. 端口：`--port` > `SLAY_WEB_PORT` > 8770，必须是 1–65535。**真实绑定**，只有「地址已被占用」
   才向后试，最多试到首选 +100（且不超过 65535）；其它绑定错误（地址不可用/权限）直接失败，
   不靠猜、也不靠外层反复起进程。
2. 就绪：aiohttp 开始监听后，向 stdout 输出一行 JSON。桌面外壳另行检查 /api/health 的 pid：
       {"port":8771,"url":"http://127.0.0.1:8771/"}
   这一行是给父进程（bat / 外壳）解析的唯一握手行；人工信息一律走 stderr。
3. `--open-browser`：就绪后由本进程用系统默认浏览器打开**实际**端口（网页版 bat 用这个，
   不用自己解析端口）。
4. `--sc2-path DIR`：本次运行的 SC2 安装根（必须含 Versions），优先于 Config/slay_install.json
   与自动发现；只影响派生的会话子进程（写进它的 SC2PATH），不改已保存的设置。
5. `--parent-stdin`：私有管道 EOF 即退出信号（桌面外壳用它收尾，不走网络端点）。
"""
from __future__ import annotations

import argparse
import asyncio
import errno
import json
import os
import socket
import sys
import webbrowser
from threading import Thread

from aiohttp import web

from slay_web import layout, process
from slay_web.app import make_app

DEFAULT_PORT = 8770
PORT_ENV = "SLAY_WEB_PORT"
PORT_SPAN = 100          # 首选之后最多再试 100 个（首选+100，且不超过 65535）

# 只有「地址被占用」值得换端口；EADDRNOTAVAIL 之类换一百个也一样失败。
_BUSY = {errno.EADDRINUSE, 10048}   # 10048 = WSAEADDRINUSE（Windows 的原始码）


class LaunchError(RuntimeError):
    """启动参数/绑定失败：带退出码，main 负责打一行人话后退出（不抛栈）。"""

    def __init__(self, message: str, code: int = 2) -> None:
        super().__init__(message)
        self.code = code


async def watch_parent_stdin(_: web.Application) -> None:
    loop = asyncio.get_running_loop()

    def stop() -> None:
        raise web.GracefulExit()

    def wait() -> None:
        while sys.stdin.buffer.read(4096):
            pass
        if not loop.is_closed():
            loop.call_soon_threadsafe(stop)

    Thread(target=wait, name="desktop-parent", daemon=True).start()


def port_value(text: str) -> int:
    """argparse 的端口类型：非整数/越界都当场报错（退出码 2），绝不悄悄换成默认端口。"""
    try:
        value = int(str(text).strip(), 10)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"端口必须是 1–65535 的整数：{text!r}") from None
    if not 1 <= value <= 65535:
        raise argparse.ArgumentTypeError(f"端口必须在 1–65535 之间：{value}")
    return value


def default_port() -> int:
    """SLAY_WEB_PORT 可改默认值（bat 里不必写死 --port）；写错了同样报错而不是忽略。"""
    text = os.environ.get(PORT_ENV)
    if not text or not text.strip():
        return DEFAULT_PORT
    try:
        return port_value(text)
    except argparse.ArgumentTypeError as exc:
        raise LaunchError(f"{PORT_ENV} 无效：{exc}") from None


def endpoint_url(host: str, port: int) -> str:
    """给浏览器/外壳用的地址：监听 0.0.0.0 时仍报 127.0.0.1（客户端连得上的那个）。"""
    shown = "127.0.0.1" if host in ("", "0.0.0.0", "::", "*") else host
    if ":" in shown and not shown.startswith("["):
        shown = f"[{shown}]"
    return f"http://{shown}:{port}/"


def bind(host: str, first: int, span: int = PORT_SPAN) -> socket.socket:
    """真实绑定：返回已 bind 的 socket（监听交给 aiohttp），端口按需向后让。"""
    last = min(first + span, 65535)
    for port in range(first, last + 1):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                # Windows 上 SO_REUSEADDR 允许抢占别人正监听的端口，冲突就测不出来；
                # 用独占地址才能让「已占用」是硬冲突（POSIX 上这套语义本来就是默认）。
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((host, port))
            if port != first:
                print(f"slay_web: 端口 {first} 已被占用，改用 {port}", file=sys.stderr, flush=True)
            return sock
        except OSError as exc:
            sock.close()
            if exc.errno not in _BUSY and getattr(exc, "winerror", None) not in _BUSY:
                raise LaunchError(f"绑定 {host}:{port} 失败：{exc.strerror or exc}", 1) from exc
    if last == first:
        raise LaunchError(f"端口 {first} 已被占用（首选已是上限 65535，无法向后让）。", 1)
    raise LaunchError(
        f"端口 {first}–{last} 都被占用（首选 {first}，最多向后 {PORT_SPAN} 个）。"
        "先关掉占用的进程，或用 --port / SLAY_WEB_PORT 换一个起点。", 1)


def apply_sc2_path(value: str) -> str:
    """校验 --sc2-path 并把它交给本次运行的会话子进程（只覆盖这一次，不写盘）。"""
    # 允许直接粘带引号的路径（bat 里少一层引号是最常见的踩坑），去掉首尾引号再检查。
    text = str(value).strip().strip('"')
    problem = process.sc2_path_problem(text)
    if problem:
        raise LaunchError(problem + "；应指向星际争霸 II 的安装根目录（其下应有 Versions 与 SC2_x64.exe）。")
    selected = os.path.abspath(text)
    os.environ[process.SC2_PATH_ENV] = selected
    print(f"slay_web: SC2 安装目录（本次运行）= {selected}", file=sys.stderr, flush=True)
    return selected


def prepare_hotkeys_on_startup() -> None:
    """Create the editable hotkey profile when the launcher opens, not on mission entry."""
    try:
        for folder in (layout.ap_dir(), layout.REPO_RUNTIME / "Runtime" / "Archipelago"):
            if folder.is_dir():
                entry = str(folder)
                if entry not in sys.path:
                    sys.path.append(entry)
        from slay_hotkey_profiles import prepare_on_launcher_start
        prepare_on_launcher_start()
    except Exception as exc:
        print(f"slay_web: 快捷键方案初始化跳过：{exc}", file=sys.stderr, flush=True)


def open_browser(url: str) -> None:
    try:
        if not webbrowser.open(url, new=2, autoraise=True):
            print(f"请在浏览器打开 {url}", file=sys.stderr, flush=True)
    except (OSError, webbrowser.Error):
        print(f"请在浏览器打开 {url}", file=sys.stderr, flush=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="slay_web", description="星际尖塔 Web 后端")
    parser.add_argument("--fixtures", action="store_true", help="不连 SC2，回放 fixtures/session.jsonl")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=port_value, default=None,
                        help=f"起始端口 1–65535（默认取 {PORT_ENV}，否则 {DEFAULT_PORT}）；被占用时向后最多让 {PORT_SPAN} 个")
    parser.add_argument("--sc2-path", default=None, metavar="DIR",
                        help="本次运行的星际争霸 II 安装根（含 Versions），优先于已保存的设置")
    parser.add_argument("--open-browser", action="store_true",
                        help="就绪后用系统默认浏览器打开实际端口")
    parser.add_argument("--parent-stdin", action="store_true", help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        first = args.port if args.port is not None else default_port()
        if args.sc2_path is not None:
            apply_sc2_path(args.sc2_path)
        sock = bind(args.host, first)
    except LaunchError as exc:
        print(f"slay_web: {exc}", file=sys.stderr, flush=True)
        return exc.code

    port = sock.getsockname()[1]
    url = endpoint_url(args.host, port)
    app = make_app(args.fixtures)
    if not args.fixtures:
        prepare_hotkeys_on_startup()
    if args.parent_stdin:
        app.on_startup.append(watch_parent_stdin)
    def report_listening(_: str) -> None:
        # aiohttp 调用此回调时，所有站点已完成监听。
        print(json.dumps({"port": port, "url": url}, separators=(",", ":")), flush=True)
        if args.open_browser:
            Thread(target=open_browser, args=(url,), daemon=True).start()

    try:
        web.run_app(app, sock=sock, print=report_listening)
    finally:
        sock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
