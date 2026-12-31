"""Cold-build, dependency-closure and cache-reuse regressions for slay_mapcache."""
from pathlib import Path
import json
import os
import logging
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
AP = ROOT / 'runtime/Runtime/Archipelago'
sys.path.insert(0, str(AP))
import slay_mapcache as cache

try:
    STORMLIB = cache._stormlib()
except Exception:  # pragma: no cover - the archive tests need the bundled DLL.
    STORMLIB = None

requires_stormlib = unittest.skipIf(STORMLIB is None, 'StormLib is unavailable in this environment')


MODS = 'Mods' + chr(92)


def _document(entries):
    """A minimal DocumentInfo blob carrying Mods-relative `file:` dependencies."""
    return b'<DocInfo>' + b''.join(
        b'<Value>file:' + MODS.encode('ascii') + name.encode('utf-8') + b'</Value>'
        for name in entries) + b'</DocInfo>'


class DependencyClosure(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='mapcache-closure-'))
        self.mods = self.root / 'Mods'
        self.mods.mkdir()
        self.maps = self.root / 'Maps'
        (self.maps / 'ArchipelagoCampaign').mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _mod(self, name, *dependencies):
        source = self.mods / name
        (source / 'Base.SC2Data').mkdir(parents=True, exist_ok=True)
        (source / 'Base.SC2Data/GameData.xml').write_bytes(b'<Catalog/>')
        (source / 'DocumentInfo').write_bytes(_document(dependencies))
        return source

    def _map(self, name, *dependencies):
        source = self.maps / 'ArchipelagoCampaign' / f'{name}.SC2Map'
        source.mkdir(parents=True)
        (source / 'MapScript.galaxy').write_bytes(b'void InitMap() {}')
        (source / 'DocumentInfo').write_bytes(_document(dependencies))
        return source

    def test_only_referenced_mods_are_selected(self):
        wanted = self._mod('ArchipelagoMiddle.SC2Mod', 'ArchipelagoLeaf.SC2Mod')
        player = self._mod('ArchipelagoLeaf.SC2Mod')
        self._mod('ArchipelagoUnused.SC2Mod')
        self._mod('ArchipelagoOther.SC2Mod', 'ArchipelagoUnused.SC2Mod')
        mission = self._map('ap_test', 'ArchipelagoMiddle.SC2Mod')
        closure = cache._dependency_closure(mission, self.mods)
        self.assertEqual(closure, [wanted, player])

    def test_dependency_lookup_is_case_insensitive(self):
        mod = self._mod('ArchipelagoMiddle.SC2Mod')
        mission = self._map('ap_test', 'archipelagomiddle.sc2mod')
        self.assertEqual(cache._dependency_closure(mission, self.mods), [mod])

    def test_duplicate_dependencies_are_returned_once(self):
        mod = self._mod('ArchipelagoLeaf.SC2Mod')
        first = self._mod('ArchipelagoMiddle.SC2Mod', 'ArchipelagoLeaf.SC2Mod')
        second = self._mod('ArchipelagoOther.SC2Mod', 'ArchipelagoLeaf.SC2Mod')
        mission = self._map('ap_test', 'ArchipelagoOther.SC2Mod', 'ArchipelagoMiddle.SC2Mod')
        closure = cache._dependency_closure(mission, self.mods)
        self.assertEqual(sorted(closure), sorted([first, second, mod]))
        self.assertEqual(len(closure), len(set(closure)))

    def test_unsafe_and_missing_dependencies_are_ignored(self):
        self._mod('ArchipelagoLeaf.SC2Mod')
        mission = self._map('ap_test', '..\\ArchipelagoLeaf.SC2Mod', 'ArchipelagoMissing.SC2Mod',
                            'Campaigns\\Liberty.SC2Campaign')
        self.assertEqual(cache._dependency_closure(mission, self.mods), [])

    def test_dependency_of_a_dependency_is_followed(self):
        leaf = self._mod('ArchipelagoLeaf.SC2Mod')
        self._mod('ArchipelagoMiddle.SC2Mod', 'ArchipelagoLeaf.SC2Mod')
        mission = self._map('ap_test', 'ArchipelagoMiddle.SC2Mod')
        closure = cache._dependency_closure(mission, self.mods)
        self.assertEqual(closure, [self.mods / 'ArchipelagoMiddle.SC2Mod', leaf])

    def test_packed_document_carrier_is_read(self):
        import mpyq
        mod = self._mod('ArchipelagoLeaf.SC2Mod')
        mission = self._map('ap_test')
        packed = self.maps / 'ArchipelagoCampaign' / 'ap_packed.SC2Map'
        with tempfile.TemporaryDirectory() as work:
            stage = Path(work) / packed.name
            lib = STORMLIB or cache._stormlib()
            handle = cache.C.c_void_p()
            self.assertTrue(lib.SFileCreateArchive(str(stage), 0x00300000, 8, cache.C.byref(handle)))
            info = Path(work) / 'DocumentInfo'
            info.write_bytes(_document(['ArchipelagoLeaf.SC2Mod']))
            self.assertTrue(lib.SFileAddFileEx(handle, str(info), cache._member_name('DocumentInfo'),
                                               0x80000200, 2, 2))
            self.assertTrue(lib.SFileCloseArchive(handle))
            shutil.copyfile(stage, packed)
        self.assertEqual(cache._dependency_closure(packed, self.mods), [mod])
        self.assertEqual(cache._dependency_closure(mission, self.mods), [])


@requires_stormlib
class ManifestReuse(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='mapcache-manifest-'))
        self.source = self.root / 'ArchipelagoLeaf.SC2Mod'
        (self.source / 'Base.SC2Data').mkdir(parents=True)
        (self.source / 'Base.SC2Data/GameData.xml').write_bytes(b'<Catalog><CUnit id="A"/></Catalog>')
        (self.source / 'DocumentInfo').write_bytes(b'<DocInfo/>')
        self.target = self.root / 'SlayZhCNRuntime' / self.source.name
        self.manifest = self.target.with_suffix('.source.json')
        self.files, self.signature = cache._source_signature(self.source)
        self.members = {path.relative_to(self.source).as_posix(): path for path in self.files}

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _stored(self):
        hashes = {name: cache._file_digest(path).hex() for name, path in self.members.items()}
        return cache._manifest_document(self.signature, hashes)

    def _shifted(self):
        shifted = {}
        for name, stamp in self.signature.items():
            if isinstance(stamp, list):
                shifted[name] = list(stamp)
            else:
                shifted[name] = stamp
        for name, stamp in shifted.items():
            if not name.startswith('__') and isinstance(stamp, list):
                stamp[1] += 1_000_000_000
        return shifted

    def test_identical_stat_reuses_the_cache(self):
        stored = self._stored()
        self.assertEqual(cache._manifest(stored, self.signature, self.members), stored)

    def test_mtime_change_with_same_content_repairs_the_manifest(self):
        stored = self._stored()
        shifted = self._shifted()
        repaired = cache._manifest(stored, shifted, self.members)
        self.assertIsNotNone(repaired)
        for name in self.members:
            self.assertEqual(repaired[name], shifted[name])
        self.assertEqual(repaired['__hashes'], stored['__hashes'])

    def test_mtime_change_with_different_content_rebuilds(self):
        stored = self._stored()
        shifted = self._shifted()
        (self.source / 'Base.SC2Data/GameData.xml').write_bytes(b'<Catalog><CUnit id="B"/></Catalog>')
        self.assertIsNone(cache._manifest(stored, shifted, self.members))

    def test_size_change_is_never_a_cache_hit(self):
        stored = self._stored()
        shrunk = self._shifted()
        shrunk['Base.SC2Data/GameData.xml'][0] += 1
        self.assertIsNone(cache._manifest(stored, shrunk, self.members))

    def test_derived_signature_change_rebuilds(self):
        stored = self._stored()
        shifted = self._shifted()
        shifted['Base.SC2Data/GameData.xml'].append('range-tech-6')
        self.assertIsNone(cache._manifest(stored, shifted, self.members))

    def test_legacy_manifest_without_hashes_rebuilds_once(self):
        stored = self._stored()
        del stored['__hashes']
        stored['__runtime_format'] = 3
        stored.pop('__package')
        self.assertIsNone(cache._manifest(stored, self._shifted(), self.members))

    def test_clean_build_ignores_the_stored_manifest(self):
        stored = self._stored()
        self.assertIsNone(cache._manifest(stored, self._shifted(), self.members, clean=True))

    def test_removed_member_rebuilds(self):
        stored = self._stored()
        shifted = self._shifted()
        del shifted['DocumentInfo']
        self.assertIsNone(cache._manifest(stored, shifted, self.members))


@requires_stormlib
class ColdBuild(unittest.TestCase):
    """The packaged name's members are verified by the archiver, not re-read."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='mapcache-build-'))
        self.source = self.root / 'ArchipelagoLeaf.SC2Mod'
        (self.source / 'Base.SC2Data').mkdir(parents=True)
        (self.source / 'Base.SC2Data/GameData.xml').write_bytes(b'<Catalog/>')
        (self.source / 'DocumentInfo').write_bytes(b'<DocInfo/>')
        (self.source / 'MapScript.galaxy').write_bytes(b'void InitMap() {}')
        self.target = self.root / 'SlayZhCNRuntime' / self.source.name

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_cold_build_verifies_only_the_boot_members(self):
        reads = []
        original = cache._archive_digest

        def counted(lib, archive, name):
            reads.append(name)
            return original(lib, archive, name)

        cache._archive_digest = counted
        try:
            cache._compiled_document(self.source, self.target)
        finally:
            cache._archive_digest = original
        self.assertEqual(sorted(reads), sorted(['DocumentInfo', 'MapScript.galaxy']))

    def test_cold_build_writes_hashes_and_second_call_hits(self):
        messages = []
        cache._compiled_document(self.source, self.target, progress=messages.append)
        manifest = json.loads(self.target.with_suffix('.source.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['__runtime_format'], cache._RUNTIME_FORMAT)
        self.assertIn('Base.SC2Data/GameData.xml', manifest['__hashes'])
        stamp = self.target.stat().st_mtime_ns
        progress = []
        cache._compiled_document(self.source, self.target, progress=progress.append)
        self.assertEqual(self.target.stat().st_mtime_ns, stamp)
        self.assertTrue(any('命中缓存' in message for message in progress))
        self.assertTrue(any('冷构建' in message for message in messages))

    def test_rewritten_mtime_reuses_the_package(self):
        cache._compiled_document(self.source, self.target)
        stamp = self.target.stat().st_mtime_ns
        os.utime(self.source / 'DocumentInfo', (1, 1))
        progress = []
        cache._compiled_document(self.source, self.target, progress=progress.append)
        self.assertEqual(self.target.stat().st_mtime_ns, stamp)
        self.assertTrue(any('内容未变' in message for message in progress))

    def test_changed_content_rebuilds_the_package(self):
        cache._compiled_document(self.source, self.target)
        (self.source / 'Base.SC2Data/GameData.xml').write_bytes(b'<Catalog><CUnit id="Z"/></Catalog>')
        cache._compiled_document(self.source, self.target)
        manifest = json.loads(self.target.with_suffix('.source.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['Base.SC2Data/GameData.xml'][0],
                         (self.source / 'Base.SC2Data/GameData.xml').stat().st_size)


@requires_stormlib
class CompiledMapSelection(unittest.TestCase):
    """compiled_map repackages only the mods the mission actually loads."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='mapcache-map-'))
        self.maps = self.root / 'Maps'
        self.campaign = self.maps / 'ArchipelagoCampaign'
        self.campaign.mkdir(parents=True)
        self.mods = self.root / 'Mods'
        self.mods.mkdir()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _mod(self, name, *dependencies):
        source = self.mods / name
        (source / 'Base.SC2Data').mkdir(parents=True)
        (source / 'Base.SC2Data/GameData.xml').write_bytes(b'<Catalog/>')
        (source / 'DocumentInfo').write_bytes(_document(dependencies))
        return source

    def test_unreferenced_mods_are_not_compiled(self):
        self._mod('ArchipelagoLeaf.SC2Mod')
        self._mod('ArchipelagoMiddle.SC2Mod', 'ArchipelagoLeaf.SC2Mod')
        self._mod('ArchipelagoUnused.SC2Mod')
        mission = self.campaign / 'ap_test.SC2Map'
        mission.mkdir()
        (mission / 'MapScript.galaxy').write_bytes(b'void InitMap() {}')
        (mission / 'DocumentInfo').write_bytes(_document(['ArchipelagoMiddle.SC2Mod']))
        compiled = []
        original = cache._compiled_document

        def record(source, target, **kwargs):
            compiled.append(Path(target).name)
            return original(source, target, **kwargs)

        cache._compiled_document = record
        try:
            result = cache.compiled_map(mission, self.maps)
        finally:
            cache._compiled_document = original
        self.assertEqual(result, self.maps / 'SlayZhCNRuntime/ap_test.SC2Map')
        self.assertEqual(sorted(compiled),
                         ['ArchipelagoLeaf.SC2Mod', 'ArchipelagoMiddle.SC2Mod', 'ap_test.SC2Map'])
        self.assertTrue((self.mods / 'SlayZhCNRuntime/ArchipelagoLeaf.SC2Mod').is_file())
        self.assertFalse((self.mods / 'SlayZhCNRuntime/ArchipelagoUnused.SC2Mod').exists())

    def test_progress_reports_each_step(self):
        self._mod('ArchipelagoLeaf.SC2Mod')
        mission = self.campaign / 'ap_test.SC2Map'
        mission.mkdir()
        (mission / 'MapScript.galaxy').write_bytes(b'void InitMap() {}')
        (mission / 'DocumentInfo').write_bytes(_document(['ArchipelagoLeaf.SC2Mod']))
        seen = []
        with self.assertLogs('Starcraft2', level='INFO') as logs:
            cache.compiled_map(mission, self.maps, progress=seen.append)
        self.assertTrue(any('模组 1/1' in message for message in seen))
        self.assertTrue(any('地图 ap_test.SC2Map' in message for message in seen))
        self.assertTrue(any('准备地图 ap_test.SC2Map' in message for message in seen))
        self.assertTrue(any('elapsed=' in line for line in logs.output))

    def test_progress_callback_failure_does_not_break_the_build(self):
        self._mod('ArchipelagoLeaf.SC2Mod')
        mission = self.campaign / 'ap_test.SC2Map'
        mission.mkdir()
        (mission / 'MapScript.galaxy').write_bytes(b'void InitMap() {}')
        (mission / 'DocumentInfo').write_bytes(_document(['ArchipelagoLeaf.SC2Mod']))

        def explode(message):
            raise RuntimeError('progress callback exploded')

        logging.getLogger('Starcraft2').disabled = True
        try:
            self.assertTrue(cache.compiled_map(mission, self.maps, progress=explode).is_file())
        finally:
            logging.getLogger('Starcraft2').disabled = False


class PricedMissionMapProgress(unittest.TestCase):
    def test_no_budget_leaves_the_map_untouched(self):
        from types import SimpleNamespace
        sentinel = SimpleNamespace(path='ignored.SC2Map')
        self.assertIs(cache.priced_mission_map(sentinel, 5), sentinel)

    def test_progress_is_reported_for_the_cached_variant(self):
        from types import SimpleNamespace
        root = Path(tempfile.mkdtemp(prefix='mapcache-budget-'))
        try:
            source = root / 'ap_test.SC2Map'
            source.write_bytes(b'not a real archive')
            import hashlib
            digest = hashlib.sha256(b'not a real archive').hexdigest()[:20]
            target = source.with_name(f'{source.stem}_budget_v1_150_{digest}.SC2Map')
            target.write_bytes(b'cached variant')
            seen = []
            with self.assertLogs('Starcraft2', level='INFO'):
                result = cache.priced_mission_map(SimpleNamespace(path=str(source)), 2, progress=seen.append)
            self.assertTrue(any('装备定价缓存' in message for message in seen))
            self.assertEqual(Path(result.path), target)
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
