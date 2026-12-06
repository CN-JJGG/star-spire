"""session() 的动作表：action -> handler(env, payload)。

处理器经 env.emit 直接发帧（与原实现逐字一致）；返回值可留空，session.py
会把返回的帧（若有）再写进 stdout。
"""
from . import battle, console, events, facility, inventory, practice, route, saves, settings, shop

_HANDLERS = {
    "set_free_select": route.set_free_select,
    "sector": route.sector,
    "refresh": route.refresh,
    "reward": events.reward,
    "event_detail": events.event_detail,
    "effects": events.effects,
    "briefing": saves.briefing,
    "close": console.close,
    "console": console.console,
    "save_prompt": saves.save,
    "save_slot": saves.save,
    "primal_close": facility.primal_close,
    "primal_open": facility.primal,
    "primal_edit": facility.primal,
    "mengsk_fiscal": facility.mengsk,
    "mengsk_slider": facility.mengsk,
    "mengsk_policy": facility.mengsk,
    "mengsk_slot": facility.mengsk,
    "facility": facility.facility,
    "facility_buy": facility.facility,
    "allocate": facility.facility,
    "bounty_accept": facility.bounty,
    "bounty_cancel": facility.bounty,
    "bounty_refresh": facility.bounty,
    "developer_shop": shop.developer,
    "developer_buy": shop.developer,
    "shop": shop.shop,
    "buy": shop.shop,
    "lock_tech": shop.shop,
    "reroll_shop": shop.shop,
    "shop_service": shop.shop,
    "inventory": inventory.inventory,
    "use_material": inventory.inventory,
    "discard_material": inventory.inventory,
    "salvage": inventory.salvage,
    "practice": practice.practice,
    "stored": inventory.stored,
    "collect": inventory.stored,
    "set_language": settings.set_language,
    "set_developer_mode": settings.set_developer_mode,
    "set_developer_events": settings.set_developer_events,
    "set_developer_skip_battles": settings.set_developer_skip_battles,
}


def dispatch(action, payload):
    """返回处理该 action 的函数；房间流程（含未知动作）统一落到 battle.room。"""
    return _HANDLERS.get(action if isinstance(action, str) else None, battle.room)
