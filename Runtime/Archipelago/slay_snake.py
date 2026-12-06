"""Snake bargain: permanent enemies and an event-exclusive relic."""
def native_commands(s,ctx,mid):
    from slay_events import effect_history
    from slay_gear_rules import mission_snapshot,sources
    snap=mission_snapshot(s,ctx,mid)
    if snap is not None and 'snake_flags' in snap:count,bite=snap['snake_flags']
    else:
        count=sum(int(r.get('count',1)) for r in effect_history(s,ctx) if r.get('id')=='snake_enemy' and (r.get('lifetime')!='temporary' or int(r.get('remaining',0))>0))
        entries=snap['sources'] if snap else sources(s,ctx,mid)
        bite=int(any(e['name']=='relic::snake_bite' for e in entries))
        if snap is not None:snap['snake_flags']=[count,bite]
    return [f'?SlaySnake {int(count)} {int(bite)}'] if count or bite else []
