"""Versioned desktop setup contract, backed by the installed campaign's own presets."""
import json
import sys
from slay_run_options import PRESETS, shop_price_defaults, validate_new_commander

# slay_launcher.py:66-68：旅程创建页的六档速度，默认 faster。
GAME_SPEEDS = ("default", "slower", "slow", "normal", "fast", "faster")


def presets():
    keys = ("id", "name", "difficulty", "mutation_frequency", "blessing_frequency",
            "victory_credit_reward_multiplier", "starting_credits", "item_credit_reward")
    return [dict(zip(keys, row)) for row in PRESETS]


def _switch(value, message):
    if type(value) is not bool:
        raise ValueError(message)
    return value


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
    game_speed = request.get("game_speed", "faster")
    if game_speed not in GAME_SPEEDS:
        raise ValueError("游戏速度无效，可选 default / slower / slow / normal / fast / faster。")
    extra_shop_slots = request.get("extra_shop_slots", 0)
    if type(extra_shop_slots) is not int or not 0 <= extra_shop_slots <= 3:
        raise ValueError("扩展商店栏位须为 0 至 3 的整数。")
    start_with_spear = _switch(request.get("start_with_spear", False), "开局亚顿之矛开关无效。")
    start_with_kerrigan = _switch(request.get("start_with_kerrigan", False), "开局凯瑞甘开关无效。")
    # Kivy 的 multi_class 与 generate_run 的 always_multi_class 是同一个开关（slay_launcher.py:395），两种键名都收。
    always_multi_class = _switch(request.get("always_multi_class", request.get("multi_class", False)),
                                 "固定三族工人祝福开关无效。")
    fog_of_war = request.get("fog_of_war")           # None = 交给生成端按模式定（冒险默认开）
    if fog_of_war is not None and type(fog_of_war) is not bool:
        raise ValueError("战争迷雾开关无效。")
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
                save_name=request["name"].strip(), game_speed=game_speed, extra_shop_slots=extra_shop_slots,
                start_with_spear=start_with_spear, start_with_kerrigan=start_with_kerrigan,
                always_multi_class=always_multi_class, fog_of_war=fog_of_war, **limits)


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
