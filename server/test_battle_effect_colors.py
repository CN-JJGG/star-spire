"""Blessings read green and curses red in the shared battle-effect presentation."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime' / 'Runtime' / 'Archipelago'))
sys.path.insert(0, str(ROOT / 'runtime'))

from BattleUI import effects  # noqa: E402

BLESSING_GREEN = '6FE08C'
CURSE_RED = 'FF6B6B'


def rows():
    return [
        dict(name='迅捷之刃', description='全军移动速度 +15%。', icon='/icons/a.png',
             status='祝福', blessing=True, severity=0),
        dict(name='敌方增援', description='敌方每 120 秒获得一支增援。', icon='/icons/b.png',
             status='诅咒', blessing=False, severity=2),
    ]


class BattleEffectColors(unittest.TestCase):
    def run_commands(self, factors):
        # 这两处是唯一的外部输入：任务原生指令与本关效果行（session.py:213 调的就是 battle_rows）。
        with patch.object(effects, 'battle_rows', return_value=(factors, [], [])), \
                patch('slay_gear_rules.mission_native_commands', return_value=[]):
            return effects.commands(object(), object(), 1)

    def test_blessing_title_is_green_and_curse_title_is_red(self):
        out = '\n'.join(self.run_commands(rows()))
        self.assertIn(f'<c val="{BLESSING_GREEN}">祝福</c>', out)
        self.assertIn(f'<c val="{CURSE_RED}">诅咒</c>', out)
        # 旧配色（薄荷 / 肉粉）不再出现
        self.assertNotIn('83E8B0', out)
        self.assertNotIn('FF9988', out)

    def test_two_rows_get_two_colored_titles(self):
        out = '\n'.join(self.run_commands(rows()))
        self.assertEqual(out.count('<c val="'), 2)
        self.assertIn('迅捷之刃', out)
        self.assertIn('敌方增援', out)


if __name__ == '__main__':
    unittest.main()
