"""CDP 真事件：原始进化腔 3D —— postMessage 往返、动画循环、幼体↔巨兽、DNA 链段拾取与重排。

起什么：进程内 aiohttp（slay_web.server.build_app）+ fixture 帧 + 无头 Chrome 的 CDP。
断言什么（每条都读界面，不读实现）：
  1. iframe 里的 scene.js 发回 ready/model（剪辑名与阶段表来自 GLB / asset-manifest），
     React 据此长出「动画 · 待机」按钮 —— 这就是 postMessage 往返证据（scene → 页面）。
  2. 点「动画」：页面发 op=cycle_clip → 渲染器换剪辑 → 回执 clip=Walk，按钮变「动画 · 移动」，
     且一个 primal_edit 都没发（slay_dehaka_ui.py:822-833 cycle_animation 只改 viewport.clip）。
  3. 选德哈卡：出现「阶段 · 幼体」；点击 → 回执 stage=mammoth，按钮变「阶段 · 巨兽」（:835-842）。
  4. 点基因链段名 → 3D 进 gene 模式（body.gene-mode）；在画布上点到 DNA 条 = pick_dna（:699-706）；
     把一条链段拖到另一条上 = op=move（:498-505 drag_dna_band → finish_drop → move_equipped）。
产物：dev/shots/primal-3d-{anim,stage,pick}.png
用法（项目根）：
  Runtime/Python/python.exe -X utf8 web/tests/primal_3d_e2e.py --dist web/frontend/dist-3d
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import sys
import threading
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
sys.path.insert(0, str(WEB / "backend"))
sys.path.insert(0, str(WEB / "scripts"))

from aiohttp import web                     # noqa: E402
from slay_web import fixtures, server        # noqa: E402
from slay_web.hub import Hub                 # noqa: E402
from slay_web.paths import DIST              # noqa: E402

import e2e                                   # noqa: E402  (Chrome / CDP / Failure / HOOK)

PANEL = "?panel=facility-dehaka"
SHOTS = ROOT / "dev" / "shots"
STAGE_JS = "document.querySelector('iframe.facility__stage-frame')"
DEHAKA = "AP_DH_DehakaCoop"


class Backend:
    """进程内 aiohttp：hub.last 先塞一条 dehaka route，再按 action 回放 fixture。"""

    def __init__(self, dist: Path) -> None:
        self.dist = dist
        self.hub = Hub()
        self.actions: list[dict] = []
        self.port = 0
        self._ready = threading.Event()
        threading.Thread(target=self._serve, daemon=True).start()
        if not self._ready.wait(20):
            raise e2e.Failure("进程内后端 20s 内没有起来")

    def _serve(self) -> None:
        asyncio.run(self._amain())

    async def _amain(self) -> None:
        route = fixtures.load("route") or {}
        self.hub.last["route"] = {**route, "commander": "dehaka"}
        queue: asyncio.Queue = asyncio.Queue()
        runner = web.AppRunner(server.build_app(self.hub, queue, self.dist))
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]
        self._ready.set()
        asyncio.create_task(self._respond(queue))
        await asyncio.Event().wait()

    async def _respond(self, queue: asyncio.Queue) -> None:
        while True:
            action = await queue.get()
            self.actions.append(action)
            print("ACTION " + json.dumps(action, ensure_ascii=False), flush=True)
            target = fixtures.RESPONSES.get(str(action.get("action")))
            if target == "facility":
                target = "facility-dehaka"
            frame = fixtures.load(target) if target else None
            if frame:
                await self.hub.broadcast(frame)


def wait_js(cdp, expression: str, timeout: float, what: str):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = cdp.js(expression)
        if value:
            return value
        time.sleep(0.05)
    raise e2e.Failure("等界面「%s」超时：%s" % (what, expression))


def expect_no_action(backend: Backend, mark: int, seconds: float = 1.0) -> None:
    time.sleep(seconds)
    if len(backend.actions) != mark:
        raise e2e.Failure("这一步不该发动作，却收到 %s"
                          % json.dumps(backend.actions[mark:], ensure_ascii=False))


def shot(cdp, name: str) -> Path:
    SHOTS.mkdir(parents=True, exist_ok=True)
    out = SHOTS / ("primal-3d-%s.png" % name)
    raw = cdp.call("Page.captureScreenshot", format="png").get("data")
    if not raw:
        raise e2e.Failure("截图 %s 没有拿到数据" % name)
    out.write_bytes(base64.b64decode(raw))
    return out


def button(cdp, attribute: str) -> str:
    """读一个视图按钮的 data-<attr>（动画/阶段按钮的当前状态）。"""
    return str(cdp.js("document.querySelector('button[data-%s]')?.getAttribute('data-%s') || ''"
                      % (attribute, attribute)) or "")


def label(cdp, selector: str) -> str:
    return str(cdp.js("document.querySelector(%s)?.textContent || ''" % json.dumps(selector)) or "").strip()


def focus_index(cdp) -> int | None:
    value = cdp.js("document.querySelector('.facility__gene--focus [data-gene-pick]')?.dataset.genePick ?? null")
    return None if value is None else int(value)


def stage_rect(cdp) -> dict:
    """把 3D 画布所在 iframe 滚到视口中间，返回可点的矩形（画布铺满 iframe）。"""
    found = cdp.js("(() => {"
                   "const el = %s; if (!el) return null;"
                   "el.scrollIntoView({ block: 'center', inline: 'center' });"
                   "const r = el.getBoundingClientRect();"
                   "const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
                   "return { x: r.left, y: r.top, w: r.width, h: r.height, hit: !!hit && (hit === el || el.contains(hit)) };"
                   "})()" % STAGE_JS)
    if not found:
        raise e2e.Failure("页面上找不到 3D iframe")
    if not found.get("hit"):
        raise e2e.Failure("3D iframe 被别的元素盖住：%r" % found)
    return found


def run(dist: Path, exe: str) -> int:
    backend = Backend(dist)
    url = "http://127.0.0.1:%d/" % backend.port
    chrome = e2e.Chrome(exe)
    cdp = chrome.cdp
    notes: list[str] = []
    passed = 0
    try:
        cdp.call("Page.addScriptToEvaluateOnNewDocument", source=e2e.HOOK)
        cdp.call("Page.navigate", url=url + PANEL)
        # 进化腔现在是独立全屏页（slay_dehaka_ui.py:174-270）：先点入口卡进入，再等槽位挂载。
        wait_js(cdp, "document.querySelector('[data-primal-open]') !== null", 15,
                "进化腔入口卡（facility-dehaka）")
        cdp.js("document.querySelector('[data-primal-open]').click()")
        wait_js(cdp, "document.querySelectorAll('.facility__slots button[data-slot]').length > 0", 15,
                "进化腔槽位挂载（进入全屏页 → primal_open 帧）")

        # 1) scene.js → 页面：ready + model（clips/stages 来自 GLB 与 asset-manifest）→ 按钮长出来。
        wait_js(cdp, "document.querySelector('button[data-clip]') !== null", 20,
                "3D 回报模型（ready/model postMessage）")
        clip = button(cdp, "clip")
        if clip != "Idle":
            raise e2e.Failure("模型载入后回执的剪辑不是 Idle：%r" % clip)
        notes.append("scene.html 回执 clips 后长出按钮「%s」（data-clip=%s）" % (label(cdp, "button[data-clip]"), clip))
        if cdp.js("document.querySelector('button[data-stage]') !== null"):
            raise e2e.Failure("没有 stages 的单位也出现了阶段按钮")
        passed += 1

        # 2) 动画循环：页面 → scene（cycle_clip）→ 回执 clip=Walk；不发任何 primal_edit。
        mark = len(backend.actions)
        cdp.click(*center_of(cdp, "button[data-clip]"))
        wait_js(cdp, "document.querySelector('button[data-clip]')?.getAttribute('data-clip') === 'Walk'", 5,
                "动画切到 Walk")
        if "移动" not in label(cdp, "button[data-clip]"):
            raise e2e.Failure("剪辑换到 Walk 后按钮文案没跟着变：%r" % label(cdp, "button[data-clip]"))
        expect_no_action(backend, mark)
        notes.append("点「动画」：postMessage op=cycle_clip → 回执 clip=Walk，按钮「%s」，0 个 action"
                     % label(cdp, "button[data-clip]"))
        shot(cdp, "anim")
        passed += 1

        # 3) DNA 链段：点链段名 → gene 模式；在画布上点到 DNA 条 = pick；拖到另一条 = op=move。
        cdp.js("document.querySelector('[data-gene-pick=\"0\"]').click()")
        wait_js(cdp, "%s.contentDocument.body.classList.contains('gene-mode')" % STAGE_JS, 10,
                "3D 进 gene 模式（DNA 双螺旋）")
        genes = int(cdp.js("document.querySelectorAll('.facility__gene:not(.facility__gene--core):not(.facility__gene--add)').length") or 0)
        if genes < 2:
            raise e2e.Failure("fixture 的单位只有一个基因链段，没法验证重排：%d" % genes)
        if focus_index(cdp) != 0:
            raise e2e.Failure("点链段 0 之后界面没标它：%r" % focus_index(cdp))
        notes.append("点链段名 → iframe body.gene-mode；DNA 条数 = %d 条基因 + 核心/新增" % genes)

        # 记下 scene → 页面的原始消息：pick 的条号就是 DNA 命中证据。
        cdp.js("(() => { const f = %s; window.__primal3d = [];"
               "window.addEventListener('message', (e) => { if (e.source === f.contentWindow) window.__primal3d.push(e.data); }); })()"
               % STAGE_JS)
        rect = stage_rect(cdp)
        cx = rect["x"] + rect["w"] / 2
        top = rect["y"] + rect["h"] * 0.08
        span = rect["h"] * 0.84
        hits: dict[int, float] = {}
        for step in range(41):
            y = top + span * step / 40
            cdp.js("window.__primal3d.length = 0")
            cdp.click(cx, y)
            time.sleep(0.08)
            picked = json.loads(cdp.js(
                "JSON.stringify(window.__primal3d.filter((m) => m && m.type === 'pick'))") or "[]")
            for message in picked:
                index = int(message.get("index", -1))
                if index >= 0 and index not in hits:
                    hits[index] = y
            if len(hits) >= 2:
                break
        if len(hits) < 2:
            raise e2e.Failure("画布中轴只命中 %s 条 DNA 条（%d 条基因；扫描 y %d..%d）"
                              % (sorted(hits), genes, round(top), round(top + span)))
        notes.append("画布中轴扫描：y=%s 命中 DNA 条 %s（scene 回执 {type:'pick',index}，即 Kivy pick_dna 的网页版）"
                     % ({index: round(y) for index, y in hits.items()}, sorted(hits)))
        shot(cdp, "pick")
        passed += 1

        # 3b) 拖链段 = slay_dehaka_ui.py:498-505 drag_dna_band → finish_drop → move_equipped（op=move）。
        source, target = sorted(hits)[:2]
        mark = len(backend.actions)
        cdp.js("window.__primal3d.length = 0")
        drag(cdp, cx, hits[source], cx, hits[target])
        time.sleep(0.3)
        moved = cdp.js("JSON.stringify(window.__primal3d.filter((m) => m && m.type === 'move'))")
        try:
            action = wait_action(backend, mark, 3.0)
        except e2e.Failure:
            raise e2e.Failure("拖链段 %d→%d 没有发出动作；scene 的 move 消息 %s（命中表 %s）"
                              % (source, target, moved, {k: round(v) for k, v in hits.items()}))
        if action.get("op") != "move" or action.get("index") != source or action.get("target") != target:
            raise e2e.Failure("链段拖动发出的不是 op=move index=%d target=%d：收到 %s"
                              % (source, target, json.dumps(action, ensure_ascii=False)))
        notes.append("把链段 %d 拖到链段 %d：action = %s（Kivy :498-505 → op=move）"
                     % (source, target, json.dumps(action, ensure_ascii=False)))
        passed += 1

        # 4) 幼体 ↔ 巨兽：德哈卡有 stages（asset-manifest 的 units[].stages）。
        cdp.js("(() => { const s = document.querySelector('.facility__picker select');"
               "s.value = %s; s.dispatchEvent(new Event('change', { bubbles: true })); })()" % json.dumps(DEHAKA))
        wait_js(cdp, "document.querySelector('button[data-stage]') !== null", 20, "德哈卡的阶段按钮")
        stage = button(cdp, "stage")
        if stage != "young":
            raise e2e.Failure("德哈卡载入后回执的阶段不是 young：%r" % stage)
        mark = len(backend.actions)
        cdp.click(*center_of(cdp, "button[data-stage]"))
        wait_js(cdp, "document.querySelector('button[data-stage]')?.getAttribute('data-stage') === 'mammoth'", 20,
                "切到巨兽（dehaka-mammoth.glb）")
        if "巨兽" not in label(cdp, "button[data-stage]"):
            raise e2e.Failure("阶段换到 mammoth 后按钮文案没跟着变：%r" % label(cdp, "button[data-stage]"))
        expect_no_action(backend, mark)
        notes.append("选德哈卡 → 「%s」→ 点一下：回执 stage=mammoth，按钮「%s」，0 个 action"
                     % ("阶段 · 幼体", label(cdp, "button[data-stage]")))
        shot(cdp, "stage")
        passed += 1

        # 4b) 再点一下回到幼体：cycle_stage 是环。
        cdp.click(*center_of(cdp, "button[data-stage]"))
        wait_js(cdp, "document.querySelector('button[data-stage]')?.getAttribute('data-stage') === 'young'", 20,
                "切回幼体")
        notes.append("再点一下回到「阶段 · 幼体」：cycle_stage 是环（Kivy :840 stages.index → 下一档）")
        passed += 1
    finally:
        try:
            e2e.kill_tree(chrome.proc)
        except Exception:
            pass
        import shutil
        shutil.rmtree(chrome.profile, ignore_errors=True)

    print("[PASS] 进化腔 3D（%d 项）" % passed, flush=True)
    for note in notes:
        print("       " + note, flush=True)
    print("PRIMAL_3D_E2E_OK", flush=True)
    return 0


def center_of(cdp, selector: str) -> tuple[float, float]:
    found = cdp.js("(() => { const el = document.querySelector(%s); if (!el) return null;"
                   "el.scrollIntoView({ block: 'center', inline: 'center' });"
                   "const r = el.getBoundingClientRect();"
                   "return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()" % json.dumps(selector))
    if not found:
        raise e2e.Failure("页面上找不到 %s" % selector)
    return found["x"], found["y"]


def wait_action(backend: Backend, mark: int, timeout: float = 5.0) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if len(backend.actions) > mark:
            return backend.actions[mark]
        time.sleep(0.02)
    raise e2e.Failure("等会话收到 action 超时 %.1fs（一条都没有）" % timeout)


def drag(cdp, x0: float, y0: float, x1: float, y1: float, steps: int = 6) -> None:
    """按住 → 分几步 move（超过渲染器的 7px 阈值）→ 松开。"""
    cdp.call("Input.dispatchMouseEvent", type="mousePressed", x=x0, y=y0, button="left", clickCount=1)
    for step in range(1, steps + 1):
        cdp.call("Input.dispatchMouseEvent", type="mouseMoved", x=x0 + (x1 - x0) * step / steps,
                 y=y0 + (y1 - y0) * step / steps, button="left", buttons=1)
        time.sleep(0.02)
    cdp.call("Input.dispatchMouseEvent", type="mouseReleased", x=x1, y=y1, button="left", clickCount=1)


def main() -> int:
    parser = argparse.ArgumentParser(description="原始进化腔 3D 的 CDP 真事件证据")
    parser.add_argument("--dist", default=str(DIST), help="前端构建目录（默认 web/frontend/dist）")
    parser.add_argument("--browser", default="", help="浏览器可执行文件（默认按 shot.py 的顺序探测）")
    args = parser.parse_args()
    dist = Path(args.dist).resolve()
    if not (dist / "index.html").is_file():
        print("前端尚未构建：%s/index.html 不存在。先 pnpm exec vite build --outDir %s"
              % (dist, dist.name))
        return 2
    exe = args.browser or e2e.browser()
    print("[primal-3d] dist=%s chrome=%s" % (dist, exe), flush=True)
    try:
        return run(dist, exe)
    except e2e.Failure as exc:
        print("[FAIL] %s" % exc, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
