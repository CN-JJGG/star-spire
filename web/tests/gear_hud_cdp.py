"""CDP 证据（不是 unittest）：航线 HUD 的物资格/遗物格点开装备详情，Esc 只关详情、档案还在。

Kivy 的入口是 attach_route_hud 的 on_release：物资格直接 gear_details(manager,name,index)
（slay_adventure_gear.py:691）、遗物格 gear_details(manager,name)（:707），详情本身是
slay_room_ui.py:192-236 的 Popup，叠在档案/仓库之上 —— Esc 先关详情，档案还在。
链路与 route_fog_cdp.py 相同：fixture 后端（真 aiohttp + WebSocket）+ 无头 Chrome 真点击，
CDP 客户端与 Chrome 启动复用 `web/scripts/e2e.py`。

用法（项目根 web/ 下；先构建一份独立 dist，避免与并行的代理抢 dist）：
  pnpm -C frontend exec vite build --outDir dist-hud
  Runtime/Python/python.exe -X utf8 tests/gear_hud_cdp.py --dist frontend/dist-hud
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
BUDGET = 120.0
SHOTS = e2e.SHOTS

# 第 bank 条装备栏（0 = 物资、1 = 遗物）里第一个有物品的格子；name 是格子的 aria-label。
SLOT_JS = r"""((bank) => {
  const el = document.querySelectorAll('.route-gear__bank')[bank]?.querySelector('button.route-gear__slot');
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { name: el.getAttribute('aria-label') || '', x, y, hit: !!hit && (hit === el || el.contains(hit)) };
})"""

DETAIL = "document.querySelector('.gear__detail')"
ARCHIVE = "document.querySelector('.gear')"
DIALOG = "document.querySelector('[role=dialog]')"
WAREHOUSE = "document.querySelector('.inv')"
TITLE_JS = "(() => { const el = document.querySelector('.gear__detail h3'); return el ? el.innerText : ''; })()"


def shot(session: "e2e.E2E", name: str) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    data = session.cdp.call("Page.captureScreenshot", format="png")["data"]
    (SHOTS / name).write_bytes(base64.b64decode(data))


def open_cell(session: "e2e.E2E", bank: int, what: str) -> dict:
    """点一个 HUD 格子：断言发出的 action，返回格子（含 aria-label 的标题）。"""
    cell = session.wait_js(SLOT_JS + "(%d)" % bank, 5, what)
    mark = session.backend.mark()
    session.click(cell, what)
    action = session.wait_action(mark)
    expect = {"action": "inventory"}
    if action != expect:
        raise Failure("%s 发出的不是 %s：收到 %s"
                      % (what, json.dumps(expect, ensure_ascii=False), json.dumps(action, ensure_ascii=False)))
    return cell


def expect_title(session: "e2e.E2E", cell: dict, what: str) -> str:
    session.wait_js(DETAIL + " !== null", 5, "%s 的装备详情" % what)
    title = session.cdp.js(TITLE_JS) or ""
    if title != cell.get("name"):
        raise Failure("%s 打开的详情标题是 %r，格子上是 %r" % (what, cell.get("name"), title))
    if not session.cdp.js(ARCHIVE + " !== null"):
        raise Failure("详情打开时档案不在（Kivy 的详情是叠在档案之上的两层 Popup）")
    return title


def main() -> int:
    parser = argparse.ArgumentParser(description="航线 HUD 装备格 → 装备详情；Esc 只关详情")
    parser.add_argument("--dist", default="", help="前端构建目录（默认 web/frontend/dist）")
    parser.add_argument("--browser", default="", help="浏览器可执行文件（默认按 e2e.py 的顺序探测）")
    args = parser.parse_args()
    dist = Path(args.dist).resolve() if args.dist else e2e.DIST
    if not (dist / "index.html").is_file():
        print("前端尚未构建：%s/index.html 不存在。先构建一份 dist 再跑" % dist)
        return 2
    session = e2e.E2E(dist, args.browser or e2e.browser(), time.monotonic() + BUDGET)
    try:
        session.start()
        # 1) 物资格 → inventory 动作 → 仓库面板里展开那一条详情（标题与格子一致）。
        supply = open_cell(session, 0, "HUD 物资格")
        title = expect_title(session, supply, "物资格")
        shot(session, "gear-hud-detail.png")
        print("[PASS] HUD 物资格「%s」→ action = {\"action\":\"inventory\"}；装备详情出现（档案在下面）" % title)

        # 2) 三层 Esc：详情 → 档案 → 仓库，各关一层（Kivy 的三层 Popup）。
        session.press("Escape")
        session.wait_js(DETAIL + " === null", 5, "Esc 后详情关闭")
        if not session.cdp.js(ARCHIVE + " !== null") or not session.cdp.js(DIALOG + " !== null"):
            raise Failure("Esc 把整份档案也关掉了（详情与档案应该是两层）")
        shot(session, "gear-hud-after-esc.png")
        session.press("Escape")
        session.wait_js(ARCHIVE + " === null", 5, "第二下 Esc 关掉档案")
        if not session.cdp.js(WAREHOUSE + " !== null"):
            raise Failure("第二下 Esc 把仓库面板也关掉了（档案与仓库应该是两层）")
        # 卡片信息行：fixture 的 holding / origin 原文（与商店同一套后端文案）已渲染。
        metas = session.cdp.js(
            "[...document.querySelectorAll('.inv .block-card__meta')].map((el) => el.textContent)") or []
        joined = " ".join(metas)
        for text in ("持有 ×2", "等级：2", "来源：商店 2", "来源：军需品 · 商店"):
            if text not in joined:
                raise Failure("仓库卡片信息行没有「%s」：%r" % (text, metas))
        print("[PASS] 仓库卡片信息行 = %r" % metas)
        shot(session, "gear-hud-after-second-esc.png")
        session.press("Escape")
        session.wait_js(WAREHOUSE + " === null", 5, "第三下 Esc 关掉仓库")
        print("[PASS] Esc → 详情关、档案在；第二下档案关、仓库在；第三下仓库关")

        # 3) 遗物格走同一条链路（Kivy :707 不传 index）。
        relic = open_cell(session, 1, "HUD 遗物格")
        relic_title = expect_title(session, relic, "遗物格")
        shot(session, "gear-hud-relic.png")
        session.press("Escape")
        session.wait_js(DETAIL + " === null", 5, "遗物详情的 Esc")
        if not session.cdp.js(ARCHIVE + " !== null"):
            raise Failure("遗物详情的 Esc 把档案也关掉了")
        print("[PASS] HUD 遗物格「%s」→ 详情出现；Esc 同样只关详情" % relic_title)
    except Failure as exc:
        print("[FAIL] %s" % exc)
        if session.backend is not None:
            for line in session.backend.tail(10) or ["（空）"]:
                print("       " + line)
        return 1
    finally:
        session.stop()
    print("GEAR_HUD_CDP_OK 3/3")
    return 0


if __name__ == "__main__":
    sys.exit(main())
