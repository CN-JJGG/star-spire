"""Check native objectives, campaign spawn adapters and stance costs."""
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime/Runtime/Archipelago"))
import slay_mapcache as cache


class CampaignRegressions(unittest.TestCase):
    def test_rendezvous_no_stage_gate(self):
        import test_save_durability
        from worlds.sc2 import slay_the_starcraft as slay
        self.assertNotIn("rendezvous", slay.MISSION_SPAWN_OPENING_REGIONS)
        self.assertNotIn("rendezvous", slay.MISSION_SPAWN_STAGE_OBJECTIVES)
        self.assertEqual(slay.MISSION_SPAWN_OPENING_REGIONS["lab rat"], 47)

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
                if mission == "ap_phantoms_of_the_void":
                    patched = cache._phantoms_duel_hud(path.read_bytes()).decode()
                    self.assertEqual(patched.count("gv_aP_Core_locationVictory"), 1)
                    win = patched.split("bool gt_VictorySequence_Func (")[1].split("\n}")[0]
                    self.assertIn("gv_aP_Core_locationVictory", win)
                    self.assertIn("ST_Close();", win)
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
