"""Exercise the installed shop and reward rules against disposable journey saves."""
import json
import os
from unittest.mock import patch

from test_victory_reward_optional import JourneyCase
import slay_checkpoint_cards as cards
import slay_commanders as commanders
import slay_events as events
import slay_expedition as expedition
import slay_features as features
import slay_initial_relics as relics
import slay_unit_removal as removal
from slay_performance import invalidate, read_scope


SHIELD = 'Combat Shield (Marine)'
OTHER = 'Juggernaut Plating (Marauder)'
UNSEEN = 'Shaped Hull (Goliath)'


class RemovalTechnologyTest(JourneyCase):
    def journey(self, commander='raynor'):
        from worlds.sc2.slay_launcher import RUN_DIR_ENV
        s, c, _ = self.open_journey([1], [])
        self.enterContext(patch.dict(os.environ, {RUN_DIR_ENV: str(self.run)}))
        c.slay_config.update(commander_mode=True, commander_id=commander, enable_relics=True,
                             races=['zerg' if commander == 'dehaka' else 'terran'], run_seed=42)
        commanders.initialize(s, c)
        # These tests start without a second chassis for Marine research.
        s.state(c)['purchases'].pop('War Pigs', None)
        invalidate(c)
        s.state(c)['rooms']['credit_bonus'] = 3000
        self.enterContext(read_scope(c))
        return s, c

    async def test_paid_removal_blocks_only_new_orphaned_offers_until_reacquired(self):
        s, c = self.journey()
        features.award(s, c, ['Progressive Stimpack (Marine)'])
        self.assertIn(SHIELD, cards.pool(s, c))
        self.assertIn(SHIELD, expedition.reward_pool(s, c))
        self.assertIn(SHIELD, relics.technologies(s, c))
        self.assertTrue(removal.remove(s, c, 'Marine')[0])
        self.assertEqual(s.credits(c), 2500)
        self.assertEqual(s._logic_owned_item_counts(c)['Progressive Stimpack (Marine)'], 1)
        self.assertNotIn(SHIELD, s.shop_candidates(c))
        self.assertNotIn(SHIELD, s.shop_stock(c))
        self.assertFalse(s.can_buy_shop_item(c, SHIELD))
        self.assertFalse(s.shop_render_states(c, [SHIELD])[SHIELD][1])
        self.assertFalse(s.purchase(c, SHIELD)[0])
        self.assertEqual(s.credits(c), 2500)
        self.assertNotIn(SHIELD, cards.pool(s, c))
        self.assertNotIn(SHIELD, expedition.reward_pool(s, c))
        self.assertNotIn(SHIELD, s._duplicate_pool(c, set(), SHIELD))
        self.assertNotEqual(expedition.checkpoint_item_reward(s, c, SHIELD, '1:123'), SHIELD)
        pool = relics.technologies(s, c)
        self.assertNotIn(SHIELD, pool)
        self.assertIn(UNSEEN, pool)  # These relics intentionally offer never-owned research.
        self.assertIn(OTHER, pool)
        self.assertIn(SHIELD, features.missing_parts(s, c, 'marine'))
        self.assertIn('Marine', commanders.recruitment(s, c)[1])
        features.award(s, c, ['Marine'])
        self.assertIn(SHIELD, cards.pool(s, c))
        self.assertIn(SHIELD, relics.technologies(s, c))
        self.assertTrue(s.can_buy_shop_item(c, SHIELD))

    async def test_duplicate_variant_and_shared_parent(self):
        s, c = self.journey()
        features.award(s, c, ['Marine'])
        self.assertTrue(events.discard_item(s, c, 'unit', 'Marine'))
        self.assertFalse(removal.orphaned_technology(s, c, SHIELD))
        self.assertTrue(events.discard_item(s, c, 'unit', 'Marine'))
        self.assertTrue(removal.orphaned_technology(s, c, SHIELD))
        self.assertEqual(removal.price(s, c), 500)
        features.award(s, c, ['War Pigs'])
        self.assertIn(SHIELD, cards.pool(s, c))
        removal.consume_unlock(s, c, 'War Pigs')
        self.assertNotIn(SHIELD, cards.pool(s, c))
        s.state(c)['purchases'].update(Thor=1, Ultralisk=1)
        invalidate(c)
        removal.consume_unlock(s, c, 'Thor')
        shared = 'Legendary Research: Heavy Armor'
        self.assertFalse(removal.orphaned_technology(s, c, shared))
        removal.consume_unlock(s, c, 'Ultralisk')
        self.assertTrue(removal.orphaned_technology(s, c, shared))
        self.assertFalse(removal.orphaned_technology(s, c, 'Deep Prospecting'))

    async def test_checkpoint_and_queued_relic_after_reload(self):
        s, c = self.journey()
        data = cards.ledger(s, c)
        data['missions']['21'] = dict(loc=21, mid=1, cards=[SHIELD], token=4)
        data['missions']['22'] = dict(loc=22, mid=1, cards=[SHIELD], token=5, picked=SHIELD)
        expedition.records(s, c)['initial_relics'] = {
            'pending': [dict(relic='whistle_candy', options=[[SHIELD], [OTHER]])]}
        removal.consume_unlock(s, c, 'Marine')
        self.assertTrue(s._persist_state(c))
        c.slay_state = json.loads((self.run / 'slay_state.json').read_text('utf-8'))
        invalidate(c)
        options = relics.pending(s, c)[0]['options']
        self.assertIn([OTHER], options)
        self.assertNotIn([SHIELD], options)
        self.assertFalse(relics.choose_pending(s, c, 0, (SHIELD,)))
        row = cards.active(s, c)
        self.assertNotIn(SHIELD, row['cards'])
        self.assertEqual(cards.ledger(s, c)['spent'], 0)
        self.assertEqual(cards.rows(s, c)['22']['picked'], SHIELD)
        self.assertFalse(cards.resolve(s, c, {'loc': 21, 'token': 4}, 1))

    async def test_stale_locks_after_reload_preserve_valid_stock_and_purchases(self):
        s, c = self.journey()
        s.shop_stock(c)
        st = s.state(c)
        st['shop_stock'] = ['Goliath', SHIELD, OTHER]
        st['shop_cycle_purchases'] = {'Goliath': 1}
        expedition.records(s, c)['desktop_shop_hold'] = dict(pending=SHIELD, second=OTHER)
        removal.consume_unlock(s, c, 'Marine')
        self.assertTrue(s._persist_state(c))
        c.slay_state = json.loads((self.run / 'slay_state.json').read_text('utf-8'))
        invalidate(c)
        self.assertNotIn(SHIELD, s.shop_stock(c))
        self.assertNotIn(SHIELD, s.state(c)['shop_stock'])
        self.assertIn(OTHER, s.state(c)['shop_stock'])
        self.assertIn('Goliath', s.state(c)['shop_stock'])
        self.assertEqual(s.state(c)['shop_cycle_purchases'], {'Goliath': 1})
        self.assertEqual(expedition.records(s, c)['desktop_shop_hold'], {'second': OTHER})

    async def test_sale_legacy_event_and_nightmare(self):
        import slay_seven_pickup as nightmare
        s, c = self.journey()
        c.slay_config['game_mode'] = 'expedition'
        with patch.object(expedition, 'merchant_open', return_value=True):
            self.assertTrue(expedition.sell(c, 'Marine'))
        self.assertTrue(removal.orphaned_technology(s, c, SHIELD))
        rooms = s.state(c)['rooms']
        rooms.pop('unit_removal')
        invalidate(c)
        self.assertTrue(removal.orphaned_technology(s, c, SHIELD))
        rooms['expedition'].pop('sales')
        rooms['events'] = {'e': {'selected': 'trade', 'options': [dict(id='trade', lost_name='Marine')]}}
        invalidate(c)
        self.assertTrue(removal.orphaned_technology(s, c, SHIELD))
        c.slay_config.update(game_mode='adventure', nightmare=True)
        features.award(s, c, ['Goliath'])
        nightmare.acquired(s, c, 'nm_65')
        self.assertEqual(s.state(c)['rooms']['unit_removal']['sacrifice'], 'Goliath')
        self.assertTrue(removal.orphaned_technology(s, c, UNSEEN))

    async def test_salvage_keeps_primal_module_draws(self):
        import slay_dehaka_genetics as dehaka
        s, c = self.journey('dehaka')
        s.state(c)['purchases']['Roach'] = 1
        invalidate(c)
        organs = cards.pool(s, c)
        self.assertTrue(dehaka.salvage(s, c, 'Roach')[0])
        self.assertTrue(removal.orphaned_technology(s, c, 'Adaptive Plating (Roach)'))
        self.assertEqual(cards.pool(s, c), organs)

    async def test_saved_event_cache_and_overmind_recheck(self):
        import slay_event_rewards as event_rewards
        import slay_overmind as overmind
        s, c = self.journey()
        removal.consume_unlock(s, c, 'Marine')
        reward = dict(id='pick', item=SHIELD, resolved_extra_rewards=[dict(item=OTHER)])
        fallback = dict(id='extra', unit_fallback_item=SHIELD, resolved_extra_rewards=[dict(item=SHIELD)])
        self.assertTrue(event_rewards.repair_saved_research(s, c, 'e', [reward, fallback]))
        self.assertFalse(event_rewards.repair_saved_research(s, c, 'e', [reward, fallback]))
        self.assertEqual(reward['resolved_extra_rewards'][0]['item'], OTHER)
        self.assertNotIn(SHIELD, [reward['item'], fallback['unit_fallback_item'],
                                 fallback['resolved_extra_rewards'][0]['item']])
        s.state(c)['rooms']['relic_offers'] = {'supply:2:0': {'options': [SHIELD, 'bookmark']}}
        with patch.object(s, 'node', return_value=dict(room_type='chest', layer=1)), \
                patch.object(s, 'can_launch', return_value=True):
            chest = features.chest_offers(c, 2)
            self.assertNotIn(SHIELD, chest)
            self.assertIn('relic::bookmark', chest)
            self.assertTrue(all(n.startswith('relic::') for n in chest))
            self.assertEqual(len(chest), 3)
            self.assertEqual(chest, features.chest_offers(c, 2))
        # Restrict the bonus roll to one real catalog child of the removed unit.
        with patch.object(overmind, 'has', return_value=True), \
                patch.object(features, 'related_tech', return_value=[(SHIELD, 0)]):
            overmind.free_tech(s, c, 1, OTHER)
            self.assertNotIn(SHIELD, s.state(c)['purchases'])
            features.award(s, c, ['Marine'])
            overmind.free_tech(s, c, 2, OTHER)
            self.assertEqual(s.state(c)['purchases'][SHIELD], 1)
