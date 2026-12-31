"""Opt-in development shop. Normal game rules remain on the original path."""
from functools import lru_cache
from slay_performance import read_scope, persist_batch
PREFIX='developer::'

def _is_mutation(s, effect):
    from slay_boss_factors import FACTORS
    return effect in s.GOLDEN_GOOSE_MUTATIONS or effect in FACTORS

def enabled(ctx):
    return bool(ctx and getattr(ctx,'slay_config',{}).get('developer_mode',False))

@lru_cache(maxsize=2)
def catalog(s, full=True):
    from BaseClasses import ItemClassification
    from worlds.sc2.item.item_tables import key_item_table
    from slay_adventure_gear import gear_catalog,POTION,RELIC,shop_relic_allowed
    from slay_features import BUNDLES,PREFIX as BUNDLE
    native=tuple(n for n,d in s._item_table().items() if d.code is not None
                 and n not in key_item_table and not d.classification & ItemClassification.trap
                 and not s._is_deprecated_item(n,d))
    custom=(*__import__('slay_royal_guard').specs(),*__import__('slay_scavengers').specs(),*__import__('slay_protoss_expansion').specs(),*__import__('slay_mengsk').ITEMS,s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS,*s.PROTOSS_MERCENARY_ITEMS,s.KERRIGAN_UNLOCK,s.NOVA_UNLOCK,s.NOVA_BOYFRIEND,s.SPEAR_UNLOCK,
            *s.COLOSSUS_TECH,*s.MERCENARY_CUSTOM_UPGRADE_ITEMS,s.SPEAR_ENERGY_REGEN,s.SPEAR_COOLDOWN_REDUCTION,
            s.KERRIGAN_RECKLESS_POWER,s.KERRIGAN_RECKLESS_SPEED)
    from slay_commanders import RECRUIT_INTERVAL, facility_catalog
    from slay_meta_tech import TECH
    facility = sorted({name for commander in RECRUIT_INTERVAL for name in facility_catalog(s,commander)})
    if full:
        from slay_commanders import COMMANDERS, specialty_items
        from slay_dehaka_genetics import catalog as primal_catalog, shop_units
        facility+=sorted({n for cid in COMMANDERS for n in specialty_items(s,cid)})
        facility.extend(__import__('slay_legendary_research').ROWS)
        facility.extend(__import__('slay_dehaka_shop').rows())
        facility.extend(row['item'] for row in shop_units())
        facility.extend(row['item'] for row in primal_catalog()['modules'])
    gear=gear_catalog()
    represented={row.get('native_consumable') for row in gear['potion'].values()}
    upstream=tuple(name for name in s.POTION_CATALOG if name not in represented and name != 'slay_potion::19')
    effects=tuple(PREFIX+e for e in s.EFFECT_BANK_BITS if e in s.EFFECT_DISPLAY_NAMES)
    from slay_commanders import mercenary_contracts
    hidden = {*mercenary_contracts(s), POTION+'combat_5', 'slay_potion::5'}
    if full:hidden.discard(POTION+'combat_5')
    relic_allowed=__import__('slay_adventure_gear').developer_relic_allowed if full else shop_relic_allowed
    return tuple(n for n in dict.fromkeys((*native,*custom,*facility,*TECH,*upstream,
        *(POTION+e for e,row in gear['potion'].items() if row.get('native_consumable')),*(RELIC+e for e in gear['relic'] if relic_allowed(e)),
        *(BUNDLE+e for e in BUNDLES),*effects)) if n not in hidden)

def install(s):
    if getattr(s,'_developer_installed',False):return
    s._developer_installed=True
    old_stock,old_sections=s.shop_stock,s.shop_sections
    old_price,old_can,old_purchase=s.price_for_item,s.can_buy_shop_item,s.purchase
    old_title,old_desc,old_icon=s.shop_entry_display_name,s.shop_entry_description,s.shop_entry_icon
    old_render,old_sales=s.shop_render_states,s.shop_sale_items
    from slay_adventure_gear import split,gear,consumable_room,add_gear
    from slay_expedition import lang,grant,transaction
    import slay_adventure_gear as ag
    def can(ctx,name,full=False):
        if not __import__('slay_battle_potions').commander_allows_potion(ctx,name):return False
        if (not full or name.startswith("relic::nm_")) and not ag.gear_race_allowed(ctx,name):return False
        if not enabled(ctx):return old_can(ctx,name)
        from slay_mengsk import SUPPLY_BUNKER
        if (name==SUPPLY_BUNKER and not full) or not s.state_ready(ctx):return False
        with read_scope(ctx):
            from slay_hero_level_caps import capped_item
            if capped_item(s,ctx,name):return False
            if name.startswith(PREFIX):
                from slay_boss_factors import FACTORS
                if name[len(PREFIX):] in FACTORS:return True
                e=name[len(PREFIX):];track='permanent_mutations' if _is_mutation(s,e) else 'permanent_boons' if e.startswith('boon_') else 'permanent_blessings'
                return e not in s.state(ctx).get(track,()) and (track!='permanent_mutations' or __import__('slay_coop_mutators').mutation_compatible(e,s.state(ctx).get(track,())))
            kind,e=split(name)
            if kind=='relic::':
                allowed=ag.developer_relic_allowed(e) if full else ag.shop_relic_allowed(e)
                owned=__import__('slay_gear_rules').owned_relic(s,ctx,e,direct_only=full)
                return allowed and (not owned or __import__('slay_relic_expansion').pickup_pending(s,ctx,e))
            if kind=='potion::':return consumable_room(s,ctx,e)
            if name.startswith('bundle:'):return bool(__import__('slay_features').missing_parts(s,ctx,name[7:]))
            if name in s.POTION_CATALOG:return len(s.potion_inventory(ctx))<s.POTION_CAPACITY
            from slay_mengsk import EXTRA
            if name in EXTRA:return s.purchased_count(ctx,name)<EXTRA[name][3]
            data=s._item_table().get(name)
            if data:
                cap=s._shop_cap(ctx,name,data)
                return cap is None or s._logic_owned_item_counts(ctx).get(name,0)<cap
            if name==__import__('slay_mengsk').RANGE:return s.purchased_count(ctx,name)<5
            if name in (s.SPEAR_ENERGY_REGEN,s.SPEAR_COOLDOWN_REDUCTION,s.NOVA_BOYFRIEND):return s.purchased_count(ctx,name)<3
            from slay_hero_level_caps import research_cap
            cap=research_cap(s,name,ctx)
            if cap is not None:return s.purchased_count(ctx,name)<cap
            return s.purchased_count(ctx,name)==0
    def stock(ctx):return [name for name in catalog(s,False) if ag.gear_race_allowed(ctx,name)] if enabled(ctx) else old_stock(ctx)
    def sections(ctx,stock=None):
        if not enabled(ctx):return old_sections(ctx,stock)
        from collections import defaultdict
        from slay_features import PREFIX as BUNDLE
        by=defaultdict(list)
        # ``stock`` is the public precomputed-stock argument, not our sibling
        # stock() closure. Keep the full developer catalogue with race guards.
        for name in catalog(s,False):
            if not ag.gear_race_allowed(ctx,name):continue
            kind,e=split(name)
            if name.startswith(PREFIX):category='Mutations' if _is_mutation(s,name[len(PREFIX):]) else 'Blessings'
            elif kind=='relic::':category=lang('Relics','遗物')
            elif kind=='potion::' or name in s.POTION_CATALOG:category=lang('Consumables','消耗品')
            elif name.startswith(BUNDLE):category='Talent Bundles'
            else:category=s.shop_category_for_item(name,ctx)
            by[category].append(name)
        return list(by.items())
    def price(name,ctx=None,**kw):
        from slay_mengsk import SUPPLY_BUNKER, EXTRA
        if name==SUPPLY_BUNKER:return EXTRA[name][4]
        return 0 if enabled(ctx) else old_price(name,ctx,**kw)
    def title(name):return s.EFFECT_DISPLAY_NAMES.get(name[len(PREFIX):],name) if name.startswith(PREFIX) else old_title(name)
    def desc(name):
        if not name.startswith(PREFIX):return old_desc(name)
        return s.EFFECT_DESCRIPTIONS.get(name[len(PREFIX):],'')
    def icon(name):
        if name.startswith(PREFIX):
            from slay_theme import ASSETS
            e=name[len(PREFIX):]
            return str(ASSETS/'icons'/('btn-upgrade-zerg-frenzy.png' if _is_mutation(s,e) else 'btn-ability-spearofadun-guardianshell.png'))
        return old_icon(name)
    def render(ctx,names,**kw):
        if not enabled(ctx):return old_render(ctx,names,**kw)
        with read_scope(ctx):return {n:(s.purchased_count(ctx,n),can(ctx,n),0) for n in names}
    def purchase(ctx,name,full=False,**kw):
        if not full and not ag.gear_race_allowed(ctx,name):return False,lang('Race not enabled','未启用该种族')
        if not enabled(ctx):return old_purchase(ctx,name,**kw)
        if name not in catalog(s,full) or not can(ctx,name,full):return False,lang('Unavailable or already owned','当前无法购买或已拥有')
        with read_scope(ctx),persist_batch(s,ctx):
            def action():
                cost=s.price_for_item(name,ctx) if full else 0
                if cost and __import__("slay_mengsk_statecraft").spending_power(s, ctx) < cost:return False
                if name.startswith(PREFIX):
                    e=name[len(PREFIX):]
                    from slay_boss_factors import FACTORS
                    if e in FACTORS:
                        s.state(ctx)['developer_boss_factor']=e
                    else:
                        track='permanent_mutations' if _is_mutation(s,e) else 'permanent_boons' if e.startswith('boon_') else 'permanent_blessings'
                        s.state(ctx).setdefault(track,[]).append(e)
                elif split(name)[0]:
                    effect=split(name)[1]
                    from slay_relic_expansion import pickup_pending,acquired
                    if name.startswith('relic::') and pickup_pending(s,ctx,effect):acquired(s,ctx,effect)
                    elif not ag.add_gear(s,ctx,name,ignore_races=True,developer_purchase=full):return False
                    elif effect.startswith(('overmind_', 'tassadar_')):
                        ancient=__import__('slay_tassadar' if effect.startswith('tassadar_') else 'slay_overmind')
                        ancient.acquired(s,ctx,effect,'developer')
                elif name.startswith('bundle:'):
                    grant(s,ctx,__import__('slay_features').missing_parts(s,ctx,name[7:]))
                elif name in s.POTION_CATALOG:
                    st=s.state(ctx);serial=max([int(st.get('potion_serial',0))]+[int(r.get('serial',0)) for r in st.get('potion_inventory',[])])+1
                    st['potion_serial']=serial;st.setdefault('potion_inventory',[]).append({'id':name,'serial':serial})
                else:
                    purchases=s.state(ctx).setdefault('purchases',{})
                    before=int(purchases.get(name,0))
                    if full and name==__import__('slay_mengsk').SUPPLY_BUNKER:
                        purchases[name]=1
                    else:
                        grant(s,ctx,[name])
                    if full and int(purchases.get(name,0))==before:
                        # Commander-specific award hooks can omit foreign technology.
                        purchases[name]=before+1
                    if full and ctx.slay_config.get('commander_id')!='dehaka':
                        import slay_dehaka_genetics as genetics
                        module=next((r for r in genetics.module_rows().values() if r['item']==name),None)
                        if module:genetics.unlock_module(genetics.state(s,ctx),module['id'],'developer')
                    if name==s.NOVA_UNLOCK:
                        s.state(ctx).setdefault("purchases",{})[s.NOVA_BASE_WEAPON]=max(1,s.purchased_count(ctx,s.NOVA_BASE_WEAPON))
                    if name==s.SPEAR_UNLOCK:
                        s.state(ctx).setdefault('purchases',{})[s.SPEAR_BASE_PYLON_ITEM]=max(1,s.purchased_count(ctx,s.SPEAR_BASE_PYLON_ITEM))
                    if name==s.KERRIGAN_UNLOCK:s._normalize_kerrigan_context(ctx)
                if cost:
                    s.state(ctx)['spent']=int(s.state(ctx).get('spent',0))+cost
                return True
            ok=transaction(s,ctx,action)
            if ok:s._request_live_item_refresh(ctx)
            return ok,lang('Purchased','已购买') if ok else lang('Inventory full or already owned','栏位已满或已拥有')
    s.shop_stock,s.shop_sections,s.price_for_item,s.can_buy_shop_item,s.purchase=stock,sections,price,can,purchase
    s.developer_catalog_can_buy=lambda ctx,name:enabled(ctx) and can(ctx,name,True)
    s.developer_catalog_purchase=lambda ctx,name:purchase(ctx,name,full=True) if enabled(ctx) else (False,"开发者商店未启用")
    s.shop_entry_display_name,s.shop_entry_description,s.shop_entry_icon=title,desc,icon
    s.shop_render_states=render
    s.shop_sale_items=lambda ctx,**kw:[] if enabled(ctx) else old_sales(ctx,**kw)
