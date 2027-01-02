"""本地快捷键损坏时备份并重建可编辑方案。

* 增量方案：仅修改过命令卡的原生方案（没有 [Hotkeys] 区段）仍可迁移。
* 无效文件跳过：空或损坏的 SlayStarCraft.SC2Hotkeys 不会被迁移，也不影响其他可用来源。
* 不阻断启动：无法安全修复时保留原文件并使用原生快捷键。
* pending 恢复失败：备份旧方案并改用模板继续暂存。
* 不修改文件：降级路径不写入 canonical、不创建独立方案、不修改 Variables.txt。
"""
import json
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
        # These disposable profiles exercise a normal user's launch, even in a low-integrity test runner.
        self.integrity = self.enterContext(patch.object(hotkeys, "process_integrity_level", return_value=0x2000))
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

    def test_blank_shared_burrow_delta_in_migrated_and_existing_profiles(self):
        original = b'\xef\xbb\xbf[Commands]\r\nBurrowDown=\r\nBurrowUp=G\r\nOther=\r\n'
        self.native.write_bytes(original)
        staged = self.userdata / 'Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys'
        for attempt in range(2):
            session = self.session().begin(allow_uninitialized=True)
            try:
                self.assertEqual(staged.read_bytes(), original.replace(b'BurrowDown=\r\n', b''))
                self.assertEqual(self.canonical.read_bytes(), original)
                if attempt:
                    staged.write_bytes(staged.read_bytes()+b'BurrowDown=V\r\n')
            finally:
                session.finish()
            self.assertEqual(self.native.read_bytes(), original)
            self.assertEqual(hotkeys._selected((self.userdata / 'Variables.txt').read_bytes()),
                             'Archipelago_SlayTheStarCraft')
            self.assertTrue(staged.is_file())
            if not attempt:
                self.assertEqual(self.canonical.read_bytes(), original)
        self.assertIn(b'BurrowDown=V', self.canonical.read_bytes())

    def test_third_party_edits_stay_in_game_directory_across_launches(self):
        self.native.write_bytes(DELTA)
        session = self.session().begin(allow_uninitialized=True)
        staged = self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys"
        staged.write_bytes(DELTA.replace(b"=Q", b"=E"))
        self.assertFalse(session.finish()["requires_review"])
        self.assertEqual(self.canonical.read_bytes(), DELTA.replace(b"=Q", b"=E"))
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")

        # 第三方软件在两次启动之间修改游戏目录里的方案：下次启动原样沿用。
        third_party = DELTA.replace(b"=Q", b"=R")
        staged.write_bytes(third_party)
        second = self.session().begin(allow_uninitialized=True)
        self.assertEqual(staged.read_bytes(), third_party)
        self.assertEqual(self.canonical.read_bytes(), third_party)
        self.assertFalse(second.finish()["requires_review"])
        self.assertEqual(staged.read_bytes(), third_party)
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")
        self.assertFalse((self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft_1.SC2Hotkeys").exists())

    def test_only_empty_shared_burrow_commands_inherit(self):
        keep = b'[Hotkeys]\nBurrowDown=\n[Commands]\nBurrowDown/AP_Queen=\nBurrowDown=Control+R\n'
        self.assertEqual(hotkeys._inherit_burrow_keys(keep+b'BurrowUp =  \nburrowmove='),keep)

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

    def test_low_integrity_falls_back_without_writing_user_or_store_files(self):
        self.integrity.return_value = 0x1000
        self.native.write_bytes(DELTA)
        before = self.snapshot()
        with self.assertRaises(hotkeys.ProfileAccessError):
            self.session().begin(allow_uninitialized=True)
        environment = {"SLAY_SC2_USERDATA": str(self.userdata), "SLAY_HOTKEY_STORE": str(self.store)}
        with patch.dict(os.environ, environment), patch.object(hotkeys, "running_sc2_pids", return_value=[]):
            with self.assertLogs("Starcraft2", level="WARNING") as messages:
                self.assertIsNone(hotkeys.prepare_for_launch())
        self.assertIn("RID=0x1000", " ".join(messages.output))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.store.exists())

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
        # 写入游戏目录后的方案与选择不撤回。
        self.assertTrue(staged.is_file())
        self.assertEqual(staged.read_bytes(), DELTA)
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")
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

    def test_repair_and_relaunch(self):
        self.store.mkdir()
        self.canonical.write_bytes(TRUNCATED)
        self.native.write_bytes(DELTA)
        staged = self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys"
        with self.assertLogs("Starcraft2", level="WARNING"):
            session = self.session().begin(allow_uninitialized=True)
        self.assertEqual(staged.read_bytes(), DELTA)
        self.assertEqual(next((self.store / "revisions").glob("*.invalid.SC2Hotkeys")).read_bytes(), TRUNCATED)
        edited = DELTA.replace(b"=Q", b"=E")
        staged.write_bytes(edited)
        self.assertFalse(session.finish()["requires_review"])
        self.assertEqual(self.canonical.read_bytes(), edited)
        second = self.session().begin(allow_uninitialized=True)
        self.assertEqual(staged.read_bytes(), edited)
        second.finish()
        self.assertEqual(self.native.read_bytes(), DELTA)
        self.assertEqual(staged.read_bytes(), edited)
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")

    def test_missing_native_custom_profile_creates_editable_default(self):
        with self.assertLogs("Starcraft2", level="WARNING"):
            session = self.session().begin(allow_uninitialized=True)
        staged = self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys"
        self.assertTrue(hotkeys._validate_profile(staged.read_bytes())[0])
        staged.write_bytes(DELTA)
        session.finish()
        self.assertEqual(self.canonical.read_bytes(), DELTA)
        self.assertFalse(self.native.exists())
        self.assertTrue(staged.is_file())
        self.assertEqual(staged.read_bytes(), DELTA)
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")

    def test_strict_begin_still_reports_an_unusable_profile(self):
        self.store.mkdir(parents=True)
        self.canonical.write_bytes(TRUNCATED)
        with self.assertRaises(hotkeys.ProfileError):
            self.session().begin()

    def test_failed_backup_preserves_original(self):
        self.store.mkdir(parents=True)
        self.canonical.write_bytes(TRUNCATED)
        environment = {"SLAY_SC2_USERDATA": str(self.userdata), "SLAY_HOTKEY_STORE": str(self.store)}
        with patch.dict(os.environ, environment), patch.object(hotkeys, "running_sc2_pids", return_value=[]):
            with self.assertLogs("Starcraft2", level="WARNING"):
                original = hotkeys._atomic
                def fail_backup(path, data):
                    if Path(path).parent.name == "revisions":
                        raise PermissionError("backup denied")
                    original(path, data)
                with patch.object(hotkeys, "_atomic", fail_backup):
                    self.assertIsNone(hotkeys.prepare_for_launch())
                self.assertEqual(self.canonical.read_bytes(), TRUNCATED)
                self.assertEqual((self.userdata / "Variables.txt").read_bytes(), VARIABLES)

    def test_pending_failure_uses_template_profile(self):
        self.store.mkdir()
        (self.store / "pending.json").write_text("{broken", "utf-8")
        self.canonical.write_bytes(DELTA)
        staged = self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys"
        with self.assertLogs("Starcraft2", level="WARNING") as logs:
            session = self.session().begin(allow_uninitialized=True)
        self.assertIn("template hotkey profile", " ".join(logs.output))
        self.assertEqual(staged.read_bytes(), hotkeys.TEMPLATE_PROFILE)
        self.assertEqual(self.canonical.read_bytes(), hotkeys.TEMPLATE_PROFILE)
        self.assertEqual(next((self.store / "revisions").glob("*.SC2Hotkeys")).read_bytes(), DELTA)
        self.assertFalse(session.finish()["requires_review"])
        self.assertTrue(staged.is_file())
        self.assertEqual(staged.read_bytes(), hotkeys.TEMPLATE_PROFILE)
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")

    def test_pending_journal_failure_uses_template_profile(self):
        session_dir = self.store / "sessions/s1"
        session_dir.mkdir(parents=True)
        (session_dir / "journal.json").write_text("{broken", "utf-8")
        (self.store / "pending.json").write_text(
            json.dumps({"journal_relative": "sessions/s1/journal.json", "userdata": str(self.userdata)}), "utf-8")
        self.native.write_bytes(DELTA)
        with self.assertLogs("Starcraft2", level="WARNING"):
            session = self.session().begin(allow_uninitialized=True)
        staged = self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys"
        self.assertEqual(staged.read_bytes(), hotkeys.TEMPLATE_PROFILE)
        self.assertFalse(session.finish()["requires_review"])
        self.assertEqual(self.native.read_bytes(), DELTA)
        self.assertTrue(staged.is_file())
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")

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

    def test_launcher_start_creates_profile_and_preserves_third_party_edits(self):
        result = hotkeys.prepare_on_launcher_start(self.userdata, self.store, lambda: [])
        self.assertEqual(result["profile_name"], "Archipelago_SlayTheStarCraft")
        staged = self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys"
        self.assertTrue(staged.is_file())
        self.assertEqual(self.canonical.read_bytes(), staged.read_bytes())
        self.assertFalse((self.store / "pending.json").exists())
        self.assertEqual(hotkeys._selected((self.userdata / "Variables.txt").read_bytes()),
                         "Archipelago_SlayTheStarCraft")
        edited = DELTA.replace(b"=Q", b"=T")
        staged.write_bytes(edited)
        hotkeys.prepare_on_launcher_start(self.userdata, self.store, lambda: [])
        self.assertEqual(staged.read_bytes(), edited)
        self.assertEqual(self.canonical.read_bytes(), edited)

    def test_launcher_start_keeps_only_root_copy_with_newest_edit(self):
        hotkeys.prepare_on_launcher_start(self.userdata, self.store, lambda: [])
        accounts = self.userdata / "Accounts"
        root = self.userdata / "Hotkeys/Archipelago_SlayTheStarCraft.SC2Hotkeys"
        copies = [root]
        for account in ("111", "222"):
            folder = accounts / account / "Hotkeys"
            folder.mkdir(parents=True)
            (accounts / account / "Variables.txt").write_text(
                "hotkeyprofile=QuickCast\n", encoding="utf-8")
            copies.append(folder / "Archipelago_SlayTheStarCraft.SC2Hotkeys")
        for path in copies:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(DELTA)
        edited = DELTA.replace(b"=Q", b"=Y")
        copies[1].write_bytes(edited)
        stat = copies[1].stat()
        os.utime(copies[1], ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        result = hotkeys.prepare_on_launcher_start(self.userdata, self.store, lambda: [])
        self.assertEqual(result["profile_name"], "Archipelago_SlayTheStarCraft")
        self.assertEqual(root.read_bytes(), edited)
        self.assertFalse(copies[1].exists())
        self.assertFalse(copies[2].exists())
        self.assertEqual(self.canonical.read_bytes(), edited)

    def test_profile_without_any_binding_section_is_still_rejected(self):
        self.assertFalse(hotkeys._validate_profile(TRUNCATED)[0])
        self.assertFalse(hotkeys._validate_profile(b"")[0])
        self.assertTrue(hotkeys._validate_profile(DELTA)[0])
        self.assertTrue(hotkeys._validate_profile(b"[Settings]\n[Hotkeys]\nTargetChoose=E\n")[0])

    def test_settings_only_delta_and_slash_comments_are_accepted(self):
        settings_only = b"// custom grid layout\r\n[Settings]\r\nGrid=1\r\nSuffix=0_Default\r\n"
        self.assertTrue(hotkeys._validate_profile(settings_only)[0])
        self.native.write_bytes(settings_only)
        session = self.session().begin(allow_uninitialized=True)
        self.assertIsNotNone(session)
        self.addCleanup(session.finish)
        self.assertEqual(self.canonical.read_bytes(), settings_only)


if __name__ == "__main__":
    unittest.main()
