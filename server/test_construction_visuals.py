"""Construction tracks and real power levels must survive accelerated completion."""
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT.parent / "Mods/ArchipelagoPlayer.SC2Mod"
sys.path.insert(0, str(ROOT / "runtime/Runtime/Archipelago"))
try:
    import slay_mapcache as cache
finally:
    sys.path.pop(0)


class ConstructionVisualTests(unittest.TestCase):
    def test_preserve_morph_only_and_construction_children(self):
        raw = b"""<Catalog>
            <CActorUnit id="AP_Test" unitName="AP_Test" parent="ZergBuildingEx"><Model value="Test"/></CActorUnit>
            <CActorModel id="AP_TestBuild" parent="ZergBuildingBuild"><Model value="TestBuild"/></CActorModel>
            <CActorUnit id="AP_Morph" unitName="AP_Morph" parent="ZergBuildingEx"><BuildModel value="Morph"/></CActorUnit>
            <CActorModel id="AP_MorphBuild" parent="ModelAdditionNoAnims"/>
        </Catalog>"""
        patched = cache._construction_actors(raw)
        self.assertEqual(patched, raw.replace(b'<Model value="Test"/>', b'<BuildModel value="Invisible"/><Model value="Test"/>'))

    def test_power_recovery_checks_actual_power_after_birth(self):
        events = ET.parse(cache._BUILD_VISUALS).findall("CActorEventMacro[@id='SpirePowerVisualFinish']/On")
        creation, finish, timer, *actions = events
        self.assertEqual(creation.get("Terms"), "ActorCreation; ValidateUnit NotDeadOrConstruction")
        self.assertEqual(creation.get("Send"), timer.get("Send"))
        self.assertEqual(finish.get("Terms"), "UnitConstruction.*.Finish")
        self.assertEqual(finish.get("Send"), timer.get("Send"))
        self.assertEqual(timer.get("Terms"), "UnitBirth.*.Normal")
        command, delay, name = timer.get("Send").split()
        self.assertEqual(command, "TimerSet")
        self.assertGreater(float(delay), 0.1)
        for action in actions:
            self.assertEqual(action.get("Terms").split("; ")[:3], [
                "TimerExpired", "TimerName " + name, "!ValidateUnit HasNoPower"])
        self.assertTrue({"AnimGroupRemove Unpowered", "StatusSet Unpowered 0", "AnimSetPaused GL_BSD 0",
                         "AnimSetPaused GL_BSD_A 0", "SetTransferOverrideAnim"} <= {e.get("Send") for e in actions})

    @unittest.skipUnless((PLAYER / cache._PLAYER_ACTORS).is_file(), "Requires campaign player data")
    def test_overlay_covers_both_power_macros_and_preserves_other_actors(self):
        signature = cache._source_signature(PLAYER)[1][cache._PLAYER_ACTORS]
        self.assertIn(cache._file_digest(cache._BUILD_VISUALS).hex(), signature)
        data = cache._reserve_turret_actors((PLAYER / cache._PLAYER_ACTORS).read_bytes())
        compiled = cache._construction_actors(data)
        self.assertEqual(compiled, cache._construction_actors(compiled))
        catalog = ET.fromstring(compiled)
        self.assertEqual(len(catalog.findall("CActorEventMacro[@id='SpirePowerVisualFinish']")), 1)
        original = ET.fromstring(data)
        changes = set()
        for old, actor in zip(original.findall('CActorUnit'), catalog.findall('CActorUnit'), strict=True):
            uid = actor.get("id")
            if ET.tostring(old) == ET.tostring(actor):
                continue
            changes.add(uid)
            if old.find("Macros[@value='ProtossBuildingPowerUp']") is not None:
                self.assertEqual(len(actor.findall("Macros[@value='SpirePowerVisualFinish']")), 1)
            else:
                self.assertIn(old.get("parent"), ("ZergBuilding", "ZergBuildingEx"))
                self.assertEqual([m.get("value") for m in actor.findall("BuildModel")], ["Invisible"])
                self.assertIsNotNone(original.find(f"CActorModel[@id='{uid}Build']"))
                self.assertEqual([m.attrib for m in old.findall("Model")], [m.attrib for m in actor.findall("Model")])
        self.assertTrue({"AP_SpawningPool", "AP_Hatchery", "AP_RoachWarren", "AP_SpineCrawler",
                         "AP_ExtractorRich", "AP_Gateway", "AP_Forge", "AP_PhotonCannon", "AP_ShieldBattery"} <= changes)
        self.assertFalse({"AP_Pylon", "AP_Nexus", "AP_SCV", "AP_Drone", "AP_Barracks",
                          "AP_NydusWorm", "AP_ImpalerDen", "AP_LurkerDen", "AP_Hive"} & changes)
