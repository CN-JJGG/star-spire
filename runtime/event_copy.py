"""Formatting shared by the desktop encounter choices and their item links."""
import re
# kivy.utils.escape_markup 的本地等价实现（Web 端 scene.ts 按这三个转义还原）
def escape_markup(text):return text.replace('&','&amp;').replace('[','&bl;').replace(']','&br;')
GREEN='94D8B6';RED='EF8580';COST='E9C987';BLUE='7ACEEA';LIME='C4D96C'

def link(text,key,color=GREEN):return '[ref='+key+'][color='+color+'][u]'+escape_markup(text)+'[/u][/color][/ref]'

def _item_link(s,name,default_color=GREEN):
    from slay_zhcn import tr
    title=tr(s.shop_entry_display_name(name))
    color=LIME if str(name).startswith('relic::') else GREEN if str(name).startswith('potion::') else default_color
    return link(title,'item:'+name,color)

def option_markup(option,ctx=None,*,upkeep=0):
    from slay_events import upkeep_text
    text=_option_markup(option,ctx)
    fee=upkeep_text(option,upkeep)
    return text+('\n[color='+RED+']'+fee+'[/color]' if fee else '')

def _option_markup(option,ctx):
    from slay_events import lang,effect
    from worlds.sc2 import slay_the_starcraft as s
    from slay_zhcn import tr
    if option.get('reward_items'):
        def item(n):return link(tr(s.shop_entry_display_name(n)),'item:'+n,BLUE if n in option.get('units',[]) or n in option.get('requires_units',[]) else GREEN)
        units=option.get('units',[]);techs=[n for n in option['reward_items'] if n not in units]
        lines=[lang('Units: ','获得单位：')+'，'.join(item(n) for n in units)]
        if techs:lines.append(lang('Technologies: ','单位科技：')+'，'.join(item(n) for n in techs))
        if option.get('requires_units'):lines.append(lang('Requires: ','需要：')+'，'.join(item(n) for n in option['requires_units']))
        if ctx is not None:
            _,duplicates,credits=__import__('slay_event_rewards').preview(s,ctx,option)
            if duplicates:lines.append('[color='+COST+']'+lang('Owned rewards: +','已有奖励折算：+')+str(credits)+lang(' credits','军费')+'[/color]')
        return '\n'.join(lines)
    if any(e.get('id')=='snake_enemy' for e in option.get('effects',[])) and option.get('gain'):
        gain=option['gain']
        return '[color='+COST+']'+lang(f'Gain {gain} credits',f'获得 {gain} 军费')+'[/color]\n'+lang('Enemies: ','敌人：')+'[color='+RED+']'+lang('permanent +5% life, damage and armor.','生命值、伤害、护甲永久+5%。')+'[/color]'
    if option.get('event_relic')=='snake_bite':
        return lang('Gain event relic: ','获得事件遗物：')+link(lang('Snake Bite!?','蛇咬!?'),'item:relic::snake_bite',LIME)+'\n'+lang('Select All Army also selects workers.','选择所有部队也会选中工人。')+'\n[color='+GREEN+']'+lang('Your units: +5% attack speed, +15% damage.','你的单位：攻击速度+5%，伤害+15%。')+'[/color]'

    lines=[]
    cost=int(option.get('cost',0))
    if cost:lines.append(lang('Pay ','支付 ')+'[color='+COST+']'+str(cost)+lang(' credits',' 军费')+'[/color]')
    if option.get('optional_cost'):
        lines.append(lang(f"Pay {option['optional_cost']} credits (or enemy mutation if short)",f"支付 ")+'[color='+COST+']'+str(option['optional_cost'])+lang(' credits',' 军费')+'[/color]'+lang(' (else enemy mutation next battle)','（不足则下场战斗敌方附加 1 个突变）'))
    if option.get('debt'):
        lines.append('[color='+RED+']'+lang(f"Debt: forfeit {option['debt']} future credits",f"背负债务：后续收入扣还 {option['debt']} 军费")+'[/color]')
    if option.get('discard_locked_unit'):
        t=option.get('discard_target')
        unit_str=_item_link(s,t,BLUE) if t else lang('1 random unit','1 个随机单位')
        lines.append('[color='+RED+']'+lang('Remove unit: ','从你的部队中移除：')+'[/color]'+unit_str)
    if option.get('discard'):
        names={'unit':('unit','单位'),'upgrade':('technology','科技'),'potion':('consumable','消耗品'),'relic':('relic','遗物')}
        en,zh=names[option['discard']]
        lines.append('[color='+RED+']'+lang('Lose 1 random '+en,'随机失去 1 项'+zh)+'[/color]')
        if option.get('lost_name'):
            from slay_adventure_gear import POTION,RELIC
            nm=({'potion':POTION,'relic':RELIC}.get(option['discard'],'')+option['lost_name'])
            lines.append(lang('Lost: ','已失去：')+_item_link(s,nm,RED))
    if option.get('discard_any'):
        lines.append('[color='+RED+']'+lang('Lose 1 random technology or consumable','随机失去 1 项科技或消耗品')+'[/color]')
        if option.get('lost_name'):
            from slay_adventure_gear import POTION,RELIC
            nm=({'potion':POTION,'relic':RELIC}.get(option.get('lost_kind'),'')+option['lost_name'])
            lines.append(lang('Lost: ','已失去：')+_item_link(s,nm,RED))
    if option.get('reroll_option'):
        lines.append('[color='+GREEN+']'+lang('Rerolls the target unit in Sprint Across','重新随机上方【跨越】锁定的单位')+'[/color]')
    gain=int(option.get('actual_gain',option.get('gain',0)) if option.get('resolved') else option.get('gain',0))
    if gain:lines.append('[color='+COST+']'+lang(f'Gain {gain} credits',f'获得 {gain} 军费')+'[/color]')
    if option.get('event_relic'):
        rkey='relic::'+option['event_relic']
        lines.append(lang('Gain event relic: ','获得事件遗物：')+_item_link(s,rkey,LIME))
        desc=tr(s.shop_entry_description(rkey))
        if desc:lines.append('[color='+GREEN+']'+escape_markup(desc.splitlines()[0])+'[/color]')
    elif option.get('event_relic_pool'):
        lines.append('[color='+GREEN+']'+lang('Gain 1 exclusive Doll Relic','获得 1 件随机玩偶室专属遗物')+'[/color]')
    if option.get('items'):
        lines.append(lang('Gain consumables: ','获得消耗品：')+'，'.join(_item_link(s,x,GREEN) for x in option['items']))
    elif option.get('item'):
        lbl=lang('Gain unit: ','获得单位：') if option.get('reward')=='unit' else lang('Gain: ','获得：')
        col=BLUE if option.get('reward')=='unit' else GREEN
        lines.append(lbl+_item_link(s,option['item'],col))
    if option.get('unit_fallback_item'):
        lines.append('[color='+COST+']'+lang('Unit pool exhausted → Tech: ','单位池已抽空 → 改发科技：')+'[/color]'+_item_link(s,option['unit_fallback_item'],GREEN))
    elif option.get('unit_fallback_bonuses'):
        lines.append('[color='+COST+']'+lang('Unit pool exhausted → Owned unit +20% damage & life','单位池已抽空 → 随机已拥有单位永久 +20% 伤害与生命')+'[/color]')
    elif option.get('unit_fallback_credits'):
        lines.append('[color='+COST+']'+lang(f"Unit pool exhausted → +{option['unit_fallback_credits']} credits",f"单位池已抽空 → 改发 +{option['unit_fallback_credits']} 军费")+'[/color]')
    if option.get('reward_fallback_credits'):
        lines.append('[color='+COST+']'+lang(f"Fallback: +{option['reward_fallback_credits']} credits",f"折算军费：+{option['reward_fallback_credits']} 军费")+'[/color]')
    elif option.get('potion_overflow_credits'):
        lines.append('[color='+COST+']'+lang(f"If 6 slots full: +{option['potion_overflow_credits']} credits each",f"（若 6 格已满，每罐折算 +{option['potion_overflow_credits']} 军费）")+'[/color]')
    for ex in option.get('resolved_extra_rewards',()):
        if ex.get('item'):lines.append(lang('Also gain: ','额外获得：')+_item_link(s,ex['item'],GREEN))
        elif ex.get('credits'):lines.append('[color='+COST+']'+lang(f"Also +{ex['credits']} credits",f"额外获得 +{ex['credits']} 军费")+'[/color]')
    if option.get('unit_bonus') or option.get('unit_bonuses'):
        from slay_self_help import STATS,name,reference
        stats=([option['unit_bonus']] if option.get('unit_bonus') else [])+list(option.get('unit_bonuses',()))
        target=option.get('bonus_target')
        subject=link(name(s,target),'item:'+reference(s,target),BLUE) if target else lang('One random owned unit/hero','随机一个已拥有单位／英雄')
        stat_en=' & '.join(STATS[st][1] for st in stats if st in STATS)
        stat_zh='与'.join(STATS[st][2] for st in stats if st in STATS)
        lines.append(subject+' · [color='+GREEN+']'+lang('Permanent +20% '+stat_en,'永久 +20% '+stat_zh)+'[/color]')
    for entry in option.get('effects',[]):
        eid=entry.get('id');dur=int(entry.get('duration',1))
        if eid=='tea_arms':
            span=lang(f'next {dur} battles',f'下 {dur} 场战斗')
            lines.append(lang('Start of '+span+': gain ',span+'开始时获得所有类型的')+link(lang('+1 weapons & defenses','一攻一防一盾升级'),'tea-arms'))
        elif eid=='tea_bitter':
            lines.append('[color='+RED+']'+lang('Next battle: your units deal 8% less damage','下一场战斗：我方所有单位伤害 -8%')+'[/color]')
        elif eid=='event_mutations' or eid=='snake_enemy':
            desc=entry.get('description',{});txt=lang(desc.get('enUS',''),desc.get('zhCN','')) if isinstance(desc,dict) else str(desc)
            lines.append('[color='+RED+']'+escape_markup(txt)+'[/color]')
        else:
            desc=entry.get('description',{});txt=lang(desc.get('enUS',''),desc.get('zhCN','')) if isinstance(desc,dict) else str(desc)
            lines.append('[color='+GREEN+']'+escape_markup(txt)+'[/color]')
    if not lines:
        return escape_markup(effect(option))
    return '\n'.join(lines)

UNIT_LINKS={'巨像':'Colossus','破坏者':'Ravager','火蝠':'Firebat','恶魔犬':'Devil Dogs','蟑螂':'Roach'}
COLORS={'巨大的蛇形生物':('EF8580',True),'嚯嚯嚯':('C4D96C',True),'最幸福的人生当然就是F2A':('E9C987',False),'值～得':('E9C987',False),'嘶……嘶～嘶……':('C4D96C',True),'金币':('E9C987',False),'军费':('E9C987',False),'震惊':('EF8580',True),'可怕':('EF8580',True),'非常失望':('EF8580',True),'咬了你一口':('EF8580',True),'一些东西':('C4D96C',False),'《征服科普卢的3种最佳方法》':('E9C987',False),'血迹斑斑':('EF8580',True),'非常可疑':('EF8580',True),'埃蒙的教徒们':('B59AE9',False),'尖尖的脑袋':('E9C987',False),'指挥官强大':('E9C987',False),'低得多的价格':('94D8B6',False),'防御入门':('E9C987',False),'塔修到对面脸上':('EF8580',True),'引人入胜':('E9C987',False),'进攻F2A':('E9C987',False),'防御F2A':('E9C987',False),'总之F2A':('EF8580',True),'沾满了血':('EF8580',True),'穷凶极恶的虫群':('EF8580',True),'威猛剽悍的机械星灵战士':('E9C987',False),'并肩作战':('7ACEEA',False),'察觉败局':('EF8580',True),'四散而逃':('EF8580',True),'净化':('94D8B6',False),'扫地的技巧':('E9C987',False),'扫地':('E9C987',False),'轰炸技巧':('E9C987',False),'烧烤技巧':('E9C987',False),'这就是真传':('E9C987',False),'这就是太阳轰炸':('E9C987',False),'看好了！！':('EF8580',True),'有点废物':('EF8580',True),'砰咚':('EF8580',True),'和平':('94D8B6',False),'茶叶':('94D8B6',False),'高昂价格':('E9C987',False),'乳主之人':('EF8580',True),'很丑的杯子':('EF8580',True),'星灵':('7ACEEA',False),'很好':('E9C987',False),'炫耀':('E9C987',False),'建议':('94D8B6',False),'提议':('94D8B6',False)}


def narrative(text,event_id=None):
    merged=dict(COLORS)
    if event_id:
        from slay_events import EVENTS
        extra=EVENTS.get(event_id,{}).get('highlights',{})
        for k,v in extra.items():merged[k]=(str(v[0]),bool(v[1]))
    pattern="|".join(re.escape(k) for k in sorted(set(merged)|set(UNIT_LINKS),key=len,reverse=True))
    return re.sub(pattern,lambda m: ("[shake]" if merged[m[0]][1] else "")+"[color="+merged[m[0]][0]+"]"+m[0]+"[/color]"+("[/shake]" if merged[m[0]][1] else "") if m[0] in merged else link(m[0],"item:"+UNIT_LINKS[m[0]],"7ACEEA"),text)

def detail(s,ctx,key):
    from slay_zhcn import tr
    from inventory import item_visuals
    def linked(name, count):
        return dict(key="item:"+name,title=tr(s.shop_entry_display_name(name)),owned=bool(count),**item_visuals(s,name))
    if key.startswith("item:"):
        name=key[5:]
        from slay_features import display_related_tech
        related=display_related_tech(ctx,name) if name in s._item_table() and s.shop_category_for_item(name,ctx) in ("Terran Units","Zerg Units","Protoss Units","Terran Buildings","Zerg Buildings","Protoss Buildings","Mercenaries") else []
        return dict(key=key,title=tr(s.shop_entry_display_name(name)),description=tr(s.shop_entry_description(name)),
                    related=[linked(tech,count) for tech,count in related],**item_visuals(s,name))
    from slay_local_item_ids import RESEARCH_NAMES
    names=RESEARCH_NAMES
    return dict(key=key,title="一攻一防升级",description="指定战斗中，武器、护甲与护盾各额外提高一级，在开局已有等级上叠加。效果仅限指定战斗。",
                related=[linked(n,1) for n in names])
