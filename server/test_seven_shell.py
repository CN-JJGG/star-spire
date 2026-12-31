"""Contract for seven curses content, runtime XML and both client locales."""
import json
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

import test_relic_shop50
import slay_adventure_gear as gear
import slay_seven as seven


class SevenCatalog(unittest.TestCase):
    def test_blindfold_survives_hud_restore_without_regranting_resources(self):
        import slay_relic_expansion as relics
        for keys, flag in (([], "0"), (["nm_56"], "1")):
            rules, ctx, _ = test_relic_shop50.RelicShopTest().start(*keys, nightmare=True)
            packet, = (cmd for cmd in relics.native_commands(rules, ctx, 1) if cmd.startswith("?NMShell "))
            self.assertEqual(packet.split()[1], "0" * 55 + flag + "0" * 10)
        script = Path(seven.__file__).with_name("SevenShell.galaxy").read_text("utf-8-sig")
        cover, config = script.split("void NMHideMinimap(){", 1)[1].split("bool NMConfig(", 1)
        for slot in ("GameUI", "CinematicMode", "StoryMode"):
            self.assertIn("libNtve_gv__GameUIVisible[nmPlayer][c_syncFrameTypeMinimapPanel]"
                          f"[libNtve_ge_GameUIStoreIndex_{slot}]=false;", cover)
        self.assertIn("UISetFrameVisible(PlayerGroupSingle(nmPlayer),c_syncFrameTypeMinimapPanel,false)", cover)
        self.assertIn("nmOwn[56]&&UIFrameVisible(nmPlayer,c_syncFrameTypeMinimapPanel)", cover)
        self.assertNotIn("APRG_RelicResources", cover)
        self.assertNotIn("g_aprgStarted", cover)
        self.assertNotIn("g_aprgCombatPhaseStarted", cover)
        init = config.split("if(nmOwn[56]){", 1)[1].split("}", 1)[0]
        self.assertIn("NMHideMinimap();", init)
        self.assertIn('TriggerCreate("NMBlindfoldTick")', init)
        self.assertEqual(init.count("APRG_RelicResources(1000,500)"), 1)

    def test_epic_relics_in_nightmare_only_and_ground_roster_packet(self):
        keys = {"nm_31", "nm_32", "nm_52"}
        for nightmare in (False, True):
            s, ctx, _ = test_relic_shop50.RelicShopTest().start(nightmare=nightmare)
            for key in keys:
                self.assertEqual(gear.gear_race_allowed(ctx, gear.RELIC + key), nightmare)
                self.assertEqual(gear.effect_quality(s, key), 4)
                self.assertEqual(gear.gear_price(s, gear.RELIC + key, ctx), 1500)
            packets = seven.commands(s, ctx, 1, keys)
            if nightmare:
                self.assertIn("AP_Marine", packets[0].split())
                self.assertEqual(packets[-1].split()[:2], ["?NMShell", "0" * 30 + "11" + "0" * 19 + "1" + "0" * 14])
            else:
                self.assertEqual(packets, [])

    def test_nightmare_epic_relic_qualities_in_shop_and_wiki(self):
        root = Path(seven.__file__).parent
        items = dict(seven.entries())
        wiki = root / "slay_assets/wiki/data/wiki-data.json"
        index = {r["id"]: r for r in json.loads(wiki.read_text("utf8"))["rows"]}
        for i, name in ((31, "黑火药"), (32, "漏底桶"), (52, "断指环")):
            with self.subTest(name=name):
                item = items[f"nm_{i}"]
                self.assertEqual((item["name"]["zhCN"], item["quality"], item["price"]), (name, 4, 1500))
                self.assertTrue(item["nightmare_only"])
                row = index[f"relics:nm_{i}"]
                self.assertEqual((row["quality"], row["description"]), ("史诗", item["description"]["zhCN"]))
                self.assertIn(["基础军费", str(item["price"])], row["facts"])
                for locale in ("zhCN", "enUS"):
                    self.assertEqual(seven.strings(locale)[f"Behavior/Tooltip/NM{i}"], item["description"][locale])

    def test_bucket_gas_thresholds_match_both_tooltips(self):
        script = Path(seven.__file__).with_name("SevenShell.galaxy").read_text("utf-8-sig")
        self.assertIn("const int nmGasCap=1000;", script)
        self.assertIn("const int nmGasPerUnit=75;", script)
        economy = script.split("void NMEconomy(){", 1)[1].split("bool NMTick(", 1)[0]
        self.assertIn("nmGas+=gas-nmGasCap;", economy)
        self.assertIn("c_playerPropOperSetTo,nmGasCap", economy)
        self.assertIn("nmGas>=nmGasPerUnit", economy)
        self.assertIn("nmGas-=nmGasPerUnit;", economy)
        for locale in ("zhCN", "enUS"):
            text = seven.strings(locale)["Behavior/Tooltip/NM32"]
            for number in ("1000", "75", "8%"):
                self.assertIn(number, text)

    def test_complete_native_catalog(self):
        root = Path(seven.__file__).parent
        data = (root / "SevenShell.xml").read_text("utf-8-sig")
        self.assertEqual(data, seven.catalog())
        xml = ET.fromstring(data)
        buffs = {node.attrib["id"]: node for node in xml.findall("CBehaviorBuff")}
        self.assertEqual(len(list(seven.entries())), 66)
        names = set()
        for i, (key, item) in enumerate(seven.entries(), 1):
            with self.subTest(key=key):
                self.assertEqual(key, f"nm_{i:02}")
                self.assertTrue(item["nightmare_only"])
                self.assertTrue((root / "slay_assets/wiki/assets" / item["icon"]).is_file())
                self.assertNotIn(item["name"]["zhCN"], names)
                names.add(item["name"]["zhCN"])
                for locale in ("zhCN", "enUS"):
                    strings = seven.strings(locale)
                    for field in ("Name", "Tooltip"):
                        ref = buffs[f"NM{i}"].find(field).attrib["value"]
                        self.assertTrue(strings[ref].strip())

    def test_fatal_event_uses_defender(self):
        xml = ET.fromstring(seven.catalog())
        marker = xml.find("CEffectApplyBehavior[@id='NMSave']")
        self.assertEqual(marker.find("WhichUnit").attrib["Value"], "Caster")
        self.assertEqual(marker.find("Behavior").attrib["value"], "NMHit")
        self.assertEqual(xml.find("CBehaviorBuff[@id='NMReady']/DamageResponse").attrib["Handled"], "NMSave")

    def test_loan_blocks_native_death_reactions_without_changing_mission_immunity(self):
        xml = ET.fromstring(seven.catalog())
        pause = xml.find("CBehaviorBuff[@id='NMControlPause']")
        disabled = {v.get("value") for v in pause.findall("Modification/BehaviorLinkDisableArray")}
        self.assertTrue({"NMReady", "NMShell", "NMLast", "NM24", "NM7",
                         "AP_SOAHeroicShieldImmunity", "AP_ThorMengskDontDie",
                         "AP_ThorMengskAPDontDie", "APRogueEnhancedControl"} <= disabled)
        self.assertNotIn("InvulnerabilityShield", disabled)
        self.assertNotIn("AP_SOAHeroicShieldWeakness", disabled)
        validator = xml.find("CValidatorUnitCompareBehaviorCount[@id='SpireNotBorrowed']")
        self.assertEqual(validator.find("WhichUnit").get("Value"), "Source")
        self.assertEqual(validator.find("Behavior").get("value"), pause.get("id"))
        for response in ("AP_SoAGuardianShellPlayerResponse", "AP_SupplicantSacrifice"):
            guard = xml.find(f"CPlayerResponseUnitDamage[@id='{response}']/ValidatorArray")
            self.assertEqual(guard.get("value"), validator.get("id"))

    def test_control_transfers_are_handled_before_permanent_bonuses(self):
        root = Path(seven.__file__).parent
        rogue = (root / "APRogue.galaxy").read_text("utf-8-sig")
        loans = rogue.split("string APRG_LeaseLink(int i) {", 1)[1].split("\n}", 1)[0]
        for link in ("AP_PE_TumultorMindControl", "NeuralParasite", "AP_SH_NeuralParasite"):
            self.assertIn(f'"{link}"', loans)
        for link in ("AP_MindControl", "AP_DarkArchonMindControl", "AP_NPSwarm"):
            self.assertNotIn(f'"{link}"', loans)
        owner = rogue.split("bool APRG_EnhancedControl_Func(", 1)[1].split("\n}", 1)[0]
        boon = owner.index("APRG_GrantCapturedUnit(u, oldOwner)")
        for check in ('UnitBehaviorRemove(u,"NMReady"', 'UnitBehaviorRemove(u,"NMHit"',
                      "APRG_MindControlLease(u)", "EventUnitOwnerNew() != UnitGetOwner(u)"):
            self.assertLess(owner.index(check), boon)
        captured = rogue.split("void APRG_GrantCapturedUnit(", 1)[1].split("\n}", 1)[0]
        self.assertLess(captured.index("APRG_HasBlessing(APRG_BOON_ENHANCED_CONTROL)"),
                        captured.index("maximum * 3.0"))
        self.assertEqual(rogue.count("TriggerAddEventUnitChangeOwner(g_aprgEnhancedControlTrigger"), 1)
        shell = (root / "SevenShell.galaxy").read_text("utf-8-sig")
        on_owner = shell.split("bool NMBaseOwnerChanged(", 1)[1].split("\n}", 1)[0]
        self.assertIn("NMRestoreControl(u)", on_owner)
        restore = shell.split("void NMRestoreControl(", 1)[1].split("\n}", 1)[0]
        self.assertIn("!APRG_BorrowedUnit(u)", restore)
        self.assertIn("NMEquip(u)", restore)
        curse = (root / "SpireVoidCurse.galaxy").read_text("utf-8-sig")
        for name in ("SpireVoidOwnerChanged", "SpireVoidConvertUnit"):
            self.assertIn("APRG_BorrowedUnit(", curse.split(name + "(", 1)[1].split("\n}", 1)[0])

    def test_overlapping_control_tracks_original_and_hands_off_permanent_capture(self):
        xml = ET.fromstring(seven.catalog())
        pause = xml.find("CBehaviorBuff[@id='NMControlPause']")
        for field in ("MaxStackCount", "MaxStackCountPerCaster"):
            self.assertEqual(pause.find(field).get("value"), "16")
        rogue = Path(seven.__file__).with_name("APRogue.galaxy").read_text("utf-8-sig")
        owner = rogue.split("bool APRG_EnhancedControl_Func(", 1)[1].split("\n}", 1)[0]
        self.assertIn('UnitBehaviorAdd(u, "NMControlPause", u, MaxI(0,oldOwner) + 1)', owner)
        self.assertLess(owner.index("UnitGetOwner(u) != original && APRG_MindControlLease(u)"),
                        owner.index('UnitBehaviorRemove(u, "NMControlPause"'))
        self.assertIn("if (UnitGetOwner(u) != original) { APRG_GrantCapturedUnit(u, original); }", owner)
        expiry = rogue.split("bool APRG_LeaseExpired_Func(", 1)[1].split("\n}", 1)[0]
        self.assertIn("UnitGetOwner(u) == original || APRG_MindControlLease(u)", expiry)
        self.assertIn("APRG_GrantCapturedUnit(u, original)", expiry)
        self.assertIn("NMRestoreControl(u)", expiry)
        watch = rogue.split("void APRG_RegisterLeaseExpiry() {", 1)[1].split("\n}", 1)[0]
        self.assertLess(watch.index("CatalogEntryIsValid(c_gameCatalogBehavior,link)"),
                        watch.index("TriggerAddEventUnitBehaviorChange(watch,null,link,c_unitBehaviorChangeDestroy)"))
        for part in (owner, expiry, watch):
            self.assertNotIn("TriggerAddEventTimePeriodic", part)
            self.assertNotIn("DataTable", part)
