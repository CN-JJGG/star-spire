"""测试共用：定位项目路径，把 web/backend 放进 sys.path。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
BACKEND = WEB / "backend"
CHECK_PROTOCOL = WEB / "scripts" / "check-protocol.py"
CHECK_FIXTURES = WEB / "scripts" / "check-fixtures.py"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
# app/ 与引擎放在后面：插到最前会让 Runtime/Archipelago 的模块抢先解析同名依赖。
for _p in (ROOT / "app", ROOT / "assets", ROOT / "Runtime" / "Archipelago"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))


def load_check_protocol():
    """check-protocol.py 不是包，按文件加载以复用它的 TS 解析函数。"""
    spec = importlib.util.spec_from_file_location("check_protocol", CHECK_PROTOCOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_check_fixtures():
    """check-fixtures.py 不是包，按文件加载以复用它的 emit 源码扫描。"""
    spec = importlib.util.spec_from_file_location("check_fixtures", CHECK_FIXTURES)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
