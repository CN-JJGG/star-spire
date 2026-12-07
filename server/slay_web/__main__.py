"""python -m slay_web [--fixtures] [--host 127.0.0.1] [--port 8770]"""
from __future__ import annotations

import argparse

from aiohttp import web

from slay_web.app import make_app


def main() -> None:
    parser = argparse.ArgumentParser(prog="slay_web", description="星际尖塔 Web 后端")
    parser.add_argument("--fixtures", action="store_true", help="不连 SC2，回放 fixtures/session.jsonl")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args()
    print(f"slay_web listening on http://{args.host}:{args.port}/" + ("  (fixtures)" if args.fixtures else ""), flush=True)
    web.run_app(make_app(args.fixtures), host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
