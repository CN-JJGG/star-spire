"""CDP 证据（不是 unittest）：BGM 在首次用户交互前一次 play() 都不发，交互后 playing=true。

链路：fixture 后端（真 aiohttp，/theme 也是真静态路由）+ 无头 Chrome 真鼠标事件。
CDP 客户端与 Chrome 启动复用 `web/scripts/e2e.py`，不另写一套（与 route_fog_cdp.py 同一做法）。
用 Page.addScriptToEvaluateOnNewDocument 在页面脚本之前包一层 HTMLMediaElement.play：
自动播放策略的断言就是「交互前 0 次调用，交互后 1 次且 !paused」。

用法（项目根；先用 dist-bgm 构建）：
  Runtime/Python/python.exe -X utf8 web/tests/bgm_cdp.py --dist web/frontend/dist-bgm
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB / "scripts"))
sys.path.insert(0, str(WEB / "backend"))

import e2e  # noqa: E402

Failure = e2e.Failure
BUDGET = 180.0

# 页面脚本之前跑：记下每一次 play() 与它绑定的元素，被拒时留错误名。
SPY = r"""(() => {
  const proto = HTMLMediaElement.prototype;
  const native = proto.play;
  window.__bgm = { calls: 0, element: null, rejected: null };
  proto.play = function (...args) {
    window.__bgm.calls += 1;
    window.__bgm.element = this;
    const promise = native.apply(this, args);
    promise.catch((error) => { window.__bgm.rejected = String((error && error.name) || error); });
    return promise;
  };
})();"""

STATE = r"""(() => {
  const el = window.__bgm && window.__bgm.element;
  return {
    calls: window.__bgm ? window.__bgm.calls : -1,
    src: el ? el.src : null,
    loop: el ? el.loop : null,
    volume: el ? Math.round(el.volume * 100) : null,
    paused: el ? el.paused : null,
    ready: el ? el.readyState : null,
    rejected: window.__bgm ? window.__bgm.rejected : null,
  };
})()"""

PLAYING_JS = "(() => { const el = window.__bgm && window.__bgm.element; return !!el && !el.paused; })()"

# 找一个不落在按钮/链接上的点：真鼠标事件才带来用户激活，点到按钮会顺手做别的事。
SAFE_POINT = r"""(() => {
  for (let y = innerHeight - 12; y > 12; y -= 16) {
    for (let x = 12; x < innerWidth; x += 24) {
      const el = document.elementFromPoint(x, y);
      if (el && !el.closest('button, a, input, select, textarea, [role=button], .route-node')) {
        return { x, y, tag: el.tagName };
      }
    }
  }
  return null;
})()"""


def main() -> int:
    parser = argparse.ArgumentParser(description="BGM 自动播放策略的 CDP 证据")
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
        # 钩子必须在页面脚本之前挂上：start() 已经导航过一次，这里挂完再导航一次。
        session.cdp.call("Page.addScriptToEvaluateOnNewDocument", source=SPY)
        session.goto()
        session.wait_js("!!window.__bgm", 10, "播放器钩子就绪")
        before = session.cdp.js(STATE)
        if before["calls"] != 0 or before["src"] is not None:
            raise Failure("首次交互前就调了 play()：%r" % before)
        print("[PASS] 交互前：play() 调用 0 次，播放器尚未创建（浏览器自动播放策略下不碰 play）")

        point = session.cdp.js(SAFE_POINT)
        if not point:
            raise Failure("找不到可点又不会触发控件的坐标")
        session.cdp.click(point["x"], point["y"])
        session.wait_js(PLAYING_JS, 30, "交互后开始播放")
        # 5 MB 的曲目要下到 HAVE_CURRENT_DATA 才算「真的能听」，不是只拿到 metadata。
        session.wait_js("window.__bgm.element && window.__bgm.element.readyState >= 2", 15,
                        "曲目解码到可播（readyState>=2）")
        after = session.cdp.js(STATE)

        if not (after["src"] or "").endswith("/theme/terran.mp3"):
            raise Failure("曲目地址不是 /theme/<theme>.mp3：%r" % after.get("src"))
        if after["loop"] is not True:
            raise Failure("没有循环（loop 应为 true）：%r" % after)
        if after["volume"] != 20:
            raise Failure("音量没有跟 bgm_volume（默认 20）走：%r" % after)
        if after["rejected"]:
            raise Failure("play() 被拒：%s" % after["rejected"])
        if after["ready"] is None or after["ready"] < 2:
            raise Failure("音频没有解码到可播（readyState<2）：%r" % after)
        print("[PASS] 点 (%d,%d) 的用户交互后：play() %d 次，paused=false，src=%s"
              % (point["x"], point["y"], after["calls"], after["src"].split("/theme/")[-1]))
        print("[PASS] loop=true，volume=%d（bgm_volume/100），readyState=%d，无 play() 拒绝"
              % (after["volume"], after["ready"]))
    except Failure as exc:
        print("[FAIL] %s" % exc)
        if session.backend is not None:
            for line in session.backend.tail(10) or ["（空）"]:
                print("       " + line)
        return 1
    finally:
        session.stop()
    print("BGM_CDP_OK 1/1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
