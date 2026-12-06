"""CDP 证据（不是 unittest）：Esc 菜单点「关闭当前存档」→ 会话真停、界面回主菜单、再生成成功。

跑的是真链路：真后端（--idle）、真 Runner、真 session.py 子进程（只连本地 MultiServer，不启动 SC2）、
无头 Chrome 真鼠标点击。CDP/Chrome 客户端直接复用 web/scripts/e2e.py，不另写一套。

用法（项目根）：
  Runtime/Python/python.exe -X utf8 web/tests/close_run_cdp.py
  Runtime/Python/python.exe -X utf8 web/tests/close_run_cdp.py --dist web/frontend/dist-close

run 目录与生成产物落在临时目录（SLAY_PORTABLE_ROOT），跑完连临时目录一起删。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
PYTHON = ROOT / "Runtime" / "Python" / "python.exe"
BACKEND = WEB / "backend"
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(WEB / "scripts"))

import e2e  # noqa: E402  CDP 客户端与 Chrome 启动（与 e2e.py 同一套）
from websockets.sync.client import connect as ws_connect  # noqa: E402

Failure = e2e.Failure
RUN_TIMEOUT = 180.0
L1 = "CDP 关闭证据 A"
L2 = "CDP 关闭证据 B"


def request(name: str, seed: str = "1") -> dict:
    # run_id 由种子等设置哈希而来：第二局必须换一个种子，否则生成器报「这次旅程已存在」。
    return {"version": 1, "mode": "adventure", "preset": 2, "custom": None, "seed": seed,
            "races": ["terran", "zerg", "protoss"], "commander": "raynor", "choices": 4,
            "player": "CDP", "name": name}


def generate(client: "WsClient", name: str, seed: str) -> dict:
    """发一次 generate 并等这一局的 route；后端拒绝时立刻带着原文失败（不白等一个超时）。"""
    client.send({"action": "generate", "request": request(name, seed)})
    end = time.monotonic() + RUN_TIMEOUT
    while time.monotonic() < end:
        frame = client.next_frame(5)
        if frame is None:
            continue
        event = frame.get("event")
        if event == "route":
            return frame
        if event == "error":
            raise Failure(f"会话报错：{frame.get('message')}")
        if event == "notice" and "已创建" not in str(frame.get("message")):
            raise Failure(f"生成被拒绝：{frame.get('message')}")
    raise Failure(f"{RUN_TIMEOUT:.0f}s 内没有等到 route")


class Backend:
    """真后端（--idle）：Runner 与 session.py 都是真的；--log-actions 让「后端收到什么」可断言。"""

    def __init__(self, runs_root: Path, dist: Path) -> None:
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
               "SLAY_PORTABLE_ROOT": str(runs_root), "SLAY_CDP_DIST": str(dist),
               "SKIP_REQUIREMENTS_UPDATE": "1"}
        code = ("import os, pathlib, sys; sys.path.insert(0, sys.argv[1]); "
                "import slay_web.server as s; "
                "s.DIST = pathlib.Path(os.environ['SLAY_CDP_DIST']); "
                "s.main(sys.argv[2:])")
        self.proc = subprocess.Popen(
            [str(PYTHON), "-X", "utf8", "-c", code, str(BACKEND), "--port", "0", "--idle", "--log-actions"],
            cwd=str(WEB), env=env, text=True, encoding="utf-8", errors="replace", bufsize=1,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=e2e.CREATE_NO_WINDOW)
        self.port = 0
        self.actions: list[dict] = []
        self.stderr: deque[str] = deque(maxlen=200)
        self.ready = threading.Event()
        threading.Thread(target=self._pump, args=(self.proc.stdout, True), daemon=True).start()
        threading.Thread(target=self._pump, args=(self.proc.stderr, False), daemon=True).start()

    def _pump(self, stream, is_stdout: bool) -> None:
        for line in stream:
            line = line.rstrip("\r\n")
            if is_stdout:
                if line.startswith("SLAY_WEB_READY "):
                    self.port = int(json.loads(line.split(" ", 1)[1])["port"])
                    self.ready.set()
                continue
            self.stderr.append(line)
            if line.startswith("ACTION "):
                try:
                    self.actions.append(json.loads(line[len("ACTION "):]))
                except ValueError:
                    pass

    def wait_ready(self, timeout: float) -> None:
        if not self.ready.wait(timeout):
            raise Failure(f"后端 {timeout:.0f}s 内没有打印 SLAY_WEB_READY")

    def mark(self) -> int:
        return len(self.actions)

    def wait_action(self, mark: int, timeout: float) -> dict:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if len(self.actions) > mark:
                return self.actions[mark]
            if self.proc.poll() is not None:
                raise Failure("后端进程已退出（code=%s）" % self.proc.returncode)
            time.sleep(0.02)
        raise Failure("等后端收到 action 超时 %.1fs" % timeout)

    def tail(self, count: int = 20) -> list[str]:
        return list(self.stderr)[-count:]


class WsClient:
    """后端的第二个客户端：generate / close_run 从这里发；Hub 广播给所有客户端，浏览器也收得到。"""

    def __init__(self, port: int) -> None:
        self.ws = ws_connect(f"ws://127.0.0.1:{port}/ws", max_size=None, open_timeout=10)

    def send(self, frame: dict) -> None:
        self.ws.send(json.dumps(frame, ensure_ascii=False))

    def next_frame(self, timeout: float) -> dict | None:
        try:
            return json.loads(self.ws.recv(timeout=timeout))
        except TimeoutError:
            return None

    def wait(self, events: tuple[str, ...], timeout: float, seen: list | None = None) -> dict:
        end = time.monotonic() + timeout
        while True:
            frame = json.loads(self.ws.recv(timeout=max(1.0, end - time.monotonic())))
            if seen is not None:
                seen.append(frame)
            if frame.get("event") in events:
                return frame
            if frame.get("event") == "error":
                raise Failure(f"会话报错：{frame.get('message')}")

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


class Page:
    """页面侧的四件事：等、取、点、按键（CDP 调用本身在 e2e.CDP 里）。"""

    def __init__(self, cdp) -> None:
        self.cdp = cdp

    def js(self, expression: str):
        return self.cdp.js(expression)

    def wait_js(self, expression: str, timeout: float, what: str):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = self.cdp.js(expression)
            if value:
                return value
            time.sleep(0.05)
        raise Failure(f"等界面「{what}」超时：{expression}")

    def click(self, point: dict | None, what: str) -> None:
        if not point:
            raise Failure(f"找不到可点的「{what}」")
        if not point.get("hit"):
            raise Failure(f"「{what}」不在可点位置（被遮挡或没渲染）：{point}")
        self.cdp.click(point["x"], point["y"])

    def press(self, key: str) -> None:
        self.cdp.press(key, e2e.E2E.KEYS[key])

    def goto(self, url: str) -> None:
        self.cdp.call("Page.navigate", url=url)
        self.wait_js("document.querySelector('.app') !== null", 20, "前端挂载并连上 WS")


def note(lines: list[str], text: str) -> None:
    lines.append(text)
    e2e.log("       " + text)


def run(backend: Backend, page: Page) -> list[str]:
    notes: list[str] = []
    url = f"http://127.0.0.1:{backend.port}/"
    page.goto(url)

    client = WsClient(backend.port)
    try:
        client.wait(("ready",), 10)

        # 0) 失败分支：还没有任何会话时发 close_run → notice，不是错误（后端此刻就是 idle）
        client.send({"action": "close_run"})
        idle = client.wait(("notice",), 15)
        if "没有运行中的旅程" not in str(idle.get("message")):
            raise Failure(f"没有会话时应当回「没有运行中的旅程」：{idle.get('message')!r}")
        note(notes, "idle 后端发 close_run → notice %r（不报错）" % idle.get("message"))

        # 1) 真生成 → 真会话给出 route（runName 证明这是这一局）
        route1 = generate(client, L1, "1")
        if route1.get("runName") != L1:
            raise Failure(f"第一局的 route.runName 不是 {L1!r}：{route1.get('runName')!r}")
        page.wait_js("!!window.__e2e.last.route", 20, "页面收到第一局的 route 帧")
        note(notes, "生成「%s」→ 真 session.py 回 route（missions=%d、chart=%d、runName=%r）"
             % (L1, len(route1.get("missions") or []), len(route1.get("chart") or []),
                route1.get("runName")))

        # 2) Esc → 菜单 → 「关闭当前存档」按钮：必须可点（不再 disabled），且没有原因行
        page.press("Escape")
        page.wait_js("document.querySelector('[role=dialog]') !== null", 5, "Esc 菜单打开")
        button = page.js(e2e.button_js("关闭当前存档", exact=True))
        if not button:
            raise Failure("Esc 菜单里没有可点的「关闭当前存档」（只找得到 !disabled 的按钮）")
        reason = page.js("(document.querySelector('[role=dialog] .menu__note') || {}).textContent ?? null")
        title = page.js("""(() => {
  const scope = document.querySelector('[role=dialog]');
  const el = [...scope.querySelectorAll('button')].find((b) => (b.textContent || '').trim() === '关闭当前存档');
  return el ? el.getAttribute('title') : 'missing';
})()""")
        if reason is not None or title is not None:
            raise Failure(f"菜单项还带着禁用原因：note={reason!r} title={title!r}")
        note(notes, "Esc 菜单里「关闭当前存档」可点（!disabled），没有 .menu__note、没有 title 原因")

        # 3) 真点击 → 后端收到 close_run；notice 只在会话子进程退出之后才广播
        mark = backend.mark()
        page.click(button, "「关闭当前存档」")
        action = backend.wait_action(mark, 8)
        if action != {"action": "close_run"}:
            raise Failure(f"点菜单发出的不是 close_run：{action}")
        note(notes, "真鼠标点菜单 → 后端收到 %s" % json.dumps(action, ensure_ascii=False))
        closed = client.wait(("notice",), 40)      # 广播：close_run 等子进程退出之后才回话
        if "旅程已关闭" not in str(closed.get("message")):
            raise Failure(f"关闭后后端没有广播「旅程已关闭」：{closed.get('message')!r}")
        page.wait_js("(document.querySelector('.app__notices')?.textContent || '').includes('旅程已关闭')",
                     10, "页面出现「旅程已关闭」notice")
        note(notes, "后端广播 notice %r —— Runner 等 session.py 子进程真退出之后才回话，没有 kill"
             % closed.get("message"))

        # 4) 界面回主菜单，且没有「会话已结束」错误帧把界面打成错误页
        page.wait_js("document.querySelector('.home') !== null && document.querySelector('[role=dialog]') === null",
                     10, "界面回主菜单（.home 渲染、菜单已关）")
        if page.js("('error' in window.__e2e.last)") is True:
            raise Failure(f"关闭后页面收到了 error 帧：{page.js('window.__e2e.last.error')}")
        page.wait_js("document.querySelector('.app__boot') === null", 5, "没有掉到断线/错误页")
        note(notes, "界面回主菜单：.home 在、[role=dialog] 已关；页面没收到 error 帧（"
             "旧的「会话已结束」这条对用户主动关闭不再发）")

        # 5) 关掉之后还能再生成：第二局真起来，页面收到新的 route
        route2 = generate(client, L2, "2")
        if route2.get("runName") != L2:
            raise Failure(f"第二局的 route.runName 不是 {L2!r}：{route2.get('runName')!r}")
        page.wait_js("(window.__e2e.last.route || {}).runName === %s" % json.dumps(L2, ensure_ascii=False),
                     20, "页面收到第二局的 route 帧")
        note(notes, "关闭之后再生成「%s」成功：真 session.py 回 route（runName=%r），"
             "页面也收到了这一帧" % (L2, route2.get("runName")))

        # 6) 重新打开页面：Hub.replay 回放的 route 属于第二局（不是被关掉那一局）
        page.goto(url)
        page.wait_js("!!window.__e2e.last.route", 20, "重连后 hub 回放 route")
        replayed = page.js("(window.__e2e.last.route || {}).runName")
        if replayed != L2:
            raise Failure(f"重连后回放的 route 不是第二局：{replayed!r}")
        nodes = page.js("document.querySelectorAll('.route-node').length")
        note(notes, "重开页面：hub 回放的是第二局的 route（runName=%r），星图渲染 %s 个节点"
             % (replayed, nodes))

        runs = json.loads(urllib.request.urlopen(f"{url}journeys", timeout=15).read().decode("utf-8"))["runs"]
        note(notes, "关闭不删存档：/journeys 仍有 %d 个 run（%s）"
             % (len(runs), "、".join(str(row.get("save_name")) for row in runs)))
        if len(runs) != 2:
            raise Failure(f"两次生成应有 2 个 run，实际 {len(runs)}：{runs}")
    finally:
        client.close()
    return notes


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    parser = argparse.ArgumentParser(description="CDP 证据：菜单关闭当前存档")
    parser.add_argument("--dist", type=Path, default=WEB / "frontend" / "dist-close")
    args = parser.parse_args()
    dist = args.dist if args.dist.is_absolute() else (WEB / args.dist).resolve()
    if not (dist / "index.html").is_file():
        e2e.log(f"缺构建产物 {dist}：先 cd web/frontend && pnpm exec vite build --outDir dist-close")
        return 2

    runs_root = Path(tempfile.mkdtemp(prefix="slay-close-cdp-"))
    backend = chrome = None
    try:
        backend = Backend(runs_root, dist)
        backend.wait_ready(30)
        e2e.log(f"CDP BACKEND pid={backend.proc.pid} port={backend.port} runs_root={runs_root}")
        chrome = e2e.Chrome(e2e.browser())
        chrome.cdp.call("Page.addScriptToEvaluateOnNewDocument", source=e2e.HOOK)
        run(backend, Page(chrome.cdp))
        e2e.log("CDP_OK close_run")
        return 0
    except Exception as exc:
        e2e.log("[FAIL] %s" % exc)
        if backend is not None:
            e2e.log("后端 stderr 最后 20 行：")
            for line in backend.tail(20) or ["（空）"]:
                e2e.log("  " + line)
        return 1
    finally:
        if chrome is not None:
            try:
                chrome.cdp.close()
            except Exception:
                pass
            e2e.kill_tree(chrome.proc)
            shutil.rmtree(chrome.profile, ignore_errors=True)
        if backend is not None:
            e2e.kill_tree(backend.proc)
        shutil.rmtree(runs_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
