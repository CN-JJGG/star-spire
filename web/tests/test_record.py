"""Recorder：快照单独落盘、frames.jsonl 逐行合法；未给 --record 不建任何文件。"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
from slay_web import paths, server
from slay_web.record import Recorder


class RecorderTest(unittest.TestCase):
    def test_snapshot_written_separately_and_frames_jsonl_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            recorder = Recorder(Path(tmp))
            snapshots = sorted(paths.SNAPSHOTS)
            for index, event in enumerate(snapshots):
                recorder.write({"event": event, "seq": index})
            recorder.write({"event": "notice", "message": "普通事件"})
            recorder.close()

            for event in snapshots:
                path = Path(tmp) / f"{event}.json"
                self.assertTrue(path.is_file(), f"快照事件 {event} 应单独落盘成 {path.name}")
                self.assertEqual(json.loads(path.read_text("utf-8")), {"event": event, "seq": snapshots.index(event)},
                                 f"{path.name} 的内容应与收到的帧一致")
            self.assertFalse((Path(tmp) / "notice.json").exists(), "非快照事件不应单独落盘")

            lines = (Path(tmp) / "frames.jsonl").read_text("utf-8").splitlines()
            self.assertEqual(len(lines), len(snapshots) + 1,
                             f"frames.jsonl 应有 {len(snapshots) + 1} 行，实际 {len(lines)} 行")
            for index, line in enumerate(lines, 1):
                try:
                    json.loads(line)
                except ValueError as exc:
                    self.fail(f"frames.jsonl 第 {index} 行不是合法 JSON：{exc}")

    def test_without_record_flag_creates_no_files(self) -> None:
        hub_recorders = []

        class FakeHub:
            def __init__(self, recorder=None):
                hub_recorders.append(recorder)

        def interrupt(coro):
            coro.close()            # main() 已建好 runner 协程；关掉，免得未 await 警告
            raise KeyboardInterrupt

        fake_asyncio = mock.Mock()
        fake_asyncio.run.side_effect = interrupt  # 不真的起服务器
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(server, "asyncio", fake_asyncio), \
                mock.patch.object(server, "Hub", FakeHub):
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                code = server.main(["--fixtures"])
            finally:
                os.chdir(cwd)
            self.assertEqual(code, 0, "main() 被中断时应返回 0")
            self.assertEqual(hub_recorders, [None], "未给 --record 时 Hub 不应拿到 Recorder")
            self.assertEqual(list(Path(tmp).iterdir()), [], "--record 未给时不应创建任何文件")
