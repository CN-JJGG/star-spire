"""Check both ends of the zergling burrow marker's native morph binding."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET


SOURCE = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"


class BurrowMarks(unittest.TestCase):
    def test_splats_follow_the_unit_and_keep_native_visibility(self):
        catalog = ET.parse(SOURCE / "SlayBugfixes.xml")
        for unit in ("AP_Zergling", "AP_MercZergling", "AP_PrimalZergling", "APRogueMercZZ14"):
            with self.subTest(unit=unit):
                mark, = catalog.findall(f"CActorSplat[@id='{unit}BurrowedSplat']")
                self.assertGreater(float(mark.find("AutoScaleFactor").get("value")), 1)
                self.assertIsNone(mark.find("Inherits[@index='Visibility']"))
                self.assertIsNone(mark.find("On"))
                if unit == "APRogueMercZZ14":
                    self.assertEqual(mark.get("parent"), "BurrowedSplat")
                    self.assertEqual(mark.get("unitName"), unit)
                    tech = ET.parse(SOURCE / "slay_protoss_mercenary/Base.SC2Data/GameData/HTXLHybridMercTech.xml")
                    for side, result in (("Down", unit+"Burrowed"), ("Up", unit)):
                        info = tech.find(f"CAbilMorph[@id='{unit}Burrow{side}']/InfoArray")
                        self.assertEqual(info.get("Unit"), result)
                else:
                    self.assertIsNone(mark.get("parent"))
                    self.assertIsNone(mark.get("unitName"))
                if unit == "AP_Zergling":
                    self.assertEqual(mark.find("HostSiteOps").get("Ops"), "SOpAttachOrigin")

    def test_enemy_burrowed_morphs_restore_surface_actor_and_exit(self):
        data = ET.parse(SOURCE / "SpireVoidCurse.xml")
        forms = {m.get("value") for m in data.findall("CEffectMorph/MorphUnit")
                 if m.get("value").endswith("Burrowed")}
        self.assertEqual(forms, {"AP_" + kind + "Burrowed" for kind in (
            "Zergling", "Baneling", "Roach", "Hydralisk", "Ultralisk",
            "SwarmHost", "Impaler", "Lurker")})
        script = (SOURCE / "SpireVoidCurse.galaxy").read_text("utf-8-sig")
        mapping = script.split("string SpireVoidActor(string form) {", 1)[1].split("return form;", 1)[0]
        for form in forms:
            actor = form.removesuffix("Burrowed")
            self.assertIn(f'if (form == "{form}") {{ return "{actor}"; }}', mapping)
        self.assertIn('ActorCreate(ActorScopeFromUnit(u),SpireVoidActor(form)', script)
        self.assertIn('ActorFromScope(ActorScopeFromUnit(u),k+"Splat")==null', script)
        self.assertIn('ActorSend(main,"Create "+k+"Splat")', script)
        kit = script.split("void SpireVoidRestoreKit(", 1)[1].split("void SpireVoidRebindGlaze(", 1)[0]
        self.assertIn('link="AP_Burrow"+StringSub(form,4,StringLength(form)-8)+"Up"', kit)
        self.assertIn('SpireVoidEnsureAbility(u,"AP_BurrowZerglingDown")', kit)
        self.assertIn('link="AP_UnburrowImpaler"', kit)
        self.assertIn('link="AP_MorphToSwarmHost"', kit)
        self.assertIn('if (SpireVoidEnsureAbility(u,link)) { UnitAbilityEnable(u,link,true); }', kit)

    def test_ambush_rechecks_type_before_releasing_tracked_enemy(self):
        script = (SOURCE / "APRogue.galaxy").read_text("utf-8-sig")
        tick = script.split("void APRG_TickBurrowedZerglings(int player) {", 1)[1].split("bool APRG_AddBestDonorWeapon", 1)[0]
        release = tick.split("nearest = UnitGroupClosestToPoint", 1)[1]
        self.assertIn('emerge = "BurrowZerglingUp"', release)
        self.assertIn('if (UnitGetType(u) == "AP_ZerglingBurrowed") { emerge = "AP_BurrowZerglingUp"; }', release)
        self.assertLess(release.index("!UnitIssueOrder(u, wake, c_orderQueueReplace)"),
                        release.index("UnitGroupRemove(g_aprgBurrowedZerglings, u)"))
