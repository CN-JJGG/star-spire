
"""帧样本的公共形状助手：只做数值计算，键名照 Archipelago 的构造点。"""

STAF = "基线源代码/Archipelago/session.py"
RVT = "基线源代码/Archipelago/route_view.py"
SHP = "基线源代码/Archipelago/shop.py"
FCT = "基线源代码/Archipelago/facility.py"
PRC = "基线源代码/Archipelago/primal_chamber.py"
INV = "基线源代码/Archipelago/inventory.py"
RWD = "基线源代码/Archipelago/rewards.py"
ECP = "基线源代码/Archipelago/event_copy.py"
SPC = "基线源代码/Archipelago/supply_cache.py"
MSC = "基线源代码/Backend/slay_mengsk_statecraft.py"
MBF = "基线源代码/Backend/slay_mission_briefing.py"
EVT = "_素材库/Runtime/Archipelago/slay_events.py"
CMDR = "基线源代码/Backend/slay_commanders.py"
BNT = "基线源代码/Backend/slay_raynor_bounty.py"
DHK = "基线源代码/Backend/slay_dehaka_genetics.py"
GW = "基线源代码/Desktop/BridgeWindow.xaml.cs"
EFF = "基线源代码/Desktop/BattleUI/effects.py"
DMC = "基线源代码/Desktop/MengskStatecraft.cs"


def icon(name):
    return "/assets/icons/" + name


def visuals(quality=2, name="btn-upgrade-terran-infantryweaponslevel1.png"):
    """inventory.item_visuals — inventory.py:6-10。"""
    return dict(quality=quality, icon=icon(name))


def card_fields(quality=3, rarity="稀有", color="7ACEEA", group="人族单位",
                icon_name="btn-upgrade-terran-infantryweaponslevel1.png"):
    """rewards.card_fields — rewards.py:8-14。"""
    return dict(icon=icon(icon_name), quality=quality, rarity=rarity, color=color, group=group)


def quote_row(name, description, price, eligible, status, token, quality, icon_name):
    """facility.py:82-87。"""
    return dict(name=name, description=description, price=price, eligible=eligible,
                status=status, token=token, **visuals(quality, icon_name))
