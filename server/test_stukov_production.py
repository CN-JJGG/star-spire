"""Stukov production data must survive compilation into the playable mods."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

AP = Path(__file__).resolve().parents[1] / 'runtime' / 'Runtime' / 'Archipelago'
sys.path.insert(0, str(AP))
import slay_mapcache as cache

LAB = cache._STUKOV_EXPERIMENTS
DATA = LAB / 'Base.SC2Data/GameData'


class ProductionTest(unittest.TestCase):
    def test_wild_compound_completion_alert(self):
        lab = ET.parse(DATA / 'LabProduction.xml')
        build = lab.find("CAbilBuild[@id='AP_SH_InfestedBuildSCV']/InfoArray[@Unit='SpireExperiment_SEWildCompound']")
        face = build.find('Button').get('DefaultButtonFace')
        button = lab.find(f"CButton[@id='{face}']")
        icon = button.find('AlertIcon').get('value')
        self.assertEqual(icon, button.find('Icon').get('value'))
        self.assertEqual((LAB / icon.replace(chr(92), '/')).read_bytes()[:4], b'DDS ')
        for field in ('Name', 'Tooltip'):
            self.assertEqual(button.find('Alert' + field).get('value'), button.find(field).get('value'))

    def test_native_command_owns_cost_time_and_requirements(self):
        lab = ET.parse(DATA / 'LabProduction.xml')
        mech = ET.parse(DATA / 'InfectionProduction.xml')
        for kind in ('Barracks', 'Factory', 'Starport'):
            for prefix in ('AP_SH_SI', 'AP_SI'):
                producer = lab.find(f"CUnit[@id='{prefix}{kind}']")
                self.assertIsNotNone(producer)
                seen = set()
                for button in producer.iter('LayoutButtons'):
                    gate = button.get('Requirements', '')
                    self.assertFalse(gate.startswith(('SpireExperiment_Standard', 'SpireExperiment_Ready',
                                                      'SpireExperiment_Show')), button.attrib)
                    command = button.get('AbilCmd', '')
                    if ',Train' not in command:
                        continue
                    self.assertNotIn('Requirements', button.attrib)
                    self.assertNotIn(command, seen)
                    seen.add(command)
                    if command.startswith('SpireExperiment_InfestedMechTrain,'):
                        ability, slot = command.split(',')
                        info = mech.find(f"CAbilTrain[@id='{ability}']/InfoArray[@index='{slot}']")
                        face = info.find('Button').get('DefaultButtonFace')
                        self.assertEqual(button.get('Face'), face)
                        self.assertGreater(int(info.get('Time')), 0)
                        self.assertIsNone(mech.find(f"CButton[@id='{face}']/TooltipTimeOverrideAbilCmd"))
                        req = info.find('Button').get('Requirements')
                        self.assertTrue(mech.find(f"CRequirement[@id='{req}']/NodeArray[@index='Use']").get('Link'))
                if kind == 'Factory':
                    self.assertTrue({'SpireExperiment_InfestedMechTrain,Train1',
                                     'SpireExperiment_InfestedMechTrain,Train2'} <= seen)

    def test_grafts_update_the_native_face_without_replacing_the_command(self):
        upgrades = set()
        for filename in ('CombatGraftProduction.xml', 'GraftHeavyProduction.xml', 'LabProduction.xml'):
            for upgrade in ET.parse(DATA / filename).findall('CUpgrade'):
                changes = {}
                for effect in upgrade.findall('EffectArray'):
                    ref = effect.get('Reference', '')
                    if ref.startswith('Button,'):
                        _, face, field = ref.split(',')
                        changes.setdefault(face, set()).add(field)
                        self.assertTrue(effect.get('Value'))
                for face, fields in changes.items():
                    self.assertEqual(fields, {'Name', 'Tooltip', 'Icon'}, face)
                    upgrades.add(upgrade.get('id'))
        self.assertEqual(len(upgrades), 32)

    def test_private_unlocks_stay_out_of_tech_requirements(self):
        # Show determines which product the player owns. Use is printed in
        # the command tooltip, so it may only list in-mission prerequisites.
        mech = ET.parse(DATA / 'InfectionProduction.xml')
        for product, requirement in (
            ('Tank', 'AP_SH_V6_OwnFactoryTechLab'),
            ('Thor', 'AP_SH_V6_Production_AP_SH_ProductFactoryTrain_Train2_Use'),
        ):
            code = 'SpireExperiment_Factory' + product
            node = mech.find(f"CRequirement[@id='{code}']")
            self.assertEqual(node.find("NodeArray[@index='Show']").get('Link'), code + 'Visible')
            self.assertEqual(node.find("NodeArray[@index='Use']").get('Link'), requirement)
        grafts = ET.parse(DATA / 'CombatGraftProduction.xml')
        commands = [r for r in grafts.findall('CRequirement') if r.get('id').endswith('Command')]
        self.assertEqual(len(commands), 17)
        for command in commands:
            self.assertTrue(command.find("NodeArray[@index='Show']").get('Link').endswith('Count'))
            self.assertRegex(command.find("NodeArray[@index='Use']").get('Link'),
                             '^AP_SH_V6_Own(Barracks|Factory|Starport)TechLab$')

    def test_icons_resolve_before_derived_faces(self):
        prefix = cache._EXPERIMENTS_CATALOG
        files = cache._experiment_catalog_order(prefix + f.name for f in DATA.glob('*.xml'))
        faces = {}
        for member in files:
            for face in ET.parse(DATA / Path(member).name).findall('CButton'):
                key = face.get('id')
                if not key.startswith('SpireExperiment_'):
                    continue
                parent = face.get('parent', '')
                if parent.startswith('SpireExperiment_'):
                    self.assertIn(parent, faces, key)
                self.assertNotIn(key, faces)
                faces[key] = face.find('Icon') is not None or faces.get(parent, False)
        self.assertTrue(faces['SpireExperiment_TrainCivilianBrood'])
        for face in ET.parse(DATA / 'CombatGraftProduction.xml').findall('CButton'):
            self.assertTrue(faces[face.get('id')], face.get('id'))
            for flag in ('ShowResources', 'ShowSupply', 'ShowTime'):
                self.assertEqual(face.find(f"TooltipFlags[@index='{flag}']").get('value'), '1')

    def test_localized_counters_and_native_pricing(self):
        for locale in ('zhCN', 'enUS'):
            path = LAB / f'{locale}.SC2Data/LocalizedData/GameStrings.txt'
            strings = dict(line.split('=', 1) for line in path.read_text('utf-8-sig').splitlines() if '=' in line)
            self.assertEqual(strings['RequirementNode/Tooltip/AP_SH_V7_OwnProducerTechLab'],
                             '附属科技实验室' if locale == 'zhCN' else 'Attached Tech Lab')
            for button in ET.parse(DATA / 'GraftMatrixButtonData.xml').findall('CButton'):
                if button.find('ChargeText') is None:
                    continue
                value = strings[button.find('ChargeText').get('value')]
                self.assertNotIn('lib96A6C5F8', value)
                if 'Matriarch' in button.get('id'):
                    self.assertIn('$BehaviorStackCount:' + button.get('id') + '$', value)
            for key, value in strings.items():
                if key.startswith('Unit/Name/SpireExperiment_'):
                    self.assertNotRegex(value, r'(嫁接）| Graft\))$')
                if key.startswith(('Slay/ProductionDescription/', 'Button/Tooltip/')):
                    self.assertNotIn('AP_SH_SICocoonMarine,CostResource', value)
                    self.assertNotIn('AP_SH_SICocoonGoliath,CostResource', value)

    def test_stock_and_passive_in_owning_catalogs(self):
        for member, gate in cache._MARINE_GATES.items():
            fixture = f'<Catalog><CRequirement id="{gate}"><NodeArray index="Show" Link="Old"/></CRequirement></Catalog>'
            req = ET.fromstring(cache._stukov_marine_gate(fixture.encode(), member))[0]
            self.assertEqual([(n.get('index'), n.get('Link')) for n in req],
                             [(idx, 'SpireExperiment_PlagueStrainAvailable') for idx in ('Show', 'Use')])
        for ability in ('AP_SH_InfestedBarracksTrain', 'AP_SIBarracksTrain'):
            fixture = f'<Catalog><CAbilTrain id="{ability}"><InfoArray index="Train1"><Charge><CountStart value="1"/></Charge></InfoArray></CAbilTrain></Catalog>'
            charge = ET.fromstring(cache._stukov_marine_stock(fixture.encode(), ability)).find('.//Charge')
            self.assertEqual([charge.find(f).get('value') for f in ('CountStart', 'CountMax', 'TimeUse')], ['3', '10', '5'])

