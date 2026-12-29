"""Round-trip the release overlays for train health, enemy AI stock and mind control."""
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime/Runtime/Archipelago'))
import slay_mapcache as cache

AP = Path(cache.__file__).parent
TRAIN = Path(__file__).resolve().parents[2] / "Maps/ArchipelagoCampaign/WoL/ap_the_great_train_robbery.SC2Map"


class CampaignUnitRegressionTests(unittest.TestCase):
    @unittest.skipUnless((TRAIN / "MapScript.galaxy").is_file(), "AP campaign components needed")
    def test_train_catalog_uses_mission_difficulty_before_spawn(self):
        raw = (TRAIN / "MapScript.galaxy").read_text("utf-8-sig")
        script = cache._fix_side_objective_script(raw, TRAIN.name.lower())
        self.assertIn("lv_trainMaxLife = libNtve_gf_DifficultyValueFixed(2000.0, 2000.0, 3000.0, 3500.0);", script)
        init = script.split("bool gt_TrainInitialization_Func (bool testConds, bool runActions) {", 1)[1]
        life = init.index("lv_trainMaxLife = ")
        first = init.index("gf_CreateTrain(")
        for car in ("TarsonisEngine", "TarsonisEngineFast", "FreightCar", "Caboose"):
            for stat in ("LifeStart", "LifeMax"):
                line = (f'CatalogFieldValueSet(c_gameCatalogUnit, "{car}", "{stat}", '
                        'gv_pLAYER_06_TRAIN, FixedToString(lv_trainMaxLife, 0));')
                self.assertEqual(script.count(line), 1)
                self.assertIn(line, init[life:first])
        self.assertEqual(script[script.index("bool gt_SpawnTrains_Func"):],
                         raw[raw.index("bool gt_SpawnTrains_Func"):])
        with self.assertRaises(ValueError):
            cache._fix_side_objective_script(raw.replace("lv_trainMaxLife = ", "lv_newLife = "), TRAIN.name.lower())

    def test_jetpacks_preserve_campaign_identity_and_stock(self):
        script = (AP / "APRogue.galaxy").read_text("utf-8-sig")
        section = script[script.index("bool APRG_JetpacksEligible"):script.index("void APRG_EnableStealthTunnelType")]
        for token in ("ReplaceUnit(", "UnitCreate(", "UnitRemove(", "UnitKill(", "ModelSwap(", "Mutalisk"):
            self.assertNotIn(token, section)
        for token in ('"Marine"', '"Zealot"', '"Zergling"', 'UnitHasBehavior(source,"APRogueJetpacks")',
                      'UnitGroupAdd(g_aprgJetpacksProcessed,source)', 'UnitGetType(u)', 'APRG_EnemyAllUnits(player)'):
            self.assertIn(token, section)
        self.assertLess(section.index('g_aprgJetpacksProcessed = UnitGroupEmpty();'),
                        section.index('APRG_TickJetpackAttackWaves(player, GameGetMissionTime());'))
        behavior = ET.parse(AP / "SlayBugfixes.xml").find("CBehaviorBuff[@id='APRogueJetpacks']")
        self.assertEqual(behavior.find("MaxStackCount").get("value"), "1")
        self.assertEqual({link.get("index"): link.get("value")
                          for link in behavior.findall("Modification/PlaneDelta")}, {"Ground": "-1", "Air": "1"})

    def test_mind_control_native_autocast_matches_allowed_targets(self):
        path = cache._STUKOV_EXPERIMENTS / "Base.SC2Data/GameData" / cache._AUTOCAST_FILE
        root = ET.fromstring(cache._autocast_catalog(path.read_bytes(), cache._AUTOCAST))
        ability = root.find("CAbilEffectTarget[@id='AP_MindControl']")
        self.assertEqual(ability.find("AutoCastAcquireLevel").get("value"), "Defensive")
        self.assertTrue(all(ability.find(f"Flags[@index='{flag}']").get("value") == "1"
                            for flag in ("AutoCast", "AutoCastOn")))
        allowed, excluded = ability.find("AutoCastFilters").get("value").split(";")
        self.assertEqual(set(allowed.split(",")), {"Visible", "Enemy"})
        self.assertTrue({"Structure", "Heroic", "Worker", "Invulnerable", "UnderConstruction"}
                        .issubset(excluded.split(",")))
        self.assertEqual([n.get("value") for n in ability.findall("AutoCastValidatorArray")],
                         ["SpAutoSupply3", "AP_UseHiveMindEmulatorAny", "AP_NotHaveMindControlImmune"])
        supply = root.find("CValidatorUnitCompareField[@id='SpAutoSupply3']")
        self.assertEqual((supply.find("WhichUnit").get("Value"), supply.find("Field").get("value"),
                          supply.find("Compare").get("value"), supply.find("Value").get("value")),
                         ("Target", "Food", "LE", "-3"))
