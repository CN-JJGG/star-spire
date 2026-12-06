#!/usr/bin/env python3
"""把本机资产与本仓库源码打进一个弥音启动器可导入的战役包（.7z）。

用法：
    python scripts/build_package.py --assets "D:/.../未合并新版资产" --out dist/star-spire-1.3.0.7z

资产（Maps/、Mods/）不随仓库分发，必须由调用方提供；脚本只做组装，不修改资产。
"""
from __future__ import annotations

import argparse, json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "payload"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", type=Path, required=True, help="含 Maps/ 与 Mods/ 的资产目录")
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "star-spire.7z")
    ap.add_argument("--sevenzip", default="7z", help="7z 可执行文件（启动器内嵌的那份即可）")
    a = ap.parse_args()

    meta = json.loads((ROOT / "metadata.json").read_text(encoding="utf-8"))
    stage = Path(tempfile.mkdtemp(prefix="star-spire-"))
    try:
        shutil.copy2(ROOT / "metadata.json", stage / "metadata.json")
        for name in ("Maps", "Mods"):
            src = a.assets / name
            if not src.is_dir():
                print(f"缺少 {src}（资产不随仓库分发，请用 --assets 指定）", file=sys.stderr)
                return 2
            shutil.copytree(src, stage / name)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        if a.out.exists():
            a.out.unlink()
        cmd = [a.sevenzip, "a", str(a.out), "./*", "-mx=5", "-bso0", "-bsp0"]
        print("+", " ".join(cmd))
        return subprocess.call(cmd, cwd=stage)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
