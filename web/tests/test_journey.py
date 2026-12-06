"""L2：真 generation_options() + generate_run() 产出 run 目录；读档只做清单与校验。

生成走的是桌面版同一条链（slay_launcher.generate_run 起两个本地生成器子进程），
只把 runs_root 指到临时目录；seed=1 是本机验证过能通过 AP 可达性检查的种子。
"""
from __future__ import annotations

import importlib.util
import json
import logging
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _support
from _support import ROOT

RUNTIME = ROOT / "Runtime" / "Archipelago"
for _path in (str(RUNTIME), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from slay_web.actions import journey  # noqa: E402


def request(**overrides):
    data = {
        "version": 1,
        "mode": "adventure",
        "preset": 2,
        "custom": None,
        "seed": "1",
        "races": ["terran", "zerg", "protoss"],
        "commander": "raynor",
        "choices": 4,
        "player": "L2 测试",
        "name": "L2 旅程",
    }
    data.update(overrides)
    return data


class RunDirCases:
    """mixin：每个用例一个临时 runs_root；runs_root 是 slay_launcher 的模块级函数。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        from worlds.sc2 import slay_launcher

        self.launcher = slay_launcher
        patch = mock.patch.object(slay_launcher, "runs_root", lambda: self.root)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def fake_run(self, name, save_name="手工旅程"):
        run = self.root / name
        run.mkdir()
        (run / "run.json").write_text("{}", "utf-8")
        (run / "seed.zip").write_bytes(b"")
        (run / "manifest.json").write_text(
            json.dumps({"save_name": save_name, "game_mode": "adventure"}, ensure_ascii=False), "utf-8"
        )
        return run

class LoadTest(RunDirCases, unittest.TestCase):
    def test_load_by_name_and_by_dir(self):
        run = self.fake_run("0123456789abcdef")
        self.assertEqual(journey.resolve({"name": "0123456789abcdef"}), run.resolve())
        self.assertEqual(journey.resolve({"dir": str(run)}), run.resolve())
        self.assertEqual(journey.list_saves()[0]["name"], run.name)
        self.assertEqual(journey.list_saves()[0]["save_name"], "手工旅程")

    def test_missing_name_and_dir_are_refused(self):
        with self.assertRaises(journey.JourneyError) as ctx:
            journey.resolve({"name": "nope"})
        self.assertIn("不存在", str(ctx.exception))
        with self.assertRaises(journey.JourneyError) as ctx:
            journey.resolve({"dir": str(self.root / "nope")})
        self.assertIn("不存在", str(ctx.exception))

    def test_incomplete_dir_is_refused(self):
        run = self.fake_run("broken")
        (run / "seed.zip").unlink()
        with self.assertRaises(journey.JourneyError) as ctx:
            journey.resolve({"dir": str(run)})
        self.assertIn("完整", str(ctx.exception))

    def test_name_must_not_escape_the_runs_root(self):
        for name in ("../x", "a/b", "", "."):
            with self.assertRaises(journey.JourneyError):
                journey.resolve({"name": name})

    def test_payload_must_name_one_target(self):
        with self.assertRaises(journey.JourneyError):
            journey.resolve({})
        with self.assertRaises(journey.JourneyError):
            journey.resolve({"name": "a", "dir": str(self.root)})


class RealGenerationTest(RunDirCases, unittest.TestCase):
    def test_invalid_request_is_refused_before_generating(self):
        with self.assertRaises(journey.JourneyError) as ctx:
            journey.generate({"version": 1})
        self.assertEqual(str(ctx.exception), "旅程配置无效。")
        with self.assertRaises(journey.JourneyError) as ctx:
            journey.generate(request(mode="bogus"))
        self.assertIn("模式", str(ctx.exception))
        self.assertEqual(list(self.root.iterdir()), [], "拒绝必须发生在生成之前")

    def test_generation_writes_a_complete_run_and_lists_it(self):
        if importlib.util.find_spec("yaml") is None:
            self.skipTest("需要 PyYAML；请用 Runtime/Python 跑测试")
        run = journey.generate(request())
        self.assertEqual(run.parent, self.root.resolve())
        for name in ("run.json", "seed.zip", "manifest.json", "player.yaml"):
            self.assertTrue((run / name).is_file(), f"生成的 run 缺 {name}")
        manifest = json.loads((run / "manifest.json").read_text("utf-8"))
        self.assertEqual(manifest["save_name"], "L2 旅程")
        self.assertEqual(manifest["run_id"], run.name)
        rows = journey.list_saves()
        self.assertEqual([row["name"] for row in rows], [run.name])
        self.assertEqual(journey.resolve({"name": run.name}), run)

    def test_duplicate_save_name_is_refused_without_overwriting(self):
        if importlib.util.find_spec("yaml") is None:
            self.skipTest("需要 PyYAML；请用 Runtime/Python 跑测试")
        run = journey.generate(request())
        manifest = (run / "manifest.json").read_bytes()
        with self.assertRaises(journey.JourneyError) as ctx:
            journey.generate(request(seed="2"))
        self.assertIn("同名", str(ctx.exception))
        self.assertEqual((run / "manifest.json").read_bytes(), manifest)
        self.assertEqual([path.name for path in self.root.iterdir()], [run.name])


class FailureMessageTest(unittest.TestCase):
    """生成器失败要把原因和日志尾部带成一句人话（不静默重试）。"""

    def setUp(self):
        self.launcher = SimpleNamespace(list_runs=lambda: [])
        self.fake_generate = SimpleNamespace(
            generation_options=lambda request: {"save_name": "", "player_name": "p"}
        )

    def _fail_with(self, failure: Exception):
        def fake_run(options):
            logging.getLogger("Client").error("[Generator] 生成器输出尾部")
            raise failure

        with mock.patch.dict(sys.modules, {"generate": self.fake_generate}), \
                mock.patch.object(journey, "_launcher", lambda: self.launcher), \
                mock.patch.object(journey, "_generate_run", fake_run):
            return journey.generate({"version": 1})

    def test_failure_reason_and_tail_reach_the_player(self):
        with self.assertRaises(journey.JourneyError) as ctx:
            self._fail_with(RuntimeError("Generate.py exited with code 1"))
        text = str(ctx.exception)
        self.assertIn("生成旅程失败", text)
        self.assertIn("Generate.py exited with code 1", text)
        self.assertIn("生成器输出尾部", text)

    def test_an_existing_run_id_is_reported_as_a_duplicate(self):
        with self.assertRaises(journey.JourneyError) as ctx:
            self._fail_with(RuntimeError("Run abc already exists. Load that run instead of overwriting it."))
        self.assertIn("已经生成过", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
