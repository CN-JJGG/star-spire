"""Check native objectives, campaign spawn adapters and stance costs."""
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime/Runtime/Archipelago"))
import slay_mapcache as cache


class CampaignRegressions(unittest.TestCase):
    def test_mini_archon_actor_upgrade(self):
        old = b'<Catalog><CActorUnit id="APRogueMiniArchon" parent="AP_Archon"/><CUnit id="Other"/></Catalog>'
        data = cache._rogue_catalog_overrides(old)
        root = ET.fromstring(cache._rogue_catalog_overrides(data))
        actor, = root.findall("CActorUnit[@id='APRogueMiniArchon']")
        self.assertEqual(actor.get("parent"), "GenericUnitBase")
        self.assertEqual(actor.get("unitName"), "APRogueMiniArchon")
        self.assertEqual(actor.find("Model").get("value"), "Archon")
        self.assertIsNotNone(root.find("CUnit[@id='Other']"))

    def test_orlan_audio_does_not_take_over_mission_portraits(self):
        lines = ('THorner02Orlan00012', 'THorner02Orlan00019')
        doc = ET.Element('Catalog')
        for line in (*lines, 'NativeDialogue'):
            sound = ET.SubElement(doc, 'CSound', id='APRogueVO_' + line)
            ET.SubElement(sound, 'AssetArray', PortraitModel='Portrait', FacialAnim=line)
        built = cache._rogue_catalog_overrides(ET.tostring(doc))
        root = ET.fromstring(cache._rogue_catalog_overrides(built))
        for line in lines:
            sound, = root.findall(f"CSound[@id='APRogueVO_{line}']")
            self.assertEqual(sound.get('parent'), 'Campaign2D')
            asset, = sound.findall('AssetArray')
            self.assertEqual(set(asset.attrib), {'File'})
            self.assertTrue(asset.get('File').endswith(line.lower()+'.ogg'))
        other = root.find("CSound[@id='APRogueVO_NativeDialogue']/AssetArray")
        self.assertEqual(other.get('PortraitModel'), 'Portrait')
        source = (ROOT/'runtime/Runtime/Archipelago/APRogue.galaxy').read_text('utf8')
        player = source.split('void APRG_PlayWarfieldVOImmediate(')[1].split('\n}')[0]
        for line in lines:
            self.assertIn('suffix == "'+line+'"', player)
        self.assertIn('if (orlanLine) { portraitModel = ""; }', player)
        self.assertIn('if (!orlanLine) {\n        SoundLengthQuery(line);', player)
        self.assertIn('SoundPlay(line, PlayerGroupAll()', player)

    def test_orlan_repair_and_reinforcement_orders(self):
        source = (ROOT/'runtime/Runtime/Archipelago/APRogue.galaxy').read_text('utf8')
        tick = source.split('void APRG_TickOrlanFortress(')[1].split('\n}')[0]
        self.assertIn('!UnitIsValid(g_aprgOrlanFortress)', tick)
        self.assertIn('OrderGetTargetUnit(current) == g_aprgOrlanFortress', tick)
        self.assertIn('UnitOrderIsValid(scv, repairOrder)', tick)
        self.assertIn('UnitQueueGetProperty(g_aprgOrlanFortress, c_unitQueuePropertyUsed) == 0', tick)
        train = source.split('bool APRG_TryOrlanTrainSCV() {')[1].split('\n}')[0]
        self.assertNotIn('TechTreeAbilityAllow', train)
        self.assertIn('AbilityCommand("CommandCenterTrain", 0)', train)
        self.assertIn('if (!APRG_TryOrlanTrainSCV()) { APRG_SpawnOrlanReplacementSCV(); }', tick)
        death = source.split('if (dead == g_aprgOrlanFortress')[1].split('\n    }')[0]
        self.assertIn('g_aprgOrlanFortress = null;', death)
        self.assertNotIn('g_aprgOrlanFortressSpawned = false;', death)

    def test_rendezvous_no_stage_gate(self):
        import test_save_durability
        from worlds.sc2 import slay_the_starcraft as slay
        self.assertNotIn("rendezvous", slay.MISSION_SPAWN_OPENING_REGIONS)
        self.assertNotIn("rendezvous", slay.MISSION_SPAWN_STAGE_OBJECTIVES)
        self.assertEqual(slay.MISSION_SPAWN_OPENING_REGIONS["lab rat"], 47)

    def test_five_bounties_do_not_signal_campaign_objectives(self):
        overlay = dict(cache._trigger_overlay_members(cache._hud_assets(Path("ArchipelagoTriggers.SC2Mod"))))
        source = overlay["Base.SC2Data/Scripts/APRogueRelicExpansion.galaxy"].read_text("utf-8-sig")
        ui = source.split("void APRG_ContractDecor(int item) {", 1)[1].split("void APRG_RelicExpansionInit() {", 1)[0]
        # SC2 may end the match for all players if a hidden native objective
        # is marked complete. Bounties use the ledger and the HUD only.
        self.assertNotRegex(ui, r"\bObjective(?:Create\w*|SetState|Show)\(")
        self.assertIn("APRG_BountySaveDone(slot, true)", ui)
        self.assertIn("APRG_BountySaveDone(slot, false)", ui)
        self.assertIn("int[5] g_aprgContractRow;", source)
        self.assertIn("c_triggerControlPropertyAcceptMouseTarget, PlayerGroupSingle(1), false", ui)
        self.assertIn("lv_categories[i].lv_listPanel", ui)
        self.assertIn("columns = 2", ui)
        self.assertIn("count % columns", ui)
        self.assertIn("count / columns", ui)
        self.assertIn("ObjectivePanelListBoxItem/Checkmark", ui)

    def test_bounty_spawn_uses_campaign_stage(self):
        import test_save_durability
        from worlds.sc2 import slay_the_starcraft as slay
        stages = slay.MISSION_SPAWN_STAGE_OBJECTIVES
        self.assertEqual(set(stages), set(slay.MISSION_SPAWN_OPENING_REGIONS))
        self.assertEqual(len(stages), 13)
        self.assertEqual(slay.MISSION_SPAWN_OPENING_REGIONS["evacuation"], 29)
        self.assertEqual(stages["evacuation"], "Param/Value/19E961B1")
        ap = Path(cache.__file__).parent
        main = (ap / "APRogue.galaxy").read_text("utf-8-sig")
        self.assertLess(main.index("bool APRG_MutationSpawnsReady()"), main.index('include "Scripts/APRogueRelicExpansion"'))
        overlay = dict(cache._trigger_overlay_members(cache._hud_assets(Path("ArchipelagoTriggers.SC2Mod"))))
        relic = overlay["Base.SC2Data/Scripts/APRogueRelicExpansion.galaxy"].read_text("utf-8-sig")
        spawn = relic.split("void APRG_BountySpawnBoss(int slot, int player) {")[1].split("\n}")[0]
        gate = spawn.index("if (g_aprgBountySpawned[slot] || !APRG_MutationSpawnsReady()) { return; }")
        self.assertLess(gate, spawn.index("APRG_BountyFindSpawnPoint"))
        self.assertLess(gate, spawn.index("g_aprgBountySpawned[slot] = true"))
        maps = ROOT.parent / "Maps/ArchipelagoCampaign"
        if maps.is_dir():
            for name, key in stages.items():
                with self.subTest(name=name):
                    script, = maps.glob("*/ap_" + name.replace(" ", "_") + ".SC2Map/MapScript.galaxy")
                    self.assertIn("673" if name == "lab rat" else key, script.read_text("utf-8-sig"))

    def test_mengsk_protocol_and_stasis_filters(self):
        ap = Path(cache.__file__).parent
        state = (ap / "APRogueMengskStatecraft.galaxy").read_text("utf-8-sig")
        state = state.split("void APRG_MS_ApplyUnitState(unit u, int p) {", 1)[1].split("isReg =", 1)[0]
        for link in ("AP_Core_Controller", "AP_Core_Controller2", "APRG_NativeSaveReceipt", "AP_DH_InitController"):
            self.assertIn(f'link == "{link}"', state)
        xml = ET.parse(ap / "SlayBugfixes.xml")
        command = xml.find("CAbilEffectTarget[@id='AP_DarkTemplarVoidStasis']")
        filters = command.find("TargetFilters[@index='0']").get("value")
        self.assertNotIn("Ground", filters)
        self.assertNotIn("Air", filters)
        self.assertIn("Heroic", filters)
        self.assertEqual(command.find("AutoCastValidatorArray[@index='0']").get("value"), "AP_NotStasis")
        self.assertEqual(xml.find("CBehaviorBuff[@id='SpireDrillWarmup']/Modification/StateFlags[@index='SuppressAttack']").get("value"), "1")

    def test_campaign_combat_handoff(self):
        import test_save_durability
        from worlds.sc2 import slay_the_starcraft as slay
        expected = {"ap_" + name.replace(" ", "_") for name in slay.MISSION_SPAWN_OPENING_REGIONS}
        self.assertEqual(set(cache._COMBAT_PHASE_CLEANUP), expected)
        self.assertEqual(cache._combat_phase("holdout", "ap_rendezvous"), "holdout")
        maps = ROOT.parent / "Maps/ArchipelagoCampaign"
        if not maps.is_dir():
            self.skipTest("Requires campaign sources")
        for mission, cleanup in cache._COMBAT_PHASE_CLEANUP.items():
            with self.subTest(mission=mission):
                script, = maps.glob(f"*/{mission}.SC2Map/MapScript.galaxy")
                raw = script.read_text("utf-8-sig")
                if mission == "ap_infested":
                    raw = cache._infested_victory(script.read_bytes()).decode()
                    for key in ("controller", "controller2"):
                        self.assertEqual(raw.count(f" - IntToFixed(lib5BD4895D_gv_aP_Core_{key}Status)"), 3)
                    self.assertEqual(raw.count("collectLocationUpdateObjective(lib5BD4895D_gv_aP_Core_locationVictory)"), 2)
                patched = cache._void_wave_production(cache._campaign_dialogue(raw.encode()).decode(), mission)
                self.assertEqual(patched.count("g_aprgRequiresCombatPhase = true;"), 1)
                self.assertEqual(patched.count("APRG_OpenCombatPhase();"), 1)
                block = patched.split(f"bool gt_{cleanup}_Func (", 1)[1].split("\n}", 1)[0]
                self.assertIn("APRG_OpenCombatPhase();", block)

    def test_brothers_command_center_defeat(self):
        source = ROOT.parent / "Maps/ArchipelagoCampaign/LotV/ap_brothers_in_arms.SC2Map"
        if not source.is_dir():
            self.skipTest("Requires editable Brothers in Arms mission")
        raw = (source / "MapScript.galaxy").read_bytes()
        patched = cache._brothers_ally_defeat(raw, "MapScript.galaxy")
        script = cache._void_wave_production(cache._campaign_dialogue(patched).decode(), source.stem)
        body = script.split("bool gt_DefeatAllyDead_Func (")[1].split("void gt_DefeatAllyDead_Init (")[0]
        gates = body.index("!APRG_GameplayDeathAllowed(EventUnit())")
        self.assertLess(gates, body.index("TriggerEnable(TriggerGetCurrent(), false)"))
        self.assertLess(gates, body.index("libVCMI_gf_GameOver("))
        self.assertIn("TriggerEnable(gt_DefeatAllyDead, false)", script)
        self.assertEqual(script.count("TriggerAddEventUnitDied(gt_DefeatAllyDead,"), 2)
        objects = ET.parse(source / "Objects")
        for key, uid, player in (("gv_raynorCC", "95", "2"), ("gv_valerianCC", "614", "3")):
            target = objects.find(f".//ObjectUnit[@Id='{uid}']")
            self.assertEqual((target.get("UnitType"), target.get("Player")), ("CommandCenter", player))
            self.assertIn(f"{key} = UnitFromId({uid});", script)
            self.assertIn(f'TriggerAddEventUnitDied(gt_DefeatAllyDead, UnitRefFromVariable("{key}"));', script)
            self.assertIn("EventUnit() != " + key, body[:gates])
        _, signature = cache._source_signature(source)
        for member in ("MapScript.galaxy", *cache._BROTHERS_FAILURES):
            self.assertIn("brothers-ally-defeat-1", signature[member])
        for member in cache._BROTHERS_FAILURES:
            old = (source / member).read_bytes()
            new = cache._brothers_ally_defeat(old, member)
            changed = set(new.decode("utf-8-sig").splitlines()) - set(old.decode("utf-8-sig").splitlines())
            self.assertEqual(len(changed), 2)
            self.assertTrue(all(("指挥中心" if member.startswith("zhCN") else "Command Center") in line
                                for line in changed))

    def test_campaign_scripts(self):
        maps = ROOT.parent / "Maps/ArchipelagoCampaign"
        if not maps.is_dir():
            self.skipTest("Requires editable mission sources")
        scripts = list(maps.glob("*/*/MapScript.galaxy"))
        self.assertTrue(scripts)
        for path in scripts:
            mission = path.parent.stem.lower()
            with self.subTest(mission=mission):
                script = cache._void_wave_production(path.read_text("utf-8"), mission)
                self.assertRegex(script, r"collectLocation\w*[(].*locationVictory")
                if mission == "ap_templar_s_charge":
                    patched = cache._templar_cores(path.read_bytes()).decode()
                    self.assertNotIn('UnitBehaviorAdd(gv_powerCores[lv_iter], "GenericDontDie"', patched)
                    self.assertNotIn("TriggerAddEventPlayerEffectUsed(gt_CoreDestroyedFinalCore", patched)
                    self.assertIn("gv_coresDestroyed < 3", patched)
                    for uid in (109, 275, 276):
                        self.assertIn(f"TriggerAddEventUnitDied(gt_CoreDestroyedNotFinalCore, UnitRefFromUnit(UnitFromId({uid})))", patched)
                    self.assertIn("TriggerExecute(gt_VictorySequence, true, false)", patched)
                if mission == "ap_steps_of_the_rite":
                    rite = cache._rite_shrines(path.read_bytes()).decode()
                    credit = rite.split("bool SpireRiteCredit(")[1].split("bool gt_ShrineDestroyed_Func")[0]
                    self.assertEqual(rite.count("TriggerAddEventUnitDied(deaths, UnitRefFromUnit("), 4)
                    self.assertLess(credit.index("spireRiteCredited[slot] = true"), credit.index("UnitKill(shrine)"))
                    self.assertNotIn("TriggerEnable(TriggerGetCurrent()", credit)
                    self.assertEqual(credit.count("gv_shrinesDestroyed += 1"), 1)
                    self.assertEqual(credit.count("collectLocationUpdateObjective("), 4)
                if mission == "ap_media_blitz":
                    anchored = cache._media_base(path.read_bytes()).decode()
                    base = cache._void_wave_production(anchored, mission).split("bool gt_RecreateBase_Func (")[-1].split("\n}")[0]
                    self.assertIn('"AP_CommandCenter", c_unitCreateIgnorePlacement, lv_player, PointFromId(34)', base)
                    self.assertLess(base.index('"AP_CommandCenter"'), base.index('AISetUnitScriptControlled(UnitLastCreated()'))
                    self.assertLess(base.index('AISetUnitScriptControlled(UnitLastCreated()'), base.index('"AP_Armory"'))
                if mission == "ap_phantoms_of_the_void":
                    patched = cache._phantoms_duel_hud(path.read_bytes()).decode()
                    self.assertEqual(patched.count("gv_aP_Core_locationVictory"), 1)
                    win = patched.split("bool gt_VictorySequence_Func (")[1].split("\n}")[0]
                    self.assertIn("gv_aP_Core_locationVictory", win)
                    self.assertIn("ST_Close();", win)
                    duel = patched.split("bool gt_VictoryDuelWin_Func (")[1].split("\n}")[0]
                    for body, action in ((duel, "TriggerEnable("), (win, "ST_Close();")):
                        self.assertLess(body.index("gv_templesDeactivated < 5"), body.index(action))
                        for i in range(5):
                            self.assertLess(body.index(f"!gv_templeSent[{i}]"), body.index(action))
                    self.assertNotIn("gv_templeSent[lv_index]", win)
                    self.assertNotIn("lv_index + gv_tEMPLE_LOCATION_OFFSET", win)
                    self.assertLess(patched.index("if (gv_templeSent[lv_location - gv_tEMPLE_LOCATION_OFFSET])"),
                                    patched.index("gv_templesDeactivated += 1;"))
                    self.assertIn("TriggerAddEventTimePeriodic(gt_VictoryDuelWin, 30.0", patched)
                    for suffix in ("", "2"):
                        self.assertIn("UnitGroupRemove(gv_cinematicHiddenUnits, lib5BD4895D_gv_aP_Core_controller" + suffix + ");", patched)
                if mission == "ap_the_reckoning":
                    court = cache._COURT_SCRIPT.read_text("utf-8")
                    merc = court.split("void SpireCourtMerc(unit u) {")[1].split("\n}")[0]
                    for guard in ("SpireVoidIsAttackWave(army)", "c_unitCountAlive)>=32", ">=12"):
                        self.assertLess(merc.index(guard), merc.index("UnitCreateEffectUnit"))
                if mission == "ap_rendezvous":
                    script = cache._rendezvous_stages(script.encode()).decode()
                    self.assertEqual(script.count("g_aprgRendezvous = true;"), 1)
                    for trigger in ("IntroCleanup", "MidCleanup"):
                        body = script.split("bool gt_" + trigger + "_Func (")[1].split("\n}")[0]
                        self.assertLess(body.index("gv_inCinematic = false;"), body.index("g_aprgRendezvousLive = true;"))
                        self.assertIn("APRG_CacheFixedPatrolPoints(gv_pLAYER_01_USER);", body)
                    self.assertIn("g_aprgRendezvousLive = false;\n    TriggerExecute(gt_MidQ", script)
                    self.assertEqual(script.count("!UnitGroupHasUnit(g_aprgSlaySpawnedEnemies,"), 2)
                    self.assertEqual(script.count("SpireRendezvousNative(UnitGroup("), 10)
                    for line in script.splitlines():
                        if "SpireRendezvousNative(UnitGroup(" in line:
                            self.assertEqual(line.count("("), line.count(")"))
                if mission == "ap_smash_and_grab":
                    script = cache._south_guardians(script.encode()).decode()
                    for uid in (149, 150, 151):
                        self.assertIn(f"UnitGroupAdd(auto06E5CB5F_g, UnitFromId({uid}))", script)
                    self.assertIn("autoBCAA4503_g = gv_artifactGuardiansSouth;", script)
                if mission == "ap_all_in":
                    self.assertIn("6 - SpireVoidLiveStock(spireNydusStock", script)
                    self.assertIn("SpireVoidLimitSpawnBatch(lp_qty,29", script)

    def test_free_switches_and_paid_evolutions(self):
        for key in ("AP_AssaultModeMengsk", "AP_FighterModeMengsk", "AP_UnsiegeMengsk",
                    "AP_SiegeModeMengsk", "AP_LiberatorMengskMorphtoAG", "AP_BarracksLand",
                    "AP_SH_Unsiege", "SpireExperiment_SEInfestedSiegeTankSiege3"):
            tag = "CAbilMorphPlacement" if key.endswith("Land") else "CAbilMorph"
            source = f'<Catalog><{tag} id="{key}"><InfoArray Unit="Target"/></{tag}></Catalog>'.encode()
            patched = cache._stance_costs(source)
            self.assertEqual(patched, cache._stance_costs(patched))
            self.assertIsNotNone(ET.fromstring(patched).find(
                f"{tag}/Flags[@index='IgnoreUnitCost'][@value='1']"))
        for key in ("AP_UpgradeToHive", "AP_MorphToRavager", "AP_MorphToOverseer",
                    "AP_UpgradeToPlanetaryFortress", "AP_MorphToBroodLord"):
            source = f'<Catalog><CAbilMorph id="{key}"><InfoArray Unit="Target"/></CAbilMorph></Catalog>'.encode()
            self.assertEqual(cache._stance_costs(source), source)
