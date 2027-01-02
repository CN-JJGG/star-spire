"""Siege Mode must leave native campaign pickups in place."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT.parent / "Maps/ArchipelagoCampaign"
ROGUE = (ROOT / "runtime/Runtime/Archipelago/APRogue.galaxy").read_text("utf-8-sig")


class SiegePickupTests(unittest.TestCase):
    def test_normal_and_x5_reject_occupied_points_before_spawn_and_after_snap(self):
        spawn = ROGUE.split("void APRG_TrySpawnSiegeMode(int player) {", 1)[1].split("\n}", 1)[0]
        self.assertIn("int targetCount = 10;", spawn)
        self.assertIn("APRG_EXT4_MUT_SIEGE_MODE_X5)) { targetCount = 50; }", spawn)
        self.assertIn("g_aprgSiegeRetries >= APRG_STATIC_SPAWN_MAX_RETRIES", spawn)
        actions = [
            "g_aprgSiegeRetries += 1;",
            "p = APRG_FindSiegeModeSpawnPoint(player, 15.0);",
            "if (p == null || APRG_SiegePointNearPickup(p)) { return; }",
            "APRG_PointNearPlayerOrAlliedBuilding(p, player, 15.0)",
            'created = UnitCreate(1, "SiegeTankSieged", 0, owner, p,',
            "if (UnitGroupCount(created, c_unitCountAlive) == 0) { return; }",
            "tank = UnitGroupUnitFromEnd(created, 1);",
            "if (APRG_SiegePointNearPickup(UnitGetPosition(tank))) {",
            "UnitRemove(tank);",
            "return;\n    }",
            "APRG_RegisterMutationEnemyGroup(created);",
            "g_aprgSiegeSpawned += 1;",
        ]
        positions = [spawn.index(action) for action in actions]
        self.assertEqual(sorted(positions), positions)
        self.assertEqual(1, spawn.count("g_aprgSiegeSpawned +="))
        self.assertNotIn("UnitKill(", spawn)

    def test_pickups_are_checked_locally_for_all_owners(self):
        guard = ROGUE.split("bool APRG_SiegePointNearPickup(point p) {", 1)[1].split("\n}", 1)[0]
        self.assertIn("UnitGroup(null, c_playerAny, RegionCircle(p, 4.0)", guard)
        self.assertIn("c_targetFilterItem", guard)
        self.assertIn('StringContains(UnitAbilityGet(u, j), "Pickup", c_stringAnywhere, c_stringNoCase)', guard)
        self.assertNotRegex(guard, r"c_targetFilter(?:Hidden|Invulnerable)|Unit(?:Kill|Remove|SetPosition)\(")

    @unittest.skipUnless(MAPS.is_dir(), "requires unpacked campaign maps")
    def test_real_relic_locations_and_pickup_callbacks(self):
        relics = {}
        for objects in MAPS.glob("*/*.SC2Map/Objects"):
            ids = set(re.findall(r'<ObjectUnit Id="(\d+)"[^>]*UnitType="ProtossRelic"', objects.read_text("utf-8-sig")))
            if not ids:
                continue
            script = objects.with_name("MapScript.galaxy").read_text("utf-8-sig")
            self.assertIn('AbilityCommand("Pickup", 0)', script, objects.parent.stem)
            for uid in ids:
                self.assertIn(f"EventUnit() == UnitFromId({uid})", script, objects.parent.stem)
            relics[objects.parent.stem] = ids
        self.assertEqual({"430", "584", "832", "649"}, relics["ap_smash_and_grab"])
        self.assertTrue({"ap_cutthroat", "ap_supernova", "ap_the_dig", "ap_welcome_to_the_jungle"} <= relics.keys())
