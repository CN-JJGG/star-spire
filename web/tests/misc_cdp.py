"""CDP 证据（不是 unittest）：商店视图切换 / 卡片信息行 / 商店房间图标、设置页应用-取消-15 秒确认、
冒险完成总结、启动中遮罩、有存档时禁用「开始冒险」。

链路与 route_fog_cdp.py 相同：fixture 后端（真 aiohttp + WebSocket）+ 无头 Chrome 真点击，
CDP 客户端与 Chrome 启动复用 `web/scripts/e2e.py`。

用法（项目根；先构建一份独立 dist，避免与并行的代理抢 dist）：
  pnpm --dir web/frontend exec vite build --outDir dist-misc
  Runtime/Python/python.exe -X utf8 web/tests/misc_cdp.py --dist web/frontend/dist-misc

两个深链入口（?panel=summary / ?panel=launch）只用于截图与验证面板本身：
?panel=summary 推的是 fixtures/summary.json —— 一局打完的 route 快照，正文就是后端
slay_expedition.summary() 的原文（真触发见 session.py 的 route emit）；启动遮罩的真实阶段帧
仍然没有（见 parity-gaps 的 TODO(protocol)）。
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB / "scripts"))
sys.path.insert(0, str(WEB / "backend"))

import e2e  # noqa: E402

Failure = e2e.Failure
BUDGET = 180.0
SHOTS = e2e.SHOTS

# 第 N 个匹配元素的点击点（e2e.element_js 只取第一个，这里要按索引点「应用 / 取消 / 保留 / 恢复」）。
POINT_JS = r"""((sel, index) => {
  const el = [...document.querySelectorAll(sel)][index];
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { text: (el.textContent || '').trim(), x, y, hit: !!hit && (hit === el || el.contains(hit)) };
})"""

# 设置页的 <select>：原生下拉在无头模式里点不开，直接改值再派发 change（React 的 onChange 走它）。
SELECT_JS = r"""((index, value) => {
  const el = [...document.querySelectorAll('.settings__page select')][index];
  if (!el) return null;
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
  setter.call(el, value);
  el.dispatchEvent(new Event('change', { bubbles: true }));
  return el.value;
})"""

SETTINGS_JS = "(() => { try { return JSON.parse(localStorage.getItem('slay.settings.v1') || 'null'); } catch (_) { return null; } })()"


def point(session: e2e.E2E, selector: str, index: int = 0) -> dict | None:
    return session.cdp.js(POINT_JS + "(%s, %d)" % (json.dumps(selector), index))


def shot(session: e2e.E2E, name: str) -> str:
    data = session.cdp.call("Page.captureScreenshot", format="png")["data"]
    path = SHOTS / name
    path.write_bytes(base64.b64decode(data))
    return str(path.relative_to(WEB))


def restart(session: e2e.E2E, suffix: str = "") -> None:
    """换一份全新后端再导航：Hub.replay 只回放 last 里的快照，重开才能保证上一次的 shop 不盖住这一屏。"""
    e2e.kill_tree(session.backend.proc)
    session.backend = e2e.Backend(session.dist)
    session.backend.wait_ready(20)
    session.url = "http://127.0.0.1:%d/" % session.backend.port
    session.cdp.call("Page.navigate", url=session.url + suffix)


def click_button(session: e2e.E2E, selector: str, index: int, what: str) -> str:
    target = point(session, selector, index)
    if not target:
        raise Failure("找不到「%s」（%s[%d]）" % (what, selector, index))
    if not target["hit"]:
        raise Failure("「%s」不在可点位置：%r" % (what, target))
    session.click(target, what)
    return target["text"]


def settings_shot(session: e2e.E2E) -> dict:
    return session.cdp.js(SETTINGS_JS) or {}


def scenario_shop(session: e2e.E2E) -> list[str]:
    session.open_panel("shop")
    session.wait_js("!!document.querySelector('.shop__top')", 10, "商店面板")
    meta = session.cdp.js("(document.querySelector('.shop .block-card__meta') || {}).innerText || ''")
    if "人类单位" not in meta:
        raise Failure("卡片信息行没有用帧里的 group（Kivy 的 tr(category)）：%r" % meta)
    if "已购买 ×2" not in meta:
        raise Failure("卡片信息行没有「已购买 ×2」（帧里 bought=2）：%r" % meta)
    shot(session, "misc-shop-card-meta.png")

    toggle = session.wait_js(e2e.button_js("切换为列表", exact=True), 5, "「切换为列表」按钮")
    session.click(toggle, "切换为列表")
    session.wait_js("!!document.querySelector('.shop__list')", 5, "列表视图")
    if session.cdp.js("document.querySelector('.shop .block-tabs') !== null"):
        raise Failure("列表视图里分类页签还挂着（Kivy 在 overview 撤掉侧栏，slay_command_ui.py:437-438）")
    groups = session.cdp.js("[...document.querySelectorAll('.shop__groupTitle')].map((e) => e.textContent)")
    if not groups or len(groups) < 2:
        raise Failure("列表视图没有按分类分组：%r" % groups)
    rows = session.cdp.js("document.querySelectorAll('.shop__row').length")
    if rows < 3:
        raise Failure("列表视图的行数不是本页全部条目（3）：%r" % rows)
    shot(session, "misc-shop-list.png")

    back = session.wait_js(e2e.button_js("切换为卡牌", exact=True), 5, "「切换为卡牌」按钮")
    session.click(back, "切换为卡牌")
    session.wait_js("!!document.querySelector('.shop .block-tabs')", 5, "卡牌视图恢复分类页签")
    if session.cdp.js("document.querySelector('.shop__list') !== null"):
        raise Failure("切回卡牌后列表视图还在")

    # 房间图标：冒险模式才画（slay_command_ui.py:332-334）。关闭商店 → 打开自由选关（route_free 帧
    # adventureMode=true）→ F3 再开商店。
    session.press("Escape")
    session.wait_js("!document.querySelector('[role=dialog]')", 5, "Esc 关掉商店")
    # 自由选关现在是星图顶栏的按下按钮（screens/route/RouteHud.tsx），开关语义在 aria-pressed 上。
    switch = session.wait_js(e2e.button_js("自由选关"), 5, "自由选关开关")
    frames = session.frames()
    mark = session.backend.mark()
    session.click(switch, "自由选关开关")
    session.backend.wait_action(mark, e2e.ACTION_TIMEOUT)
    session.wait_js("(window.__e2e.frames - %d) >= 1" % frames, 5, "route_free 快照被应用")
    # 走星图工具条的「商店」入口（App 的 F2/F3 热键在复选框拿焦点时会让路给表单控件，见 App.tsx:145）。
    entry = session.wait_js(e2e.button_js("商店", exact=True), 5, "星图工具条的「商店」按钮")
    session.click(entry, "商店")
    session.wait_js("!!document.querySelector('.shop__top')", 8, "再开商店")
    icon = session.cdp.js("(() => { const el = document.querySelector('.shop__top img[src*=\"btn-tips-mercenary\"]'); return el ? el.getAttribute('src') : null; })()")
    if not icon:
        raise Failure("冒险模式的商店标题旁没有商人房间图标（slay_command_ui.py:332-334）")
    shot(session, "misc-shop-icon.png")
    return [
        "卡牌信息行：group=人类单位、bought=2 → 「已购买 ×2」（帧字段 shop.py:116-122，截图 misc-shop-card-meta.png）",
        "「切换为列表」→ .shop__list + 3 行 + 分组 %s，分类页签撤掉；「切换为卡牌」复原（截图 misc-shop-list.png）" % groups,
        "自由选关（adventureMode=true）后点星图「商店」→ 商人图标 %s（截图 misc-shop-icon.png）" % icon,
    ]


def scenario_settings(session: e2e.E2E) -> list[str]:
    restart(session, "?screen=settings&tab=video")
    session.wait_js("document.querySelectorAll('.settings__page select').length >= 4", 10, "设置页画面页")
    if settings_shot(session):
        raise Failure("打开设置页就先落盘了（草稿态应当还没写 localStorage）")
    before = session.cdp.js(SELECT_JS + "(0, '1920x1080')")
    if before != "1920x1080":
        raise Failure("分辨率下拉没有改成 1920x1080：%r" % before)
    if settings_shot(session):
        raise Failure("草稿改动就落盘了（Kivy 的 draft 只在「应用」时 save）")
    click_button(session, ".settings__footer button", 0, "应用")
    session.wait_js("!!document.querySelector('.settings__confirm')", 5, "15 秒保留确认")
    saved = settings_shot(session)
    if saved.get("resolution") != "1920x1080":
        raise Failure("点「应用」后 localStorage 的分辨率不是 1920x1080：%r" % saved.get("resolution"))
    text = session.cdp.js("document.querySelector('.settings__confirmText').textContent")
    if "秒后恢复原设置" not in text:
        raise Failure("确认文案不是 Kivy 的「%d秒后恢复原设置。」：%r" % (15, text))
    shot(session, "misc-settings-confirm.png")
    time.sleep(2.2)
    later = session.cdp.js("document.querySelector('.settings__confirmText').textContent")
    first = int("".join(ch for ch in text if ch.isdigit()) or 0)
    second = int("".join(ch for ch in later if ch.isdigit()) or 0)
    if not (first - 3 <= second < first):
        raise Failure("倒计时没有每秒递减：%r → %r" % (text, later))
    click_button(session, ".settings__confirmBody button", 0, "保留")
    session.wait_js("!document.querySelector('.settings__confirm')", 5, "「保留」关掉确认")
    if settings_shot(session).get("resolution") != "1920x1080":
        raise Failure("「保留」之后分辨率没有留在 1920x1080")

    # 超时回滚：改显示模式 → 应用 → 什么都不点，15 秒后自己回到上一次落盘的值（窗口模式）。
    after_keep = settings_shot(session)
    session.cdp.js(SELECT_JS + "(1, 'fullscreen')")
    click_button(session, ".settings__footer button", 0, "应用（显示模式）")
    session.wait_js("!!document.querySelector('.settings__confirm')", 5, "第二次保留确认")
    session.wait_js("!document.querySelector('.settings__confirm')", 20, "15 秒后确认自己消失")
    reverted = settings_shot(session)
    if reverted.get("window_mode") != after_keep.get("window_mode"):
        raise Failure("超时后没有回滚显示模式：%r → %r" % (after_keep.get("window_mode"), reverted.get("window_mode")))

    # 取消：改主题 → 取消 → 草稿丢弃，主题与落盘值都不变。
    theme_before = session.cdp.js("document.documentElement.dataset.theme")
    session.cdp.js(SELECT_JS + "(3, 'zerg')")
    if session.cdp.js("document.documentElement.dataset.theme") != "zerg":
        raise Failure("改主题没有即时预览（草稿态应当先套到 data-theme）")
    click_button(session, ".settings__footer button", 1, "取消")
    if session.cdp.js("document.documentElement.dataset.theme") != theme_before:
        raise Failure("「取消」没有把主题复原：%r" % session.cdp.js("document.documentElement.dataset.theme"))
    if settings_shot(session).get("theme") != theme_before:
        raise Failure("「取消」之后落盘的主题被改了：%r" % settings_shot(session).get("theme"))
    return [
        "草稿改动不落盘；「应用」才写 localStorage（1920x1080），并弹出「保留画面设置？」（截图 misc-settings-confirm.png）",
        "倒计时每秒递减（%r → %r）；「保留」后分辨率留在 1920x1080" % (text, later),
        "显示模式改动 15 秒内不点 → 自动回滚到 %r；「取消」丢掉主题草稿（data-theme 复原）" % reverted.get("window_mode"),
    ]


def scenario_overlays(session: e2e.E2E) -> list[str]:
    restart(session, "?panel=summary")
    session.wait_js("!!document.querySelector('.summary')", 10, "冒险完成总结")
    text = session.cdp.js("document.querySelector('.summary').innerText")
    if "冒险完成" not in text or "累计获得军费" not in text:
        raise Failure("总结面板正文不对（应为 route 帧 summary 的原文）：%r" % text)
    shot(session, "misc-summary.png")
    click_button(session, ".summary__actions button", 0, "关闭")
    session.wait_js("!document.querySelector('.summary')", 5, "关闭总结面板")

    restart(session, "?panel=launch")
    session.wait_js("!!document.querySelector('.launch')", 10, "启动中遮罩")
    text = session.cdp.js("document.querySelector('.launch').innerText")
    if "正在启动游戏" not in text:
        raise Failure("启动遮罩文案不对：%r" % text)
    if session.cdp.js("getComputedStyle(document.querySelector('.launch')).pointerEvents") != "none":
        raise Failure("启动遮罩拦住了点击（Kivy 只是把那格换成一行字，不挡操作）")
    shot(session, "misc-launch.png")

    restart(session, "?screen=home")
    session.wait_js("!!document.querySelector('.home__item--new')", 10, "主菜单")
    if session.cdp.js("document.querySelector('.home__item--new').disabled") is not True:
        raise Failure("有旅程（route 帧 stateReady=true）时「开始冒险」没有禁用")
    if session.cdp.js("document.querySelector('.home__item--load').disabled") is not False:
        raise Failure("「读取旅程」被一起禁用了（Kivy 只禁 new，slay_theme.py:603）")
    shot(session, "misc-home-disabled.png")
    return [
        "冒险完成总结：?panel=summary 渲染「冒险完成 / 累计获得军费 / 六种房间计数 / 三项获得品」（route 帧 summary 原文），可关闭（截图 misc-summary.png）",
        "启动中遮罩：?panel=launch 渲染「正在启动游戏」，pointer-events=none 不挡操作（截图 misc-launch.png）",
        "route 帧 stateReady=true 时「开始冒险」disabled，读取旅程仍可用（截图 misc-home-disabled.png）",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="纯前端缺口批次的 CDP 证据")
    parser.add_argument("--dist", default="", help="前端构建目录（默认 web/frontend/dist-misc）")
    parser.add_argument("--browser", default="", help="浏览器可执行文件（默认按 e2e.py 的顺序探测）")
    args = parser.parse_args()
    dist = Path(args.dist).resolve() if args.dist else (WEB / "frontend" / "dist-misc").resolve()
    if not (dist / "index.html").is_file():
        print("前端尚未构建：%s/index.html 不存在。先 pnpm exec vite build --outDir dist-misc" % dist)
        return 2
    session = e2e.E2E(dist, args.browser or e2e.browser(), time.monotonic() + BUDGET)
    try:
        session.start()
        for title, scenario in (("商店", scenario_shop), ("设置页", scenario_settings), ("外壳遮罩", scenario_overlays)):
            started = time.monotonic()
            notes = scenario(session)
            print("[PASS] %s（%.1fs）" % (title, time.monotonic() - started))
            for note in notes:
                print("       " + note)
    except Failure as exc:
        print("[FAIL] %s" % exc)
        if getattr(session, "backend", None) is not None:
            for line in session.backend.tail(10) or ["（空）"]:
                print("       " + line)
        return 1
    finally:
        session.stop()
    print("MISC_CDP_OK 3/3")
    return 0


if __name__ == "__main__":
    sys.exit(main())
