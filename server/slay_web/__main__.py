"""python -m slay_web [--fixtures] [--host 127.0.0.1] [--port 8770]"""
from __future__ import annotations

import argparse
import asyncio
import sys
from threading import Thread

from aiohttp import web

from slay_web.app import make_app


async def watch_parent_stdin(_: web.Application) -> None:
    loop = asyncio.get_running_loop()

    def stop() -> None:
        raise web.GracefulExit()

    def wait() -> None:
        while sys.stdin.buffer.read(4096):
            pass
        if not loop.is_closed():
            loop.call_soon_threadsafe(stop)

    Thread(target=wait, name="desktop-parent", daemon=True).start()


def main() -> None:
    parser = argparse.ArgumentParser(prog="slay_web", description="星际尖塔 Web 后端")
    parser.add_argument("--fixtures", action="store_true", help="不连 SC2，回放 fixtures/session.jsonl")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--parent-stdin", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    app = make_app(args.fixtures)
    if args.parent_stdin:
        app.on_startup.append(watch_parent_stdin)
    print(f"slay_web listening on http://{args.host}:{args.port}/" + ("  (fixtures)" if args.fixtures else ""), flush=True)
    web.run_app(app, host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
