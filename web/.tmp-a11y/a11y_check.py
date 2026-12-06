"""一次性 a11y 验收：四条 CDP 断言 + 两张截图（不进 src/，不属于构建产物）。

用法（项目自带运行时，它带 websockets）：
  Runtime/Python/python.exe -X utf8 web/.tmp-a11y/a11y_check.py
前置：pnpm --dir web/frontend exec vite build --outDir dist-a11y
"""
from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent
sys.path.insert(0, str(WEB / "scripts"))

import e2e  # noqa: E402  复用 e2e.py 的后端/浏览器/CDP 小工具（不改它）

DIST = WEB / "frontend" / "dist-a11y"

# 与 App.tsx 的 FOCUSABLE 同一条选择器：焦点陷阱按它算，测试也按它算。
ITEM_JS = """(() => {
  const F = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  const body = document.querySelector('.sheet__body');
  const list = body ? [...body.querySelectorAll(F)] : [];
  return {
    count: list.length,
    first: list.length > 0 && list[0] === document.activeElement,
    items: list.map((el) => (el.textContent || el.placeholder || el.tagName).trim().slice(0, 18)),
  };
})()"""

NOW_JS = """(() => {
  const a = document.activeElement;
  const body = document.querySelector('.sheet__body');
  return {
    inside: !!body && body.contains(a),
    tag: a ? a.tagName : null,
    text: a ? ((a.textContent || a.placeholder || '')).trim().slice(0, 18) : null,
  };
})()"""

TABS_JS = """(() => {
  const scope = document.querySelector('[role=dialog]') || document;
  const list = [...scope.querySelectorAll('[role=tab]')];
  return list.map((el) => ({
    label: (el.textContent || '').trim().slice(0, 12),
    selected: el.getAttribute('aria-selected'),
    hasSelected: el.hasAttribute('aria-selected'),
    tabindex: el.getAttribute('tabindex'),
    controls: el.getAttribute('aria-controls'),
  }));
})()"""

FIRST_TAB_JS = """(() => {
  const el = document.querySelector('[role=dialog] [role=tab]');
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { x, y, hit: !!hit && hit.closest('[role=tab]') === el };
})()"""

ACTIVE_JS = """(() => {
  const a = document.activeElement;
  return {
    id: a ? a.id : null,
    role: a ? a.getAttribute('role') : null,
    selected: a ? a.getAttribute('aria-selected') : null,
    label: a ? (a.textContent || '').trim().slice(0, 12) : null,
    focusVisible: a ? a.matches(':focus-visible') : null,
  };
})()"""

CLICK_TEXT_JS = """((text) => {
  const el = [...document.querySelectorAll('button')].find((b) => (b.textContent || '').trim() === text);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { x, y, hit: !!hit && hit.closest('button') === el };
})"""

CONSOLE_JS = """(() => {
  const box = document.querySelector('.app__console');
  if (!box) return null;
  return {
    ariaLive: box.getAttribute('aria-live'),
    ariaAtomic: box.getAttribute('aria-atomic'),
    lines: box.querySelectorAll('.console__line').length,
    linesWithLive: box.querySelectorAll('.console__line[aria-live]').length,
    liveRegionsInConsole: box.querySelectorAll('[aria-live]').length,
  };
})()"""

NOTICE_JS = """(() => {
  const el = document.querySelector('[role=status]');
  if (!el) return null;
  return {
    text: (el.textContent || '').trim().slice(0, 120),
    ariaLive: el.getAttribute('aria-live'),
    children: el.children.length,
  };
})()"""

FAILED = []


def press(cdp, key, vk, modifiers=0):
    for kind in ("rawKeyDown", "keyUp"):
        cdp.call("Input.dispatchKeyEvent", type=kind, key=key, code=key,
                 windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk, modifiers=modifiers)


def press_enter(cdp):
    """Enter 要按 keyDown（带 text）发：rawKeyDown 不产生字符，按钮拿不到默认的激活。"""
    for kind in ("keyDown", "keyUp"):
        cdp.call("Input.dispatchKeyEvent", type=kind, key="Enter", code="Enter",
                 windowsVirtualKeyCode=13, nativeVirtualKeyCode=13,
                 text="\r", unmodifiedText="\r")


def wait(cdp, expr, timeout, what):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cdp.js(expr):
            return
        time.sleep(0.05)
    raise AssertionError("等待超时：" + what + " :: " + expr)


def check(tag, ok, detail):
    print("[%s] %s %s" % ("PASS" if ok else "FAIL", tag, detail), flush=True)
    if not ok:
        FAILED.append(tag)


def shot(cdp, name):
    data = cdp.call("Page.captureScreenshot", format="png", captureBeyondViewport=False)["data"]
    path = HERE / name
    path.write_bytes(base64.b64decode(data))
    print("       截图 -> %s (%d B)" % (path, path.stat().st_size), flush=True)


def scenario_a(cdp):
    """a. Tab 从弹窗第一个控件开始循环，不逃到背景。"""
    press(cdp, "F3", 114)
    wait(cdp, "document.querySelector('[role=dialog] .shop') !== null", 10, "商店弹窗打开")
    wait(cdp, "document.activeElement && document.querySelector('.sheet__body').contains(document.activeElement)", 5, "焦点进入弹窗")
    info = cdp.js(ITEM_JS)
    check("a1 焦点落在弹窗第一个控件", bool(info["first"]),
          "可聚焦项 %d 个，activeElement=%s" % (info["count"], json.dumps(info["items"][0], ensure_ascii=False)))

    seen, outside = [], 0
    for _ in range(int(info["count"])):
        press(cdp, "Tab", 9)
        now = cdp.js(NOW_JS)
        seen.append(now["text"])
        if not now["inside"]:
            outside += 1
    check("a2 Tab 循环全程留在弹窗内", outside == 0,
          "%d 次 Tab，越界 %d 次；序列=%s" % (info["count"], outside, json.dumps(seen, ensure_ascii=False)))

    back = cdp.js(ITEM_JS)
    check("a3 Tab 走满一圈回到第一个控件", bool(back["first"]),
          "activeElement=%s" % json.dumps(seen[-1] if seen else None, ensure_ascii=False))

    press(cdp, "Tab", 9, modifiers=8)  # Shift+Tab
    wrap = cdp.js("""(() => {
      const F = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
      const b = document.querySelector('.sheet__body');
      const l = [...b.querySelectorAll(F)];
      return l.length > 0 && l[l.length - 1] === document.activeElement;
    })()""")
    check("a4 Shift+Tab 从第一个反向回到最后一个", bool(wrap), "Shift+Tab 后落在弹窗最后一个可聚焦项")


def scenario_c(cdp):
    """c. [role=tab] 都有 aria-selected；右方向键把焦点移到下一个页签。"""
    tabs = cdp.js(TABS_JS)
    named = cdp.js("(() => { const el = document.querySelector('[role=dialog] [role=tablist]'); return el ? el.getAttribute('aria-label') : null; })()")
    pagewide = cdp.js("(() => { const all = [...document.querySelectorAll('[role=tab]')]; return { total: all.length, withSelected: all.filter((el) => el.hasAttribute('aria-selected')).length }; })()")
    check("c1 每个 [role=tab] 都有 aria-selected", bool(tabs) and all(t["hasSelected"] and t["selected"] in ("true", "false") for t in tabs),
          "弹窗内 tablist aria-label=%s，%d 个页签：%s；全页 [role=tab] %d 个 / 带 aria-selected %d 个"
          % (json.dumps(named, ensure_ascii=False), len(tabs),
             json.dumps([(t["label"], t["selected"]) for t in tabs], ensure_ascii=False),
             pagewide["total"], pagewide["withSelected"]))

    point = cdp.js(FIRST_TAB_JS)
    if not point or not point.get("hit"):
        raise AssertionError("点不到第一个页签：%r" % (point,))
    cdp.click(point["x"], point["y"])
    wait(cdp, "document.activeElement.getAttribute('role') === 'tab'", 3, "点中的页签获得焦点")
    before = cdp.js(ACTIVE_JS)
    press(cdp, "ArrowRight", 39)
    after = cdp.js(ACTIVE_JS)
    old_off = cdp.js("document.getElementById(%s).getAttribute('aria-selected')" % json.dumps(before["id"]))
    check("c2 右方向键焦点移到下一个页签并切换",
          after["role"] == "tab" and after["selected"] == "true" and after["id"] != before["id"] and old_off == "false",
          "焦点 %s -> %s；新页签 aria-selected=%s，旧页签 aria-selected=%s"
          % (json.dumps(before["label"], ensure_ascii=False), json.dumps(after["label"], ensure_ascii=False),
             json.dumps(after["selected"], ensure_ascii=False), json.dumps(old_off, ensure_ascii=False)))
    check("c3 键盘移动的焦点是可见的（:focus-visible）", bool(after["focusVisible"]), "activeElement.matches(':focus-visible')=%s" % after["focusVisible"])
    shot(cdp, "shop-tab-focus.png")


def scenario_b(cdp):
    """b. 关窗后 document.activeElement 是打开它的那个按钮。"""
    press(cdp, "Escape", 27)
    wait(cdp, "document.querySelector('[role=dialog]') === null", 5, "上一个弹窗关闭")

    node = cdp.js(e2e.NODE_JS)
    if not node or not node.get("hit"):
        raise AssertionError("点不到星图节点：%r" % (node,))
    cdp.click(node["x"], node["y"])
    wait(cdp, "document.activeElement && document.activeElement.classList.contains('route-node')", 3, "星图节点获得焦点")
    cdp.js("(() => { window.__opener = document.activeElement; return true; })()")
    opener = cdp.js("(() => ({ cls: window.__opener.className, text: (window.__opener.textContent || '').trim().slice(0, 16) }))()")

    press(cdp, "F3", 114)
    wait(cdp, "document.querySelector('[role=dialog] .shop') !== null", 10, "商店弹窗打开")
    moved = cdp.js("(() => document.activeElement !== window.__opener)()")
    check("b1 打开弹窗后焦点离开原按钮", bool(moved), "opener=%s" % json.dumps(opener, ensure_ascii=False))

    press(cdp, "Escape", 27)
    wait(cdp, "document.querySelector('[role=dialog]') === null", 5, "商店弹窗关闭")
    same = cdp.js("document.activeElement === window.__opener")
    now = cdp.js("(() => ({ cls: document.activeElement.className, text: (document.activeElement.textContent || '').trim().slice(0, 16) }))()")
    check("b2 关窗后 activeElement 就是打开它的按钮", bool(same),
          "activeElement=%s（与 opener 同一节点=%s）" % (json.dumps(now, ensure_ascii=False), same))
    shot(cdp, "route-after-close.png")


def scenario_d(cdp, base):
    """d. 通知区出现 notice 时 [role=status] 的 textContent 更新。"""
    cdp.call("Page.navigate", url=base + "?screen=home")
    wait(cdp, "document.querySelector('.home__item') !== null", 15, "主菜单挂载")
    empty = cdp.js(NOTICE_JS)
    check("d1 通知容器常驻且是 polite live region", bool(empty) and empty["ariaLive"] == "polite",
          "开屏时 [role=status] textContent=%s aria-live=%s" % (json.dumps(empty["text"] if empty else None, ensure_ascii=False),
                                                              json.dumps(empty["ariaLive"] if empty else None)))
    # 后端 Hub 会把上一轮开过的 shop 帧在重连时重放，先关掉它，键盘才走得到主菜单。
    if cdp.js("document.querySelector('[role=dialog]') !== null"):
        press(cdp, "Escape", 27)
        wait(cdp, "document.querySelector('[role=dialog]') === null", 5, "重放出来的弹窗关闭")
    reached = None
    for _ in range(10):
        press(cdp, "Tab", 9)
        focused = cdp.js("(() => ({ text: (document.activeElement.textContent || '').trim() }))()")
        if focused["text"] == "读取旅程":
            reached = focused["text"]
            break
    if reached != "读取旅程":
        raise AssertionError("键盘没走到「读取旅程」：%r" % (focused,))
    press_enter(cdp)
    time.sleep(0.4)
    print("       Enter 之后 [role=status]=%s，activeElement=%s"
          % (json.dumps(cdp.js("(() => { const el = document.querySelector('[role=status]'); return el ? el.textContent : null; })()"), ensure_ascii=False),
             json.dumps(cdp.js("(() => (document.activeElement.textContent || '').trim())()"), ensure_ascii=False)), flush=True)
    wait(cdp, "(() => { const el = document.querySelector('[role=status]'); return !!el && el.textContent.includes('读取旅程'); })()",
         5, "notice 进入 live region")
    after = cdp.js(NOTICE_JS)
    check("d2 notice 出现后 [role=status] textContent 更新", "读取旅程" in after["text"],
          "Tab×2 到「读取旅程」→ Enter；textContent=%s（子节点 %d）"
          % (json.dumps(after["text"], ensure_ascii=False), after["children"]))

    press(cdp, "F10", 121)
    wait(cdp, "document.querySelector('.app__console') !== null", 5, "控制台打开")
    box = cdp.js(CONSOLE_JS)
    ok = bool(box) and box["ariaLive"] == "polite" and box["ariaAtomic"] == "false" and box["linesWithLive"] == 0
    check("d3 控制台只有一个 live region，日志行不各自播报", ok, json.dumps(box, ensure_ascii=False))


def main():
    backend = e2e.Backend(DIST)
    backend.wait_ready(20)
    base = "http://127.0.0.1:%d/" % backend.port
    chrome = e2e.Chrome(e2e.browser())
    cdp = chrome.cdp
    print("后端 %s ；构建产物 %s" % (base, DIST), flush=True)
    try:
        cdp.call("Page.addScriptToEvaluateOnNewDocument", source=e2e.HOOK)
        cdp.call("Page.navigate", url=base)
        wait(cdp, "document.querySelectorAll('.route-node').length > 0", 20, "星图挂载并收到快照")
        scenario_a(cdp)
        scenario_c(cdp)
        scenario_b(cdp)
        scenario_d(cdp, base)
    finally:
        e2e.kill_tree(chrome.proc)
        e2e.kill_tree(backend.proc)

    print("\n结论：%d 条断言失败 %s" % (len(FAILED), FAILED if FAILED else "（全部通过）"), flush=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
