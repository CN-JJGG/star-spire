"""Correctness of the read shortcuts used by paid shop refresh."""
import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

AP = Path(__file__).resolve().parents[1] / 'runtime' / 'Runtime' / 'Archipelago'
sys.path[:0] = [str(AP.parents[1]), str(AP)]
import slay_balance as balance
from slay_battle_supplies import pending
from slay_performance import invalidate, read_scope


class RefreshReadRulesTest(unittest.TestCase):
    def test_support_expiry_uses_mission_and_preserves_non_mission_rewards(self):
        from slay_battle_supplies import expire
        rules, ctx = Mock(), SimpleNamespace()
        rules.node.side_effect = lambda _, mid: {55: {"layer": 4}, 56: {"layer": 5}}.get(mid)
        old = {"55", "55:iou", "55:statue", "oldkey:55:sup", "ammo:55"}
        keep = {"oldkey:56:sup", "ammo:56", "commander:hyperion:1", "mengsk_ev:2",
                "other:55", "oldkey:bad:sup", "ammo:404"}
        rewards = dict.fromkeys(old | keep, "tactical_2821")
        ledger = {"stored_potions": rewards}
        with (patch("slay_battle_supplies.stored", return_value=rewards),
              patch("slay_expedition.records", return_value={"battle_supplies": ledger}),
              patch("slay_gear_rules.expire_active_potions", return_value=False)):
            expire(rules, ctx, 55)
            self.assertEqual(set(rewards), old | keep)
            expire(rules, ctx, 56)
            expire(rules, ctx, 56)
        self.assertEqual(set(rewards), keep)
        self.assertEqual(set(ledger["history"]), old)
        rules._persist_state.assert_called_once_with(ctx)

    def test_parent_family_uses_the_actual_owned_and_offered_set(self):
        rules = Mock(_balance_20261015=False, GOLDEN_GOOSE_MUTATIONS={}, EFFECT_DESCRIPTIONS={},
                     MERCENARY_BASE_UNIT_EQUIVALENTS={'Goliath': {'Spartan Company'}},
                     PROTOSS_MERC_ZZ14='zz', PROTOSS_MERC_RI13='ri', PROTOSS_MERC_HS16='hs')
        rules._specific_parent_is_owned.return_value = False
        with patch('slay_adventure_gear.gear_catalog', return_value={'relic': {}}):
            balance.install(rules)
        ctx = SimpleNamespace()
        owned = {'Spartan Company'}
        with read_scope(ctx), patch.object(balance, 'associated', wraps=balance.associated) as family:
            self.assertTrue(rules._specific_parent_is_owned(ctx, 'Goliath', owned, {}))
            self.assertFalse(rules._specific_parent_is_owned(ctx, 'Roach', set(owned), {}))
            self.assertEqual(family.call_count, 1)
            owned.add('ri')
            self.assertTrue(rules._specific_parent_is_owned(ctx, 'Roach', owned, {}))
            self.assertEqual(family.call_count, 2)
            invalidate(ctx)
            self.assertTrue(rules._specific_parent_is_owned(ctx, 'Goliath', owned, {}))
            self.assertEqual(family.call_count, 3)

    def test_unit_draw_adds_visible_parents_without_granting_them(self):
        from slay_progression_rules import sample_units
        rules = Mock()
        rules._logic_owned_item_counts.return_value = {}
        parents = {'Ravager': ('Roach',), 'Primal Zergling': ('Zergling',)}
        offers = ['Zergling']
        with patch('slay_progression_rules.prerequisites', side_effect=lambda s, n: parents.get(n, ())):
            picked = sample_units(rules, SimpleNamespace(), random.Random(17),
                                  ['Ravager', 'Roach', 'Primal Zergling'], 3, offers)
        self.assertEqual(picked, ['Roach', 'Ravager'])
        self.assertEqual(offers, ['Zergling'])
        rules._logic_owned_item_counts.assert_called_once()

    def test_paid_refresh_rechecks_credit_floor_and_rewards_before_purchase(self):
        from shop import Shop
        rules = Mock()
        ctx = SimpleNamespace(slay_config={'game_mode': 'expedition'})
        shop = Shop(rules, ctx)
        rules.purchase.return_value = (True, '')
        with (patch.object(shop, 'refresh_price', return_value=250),
              patch('slay_mengsk_statecraft.credit_floor', return_value=-100),
              patch('shop.rewards_pending') as rewards):
            for credits, pending_rewards, accepted in [(149, False, False), (150, True, False), (150, False, True)]:
                with self.subTest(credits=credits, pending=pending_rewards):
                    rules.credits.return_value = credits
                    rewards.return_value = pending_rewards
                    rules.purchase.reset_mock()
                    shop.refresh_token = 'current'
                    self.assertEqual(shop.refresh('current')[0], accepted)
                    self.assertFalse(shop.refresh('current')[0])
                    self.assertIsNone(ctx._slay_read_cache)
                    if accepted:
                        rules.purchase.assert_called_once_with(ctx, 'shop::refresh')
                    else:
                        rules.purchase.assert_not_called()

    def test_relic_sync_keeps_route_reads_until_a_settlement_changes_state(self):
        from slay_relic_expansion import sync
        from slay_performance import install
        rules = Mock(_performance_installed=False)
        save = rules._persist_state
        install(rules)
        ctx = SimpleNamespace(slay_config={})
        rules.state.return_value = {'rooms': {'expedition': {}}}
        with (patch('slay_battle_supplies.completed_battles', return_value=[]),
              patch('slay_mengsk_statecraft.sync_progression', return_value=False),
              patch('slay_raynor_bounty.sync_victory', side_effect=[False, True]),
              read_scope(ctx)):
            ctx._slay_read_cache['final_nodes'] = {1: {}}
            sync(rules, ctx)
            self.assertIn('final_nodes', ctx._slay_read_cache)
            save.assert_not_called()
            sync(rules, ctx)
            self.assertTrue(rules.state(ctx)['rooms']['reward_shop_refresh_pending'])
            self.assertNotIn('final_nodes', ctx._slay_read_cache)
            save.assert_called_once_with(ctx)

    def test_nested_settlement_flushes_once_and_failed_reads_are_invalidated(self):
        from slay_performance import install, persist_batch
        rules = Mock(_performance_installed=False)
        save = rules._persist_state
        install(rules)
        ctx = SimpleNamespace()
        with read_scope(ctx):
            with persist_batch(rules, ctx):
                with persist_batch(rules, ctx, invalidate_on_exit=False):
                    rules._persist_state(ctx)
                    ctx._slay_read_cache['final_nodes'] = {1: {}}
                self.assertNotIn('final_nodes', ctx._slay_read_cache)
                save.assert_not_called()
            save.assert_called_once_with(ctx)
            with self.assertRaises(ValueError), persist_batch(rules, ctx, invalidate_on_exit=False):
                ctx._slay_read_cache['final_nodes'] = {2: {}}
                raise ValueError('settlement failed')
            self.assertNotIn('final_nodes', ctx._slay_read_cache)
            save.assert_called_once_with(ctx)

    def test_claimed_battles_and_floor_rewards_keep_identity_and_order(self):
        rules = Mock()
        ctx = SimpleNamespace(slay_config={'commander_mode': True, 'commander_id': 'mengsk',
                                          'game_mode': 'expedition'})
        ledger = {'claimed': [7, 7, '8', 'floor:2'], 'history': {}}
        rules.state.return_value = {'rooms': {'expedition': {'battle_supplies': ledger}}}
        with (patch('slay_initial_relics.sync_battles'),
              patch('slay_battle_supplies.completed_battles', return_value=[7, 8, 9]),
              patch('slay_mengsk_statecraft._completed_floor_count', return_value=6)):
            self.assertEqual(pending(rules, ctx), [8, 9, 'floor:1', 'floor:3'])
            self.assertEqual(ledger['claimed'], [7, 7, '8', 'floor:2'])
