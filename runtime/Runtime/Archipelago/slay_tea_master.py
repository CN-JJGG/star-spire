"""Tea Master mission effects. Decisions live in the normal event ledger."""
def active_flags(s,ctx):
    from slay_events import effect_history
    active={row.get('id') for row in effect_history(s,ctx) if row.get('lifetime')=='temporary' and int(row.get('remaining',0))>0}
    return int('tea_arms' in active),int('tea_bitter' in active)

def native_flags(s,ctx,mid):
    from slay_gear_rules import mission_snapshot
    snap=mission_snapshot(s,ctx,mid)
    if snap is not None:
        if 'tea_master_flags' not in snap:snap['tea_master_flags']=list(active_flags(s,ctx))
        return tuple(int(bool(v)) for v in snap['tea_master_flags'])
    return active_flags(s,ctx)
