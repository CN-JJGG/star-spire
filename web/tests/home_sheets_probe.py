"""主菜单两张弹窗（更新日志 / 语言）的回归探针：点开应有 Sheet，且不落到设置页。"""
import subprocess, sys, time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB / "scripts"))
import e2e  # noqa: E402


def wait_js(cdp, expr, timeout=12.0):
    end = time.time() + timeout
    while time.time() < end:
        if cdp.js(expr):
            return True
        time.sleep(0.2)
    return False


def click(cdp, needle):
    return cdp.js("(()=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.includes(%r)); if(!b) return false; b.click(); return true;})()" % needle)


def main():
    port = e2e.free_port()
    backend = subprocess.Popen([sys.executable, "-B", "-X", "utf8", str(WEB / "scripts" / "dev.py"),
                                "--fixtures", "--port", str(port)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    chrome = e2e.Chrome(e2e.browser())
    try:
        for _ in range(80):
            try:
                cdp = e2e.CDP(chrome._debugger_url()); break
            except Exception:
                time.sleep(0.25)
        cdp.call("Page.enable")
        cdp.call("Page.navigate", url=f"http://127.0.0.1:{port}/?screen=home")
        assert wait_js(cdp, "!!document.querySelector('.home__menu')"), "主菜单没出现"

        assert click(cdp, "更新日志"), "没找到「更新日志」按钮"
        assert wait_js(cdp, "!!document.querySelector('.sheet')"), "点更新日志没有弹出 Sheet"
        text = cdp.js("document.querySelector('.sheet').innerText") or ""
        assert "更新日志" in text, "弹窗里不是更新日志：" + text[:120]
        assert "设置" not in text, "弹窗落到了设置页：" + text[:120]
        cdp.js("document.querySelector('.sheet button[aria-label],.sheet .sheet__close')?.click() || document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
        time.sleep(0.4)

        assert click(cdp, "语言"), "没找到「语言」按钮"
        assert wait_js(cdp, "!!document.querySelector('.sheet')"), "点语言没有弹出 Sheet"
        txt = cdp.js("document.querySelector('.sheet').innerText") or ""
        assert "简体中文" in txt and "English" in txt, "语言弹窗缺按钮：" + txt[:160]
        print("HOME_SHEETS_OK")
        return 0
    finally:
        try: chrome.proc.kill()
        except Exception: pass
        backend.kill()


if __name__ == "__main__":
    sys.exit(main())