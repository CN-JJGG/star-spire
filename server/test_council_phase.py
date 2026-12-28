"""Static contract checks for exactly the command cards and phase hooks shipped by the launcher."""
from collections import Counter
from pathlib import Path
import re
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
AP = ROOT / 'runtime/Runtime/Archipelago'
sys.path.insert(0, str(AP))
import slay_mapcache as cache
import slay_kerrigan_feedback as feedback
import slay_kerrigan_field as field
import slay_kerrigan_swarm as swarm


class FieldChecks(unittest.TestCase):
    def test_native_passive_cards(self):
        native = (AP/'SpireKerriganSwarm.galaxy').read_text('utf8')
        forms = set(re.findall(r'k=="([^"]+)"',native.split('int KaType(unit u){')[1].split('void KaFlag')[0]))
        cards = field.command_cards()
        xml = ET.fromstring(swarm.catalog())
        self.assertEqual({u.get('id') for u in cards.findall('CUnit')},forms)
        keys = Counter((e.tag,e.get('id')) for e in xml if e.get('id'))
        self.assertEqual([k for k,v in keys.items() if v>1],[])
        buttons = {e.get('id') for e in xml.findall('CButton')}
        gates = {e.get('id') for e in xml.findall('CRequirement')+cards.findall('CRequirement')}
        for u in cards.findall('CUnit'):
            main = u.find("CardLayouts[@index='0']")
            page = u.find("CardLayouts[@CardId='KaPs']")
            self.assertIsNotNone(main.find("LayoutButtons[@Face='KaPass'][@SubmenuCardId='KaPs'][@Requirements='KaCouncil']"))
            self.assertIsNotNone(page.find("LayoutButtons[@Type='CancelSubmenu'][@Row='2'][@Column='4']"))
            for card in (main,page):
                for level in range(1,4):
                    cells=set()
                    for b in card:
                        face=b.get('Face')
                        if face.startswith('Ka'):
                            self.assertIn(face,buttons)
                            self.assertIn(b.get('Requirements'),gates)
                        if card==main and b.get('Type')=='Passive':continue  # hidden when council is open
                        if face.startswith('KaSpec') and not face.endswith(f'L{level}'):continue
                        cell=(int(b.get('Row')),int(b.get('Column')))
                        self.assertNotIn(cell,cells,(u.get('id'),cell))
                        cells.add(cell)
        for i in range(1,29):
            for level in range(1,4):
                self.assertIn(f'KaSpec{i}L{level}',buttons)
        self.assertEqual(len([k for k in buttons if k.startswith('KaLab')]),44)

    def test_visible_procs(self):
        xml=ET.parse(AP/'SpireKerriganSwarm.xml')
        for lang in ('zhCN','enUS'):
            labels=swarm.strings(lang)
            for suffix in feedback.PROC:
                b=xml.find(f"CBehaviorBuff[@id='Ka{suffix}']")
                self.assertIsNone(b.find("InfoFlags[@index='Hidden'][@value='1']"))
                self.assertTrue(b.find('InfoIcon').get('value').endswith('.dds'))
                for key in ('Name','Tooltip'):
                    self.assertTrue(labels[b.find(key).get('value')])
            for hidden in ('Eligible','Count16','Wait1','Tracking','Open1'):
                self.assertIsNotNone(xml.find(f"CBehaviorBuff[@id='Ka{hidden}']/InfoFlags[@index='Hidden'][@value='1']"))
        self.assertIn('KaZoneAcid',{e.get('id') for e in xml.findall('CActorModel')})
        self.assertEqual((AP/'SpireKerriganSwarm.xml').read_text('utf8'),swarm.catalog())

    def test_all_expansion_hooks(self):
        maps=ROOT.parent/'Maps/ArchipelagoCampaign'
        if not maps.is_dir(): self.skipTest('Campaign source needed')
        expected=set(cache._COMBAT_PHASE_CLEANUP)|set(cache._VOID_EXPANSION_CLEANUP)
        checked=set()
        for script in maps.glob('*/ap_*.SC2Map/MapScript.galaxy'):
            mid=script.parent.stem
            data=script.read_text('utf-8-sig')
            # Repeated playable-region changes include mission finales, cinematics
            # and the reversible Night Terrors bonus rooms. Do not gate those.
            regions=set(re.findall(r'\bRegionPlayableMapSet\(([^;]+);',data))
            if len(regions)>1 and mid not in {'ap_rendezvous','ap_havens_fall','ap_night_terrors'}:
                self.assertIn(mid,expected)
            if mid not in expected|{'ap_rendezvous'}:continue
            text=cache._void_wave_production(cache._campaign_dialogue(script.read_bytes()).decode(),mid)
            if mid in cache.slay_nova_campaign.HANDOFF:
                text=cache.slay_nova_campaign.adapt(text.replace('\r\n','\n'),mid)
            if mid=='ap_rendezvous':
                self.assertNotIn('SpireVoidOpenPhase();',text)
                self.assertNotIn('APRG_OpenCombatPhase();',text)
                continue
            checked.add(mid)
            macro=mid in cache._COMBAT_PHASE_CLEANUP
            flag='g_aprgRequiresCombatPhase' if macro else 'spireVoidAwaitingExpansion'
            self.assertEqual(text.count(flag+' = true;'),1)
            self.assertLess(text.index(flag+' = true;'),text.index('    InitTriggers();',text.index('void InitMap () {')))
            callbacks=[cache._COMBAT_PHASE_CLEANUP[mid]] if macro else cache._VOID_EXPANSION_CLEANUP[mid]
            for cb in callbacks:
                func=text.split('bool gt_'+cb+'_Func (',1)[1].split('\n}',1)[0]
                self.assertIn('APRG_OpenCombatPhase();' if macro else 'SpireVoidOpenPhase();',func)
        self.assertEqual(checked,expected)

    def test_drill_warmup_begins_only_at_spawn(self):
        g=(AP/'APRogue.galaxy').read_text('utf8')
        gate=g.split('bool APRG_MutationSpawnsReady() {',1)[1].split('\n}',1)[0]
        self.assertLess(gate.index('if (g_aprgRendezvous)'),gate.index('if (spireVoidAwaitingExpansion) { return false; }'))
        self.assertIn('return g_aprgCombatPhaseStarted &&',gate)
        spawn=g.split('void APRG_TrySpawnEnemyDrill(int player) {',1)[1].split('\n}',1)[0]
        self.assertLess(spawn.index('!APRG_MutationSpawnsReady()'),spawn.index('created = UnitCreate('))
        self.assertLess(spawn.index('c_unitCountAlive) > 0'),spawn.index('g_aprgEnemyDrillReadyAt = GameGetMissionTime() + 180.0;'))
        self.assertIn('g_aprgEnemyDrillResumeTime = g_aprgEnemyDrillReadyAt;',spawn)
        self.assertIn('UnitBehaviorAdd(g_aprgEnemyMutationDrill, "SpireDrillWarmup"',spawn)
        self.assertEqual(re.findall(r'g_aprgEnemyDrillReadyAt = (?!-1\.0)([^;]+);',g),['GameGetMissionTime() + 180.0'])
        self.assertIn('spawnsReady = APRG_MutationSpawnsReady();',g)
        self.assertRegex(g,r'if \(spawnsReady && [^\n]+APRG_MUT_DRAKKEN_DRILL[^\n]+APRG_EXT3_MUT_HEAVILY_DEFENDED_DRAKKEN[^\n]+\n +APRG_TrySpawnEnemyDrill\(player\);')
        tick=g.split('void APRG_TickEnemyDrillTargetLimit(fixed now) {',1)[1].split('\n}',1)[0]
        self.assertLess(tick.index('now < g_aprgEnemyDrillResumeTime'),tick.index('UnitBehaviorRemove('))
        self.assertIn('g_aprgEnemyDrillReadyAt = -1.0;',tick)
        for locale in ('zhCN','enUS'):
            self.assertIn('Behavior/Tooltip/SpireDrillWarmup=',cache._field_strings(locale).decode('utf8'))

    def test_no_early_curse_or_hybrids(self):
        void=(AP/'SpireVoidCurse.galaxy').read_text('utf8')
        start=void.split('void SpireVoidStart(',1)[1].split('\n}',1)[0]
        for k in ['spireVoidAct = act;', 'spireVoidRiftsEnabled = true;', 'spireVoidActive=true;', 'spireVoidOpening=','TriggerAddEventUnitCreated']:
            self.assertLess(start.index('return;'),start.index(k))
        self.assertIn('spireVoidAwaitingExpansion || (g_aprgRequiresCombatPhase && !g_aprgCombatPhaseStarted)',start)
        self.assertIn('SpireVoidStart(spireVoidPendingFactions, act, spireVoidPendingAdaptive);',void)
        opened=void.split('void SpireVoidOpenPhase() {',1)[1].split('\n}',1)[0]
        self.assertLess(opened.index('if (spireVoidPhaseStart >= 0.0) { return; }'),opened.index('APRG_ResetDeploymentClocks(spireVoidPhaseStart);'))
        self.assertLess(opened.index('APRG_ResetDeploymentClocks('),opened.index('if (act > 0)'))
        reset=(AP/'APRogue.galaxy').read_text('utf8').split('void APRG_ResetDeploymentClocks(fixed now) {',1)[1].split('\n}',1)[0]
        self.assertIn('g_apcm4NextBot = now + 180.0;',reset)
        self.assertNotIn('g_aprgEnemyDrillReadyAt',reset)
        self.assertIn('SpireVoidOpenPhase();',(AP/'APRogue.galaxy').read_text('utf8'))
        host=(AP/'SpireHost.galaxy').read_text('utf8').split('void SpireHostWave(',1)[1]
        self.assertLess(host.index('!APRG_MutationSpawnsReady()'),host.index('SpireHostAir('))

    def test_player_spawn_mapping(self):
        field=(AP/'SevenShell.galaxy').read_text('utf8')
        self.assertIn('APRG_PlayerSpawnCatalogTypeForPlayer(k,nmPlayer)',field)
        self.assertIn('id=NMCombatLink(k);if(id!=""){nmGrave',field)
        self.assertIn('k=NMCombatLink(k);',field)
        self.assertNotIn('nmGrave[nmSaveCount%20]=k;',field)

    def test_seven_base_reserve(self):
        import slay_seven as seven
        script=(AP/'SevenShell.galaxy').read_text('utf8')
        xml=ET.fromstring(seven.catalog())
        for name in ('NMEmpty','NMOne','NMReserve'):
            buff=xml.find(f"CBehaviorBuff[@id='{name}']")
            self.assertIsNone(buff.find("DamageResponse"))
            self.assertIn("guardianshell",buff.find("InfoIcon").get("value"))
            for locale in ('zhCN','enUS'):
                for tag in ('Name','Tooltip'):
                    self.assertIn(buff.find(tag).get('value'),seven.strings(locale))
        self.assertIn('NMBaseReserve(UnitGroupUnit(nmBases,i))',script)
        self.assertIn('TriggerAddEventUnitChangeOwner(TriggerCreate("NMBaseOwnerChanged")',script)
        self.assertIn('nmCharge=MaxI(0,nmCharge+n)',script)
        self.assertIn('NMBaseReserve(u);',script.split('void NMEquip(unit u){',1)[1].split('\n}',1)[0])
        self.assertIn('nmCharge==0){NMPut(u,"NMEmpty")',script)
        self.assertIn('nmCharge==1){NMPut(u,"NMOne")',script)
        self.assertIn('nmCharge>=2){NMStacks(u,"NMReserve"',script)

    def test_killbots_start_at_handoff(self):
        coop=(AP/'APAdaptedCoop.galaxy').read_text('utf8')
        self.assertIn('fixed g_apcm4NextBot = -1.0;',coop)
        self.assertEqual(coop.count('APCM4_SpawnBot();'),1)
        tick=coop.split('bool APCM4_Tick(',1)[1].split('\n}',1)[0]
        guard=tick.index('!APRG_MutationSpawnsReady()')
        arm=tick.index('else if (g_apcm4NextBot < 0.0) { g_apcm4NextBot = now + 180.0; }')
        self.assertLess(guard,arm)
        self.assertLess(arm,tick.index('else if (now >= g_apcm4NextBot)'))
        spawn=coop.split('void APCM4_SpawnBot() {',1)[1].split('\n}',1)[0]
        for cond in ('!APRG_MutationSpawnsReady()', 'GameGetMissionTime() < g_apcm4NextBot'):
            self.assertLess(spawn.index(cond),spawn.index('UnitCreate('))
        overlay=dict(cache._trigger_overlay_members(ROOT/'runtime/BattleUI'))
        self.assertEqual(overlay['Base.SC2Data/Scripts/APAdaptedCoop.galaxy'],AP/'APAdaptedCoop.galaxy')

    def test_commander_timer_anchors(self):
        maps=ROOT.parent/'Maps/ArchipelagoCampaign'
        if not maps.is_dir(): self.skipTest('Campaign source needed')
        checked=set()
        for path in maps.glob('*/ap_*.SC2Map/MapScript.galaxy'):
            mid=path.parent.stem
            src=path.read_text('utf-8-sig')
            out=cache._commander_timers(src,mid)
            if mid in ('ap_domination','ap_the_infinite_cycle','ap_devils_playground'):
                self.assertEqual(src,out)
                continue
            count=len(re.findall(r'\b\w*TimerWindowCreate2?\(',src))
            self.assertEqual(out.count('SpireTimerCreated(TimerWindowLastCreated());'),count,mid)
            if count:
                checked.add(mid)
                self.assertEqual(out.count('SpireTimerClosed('),src.count('TimerWindowDestroy('),mid)
        self.assertTrue({'ap_rendezvous','ap_zero_hour','ap_sky_shield','ap_trouble_in_paradise'} <= checked)
        for path in (AP/'APRogue.galaxy',AP/'APRogueStukov.galaxy',ROOT/'runtime/BattleUI/Imperial/APRogueMengsk.galaxy'):
            self.assertIn('SpireCommanderBarEnabled();',path.read_text('utf8'))

    def test_feedback_char_only(self):
        xml=ET.fromstring(cache._brood_member('BehaviorData.xml',b'<Catalog></Catalog>'))
        except_queen=xml.find("CValidatorUnitType[@id='SpireNotCharQueen']")
        self.assertEqual(except_queen.find("Value").get("value"),'KerriganChar')
        self.assertEqual(except_queen.find("Find").get("value"),'0')
        self.assertEqual(except_queen.find("WhichUnit").get("Value"),'Target')
        for effect in ('AP_FeedbackSet','SpireExperiment_SEFeedbackSet'):
            self.assertIsNotNone(xml.find(f"CEffectSet[@id='{effect}']/ValidatorArray[@value='SpireNotCharQueen']"))
        self.assertEqual(len(xml.findall("CAbilEffectTarget/AutoCastValidatorArray[@index='1'][@value='SpireNotCharQueen']")),5)
