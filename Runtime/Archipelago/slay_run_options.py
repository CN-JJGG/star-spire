"""Run presets, mode-scoped settings and persistent extra Endless rewards."""
import random
from slay_expedition import DIFFICULTY_ACT_TITLES as ACT_TITLES


def validate_new_commander(commander):
    if commander in ("stukov", "dehaka"):
        raise ValueError("该指挥官仅供预览，暂未开放新建旅程。")


PRESETS=(
    ('Casual','休闲','easy',.65,1.50,1.00,800,75),
    ('Easy','简单','medium',.85,1.25,1.00,800,60),
    ('Standard','标准','hard',1.00,1.00,1.00,800,50),
    ('Hard','困难','brutal',1.00,1.00,1.00,800,50),
    ('Brutal','残酷','brutal',1.40,.80,1.00,800,40),
)

def standard_max_layers(races):
    from SlayTheStarCraft import load_archipelago_catalog
    from worlds.sc2.slay_launcher import archipelago_root
    missions,_,_,_=load_archipelago_catalog(archipelago_root(),set(races),True)
    # A standard floor uses at most four unique AP mission slots, plus the finale.
    return max(2,min(31,(len(missions)-1)//4+1))

# setup_controls：Kivy 弹窗/控件入口已删除（Kivy 客户端退役），React 侧按后端 emit 帧渲染。

def pending_supplies(s,ctx):
    if not s.endless_mode(ctx):return 0
    from slay_progression_rules import endless_battles
    completed=len(endless_battles(s,ctx))
    claimed=int(s.state(ctx).get('rooms',{}).get('endless_supply',{}).get('claimed',0))
    return max(0,completed//2-claimed)

SHOP_PRICE_FIELDS=(
    ('shop_unit_price_percent','Units','单位'),
    ('shop_tech_price_percent','Technologies','科技'),
    ('shop_relic_price_percent','Relics','遗物'),
    ('shop_consumable_price_percent','Consumables','消耗品'),
)
def shop_price_defaults(mode):
    return {k:100 for k,_,_ in SHOP_PRICE_FIELDS}

def normalize_shop_prices(config,mode=None):
    mode=mode or config.get('game_mode',config.get('mode','adventure'))
    defaults=shop_price_defaults(mode)
    if mode=='expedition' and tuple(config.get(k,defaults[k]) for k,_,_ in SHOP_PRICE_FIELDS)==(200,150,100,100):
        config.update(defaults)
    legacy=config.pop('shop_price_percent',None)
    # Old built-in 200% Adventure pricing migrates to the corrected defaults.
    # Preserve explicitly customized legacy rates until the player edits them.
    if legacy is not None and int(legacy)!=(200 if mode=='expedition' else 100):
        defaults={key:int(legacy) for key in defaults}
    for key,default in defaults.items():config[key]=max(1,min(1000,int(config.get(key,default))))
    return config

def shop_price_percent(ctx,name=None):
    config=normalize_shop_prices(dict(ctx.slay_config))
    if str(name).startswith('relic::'):key='shop_relic_price_percent'
    elif str(name).startswith('potion::'):key='shop_consumable_price_percent'
    else:
        from worlds.sc2 import slay_the_starcraft as s
        from slay_expedition import UNIT_CATEGORIES
        item=s._item_table().get(name)
        type_name=getattr(getattr(item,'type',None),'name','')
        is_unit=s.shop_category_for_item(name,ctx) in UNIT_CATEGORIES or s._is_unit_or_morph_unlock_type(type_name) or name in (s.KERRIGAN_UNLOCK,s.NOVA_UNLOCK,*s.PROTOSS_MERCENARY_ITEMS)
        key='shop_consumable_price_percent' if name in s.POTION_CATALOG else 'shop_unit_price_percent' if is_unit else 'shop_tech_price_percent'
    return config[key]

def selected_shop_races(ctx):
    raw=(getattr(ctx,'slay_config',None) or {}).get('races',('terran','zerg','protoss'))
    if raw is None:raw=('terran','zerg','protoss')
    if isinstance(raw,str):raw=(raw,)
    selected={str(r).lower() for r in raw}
    return [r for r in ('terran','zerg','protoss') if r in selected]

def normalize_shop_races(ctx):
    """Align legacy runtime config with the shared selector, without file I/O."""
    config=getattr(ctx,'slay_config',None)
    if not isinstance(config,dict):return
    if 'races' not in config or config.get('races') is None or isinstance(config.get('races'),str):
        ctx.slay_config=dict(config,races=selected_shop_races(ctx))

def race_shop_slots(ctx,race,base,offset=0):
    return base if race.lower() in selected_shop_races(ctx) else 0


def shop_race_allowed(s,ctx,name):
    name=str(name)
    if name.startswith(('shop::','developer::','dehaka_management::')):return True
    if name.startswith(('potion::','relic::','slay_potion::')):
        return __import__('slay_adventure_gear').gear_race_allowed(ctx,name)
    if name.startswith('bundle:'):
        row=__import__('slay_features').BUNDLES.get(name[len('bundle:'):])
        return bool(row and shop_race_allowed(s,ctx,row[1]))
    selected=selected_shop_races(ctx)
    contracts={s.TERRAN_CONTRACTS:'terran',s.ZERG_CONTRACTS:'zerg',s.PROTOSS_CONTRACTS:'protoss'}
    if name in contracts:return contracts[name] in selected
    if name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:return any(r in selected for r in ('terran','zerg'))
    if name in s.TERRAN_MERCENARY_ITEMS:return 'terran' in selected
    if name in s.ZERG_MERCENARY_ITEMS:return 'zerg' in selected
    if selected==['protoss'] and s._is_mercenary_general_upgrade(name):return False
    if name in s.PROTOSS_MERCENARY_ITEMS:return 'protoss' in selected
    if name in (s.NOVA_UNLOCK,s.NOVA_BOYFRIEND) or s._is_nova_campaign_item(name,s._item_table().get(name)):return 'terran' in selected
    if name==s.KERRIGAN_UNLOCK or name in s.KERRIGAN_CUSTOM_ITEMS:return 'zerg' in selected
    if name==s.SPEAR_UNLOCK or name in s.SPEAR_CUSTOM_ITEMS:return 'protoss' in selected
    race=s._item_race_key(name)
    return race not in ('terran','zerg','protoss') or race in selected

def defense_detector_stock(names,defensive_structures,detectors,rng,extra=0):
    """Two slots each, borrowing unused slots from the other available pool."""
    structures=set(names)&set(defensive_structures);detection=set(names)&set(detectors)
    def draw(pool,count):
        pool=sorted(pool);return rng.sample(pool,min(count,len(pool)))
    # Reserve both guarantees, preferring non-overlapping items first.
    chosen=draw(structures-detection,2+extra)
    chosen+=draw(structures-set(chosen),2+extra-len(chosen))
    chosen+=draw(detection-set(chosen),2+extra)
    chosen+=draw((structures|detection)-set(chosen),4+2*extra-len(chosen))
    return chosen

def install_shop_rules(s):
    from slay_balance import track_available
    native_candidates=s.shop_candidates
    def candidates(ctx,*args,**kwargs):
        return [n for n in native_candidates(ctx,*args,**kwargs) if shop_race_allowed(s,ctx,n) and track_available(s,ctx,n)]
    s.shop_candidates=candidates
    native_sections=s.shop_sections
    def sections(ctx,stock=None):
        result=[]
        for category,names in native_sections(ctx,stock):
            if category.split(' ')[0].lower() in ('terran','zerg','protoss') and category.split(' ')[0].lower() not in selected_shop_races(ctx):continue
            names=[n for n in names if shop_race_allowed(s,ctx,n)]
            if names:result.append((category,names))
        return result
    s.shop_sections=sections
    native_category=s.shop_category_for_item
    def category(name,ctx=None,owned_unlocks=None):
        result=native_category(name,ctx,owned_unlocks)
        from slay_balance import unit
        if result=='Mercenaries' and s._is_unit_specific_upgrade(name) and not unit(s,name):
            race=s._item_race_key(name)
            if race in ('terran','zerg','protoss'):result=race.title()+' Upgrades'
        # Use actual unit associations, not the Progressive name prefix.
        if (ctx is not None and result in ('Terran Upgrades','Zerg Upgrades','Protoss Upgrades')
                and not s._is_unit_specific_upgrade(name)):
            return 'General Upgrades'
        return result
    s.shop_category_for_item=category
    def roll(ctx,cycle,*,reroll_nonce=None,previous_stock=None):
        from slay_shop_stock import roll as stock_roll
        return stock_roll(s,ctx,cycle,reroll_nonce=reroll_nonce,previous_stock=previous_stock)
    s._roll_shop_stock=roll
    native_stock=s.shop_stock
    def stock(ctx):
        if s.state_ready(ctx):
            st=s.state(ctx);rooms=st.setdefault('rooms',{})
            token=[__import__('slay_shop_stock').VERSION,ctx.slay_config.get('game_mode'),selected_shop_races(ctx)]
            if rooms.get('race_shop_stock_version')!=token:
                rooms['race_shop_stock_version']=token;st['shop_stock_logic_version']=0
        if ctx.slay_config.get('game_mode')=='expedition' and s.state_ready(ctx):
            st=s.state(ctx);rooms=st.setdefault('rooms',{})
            if rooms.get('adventure_shop_version')!=8:
                # Refresh legacy stock once without spending credits or a reroll.
                rooms['adventure_shop_version']=8;st['shop_stock_logic_version']=0
        from slay_balance import track_available
        current=[n for n in native_stock(ctx) if shop_race_allowed(s,ctx,n) and track_available(s,ctx,n)]
        from slay_shop_stock import reconcile_technology_stock
        return reconcile_technology_stock(s,ctx,current)
    s.shop_stock=stock
    native_unlock_stock=s._stock_after_progression_unlock
    def unlock_stock(ctx,purchased,previous):
        if purchased not in (s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS):
            return native_unlock_stock(ctx,purchased,previous)
        # Contracts are separate offers; after buying one, fill exactly the
        # two mercenary slots with currently eligible recruits/technologies.
        kept=[n for n in previous if n!=purchased and s.shop_category_for_item(n,ctx)!='Mercenaries']
        rolled=s._roll_shop_stock(ctx,s.victory_count(ctx))
        recruits=[n for n in rolled if s.shop_category_for_item(n,ctx)=='Mercenaries']
        return list(dict.fromkeys(kept+recruits))
    s._stock_after_progression_unlock=unlock_stock
    native_price=s.price_for_item
    def scaled_base(name,ctx,**kwargs):
        if name.startswith('bundle:'):
            from slay_features import missing_parts
            total=sum(native_price(part,None,**kwargs)*shop_price_percent(ctx,part)/100 for part in missing_parts(s,ctx,name[len('bundle:'):]))
            return max(1,round(total*.90))
        return max(1,(int(native_price(name,None,**kwargs))*shop_price_percent(ctx,name)+50)//100)
    s.slay_scaled_base_price=scaled_base
    def price(name,ctx=None,**kwargs):
        kwargs["sale_items_override"] = ()
        value=native_price(name,ctx,**kwargs)
        if ctx is None or not s.enabled(ctx):return value
        if name.startswith('bundle:'):return scaled_base(name,ctx,**kwargs)
        return max(1,(int(value)*shop_price_percent(ctx,name)+50)//100)
    s.price_for_item=price

def extra_supply_offers(s,ctx):
    if not pending_supplies(s,ctx):return []
    rec=s.state(ctx).setdefault('rooms',{}).setdefault('endless_supply',{'claimed':0})
    from slay_relic_rewards import choose
    rec['offers']=choose(s,ctx,'endless-supply:'+str(rec['claimed'])+':'+str(rec.get('rerolls',0)),exclude=rec.get('previous_offers',[]))
    return rec['offers']

def claim_extra_supply(s,ctx,name):
    offers=extra_supply_offers(s,ctx)
    if not pending_supplies(s,ctx) or (name not in offers and (offers or name is not None)):return False
    from slay_expedition import transaction
    from slay_adventure_gear import add_gear
    def action():
        if name and not add_gear(s,ctx,name):return False
        rec=s.state(ctx)['rooms']['endless_supply'];rec['claimed']+=1;rec.pop('offers',None);rec.pop('previous_offers',None);rec['rerolls']=0
        rooms=s.state(ctx).setdefault('rooms',{});rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+500
        return True
    return transaction(s,ctx,action)

def reroll_extra_supply(s,ctx):
    if not pending_supplies(s,ctx):return False
    offers=extra_supply_offers(s,ctx)
    if s.state(ctx)['rooms']['endless_supply'].get('rerolls',0)>=1:return False
    from slay_expedition import transaction
    def action():
        rec=s.state(ctx)['rooms']['endless_supply'];rec['previous_offers']=offers
        rec['rerolls']=1;rec.pop('offers',None);return True
    return transaction(s,ctx,action)

# open_extra_supply：Kivy 弹窗/控件入口已删除（Kivy 客户端退役），React 侧按后端 emit 帧渲染。

def disabled_items(s,ctx):
    values=list(s.state(ctx).get('rooms',{}).get('disabled_items',[]))
    from slay_commanders import definition,forbidden_items
    if definition(ctx):
        from slay_commanders import mercenary_contracts
        contracts = set(mercenary_contracts(s))
        values = [name for name in values if name not in contracts]
        foreign_gifts = s.state(ctx).get('rooms',{}).get('expedition',{}).get('overmind_stone_grants',())
        exceptions = contracts.union(foreign_gifts)
        values.extend(name for name in forbidden_items(s,ctx.slay_config.get('commander_id')) if name not in exceptions)
    return list(dict.fromkeys(values))

def toggle_disabled(s,ctx,name):
    from slay_expedition import transaction
    def action():
        values=s.state(ctx).setdefault('rooms',{}).setdefault('disabled_items',[])
        if name in values:values.remove(name)
        else:values.append(name)
        return True
    return transaction(s,ctx,action)

def disable_key(s,name):
    if name in s.EFFECT_BANK_BITS:return name
    return next((effect for effect,title in s.EFFECT_DISPLAY_NAMES.items() if title==name),name)

def install_disabling(s):
    old_augment=s.augment_network_items
    def augment(ctx,items,item_list):
        old_augment(ctx,items,item_list)
        disabled=set(disabled_items(s,ctx));codes={d.code for n,d in item_list.items() if n in disabled}
        items[:]=[item for item in items if item.item not in codes]
    s.augment_network_items=augment
    for function in ('_effective_blessings','_permanent_boon_effects'):
        native=getattr(s,function)
        def filtered(ctx,*args,_native=native,**kwargs):
            disabled=set(disabled_items(s,ctx))
            from slay_adventure_gear import gear_catalog,effect_parts
            for name in list(disabled):
                if name.startswith('relic::'):disabled.update(effect_parts(name.split('::',1)[1]))
            return [e for e in _native(ctx,*args,**kwargs) if e not in disabled]
        setattr(s,function,filtered)
    original=s.ui_signature
    s.ui_signature=lambda ctx:original(ctx)+(tuple(disabled_items(s,ctx)),)

def install(s):
    if getattr(s,'_run_options_installed',False):return
    s._run_options_installed=True
    old_init=s.initialize_context
    def initialize_context(ctx):
        old_init(ctx)
        if ctx.slay_config.get('game_mode')=='expedition':
            from slay_expedition import records
            from slay_battle_supplies import completed_battles
            if 'battle_supplies' not in records(s,ctx):
                records(s,ctx)['battle_supplies']={'claimed':completed_battles(s,ctx),'offers':{}}
                s._persist_state(ctx)
            if s.chosen_path(ctx):
                from slay_battle_supplies import expire
                expire(s,ctx,s.chosen_path(ctx)[-1])
        if s.endless_mode(ctx) and 'endless_supply' not in s.state(ctx).get('rooms',{}):
            s.state(ctx).setdefault('rooms',{})['endless_supply']={'claimed':len(s.state(ctx).get('endless',{}).get('history',[]))//2}
            s._persist_state(ctx)
        if s.enabled(ctx) and ctx.slay_config.get('game_speed','default') in ('default',None):
            ctx.game_speed=5
    s.initialize_context=initialize_context
    native_buy=s.can_buy_shop_item
    def can_buy(ctx,name):
        if ctx.slay_config.get('unlock_all') and name in s._item_table() and not s._is_nova_campaign_item(name,s._item_table()[name]):return s._eligible_to_buy(ctx,name)
        return native_buy(ctx,name)
    s.can_buy_shop_item=can_buy
    native_inventory=s.inventory_rows
    def inventory(ctx):
        result=native_inventory(ctx)
        from slay_adventure_gear import enabled,gear,title,description,icon_path,effect_parts,POTION,RELIC
        if not enabled(ctx):return result
        data=gear(s,ctx)
        # Relic effects are already described and controlled by their relic entry.
        # Keep independent boons/mutations; omit only the underlying blessing rows.
        represented={s.EFFECT_DISPLAY_NAMES.get(e,e) for relic in data['relics'] for e in effect_parts(relic)}
        result=[row for row in result if not (row.get('type') in ('Blessing','Boon') and row['name'] in represented)]
        for prefix,values,category in [(POTION,data['potions'],'Supplies'),(POTION,data['support'],'Support'),(RELIC,data['relics'],'Relics')]:
            for effect in dict.fromkeys(values):
                name=prefix+effect
                result.append(dict(name=name,display_name=title(s,name),section=category,category=category,type=category,
                    total=values.count(effect),shop_count=values.count(effect),ap_count=0,description=description(s,name),icon=str(icon_path(name))))
        return result
    s.inventory_rows=inventory
    old_stock=s.shop_stock
    def stock(ctx):
        if not ctx.slay_config.get('unlock_all'):return old_stock(ctx)
        from BaseClasses import ItemClassification
        from worlds.sc2.item.item_tables import key_item_table
        owned=s._owned_unlock_names(ctx)
        names={n for n,d in s._item_table().items() if d.code is not None and n not in key_item_table
            and not d.classification & ItemClassification.trap
            and s.shop_category_for_item(n,ctx,owned) not in ('Other','Blessings','Boons') and s.can_buy_shop_item(ctx,n)}
        custom={s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS,*s.PROTOSS_MERCENARY_ITEMS,s.KERRIGAN_UNLOCK,s.NOVA_UNLOCK,s.NOVA_BOYFRIEND,s.SPEAR_UNLOCK,*s.KERRIGAN_CUSTOM_ITEMS,*s.SPEAR_CUSTOM_ITEMS,*s.MERCENARY_CUSTOM_UPGRADE_ITEMS}
        names.update(n for n in custom if s.can_buy_shop_item(ctx,n))
        from slay_balance import track_available
        return sorted(n for n in names if shop_race_allowed(s,ctx,n) and track_available(s,ctx,n))
    s.shop_stock=stock
    def sales(ctx, *, preserve=True):
        if s.enabled(ctx) and s.state_ready(ctx):
            state = s.state(ctx)
            legacy = state.get('rooms', {}).pop('adventure_sales', None)
            if state.get('shop_sale_items') or legacy is not None:
                state['shop_sale_items'] = []
                s._persist_state(ctx)
        return []

    s.preview_shop_sales = lambda ctx, stock, *, reroll_nonce: []
    s.shop_sale_items = sales
    s._roll_shop_sales = sales
    s.is_shop_sale_item = lambda ctx, name, **kwargs: False
    install_shop_rules(s)
    install_disabling(s)

# install_saved_presets：Kivy 弹窗/控件入口已删除（Kivy 客户端退役），React 侧按后端 emit 帧渲染。

