"""协议一致性：slay_web.protocol 与前端 protocol/*.ts 的集合相等。"""
from __future__ import annotations

import re
import unittest

import _support
from slay_web import paths, protocol


class ProtocolContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cp = _support.load_check_protocol()

    def test_events_match_frontend(self) -> None:
        ts = self.cp.ts_names(self.cp.EVENTS_TS, "event")
        self.assertEqual(set(protocol.EVENTS), ts,
                         "protocol.EVENTS 与 web/frontend/src/protocol/events.ts 的 EVENTS 不一致")

    def test_actions_match_frontend(self) -> None:
        ts = self.cp.ts_names(self.cp.ACTIONS_TS, "action")
        self.assertEqual(set(protocol.ACTIONS), ts,
                         "protocol.ACTIONS 与 web/frontend/src/protocol/actions.ts 的 Action 不一致")

    def test_silent_by_design_is_a_subset_of_actions(self) -> None:
        self.assertTrue(protocol.SILENT_BY_DESIGN, "幂等静默表不能为空")
        self.assertLessEqual(set(protocol.SILENT_BY_DESIGN), set(protocol.ACTIONS),
                             "SILENT_BY_DESIGN 里只能是协议里真有的动作")

    def test_snapshot_sets_agree(self) -> None:
        text = self.cp.EVENTS_TS.read_text("utf-8")
        block = re.search(r"export const SNAPSHOT_EVENTS\s*=\s*\[(.*?)\]\s*as const", text, re.S)
        self.assertIsNotNone(block, "events.ts 里找不到 SNAPSHOT_EVENTS 常量")
        ts = set(re.findall(r'"([a-z_]+)"', block.group(1)))
        self.assertEqual(set(protocol.SNAPSHOTS), ts,
                         "protocol.SNAPSHOTS 与前端 SNAPSHOT_EVENTS 不一致")
        self.assertEqual(set(paths.SNAPSHOTS), set(protocol.SNAPSHOTS),
                         "paths.SNAPSHOTS 与 protocol.SNAPSHOTS 不一致")
