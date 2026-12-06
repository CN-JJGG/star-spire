"""CDP 真事件：原始进化腔的拖回背包卸下 / DNA 链段拖放 / 显隐切换 / 逐条卸下 / 基因追加 / 基因拒绝进器官槽。

起什么：与 primal_interact_e2e.py 同一套进程内 aiohttp（fixtures 回放）+ 无头 Chrome 的 CDP。
输入走浏览器输入管线：拖放 = Input.dispatchDragEvent，右键 = Input.dispatchMouseEvent，点击 = Input.dispatchMouseEvent。
断言两件事：会话真的收到哪条 primal_edit（键就是 primal_chamber.PrimalChamber.change 读的那些：
op/unit/module/slot/index/target/expression），以及该步不该发动作时一条都没发。

用法（项目根）：
  Runtime/Python/python.exe -X utf8 web/tests/primal_genetics_e2e.py --dist web/frontend/dist-gen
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
GENE_IN_ORGAN = "请将基因放入 DNA 可塑片段。"      # slay_dehaka_ui.py:517
PANEL = "?panel=facility-dehaka"                  # server.PANELS 里的一块 fixture 面板
SLOT_MIME = "application/x-slay-primal-slot"
GENE_MIME = "application/x-slay-primal-gene"


class Backend:
    """进程内 aiohttp：hub.last 先塞一条 dehaka route，再按 action 回放 fixture（与 primal_interact_e2e 同形）。"""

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
  return { x, y, hit: !!hit && (el === hit || el.contains(hit)), text: (el.textContent || '').trim() };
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


def drag(cdp, source: str, target: str, module: str, from_slot: str = "", from_gene: int | None = None) -> None:
    """CDP 拖放输入管线：dragEnter → dragOver → drop（dataTransfer 与真拖拽同形，含私有 mime）。"""
    src, dst = point(cdp, source), point(cdp, target)
    if not dst["hit"]:
        raise e2e.Failure("落点 %s 不在可放位置（被遮挡或没渲染）：%r" % (target, dst))
    items = [{"mimeType": "text/plain", "data": module},
             {"mimeType": SLOT_MIME, "data": from_slot}]
    if from_gene is not None:
        items.append({"mimeType": GENE_MIME, "data": str(from_gene)})
    data = {"items": items, "dragOperationsMask": 16}   # DragOperation::Move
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


def click(cdp, selector: str) -> dict:
    spot = point(cdp, selector)
    if not spot["hit"]:
        raise e2e.Failure("%s 不在可点位置：%r" % (selector, spot))
    cdp.click(spot["x"], spot["y"])
    return spot


def primal_frame(cdp) -> dict:
    raw = cdp.js("window.__e2e.last.primal ? JSON.stringify(window.__e2e.last.primal) : null")
    if not raw:
        raise e2e.Failure("页面没收到 primal 帧")
    return json.loads(raw)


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
                "进化腔槽位挂载（facility-dehaka → primal 帧）")
        frame = primal_frame(cdp)
        visit = frame.get("visit")
        units = frame.get("units") or []
        unit = units[0] if units else None
        if unit is None or not unit.get("unlocked"):
            raise e2e.Failure("primal 帧第一个单位不是已解锁的：%r"
                              % (unit and unit.get("id")))
        genes = unit.get("genes") or []
        notes.append("primal 帧 visit=%r，默认单位 %s（已解锁），基因 %d 条：%s"
                     % (visit, unit["id"], len(genes),
                        ", ".join("%s/%s" % (g["module"], g["expression"]) for g in genes)))

        # 分页：一页 12 条（slay_dehaka_ui.py:168），条数不到一页就没有上下页。
        shown = cdp.js("document.querySelectorAll('.facility__genes li[data-gene]').length")
        if shown != min(len(genes), 12):
            raise e2e.Failure("基因条目渲染 %r 条，按一页 12 条应是 %d 条" % (shown, min(len(genes), 12)))
        if len(genes) <= 12 and cdp.js("document.querySelector('.facility__stage-foot .facility__caption') !== null"):
            raise e2e.Failure("不到一页却出现了分页按钮")

        # 1) 拖回背包 = 卸下（Kivy finish_drop :546-547 → move_equipped 没有落点）。
        filled = next((s for s in unit["slots"] if s.get("module")), None)
        if filled is None:
            raise e2e.Failure("当前单位没有已装槽位，卸下无处取样")
        mark = len(backend.actions)
        drag(cdp, '.facility__slots button[data-slot="%s"]' % filled["id"], ".facility__inventory",
             filled["module"], from_slot=filled["id"])
        action = wait_action(backend, mark)
        expect = {"action": "primal_edit", "visit": visit, "op": "organ",
                  "unit": unit["id"], "slot": filled["id"]}
        if action != expect:
            raise e2e.Failure("拖回背包发出的不是 %s：收到 %s"
                              % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
        notes.append("拖槽位 %s（装着 %s）→ 背包：action = %s（没有 module 键 = 卸下归还）"
                     % (filled["id"], filled["module"], json.dumps(action, ensure_ascii=False)))
        passed += 1

        # 2) DNA 链段拖放 = 排序换位（Kivy move_equipped 基因分支 :511-520）。
        if len(genes) < 2:
            notes.append("基因不足 2 条，跳过排序换位")
        else:
            mark = len(backend.actions)
            drag(cdp, '.facility__genes li[data-gene="0"]', '.facility__genes li[data-gene="1"]',
                 genes[0]["module"], from_gene=0)
            action = wait_action(backend, mark)
            expect = {"action": "primal_edit", "visit": visit, "op": "move",
                      "unit": unit["id"], "index": 0, "target": 1}
            if action != expect:
                raise e2e.Failure("链段换位发出的不是 %s：收到 %s"
                                  % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
            notes.append("拖链段 1（%s）→ 链段 2：action = %s"
                         % (genes[0]["module"], json.dumps(action, ensure_ascii=False)))
            passed += 1

        # 3) 显隐切换（Kivy change_gene_expression :672-685 → op=expression）。
        if not genes:
            notes.append("没有基因条目，跳过显隐切换")
        else:
            other = "recessive" if genes[0]["expression"] == "dominant" else "dominant"
            if other not in (unit.get("expressions") or []):
                notes.append("单位不支持 %s，跳过显隐切换" % other)
            else:
                mark = len(backend.actions)
                click(cdp, '.facility__genes li[data-gene="0"] button[data-expression="%s"]' % other)
                action = wait_action(backend, mark)
                expect = {"action": "primal_edit", "visit": visit, "op": "expression",
                          "unit": unit["id"], "index": 0, "expression": other}
                if action != expect:
                    raise e2e.Failure("切换表达发出的不是 %s：收到 %s"
                                      % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
                notes.append("点链段 1 的「%s」：action = %s" % (other, json.dumps(action, ensure_ascii=False)))
                passed += 1

        # 4) 逐条卸下（Kivy remove_gene :687-692；右键一条基因 :95-96）。
        if not genes:
            notes.append("没有基因条目，跳过逐条卸下")
        else:
            mark = len(backend.actions)
            right_click(cdp, '.facility__genes li[data-gene="0"]')
            action = wait_action(backend, mark)
            expect = {"action": "primal_edit", "visit": visit, "op": "remove",
                      "unit": unit["id"], "index": 0}
            if action != expect:
                raise e2e.Failure("右键基因发出的不是 %s：收到 %s"
                                  % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
            notes.append("右键链段 1：action = %s" % json.dumps(action, ensure_ascii=False))
            passed += 1

        # 5) 背包基因 → 添加区 = 追加（Kivy stage_module :790-795 → op=append）。
        gene_id = next((mid for mid, row in (frame.get("inventory") or {}).items()
                        if row.get("kind") == "gene" and (row.get("spare") or 0) > 0), None)
        if gene_id is None:
            notes.append("背包里没有可用的基因（spare>0），跳过追加")
        else:
            mark = len(backend.actions)
            drag(cdp, '.facility__inventory button[data-module="%s"]' % gene_id,
                 ".facility__genes li[data-gene-add]", gene_id)
            action = wait_action(backend, mark)
            expect = {"action": "primal_edit", "visit": visit, "op": "append",
                      "unit": unit["id"], "module": gene_id,
                      "expression": (unit.get("expressions") or ["dominant"])[0]}
            if action != expect:
                raise e2e.Failure("追加基因发出的不是 %s：收到 %s"
                                  % (json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
            notes.append("拖背包「%s」→ 添加区：action = %s"
                         % (gene_id, json.dumps(action, ensure_ascii=False)))
            passed += 1

        # 6) 基因拖到器官槽位：不发动作 + 报原因（Kivy :517）。
        empty = next((s for s in unit["slots"] if not s.get("module")), unit["slots"][0])
        if not genes:
            notes.append("没有基因条目，跳过「基因不能进器官槽位」")
        else:
            mark = len(backend.actions)
            drag(cdp, '.facility__genes li[data-gene="0"]',
                 '.facility__slots button[data-slot="%s"]' % empty["id"], genes[0]["module"], from_gene=0)
            expect_no_action(backend, mark)
            notice = cdp.js("document.querySelector('.facility__notice')?.textContent || ''")
            if GENE_IN_ORGAN not in notice:
                raise e2e.Failure("基因落在器官槽位没有提示：%r" % notice)
            notes.append("把链段 1 拖到器官槽位 %s：0 个 action，界面提示「%s」"
                         % (empty["id"], notice.strip()))
            passed += 1
        # 7) 器官分层（纯界面状态，不发动作；Kivy :232-234 / :694-698 / :719）。
        internal = [s["id"] for s in unit["slots"] if s.get("zone") == "internal"]
        if not internal:
            notes.append("该单位没有体内器官槽位，跳过分层")
        else:
            mark = len(backend.actions)
            click(cdp, '.facility__layer[data-layer="internal"]')
            shown = cdp.js("document.querySelectorAll('.facility__slots button[data-slot]').length")
            if shown != len(internal):
                raise e2e.Failure("筛「体内器官」后槽位是 %r 个，应是 %d 个" % (shown, len(internal)))
            click(cdp, '.facility__layer[data-layer="all"]')
            restored = cdp.js("document.querySelectorAll('.facility__slots button[data-slot]').length")
            if restored != len(unit["slots"]):
                raise e2e.Failure("切回「全部器官」后槽位是 %r 个，应是 %d 个" % (restored, len(unit["slots"])))
            expect_no_action(backend, mark)
            notes.append("分层切「体内器官」→ 槽位 %d 个（只留 internal），切回「全部器官」→ %d 个；0 个 action"
                         % (len(internal), len(unit["slots"])))
            passed += 1
    finally:
        try:
            e2e.kill_tree(chrome.proc)
        except Exception:
            pass
        import shutil
        shutil.rmtree(chrome.profile, ignore_errors=True)

    print("[PASS] 原始进化腔基因交互（%d 项）" % passed, flush=True)
    for note in notes:
        print("       " + note, flush=True)
    print("PRIMAL_E2E_OK", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="原始进化腔基因交互的 CDP 真事件证据")
    parser.add_argument("--dist", default=str(DIST), help="前端构建目录（默认 web/frontend/dist）")
    parser.add_argument("--browser", default="", help="浏览器可执行文件（默认按 shot.py 的顺序探测）")
    args = parser.parse_args()
    dist = Path(args.dist).resolve()
    if not (dist / "index.html").is_file():
        print("前端尚未构建：%s/index.html 不存在。先 pnpm exec vite build --outDir %s"
              % (dist, dist.name))
        return 2
    exe = args.browser or e2e.browser()
    print("[primal-genetics] dist=%s chrome=%s" % (dist, exe), flush=True)
    try:
        return run(dist, exe)
    except e2e.Failure as exc:
        print("[FAIL] %s" % exc, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
