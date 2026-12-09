"""Check seeded draws, candidate costs and retained technology migration."""
import random
import sys
import unittest
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

AP = Path(__file__).resolve().parents[1] / 'runtime' / 'Runtime' / 'Archipelago'
sys.path.insert(0, str(AP))
import slay_shop_stock as stock


class ShopStockCandidatesTest(unittest.TestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(slay_config={'run_seed': 'shop-test', 'races': ['terran']})
        self.state = {'shop_reroll_nonce': 1, 'rooms': {'expedition': {}}}
        self.units = ['Marine', 'Goliath', 'Firebat', 'Reaper', 'Vulture', 'Ghost']
        self.categories = dict.fromkeys(self.units, 'Terran Units')
        self.categories.update({'Stalker': 'Protoss Units', 'Turret': 'Defensive Structures & Detectors',
                                'Contractor': 'Mercenaries', 'Pay Raise': 'Mercenaries', 'Unused Merc Tech': 'Mercenaries',
                                'Marine Tech': 'Terran Upgrades', 'Tank Tech': 'Terran Upgrades',
                                'Royal Tech': 'Terran Upgrades', 'Capped Tech': 'Terran Upgrades',
                                'Unseen Tech': 'Terran Upgrades', 'Foreign Tech': 'Terran Upgrades',
                                'Deep Prospecting': 'General Upgrades', 'Global Tech': 'General Upgrades',
                                'Support': 'Other'})
        self.parents = dict.fromkeys(['Marine Tech', 'Royal Tech', 'Capped Tech', 'Unseen Tech', 'Pay Raise'], ('Marine',))
        self.parents['Tank Tech'] = self.parents['Unused Merc Tech'] = ('Tank',)
        self.parents['Foreign Tech'] = ('Foreign Unit',)
        self.state['rooms']['expedition']['overmind_foreign_units'] = ['Foreign Unit']
        s = self.rules = Mock()
        s._item_table.return_value = dict.fromkeys(self.categories, object())
        s.shop_candidates.return_value = [n for n in self.categories if n not in ('Pay Raise', 'Royal Tech')] + ['Marine']
        s._logic_owned_item_counts.return_value = {'Marine': 1, 'Foreign Unit': 1}
        s._owned_unlock_names.return_value = {'Marine', 'Foreign Unit'}
        s.shop_category_for_item.side_effect = lambda n, *_: self.categories.get(n, 'Other')
        s._unit_specific_parent_names.side_effect = lambda n, *_: self.parents.get(n, ())
        s._is_unit_specific_upgrade.side_effect = lambda n, *_: n in self.parents
        s._is_explicit_race_global_upgrade.side_effect = lambda n: n == 'Global Tech'
        for fn in (s._is_kerrigan_item, s._is_spear_item, s._is_nova_campaign_item, s._progression_owned):
            fn.return_value = False
        s._item_race_key.side_effect = lambda n: 'protoss' if n == 'Stalker' else 'terran'
        s.MERCENARY_CUSTOM_UPGRADE_ITEMS = ('Pay Raise',)
        s.MERCENARY_BASE_UNIT_EQUIVALENTS = {}
        s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS = s.FIVE_X_GENERIC_UPGRADE_ITEMS = ()
        s.RETIRED_STORE_RESEARCH = ('Retired',)
        s.DEFENSIVE_STRUCTURE_ITEMS, s.DETECTOR_ITEMS = {'Turret'}, set()
        s.TERRAN_CONTRACTS, s.ZERG_CONTRACTS = 'T Contract', 'Z Contract'
        s.NOVA_UNLOCK, s.KERRIGAN_UNLOCK, s.SPEAR_UNLOCK = 'Nova', 'Kerrigan', 'Spear'
        s.state.return_value = self.state
        s.victory_count.return_value = 2
        s.can_buy_shop_item.side_effect = lambda c, n: n not in ('Capped Tech', 'Royal Tech')
        self.specs = {'Royal Tech': {'kind': 'technology', 'max_level': 1}}
        self.slots = 3
        self.order_form = False
        stack = self.enterContext(ExitStack())
        for target, kwargs in (
            ('slay_shop_stock.local_specs', {'return_value': self.specs}),
            ('slay_royal_guard.specs', {'return_value': self.specs}),
            ('slay_royal_guard.purchase_prerequisites', {'return_value': True}),
            ('slay_run_options.disabled_items', {'return_value': ()}),
            ('slay_run_options.shop_race_allowed', {'side_effect': lambda s, c, n: n not in ('Stalker', 'Z Contract')}),
            ('slay_balance.track_available', {'return_value': True}),
            ('slay_commanders.track_allowed', {'return_value': True}),
            ('slay_balance.unit', {'side_effect': lambda s, n: n in ('Marine', 'Foreign Unit')}),
            ('slay_progression_rules.prerequisites', {'side_effect': lambda s, n: ('Turret',) if n == 'Marine Tech' else ('Absent',) if n == 'Unseen Tech' else ()}),
            ('slay_meta_tech.shop_slots', {'side_effect': lambda *_: self.slots}),
            ('slay_relic_expansion.owned', {'side_effect': lambda s, c, n: self.order_form and n == 'order_form'}),
            ('slay_adventure_shop.expansion', {'return_value': 0}),
            ('slay_stukov_hero.stock_offers', {'return_value': []}),
            ('slay_item_quality.grade', {'side_effect': lambda s, n: 5 if n == 'Global Tech' else 1}),
        ):
            stack.enter_context(patch(target, **kwargs))
        s.purchased_count.return_value = 0
        s._is_deprecated_item.return_value = False

    def test_seeded_roll_matches_full_eligible_pools(self):
        s, ctx = self.rules, self.ctx
        prior = {'Marine Tech'}
        eligible = {'Marine Tech', 'Global Tech', 'Royal Tech', 'Pay Raise', 'Deep Prospecting'}
        for nonce in (0, 1, 7):
            with self.subTest(nonce=nonce):
                rng = random.Random(f'shop-test:{stock.VERSION}:2:{nonce}')
                from slay_progression_rules import sample_units
                from slay_run_options import defense_detector_stock
                expected = sample_units(s, ctx, rng, self.units, 5)
                expected += defense_detector_stock(['Turret'], s.DEFENSIVE_STRUCTURE_ITEMS, s.DETECTOR_ITEMS, rng)
                expected += ['Nova', 'T Contract'] + stock.sample(rng, ['Contractor'], 2, prior)
                expected += stock.sample_technology_stock(s, rng, eligible, self.slots, prior)
                s.can_buy_shop_item.reset_mock()
                self.assertEqual(stock.roll(s, ctx, 2, reroll_nonce=nonce, previous_stock=prior), expected)
                checked = Counter(call.args[1] for call in s.can_buy_shop_item.call_args_list)
                self.assertFalse(checked.keys() & {'Stalker', 'Support', 'Tank Tech', 'Foreign Tech', 'Unseen Tech', 'Unused Merc Tech'})
                self.assertEqual(checked['Pay Raise'], 1)
                self.assertFalse(ctx._slay_building_stock)

    def test_full_retained_quota_checks_only_existing_stock(self):
        s = self.rules
        self.slots = 2
        s.shop_candidates.side_effect = AssertionError('unneeded catalog scan')
        current = ['Marine', 'Capped Tech', 'Deep Prospecting', 'Retired', 'Pay Raise', 'Deep Prospecting']
        self.assertEqual(stock.repair_technologies(s, self.ctx, current, keep_existing=True),
                         ['Marine', 'Deep Prospecting', 'Pay Raise'])
        s.shop_candidates.assert_not_called()

    def test_full_quota_with_locks_already_at_front_skips_second_draw(self):
        self.slots = 2
        current = ['Turret', 'Royal Tech', 'Marine Tech']
        self.state['rooms']['expedition']['desktop_shop_hold'] = {
            'generation': 2, 'pending': 'Royal Tech', 'second': 'Marine Tech'}
        self.assertEqual(stock.repair_technologies(self.rules, self.ctx, current, keep_existing=True), current)
        self.rules.shop_candidates.assert_not_called()

    def test_dehaka_full_quota_still_runs_candidate_initialization(self):
        s = self.rules
        self.slots = 2
        self.ctx.slay_config.update(game_mode='expedition', commander_mode=True, commander_id='dehaka')
        current = ['Turret', 'Marine Tech', 'Royal Tech']
        with patch('slay_commanders.recruitment_id', return_value=None):
            self.assertEqual(stock.repair_technologies(s, self.ctx, current, keep_existing=True), current)
        s.shop_candidates.assert_called_once()

    def test_invalid_keep_triggers_top_up_and_respects_cycle_purchases(self):
        s = self.rules
        self.slots = 2
        self.state['shop_cycle_purchases'] = {'Royal Tech': 1, 'Global Tech': 1}
        current = ['Marine', 'Deep Prospecting', 'Capped Tech', 'Retired']
        self.assertEqual(stock.repair_technologies(s, self.ctx, current, keep_existing=True),
                         ['Marine', 'Deep Prospecting', 'Pay Raise'])
        s.shop_candidates.assert_called_once()

    def test_priority_offers_can_displace_full_retained_quota(self):
        s = self.rules
        self.slots = 2
        current = ['Turret', 'Marine Tech', 'Royal Tech']
        hold = self.state['rooms']['expedition']['desktop_shop_hold'] = {'generation': 2, 'pending': 'Global Tech', 'second': 'Pay Raise'}
        self.assertEqual(stock.repair_technologies(s, self.ctx, current, keep_existing=True),
                         ['Turret', 'Global Tech', 'Pay Raise'])
        self.order_form = True
        self.assertEqual(stock.repair_technologies(s, self.ctx, current, keep_existing=True),
                         ['Turret', 'Deep Prospecting', 'Global Tech'])
        self.order_form = False
        hold['generation'] = 0
        self.assertEqual(stock.repair_technologies(s, self.ctx, current, keep_existing=True), current)


if __name__ == '__main__':
    unittest.main()
