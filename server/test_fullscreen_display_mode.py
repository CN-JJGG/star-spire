"""StarCraft II display modes: windowed (0), borderless (1), exclusive fullscreen (2)."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
if str(AP) not in sys.path:
    sys.path.insert(0, str(AP))

# Older shipped revisions, so installed runtimes are upgraded.
OLD_UPDATED = "3126355b4ca3b69ee89177abb17f29c2e6aa4e49fcce6675c37621199f95740d"
EVEN_OLDER_UPDATED = "a08d53d48d072f533721287cb22a00528f7dcb30e356f7524e9cc71d3383dc73"
PROCESS_SOURCE = "worlds/_sc2common/bot/sc2process.py"


class DisplayModeArgumentTest(unittest.TestCase):
    """The bot must hand SC2 the display mode the launcher actually means."""

    def setUp(self):
        from worlds._sc2common.bot import sc2process
        self.module = sc2process
        # SC2Process.__init__ creates one temporary folder per instance.
        self.folders = []
        original = tempfile.mkdtemp

        def tracked(*args, **kwargs):
            folder = original(*args, **kwargs)
            self.folders.append(folder)
            return folder

        patcher = patch.object(tempfile, "mkdtemp", tracked)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.clean_temps)

    def clean_temps(self):
        for folder in self.folders:
            shutil.rmtree(folder, ignore_errors=True)

    def sample(self, **kwargs):
        return self.module.SC2Process(host="127.0.0.1", port=6500, **kwargs)

    def test_fullscreen_requests_exclusive_fullscreen(self):
        self.assertEqual(self.sample(fullscreen=True)._arguments["-displayMode"], "2")

    def test_windowed_requests_windowed(self):
        self.assertEqual(self.sample(fullscreen=False)._arguments["-displayMode"], "0")

    def test_named_display_modes(self):
        self.assertEqual(self.sample(fullscreen="windowed")._arguments["-displayMode"], "0")
        self.assertEqual(self.sample(fullscreen="borderless")._arguments["-displayMode"], "1")
        self.assertEqual(self.sample(fullscreen="fullscreen")._arguments["-displayMode"], "2")

    def test_window_geometry_is_only_added_when_windowed(self):
        windowed = self.sample(fullscreen="windowed", resolution=(1280, 720), placement=(32, 32))
        self.assertEqual(windowed._arguments["-windowwidth"], "1280")
        self.assertEqual(windowed._arguments["-windowheight"], "720")
        self.assertEqual(windowed._arguments["-windowx"], "32")
        self.assertEqual(windowed._arguments["-windowy"], "32")
        for mode in ("borderless", "fullscreen"):
            full = self.sample(fullscreen=mode, resolution=(1280, 720), placement=(32, 32))
            for name in ("-windowwidth", "-windowheight", "-windowx", "-windowy"):
                self.assertNotIn(name, full._arguments)

    def test_default_setting_is_borderless(self):
        from worlds.sc2.settings import Starcraft2Settings
        self.assertEqual(Starcraft2Settings.game_display_mode, "borderless")
        self.assertFalse(bool(Starcraft2Settings.game_windowed_mode))

    def test_launch_hands_the_setting_to_the_process(self):
        # slay_launch passes the setting string directly to SC2Process.
        source = (AP / "slay_launch.py").read_text(encoding="utf-8")
        self.assertIn("fullscreen=c.SC2World.settings.game_display_mode", source)
        for mode, display in (("windowed", "0"), ("borderless", "1"), ("fullscreen", "2")):
            self.assertEqual(self.sample(fullscreen=mode)._arguments["-displayMode"], display)


class RuntimeUpdatesManifestTest(unittest.TestCase):
    """The embedded sc2process.py copy must not drift from the real file."""

    def setUp(self):
        self.raw = (AP / "slay_runtime_updates.json").read_bytes()
        self.updates = json.loads(self.raw.decode("utf-8"))
        self.entry = next(update for update in self.updates if update["path"] == PROCESS_SOURCE)

    def test_manifest_is_utf8_without_a_bom(self):
        self.assertFalse(self.raw.startswith(b"\xef\xbb\xbf"))
        self.raw.decode("utf-8")

    def test_source_hash_matches_the_recorded_update(self):
        source = self.entry["source"].encode("utf-8")
        self.assertEqual(hashlib.sha256(source).hexdigest(), self.entry["updated"])

    def test_embedded_source_matches_the_repository_file(self):
        self.assertEqual((AP / PROCESS_SOURCE).read_bytes(), self.entry["source"].encode("utf-8"))

    def test_installed_previous_revision_is_still_upgraded(self):
        # apply_runtime_updates only rewrites a file whose digest is updated or
        # listed in originals, so the shipped revisions must be listed there.
        for old in (OLD_UPDATED, EVEN_OLDER_UPDATED):
            self.assertIn(old, self.entry.get("originals", []))
            self.assertNotEqual(self.entry["updated"], old)
        self.assertEqual(len(self.entry["originals"]), len(set(self.entry["originals"])))

    def test_embedded_source_declares_all_display_modes(self):
        self.assertIn('_DISPLAY_MODES = {"windowed": 0, "borderless": 1, "fullscreen": 2}', self.entry["source"])
        self.assertIn('self._arguments: Dict[str, str] = {"-displayMode": str(display_mode)}', self.entry["source"])
        self.assertNotIn('"-displayMode": str(int(fullscreen))', self.entry["source"])


class ApplyRuntimeUpdatesTest(unittest.TestCase):
    """apply_runtime_updates must upgrade an installed older sc2process.py."""

    def test_previous_revision_is_rewritten_to_the_new_source(self):
        import slay_zhcn
        with tempfile.TemporaryDirectory(prefix="sc2-runtime-update-") as folder:
            root = Path(folder)
            payload = root / "payload"
            payload.mkdir()
            entry = json.loads((AP / "slay_runtime_updates.json").read_text(encoding="utf-8"))
            entry = next(update for update in entry if update["path"] == PROCESS_SOURCE)
            target = root / "ap" / entry["path"]
            target.parent.mkdir(parents=True)
            # An installed launcher still carrying the older boolean mapping.
            target.write_bytes(entry["source"].replace(
                'self._arguments: Dict[str, str] = {"-displayMode": str(display_mode)}',
                'self._arguments: Dict[str, str] = {"-displayMode": str(int(fullscreen))}').encode("utf-8"))
            entry["originals"] = [hashlib.sha256(target.read_bytes()).hexdigest()]
            (payload / "slay_runtime_updates.json").write_text(
                json.dumps([entry], ensure_ascii=False), encoding="utf-8")
            slay_zhcn.apply_runtime_updates(payload, root / "ap")
            self.assertEqual(target.read_bytes(), entry["source"].encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
