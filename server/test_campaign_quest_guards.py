"""Check campaign objective guards against the installed editable maps."""
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, patch
from xml.etree import ElementTree as ET

import test_save_durability  # Configure portable runtime imports.
import slay_mapcache as cache
from worlds._sc2common.bot import main
from worlds._sc2common.bot.data import Status


ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT.parent / 'Maps/ArchipelagoCampaign'
ROGUE = ROOT / 'runtime/Runtime/Archipelago/APRogue.galaxy'


class CampaignQuestGuards(unittest.TestCase):
    def test_quillgor_guard_follows_the_native_morph_chain(self):
        script = ROGUE.read_text('utf8')
        def body(name):
            return re.search(r'^(?:bool|void|unitgroup|unit) ' + name +
                             r'\([^;\n]*\) \{(.*?)^\}', script, re.M | re.S).group(1)

        kinds = ('SpaceCowMedium', 'SpaceCowSmall', 'SpaceCowCorpse', 'MediumTastyCorpse')
        predicate = body('APRG_IsQuillgorObjectiveType')
        for kind in kinds:
            self.assertIn(f'kind == "{kind}"', predicate)
        for name in ('EnemyMobileUnits', 'ExcludeHostileCandidate', 'ExcludeOwnedCandidate',
                     'ExcludeMobileCandidate', 'IsSlayDamageProtected', 'SlayEffectOverlapsNullCircuit',
                     'RespawnBossExcluded', 'DeathSpawnExcluded', 'DeathProxy',
                     'TryAutonomousUnitOrder', 'EnemySpearPlayerTarget', 'RandomEnemyUnitForOwner',
                     'PotionActivate', 'TickPotionEffects'):
            self.assertIn('APRG_IsQuillgorObjective', body('APRG_' + name), name)
        self.assertIn('APRG_EnemyMobileUnits(player)', body('APRG_ApplyOccasionalEnemyReplacement'))
        fatal = body('APRG_ResolveFatalLifeLoss')
        self.assertLess(fatal.index('"SpaceCowCorpse", u)'), fatal.index('APRG_IsQuillgorObjective(u)'))
        self.assertLess(fatal.index('APRG_IsQuillgorObjective(u)'), fatal.index('UnitKill(u)'))
        mission = 'ap_waking_the_ancient'
        source = self.source(mission)
        path = source / cache._ROOTED_TUNNEL_UNIT_DATA
        self.assertIn('quillgor-guard-1', cache._source_signature(source)[1][cache._ROOTED_TUNNEL_UNIT_DATA])
        for map_id in (mission, 'ap_fire_in_the_sky'):
            catalog = ET.fromstring(cache._rooted_tunnel_map_catalog(path, map_id=map_id))
            for kind in kinds:
                xpath = f"CUnit[@id='{kind}']/BehaviorArray[@Link='AP_MindControlImmune']"
                self.assertEqual(len(catalog.findall(xpath)), int(map_id == mission), kind)

    def test_direct_lethal_damage_and_clone_targeting(self):
        script = ROGUE.read_text('utf8')
        fatal = script.split('void APRG_ResolveFatalLifeLoss(unit u) {')[1].split('\n}')[0]
        for unit, behavior, effect in (('SpaceCowMedium', 'SpaceCowDontDie', 'SpaceCowCorpse'),
                                       ('NarudEpilogue', 'NarudEpilogueDontDie', 'NarudEpilogueLowHPSet')):
            branch = fatal.split(f'UnitGetType(u) == "{unit}"')[1].split('}')[0]
            self.assertIn(f'UnitHasBehavior(u, "{behavior}")', branch)
            self.assertIn(f'UnitCreateEffectUnit(u, "{effect}", u);', branch)
            self.assertNotIn('UnitKill(', branch)
        targets = script.split('unit APRG_CloneAttackTarget(unit clone, int player) {')[1].split('\n}')[0]
        self.assertEqual(targets.count('UnitPathableToPoint('), 2)
        self.assertEqual(targets.count('distance >= bestDistance) { continue; }\n        if (groundClone'), 2)

    def source(self, mission):
        source = next(MAPS.glob('*/' + mission + '.SC2Map'), None)
        if not source:
            self.skipTest('Requires the installed campaign maps')
        return source

    def test_gui_and_compiled_mission_guards(self):
        for mission in sorted(cache._QUEST_MAPS):
            with self.subTest(mission=mission):
                source = self.source(mission)
                _, signature = cache._source_signature(source)
                for member in ('MapScript.galaxy', 'Triggers'):
                    self.assertTrue(any(str(v).startswith('campaign-quest-') for v in signature[member]))
                original = (source / 'Triggers').read_bytes()
                gui = ET.fromstring(cache._quest_gui(original, mission))
                baseline = ET.fromstring(original)
                script = cache._quest_script((source / 'MapScript.galaxy').read_bytes(), mission).decode()
                def keys(doc):
                    return {(node.get('Type'), node.get('Id')) for node in doc.findall('Element')}
                added = keys(gui) - keys(baseline)
                refs = [(edge.get('Type'), edge.get('Id')) for node in gui.findall('Element')
                        for edge in node if not edge.get('Library')]
                for key in added:
                    self.assertIn(key[0], ('Param', 'FunctionCall'))
                    self.assertEqual(refs.count(key), 1, key)
                for key in keys(baseline) - keys(gui):
                    self.assertNotIn(key, refs)
                if mission == 'ap_echoes_of_the_future':
                    defeat = script.split('bool gt_DefeatZeratulDies_Func (')[1].split('\n}')[0]
                    self.assertIn('EventUnit() == gv_zeratul', defeat)
                    self.assertNotIn('UnitGetType(EventUnit())', defeat)
                    self.assertIn('c_deathTypeRemove', defeat)
                    self.assertIsNotNone(gui.find("Element[@Id='11B12BC2']/Variable[@Id='F2C77C45']"))
                elif mission == 'ap_fire_in_the_sky':
                    death = script.split('bool gt_GorgonDestroyed_Func (')[1].split('\n}')[0]
                    self.assertIn('gv_clear2FireCheckCount = 1;', death)
                    self.assertIn('gv_cinematicSkipCheck == false', death)
                    self.assertEqual(death.count('TriggerExecute(gt_GorgonLaunchSchedule,'), 1)
                    self.assertEqual(script.count('TriggerExecute(gt_GorgonFirstCruiser02, true, false);'), 1)
                    self.assertIn('gv_gorgonPing != c_invalidPingId', script)
                else:
                    _, loop, _, group = cache._QUEST_SWEEPS[mission]
                    for suffix in ('', '2'):
                        remove = f'UnitGroupRemove({group}, lib5BD4895D_gv_aP_Core_controller{suffix});'
                        self.assertLess(script.index(remove), script.index(f'auto{loop}_g = {group};'))
                    self.assertEqual(script.count('lib5BD4895D_gv_aP_Core_locationVictory);'), 2)
                    if mission == 'ap_into_the_void':
                        self.assertIn('UnitRefFromVariable("gv_narud")', script)
                        self.assertIn('auto3021CD9F_at <= 10.0', script)
                        self.assertIn('NarudEpilogueLowHPSet', script)
                        self.assertEqual(len(gui.findall("Element[@Id='AE1EA5C5']/Event")), 2)

    def test_liberty_hero_attributes(self):
        source = self.source('ap_echoes_of_the_future')
        path = source / cache._ROOTED_TUNNEL_UNIT_DATA
        self.assertIn('liberty-heroic-1', cache._source_signature(source)[1][cache._ROOTED_TUNNEL_UNIT_DATA])
        for wol in (False, True):
            catalog = ET.fromstring(cache._rooted_tunnel_map_catalog(path, wol_cards=wol))
            for link in ('Zeratul', 'Hyperion', 'Mothership', 'Artanis', 'AP_Zeratul', 'AP_SOAMothershipv4'):
                self.assertEqual(len(catalog.findall(f"CUnit[@id='{link}']/Attributes[@index='Heroic'][@value='1']")), int(wol))


class CampaignExit(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_only_after_confirmed_victory_without_results(self):
        for mission, complete, status, calls in (
                ('ap_devils_playground', True, Status.in_game, 2),
                ('ap_into_the_void', True, Status.in_game, 2),
                ('ap_devils_playground', True, Status.ended, 3),
                ('ap_devils_playground', False, Status.in_game, 3),
                ('ap_the_dig', True, Status.in_game, 3)):
            with self.subTest(mission=mission, complete=complete, status=status):
                bridge = NS(mission_completed=complete, minerals=1442, slay_physical_mission=NS(map_file=mission))
                client = NS(slay_active_ai=bridge, _status=status)
                async def ping():
                    if client.ping.await_count >= 3:
                        client._status = Status.launched
                client.ping = AsyncMock(side_effect=ping)
                loop = NS(time=lambda: max(0, client.ping.await_count - 1) * 100)
                with patch.object(main, 'asyncio', NS(get_running_loop=lambda: loop, sleep=AsyncMock(),
                                                      wait_for=main.asyncio.wait_for)):
                    await main._wait_for_results_exit(client)
                self.assertEqual(client.ping.await_count, calls)
