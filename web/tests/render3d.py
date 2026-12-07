"""3D 脚本渲染器：无头 Chrome + CDP 直接调页面导出函数出图，不启 exe、不模拟点击。

grep "WebGLRenderer" 全仓只有两个 3D 宿主，同一套流程审：
  /stage/stage.html         选角屏，导出 window.captureCommander()（stage.js:204）
  /stage/primal/scene.html  进化腔，没有导出函数 → 取 canvas.toDataURL()

两个页面的 canvas 都是 width/height:100%，所以 --size 走 CDP 的视口 = 画布 = camera.aspect
（stage.js:158 的 camera.aspect=w/h、scene.js 的 distance 都按它算），换 aspect 就能比构图。

用法（项目根）：
  Runtime/Python/python.exe -X utf8 web/tests/render3d.py
  ... --model raynor --model kerrigan --size 1600x900
  ... --model AP_DH_DehakaCoop
产物：<out>/<target>-<id>-<W>x<H>.png（默认 dev/shots/render3d）
"""
from __future__ import annotations

import argparse
import base64
import json
import struct
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
sys.path.insert(0, str(WEB / "scripts"))
import e2e  # noqa: E402

# stage.js:8 的 commanders Set（页面不导出，只能对齐一份）。
COMMANDERS = ("raynor", "kerrigan", "artanis", "mengsk", "stukov", "dehaka")
OUT = ROOT / "dev" / "shots" / "render3d"

# 页面脚本之前注入两件事：
#   1) 宿主桥：stage.js / scene.js 只认 window.chrome.webview（原生 WebView2 的命名空间），
#      这里给同形状的 EventTarget，postMessage 收到的回执攒在 window.__host。
#   2) preserveDrawingBuffer：WebGL 画布合成后会被清空，不强制保留的话 toDataURL 出空图。
HOOK = r"""(() => {
  const webview = new EventTarget();
  webview.postMessage = (message) => { (window.__host ||= []).push(message); };
  try { Object.defineProperty(window, 'chrome', { value: { webview }, configurable: true, writable: true }); }
  catch (_) { window.chrome = { webview }; }
  const getContext = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type, attributes) {
    return getContext.call(this, type, /webgl/.test(type)
      ? Object.assign({}, attributes, { preserveDrawingBuffer: true }) : attributes);
  };
  window.__errors = [];
  addEventListener('error', (event) => window.__errors.push(String(event.message)));
  addEventListener('unhandledrejection', (event) => window.__errors.push(String(event.reason)));
  // 空图检查：WebGL 画布画进 2D 画布再数不透明像素（同一张画布，不受合成清空影响）。
  window.__coverage = () => {
    const source = document.querySelector('canvas');
    if (!source) return null;
    const probe = document.createElement('canvas');
    probe.width = 64; probe.height = 36;
    const ctx = probe.getContext('2d');
    ctx.drawImage(source, 0, 0, 64, 36);
    const data = ctx.getImageData(0, 0, 64, 36).data;
    let hit = 0;
    for (let i = 3; i < data.length; i += 4) if (data[i] > 8) hit += 1;
    return hit / (64 * 36);
  };
})()"""


def wait_server(base: str, timeout: float = 25.0) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(base + "/stage/stage.html", timeout=2) as resp:
                if resp.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.2)
    raise e2e.Failure("后端 %.0fs 内没有起来（%s/stage/stage.html）" % (timeout, base))


def wait_js(cdp, expression: str, timeout: float, what: str):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = cdp.js(expression)
        if value:
            return value
        time.sleep(0.1)
    raise e2e.Failure("等「%s」超时：%s" % (what, expression))


def wait_host(cdp, kind: str, what: str, timeout: float = 120.0, ident: str | None = None) -> dict:
    """等页面回执（window.__host）；error/failed 一律当失败抛出。"""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for message in json.loads(cdp.js("JSON.stringify(window.__host || [])") or "[]"):
            if message.get("type") in ("error", "failed"):
                raise e2e.Failure("%s：页面报错 %s" % (what, message.get("message") or message.get("error")))
            if message.get("type") == kind and (ident is None or message.get("id") == ident):
                return message
        time.sleep(0.1)
    raise e2e.Failure("等「%s」超时 %.0fs" % (what, timeout))


def settle(cdp, width: int, height: int) -> list[int]:
    """画布铺成 --size（ResizeObserver → renderer.setSize → camera.aspect）并画过两帧再取图。"""
    what = "画布 %dx%d" % (width, height)
    size = wait_js(cdp, "(() => {const c = document.querySelector('canvas');"
                        "if (!c || c.clientWidth !== %d || c.clientHeight !== %d) return null;"
                        "return new Promise(done => requestAnimationFrame(() => requestAnimationFrame("
                        "() => done([c.width, c.height]))));})()" % (width, height), 20, what)
    return size


def png_size(data: bytes) -> tuple[int, int]:
    """PNG 的 IHDR：8 字节签名 + 4 长度 + 4 类型 + 4 宽 + 4 高。"""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise e2e.Failure("不是 PNG：%r" % data[:16])
    return struct.unpack(">II", data[16:24])


def capture(cdp, expression: str, path: Path, what: str) -> dict:
    data_url = cdp.js(expression)
    if not data_url or not data_url.startswith("data:image/png;base64,"):
        raise e2e.Failure("%s：导出函数没有返回 PNG（模型没载入？）：%r" % (what, str(data_url)[:80]))
    data = base64.b64decode(data_url.split(",", 1)[1])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    width, height = png_size(data)
    coverage = cdp.js("window.__coverage()")
    if not isinstance(coverage, (int, float)) or coverage < 0.01:
        raise e2e.Failure("%s：画布是空的（不透明像素占比 %s）" % (what, coverage))
    errors = cdp.js("JSON.stringify(window.__errors || [])")
    if errors not in (None, "[]"):
        raise e2e.Failure("%s：页面报错 %s" % (what, errors))
    return {"path": str(path), "bytes": len(data), "width": width, "height": height, "coverage": coverage}


def render_stage(cdp, base: str, ids: list[str], size: tuple[int, int], out: Path) -> list[dict]:
    cdp.call("Page.navigate", url=base + "/stage/stage.html")
    wait_js(cdp, "typeof window.captureCommander === 'function'", 30, "选角屏的 window.captureCommander")
    settle(cdp, *size)
    rows = []
    for model in ids:
        cdp.js("window.__host = []")
        cdp.js("window.chrome.webview.dispatchEvent(new MessageEvent('message', {data: {type: 'select',"
               " id: %s, request: 1}}))" % json.dumps(model))
        loaded = wait_host(cdp, "loaded", "指挥官 %s 载入" % model, ident=model)
        print("      WebGL = %s" % loaded.get("renderer"), flush=True)
        settle(cdp, *size)
        path = out / ("stage-%s-%dx%d.png" % (model, size[0], size[1]))
        rows.append(capture(cdp, "window.captureCommander()", path, model))
    return rows


def render_primal(cdp, base: str, units: list[str], size: tuple[int, int], out: Path) -> list[dict]:
    cdp.call("Page.navigate", url=base + "/stage/primal/scene.html")
    wait_host(cdp, "ready", "进化腔 scene.js 的 ready", timeout=30)
    settle(cdp, *size)
    rows = []
    for unit in units:
        cdp.js("window.__host = []")
        # scene.js:511 的 listen：{op:'scene', value} → show()。键名照宿主 PrimalChamber.tsx 的 sceneState。
        cdp.js("window.chrome.webview.dispatchEvent(new MessageEvent('message', {data: {op: 'scene', value: %s}}))"
               % json.dumps({"mode": "organ", "unit": unit, "layer": "all", "index": -2, "slot": "",
                             "genes": [], "slots": [], "visuals": []}))
        wait_host(cdp, "model", "进化腔 %s 的 GLB" % unit)
        # shortcut: 动画在跑，取的是固定延迟后的帧（同尺寸两次跑 PNG 字节数差 ~0.3%）；
        # 要逐帧可复现就在 HOOK 里挂 rAF 计数器，等第 N 帧再取。
        time.sleep(0.35)
        path = out / ("primal-%s-%dx%d.png" % (unit, size[0], size[1]))
        rows.append(capture(cdp, "document.querySelector('canvas').toDataURL('image/png')", path, unit))
    return rows


def plan(models: list[str], units: list[str]) -> tuple[list[str], list[str]]:
    """--model 的 id 属于哪个宿主就进哪个；不给就是全部。"""
    if not models:
        return list(COMMANDERS), list(units)
    unknown = [m for m in models if m not in COMMANDERS and m not in units]
    if unknown:
        raise e2e.Failure("不认识的 model：%s；指挥官是 %s，进化腔单位见 /model-preview/asset-manifest.json"
                          % (", ".join(unknown), " / ".join(COMMANDERS)))
    return [m for m in models if m in COMMANDERS], [m for m in models if m in units]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="无头 Chrome + CDP 渲染两个 3D 宿主")
    parser.add_argument("--model", action="append", default=[],
                        help="指挥官 id 或进化腔单位 id，可重复；默认全部")
    parser.add_argument("--size", default="1600x900", help="画布尺寸 WxH（同时决定 camera.aspect）")
    parser.add_argument("--out", type=Path, default=OUT, help="产物目录")
    args = parser.parse_args()
    try:
        width, height = (int(value) for value in args.size.lower().split("x"))
    except ValueError:
        parser.error("--size 要写成 WxH，例如 1600x900：%r" % args.size)

    port = e2e.free_port()
    backend = subprocess.Popen(
        [sys.executable, "-B", "-X", "utf8", str(WEB / "scripts" / "dev.py"), "--idle", "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:%d" % port
    chrome = None
    try:
        wait_server(base)
        units = sorted(json.load(urllib.request.urlopen(base + "/model-preview/asset-manifest.json"))["units"])
        commanders, primal = plan(args.model, units)
        chrome = e2e.Chrome(e2e.browser())
        cdp = chrome.cdp
        cdp.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
                 deviceScaleFactor=1, mobile=False)
        cdp.call("Page.addScriptToEvaluateOnNewDocument", source=HOOK)
        rows = []
        if commanders:
            rows += render_stage(cdp, base, commanders, (width, height), args.out)
        if primal:
            rows += render_primal(cdp, base, primal, (width, height), args.out)
        for row in rows:
            print("OK %-16s %4dx%-4d %8d B  %.0f%% 不透明  %s"
                  % (row["path"].rsplit("/", 1)[-1], row["width"], row["height"], row["bytes"],
                     row["coverage"] * 100, row["path"]), flush=True)
        print("DONE %d 张 / %.1f MB / %dx%d / %s"
              % (len(rows), sum(row["bytes"] for row in rows) / 1e6, width, height, args.out), flush=True)
        return 0
    finally:
        if chrome is not None:
            e2e.kill_tree(chrome.proc)
        e2e.kill_tree(backend)


if __name__ == "__main__":
    sys.exit(main())
