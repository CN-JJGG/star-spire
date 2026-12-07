"""无头 Chrome 截图：起后端（fixture 模式）→ 打开页面 → 存 PNG。

与启动器 docs/design/wheel.md 的验证方式一致（dev/静态站 + headless Chrome）。
用法：
  python web/scripts/shot.py --panel route --out dev/shots/route.png
  python web/scripts/shot.py --panel shop --size 1440x900
"""
from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from aiohttp import web  # noqa: E402

from slay_web import fixtures, server  # noqa: E402
from slay_web.hub import Hub  # noqa: E402
from slay_web.paths import DIST  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "dev" / "shots" / "baseline"


def diff_ratio(got: Path, want: Path) -> float:
    """任一 RGB 通道不同的像素占全图比例；尺寸不同算 1.0。"""
    with Image.open(got) as a, Image.open(want) as b:
        if a.size != b.size:
            return 1.0
        diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
        mask = Image.new("L", a.size, 0)
        for band in diff.split():
            mask = ImageChops.lighter(mask, band.point(lambda v: 255 if v else 0))
        return mask.histogram()[255] / (a.size[0] * a.size[1])


def check(got: Path, name: str, threshold: float) -> int:
    want = BASELINE / f"{name}.png"
    if not want.is_file():
        print(f"[check] 缺少基线 {want}：先跑 python web/scripts/baseline.py --update")
        return 2
    pct = diff_ratio(got, want) * 100
    print(f"[check] {name}: 像素差 {pct:.4f}%（阈值 {threshold}%）{'通过' if pct <= threshold else '超阈值'}")
    return 0 if pct <= threshold else 1


FREEZE_CSS = "<style>*,*::before,*::after{animation:none!important;transition:none!important}</style>"


def build_app(hub: Hub, queue: asyncio.Queue, dist: Path | None, freeze: bool) -> web.Application:
    app = server.build_app(hub, queue, dist)
    if not freeze:
        return app
    index = (dist or DIST) / "index.html"

    @web.middleware
    async def frozen(request: web.Request, handler):
        response = await handler(request)
        if request.path == "/" and isinstance(response, web.FileResponse):
            html = index.read_text(encoding="utf-8").replace("</head>", FREEZE_CSS + "</head>")
            return web.Response(text=html, content_type="text/html")
        return response

    app.middlewares.append(frozen)
    return app


CHROME = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]


def browser() -> str:
    for path in CHROME:
        if path.is_file():
            return str(path)
    raise SystemExit("找不到 Chrome/Edge：装一个，或用 --browser 指定路径")


def capture(url: str, out: Path, size: str, settle_ms: int, exe: str) -> int:
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="slay-shot-") as profile:
        args = [
            exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--no-first-run", "--no-default-browser-check",
            f"--user-data-dir={profile}",
            f"--window-size={size}",
            f"--virtual-time-budget={settle_ms}",
            f"--screenshot={out}",
            url,
        ]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=120)
    if not out.is_file():
        print(proc.stderr[-2000:])
    return 0 if out.is_file() else 1


async def amain(args: argparse.Namespace) -> int:
    if not (Path(args.dist) if args.dist else DIST).is_dir():
        print("先构建前端：pnpm --dir web/frontend build")
        return 2
    hub = Hub()
    queue: asyncio.Queue[dict] = asyncio.Queue()
    dist = Path(args.dist) if args.dist else None
    if dist and not dist.is_dir():
        print(f"构建目录不存在：{dist}")
        return 2
    runner = web.AppRunner(build_app(hub, queue, dist, args.freeze))
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    hub.port = port
    pump = asyncio.create_task(fixtures.run(hub, queue))
    query = "&".join(q for q in (f"panel={args.panel}" if args.panel else "",
                                  f"screen={args.screen}" if args.screen else "") if q)
    url = f"http://127.0.0.1:{port}/" + (f"?{query}" if query else "")
    print(f"[shot] {url} -> {args.out}")
    try:
        code = await asyncio.to_thread(capture, url, Path(args.out), args.size, args.settle, args.browser)
    finally:
        pump.cancel()
        await runner.cleanup()
    if code == 0:
        size_kb = Path(args.out).stat().st_size / 1024
        print(f"[shot] ok {args.out} ({size_kb:.0f} KB)")
        if args.check:
            name = args.panel or args.screen or Path(args.out).stem
            code = check(Path(args.out).resolve(), name, args.threshold)
    return code


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--panel", default="", help="route/shop/inventory/facility/choices/briefing/console")
    parser.add_argument("--screen", default="", help="home/setup/settings")
    parser.add_argument("--dist", default="", help="换一个前端构建目录（多代理并行时避免抢 dist）")
    parser.add_argument("--out", default=str(ROOT / "dev" / "shots" / "shot.png"))
    parser.add_argument("--size", default="1600,900")
    parser.add_argument("--settle", type=int, default=4000, help="虚拟时间预算（毫秒）")
    parser.add_argument("--browser", default=os.environ.get("SLAY_BROWSER") or browser())
    parser.add_argument("--check", action="store_true",
                        help="与 dev/shots/baseline/<panel|screen>.png 比像素差，超过阈值非零退出")
    parser.add_argument("--threshold", type=float, default=0.2, help="允许的像素差比例（百分比，默认 0.2）")
    parser.add_argument("--freeze", action="store_true",
                        help="截图前停掉 CSS 动画/过渡（含动画的屏才需要，基线必须同样冻结）")
    return asyncio.run(amain(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
