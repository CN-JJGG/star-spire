"""只读探针：idle（没有会话）时，53 个 action 有没有「回声」。

回声 = 客户端发一帧之后，后端回 notice / error / 面板帧。界面按帧推导（哪个快照帧非空就显示哪块，
见 App.tsx:135-141），所以没有回声 = 玩家点了没反应。判据只有这一条。

实测结论（2026-12）：idle 下 52 / 53 个 action 各回一条 notice「还没有旅程：…」，来自
session_proc.py:154-171 的 Runner._pump_in（proc is None → 提示一次，按 action 去重 —— 同一个
action 第二次不再提示）；只有退出动作 close 不回（:167 显式跳过）。三个旅程动作回自己的文案：
generate「旅程配置缺失。」/ load_save「请指定要读取的存档。」/ close_run「当前没有运行中的旅程，无需关闭。」。

用法（web/ 下）：
  ../Runtime/Python/python.exe -X utf8 tests/idle_actions_probe.py        # WS 扫 53 个 action
  ../Runtime/Python/python.exe -X utf8 tests/idle_actions_probe.py --ui   # 再真点击 4 次（无头 Chrome/CDP）

退出码：0 = 现状与上面的结论一致；1 = 契约变了（那张表要重跑）。
探针只读：后端以 --idle 起（不生成旅程、不写项目树，-B 不落 pyc），Chrome profile 落在系统 temp。
"""
from __future__ import annotations

import argparse
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB / "backend"))

from slay_web.protocol import ACTIONS  # noqa: E402

try:
    from websockets.sync.client import connect as ws_connect
except ModuleNotFoundError:                       # 系统 python 没装 websockets
    raise SystemExit("需要 websockets：用 Runtime/Python/python.exe 跑本脚本（同 web/scripts/e2e.py）")

SETTLE = 0.6                                      # 一帧之后等这么久没有新帧 = 静默
FIRST_WAIT = {"load_save": 30.0}                  # 第一次要 import worlds.sc2.slay_launcher
# session_proc.py:154-171：idle 下每个 action 各回一条 notice，按 action 去重；close 是退出动作，不回（:167）。
ECHO_EXPECTED = tuple(sorted(a for a in ACTIONS if a != "close"))
REPEAT_ACTION = "shop"                            # 第二次必须静默：按 action 去重
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Backend:
    """--idle 后端（与 dev.py --idle 同一条 server.main 路径）；stderr 留档读 --log-actions 的 ACTION 行。

    --log-actions 让 server.py:134 把收到的每一帧打到 stderr —— 用来区分「后端没收到」和
    「后端收到后丢了」。argv 显式传给 main，所以 --log-actions 只被模块级的 flag 看见。
    """

    BOOT = ("import sys; sys.path.insert(0, {backend!r}); import slay_web.server as s; "
            "s.main(['--idle', '--port', '{port}'])")

    def __init__(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="slay-idle-probe-"))
        self.err = self.dir / "stderr.log"
        self.port = free_port()
        boot = self.BOOT.format(backend=str(WEB / "backend"), port=self.port)
        self.proc = subprocess.Popen(
            [sys.executable, "-B", "-X", "utf8", "-c", boot, "--log-actions"],
            stdout=subprocess.DEVNULL,
            stderr=self.err.open("w", encoding="utf-8", errors="replace"),
            creationflags=CREATE_NO_WINDOW)

    @property
    def url(self) -> str:
        return "ws://127.0.0.1:%d/ws" % self.port

    @property
    def http(self) -> str:
        return "http://127.0.0.1:%d/" % self.port

    def wait_ready(self, timeout: float = 40.0) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                ws_connect(self.url, max_size=None, open_timeout=2).close()
                return
            except OSError:
                if self.proc.poll() is not None:
                    raise SystemExit("后端启动即退出：\n" + self.received_text()[-2000:])
                time.sleep(0.2)
        raise SystemExit("后端 %.0fs 内没起来" % timeout)

    def received_text(self) -> str:
        try:
            return self.err.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def received(self) -> list[str]:
        """后端收到的 action 名（server.py:134 的 ACTION 行）。"""
        names = []
        for line in self.received_text().splitlines():
            if not line.startswith("ACTION "):
                continue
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
        "%s%s" % (f.get("event"), "「%s」" % f["message"] if f.get("message") else "")
        for f in frames) or "— 无帧"


def scan(backend: Backend) -> tuple[list[dict], dict[str, list[dict]], list[dict]]:
    ws = ws_connect(backend.url, max_size=None, open_timeout=10)
    try:
        ready = drain(ws, 5.0)                    # hub.replay：ready（idle 时没有快照可回放）
        rows: dict[str, list[dict]] = {}
        for action in ACTIONS:
            # 旅程三件套刻意不带参数：立刻走失败分支回 notice，绝不真的生成/读取/关闭。
            ws.send(json.dumps({"action": action}, ensure_ascii=False))
            rows[action] = drain(ws, FIRST_WAIT.get(action, SETTLE))
        # 同一个 action 再发一次：已经在 Runner._idle_notified 里，必须一个字节都不回。
        ws.send(json.dumps({"action": REPEAT_ACTION}, ensure_ascii=False))
        repeat = drain(ws, SETTLE)
    finally:
        ws.close()
    return ready, rows, repeat


def print_table(backend: Backend, ready: list[dict], rows: dict[str, list[dict]],
                repeat: list[dict]) -> bool:
    echoed = {name: frames for name, frames in rows.items() if frames}
    silent = [name for name, frames in rows.items() if not frames]
    received = backend.received()
    print("连上后第一帧：", describe(ready))
    print("后端收到 %d 个 action（--log-actions；扫 %d 个 + 重复 1 次）"
          % (len(received), len(ACTIONS)))
    print("\n=== 有回声（%d）===" % len(echoed))
    for action in ACTIONS:
        if action in echoed:
            print("  %-24s %s" % (action, describe(echoed[action])))
    print("\n=== 静默（%d，后端收到后一个字节都不回）===" % len(silent))
    for index in range(0, len(silent), 5):
        print("  " + ", ".join(silent[index:index + 5]))
    print("重复 %s（同 action 第二次）：%s" % (REPEAT_ACTION, describe(repeat)))
    # received 比 ACTIONS 多一条：重复那次也被 --log-actions 记下。
    ok = (tuple(sorted(echoed)) == ECHO_EXPECTED and not repeat
          and len(received) == len(ACTIONS) + 1)
    print("\n判定：", "OK —— 每个 action 各回一次（close 除外），同一 action 第二次静默" if ok
          else "契约变了：回声=%s，收到=%d，重复=%s"
               % (sorted(echoed), len(received), describe(repeat)))
    return ok


STATE_JS = ("JSON.stringify({dialogs: document.querySelectorAll('[role=dialog]').length,"
            " titles: [...document.querySelectorAll('[role=dialog] h2')].map(h => h.textContent),"
            " notices: (document.querySelector('.app__notices')?.innerText || '').trim()})")


def ui_cases(backend: Backend) -> bool:
    """四个真动作：F3（商店）/ 菜单简报 / 菜单关闭存档 / 默认入口的星图等待。"""
    sys.path.insert(0, str(WEB / "scripts"))
    import e2e

    chrome = e2e.Chrome(e2e.browser())
    cdp = chrome.cdp
    cases: list[tuple[str, list[str], dict]] = []

    def state() -> dict:
        return json.loads(cdp.js(STATE_JS))

    def wait_text(needle: str, timeout: float = 20.0) -> str:
        end = time.monotonic() + timeout
        text = ""
        while time.monotonic() < end:
            text = cdp.js("document.body.innerText") or ""
            if needle in text:
                return text
            time.sleep(0.2)
        return text

    def click_text(needle: str) -> bool:
        js = ("(()=>{const b=[...document.querySelectorAll('button')]"
              ".find(x=>(x.textContent||'').trim().startsWith(%s));"
              "if(!b) return false; b.click(); return true;})()" % json.dumps(needle, ensure_ascii=False))
        return bool(cdp.js(js))

    def step(label: str, act, wait: float = 1.2) -> None:
        mark = len(backend.received())
        act()
        time.sleep(wait)
        cases.append((label, backend.received()[mark:], state()))

    def goto(query: str) -> None:
        cdp.call("Page.navigate", url=backend.http + "?" + query)

    try:
        goto("screen=home")
        wait_text("开始冒险")
        step("home 按 F3（shop）", lambda: cdp.press("F3", 114))
        step("菜单 → 简报（briefing）",
             lambda: (cdp.press("Escape", 27), time.sleep(0.6), click_text("简报")))
        step("菜单 → 关闭当前存档（close_run）",
             lambda: (cdp.press("Escape", 27), time.sleep(0.6), click_text("关闭当前存档")), 1.5)

        # 默认入口（无 ?screen=）就是 route：没有 route 帧时 Route.tsx:142 显示「等待后端快照…」，
        # App.tsx:63-69 800ms 后回主菜单 —— 只读快照在 idle 缺席，但不是死等。
        goto("")
        time.sleep(0.4)
        waiting = cdp.js("!!document.querySelector('.route--empty')")
        body = wait_text("开始冒险", 6.0)
        print("\n=== 界面（CDP 真点击）===")
        for label, received, snapshot in cases:
            print("  %-30s 后端收到 %-16s 弹出层 %d  提示 %r"
                  % (label, received, snapshot["dialogs"], snapshot["notices"]))
        print("  默认入口（?screen=route）  先显示等待页 %s，→ 主菜单 %s"
              % (waiting, "开始冒险" in body))

        ok = True
        for label, received, snapshot in cases[:2] + cases[3:]:
            if not received or snapshot["dialogs"] or snapshot["notices"]:
                print("  意外：%s 应该「收到动作、界面毫无反应」，实际 %s" % (label, snapshot))
                ok = False
        if "当前没有运行中的旅程" not in cases[2][2]["notices"]:
            print("  意外：close_run 没回 notice（这是唯一有回声的那个）")
            ok = False
        if not waiting or "开始冒险" not in body:
            print("  意外：没有 route 帧时没有退回主菜单")
            ok = False
        return ok
    finally:
        try:
            e2e.kill_tree(chrome.proc)
            shutil.rmtree(chrome.profile, ignore_errors=True)
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="idle 下 action 回声探针")
    parser.add_argument("--ui", action="store_true", help="再跑 4 次真点击（无头 Chrome/CDP）")
    args = parser.parse_args()
    backend = Backend()
    try:
        backend.wait_ready()
        ready, rows, repeat = scan(backend)
        ok = print_table(backend, ready, rows, repeat)
        if args.ui:
            ok = ui_cases(backend) and ok
        return 0 if ok else 1
    finally:
        backend.stop()


if __name__ == "__main__":
    sys.exit(main())
