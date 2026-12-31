"""Check flight eligibility against actual campaign objects and scripted targets."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT.parent / "Maps/ArchipelagoCampaign"
ROGUE = (ROOT / "runtime/Runtime/Archipelago/APRogue.galaxy").read_text("utf-8-sig")
SECTION = ROGUE.split("bool APRG_JetpacksEligible(", 1)[1].split("void APRG_EnableStealthTunnelType", 1)[0]
TYPES = set(re.findall(r'kind == "(\w+)"', SECTION.split("\n}", 1)[0]))


class JetpackMissionTests(unittest.TestCase):
    def test_only_combat_variants_can_fly_or_join_attack_waves(self):
        self.assertNotIn('StringContains(kind', SECTION.split("\n}", 1)[0])
        self.assertTrue({'Marine', 'Zealot', 'Zergling', 'AP_Marine', 'AP_Zergling', 'AP_ZealotAiur',
                         'AP_ZealotShakuras', 'AP_ZealotPurifier', 'AP_MercZergling'} <= TYPES)
        self.assertTrue(TYPES.isdisjoint({
            'StoneZealot', 'MutatorStoneZealot', 'PrisonZealot', 'ShadowOfTheVoidZealot',
            'MarineWarfield', 'TaurenSpaceMarine', 'MurlocMarine', 'ZerglingBurrowed',
            'AP_ZerglingRespawnControllerUnit', 'AP_ZealotPurifierReviveCorpse',
            'ChangelingMarine', 'ChangelingZergling', 'ChangelingZealot',
        }))
        convert = SECTION.split("void APRG_ConvertJetpacksUnit(", 1)[1].split("\n}", 1)[0]
        for guard in ('if (!APRG_JetpacksEligible(kind)) { return; }',
                      'if (UnitGroupHasUnit(g_aprgJetpackActors, source)) { return; }'):
            for action in ('CatalogFieldValueSet(', 'UnitBehaviorAdd(', 'UnitGroupAdd(g_aprgJetpacksProcessed'):
                self.assertLess(convert.index(guard), convert.index(action))

    @unittest.skipUnless(MAPS.is_dir(), 'requires the unpacked campaign maps')
    def test_campaign_script_actors_stay_on_the_ground(self):
        actors = {name: set(re.findall(r'APRG_KeepJetpackActor\((\d+)\)', body))
                  for name, body in re.findall(r'StringFind\(path, "(ap_\w+)", c_stringNoCase\) > 0\) \{([^}]+)\}', SECTION)}
        protected_lines = re.compile(
            r'TriggerAddEventUnit(?:Died|Damaged|Owner|Region)|UnitIsAlive|UnitIsDead|UnitGetLife|'
            r'Reticle|Objective|_associate|_collectLocation|PingMinimap', re.I)
        seen = set()
        for path in sorted(MAPS.glob('*/*.SC2Map')):
            if not path.is_dir():
                continue
            objects = (path / 'Objects').read_text('utf-8-sig')
            placed = dict(re.findall(r'<ObjectUnit Id="(\d+)"[^>]*UnitType="(\w+)"', objects))
            script = (path / 'MapScript.galaxy').read_text('utf-8-sig')
            if 'StoneZealot' in placed.values():
                seen.add(path.stem)
            for line in script.splitlines():
                if 'UnitFromId(' not in line or not protected_lines.search(line):
                    continue
                for uid in re.findall(r'UnitFromId\((\d+)\)', line):
                    if placed.get(uid) in TYPES:
                        self.assertIn(uid, actors.get(path.stem, set()), f'{path.stem}: {placed[uid]} #{uid}')
        self.assertTrue({'ap_smash_and_grab', 'ap_hand_of_darkness'} <= seen)
