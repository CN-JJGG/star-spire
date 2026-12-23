"""本地快捷键文件不可用时，任务启动继续使用星际争霸 II 原生快捷键。

* 增量方案：仅修改过命令卡的原生方案（没有 [Hotkeys] 区段）仍可迁移。
* 无效文件跳过：空或损坏的 SlayStarCraft.SC2Hotkeys 不会被迁移，也不影响其他可用来源。
* 不阻断启动：本地方案不可用时 begin(allow_uninitialized=True) 仅记录警告并返回 None。
* 不修改文件：降级路径不写入 canonical、不创建独立方案、不修改 Variables.txt。
"""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime/Runtime/Archipelago"))
import slay_hotkey_profiles as hotkeys


# 玩家在游戏中保存的原生方案为增量文件：仅包含修改过的绑定。
DELTA = (b"[Settings]\r\n\r\n[Commands]\r\n"
         b"GaryStetmannOrb/GaryStetmann=Q\r\nMiyinHero/BlinkStrike=\r\n")
TRUNCATED = b"[Settings]\r\n"
VARIABLES = b"[Settings]\r\nhotkeyprofile=QuickCast\r\nIgnoreHotkeyConflicts=false\r\n"


class HotkeySeedCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.userdata = root / "StarCraft II"
        (self.userdata / "Hotkeys").mkdir(parents=True)
        (self.userdata / "Variables.txt").write_bytes(VARIABLES)
        self.store = root / "store"
        self.native = self.userdata / "Hotkeys/QuickCast.SC2Hotkeys"
        self.canonical = self.store / "profile.SC2Hotkeys"

    def session(self):
        return hotkeys.ProfileSession(self.userdata, self.store, process_probe=lambda: [])

    def snapshot(self):
        """Every user/store file, minus the empty coordination lock files."""
        files = {}
        for tree in (self.userdata, self.store):
            if not tree.is_dir():
                continue
            for path in sorted(tree.rglob("*")):
                if path.is_file() and not path.name.endswith(".lock"):
                    files[str(path)] = path.read_bytes()
        return files

    def test_delta_profile_without_hotkeys_section_is_staged(self):
        self.native.write_bytes(DELTA)
        session = self.session().begin(allow_uninitialized=True)
        self.assertIsNotNone(session)
        staged = self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys"
        self.assertEqual(staged.read_bytes(), DELTA)
        self.assertEqual(self.canonical.read_bytes(), DELTA)
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")

        restored = session.finish()
        self.assertFalse(restored["requires_review"])
        self.assertFalse(staged.exists())
        self.assertEqual((self.userdata / "Variables.txt").read_bytes(), VARIABLES)
        self.assertEqual(self.native.read_bytes(), DELTA)

    def test_broken_migration_source_is_skipped_for_a_usable_one(self):
        broken = self.userdata / "Hotkeys/SlayStarCraft.SC2Hotkeys"
        broken.write_bytes(b"")
        self.native.write_bytes(DELTA)
        session = self.session().begin(allow_uninitialized=True)
        self.assertIsNotNone(session)
        self.addCleanup(session.finish)
        self.assertEqual((self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys").read_bytes(), DELTA)
        self.assertEqual(broken.read_bytes(), b"")  # 坏文件原样保留，未被迁移或覆盖

    def test_unusable_local_profile_keeps_the_launch_alive(self):
        self.store.mkdir(parents=True)
        self.canonical.write_bytes(TRUNCATED)
        self.native.write_bytes(DELTA)
        before = self.snapshot()
        session = self.session()
        with self.assertLogs("Starcraft2", level="WARNING") as logs:
            self.assertIsNone(session.begin(allow_uninitialized=True))
        self.assertEqual(self.snapshot(), before)          # 什么都没写
        self.assertIsNone(session.lease)                   # 锁已释放
        self.assertIsNone(session.store_lease)
        self.assertFalse((self.store / "pending.json").exists())
        self.assertTrue(any("unusable" in line for line in logs.output))
        with self.assertLogs("Starcraft2", level="WARNING"):
            self.assertIsNone(self.session().begin(allow_uninitialized=True))

    def test_missing_native_custom_profile_keeps_the_launch_alive(self):
        before = self.snapshot()
        with self.assertLogs("Starcraft2", level="WARNING"):
            self.assertIsNone(self.session().begin(allow_uninitialized=True))
        self.assertEqual(self.snapshot(), before)

    def test_strict_begin_still_reports_an_unusable_profile(self):
        self.store.mkdir(parents=True)
        self.canonical.write_bytes(TRUNCATED)
        with self.assertRaises(hotkeys.ProfileError):
            self.session().begin()

    def test_prepare_for_launch_returns_none_instead_of_raising(self):
        self.store.mkdir(parents=True)
        self.canonical.write_bytes(TRUNCATED)
        environment = {"SLAY_SC2_USERDATA": str(self.userdata), "SLAY_HOTKEY_STORE": str(self.store)}
        with patch.dict(os.environ, environment), patch.object(hotkeys, "running_sc2_pids", return_value=[]):
            with self.assertLogs("Starcraft2", level="WARNING"):
                self.assertIsNone(hotkeys.prepare_for_launch())

    def test_corrupt_bookkeeping_json_does_not_block_launch(self):
        """identity.json / journal.json 被截断时，prepare_for_launch 只记 warning。"""
        self.store.mkdir(parents=True)
        self.canonical.write_bytes(DELTA)
        self.native.write_bytes(DELTA)
        (self.store / "identity.json").write_text("{broken", "utf-8")
        before = self.snapshot()
        environment = {"SLAY_SC2_USERDATA": str(self.userdata), "SLAY_HOTKEY_STORE": str(self.store)}
        with patch.dict(os.environ, environment), patch.object(hotkeys, "running_sc2_pids", return_value=[]):
            with self.assertLogs("Starcraft2", level="WARNING"):
                self.assertIsNone(hotkeys.prepare_for_launch())
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.store / "pending.json").exists())

    def test_missing_userdata_does_not_block_launch(self):
        environment = {"SLAY_SC2_USERDATA": str(self.userdata.parent / "missing"),
                       "SLAY_HOTKEY_STORE": str(self.store)}
        with patch.dict(os.environ, environment), patch.object(hotkeys, "running_sc2_pids", return_value=[]):
            with self.assertLogs("Starcraft2", level="WARNING"):
                self.assertIsNone(hotkeys.prepare_for_launch())

    def test_profile_without_any_binding_section_is_still_rejected(self):
        self.assertFalse(hotkeys._validate_profile(TRUNCATED)[0])
        self.assertFalse(hotkeys._validate_profile(b"")[0])
        self.assertTrue(hotkeys._validate_profile(DELTA)[0])
        self.assertTrue(hotkeys._validate_profile(b"[Settings]\n[Hotkeys]\nTargetChoose=E\n")[0])


if __name__ == "__main__":
    unittest.main()
