"""Dehaka's fixed evolution-management service, separate from physical items."""
from pathlib import Path

ITEM='dehaka_management::organ_capacity'
TRACK='Evolution Management'
ROOT=Path(__file__).resolve().parent

def install(s):
    if getattr(s,'_dehaka_management_installed',False):return
    s._dehaka_management_installed=True
    import slay_dehaka_genetics as g
    from slay_expedition import lang,transaction
    from worlds.sc2.item import ItemData,ZergItemType
    from worlds.sc2.mission_tables import SC2Race
    from functools import lru_cache
    table=dict(s._item_table());table[ITEM]=ItemData(None,ZergItemType.Mutation_1,-1,SC2Race.ZERG,quantity=0)
    s._item_table=lru_cache(maxsize=1)(lambda:table)
    __import__('slay_zhcn').register_translations({TRACK:'进化管理','Organ Capacity':'器官扩容'})
    if TRACK not in s.SHOP_CATEGORY_ORDER:s.SHOP_CATEGORY_ORDER=tuple(s.SHOP_CATEGORY_ORDER)+(TRACK,)
    def count(ctx):return max(0,int(s.state(ctx).get('purchases',{}).get(ITEM,0))) if s.state_ready(ctx) else 0
    old_allowed,old_shop_allowed=g.allowed_for_config,g.shop_allowed
    def allowed(host,cfg,n):
        if n==ITEM:return cfg.get('game_mode') in ('expedition','adventure') and cfg.get('commander_mode') and cfg.get('commander_id')=='dehaka'
        return old_allowed(host,cfg,n)
    g.allowed_for_config=allowed
    g.shop_allowed=lambda host,cfg,n:allowed(host,cfg,n) if n==ITEM else old_shop_allowed(host,cfg,n)
    old_name,old_desc,old_icon=s.shop_entry_display_name,s.shop_entry_description,s.shop_entry_icon
    s.shop_entry_display_name=lambda n:lang('Organ Capacity','器官扩容') if n==ITEM else old_name(n)
    s.shop_entry_description=lambda n:lang('Army organ capacity increased by 1. Starts at 250 credits; each purchase increases the base price by 100.','全军器官容量提高1点。初始价格250军费，每次购买后基础价格提高100。') if n==ITEM else old_desc(n)
    s.shop_entry_icon=lambda n:str(ROOT/'slay_assets/icons/btn-upgrade-zerg-tissueassimilation.png') if n==ITEM else old_icon(n)
    old_category=s.shop_category_for_item
    s.shop_category_for_item=lambda n,*a,**kw:TRACK if n==ITEM else old_category(n,*a,**kw)
    old_price=s._price_for_item_before_track_discount
    s._price_for_item_before_track_discount=lambda n,ctx=None:250+100*count(ctx) if n==ITEM and ctx else 250 if n==ITEM else old_price(n,ctx)
    old_can=s.can_buy_shop_item
    def can(ctx,n,*a,**kw):
        if n!=ITEM:return old_can(ctx,n,*a,**kw)
        if not g.enabled(ctx) or not s.state_ready(ctx):return False
        if int(g.state(s,ctx)['organ_capacity'])>=int(g.catalog()['limits']['organ_capacity_cap']):return False
        if not getattr(ctx,'_slay_building_stock',False) and not __import__('slay_developer_mode').enabled(ctx):
            from slay_adventure_shop import remaining
            if remaining(s,ctx)<=0:return False
        return True
    s.can_buy_shop_item=can
    old_eligible=s._eligible_to_buy
    s._eligible_to_buy=lambda ctx,n:can(ctx,n) if n==ITEM else old_eligible(ctx,n)
    old_stack=s._is_stackable_progressive_item
    s._is_stackable_progressive_item=lambda n:n==ITEM or old_stack(n)
    old_stock=s.shop_stock
    def stock(ctx):
        result=[n for n in old_stock(ctx) if n!=ITEM]
        if g.enabled(ctx) and s.state_ready(ctx):result.append(ITEM)
        return result
    s.shop_stock=stock
    old_sections=s.shop_sections
    def sections(ctx,stock=None):
        rows=[(label,[n for n in names if n!=ITEM]) for label,names in old_sections(ctx,stock) if label not in (TRACK,'进化管理')]
        if g.enabled(ctx) and s.state_ready(ctx):rows.append((lang(TRACK,'进化管理'),[ITEM]))
        return [(label,names)for label,names in rows if names]
    s.shop_sections=sections
    old_purchase=s.purchase
    def purchase(ctx,n,**kw):
        if n!=ITEM:return old_purchase(ctx,n,**kw)
        if not can(ctx,n):return False,lang('Organ capacity is at its limit, or this purchase is unavailable.','器官容量已达上限，或当前无法购买。')
        price=int(s.price_for_item(n,ctx))
        if __import__("slay_mengsk_statecraft").spending_power(s, ctx) < price:return False,lang('Not enough credits.','军费不足。')
        def action():
            if not can(ctx,n):return False,lang('This purchase is unavailable.','当前无法购买。')
            st=s.state(ctx);data=g.state(s,ctx)
            data['organ_capacity']=int(data['organ_capacity'])+1
            st.setdefault('purchases',{})[ITEM]=count(ctx)+1
            st['spent']=int(st.get('spent',0))+price
            from slay_adventure_shop import economy
            allowance=economy(s,ctx);allowance['bought']=int(allowance.get('bought',0))+1
            __import__('slay_performance').invalidate(ctx)
            return True,lang('Army organ capacity +1.','全军器官容量 +1。')
        return transaction(s,ctx,action)
    s.purchase=purchase
    old_render=s.shop_render_states
    def render(ctx,names,*a,**kw):
        result=old_render(ctx,names,*a,**kw)
        if ITEM in names:result[ITEM]=(count(ctx),can(ctx,ITEM),int(s.price_for_item(ITEM,ctx)))
        return result
    s.shop_render_states=render
    old_inventory=s.inventory_rows
    def inventory(ctx):
        result=[row for row in old_inventory(ctx) if row.get('canonical_name')!=ITEM]
        if g.enabled(ctx) and count(ctx):
            result.append(dict(id=ITEM,canonical_name=ITEM,name=s.shop_entry_display_name(ITEM),description=s.shop_entry_description(ITEM),icon=s.shop_entry_icon(ITEM),count=count(ctx),ap_count=0,shop_count=count(ctx),total=count(ctx),race='Zerg',category='Upgrades & Abilities',section=lang(TRACK,'进化管理'),type='Upgrade'))
        return result
    s.inventory_rows=inventory
