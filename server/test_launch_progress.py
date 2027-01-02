"""Launch preparation sub-step snapshots stay small and never invent progress."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
AP = ROOT / 'runtime/Runtime/Archipelago'
sys.path.insert(0, str(AP))
import slay_launch
import slay_mapcache


class CompileProgressDetailTest(unittest.TestCase):
    def test_module_steps_include_the_final_map_step(self):
        state = {}
        start = slay_launch._compile_progress_detail(
            '准备地图 ap_test.SC2Map：需要编译 2 个模组', state)
        self.assertEqual(start['current'], 0)
        self.assertEqual(start['total'], 3)
        first = slay_launch._compile_progress_detail(
            '模组 1/2 ArchipelagoPlayer.SC2Mod 扫描源文件 ArchipelagoPlayer.SC2Mod', state)
        self.assertEqual((first['current'], first['total']), (1, 3))
        self.assertIn('模组 1/2', first['detail'])
        second = slay_launch._compile_progress_detail(
            '模组 2/2 ArchipelagoTriggers.SC2Mod 写入运行时包 ArchipelagoTriggers.SC2Mod', state)
        self.assertEqual((second['current'], second['total']), (2, 3))
        mission = slay_launch._compile_progress_detail(
            '地图 ap_test.SC2Map 准备冷构建 ap_test.SC2Map（120 个成员）', state)
        self.assertEqual((mission['current'], mission['total']), (3, 3))

    def test_unquantified_steps_keep_only_the_detail_text(self):
        state = {}
        snapshot = slay_launch._compile_progress_detail('校验任务地图与模组依赖', state)
        self.assertEqual(snapshot, {'detail': '校验任务地图与模组依赖'})
        self.assertEqual(state, {})

    def test_map_step_without_a_module_total_is_indeterminate(self):
        state = {}
        snapshot = slay_launch._compile_progress_detail('地图 ap_test.SC2Map 扫描源文件', state)
        self.assertNotIn('current', snapshot)
        self.assertNotIn('total', snapshot)


class StageProgressTest(unittest.TestCase):
    def test_new_stage_clears_stale_compile_detail(self):
        ctx = SimpleNamespace(
            slay_launch_progress=Mock(),
            slay_launch_progress_detail={'detail': '模组 1/2', 'current': 1, 'total': 3},
        )
        slay_launch.stage(ctx, '正在准备快捷键配置', preparing=True)
        self.assertIsNone(ctx.slay_launch_progress_detail)
        ctx.slay_launch_progress.assert_called_once()
        stage, token, elapsed = ctx.slay_launch_progress.call_args.args
        self.assertEqual((stage, elapsed), ('正在准备快捷键配置', 0))
        self.assertIsNotNone(token)


class MapcacheProgressTest(unittest.TestCase):
    def test_compiled_map_reports_every_archipelago_mod_and_the_map(self):
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            maps = root / 'Maps'
            source = maps / 'ArchipelagoCampaign' / 'WoL' / 'ap_test.SC2Map'
            source.mkdir(parents=True)
            mods = root / 'Mods'
            for name in ('ArchipelagoPlayer.SC2Mod', 'ArchipelagoTriggers.SC2Mod', 'Unrelated.SC2Mod'):
                (mods / name).mkdir(parents=True)
            calls = []
            messages = []

            def fake_compiled(src, target):
                calls.append((Path(src).name, Path(target).as_posix()))
                return Path(target)

            with patch.object(slay_mapcache, '_compiled_document', fake_compiled):
                with slay_mapcache.progress_sink(messages.append):
                    result = slay_mapcache.compiled_map(source, maps)

            self.assertEqual(Path(result), maps / 'SlayZhCNRuntime' / 'WoL' / 'ap_test.SC2Map')
            self.assertEqual([name for name, _ in calls],
                             ['ArchipelagoPlayer.SC2Mod', 'ArchipelagoTriggers.SC2Mod', 'ap_test.SC2Map'])
            self.assertEqual(messages, [
                '准备地图 ap_test.SC2Map：需要编译 2 个模组',
                '模组 1/2 ArchipelagoPlayer.SC2Mod',
                '模组 2/2 ArchipelagoTriggers.SC2Mod',
                '地图 ap_test.SC2Map',
            ])
            self.assertIsNone(slay_mapcache._ACTIVE_PROGRESS)


if __name__ == '__main__':
    unittest.main()
