"""Tactical support catalog shared by the shop and the battle HUD."""
import json
from functools import lru_cache
from pathlib import Path

PRICES = (125, 175, 200, 225)


@lru_cache(maxsize=1)
def entries():
    rows = json.loads(Path(__file__).with_suffix('.json').read_text('utf-8'))
    from slay_raynor_bar import catalog
    rows.extend(list(catalog(rows)))
    from slay_night_supplies import entries as cursed
    rows.extend(cursed())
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
        'RyAllies': ('联合作战','Joint Operations'),
        'RyAlliesHelp': ('盟军攻击速度提高15%。','Allied recruits attack 15% faster.'),
        'RyScale': ('支援火力','Support Firepower'),
        'RyScaleHelp': ('每层提高15%常规攻击伤害。','Each stack increases weapon damage by 15%.'),
        'NeedVision': ('目标区域需要视野，支援品未消耗。','You need vision of the target area. Support was not consumed.'),
        'Escort': ('呼叫增援','Call Reinforcements'),
        'EscortHelp': ('在任意地点召唤承诺提供的援军，由你操控，不占人口。自动施法时部署在基地旁。首次可立即呼叫。盟友独立计时，所有基地共享。冷却120秒，满好感度后为180秒。泰凯斯固定为240秒。','Call your pledged reinforcements anywhere. You control them and they cost no supply. Autocast deploys beside the base. Ready immediately. Each ally has a separate cooldown shared across bases. Cooldown is 120 seconds, or 180 at maximum affinity. Tychus always takes 240 seconds.'),
        'Recruit': ('招募盟军','Recruit Allies'),
        'Contracts': ('悬赏目标','Bounties'),
        'Speedrun': ('限时通关 ','Time to win '),
        'KillsAny': ('击杀敌军 ','Kills '),
        'KillsArmored': ('击杀重甲单位 ','Armored kills '),
        'KillsStruct': ('摧毁建筑 ','Structures '),
        'CollectMin': ('采集晶体矿 ','Minerals mined '),
        'MaxLosses': ('阵亡上限 ','Loss limit '),
        'Air': ('击杀空中单位 ','Air kills '),
        'Light': ('击杀轻甲单位 ','Light kills '),
        'Contract10': ('启用悬赏因子 ','Bounty modifier '),
        'Contract11': ('训练单位 ','Units trained '),
        'Contract12': ('消耗品使用上限 ','Item limit '),
        'Contract13': ('本层购买上限 ','Purchase limit '),
        'Contract14': ('奖励检查点 ','Bonus checks '),
        'Contract15': ('限时支线 ','Timed bonus '),
        'Contract16': ('瓦斯消耗','Gas spent'),
        'Home': ('需要一座可用的主基地。','Requires an operational town hall.'),
        'Minerals': ('晶体矿不足。','Not enough minerals.'),
        'Gas': ('高能瓦斯不足。','Not enough vespene gas.'),
        'Supply': ('补给不足。','Not enough supply.'),
        'Cooldown': ('该编队尚未就绪。','Squad still on cooldown.'),
        'Seconds': ('秒','s'),
        'MineralCost': ('矿',' minerals'),
        'GasCost': ('气',' gas'),
        'Life': ('限时支援', 'Timed Support'),
        'Scan': ('雷达标记', 'Radar Mark'),
        'Smoke': ('烟幕掩护', 'Smoke Cover'),
        'NoEligibleUnits': ('当前没有符合条件的单位，消耗品未使用。', 'No eligible units. The consumable was not used.'),
    }
    from slay_raynor_bar import PLEDGES, requires_vision
    from slay_night_supplies import VISION
    for i,(zh,en,help_zh,help_en) in enumerate(PLEDGES):
        status[f'Pledge{i}']=(zh,en)
        status[f'PledgeHelp{i}']=(help_zh,help_en)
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
        if requires_vision(index) or index in VISION:
            prompt = ('选择视野内的目标位置', 'Select a location in vision')[language]
        lines.extend((
            f"Slay/PotionName/{index}={row['name'][locale]}",
            f"Slay/PotionHelp/{index}={row['description'][locale]}",
            f"Slay/PotionTarget/{index}={prompt}",
        ))
    return ('\n'.join(lines) + '\n').encode('utf-8')
