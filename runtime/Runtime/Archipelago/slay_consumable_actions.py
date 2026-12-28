"""Discard one owned consumable without altering purchases or battle shipments."""
from dataclasses import dataclass


@dataclass(frozen=True)
class OwnedConsumable:
    storage: str
    index: int
    effect: str
    instances: tuple
    slots: tuple
    serial: int
    run: tuple


def _run(s,ctx):
    config=getattr(ctx,'slay_config',{})
    return (config.get('run_id'),config.get('run_seed'),int(s.test_potion_run_token(ctx)))


def _slots(data):
    return tuple((row.get('effect'),int(row.get('serial',0))) for row in data.get('combat_slots',[]))


def _data(s,ctx,storage):
    from slay_adventure_gear import gear
    if storage=='support':
        # Acknowledged uses settle through the existing authoritative Bank path.
        from slay_battle_potions import native_slots
        native_slots(s,ctx)
    return gear(s,ctx)


def _serial(data,index):
    effect=data['support'][index]
    occurrence=data['support'][:index+1].count(effect)-1
    matches=[serial for name,serial in _slots(data) if name==effect]
    return matches[occurrence] if occurrence<len(matches) else 0


def _battle_active(ctx):
    if getattr(ctx,'slay_game_active',False):return True
    # The launch flag can clear during cancellation while its BotAI socket is
    # still in a live game. game_running alone remains stale after game exit.
    bot=getattr(ctx,'last_bot',None)
    client=getattr(bot,'_client',None)
    websocket=getattr(client,'_ws',None)
    return bool(client is not None and getattr(client,'in_game',False) and
                websocket is not None and not getattr(websocket,'closed',True))


def _shipment_reason(s,ctx,data,serial):
    if not _battle_active(ctx):return ''
    snapshot=getattr(ctx,'_slay_live_consumable_snapshot',None)
    bot=getattr(ctx,'last_bot',None)
    # Before the first live packet, initial handshakes can already contain
    # slots. An absent/stale packet is not proof that a current slot is unsent.
    valid=isinstance(snapshot,(tuple,list)) and len(snapshot)>=14
    try:
        valid=valid and int(snapshot[1])==int(s.test_potion_run_token(ctx)) and (bot is None or snapshot[0]==id(bot))
        if valid and serial in {int(snapshot[i]) for i in range(3,len(snapshot),2) if int(snapshot[i-1])>0 and int(snapshot[i])>0}:return 'sent'
    except (TypeError,ValueError):pass
    # BotAI snapshots slots before awaiting chat_send and records the snapshot
    # afterwards. A current slot can therefore be in flight even when absent
    # from the last completed packet. Keep it until the actual battle exits.
    return 'battle' if serial in {value for effect,value in _slots(data)} else ''


def owned_selection(s,ctx,name,index=None,storage=None):
    """Freeze the clicked instance; aggregate details choose one unsent copy."""
    from slay_adventure_gear import enabled
    from slay_battle_potions import is_combat
    if not str(name).startswith('potion::') or not s.state_ready(ctx) or not enabled(ctx):return None,'unowned'
    effect=name[8:]
    storage=storage or ('support' if is_combat(effect) else 'potions')
    if storage not in ('potions','support'):return None,'unowned'
    data=_data(s,ctx,storage);values=data.get(storage,[])
    indices=[index] if index is not None else [i for i,value in enumerate(values) if value==effect]
    candidates=[]
    for i in indices:
        if not isinstance(i,int) or not 0<=i<len(values) or values[i]!=effect:continue
        serial=_serial(data,i) if storage=='support' else 0
        token=OwnedConsumable(storage,i,effect,tuple(values),_slots(data) if storage=='support' else (),serial,_run(s,ctx))
        reason=_shipment_reason(s,ctx,data,serial) if storage=='support' else ''
        candidates.append((token,reason))
        if not reason:return token,''
    return candidates[0] if candidates else (None,'unowned')


def discard_owned(s,ctx,selection):
    """Remove exactly one unchanged selected instance in the normal transaction."""
    from slay_expedition import transaction
    if not isinstance(selection,OwnedConsumable) or not s.state_ready(ctx):return False,'stale'
    def action():
        data=_data(s,ctx,selection.storage);values=data.get(selection.storage,[])
        if (_run(s,ctx)!=selection.run or tuple(values)!=selection.instances or
                not 0<=selection.index<len(values) or values[selection.index]!=selection.effect or
                selection.storage=='support' and _slots(data)!=selection.slots):return False,'stale'
        reason=_shipment_reason(s,ctx,data,selection.serial) if selection.storage=='support' else ''
        if reason:return False,reason
        values.pop(selection.index)
        if selection.storage=='support' and selection.serial:
            slots=data.get('combat_slots',[])
            slot_index=next((i for i,row in enumerate(slots) if row.get('effect')==selection.effect and int(row.get('serial',0))==selection.serial),None)
            if slot_index is not None:slots.pop(slot_index)
        if selection.storage=='support':
            __import__('slay_relic_shop50').discarded_support(s,ctx)
        return True,''
    return transaction(s,ctx,action)
