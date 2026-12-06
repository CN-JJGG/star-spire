"""L3：真起会话子进程（entry.py → runpy session.py），验证协议通道与导入链。

不启动 SC2：给一个不存在的存档目录，session.py 会在 argv 校验处失败，
并按协议吐出 {"event": "error", …}。这仍然是真子进程 + 真导入链 + 真 stdout 协议通道。
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from slay_web import session_proc  # noqa: E402
from slay_web.paths import ROOT, RUNTIME  # noqa: E402


class SessionBootTest(unittest.TestCase):
    """真入口链：脚本存在、能起、能按协议说话、不把 Kivy 拖进来。"""

    @classmethod
    def setUpClass(cls) -> None:
        missing = ROOT / "_no_such_run_dir_for_boot_test_"
        cls.proc = subprocess.run(
            session_proc.command(missing, None),
            cwd=str(RUNTIME),
            env=session_proc.environment(),
            capture_output=True,
            text=True,
            # 子进程按 PYTHONIOENCODING=utf-8 写 stderr；不指定编码会按 cp936 解，中文路径会把 stderr 解成 None。
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )

    def test_entry_script_exists(self) -> None:
        self.assertTrue(session_proc.ENTRY.is_file(), "entry.py 必须存在（入口链第一环）")

    def test_emits_protocol_error_frame(self) -> None:
        frames = [json.loads(line) for line in self.proc.stdout.splitlines() if line.strip().startswith("{")]
        self.assertTrue(frames, f"stdout 上没有 JSON 帧；stderr 尾部：{self.proc.stderr[-800:]}")
        self.assertEqual(frames[0].get("event"), "error", f"首帧应为 error，实际 {frames[0]}")

    def test_fails_fast_on_missing_run_dir(self) -> None:
        self.assertNotEqual(self.proc.returncode, 0, "不存在的存档目录必须非零退出")

    def test_does_not_import_kivy(self) -> None:
        noise = [line for line in (self.proc.stdout + self.proc.stderr).splitlines()
                 if "[Window" in line or "[Audio" in line]
        self.assertEqual(noise, [], f"入口链不应初始化 Kivy：{noise[:3]}")


if __name__ == "__main__":
    unittest.main(verbosity=2)