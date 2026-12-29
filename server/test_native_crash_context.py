"""SC2 writes script access violations to Crash, not the Error report folder."""
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime/Runtime/Archipelago'))
import slay_launch_api as api


class NativeCrashContextTest(unittest.TestCase):
    def test_in_game_crash_keeps_only_sanitized_fields(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            now = time.time()
            record = {'joined': True, 'process_state_before_cleanup': {'exit_code': 1}}
            process = SimpleNamespace(_slay_startup_started=now-30, _slay_startup_record=record)

            def report(stamp, kind):
                folder = root / (time.strftime('%Y-%m-%d %H.%M.%S', time.localtime(stamp)) + ' Test ' + kind)
                folder.mkdir()
                (folder / (folder.name + '.txt')).write_text(
                    '<ErrorType> ACCESS_VIOLATION (0xC0000005)\n<ComputerUser> must-not-leak\n'
                    '<Set.FunctionContext>   TrigFunc SpireVoidPulse\nGameLoop   9247\n'
                    'GameTime    577.9375\nPagefile Usage    17    36    2,097,152\n', encoding='utf8')

            with patch.object(api, 'startup_log_directories', return_value=[root]):
                report(now-60, 'Error')
                self.assertIsNone(api._recent_native_error(process))
                report(now, 'Crash')
                with self.assertLogs(api.LOG, level='ERROR') as output:
                    self.assertIsNone(api.capture_startup_failure(process, RuntimeError()))
                self.assertEqual(record['native_error'], dict(error_type='ACCESS_VIOLATION',
                    trigger='SpireVoidPulse', game_loop=9247, game_seconds=577.9375, game_commit_mib=2))
                self.assertNotIn('must-not-leak', str(output.output))
                report(now, 'Error')
                self.assertIsNone(api._recent_native_error(process))

    def test_do_not_report_arbitrary_debug_context(self):
        self.assertEqual({}, api._native_memory_report('<Set.FunctionContext>  TrigFunc Test user-data'))
