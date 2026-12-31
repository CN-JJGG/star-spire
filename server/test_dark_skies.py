"""Dark Skies' campaign wave quota must survive removal without UnitDied."""
from collections import Counter
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'Maps/ArchipelagoCampaign/NCO/ap_dark_skies.SC2Map'
sys.path.insert(0, str(ROOT / 'runtime/Runtime/Archipelago'))
import slay_mapcache as cache


@unittest.skipUnless(SOURCE.is_dir(), 'Requires Dark Skies campaign source')
class DarkSkies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (SOURCE / 'MapScript.galaxy').read_text(encoding='utf-8-sig')
        cls.script = cache._void_wave_production(cls.raw, 'ap_dark_skies')

    def test_all_stages_use_live_fleet_and_preserve_timers(self):
        live = 'UnitGroupCount(gv_enemyGroups[0], c_unitCountAlive)'
        self.assertNotRegex(self.script, r'gv_currentEnemyUnits (?:>=|<) gv_enemyUnitsRemaining')
        self.assertEqual(self.script.count(live + ' >= gv_enemyUnitsRemaining'), 59)
        self.assertEqual(self.script.count(live + ' < gv_enemyUnitsRemaining'), 10)
        self.assertEqual(self.script.count(live + ' < libNtve_gf_DifficultyValueInt('), 8)
        self.assertEqual(self.script.count('if ((gv_enemyUnitsRemaining <= 0)) {\n'
                                           '                return true;\n            }\n'
                                           '            if ((' + live + ' >= gv_enemyUnitsRemaining)) {\n'
                                           '                break;'), 8)
        for stage in range(1, 5):
            entry = f'TriggerExecute(gt_AmbientWaves{stage}, true, false);'
            self.assertEqual(self.script.count(entry), 1)
        self.assertEqual(self.script.count('SpireVoidReinforceWave('), 23)
        self.assertEqual(self.script.count('Wait('), self.raw.count('Wait('))
        with self.assertRaisesRegex(ValueError, 'fleet guards changed'):
            cache._dark_skies_fleet(self.raw.replace('gv_currentEnemyUnits >=', '0 >=', 1))

    def test_control_removes_the_same_target_and_final_wipe_can_finish(self):
        control = self.script.split('bool gt_ProtossUnitMindControlled_Func (')[1].split('\n}')[0]
        target = 'lib15EF4C78_gf_AP_Player_UnitMindControlledEventTarget()'
        self.assertIn('UnitGroupHasUnit(gv_enemyGroups[0], ' + target, control)
        for lane in range(4):
            self.assertIn(f'UnitGroupRemove(gv_enemyGroups[{lane}], {target});', control)
        self.assertEqual(control.count('gf_DecrementProtossUnitCounter();'), 1)
        final = self.script.split('bool gt_JinaraDies2_Func (')[1].split('\n}')[0]
        victory = 'TriggerExecute(gt_VictoryDefeattheDeathFleetCompleted, true, false);'
        self.assertLess(final.index('gv_enemyUnitsRemaining = 0;'), final.index('UnitKill('))
        self.assertLess(final.index('UnitKill('), final.index(victory))
        self.assertEqual(self.script.count(victory), 2)

    def test_private_gui_references_and_cache_invalidation(self):
        signature = cache._source_signature(SOURCE)[1]
        for name in ('MapScript.galaxy', 'Triggers'):
            self.assertIn('nova-lane-2', signature[name])
        raw = (SOURCE / 'Triggers').read_bytes()
        gui = ET.fromstring(cache._dark_skies_gui(raw))
        old = {(e.get('Type'), e.get('Id')) for e in ET.fromstring(raw).findall('Element')}
        nodes = {(e.get('Type'), e.get('Id')): e for e in gui.findall('Element')}
        self.assertEqual(len(nodes), len(gui.findall('Element')))
        self.assertEqual(len(gui.findall(".//Variable[@Id='E608C4F2']")), 3)  # writes
        refs = Counter((e.get('Type'), e.get('Id')) for node in nodes.values()
                       for e in node if not e.get('Library'))
        added = nodes.keys() - old
        self.assertTrue(all(refs[key] == 1 for key in added))
        self.assertEqual(sum(nodes[key].find("FunctionDef[@Id='83B4BF45']") is not None
                             for key in added), 69)
        last = nodes['Trigger', '0C61D10B'].findall('Action')[-1]
        finish = nodes['FunctionCall', last.get('Id')]
        self.assertEqual(finish.find('FunctionDef').get('Id'), '00000116')
        self.assertTrue(any(nodes['Param', p.get('Id')].find("ValueElement[@Id='5B7358E1']") is not None
                            for p in finish.findall('Parameter')))
