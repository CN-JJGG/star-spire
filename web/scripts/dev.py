"""一条命令起后端；打印前端该连的地址。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from slay_web import server  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Slay web 开发服务器")
    parser.add_argument("--fixtures", action="store_true", help="离线回放 frontend/src/fixtures")
    parser.add_argument("--run", type=Path, help="真实会话的存档目录")
    parser.add_argument("--idle", action="store_true", help="不预载会话，等前端 generate/load_save")
    parser.add_argument("--checkpoint")
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args()
    forwarded = ["--port", str(args.port)]
    if args.run:
        forwarded += ["--run", str(args.run)]
        if args.checkpoint:
            forwarded += ["--checkpoint", args.checkpoint]
    elif args.idle:
        forwarded.append("--idle")
    else:
        forwarded.append("--fixtures")
    print(f"[slay-web] 后端 pid={__import__('os').getpid()}")
    return server.main(forwarded)


if __name__ == "__main__":
    sys.exit(main())
