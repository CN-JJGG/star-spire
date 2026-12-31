"""The briefing, battle HUD and supplies must advertise the same trade-offs."""
import csv
from pathlib import Path
from unittest.mock import patch

from test_victory_reward_optional import JourneyCase
from BattleUI import effects
import slay_adventure_gear as gear
import slay_mission_briefing as briefing
import slay_zhcn


ROOT = Path(gear.__file__).parent
TRADEOFFS = ('horde_mode', 'glass_cannons')


class TradeoffDescriptions(JourneyCase):
    async def test_briefing_hud_and_items_agree(self):
        s, ctx, _ = self.open_journey([1], [1])
        with (patch.object(s, '_effective_mutations', return_value=list(TRADEOFFS)),
              patch.object(briefing, 'checkpoint_rows', return_value=[]),
              patch.object(slay_zhcn, 'LANGUAGE', 'zhCN')):
            cards = {row['id']: row for row in briefing.mission_model(ctx, 2)['mutations']}
            hud = {row['name']: row for row in effects.battle_rows(s, ctx, 2)[0]}
            commands = ''.join(effects.commands(s, ctx, 2, include_native=False))
            for key in TRADEOFFS:
                with self.subTest(key=key):
                    card = cards[key]
                    text = card['description']
                    self.assertEqual(card['severity'], 5)
                    self.assertIn('最大生命值降低25%', text)
                    self.assertIn('护盾不变', text)
                    self.assertIn('人口占用减半' if key == 'horde_mode' else '武器伤害加倍', text)
                    self.assertEqual(hud[card['name']]['description'], text)
                    self.assertIn(text, commands)
                    self.assertEqual(gear.effect_description(s, gear.POTION + key), text)
            self.assertEqual(gear.effect_description(s, gear.RELIC + 'glass_cannons'),
                             cards['glass_cannons']['description'])

    async def test_source_catalogs_match_installed_rules_and_life_multipliers(self):
        s, _, _ = self.open_journey([1], [1])
        for folder in (ROOT, ROOT / 'worlds/sc2'):
            with (folder / 'EFFECT_CATALOG.csv').open(encoding='utf-8-sig', newline='') as fh:
                catalog = {row['Title']: row for row in csv.DictReader(fh)}
            for key in TRADEOFFS:
                row = catalog[s.EFFECT_DISPLAY_NAMES[key]]
                self.assertEqual(row['Description'], s.EFFECT_DESCRIPTIONS[key])
                self.assertEqual(int(row['Severity']), s.GOLDEN_GOOSE_MUTATIONS[key])
                self.assertIn('25% less maximum life', row['Description'])
        script = (ROOT / 'APRogue.galaxy').read_text(encoding='utf-8-sig')
        horde = script.split('void APRG_ApplyHordeProducedUnit(', 1)[1].split('\n}', 1)[0]
        glass = script.split('void APRG_ApplyGlassCannons(', 1)[1].split('\n}', 1)[0]
        self.assertIn('oldMax * 0.75', horde)
        self.assertIn('oldMax * 0.75', glass)
        self.assertIn('"Amount", player, "2.0", c_upgradeOperationMultiply', glass)
