"""Check the generated scripts for the two campaign Time Stop adapters."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime/Runtime/Archipelago"))
import slay_mapcache as cache


class CampaignTimeStopTest(unittest.TestCase):
    def test_native_duration_and_cache(self):
        maps = ROOT.parent / "Maps/ArchipelagoCampaign/LotV"
        if not maps.is_dir():
            self.skipTest("Requires editable LotV mission sources")
        for stem in ("ap_salvation", "ap_into_the_void"):
            with self.subTest(mission=stem):
                source = maps / (stem + ".SC2Map")
                raw = (source / "MapScript.galaxy").read_bytes()
                script = cache._campaign_time_stop(raw, source.name.lower())
                self.assertNotIn(b"CatalogFieldValueGetAsFixed(", script)
                duration = (b'StringToFixed(CatalogFieldValueGet(c_gameCatalogBehavior, '
                            b'lv_timeStop, "Duration", EventPlayer()))')
                self.assertEqual(script.count(duration), 1)
                self.assertIn(b"if (lv_pauseGeneration == spireTimeStopPauseGeneration)", script)
                for effect in (b"SOATimeFreeze", b"AP_SOATimeFreeze"):
                    self.assertIn(b'TriggerAddEventPlayerEffectUsed(gt_PerformanceHandleTimeStopApply, 1, "'
                                  + effect + b'");', script)
                _, signature = cache._source_signature(source)
                self.assertIn("campaign-time-stop-2", signature["MapScript.galaxy"])
