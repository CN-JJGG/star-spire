"""Localize gameplay announcements when compiling the trigger mod."""

import re

_MESSAGE_KEYS = {
    "[Slay] Void Thrasher detected.": "VoidThrasher",
    "BANELINGS INCOMING": "BanelingsIncoming",
    "[Slay] The Tal'Darim have arrived": "TaldarimArrived",
    "[Slay] Mira's mercenaries purchased for 6000 minerals.": "MiraPurchased",
    "[Slay] The Hyperion is approaching your base!": "HyperionApproaching",
    "[Slay] The Purifier is approaching your base.": "PurifierApproaching",
    "[Slay] PURIFIER PLANET CRACKER FIRING.": "PlanetCracker",
    "[Slay] The Purifier has arrived": "PurifierArrived",
    "Odin incoming!": "OdinIncoming",
    "Brakk's Pack incoming!": "BrakkIncoming",
}

_EXTRA_MESSAGES = {
    "Beast0": ("Devour in 4 s — leave the 8 range circle", "吞噬倒计时4秒，撤出8格范围"),
    "Beast1": ("Headbutt — clear the front arc", "头槌，避开正面3格"),
    "Beast2": ("Carapace — leave the 8 range circle", "共生甲壳，退至8格外"),
    "Beast3": ("Spike burst — leave the 4 range circle", "尖刺爆发，退至4格外"),
    "Beast4": ("Stab — leave the 7 range circle", "共生穿刺，避开7格范围"),

    "OdinIncoming": ("Odin incoming!", "奥丁即将抵达！"),
    "BrakkIncoming": ("Brakk's pack is attacking!", "巴拉克的族群来袭！"),
    "ZagaraFallbackPrefix": ("Zagara is unavailable. ", "扎加拉无法部署。"),
    "ZagaraFallbackSuffix": (" deployed instead.", "已替补登场。"),
    "Separator": (", ", "、"),
}

_EXTRA_EFFECTS = {
    "Afraid of the Dark": "极度谨慎",
    "Avenger": "复仇战士",
    "Barrier": "减伤屏障",
    "Black Death": "黑死病",
    "Black Fog": "暗无天日",
    "Concussive Attacks": "震荡打击",
    "Diffusion": "伤害散射",
    "Eminent Domain": "强行征用",
    "Evasive Maneuvers": "闪避机动",
    "Fatal Attraction": "致命勾引",
    "Fear": "无边恐惧",
    "Gift Exchange": "礼尚往来",
    "Heavily-Defended Drakken Laser Drill": "重兵防守的激光钻机",
    "Hybrid Research": "混合体研究",
    "Immortals": "不朽者巡逻",
    "Lazy Workers": "上班偷睡",
    "Life Leech": "生命吸取",
    "Moment of Silence": "默哀（已并入风暴英雄）",
    "Multiple Air Bogies": "异虫空袭",
    "Nydus Worms": "坑道虫入侵",
    "Point Defense Drones": "定点防御无人机",
    "Propagators": "异形同化",
    "Reverse Propagators": "逆向同化体",
    "The Times Have Changed": "时代变了",
    "The Times Haven't Changed": "时代没变",
    "Tosh and his Boys": "托什与幽魂小队",
    "Transmutation": "力量蜕变",
    "Trick or Treat": "不给糖果就捣乱",
    "Twister": "龙卷风暴",
    "Covert Assistance": "隐秘援助",
}

_MESSAGE_PREFIX = "UI/Slay/Message/"
_EFFECT_PREFIX = "UI/Slay/EffectSummary/"
_BRAND = re.compile(r"^(?:\[|\{|【)(?:Slay(?: the StarCraft| the Spire)?|星际尖塔|杀戮尖塔)(?:\]|\}|】)[ \t]*", re.I)


def _effect_key(name):
    return _EFFECT_PREFIX + re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_")


def game_strings(data, locale):
    """Keep existing string keys and remove display prefixes from their values."""
    rows = []
    for row in data.decode("utf-8-sig").splitlines():
        key, eq, value = row.partition("=")
        if eq and (key.startswith(_MESSAGE_PREFIX) or key in {
            "Slay/Hero/KerriganRespawnPrefix", "Slay/Update130/DevilsVictory",
        }):
            row = key + eq + _BRAND.sub("", value)
        rows.append(row)
    index = int(locale == "zhCN")
    rows.extend(f"{_MESSAGE_PREFIX}{key}={values[index]}" for key, values in _EXTRA_MESSAGES.items())
    rows.extend(f"{_effect_key(name)}={zh if index else name}" for name, zh in _EXTRA_EFFECTS.items())
    return ("\n".join(rows) + "\n").encode("utf-8")


def localize_script(data, english):
    """Use the trigger mod's native text catalog for alerts and active effect names."""
    code = data.decode("utf-8-sig")
    keys = {
        value: key
        for key, value in re.findall(r"^(UI/Slay/(?:Mutation|Blessing)/[^=]+)=([^\r\n]+)", english, re.M)
    }
    keys.update({name: _effect_key(name) for name in _EXTRA_EFFECTS})

    for summary in ("Mutation", "Blessing"):
        pattern = rf"string (APRG_{summary}Summary\(\) \{{)(.*?)(?=\r?\n\}})"
        def convert(match):
            body = match[2].replace(
                'string result = "";',
                'text result = StringToText("");\n    text separator = StringToText("");\n    bool hasEntry = false;',
            )
            body = body.replace('if (result != "") { result = result + ", "; }', '')
            def append(entry):
                key = keys[entry[1]]
                return (f'result = result + separator + StringExternal("{key}"); '
                        f'separator = StringExternal("{_MESSAGE_PREFIX}Separator"); hasEntry = true;')
            body = re.sub(r'result = result \+ "([^"]+)";', append, body)
            body = body.replace('if (result == "") { return "None"; }', 'if (!hasEntry) { return StringExternal("UI/Slay/None"); }')
            body = re.sub(r"(?m)^[ \t]+\r?\n", "", body)
            return "text " + match[1] + body
        code = re.sub(pattern, convert, code, count=1, flags=re.S)
        code = code.replace(f'StringToText("[Slay] {summary}s: " + APRG_{summary}Summary())',
                            f'StringExternal("{_MESSAGE_PREFIX}{summary}Summary") + APRG_{summary}Summary()')

    for literal, key in _MESSAGE_KEYS.items():
        code = code.replace(f'StringToText("{literal}")', f'StringExternal("{_MESSAGE_PREFIX}{key}")')
    code = code.replace(
        'StringToText("Slay: Zagara unavailable; deployed " + APRG_CommanderHeroDisplayName(heroType) + " instead.")',
        f'StringExternal("{_MESSAGE_PREFIX}ZagaraFallbackPrefix") + UnitTypeGetName(heroType) '
        f'+ StringExternal("{_MESSAGE_PREFIX}ZagaraFallbackSuffix")',
    )
    return code.encode("utf-8")
