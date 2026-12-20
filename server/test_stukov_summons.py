"""Production rules shared by Banshee Swarm and Cloning Technology."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
SCRIPT = (AP / "APRogue.galaxy").read_text("utf-8-sig")
EXPERIMENTS = AP / "slay_stukov_experiments/Base.SC2Data"


class StukovSummonsTest(unittest.TestCase):
    def test_meat_grinder_pair_in_both_queue_paths(self):
        queue = SCRIPT.split("void APRG_EnqueueMeatGrinderMarines(unit produced, int player) {", 1)[1].split("\n}", 1)[0]
        self.assertEqual(queue.count("APRG_SpawnMeatGrinderExtra("), 2)
        self.assertIn("g_aprgMeatGrinderRemaining[slot] = 2;", queue)
        self.assertIn("APRG_IsDominionInfantry(type)", SCRIPT)

    def test_blackbox_recovery_is_silent(self):
        script = (AP / "APRogueMengskStatecraft.galaxy").read_text("utf-8-sig")
        self.assertNotIn('StringExternal("APRG/MS/Blackbox")', script)
        self.assertIn("APRG_MS_BlackboxDeath(vOwner, victim)", script)
        self.assertIn("c_aprgMSBlackboxCooldown = 120.0", script)

    def test_royal_products_skip_only_copy_effects(self):
        guard = SCRIPT.split("bool APRG_ProtectedRoyalProduct(", 1)[1].split("\n}", 1)[0]
        for chassis in ("Marine", "Goliath", "Banshee"):
            self.assertIn(f'"AP_{chassis}Mengsk"', guard)
            self.assertNotIn(f'"AP_{chassis}"', guard)
        for name in ("TryCloneProducedUnit", "TryGoliathsOnlineProducedUnit", "TryMeatGrinderProducedUnit"):
            fn = SCRIPT.split("void APRG_" + name + "(", 1)[1].split("\n}", 1)[0]
            self.assertLess(fn.index("APRG_ProtectedRoyalProduct"), fn.index("DataTableSetBool"))

    def test_swarm_targets_only_normal_banshees(self):
        trigger = SCRIPT.split("bool APRG_BansheeSwarm_Func(", 1)[1].split("\n}", 1)[0]
        guard = trigger.split("APRG_CreatePlayerUnitsSafe", 1)[0]
        allowed = set(re.findall(r'unitType != "([^"]+)"', guard))
        self.assertEqual(allowed, {"Banshee", "AP_Banshee", "AP_SH_Banshee"})
        self.assertNotIn('StringContains(unitType, "Banshee"', guard)
        self.assertLess(trigger.index("c_unitCountAlive) != 6"), trigger.index("UnitRemove(trained)"))
        self.assertLess(trigger.index("c_unitCountAlive) != 6"), trigger.index("APRG_HalveBansheeDamage"))

    def test_combat_grafts_are_recognized_by_player_summons(self):
        resolver = SCRIPT.split("string APRG_PlayerSpawnCatalogTypeForPlayer(", 1)[1].split("\n}", 1)[0]
        self.assertIn("APRG_StukovIsTroop(unitType)", resolver)
        self.assertIn("APRG_PlayerSpawnCandidateHealthy", resolver)
        roster = (EXPERIMENTS / "Scripts/SpireCombatGrafts.galaxy").read_text("utf-8-sig")
        recognized = set(re.findall(r'link == "([^"]+)"', roster.split("bool SpireCombatGraftIsUnit(", 1)[1]))
        production = ET.parse(EXPERIMENTS / "GameData/CombatGraftProduction.xml")
        trained = {e.get("Value") for e in production.iter("EffectArray")
                   if ".Unit[" in e.get("Reference", "") and e.get("Value", "").startswith("SpireExperiment_SEInfested")}
        self.assertIn("SpireExperiment_SEInfestedBansheeImmortal", trained)
        self.assertFalse(trained - recognized, trained - recognized)
