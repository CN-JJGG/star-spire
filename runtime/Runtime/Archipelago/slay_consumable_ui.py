"""Shared detail-page action, styled by the existing UI controls."""

def discard_control(manager,name,index=None,storage=None,on_success=None):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_consumable_actions import owned_selection,discard_owned
    from slay_command_ui import control
    from slay_expedition import lang
    selection,reason=owned_selection(s,manager.ctx,name,index=index,storage=storage)
    if selection is None:return None
    def blocked_text(reason):
        if reason=='sent':return lang('Sent to current battle','已发往当前战斗')
        if reason=='battle':return lang('Cannot discard during battle','战斗中不可丢弃')
        return lang('Inventory changed; reopen details','库存已变化，请重新打开详情')
    def discard(widget):
        ok,reason=discard_owned(s,manager.ctx,selection)
        if not ok:
            widget.text=blocked_text(reason)
            widget.disabled=True
            return
        widget.disabled=True
        widget.text=lang('Discarded 1','已丢弃1份')
        manager.slay_gear_signature=None
        invalidate=getattr(manager,'_slay_invalidate_shop_cache',None)
        if invalidate:invalidate()
        if on_success:on_success()
    button=control(blocked_text(reason) if reason else lang('Discard 1','丢弃1份'),discard)
    button.disabled=bool(reason)
    button.slay_discard_selection=selection
    return button
