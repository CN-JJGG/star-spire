"""L3 探针（手工跑，不进 unittest）：证明 entry.py 把 --developer-play 原样交给 session.py，
练习分支（session.py:100-102）真的执行。

做法与 web/backend/slay_web/actions/practice.py 完全同一套：抄三件 run 文件到临时目录、
写 practice.json、用同一个解释器与同一个入口脚本起子会话。区别只有一个：mission 故意给 0
（不在 mission_tables 里），于是 play_local 走到 starcraft_launch 就报错退出 —— **不会启动 SC2**。
如果没有这条分支，同一份 run 会先发 route 帧并一直挂住；这里一帧 route 都看不到。

用法（项目根）：
  Runtime/Python/python.exe -X utf8 web/tests/practice_probe.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
sys.path.insert(0, str(WEB / "backend"))

from slay_web import session_proc  # noqa: E402

PROBE = ROOT / "Runtime" / "Archipelago" / "SlayTheStarCraftPlayers" / "_probe_run"
LIMIT = 120.0


def main() -> int:
    if not (PROBE / "run.json").is_file():
        print("缺少探针 run 目录：%s" % PROBE)
        return 2
    folder = Path(tempfile.mkdtemp(prefix="practice-probe-"))
    try:
        for name in ("manifest.json", "run.json", "seed.zip"):
            shutil.copyfile(PROBE / name, folder / name)
        if (PROBE / "slay_state.json").is_file():
            shutil.copyfile(PROBE / "slay_state.json", folder / "slay_state.json")
        config = json.loads((folder / "run.json").read_text("utf-8"))
        config["developer_free_select"] = True
        (folder / "run.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        (folder / "practice.json").write_text(json.dumps(
            {"mission": 0, "physical": None, "windowed": True, "checked": [], "items": []}), encoding="utf-8")
        proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(session_proc.ENTRY), str(folder), "--developer-play"],
            cwd=str(ROOT / "Runtime" / "Archipelago"), env=session_proc.environment(),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        seen: list[str] = []
        deadline = time.monotonic() + LIMIT
        assert proc.stdout is not None
        try:
            while time.monotonic() < deadline:
                line = proc.stdout.readline()
                if not line:
                    break
                text = line.decode("utf-8", "replace").strip()
                try:
                    frame = json.loads(text)
                except ValueError:
                    print("LOG " + text[:200], flush=True)
                    continue
                seen.append(str(frame.get("event")))
                print("FRAME " + json.dumps(frame, ensure_ascii=False)[:300], flush=True)
                if frame.get("event") in ("error", "practice_done"):
                    break
        finally:
            if proc.stdin:
                proc.stdin.close()
            try:
                proc.wait(20)
            except subprocess.TimeoutExpired:
                proc.kill()
        print("EVENTS " + " ".join(seen), flush=True)
        if "route" in seen:
            print("PRACTICE_PROBE_FAIL 先发了 route 帧：走的不是 practice 分支")
            return 1
        if "practice_done" in seen or "error" in seen:
            print("PRACTICE_PROBE_OK 练习分支执行（未启动 SC2）")
            return 0
        print("PRACTICE_PROBE_INCONCLUSIVE 没有拿到练习分支的帧")
        return 1
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
