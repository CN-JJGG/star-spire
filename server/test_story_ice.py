"""Keep relic Ice out of SC2's dynamic story command-card construction."""
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

import test_save_durability
import slay_mapcache as cache


ROOT = Path(cache.__file__).parent
SCRIPT = (ROOT / "APRogueRelicExpansion.galaxy").read_text("utf8")


class StoryIceTests(unittest.TestCase):
    def test_amon_compiled_card_with_legacy_tombstones(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "UnitData.xml"
            path.write_text("""<Catalog><CUnit id="KerriganEpilogue03">
                <CardLayouts index="0">
                    <LayoutButtons index="5" Face="KerriganEpilogue03QuantumRay" />
                    <LayoutButtons index="11" removed="1" />
                    <LayoutButtons index="12" removed="1" />
                </CardLayouts>
                <CardLayouts index="1" removed="1"/>
            </CUnit></Catalog>""", encoding="utf8")
            raw = cache._rooted_tunnel_map_catalog(path, void_cards=True, map_id="ap_amon_s_fall")
        unit = ET.fromstring(raw).find("CUnit[@id='KerriganEpilogue03']")
        self.assertEqual(unit.find("AbilArray[@index='10']").get("Link"), "APRogueRelicIceStim")
        buttons = unit.findall("CardLayouts[@index='0']/LayoutButtons")
        self.assertEqual(len(buttons), len({b.get("index") for b in buttons}))
        live = [b for b in buttons if b.get("removed") != "1"]
        self.assertEqual(len(live), 7)
        self.assertEqual(len({(b.get("Row"), b.get("Column")) for b in live}), 7)
        self.assertEqual({b.get("AbilCmd") for b in live if b.get("Row") == "2"}, {
            "KerriganEpilogue03QuantumRay,Execute", "KerriganEpilogue03Heal,Execute",
            "KerriganEpilogue03CreepTeleport,Execute", "KerriganEpilogue03Extinction,Execute",
            "KerriganEpilogue03QuantumRay,Cancel"})
        self.assertEqual(unit.find("CardLayouts[@index='1']").get("removed"), "1")
        self.assertNotIn("APRG_TickAmonNormalKerrigan", (ROOT / "APRogue.galaxy").read_text("utf8"))

    def test_story_overlays_have_no_duplicate_commands_and_do_not_touch_other_maps(self):
        self.assertEqual(len(cache._STORY_ICE_SLOTS), 4)
        for mid, slots in cache._STORY_ICE_SLOTS.items():
            root = ET.fromstring("<Catalog/>")
            cache._story_ice_cards(root, mid)
            cache._story_ice_cards(root, mid)
            for link, _, _ in slots:
                with self.subTest(mid=mid, link=link):
                    hero = root.find(f"CUnit[@id='{link}']")
                    self.assertEqual(len(hero.findall("AbilArray[@Link='APRogueRelicIceStim']")), 1)
                    commands = hero.findall("CardLayouts/LayoutButtons[@Face='APRogueRelicIceStim']")
                    self.assertEqual(len(commands), 1)
                    self.assertEqual(commands[0].get("Requirements"), "APRogueRelicIceRequirement")
                    self.assertNotIn("removed", commands[0].attrib)
                    self.assertIn(f'link=="{link}"', SCRIPT)
        root = ET.fromstring("<Catalog/>")
        cache._story_ice_cards(root, "ap_the_outlaws")
        self.assertEqual(len(root), 0)

    def test_future_slot_conflict_is_not_silently_overwritten(self):
        root = ET.fromstring("""<Catalog><CUnit id="KerriganEpilogue03">
            <AbilArray index="10" Link="NewStorySkill"/></CUnit></Catalog>""")
        with self.assertRaisesRegex(ValueError, "Unexpected story ability"):
            cache._story_ice_cards(root, "ap_amon_s_fall")

    def test_no_runtime_story_mutation_or_33rd_ability(self):
        ice = SCRIPT.split("bool APRG_RelicIce(unit u) {", 1)[1].split("\n}", 1)[0]
        for guard in ("KerriganEpilogue03", "KerriganXelNagaReviveCocoon", "UnitAbilityCount(u)>=32"):
            self.assertLess(ice.index(guard), ice.index("UnitAbilityRemove("))
            self.assertLess(ice.index(guard), ice.index("UnitAbilityAdd("))
        data = ET.parse(ROOT / "SlayBugfixes.xml")
        gate = data.find("CBehaviorBuff[@id='SpireIceFullCard']/PeriodicEffect").get("value")
        ability = data.find(f"CEffectSet[@id='{gate}']")
        self.assertEqual([v.get("value") for v in ability.findall("ValidatorArray")],
                         ["SpireIceReady", "SpireIceCanPay", "AP_CasterIsFiringOrAnimatingWeapon"])
        self.assertEqual([e.get("value") for e in ability.findall("EffectArray")],
                         ["SpireIcePayLife", "APRogueRelicIceStimApply"])
        self.assertEqual(data.find("CEffectModifyUnit[@id='SpireIcePayLife']/VitalArray/Change").get("value"), "-10")
        self.assertEqual(data.find("CBehaviorBuff[@id='APRogueRelicIceStimBuff']/Duration").get("value"), "15")
