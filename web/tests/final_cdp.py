"""CDP 证据：分解确认框与结果文案、练习模式入口、launch accepted=false 的提示（L1）。

链路照 web/tests/primal_interact_e2e.py：进程内 aiohttp（slay_web.server.build_app）+ fixture 帧
+ 无头 Chrome 真点击；会话收到的 action 就是队列里转发给 session.py 的那一条。
后端 handler 的文案由 L2 覆盖（web/tests/test_salvage_practice.py），这里只证明
「点哪个键 → 发什么 action → 收到帧后界面显示什么」。

用法（项目根；先构建一份独立 dist，避免与并行的代理抢 dist）：
  pnpm --dir web/frontend exec vite build --outDir dist-final
  Runtime/Python/python.exe -X utf8 web/tests/final_cdp.py --dist web/frontend/dist-final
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
sys.path.insert(0, str(WEB / "backend"))
sys.path.insert(0, str(WEB / "scripts"))

from aiohttp import web                     # noqa: E402
from slay_web import fixtures, server       # noqa: E402
from slay_web.hub import Hub                # noqa: E402
from slay_web.paths import DIST             # noqa: E402

import e2e                                   # noqa: E402

ACTION_TIMEOUT = 6.0
SALVAGE_TOKEN = "a1b2c3d4e5f60718293a4b5c"  # fixtures/inventory.json 里「跳虫」那一行
SALVAGE_TEXT = "分解获得：尖刺器官 ×1"
PRACTICE_TEXT = "正在启动练习：不推进旅程，胜利也不计入航线。"
LAUNCH_TEXT = "无法开始任务：游戏仍在运行、旅程尚未连接，或这条航线已经变化。请回到航线确认后重试。"


class Backend:
    """进程内 aiohttp：hub.last 预置 inventory / briefing，按 action 只记录并打印。"""

    def __init__(self, dist: Path) -> None:
        self.dist = dist
        self.hub = Hub()
        self.actions: list[dict] = []
        self.loop: asyncio.AbstractEventLoop | None = None
        self.port = 0
        self._ready = threading.Event()
        threading.Thread(target=self._serve, daemon=True).start()
        if not self._ready.wait(20):
            raise e2e.Failure("进程内后端 20s 内没有起来")

    def _serve(self) -> None:
        asyncio.run(self._amain())

    async def _amain(self) -> None:
        self.loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        runner = web.AppRunner(server.build_app(self.hub, queue, self.dist))
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]
        self._ready.set()
        while True:
            action = await queue.get()
            self.actions.append(action)
            print("ACTION " + json.dumps(action, ensure_ascii=False), flush=True)

    def push(self, frame: dict) -> None:
        assert self.loop is not None
        asyncio.run_coroutine_threadsafe(self.hub.broadcast(frame), self.loop).result(5)


def wait_js(cdp, expression: str, timeout: float, what: str):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = cdp.js(expression)
        if value:
            return value
        time.sleep(0.05)
    body = cdp.js("(document.body && document.body.innerText || '').slice(0, 300)") or ""
    raise e2e.Failure("等界面「%s」超时：%s（页面文字：%r）" % (what, expression, body))


def wait_action(backend: Backend, mark: int, timeout: float = ACTION_TIMEOUT) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if len(backend.actions) > mark:
            return backend.actions[mark]
        time.sleep(0.02)
    raise e2e.Failure("等会话收到 action 超时 %.1fs（一条都没有）" % timeout)


def expect_action(backend: Backend, mark: int, expect: dict, what: str) -> dict:
    action = wait_action(backend, mark)
    if action != expect:
        raise e2e.Failure("%s 发出的不是 %s：收到 %s"
                          % (what, json.dumps(expect, ensure_ascii=False),
                             json.dumps(action, ensure_ascii=False)))
    return action


def click_text(cdp, label: str, what: str, exact: bool = True) -> dict:
    spot = wait_js(cdp, e2e.button_js(label, exact=exact), 10, what)
    if not spot.get("hit"):
        raise e2e.Failure("「%s」不在可点位置：%r" % (what, spot))
    for kind in ("mousePressed", "mouseReleased"):
        cdp.call("Input.dispatchMouseEvent", type=kind, x=spot["x"], y=spot["y"],
                 button="left", clickCount=1)
    return spot


def dialog_text(cdp) -> str:
    # 确认框挂在仓库面板（外层 role=dialog）里面：取最后挂载的那层，就是确认框本身。
    return cdp.js("(([...document.querySelectorAll('[role=dialog]')].pop()) || {}).innerText || ''") or ""


def notices(cdp) -> str:
    return cdp.js("(document.querySelector('.app__notices') || {}).innerText || ''") or ""


def show_notice(backend: Backend, cdp, message: str) -> None:
    backend.push({"event": "notice", "message": message})
    wait_js(cdp, "((document.querySelector('.app__notices') || {}).innerText || '').includes(%s)"
            % json.dumps(message), 5, "notice 渲染：%s" % message)


def shot(cdp, name: str) -> str:
    data = cdp.call("Page.captureScreenshot", format="png")["data"]
    path = e2e.SHOTS / name
    path.write_bytes(base64.b64decode(data))
    return str(path.relative_to(WEB))


def scenario_salvage(backend: Backend, cdp, notes: list[str]) -> None:
    cdp.call("Page.navigate", url="http://127.0.0.1:%d/?panel=inventory" % backend.port)
    wait_js(cdp, "!!document.querySelector('.inv')", 15, "仓库面板")
    click_text(cdp, "分解", "卡片上的「分解」")
    wait_js(cdp, "([...document.querySelectorAll('[role=dialog]')].map((d) => d.innerText)"
                 ".join('\\n')).includes('分解1张跳虫')", 8, "分解确认框")
    text = dialog_text(cdp)
    for expected in ("分解1张跳虫", "获得1件器官", "20%概率额外获得1条基因", "保留科技升级"):
        if expected not in text:
            raise e2e.Failure("确认框缺 Kivy 文案「%s」：%r" % (expected, text))
    notes.append("分解确认框文案照 slay_command_ui.py:565：%r" % text.splitlines()[0])
    notes.append("截图 " + shot(cdp, "final-salvage-confirm.png"))

    mark = len(backend.actions)
    click_text(cdp, "确认分解1张", "确认分解")
    action = expect_action(backend, mark, {"action": "salvage", "token": SALVAGE_TOKEN},
                           "确认分解1张")
    notes.append("确认后 action = " + json.dumps(action, ensure_ascii=False))
    show_notice(backend, cdp, SALVAGE_TEXT)
    if SALVAGE_TEXT not in notices(cdp):
        raise e2e.Failure("后端的结果文案没有出现在通知区：%r" % notices(cdp))
    notes.append("结果文案渲染：" + SALVAGE_TEXT)
    notes.append("截图 " + shot(cdp, "final-salvage-result.png"))


def scenario_practice(backend: Backend, cdp, notes: list[str]) -> None:
    # 面板优先级 briefing > inventory（App.tsx:123-129）：重连前把简报塞进 hub.last，
    # 否则 ?panel=briefing 推来的帧会被已经在 last 里的仓库帧压住。
    backend.hub.last["briefing"] = fixtures.load("briefing")
    cdp.call("Page.navigate", url="http://127.0.0.1:%d/?panel=briefing" % backend.port)
    wait_js(cdp, "!!document.querySelector('.story-modal--brief')", 15, "任务简报")
    raw = cdp.js("window.__e2e.last.briefing ? JSON.stringify(window.__e2e.last.briefing) : null")
    if not raw:
        raise e2e.Failure("页面没收到 briefing 帧")
    mission = json.loads(raw)["mission"]
    mark = len(backend.actions)
    click_text(cdp, "练习模式", "简报页脚「练习模式」")
    action = expect_action(backend, mark, {"action": "practice", "mission": mission, "windowed": False},
                           "「练习模式」")
    notes.append("练习入口 action = " + json.dumps(action, ensure_ascii=False))
    show_notice(backend, cdp, PRACTICE_TEXT)
    notes.append("练习起始提示渲染：" + PRACTICE_TEXT)
    notes.append("截图 " + shot(cdp, "final-practice.png"))
    return mission


def scenario_launch_rejected(backend: Backend, cdp, mission: int, notes: list[str]) -> None:
    mark = len(backend.actions)
    click_text(cdp, "开始任务", "简报页脚「开始任务」")
    action = expect_action(backend, mark, {"action": "launch", "mission": mission, "windowed": False},
                           "「开始任务」")
    notes.append("开始任务 action = " + json.dumps(action, ensure_ascii=False))
    backend.push({"event": "launch", "accepted": False})
    show_notice(backend, cdp, LAUNCH_TEXT)
    if LAUNCH_TEXT not in notices(cdp):
        raise e2e.Failure("accepted=false 没有提示：%r" % notices(cdp))
    if not cdp.js("!!document.querySelector('.story-modal--brief')"):
        raise e2e.Failure("accepted=false 把简报关掉了：Kivy 是等 launch 回调才 dismiss（slay_mission_briefing.py:342-350）")
    notes.append("accepted=false 的提示渲染：" + LAUNCH_TEXT)
    notes.append("截图 " + shot(cdp, "final-launch-rejected.png"))


def run(dist: Path, exe: str) -> int:
    backend = Backend(dist)
    backend.hub.last["inventory"] = fixtures.load("inventory")
    chrome = e2e.Chrome(exe)
    cdp = chrome.cdp
    notes: list[str] = []
    passed = 0
    try:
        cdp.call("Page.addScriptToEvaluateOnNewDocument", source=e2e.HOOK)
        scenario_salvage(backend, cdp, notes)
        passed += 1
        mission = scenario_practice(backend, cdp, notes)
        passed += 1
        scenario_launch_rejected(backend, cdp, mission, notes)
        passed += 1
    finally:
        try:
            e2e.kill_tree(chrome.proc)
        except Exception:
            pass
        import shutil
        shutil.rmtree(chrome.profile, ignore_errors=True)

    print("[PASS] 最终三条（%d 项）" % passed, flush=True)
    for note in notes:
        print("       " + note, flush=True)
    print("FINAL_CDP_OK", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="分解 / 练习模式 / launch 被拒的 CDP 证据")
    parser.add_argument("--dist", default=str(DIST), help="前端构建目录（默认 web/frontend/dist）")
    parser.add_argument("--browser", default="", help="浏览器可执行文件（默认按 shot.py 的顺序探测）")
    args = parser.parse_args()
    dist = Path(args.dist).resolve()
    if not (dist / "index.html").is_file():
        print("前端尚未构建：%s/index.html 不存在。先 pnpm exec vite build --outDir %s"
              % (dist, dist.name))
        return 2
    exe = args.browser or e2e.browser()
    print("[final] dist=%s chrome=%s" % (dist, exe), flush=True)
    try:
        return run(dist, exe)
    except e2e.Failure as exc:
        print("[FAIL] %s" % exc, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
