"""Seven Curses consumable acquisition, HUD and dispatch contracts."""
import re
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from xml.etree import ElementTree

RUNTIME = Path(__file__).resolve().parents[1] / 'runtime'
AP = RUNTIME / 'Runtime' / 'Archipelago'
sys.path[:0] = [str(RUNTIME), str(AP)]
from slay_night_supplies import IDS, VISION, entries, native_inventory
from slay_tactical_supplies import entries as tactical, game_strings, gear_entries, PRICES
from slay_adventure_gear import gear_race_allowed, available_catalog
from slay_battle_potions import commander_allows_potion


class SevenSupport(unittest.TestCase):
    def test_eligibility(self):
        self.assertEqual(set(IDS), {*range(3001, 3017), 3019})
        for nightmare in (False, True):
            for commander in ('raynor', 'kerrigan', 'artanis', 'mengsk', 'stukov', 'dehaka', 'nova'):
                ctx = SimpleNamespace(slay_config=dict(commander_mode=True, commander_id=commander,
                    nightmare=nightmare, game_mode='adventure', races=['terran','zerg','protoss'],
                    enable_potions=True, developer_mode=True))
                pool = available_catalog(ctx, 'potion')
                for k in IDS:
                    key = f'tactical_{k}'
                    self.assertEqual(key in pool, nightmare)
                    self.assertEqual(gear_race_allowed(ctx, 'potion::'+key), nightmare)
                    self.assertEqual(gear_race_allowed(ctx, f'slay_potion::{k}'), nightmare)
                    self.assertEqual(commander_allows_potion(ctx,key), nightmare)

    def test_dispatch(self):
        tactical_rows = tactical()
        self.assertEqual(len({k for k, _ in tactical_rows}), len(tactical_rows))
        fine = set(map(int,re.findall(rb'k==(\d+)', native_inventory(tactical_rows))))
        gear = dict(gear_entries())
        xml = ElementTree.parse(AP/'SpireTacticalSupplies.xml')
        for row in entries():
            k = row['id']
            self.assertEqual(k in fine, row['quality']>=2)
            self.assertEqual(gear[f'tactical_{k}']['price'], PRICES[row['quality']-1])
            self.assertTrue((AP/'slay_assets'/row['icon']).is_file())
            dds = (AP/f'slay_tactical_icons/slay-consumable-button-{k}.dds').read_bytes()
            self.assertEqual((dds[:4],len(dds)), (b'DDS ',16512))
            self.assertEqual(k in VISION,row['target']=='point' and k!=3011)
            for lang in ['zhCN','enUS']:
                strings = game_strings(lang).decode()
                self.assertIn(f"Slay/PotionName/{k}={row['name'][lang]}", strings)
                self.assertIn(f"Slay/PotionHelp/{k}={row['description'][lang]}", strings)
        for radius in (4,5,6,7,8,10,12):
            self.assertIsNotNone(xml.find(f"CActorSite[@id='SpireTacticalLiveRangeSite{radius}']"))

