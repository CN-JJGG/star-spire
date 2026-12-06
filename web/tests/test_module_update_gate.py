"""回归：ModuleUpdate 的 pip 前置检查在 Web（无 tty）下必须被关掉。

背景（2026-12 实测，见 web/docs/testing.md「ModuleUpdate gate」）：
Generate.py:18 与 CommonClient.py:15 都会调 ModuleUpdate.update()（ModuleUpdate.py:86-153），
它逐条 pkg_resources.require() Runtime/Archipelago/requirements.txt。本机 site-packages 没有
cython==3.2.4，于是命中 :152 的 confirm() -> input()：

  * stdin 是 /dev/null            -> EOFError，退出码 1
  * stdin 是活管道（会话/后端子进程）-> 永久挂住，一帧都不发（实测 10s 无进展）
  * 真喂了回车                    -> pip install -r ...，联网到 pypi

关掉它只用引擎自带的开关 SKIP_REQUIREMENTS_UPDATE（ModuleUpdate.py:20-25），不改 Runtime 一行。
这个文件守三件事：
  1. 带开关时 update() 不读 stdin、不开 socket、不起子进程（= 不装包、不联网）；
  2. 不带开关时它确实会问（同一个探针换 env 就能复现），所以上面那条不是空断言；
  3. 两条真链路都把这个开关带上：会话子进程（session_proc.environment()）与
     生成子进程（actions/journey.py 在调生成器之前 setdefault）。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _support  # noqa: F401
from slay_web import paths, session_proc
from slay_web.actions import journey

SWITCH = "SKIP_REQUIREMENTS_UPDATE"

# 探针在**独立解释器**里跑：ModuleUpdate 的 _skip_update 是 import 时求值的，
# 在测试进程里 import 一次就定死了，换 env 不生效。
PROBE = r'''
import builtins, json, os, socket, subprocess, sys

AP, BOGUS = sys.argv[1], sys.argv[2]
hits = {"input": 0, "socket": 0, "popen": 0}

_orig_input = builtins.input
def _input(prompt=""):
    hits["input"] += 1
    return _orig_input(prompt)
builtins.input = _input

_orig_socket = socket.socket
class _Socket(_orig_socket):
    def __init__(self, *a, **k):
        hits["socket"] += 1
        super().__init__(*a, **k)
socket.socket = _Socket

_orig_popen = subprocess.Popen
class _Popen(_orig_popen):
    def __init__(self, *a, **k):
        hits["popen"] += 1
        super().__init__(*a, **k)
subprocess.Popen = _Popen

sys.path.insert(0, AP)
import ModuleUpdate

report = {"skip_update": bool(ModuleUpdate._skip_update),
          "update_ran_before": bool(ModuleUpdate.update_ran),
          "error": ""}
# 保证「不带开关」那一支一定有不满意的依赖，不做「本机恰好装了 Cython 就静默通过」的测试。
ModuleUpdate.requirements_files.add(BOGUS)
try:
    ModuleUpdate.update()
except BaseException as exc:
    report["error"] = type(exc).__name__ + ": " + str(exc)[:160]
report.update(hits=hits, update_ran_after=bool(ModuleUpdate.update_ran))
print("GATE_REPORT " + json.dumps(report, ensure_ascii=False), flush=True)
sys.exit(0 if not report["error"] else 3)
'''


def _python() -> str:
    return str(paths.PYTHON) if paths.PYTHON.is_file() else sys.executable


def run_gate(*, skip: bool) -> dict:
    """在真解释器里跑一次 ModuleUpdate.update()，返回探针报告。"""
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "probe.py"
        probe.write_text(PROBE, "utf-8")
        bogus = Path(tmp) / "bogus-requirements.txt"
        bogus.write_text("slay-no-such-distribution==9.9.9\n", "utf-8")
        env = {k: v for k, v in os.environ.items() if k != SWITCH}
        if skip:
            env[SWITCH] = "1"
        proc = subprocess.run(
            [_python(), "-X", "utf8", str(probe), str(paths.RUNTIME), str(bogus)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", env=env, timeout=120,
        )
    # confirm() 的提示不带换行（ModuleUpdate.py:64 的 input(f"\n{msg}")），报告会紧跟在同一行后面。
    at = proc.stdout.find("GATE_REPORT ")
    assert at >= 0, f"探针没有产出报告；stdout={proc.stdout!r} stderr={proc.stderr[-800:]!r}"
    report = json.loads(proc.stdout[at + len("GATE_REPORT "):].splitlines()[0])
    report["code"] = proc.returncode
    report["stdout"] = proc.stdout
    return report


class ModuleUpdateGateTest(unittest.TestCase):
    """1 + 2：开关真的关住了 gate，且不带开关时 gate 确实是开着的。"""

    def test_switch_makes_update_inert(self) -> None:
        r = run_gate(skip=True)
        self.assertTrue(r["skip_update"], f"带 {SWITCH}=1 时 _skip_update 应为 True：{r}")
        self.assertTrue(r["update_ran_before"], "带开关时 update_ran 应在 import 时就是 True")
        self.assertEqual(r["error"], "", f"带开关时 update() 不该抛错：{r}")
        self.assertEqual(r["code"], 0, f"带开关时进程应正常退出：{r}")
        hits = r["hits"]
        self.assertEqual(hits["input"], 0, f"带开关还去读 stdin 了：{hits}")
        self.assertEqual(hits["socket"], 0, f"带开关还开了 socket（=要联网）：{hits}")
        self.assertEqual(hits["popen"], 0, f"带开关还起了子进程（=要 pip install）：{hits}")

    def test_without_switch_the_gate_asks_and_dies(self) -> None:
        r = run_gate(skip=False)
        self.assertFalse(r["skip_update"], f"不带 {SWITCH} 时 _skip_update 应为 False：{r}")
        self.assertGreater(r["hits"]["input"], 0, f"不带开关却没问「press enter to install it」：{r}")
        self.assertIn("EOFError", r["error"], f"无 tty 时应是 EOFError（有管道就是永久挂住）：{r}")
        self.assertNotEqual(r["code"], 0, f"无 tty 时进程应以非零码退出：{r}")
        self.assertEqual(r["hits"]["popen"], 0, f"EOF 前不该已经跑过 pip：{r}")


class SwitchIsWiredTest(unittest.TestCase):
    """3：两条真链路都把它带上，否则上面的测试只是证明「开关能用」。"""

    def test_session_child_env_carries_the_switch(self) -> None:
        with mock.patch.dict(os.environ, {SWITCH: ""}, clear=False):
            os.environ.pop(SWITCH, None)
            env = session_proc.environment()
        self.assertEqual(env.get(SWITCH), "1",
                         "session_proc.environment() 是会话子进程的唯一环境源，见 session_proc.py:40-49")

    def test_generate_sets_the_switch_before_calling_the_generator(self) -> None:
        seen: dict = {}

        def fake_generate_run(options):
            seen["env"] = os.environ.get(SWITCH)
            seen["options"] = options
            return Path(self.tmp.name), {}

        fake_generate = SimpleNamespace(
            generation_options=lambda request: {"save_name": "", "player_name": "p"})
        launcher = SimpleNamespace(list_runs=lambda: [])
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(sys.modules, {"generate": fake_generate}), \
                mock.patch.object(journey, "_launcher", lambda: launcher), \
                mock.patch.object(journey, "_generate_run", fake_generate_run), \
                mock.patch.dict(os.environ, {SWITCH: ""}, clear=False):
            os.environ.pop(SWITCH, None)
            journey.generate({"version": 1})

        # 生成器是 _run_streamed 起的子进程（slay_launcher.py:316-356，Popen 不传 env=），
        # 所以它看到的就是父进程这一刻的 os.environ —— 必须在调它之前就设好。
        self.assertEqual(seen.get("env"), "1",
                         "actions/journey.py 必须在 _generate_run() 之前设上 " + SWITCH)


if __name__ == "__main__":
    unittest.main()
