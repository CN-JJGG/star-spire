"""Regression checks for SC2 cast previews and shared production data."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

AP = Path(__file__).resolve().parents[1] / 'runtime/Runtime/Archipelago'
sys.path.insert(0, str(AP))
import slay_mapcache as cache

LAB = cache._STUKOV_EXPERIMENTS
DATA = LAB / 'Base.SC2Data/GameData'
HEART = AP / 'slay_stukov_heart'


class CastDataTest(unittest.TestCase):
    def setUp(self):
        self.fixes = ET.parse(DATA / 'ZStukovFieldFixes.xml')
        self.actors = ET.parse(DATA / 'ZCastIndicators.xml')

    def test_target_shapes(self):
        rows = list(self.actors.getroot())
        self.assertEqual(len({(r.tag, r.get('id')) for r in rows}), len(rows))
        for tag in ('CActorRange', 'CActorQuad', 'CActorSplat'):
            abils = [row.attrib['abil'] for row in rows if row.tag == tag]
            self.assertEqual(len(abils), len(set(abils)))
        for abil, shape in (
            ('AP_PS_BonesTossGrenade', 'CActorSplat'),
            ('AP_SH_RavagerCorrosiveBile', 'CActorSplat'),
            ('AP_SH_StukovInfestedTerrans', 'CActorSplat'),
            ('AP_PS_RaynorSnipe', 'CActorQuad'),
            ('AP_SH_NPSwarm', None),
        ):
            with self.subTest(abil=abil):
                tags = {r.tag for r in rows if r.get('abil') == abil}
                self.assertEqual(tags, {'CActorRange', shape} if shape else {'CActorRange'})
        self.assertEqual(self.fixes.find(
            "CEffectEnumArea[@id='SpireInfestedSpawnPreview']/AreaArray").get('Radius'), '5')

    def test_variant_ranges_and_previews(self):
        for uid in ('AP_HealPlusMech', 'AP_GravitonBeamMirage', 'AP_VoidSentryChronoBeamMobile',
                    'AP_MengskMedicDoubleBeamHealPlusMech', 'AP_SnipeMengsk', 'AP_SH_QueenMPEnsnare'):
            self.assertIsNotNone(self.actors.find(f"CActorRange[@abil='{uid}'][@parent='RangeAbil']"))
        for uid, effect in (
            ('AP_ParasiticBomb', 'AP_ParasiticBombSearchEffect'),
            ('AP_PurificationNovaTargeted', 'AP_PurificationNovaTargettedSearch'),
            ('AP_GhostMengskIrradiateBigDamage', 'AP_GhostMengskIrradiateSmallSearch'),
            ('AP_GuardianExplosiveSpores', 'AP_GuardianExplosiveSporesSearchArea'),
        ):
            self.assertEqual(self.actors.find(f"CAbilEffectTarget[@id='{uid}']/CursorEffect").get('value'), effect)
            self.assertIsNotNone(self.actors.find(f"CActorSplat[@abil='{uid}']"))
        rain = ET.parse(DATA / 'GraftMatrixEffectData.xml')
        self.assertEqual(rain.find("*[@id='SpireExperiment_SECorrosiveBileCursorDummy']/AreaArray").get('Radius'),
                         rain.find("*[@id='SpireExperiment_CorrosiveRainRandomPoint']/Radius").get('value'))

    def test_infested_gas_timers(self):
        upgrades = ET.parse(DATA / 'AscensionUpgradeData.xml')
        for prefix in ('AP_SH_', 'SpireExperiment_SE'):
            base = prefix + 'AutoHarvestVespene'
            rich = base + 'Rich'
            swap = self.fixes.find(f"CEffectSet[@id='{rich}Set']")
            self.assertEqual(swap.find('ValidatorArray').get('value'), 'RichVespeneGeyser')
            remove, apply = [e.get('value') for e in swap.findall('EffectArray')]
            self.assertEqual(self.fixes.find(f"CEffectRemoveBehavior[@id='{remove}']/BehaviorLink").get('value'), base)
            self.assertEqual(self.fixes.find(f"CEffectApplyBehavior[@id='{apply}']/Behavior").get('value'), rich)
            self.assertEqual(self.fixes.find(f"CBehaviorBuff[@id='{rich}']").get('parent'), base)
            self.assertEqual(self.fixes.find(f"CEffectModifyUnit[@id='{rich}']/Resources").get('value'), '-8')
            for uid, cost in ((base, '-5'), (rich, '-10')):
                cmd = upgrades.find(f"CUpgrade[@id='SpireExperiment_AscensionVespene']/EffectArray[@Reference='Effect,{uid},Resources']")
                self.assertEqual(cmd.get('Value'), cost)

    def test_overlord_hatch_uses_common_upgrade(self):
        k5 = self.fixes.find("CUpgrade[@id='AP_K5ImprovedOverlords']")
        ops = {e.get('Reference'): e.get('Value') for e in k5.findall('EffectArray')}
        self.assertEqual(ops, {'Abil,AP_SH_MorphtoInfestedUnit,InfoArray[Train2].Time': '24.5',
                               'Unit,AP_SH_SICocoonOverlord,Food': '4'})
        self.assertEqual(self.fixes.find("CButton[@id='AP_SH_Overlord']/TooltipTimeOverrideAbilCmd").get('AbilCmd'),
                         'AP_SH_MorphtoInfestedUnit,Train2')

    def test_catalog_ownership(self):
        # Unit, button, effect and ability may have identical IDs.
        member = 'Base.SC2Data/GameData/SlayRoyalUnitsB.xml'
        abil = 'AP_RG_ReaperMengskKD8Charge'
        root = ET.Element('Catalog')
        ET.SubElement(root, 'CEffectCreateUnit', id=abil)
        for key in cache._FIELD_OWNERS[member]:
            ET.SubElement(root, 'CAbilEffectTarget', id=key)
        once = cache._field_catalog(ET.tostring(root), member)
        self.assertEqual(once, cache._field_catalog(once, member))
        result = ET.fromstring(once)
        self.assertIsNone(result.find('CEffectCreateUnit/CursorEffect'))
        self.assertEqual(result.find(f"CAbilEffectTarget[@id='{abil}']/CursorEffect").get('value'),
                         'AP_RG_ReaperMengskKD8SearchArea')
        standalone = ET.fromstring(cache._field_catalog(
            (DATA / 'ZStukovFieldFixes.xml').read_bytes(), cache._FIELD_FIXES))
        self.assertIsNotNone(standalone.find("CUpgrade[@id='AP_CombatShield']"))

    def test_only_common_overlord_upgrade_remains(self):
        from slay_stukov_hero import specs
        self.assertNotIn('slay_stukov_hero::K5ImprovedOverlords', specs())
        bits = [row['bit'] for row in specs().values() if row['kind'] == 'ability']
        self.assertNotIn(9, bits)
        self.assertEqual(len(bits), len(set(bits)))
        self.assertEqual(specs()['slay_stukov_hero::K5InfestBroodlings']['bit'], 10)
        self.assertIsNone(self.fixes.find("CUpgrade[@id='AP_SH_ImprovedOverlords']"))
        script = (HEART / 'runtime/Base.SC2Data/Scripts/SlayStukovHeartTalents.galaxy').read_text('utf-8')
        self.assertNotIn('"AP_SH_ImprovedOverlords"', script)

    def test_retired_talent_keeps_only_paid_capacity(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import slay_stukov_lab as lab

        purchases = {}
        rules = SimpleNamespace(state=lambda ctx: {'purchases': purchases})
        with patch.object(lab, 'lab', return_value={}), patch.object(lab, 'hero_level', return_value=10):
            self.assertEqual(lab.capacity(rules, None), 10)
            purchases['slay_stukov_hero::K5ImprovedOverlords'] = 1
            self.assertEqual(lab.capacity(rules, None), 12)

    def test_civilian_producers(self):
        for uid in ('AP_Overlord', 'AP_SH_Overlord', 'AP_SupplyDepot', 'AP_SupplyDepotLowered'):
            self.assertIsNotNone(self.fixes.find(
                f"CUnit[@id='{uid}']/BehaviorArray[@Link='SpireExperiment_SEInfestedCivilianLarvaPassiveProduction']"))
        behavior = ET.parse(DATA / 'GraftMatrixBehaviorData.xml').find(
            "CBehaviorBuff[@id='SpireExperiment_SEInfestedCivilianLarvaPassiveProduction']")
        self.assertEqual(behavior.find('Requirements').get('value'), 'SpireExperiment_SEHaveCivilianLarvaSelected')
        self.assertEqual(behavior.find('Period').get('value'), '2.5')

    def test_herc_barracks_still_requires_unlock(self):
        reqs = ET.parse(HEART / 'integration/ProductRequirementData.xml')
        # Published base mods can still carry the old, empty execution condition.
        gate = reqs.find("CRequirement[@id='AP_SH_V6_Production_AP_SH_ProductBarracksTrain_Train1']")
        gate.find("NodeArray[@index='Use']").set('Link', '')
        merged = cache._field_catalog(ET.tostring(reqs.getroot()), 'Base.SC2Data/GameData/ProductRequirementData.xml')
        gate = ET.fromstring(merged).find("CRequirement[@id='AP_SH_V6_Production_AP_SH_ProductBarracksTrain_Train1']")
        self.assertEqual(len(gate.findall('NodeArray')), 2)
        for action in ('Show', 'Use'):
            self.assertEqual(gate.find(f"NodeArray[@index='{action}']").get('Link'),
                             'AP_SH_ProductUnlock_InfestedHERC_Visible')
        harvest = self.fixes.find("CAbilEffectTarget[@id='AP_SH_BiomassHarvestInfestor']")
        self.assertEqual(harvest.find('AutoCastValidatorArray').get('value'), 'SpireInfestorNotHerc')
        self.assertIsNone(harvest.find('ValidatorArray'))

    def test_localized_hotkeys(self):
        for locale in ('zhCN', 'enUS'):
            keys = (LAB / f'{locale}.SC2Data/LocalizedData/GameHotkeys.txt').read_text(encoding='utf-8-sig').splitlines()
            self.assertIn('Button/Hotkey/OdinBarrage=Z', keys)
            self.assertIn('Button/Hotkey/AP_SH_StukovInfestedTerrans=W', keys)
