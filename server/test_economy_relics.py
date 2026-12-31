"""Economic relics qualify existing blessings without buffing independent sources."""
from pathlib import Path
from unittest.mock import patch
from test_victory_reward_optional import JourneyCase
from slay_adventure_gear import (ECONOMY_RELIC_BITS, ECONOMY_RELICS, ECONOMY_DESCRIPTIONS,
                                 gear, gear_catalog, effect_parts)
from slay_gear_rules import economy_relic_mask, mission_help_entries
from slay_game_init import mission_start_packet


class EconomyRelics(JourneyCase):
    async def asyncSetUp(self):
        s,c,_ = self.open_journey([1],[1])
        self.s,self.c = s,c
        c.slay_config.update(commander_mode=True,commander_id='raynor',races=['terran'],
                             enable_relics=True,run_seed=84152)
        for name in ('_persist_state','_request_live_item_refresh'):
            mock=patch.object(s,name,return_value=True)
            mock.start()
            self.addCleanup(mock.stop)
        self.relics=gear(s,c)['relics']

    async def test_packet_and_help(self):
        s,c=self.s,self.c
        s.state(c).setdefault('permanent_blessings',[]).extend(['investors','compounding_interest'])
        base,_=mission_start_packet(s,c,2,1)
        self.assertEqual(len(base.split()),30)
        self.assertNotIn('1300',s.EFFECT_DESCRIPTIONS['investors'])
        self.assertIn('50%',s.EFFECT_DESCRIPTIONS['assembly_line'])
        self.relics.extend(['capital_ledger','investors'])
        upgraded,_=mission_start_packet(s,c,2,1)
        self.assertEqual(upgraded,base+' 36')
        entries=mission_help_entries(s,c,2)
        self.assertTrue(any('1300' in row['body'] and '13%' in row['body'] for row in entries))

    async def test_sources_and_snapshot(self):
        s,c=self.s,self.c
        rows=[dict(name='potion::investors',effects=['investors']),
              dict(name='relic::crystal_resonance',effects=['energy_overload'])]
        self.assertEqual(economy_relic_mask(s,c,2,rows),0)
        self.relics.append('investors')
        with patch('slay_gear_rules.mission_snapshot',return_value={'sources':rows}):
            self.assertEqual(economy_relic_mask(s,c,2),0)
        for key in ECONOMY_RELICS:
            parts=effect_parts(key)
            entry=gear_catalog()['relic'][key]
            for index,locale in enumerate(('enUS','zhCN')):
                self.assertEqual(entry['description'][locale],
                                 '\n'.join(ECONOMY_DESCRIPTIONS[part][index] for part in parts))
            rows.append(dict(name='relic::'+key,effects=parts))
        self.assertEqual(economy_relic_mask(s,c,2,rows),1023)

    async def test_native_rates(self):
        import slay_game_init
        native=Path(slay_game_init.__file__).with_name('APRogue.galaxy').read_text('utf-8')
        for key,bit in ECONOMY_RELIC_BITS.items():
            self.assertIn(f'const int APRG_ECO_{key.upper()} = {bit};',native)
        for key,old,new in [('investors',1000,1300),('bounty_kills',4,5),('bounty_kills',3,4),
                            ('boon_recycled_armor',10,13),('boon_recycled_armor',5,6),
                            ('fuel_pipeline',3,4),('compounding_interest',10,13),
                            ('logistics',300,330),('resource_pickups',50,65)]:
            self.assertIn(f'APRG_EconomyValue(APRG_ECO_{key.upper()}, {old}, {new})',native)
        for token in ('APRG_ECO_ASSEMBLY_LINE)) { rate = 1.65;', '(mined / 100) * 25',
                      'MinI(100, cost / 4)', 'StringWord(EventChatMessage(false), 31)'):
            self.assertIn(token,native)

