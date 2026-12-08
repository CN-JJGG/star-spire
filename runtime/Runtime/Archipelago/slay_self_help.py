"""Self-Help Guide: persisted per-unit bonuses, frozen per mission."""
import random
from collections import Counter
STATS={'damage':(1,'damage','伤害'),'health':(2,'maximum life','生命值'),'speed':(3,'attack speed','攻击速度')}
HEROES={'hero:kerrigan':('Kerrigan','凯瑞甘'),'hero:nova':('Nova','诺娃'),'hero:tychus':('Tychus','泰凯斯'),'hero:tosh':('Tosh','托什')}

def targets(s,ctx):
    from slay_relic_expansion import units
    from slay_gear_rules import owned_relic
    pool={n for n in units(s,ctx) if n not in {'Kerrigan',"Kerrigan's Cocoon",'Nova','Tychus'} and n not in s.DEFENSIVE_STRUCTURE_ITEMS}
    if s._progression_owned(ctx,s.KERRIGAN_UNLOCK):pool.add('hero:kerrigan')
    if s._progression_owned(ctx,s.NOVA_UNLOCK):
        pool.add('hero:nova')
        if s.purchased_count(ctx,s.NOVA_BOYFRIEND)>0:pool.add('hero:tosh')
    if owned_relic(s,ctx,'tychus'):pool.add('hero:tychus')
    return sorted(pool)

def reference(s,target):
    return {'hero:kerrigan':s.KERRIGAN_UNLOCK,'hero:nova':s.NOVA_UNLOCK,'hero:tychus':'relic::tychus','hero:tosh':s.NOVA_BOYFRIEND}.get(target,target)

def name(s,target,zh=True):
    from slay_zhcn import tr
    if target in HEROES:return HEROES[target][int(zh)]
    title=s.shop_entry_display_name(target)
    return tr(title) if zh else title

def apply(s,ctx,record,option):
    stats=[]
    if option.get('unit_bonus') in STATS:stats.append(option['unit_bonus'])
    for st in option.get('unit_bonuses',()):
        if st in STATS and st not in stats:stats.append(st)
    for st in option.get('unit_fallback_bonuses',()):
        if st in STATS and st not in stats:stats.append(st)
    if not stats:return
    pool=targets(s,ctx)
    if not pool:raise ValueError('No owned unit or hero available')
    target=option.get('bonus_target')
    if target not in pool:
        target=random.Random(f"{ctx.slay_config.get('run_seed')}:self-help:{record['key']}:{option['id']}").choice(pool)
    option['bonus_target']=target
    effects=list(option.get('effects',[]))
    for stat in stats:
        en,zh=STATS[stat][1:]
        effects.append(dict(id='self_help',stat=stat,target=target,affects_battle=True,lifetime='permanent',description={
            'enUS':name(s,target,False)+': permanent +20% '+en+'.',
            'zhCN':name(s,target,True)+'的'+zh+'永久提高20%。'}))
    option['effects']=effects

def native_commands(s,ctx,mid):
    from slay_events import effect_history
    from slay_gear_rules import mission_snapshot
    from slay_relic_expansion import native_types
    snap=mission_snapshot(s,ctx,mid)
    if snap is not None and 'self_help_bonuses' in snap:rows=snap['self_help_bonuses']
    else:
        rows=[dict(target=r['target'],stat=r['stat']) for r in effect_history(s,ctx) if r.get('id')=='self_help' and r.get('stat') in STATS]
        if snap is not None:snap['self_help_bonuses']=rows
    commands=[]
    for (target,stat),count in sorted(Counter((r['target'],r['stat']) for r in rows).items()):
        if target=='hero:kerrigan':types=['AP_K5Kerrigan','AP_K5KerriganBurrowed','AP_K5KerriganPsiStrike','K5Kerrigan','K5KerriganBurrowed','K5KerriganPsiStrike']
        elif target=='hero:nova':types=['AP_NovaHero','NovaHero','NovaCoop','AP_NovaCoop']
        elif target=='hero:tychus':types=['TychusCommando','AP_TychusCommando']
        elif target=='hero:tosh':types=['APRogueNovaTosh']
        else:types=native_types(target)
        prefix=f'?SlayGuide {STATS[stat][0]} {count}';packet=prefix
        for link in sorted(set(types)):
            if len((packet+' '+link).encode('utf-8'))>210:
                if packet!=prefix:commands.append(packet)
                packet=prefix
            packet+=' '+link
        if packet!=prefix:commands.append(packet)
    return commands
