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
    def test_free_civilians_and_shared_fleet_cards(self):
        heart = AP / 'slay_stukov_heart/native/Base.SC2Data/GameData/AP_SH_UnitData.xml'
        base = ET.fromstring(cache._shared_chassis_catalog(heart.read_bytes(), cache._SH_ACTORS.replace('ActorData', 'UnitData')))
        graft = ET.fromstring(cache._shared_chassis_catalog(
            (DATA / 'GraftMatrixUnitData.xml').read_bytes(), cache._EXPERIMENTS_CATALOG + 'GraftMatrixUnitData.xml'))
        for kind in ('StukovCivilian', 'InfestedCivilian', 'InfestedCivilianBurrowed', 'SICocoonCivilian'):
            food = base.findall(f"CUnit[@id='AP_SH_{kind}']/Food")
            self.assertEqual([v.get('value') for v in food], ['0'])
        for kind in ('Larva', 'Zergling', 'LarvaBurrowed', 'ZerglingBurrowed'):
            unit = graft.find(f"CUnit[@id='SpireExperiment_SEInfestedCivilian{kind}']")
            self.assertEqual(unit.find('Food').get('value'), '0')
        patch = ET.parse(DATA / 'ZSharedChassis.xml')
        engine = patch.find("CUpgrade[@id='AP_BattlecruiserCovertOpsEngines']")
        ships = ['SpireExperiment_SEInfestedBattlecruiser' + kind for kind in
                 ('Archon', 'Broodlord', 'Ultralisk', 'UltraliskLanded')]
        for kind in ['AP_SH_InfestedBattlecruiser', *ships]:
            root = graft if kind in ships else base
            unit = root.find(f"CUnit[@id='{kind}']")
            main, extra = unit.findall('CardLayouts')
            self.assertIsNotNone(main.find(f"LayoutButtons[@SubmenuCardId='{extra.get('CardId')}']"))
            self.assertIsNotNone(extra.find("LayoutButtons[@Face='AP_BattlecruiserCovertOpsEngines']"))
            self.assertIsNotNone(unit.find("AbilArray[@Link='AP_DefensiveMatrix']"))
            self.assertIsNotNone(engine.find(f"EffectArray[@Reference='Unit,{kind},Speed'][@Value='0.47']"))

    def test_direct_death_pull_has_own_timeout(self):
        root = ET.parse(AP / 'SlayCoopMutators.xml')
        buff = root.find("CBehaviorBuff[@id='SlayCoopDeathPullModifySpeed']")
        self.assertEqual(float(buff.find('Duration').get('value')), 0.2)
        self.assertEqual(buff.find('MaxStackCount').get('value'), '1')

    def test_larva_civilian_roster(self):
        unit = ET.parse(DATA / 'GraftMatrixUnitData.xml').find("CUnit[@id='SpireExperiment_SEInfestedCivilianLarva']")
        abilities = ET.parse(DATA / 'GraftMatrixAbilData.xml')
        gates = ET.parse(DATA / 'CivilianGraftProduction.xml')
        seen = set()
        for card, count in zip(('Barr', 'Fact', 'Star', 'Comp'), (5, 8, 5, 7)):
            slots = set()
            for button in unit.findall(f"CardLayouts[@CardId='{card}']/LayoutButtons[@AbilCmd]"):
                cmd, idx = button.get('AbilCmd').split(',')
                self.assertNotIn((cmd, idx), seen)
                seen.add((cmd, idx))
                item = abilities.find(f"CAbilTrain[@id='{cmd}']/InfoArray[@index='{idx}']")
                self.assertEqual(item.find('Button').get('DefaultButtonFace'), button.get('Face'))
                gate = item.find('Button').get('Requirements')
                self.assertIsNotNone(gates.find(f"CRequirement[@id='{gate}']"))
                if gate.startswith('SpireLarva_'):
                    self.assertEqual(gate, 'SpireLarva_' + item.find('Unit').get('value'))
                    slots.add((button.get('Row'), button.get('Column')))
            self.assertEqual(len(slots), count)
        self.assertEqual(len(seen), 93)

    def test_civilian_morphs_never_require_attached_labs(self):
        gates = ET.parse(DATA / 'CivilianGraftProduction.xml')
        paths = [n for n in gates.findall('CRequirementAnd') if n.get('id').endswith('Use')]
        self.assertEqual(len(paths), 93)
        for node in paths:
            operands = [j.get('value') for j in node.findall('OperandArray')]
            self.assertFalse(any('TechLab' in k or k.endswith('Show') for k in operands))
            if 'Battlecruiser' in node.get('id'):
                self.assertEqual(operands, ['SpireExperiment_LarvaUseStarport',
                                           'AP_SH_CountUnitInfestedFusionCoreCompleteOnlyTechTreeCheat'])
            if 'Thor' in node.get('id'):
                self.assertIn('AP_SH_CountUnitSIArmoryCompleteOnlyTechTreeCheat', operands)

    def test_internal_lab_only_waives_the_starport_addon(self):
        patch = ET.parse(DATA / 'ZStukovFieldFixes.xml')
        for ability in ('InfestedStarportTrain', 'ProductLegacyStarportTrain'):
            key = 'AP_SH_V6_Production_AP_SH_' + ability + '_Train4'
            self.assertEqual(patch.find(f"CRequirement[@id='{key}']/NodeArray[@index='Use']").get('Link'),
                             'SpireBattlecruiserProduction')
        for node, expected in (
            ("CRequirementAnd[@id='SpireBattlecruiserProduction']",
             ['SpireBattlecruiserLab', 'AP_SH_CountUnitInfestedFusionCoreCompleteOnlyTechTreeCheat']),
            ("CRequirementOr[@id='SpireBattlecruiserLab']",
             ['AP_SH_V6_OwnStarportTechLab', 'SpireBattlecruiserInternalLab']),
        ):
            self.assertEqual([v.get('value') for v in patch.findall(node + '/OperandArray')], expected)
        self.assertEqual(patch.find("CRequirementCountUpgrade[@id='SpireBattlecruiserInternalLab']/Count")
                         .get('Link'), 'AP_InternalizedTechModuleBattlecruiser')

    def test_drone_discount_preserves_structure_deltas(self):
        root = ET.parse(AP / 'SlayStukov.xml').getroot()
        cache._balance_drone_morphs(root)
        once = ET.tostring(root)
        cache._balance_drone_morphs(root)
        self.assertEqual(once, ET.tostring(root))
        for level in range(1, 12):
            tier = root.find(f"CUpgrade[@id='APRogueStukovCostTier{level}']")
            costs = {e.get('Reference'): int(e.get('Value')) for e in tier.findall('EffectArray')
                     if 'CostResource[Minerals]' in e.get('Reference', '')}
            discount = costs['Unit,AP_Drone,CostResource[Minerals]']
            self.assertEqual((350 - costs['Unit,AP_Hatchery,CostResource[Minerals]']) - (50 - discount), 300)
            for name in cache._DRONE_BUILDINGS:
                self.assertEqual(costs[f'Unit,AP_{name},CostResource[Minerals]'], discount)

    def test_brood_queen_legacy_license_and_protocol(self):
        from types import SimpleNamespace
        import slay_stukov_heart_products as heart
        from slay_stukov_culture import mercenaries
        old, unit = heart.QUEEN_CONTRACT, heart.BROOD_QUEEN
        config = dict(commander_mode=True, commander_id='stukov', game_mode='adventure')
        slot = heart.catalog()['protocol_order'].index(old)
        self.assertEqual(slot, 104)
        self.assertNotIn(old, mercenaries())
        for owned in ({old: 1}, {unit: 1}, {old: 1, unit: 1}):
            self.assertEqual(heart.product_levels(owned, config=config)[slot], 1)
            self.assertEqual(heart.product_levels(owned, disabled=[unit], config=config)[slot], 0)
            self.assertEqual(heart.product_levels(owned, config={})[slot], 0)
        state = {'purchases': {old: 1}, 'rooms': {'expedition': {'awarded': [unit, old, 'X', 'X']}}}
        s = SimpleNamespace(state=lambda ctx: state)
        ctx = SimpleNamespace(slay_config=config)
        self.assertTrue(heart.retire_owned_state(s, ctx))
        self.assertFalse(heart.retire_owned_state(s, ctx))
        self.assertEqual(state['purchases'], {unit: 1})
        self.assertEqual(state['rooms']['expedition']['awarded'], [unit, 'X', 'X'])

    def test_horde_selection_and_stim(self):
        patch = ET.parse(DATA / 'ZStukovFieldFixes.xml')
        for kind in ('TheUndying', 'InfestedMarineStukov', 'StukovCivilian', 'EnthralledMutalisk'):
            unit = patch.find(f"CUnit[@id='AP_SH_{kind}']")
            self.assertEqual(unit.find("FlagArray[@index='ArmySelect']").get('value'), '0')
        for filename in ('UnitData.xml', 'GraftMatrixUnitData.xml'):
            for unit in ET.parse(DATA / filename).findall('CUnit'):
                if unit.find("BehaviorArray[@Link='SpireHordeInfantry']") is not None:
                    self.assertEqual(unit.find("FlagArray[@index='ArmySelect']").get('value'), '0')
        for doc, name in [(patch, 'SpireHordeStim'), (ET.parse(DATA / 'GraftMatrixAbilData.xml'),
                          'SpireExperiment_SEInfestedStimpack')]:
            ability = doc.find(f"CAbilEffectInstant[@id='{name}']")
            self.assertEqual(ability.find("Flags[@index='AutoCastOn']").get('value'), '1')
            self.assertEqual(len(ability.findall('AutoCastValidatorArray')), 2)

    def test_biomass_preserves_hosts_and_original_targets(self):
        source = AP / 'slay_stukov_heart/native/Base.SC2Data/GameData' / Path(cache._BIOMASS_VALIDATORS).name
        data = cache._biomass_catalog(source.read_bytes())
        self.assertEqual(data, cache._biomass_catalog(data))
        before, after = ET.parse(source), ET.fromstring(data)
        for group, marker in cache._BIOMASS_GROUPS.items():
            path = f"CValidatorCombine[@id='{group}']/CombineArray"
            self.assertEqual([v.get('value') for v in after.findall(path)],
                             [v.get('value') for v in before.findall(path)] + [marker])
        for name in ('UnitData', 'GraftMatrixUnitData', 'GraftHeavyUnitData'):
            for unit in ET.parse(DATA / (name + '.xml')).findall('CUnit'):
                kind = unit.get('id', '').removeprefix('SpireExperiment_SEInfested')
                tags = [b.get('Link') for b in unit.findall('BehaviorArray')
                        if b.get('Link') in ('SpireFoodInfantry', 'SpireHordeInfantry')]
                expected = (['SpireHordeInfantry'] if kind.startswith(('Marine', 'Civilian'))
                            else ['SpireFoodInfantry'] if kind.startswith(('Marauder', 'Ghost')) else [])
                self.assertEqual(tags, expected, kind)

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
        text_only = set()
        for filename in ('CombatGraftProduction.xml', 'GraftHeavyProduction.xml', 'LabProduction.xml',
                         'WorkerGraftProduction.xml', 'CivilianGraftProduction.xml', 'GoliathGrafts.xml'):
            for upgrade in ET.parse(DATA / filename).findall('CUpgrade'):
                changes = {}
                for effect in upgrade.findall('EffectArray'):
                    ref = effect.get('Reference', '')
                    if ref.startswith('Button,'):
                        _, face, field = ref.split(',')
                        changes.setdefault(face, set()).add(field)
                        self.assertTrue(effect.get('Value'))
                for face, fields in changes.items():
                    if upgrade.get('id') in ('AP_SH_VariantName_InfestedBattlecruiser_1',
                                             'AP_SH_VariantName_InfestedBattlecruiser_2'):
                        self.assertEqual(face, 'AP_SH_SpawnInfestedBattlecruiser')
                        self.assertEqual(fields, {'Name', 'Tooltip', 'Icon'})
                        upgrades.add(upgrade.get('id'))
                        continue
                    if filename in ('WorkerGraftProduction.xml', 'CivilianGraftProduction.xml'):
                        self.assertEqual(fields, {'Name', 'Tooltip'}, face)
                        text_only.add(upgrade.get('id'))
                        continue
                    self.assertEqual(fields, {'Name', 'Tooltip', 'Icon'}, face)
                    upgrades.add(upgrade.get('id'))
        self.assertEqual(len(upgrades), 56)
        self.assertEqual(len(text_only), 4)

    def test_legacy_graft_models_and_icons(self):
        production = ET.parse(DATA / 'CombatGraftProduction.xml')
        actors = ET.parse(DATA / 'ZSharedChassis.xml')
        models = [m for m in production.findall('CModel') if m.get('id').startswith('SpireLegacy')]
        self.assertEqual(len(models), 20)
        for model in models:
            key = model.get('id')
            path = LAB / model.find('Model').get('value').replace('\\', '/')
            suffixes = ('_00', '_01', '_02') if key.startswith('SpireLegacyCivilian') else ('',)
            for suffix in suffixes:
                with path.with_stem(path.stem + suffix).open('rb') as source:
                    self.assertEqual(source.read(4), b'43DM', key)
            uid = production.find(f"CRequirementCountUpgrade[@id='{key}Count']/Count").get('Link')
            host = 'AP_SH_' + uid.removeprefix('AP_SH_VariantName_').rsplit('_', 1)[0]
            for target in ([host, host + 'AG'] if host == 'AP_SH_InfestedLiberator' else [host]):
                actor = actors.find(f"CActorUnit[@id='{target}']")
                for event in ('ActorCreation', f'Upgrade.{uid}.Add'):
                    terms = event + '; ValidateUnit ' + key
                    messages = [e.get('Send') for e in actor.findall('On') if e.get('Terms') == terms]
                    self.assertIn('ModelSwap ' + key, messages)
                    for command in ('SetWireframe', 'SetGroupIcon', 'SetUnitIcon'):
                        asset, = [m.split()[-1] for m in messages if m.startswith(command + ' ')]
                        texture = LAB / asset.replace('\\', '/')
                        self.assertEqual(texture.read_bytes()[:4], b'DDS ')
                        if command == 'SetUnitIcon':
                            self.assertTrue((LAB / 'icons' / texture.with_suffix('.png').name).is_file())

    def test_graft_subtitles_and_goliath_production(self):
        for locale, suffix in [('zhCN', '嫁接'), ('enUS', ' Graft')]:
            path = LAB / (locale + '.SC2Data') / 'LocalizedData/GameStrings.txt'
            strings = dict(line.split('=', 1) for line in path.read_text('utf-8-sig').splitlines() if '=' in line)
            subtitles = [v for k, v in strings.items() if k.startswith(('UnitSubtitle/SpireExperiment_',
                                                                        'UnitSubtitle/AP_SH_VariantName_'))]
            self.assertEqual(len(subtitles), 74 + 33)
            for value in subtitles:
                self.assertTrue(value.endswith(suffix), value)
            for donor in ('Mutalisk', 'Sentry'):
                unit = 'SpireExperiment_Goliath' + donor
                sample = strings['UnitSubtitle/' + unit].removesuffix(suffix)
                for field in ('Name', 'Tooltip'):
                    self.assertIn(sample, strings[f'Button/{field}/SpireExperiment_TrainGoliath{donor}'])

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

    def test_worker_egg_price(self):
        data = b"""<Catalog>
            <CAbilTrain id="AP_SIMorphtoInfestedSCV"><InfoArray index="Train1" Time="17">
                <Resource index="Minerals" value="50"/></InfoArray></CAbilTrain>
            <CAbilTrain id="AP_SICommandCenterTrain"><InfoArray index="Train1">
                <Button DefaultButtonFace="AP_SISCV"/><Unit value="AP_SICocoonInfestedSCV"/></InfoArray></CAbilTrain>
        </Catalog>"""
        once = cache._stukov_worker_cost(data)
        self.assertEqual(once, cache._stukov_worker_cost(once))
        root = ET.fromstring(once)
        self.assertIsNone(root.find('.//Resource'))
        self.assertEqual(root.find('.//Button').get('Requirements'), 'SpireInfestedWorkerTrain')
        self.assertEqual(root.find('.//InfoArray').get('Time'), '17')
        self.assertEqual(root.find('.//Unit').get('value'), 'AP_SICocoonInfestedSCV')
        for path in [AP / 'SlayStukov.xml', DATA / 'WorkerGraftProduction.xml']:
            face = ET.parse(path).find("CButton[@id='AP_SISCV']")
            for flag in ('ShowResources', 'ShowSupply'):
                self.assertEqual(face.find(f"TooltipFlags[@index='{flag}']").get('value'), '1')

    def test_graft_biomass_cards(self):
        count = 0
        for name in ('UnitData', 'GraftMatrixUnitData', 'GraftHeavyUnitData'):
            for u in ET.parse(DATA / (name + '.xml')).findall('CUnit'):
                kind = u.get('id', '').removeprefix('SpireExperiment_SEInfested')
                if not kind.startswith(('Thor', 'Banshee', 'Battlecruiser', 'Ghost', 'Raven', 'SiegeTank')) or u.find('CardLayouts') is None:
                    continue
                count += 1
                links = {b.get('Link') for b in u.findall('AbilArray')}
                self.assertTrue(any(v.startswith('AP_SH_BiomassStatusTest') for v in links if v), kind)
                main = u.find('CardLayouts')
                entry = main.find("LayoutButtons[@SubmenuCardId='SBIO']")
                slots = [(b.get('Row'), b.get('Column')) for b in main.findall('LayoutButtons')]
                self.assertEqual(slots.count((entry.get('Row'), entry.get('Column'))), 1, kind)
                sub = u.find("CardLayouts[@CardId='SBIO']")
                self.assertIsNotNone(sub.find("LayoutButtons[@Face='AP_SH_ConsumeBiomass']"))
                self.assertIsNotNone(sub.find("LayoutButtons[@Type='CancelSubmenu']"))
                for b in sub.findall('LayoutButtons'):
                    if b.get('AbilCmd'):
                        self.assertIn(b.get('AbilCmd').split(',')[0], links, kind)
        self.assertGreaterEqual(count, 25)

    def test_worker_producer_gates(self):
        root = ET.Element('Catalog')
        worker = ET.SubElement(root, 'CUnit', id='AP_SISCV')
        for i in ('1', '2'):
            ET.SubElement(worker, 'CardLayouts', index=i)
        bases = ('AP_CommandCenter', 'AP_OrbitalCommand', 'AP_PlanetaryFortress')
        zerg = ('AP_Hatchery', 'AP_Lair', 'AP_Hive')
        for uid in bases + zerg:
            card = ET.SubElement(ET.SubElement(root, 'CUnit', id=uid), 'CardLayouts')
            cmd = ET.SubElement(card, 'LayoutButtons', AbilCmd='AP_SICommandCenterTrain,Train1')
            if uid in bases:
                cmd.set('Requirements', 'APRogueStukovHave')
        data = cache._stukov_worker_cards(ET.tostring(root))
        self.assertEqual(data, cache._stukov_worker_cards(data))
        final = ET.fromstring(data)
        self.assertFalse(final.findall('.//LayoutButtons[@Requirements]'))
        self.assertEqual([u.get('id') for u in final if u.find("BehaviorArray[@Link='SpireWorkerZergProducer']") is not None], list(zerg))

    def test_mobile_buildings_keep_scaled_legs_in_legacy_and_new_catalogs(self):
        native = AP / 'slay_stukov_heart/native/Base.SC2Data/GameData'
        models = ET.parse(native / 'AP_SH_ModelData.xml')
        source = (native / 'AP_SH_ActorData.xml').read_bytes()
        legacy = source.replace(b'CrawlerLegs AP_SH_SI', b'CrawlerLegs SI').replace(
            b'::Host AP_SH_SOpAttachLegs', b'::Host SOpAttachLegs')
        fixed = cache._shared_chassis_catalog(source, cache._SH_ACTORS)
        self.assertEqual(fixed, cache._shared_chassis_catalog(legacy, cache._SH_ACTORS))
        actors = ET.fromstring(fixed)
        self.assertIsNotNone(actors.find("CActorSiteOpAttach[@id='AP_SH_SOpAttachLegs']"))
        for family, prefix, doc in (('AP_SH_SI', 'AP_SH', actors), ('SpireExperiment_SE', 'SpireExperiment', ET.parse(DATA / 'GraftMatrixActorData.xml'))):
            for unit in ('Barracks','Factory','Starport','CommandCenter','MissileTurret','CivilianStructure'):
                if family == 'SpireExperiment_SE' and unit == 'CivilianStructure':
                    continue
                key = family + unit
                leg = 'AP_SH_SI' + unit + 'Legs'
                self.assertIsNotNone(models.find(f"CModel[@id='{leg}']/Model"))
                actor = doc.find(f"CActorUnit[@id='{key}']")
                sends = [e.get('Send') for e in actor.findall('On')]
                self.assertEqual(sends.count('Create ' + prefix
                                             + '_StukovBuildingCrawlerLegs ' + leg), 1, key)
                for action in ('AnimPlay Unburrow Unburrow', 'AnimGroupApply Burrow',
                               'AnimHookSet BaseWalk ::Main ::Baseline', 'Signal HostResetUprooted', 'Signal HostResetRooted'):
                    self.assertIn(action, sends, key)

    def test_disease_tooltip_follows_upgrades(self):
        ref = 'SpireExperiment_SEPlagueOfDiseaseDebuff'
        buff = ET.parse(DATA / 'HeroBehaviorData.xml').find(f"CBehaviorBuff[@id='{ref}']")
        self.assertEqual(float(buff.find('Duration').get('value')), 5)
        self.assertEqual({float(e.get('value')) for e in buff.findall('Modification/DamageDealtFraction')}, {-0.2})
        for lang in ('zhCN', 'enUS'):
            text = (LAB / (lang + '.SC2Data/LocalizedData/GameStrings.txt')).read_text('utf-8-sig')
            self.assertIn(f'(0-Behavior,{ref},Modification.DamageDealtFraction[Melee])*100', text)
            self.assertNotIn('*-100', text)

    def test_liberator_actor_bindings(self):
        source = AP / 'slay_stukov_heart/native' / cache._SH_ACTORS.replace('StukovHeart/', '')
        root = ET.fromstring(cache._shared_chassis_catalog(source.read_bytes(), cache._SH_ACTORS))
        for uid in ('AP_SH_InfestedLiberator', 'AP_SH_InfestedLiberatorAG'):
            actor = root.find(f"CActorUnit[@id='{uid}']")
            self.assertEqual([p.get('value') for p in actor.findall('PortraitModel')], ['SpireCoopLiberatorPortrait'])
            for event in ('Ready', 'What', 'Yes', 'Attack', 'Help'):
                self.assertEqual([v.get('value') for v in actor.findall(f"SoundArray[@index='{event}']")], ['SpireCoopLiberator_' + event])
                group = actor.find(f"GroupSoundArray[@index='{event}']")
                self.assertEqual(group.get('value'), 'SpireCoopLiberator_' + event)
            self.assertEqual(actor.get('unitName'), uid)
            self.assertIsNotNone(actor.find('LifeArmorIcon'))
            self.assertIsNotNone(actor.find('Wireframe/Image'))
            events = {(e.get('Terms'), e.get('Send')) for e in actor.findall('On')}
            start = 'AbilMorph.*.Start; MorphFrom ' + uid
            self.assertNotIn((start, 'Destroy'), events)
            self.assertTrue(any(t == start and msg.startswith('AnimPlay Transition ') for t, msg in events))
            self.assertIn(('AbilMorph.*.Cancel; MorphFrom ' + uid, 'AnimClear Transition'), events)
            self.assertIn(('AbilMorph.*.Finish; MorphFrom ' + uid, 'Destroy'), events)
            self.assertTrue(any('ModelSwap SpireLegacyLiberator' in e.get('Send', '') for e in actor.findall('On')))

    def test_coop_liberator_assets(self):
        catalog = ET.parse(AP / 'SlayCombatCorrections.xml')
        portrait = catalog.find("CModel[@id='SpireCoopLiberatorPortrait']")
        paths = [portrait.find(key).get('value') for key in ('Model', 'Image')]
        for event in ('Ready', 'What', 'Yes', 'Attack', 'Help'):
            clips = catalog.findall(f"CSound[@id='SpireCoopLiberator_{event}']/AssetArray")
            self.assertTrue(clips)
            paths.extend(item.get('File') for item in clips)
        self.assertEqual(len(set(paths)), 33)
        for path in paths:
            asset = cache._STUKOV_EXPERIMENTS / Path(path.replace(chr(92), '/'))
            with asset.open('rb') as stream:
                self.assertIn(stream.read(4), (b'OggS', b'DDS ', b'43DM', b'MD34'), path)
