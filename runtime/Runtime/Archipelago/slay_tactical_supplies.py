"""Tactical support catalog shared by the shop and the battle HUD."""
import json
from functools import lru_cache
from pathlib import Path

PRICES = (125, 175, 200, 225)


@lru_cache(maxsize=1)
def entries():
    rows = json.loads(Path(__file__).with_suffix('.json').read_text('utf-8'))
    return tuple((row['id'], {key: value for key, value in row.items() if key != 'id'}) for row in rows)


def tactical_races(ctx, selected):
    from slay_commanders import definition

    commander = definition(ctx)
    if commander:
        return selected.intersection(commander.get('races', (commander['race'],)))
    return selected


def gear_entries():
    for index, row in entries():
        quality = row['quality']
        yield f'tactical_{index}', dict(
            row, effects=[], native_consumable=f'slay_potion::{index}',
            price=PRICES[quality - 1], mechanics={'combat_consumable': 1},
            combat_description=row['description'], authored_description=True, tactical_support=True,
        )


def register_native(catalog):
    for key, row in gear_entries():
        index = int(key.removeprefix('tactical_'))
        catalog[row['native_consumable']] = dict(
            index=index, name=row['name']['enUS'], description=row['description']['enUS'],
            rarity=row['quality'], severity=row['quality'], price=row['price'], target=row['target'],
        )


def game_strings(locale):
    status = {
        'Life': ('限时支援', 'Timed Support'),
        'Scan': ('雷达标记', 'Radar Mark'),
        'Smoke': ('烟幕掩护', 'Smoke Cover'),
        'NoEligibleUnits': ('当前没有符合条件的单位，消耗品未使用。', 'No eligible units. The consumable was not used.'),
    }
    status['ZergLifeHelp'] = ('剩余时间耗尽时，召唤物死亡。', 'The summoned unit dies when this timer expires.')
    language = ('zhCN', 'enUS').index(locale)
    lines = [f'Slay/Tactical/{key}={value[language]}' for key, value in status.items()]
    lines.append('Slay/Tactical/InvalidTarget=' + (
        '目标位置不可用，消耗品未使用。' if locale == 'zhCN' else 'Invalid target. The consumable was not used.'))
    for index, row in entries():
        target = row['target']
        prompts = {
            'point': ('选择目标位置', 'Select a target point'),
            'unit': ('选择己方单位', 'Select a friendly target'),
        }
        prompt = prompts.get(target, ('立即使用', 'Use immediately'))[language]
        lines.extend((
            f"Slay/PotionName/{index}={row['name'][locale]}",
            f"Slay/PotionHelp/{index}={row['description'][locale]}",
            f"Slay/PotionTarget/{index}={prompt}",
        ))
    return ('\n'.join(lines) + '\n').encode('utf-8')
