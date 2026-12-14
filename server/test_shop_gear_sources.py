"""Shop route previews reuse equipment eligibility while resolving each battle separately."""
import sys
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

AP = Path(__file__).resolve().parents[1] / 'runtime' / 'Runtime' / 'Archipelago'
sys.path.insert(0, str(AP))
import slay_adventure_gear as gear
from slay_performance import invalidate, read_scope

# Importing the SC2 runtime wraps the shared sources function with a separate cache.
# Load the base rules privately so these unit tests exercise the candidate cache.
spec = spec_from_file_location('_test_shop_gear_rules', AP / 'slay_gear_rules.py')
rules = module_from_spec(spec)
spec.loader.exec_module(rules)


class GearSourceReads(unittest.TestCase):
    def setUp(self):
        self.held = {'relics': [], 'pending': []}
        self.ctx = SimpleNamespace(slay_config={'game_mode': 'adventure', 'enable_relics': True})
        self.s = Mock()
        self.s.state.return_value = {'rooms': {'expedition': {'gear': self.held}}}
        self.s._merged_nodes.return_value = {1: {'high_risk': False}, 2: {'high_risk': True}}
        self.s._blessing_allowed_for_mission.side_effect = lambda ctx, mid, effect: mid == 2
        self.restricted = self.enterContext(patch.object(gear, 'restricted_blessing_relic', return_value=False))
        self.catalog = self.enterContext(patch.object(gear, 'available_catalog', return_value={}))
        self.disabled = self.enterContext(patch('slay_run_options.disabled_items', return_value=[]))

    def rows(self, mid, **kw):
        return [(row['name'], row['effects']) for row in rules.sources(self.s, self.ctx, mid, **kw)]

    def test_empty_equipment_skips_filters_and_ignored_pending(self):
        with read_scope(self.ctx):
            self.assertEqual(self.rows(1), [])
            self.held['pending'] = ['odin']
            self.assertEqual(self.rows(2, include_pending=False), [])
        self.catalog.assert_not_called()
        self.disabled.assert_not_called()

    def test_event_relics_and_legacy_preparations_skip_catalog_and_keep_order(self):
        self.held.update(relics=['commander_hyperion'], pending=['odin', 'odin', 'rich_minerals'])
        self.disabled.return_value = ['potion::rich_minerals']
        with read_scope(self.ctx):
            for mid in (1, 2):
                rows = self.rows(mid, validate=False)
                self.assertEqual([name for name, _ in rows], ['relic::commander_hyperion', 'potion::odin', 'potion::odin'])
        self.catalog.assert_not_called()
        self.disabled.assert_called_once_with(self.s, self.ctx)
        self.s._merged_nodes.assert_not_called()

    def test_final_catalog_per_kind_and_mission_specific_rules(self):
        self.held.update(relics=['initial_roaring_conch'], pending=['test_supply', 'excluded_supply'])
        self.catalog.side_effect = lambda ctx, kind, **kw: ({'initial_roaring_conch': {}} if kind == 'relic' else {'test_supply': {}})
        with read_scope(self.ctx):
            self.assertEqual(self.rows(1), [])
            self.assertEqual(self.rows(2), [('relic::initial_roaring_conch', []), ('potion::test_supply', ['test_supply'])])
            self.assertEqual(self.rows(1, validate=False), [('potion::test_supply', ['test_supply'])])
        self.assertEqual(self.catalog.call_count, 2)
        self.disabled.assert_called_once()

    def test_conch_risk_index_uses_merged_nodes_until_invalidation(self):
        self.held['relics'] = ['initial_roaring_conch']
        self.catalog.return_value = {'initial_roaring_conch': {}}
        conch = [('relic::initial_roaring_conch', [])]
        with read_scope(self.ctx):
            self.assertEqual(self.rows(None), [])
            self.s._merged_nodes.assert_not_called()
            self.assertEqual(self.rows('2'), conch)
            self.assertEqual(self.rows(1), [])
            self.assertEqual(self.rows(99), [])
            self.s._merged_nodes.assert_called_once_with(self.ctx)
            self.s._merged_nodes.return_value = {-1: {'high_risk': True}}
            invalidate(self.ctx)
            self.assertEqual(self.rows(2), [])
            self.assertEqual(self.rows(-1), conch)
            self.assertEqual(self.s._merged_nodes.call_count, 2)
        self.s._merged_nodes.reset_mock()
        self.assertEqual(self.rows(None), [])
        self.s._merged_nodes.assert_not_called()
        self.assertEqual(self.rows(-1), conch)
        self.s._merged_nodes.return_value = {}
        self.assertEqual(self.rows(-1), [])
        self.assertEqual(self.s._merged_nodes.call_count, 2)

    def test_finale_and_equipment_changes_use_the_correct_node_and_inventory(self):
        self.held['relics'] = ['commander_hyperion']
        with (patch.object(rules, 'mechanics', return_value={'race_override': 'terran'}),
              patch.object(rules, 'finale_race_locked', side_effect=lambda ctx, mid: mid == 2),
              read_scope(self.ctx)):
            self.assertEqual(self.rows(1), [('relic::commander_hyperion', [])])
            self.assertEqual(self.rows(2), [])
            self.held['relics'].clear()
            invalidate(self.ctx)
            self.assertEqual(self.rows(1), [])
        self.catalog.assert_not_called()

    def test_restricted_relic_gate_and_cache_invalidation(self):
        self.held['relics'] = ['custom_blessing']
        self.restricted.return_value = True
        with (patch.object(gear, 'gear_race_allowed', return_value=True),
              patch('slay_commanders.track_allowed', return_value=True) as track,
              read_scope(self.ctx)):
            self.assertEqual(self.rows(1, validate=False), [('relic::custom_blessing', ['custom_blessing'])])
            self.disabled.return_value = ['relic::custom_blessing']
            invalidate(self.ctx)
            self.assertEqual(self.rows(2, validate=False), [])
            self.disabled.return_value = []
            track.return_value = False
            invalidate(self.ctx)
            self.assertEqual(self.rows(2, validate=False), [])
        with read_scope(self.ctx):
            self.held['relics'] = ['commander_hyperion']
            self.assertEqual(self.rows(2), [('relic::commander_hyperion', [])])


if __name__ == '__main__':
    unittest.main()
