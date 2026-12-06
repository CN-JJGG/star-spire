"""事件：详情、效果历史、奖励选择、初始馈赠与采购场景。

unavailable_reason 原本在 session() 里逐字重复了两份（事件选项不可用原因），
这里合并成一份；这是本次拆分里唯一的语义中性重构。
"""
from ..assets_url import asset_url, icons


def unavailable_reason(env, option):
    if env.events.option_available(env.rules,env.ctx,option):return ""
    from slay_event_rewards import missing_requirements
    from slay_events import loss_pool
    disc = option.get("discard")
    reason=("已拥有该遗物或未启用遗物" if option.get("event_relic") or option.get("event_relic_pool") else
            "暂无可失去科技" if disc=="upgrade" and not loss_pool(env.rules,env.ctx,"upgrade") else
            "暂无可用消耗品" if disc=="potion" and not loss_pool(env.rules,env.ctx,"potion") else
            "暂无可交换遗物" if disc=="relic" and not loss_pool(env.rules,env.ctx,"relic") else
            "暂无可移除单位" if (disc=="unit" or option.get("discard_locked_unit")) and not loss_pool(env.rules,env.ctx,"unit") else
            "暂无已拥有单位或英雄" if (option.get("unit_bonus") or option.get("unit_bonuses")) else
            "未拥有所需单位" if missing_requirements(env.rules,env.ctx,option) else "军费不足")
    return "\n[color=EF8580]"+reason+"[/color]"


def event_detail(env, payload):
    from event_copy import detail
    env.emit("event_detail",**icons(detail(env.rules,env.ctx,payload["key"])))


def effects(env, payload):
    env.emit("effects",rows=env.events.effect_history(env.rules,env.ctx))


def reward(env, payload):
    command = payload
    if env.running() or not env.rewards.submit(command.get("option")):
        env.emit("notice",message="奖励状态已变化，请重新选择。")
    next_reward=env.rewards.snapshot() if not env.running() else None
    if next_reward:env.emit("choices",**next_reward)
    else:env.report()


def gift_scene(env, mid, options):
    from slay_initial_relics import GIFT_TEXT
    choices=[]
    for option in options:
        relic=option.get("relic")
        choices.append(dict(id=option["id"],title=env.tr(option["title"]),
            description=env.gear.effect_description(env.rules,env.gear.RELIC+relic) if relic else "、".join(env.tr(env.rules.shop_entry_display_name(n)) for n in option.get("items",[])),
            icon=asset_url(env.gear.catalog_entry(env.gear.RELIC+relic).get("icon","")) if relic else ""))
    overmind=any(o['id'].startswith('overmind_') for o in options)
    if overmind:
        from slay_overmind import EVOLUTION
        for card in choices:
            if card['id']=='overmind_sequence':
                card['description']=EVOLUTION.get(env.ctx.slay_config.get('commander_id'),card['description'])
    ancient,story="ouros",GIFT_TEXT[1]
    if overmind:
        ancient,story="overmind","来吧，我的孩子。选择你的进化，让你的族群延续下去。"
    elif any(o["id"].startswith("tassadar_") for o in options):
        ancient,story="tassadar","我曾以为，最后一程只能独自走完。你身后还有并肩作战的人，指挥官。选一份馈赠，带他们穿过虚空。"
    elif any(o["id"]=="ouros_finale" for o in options):
        story="我们又见面了，年轻人。初见时，我让你从三件宝贝里挑一件。如今再看，你最珍贵的东西早已随你走到了这里。前方就是旅程的终点。去吧，让埃蒙看看，是谁走完了这条路。"
    # 页头军费：Kivy 的 event_shell 读 ctx 实时值，这里同源取 rules.credits（session.py:316）。
    env.emit("choices",mission=mid,credits=env.rules.credits(env.ctx),title="初始馈赠",scene="gift",ancient=ancient,story=story,options=choices)


def gift_catalog(env, mid, page=0):
    selected=env.gear.gift_choice_items(env.rules,env.ctx,mid)
    pool=sorted(set(env.gear.reward_pool(env.rules,env.ctx))-set(selected),key=lambda n:env.tr(env.rules.shop_entry_display_name(n)))
    from rewards import card_fields
    from slay_balance import unit
    pages=max(1,(len(pool)+2)//3)
    page=max(0,min(page,pages-1))
    options=[dict(id="take:"+name,title=env.tr(env.rules.shop_entry_display_name(name)),
                  description=env.tr(env.rules.shop_entry_description(name)),unit=unit(env.rules,name),
                  **card_fields(env.rules,env.ctx,name)) for name in pool[page*3:page*3+3]]
    navigation=[dict(id=f"page:{target}",title=label) for target,label in
                ((page-1,"上一页"),(page+1,"下一页")) if 0<=target<pages]
    env.emit("choices",mission=mid,credits=env.rules.credits(env.ctx),title=f"阶层馈赠　已领取 {len(selected)}/3　　第 {page+1}/{pages} 页",
             layout="cards",unit=False,options=options,navigation=navigation,command="catalog")
