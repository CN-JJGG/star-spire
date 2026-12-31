"""Guard Kerrigan's fixed command cards and native energy regeneration."""
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

import test_save_durability
import slay_mapcache as cache


ROOT = Path(cache.__file__).parent
SCRIPT = (ROOT / "APRogueRelicExpansion.galaxy").read_text("utf8")


class StoryIceTests(unittest.TestCase):
    def test_overload_scales_upgraded_regen_without_overwriting_the_hero(self):
        script = (ROOT / "APRogue.galaxy").read_text("utf8")
        tick = script.split("void APRG_ApplyEnergyOverload(int player) {", 1)[1].split("\n}", 1)[0]
        self.assertNotIn("UnitSetPropertyFixed", tick)
        self.assertNotIn("c_unitPropNormal", tick)
        self.assertIn("UnitGetPropertyFixed(u, c_unitPropEnergyMax, c_unitPropCurrent) > 0.0", tick)
        self.assertNotIn("c_unitPropEnergyRegen", tick)
        self.assertIn("APRG_IsNativeKerriganType(UnitGetType(u))", tick)
        self.assertLess(tick.index('UnitHasBehavior(u, "SpireEnergyOverload")'),
                        tick.index('UnitBehaviorAdd(u, "SpireEnergyOverload", u, 1)'))
        catalog = ET.parse(ROOT / "SlayBugfixes.xml")
        buff = catalog.find("CBehaviorBuff[@id='SpireEnergyOverload']")
        self.assertEqual(buff.find("MaxStackCount").get("value"), "1")
        self.assertIsNone(buff.find("Duration"))
        bonus = float(buff.find("Modification/VitalRegenMultiplier[@index='Energy']").get("value"))
        # The engine adds this fraction to the upgraded rate. Do not round
        # small rates (e.g. 0.5625), or replace K5's post-Zerus rate with 1.5.
        self.assertEqual(bonus, 2)

    def test_commander_forms_and_cocoons_do_not_rebuild_live_cards(self):
        script = (ROOT / "APRogue.galaxy").read_text("utf8")
        ice = SCRIPT.split("bool APRG_RelicIce(unit u) {", 1)[1].split("\n}", 1)[0]
        fixed = ice.split("if (APRG_IsNativeKerriganType(link)) {", 1)[1].split("\n    }", 1)[0]
        self.assertIn("return true;", fixed)
        self.assertIn("SpireIceFullCard", fixed)
        for mutation in ("APRG_RelicNativeStim(", "SpireVoidEnsureAbility", "CatalogFieldValueSet",
                         "UnitAbilityShow(", "UnitAbilityEnable(", "APRG_ArmIceStim("):
            self.assertLess(ice.index(fixed), ice.index(mutation))
            self.assertNotIn(mutation, fixed)
        self.assertNotIn("UnitAbilityRemove(", ice)
        self.assertNotIn("UnitAbilityAdd(", ice)
        for form in ("AP_K5Kerrigan", "AP_K5KerriganBurrowed", "AP_K5KerriganPsiStrike",
                     "K5Kerrigan", "K5KerriganBurrowed", "K5KerriganPsiStrike"):
            self.assertIn(f'unitType == "{form}"', script.split("bool APRG_IsNativeKerriganType(")[1].split("\n}")[0])
        for unit in ("AP_KerriganReviveCocoon", "KerriganReviveCocoon", "KerriganXelNagaReviveCocoon"):
            self.assertIn('link=="'+unit+'"', ice.split(fixed)[0])
        for path in ("APRG_FindKerriganCocoonPoint", "APRG_RemoveKerriganReviveCocoons"):
            block = script.split(path+"(int player) {")[1].split("\n}")[0]
            self.assertIn('"AP_KerriganReviveCocoon"', block)
            self.assertNotIn("StringContains",block)
            self.assertNotIn("KerriganXelNagaReviveCocoon",block)
        guard = script.split("bool APRG_IsShopKerriganHandle(")[1].split("\n}")[0]
        for term in ("UnitIsValid(u)", "UnitGetOwner(u) == player", "!APRG_IsEpilogueStoryUnit", "APRG_KerriganSupport_"):
            self.assertIn(term, guard)
        self.assertIn("!APRG_IsShopKerriganHandle(player, hero)",script)
        revive = script.split("void APRG_ConfirmShopKerriganRespawn(int player) {")[1].split("\n}")[0]
        self.assertLess(revive.index("DataTableValueRemove(true, iceKey)"),revive.index("APRG_RelicIce(g_aprgShopKerrigan)"))
        died = script.split("bool APRG_ShopKerriganDied(")[1].split("\n}")[0]
        self.assertIn("g_aprgShopKerriganDeathTime = GameGetMissionTime()",died)
        self.assertIn("!APRG_GameplayDeathAllowed(dead)",died)
        self.assertNotIn("APRG_PlayerMacroBaseReady",died)
        self.assertIn('TriggerAddEventUnitDied(TriggerCreate("APRG_ShopKerriganDied"), null)',script)

    def test_kerrigan_revive_skips_an_unwalkable_story_anchor(self):
        script = (ROOT / "APRogue.galaxy").read_text("utf8")
        allowed = script.split("bool APRG_KerriganLandingAllowed(point site) {")[1].split("\n}")[0]
        for term in ("RegionContainsPoint", "PointPathingPassable(site)", "!APRG_PointNearRakShirDuel"):
            self.assertIn(term,allowed)
        home = script.split("point APRG_KerriganSafeHomePoint(int player) {")[1].split("\n}")[0]
        self.assertIn("if (APRG_KerriganLandingAllowed(candidate)) { return candidate; }",home)
        self.assertIn("g_aprgShopKerriganDeathTime < 0.0 && creationAnchor == null",home)
        tick = script.split("void APRG_TickShopKerrigan(int player, fixed now) {")[1].split("\n}")[0]
        rescue = "if (!APRG_KerriganLandingAllowed(site)) { site = APRG_GroundApproach(g_aprgShopKerriganDeathPoint); }"
        self.assertLess(tick.index("APRG_FindKerriganCocoonPoint"),tick.index(rescue))
        self.assertLess(tick.index(rescue),tick.index("if (!APRG_KerriganLandingAllowed(site)) { return; }"))
        self.assertLess(tick.index(rescue),tick.index("UnitRevive(hero);"))

    def test_kerrigan_training_tracks_only_nearby_victims_needed_by_native_autocasts(self):
        training = (ROOT / "slay_stukov_experiments/Base.SC2Data/Scripts/HeroTraining.galaxy").read_text("utf8")
        damage = training.split("bool HTDamage(")[1].split("\n}")[0]
        self.assertIn("if (htHero==2 && UnitGetOwner(u)==htPlayer",damage)
        self.assertIn('if (htHero==1 && u==h && htHas[25]',damage)
        self.assertNotIn('HTRecent', damage.split('if (htHero==1 && u==h && htHas[25]')[1].split("if (htHero==2)")[0])
        recent = damage.split('if (htHero==1 && u!=h && a!=h')[0]
        self.assertIn('u==h && htHas[17]', recent)
        self.assertIn('u!=h && (htHas[9] || htHas[20]) && UnitGetOwner(u)==htPlayer', recent)
        self.assertIn('HTClose(u,UnitGetPosition(h),6.0)', recent)
        self.assertIn('UnitBehaviorSetDurationRemaining(u,"HTRecent",2.0)', recent)
        self.assertIn('else {HTGive(u,"HTRecent");}', recent)
        self.assertNotIn('UnitGroup(', recent)
        self.assertIn('htHero==2 || htHas[9] || htHas[16] || htHas[17] || htHas[20]', training)
        self.assertIn("if (!initial && (i==9 || i==16 || i==17 || i==20)) {HTWatchDamage();}",training)
        catalog = ET.parse(ROOT / "slay_stukov_experiments/Base.SC2Data/GameData/ZZZHeroTraining.xml")
        self.assertEqual(catalog.find("CBehaviorBuff[@id='HTRecent']/Duration").get("value"), "2")
        hurt = catalog.find("CValidatorLocationEnumArea[@id='HTAutoHurt']")
        self.assertEqual(hurt.find("AreaArray").get("Radius"), "6")
        self.assertEqual(hurt.find('Count').get("value"), "3")
        for skill, check in [(9, "HTAutoMend"), (17, "HTAutoUnderFire"), (20, "HTAutoHurt")]:
            self.assertIsNotNone(catalog.find(f"CValidatorCombine[@id='HTKAutoCheck{skill}']/CombineArray[@value='{check}']"))
        self.assertIn("if (htDamageWatching) {return;}",training)
        self.assertEqual(training.count('TriggerCreate("HTDamage")'),1)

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
        for guard in ("KerriganEpilogue03", "KerriganXelNagaReviveCocoon", "AP_InfestedStukov"):
            self.assertLess(ice.index(guard), ice.index("SpireVoidEnsureAbility("))
        self.assertIn('!SpireVoidEnsureAbility(u,"APRogueRelicIceStim")', ice)
        self.assertIn('APRG_RelicBuff(u,"SpireIceFullCard")', ice.split("SpireVoidEnsureAbility(")[1])
        main = (ROOT / "APRogue.galaxy").read_text("utf8")
        self.assertNotIn("UnitAbilityAdd(", main)
        self.assertIn('SpireVoidEnsureAbility(home, "AP_DH_DehakaHatcheryTrainEgg")', main)
        data = ET.parse(ROOT / "SlayBugfixes.xml")
        gate = data.find("CBehaviorBuff[@id='SpireIceFullCard']/PeriodicEffect").get("value")
        ability = data.find(f"CEffectSet[@id='{gate}']")
        self.assertEqual([v.get("value") for v in ability.findall("ValidatorArray")],
                         ["SpireIceReady", "SpireIceCanPay", "AP_CasterIsFiringOrAnimatingWeapon"])
        self.assertEqual([e.get("value") for e in ability.findall("EffectArray")],
                         ["SpireIcePayLife", "APRogueRelicIceStimApply"])
        self.assertEqual(data.find("CEffectModifyUnit[@id='SpireIcePayLife']/VitalArray/Change").get("value"), "-10")
        self.assertEqual(data.find("CBehaviorBuff[@id='APRogueRelicIceStimBuff']/Duration").get("value"), "15")
