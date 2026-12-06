"""瘦身自检探针：在目标运行时里逐项 import，把失败（含缺哪个模块）按名字报出来。

用法：python -X utf8 -s _import_probe.py <web/backend 目录> aiohttp websockets ...

为什么要自己往 sys.path 里插：便携运行时带 python313._pth，**PYTHONPATH 会被忽略**
（实测：设了 PYTHONPATH 仍然 ModuleNotFoundError）。所以探针既读 PYTHONPATH 的账，
也自己插一次目录，并把「PYTHONPATH 是否真的生效」如实报出来。
"""
from __future__ import annotations

import json
import os
import sys


def main(argv: list[str]) -> int:
    backend = argv[1] if len(argv) > 1 else ""
    wanted = argv[2:]
    honored = bool(backend) and any(
        p and os.path.normcase(os.path.abspath(p)) == os.path.normcase(os.path.abspath(backend))
        for p in sys.path
    )
    if backend and not honored:
        sys.path.insert(0, backend)

    failed = []
    for name in wanted:
        try:
            __import__(name)
        except Exception as exc:                       # 探针的活儿就是把任何失败变成一行
            failed.append({
                "module": name,
                "missing": getattr(exc, "name", None) or name,
                "error": f"{type(exc).__name__}: {exc}",
            })

    seen, total = set(), 0
    for module in list(sys.modules.values()):           # 估 PyInstaller 会带走多少
        path = getattr(module, "__file__", None)
        if not path or path in seen:
            continue
        seen.add(path)
        try:
            total += os.path.getsize(path)
        except OSError:
            pass

    print("IMPORT_PROBE " + json.dumps({
        "python": sys.version.split()[0],
        "pythonpath_honored": honored,
        "modules": wanted,
        "failed": failed,
        "module_files": len(seen),
        "module_bytes": total,
    }, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
