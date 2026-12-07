"""回归探针：?screen=commander 的深链、三个页签、返回与「下一步 · 选择指挥官」入口。

截图写到 dev/shots/commander-*.png。用法：
  python web/tests/commander_probe.py
需要先构建前端（pnpm -C web/frontend build）：dev.py 从 dist 提供页面。
"""
import base64
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
sys.path.insert(0, str(WEB / "scripts"))
import e2e  # noqa: E402

# 页脚只有两颗按钮（slay_commander_ui.py:125-133，pristine 副本 :148-156）：
# 返回设置 150 / 确认指挥官 · 开始旅程 286（slay-primary）。
BACK_LABEL = "返回设置"
START_LABEL = "确认指挥官 · 开始旅程"
FOOTER_JS = ("(()=>{const f=document.querySelector('.cmdr__footer');"
             "return f?[...f.querySelectorAll('button')].map(b=>b.textContent.trim()).join('|'):''})()")


def wait_text(cdp, needle, timeout=25.0):
    end = time.time() + timeout
    text = ""
    while time.time() < end:
        text = cdp.js("document.body.innerText") or ""
        if needle in text:
            return text
        time.sleep(0.2)
    return text


def click_text(cdp, needle):
    js = ("(()=>{const b=[...document.querySelectorAll('button')]"
          ".find(x=>x.textContent.includes(%r)); if(!b) return false; b.click(); return true;})()" % needle)
    return cdp.js(js)


def shot(cdp, name):
    data = cdp.call("Page.captureScreenshot", format="png")["data"]
    out = ROOT / "dev" / "shots" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(base64.b64decode(data))
    print("SHOT", out)
    return out


def wait_images(cdp):
    cdp.js("Promise.all([...document.images].map(i=>i.complete?1:new Promise(r=>{i.onload=i.onerror=r;}))).then(()=>1)")


def wait_server(port, timeout=25.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/commanders" % port, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(0.2)
    return False


def main():
    port = e2e.free_port()
    backend = subprocess.Popen(
        [sys.executable, "-B", "-X", "utf8", str(WEB / "scripts" / "dev.py"), "--idle", "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not wait_server(port):
        backend.kill()
        print("FAIL 后端没有起来")
        return 2
    chrome = e2e.Chrome(e2e.browser())
    try:
        cdp = chrome.cdp
        cdp.call("Page.enable")
        cdp.call("Emulation.setDeviceMetricsOverride", width=1600, height=900,
                 deviceScaleFactor=1, mobile=False)
        base = "http://127.0.0.1:%d/" % port

        # 1) 深链 ?screen=commander：默认草稿（标准模式 + 标准预设）
        cdp.call("Page.navigate", url=base + "?screen=commander")
        body = wait_text(cdp, START_LABEL)
        assert "选择指挥官" in body, "深链没有进入选指挥官页：" + body[:200]
        assert "游骑兵指挥官" in body, "信息页签没有头衔：" + body[:300]
        assert "休伯利安已抵达" in body, "信息页签没有初始遗物：" + body[:300]
        # 右侧 3D 舞台：等 iframe 里的 three.js 回报 loaded（WebGL 不可用时 data-model=poster）
        def wait_model(want, timeout=30.0):
            end = time.time() + timeout
            got = None
            while time.time() < end:
                got = cdp.js("document.querySelector('.cmdr')?.dataset.modelId")
                if got == want:
                    return got
                time.sleep(0.25)
            return got

        assert cdp.js("document.querySelector('.cmdr')?.dataset.model") == "3d" or wait_model("raynor"), "3D 舞台没有载入"
        assert wait_model("raynor"), "雷诺的 3D 模型没有载入"
        wait_images(cdp)
        time.sleep(0.4)
        shot(cdp, "commander-deeplink.png")

        # 换人：3D 舞台要收到新的 select 并载入凯瑞甘
        cdp.js("document.querySelectorAll('.cmdr__pick')[1].click()")
        body = wait_text(cdp, "刀锋女王")
        assert "刀锋女王" in body, "换人后没有凯瑞甘的信息：" + body[:200]
        assert wait_model("kerrigan"), "凯瑞甘的 3D 模型没有载入"
        shot(cdp, "commander-kerrigan.png")
        cdp.js("document.querySelectorAll('.cmdr__pick')[0].click()")
        assert wait_model("raynor"), "换回雷诺失败"

        # 2) 三个页签
        assert click_text(cdp, "单位池"), "点不到单位池"
        time.sleep(0.4)
        tiles = cdp.js("document.querySelectorAll('.cmdr__tile').length")
        assert isinstance(tiles, int) and tiles > 0, "单位池没有图标：%r" % tiles
        shot(cdp, "commander-units.png")

        assert click_text(cdp, "初始军备"), "点不到初始军备"
        time.sleep(0.3)
        gear = cdp.js("document.querySelector('.cmdr__gear')?.innerText || ''")
        assert "休伯利安已抵达" in (gear or ""), "初始军备没有遗物：" + str(gear)[:200]
        assert "陆战队员" in (gear or ""), "初始军备没有初始兵种：" + str(gear)[:200]
        shot(cdp, "commander-gear.png")

        # 3) 锁定指挥官：预览标记 + 确认按钮被本地校验拦下（slay_commander_ui.py:132 → validateRequest）
        cdp.js("document.querySelectorAll('.cmdr__pick')[4].click()")
        body = wait_text(cdp, "该指挥官仅供预览")
        assert "该指挥官仅供预览" in body, "斯托科夫没有预览提示：" + body[:300]
        assert click_text(cdp, START_LABEL), "点不到「确认指挥官 · 开始旅程」"
        body = wait_text(cdp, "仅供预览，暂未开放")
        assert "仅供预览，暂未开放" in body, "确认按钮没有报预览错误：" + body[-300:]
        cdp.js("document.querySelectorAll('.cmdr__pick')[0].click()")

        # 4) 返回旅程设置
        assert click_text(cdp, BACK_LABEL), "点不到「返回设置」"
        body = wait_text(cdp, "游戏模式")
        assert "游戏模式" in body, "返回后不是旅程设置：" + body[:200]

        # 5) 入口：冒险模式 -> 下一步 · 选择指挥官 -> 页脚两颗按钮（slay_commander_ui.py:148-156）。
        #    页脚不再有「开始游戏」与「模式 / 难度」底栏：模式写在左栏标题行右侧（:92-94）。
        assert click_text(cdp, "冒险模式"), "点不到冒险模式"
        time.sleep(0.2)
        assert click_text(cdp, "下一步 · 选择指挥官"), "旅程设置没有下一步入口"
        body = wait_text(cdp, START_LABEL)
        assert "冒险模式" in body, "指挥官页标题行没有「冒险模式」：" + body[:200]
        footer = cdp.js(FOOTER_JS) or ""
        assert footer == BACK_LABEL + "|" + START_LABEL, \
            "页脚不是「返回设置 / 确认指挥官 · 开始旅程」两颗按钮：%r" % footer
        assert wait_model("raynor"), "入口进入后 3D 模型没有重新载入"
        wait_images(cdp)
        time.sleep(0.4)
        shot(cdp, "commander-new.png")
        print("COMMANDER_OK 深链 / 页签 / 返回 / 入口 全部通过")
        return 0
    finally:
        try:
            chrome.proc.kill()
        except Exception:
            pass
        backend.kill()


if __name__ == "__main__":
    sys.exit(main())
