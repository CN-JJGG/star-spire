"""动作 × 状态 回声探针：53 个 action 在 idle / fixtures / 真会话 下能不能拿回一帧。

回声 = 发一帧后 N 秒内收到任意帧（notice / error / 面板 / 快照都算）。判据只到协议层：
没有帧，客户端就分不清「已处理」与「丢了」；界面按帧推导面板（App.tsx:140-146、
session/store.ts:80），所以没有回声 = 玩家点了没反应。

三段：
  1) 静态：action → 处理器（actions/__init__.dispatch），以及战斗锁表
     （app/session.py 的 _FACILITY_AND_SHOP_ACTIONS 与 protocol.LOCKED_WHILE_RUNNING 是否一致）；
  2) 实测：--idle / --fixtures，逐 action 发 WS 请求并记有没有帧；
  3) --run <存档目录>：真会话（动作按 ACTIONS 顺序发，close_run / close 排最后，它们会结束会话）。

用法（web/ 下，用便携运行时）：
  ../Runtime/Python/python.exe -X utf8 tests/action_matrix_probe.py
  ../Runtime/Python/python.exe -X utf8 tests/action_matrix_probe.py --idle --timeout 6
  ../Runtime/Python/python.exe -X utf8 tests/action_matrix_probe.py --run <存档目录>
  ../Runtime/Python/python.exe -X utf8 tests/action_matrix_probe.py --json ../dev/build/action-matrix.json

退出码：0 = 每个 action 都有回声（--allow 里的除外）；1 = 有静默；2 = 后端起不来。
探针只读：后端 -B 起（不落 pyc）、不带 --record，payload 一律只发 action 名，不带会写盘的参数
（save_slot 无 name 也不发 —— 见 --run 的 SKIP_RUN）。
"""
from __future__ import annotations

import argparse
import ast
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
sys.path.insert(0, str(WEB / "backend"))

from slay_web.protocol import ACTIONS, LOCKED_WHILE_RUNNING  # noqa: E402

try:
    from websockets.sync.client import connect as ws_connect
except ModuleNotFoundError:                       # 系统 python 没装 websockets
    raise SystemExit("需要 websockets：用 Runtime/Python/python.exe 跑本脚本（同 web/tests/idle_actions_probe.py）")

SETTLE = 0.4                                      # 第一帧之后等这么久没有新帧 = 这一帧答完了
FIRST_WAIT = {"load_save": 30.0}                  # 第一次要 import worlds.sc2.slay_launcher
LAST = ("close_run", "close")                     # 这两个会结束会话，永远排最后
MODE_ARGV = {"idle": ["--idle"], "fixtures": ["--fixtures"]}
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
# 真会话里会写存档的动作（payload 只带 action 名时唯一会真写盘的一个）；其余只发 action 名即可。
SKIP_RUN = {"save_slot"}


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def order(mode: str) -> list[str]:
    """动作顺序：close_run / close 挪到最后，免得把后面的测量变成 idle。"""
    skip = SKIP_RUN if mode == "run" else set()          # 只有真会话会被 save_slot 写盘
    rest = [name for name in ACTIONS if name not in LAST and name not in skip]
    return rest + [name for name in LAST if name in ACTIONS]


class Backend:
    """与 dev.py 同一条 server.main 路径；--log-actions 留档「后端收到了什么」。"""

    BOOT = ("import sys; sys.path.insert(0, {backend!r}); import slay_web.server as s; "
            "s.main({argv!r})")

    def __init__(self, mode: str, run_dir: Path | None = None) -> None:
        self.mode = mode
        self.dir = Path(tempfile.mkdtemp(prefix="slay-matrix-probe-"))
        self.err = self.dir / "stderr.log"
        self.port = free_port()
        argv = MODE_ARGV[mode] if mode in MODE_ARGV else ["--run", str(run_dir)]
        boot = self.BOOT.format(backend=str(WEB / "backend"), argv=[*argv, "--port", str(self.port)])
        self.proc = subprocess.Popen(
            [sys.executable, "-B", "-X", "utf8", "-c", boot, "--log-actions"],
            stdout=subprocess.DEVNULL,
            stderr=self.err.open("w", encoding="utf-8", errors="replace"),
            creationflags=CREATE_NO_WINDOW)

    @property
    def url(self) -> str:
        return "ws://127.0.0.1:%d/ws" % self.port

    def wait_ready(self, timeout: float = 40.0) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                ws_connect(self.url, max_size=None, open_timeout=2).close()
                return
            except OSError:
                if self.proc.poll() is not None:
                    raise SystemExit("后端启动即退出：\n" + self.text()[-2000:])
                time.sleep(0.2)
        raise SystemExit("后端 %.0fs 内没起来" % timeout)

    def text(self) -> str:
        try:
            return self.err.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def received(self) -> list[str]:
        names = []
        for line in self.text().splitlines():
            if line.startswith("ACTION "):
                try:
                    names.append(str(json.loads(line[len("ACTION "):]).get("action")))
                except ValueError:
                    pass
        return names

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=10)
        shutil.rmtree(self.dir, ignore_errors=True)


def drain(ws, first_wait: float) -> list[dict]:
    frames: list[dict] = []
    try:
        frames.append(json.loads(ws.recv(timeout=first_wait)))
    except TimeoutError:
        return frames
    while True:
        try:
            frames.append(json.loads(ws.recv(timeout=SETTLE)))
        except TimeoutError:
            return frames


def describe(frames: list[dict]) -> str:
    return " / ".join(
        "%s%s" % (frame.get("event"), "「%s」" % frame["message"] if frame.get("message") else "")
        for frame in frames) or "— 无帧"


def scan(backend: Backend, timeout: float) -> tuple[list[dict], dict[str, list[dict]]]:
    ws = ws_connect(backend.url, max_size=None, open_timeout=10)
    try:
        ready = drain(ws, 5.0)                    # hub.replay：ready + 最近快照
        rows: dict[str, list[dict]] = {}
        for action in order(backend.mode):
            ws.send(json.dumps({"action": action}, ensure_ascii=False))
            rows[action] = drain(ws, FIRST_WAIT.get(action, timeout))
    finally:
        ws.close()
    return ready, rows


def dedup_check(backend: Backend, action: str = "select") -> list[dict]:
    """重连后重发同一动作：还静默 = 去重是进程级的，不是连接级的。"""
    ws = ws_connect(backend.url, max_size=None, open_timeout=10)
    try:
        drain(ws, 5.0)
        ws.send(json.dumps({"action": action}, ensure_ascii=False))
        return drain(ws, 3.0)
    finally:
        ws.close()


def router() -> dict[str, str]:
    from slay_web.actions import dispatch
    table = {}
    for action in ACTIONS:
        handler = dispatch(action, {})
        table[action] = "%s.%s" % (handler.__module__.rsplit(".", 1)[-1], handler.__name__)
    return table


def session_lock() -> tuple[frozenset[str], int]:
    """从 app/session.py 里读 _FACILITY_AND_SHOP_ACTIONS（战斗锁的真源）。"""
    tree = ast.parse((ROOT / "app" / "session.py").read_text(encoding="utf-8-sig"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_FACILITY_AND_SHOP_ACTIONS":
            return frozenset(ast.literal_eval(node.value.args[0])), node.lineno
    return frozenset(), 0


def main() -> int:
    parser = argparse.ArgumentParser(description="action × 状态 回声探针")
    parser.add_argument("--idle", action="store_true", help="没有会话（桌面入口的默认启动态）")
    parser.add_argument("--fixtures", action="store_true", help="离线回放模式")
    parser.add_argument("--run", type=Path, help="真会话（存档目录；不会启动 SC2）")
    parser.add_argument("--timeout", type=float, default=2.0, help="每个动作等第一帧的秒数（默认 2）")
    parser.add_argument("--allow", default="close",
                        help="允许静默的动作（逗号分隔；默认 close —— 前端自己关窗，不需要回声）")
    parser.add_argument("--json", type=Path, help="把结果落成 JSON")
    args = parser.parse_args()
    allow = {name.strip() for name in args.allow.split(",") if name.strip()}
    modes = [name for name, chosen in (("idle", args.idle), ("fixtures", args.fixtures),
                                       ("run", args.run is not None)) if chosen]
    result: dict[str, object] = {}

    print("=== 1) 静态：%d 个 action 的落点（actions/__init__.dispatch）===" % len(ACTIONS))
    table = router()
    by_handler: dict[str, list[str]] = {}
    for action in ACTIONS:
        by_handler.setdefault(table[action], []).append(action)
    for handler, names in sorted(by_handler.items(), key=lambda row: -len(row[1])):
        print("  %-18s %2d  %s" % (handler, len(names), ", ".join(names) if len(names) <= 11 else
                                    ", ".join(names[:11]) + " …"))
    result["router"] = table

    locked, line = session_lock()
    same = locked == frozenset(LOCKED_WHILE_RUNNING)
    print("\n=== 2) 战斗锁表 ===")
    print("  app/session.py:%d  _FACILITY_AND_SHOP_ACTIONS  %d 个" % (line, len(locked)))
    print("  web/backend/slay_web/protocol.py:29  LOCKED_WHILE_RUNNING  %d 个" % len(LOCKED_WHILE_RUNNING))
    print("  %s" % ("一致 OK" if same else "不一致：session 多 %s / protocol 多 %s" % (
        sorted(locked - set(LOCKED_WHILE_RUNNING)), sorted(set(LOCKED_WHILE_RUNNING) - locked))))
    result["locked"] = sorted(locked)
    result["locked_in_sync"] = same

    if not modes:
        print("\n（没指定 --idle / --fixtures / --run，只跑静态段）")
        return 0

    bad = 0
    for mode in modes:
        backend = Backend(mode, args.run)
        try:
            backend.wait_ready()
            ready, rows = scan(backend, args.timeout)
            echoed = {name: frames for name, frames in rows.items() if frames}
            silent = [name for name, frames in rows.items() if not frames]
            received = backend.received()
            print("\n=== 3) 实测 %s ===" % mode)
            print("  连上后第一帧：%s" % describe(ready))
            print("  后端收到 %d / %d 个 action（--log-actions）" % (len(received), len(rows)))
            print("  有回声 %d：" % len(echoed))
            for action in order(mode):
                if action in echoed:
                    print("    %-26s %s" % (action, describe(echoed[action])))
            print("  静默 %d：%s" % (len(silent), ", ".join(silent) or "—"))
            if mode == "idle" and silent:
                again = dedup_check(backend)
                print("  去重复核：重连后重发 select → %s%s" % (
                    describe(again),
                    "（进程级去重：_idle_notice 只让第一个动作回声）" if not again else ""))
            defects = [name for name in silent if name not in allow]
            bad += len(defects)
            result[mode] = {"echoed": {name: [f.get("event") for f in frames] for name, frames in echoed.items()},
                            "silent": silent,
                            "received": received,
                            "defects": defects}
        finally:
            backend.stop()

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("\n结果已写入 %s" % args.json)
    print("\n判定：%s" % ("全部有回声" if not bad else "静默 %d 条（--allow 之外）" % bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
