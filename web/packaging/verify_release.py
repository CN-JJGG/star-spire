"""发布运行时验收：用 release 自带的解释器跑「进事件房间」的最小路径。

  python -X utf8 web/packaging/verify_release.py     # 先跑 build_release.py

复用 web/tests/test_kivy_free.py 的 GUARD（桩规则 + 桩上下文 + kivy 导入拦截器），
只把解释器与后端目录换成发布目录里的那份 —— 证明**运行时里没有 kivy** 时这条路径照样通。
末行 RELEASE_KIVY_FREE_OK。资源（Runtime/Archipelago）不复制，按安装根的相对路径用。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]            # web/packaging/verify_release.py -> 星际尖塔重构版/
RELEASE = ROOT / "web" / "_build" / "release"
PYTHON = RELEASE / "Runtime" / "Python" / "python.exe"
BACKEND = RELEASE / "web" / "backend"
RUNTIME = ROOT / "Runtime" / "Archipelago"            # 发行物不带资源，用安装根里的

sys.path.insert(0, str(ROOT / "web" / "tests"))
from test_kivy_free import GUARD  # noqa: E402  同一个 guard，不抄第二份

ABSENT = """
import importlib.util, sys
print("python", sys.version.split()[0])
for name in ("kivy", "kivymd", "kivy_deps"):
    assert importlib.util.find_spec(name) is None, name + " 还在运行时里"
print("KIVY_ABSENT_OK")
"""


def run(code: str, title: str) -> tuple[bool, str]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONNOUSERSITE="1",
               PYTHONDONTWRITEBYTECODE="1")           # 别把 .pyc 落进产物（体积账会变）
    env.pop("KIVY_HOME", None)                        # 玩家的 kivy 配置目录别影响结论
    env.pop("PYTHONPATH", None)
    proc = subprocess.run([str(PYTHON), "-X", "utf8", "-s", "-c", code], cwd=str(RELEASE), env=env,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)
    out = (proc.stdout + proc.stderr).strip()
    print(f"--- {title}（exit={proc.returncode}）---")
    print(out)
    return proc.returncode == 0, out


def main() -> int:
    if not PYTHON.is_file():
        print(f"发布目录还没组装：{PYTHON} 不存在（先跑 build_release.py）")
        return 1
    # 便携运行时带 python313._pth：PYTHONPATH 会被忽略，路径只能自己塞进 sys.path
    prelude = "import sys\nsys.path[:0] = [%s]\n" % ", ".join(
        json.dumps(str(path)) for path in (RUNTIME, ROOT, BACKEND))

    print(f"RELEASE {RELEASE}")
    ok_absent, absent = run(ABSENT, "运行时里有没有 kivy")
    ok_room, room = run(prelude + GUARD, "进事件房间（choose 分支）")
    ok = ok_absent and ok_room and "KIVY_GUARD_OK" in room
    print(f"MEASURED_AT {datetime.now().astimezone().isoformat(timespec='seconds')}")
    if not ok:
        print("RELEASE_KIVY_FREE_FAILED 见上面两段输出")
        return 1
    print(f"RELEASE_KIVY_FREE_OK python={absent.splitlines()[0].split()[1]} "
          f"backend={BACKEND.relative_to(RELEASE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
