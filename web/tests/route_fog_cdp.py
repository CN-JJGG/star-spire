"""CDP 证据（不是 unittest）：迷雾里的可启动节点与普通锁定节点，点了都只弹「航线状态」、不发 action。

链路：fixture 后端（真 aiohttp）+ 无头 Chrome 真鼠标点击；CDP 客户端与 Chrome 启动复用
`web/scripts/e2e.py`，不另写一套（与 close_run_cdp.py 同一做法）。
`fixtures/route_free.json` 里 hidden:true + free:true 的战斗节点就是「迷雾可启动」——
自由选关放开了 can_launch（slay_the_starcraft.py:3812-3816），Kivy 仍要拦（slay_command_ui.py:1641-1642）。

用法（项目根；先用 dist-hid 构建）：
  Runtime/Python/python.exe -X utf8 web/tests/route_fog_cdp.py --dist web/frontend/dist-hid
"""
from __future__ import annotations

import argparse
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
SETTLE = 1.0          # 点击后给后端日志与 React 渲染留的时间

# 按 React props 找节点（与 e2e.py 的 NODE_JS 同一个取法）；%s 是节点对象上的条件。
NODE_JS = r"""(() => {
  const el = [...document.querySelectorAll('.route-node')].find((n) => {
    const key = Object.keys(n).find((k) => k.startsWith('__reactFiber$'));
    let fiber = key ? n[key] : null, node = null;
    while (fiber && !node) { const props = fiber.memoizedProps; if (props && props.node) node = props.node; fiber = fiber.return; }
    if (!node || !(%s)) return false;
    n.__probe_id = node.id;
    return true;
  });
  if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'center' });
  const rect = el.getBoundingClientRect();
  const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
  const hit = document.elementFromPoint(x, y);
  return { id: el.__probe_id, x, y, hit: !!hit && hit.closest('.route-node') === el };
})()"""

TIP_JS = "(() => { const el = document.querySelector('.tip'); return el ? el.innerText : ''; })()"


def find(session: "e2e.E2E", predicate: str, what: str) -> dict:
    return session.wait_js(NODE_JS % predicate, 5, what)


def click_blocked(session: "e2e.E2E", node: dict, what: str) -> str:
    """点一个应当被拦的节点：0 个 action + 出现「航线状态」卡片；返回卡片正文。"""
    before = session.backend.mark()
    session.click(node, what)
    time.sleep(SETTLE)
    if session.backend.mark() != before:
        sent = session.backend.actions[before:]
        raise Failure("%s 发了 action：%s" % (what, json.dumps(sent, ensure_ascii=False)))
    tip = session.cdp.js(TIP_JS) or ""
    if "航线状态" not in tip:
        raise Failure("%s 没弹出「航线状态」原因卡：%r" % (what, tip))
    return tip


def main() -> int:
    parser = argparse.ArgumentParser(description="迷雾节点 / 锁定节点的「航线状态」CDP 证据")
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
        # 1) 点「自由选关」开关：后端回 fixtures/route_free.json（hidden:true 的战斗节点在里面）。
        # 自由选关现在是星图顶栏的按下按钮，开关语义在 aria-pressed 上（同 scripts/e2e.py）。
        switch = session.wait_js(e2e.button_js("自由选关"), 5, "星图「自由选关」开关")
        frames = session.frames()
        mark = session.backend.mark()
        session.click(switch, "自由选关开关")
        session.backend.wait_action(mark, e2e.ACTION_TIMEOUT)
        session.wait_js("(window.__e2e.frames - %d) >= 1" % frames, 3, "route_free 快照被应用")
        # 2) 迷雾但可启动（自由选关放开了 can_launch）→ 0 个 action + 原因。
        fogged = find(session, "node.hidden === true && node.free === true", "迷雾里的可启动节点")
        tip = click_blocked(session, fogged, "迷雾节点（id=%s）" % fogged.get("id"))
        print("[PASS] 迷雾可启动节点 id=%s：0 个 action；原因 = %r" % (fogged.get("id"), tip.splitlines()[-1]))
        # 3) 普通锁定节点（state=locked、没有免费旁路）→ 仍然 0 个 action + 原因。
        locked = find(session, "node.state === 'locked' && !node.free && !node.preview", "普通锁定节点")
        tip = click_blocked(session, locked, "锁定节点（id=%s）" % locked.get("id"))
        print("[PASS] 普通锁定节点 id=%s：0 个 action；原因 = %r" % (locked.get("id"), tip.splitlines()[-1]))
    except Failure as exc:
        print("[FAIL] %s" % exc)
        if session.backend is not None:
            for line in session.backend.tail(10) or ["（空）"]:
                print("       " + line)
        return 1
    finally:
        session.stop()
    print("FOG_CDP_OK 2/2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
