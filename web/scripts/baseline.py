"""视觉回归基线：按固定清单批量截图到 dev/shots/baseline/。

dist 变更后必须重跑：
  python web/scripts/baseline.py --update
单屏比对：
  python web/scripts/shot.py --check --panel shop --out dev/shots/_tmp.png
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
SHOT = WEB / "scripts" / "shot.py"
OUT = ROOT / "dev" / "shots" / "baseline"

# (名字, shot.py 参数)。名字就是 <名字>.png，--check 按它找基线。
SHOTS = (
    ("route", ["--screen", "route"]),        # 默认基底屏，显式写出来免得依赖 URL 缺省
    ("home", ["--screen", "home"]),
    ("setup", ["--screen", "setup"]),
    ("settings", ["--screen", "settings"]),
    ("shop", ["--panel", "shop"]),
    ("inventory", ["--panel", "inventory"]),
    ("console", ["--panel", "console"]),
    ("facility", ["--panel", "facility"]),
    ("briefing", ["--panel", "briefing"]),
    ("choices", ["--panel", "choices"]),
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--update", action="store_true", help="重截并写入基线（dist 变更后必跑）")
    parser.add_argument("--check", action="store_true", help="重截并与现有基线比对像素差")
    args = parser.parse_args()
    if args.update == args.check:
        parser.error("二选一：--update 或 --check")

    # --check 的截图不能写回基线目录，否则就是拿基线和自己比。
    folder = OUT if args.update else ROOT / "dev" / "shots" / "_check"
    folder.mkdir(parents=True, exist_ok=True)
    failed = []
    for name, flags in SHOTS:
        # --freeze：home 的行星无限旋转，不冻结截图相位随机，基线会飘。
        cmd = [sys.executable, "-X", "utf8", str(SHOT), *flags, "--freeze",
               "--out", str(folder / f"{name}.png")]
        code = subprocess.run(cmd + (["--check"] if args.check else [])).returncode
        print(f"[baseline] {name}: {'ok' if code == 0 else f'FAILED({code})'}")
        if code:
            failed.append(name)
    print(f"[baseline] {len(SHOTS) - len(failed)}/{len(SHOTS)} 张，目录 {folder}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
