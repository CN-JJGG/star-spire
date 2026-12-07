"""Wiki 接入证据：真后端（dev.py 子进程，fixture 模式）+ 无头 Chrome 真点击。

验的是 /wiki 路由本身（slay_web/server.py 的 wiki_index），不是前端页面：
  首页 /wiki 302 到 /wiki/ 并渲染出导航与统计；条目可点、抽屉有正文；
  图标与事件图真的解码成功（naturalWidth > 0）；/wiki/data/* 的 Content-Type 对；
  抽 3 个 1.3.0 新增的星图事件（旧 wiki-data.json 的 counts 里没有 events 这一组）。
证据图写到 dev/shots/wiki-home.png 与 wiki-entry.png。

用法（项目根）：
  Runtime/Python/python.exe -X utf8 web/tests/wiki_cdp.py
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
sys.path.insert(0, str(WEB / "backend"))
sys.path.insert(0, str(WEB / "scripts"))

import e2e                                       # noqa: E402  Chrome / CDP / free_port / kill_tree
from e2e import CDP, Failure                     # noqa: E402

PYTHON = ROOT / "Runtime" / "Python" / "python.exe"
SHOTS = ROOT / "dev" / "shots"
NEW_EVENTS = ("raynor_armory", "snake", "the_trial")   # 旧 wiki-data.json 只有 tech/units/... 分组，没有 events
TIMEOUT = 30.0


def log(text: str) -> None:
    print(text, flush=True)


class Backend:
    """真起 dev.py --fixtures（aiohttp 全套路由），端口 0 让系统分配，READY 从 stdout 读。"""

    def __init__(self) -> None:
        exe = str(PYTHON) if PYTHON.is_file() else sys.executable
        self.log = Path(tempfile.mkstemp(prefix="wiki-cdp-", suffix=".log")[1])
        self.proc = subprocess.Popen(
            [exe, "-X", "utf8", str(WEB / "scripts" / "dev.py"), "--fixtures", "--port", "0"],
            cwd=ROOT, stdout=self.log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT,
            creationflags=e2e.CREATE_NO_WINDOW)

    def wait_ready(self, timeout: float) -> str:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.proc.poll() is not None:
                raise Failure("后端已退出（code=%s）：%s" % (self.proc.returncode, self._tail()))
            for line in self.log.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("SLAY_WEB_READY "):
                    return "http://127.0.0.1:%d" % json.loads(line.split(" ", 1)[1])["port"]
            time.sleep(0.1)
        raise Failure("后端 %.0fs 内没打印 SLAY_WEB_READY：%s" % (timeout, self._tail()))

    def _tail(self) -> str:
        try:
            return self.log.read_text(encoding="utf-8", errors="replace")[-600:]
        except OSError:
            return ""

    def stop(self) -> None:
        e2e.kill_tree(self.proc)
        try:
            self.log.unlink()
        except OSError:
            pass


def wait_js(cdp: CDP, expression: str, timeout: float, what: str):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = cdp.js(expression)
        if value:
            return value
        time.sleep(0.1)
    raise Failure("等 %s 超时（%.0fs）" % (what, timeout))


POINT_JS = r"""(() => {
  const el = document.querySelector(%s);
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { x, y, hit: !!hit && (hit === el || el.contains(hit)) };
})()"""


def click(cdp: CDP, selector: str, what: str) -> None:
    point = cdp.js(POINT_JS % json.dumps(selector))
    if not point:
        raise Failure("页面上找不到 %s（%s）" % (selector, what))
    if not point.get("hit"):
        raise Failure("%s 的中心被别的元素挡住，点不到" % what)
    cdp.click(point["x"], point["y"])


def screenshot(cdp: CDP, name: str) -> Path:
    SHOTS.mkdir(parents=True, exist_ok=True)
    data = cdp.call("Page.captureScreenshot", format="png")["data"]
    path = SHOTS / name
    path.write_bytes(base64.b64decode(data))
    return path


def check_http_mimes(cdp: CDP) -> dict:
    """用页面自己的 fetch 看 Content-Type：静态路由挂错目录或 mime 不对会在这里露出来。"""
    return cdp.js(r"""(async () => {
      const out = {};
      for (const p of ['/wiki/index.html', '/wiki/data/wiki-data.json', '/wiki/data/wiki-bundle.js',
                       '/wiki/assets/events/snake.png', '/wiki/app.js']) {
        const r = await fetch(p);
        out[p] = [r.status, r.headers.get('content-type')];
      }
      return out;
    })()""")


def main() -> int:
    global SHOTS
    parser = argparse.ArgumentParser(description="Wiki /wiki 路由的 CDP 证据")
    parser.add_argument("--shots", type=Path, default=SHOTS)
    args = parser.parse_args()
    SHOTS = args.shots

    backend = Backend()
    chrome = None
    cdp = None
    try:
        base = backend.wait_ready(TIMEOUT)
        chrome = e2e.Chrome(e2e.browser())
        cdp = chrome.cdp
        cdp.call("Page.navigate", url=base + "/wiki")
        wait_js(cdp, "document.readyState === 'complete' && !!document.querySelector('#navList .nav-item')",
                2 * TIMEOUT, "Wiki 首页渲染（/wiki 真浏览器打开）")

        home = cdp.js(r"""(() => ({
          href: location.href,
          path: location.pathname,
          title: document.title,
          nav: [...document.querySelectorAll('#navList .nav-item')].map(b => b.dataset.route),
          brand: document.getElementById('brandMeta').textContent.trim(),
          topbar: document.getElementById('topbarMeta').textContent.trim(),
          main: document.getElementById('appMain').textContent.trim().length,
          hero: (document.querySelector('.hero h1') || {}).textContent || '',
          styled: getComputedStyle(document.querySelector('.sidebar')).width,
        }))()""")
        ok = (home["path"] == "/wiki/" and home["title"].startswith("星际尖塔")
              and len(home["nav"]) == 9 and "数据同步" in home["brand"]
              and "223" in home["topbar"] and home["main"] > 120 and home["styled"] not in ("0px", "auto"))
        log("[%s] 首页：%s nav=%d brand=%s styled=%s" %
            ("PASS" if ok else "FAIL", home["path"], len(home["nav"]), home["brand"], home["styled"]))
        if not ok:
            raise Failure("首页断言失败：%s" % json.dumps(home, ensure_ascii=False))

        mimes = check_http_mimes(cdp)
        want = {"/wiki/index.html": "text/html",        # 前端 home 菜单开的就是这个地址
                "/wiki/data/wiki-data.json": "application/json",
                "/wiki/data/wiki-bundle.js": "text/javascript",
                "/wiki/assets/events/snake.png": "image/png",
                "/wiki/app.js": "text/javascript"}
        bad = {p: mimes[p] for p, t in want.items() if mimes[p][0] != 200 or not mimes[p][1].startswith(t)}
        log("[%s] 静态资源 Content-Type：%s" % ("PASS" if not bad else "FAIL", json.dumps(mimes, ensure_ascii=False)))
        if bad:
            raise Failure("静态资源状态/类型不对：%s" % json.dumps(bad, ensure_ascii=False))

        # 图不是 200 就算过：解出来的像素尺寸才是证据（丢图时 app 自己会 onerror 移除）。
        imgs = cdp.js(r"""(async () => {
          const urls = ['/wiki/assets/icons/AP_PE_Reaffirmer.png',
                        '/wiki/assets/icons/avenger_coop.png',
                        '/wiki/assets/icons/barrier_coop.png',
                        '/wiki/assets/events/snake.png',
                        '/wiki/assets/events/ranwid_the_elder.png',
                        '/wiki/assets/events/tea_master.jpg'];
          const out = [];
          for (const u of urls) {
            out.push(await new Promise(resolve => {
              const im = new Image();
              im.onload = () => resolve([u, im.naturalWidth, im.naturalHeight]);
              im.onerror = () => resolve([u, 0, 0]);
              im.src = u;
            }));
          }
          return out;
        })()""")
        broken = [row for row in imgs if not row[1]]
        has_event_art = any(row[0].endswith(".jpg") and row[1] for row in imgs)
        log("[%s] 图标/事件图解出 %d/%d，jpg 事件图有像素=%s" %
            ("PASS" if not broken and has_event_art else "FAIL", len(imgs) - len(broken), len(imgs), has_event_art))
        if broken or not has_event_art:
            raise Failure("图片解码失败：%s" % broken)

        home_shot = screenshot(cdp, "wiki-home.png")
        log("[SHOT] %s" % home_shot)

        # 点「随机事件」：真鼠标点导航，卡片应来自 wiki-data.json 的 31 条事件。
        click(cdp, '#navList [data-route="events"]', "导航「随机事件」")
        cards = wait_js(cdp, r"""(() => {
          const ids = [...document.querySelectorAll('[data-open-event]')].map(a => a.dataset.openEvent);
          return ids.length ? ids : null;
        })()""", TIMEOUT, "事件卡片")
        log("[%s] 事件卡片 %d 张：%s…" % ("PASS" if len(cards) == 31 else "FAIL", len(cards), ", ".join(cards[:4])))
        if len(cards) != 31:
            raise Failure("事件卡片应有 31 张，实际 %d" % len(cards))

        entry_shot = None
        for event_id in NEW_EVENTS:
            if event_id not in cards:
                raise Failure("新增条目 %s 不在事件卡片里" % event_id)
            click(cdp, '[data-open-event="%s"]' % event_id, "事件卡片 %s" % event_id)
            wait_js(cdp, "document.getElementById('drawerBackdrop').classList.contains('open')",
                    TIMEOUT, "%s 的抽屉" % event_id)
            drawer = cdp.js(r"""(() => ({
              title: document.getElementById('drawerTitle').textContent.trim(),
              text: document.getElementById('drawerBody').textContent.trim().length,
              imgs: [...document.querySelectorAll('#drawerBody img')]
                      .map(i => [i.src.split('/').pop(), i.naturalWidth]),
            }))()""")
            imgs_ok = all(size for _, size in drawer["imgs"])
            good = bool(drawer["title"]) and drawer["text"] > 100 and imgs_ok
            log("[%s] 条目 %s：标题=%s 正文=%d 字 图=%s" %
                ("PASS" if good else "FAIL", event_id, drawer["title"], drawer["text"], drawer["imgs"]))
            if not good:
                raise Failure("条目 %s 内容为空或缺图：%s" %
                              (event_id, json.dumps(drawer, ensure_ascii=False)))
            if entry_shot is None:
                entry_shot = screenshot(cdp, "wiki-entry.png")
                log("[SHOT] %s" % entry_shot)
            click(cdp, "#drawerClose", "关闭抽屉")

        # favicon 是浏览器自己要的，Wiki 里没有这张图（Wiki/** 只读，不补）；不算页面资源失败。
        failed = cdp.js(r"""window.performance.getEntriesByType('resource')
            .filter(e => e.responseStatus >= 400 && !e.name.endsWith('/favicon.ico'))
            .map(e => [e.name, e.responseStatus])""")
        log("[%s] 4xx/5xx 资源：%s" % ("PASS" if not failed else "FAIL", failed or "无"))
        if failed:
            raise Failure("有资源请求失败：%s" % failed)

        log("WIKI OK（/wiki 首页 + %d 个新增条目 + 图片/MIME）" % len(NEW_EVENTS))
        return 0
    finally:
        if cdp is not None:
            cdp.close()
        if chrome is not None:
            e2e.kill_tree(chrome.proc)
            import shutil
            shutil.rmtree(chrome.profile, ignore_errors=True)
        backend.stop()


if __name__ == "__main__":
    sys.exit(main())
