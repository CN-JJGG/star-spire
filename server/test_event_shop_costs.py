"""Run real shop wrappers and encounter settlement against disposable in-memory state."""
from contextlib import ExitStack
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_save_durability  # Portable runtime imports, no save opened.
from worlds.sc2 import slay_the_starcraft as rules
import event_copy
import slay_adventure_shop as shop
import slay_events as events


class MealVoucher(unittest.TestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(slay_config={'game_mode': 'expedition', 'difficulty_preset': 4})
        self.floor = [1]
        self.st = {'rooms': {'expedition': {'gear': {'relics': ['meal_voucher']}}}}
        self.rules = Mock()
        self.rules.state.return_value = self.st
        self.rules.state_ready.return_value = True
        self.rules.endless_mode.return_value = False
        self.rules.completed_mission_ids.return_value = []
        self.rules.chosen_path.return_value = self.floor
        self.rules.price_for_item.side_effect = lambda name, ctx: int(name)
        self.rules.purchase.return_value = (True, '')
        self.purchase = self.rules.purchase
        shop.install(self.rules)
        pending = patch.object(shop, 'rewards_pending', return_value=False)
        pending.start()
        self.addCleanup(pending.stop)

    def test_only_nightmare_changes_the_inclusive_limit(self):
        quote = self.rules.price_for_item
        self.assertEqual([quote(str(i), self.ctx) for i in (150, 151, 250)], [0, 151, 250])
        self.ctx.slay_config['nightmare'] = True
        self.assertEqual([quote(str(i), self.ctx) for i in (150, 151, 250, 251)], [0, 0, 0, 251])
        self.st['rooms']['expedition']['gear']['relics'].clear()
        self.assertEqual(quote('150', self.ctx), 150)

    def test_charge_only_on_first_success_each_floor(self):
        self.ctx.slay_config['nightmare'] = True
        self.purchase.return_value = (False, '')
        self.assertFalse(self.rules.purchase(self.ctx, '150')[0])
        self.assertEqual(self.rules.price_for_item('150', self.ctx), 0)
        self.purchase.return_value = (True, '')
        self.assertTrue(self.rules.purchase(self.ctx, '251')[0])
        self.assertEqual(self.rules.price_for_item('150', self.ctx), 0)
        self.assertTrue(self.rules.purchase(self.ctx, '150')[0])
        self.assertEqual(self.rules.price_for_item('100', self.ctx), 100)
        self.floor.append(2)
        self.assertEqual(self.rules.price_for_item('150', self.ctx), 0)

    def test_installed_price_wrappers_for_basic_technology_and_consumables(self):
        with ExitStack() as stack:
            for name, value in (('state', self.st), ('state_ready', True), ('enabled', True),
                                ('_logic_owned_item_counts', {}), ('is_shop_sale_item', False),
                                ('completed_mission_ids', []), ('chosen_path', []), ('_persist_state', True)):
                stack.enter_context(patch.object(rules, name, return_value=value))
            items = ['Combat Shield (Marine)', 'potion::combat_1']
            self.assertEqual([rules.price_for_item(n, self.ctx) for n in items], [0, 0])
            shop.economy(rules, self.ctx)['voucher_used'] = True
            self.assertEqual([rules.price_for_item(n, self.ctx) for n in items], [150, 125])
            shop.economy(rules, self.ctx)['voucher_used'] = False
            self.ctx.slay_config['nightmare'] = True
            self.assertEqual([rules.price_for_item(n, self.ctx) for n in items], [0, 0])


class EventUpkeep(unittest.TestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(slay_config={'game_mode': 'expedition'})
        self.mid = 92
        self.st = {'rooms': {'events': {}}, 'purchases': {}}
        self.node = {'room_type': 'event'}
        self.record = dict(key='a:0:92', event_id='ranwid_the_elder', selected=None,
                           **deepcopy(events.EVENTS['ranwid_the_elder']))
        self.record['title_zh'] = self.record['zh']
        for option in self.record['options']:
            option.update(cost=0, loss=0, gain=0)
        self.decline = self.record['options'][1]
        self.st['purchases'] = dict.fromkeys(sorted(set(rules.TERRAN_MERCENARY_ITEMS)
                                                  | set(rules.ZERG_MERCENARY_ITEMS)
                                                  | set(rules.PROTOSS_MERCENARY_ITEMS))[:12], 2)
        stack = ExitStack()
        self.addCleanup(stack.close)
        for name, value in (('state', self.st), ('node', self.node), ('enabled', True),
                            ('state_ready', True), ('endless_mode', False), ('can_launch', True),
                            ('completed_mission_ids', []), ('chosen_path', [self.mid]),
                            ('_logic_owned_item_counts', self.st['purchases']),
                            ('_persist_state', True), ('_request_live_item_refresh', None)):
            stack.enter_context(patch.object(rules, name, return_value=value))
        stack.enter_context(patch('slay_zhcn.LANGUAGE', 'zhCN'))
        stack.enter_context(patch.object(events, 'encounter', return_value=self.record))
        stack.enter_context(patch('slay_developer_events.mission', return_value=None))
        stack.enter_context(patch('slay_battle_supplies.expire'))
        stack.enter_context(patch('slay_relic_expansion.on_event_resolved'))

    def estimate(self):
        return events.event_upkeep(rules, self.ctx, self.mid, self.record)

    def test_declining_is_free_and_the_floor_receipt_is_not_a_second_charge(self):
        self.assertEqual(self.estimate(), 300)
        preview = event_copy.option_markup(self.decline, self.ctx, upkeep=self.estimate())
        self.assertIn('拒绝交换不收取军费', preview)
        self.assertIn('预计扣除佣兵维护费 300 军费', preview)
        self.assertNotIn('无资源变化', preview)
        self.assertTrue(events.resolve(self.ctx, self.mid, 'decline'))
        self.assertEqual(self.st['spent'], 0)
        self.assertEqual(self.st['rooms']['credit_bonus'], -300)
        self.assertEqual(self.estimate(), 0)
        self.st['purchases'].clear()
        saved = self.st['rooms']['events'][self.record['key']]
        receipt = event_copy.option_markup(saved['options'][1], self.ctx)
        self.assertIn('已扣佣兵维护费 300 军费', receipt)
        self.assertIn('已扣佣兵维护费 300 军费', events.record_text(saved))
        self.assertFalse(events.resolve(self.ctx, self.mid, 'decline'))
        self.assertEqual(self.st['rooms']['credit_bonus'], -300)

    def test_no_fee_for_developer_signal_or_intermediate_choices(self):
        self.assertEqual(events.upkeep_text({'keep_open': True}, self.estimate()), '')
        self.record['developer'] = True
        self.assertEqual(self.estimate(), 0)
        self.record.pop('developer')
        self.node['bonus_signal'] = True
        self.assertEqual(self.estimate(), 0)
        self.node.clear()
        self.st['purchases'].clear()
        self.assertEqual(self.estimate(), 0)
        self.assertTrue(events.resolve(self.ctx, self.mid, 'decline'))
        self.assertEqual(self.st['rooms']['credit_bonus'], 0)
        self.assertNotIn('维护费', event_copy.option_markup(self.decline, self.ctx))

    def test_exchange_and_decline_have_same_floor_fee(self):
        option = self.record['options'][0]
        option['item'] = 'relic::meal_voucher'
        bag = {'potions': [], 'pending': [], 'support': ['combat_1'], 'relics': []}
        with patch('slay_adventure_gear.gear', return_value=bag), \
             patch('slay_adventure_gear.add_gear', return_value=True) as add:
            self.assertTrue(events.resolve(self.ctx, self.mid, 'trade_potion'))
            add.assert_called_once_with(rules, self.ctx, 'relic::meal_voucher')
        self.assertEqual(bag['support'], [])
        self.assertEqual(option['paid_upkeep'], 300)
        self.assertEqual(self.st['rooms']['credit_bonus'], -300)
        self.assertEqual(self.st['spent'], 0)


if __name__ == '__main__':
    unittest.main()
