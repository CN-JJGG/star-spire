"""K5 selection switches portraits when the primal cosmetic is granted."""
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

import test_save_durability
import slay_mapcache as cache


MODS = Path(cache.__file__).resolve().parents[4] / 'Mods'
PLAYER = MODS / 'ArchipelagoPlayer.SC2Mod'
TRIGGERS = MODS / 'ArchipelagoTriggers.SC2Mod'
FACIAL = r'AP_SH\Official\0efe464bd302\smx1_kerriganinfested_facialanims.m3a'


class KerriganPortraitTests(unittest.TestCase):
    def test_only_redirects_the_missing_required_animation(self):
        missing = rb'AP\Assets\StoryModeCharacters\Zerg\SMX1_KerriganInfested_FacialAnims\SMX1_KerriganInfested_FacialAnims.m3a'
        other = b'<Model value="' + missing + b'"/>\r\n'
        original = b'<RequiredAnims value="' + missing + b'"/>\r\n'
        result = cache._kerrigan_portrait_anims(other + 2 * original)
        self.assertEqual(result, other + 2 * original.replace(missing, FACIAL.encode()))
        self.assertEqual(cache._kerrigan_portrait_anims(result), result)

    @unittest.skipUnless((PLAYER / cache._PLAYER_MODELS).is_file() and TRIGGERS.is_dir(),
                         'Requires campaign mod sources')
    def test_selection_actor_and_composite_tracks_in_installed_dependencies(self):
        self.assertIn('kerrigan-portrait-anims-1', cache._source_signature(PLAYER)[1][cache._PLAYER_MODELS])
        actors = ET.parse(PLAYER / cache._PLAYER_ACTORS)
        self.assertIsNotNone(actors.find("*[@id='AP_K5Kerrigan']/Macros[@value='AP_KerriganCosmeticMacro']"))
        switches = actors.findall("CActorEventMacro[@id='AP_KerriganCosmeticMacro']/On")
        selected = {node.get('Send').split()[1] for node in switches
                    if node.get('Terms').startswith('UnitPortrait.*.Customize')}
        self.assertEqual(selected, {'AP_KerriganGhostPortrait', 'AP_KerriganPrimalPortrait'})
        models = ET.fromstring(cache._kerrigan_portrait_anims((PLAYER / cache._PLAYER_MODELS).read_bytes()))
        for name in selected | {'AP_KerriganPrimalPortrait3D'}:
            with self.subTest(name=name):
                self.assertIsNotNone(actors.find(f"CActorPortrait[@id='{name}']"))
                self.assertIsNotNone(actors.find(f"CActorModel[@id='{name}Addition']"))
                addition = models.find(f"CModel[@id='{name}Addition']")
                tracks = [node.get('value') for node in addition.findall('RequiredAnims')]
                self.assertEqual(len(tracks), 2)
                if 'Primal' in name:
                    self.assertIn(FACIAL, tracks)
                for model in (models.find(f"CModel[@id='{name}']"), addition):
                    for node in model:
                        path = node.get('value', '').replace('\\', '/')
                        if path.startswith(('AP/', 'AP_SH/')):
                            self.assertTrue(any((mod / 'Base.SC2Assets' / path).is_file()
                                                for mod in (PLAYER, TRIGGERS)), path)
