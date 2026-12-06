"""CDP 真事件：原始进化腔的拖拽 / 不兼容拒绝 / 右键清槽 / 顶栏「原始进化腔」入口（L1）。

起什么：进程内 aiohttp（slay_web.server.build_app）+ fixture 帧 + 无头 Chrome 的 CDP。
为什么不用 web/scripts/e2e.py 的 Backend：本场景要一条 commander=dehaka 的 route 帧，而
fixtures/route.json 是 raynor；这里在进程内把 hub.last["route"] 的 commander 换成 dehaka
（只改界面门槛读的那一个字段），其余帧一律来自 frontend/src/fixtures/*.json。
输入走浏览器输入管线：拖放 = Input.dispatchDragEvent，右键 = Input.dispatchMouseEvent。
断言两件事：会话真的收到哪条 action（queue 里拿到的就是转发给 session 的内容）、界面有没有提示。

用法（项目根）：
  Runtime/Python/python.exe -X utf8 web/tests/primal_interact_e2e.py --dist web/frontend/dist-primal
"""
from __future__ import annotations

import argparse
import asyncio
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

ACTION_TIMEOUT = 4.0
INCOMPATIBLE = "此模块不兼容该位置。"
PRIMAL_HINT = "原始进化腔 · 原始器官与基因改造"
PANEL = "?panel=facility-dehaka"             # server.PANELS 里的一块 fixture 面板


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
                target = "facility-dehaka"      # 本场景的旅程指挥官是德哈卡
            frame = fixtures.load(target) if target else None
            if frame:
                await self.hub.broadcast(frame)


POINT_JS = """((sel) => {
  const el = document.querySelector(sel);
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { x, y, hit: !!hit && (hit === el || el.contains(hit)), text: (el.textContent || '').trim() };
})"""


def point(cdp, selector: str) -> dict:
    found = cdp.js(POINT_JS + "(%s)" % json.dumps(selector))
    if not found:
        raise e2e.Failure("页面上找不到 %s" % selector)
    return found


def wait_js(cdp, expression: str, timeout: float, what: str):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = cdp.js(expression)
        if value:
            return value
        time.sleep(0.05)
    raise e2e.Failure("等界面「%s」超时：%s" % (what, expression))


def wait_action(backend: Backend, mark: int, timeout: float = ACTION_TIMEOUT) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if len(backend.actions) > mark:
            return backend.actions[mark]
        time.sleep(0.02)
    raise e2e.Failure("等会话收到 action 超时 %.1fs（一条都没有）" % timeout)


def expect_no_action(backend: Backend, mark: int, seconds: float = 1.2) -> None:
    time.sleep(seconds)
    if len(backend.actions) != mark:
        raise e2e.Failure("这一步不该发动作，却收到 %s"
                          % json.dumps(backend.actions[mark], ensure_ascii=False))


def drag(cdp, source: str, target: str, module: str, from_slot: str = "") -> None:
    """CDP 拖放输入管线：dragEnter → dragOver → drop，dataTransfer 与真拖拽同形。"""
    src, dst = point(cdp, source), point(cdp, target)
    if not dst["hit"]:
        raise e2e.Failure("落点 %s 不在可放位置（被遮挡或没渲染）：%r" % (target, dst))
    data = {
        "items": [
            {"mimeType": "text/plain", "data": module},
            {"mimeType": "application/x-slay-primal-slot", "data": from_slot},
        ],
        "dragOperationsMask": 16,           # DragOperation::Move：与 dragstart 的 effectAllowed 一致
    }
    for kind, spot in (("dragEnter", src), ("dragEnter", dst), ("dragOver", dst)):
        cdp.call("Input.dispatchDragEvent", type=kind, x=spot["x"], y=spot["y"], data=data)
    cdp.call("Input.dispatchDragEvent", type="drop", x=dst["x"], y=dst["y"], data=data)


def right_click(cdp, selector: str) -> dict:
    spot = point(cdp, selector)
    if not spot["hit"]:
        raise e2e.Failure("%s 不在可点位置：%r" % (selector, spot))
    for kind in ("mousePressed", "mouseReleased"):
        cdp.call("Input.dispatchMouseEvent", type=kind, x=spot["x"], y=spot["y"],
                 button="right", clickCount=1)
    return spot


def primal_frame(cdp) -> dict:
    raw = cdp.js("window.__e2e.last.primal ? JSON.stringify(window.__e2e.last.primal) : null")
    if not raw:
        raise e2e.Failure("页面没收到 primal 帧")
    return json.loads(raw)


def choose(frame: dict):
    """挑一组样例：背包里还剩一件的模块 + 一个兼容槽位 + 一个不兼容槽位（同一模块）。"""
    inventory = frame.get("inventory") or {}
    for unit in frame.get("units") or []:
        if not unit.get("unlocked"):
            continue
        slots = unit.get("slots") or []
        for slot in slots:
            for mid in slot.get("choices") or []:
                spare = (inventory.get(mid) or {}).get("spare", 0)
                if spare <= 0 or slot.get("module") == mid:
                    continue
                blocked = next((s for s in slots if mid not in (s.get("choices") or [])), None)
                return unit, slot, mid, blocked
    raise e2e.Failure("primal 帧里找不到「背包有货 + 有兼容槽位」的模块：%r" % sorted(inventory))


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
        wait_js(cdp, "document.querySelectorAll('.facility__slots button[data-slot]').length > 0", 15,
                "进化腔槽位挂载（facility-dehaka → primal_edit 帧）")
        frame = primal_frame(cdp)
        unit, slot, module_id, blocked = choose(frame)
        visit = frame.get("visit")
        notes.append("primal 帧 visit=%r，单位 %s（%d 个槽位），库存 %d 件；样例模块 %s"
                     % (visit, unit["id"], len(unit["slots"]), len(frame.get("inventory") or {}), module_id))

        # 1) 背包 → 兼容槽位：真拖放，断言发出的 JSON。
        mark = len(backend.actions)
        drag(cdp, '.facility__inventory button[data-module="%s"]' % module_id,
             '.facility__slots button[data-slot="%s"]' % slot["id"], module_id)
        action = wait_action(backend, mark)
        expect = {"action": "primal_edit", "visit": visit, "op": "organ",
                  "unit": unit["id"], "module": module_id, "slot": slot["id"]}
        if action != expect:
            raise e2e.Failure("拖到兼容槽位发出的不是 %s：收到 %s"
                              % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        notes.append("拖「%s」→ 槽位 %s：action = %s"
                     % (module_id, slot["id"], json.dumps(action, ensure_ascii=False)))
        passed += 1

        # 1b) 已装模块 → 另一个兼容槽位 = Kivy move_equipped 的换槽（:506-539）：op=swap。
        swap = None
        for source in unit["slots"]:
            if not source.get("module"):
                continue
            target = next((t for t in unit["slots"] if t["id"] != source["id"]
                           and source["module"] in (t.get("choices") or [])), None)
            if target is not None:
                swap = (source, target)
                break
        if swap is None:
            notes.append("没有「已装模块还能装进第二个槽位」的样本，跳过换槽")
        else:
            source, target = swap
            mark = len(backend.actions)
            drag(cdp, '.facility__slots button[data-slot="%s"]' % source["id"],
                 '.facility__slots button[data-slot="%s"]' % target["id"],
                 source["module"], source["id"])
            action = wait_action(backend, mark)
            expect = {"action": "primal_edit", "visit": visit, "op": "swap", "unit": unit["id"],
                      "slot": source["id"], "module": source["module"], "targetSlot": target["id"]}
            if action != expect:
                raise e2e.Failure("换槽发出的不是 %s：收到 %s"
                                  % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
            notes.append("拖槽位 %s（装着 %s）→ 槽位 %s：action = %s"
                         % (source["id"], source["module"], target["id"], json.dumps(action, ensure_ascii=False)))
            passed += 1

        # 2) 背包 → 不兼容槽位：不发动作 + 界面给原因（Kivy :556-558）。
        if blocked is None:
            notes.append("没有不兼容槽位样例，跳过第 2 步")
        else:
            mark = len(backend.actions)
            drag(cdp, '.facility__inventory button[data-module="%s"]' % module_id,
                 '.facility__slots button[data-slot="%s"]' % blocked["id"], module_id)
            expect_no_action(backend, mark)
            notice = cdp.js("document.querySelector('.facility__notice')?.textContent || ''")
            if INCOMPATIBLE not in notice:
                raise e2e.Failure("不兼容落点没有提示：%r" % notice)
            if cdp.js("document.querySelector('.facility__slot--blocked') !== null"):
                raise e2e.Failure("拖动结束后还留着 --blocked 高亮")
            notes.append("拖「%s」→ 不兼容槽位 %s：0 个 action，界面提示「%s」"
                         % (module_id, blocked["id"], notice.strip()))
            passed += 1

        # 3) 右键已装槽位 = clear_slot（:93-94, :807-812）：op=organ 不带 module。
        filled = next((s for s in unit["slots"] if s.get("module")), None)
        if filled is None:
            notes.append("当前单位没有已装槽位，跳过第 3 步")
        else:
            mark = len(backend.actions)
            right_click(cdp, '.facility__slots button[data-slot="%s"]' % filled["id"])
            action = wait_action(backend, mark)
            expect = {"action": "primal_edit", "visit": visit, "op": "organ",
                      "unit": unit["id"], "slot": filled["id"]}
            if action != expect:
                raise e2e.Failure("右键清槽发出的不是 %s：收到 %s"
                                  % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
            notes.append("右键槽位 %s（装着 %s）：action = %s（没有 module 键 = 卸下归还）"
                         % (filled["id"], filled["module"], json.dumps(action, ensure_ascii=False)))
            passed += 1

        # 4) 顶栏「原始进化腔」入口：dehaka route 帧 → 按钮 → facility 帧 → 进化腔挂载。
        cdp.call("Page.navigate", url=url)
        wait_js(cdp, "document.querySelector('.route__entry--primal') !== null", 15,
                "德哈卡旅程的顶栏入口")
        title = cdp.js("document.querySelector('.route__entry--primal').title")
        if title != PRIMAL_HINT:
            raise e2e.Failure("顶栏入口的 tooltip 不是 Kivy 的「%s」：%r" % (PRIMAL_HINT, title))
        disabled = cdp.js("document.querySelector('.route__entry--primal').disabled")
        if disabled:
            raise e2e.Failure("state_ready 的旅程里顶栏入口是禁用的")
        entry = point(cdp, ".route__entry--primal")
        mark = len(backend.actions)
        cdp.click(entry["x"], entry["y"])
        action = wait_action(backend, mark)
        if action != {"action": "facility"}:
            raise e2e.Failure("顶栏入口发出的不是 {\"action\":\"facility\"}：收到 %s"
                              % json.dumps(action, ensure_ascii=False))
        wait_js(cdp, "document.querySelectorAll('.facility__slots button[data-slot]').length > 0", 10,
                "设施面板里挂上进化腔")
        second = wait_action(backend, mark + 1)
        if second != {"action": "primal_open"}:
            raise e2e.Failure("进化腔面板挂上后发的不是 primal_open：收到 %s"
                              % json.dumps(second, ensure_ascii=False))
        notes.append("德哈卡顶栏点「原始进化腔」→ action = %s → 进化腔面板再发 %s；槽位真渲染出来"
                     % (json.dumps(action, ensure_ascii=False), json.dumps(second, ensure_ascii=False)))
        passed += 1

        # 4b) 反证：把 hub 里那条 route 帧换回真 fixture 的 raynor，入口不该出现。
        backend.hub.last["route"]["commander"] = "raynor"
        cdp.call("Page.navigate", url=url)
        wait_js(cdp, "document.querySelector('.route-node') !== null", 10, "raynor 的星图")
        if cdp.js("document.querySelector('.route__entry--primal') !== null"):
            raise e2e.Failure("raynor 旅程也出现了「原始进化腔」入口")
        notes.append("同一条 route 帧改成 commander=raynor 后重连：顶栏没有「原始进化腔」入口（德哈卡专属）")
    finally:
        try:
            e2e.kill_tree(chrome.proc)
        except Exception:
            pass
        import shutil
        shutil.rmtree(chrome.profile, ignore_errors=True)

    print("[PASS] 原始进化腔交互（%d 项）" % passed, flush=True)
    for note in notes:
        print("       " + note, flush=True)
    print("PRIMAL_E2E_OK", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="原始进化腔交互的 CDP 真事件证据")
    parser.add_argument("--dist", default=str(DIST), help="前端构建目录（默认 web/frontend/dist）")
    parser.add_argument("--browser", default="", help="浏览器可执行文件（默认按 shot.py 的顺序探测）")
    args = parser.parse_args()
    dist = Path(args.dist).resolve()
    if not (dist / "index.html").is_file():
        print("前端尚未构建：%s/index.html 不存在。先 pnpm exec vite build --outDir %s"
              % (dist, dist.name))
        return 2
    exe = args.browser or e2e.browser()
    print("[primal] dist=%s chrome=%s" % (dist, exe), flush=True)
    try:
        return run(dist, exe)
    except e2e.Failure as exc:
        print("[FAIL] %s" % exc, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
