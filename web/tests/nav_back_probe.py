"""回归探针：idle 后端下 开始冒险 -> 选角色 -> 返回，不应停在「等待后端快照…」。"""
import json, subprocess, sys, time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB / "scripts"))
import e2e  # noqa: E402

def wait_text(cdp, needle, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        text = cdp.js("document.body.innerText")
        if needle in (text or ""):
            return text
        time.sleep(0.25)
    return cdp.js("document.body.innerText")

def click_text(cdp, needle):
    js = ("(()=>{const b=[...document.querySelectorAll('button')]"
          ".find(x=>x.textContent.includes(%r)); if(!b) return false; b.click(); return true;})()" % needle)
    return cdp.js(js)

def main():
    port = e2e.free_port()
    backend = subprocess.Popen([sys.executable, "-B", "-X", "utf8", str(WEB / "scripts" / "dev.py"),
                                "--idle", "--port", str(port)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    chrome = e2e.Chrome(e2e.browser())
    try:
        for _ in range(80):
            try:
                cdp = e2e.CDP(chrome._debugger_url())
                break
            except Exception:
                time.sleep(0.25)
        cdp.call("Page.enable")
        cdp.call("Page.navigate", url=f"http://127.0.0.1:{port}/?screen=home")
        body = wait_text(cdp, "开始冒险")
        assert "开始冒险" in body, "主菜单没有出现：" + body[:200]
        click_text(cdp, "开始冒险")
        for _ in range(60):                      # 选角色页的外壳底栏（文案随是否有 route 变）
            if cdp.js("!!document.querySelector('.app__bar')"):
                break
            time.sleep(0.25)
        else:
            raise AssertionError("没进入选角色页：" + (cdp.js("document.body.innerText") or "")[:200])
        # 没有 route 时按钮文案退化成「主菜单」，所以按位置点返回栏第一个按钮。',
        cdp.js("(()=>{const b=document.querySelector('.app__bar button'); if(!b) return false; b.click(); return true;})()")
        time.sleep(1.0)
        body = cdp.js("document.body.innerText") or ""
        if "等待后端快照" in body:
            print("REGRESSION 返回后仍停在等待页：", body[:160].replace("\n", " / "))
            return 1
        print("NAV_OK 返回后回到：", body[:80].replace("\n", " / "))
        return 0
    finally:
        try: chrome.proc.kill()
        except Exception: pass
        backend.kill()

if __name__ == "__main__":
    sys.exit(main())