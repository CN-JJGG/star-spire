import hashlib
import io
import json
import os
import stat
import tempfile
import unittest
import warnings
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch

from slay_web import save_archive as saves


SAVE_ID = "0123456789abefcd"
SLOT_ID = "2" * 32
SERVER = zlib.compress(b"opaque serialized server data")


def zip_bytes(files):
    buf = io.BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        warnings.simplefilter("ignore", UserWarning)  # duplicate entries are intentional in one test
        for name, value in files:
            archive.writestr(name, value if isinstance(value, bytes) else json.dumps(value).encode())
    return buf.getvalue()


def current_files():
    return {
        "manifest.json": json.dumps(dict(format_version=1, run_id=SAVE_ID, game_mode="expedition",
                                         save_name="测试旅程", run_seed=12, player_name="Test",
                                         player_avatar="kerrigan")).encode(),
        "run.json": json.dumps(dict(run_id=SAVE_ID, commander_id="raynor", run_seed=12, player_name="Test")).encode(),
        "seed.zip": zip_bytes([("AP_seed.archipelago", b"\x03" + zlib.compress(b"opaque seed data"))]),
        "player.yaml": b"name: Test",
        "server.apsave": SERVER,
        "slay_state.json": b"{}",
    }


def bundle(files=None, extra=(), **header):
    archive = {"format": "star-spire-save", "version": 1, "id": SAVE_ID, **header}
    return zip_bytes([("archive.json", archive), *(current_files() if files is None else files).items(), *extra])


class InputValidationTests(unittest.TestCase):
    def test_id_validation(self):
        self.assertEqual(saves.validate_save_id(SAVE_ID), SAVE_ID)
        for value in (None, "", "..", "a/b", "a\\b", "a:b", "B.", "a ", "con", "lPt9", "NUL", "x~1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                saves.validate_save_id(value)

    def test_zip_metadata_bounds_and_unsupported_entries(self):
        link = zipfile.ZipInfo("linked")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        special = zipfile.ZipInfo("special")
        special.external_attr = (stat.S_IFIFO | 0o600) << 16
        reparse = zipfile.ZipInfo("reparse")
        reparse.external_attr = 0x400
        for name in ("../outside", "C:/a", "/absolute", "checkpoints//x", "x\\y", "NUL.txt", "X.",
                     "x:stream", "x~1.txt", "manifest.json", "MANIFEST.JSON", link, special, reparse):
            with self.subTest(name=name), self.assertRaises(ValueError):
                raw = bundle(extra=[(name, b"x")])
                if name == "x\\y":  # ZipInfo normalizes separators when writing on Windows.
                    raw = raw.replace(b"x/y", b"x\\y")
                with saves._open_zip(io.BytesIO(raw)):
                    pass
        for limit in ("MAX_ENTRIES", "MAX_UNPACKED_BYTES", "MAX_UPLOAD_BYTES"):
            with self.subTest(limit=limit), patch.object(saves, limit, 2), self.assertRaises(ValueError):
                with saves._open_zip(io.BytesIO(bundle())):
                    pass

    def test_nested_zlib_bound(self):
        packed = zlib.compress(b"0" * 8192)
        with self.assertRaises(ValueError):
            saves._verify_zlib(io.BytesIO(packed), saves._Budget(4096))


class SaveArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "saves"
        self.source = self.root / SAVE_ID

    def write(self, files):
        self.source.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    def test_round_trip_retains_id_commander_payload_and_checkpoint(self):
        files = current_files()
        slot = {name: files[name] for name in ("manifest.json", "run.json", "slay_state.json", "server.apsave")}
        meta = dict(id=SLOT_ID, run=SAVE_ID, name="检查点", files={
            name: hashlib.sha256(data).hexdigest() for name, data in slot.items()})
        slot["slot.json"] = json.dumps(meta).encode()
        files.update({f"checkpoints/{SLOT_ID}/{name}": value for name, value in slot.items()})
        self.write({**files, ".journey.lock": b"", "slay_state.json.tmp": b"discard",
                    "checkpoints/.pending-capture/run.json": b"discard", "generation.log": b"discard"})
        destination = self.base / "destination"
        with saves.export_save(self.root, SAVE_ID) as stream:
            self.assertEqual(stream.tell(), 0)
            row = saves.import_save(destination, stream)
        self.assertEqual((row["id"], row["name"], row["commander"], row["seed"]),
                         (SAVE_ID, "测试旅程", "raynor", "12"))
        imported = destination / SAVE_ID
        self.assertEqual({p.relative_to(imported).as_posix(): p.read_bytes()
                          for p in imported.rglob("*") if p.is_file()}, files)

    def test_rename_changes_only_display_name_then_delete(self):
        files = current_files()
        self.write(files)
        row = saves.rename(self.root, SAVE_ID, " 新名称 ")
        self.assertEqual(row["name"], "新名称")
        manifest = json.loads((self.source / "manifest.json").read_bytes())
        self.assertEqual(manifest, {**json.loads(files["manifest.json"]), "save_name": "新名称"})
        self.assertEqual((self.source / "run.json").read_bytes(), files["run.json"])
        for name in (None, " ", "a\nb", "x" * 101):
            with self.subTest(name=name), self.assertRaises(ValueError):
                saves.rename(self.root, SAVE_ID, name)
        saves.delete(self.root, SAVE_ID)
        for operation in (saves.delete, saves.export_save):
            with self.assertRaises(FileNotFoundError):
                operation(self.root, SAVE_ID)
        self.assertFalse(any(p.is_dir() for p in self.root.iterdir()))

    def test_import_does_not_replace_exact_or_case_variant(self):
        for name in (SAVE_ID, SAVE_ID.upper()):
            with self.subTest(name=name):
                existing = self.root / name
                existing.mkdir(parents=True)
                with self.assertRaises(saves.SaveConflict):
                    saves.import_save(self.root, io.BytesIO(bundle()))
                self.assertEqual(list(existing.iterdir()), [])
                existing.rmdir()

    def test_failure_leaves_no_partial_save(self):
        files = current_files()
        corrupt = {**files, "run.json": b'{"run_id": "another"}'}
        broken_seed = {**files, "seed.zip": b"not a ZIP"}
        corrupt_slot = {**files, f"checkpoints/{SLOT_ID}/slot.json": b"{}"}
        for raw in (bundle(version=True), bundle(id="../x"), bundle(files=corrupt), bundle(files=broken_seed),
                    bundle(files=corrupt_slot), bundle(extra=[("random.dll", b"no")]), bundle()[:-8]):
            with self.assertRaises(ValueError):
                saves.import_save(self.root, io.BytesIO(raw))
            self.assertFalse(self.source.exists())
            self.assertFalse(self.root.exists() and list(self.root.iterdir()))

    def test_nonseekable_upload_is_bounded(self):
        class Input:
            read = io.BytesIO(bundle()).read

        with patch.object(saves, "MAX_UPLOAD_BYTES", 40), self.assertRaises(ValueError):
            saves.import_save(self.root, Input())
        self.assertFalse(self.root.exists())

    def test_runtime_lock_blocks_non_readonly_operations(self):
        self.write(current_files())
        with (self.source / ".journey.lock").open("a+b") as runtime:
            runtime.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(runtime.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(runtime.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            for op, args in ((saves.rename, ("x",)), (saves.delete, ()), (saves.export_save, ())):
                with self.subTest(op=op), self.assertRaises(saves.SaveBusy):
                    op(self.root, SAVE_ID, *args)
        self.assertTrue(self.source.exists())

    def test_export_refuses_linked_regular_file_and_pending_restore(self):
        self.write(current_files())
        marker = self.source / ".restore-journey"
        marker.write_text(SLOT_ID)
        with self.assertRaises(saves.SaveBusy):
            saves.export_save(self.root, SAVE_ID)
        marker.unlink()
        linked = self.source / "player.yaml"
        outside = self.base / "outside"
        outside.write_bytes(b"outside")
        linked.unlink()
        try:
            os.link(outside, linked)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"hard links unavailable: {exc}")
        with self.assertRaises(ValueError):
            saves.export_save(self.root, SAVE_ID)
        self.assertEqual(outside.read_bytes(), b"outside")


if __name__ == "__main__":
    unittest.main()
