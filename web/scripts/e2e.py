"""真点击 E2E：fixtures 后端 + 无头 Chrome/CDP，验证「点了按钮到底发了什么」。

每个场景断言两件事：后端收到的 action JSON 与预期一致；界面有对应的可见变化。
失败时截图到 dev/shots/e2e-<场景>.png，并打印后端 stderr 最后 20 行。说明见 web/docs/e2e.md。

用法：
  python web/scripts/e2e.py                                    # 15 条 fixture 场景，真点击
  python web/scripts/e2e.py --dist web/frontend/dist-e2e-bad   # 换构建产物（负向证明用）
  python web/scripts/e2e.py --run <存档目录>                    # 真会话（会启动 SC2），只等 route 帧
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
import tempfile
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
BACKEND = WEB / "backend"
sys.path.insert(0, str(BACKEND))

for stream in (sys.stdout, sys.stderr):          # 管道里的中文固定 UTF-8，避免 cp936 抛错
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

try:
    from websockets.sync.client import connect as ws_connect
except ModuleNotFoundError:                      # 系统 python 没装 websockets：切到项目自带运行时
    portable = ROOT / "Runtime" / "Python" / "python.exe"
    if portable.is_file() and Path(sys.executable).resolve() != portable.resolve():
        os.execv(str(portable), [str(portable), *sys.argv])
    raise SystemExit("需要 websockets：用 Runtime/Python/python.exe 跑本脚本")

from slay_web.paths import DIST  # noqa: E402

# 与 shot.py 同序：Chrome → Edge(x86) → Edge。
CHROME = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SHOTS = ROOT / "dev" / "shots"
SCENARIO_TIMEOUT = 20.0
TOTAL_TIMEOUT = 180.0
ACTION_TIMEOUT = 8.0
RUN_TIMEOUT = 120.0                             # --run：等真会话的 route 帧（SC2 起来才算）
WINDOW = "1600,900"

# 记录页面收到的快照帧数（window.__e2e.frames）—— 界面是否应用了后端新快照的观察点。
HOOK = r"""(() => {
  const Native = window.WebSocket;
  window.__e2e = { frames: 0, last: {} };
  window.WebSocket = class extends Native {
    constructor(...args) {
      super(...args);
      // last[事件名] = 最近一帧：断言的 mission / option id 读后端真发来的帧，不写死 fixture。
      this.addEventListener('message', (event) => {
        window.__e2e.frames += 1;
        try { const frame = JSON.parse(event.data); window.__e2e.last[frame.event] = frame; } catch (_) {}
      });
    }
  };
})();"""

# 第一个状态为「可选」的星图节点：坐标用于真鼠标点击，mission 读自它渲染时的 React props。
NODE_JS = r"""(() => {
  const nodes = [...document.querySelectorAll('.route-node')];
  const el = nodes.find((n) =>
    (n.querySelector('.route-node__status')?.textContent || '').startsWith('可选'));
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const key = Object.keys(el).find((k) => k.startsWith('__reactFiber$'));
  let fiber = key ? el[key] : null, mission = null;
  while (fiber && mission === null) {
    const props = fiber.memoizedProps;
    if (props && props.node && Number.isInteger(props.node.id)) mission = props.node.id;
    fiber = fiber.return;
  }
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return {
    mission,
    caption: el.querySelector('.route-node__caption')?.textContent,
    x, y,
    hit: !!hit && hit.closest('.route-node') === el,
  };
})()"""

# 按可见文字找按钮（优先 [role=dialog] 里的）：不绑屏内 class，共享 Button/Card 换样式也还能点。
# exact=False 用前缀匹配 —— 卡片按钮常把价格拼在文字后面（「购买 · 120 军费」）。
BUTTON_JS = r"""(() => {
  const scope = document.querySelector('[role=dialog]') || document;
  const el = [...scope.querySelectorAll('button')].find((b) => !b.disabled && %s);
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { text: (el.textContent || '').trim(), x, y, hit: !!hit && hit.closest('button') === el };
})()"""


def frame_js(event: str) -> str:
    """取页面收到的某一帧（HOOK 记的 last[event]）。回传 JSON 字符串而不是对象：
    Runtime.evaluate 直接把帧对象 returnByValue 回来，Chrome 会报「引用链太长」。"""
    key = json.dumps(event)
    return "window.__e2e.last[%s] ? JSON.stringify(window.__e2e.last[%s]) : null" % (key, key)


def button_js(label: str, exact: bool = False) -> str:
    text = "(b.textContent || '').trim()"
    test = "%s === %s" % (text, json.dumps(label, ensure_ascii=False)) if exact \
        else "%s.startsWith(%s)" % (text, json.dumps(label, ensure_ascii=False))
    return BUTTON_JS % test


# 按可访问名找按钮：开发者商店的购买按钮可见文字是价格（免费 / N 军费），语义名才是「购买：<商品名>」。
ARIA_BUTTON_JS = r"""(() => {
  const scope = document.querySelector('[role=dialog]') || document;
  const el = [...scope.querySelectorAll('button')].find((b) => !b.disabled && %s);
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { text: (el.textContent || '').trim(), aria: el.getAttribute('aria-label'), x, y,
           hit: !!hit && hit.closest('button') === el };
})()"""


def aria_js(label: str, exact: bool = False) -> str:
    name = "(b.getAttribute('aria-label') || '').trim()"
    test = "%s === %s" % (name, json.dumps(label, ensure_ascii=False)) if exact \
        else "%s.startsWith(%s)" % (name, json.dumps(label, ensure_ascii=False))
    return ARIA_BUTTON_JS % test


# 星图顶栏的「自由选关」按下按钮：返回 aria-pressed 的字符串（没有该按钮时 null）。
FREE_SELECT_JS = r"""(() => {
  const el = [...document.querySelectorAll('.route-hud__bar button')]
    .find((b) => (b.textContent || '').trim() === '自由选关');
  return el ? el.getAttribute('aria-pressed') : null;
})()"""


# 事件选项卡片按帧顺序渲染成 Card(onSelect) → <article role=button aria-disabled>（ui/blocks 的块控件
# 没有原生 disabled），所以按容器 .event__body 里的 .event__option 取；不可用项 aria-disabled=true 且
# tabIndex=-1（screens/story/Choices.tsx 在 .event__body 里按 options 顺序 map）。
OPTION_JS = r"""((index) => {
  const el = document.querySelectorAll('.event__body .event__option')[index];
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { text: (el.textContent || '').trim(),
           disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true', x, y,
           hit: !!hit && hit.closest('.event__option') === el };
})"""

# 按选择器取一个控件的中心点（输入框 / 开关这类不是按钮的控件）；点之前同样确认命中。
ELEMENT_JS = r"""((selector) => {
  const el = document.querySelector(selector);
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { text: (el.textContent || '').trim(), value: 'value' in el ? el.value : null,
           checked: !!el.checked, x, y, hit: !!hit && (hit === el || el.contains(hit)) };
})"""


def element_js(selector: str) -> str:
    return ELEMENT_JS + "(%s)" % json.dumps(selector)


DIALOG = "document.querySelector('[role=dialog]')"
# 控制台是整页（slay_console.py:106-121）：收起后节点仍可能留在 DOM 里，统一按「可见」判。
CONSOLE = ("(() => { const el = document.querySelector('.app__console');"
           " return el && el.offsetParent !== null ? el : null; })()")


class Failure(Exception):
    pass


def log(text: str) -> None:
    print(text, flush=True)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def browser() -> str:
    for path in CHROME:
        if path.is_file():
            return str(path)
    raise SystemExit("找不到 Chrome/Edge：装一个，或用 --browser / SLAY_BROWSER 指定路径")


def kill_tree(proc: subprocess.Popen | None) -> None:
    """Windows 上整棵收掉（Chrome 会留渲染子进程），POSIX 退回 terminate。"""
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=CREATE_NO_WINDOW)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


class Backend:
    """后端进程（fixtures 或 --run 真会话）；--log-actions 的 ACTION 行是「后端收到了什么」的唯一依据。"""

    def __init__(self, dist: Path, run: Path | None = None) -> None:
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        if run is not None:
            # 真会话：dev.py --run 起 session.py（会拉起 SC2）。这一模式只断言「route 帧 → 星图节点」，
            # 不看 action，所以不带 --log-actions（dev.py 也不转发它）。
            command = [sys.executable, str(WEB / "scripts" / "dev.py"),
                       "--run", str(run), "--port", "0"]
        else:
            if dist != DIST:
                # --dist：只把 server.DIST 指到另一份构建产物，共享 dist 一个字节不动。
                env["SLAY_E2E_DIST"] = str(dist)
            # 便携运行时是 embed 版（python313._pth 不含 cwd），-m 找不到 slay_web，这里显式插 sys.path。
            command = [sys.executable, "-c",
                       "import os, pathlib, sys; sys.path.insert(0, sys.argv[1]); "
                       "import slay_web.server as s; "
                       "s.DIST = pathlib.Path(os.environ.get('SLAY_E2E_DIST') or s.DIST); "
                       "s.main(sys.argv[2:])",
                       str(BACKEND), "--fixtures", "--port", "0", "--log-actions"]
        self.proc = subprocess.Popen(
            command, cwd=str(BACKEND), env=env, text=True, encoding="utf-8", errors="replace",
            bufsize=1, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=CREATE_NO_WINDOW)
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
            raise Failure("后端 %.0fs 内没有打印 SLAY_WEB_READY" % timeout)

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
        raise Failure("等后端收到 action 超时 %.1fs（这次一个都没收到）" % timeout)

    def tail(self, count: int = 20) -> list[str]:
        return list(self.stderr)[-count:]


class CDP:
    """最小 CDP 客户端：只发请求、只认 id，事件丢掉。"""

    def __init__(self, url: str) -> None:
        self.ws = ws_connect(url, max_size=None, open_timeout=10)
        self.seq = 0
        self.timeout = 15.0                     # 每个场景开始时按预算收紧，见 E2E.run

    def call(self, method: str, **params):
        self.seq += 1
        ident = self.seq
        self.ws.send(json.dumps({"id": ident, "method": method, "params": params}))
        while True:
            try:
                frame = json.loads(self.ws.recv(timeout=self.timeout))
            except TimeoutError as exc:
                raise Failure("CDP %s %.0fs 无响应" % (method, self.timeout)) from exc
            if frame.get("id") != ident:
                continue
            if "error" in frame:
                raise Failure("CDP %s 失败：%s" % (method, frame["error"].get("message")))
            return frame.get("result", {})

    def js(self, expression: str):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if result.get("exceptionDetails"):
            details = result["exceptionDetails"]
            message = (details.get("exception") or {}).get("description") or details.get("text")
            raise Failure("页面脚本异常：%s" % message)
        return result.get("result", {}).get("value")

    def click(self, x: float, y: float) -> None:
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

    def press(self, key: str, vk: int) -> None:
        for kind in ("rawKeyDown", "keyUp"):
            self.call("Input.dispatchKeyEvent", type=kind, key=key, code=key,
                      windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


class Chrome:
    def __init__(self, exe: str) -> None:
        self.profile = tempfile.mkdtemp(prefix="slay-e2e-")
        self.port = free_port()
        self.command = [
            exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--no-first-run", "--no-default-browser-check", "--remote-allow-origins=*",
            "--remote-debugging-port=%d" % self.port,
            "--user-data-dir=%s" % self.profile,
            "--window-size=%s" % WINDOW,
            "about:blank",
        ]
        self.errlog = Path(self.profile) / "chrome.err"
        self.proc = subprocess.Popen(self.command, stdout=subprocess.DEVNULL,
                                     stderr=self.errlog.open("w", encoding="utf-8", errors="replace"),
                                     creationflags=CREATE_NO_WINDOW)
        try:
            self.cdp = CDP(self._debugger_url())
            self.cdp.call("Page.enable")          # 没有 Page.enable 时 addScriptToEvaluateOnNewDocument 不生效
        except BaseException:
            kill_tree(self.proc)                  # 构造失败时对象还没交出去，自己收尸
            shutil.rmtree(self.profile, ignore_errors=True)
            raise

    def _chrome_stderr(self) -> str:
        try:
            return self.errlog.read_text(encoding="utf-8", errors="replace")[-800:]
        except OSError:
            return ""

    def _debugger_url(self) -> str:
        # Chrome 只在 --remote-debugging-port=0 时写 DevToolsActivePort；固定端口不写。
        # 先按约定读文件（写了就以它为准），没写就回到已探测到的空闲端口。
        devtools = Path(self.profile) / "DevToolsActivePort"
        end = time.monotonic() + 5
        while time.monotonic() < end:
            try:
                lines = devtools.read_text(encoding="utf-8").split()   # 刚写完时可能仍被独占
            except OSError:
                lines = []
            if lines:
                self.port = int(lines[0])
                break
            if self.proc.poll() is not None:
                raise Failure("浏览器启动即退出（code=%s）：%s"
                              % (self.proc.returncode, self._chrome_stderr()))
            time.sleep(0.05)
        end = time.monotonic() + 15
        while time.monotonic() < end:
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % self.port, timeout=2) as resp:
                    targets = json.load(resp)
            except OSError:
                time.sleep(0.1)
                continue
            for target in targets:
                if target.get("type") == "page" and target.get("webSocketDebuggerUrl"):
                    return target["webSocketDebuggerUrl"]
            time.sleep(0.1)
        raise Failure("%d 端口上没有 DevTools（读不到 DevToolsActivePort 文件）：%s"
                      % (self.port, self._chrome_stderr()))


class E2E:
    KEYS = {"F2": 113, "F3": 114, "F4": 115, "F10": 121, "Escape": 27}

    def __init__(self, dist: Path, exe: str, deadline: float, run: Path | None = None) -> None:
        self.dist = dist
        self.exe = exe
        self.deadline = deadline
        self.run_dir = run
        self.backend: Backend | None = None
        self.chrome: Chrome | None = None
        self.cdp: CDP | None = None
        self.url = ""
        self.limit = deadline

    # ---- 生命周期 -------------------------------------------------------
    def start(self) -> None:
        self.backend = Backend(self.dist, self.run_dir)
        self.backend.wait_ready(RUN_TIMEOUT if self.run_dir else 20)
        self.url = "http://127.0.0.1:%d/" % self.backend.port
        try:
            self.chrome = Chrome(self.exe)
            self.cdp = self.chrome.cdp
            self.cdp.call("Page.addScriptToEvaluateOnNewDocument", source=HOOK)
        except BaseException:
            self.stop()
            raise
        self.goto()
        self.reset()

    def stop(self) -> None:
        if self.cdp is not None:
            self.cdp.close()
        if self.chrome is not None:
            kill_tree(self.chrome.proc)
            shutil.rmtree(self.chrome.profile, ignore_errors=True)
        if self.backend is not None:
            kill_tree(self.backend.proc)

    # ---- 等待/输入 ------------------------------------------------------
    def wait_js(self, expression: str, timeout: float, what: str):
        end = min(time.monotonic() + timeout, self.limit)
        while time.monotonic() < end:
            value = self.cdp.js(expression)
            if value:
                return value
            time.sleep(0.05)
        raise Failure("等界面「%s」超时：%s" % (what, expression))

    def frames(self) -> int:
        return int(self.cdp.js("window.__e2e.frames") or 0)

    def wait_frames(self, before: int, count: int, what: str) -> None:
        self.wait_js("(window.__e2e.frames - %d) >= %d" % (before, count), 3, what)

    def click(self, point: dict | None, what: str) -> None:
        if not point:
            raise Failure("找不到可点的「%s」" % what)
        if not point.get("hit"):
            raise Failure("「%s」不在可点位置（被遮挡或没渲染）：%r" % (what, point))
        self.cdp.click(point["x"], point["y"])

    def press(self, key: str) -> None:
        self.cdp.press(key, self.KEYS[key])

    def wait_action(self, mark: int) -> dict:
        """等后端日志里出现第 mark 条 action；超时也受场景预算约束。"""
        timeout = max(0.5, min(ACTION_TIMEOUT, self.limit - time.monotonic()))
        return self.backend.wait_action(mark, timeout)

    def goto(self) -> None:
        self.cdp.call("Page.navigate", url=self.url)
        # 真会话要等 SC2 起来后的第一条 route 帧（≤120s）；fixture 模式一条 route 就够。
        self.wait_js("document.querySelectorAll('.route-node').length > 0",
                     RUN_TIMEOUT if self.run_dir else 15, "页面挂载并收到星图快照")

    def open_panel(self, name: str) -> None:
        """?panel=<x>：后端在 WS 握手时补推那块面板的帧（server.py:47-52，connect.ts 把查询串转给 WS）。

        每次换一个全新后端：Hub.replay 会把 last 里的快照全推一遍，前面场景留下的 shop/inventory
        会盖过 facility（App 的面板优先级 choices > briefing > shop > inventory > facility > developer），
        所以只换页面不够，得让 last 从空开始 —— 场景之间才不互相依赖顺序。
        """
        kill_tree(self.backend.proc)
        self.backend = Backend(self.dist)
        self.backend.wait_ready(20)
        self.url = "http://127.0.0.1:%d/" % self.backend.port
        self.cdp.call("Page.navigate", url=self.url + "?panel=" + name)
        self.wait_js("%s !== null" % DIALOG, 10, "?panel=%s 的面板出现" % name)

    def reset(self) -> None:
        """场景之间还原成「无面板、无控制台」；只用键盘关，不发后端 action。"""
        for _ in range(4):
            if not self.cdp.js("!!" + DIALOG):
                break
            self.press("Escape")
            time.sleep(0.15)
        if self.cdp.js("!!" + CONSOLE):
            self.press("F10")
            time.sleep(0.15)
        self.wait_js("!%s && !%s" % (DIALOG, CONSOLE), 5, "场景开始前界面干净")

    # ---- 场景 -----------------------------------------------------------
    def scenario_a(self) -> list[str]:
        node = self.wait_js(NODE_JS, 5, "找到第一个「可选」节点")
        if node.get("mission") is None:
            raise Failure("读不到节点的 mission（React props）：%r" % node)
        mission = node["mission"]
        frames = self.frames()
        mark = self.backend.mark()
        self.click(node, "星图节点")
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        expect = {"action": "select", "mission": mission}
        if action != expect:
            raise Failure("发出的 action 不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_js("document.activeElement && document.activeElement.classList.contains('route-node')",
                     2, "点击的节点获得焦点")
        self.wait_frames(frames, 1, "select 后新的 route 快照被界面应用")
        return [
            "action = %s（mission 读自界面节点「%s」的 React props，没有写死 id）"
            % (json.dumps(expect, ensure_ascii=False), node.get("caption")),
            "界面 = 被点的节点获得焦点；收到并应用 1 个新快照；星图仍在（未白屏）",
        ]

    def scenario_b(self) -> list[str]:
        mark = self.backend.mark()
        frames = self.frames()
        self.press("F3")
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        if action != {"action": "shop"}:
            raise Failure("F3 发出的 action 不是 {\"action\":\"shop\"}：收到 %s"
                          % json.dumps(action, ensure_ascii=False))
        self.wait_js("document.querySelector('[role=dialog] .shop') !== null", 5, "商店面板打开")
        self.wait_frames(frames, 1, "商店快照被界面应用")

        button = self.wait_js(button_js("购买"), 5, "找到一张可购买卡片的「购买」按钮")
        mark = self.backend.mark()
        frames = self.frames()
        self.click(button, "购买按钮")
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        token = action.get("token")
        if set(action) != {"action", "token"} or action.get("action") != "buy" \
                or not isinstance(token, str) or not token:
            raise Failure("购买发出的不是 {\"action\":\"buy\",\"token\":<非空>}：收到 %s"
                          % json.dumps(action, ensure_ascii=False))
        self.wait_frames(frames, 1, "购买后新的 shop 快照被界面应用")
        if not self.cdp.js("document.querySelector('[role=dialog] .shop') !== null"):
            raise Failure("购买后商店面板消失了：界面没有应用新快照")
        return [
            "F3 → action = {\"action\":\"shop\"}；商店面板出现",
            "点「%s」→ action = {\"action\":\"buy\",\"token\":\"%s\"}（token 非空）"
            % (button.get("text"), token),
            "界面 = 购买后收到并应用 1 个新 shop 快照，商店面板仍在",
        ]

    def scenario_c(self) -> list[str]:
        mark = self.backend.mark()
        self.press("F2")
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        if action != {"action": "inventory"}:
            raise Failure("F2 发出的 action 不是 {\"action\":\"inventory\"}：收到 %s"
                          % json.dumps(action, ensure_ascii=False))
        self.wait_js("%s && %s.querySelector('.inv') !== null" % (DIALOG, DIALOG), 5, "仓库面板出现")
        self.press("Escape")
        self.wait_js("!%s" % DIALOG, 5, "Escape 后面板消失（[role=dialog] 不存在）")
        if self.cdp.js("document.querySelector('.inv') !== null"):
            raise Failure("Escape 后 [role=dialog] 没了，但 .inv 还留在 DOM 里")
        return [
            "F2 → action = {\"action\":\"inventory\"}；[role=dialog] .inv 出现",
            "Escape → [role=dialog] 与 .inv 都不存在（DOM 上确认面板真的关了）",
        ]

    def scenario_d(self) -> list[str]:
        # 先开关一次仓库，逼 App 重渲染：F10 若被重复监听，这里就能看出来。
        mark = self.backend.mark()
        self.press("F2")
        self.wait_action(mark)
        self.wait_js("%s && %s.querySelector('.inv') !== null" % (DIALOG, DIALOG), 5, "仓库面板出现（预热）")
        self.press("Escape")
        self.wait_js("!%s" % DIALOG, 5, "预热面板关闭")

        mark = self.backend.mark()
        self.press("F10")
        self.wait_js("%s !== null" % CONSOLE, 3, "第一次 F10 后控制台出现")
        self.press("F10")
        self.wait_js("%s === null" % CONSOLE, 3, "第二次 F10 后控制台消失")
        if self.backend.mark() != mark:
            raise Failure("F10 不该往后端发 action，却收到 %s"
                          % json.dumps(self.backend.actions[mark], ensure_ascii=False))
        return [
            "F10（第 1 次）→ .app__console 出现；F10（第 2 次）→ 消失：每次都只切换一次",
            "预热过一轮 F2/Escape 重渲染，重复监听会让第一次 F10 保持关闭（已覆盖）",
            "F10 全程 0 个 action（纯前端开关，符合预期）",
        ]

    # ---- 面板场景（?panel=<x>：后端在 WS 握手时补推那一帧，server.py:47） ------------
    def scenario_e(self) -> list[str]:
        # 从星图的「设施」入口打开（Route.tsx 的 PANEL_ENTRIES），不再用 ?panel= 旁路。
        frames = self.frames()
        entry = self.wait_js(button_js("设施", exact=True), 5, "星图的「设施」入口按钮")
        mark = self.backend.mark()
        self.click(entry, "星图「设施」入口")
        expect = {"action": "facility"}
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        if action != expect:
            raise Failure("「设施」入口发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_js("(%s && (%s.textContent || '').includes('指挥官设施'))" % (DIALOG, DIALOG), 5,
                     "设施面板里出现「指挥官设施」")
        self.wait_frames(frames, 1, "打开设施后收到新 facility 快照")
        button = self.wait_js(button_js("刷新", exact=True), 5, "设施页的「刷新」按钮")
        # 帧数要在「刷新」之后重新取：沿用点击「设施」前那个计数，这次广播还没到就算满足，
        # Escape 之后那条 facility 帧又会把面板重新挂上（下一个场景 reset 就清不掉）。
        frames = self.frames()
        mark = self.backend.mark()
        self.click(button, "刷新按钮")
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        if action != expect:
            raise Failure("「刷新」发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_frames(frames, 1, "刷新后新的 facility 快照被界面应用")
        if not self.cdp.js("!!" + DIALOG):
            raise Failure("刷新后设施面板消失了：界面没有应用新快照")
        self.press("Escape")
        self.wait_js("!%s" % DIALOG, 5, "Escape 后设施面板关闭")
        return [
            "星图点「%s」→ action = %s；[role=dialog] 里出现「指挥官设施」"
            % (entry.get("text"), json.dumps(expect, ensure_ascii=False)),
            "点「刷新」→ action = %s；刷新后收到并应用 1 个新 facility 快照，面板仍在"
            % json.dumps(expect, ensure_ascii=False),
            "Escape → [role=dialog] 消失（DOM 上确认关了）",
        ]

    def scenario_f(self) -> list[str]:
        self.open_panel("choices")
        frame = json.loads(self.wait_js(frame_js("choices"), 5, "页面收到 choices 帧"))
        options = frame.get("options") or []
        available = [i for i, row in enumerate(options) if row.get("available")]
        blocked = [i for i, row in enumerate(options) if not row.get("available")]
        if not available or not blocked:
            raise Failure("choices 帧里要同时有可用与 available:false 的选项：%r" % options)

        # available:false → 渲染成 disabled 卡片：点它的中心，后端 1.2s 内不该收到任何 action。
        point = self.cdp.js(OPTION_JS + "(%d)" % blocked[0])
        if not point or not point.get("disabled"):
            raise Failure("available:false 的选项没渲染成 disabled 卡片：%r" % point)
        if not point.get("hit"):
            raise Failure("不可用选项的卡片不在可点位置：%r" % point)
        mark = self.backend.mark()
        self.click(point, "不可用的选项")
        time.sleep(1.2)
        if self.backend.mark() != mark:
            raise Failure("点了 available:false 的选项，后端却收到 %s"
                          % json.dumps(self.backend.actions[mark], ensure_ascii=False))
        if not self.cdp.js("!!" + DIALOG):
            raise Failure("点不可用选项后面板关掉了")

        # 第一个可用选项 → choose；option 读这一帧的 id，不写死 fixture 的值。
        index = available[0]
        expect = {"action": "choose", "option": options[index]["id"]}
        point = self.cdp.js(OPTION_JS + "(%d)" % index)
        frames = self.frames()
        mark = self.backend.mark()
        self.click(point, "第一个可用选项")
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        if action != expect:
            raise Failure("点第一个可用选项发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_frames(frames, 1, "choose 后新的 choices 快照被界面应用")
        self.press("Escape")
        self.wait_js("!%s" % DIALOG, 5, "Escape 后事件面板关闭")
        return [
            "available:false 的选项是 disabled 卡片：点了 1.2s，后端 0 个 action，面板没动",
            "点第一个可用选项 → action = %s（option 取自页面收到的 choices 帧）"
            % json.dumps(expect, ensure_ascii=False),
            "choose 后收到并应用 1 个新 choices 快照；Escape 关掉 [role=dialog]",
        ]

    def scenario_g(self) -> list[str]:
        self.open_panel("briefing")
        frame = json.loads(self.wait_js(frame_js("briefing"), 5, "页面收到 briefing 帧"))
        mission = frame.get("mission")
        if not isinstance(mission, int):
            raise Failure("briefing 帧没有整数 mission：%r" % frame)
        button = self.wait_js(button_js("开始任务", exact=True), 5, "简报的「开始任务」按钮")
        mark = self.backend.mark()
        self.click(button, "开始任务")
        expect = {"action": "launch", "mission": mission, "windowed": False}
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        if action != expect:
            raise Failure("点「开始任务」发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        # 修过的缺陷：点完面板曾自己关掉。这里等 1.5s —— 关窗只由后端的 launch 帧驱动。
        time.sleep(1.5)
        if not self.cdp.js("!!" + DIALOG):
            raise Failure("点「开始任务」后面板自己关了：应该等后端的 launch 帧")
        disabled = self.cdp.js("""(() => {
  const scope = document.querySelector('[role=dialog]');
  const el = scope && [...scope.querySelectorAll('button')].find((b) => (b.textContent || '').trim() === '开始任务');
  return !!el && el.disabled;
})()""")
        if not disabled:
            raise Failure("「开始任务」点完没置灰：一份简报只放行一次")
        return [
            "点「开始任务」→ action = %s" % json.dumps(expect, ensure_ascii=False),
            "1.5s 后 [role=dialog] 仍在、按钮已置灰：面板等后端 launch 帧，不自己关（修过的缺陷）",
        ]

    def scenario_h(self) -> list[str]:
        self.open_panel("reward")
        frame = json.loads(self.wait_js(frame_js("choices"), 5, "页面收到 reward 帧"))
        if frame.get("command") != "reward":
            raise Failure("?panel=reward 推来的不是奖励帧（command=%r）" % frame.get("command"))
        options = frame.get("options") or []
        if not options or not options[0].get("id"):
            raise Failure("reward 帧没有可领取的选项：%r" % options)
        expect = {"action": "reward", "option": options[0]["id"]}
        button = self.wait_js(button_js("领取", exact=True), 5, "奖励卡片的「领取」按钮")
        mark = self.backend.mark()
        self.click(button, "领取")
        action = self.backend.wait_action(mark, ACTION_TIMEOUT)
        if action != expect:
            raise Failure("点「领取」发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        sent = str(action.get("option") or "")
        if len(sent) != 24 or any(ch not in "0123456789abcdef" for ch in sent):
            raise Failure("reward 的 option 不是 24 位小写 hex：%r" % sent)
        return [
            "点「领取」→ action = %s" % json.dumps(expect, ensure_ascii=False),
            "option = %s（24 位小写 hex，取自页面收到的 reward 帧）" % sent,
        ]

    # ---- 新接线动作（.tmp-wire 的一次性脚本验证过，这里固化成常驻场景） ----------------
    def scenario_i(self) -> list[str]:
        # 「保存进度」按钮已按 Kivy 删掉：航线页没有它，保存入口在导航菜单的「保存旅程」
        # （slay_theme.py:660 的 save_run）。这里从顶栏「菜单」进去，动作与帧都照旧。
        menu = self.wait_js(element_js(".navbar__menu"), 5, "顶栏「菜单」按钮")
        self.click(menu, "菜单")
        button = self.wait_js(button_js("保存旅程", exact=True), 5, "导航菜单的「保存旅程」")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(button, "保存旅程")
        prompt_expect = {"action": "save_prompt"}
        action = self.wait_action(mark)
        if action != prompt_expect:
            raise Failure("点「保存旅程」发出的不是 %s：收到 %s"
                          % (json.dumps(prompt_expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_js("document.querySelector('.save') !== null", 5, "存档对话框出现")
        frame = json.loads(self.wait_js(frame_js("save_prompt"), 5, "页面收到 save_prompt 帧"))
        name = frame.get("name")
        if not isinstance(name, str) or not name:
            raise Failure("save_prompt 帧没有默认存档名：%r" % frame)
        field = self.wait_js(element_js(".save .block-field__control"), 5, "存档名输入框")
        if field.get("value") != name:
            raise Failure("输入框预填值不是 save_prompt 帧的 name：界面 %r，帧 %r" % (field.get("value"), name))
        hint = self.cdp.js("document.querySelector('.save .block-field__hint')?.textContent || ''")
        if name not in hint:
            raise Failure("对话框没有说明后端默认名：%r" % hint)
        self.wait_frames(frames, 1, "save_prompt 帧被界面应用")

        save = self.wait_js(button_js("保存", exact=True), 5, "对话框「保存」按钮")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(save, "对话框「保存」")
        slot_expect = {"action": "save_slot", "name": name}
        action = self.wait_action(mark)
        if action != slot_expect:
            raise Failure("点「保存」发出的不是 %s：收到 %s"
                          % (json.dumps(slot_expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_js("document.querySelector('.save') === null", 5, "保存后对话框关闭")
        self.wait_js("(document.querySelector('.app__notices')?.textContent || '').includes('已保存旅程进度')",
                     5, "后端回执 notice 出现在页面")
        self.wait_frames(frames, 1, "save_slot 后的 notice 帧被应用")
        return [
            "点顶栏「菜单」→「保存旅程」→ action = %s；对话框出现，输入框预填 save_prompt 帧的 name「%s」，提示「%s」"
            % (json.dumps(prompt_expect, ensure_ascii=False), name, hint),
            "点「保存」→ action = %s（name 取自帧，不写死）；对话框关闭" % json.dumps(slot_expect, ensure_ascii=False),
            "后端 notice「已保存旅程进度」渲染到 .app__notices；收到并应用 1 个新帧",
        ]

    def scenario_j(self) -> list[str]:
        # Kivy 那边这个设置只在旅程设置里写；Web 的星图顶栏把它做成 slay_active 样式的按下按钮
        # （screens/route/RouteHud.tsx），开关语义在 aria-pressed 上，不是 input[role=switch]。
        button = self.wait_js(button_js("自由选关"), 5, "星图「自由选关」按钮")
        frame = json.loads(self.wait_js(frame_js("route"), 5, "页面收到 route 帧"))
        if frame.get("freeSelect") is not False:
            raise Failure("route 帧的 freeSelect 不是 false：%r" % frame.get("freeSelect"))
        pressed = self.cdp.js(FREE_SELECT_JS)
        if pressed != "false":
            raise Failure("自由选关初始不是关着（aria-pressed=%r）：%r" % (pressed, button))
        frames = self.frames()
        mark = self.backend.mark()
        self.click(button, "自由选关按钮")
        expect = {"action": "set_free_select", "enabled": True}
        action = self.wait_action(mark)
        if action != expect:
            raise Failure("点「自由选关」发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_js("(%s) === 'true'" % FREE_SELECT_JS, 5, "按钮随新的 route 帧变成按下")
        self.wait_frames(frames, 1, "set_free_select 后的 route 帧被应用")
        if self.cdp.js("window.__e2e.last.route?.freeSelect") is not True:
            raise Failure("回放的 route 帧不是 freeSelect=true：%r" % self.cdp.js("window.__e2e.last.route?.freeSelect"))
        return [
            "星图「自由选关」按钮初始 aria-pressed=false；点它 → action = %s" % json.dumps(expect, ensure_ascii=False),
            "后端回 freeSelect=true 的 route 帧（fixtures/route_free.json）：按钮变 aria-pressed=true；收到并应用 1 个新快照",
        ]

    def scenario_k(self) -> list[str]:
        self.open_panel("shop")
        frame = json.loads(self.wait_js(frame_js("shop"), 5, "页面收到 shop 帧"))
        lockable = [row for row in frame.get("rows") or [] if row.get("canLock")]
        if not lockable or not lockable[0].get("token"):
            raise Failure("shop 帧里没有 canLock=true 且带 token 的科技行：%r" % (frame.get("rows") or []))
        row = lockable[0]
        # 科技行在「人类升级」这类分类页签里，不在首个页签；先点开它所在页签（文字取自帧的 sections）。
        section = next((s for s in frame.get("sections") or []
                        if row.get("itemId") in (s.get("names") or []) and s.get("title")), None)
        if not section:
            raise Failure("shop 帧的 sections 里找不到 canLock 行 %r：%r"
                          % (row.get("itemId"), frame.get("sections")))
        tab = self.wait_js(button_js(section["title"]), 5, "分类页签「%s」" % section["title"])
        self.click(tab, "分类页签「%s」" % section["title"])
        button = self.wait_js(button_js("锁定", exact=True), 5, "科技行的「锁定」按钮")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(button, "锁定按钮")
        expect = {"action": "lock_tech", "token": row["token"]}
        action = self.wait_action(mark)
        if action != expect:
            raise Failure("点「锁定」发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_js("document.querySelector('.shop__lock')?.textContent?.trim() === '解锁'", 5,
                     "锁定后按钮变「解锁」")
        self.wait_frames(frames, 1, "lock_tech 后的 shop 帧被应用")
        if not self.cdp.js("%s && %s.querySelector('.shop') !== null" % (DIALOG, DIALOG)):
            raise Failure("锁定后商店面板消失了")
        self.press("Escape")
        self.wait_js("!%s" % DIALOG, 5, "Escape 后商店面板关闭")
        return [
            "点页签「%s」→ 点「%s」→ action = %s（token 取自页面收到的 shop 帧里 canLock 的那一行）"
            % (section["title"], button.get("text"), json.dumps(expect, ensure_ascii=False)),
            "后端回 locked=true 的 shop 帧（fixtures/shop_locked.json）：按钮变「解锁」，面板收到并应用 1 个新快照；Escape 关掉",
        ]

    def scenario_l(self) -> list[str]:
        self.open_panel("shop")
        frame = json.loads(self.wait_js(frame_js("shop"), 5, "页面收到 shop 帧"))
        remove = frame.get("removeOptions") or []
        discard = frame.get("discardOptions") or []
        if not remove or not remove[0].get("token") or not discard or not discard[0].get("token"):
            raise Failure("shop 帧缺 removeOptions / discardOptions（token）：%r"
                          % {"removeOptions": remove, "discardOptions": discard})
        sell = self.cdp.js("document.querySelector('.shop__sell')?.textContent || ''")
        if discard[0].get("name") not in sell:
            raise Failure("服务区没渲染帧里的丢弃名称（%r）：%r" % (discard[0].get("name"), sell[:200]))
        notes = ["服务区按 shop 帧渲染丢弃项：「%s」" % discard[0]["name"]]

        # 移除走 Kivy 的 open_unit_removal 弹窗（slay_command_ui.py:661-699）：服务区只是一件
        # 「移除单位」，点开才列出兵种；每行的按钮是「移除 · N」。
        entry = self.wait_js(button_js("移除单位", exact=True), 5, "「移除单位」按钮")
        self.click(entry, "移除单位")
        names = self.wait_js("""(() => {
  const rows = [...document.querySelectorAll('[role=dialog] .shop__removalName')];
  return rows.length ? rows.map((el) => (el.textContent || '').trim()) : null;
})()""", 5, "移除兵种弹窗")
        if names[0] != remove[0]["name"]:
            raise Failure("移除弹窗第一行不是帧里第一个兵种 %r：界面 %r" % (remove[0]["name"], names))
        if self.cdp.js("document.querySelector('.shop__removalRow .shop__removeBtn')?.disabled === true"):
            raise Failure("「移除 · N」按钮是灰的：军费 %r / 移除费用 %r"
                          % (frame.get("credits"), frame.get("removePrice")))
        row = self.wait_js(element_js(".shop__removalRow .shop__removeBtn"), 5, "移除兵种的「移除 · N」")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(row, "移除兵种")
        expect = {"action": "shop_service", "token": remove[0]["token"]}
        action = self.wait_action(mark)
        if action != expect:
            raise Failure("点「移除 · N」发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_frames(frames, 1, "移除兵种后的 shop 帧被应用")
        notes.append("移除弹窗按 shop 帧列出兵种「%s」" % names[0])
        notes.append("点「%s」→ action = %s（token 取自帧，不写死）"
                     % (row.get("text"), json.dumps(expect, ensure_ascii=False)))

        button = self.wait_js(button_js("丢弃", exact=True), 5, "「丢弃」按钮")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(button, "丢弃遗物")
        expect = {"action": "shop_service", "token": discard[0]["token"]}
        action = self.wait_action(mark)
        if action != expect:
            raise Failure("点「丢弃」发出的不是 %s：收到 %s"
                          % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_frames(frames, 1, "丢弃后的 shop 帧被应用")
        notes.append("点「丢弃」→ action = %s（token 取自帧，不写死）" % json.dumps(expect, ensure_ascii=False))
        if not self.cdp.js("%s && %s.querySelector('.shop') !== null" % (DIALOG, DIALOG)):
            raise Failure("服务动作后商店面板消失了")
        self.press("Escape")
        self.wait_js("!%s" % DIALOG, 5, "Escape 后商店面板关闭")
        return notes

    def scenario_m(self) -> list[str]:
        # 星图工具条的面板入口（Route.tsx: PANEL_ENTRIES）：「设施」已在 e 里点过，这里只补商店与仓库。
        notes = []
        for label, expect, selector in (
            ("商店", {"action": "shop"}, ".shop"),
            ("仓库", {"action": "inventory"}, ".inv"),
        ):
            entry = self.wait_js(button_js(label, exact=True), 5, "星图的「%s」入口" % label)
            frames = self.frames()
            mark = self.backend.mark()
            self.click(entry, "星图「%s」入口" % label)
            action = self.wait_action(mark)
            if action != expect:
                raise Failure("「%s」入口发出的不是 %s：收到 %s"
                              % (label, json.dumps(expect, ensure_ascii=False),
                                 json.dumps(action, ensure_ascii=False)))
            self.wait_js("%s && %s.querySelector('%s') !== null" % (DIALOG, DIALOG, selector), 5,
                         "%s面板打开" % label)
            self.wait_frames(frames, 1, "打开「%s」后新快照被界面应用" % label)
            self.press("Escape")
            self.wait_js("!%s" % DIALOG, 5, "Escape 后「%s」面板关闭" % label)
            notes.append("星图点「%s」→ action = %s；[role=dialog] 里出现 %s"
                         % (label, json.dumps(expect, ensure_ascii=False), selector))
            notes.append("Escape → [role=dialog] 消失（关掉一个再点下一个）")
        return notes

    def scenario_n(self) -> list[str]:
        # 开发者房间：?panel=developer → server.py 的 PANEL_ALIASES 推 developer_shop 帧；
        # 事件列表来自 route 帧的 developerEvents，商品来自 developer_shop 帧的 rows。
        self.open_panel("developer")
        text = self.cdp.js("(document.querySelector('[role=dialog] .dev') || {}).textContent || ''")
        if "开发者房间" not in text:
            raise Failure("?panel=developer 没有渲染开发者房间：%r" % text[:120])

        route = json.loads(self.wait_js(frame_js("route"), 5, "页面收到 route 帧"))
        events = route.get("developerEvents") or []
        if not events or not isinstance(events[0].get("id"), str) or not events[0]["id"]:
            raise Failure("route 帧没有可点的 developerEvents（id）：%r" % events)
        event = events[0]
        # 开发者房间这轮改成三页（开发者商店 / 开发者事件 / 试玩，screens/developer/index.tsx），
        # 事件卡在「开发者事件」页签里，默认落在商店页 —— 先点页签再取卡。
        tab = self.wait_js(button_js("开发者事件"), 5, "「开发者事件」页签")
        self.click(tab, "开发者事件页签")
        names = self.wait_js("""(() => {
  const rows = [...document.querySelectorAll('[role=dialog] .dev__list .block-card__name')];
  return rows.length ? rows.map((el) => (el.textContent || '').trim()) : null;
})()""", 5, "开发者事件卡")
        if names[0] != event.get("title"):
            raise Failure("开发者事件卡不是帧里的第一个事件 %r：界面 %r" % (event.get("title"), names))

        button = self.wait_js(button_js("开始事件", exact=True), 5, "开发者事件的「开始事件」按钮")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(button, "开始事件")
        event_expect = {"action": "start_developer_event", "option": event["id"]}
        action = self.wait_action(mark)
        if action != event_expect:
            raise Failure("点「开始事件」发出的不是 %s：收到 %s"
                          % (json.dumps(event_expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_frames(frames, 1, "start_developer_event 后收到的帧被界面应用")
        if not self.cdp.js("document.querySelector('[role=dialog] .dev') !== null"):
            raise Failure("触发开发者事件后开发者房间消失了")

        shop = json.loads(self.wait_js(frame_js("developer_shop"), 5, "页面收到 developer_shop 帧"))
        rows = shop.get("rows") or []
        buyable = [row for row in rows
                   if row.get("eligible") is not False and isinstance(row.get("token"), str) and row["token"]]
        if not buyable:
            raise Failure("developer_shop 帧没有可购买的行（eligible + token）：%r" % rows)
        row = buyable[0]
        tab = self.wait_js(button_js("开发者商店"), 5, "「开发者商店」页签")
        self.click(tab, "开发者商店页签")
        names = self.wait_js("""(() => {
  const rows = [...document.querySelectorAll('[role=dialog] .dev__grid .block-card__name')];
  return rows.length ? rows.map((el) => (el.textContent || '').trim()) : null;
})()""", 5, "开发者商店的商品卡")
        if names[0] != row.get("name"):
            raise Failure("开发者商店第一张卡不是帧里第一件可购买商品 %r：界面 %r" % (row.get("name"), names))

        # 卡片的购买按钮可见文字是价格（免费 / N 军费），语义名是「购买：<商品名>」（开发者页的 aria-label）。
        button = self.wait_js(aria_js("购买：" + row["name"], exact=True), 5, "开发者商店的「购买」按钮")
        # Developer.tsx 的 buy() 原样发四个后端参数：token/query/group/page（request=buy）。
        query = self.cdp.js("document.querySelector('[role=dialog] .dev__search input')?.value ?? ''")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(button, "购买")
        buy_expect = {"action": "developer_buy", "request": "buy", "token": row["token"],
                      "query": query, "group": "全部", "page": shop.get("page") or 0}
        action = self.wait_action(mark)
        if action != buy_expect:
            raise Failure("点「购买」发出的不是 %s：收到 %s"
                          % (json.dumps(buy_expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_frames(frames, 1, "developer_buy 后新的 developer_shop 帧被界面应用")
        if not self.cdp.js("document.querySelector('[role=dialog] .dev') !== null"):
            raise Failure("购买后开发者房间消失了：界面没有应用新快照")
        self.press("Escape")
        self.wait_js("!%s" % DIALOG, 5, "Escape 后开发者房间关闭")
        return [
            "点「开始事件」（%s）→ action = %s（option 取自页面收到的 route 帧 developerEvents[0]）"
            % (event.get("title"), json.dumps(event_expect, ensure_ascii=False)),
            "点「购买：%s」→ action = %s（token / page 取自页面收到的 developer_shop 帧，query 是界面搜索框原值）"
            % (row.get("name"), json.dumps(buy_expect, ensure_ascii=False)),
            "两次动作后开发者房间都在；每次回执帧都被界面应用；Escape 关掉 [role=dialog]",
        ]

    def scenario_o(self) -> list[str]:
        # 语言切换：?screen=settings 是 nav.ts 的深链钩子；进设置页后点页签、点按钮，全走真点击。
        self.cdp.call("Page.navigate", url=self.url + "?screen=settings")
        self.wait_js("document.querySelector('[role=tablist]') !== null", 10, "设置页渲染")
        tabs = self.cdp.js("[...document.querySelectorAll('[role=tab]')].map((el) => (el.textContent || '').trim())")
        if "语言" not in tabs:
            raise Failure("设置页页签里没有「语言」：%r" % tabs)
        self.click(self.wait_js(button_js("语言", exact=True), 5, "「语言」页签"), "「语言」页签")
        before = self.cdp.js("({lang: document.documentElement.lang, stored: localStorage.getItem('slay.language.v1')})")
        if before.get("lang") != "zh-CN" or before.get("stored") is not None:
            raise Failure("点 English 之前不是 zh-CN / 未落盘：%r" % before)

        english = self.wait_js(button_js("English", exact=True), 5, "语言页签的「English」按钮")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(english, "English")
        en_expect = {"action": "set_language", "lang": "enUS"}
        action = self.wait_action(mark)
        if action != en_expect:
            raise Failure("点「English」发出的不是 %s：收到 %s"
                          % (json.dumps(en_expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_js("document.documentElement.lang === 'en'", 5, "html lang 变成 en")
        self.wait_js("(document.body.innerText || '').includes('Launcher display, appearance and controls')",
                     5, "设置页标题变成英文")
        tabs = self.cdp.js("[...document.querySelectorAll('[role=tab]')].map((el) => (el.textContent || '').trim())")
        if "Language" not in tabs:
            raise Failure("切到英文后页签标题不是「Language」：%r" % tabs)
        # 顶栏是 ui/NavBar 的 Kivy 导航条（NavBar.tsx 的 .navbar__menu ← t("menu.menu")），不是旧的外壳横条。
        if not self.cdp.js("(document.querySelector('.navbar__menu')?.textContent || '').trim() === 'Menu'"):
            raise Failure("切到英文后顶栏「菜单」没有变成 Menu")
        stored = self.cdp.js("localStorage.getItem('slay.language.v1')")
        if stored != "enUS":
            raise Failure("localStorage[slay.language.v1] 不是 enUS：%r" % stored)
        self.wait_frames(frames, 1, "set_language 后的 notice 帧被界面应用")

        chinese = self.wait_js(button_js("简体中文", exact=True), 5, "语言页签的「简体中文」按钮")
        frames = self.frames()
        mark = self.backend.mark()
        self.click(chinese, "简体中文")
        zh_expect = {"action": "set_language", "lang": "zhCN"}
        action = self.wait_action(mark)
        if action != zh_expect:
            raise Failure("点「简体中文」发出的不是 %s：收到 %s"
                          % (json.dumps(zh_expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        self.wait_js("document.documentElement.lang === 'zh-CN'", 5, "html lang 复原成 zh-CN")
        self.wait_js("(document.body.innerText || '').includes('启动器画面、外观与操作')",
                     5, "设置页标题复原成中文")
        tabs = self.cdp.js("[...document.querySelectorAll('[role=tab]')].map((el) => (el.textContent || '').trim())")
        if "语言" not in tabs:
            raise Failure("切回中文后页签标题不是「语言」：%r" % tabs)
        if self.cdp.js("(document.querySelector('.navbar__menu')?.textContent || '').trim() === 'Menu'"):
            raise Failure("切回中文后返回栏仍是英文")
        stored = self.cdp.js("localStorage.getItem('slay.language.v1')")
        if stored != "zhCN":
            raise Failure("localStorage[slay.language.v1] 没有复原成 zhCN：%r" % stored)
        self.wait_frames(frames, 1, "切回中文后的 notice 帧被界面应用")
        return [
            "点「语言」页签 → 点 English → action = %s；html lang=zh-CN → en，"
            "标题变「Launcher display, appearance and controls」、页签变「Language」、"
            "顶栏「菜单」变 Menu，localStorage= enUS" % json.dumps(en_expect, ensure_ascii=False),
            "点「简体中文」→ action = %s；html lang=en → zh-CN、标题/页签/返回栏复原、"
            "localStorage= zhCN（三项可逆）" % json.dumps(zh_expect, ensure_ascii=False),
        ]

    def run(self, key: str, title: str, method: str) -> bool:
        limit = min(SCENARIO_TIMEOUT, self.deadline - time.monotonic())
        if limit <= 1:
            log("[FAIL] %s %s\n       总预算 %.0fs 已耗尽" % (key, title, TOTAL_TIMEOUT))
            return False
        self.limit = time.monotonic() + limit
        self.cdp.timeout = limit               # 单次 CDP 调用也受场景预算约束
        start = time.monotonic()
        try:
            self.reset()
            notes = getattr(self, method)()
        except Exception as exc:                  # 场景失败继续跑下一个，最后统一非零退出
            self.report_failure(key, title, exc)
            return False
        log("[PASS] %s %s（%.1fs）" % (key, title, time.monotonic() - start))
        for note in notes:
            log("       " + note)
        return True

    def report_failure(self, key: str, title: str, exc: Exception) -> None:
        log("[FAIL] %s %s" % (key, title))
        log("       " + str(exc))
        shot = SHOTS / ("e2e-%s.png" % key)
        if self.cdp is not None:                 # --run 起不来时可能还没有浏览器
            self.cdp.timeout = 5                 # 截图别继承场景预算，失败时要尽快收尾
            try:
                SHOTS.mkdir(parents=True, exist_ok=True)
                data = self.cdp.call("Page.captureScreenshot", format="png")["data"]
                shot.write_bytes(base64.b64decode(data))
                log("       截图：%s" % shot)
            except Exception as error:
                log("       截图失败：%s" % error)
        if self.backend is None:
            return
        log("       后端 stderr 最后 20 行：")
        for line in self.backend.tail(20) or ["（空）"]:
            log("         " + line)


SCENARIOS = (
    ("a", "星图点第一个可选节点 → select", "scenario_a"),
    ("b", "F3 打开商店 → 点「购买」→ buy", "scenario_b"),
    ("c", "F2 打开仓库 → Escape 关闭", "scenario_c"),
    ("d", "F10 开关控制台（每次都只切换一次）", "scenario_d"),
    ("e", "星图「设施」入口 → 点「刷新」→ facility", "scenario_e"),
    ("f", "事件选择 → 点第一个可用选项 → choose", "scenario_f"),
    ("g", "简报 → 点「开始任务」→ launch（面板不立即关闭）", "scenario_g"),
    ("h", "奖励 → 点「领取」→ reward（24 位 hex option）", "scenario_h"),
    ("i", "导航菜单「保存旅程」→ 对话框 → save_slot", "scenario_i"),
    ("j", "星图「自由选关」按下按钮 → set_free_select", "scenario_j"),
    ("k", "商店「锁定」→ lock_tech", "scenario_k"),
    ("l", "商店服务区「移除单位 / 丢弃」→ shop_service", "scenario_l"),
    ("m", "星图「商店」/「仓库」入口 → shop / inventory", "scenario_m"),
    ("n", "开发者房间 → start_developer_event / developer_buy", "scenario_n"),
    ("o", "设置页切语言 → English → 切回中文（html lang / 可见文案 / localStorage 复原）", "scenario_o"),
)


def run_mode(dist: Path, exe: str, run_dir: Path) -> int:
    """真会话（L3）：dev.py --run 起 session.py（会拉起 SC2），等 ready + 一条 route 帧。"""
    if not run_dir.is_dir():
        log("存档目录不存在：%s" % run_dir)
        return 2
    log("[e2e] run=%s" % run_dir)
    # 预算只给「等 route 帧」这一段（RUN_TIMEOUT），总预算再加 30s 收尾。
    e2e = E2E(dist, exe, time.monotonic() + RUN_TIMEOUT + 30, run=run_dir)
    started = time.monotonic()
    try:
        e2e.start()                     # goto 里等 .route-node，run 模式用 RUN_TIMEOUT
        route = e2e.cdp.js("window.__e2e.last.route") or {}
        nodes = int(e2e.cdp.js("document.querySelectorAll('.route-node').length") or 0)
        if nodes < 1:
            raise Failure("星图渲染出 0 个节点（route 帧=%r）" % bool(route))
        log("[PASS] run 真会话：ready + route 帧 → 星图渲染（%.1fs）" % (time.monotonic() - started))
        log("       .route-node = %d 个；route.chart = %d 个节点；军费=%s，指挥官=%s"
            % (nodes, len(route.get("chart") or []), route.get("credits"), route.get("commander")))
        log("       route 帧来自真 session.py（window.__e2e.last.route），不是 fixture")
    except Exception as exc:
        e2e.report_failure("run", "真会话：ready + route 帧 → 星图渲染", exc)
        return 1
    finally:
        e2e.stop()
    log("E2E_OK 1/1")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="真点击端到端测试（fixtures 后端 + 无头 Chrome）")
    parser.add_argument("--dist", default="", help="前端构建目录（默认 web/frontend/dist）")
    parser.add_argument("--run", type=Path,
                        help="真会话的存档目录：起 dev.py --run（会启动 SC2）等 route 帧；不能与 --dist 同用")
    parser.add_argument("--browser", default=os.environ.get("SLAY_BROWSER") or "",
                        help="浏览器可执行文件（默认按 shot.py 的顺序探测 Chrome/Edge）")
    args = parser.parse_args()
    if args.run is not None and args.dist:
        log("--run 与 --dist 互斥：真会话固定用 web/frontend/dist 起服务")
        return 2
    dist = Path(args.dist).resolve() if args.dist else DIST
    if not (dist / "index.html").is_file():
        log("前端尚未构建：%s/index.html 不存在。先跑 pnpm --dir web/frontend build" % dist)
        return 2
    for stale in SHOTS.glob("e2e-*.png"):      # 上一轮的失败截图不该留到下一条绿
        stale.unlink()
    if args.run is not None:
        return run_mode(dist, args.browser or browser(), args.run)
    e2e = E2E(dist, args.browser or browser(), time.monotonic() + TOTAL_TIMEOUT)
    log("[e2e] dist=%s" % dist)
    passed = 0
    try:
        try:
            e2e.start()
        except Exception as exc:
            log("[FAIL] 启动失败：%s" % exc)
            if e2e.backend is not None:
                log("       后端 stderr 最后 20 行：")
                for line in e2e.backend.tail(20) or ["（空）"]:
                    log("         " + line)
            return 1
        log("[e2e] backend=http://127.0.0.1:%d/ chrome=%s" % (e2e.backend.port, e2e.exe))
        for key, title, method in SCENARIOS:
            if e2e.run(key, title, method):
                passed += 1
    finally:
        e2e.stop()
    if args.run is None:
        log("[SKIP] run 真会话（--run <存档目录>）SKIP(no run dir)")
    if passed == len(SCENARIOS):
        log("E2E_OK %d/%d" % (passed, len(SCENARIOS)))
        return 0
    log("E2E_FAILED %d/%d" % (passed, len(SCENARIOS)))
    return 1


if __name__ == "__main__":
    sys.exit(main())
