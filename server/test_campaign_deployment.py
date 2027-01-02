"""Regressions for campaign-only drill exclusions and mutation deployment clocks."""
from pathlib import Path
import re
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT.parent / 'Maps/ArchipelagoCampaign'
AP = ROOT / 'runtime/Runtime/Archipelago'
sys.path.insert(0, str(AP))
import slay_mapcache as cache


class CampaignDeployment(unittest.TestCase):
    def test_drill_uses_one_damage_channel_and_a_range_gated_target_beam(self):
        weapon = 'AP_PS_LaserDrillTripodLaserBeam'
        raw = f"""<Catalog>
            <CWeaponLegacy id="{weapon}">
                <Range value="100"/><Effect value="AP_PS_LaserDrillTripodCreatePersistent"/>
                <TargetFilters value="Visible;MapBoss"/>
            </CWeaponLegacy>
            <CWeaponLegacy id="Other"><Effect value="OtherChannel"/></CWeaponLegacy>
        </Catalog>""".encode()
        fixed = cache._summon_drill_weapon(raw)
        self.assertEqual(cache._summon_drill_weapon(fixed),fixed)
        catalog = ET.fromstring(fixed)
        beam = catalog.find(f"CWeaponLegacy[@id='{weapon}']")
        self.assertEqual([e.get('value') for e in beam.findall('Effect')], ['AP_LaserDrillTripodCreatePersistent'])
        self.assertEqual(beam.find('Range').get('value'),'100')
        self.assertEqual(beam.find('TargetFilters').get('value'),'Visible;MapBoss')
        self.assertEqual(catalog.find("CWeaponLegacy[@id='Other']/Effect").get('value'),'OtherChannel')
        art = ET.parse(AP / 'SlayCombatCorrections.xml')
        far = art.find("CValidatorLocationCompareRange[@id='SpireLongDrill']")
        self.assertEqual(far.find('Compare').get('value'),'GT')
        self.assertEqual(far.find('Value').get('Value'),'CasterUnit')
        for actor,effect in [('SpireDrillReturn','AP_LaserBeamFinalPersistant'),
                             ('SpireDrillTargetReturn','AP_LaserDrillTripodCreatePersistent')]:
            overlay = art.find(f"CActorBeamSimple[@id='{actor}']")
            events = {e.get('Send'):e.get('Terms') for e in overlay.findall('On')}
            self.assertEqual(events['Create'],f'Effect.{effect}.Start; At Target; ValidateEffect SpireLongDrill')
            self.assertEqual(events['Destroy'],f'Effect.{effect}.Stop; At Effect')
            self.assertEqual(overlay.find('HostImpact').get('Effect'),effect)
            self.assertEqual(overlay.find('HostImpact').get('Scope'),'Caster')
            self.assertEqual(overlay.find('HostImpactSiteOps').get('Ops'),'SOpAttachWeapon')

    def test_drill_target_chain(self):
        catalog = ET.parse(AP / 'SlayBugfixes.xml')
        marker = 'SpireInfestedDrillObjective'
        self.assertIsNotNone(catalog.find(f"CBehaviorBuff[@id='{marker}']/InfoFlags[@index='Hidden'][@value='1']"))
        validator = catalog.find("CValidatorUnitCompareBehaviorCount[@id='SpireDrillTargetAllowed']")
        self.assertEqual(validator.find('WhichUnit').get('Value'), 'Target')
        self.assertEqual(validator.find('Behavior').get('value'), marker)
        self.assertEqual(validator.find('Compare').get('value'), 'EQ')
        self.assertEqual(validator.find('Value').get('value'), '0')
        for prefix in ('', 'AP_', 'AP_PS_'):
            effect = f'{prefix}LaserDrillTripodCreatePersistent'
            self.assertIsNotNone(catalog.find(
                f"CEffectCreatePersistent[@id='{effect}']/ValidatorArray[@value='SpireDrillTargetAllowed']"))
        summon = catalog.find("CEffectCreatePersistent[@id='AP_PS_LaserDrillTripodCreatePersistent']")
        self.assertEqual(summon.find("ValidatorArray[@index='0']").get('value'), 'AP_PS_LaserDrillTargetFilters')
        self.assertEqual(summon.find("ValidatorArray[@index='1']").get('value'), 'SpireDrillTargetAllowed')
        for key in ('LaserDrillTripodLaserBeam', 'AP_LaserDrillTripodLaserBeam', 'LaserDrillTripodLaserBeamCoop'):
            node = catalog.find(f"CEffectSet[@id='SlayObjectiveSafe{key}Effect']")
            self.assertEqual({v.get('value') for v in node.findall('ValidatorArray')},
                             {'SlayObjectiveTargetAllowed', 'SpireDrillTargetAllowed'})

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_infested_mission_targets(self):
        source = MAPS / 'HotS/ap_infested.SC2Map'
        raw = (source / 'MapScript.galaxy').read_bytes()
        patched = cache._infested_victory(raw).decode('utf-8-sig')
        marks = re.findall(r'UnitBehaviorAdd\(UnitFromId\((\d+)\), "SpireInfestedDrillObjective", UnitFromId\(\1\), 1\);', patched)
        targets = re.findall(r'(?:lv_garrisonBuildings, |gv_objective_ScienceFacilities\[\d+\] = )UnitFromId\((\d+)\)', patched)
        self.assertEqual(len(set(targets)), 27)
        self.assertCountEqual(marks, targets)
        objects = ET.parse(source / 'Objects')
        for uid in targets:
            self.assertIsNotNone(objects.find(f".//ObjectUnit[@Id='{uid}']"))
        self.assertIn('UnitBehaviorAdd(gv_virophageRecord[auto91E56966_var].lv_virophage, "SpireInfestedDrillObjective"', patched)
        self.assertEqual(patched.count('SpireInfestedDrillObjective'), 28)

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_infested_capture_clock_and_missing_events(self):
        raw = (MAPS / 'HotS/ap_infested.SC2Map/MapScript.galaxy').read_bytes()
        script = cache._infested_victory(raw).decode('utf-8-sig')
        self.assertEqual(script.count('.lv_capturePoint = UnitGetPosition('), 8)
        self.assertNotIn('RegionCircle(UnitGetPosition(gv_virophageRecord[auto91E56966_var].lv_beacon)', script)
        self.assertLess(script.index('.lv_virophage = spirePost;'), script.index('UnitSetProgressComplete(spirePost'))
        self.assertIn('UnitGroupHasUnit(gv_virophagesFinished,post) || libNtve_gf_UnitIsUnderConstruction(post)', script)
        self.assertIn('if (!SpireScienceBuilding(lv_tumor)) { continue; }', script)
        self.assertIn('if (gv_objective_TumorActivated[lv_i]) { continue; }', script)
        self.assertIn('spireLabWasAlive && !UnitIsAlive(gv_labEntranceUnit) && TriggerIsEnabled(gt_VictorySequence)', script)
        self.assertIn('if (remaining>0.0) { TimerPause(gv_mainTimer,false); }', script)
        self.assertEqual(script.count('TriggerCreate("SpireInfestedTick")'), 1)

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_evacuation_pickup_and_ambush_orders(self):
        source = MAPS / 'WoL/ap_evacuation.SC2Map'
        script = cache._fix_side_objective_script((source / 'MapScript.galaxy').read_text('utf-8-sig'), source.name.lower())
        for uid in (2010, 397, 612):
            self.assertEqual(script.count(f'UnitSetOwner(UnitFromId({uid}),0,false);'), 1)
        self.assertEqual(script.count('SpireEvacuationUnburrow('), 4)
        self.assertIn('UnitAbilityExists(u,link)', script)
        self.assertIn('libNtve_gf_KillModel(lv_eggMarker)', script)
        self.assertNotIn('Order(AbilityCommand("BurrowZerglingUp"', script)

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_evacuation_waits_for_actual_colony_transfer(self):
        source = MAPS / 'WoL/ap_evacuation.SC2Map'
        raw = (source / 'MapScript.galaxy').read_text('utf-8')
        side = cache._fix_side_objective_script(raw, source.name.lower())
        script = cache._void_wave_production(cache._campaign_dialogue(side.encode()).decode(), source.stem)
        self.assertIn('combat-phase-clock-2', cache._source_signature(source)[1]['MapScript.galaxy'])
        self.assertEqual(script.count('APRG_OpenCombatPhase();'), 1)
        init = script.split('void InitMap () {', 1)[1].split('    InitTriggers();', 1)[0]
        self.assertIn('g_aprgRequiresCombatPhase = true;', init)
        self.assertIn('g_aprgHansonEscort = true;', init)
        self.assertIn('TriggerAddEventUnitRegion(gt_SwitchtoEscortPhase, null, RegionFromId(29), true);', script)
        self.assertIn('ObjectiveCreate(StringExternal("Param/Value/19E961B1")', script)
        handoff = script.split('bool gt_SwitchtoEscortPhase_Func (', 1)[1].split('\n}', 1)[0]
        anchors = ('TriggerExecute(gt_MainObjectiveReachHansonComplete,', 'libNtve_gf_RescueUnit(',
                   'collectLocationUpdateObjective(gv_LOCATION_ID_REACH_HANSON)',
                   'resetBase(gv_p1_USER)', 'APRG_OpenCombatPhase();')
        indices = [handoff.index(anchor) for anchor in anchors]
        self.assertEqual(indices, sorted(indices))
        self.assertEqual(script.count('SpireEvacuationUnburrow('), 4)

    def test_evacuation_clocks_use_handover_not_map_load(self):
        rogue = (AP / 'APRogue.galaxy').read_text('utf-8-sig')
        boss = (AP / 'slay_boss_mutations/integration/Base.SC2Data/Scripts/APBossMutations.galaxy').read_text('utf-8-sig')
        self.assertIn('return g_aprgHansonEscort && !g_aprgCombatPhaseStarted;', rogue)
        macro = rogue.split('void APRG_UpdateMacroBaseReady(int player) {')[1].split('\n}')[0]
        self.assertLess(macro.index('APRG_AwaitingHanson()'), macro.index('APRG_PlayerWorkers('))
        reset = rogue.split('void APRG_ResetDeploymentClocks(fixed now) {')[1].split('\n}')[0]
        for deadline in ('g_apcm4NextBot = now + 180.0;', 'g_aprgExtraNextSleep = now + 45.0;',
                         'g_aprgNextArmsRaceTime = now + 120.0;', 'APBM_StartDeployment(now);',
                         'g_aprgNextTowerDefenseTime = now + 30.0;', 'g_aprgNextDecayTime = now + 1.0;',
                         'g_aprgNextEnergyLeakTime = now + 3.0;', 'g_aprgNextEnemyRapidEvolutionTime = now + 5.0;'):
            self.assertIn(deadline, reset)
        tick = boss.split('bool APBM_Tick(')[1].split('\n}')[0]
        self.assertLess(tick.index('APRG_AwaitingHanson()'), tick.index('APBM_CaptureOpeningHQ()'))
        for delay in ('APBM_FIRST_SPAWN_TIME', 'APO2_FIRST', 'APLB_FIRST_CREW_TIME'):
            self.assertIn('phaseStart + ' + delay, boss)

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_waking_ancient_preserves_victory_through_both_cinematics(self):
        source = MAPS / 'HotS/ap_waking_the_ancient.SC2Map'
        raw = (source / 'MapScript.galaxy').read_bytes()
        patched = cache._waking_ancient_victory(raw)
        self.assertEqual(cache._waking_ancient_victory(patched), patched)
        self.assertIn('waking-ancient-victory-1', cache._source_signature(source)[1]['MapScript.galaxy'])
        # Undo only the exclusions and draft close. All original conditions,
        # including feeding first vs killing Brakk first, must be byte-identical.
        additions = (rb'(?m)^    (?:ST_Close\(\)|UnitGroupRemove\(gv_(?:cinematicHiddenUnits|victoryHiddenUnitGroup), '
                     rb'lib5BD4895D_gv_aP_Core_controller2?\));\r*\n')
        self.assertEqual(re.subn(additions, b'', patched), (raw, 7))
        script = cache._campaign_commander_kerrigan(patched, source.name.lower()).decode('utf-8-sig')
        self.assertIn('ST_Close();\n    lib5BD4895D_gf_AP_Core_collectLocationUpdateObjective('
                      'lib5BD4895D_gv_aP_Core_locationVictory);', script)
        for group, count in (('gv_cinematicHiddenUnits', 1), ('gv_victoryHiddenUnitGroup', 2)):
            exclusions = ''.join(
                f'    UnitGroupRemove({group}, lib5BD4895D_gv_aP_Core_controller{suffix});\n'
                for suffix in ('', '2'))
            self.assertEqual(len(re.findall(re.escape(exclusions) + rf'    auto\w+_g = {group};', script)), count)

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_crucible_preserves_commander_without_replacing_chrysalis(self):
        source = MAPS / 'HotS/ap_the_crucible.SC2Map'
        raw = (source / 'MapScript.galaxy').read_bytes()
        script = cache._crucible_holdout(raw).decode('utf-8-sig')
        self.assertIn('crucible-holdout-1', cache._source_signature(source)[1]['MapScript.galaxy'])

        def trigger(text, name):
            return text.split('bool gt_' + name + '_Func (', 1)[1].split('\n}', 1)[0]

        setup = trigger(script, 'MidSetup')
        self.assertIn('APRG_HasProgression(APRG_PROGRESSION_KERRIGAN) && gv_kerrigan == g_aprgShopKerrigan', setup)
        self.assertIn('libNtve_gf_ShowHideUnit(gv_kerrigan, false);\n    } else {\n        UnitRemove(gv_kerrigan);', setup)
        cleanup = trigger(script, 'MidCleanup')
        self.assertIn('UnitIsAlive(gv_kerrigan) && UnitGetOwner(gv_kerrigan) == gv_pLAYER_01_USER', cleanup)
        self.assertIn('libSwaC_gf_SetHeroPanelUnit(1, gv_chrysalis);', cleanup)
        self.assertIn('libNtve_gf_MakeUnitInvulnerable(gv_kerrigan, false);', cleanup)
        self.assertLess(cleanup.index('lib15EF4C78_gf_SetHeroPanelUnit(2, gv_kerrigan,'),
                        cleanup.index('TriggerExecute(gt_StartGameMainHoldoutQ'))
        original = raw.decode('utf-8-sig').replace('\r\n', '\n')
        for name in ('DefeatChrysalisDestroyed', 'KerriganReachesPool', 'VictorySequence', 'Victory'):
            self.assertEqual(trigger(script, name), trigger(original, name))
        ending = trigger(script, 'VictoryHoldoutCompleted')
        self.assertEqual(ending.replace('    ST_Close();\n', ''), trigger(original, 'VictoryHoldoutCompleted'))
        self.assertLess(ending.index('ST_Close();'), ending.index('lib5BD4895D_gv_aP_Core_locationVictory'))
        movie = trigger(script, 'VictoryQ')
        self.assertLess(movie.index('if (!libABFE498B_gv_aP_Triggers_skipCutscenes)'), movie.index('CinematicFade(false,'))
        self.assertIn('libSwaC_gf_PlayCinematic("Zerg08 - Wings", true);\n    }\n    TriggerExecute(gt_Victory,', movie)

    def test_unrelated_dispatches_are_untouched(self):
        for name in ('StartGameStage2', 'StartGameEscape', 'StartGameStage1Timer', 'StartAI'):
            raw = 'void InitMap () {\n    TriggerExecute(gt_' + name + ', true, false);\n}'
            self.assertEqual(cache._combat_phase(raw, 'unrelated'), raw)
        self.assertEqual(cache._combat_phase('no native dispatch', 'ap_domination'), 'no native dispatch')

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_all_native_gameplay_dispatches(self):
        # Account for every campaign map, including both Liberation Day intro paths.
        checked = set()
        for script in MAPS.glob('*/ap_*.SC2Map/MapScript.galaxy'):
            mid = script.parent.stem
            with self.subTest(mission=mid):
                native = script.read_text('utf-8-sig')
                actual = cache._combat_phase(native, mid)
                if mid == 'ap_rendezvous':
                    self.assertEqual(actual, native)
                    continue
                if mid in cache._COMBAT_PHASE_CLEANUP or mid in cache._VOID_EXPANSION_CLEANUP:
                    self.assertNotRegex(actual, r'Open(?:Combat)?Phase\(\);\s+TriggerExecute\(gt_StartGame')
                    continue
                checked.add(mid)
                self.assertEqual(actual.count('g_aprgRequiresCombatPhase = true;'), 1)
                self.assertLess(actual.index('g_aprgRequiresCombatPhase = true;'), actual.index('    InitTriggers();'))
                calls = re.findall(r'APRG_OpenCombatPhase\(\);\s+TriggerExecute\((gt_StartGame\w*),', actual)
                self.assertEqual(len(calls), 2 if mid == 'ap_liberation_day' else 1)
                for name in calls:
                    self.assertEqual(actual.count(f'bool {name}_Func ('), 1)
                restored = actual.replace('\n    g_aprgRequiresCombatPhase = true;', '')
                restored = re.sub(r'(?m)^[ \t]*APRG_OpenCombatPhase\(\);\n', '', restored)
                self.assertEqual(native, restored)
        for mid in ('ap_domination', 'ap_the_spear_of_adun'):
            self.assertIn(mid, checked)
            self.assertIn('SpireVoidSetAssaultPolicy(180, false, false);',
                          cache._void_assault_policy('    InitTriggers();', mid))

    def test_third_curse_is_protected_by_default_including_optional_campaigns(self):
        text = (AP / 'SpireVoidCurse.galaxy').read_text('utf8')
        self.assertIn('const int spireVoidRiftAssaultStartSeconds = 180;', text)
        # Dedicated phase and second-wave gates may delay, never shorten, the grace.
        self.assertEqual(len(re.findall(r'\bspireVoidRiftAssaultStartSeconds\s*=', text)), 1)
        for name in ('SpireVoidTrain', 'SpireVoidReinforceWave', 'SpireVoidNovaAssault', 'SpireVoidRiftPulse'):
            body = text.split(name + '(', 1)[-1]
            if name=='SpireVoidRiftPulse':
                body = text.split('void SpireVoidRiftPulse(int player) {')[1]
            self.assertIn('SpireVoidRiftAssaultAllowed()', body.split('\n}', 1)[0])

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_each_real_map_inherits_grace_or_keeps_its_dedicated_policy(self):
        seen = set()
        for script in MAPS.glob('*/ap_*.SC2Map/MapScript.galaxy'):
            mid = script.parent.stem
            seen.add(mid)
            with self.subTest(mission=mid):
                patched = cache._void_wave_production(script.read_text('utf-8-sig'), mid)
                self.assertNotIn('spireVoidRiftAssaultStartSeconds', patched)
                policies = re.findall(r'SpireVoid(SetAssaultPhase|SetAssaultPolicy|NovaPolicy)\(', patched)
                if mid in cache._VOID_PHASE_ASSAULT_MAPS:
                    self.assertEqual(policies, ['SetAssaultPhase'])
                elif mid in cache._VOID_NOVA_ASSAULTS:
                    self.assertEqual(policies, ['NovaPolicy'])
                elif mid in cache._VOID_TIMED_ASSAULT_MAPS or mid in cache._VOID_SCRIPTED_DEFENSE_WAVES or mid=='ap_in_utter_darkness':
                    self.assertEqual(policies, ['SetAssaultPolicy'])
                else:
                    self.assertEqual(policies, [])
        self.assertTrue({'ap_amon_s_reach','ap_sudden_strike','ap_sky_shield','ap_all_in',
                         'ap_echoes_of_the_future','ap_rendezvous'} <= seen)

    def test_rift_wait_is_limited_to_act_three_offensive_sorties(self):
        text = (AP / 'SpireVoidCurse.galaxy').read_text('utf-8')
        timer = text.split('bool SpireVoidAssaultDelayElapsed(', 1)[1].split('\n}', 1)[0]
        self.assertIn('now - spireVoidPhaseStart < IntToFixed(seconds)', timer)
        self.assertIn('APRG_TimeSinceMacroBase(now) >= IntToFixed(seconds)', timer)
        self.assertIn('!libNtve_gf_PlayerInCinematicMode', timer)
        gate = text.split('bool SpireVoidRiftAssaultAllowed() {', 1)[1].split('\n}', 1)[0]
        self.assertIn('SpireVoidExtraAssaultAllowed() &&', gate)
        self.assertIn('spireVoidAct != 3 || SpireVoidAssaultDelayElapsed(spireVoidRiftAssaultStartSeconds)', gate)
        room = text.split('int SpireVoidActThreeRoom(', 1)[1].split('\n}', 1)[0]
        self.assertIn('!SpireVoidRiftAssaultAllowed()', room)
        reinforcement = text.split('void SpireVoidAddActThreeAttackers(', 1)[1].split('\n}', 1)[0]
        self.assertIn('count = SpireVoidActThreeRoom(owner,count);', reinforcement)
        pulse = text.split('void SpireVoidRiftPulse(int player) {', 1)[1].split('\n}', 1)[0]
        delay = pulse.index('SpireVoidRiftAssaultAllowed()')
        self.assertLess(pulse.index('spireVoidRiftGuard[slot] = SpireVoidRiftSpawn'), delay)
        self.assertLess(delay, pulse.index('SpireVoidSpawnRiftAttacker('))

    def test_gated_mission_orders(self):
        galaxy = (AP / 'APRogue.galaxy').read_text('utf-8')
        for mutation in ('MUT_ACTIVE_ENEMIES', 'MUT_TORRASQUE', 'MUT_DESTRUCTION', 'MUT_TALDARIM_REINFORCEMENTS'):
            self.assertRegex(galaxy, rf'spawnsReady && [^\n]*{mutation}\)')
        self.assertIn('APRG_TimeSinceMacroBase(now) < 1200.0', galaxy)
        self.assertIn('!APRG_MutationSpawnsReady() || !APRG_PlayerMacroBaseReady(player) || now < g_aprgNextJetpackWaveTime', galaxy)
        reset = galaxy.split('void APRG_ResetDeploymentClocks(fixed now) {')[1].split('\n}')[0]
        for name, delay in [('ZagaraBaneling', 600), ('Destruction', 600), ('JetpackWave', 120),
                            ('OccasionalThor', 60), ('OccasionalColossus', 60), ('OccasionalUltralisk', 60)]:
            self.assertIn(f'g_aprgNext{name}Time = now + {delay}.0;', reset)

    @unittest.skipUnless((ROOT.parent / 'Mods/ArchipelagoTriggers.SC2Mod').is_dir(), 'Requires mod sources')
    def test_liftable_structures_keep_native_commands(self):
        source = ROOT.parent / 'Mods/ArchipelagoTriggers.SC2Mod'
        base = ET.parse(ROOT.parent / 'Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData/UnitData.xml')
        self.assertEqual(len(cache._LIFTABLE_STRUCTURES), 18)
        for path, ability in [(cache._ROGUE_CATALOG, 'APRogueBlink'),
                              (cache._ROYAL_RELICS, 'APRogueRelicIceStim')]:
            patched = ET.fromstring(cache._royal_command_cards((AP / Path(path).name).read_bytes(), path, source))
            self.assertIsNotNone(patched.find(f"CUnit[@id='AP_Marine']/AbilArray[@Link='{ability}']"))
            for uid in sorted(cache._LIFTABLE_STRUCTURES):
                with self.subTest(unit=uid, catalog=path):
                    native = base.find(f"CUnit[@id='{uid}']")
                    self.assertIsNotNone(native.find("Attributes[@index='Structure'][@value='1']"))
                    native_cmd = native.find("CardLayouts/LayoutButtons[@Row='2'][@Column='3']").get('AbilCmd').split(',')[0]
                    self.assertTrue(native_cmd.endswith('Land' if uid.endswith('Flying') else 'LiftOff'))
                    self.assertIsNotNone(native.find(f"AbilArray[@Link='{native_cmd}']"))
                    for unit in patched.findall(f"CUnit[@id='{uid}']"):
                        self.assertIsNone(unit.find(f"AbilArray[@Link='{ability}']"))
                        for btn in unit.findall('CardLayouts/LayoutButtons'):
                            self.assertNotEqual(btn.get('AbilCmd','').split(',')[0], ability)
                            self.assertNotEqual((btn.get('Row'), btn.get('Column')), ('2','3'))

    @unittest.skipUnless((ROOT.parent / 'Mods/ArchipelagoPlayer.SC2Mod').is_dir(), 'Requires player mod sources')
    def test_player_halls_do_not_import_the_unused_iron_nest_morph_tree(self):
        path = ROOT.parent / 'Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData/UnitData.xml'
        data = path.read_bytes()
        base = ET.fromstring(data)
        patched = ET.fromstring(cache._stukov_worker_cards(data))
        imperial = ROOT / 'runtime/BattleUI/Imperial'
        script = (imperial / 'APRogueMengsk.galaxy').read_text('utf-8-sig')
        self.assertIn('libNtve_gf_ReplaceUnit(home,"APRogueIronNest"', script)
        self.assertNotIn('APRogueIronNestMorph', script)
        primal = ET.parse(imperial / 'SlayMengsk.xml')
        for uid in ('AP_CommandCenter', 'AP_OrbitalCommand', 'AP_PlanetaryFortress'):
            selector = f"CUnit[@id='{uid}']"
            orig = [row.get('Link') for row in base.find(selector).findall('AbilArray')]
            actual = [row.get('Link') for row in patched.find(selector).findall('AbilArray')]
            keep = [link for link in orig if link not in ('APRogueIronNestMorph', 'SpireRyEscort')]
            self.assertEqual(actual, keep + ['SpireRyEscort'])
            self.assertIsNone(primal.find(f"{selector}/AbilArray[@Link='AP_DH_StartingHQMorph']"))
            air = f"CUnit[@id='{uid}Flying']"
            self.assertIsNotNone(patched.find(f"{air}/AbilArray[@Link='{uid}Land']"))
        self.assertIsNotNone(patched.find("CUnit[@id='AP_CommandCenter']/AbilArray[@Link='AP_CommandCenterTransport']"))
        self.assertIsNotNone(primal.find("CUnit[@id='AP_Nexus']/AbilArray[@Link='AP_DH_StartingHQMorph']"))
        active = cache._commander_starting_halls((AP / 'APRogue.galaxy').read_bytes()).decode()
        start = active.index('void APRG_DehakaMorphStartingHQs(int player) {')
        add = active.index('UnitCreateEffectUnit(townhall, "AP_DH_StartingHatcheryMorph", townhall)')
        self.assertIn('if (!APRG_DehakaHQPlayer(player)) { return; }', active[start:add])
        self.assertIn('if (!APRG_DehakaOwnedHQ(townhall, player))', active[start:add])
        self.assertIn('!UnitTestState(townhall, c_unitStateUnderConstruction)', active[start:add])
        triggers = ROOT.parent / 'Mods/ArchipelagoTriggers.SC2Mod/Base.SC2Data'
        if triggers.is_dir():
            effects = 'GameData/Dehaka/DehakaRuntimeEffectData.xml'
            manifest = ET.parse(triggers / 'GameData.xml')
            self.assertIsNotNone(manifest.find(f"Catalog[@path='{effects}']"))
            morph = ET.parse(triggers / effects).find("CEffectMorph[@id='AP_DH_StartingHatcheryMorph']")
            self.assertEqual(morph.find('MorphUnit').get('value'), 'AP_DH_DehakaHatchery')
            self.assertEqual(morph.find('WhichUnit').get('Value'), 'Caster')

    @unittest.skipUnless(MAPS.is_dir(), 'Requires campaign sources')
    def test_echoes_rescue_uses_surviving_units_for_all_three_races(self):
        mission = MAPS / 'WoL/ap_echoes_of_the_future.SC2Map'
        raw = (mission / 'MapScript.galaxy').read_text('utf-8-sig')
        patched = cache._fix_side_objective_script(raw, mission.name.lower())
        self.assertEqual(patched, cache._echoes_rescue(patched))
        self.assertIn('echoes-race-rescue-2', cache._source_signature(mission)[1]['MapScript.galaxy'])
        objects = ET.parse(mission / 'Objects')
        units = {int(n.get('Id')): n for n in objects.findall('ObjectUnit')}
        swapped = {int(n.get('Id')) for n in objects.findall("Group[@Id='4']/GroupObject")}
        self.assertEqual(units[2].get('Position'), '57.5,36.5,0')
        self.assertEqual(patched.count('SpireEchoBasePosition()'), 4)
        self.assertEqual(patched.count('UnitFromId(2)'), 1)
        self.assertIn('setPlayerFaction(gv_p01_USER, lib5BD4895D_gv_aP_Core_Faction_RAYNORS_RAIDERS)', patched)
        self.assertNotIn('setPlayerFaction(gv_p02_ZERG_LOW_GROUND_AI,', patched)
        for trio in ((355,1427529222,1945346625), (88,1843174687,639999698), (173,877091283,573290656)):
            self.assertTrue(set(trio) <= swapped)
            self.assertIn('SpireEchoSurvivor(' + ','.join(map(str, trio)) + ')', patched)
            self.assertEqual([units[n].get('UnitType') for n in trio],
                             ['AP_Observer', 'AP_Raven', 'AP_Overseer'] if trio[0] == 355 else
                             ['AP_WarpGate', 'AP_Barracks', 'AP_SIBarracks'])
        for line in patched.splitlines():
            if re.match(r' *if \(SpireEchoPresent\(\d+\)\) \{',line):
                continue
            ids = set(map(int, re.findall(r'UnitFromId\((\d+)\)',line))) & swapped
            if ids and re.search('UnitSet|ActorScope|ShowHideUnit|UnitIssueOrder|UnitBehavior', line):
                self.fail('Unguarded race-dependent action: ' + line)
        self.assertNotIn('PingModel = libNtve_gf_ActorLastCreated()', patched)
        rescues = re.findall(r'bool gt_\w+_Func \([^\n]+\{\n    if \(!SpireEchoPresent\((\d+)\).*?\n\}', patched, re.S)
        self.assertEqual(len(set(rescues)), 15)
        self.assertTrue(set(map(int, rescues)) <= swapped)
        self.assertEqual(patched.count('gv_overmindTendrilsVisited += 1'), 1)
        self.assertEqual(patched[patched.index('bool gt_OvermindTendrilBeaconZerglingsSW_Func'):
                                 patched.index('bool gt_VictoryOvermindTendrilsCompleted_Func')],
                         raw[raw.index('bool gt_OvermindTendrilBeaconZerglingsSW_Func'):
                             raw.index('bool gt_VictoryOvermindTendrilsCompleted_Func')])

    def test_shadow_uses_rescued_hq_instead_of_discarded_nexus(self):
        mission = MAPS / 'LotV/ap_the_growing_shadow.SC2Map'
        raw = (mission / 'MapScript.galaxy').read_text('utf-8-sig')
        patched = cache._fix_side_objective_script(raw, mission.name.lower())
        guard = 'if (UnitIsValid(UnitFromId(254)) && UnitGetType(UnitFromId(254)) == "AP_Nexus")'
        self.assertEqual(patched.count(guard), 8)
        lines = patched.splitlines()
        for i, line in enumerate(lines):
            if 'UnitFromId(254)' in line and guard not in line:
                self.assertIn(guard, lines[i - 1])
        self.assertNotIn('libNtve_gf_ReplaceUnit(auto9B572609_var', patched)
        self.assertEqual(patched.count('libNtve_gf_RescueUnit(auto9B572609_var'), 1)
        self.assertNotIn('SpireShadowTownHallOrder', patched)
        rogue = (AP / 'APRogue.galaxy').read_text('utf-8-sig')
        self.assertNotIn('APRG_AfterLift', rogue)
        self.assertNotIn('APRG_RestoreLanding', rogue)
        self.assertNotRegex(rogue, r'UnitAbilityAdd\([^;]*"AP_CommandCenterLand"')
        self.assertIn('libABFE498B_gf_AP_Triggers_resetBase(gv_pLAYER_01_USER);', patched)
        self.assertEqual(patched.count('UnitBehaviorAdd(libNtve_gf_LastReplacedUnit(), "AP_SOARadar"'), 1)
        spear = MAPS / 'LotV/ap_the_spear_of_adun.SC2Map'
        self.assertNotIn(guard, cache._fix_side_objective_script(
            (spear / 'MapScript.galaxy').read_text('utf-8-sig'), spear.name.lower()))
