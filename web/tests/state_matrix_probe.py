"""交互矩阵探针：可达状态 × 可点按钮，逐个真点，断言落点仍是合法状态。

与 nav_scan_probe.py 的分工：那边验证「一条导航路径通不通」，这里把「状态 × 控件」铺成
矩阵 —— 任何一格把界面点成空白、错误页或未捕获异常，都算这一格失败。

状态从哪来（都是现成入口，不新开协议）：
  * 基底屏  ?screen=home|setup|commander|settings|route   （ui/nav.ts:4-6）
  * 面板    ?panel=shop|inventory|facility|choices|briefing|console|developer
            （server.py:118-129 只给这一个连接补推一块 fixture 帧；console 是外壳自己读的
            参数，App.tsx:57）。面板由快照帧推导（App.tsx:38-44、140-147），优先级
            choices > briefing > shop > inventory > facility > developer，所以每个状态都
            用一个**新后端**起：Hub.last 会留上一轮点出来的 shop 帧，复用后端时
            ?panel=inventory 会被那块 shop 盖住（实测）。

每一步（不缓存按钮表，每步重新枚举）：
  1. 枚举「可点」按钮：button:not([disabled])、滚动进视口后 elementFromPoint 命中的
     —— 被 Sheet 遮罩盖住的底页按钮鼠标点不到，不算可见控件；
  2. CDP 真鼠标点它的中心（与 e2e.py 同一套 Input.dispatchMouseEvent）；
  3. 等 settle（≥300ms，DOM 签名连续两次不变就收）；
  4. 快照并断言：#root 没被清空、没落到 .error-report、没有未捕获异常 / 未处理的 Promise
     拒绝、没有崩溃类文案。role=alert 单独记：点「校验并使用」而目录不存在本来就该报错
     （实测 '目录不存在：…'），那是校验不是崩溃；--strict-alerts 时才把它算失败；
  5. 记三元组 (点击前状态, 按钮, 点击后状态)。

点开弹窗不需要特判：下一步枚举到的就是弹窗里的按钮。已点过的按 (状态, 文案, 同名序号)
记账，所以同一块面板里两个「详情」都会点到，也不会死循环。一层的按钮点完就按 Esc 关层
（Sheet.tsx 监听 Esc；叠几层就按几次），关不掉或锚点那屏没回来就整页回锚，接着点这一屏剩下
的按钮 —— 这就是「必要时能回到初始状态」。按钮把基底屏换掉时（菜单里的「主菜单」「设置」等）
也先回锚。

覆盖上限：设施面板有 204 个格子，点一个就把列表换成同一个「事件详情」子页，每格都要回锚
一次；单个状态最多回锚 --max-restores 次（默认 40，约 2 分钟）。没点到的初始按钮不吞掉，
打印成「剩 N 个初始按钮没点到」，--json 里是每个状态的 unreached 列表。要全点就调大上限。

安全：idle 轮的 generate / load_save 会真的拉起会话进程（session_proc.py:103 _cycle →
session.py → SC2）。探针在页面的 WebSocket.send 之前把这两个 action 拦下，条数记进输出的
blocked 字段 —— 拦下的是「测试不该启动游戏」，不是把失败藏起来。钩子（拦 action +
记异常）在每次换 CDP 会话/重开浏览器后都会重新注入，注入失败会记进 hooked 字段。

用法:
  ../Runtime/Python/python.exe -X utf8 tests/state_matrix_probe.py
  ../Runtime/Python/python.exe -X utf8 tests/state_matrix_probe.py --mode fixtures -v
  ../Runtime/Python/python.exe -X utf8 tests/state_matrix_probe.py --json dev/state-matrix.json
  ../Runtime/Python/python.exe -X utf8 tests/state_matrix_probe.py --strict-alerts
  ../Runtime/Python/python.exe -X utf8 tests/state_matrix_probe.py --max-restores 220
退出码：0 = 每一格都合法；1 = 有失败（打印前后 innerText 片段）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB / "scripts"))
import e2e  # noqa: E402

SCREENS = ("home", "setup", "commander", "settings", "route")
PANELS = ("shop", "inventory", "facility", "choices", "briefing", "console", "developer")
STATES = {
    "idle": [(name, "?screen=" + name) for name in SCREENS],
    "fixtures": ([(name, "?screen=" + name) for name in SCREENS]
                 + [(name, "?panel=" + name) for name in PANELS]),
}
# idle 轮拦掉的 action：它们会拉起真会话（进而可能拉起 SC2）。
BLOCKED = {"idle": ["generate", "load_save"], "fixtures": []}

# 崩溃类文案（不是界面文案，只会出现在异常路径上）。
CRASH = (r"Minified React error|Uncaught |TypeError:|ReferenceError:|"
         r"Cannot read propert|is not a function|Application error")

HOOK = r"""(() => {
  window.__matrix = { errors: [], rejections: [], blocked: [] };
  window.addEventListener('error', (e) => window.__matrix.errors.push(
    String((e && (e.message || e.error)) || 'error')));
  window.addEventListener('unhandledrejection', (e) => window.__matrix.rejections.push(
    String((e && e.reason) || 'rejection')));
  const blocked = __BLOCKED__;
  if (blocked.length) {
    const native = WebSocket.prototype.send;
    WebSocket.prototype.send = function (data) {
      try {
        const frame = JSON.parse(data);
        if (blocked.indexOf(frame && frame.action) >= 0) {
          window.__matrix.blocked.push(frame.action);
          return;
        }
      } catch (_) {}
      return native.call(this, data);
    };
  }
  // 每页从默认设置起：点「应用」改的语言/主题不带到下一个状态，矩阵才可复现。
  try { localStorage.clear(); } catch (_) {}
})();"""

# 可点按钮：可见 + 滚动进视口后命中的才算。__matrixEls 的顺序就是 DOM 顺序，快照与点击
# 用的是同一个过滤函数，所以「快照里第 i 个」=「点击时第 i 个」。
COLLECT = r"""
  const __matrixText = (el) => {
    const own = (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
    if (own) return own;
    const attr = (el.getAttribute('aria-label') || el.title || '').trim();
    if (attr) return attr;
    const img = el.querySelector('img[alt]');
    const alt = img ? (img.getAttribute('alt') || '').trim() : '';
    const cls = (el.className || '').toString().trim().split(/\s+/)[0];
    return '(' + (alt || cls || '无文本') + ')';
  };
  const __matrixEls = () => {
    const out = [];
    for (const el of document.querySelectorAll('button:not([disabled])')) {
      if (el.disabled) continue;
      if (typeof el.checkVisibility === 'function'
          && !el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
      el.scrollIntoView({ block: 'center', inline: 'center' });
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) continue;
      const x = r.left + r.width / 2, y = r.top + r.height / 2;
      if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) continue;
      const hit = document.elementFromPoint(x, y);
      if (!(hit === el || el.contains(hit))) continue;
      out.push(el);
    }
    return out;
  };
"""

SNAP = ("(() => {" + COLLECT + r"""
  const t = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const body = document.body ? (document.body.innerText || '') : '';
  const sheets = document.querySelectorAll('[role=dialog]');
  const sheet = sheets.length ? sheets[sheets.length - 1] : null;   // 叠层时取最上面那层
  const root = document.getElementById('root');
  const summary = window.__matrix || { errors: [], rejections: [], blocked: [] };
  return {
    q: location.search,
    hooked: !!window.__matrix,
    page: document.querySelector('.home') ? 'home'
      : document.querySelector('.settings') ? 'settings'
      : document.querySelector('.cmdr') ? 'commander'
      : document.querySelector('.setup') ? 'setup'
      : document.querySelector('.route') ? 'route' : 'other',
    sheet: !!sheet,
    surface: (sheet && sheet.getAttribute('aria-label'))
      || (document.querySelector('.app__console')?.offsetParent ? 'console' : 'base'),
    label: t((document.querySelector('.app__bar-label') || {}).textContent || ''),
    root: root ? root.children.length : -1,
    textLen: body.length,
    text: t(body).slice(0, 160),
    alerts: [...document.querySelectorAll('[role=alert]')].map((el) => t(el.innerText).slice(0, 120)),
    errorPage: !!document.querySelector('.error-report'),
    crash: (body.match(new RegExp(__CRASH__, 'i')) || [])[0] || null,
    errors: summary.errors.slice(0, 4),
    rejections: summary.rejections.slice(0, 4),
    blocked: summary.blocked.slice(),
    buttons: __matrixEls().map(__matrixText),
  };
})()""").replace("__CRASH__", json.dumps(CRASH))

CLICK = ("(() => {" + COLLECT + r"""
  const el = __matrixEls()[__INDEX__];
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { text: __matrixText(el), x, y, hit: !!(hit && (hit === el || el.contains(hit))) };
})()""")

# route--empty 是「等待后端快照…」，不算到达：idle 下 App.tsx:67 会在 800ms 后回主菜单，
# 所以要等真正的那一屏（.route:not(.route--empty)），否则会快照到一个 0 按钮的等待页。
APP_READY = (
    "document.readyState === 'complete' && !!document.querySelector("
    "'.home, .settings, .cmdr, .setup, .route:not(.route--empty), .error-report, [role=dialog]')"
)


def start_backend(mode: str):
    """起一格用的后端；返回 (进程, 端口)。与 nav_back_probe.py 同一条路（dev.py + --port）。"""
    port = e2e.free_port()
    proc = subprocess.Popen(
        [sys.executable, "-B", "-X", "utf8", str(WEB / "scripts" / "dev.py"),
         "--port", str(port), "--" + mode],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 30
    while time.time() < end:
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/journeys" % port, timeout=1).read(16)
            return proc, port
        except OSError:
            if proc.poll() is not None:
                raise SystemExit("后端启动即退出（--%s）" % mode)
            time.sleep(0.2)
    proc.kill()
    raise SystemExit("后端 30s 内没就绪（--%s）" % mode)


class Probe:
    """一只 Chrome + 一屏页面；负责导航、快照、真点击与「页面被点没了」的恢复。"""

    def __init__(self, port: int, mode: str, exe: str) -> None:
        self.mode = mode
        self.base = "http://127.0.0.1:%d/" % port
        self.exe = exe
        self.seq = 0
        self.hook = HOOK.replace("__BLOCKED__", json.dumps(BLOCKED[mode]))
        self.chrome = None
        self.cdp = None
        self._browser()

    def _browser(self) -> None:
        self.chrome = e2e.Chrome(self.exe)
        self.cdp = self.chrome.cdp
        self._install()

    def _install(self) -> None:
        self.cdp.call("Page.addScriptToEvaluateOnNewDocument", source=self.hook)

    def _ws_url(self):
        """优先选 URL 落在本后端上的页面：chrome._debugger_url() 只取第一个 page 目标，
        点过 Wiki 之后那可能是新开的标签页。"""
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/json/list" % self.chrome.port, timeout=2) as resp:
                targets = json.load(resp)
        except OSError:
            return None
        pages = [t for t in targets
                 if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
        for target in pages:
            if str(target.get("url", "")).startswith(self.base):
                return target["webSocketDebuggerUrl"]
        return pages[0]["webSocketDebuggerUrl"] if pages else None

    def _reconnect(self) -> bool:
        try:
            self.cdp = e2e.CDP(self._ws_url() or self.chrome._debugger_url())
            self.cdp.call("Page.enable")
            self._install()          # 换会话必须重新注入：拦 action / 记异常都靠这段钩子
            return True
        except Exception:
            return False

    def recover(self, query: str) -> dict:
        """点击把页面/浏览器弄没了（例如窗口被脚本关掉）时恢复：先重连，不行就重开浏览器。"""
        if self._reconnect():
            return self.nav(query)
        try:
            e2e.kill_tree(self.chrome.proc)
        except Exception:
            pass
        self._browser()
        return self.nav(query)

    def wait(self, expr: str, timeout: float) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.cdp.js(expr):
                    return True
            except e2e.Failure:
                pass
            time.sleep(0.05)
        return False

    def nav(self, query: str) -> dict:
        self.seq += 1                      # 同 URL 也强制真重载（同 nav_scan_probe.py 的 _n）
        sep = "&" if "?" in query else "?"
        url = "%s%s%sn=%d" % (self.base, query, sep, self.seq)
        self.cdp.call("Page.navigate", url=url)
        self.wait(APP_READY, 15)
        if not self.cdp.js("!!window.__matrix"):        # 注入没生效：补一次再进
            self._install()
            self.cdp.call("Page.navigate", url=url)
            self.wait(APP_READY, 15)
        return self.settle(minimum=0.9, timeout=3.0)

    def snap(self) -> dict:
        return self.cdp.js(SNAP) or {}

    def settle(self, minimum: float = 0.3, timeout: float = 2.5) -> dict:
        """等 DOM 稳定：至少 minimum 秒，签名连续两次不变就收；到点还没稳就用最后一帧。"""
        time.sleep(minimum)
        end = time.time() + timeout
        last, sig = None, None
        while time.time() < end:
            try:
                cur = self.snap()
            except e2e.Failure:            # 导航途中执行上下文被销毁，是正常现象
                time.sleep(0.1)
                continue
            now = (cur.get("page"), cur.get("surface"), cur.get("root"),
                   cur.get("textLen"), tuple(cur.get("buttons") or ()))
            if now == sig:
                return cur
            last, sig = cur, now
            time.sleep(0.1)
        return last if last is not None else self.snap()

    def click(self, index: int):
        return self.cdp.js(CLICK.replace("__INDEX__", str(index)))

    def close_or_reload(self, snap: dict, query: str, anchor_title: str) -> dict:
        """弹窗/子页点完、锚点那屏还有按钮没点：先按 Esc 关层（Sheet.tsx 监听 Esc），
        层关不掉或锚点没回来就整页回锚。控制台不吃 Esc（按了会开导航菜单），只整页回锚。"""
        for _ in range(3):                 # 可能叠着几层（设施 + 事件详情），逐层关
            try:
                if not self.cdp.js("!!document.querySelector('[role=dialog]')"):
                    break
                self.cdp.press("Escape", 27)
                closed = self.settle(minimum=0.3, timeout=1.5)
                if title(closed) == anchor_title:
                    return closed
            except e2e.Failure:
                break
        return self.recover(query)


def title(snap: dict) -> str:
    return "%s/%s" % (snap.get("page", "?"), snap.get("surface", "?"))


def judge(snap: dict, strict_alerts: bool) -> list[str]:
    """一格失败的理由；空列表 = 合法状态。"""
    if not snap:
        return ["快照为空（页面没有响应）"]
    issues = []
    if not snap.get("hooked"):
        issues.append("页面缺少注入钩子（异常与拦截都不可信）")
    if snap.get("root", 0) <= 0:
        issues.append("#root 被清空（整页渲染崩了）")
    if snap.get("errorPage"):
        issues.append("落到 ErrorReport 错误页")
    if snap.get("crash"):
        issues.append("崩溃文案：%s" % snap["crash"])
    if snap.get("errors"):
        issues.append("未捕获异常：%s" % snap["errors"][0][:160])
    if snap.get("rejections"):
        issues.append("未处理的 Promise 拒绝：%s" % snap["rejections"][0][:160])
    if strict_alerts and snap.get("alerts"):
        issues.append("role=alert：%s" % snap["alerts"][0][:160])
    if snap.get("textLen", 0) <= 0:
        issues.append("页面没有文本")
    return issues


def pending_buttons(buttons, clicked: dict, state: str) -> list[str]:
    """这一串按钮里还没点过的；同名按钮按出现序号区分。"""
    seen: dict[tuple[str, str], int] = {}
    out = []
    for text in buttons or []:
        key = (state, text)
        occurrence = seen.get(key, 0)
        seen[key] = occurrence + 1
        if clicked.get(key, 0) <= occurrence:
            out.append(text)
    return out


def next_target(snap: dict, clicked: dict, state: str):
    """下一个没点过的 (下标, 记账键)。"""
    seen: dict[tuple[str, str], int] = {}
    for index, text in enumerate(snap.get("buttons") or []):
        key = (state, text)
        occurrence = seen.get(key, 0)
        seen[key] = occurrence + 1
        if clicked.get(key, 0) <= occurrence:
            return index, key
    return None


def run_state(probe: Probe, mode: str, name: str, query: str, args, deadline: float) -> dict:
    try:
        snap = probe.nav(query)
    except e2e.Failure as exc:
        return {"state": name, "query": query, "landed": "unreachable", "error": str(exc),
                "initial": {"buttons": [], "hooked": False}, "steps": []}
    row = {"state": name, "query": query, "landed": title(snap),
           "initial": {"page": snap.get("page"), "surface": snap.get("surface"),
                       "hooked": bool(snap.get("hooked")),
                       "root": snap.get("root"), "textLen": snap.get("textLen"),
                       "buttons": snap.get("buttons") or [],
                       "text": snap.get("text", "")},
           "steps": []}
    clicked: dict[tuple[str, str], int] = {}
    skipped = {"missing": 0, "occluded": 0, "error": 0}   # 枚举到、点的时候没了/点不到
    anchor = snap.get("page")          # 这一屏的基底屏；点离了它就先回来（见下面的回锚）
    anchor_title = title(snap)
    restores = 0
    while len(row["steps"]) < args.max_clicks and time.time() < deadline:
        state = title(snap)
        target = next_target(snap, clicked, state)
        if target is None:
            # 这一层点完了：锚点那屏还有没点的按钮（被弹窗/子页挡住了），就关层或回锚接着点，
            # 直到锚点自己的按钮都点过、或到了回锚上限（设施面板 204 个格子会一直换出新子页）。
            if restores >= args.max_restores or not pending_buttons(
                    row["initial"].get("buttons"), clicked, anchor_title):
                break
            restores += 1
            snap = probe.close_or_reload(snap, query, anchor_title)
            continue
        index, key = target
        try:
            info = probe.click(index)
        except e2e.Failure:
            clicked[key] = clicked.get(key, 0) + 1
            skipped["error"] += 1
            snap = probe.recover(query)
            continue
        if not info:
            clicked[key] = clicked.get(key, 0) + 1     # 枚举到、点的时候已经没了
            skipped["missing"] += 1
            continue
        if not info.get("hit"):
            clicked[key] = clicked.get(key, 0) + 1     # 点不到（刚被遮住/移走）
            skipped["occluded"] += 1
            continue
        before = snap
        probe.cdp.click(info["x"], info["y"])
        after = probe.settle()
        clicked[key] = clicked.get(key, 0) + 1
        issues = judge(after, args.strict_alerts)
        step = {"state": state, "button": info.get("text") or "(无文本)",
                "result": title(after), "ok": not issues, "problems": issues,
                "alerts": after.get("alerts") or [],
                "before": before.get("text", ""), "after": after.get("text", ""),
                "blocked": after.get("blocked") or []}
        row["steps"].append(step)
        after_texts = set(after.get("buttons") or [])
        vanished = {text for text in (before.get("buttons") or [])
                    if text != step["button"]} - after_texts
        appeared = after_texts - set(before.get("buttons") or [])
        if issues or after.get("page") != anchor:
            # 崩了、或按钮把基底屏换掉了（菜单里的「主菜单」「设置」等）：回这一屏，
            # 否则后面的枚举已经不是「这个状态的按钮」了。
            try:
                snap = probe.recover(query)
            except e2e.Failure:
                break
        elif (after.get("page") == before.get("page")
              and after.get("surface") == before.get("surface")
              and vanished and not appeared):
            # 同一屏里别的按钮被藏起来、又没有新控件顶上（设置页「音量」页签会把安装目录整块
            # 换掉）：回锚，否则没点的控件永远错过。换了表面（弹窗）、或换出了新控件（模式切换
            # 换出另一组按钮）都不回锚 —— 那些新控件要接着点。
            try:
                snap = probe.recover(query)
            except e2e.Failure:
                break
        else:
            snap = after
    row["skipped"] = skipped
    row["restores"] = restores
    row["unreached"] = pending_buttons(row["initial"].get("buttons"), clicked, anchor_title)
    row["final"] = {"page": snap.get("page"), "surface": snap.get("surface"),
                    "buttons": len(snap.get("buttons") or [])}
    return row


def short(text: str, limit: int = 34) -> str:
    text = (text or "").replace("\n", " ")
    return text if len(text) <= limit else text[:limit] + "…"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="交互矩阵探针：可达状态 × 可点按钮")
    parser.add_argument("--mode", choices=("both", "idle", "fixtures"), default="both")
    parser.add_argument("--json", type=Path, help="把三元组矩阵写到这个文件")
    parser.add_argument("--strict-alerts", action="store_true", help="role=alert 也算失败")
    parser.add_argument("--max-clicks", type=int, default=120, help="单个状态最多点几下")
    parser.add_argument("--max-restores", type=int, default=40,
                        help="单个状态最多回锚几次（Esc/整页重载）")
    parser.add_argument("--budget", type=float, default=1800.0, help="整轮墙钟预算（秒）")
    parser.add_argument("-v", "--verbose", action="store_true", help="打印每个三元组")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    modes = ("idle", "fixtures") if args.mode == "both" else (args.mode,)
    exe = e2e.browser()
    deadline = time.time() + args.budget
    report = {"generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "modes": {},
              "ok": 0, "all": 0, "alerts": 0, "failed": []}
    for mode in modes:
        probe = None
        rows: list[dict] = []
        try:
            for name, query in STATES[mode]:
                if time.time() > deadline:
                    print("[%s] 预算用完，后面 %d 个状态没跑" %
                          (mode, len(STATES[mode]) - len(rows)))
                    break
                backend, port = start_backend(mode)      # 每格一个新后端：面板帧不串味
                try:
                    if probe is None:
                        probe = Probe(port, mode, exe)
                    else:
                        probe.base = "http://127.0.0.1:%d/" % port
                    row = run_state(probe, mode, name, query, args, deadline)
                finally:
                    backend.kill()
                rows.append(row)
                clicks = len(row["steps"])
                bad = sum(1 for step in row["steps"] if not step["ok"])
                initial = row["initial"]
                print("[%s] %-9s 落地 %-14s 可点 %3d 点 %3d 失败 %d%s%s" %
                      (mode, name, row["landed"], len(initial.get("buttons") or []), clicks, bad,
                       "" if not any(row.get("skipped", {}).values()) else " 跳过 %s" % row["skipped"],
                       "" if not row.get("unreached") else
                       "  剩 %d 个初始按钮没点到（被弹窗/子页换掉了，到上限）"
                       % len(row["unreached"])))
                if not initial.get("hooked"):
                    print("    ! 注入钩子没生效（这一格的异常/拦截不可信）")
                for step in row["steps"]:
                    report["all"] += 1
                    report["ok"] += 1 if step["ok"] else 0
                    report["alerts"] += len(step["alerts"])
                    if not step["ok"]:
                        report["failed"].append({"mode": mode, **step})
                    if args.verbose:
                        print("    %s 「%s」→ %s%s" %
                              ("✓" if step["ok"] else "✗", short(step["button"]),
                               step["result"], "" if step["ok"] else "  " + "；".join(step["problems"])))
        finally:
            if probe is not None:
                try:
                    e2e.kill_tree(probe.chrome.proc)
                except Exception:
                    pass
        blocked = sorted({item for row in rows for step in row["steps"] for item in step["blocked"]})
        report["modes"][mode] = {"blocked": blocked, "states": rows}
        if blocked:
            print("[%s] 拦下的 action：%s（会拉起真会话/游戏，测试不点）" % (mode, "、".join(blocked)))

    total, ok = report["all"], report["ok"]
    if report["failed"]:
        print("")
        print("STATE_MATRIX_FAIL %d/%d" % (ok, total))
        print("失败清单（%d）：" % len(report["failed"]))
        for index, step in enumerate(report["failed"], 1):
            print("  %d. %s · %s · 「%s」" %
                  (index, step["mode"], step["state"], short(step["button"], 60)))
            for problem in step["problems"]:
                print("     问题：%s" % problem)
            print("     点击前：%s" % short(step["before"], 120))
            print("     点击后：%s" % short(step["after"], 120))
    else:
        print("")
        print("STATE_MATRIX_OK %d/%d" % (ok, total))
    if report["alerts"] and not args.strict_alerts:
        print("（另有 %d 条 role=alert 校验提示，未计失败；--strict-alerts 可改为失败）"
              % report["alerts"])
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print("矩阵已写出：%s" % args.json)
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
