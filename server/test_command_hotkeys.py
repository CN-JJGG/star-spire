"""Native command cards and localized keys for the runtime MPQs."""
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime/Runtime/Archipelago"))
import slay_mapcache as cache


class CommandHotkeysTest(unittest.TestCase):
    def test_localizations(self):
        buttons = ET.parse(cache._HOTKEY_OVERRIDES).findall("CButton")
        for name in ("AscensionThreeSupportButtonData", "CombatGraftProduction",
                     "GraftMatrixButtonData", "HeroButtonData"):
            owner = ET.parse(cache._HOTKEY_OVERRIDES.with_name(name + ".xml"))
            buttons.extend(b for b in owner.findall("CButton")
                           if b.find("Hotkey") is not None and b.find("HotkeyAlias") is not None
                           and b.find("Hotkey").get("value") == "Button/Hotkey/" + b.get("id")
                           and b.find("HotkeyAlias").get("value") == b.get("id"))
        self.assertEqual(len({b.attrib["id"] for b in buttons}), len(buttons))
        bindings = {}
        for locale in ("zhCN", "enUS"):
            path = cache._STUKOV_EXPERIMENTS / f"{locale}.SC2Data/LocalizedData/GameHotkeys.txt"
            rows = [line.split("=", 1) for line in path.read_text("utf-8-sig").splitlines()
                    if line.startswith("Button/Hotkey/")]
            keys = dict(rows)
            self.assertEqual(len(rows), len(keys))
            for button in buttons:
                uid = button.attrib["id"]
                self.assertEqual(button.find("HotkeyAlias").get("value"), uid)
                key = keys[button.find("Hotkey").attrib["value"]]
                self.assertTrue(key.strip(), uid)
                self.assertEqual(bindings.setdefault(uid, key), key)
            self.assertEqual(keys["Button/Hotkey/HarvestQuillgorCorpse"], "F")
            self.assertEqual(keys["Button/Hotkey/CarryBiomass"], "E")
        self.assertEqual(bindings["AP_RG_TrainMarineMengsk"], "A")
        self.assertEqual(bindings["SpireProductionUnload"], "U")
        self.assertEqual(bindings["SpireExperiment_SEInfestHellbat"], "H")

    def test_state_specific_reuse(self):
        # Different show requirements or suppressed commands may share a key.
        expected = {
            "AP_SH_GrowHugergeAdriana": "G", "AP_SH_DOMSnipe": "R",
            "AP_SH_BioGrowthTargeted": "G", "AP_SIBarracks": "B",
            "AP_SH_BuildInfestedAutomatedRefinery": "R",
            "SpireExperiment_SEVirusOnEnemy": "R", "SpireExperiment_SEVirusOnAlly": "E",
        }
        for locale in ("zhCN", "enUS"):
            path = cache._STUKOV_EXPERIMENTS / f"{locale}.SC2Data/LocalizedData/GameHotkeys.txt"
            keys = dict(line.split("=", 1) for line in path.read_text("utf-8-sig").splitlines()
                        if line.startswith("Button/Hotkey/"))
            for uid, key in expected.items():
                self.assertEqual(keys["Button/Hotkey/" + uid], key, (locale, uid))

    def test_campaign_pages_are_independent(self):
        for void in (False, True):
            catalog = ET.fromstring(
                '<Catalog><CUnit id="Leviathan"><CardLayouts index="0">'
                '<LayoutButtons index="5" Face="MissionButton"/></CardLayouts></CUnit></Catalog>')
            cache._campaign_hotkeys(catalog, void)
            first = ET.tostring(catalog)
            cache._campaign_hotkeys(catalog, void)
            self.assertEqual(ET.tostring(catalog), first)
            def face(unit, page, slot):
                button = catalog.find(f"CUnit[@id='{unit}']/CardLayouts[@index='{page}']/"
                                      f"LayoutButtons[@index='{slot}']")
                return button.get("Face") if button is not None else None

            self.assertEqual(face("Leviathan", 0, 5), "MissionButton")
            self.assertEqual(face("Leviathan", 0, 8), "SpireLeviathanSpawn")
            self.assertEqual(face("PrimalTownHall", 0, 0), "SpirePrimalUproot")
            self.assertEqual(face("SuperWarpGate", 0, 14), "SpireGateScout")
            self.assertEqual(face("SuperWarpGate", 0, 15), "SpireGateColossus")
            self.assertEqual(face("SuperWarpGate", 1, 4), "SpireGateProbe" if void else None)
            self.assertEqual(face("SuperWarpGate", 2, 4), "SpireGateColossus" if void else None)
            self.assertEqual(face("SuperWarpGate", 2, 6), "SpireGatePurifier" if void else None)

            self.assertIsNone(face("Starport", 2, 2))
        catalog = ET.Element("Catalog")
        cache._campaign_hotkeys(catalog, False, wol_cards=True)
        wraith = catalog.find("CUnit[@id='Starport']/CardLayouts[@index='2']/LayoutButtons[@index='2']")
        self.assertEqual(wraith.get("Face"), "SpireMercWraith")

    def test_native_owner_preserves_other_fields(self):
        data = (b'<Catalog><CButton id="Other"/><CButton id="AP_RG_TrainMarineMengsk">'
                b'<Hotkey value="A"/><Icon value="art"/><HotkeyAlias value="Marine"/></CButton></Catalog>')
        fixed = cache._button_hotkeys(data)
        self.assertEqual(cache._button_hotkeys(fixed), fixed)
        other, btn = ET.fromstring(fixed)
        self.assertFalse(len(other))
        self.assertEqual(btn.find("Icon").get("value"), "art")
        self.assertEqual(btn.find("Hotkey").get("value"), "Button/Hotkey/AP_RG_TrainMarineMengsk")

    def test_hero_buttons_do_not_inherit_an_empty_key(self):
        heart = ROOT / "runtime/Runtime/Archipelago/slay_stukov_heart/runtime"
        catalog = ET.parse(heart / "Base.SC2Data/GameData/SlayStukovHeartRuntime.xml")
        heroes = [b for b in catalog.findall("CButton") if b.get("id", "").startswith("APRogueSHHero")]
        self.assertGreaterEqual(len(heroes), 11)
        for button in heroes:
            uid = button.attrib["id"]
            if uid == "APRogueSHHeroStukovInfestedTerrans":
                # Supplied by the shared field-fix catalog.
                continue
            self.assertEqual(button.find("Hotkey").get("value"), "Button/Hotkey/" + uid)

    def test_reused_faces(self):
        for command, (old, new) in cache._COMMAND_FACES.items():
            tag = b'<LayoutButtons AbilCmd="' + command + b'" Face="' + old + b'"/>'
            self.assertIn(b'Face="' + new + b'"', cache._command_faces(tag))
            for other in (tag.replace(command, b"Other,Execute"), tag.replace(b'Face="'+old, b'Face="Other')):
                self.assertEqual(cache._command_faces(other), other)

    def test_first_unit_record_has_both_ability_and_button(self):
        base = ROOT.parent / "Mods/ArchipelagoTriggers.SC2Mod"
        members = {k: base / k for k in cache._TALENT_MEMBERS}
        if not all(p.is_file() for p in members.values()):
            self.skipTest("Requires editable campaign mods")
        key = cache._ROGUE_CATALOG
        root = ET.fromstring(cache._talent_cards(members[key].read_bytes(), key, members))
        for name, units in cache._TALENT_CARDS.items():
            original = ET.parse(members[name])
            rest = ET.fromstring(cache._talent_cards(members[name].read_bytes(), name, members))
            for uid in units:
                selector = f"CUnit[@id='{uid}']"
                self.assertIsNone(rest.find(selector))
                unit = root.find(selector)
                for source in original.findall(selector + "/AbilArray"):
                    link = source.attrib["Link"]
                    self.assertEqual(len(unit.findall(f"AbilArray[@Link='{link}']")), 1)
                    self.assertEqual(len(unit.findall(f"CardLayouts/LayoutButtons[@AbilCmd='{link},Execute']")), 1)
        card = root.find("CUnit[@id='AP_Hydralisk']/CardLayouts")
        positions = {b.get("Face"): (b.get("Row"), b.get("Column")) for b in card}
        self.assertNotEqual(positions["SpireHuntAndKill"], positions["APRoguePrimalHydraliskMerge"])
