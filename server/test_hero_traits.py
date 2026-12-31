"""Exercise both facility routes with disposable pre-cap allocations."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_save_durability  # portable runtime
import facility
import slay_commanders as heroes


class HeroTraitTests(unittest.TestCase):
    def test_limits_and_refunds(self):
        for hero, field in (("kerrigan", "traits"), ("stukov", "stukov_traits")):
            ctx = SimpleNamespace(mission_id_to_location_ids={}, slay_config=dict(
                commander_mode=True, game_mode="expedition", commander_id=hero))
            store = {field: {key: 100 for key, _, _ in heroes.TRAITS}}
            panel = facility.Facility(None, ctx)
            with self.subTest(hero=hero), patch.object(heroes, "records", return_value={}), \
                    patch.object(heroes, "data", return_value=store), \
                    patch.object(facility, "data", return_value=store), \
                    patch.object(facility, "transaction", side_effect=lambda s, c, fn: fn()), \
                    patch("slay_overmind.level_cap", return_value=150), \
                    patch("slay_hero_level_caps.owned_levels", return_value=149) as owned:
                build = lambda: heroes.kerrigan_build(None, ctx, hero)
                caps = [20 if hero=="kerrigan" else 10, 10, 4, 8, 10, 5]
                self.assertEqual(build(), (150, caps, 150-sum(caps)))
                for key, _, _ in heroes.TRAITS:
                    self.assertFalse(panel.allocate(key, 1))
                    self.assertTrue(panel.allocate(key, -1))
                    self.assertEqual(build()[2], 151-sum(caps))
                    self.assertTrue(panel.allocate(key, 1))
                    self.assertFalse(panel.allocate(key, 1))
                owned.return_value = 11
                self.assertEqual(build(), (12, [12, 0, 0, 0, 0, 0] if hero=="kerrigan" else [10, 2, 0, 0, 0, 0], 0))
                self.assertTrue(panel.allocate("reset", 0))
                self.assertEqual(build(), (12, [0] * 6, 12))

    def test_sequence_trait_caps(self):
        ctx=SimpleNamespace(mission_id_to_location_ids={},slay_config=dict(
            game_mode="expedition",commander_mode=True,commander_id="kerrigan"))
        state={"rooms":{"expedition":{"gear":{"relics":["overmind_sequence"]}}}}
        rules=SimpleNamespace(state=lambda c:state)
        store=heroes.data(rules,ctx)
        store["traits"]={k:100 for k in heroes.TRAIT_CAPS}
        with patch("slay_hero_level_caps.owned_levels",return_value=199):
            self.assertEqual(heroes.kerrigan_build(rules,ctx),(200,[40,20,8,16,20,10],86))
            self.assertEqual(heroes.kerrigan_packet(rules,ctx),"?SlayKerriganBuild 200 40 20 8 16 20 10 2")
            self.assertEqual(heroes.trait_caps(rules,ctx,"stukov"),heroes.TRAIT_CAPS)
            state["rooms"]["disabled_items"]=["relic::overmind_sequence"]
            self.assertEqual(heroes.kerrigan_build(rules,ctx),(100,[20,10,4,8,10,5],43))
            self.assertEqual(heroes.kerrigan_packet(rules,ctx),"?SlayKerriganBuild 100 20 10 4 8 10 5")
