"""Versioned journey setup contract, backed by the runtime difficulty presets."""
import json
import sys

from slay_expedition import effect_counts
from slay_balance import TECH_PRICE_KEYS, TECH_PRICES, BRUTAL_TECH_PRICES
from slay_run_options import PRESETS, shop_price_defaults, validate_new_commander

DIFFICULTY_FIELDS = ("difficulty", "mutation_frequency", "blessing_frequency",
                     "victory_credit_reward_multiplier", "starting_credits", "item_credit_reward")
SWITCHES = ("developer_mode", "developer_events_enabled", "developer_skip_battles", "developer_free_select", "developer_all_units")
MINIMUMS = ("minimum_mutators", "minimum_blessings")
QUALITY = ("mutation_quality", "blessing_quality")
ACT_COUNTS = tuple(f"act_{kind}_{i}" for i in range(1, 5) for kind in ("mutations", "blessings"))


def presets():
    return [dict(zip(("id", "name", *DIFFICULTY_FIELDS), row), tech_draw_limit=2 if row[0] in ("Brutal","Nightmare") else 3,
                 **dict(zip(TECH_PRICE_KEYS, BRUTAL_TECH_PRICES if row[0] in ("Brutal","Nightmare") else TECH_PRICES)))
            for row in PRESETS]


def difficulty_options(mode, index, custom):
    if mode not in ("adventure", "expedition", "endless") or type(index) is not int or not 0 <= index < len(PRESETS):
        raise ValueError("请选择有效的模式和旅程难度。")
    preset = presets()[index]
    options = {key: preset[key] for key in DIFFICULTY_FIELDS}
    options["difficulty_preset"] = index if custom is None else None
    options.update(dict.fromkeys(MINIMUMS, 2 if mode == "expedition" else 0))
    content = options["content_options"] = {"tech_draw_limit": preset["tech_draw_limit"]}
    content.update({key: preset[key] for key in TECH_PRICE_KEYS})
    if custom is None:
        return options
    if not isinstance(custom, dict) or custom.get("difficulty") not in ("easy", "medium", "hard", "brutal"):
        raise ValueError("战斗难度无效。")
    limit = custom.get("tech_draw_limit", preset["tech_draw_limit"])
    if type(limit) is not int or not 0 <= limit <= 20:
        raise ValueError("每关科技抽取奖励上限须为 0–20 的整数。")
    content["tech_draw_limit"] = limit
    for key in TECH_PRICE_KEYS:
        price = custom.get(key, preset[key])
        if type(price) is not int or not 1 <= price <= 1_000_000:
            raise ValueError("科技价格须为 1 至 1000000 的整数。")
        content[key] = price
    options["difficulty"] = custom["difficulty"]
    for key in DIFFICULTY_FIELDS[1:]:
        if key not in custom:
            continue
        value = custom[key]
        types = (int,) if key in ("starting_credits", "item_credit_reward") else (int, float)
        if type(value) not in types or not 0 <= value <= 1_000_000:
            raise ValueError(f"难度数值无效：{key}。")
        options[key] = value
    for key in SWITCHES:
        if key in custom:
            if type(custom[key]) is not bool:
                raise ValueError("开发者选项无效。")
            content[key] = custom[key]
    if mode == "expedition":
        limits = {**dict.fromkeys(ACT_COUNTS, 20), **dict.fromkeys(QUALITY, 5)}
        target = content
    else:
        limits = dict.fromkeys(MINIMUMS, 20)
        target = options
    for key, maximum in limits.items():
        if key not in custom:
            continue
        value = custom[key]
        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError(f"难度数值超出范围：{key}。")
        target[key] = value
    if mode == "expedition":
        content["custom_act_counts"] = any(key in content for key in ACT_COUNTS)
    return options


def resolve_difficulty(mode, index, custom):
    """返回可保存的 Data 与用于填表的生效值。已有预设只保留显式覆盖。"""
    options = difficulty_options(mode, index, custom)
    content = options["content_options"]
    values = {key: options[key] for key in DIFFICULTY_FIELDS}
    values["tech_draw_limit"] = content["tech_draw_limit"]
    values.update({key: content[key] for key in TECH_PRICE_KEYS})
    values.update({key: content.get(key, False) for key in SWITCHES})
    data = custom.copy() if custom is not None else {"difficulty": values["difficulty"]}
    if mode == "expedition":
        values.update({key: content.get(key, 0) for key in QUALITY})
        for act in range(4):
            mutations, blessings = effect_counts(
                act, "battle", False, options["minimum_mutators"], options["minimum_blessings"],
                options["difficulty_preset"], values["mutation_frequency"], values["blessing_frequency"],
                settings=content,
            )
            values[f"act_mutations_{act + 1}"] = mutations
            values[f"act_blessings_{act + 1}"] = blessings
            if custom is None:
                # 复制内置档时保留内置表的分区曲线。
                data[f"act_mutations_{act + 1}"] = mutations
                data[f"act_blessings_{act + 1}"] = blessings
    else:
        values.update({key: options[key] for key in MINIMUMS})
    return {"data": data, "values": values}


def generation_options(request):
    if request["version"] != 1:
        raise ValueError("不支持的旅程配置版本。")
    mode, index = request["mode"], request["preset"]
    nightmare = request.get("nightmare") is True
    if nightmare:
        index = 5
    options = difficulty_options(mode, index, None if nightmare else request.get("custom"))
    if nightmare:
        options["victory_credit_reward_multiplier"] = 0.8
        options["content_options"]["nightmare"] = True
    seed = request.get("seed")
    if seed and (not seed.isascii() or not seed.isdigit()):
        raise ValueError("随机种子须为非负整数。")
    races = tuple(request["races"])
    selected = request.get("commander")
    validate_new_commander(selected)
    from slay_commanders import COMMANDERS
    avatar = request.get("avatar")
    if avatar is not None and (not isinstance(avatar, str) or avatar not in COMMANDERS):
        raise ValueError("请选择有效的玩家头像。")
    officer = selected if mode != "endless" else None
    if not officer and not races:
        raise ValueError("请至少启用一个种族。")
    if mode != "endless" and officer not in ("raynor","kerrigan","artanis","mengsk","stukov","dehaka","abathur"):
        raise ValueError("请选择指挥官。")
    length = 30 if mode == "adventure" else 12
    choices = int(request["choices"]) if mode == "endless" else 4
    if not 1 <= choices <= 6:
        raise ValueError("无尽模式每层关卡数须在 1 至 6 之间。")
    content = dict(shop_price_defaults(mode), commander_mode=bool(officer),
                   adventure_start_three_units=not officer and (mode == "expedition" or index < 2))
    content.update(options.pop("content_options"))
    if mode != "expedition":
        content.update(enable_potions=True, enable_relics=True)
    if officer:
        content["commander_id"] = officer
    if officer == "stukov":
        content["stukov_experiments"] = True
    return dict(options, seed=int(seed) if seed else None, game_mode=mode,
                selected_races=races, content_options=content, campaign_length=length,
                endless_max_choices=choices, player_name=request["player"].strip() or "Player",
                save_name=request["name"].strip(), player_avatar=avatar or selected)


if __name__ == "__main__":
    if sys.argv[1:] == ["--presets"]:
        print(json.dumps(presets()))
    elif sys.argv[1:] == ["--resolve-difficulty"]:
        request = json.load(sys.stdin)
        print(json.dumps(resolve_difficulty(request["Mode"], request["Index"], request.get("Data"))))
    elif sys.argv[1:] == ["--name"]:
        from slay_run_names import random_name
        print(random_name())
    else:
        from worlds.sc2.slay_launcher import generate_run
        request = json.load(sys.stdin)
        directory, _ = generate_run(**generation_options(request))
        print(directory.name, flush=True)
