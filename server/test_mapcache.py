"""Exercise document cache decisions up to the native archive boundary."""
import hashlib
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


class MissingUnitDataTest(unittest.TestCase):
    """An unpacked map ships no Base.SC2Data/GameData/UnitData.xml of its own.

    ``ap_the_moebius_factor.SC2Map`` and its siblings are loose folders without
    a map catalog, so the launcher synthesizes the merged UnitData.xml while
    packaging. Digesting that member must never open the missing source path.
    """
    MEMBER = 'Base.SC2Data/GameData/UnitData.xml'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        maps = Path(tmp.name) / 'Maps'
        self.source = maps / 'ArchipelagoCampaign' / 'WoL' / 'ap_missing_unit_data.SC2Map'
        (self.source / 'Base.SC2Data' / 'GameData').mkdir(parents=True)
        (self.source / 'DocumentInfo').write_bytes(
            b'<DocInfo><Dependencies>file:Mods/ArchipelagoTriggers.SC2Mod</Dependencies></DocInfo>')
        (self.source / 'MapScript.galaxy').write_bytes(b'include "TriggerLibs/NativeLib"\n')
        (self.source / 'Objects').write_bytes(b'<PlacedObjects/>')
        self.member = self.source / self.MEMBER
        self.target = maps / 'SlayZhCNRuntime' / 'ArchipelagoCampaign' / 'WoL' / self.source.name
        self.target.parent.mkdir(parents=True)

    def write_manifest(self, signature):
        self.target.with_suffix('.source.json').write_text(json.dumps(signature), encoding='utf-8')

    def test_missing_source_member_digests_as_empty_content(self):
        self.assertFalse(self.member.exists())
        self.assertEqual(cache._source_digest(self.member), hashlib.sha256(b'').digest())
        self.assertEqual(cache._source_digest(self.member).hex(), hashlib.sha256(b'').hexdigest())
        # Only the tolerant helper skips the missing file; _file_digest stays strict.
        with self.assertRaises(FileNotFoundError):
            cache._file_digest(self.member)

    def test_signature_stamps_missing_member_without_reading_it(self):
        self.assertIn(self.MEMBER, cache._source_signature(self.source)[1])
        self.assertFalse(self.member.exists())

    def test_cache_hit_skips_packaging_without_unit_data(self):
        self.target.write_bytes(b'cached')
        self.write_manifest(cache._source_signature(self.source)[1])
        with patch.object(cache, '_stormlib') as load:
            load.side_effect = AssertionError('cache hit entered packaging')
            self.assertEqual(cache._compiled_document(self.source, self.target), self.target)
            load.assert_not_called()

    def test_cold_build_packages_merged_catalog(self):
        staged = {}

        def add_file(handle, path, name, *flags):
            staged[name] = Path(path).read_bytes()
            return True

        with patch.object(cache, '_stormlib') as load, \
                patch.object(cache, '_file_digest', wraps=cache._file_digest) as digest:
            lib = load.return_value
            lib.SFileAddFileEx.side_effect = add_file
            lib.SFileOpenArchive.side_effect = ArchiveAccess
            with self.assertRaises(ArchiveAccess):
                cache._compiled_document(self.source, self.target)
            self.assertNotIn(self.member, [call.args[0] for call in digest.call_args_list])
        merged = staged[cache._member_name(self.MEMBER)]
        self.assertIn(b'SpireRootedDeepTunnel', merged)
        self.assertFalse(self.member.exists())


class MapLookupAlignmentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'Maps'
        self.root.mkdir()

    def test_source_map_can_be_found_anywhere_under_maps_case_insensitively(self):
        source = self.root / 'CustomCampaigns' / 'Pack' / 'AP_Test.SC2Map'
        source.mkdir(parents=True)
        self.assertEqual(cache._find_source_map(self.root, 'ap_test.sc2map'), source)

    def test_archipelago_campaign_source_is_preferred_when_present(self):
        campaign = self.root / 'ArchipelagoCampaign' / 'WoL' / 'ap_test.SC2Map'
        campaign.mkdir(parents=True)
        other = self.root / 'CustomCampaigns' / 'Pack' / 'ap_test.SC2Map'
        other.mkdir(parents=True)
        self.assertEqual(cache._find_source_map(self.root, 'ap_test.sc2map'), campaign)

    def test_compiled_map_accepts_source_outside_archipelago_campaign(self):
        source = self.root / 'CustomCampaigns' / 'Pack' / 'ap_test.SC2Map'
        source.mkdir(parents=True)
        target = self.root / 'SlayZhCNRuntime' / 'CustomCampaigns' / 'Pack' / 'ap_test.SC2Map'
        with patch.object(cache, '_compiled_document', side_effect=lambda src, dst: Path(dst)):
            self.assertEqual(Path(cache.compiled_map(source, self.root)), target)

    def test_packed_map_matching_ignores_file_name_case(self):
        from worlds._sc2common.bot import maps as sc2_maps
        packed = self.root / 'AP_Test.SC2MAP'
        packed.write_bytes(b'x')
        self.assertTrue(sc2_maps.Map.matches_target_map_name(packed, 'ap_test'))
        with patch.object(sc2_maps.Paths, 'MAPS', self.root, create=True):
            found = sc2_maps.find_map_in_dir('ap_test', self.root)
        self.assertEqual(Path(found.path), packed)


if __name__ == '__main__':
    unittest.main()
