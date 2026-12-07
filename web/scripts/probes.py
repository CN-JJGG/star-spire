"""探针 runner：把 web/tests/*_probe.py 收成一条命令，汇总 PASS/FAIL/SKIP 与耗时。

后端由谁起（逐个读源码确认，2026-12）：
  * nav_back / home_sheets / commander / nav_scan / state_matrix 各自 Popen dev.py
    （--idle 或 --fixtures），idle_actions_probe 用 -c 起 server.main；
  * 6 个探针都不收 --port，所以默认不替它们起后端。表里 backend 写成 "fixtures"/"idle"
    的探针才会由 runner 起 dev.py --fixtures --port 0，读 SLAY_WEB_READY 的端口再用
    --port 传给探针（当前没有这种探针，留给以后收外部后端的）。
依赖探测不到的记 SKIP 并写明原因：探针文件不在、没有前端构建产物、找不到 Chrome/Edge、
解释器缺 aiohttp/websockets。

用法（web/ 下）：
  ../Runtime/Python/python.exe -X utf8 scripts/probes.py
  ../Runtime/Python/python.exe -X utf8 scripts/probes.py --list
  ../Runtime/Python/python.exe -X utf8 scripts/probes.py --only nav_scan,state_matrix
  ../Runtime/Python/python.exe -X utf8 scripts/probes.py --only commander -v
末行固定 `PROBES_OK n/m`（n = PASS，m = 真跑的条数，SKIP 不计）。
退出码：0 = 没有 FAIL/超时；1 = 有；2 = --only 没匹配到探针。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
TESTS = WEB / "tests"
DIST_INDEX = WEB / "frontend" / "dist" / "index.html"
RUNTIME_PY = WEB.parent / "Runtime" / "Python" / "python.exe"
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# (名字, 依赖, 超时秒, 后端, 说明)
# 依赖：browser = 要前端构建产物 + Chrome/Edge；ws = 只要后端依赖（aiohttp/websockets）。
# 后端：self = 探针自己起 dev.py；其它值是 runner 起 --<该值> 后端并把 --port 传进去。
PROBES = (
    ("nav_back", "browser", 240, "self", "开始冒险 → 选角色 → 返回，不停在「等待后端快照…」"),
    ("home_sheets", "browser", 240, "self", "主菜单两张弹窗（更新日志 / 语言）不落到设置页"),
    ("idle_actions", "ws", 480, "self", "idle 下 53 个 action 的回声契约（默认只走 WS，不开浏览器）"),
    ("commander", "browser", 480, "self", "?screen=commander 深链 / 三个页签 / 返回 / 下一步入口"),
    ("nav_scan", "browser", 600, "self", "导航路径全走一遍，输出 PASS/FAIL 表"),
    ("state_matrix", "browser", 1900, "self", "可达状态 × 可点按钮的交互矩阵（自限 1800s 预算）"),
)


def interpreter() -> str:
    """项目自带运行时优先：它一定有 aiohttp/websockets（同 e2e.py 的规矩）。"""
    return str(RUNTIME_PY) if RUNTIME_PY.is_file() else sys.executable


def probe_path(name: str) -> Path:
    return TESTS / f"{name}_probe.py"


def kill_tree(proc: subprocess.Popen) -> None:
    """Windows 上整棵收掉（探针会留 Chrome / dev.py 子进程）。"""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=CREATE_NO_WINDOW)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def preflight(py: str) -> str | None:
    """一次查清解释器依赖；返回阻塞原因，None = 可以跑。"""
    try:
        proc = subprocess.run([py, "-B", "-X", "utf8", "-c", "import aiohttp, websockets"],
                              capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "解释器跑不起来：%s" % exc
    if proc.returncode:
        return "解释器缺 aiohttp/websockets：改用 Runtime/Python/python.exe 跑本脚本"
    return None


def browser(py: str) -> str | None:
    """复用 e2e.browser()（Chrome → Edge(x86) → Edge）；子进程里问，避免 import 时的 execv 副作用。"""
    code = "import sys;sys.path.insert(0,%r);import e2e;print(e2e.browser())" % str(WEB / "scripts")
    try:
        proc = subprocess.run([py, "-B", "-X", "utf8", "-c", code], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = (proc.stdout or "").strip()
    return found if proc.returncode == 0 and found else None


def skip_reason(name: str, needs: str, browser_exe: str | None) -> str | None:
    if not probe_path(name).is_file():
        return "探针文件不存在：%s" % probe_path(name).relative_to(WEB).as_posix()
    if needs == "browser":
        if not DIST_INDEX.is_file():
            return "没有前端构建产物（pnpm -C web/frontend build）"
        if not browser_exe:
            return "找不到 Chrome/Edge（e2e.browser）"
    return None


def start_backend(py: str, mode: str) -> tuple[subprocess.Popen, int]:
    """dev.py --<mode> --port 0，从 SLAY_WEB_READY 读实际端口（server.py:250）。"""
    proc = subprocess.Popen(
        [py, "-B", "-X", "utf8", str(WEB / "scripts" / "dev.py"), "--" + mode, "--port", "0"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW)
    end = time.time() + 60
    while time.time() < end:
        line = proc.stdout.readline()          # 后端卡死时这里也会卡，但只影响自起后端的那几个探针
        match = re.search(r"SLAY_WEB_READY (\{.*\})", line or "")
        if match:
            return proc, int(json.loads(match.group(1))["port"])
        if not line and proc.poll() is not None:
            break
    kill_tree(proc)
    raise RuntimeError("后端没打印 SLAY_WEB_READY（--%s --port 0）" % mode)


def run_probe(py: str, name: str, timeout: int, extra: list[str]) -> tuple[int | None, str, float]:
    started = time.time()
    proc = subprocess.Popen(
        [py, "-B", "-X", "utf8", str(probe_path(name)), *extra],
        cwd=str(WEB), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW)
    try:
        output = proc.communicate(timeout=timeout)[0]
        code = proc.returncode
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        output = proc.communicate()[0]
        code = None
    return code, output or "", time.time() - started


def last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else "（没有输出）"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="探针 runner：逐个跑 web/tests/*_probe.py")
    parser.add_argument("--only", action="append", metavar="NAME",
                        help="只跑名字含该关键字的探针（逗号分隔，可重复）")
    parser.add_argument("--list", action="store_true", help="列出探针与依赖状态，不跑")
    parser.add_argument("-v", "--verbose", action="store_true", help="打印每个探针的完整输出")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    picks = [word.strip() for item in (args.only or [])
             for word in item.split(",") if word.strip()]
    chosen = [probe for probe in PROBES
              if not picks or any(word.lower() in probe[0] for word in picks)]
    if picks and not chosen:
        print("没有匹配的探针：%s（可用：%s）" % (", ".join(picks),
                                             " ".join(probe[0] for probe in PROBES)))
        return 2

    py = interpreter()
    blocked = preflight(py)
    browser_exe = None
    if not blocked and any(probe[1] == "browser" for probe in chosen):
        browser_exe = browser(py)

    if args.list:
        print("python  : %s" % py)
        print("web     : %s" % WEB)
        print("浏览器  : %s" % (browser_exe or "（无）"))
        print("前端产物: %s" % (DIST_INDEX if DIST_INDEX.is_file() else "（无 dist）"))
        if blocked:
            print("阻塞    : %s" % blocked)
        print("")
        print("%-13s %-8s %-6s %6s  %s" % ("探针", "依赖", "后端", "超时", "说明"))
        for name, needs, timeout, backend, note in chosen:
            reason = blocked or skip_reason(name, needs, browser_exe)
            print("%-13s %-8s %-6s %5ss  %s%s" % (
                name, needs, "自起" if backend == "self" else backend, timeout, note,
                "" if not reason else "  [SKIP: %s]" % reason))
        return 0

    print("python  : %s" % py)
    print("web     : %s" % WEB)
    print("浏览器  : %s" % (browser_exe or "（无）"))
    print("")

    passed = failed = skipped = 0
    started = time.time()
    for name, needs, timeout, backend, note in chosen:
        reason = blocked or skip_reason(name, needs, browser_exe)
        if reason:
            skipped += 1
            print("[SKIP] %-12s %s" % (name, reason))
            continue
        extra: list[str] = []
        server = None
        try:
            if backend != "self":
                server, port = start_backend(py, backend)
                extra = ["--port", str(port)]
            code, output, cost = run_probe(py, name, timeout, extra)
        except Exception as exc:                       # 一条起不来不该把整轮带下去
            code, output, cost = None, "runner 异常：%s" % exc, 0.0
        finally:
            if server is not None:
                kill_tree(server)
        ok = code == 0
        passed += 1 if ok else 0
        failed += 0 if ok else 1
        print("[%s] %-12s %6.1fs  %s" % (
            "PASS" if ok else "FAIL", name, cost,
            "超时（%ds）" % timeout if code is None else last_line(output)))
        if args.verbose or not ok:
            for line in output.rstrip().splitlines()[-30:]:
                print("       " + line)

    total = passed + failed
    print("")
    print("合计 %d 条：PASS %d，FAIL %d，SKIP %d（%.1fs）" % (
        total + skipped, passed, failed, skipped, time.time() - started))
    print("PROBES_OK %d/%d" % (passed, total))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
