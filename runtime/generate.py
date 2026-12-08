"""Versioned desktop setup contract, backed by the installed campaign's own presets."""
import json
import sys
from slay_run_options import PRESETS, shop_price_defaults, validate_new_commander


def presets():
    keys = ("id", "name", "difficulty", "mutation_frequency", "blessing_frequency",
            "victory_credit_reward_multiplier", "starting_credits", "item_credit_reward")
    return [dict(zip(keys, row)) for row in PRESETS]


def generation_options(request):
    if request["version"] != 1:
        raise ValueError("不支持的旅程配置版本。")
    mode = request["mode"]
    index = request["preset"]
    if mode not in ("adventure", "expedition", "endless") or type(index) is not int or not 0 <= index < len(PRESETS):
        raise ValueError("请选择有效的模式和旅程难度。")
    preset = presets()[index]
    custom = request.get("custom")
    if custom:
        if custom.get("difficulty") not in ("easy","medium","hard","brutal"):
            raise ValueError("战斗难度无效")
        for field in ("mutation_frequency","blessing_frequency","victory_credit_reward_multiplier","starting_credits","item_credit_reward"):
            value=custom.get(field,preset[field])
            if not isinstance(value,(int,float)) or not 0 <= value <= 1000000:
                raise ValueError("难度数值无效")
            preset[field]=int(value) if field in ("starting_credits","item_credit_reward") else value
        preset["difficulty"]=custom["difficulty"]
    seed = request.get("seed")
    if seed and (not seed.isascii() or not seed.isdigit()):
        raise ValueError("随机种子须为非负整数。")
    races = tuple(request["races"])
    selected = request.get("commander")
    validate_new_commander(selected)
    officer = selected if mode != "endless" else None
    if not officer and not races:
        raise ValueError("请至少启用一个种族。")
    if mode != "endless" and officer not in ("raynor","kerrigan","artanis","mengsk"):
        raise ValueError("请选择指挥官。")
    length = 30 if mode == "adventure" else 12
    choices = int(request["choices"]) if mode == "endless" else 4
    if not 1 <= choices <= 6:
        raise ValueError("无尽模式每层关卡数须在 1 至 6 之间。")
    content = dict(shop_price_defaults(mode), commander_mode=bool(officer),
                   adventure_start_three_units=not officer and (mode == "expedition" or index < 2))
    limits={}
    if custom:
        for key in ("developer_mode","developer_events_enabled","developer_skip_battles","developer_free_select"):
            if key in custom:
                if type(custom[key]) is not bool:raise ValueError("开发者选项无效")
                content[key]=custom[key]
        for key in (() if mode=="expedition" else ("minimum_mutators","minimum_blessings")):
            if key in custom:
                value=custom[key]
                if not isinstance(value,int) or not 0<=value<=20:raise ValueError("保底数量必须在 0 至 20 之间")
                limits[key]=value
        if mode=="expedition":
            for key in ("mutation_quality","blessing_quality",*(f"act_{kind}_{i}" for i in range(1,5) for kind in ("mutations","blessings"))):
                if key not in custom:continue
                value=custom[key]
                if not isinstance(value,int) or not 0<=value<=(5 if key.endswith("quality") else 20):raise ValueError("各层难度参数超出范围")
                content[key]=value
            content["custom_act_counts"]=any(key.startswith("act_") for key in content)
    if mode != "expedition":
        content.update(enable_potions=True, enable_relics=True)
    if officer:
        content["commander_id"] = officer
    return dict({k: v for k, v in preset.items() if k not in ("id", "name")},
                seed=int(seed) if seed else None, game_mode=mode, difficulty_preset=None if custom else index,
                selected_races=races, content_options=content, campaign_length=length,
                endless_max_choices=choices, player_name=request["player"].strip() or "Player",
                save_name=request["name"].strip(),**limits)


if __name__ == "__main__":
    if sys.argv[1:] == ["--presets"]:
        print(json.dumps(presets()))
    elif sys.argv[1:] == ["--name"]:
        from slay_run_names import random_name
        print(random_name())
    else:
        from worlds.sc2.slay_launcher import generate_run
        request = json.load(sys.stdin)
        directory, _ = generate_run(**generation_options(request))
        print(directory.name, flush=True)
