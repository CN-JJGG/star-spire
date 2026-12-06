"""收尾三条的 CDP 证据：launch 遮罩收起、英文 n=1、窄屏不破版。

链路照 web/tests/final_cdp.py：进程内 aiohttp（slay_web.server.build_app）+ fixture 帧 + 无头 Chrome。
三条都不是「后端动作」，所以只用 L1（真浏览器 + 真传输层）；遮罩收起读的是 route 帧里的
launching（session.py 的 running()），不依赖 SC2。

用法（项目根；先构建一份独立 dist，避免与并行的代理抢 dist）：
  pnpm --dir web/frontend exec vite build --outDir dist-polish
  Runtime/Python/python.exe -X utf8 web/tests/polish_cdp.py --dist web/frontend/dist-polish
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import re
import sys
import threading
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
FRONTEND = WEB / "frontend"
sys.path.insert(0, str(WEB / "backend"))
sys.path.insert(0, str(WEB / "scripts"))

from aiohttp import web                     # noqa: E402
from slay_web import fixtures, server       # noqa: E402
from slay_web.hub import Hub                # noqa: E402

import e2e                                   # noqa: E402


class Backend:
    """进程内 aiohttp：hub.last 预置快照，按 action 只记录；push 主动广播一帧。"""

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
            self.actions.append(await queue.get())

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


def shot(cdp, name: str) -> str:
    data = cdp.call("Page.captureScreenshot", format="png")["data"]
    path = e2e.SHOTS / name
    path.write_bytes(base64.b64decode(data))
    return str(path.relative_to(WEB))


def route(launching: bool) -> dict:
    frame = fixtures.load("route")
    assert frame is not None, "缺 fixtures/route.json"
    frame["launching"] = launching
    return frame


def scenario_launch(backend: Backend, cdp, notes: list[str]) -> None:
    cdp.call("Emulation.setDeviceMetricsOverride", width=1600, height=900, deviceScaleFactor=1, mobile=False)
    cdp.call("Page.navigate", url="http://127.0.0.1:%d/?screen=home" % backend.port)
    wait_js(cdp, "!!document.querySelector('.home')", 15, "主菜单")
    if cdp.js("!!document.querySelector('.launch')"):
        raise e2e.Failure("没有 launch 帧时遮罩就显示了")
    backend.push({"event": "launch", "accepted": True, "title": "亡命之徒"})
    wait_js(cdp, "(() => { const el = document.querySelector('.launch');"
                 " return !!el && el.innerText.includes('正在启动游戏'); })()", 5, "launch accepted 后的遮罩")
    notes.append("launch accepted → " + (cdp.js("document.querySelector('.launch').innerText") or "").replace("\n", " / "))
    notes.append("截图 " + shot(cdp, "polish-launch.png"))
    # accepted 之后 store 会把 launch 字段清掉；遮罩要改由 route 快照的 launching 维持。
    backend.push(route(True))
    wait_js(cdp, "window.__e2e.last.route && window.__e2e.last.route.launching === true", 5,
            "route.launching=true")
    time.sleep(0.3)
    if not cdp.js("!!document.querySelector('.launch')"):
        raise e2e.Failure("route launching=true 时遮罩提前收起（应挂到 launching 变 false）")
    backend.push(route(False))
    wait_js(cdp, "!document.querySelector('.launch')", 5, "route.launching=false 后遮罩收起")
    notes.append("route launching=true 保持、launching=false 收起")


def box_js(selector: str) -> str:
    return ("(() => { const el = document.querySelector(%s); if (!el) return null;"
            " const r = el.getBoundingClientRect();"
            " return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height}; })()"
            % json.dumps(selector))


def scenario_narrow(backend: Backend, cdp, notes: list[str]) -> None:
    for width, height in ((1100, 800), (800, 700)):
        cdp.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
                 deviceScaleFactor=1, mobile=False)
        # 旅程创建
        cdp.call("Page.navigate", url="http://127.0.0.1:%d/?screen=setup" % backend.port)
        wait_js(cdp, "!!document.querySelector('.setup')", 15, "旅程创建 %dx%d" % (width, height))
        # 立绘舞台要等 /commanders 的名册回来（setup/index.tsx 的 cards）。
        wait_js(cdp, "!!document.querySelector('.setup__stage')", 10, "立绘舞台 %dx%d" % (width, height))
        size = cdp.js("({w: innerWidth, h: innerHeight, sw: document.documentElement.scrollWidth})")
        if size["sw"] > size["w"] + 1:
            raise e2e.Failure("setup %dx%d 横向溢出：%r" % (width, height, size))
        stack = cdp.js(box_js(".setup__stack"))
        stage = cdp.js("(() => { const s = document.querySelector('.setup__stage');"
                       " return s ? getComputedStyle(s).display : 'absent'; })()")
        if width < 900:
            if stage not in ("none", "absent"):
                raise e2e.Failure("setup %dx%d：窄屏立绘没有收起（display=%s）" % (width, height, stage))
            if stack["width"] < width - 40:
                raise e2e.Failure("setup %dx%d：表单没有满宽（%.0f）" % (width, height, stack["width"]))
        else:
            if stage == "none":
                raise e2e.Failure("setup %dx%d：宽屏立绘被误收" % (width, height))
            if stack["width"] > 722:
                raise e2e.Failure("setup %dx%d：表单超过 720px 保底（%.0f）" % (width, height, stack["width"]))
        footer = cdp.js(box_js(".setup__footer"))
        if footer["bottom"] > height + 1 or footer["right"] > width + 1:
            raise e2e.Failure("setup %dx%d：页脚出界 %r" % (width, height, footer))
        notes.append("setup %dx%d：表单 %.0fpx、立绘 %s" % (width, height, stack["width"], stage))
        notes.append("截图 " + shot(cdp, "polish-setup-%dx%d.png" % (width, height)))

        # 主菜单：绝对定位，只查关键块不出界。
        cdp.call("Page.navigate", url="http://127.0.0.1:%d/?screen=home" % backend.port)
        wait_js(cdp, "!!document.querySelector('.home')", 15, "主菜单 %dx%d" % (width, height))
        frame = cdp.js(box_js(".home__frame"))
        brand = cdp.js(box_js(".home__brand"))
        for name, rect in (("前言框", frame), ("标题图", brand)):
            if rect is None:
                raise e2e.Failure("home %dx%d：%s不见了" % (width, height, name))
            if rect["left"] < -1 or rect["right"] > width + 1 or rect["top"] < -1 or rect["bottom"] > height + 1:
                raise e2e.Failure("home %dx%d：%s出界 %r" % (width, height, name, rect))
        out = cdp.js("[...document.querySelectorAll('.home__item')].filter((el) => {"
                     " const r = el.getBoundingClientRect();"
                     " return r.right > innerWidth + 1 || r.left < -1 || r.bottom > innerHeight + 1 || r.top < -1;"
                     "}).map((el) => el.innerText)")
        if out:
            raise e2e.Failure("home %dx%d：菜单项出界 %r" % (width, height, out))
        notes.append("home %dx%d：前言框 %.0f..%.0f、菜单项全在视口内"
                     % (width, height, frame["left"], frame["right"]))
        notes.append("截图 " + shot(cdp, "polish-home-%dx%d.png" % (width, height)))


def scenario_plural(backend: Backend, cdp, notes: list[str]) -> None:
    en = json.loads((FRONTEND / "src" / "i18n" / "en.json").read_text("utf-8"))
    # 「1 is empty」这类不是复数：排除以 s 结尾的系动词/代词。
    not_plural = {"is", "was", "has", "its", "this", "as"}

    def plural_words(text: str) -> list[str]:
        return [word for word in re.findall(r"(?<![\w.])1 ([a-z]+s)\b", re.sub(r"\{\d\}", "1", text))
                if word not in not_plural]

    bad = [key for key, text in en.items() if plural_words(text)]
    if bad:
        raise e2e.Failure("英文词条代入 1 仍有复数：%r" % bad)
    notes.append("en.json：%d 条词条，代入 1 后没有「1 items」这类模板" % len(en))

    frame = fixtures.load("facility-kerrigan")
    assert frame is not None, "缺 fixtures/facility-kerrigan.json"
    frame["traits"] = frame["traits"][:1]
    backend.hub.last["facility"] = frame
    cdp.call("Emulation.setDeviceMetricsOverride", width=1600, height=900, deviceScaleFactor=1, mobile=False)
    cdp.call("Page.navigate", url="http://127.0.0.1:%d/?lang=en" % backend.port)
    wait_js(cdp, "!!document.querySelector('.facility')", 15, "设施面板（英）")
    heads = cdp.js("[...document.querySelectorAll('.facility__head em')].map((e) => e.innerText).join(' | ')") or ""
    if "1 item(s)" not in heads:
        raise e2e.Failure("n=1 的设施备注不是 item(s)：%r" % heads)
    body = cdp.js("document.body.innerText") or ""
    if re.search(r"\b1 items\b", body):
        raise e2e.Failure("界面仍出现「1 items」：%r" % heads)
    notes.append("n=1 设施备注：%r" % heads)
    notes.append("截图 " + shot(cdp, "polish-en-1-item.png"))


def run(dist: Path, exe: str) -> int:
    backend = Backend(dist)
    chrome = e2e.Chrome(exe)
    cdp = chrome.cdp
    notes: list[str] = []
    passed = 0
    try:
        cdp.call("Page.addScriptToEvaluateOnNewDocument", source=e2e.HOOK)
        scenario_launch(backend, cdp, notes)
        passed += 1
        scenario_narrow(backend, cdp, notes)
        passed += 1
        scenario_plural(backend, cdp, notes)
        passed += 1
    finally:
        try:
            e2e.kill_tree(chrome.proc)
        except Exception:
            pass
        import shutil
        shutil.rmtree(chrome.profile, ignore_errors=True)

    print("[PASS] 收尾三条（%d 项）" % passed, flush=True)
    for note in notes:
        print("       " + note, flush=True)
    print("POLISH_CDP_OK", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="收尾三条的 CDP 证据")
    parser.add_argument("--dist", default=str(WEB / "frontend" / "dist"),
                        help="前端构建目录（默认 web/frontend/dist）")
    parser.add_argument("--browser", default="", help="浏览器可执行文件（默认按 shot.py 的顺序探测）")
    args = parser.parse_args()
    dist = Path(args.dist).resolve()
    if not (dist / "index.html").is_file():
        print("前端尚未构建：%s/index.html 不存在。先 pnpm exec vite build --outDir %s"
              % (dist, dist.name))
        return 2
    exe = args.browser or e2e.browser()
    print("[polish] dist=%s chrome=%s" % (dist, exe), flush=True)
    try:
        return run(dist, exe)
    except e2e.Failure as exc:
        print("[FAIL] %s" % exc, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
