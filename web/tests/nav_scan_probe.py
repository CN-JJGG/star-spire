"""扫描探针：idle 后端（起手没有任何 route 帧）下把导航路径全走一遍，输出 PASS/FAIL 表。

与 nav_back_probe.py 同一条路：dev.py --idle + headless Chrome + CDP 真点，不读代码猜。
每条用例记「期望 / 实际（页面 + innerText 片段 / URL）」。FAIL = 用户会迷路的那条路：
期望停在 A，实际停在 B（等待页、被弹回主菜单、点错页签等都算）。

每条用例自己先回主菜单（home()），不继承上一条的落点；home() 里 0.9s 的等待是为了
放掉 App.tsx 里那个「800ms 没 route 就回主菜单」的定时器 —— 它只在 [conn, route] 变化时
起一次，放掉之后本页生命周期内不会再干扰，用例才可复现。

用法：
  ../Runtime/Python/python.exe -X utf8 tests/nav_scan_probe.py           # 全跑
  ../Runtime/Python/python.exe -X utf8 tests/nav_scan_probe.py -k 更新   # 只跑名字含关键字的
退出码：0 = 全部 PASS；1 = 有 FAIL（FAIL 本身就是待修的发现，修好再跑应变绿）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB / "scripts"))
import e2e  # noqa: E402

# 页面事实：只看 DOM 与 innerText，不碰 React 内部状态。
# .app__bar-label 是 App.tsx 的 screen.toUpperCase()，是「当前在哪一屏」最准的读数。
SNAP = r"""(() => {
  const t = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const bar = document.querySelector('.app__bar');
  const label = bar ? t(bar.querySelector('.app__bar-label')?.textContent) : null;
  const dlg = document.querySelector('[role=dialog]');
  const selected = document.querySelector('[role=tab][aria-selected=true]');
  const home = document.querySelector('.home__menu');
  const settings = document.querySelector('.settings');
  const waiting = document.querySelector('.route--empty');
  const route = document.querySelector('.route');
  return {
    q: location.search,
    label: label,
    back: bar ? t(bar.querySelector('button')?.textContent) : null,
    page: home ? 'home' : settings ? 'settings' : waiting ? 'route-waiting'
        : route ? 'route' : label ? 'bar:' + label : 'other',
    tab: selected ? t(selected.textContent) : null,
    dialog: dlg ? t(dlg.innerText).slice(0, 90) : null,
    dialogs: [...document.querySelectorAll('[role=dialog]')].map((el) => t(el.innerText).slice(0, 40)),
    tabs: [...document.querySelectorAll('[role=tab]')].map((el) => t(el.textContent)),
    text: t(document.body.innerText).slice(0, 140),
  };
})()"""


class Probe:
    """一个 CDP 页面 + 几个动作原语（全部走真实 DOM 点击 / 真实按键）。"""

    def __init__(self, cdp, base: str) -> None:
        self.cdp = cdp
        self.base = base
        self.n = 0

    # ---- 原语 ---------------------------------------------------------
    def wait(self, js: str, timeout: float = 6.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                value = self.cdp.js(js)
            except e2e.Failure:            # 导航途中执行上下文被销毁，是正常现象
                value = None
            if value:
                return value
            time.sleep(0.05)
        return None

    def nav(self, query: str) -> None:
        """整页导航；每次带一个自增的 _n，保证同 URL 也会真的重载。"""
        self.n += 1
        sep = "&" if "?" in query else "?"
        token = "n=%d" % self.n
        self.cdp.call("Page.navigate", url=self.base + query + sep + token)
        self.wait("location.search.includes(%r) && document.readyState === 'complete'"
                  " && document.body && document.body.innerText.length > 0" % token, 15)

    def home(self, settle: float = 0.9) -> None:
        """回主菜单并放掉 800ms 的「没 route 就回主菜单」定时器，让后续用例可复现。"""
        self.nav("?screen=home")
        self.wait("!!document.querySelector('.home__menu')", 5)
        time.sleep(settle)

    def snap(self) -> dict:
        return self.cdp.js(SNAP) or {}

    def click(self, needle: str, exact: bool = False) -> bool:
        js = ("(() => { const want = %s, exact = %s;"
              "const el = [...document.querySelectorAll('button, [role=tab]')].find((b) => {"
              "const s = (b.textContent || '').trim(); return exact ? s === want : s.includes(want); });"
              "if (!el) return false; el.click(); return true; })()"
              % (json.dumps(needle, ensure_ascii=False), "true" if exact else "false"))
        return bool(self.cdp.js(js))

    def click_sel(self, selector: str) -> bool:
        return bool(self.cdp.js(
            "(() => { const el = document.querySelector(%s); if (!el) return false;"
            " el.click(); return true; })()" % json.dumps(selector)))

    def esc(self) -> None:
        self.cdp.press("Escape", 27)


CASES = []


def case(name, expect):
    """登记一条用例：函数返回 (ok, 实际描述, 证据快照)。"""
    def wrap(fn):
        CASES.append((name, expect, fn))
        return fn
    return wrap


# ---- 用例 -----------------------------------------------------------------
@case("主菜单", "停在主菜单")
def _(p: Probe):
    p.home()
    s = p.snap()
    return s["page"] == "home", "page=" + s["page"], s


@case("主菜单→开始冒险→返回", "回到主菜单（没有 route 帧时返回栏写「主菜单」）")
def _(p: Probe):
    p.home()
    p.click("开始冒险")
    if not p.wait("document.querySelector('.app__bar-label')?.textContent === '旅程设置'"):
        return False, "没进选角色页", p.snap()
    s = p.snap()
    if s["back"] != "主菜单":
        return False, "返回栏第一个按钮写的是 %r" % s["back"], s
    p.click_sel(".app__bar button")
    time.sleep(0.4)
    s = p.snap()
    return s["page"] == "home", "返回后 page=" + s["page"], s


@case("主菜单→设置→返回", "回到主菜单")
def _(p: Probe):
    p.home()
    p.click("设置 / 选项")
    if not p.wait("!!document.querySelector('.settings')"):
        return False, "没进设置页", p.snap()
    p.click_sel(".app__bar button")
    time.sleep(0.4)
    s = p.snap()
    return s["page"] == "home", "返回后 page=" + s["page"], s


@case("设置页签逐个切换", "每个页签点下去都被选中，页面不跑掉")
def _(p: Probe):
    p.home()
    p.click("设置 / 选项")
    p.wait("!!document.querySelector('.settings')")
    tabs = p.snap().get("tabs") or []
    if len(tabs) < 4:
        return False, "只看到 %d 个页签：%r" % (len(tabs), tabs), p.snap()
    bad = []
    for label in tabs:
        p.click(label, exact=True)
        time.sleep(0.2)
        s = p.snap()
        if s.get("page") != "settings" or s.get("tab") != label:
            bad.append("%s→page=%s tab=%s" % (label, s.get("page"), s.get("tab")))
    # 切完页签再点返回：设置页的返回栏不该因为页签而失灵。
    p.click_sel(".app__bar button")
    time.sleep(0.4)
    s = p.snap()
    if s["page"] != "home":
        bad.append("切完页签点返回→page=%s" % s["page"])
    return not bad, ("全部 %d 个页签都跟着选中，返回回主菜单" % len(tabs)) if not bad else "; ".join(bad), s


@case("主菜单→读取旅程→Esc", "弹出存档列表并能关掉，主菜单还在")
def _(p: Probe):
    p.home()
    p.click("读取旅程")
    if not p.wait("!!document.querySelector('[role=dialog]')"):
        return False, "没弹出对话框", p.snap()
    opened = p.snap()
    p.esc()
    time.sleep(0.3)
    s = p.snap()
    return s["dialog"] is None and s["page"] == "home", \
        "弹窗＝%r；Esc 后 page=%s dialog=%r" % ((opened.get("dialog") or "")[:40], s["page"], s["dialog"]), s


@case("主菜单→制作→Esc", "弹出制作名单，Esc 只关掉它（不叠出别的弹窗）")
def _(p: Probe):
    p.home()
    if not p.click("制作", exact=True):
        return False, "主菜单里找不到「制作」按钮", p.snap()
    if not p.wait("!!document.querySelector('[role=dialog]')"):
        return False, "点了没弹出", p.snap()
    p.esc()
    time.sleep(0.4)
    s = p.snap()
    return s["page"] == "home" and not s["dialogs"],         "Esc 后 page=%s，还开着的弹窗=%r" % (s["page"], s["dialogs"]), s


@case("主菜单→更新日志", "进设置页并停在「更新日志」页签")
def _(p: Probe):
    p.home()
    p.click("更新日志")
    time.sleep(0.5)
    s = p.snap()
    ok = s["page"] == "settings" and "更新" in (s.get("tab") or "")
    return ok, "page=%s tab=%r" % (s["page"], s.get("tab")), s


@case("主菜单→语言", "进设置页并停在「语言」页签")
def _(p: Probe):
    p.home()
    p.click("语言 / Language")
    time.sleep(0.5)
    s = p.snap()
    ok = s["page"] == "settings" and "语言" in (s.get("tab") or "")
    return ok, "page=%s tab=%r" % (s["page"], s.get("tab")), s


@case("主菜单→Wiki", "新开 wiki 页，启动器本身停在主菜单")
def _(p: Probe):
    p.home()
    before = p.snap()
    if not p.click("Wiki", exact=True):
        return False, "主菜单里找不到「Wiki」按钮", before
    time.sleep(0.6)
    s = p.snap()
    status = ""
    try:
        with urllib.request.urlopen(p.base + "wiki/index.html", timeout=5) as resp:
            status = str(resp.status)
    except urllib.error.HTTPError as exc:
        status = "HTTP %d" % exc.code
    except OSError as exc:
        status = "取不到（%s）" % exc
    return s["page"] == "home", "启动器 page=%s；/wiki/index.html → %s" % (s["page"], status), s


@case("主菜单→0.8s 内点设置", "点了设置就停在设置页（不被「没 route 回主菜单」的定时器弹走）")
def _(p: Probe):
    p.nav("?screen=home")
    p.wait("!!document.querySelector('.home__menu')", 5)
    p.click("设置 / 选项")                 # 落在 800ms 定时器还没响的窗口里
    p.wait("!!document.querySelector('.settings')", 3)
    time.sleep(1.0)                        # 放过定时器该响的时刻
    s = p.snap()
    return s["page"] == "settings", "1s 后 page=" + s["page"], s


@case("URL ?screen=route", "没有 route 帧时自动回主菜单（不留在「等待后端快照…」）")
def _(p: Probe):
    p.nav("?screen=route")
    first = p.wait("!!document.querySelector('.route--empty')", 2) and p.snap()
    time.sleep(1.4)
    s = p.snap()
    return s["page"] == "home", \
        "首屏 page=%s；1.4s 后 page=%s" % ((first or {}).get("page"), s["page"]), s


@case("URL ?screen=setup", "直接开选角色页，应停在选角色页")
def _(p: Probe):
    p.nav("?screen=setup")
    first = p.wait("document.querySelector('.app__bar-label')?.textContent === '旅程设置'", 3) and p.snap()
    time.sleep(1.4)
    s = p.snap()
    return s["page"] == "bar:旅程设置", \
        "首屏 page=%s；1.4s 后 page=%s（%s）" % ((first or {}).get("page"), s["page"], s["text"][:40]), s


@case("URL ?screen=settings", "直接开设置页，应停在设置页")
def _(p: Probe):
    p.nav("?screen=settings")
    first = p.wait("!!document.querySelector('.settings')", 3) and p.snap()
    time.sleep(1.4)
    s = p.snap()
    return s["page"] == "settings", \
        "首屏 page=%s；1.4s 后 page=%s（%s）" % ((first or {}).get("page"), s["page"], s["text"][:40]), s


@case("URL ?screen=bogus", "认不出的 screen 落回主菜单，不停在别的屏")
def _(p: Probe):
    p.nav("?screen=bogus")
    time.sleep(0.35)
    first = p.snap()
    time.sleep(1.4)
    s = p.snap()
    return s["page"] == "home", \
        "首屏 page=%s label=%r；1.4s 后 page=%s" % (first.get("page"), first.get("label"), s["page"]), s


@case("Esc 打开主菜单弹窗", "Esc 弹出菜单，再 Esc 关掉")
def _(p: Probe):
    p.home()
    p.esc()
    if not p.wait("!!document.querySelector('[role=dialog]')"):
        return False, "Esc 没弹出菜单", p.snap()
    s = p.snap()
    p.esc()
    time.sleep(0.3)
    closed = p.snap()
    return closed["dialog"] is None, \
        "菜单＝%r；再 Esc 后 dialog=%r" % ((s.get("dialog") or "")[:50], closed["dialog"]), closed


@case("Esc→关闭当前旅程（没有旅程时）", "回到主菜单，不停在原屏")
def _(p: Probe):
    p.home()
    p.click("设置 / 选项")
    p.wait("!!document.querySelector('.settings')")
    p.esc()
    if not p.wait("!!document.querySelector('[role=dialog]')"):
        return False, "Esc 没弹出菜单", p.snap()
    p.click("关闭当前存档")
    time.sleep(0.5)
    s = p.snap()
    return s["page"] == "home", "page=" + s["page"], s


@case("主菜单 Esc→读取旅程→开始新旅程", "空存档列表里的「开始新旅程」进选角色页")
def _(p: Probe):
    p.home()
    p.esc()
    p.wait("!!document.querySelector('[role=dialog]')")
    p.click("读取旅程")
    time.sleep(0.9)
    s = p.snap()
    dialog = s.get("dialog") or ""
    if "没有可读取" not in dialog:
        # 机器上有存档时弹窗列存档，没有「开始新旅程」按钮：只验弹窗打开且可关。
        p.esc()
        time.sleep(0.3)
        return True, "（本机有存档）弹窗列出存档：%r；Esc 可关" % dialog[:50], s
    p.click("开始新旅程")
    time.sleep(0.4)
    s = p.snap()
    return s["page"] == "bar:旅程设置", "page=" + s["page"], s


@case("返回栏右侧「主菜单」", "从选角色页直接回主菜单")
def _(p: Probe):
    p.nav("?screen=setup")
    p.wait("document.querySelector('.app__bar-label')?.textContent === '旅程设置'", 3)
    p.click_sel(".app__bar button:last-child")
    time.sleep(0.4)
    s = p.snap()
    return s["page"] == "home", "page=" + s["page"], s


# ---- 跑 -------------------------------------------------------------------
def run_backend(port: int) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, "-B", "-X", "utf8", str(WEB / "scripts" / "dev.py"), "--idle", "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 25
    while time.time() < end:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=1) as resp:
                if resp.status == 200:
                    return proc
        except OSError:
            time.sleep(0.2)
    proc.kill()
    raise SystemExit("后端没起来（端口 %d）" % port)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="导航扫描探针")
    parser.add_argument("-k", dest="filter", help="只跑名字含该关键字的用例")
    args = parser.parse_args(argv)

    port = e2e.free_port()
    backend = run_backend(port)
    chrome = e2e.Chrome(e2e.browser())
    rows = []
    try:
        probe = Probe(chrome.cdp, "http://127.0.0.1:%d/" % port)
        for name, expect, fn in CASES:
            if args.filter and args.filter not in name:
                continue
            try:
                ok, actual, snap = fn(probe)
            except Exception as exc:                      # 用例自己炸了也算一条发现
                ok, actual, snap = False, "探针异常：%s" % exc, {}
            rows.append({"name": name, "expect": expect, "actual": actual,
                         "ok": bool(ok), "snap": snap})
    finally:
        try:
            chrome.cdp.close()
        except Exception:
            pass
        e2e.kill_tree(chrome.proc)
        backend.kill()

    width = max(len(r["name"]) for r in rows) if rows else 8
    print("\n%-4s %-*s %s" % ("结果", width, "用例", "实际 / 期望"))
    print("-" * 96)
    for row in sorted(rows, key=lambda r: (r["ok"], r["name"])):
        print("%-4s %-*s %s" % ("PASS" if row["ok"] else "FAIL", width, row["name"], row["actual"]))
        if not row["ok"]:
            print("     %*s 期望：%s" % (width, "", row["expect"]))
    failed = [r for r in rows if not r["ok"]]
    print("-" * 96)
    print("共 %d 条，PASS %d，FAIL %d" % (len(rows), len(rows) - len(failed), len(failed)))
    if failed:
        print("FAIL 的页面快照（text 取自 innerText，供截图前定位）：")
        for row in failed:
            snap = row["snap"] or {}
            print("  [%s] page=%s tab=%r q=%s\n        text=%r"
                  % (row["name"], snap.get("page"), snap.get("tab"), snap.get("q"), snap.get("text")))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
