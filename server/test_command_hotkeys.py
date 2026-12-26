"""Native command cards and localized keys for the runtime MPQs."""
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime/Runtime/Archipelago"))
import slay_mapcache as cache


class CommandHotkeysTest(unittest.TestCase):
    def test_larva_advanced_morphs(self):
        base = cache._STUKOV_EXPERIMENTS
        xml = ET.parse(base / 'Base.SC2Data/GameData/LarvaAdvancedMorphs.xml')
        train = xml.find("CAbilTrain[@id='AP_LarvaTrain']")
        self.assertIsNone(xml.find("CUnit[@id='AP_Larva']"))
        page = ET.parse(cache._LARVA_ADVANCED_CARDS).find("CUnit[@id='AP_Larva']/CardLayouts[@CardId='advm']")
        self.assertEqual(page.get('index'), '1')
        forms = {
            'AP_Lurker': 'HotSLurker', 'AP_Impaler': 'HotSImpaler',
            'AP_BroodLord': 'HotSMutaliskBroodlord', 'AP_Viper': 'HotSMutaliskViper',
            'AP_GuardianSCBW': 'GuardianAspect', 'AP_DevourerSCBW': 'DevourerAspect',
        }
        # Existing advanced page, including Cancel and Quake Beast.
        cells = {(0,0), (1,0), (2,0), (2,1), (2,4), (0,1)}
        keys = {loc:set('YESQW') for loc in ('zhCN','enUS')}
        strings = {}
        for loc in keys:
            folder = base / (loc + '.SC2Data') / 'LocalizedData'
            strings[loc] = dict(line.split('=',1) for filename in ('GameStrings.txt','GameHotkeys.txt')
                                for line in (folder/filename).read_text('utf-8-sig').splitlines() if '=' in line)
        for n, button in enumerate(page.findall('LayoutButtons'), 6):
            cell = (int(button.get('Row')), int(button.get('Column')))
            self.assertNotIn(cell, cells)
            cells.add(cell)
            self.assertEqual(int(button.get('index')), n)
            command = f'Train{n+13}'
            self.assertEqual(button.get('AbilCmd'), 'AP_LarvaTrain,' + command)
            info = train.find(f"InfoArray[@index='{command}']")
            self.assertEqual(info.get('Time'), '48')
            unit, = info.findall('Unit')
            tech = forms.pop(unit.get('value'))
            face = button.get('Face')
            self.assertEqual(info.find('Button').get('DefaultButtonFace'),face)
            req = info.find('Button').get('Requirements')
            show = xml.find(f"CRequirementAnd[@id='{req}Show']")
            self.assertEqual(show.find("OperandArray[@index='1']").get('value'),
                             f'AP_CountUpgrade{tech}CompleteOnly')
            ground = tech in ('HotSLurker','HotSImpaler')
            self.assertEqual(show.find("OperandArray[@index='0']").get('value'),
                             'SpireHatchHydraliskAllowed' if ground else 'SpireHatchFlyerAllowed')
            # Only the unbuilt structure should appear under Tech Requirements.
            gate = xml.find(f"CRequirement[@id='{req}']")
            self.assertEqual(gate.find("NodeArray[@index='Show']").get('Link'), req+'Show')
            building = ('AP_CountUnitLurkerDenCompleteOnlyTechTreeCheat' if ground else
                        'AP_CountUnitGreaterSpireCompleteOnly291495724TechTreeCheat')
            self.assertEqual(gate.find("NodeArray[@index='Use']").get('Link'), building)
            entry = xml.find(f"CButton[@id='{face}']")
            self.assertEqual(entry.find('HotkeyAlias').get('value'),face)
            for loc, used in keys.items():
                upgrade = strings[loc]['Upgrade/Name/AP_' + tech]
                self.assertTrue(upgrade.strip())
                self.assertNotIn('Upgrade/Name/', upgrade)
                self.assertNotIn('HotS', upgrade)
                for field in ('Name','Tooltip','Hotkey'):
                    self.assertTrue(strings[loc][entry.find(field).get('value')].strip())
                key = strings[loc][entry.find('Hotkey').get('value')]
                self.assertNotIn(key,used)
                used.add(key)
        self.assertFalse(forms)

    def test_larva_buttons_reach_player_unit_card(self):
        player = ROOT.parent / 'Mods/ArchipelagoPlayer.SC2Mod' / cache._PLAYER_UNITS
        if not player.is_file():
            self.skipTest('Editable SC2 player mod not installed')
        source = player.read_bytes()
        merged = cache._stukov_worker_cards(source)
        self.assertEqual(cache._stukov_worker_cards(merged), merged)
        path = "CUnit[@id='AP_Larva']/CardLayouts[@CardId='advm']"
        original = ET.fromstring(source).find(path)
        page, = ET.fromstring(merged).findall(path)
        self.assertEqual([btn.attrib for btn in page[:6]], [btn.attrib for btn in original])
        self.assertEqual([btn.get('AbilCmd') for btn in page[6:]],
                         [f'AP_LarvaTrain,Train{i}' for i in range(19, 25)])
        self.assertEqual(len({(btn.get('Row'), btn.get('Column')) for btn in page}), 12)
        self.assertEqual([int(btn.get('index')) for btn in page], list(range(12)))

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
