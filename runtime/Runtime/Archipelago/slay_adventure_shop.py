"""Adventure's persistent shop, battle purchase allowance and hidden encounters."""
import random
from slay_expedition import enabled,records,transaction,lang
PREFIX='shop::'
EXPAND = PREFIX + 'slots'
REFRESH = PREFIX + 'refresh'
ITEMS = (EXPAND, REFRESH)
MERCENARY_UPKEEP_PER_TYPE = 25

def rewards_pending(s,ctx):
    if not s.enabled(ctx) or not s.state_ready(ctx):return False
    from slay_battle_supplies import pending
    from slay_initial_relics import pending as relic_choices
    return bool(pending(s,ctx) or relic_choices(s,ctx))


def defer_reward_stock(s,ctx):
    # Persisted with the reward transaction, including relic-triggered grants.
    s.state(ctx).setdefault('rooms',{})['reward_shop_refresh_pending']=True


def prepare_reward_stock(s,ctx):
    """Generate the new battle stock only after the entire reward chain settles."""
    if not s.enabled(ctx) or not s.state_ready(ctx):return True
    if rewards_pending(s,ctx):
        defer_reward_stock(s,ctx);return False
    st=s.state(ctx)
    if st.setdefault('rooms',{}).pop('reward_shop_refresh_pending',False):
        st['shop_stock_logic_version']=0
        st['shop_sale_items']=[]
        rec=records(s,ctx);rec.pop('adventure_sales',None)
        rec.get('gear',{}).get('stock',{}).pop('token',None)
        # Awarded units must be visible even within the same UI read scope.
        __import__('slay_performance').invalidate(ctx)
    return True


def economy(s,ctx):
    d=records(s,ctx).setdefault('shop_economy',{})
    if s.endless_mode(ctx):
        cycle=s.victory_count(ctx)
    else:
        raw=ctx.slay_config.get('nodes',{})
        completed=set(s.completed_mission_ids(ctx))|set(d.get('confirmed_battles',[]))
        cycle=sum(not raw.get(str(mid),raw.get(mid,{})).get('room_type') for mid in completed)
    if d.get('battle_cycle')!=cycle:d.update(battle_cycle=cycle,bought=0,bought_consumables=0)
    path=s.chosen_path(ctx);floor=cycle if s.endless_mode(ctx) else (path[-1] if path else 0)
    if d.get('floor')!=floor:d.update(floor=floor,refreshes=0,old_ticket_used=0,membership_used=False,voucher_used=False,coupon_items=[],coupon_pending='',coin_bought=0,coin_top='')
    return d

def mercenary_upkeep(s,ctx):
    from slay_stukov_culture import mercenaries
    from slay_commanders import BROOD_WAR_MERCS
    state = s.state(ctx)
    counts = s._logic_owned_item_counts(ctx)
    owned = {name for name, count in counts.items() if count > 0}
    owned.update(name for name, count in state.get("purchases", {}).items() if int(count) > 0)
    special = mercenaries() | set(BROOD_WAR_MERCS)
    table = s._item_table()
    return MERCENARY_UPKEEP_PER_TYPE * sum(name in special or s._is_mercenary_unit(name, table.get(name)) for name in owned)


def charge_upkeep(s,ctx):
    fee = mercenary_upkeep(s,ctx)
    rooms = s.state(ctx).setdefault("rooms", {})
    rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) - fee


def record_victory(s,ctx,mid,floor_token=None,*,played=True,developer_victory=False,victory_loop=0,rewarded=True):
    if not s.enabled(ctx) or not s.state_ready(ctx):return
    d=records(s,ctx).setdefault('shop_economy',{})
    token=str(mid)+':'+str(floor_token) if s.endless_mode(ctx) else str(mid)
    receipts=d.setdefault('victory_receipts',[])
    if token in receipts:return
    used_support=False
    if played:
        from slay_battle_potions import settle_attempt
        used_support=settle_attempt(s,ctx,mid,floor_token if s.endless_mode(ctx) else None)
    if rewarded:
        from slay_stukov_lab import award_samples
        award_samples(s,ctx,mid,token)
    if (played or developer_victory) and __import__('slay_kerrigan').enabled(ctx):
        __import__('slay_kerrigan').victory(s,ctx,mid,developer=not played)
    if not s.endless_mode(ctx):
        charge_upkeep(s,ctx)
    if rewarded:
        __import__('slay_relic_rewards50').victory(s,ctx,mid,token,played=played,
            developer_victory=developer_victory,used_support=bool(used_support),victory_loop=victory_loop)
    receipts.append(token)
    if not s.endless_mode(ctx):
        done=d.setdefault('confirmed_battles',[])
        if int(mid) not in done:done.append(int(mid))
    __import__('slay_performance').invalidate(ctx)
    s._persist_state(ctx)


def record_room_completion(s,ctx,mid):
    """Completing a service floor restores allowances once, without rerolling stock."""
    if not s.enabled(ctx) or not s.state_ready(ctx):return
    d=economy(s,ctx)
    token=str(mid)
    receipts=d.setdefault('service_receipts',[])
    if token in receipts:return
    charge_upkeep(s,ctx)
    receipts.append(token)
    records(s,ctx).get('spire_market',{}).pop('refreshed',None)
    d.update(bought=0,bought_consumables=0)
    __import__('slay_performance').invalidate(ctx)


def expansion(s,ctx):
    return int(records(s,ctx).get('shop_economy',{}).get('slots',0)) if enabled(ctx) else 0

def remaining(s,ctx,consumables=False):
    # Older commander product modules still query this shared allowance.
    return float('inf')


def remaining_for_item(s,ctx,name):
    return float('inf')


def apply_purchase_relics(s,ctx,name,paid_before,was_free_voucher):
    exp_np=__import__('slay_relic_expansion')
    if paid_before>0 and exp_np.owned(s,ctx,'notepad') and not name.startswith('relic::') and not name.startswith('potion::'):
        refund=int(paid_before*20//100)
        if refund>0:
            rooms_np=s.state(ctx).setdefault('rooms',{})
            rooms_np['credit_bonus']=int(rooms_np.get('credit_bonus',0))+refund
    eco=economy(s,ctx)
    exp_mod=__import__('slay_relic_expansion')
    if was_free_voucher:
        eco['voucher_used']=True
    elif exp_mod.owned(s,ctx,'membership_card'):
        eco['membership_used']=True
    if exp_mod.owned(s,ctx,'counterfeit_coin'):
        eco['coin_bought']=int(eco.get('coin_bought',0))+1
    if exp_mod.owned(s,ctx,'whistle_candy'):
        exp_mod.data(s,ctx)['candy_no_shop_wins']=0


def offer_names(s,ctx):
    from slay_abathur_parts import enabled as assembly
    if assembly(ctx):
        from slay_commanders import data
        names=list(data(s,ctx).get("ab_market",{}).get("stock",[]))
    else:
        names=list(s.state(ctx).get("shop_stock",[]))
    gear=records(s,ctx).get("gear",{}).get("stock",{})
    return list(dict.fromkeys(names+list(gear.get("relics",[]))+list(gear.get("potions",[]))))


def install_final(s):
    __import__('slay_relic_shop50').install(s)


def price(s,ctx,name):
    if name==EXPAND:return 750+500*int(economy(s,ctx).get('slots',0))
    if name==REFRESH:
        if enabled(ctx):
            d=economy(s,ctx)
            exp_m=__import__('slay_relic_expansion')
            if exp_m.owned(s,ctx,'old_ticket') and int(d.get('old_ticket_used',0))<2:
                return 0
            if int(d.get('refreshes',0))==0 and exp_m.owned(s,ctx,'membership_card'):
                return 0
        count=max(0,int(economy(s,ctx).get('refreshes',0)))
        fee=(250,400,600)[min(2,count)]
        return fee//2 if __import__('slay_mengsk_statecraft').has_policy(s,ctx,'econ_procurement_bid') else fee
    return 250

def reveal(s,ctx,mid):
    node=s.node(ctx,mid) or {}
    if node.get('room_type') not in ('mystery','merchant') or not s.can_launch(ctx,mid):return
    def action():
        d=records(s,ctx).setdefault('encounters',{})
        d.setdefault(str(mid),random.Random(f"{ctx.slay_config.get('run_seed')}:encounter:{mid}").choice(('event','chest')))
        st=s.state(ctx)
        if mid not in st.setdefault('chosen',[]):st['chosen'].append(mid)
        return True
    transaction(s,ctx,action)

def footer(manager,popup):
    # Legacy Kivy clients call this after each purchase.
    pass

def install(s):
    old_victories=s.victory_count
    def victories(ctx):
        if not enabled(ctx):return old_victories(ctx)
        nodes=s.nodes(ctx)
        return sum(not nodes.get(mid,{}).get('room_type') for mid in s.completed_mission_ids(ctx))
    s.victory_count=victories
    old_nodes=s.nodes
    def nodes(ctx):
        result=old_nodes(ctx)
        if not enabled(ctx):return result
        shown=records(s,ctx).get('encounters',{})
        foresight=__import__('slay_tassadar').has(s,ctx,'vision')
        for mid,row in result.items():
            if row.get('room_type') in ('merchant','mystery'):
                row=dict(row);result[mid]=row
                kind=shown.get(str(mid),'mystery')
                if kind=='mystery' and foresight:
                    kind=random.Random(f"{ctx.slay_config.get('run_seed')}:encounter:{mid}").choice(('event','chest'))
                row['room_type']=kind
                row['mission_name']={'mystery':'Unknown Encounter','event':'Unknown Signal','chest':'Supply Cache'}[kind]
        return result
    s.nodes=nodes
    old_sections=s.shop_sections
    def sections(ctx,stock=None):
        rows=old_sections(ctx,stock)
        return [(lang('Shop','商店'),list(ITEMS))]+rows if enabled(ctx) else rows
    s.shop_sections=sections
    old_price=s.price_for_item
    def base_price(name,ctx,**kw):
        if ctx is not None and isinstance(name,str) and name.startswith(("ab_part::","ab_boost::")):
            from slay_abathur_parts import enabled as assembly, entry
            if not assembly(ctx):
                return old_price(name,ctx,**kw)
            from slay_commanders import data
            return entry(name,data(s,ctx))["price"]
        return old_price(name,ctx,**kw)
    def shop_price(name,ctx=None,**kw):
        if ctx is not None and enabled(ctx) and name in ITEMS:return price(s,ctx,name)
        base=base_price(name,ctx,**kw)
        if ctx is not None and enabled(ctx) and s.state_ready(ctx) and name not in ITEMS and name!='shop::remove_unit':
            exp_mod=__import__('slay_relic_expansion')
            eco=economy(s,ctx)
            cur=base
            if exp_mod.owned(s,ctx,'counterfeit_coin') and not getattr(ctx,'_slay_coin_scan',False):
                ctx._slay_coin_scan=True
                try:
                    stock_names=offer_names(s,ctx)
                    top=eco.get('coin_top','')
                    if not top:
                        top=max((n for n in stock_names if n not in ITEMS and n!='shop::remove_unit'), key=lambda n: base_price(n,ctx), default='')
                        eco['coin_top']=top
                finally:
                    ctx._slay_coin_scan=False
                if name==eco.get('coin_top',''):
                    cur=int(cur*70//100)
                elif int(eco.get('coin_bought',0))>0:
                    cur=int(cur*(10+int(eco.get('coin_bought',0)))//10)
            if exp_mod.owned(s,ctx,'discount_coupon') and name in eco.get('coupon_items',[]):
                cur=int(cur*5//10)
            if exp_mod.owned(s,ctx,'membership_card') and not eco.get('membership_used'):
                cur=int(cur*6//10)
            voucher_limit = 250 if ctx.slay_config.get('nightmare') else 150
            if exp_mod.owned(s,ctx,'meal_voucher') and not eco.get('voucher_used') and cur<=voucher_limit:
                return 0
            return cur
        return base
    s.price_for_item=shop_price
    old_title,old_desc,old_icon=s.shop_entry_display_name,s.shop_entry_description,s.shop_entry_icon
    titles={EXPAND:('Expand shop slots','扩展商店槽位'),REFRESH:('Refresh shop','刷新')}
    descriptions={
        EXPAND:('Add one offer to every stock type. Starts at 750 credits, +500 per purchase.',
                '每类商品增加一个栏位。售价750军费起，每次购买后增加500军费。'),
        REFRESH:('Refresh costs 250, 400, then 600 credits per floor.', '每层刷新依次消耗250、400、600军费，之后每次600。')}

    s.shop_entry_display_name=lambda name,*a,**kw:lang(*titles[name]) if name in ITEMS else old_title(name,*a,**kw)
    s.shop_entry_description=lambda name,*a,**kw:lang(*descriptions[name]) if name in ITEMS else old_desc(name,*a,**kw)
    s.shop_entry_icon=lambda name,*a,**kw:str(__import__('pathlib').Path(__file__).with_name('slay_assets')/'icons'/('btn-building-terran-supplydepot.png' if name==EXPAND else 'btn-ability-terran-scannersweep.png')) if name in ITEMS else old_icon(name,*a,**kw)
    old_can=s.can_buy_shop_item
    s.can_buy_shop_item=lambda ctx,name,*a,**kw:enabled(ctx) if name in ITEMS else old_can(ctx,name,*a,**kw)
    old_render=s.shop_render_states
    def render(ctx,names,*a,**kw):
        if not enabled(ctx):return old_render(ctx,names,*a,**kw)
        result=old_render(ctx,[n for n in names if n not in ITEMS],*a,**kw)
        for n in names:
            if n in ITEMS:result[n]=(0,True,s.price_for_item(n,ctx))
        return result
    s.shop_render_states=render
    old_purchase=s.purchase
    def purchase(ctx,name,**kw):
        if name == "shop::allowance":return False,lang("Unavailable","该商品已下架")
        if not enabled(ctx):return old_purchase(ctx,name,**kw)
        message=[''];success=[False]
        def action():
            if name in ITEMS:
                cost=s.price_for_item(name,ctx)
                floor=__import__('slay_mengsk_statecraft').credit_floor(s,ctx)
                if s.credits(ctx)-cost<floor:message[0]=lang('Not enough credits.','军费不足。');return False
                st=s.state(ctx);d=economy(s,ctx);st['spent']=int(st.get('spent',0))+cost
                key='slots' if name==EXPAND else 'refreshes';d[key]=int(d.get(key,0))+1
                previous=list(st.get('shop_stock',[]))
                import copy
                previous_gear=copy.deepcopy(records(s,ctx).get('gear',{}).get('stock',{}))
                if name==REFRESH:
                    st['shop_reroll_nonce']=int(st.get('shop_reroll_nonce',0))+1
                    st['shop_cycle_purchases']={};st['shop_potions_bought']=[]
                    st['shop_cycle_purchase_victory_count']=s.victory_count(ctx)
                st['shop_stock']=s._roll_shop_stock(ctx,s.victory_count(ctx),reroll_nonce=int(st.get('shop_reroll_nonce',0)),previous_stock=previous)
                st['shop_cycle']=s.victory_count(ctx);st['shop_stock_logic_version']=s.SHOP_STOCK_LOGIC_VERSION;st['shop_sale_items']=[]
                if name==EXPAND:
                    from collections import Counter
                    fresh=st['shop_stock'];quota=Counter(s.shop_category_for_item(n,ctx) for n in fresh)
                    kept=[];used=Counter()
                    for n in previous+fresh:
                        category=s.shop_category_for_item(n,ctx)
                        if n not in kept and __import__('slay_shop_stock').offerable(s,ctx,n) and used[category]<quota[category]:
                            kept.append(n);used[category]+=1
                    from slay_shop_stock import repair_technologies,iron_stock
                    kept=repair_technologies(s,ctx,kept)
                    st['shop_stock']=iron_stock(s,ctx,kept,__import__('slay_mengsk').ITEMS,s.victory_count(ctx))
                records(s,ctx).get('gear',{}).setdefault('stock',{}).pop('token',None)
                if name==EXPAND:
                    import slay_adventure_gear as gear
                    from slay_battle_potions import is_combat
                    fresh=gear.stock(s,ctx)
                    saved=records(s,ctx)['gear']['stock']
                    saved['sold']=previous_gear.get('sold',[])
                    for group in ('relics','potions'):
                        target=fresh.get(group,[]);old=previous_gear.get(group,[])
                        def kind(n):return is_combat(gear.split(n)[1]) if group=='potions' else False
                        limits={k:sum(kind(n)==k for n in target) for k in (False,True)}
                        kept=[];counts={False:0,True:0}
                        for n in old+target:
                            k=kind(n)
                            if n not in kept and counts[k]<limits[k] and (group!='relics' or not __import__('slay_gear_rules').owned_relic(s,ctx,gear.split(n)[1])):
                                kept.append(n);counts[k]+=1
                        saved[group]=kept
                st.get('rooms',{}).pop('adventure_sales',None)
                import slay_abathur_parts as assembly
                if assembly.enabled(ctx):
                    from slay_meta_tech import shop_slots
                    hold=records(s,ctx).setdefault('desktop_shop_hold',{})
                    assembly.shelf(s,ctx,shop_slots(s,ctx,expansion(s,ctx)),hold)
                if name==REFRESH and __import__('slay_relic_expansion').owned(s,ctx,'discount_coupon'):
                    # Only the launcher knows which specialist stock is actually displayed.
                    d['coupon_items']=[]
                    d['coupon_pending']=f"{ctx.slay_config.get('run_seed')}:coupon:{d.get('floor',0)}:{st.get('shop_reroll_nonce',0)}"
                if name==REFRESH:
                    d['coin_top']=''
                    __import__('slay_relic_shop50').refresh(s,ctx,cost)
                    if __import__('slay_relic_expansion').owned(s,ctx,'old_ticket') and int(d.get('old_ticket_used',0))<2:
                        d['old_ticket_used']=int(d.get('old_ticket_used',0))+1
                        if int(d.get('refreshes',0))>0:
                            d['refreshes']=int(d.get('refreshes',0))-1
                success[0]=True;message[0]=lang('Purchased.','购买成功。')
            else:
                paid_before=int(s.price_for_item(name,ctx)) if name!='shop::remove_unit' else 0
                was_free_voucher=(name!='shop::remove_unit' and __import__('slay_relic_expansion').owned(s,ctx,'meal_voucher')
                                  and not economy(s,ctx).get('voucher_used') and paid_before==0)
                success[0],message[0]=old_purchase(ctx,name,**kw)
                if success[0] and name!='shop::remove_unit':
                    apply_purchase_relics(s,ctx,name,paid_before,was_free_voucher)
                    from slay_raynor_bounty import record_purchase
                    record_purchase(s,ctx,name)
            return success[0]
        ok=transaction(s,ctx,action)
        if ok and success[0] and name in (EXPAND,REFRESH):s.shop_sale_items(ctx,preserve=False)
        return bool(ok and success[0]),message[0]
    s.purchase=purchase

    # Shared reward gate applies to all three modes. Neither opening the shop
    # nor its automatic UI refresh may roll the next inventory too early.
    old_stock=s.shop_stock
    def settled_stock(ctx):
        if not prepare_reward_stock(s,ctx):return list(s.state(ctx).get('shop_stock',[]))
        return old_stock(ctx)
    s.shop_stock=settled_stock
    reward_purchase=s.purchase
    def settled_purchase(ctx,name,**kw):
        if rewards_pending(s,ctx):return False,lang('Claim all battle rewards first.','请先领取完本场战斗奖励。')
        return reward_purchase(ctx,name,**kw)
    s.purchase=settled_purchase
    reward_render=s.shop_render_states
    def settled_render(ctx,names,*a,**kw):
        result=reward_render(ctx,names,*a,**kw)
        if rewards_pending(s,ctx):return {n:(count,False,cost) for n,(count,can,cost) in result.items()}
        return result
    s.shop_render_states=settled_render
