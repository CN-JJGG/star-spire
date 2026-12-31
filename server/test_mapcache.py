"""Exercise document cache decisions up to the native archive boundary."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime/Runtime/Archipelago'))
import slay_mapcache as cache


class ArchiveAccess(Exception):
    """Stop before StormLib needs a real MPQ or a platform-specific DLL."""


class CompiledDocumentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / 'fixture.SC2Mod'
        self.source.mkdir()
        self.member = self.source / 'data.txt'
        self.member.write_bytes(b'original')
        self.other = self.source / 'unchanged.txt'
        self.other.write_bytes(b'stable')
        self.target = Path(tmp.name) / 'cached.SC2Mod'
        self.target.write_bytes(b'cached')
        self.signature = cache._source_signature(self.source)[1]
        self.assertEqual(self.signature['__runtime_format'], 3)
        self.v4 = {'__runtime_format': 4, '__package': 3, '__hashes': {
            p.name: cache._file_digest(p).hex() for p in (self.member, self.other)}}
        self.write_manifest()

    def write_manifest(self, **metadata):
        self.target.with_suffix('.source.json').write_text(
            json.dumps({**self.signature, **metadata}), encoding='utf-8')

    def test_unchanged_document_skips_packaging(self):
        for metadata in ({}, self.v4, {'__runtime_format': 4, '__package': 3}):
            with self.subTest(metadata=metadata), patch.object(cache, '_stormlib') as load:
                self.write_manifest(**metadata)
                load.side_effect = AssertionError('cache hit entered packaging')
                self.assertEqual(cache._compiled_document(self.source, self.target), self.target)
                load.assert_not_called()

    def assert_cold_build(self, *, clean=False):
        with patch.object(cache, '_stormlib') as load:
            lib = load.return_value
            lib.SFileCreateArchive.side_effect = ArchiveAccess
            lib.SFileOpenArchive.side_effect = AssertionError('reused incompatible archive')
            with self.assertRaises(ArchiveAccess):
                cache._compiled_document(self.source, self.target, clean=clean)

    def test_unknown_versions_rebuild(self):
        for metadata in ({'__runtime_format': 99}, {'__runtime_format': 99, '__package': 3},
                         {'__runtime_format': 4, '__package': 99}, {'__package': 99}):
            with self.subTest(metadata=metadata):
                self.write_manifest(**metadata)
                self.assert_cold_build()

    def test_clean_rebuilds_unchanged_document(self):
        self.assert_cold_build(clean=True)

    def test_removed_member_rebuilds_archive(self):
        self.other.unlink()
        for metadata in ({}, self.v4):
            with self.subTest(metadata=metadata):
                self.write_manifest(**metadata)
                self.assert_cold_build()

    def test_incremental_update_only_prepares_changed_member(self):
        self.member.write_bytes(b'changed content')
        for metadata in ({}, self.v4):
            with self.subTest(metadata=metadata), patch.object(cache, '_stormlib') as load, \
                    patch.object(cache, '_file_digest', wraps=cache._file_digest) as digest:
                self.write_manifest(**metadata)
                lib = load.return_value
                lib.SFileOpenArchive.side_effect = ArchiveAccess
                lib.SFileCreateArchive.side_effect = AssertionError('skipped incremental update')
                with self.assertRaises(ArchiveAccess):
                    cache._compiled_document(self.source, self.target)
                self.assertEqual(lib.SFileOpenArchive.call_args.args[0], str(self.target))
                digest.assert_called_once_with(self.member)


if __name__ == '__main__':
    unittest.main()
