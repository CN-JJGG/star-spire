"""Cross-check Seven Curses spell footprints, active windows and actor ownership."""
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
sys.path.insert(0, str(AP))
from slay_night_supplies import SUPPLIES


class NightFx(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.xml = ET.Element("Catalog")
        cls.code = ""
        for name in ("SpireTacticalSupplies", "SevenShell"):
            cls.xml.extend(ET.parse(AP/(name+".xml")).getroot())
        for name in ("SpireNightSupplies", "SevenShell"):
            cls.code += (AP/(name+".galaxy")).read_text("utf8")

    def node(self, kind, key):
        nodes = self.xml.findall(f"{kind}[@id='{key}']")
        self.assertEqual(len(nodes), 1, key)
        return nodes[0]

    def test_iron_curtain_stops_scripted_damage_too(self):
        iron = self.node("CBehaviorBuff", "NSIron")
        state = iron.find("Modification/StateFlags[@index='Invulnerable']")
        self.assertEqual(state.get("value"), "1")
        response = iron.find("DamageResponse")
        self.assertEqual(response.get("Location"), "Defender")
        self.assertEqual(response.get("ModifyFraction"), "0")
        self.assertEqual(response.get("ModifyMinimumDamage"), "1")
        self.assertIn('if(tower || NMHome(u)){NSBuff(u,"NSIron",20.0);}', self.code)

    def test_iron_stomach_tracks_distinct_attackers_per_victim(self):
        hit = self.code.split("bool NMDamage(", 1)[1].split("void NMFog(", 1)[0]
        death = self.code.split("bool NMDeath(", 1)[1].split("void NMDefense(", 1)[0]
        self.assertNotIn("UnitGetTag(h)%6", hit)
        self.assertIn('NMKey(u,"assist")', hit)
        self.assertIn("if(!UnitGroupHasUnit(g,h)){UnitGroupAdd(g,h);}", hit)
        self.assertIn("DataTableValueRemove(true,id)", death)
        self.assertIn("v!=h&&NMLive(v)&&UnitGetOwner(v)==nmPlayer", death)

    def test_targeting(self):
        targeted = {k: radius for k, _, radius, *_ in SUPPLIES if radius}
        self.assertEqual(targeted, {6:7, 7:8, 8:10, 10:4, 11:12, 12:6, 13:5, 15:8})
        self.assertEqual(len(SUPPLIES)-len(targeted), 9)
        for radius in set(targeted.values()):
            ring = self.node("CActorRange", f"SpireTacticalLiveRange{radius}")
            self.assertEqual(float(ring.find("Range").get("value")), radius)
        flare = self.node("CEffectCreatePersistent", "NSFlare")
        self.assertEqual(float(flare.find("RevealRadius").get("value")), 12)
        for line in ("if(kind==3006){radius=7.0;}", "if(kind==3013){radius=5.0;}",
                     "if(k==3010){radius=4.0;", "if(k==3011){radius=12.0;",
                     "if(k==3012){radius=6.0;", "radius=10.0;nsNext", "fixed radius=8.0;"):
            self.assertIn(line, self.code)

    def test_ground_windows(self):
        durations = {"NSWarning":(4,1.5), "NSFlare":(12,45), "NSAnchor":(6,12),
                     "NSHole":(8,6), "NMMist":(6,8)}
        durations.update({f"NSFlash{r}":(r,0.6) for r in range(4,8)})
        for ident, (radius, seconds) in durations.items():
            with self.subTest(ident=ident):
                self.assertIn(f'PlayerCreateEffectPoint(nmPlayer,"{ident}"',self.code)
                effect = self.node("CEffectCreatePersistent", ident)
                self.assertEqual(float(effect.find("ExpireDelay").get("value")), seconds)
                ring = self.node("CActorRange", ident+"Ring")
                self.assertEqual(float(ring.find("Range").get("value")), radius)
                host = ring.find("Host").get("Subject")
                actor = self.node("CActorSite" if "Flash" in ident else "CActorModel", host)
                events = {(node.get("Terms"), node.get("Send"), node.get("Target")) for node in actor.findall("On")}
                self.assertIn((f"Effect.{ident}.Start","Create",None), events)
                self.assertIn((f"Effect.{ident}.Stop","Destroy",None), events)
                self.assertIn(("ActorCreation", "Create "+ident+"Ring", None),events)
                self.assertIn(("ActorDestruction", "Destroy", ident+"Ring"),events)
                self.assertIn(("TimerExpired; TimerName End", "Destroy", None),events)
                timer = next(float(s.split()[1]) for _,s,_ in events if s.startswith("TimerSet "))
                self.assertTrue(seconds < timer <= seconds + .5)
                if actor.tag == "CActorModel":
                    self.assertEqual(actor.find("ModelFlags[@index='AllowHitTest']").get("value"),"0")

    def test_host_expiry(self):
        for behavior, tag, name in [
            ("NSDecoy","CActorRange","NSDecoyRing"), ("NMAlert","CActorRange","NMAlertRing"),
            ("NSMark","CActorModel","NSMarkFX"), ("NSIron","CActorModel","NSIronFX"),
            ("NMShell","CActorModel","NMShellFX"), ("NSFreeze","CActorSimple","NSFreezeGlaze")]:
            with self.subTest(behavior=behavior):
                self.node("CBehaviorBuff",behavior)
                actor = self.node(tag,name)
                cleanup = {on.get("Terms") for on in actor.findall("On") if on.get("Send") == "Destroy"}
                self.assertTrue({f"Behavior.{behavior}.Off", "ActorOrphan","UnitDeath"} <= cleanup)
                if tag == "CActorRange":
                    self.assertEqual(float(actor.find("Range").get("value")),10)
        for behavior, seconds in {"NSDecoy":35,"NSMark":30,"NSIron":20,"NSChill":8,"NSWave":20,
                                  "NSCorrode":30,"NSFreeze":12,"NSSerum":20,"NMShell":4}.items():
            node = self.node("CBehaviorBuff",behavior)
            self.assertEqual(float(node.find("Duration").get("value")),seconds)

    def test_thaw_applies_slow_to_the_frozen_unit(self):
        freeze = self.node("CBehaviorBuff","NSFreeze")
        chill = self.node("CEffectApplyBehavior",freeze.find("FinalEffect").get("value"))
        self.assertEqual(chill.find("WhichUnit").get("Value"),"Source")
        self.assertEqual(chill.find("Behavior").get("value"),"NSChill")
        self.assertIn("UnitBehaviorAdd(u,name,u,1)",self.code)

    def test_stop_is_not_an_extra_buff_pulse(self):
        for line in ("if(k==3011 || k==3012){return;}", "MinF(0.65,left)", "MinF(0.4,left)",
                     "if(!stop && NSLeader(u))", "if(j==7){duration=1.0;}", "MinF(1.3,alert)",
                     "TriggerEnable(nsLeech,false)", "TriggerEnable(nsLeech,true)"):
            self.assertIn(line, self.code)
