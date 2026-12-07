"""全页面渲染：headless Chrome 把每个 URL 能到的页面截到 dev/shots/ours/。

后端 = dev.py --fixtures（连上 ?panel=… 就补推那块帧），浏览器复用 web/scripts/e2e.py 的
Chrome/CDP（与 e2e / 探针同一套）。页签、主菜单弹窗这类没有 URL 的状态用 DOM 的 .click()
切（等价于直接调函数），不做系统级鼠标模拟，也不启动 exe / Kivy。

产物：dev/shots/ours/<页面名>.png + manifest.json（页面名 → 文件 → 字节数 → 尺寸 → 灰度标准差）。
空白判定：灰度标准差 < 阈值（默认 4）视为空白/未渲染，逐张列出并以非零退出。

用法（web/ 下）：
  ../Runtime/Python/python.exe -X utf8 scripts/render_all.py
  ../Runtime/Python/python.exe -X utf8 scripts/render_all.py --only shop,commander --settle 3500
  ../Runtime/Python/python.exe -X utf8 scripts/render_all.py --dist ../frontend/dist-tmp
  ../Runtime/Python/python.exe -X utf8 scripts/render_all.py --dpr 1.5 --viewport 853x533 \
      --out ../dev/shots/ours-15          # 1280x800 物理像素，与 150% DPI 的 Kivy 图同基准
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e  # noqa: E402  （Chrome/CDP/Backend 都在这里，与探针共用一套）

from PIL import Image, ImageStat  # noqa: E402

VIEWPORT = (1600, 900)
DEFAULT_DPR = 1.0
DEFAULT_SETTLE_MS = 2500
DEFAULT_BLANK_STDDEV = 4.0
OUT = ROOT / "dev" / "shots" / "ours"


def click_text(text: str) -> str:
    return ("(()=>{const b=[...document.querySelectorAll('button')]"
            ".find(x=>x.textContent.includes(%s));if(!b)return false;b.click();return true;})()"
            % json.dumps(text, ensure_ascii=False))


def click_tab(tab: str) -> str:
    return ("(()=>{const b=document.querySelector('.cmdr__tabs [data-tab=%s]');"
            "if(!b)return false;b.click();return true;})()" % json.dumps(tab))


def pick_commander(index: int) -> str:
    return ("(()=>{const b=document.querySelectorAll('.cmdr__pick')[%d];"
            "if(!b)return false;b.click();return true;})()" % index)


def P(name: str, query: str, action: str | None = None, expect: str | None = None,
      scroll: str | None = None):
    """一页 = 名字 + 查询串 + 可选的 DOM 动作 + 动作后要出现的文字 + 截图前滚到哪个选择器。"""
    return (name, query, action, expect, scroll)


# 全量页面：基底屏 × 设置页每个 ?tab= × 选角屏每个页签/指挥官 × 每个 ?panel=。
PAGES = (
    # 基底屏
    P("route", "?screen=route"),
    P("home", "?screen=home"),
    P("home-credits", "?screen=home&panel=credits"),
    P("home-changelog", "?screen=home", click_text("更新日志")),
    P("home-language", "?screen=home", click_text("语言")),
    P("home-exit", "?screen=home&panel=exit"),
    P("setup", "?screen=setup"),
    # Kivy 的 30/40/50 是同一页的三个滚动位（slay_theme.py:501-515），这里照抄成三个入口。
    P("difficulty", "?screen=setup", scroll=".diffstep"),
    P("extra", "?screen=setup", scroll=".extra-step"),
    P("developer-options", "?screen=setup", scroll=".devstep"),
    P("settings-video", "?screen=settings&tab=video"),
    P("settings-audio", "?screen=settings&tab=audio"),
    P("settings-hotkeys", "?screen=settings&tab=hotkeys"),
    P("settings-console", "?screen=settings&tab=console"),
    P("settings-language", "?screen=settings&tab=language"),
    P("settings-changelog", "?screen=settings&tab=changelog"),
    P("settings-developer", "?screen=settings&tab=developer"),
    # 选角屏：默认页签 + 三个页签 + 每个指挥官
    P("commander", "?screen=commander"),
    # 选角屏按 Kivy slay_commander_ui.py:116-124 改成单滚动（全部内容连续可见），
    # 原来的 info/units/gear 三个页签已删除，所以这两张不再单独出图。
    P("commander-raynor", "?screen=commander", pick_commander(0), "游骑兵指挥官"),
    P("commander-kerrigan", "?screen=commander", pick_commander(1), "刀锋女王"),
    P("commander-artanis", "?screen=commander", pick_commander(2), "星灵大主教"),
    P("commander-mengsk", "?screen=commander", pick_commander(3), "帝国元首"),
    P("commander-stukov", "?screen=commander", pick_commander(4), "感染舰队上将"),
    P("commander-dehaka", "?screen=commander", pick_commander(5), "原始首领"),
    # 面板（?panel=，后端 fixtures 按事件名补推）
    P("shop", "?panel=shop"),
    P("inventory", "?panel=inventory"),
    P("inventory-gear", "?panel=gear"),
    P("inventory-gear-detail", "?panel=gear-detail"),
    P("facility", "?panel=facility"),
    P("facility-kerrigan", "?panel=facility-kerrigan"),
    P("facility-mengsk", "?panel=facility-mengsk"),
    P("facility-mengsk-pending", "?panel=facility-mengsk&pending=wild_joint_cabinet"),
    P("facility-dehaka", "?panel=facility-dehaka"),
    P("facility-stukov", "?panel=facility-stukov"),
    P("facility-artanis", "?panel=facility-artanis"),
    P("primal", "?panel=primal"),
    P("choices", "?panel=choices"),
    P("reward", "?panel=reward"),
    P("briefing", "?panel=briefing"),
    P("preview", "?panel=preview"),
    P("summary", "?panel=summary"),
    P("console", "?panel=console"),
    P("console-help", "?panel=console&help=1"),
    P("developer", "?panel=developer"),
    P("launch", "?panel=launch"),
)

IMAGES = ("Promise.race([Promise.all([...document.images].map(i=>i.complete?0:"
          "new Promise(r=>{i.onload=i.onerror=r;}))).then(()=>1),"
          "new Promise(r=>setTimeout(()=>r(0),4000))])")


def navigate(cdp, url: str, token: str, timeout: float = 20.0) -> None:
    """导航后按 hash token 认新文档（同一查询串连开两页时，旧文档的 readyState 会骗人）。"""
    cdp.call("Page.navigate", url=url + "#" + token)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            if cdp.js("location.hash") == "#" + token:
                if cdp.js("document.readyState") == "complete" and \
                        cdp.js("!!document.querySelector('#root')?.firstElementChild"):
                    return
        except e2e.Failure:
            pass
        time.sleep(0.1)
    raise e2e.Failure("页面 %.0fs 内没有就绪：%s" % (timeout, url))


def wait_text(cdp, needle: str, timeout: float = 12.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            if needle in (cdp.js("document.body.innerText") or ""):
                return True
        except e2e.Failure:
            pass
        time.sleep(0.12)
    return False


def capture(cdp, url: str, page: tuple, settle_ms: int, token: str) -> dict:
    name, query, action, expect, scroll = page
    started = time.monotonic()
    navigate(cdp, url, token)
    cdp.js(IMAGES)
    time.sleep(settle_ms / 1000.0)
    if action:
        if not cdp.js(action):
            raise e2e.Failure("动作目标没找到（%s）" % name)
        if expect and not wait_text(cdp, expect):
            raise e2e.Failure("动作后 %.0fs 内没出现「%s」" % (12, expect))
        cdp.js(IMAGES)
        time.sleep(0.8)
    if scroll:
        cdp.js("(()=>{const el=document.querySelector(%s);"
               "if(!el)return false;el.scrollIntoView({block:'start'});return true;})()"
               % json.dumps(scroll, ensure_ascii=False))
        time.sleep(0.3)
    data = cdp.call("Page.captureScreenshot", format="png")["data"]
    return {"png": base64.b64decode(data), "ms": int((time.monotonic() - started) * 1000)}


def newest_mtime(folder: Path) -> float:
    if not folder.is_dir():
        return 0.0
    return max((p.stat().st_mtime for p in folder.rglob("*") if p.is_file()), default=0.0)


def main() -> int:
    parser = argparse.ArgumentParser(description="全页面渲染到 dev/shots/ours/")
    parser.add_argument("--settle", type=int, default=DEFAULT_SETTLE_MS, help="页面就绪后再等多少毫秒（默认 2500）")
    parser.add_argument("--only", default="", help="只渲名字含这些关键字的页（逗号分隔）")
    parser.add_argument("--dist", default="", help="换一个前端构建目录（默认 web/frontend/dist）")
    parser.add_argument("--dpr", type=float, default=DEFAULT_DPR,
                        help="设备像素比（CDP deviceScaleFactor，默认 1）；截图 = 视口 x dpr")
    parser.add_argument("--viewport", default="%dx%d" % VIEWPORT,
                        help="CSS 视口 WxH（默认 %dx%d）" % VIEWPORT)
    parser.add_argument("--out", default="", help="输出目录（默认 dev/shots/ours）")
    parser.add_argument("--browser", default="", help="Chrome/Edge 路径（默认自动找）")
    parser.add_argument("--blank-stddev", type=float, default=DEFAULT_BLANK_STDDEV,
                        help="灰度标准差低于它算空白（默认 4.0）")
    args = parser.parse_args()

    try:
        viewport = tuple(int(v) for v in args.viewport.lower().split("x"))
        assert len(viewport) == 2 and viewport[0] > 0 and viewport[1] > 0
    except (AssertionError, ValueError):
        print("--viewport 要写成 WxH（如 853x533）：%s" % args.viewport)
        return 2
    if args.dpr <= 0:
        print("--dpr 必须大于 0：%s" % args.dpr)
        return 2
    physical = (round(viewport[0] * args.dpr), round(viewport[1] * args.dpr))

    out = Path(args.out).expanduser().resolve() if args.out else OUT
    out.mkdir(parents=True, exist_ok=True)
    dist = Path(args.dist).expanduser().resolve() if args.dist else Path(e2e.DIST)
    if not (dist / "index.html").is_file():
        print("没有前端构建产物：%s（先 pnpm -C web/frontend build）" % dist)
        return 2
    picks = [word.strip() for word in args.only.split(",") if word.strip()]
    names = {page[0] for page in PAGES}          # 全是真名字时按名字精确匹配，否则退回关键字包含
    exact = bool(picks) and all(word in names for word in picks)
    pages = [page for page in PAGES
             if not picks or (page[0] in picks if exact else any(word in page[0] for word in picks))]
    if not pages:
        print("--only 没匹配到页面：%s" % args.only)
        return 2

    exe = args.browser or e2e.browser()
    src_newest = newest_mtime(WEB / "frontend" / "src")
    dist_mtime = (dist / "index.html").stat().st_mtime
    stale = src_newest > dist_mtime

    backend = e2e.Backend(dist)
    chrome = None
    records: list[dict] = []
    started = time.monotonic()
    try:
        backend.wait_ready(60)
        base = "http://127.0.0.1:%d/" % backend.port
        chrome = e2e.Chrome(exe)
        cdp = chrome.cdp
        cdp.call("Emulation.setDeviceMetricsOverride", width=viewport[0], height=viewport[1],
                 deviceScaleFactor=args.dpr, mobile=False)
        for index, page in enumerate(pages, 1):
            name, query = page[0], page[1]
            file = out / ("%s.png" % name)
            try:
                shot = capture(cdp, base + query, page, args.settle, "r%d" % index)
                file.write_bytes(shot["png"])
                with Image.open(file) as image:
                    width, height = image.size
                    stddev = ImageStat.Stat(image.convert("L")).stddev[0]
                blank = stddev < args.blank_stddev
                record = {
                    "name": name, "query": query, "file": file.name,
                    "bytes": file.stat().st_size, "width": width, "height": height,
                    "stddev": round(stddev, 2), "blank": blank, "ms": shot["ms"],
                }
                records.append(record)
                flag = "BLANK" if blank else ("SIZE!" if (width, height) != physical else "ok")
                print("[%s] %-22s %6dKB %dx%d stddev=%.1f %5dms"
                      % (flag, name, record["bytes"] // 1024, width, height, stddev, record["ms"]))
            except Exception as exc:                  # 一页坏掉不拖垮整轮
                records.append({"name": name, "query": query, "error": str(exc)})
                print("[ERR] %-22s %s" % (name, exc))
    finally:
        if chrome is not None:
            e2e.kill_tree(chrome.proc)
        e2e.kill_tree(backend.proc)

    if not picks:                       # 不筛页时清掉上一轮留下、这轮已经没有的图
        keep = {record["name"] for record in records if "error" not in record}
        for old in out.glob("*.png"):
            if old.stem not in keep:
                old.unlink()

    total_ms = int((time.monotonic() - started) * 1000)
    blanks = [r["name"] for r in records if r.get("blank")]
    errors = [r["name"] for r in records if "error" in r]
    wrong_size = [r["name"] for r in records
                  if "width" in r and (r["width"], r["height"]) != physical]
    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "dist": str(dist),
        "dist_index_mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(dist_mtime)),
        "src_newest_mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(src_newest)),
        "stale_build": stale,
        "viewport": "%dx%d" % viewport,
        "dpr": args.dpr,
        "physical": "%dx%d" % physical,
        "settle_ms": args.settle,
        "blank_stddev": args.blank_stddev,
        "count": len(records),
        "blank": blanks,
        "errors": errors,
        "wrong_size": wrong_size,
        "total_ms": total_ms,
        "pages": records,
    }
    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")

    good = len(records) - len(blanks) - len(errors) - len(wrong_size)
    print("")
    print("[render] %d 张 → %s（空白 %d，错误 %d，尺寸不符 %d，总耗时 %.1fs，settle %dms）"
          % (len(records), out, len(blanks), len(errors), len(wrong_size), total_ms / 1000.0, args.settle))
    if stale:
        print("[render] 注意：src 比 dist 新（%s > %s），截图是旧构建；要新构建用 --dist 指过去"
              % (manifest["src_newest_mtime"], manifest["dist_index_mtime"]))
    for name in blanks:
        print("[blank] %s" % name)
    for name in errors:
        print("[error] %s" % name)
    print("[manifest] %s" % manifest_path)
    if blanks or errors or wrong_size:
        print("RENDER_BAD %d/%d" % (good, len(records)))
        return 1
    print("RENDER_OK %d/%d" % (good, len(records)))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
