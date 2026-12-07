#!/usr/bin/env python3
"""把 server fixture 里的图标名对齐到真实图集。

fixture 是照着 session.py 的字段形状手造的，图标名直接用了游戏内部 id
（btn-unit-firebat / btn-upgrade-terran-armorlevel1 之类），而真图集里是
btn-unit-terran-firebat / btn-upgrade-terran-infantryarmorlevel1。
这里按「精确 → 加种族前缀 → 模糊最相近 → 同类兜底」的顺序改写，改不动的打印出来。
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "server" / "slay_web" / "fixtures" / "session.jsonl"
ICONS = ROOT / "apps" / "web" / "public" / "assets" / "icons"
# 两种写法都要管：`/assets/icons/x.png` 与裸名字 `x.png`（后者由屏幕自己补前缀）
PATTERN = re.compile(r'"/assets/icons/([^"]+)"')
BARE = re.compile(r'("icon"\s*:\s*")(?!/)([^"/][^"]*\.png)(")')
RACES = ("terran", "zerg", "protoss")


def resolve(name: str, available: set[str]) -> str | None:
    if name in available:
        return name
    stem = name[:-4] if name.endswith(".png") else name
    # btn-unit-firebat -> btn-unit-terran-firebat
    for race in RACES:
        for prefix in ("btn-unit-", "btn-upgrade-", "btn-ability-"):
            if stem.startswith(prefix) and f"{prefix}{race}-" not in stem:
                cand = f"{prefix}{race}-{stem[len(prefix):]}.png"
                if cand in available:
                    return cand
    # 模糊：同前缀里最相近的一批
    same = [f for f in available if f.startswith(stem.split("-")[0] + "-" + stem.split("-")[1])] if "-" in stem else []
    pool = same or list(available)
    hits = difflib.get_close_matches(name, pool, n=1, cutoff=0.72)
    if hits:
        return hits[0]
    # 同类兜底
    for fam in ("btn-unit-terran-marine.png", "btn-upgrade-terran-infantryarmorlevel1.png", "btn-ability-terran-stimpack.png"):
        if fam in available:
            return fam
    return None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    available = {p.name for p in ICONS.glob("*.png")}
    if not available:
        print(f"MISS  图集目录没有 png：{ICONS}")
        return 1
    lines = [l for l in FIXTURE.read_text(encoding="utf-8").splitlines() if l.strip()]
    mapping: dict[str, str] = {}
    out = []
    for line in lines:
        def sub(m: re.Match[str]) -> str:
            raw = m.group(1)
            if raw not in mapping:
                hit = resolve(raw, available)
                mapping[raw] = hit or raw
            return f'"/assets/icons/{mapping[raw]}"'
        line = PATTERN.sub(sub, line)

        def sub_bare(m: re.Match[str]) -> str:
            raw = m.group(2)
            if raw not in mapping:
                mapping[raw] = resolve(raw, available) or raw
            # 屏幕自己会补 assets/icons/ 前缀，这里只留文件名
            return f'{m.group(1)}{mapping[raw]}{m.group(3)}'

        out.append(BARE.sub(sub_bare, line))
    FIXTURE.write_text("\n".join(out) + "\n", encoding="utf-8")
    for src, dst in sorted(mapping.items()):
        mark = "OK  " if src == dst else "FIX "
        print(f"{mark} {src} -> {dst}")
    missing = [s for s, d in mapping.items() if s == d and s not in available]
    print(f"共 {len(mapping)} 个图标，{len(mapping) - len(missing)} 个已对齐")
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
