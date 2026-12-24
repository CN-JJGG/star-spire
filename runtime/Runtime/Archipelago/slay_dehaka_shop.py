"""Dehaka's immediately available skill shop; XP remains a mission mechanic."""
from slay_dehaka_locale import L, F, localized, english
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json,random

ROOT=Path(__file__).resolve().parent
PREFIX='dehaka_skill::'
TRACK='Dehaka'

@lru_cache(maxsize=1)
def catalog():
    return json.loads((ROOT/'slay_dehaka_skills.json').read_text('utf-8'))

def rows():return {PREFIX+row['short']:row for row in catalog()['skills']}

def counts(s,ctx):
    purchases=s.state(ctx).get('purchases',{}) if s.state_ready(ctx) else {}
    return {row['short']:min(row['max_purchase_level'],max(0,int(purchases.get(name,0)))) for name,row in rows().items()}

def packed_counts(values):
    packed=0
    for n,row in enumerate(catalog()['skills']):
        value=min(row['max_purchase_level'],max(0,int(values.get(row['short'],0))))
        packed|=value<<(3*n)
    return packed

def install(s):
    if getattr(s,'_dehaka_skill_shop_installed',False):return
    s._dehaka_skill_shop_installed=True
    import slay_dehaka_genetics as genetics
    from slay_expedition import lang
    from worlds.sc2.item import ItemData,ZergItemType
    from worlds.sc2.mission_tables import SC2Race
    skill_rows=rows();table=dict(s._item_table())
    for name,row in skill_rows.items():table[name]=ItemData(None,ZergItemType.Mutation_1,-1,SC2Race.ZERG,quantity=row['max_purchase_level'])
    s._item_table=lru_cache(maxsize=1)(lambda:table)
    __import__('slay_zhcn').register_translations({TRACK:'德哈卡',**{row['name_en']:row['name'] for row in skill_rows.values()}})
    if TRACK not in s.SHOP_CATEGORY_ORDER:s.SHOP_CATEGORY_ORDER=tuple(s.SHOP_CATEGORY_ORDER)+(TRACK,)
    old_name,old_desc,old_icon=s.shop_entry_display_name,s.shop_entry_description,s.shop_entry_icon
    s.shop_entry_display_name=lambda n:lang(skill_rows[n]['name_en'],skill_rows[n]['name']) if n in skill_rows else old_name(n)
    s.shop_entry_description=lambda n:localized(skill_rows[n])['description'] if n in skill_rows else old_desc(n)
    def icon(n):
        if n not in skill_rows:return old_icon(n)
        return str(ROOT/'slay_assets/icons'/skill_rows[n]['icon'])
    s.shop_entry_icon=icon
    old_category=s.shop_category_for_item
    s.shop_category_for_item=lambda n,*a,**kw:TRACK if n in skill_rows else old_category(n,*a,**kw)
    old_price=s._price_for_item_before_track_discount
    def base_price(n,ctx=None):
        if n not in skill_rows:return old_price(n,ctx)
        row=skill_rows[n];base=__import__('slay_balance').tech_prices(ctx)[row['display_quality']-1]
        return s._same_shop_50_percent_price(base,s._shop_cycle_purchase_count(ctx,n) if ctx else 0)
    s._price_for_item_before_track_discount=base_price
    old_allowed,old_shop_allowed=genetics.allowed_for_config,genetics.shop_allowed
    def cfg_allowed(host,cfg,n):
        if n in skill_rows:return cfg.get('game_mode') in ('expedition','adventure') and cfg.get('commander_mode') and cfg.get('commander_id')=='dehaka'
        return old_allowed(host,cfg,n)
    genetics.allowed_for_config=cfg_allowed
    genetics.shop_allowed=lambda host,cfg,n:cfg_allowed(host,cfg,n) if n in skill_rows else old_shop_allowed(host,cfg,n)
    old_can=s.can_buy_shop_item
    def can(ctx,n,*a,**kw):
        if n not in skill_rows:return old_can(ctx,n,*a,**kw)
        if not genetics.enabled(ctx) or not s.state_ready(ctx):return False
        from slay_adventure_shop import remaining
        if not getattr(ctx,'_slay_building_stock',False) and not __import__('slay_developer_mode').enabled(ctx) and remaining(s,ctx)<=0:return False
        return counts(s,ctx)[skill_rows[n]['short']]<skill_rows[n]['max_purchase_level']
    s.can_buy_shop_item=can
    old_eligible=s._eligible_to_buy
    s._eligible_to_buy=lambda ctx,n:can(ctx,n) if n in skill_rows else old_eligible(ctx,n)
    old_candidates=s.shop_candidates
    def candidates(ctx,*a,**kw):
        result=list(old_candidates(ctx,*a,**kw))
        if genetics.enabled(ctx):result.extend(n for n in skill_rows if n not in result and can(ctx,n))
        return result
    s.shop_candidates=candidates
    old_stock=s.shop_stock
    def stock(ctx):
        result=[n for n in old_stock(ctx) if n not in skill_rows]
        if genetics.enabled(ctx) and s.state_ready(ctx):
            from slay_shop_stock import sample,stock_scope
            rng=random.Random(f"{ctx.slay_config.get('run_seed')}:dehaka-skills:{s.victory_count(ctx)}:{s.state(ctx).get('shop_reroll_nonce',0)}")
            with stock_scope(ctx):
                offers=genetics.fixed_shop_offers(s,ctx,'skills',lambda:sample(rng,[n for n in skill_rows if can(ctx,n)],3))
                result+=[n for n in offers if n in skill_rows and can(ctx,n)]
        return result
    s.shop_stock=stock
    old_purchase=s.purchase
    def purchase(ctx,n,**kw):
        if n not in skill_rows:return old_purchase(ctx,n,**kw)
        if not can(ctx,n):return False,L('该技能已满级，或当前无法购买。')
        price=int(s.price_for_item(n,ctx))
        if __import__("slay_mengsk_statecraft").spending_power(s, ctx) < price:return False,F('需要 {0} 军费。', price)
        from slay_expedition import transaction
        from slay_adventure_shop import economy
        def action():
            if not can(ctx,n):return False,L('该技能已满级。')
            st=s.state(ctx);p=st.setdefault('purchases',{});p[n]=int(p.get(n,0))+1
            st['spent']=int(st.get('spent',0))+price
            cycle=st.setdefault('shop_cycle_purchases',{});cycle[n]=int(cycle.get(n,0))+1
            allowance=economy(s,ctx);allowance['bought']=int(allowance.get('bought',0))+1
            from slay_performance import invalidate
            invalidate(ctx)
            row=skill_rows[n];rank=row['default_rank']+p[n]
            return True,s.shop_entry_display_name(n)+(F('：{0}级', rank) if row['max_rank']>1 else L('已解锁'))
        return transaction(s,ctx,action)
    s.purchase=purchase
    old_render=s.shop_render_states
    def render(ctx,names,*a,**kw):
        result=old_render(ctx,names,*a,**kw)
        if genetics.enabled(ctx):
            owned=counts(s,ctx)
            for n in names:
                if n in skill_rows:result[n]=(owned[skill_rows[n]['short']],can(ctx,n),int(s.price_for_item(n,ctx)))
        return result
    s.shop_render_states=render
    old_progressive=s._is_stackable_progressive_item
    s._is_stackable_progressive_item=lambda n:n in skill_rows and skill_rows[n]['max_purchase_level']>1 or old_progressive(n)
    old_inventory=s.inventory_rows
    def inventory(ctx):
        result=old_inventory(ctx)
        if not genetics.enabled(ctx):return result
        owned=counts(s,ctx);seen={row.get('canonical_name'):row for row in result}
        for n,row in skill_rows.items():
            count=owned[row['short']]
            if not count:continue
            values=dict(id=n,canonical_name=n,name=s.shop_entry_display_name(n),description=s.shop_entry_description(n),icon=icon(n),count=count,
                ap_count=0,shop_count=count,total=count,race='Zerg',category='Upgrades & Abilities',section=TRACK,type='Mutation')
            if n in seen:seen[n].update(values)
            else:result.append(values)
        return result
    s.inventory_rows=inventory
    __import__('slay_dehaka_management').install(s)

