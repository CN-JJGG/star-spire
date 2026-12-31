"""Checks for the script paths that used to bypass the AP Torrasque morph."""
from pathlib import Path
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "runtime/Runtime/Archipelago"
DATA = ROOT.parent / "Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData"


def script(name):
    return (SOURCE / (name + ".galaxy")).read_text("utf8")


def function(name, link):
    return script(name).split("void " + link + "(", 1)[1].split("\n}", 1)[0]


class Torrasque(unittest.TestCase):
    def test_fatal_loss_reuses_native_effect_only_while_available(self):
        fatal = function("APRogue", "APRG_ResolveFatalLifeLoss")
        for prefix in ("AP_", "AP_Merc"):
            effect = prefix + "TorrasqueCorpse"
            self.assertIn(f'UnitHasBehavior(u, "{prefix}TorrasqueDontDie") && UnitAbilityExists(u, "{effect}")', fatal)
            self.assertIn(f'UnitCreateEffectUnit(u, "{effect}", u);', fatal)
        self.assertIn("else { UnitKill(u); }", fatal)
        for call in ("UnitCreate(", "UnitBehaviorAdd(", "UnitDamage("):
            self.assertNotIn(call, fatal)

    @unittest.skipUnless(DATA.is_dir(), "Requires the AP player component")
    def test_effects_still_match_the_fatal_damage_response(self):
        behaviors = ElementTree.parse(DATA / "BehaviorData.xml")
        effects = ElementTree.parse(DATA / "EffectData.xml")
        for prefix in ("AP_", "AP_Merc"):
            buff = behaviors.find(f".//CBehaviorBuff[@id='{prefix}TorrasqueDontDie']")
            effect = buff.find("DamageResponse[@Fatal='1']").get("Handled")
            order = effects.find(f".//CEffectIssueOrder[@id='{effect}']")
            self.assertEqual(order.find("Abil").get("value"), effect)
            self.assertIn(f'UnitCreateEffectUnit(u, "{effect}", u);',
                          function("APRogue", "APRG_ResolveFatalLifeLoss"))

    def test_lethal_script_damage_cannot_skip_the_strain(self):
        direct = function("APRogue", "APRG_DealDirectDamage")
        self.assertLess(direct.index("c_unitPropShields"), direct.index("APRG_SubtractLife("))
        self.assertIn("APRG_ResolveFatalLifeLoss", function("APRogue", "APRG_SubtractLife"))
        self.assertIn("APRG_DealDirectDamage", function("APRogue", "APRG_DealExplosiveArmorDamage"))
        self.assertIn("APRG_ResolveFatalLifeLoss", function("APRogue", "APRG_TickDecay"))
        self.assertEqual(script("APRogueRelicExpansion").count("APRG_SubtractLife("), 2)
        for name in ("SevenShell", "SpireKerriganSwarm"):
            self.assertIn("APRG_ResolveFatalLifeLoss(u);", script(name))

    def test_void_conversion_and_reinforcements_keep_earned_strain(self):
        conversion = function("SpireVoidCurse", "SpireVoidFinalize")
        for token in ("AP_UltraliskBurrowed", "AP_Ultralisk", "AP_HotSTorrasque",
                      "AP_TorrasqueTimerBehavior", 'SpireVoidEnsureAbility(u, "AP_TorrasqueCorpse")',
                      'UnitBehaviorCount(u, "AP_TorrasqueDontDie") == 0'):
            self.assertIn(token, conversion)
        self.assertNotIn('"AP_TorrasqueChrysalis"', conversion)
        self.assertIn('if (spireVoidTorrasqueRelay == null)', conversion)
        self.assertIn('c_playerAny, "AP_TorrasqueCorpseSet"', conversion)
        corpse = script("SpireVoidCurse").split("bool SpireVoidTorrasqueCorpse(", 1)[1].split("\n}", 1)[0]
        self.assertLess(corpse.index('UnitGetType(u) == "AP_TorrasqueCorpse"'),
                        corpse.index('SpireVoidEnsureAbility(u, "AP_TorrasqueChrysalis")'))
        for name in ("SpireBrood", "SpireHost"):
            for line in script(name).splitlines():
                if 'UnitBehaviorRemove(u,"AP_MercTorrasqueDontDie"' in line:
                    self.assertIn('"AP_HotSTorrasque",c_techCountCompleteOnly)==0', line)
