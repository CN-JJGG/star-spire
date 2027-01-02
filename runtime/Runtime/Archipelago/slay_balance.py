"""Shared item balance: explicit rarity data, native defaults and fixed prices."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import json,re

@lru_cache(maxsize=1)
def rules():
    return json.loads((Path(__file__).parent/'slay_assets/balance_20261015.json').read_text('utf-8'))

def quality(name):
    from slay_meta_tech import TECH
    if name in TECH:return TECH[name][2]
    from slay_commanders import BUILDING_TECH
    if name in BUILDING_TECH:return 2
    return int(rules()['items'].get(name,{}).get('quality',rules()['baseline_quality'].get(name,1)))

@lru_cache(maxsize=1)
def _innate_items():
    return tuple((name, 2 if entry['quality'] == -2 else 1)
                 for name, entry in rules()['items'].items() if entry['quality'] in (0, -2))


def innate():
    return dict(_innate_items())

def innate_for(ctx):
    values = innate()
    if getattr(ctx, 'slay_config', {}).get('commander_id') == 'mengsk':
        from slay_features import BUNDLES
        values.update(dict.fromkeys(BUNDLES['trooper'][2], 1))
    return values

def removed(name):return quality(name) in (0,-1,-2)

def track_available(s,ctx,name):
    """Unlock cards stay on sale; their subsequent stock requires ownership."""
    data=s._item_table().get(name)
    if name in (s.KERRIGAN_UNLOCK,s.SPEAR_UNLOCK,s.NOVA_UNLOCK,s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS):return True
    category=s.shop_category_for_item(name,ctx)
    unlock={'Nova':s.NOVA_UNLOCK,'Kerrigan':s.KERRIGAN_UNLOCK,'Spear of Adun':s.SPEAR_UNLOCK}.get(category)
    if unlock:return s._progression_owned(ctx,unlock)
    if category=='Mercenaries':
        if name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:
            from slay_run_options import selected_shop_races
            selected=selected_shop_races(ctx)
            return any(race in selected and s._progression_owned(ctx,contract)
                       for race,contract in (('terran',s.TERRAN_CONTRACTS),('zerg',s.ZERG_CONTRACTS)))
        contract=s.PROTOSS_CONTRACTS if name in s.PROTOSS_MERCENARY_ITEMS else s._effective_mercenary_contract_for_item(ctx,name,data)
        return s._progression_owned(ctx,contract) if contract else any(s._progression_owned(ctx,n) for n in (s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS))
    return True

FAST_DELIVERY = 'Progressive Fast Delivery (Terran)'


def raynor_mercenary(ctx):
    from slay_commanders import raynor
    return raynor(getattr(ctx, 'slay_config', {}) or {})


def mercenary_cap(s,name,ctx=None):
    cap = {s.MERC_SPOTTERS:1,s.MERC_SNIPER:1,s.MERC_REPEAT_CONTRACTOR:2,
            s.MERC_REGENERATIVE:1,s.MERC_ELITE:2,s.MERC_ARMORED:3,s.MERC_AFFORDABLE:1}.get(name,3)
    return cap * 2 if cap > 1 and raynor_mercenary(ctx) else cap

def advanced(s,name):
    return name in s.ROYAL_GUARD_UNIT_ITEMS or name in s.PROTOSS_MERCENARY_ITEMS or name.startswith('Primal ') or name=='Tyrannozor' or s._is_mercenary_unit(name,s._item_table().get(name))

def unit(s,name):
    data=s._item_table().get(name)
    return name in s.PROTOSS_MERCENARY_ITEMS or (data is not None and (s._is_unit_or_morph_unlock_type(data.type.display_name) or s._is_mercenary_unit(name,data)))

TECH_PRICES=(100,150,250,300,400)

BRUTAL_TECH_PRICES=(150,250,350,450,600)
TECH_PRICE_KEYS=tuple(f"tech_price_{i}" for i in range(1,6))

def tech_prices(ctx):
    cfg=getattr(ctx,"slay_config",None) or {}
    defaults=BRUTAL_TECH_PRICES if cfg.get("difficulty_preset") in (4,5) else TECH_PRICES
    return tuple(cfg.get(key,default) for key,default in zip(TECH_PRICE_KEYS,defaults))

def technology_price(s,name,ctx=None):
    from slay_item_quality import grade
    return tech_prices(ctx)[grade(s,name)-1]

def base_price(s,name,ctx=None):
    q=max(1,min(5,quality(name)));data=s._item_table().get(name)
    if name in s.DEFENSIVE_STRUCTURE_ITEMS or name in s.DETECTOR_ITEMS:return 150
    if unit(s,name):return 300 if advanced(s,name) else 150
    if name in (s.KERRIGAN_UNLOCK,s.SPEAR_UNLOCK):return (175,225,325,500,850)[q-1]
    if name==s.NOVA_UNLOCK:return (75,125,225,400,750)[q-1]
    if s.shop_category_for_item(name) in ('Kerrigan','Spear of Adun'):return tech_prices(ctx)[q-1]
    if name in (*s.KERRIGAN_CUSTOM_ITEMS,*s.SPEAR_CUSTOM_ITEMS,s.NOVA_BOYFRIEND) or data and (s._is_kerrigan_item(name,data) or s._is_spear_item(name,data) or s._is_nova_campaign_item(name,data)):
        return tech_prices(ctx)[q-1]
    if name in (s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS,*s.MERCENARY_CUSTOM_UPGRADE_ITEMS,*s.MERCENARY_GENERAL_UPGRADE_ITEMS) or s._is_unit_specific_upgrade(name):
        return tech_prices(ctx)[q-1]
    if s.shop_category_for_item(name) in ('Terran Upgrades','Zerg Upgrades','Protoss Upgrades','General Upgrades'):return tech_prices(ctx)[q-1]
    return None

ASSOCIATIONS={
 'Marine':{'Dominion Trooper','Infested Marine','Bulwark Company'},
 'Marauder':{'Aegis Guard'},'Ghost':{"Emperor's Shadow"},'Siege Tank':{'Shock Division','Infested Siege Tank'},
 'Thor':{'Blackhammer'},'Viking':{'Sky Fury'},'Battlecruiser':{'Pride of Augustgrad'},
 'Goliath':{"Emperor's Guardian"},'Warhound':{'Son of Korhal'},'Wraith':{'Night Hawk'},
 'Banshee':{'Night Wolf','Infested Banshee'},'Medivac':{'Field Response Theta'},
 'Diamondback':{'Infested Diamondback'},'Liberator':{'Infested Liberator'},
}

def associated(s,names):
    result=set(names)
    merged={base:set(values) for base,values in s.MERCENARY_BASE_UNIT_EQUIVALENTS.items()}
    for base,values in ASSOCIATIONS.items():merged.setdefault(base,set()).update(values)
    for base,variant in (('Zergling',s.PROTOSS_MERC_ZZ14),('Roach',s.PROTOSS_MERC_RI13),('Hydralisk',s.PROTOSS_MERC_HS16)):
        merged.setdefault(base,set()).add(variant)
    for base,variants in merged.items():
        if not variants.isdisjoint(result):result.add(base)
    return result

def related(s,upgrade,names,table=None):
    return bool(set(s._unit_specific_parent_names(upgrade,table))&associated(s,names))

def install(s):
    if getattr(s,'_balance_20261015',False):return
    s._balance_20261015=True
    from slay_coop_mutators import SEVERITY_OVERRIDES
    s.GOLDEN_GOOSE_MUTATIONS.update(SEVERITY_OVERRIDES)
    s.EFFECT_DESCRIPTIONS['nuclear_structures']='Enemy structures explode on death, damaging nearby enemies of the destroyed structure owner.'
    s.EFFECT_DESCRIPTIONS['drakken_laser_drill_enemy']='An enemy laser drill activates three minutes after your base and mutation spawns are ready and attacks your forces. It cannot attack mission objectives.'
    s.EFFECT_DESCRIPTIONS['sniper_thor']='A powerful long-range Thor appears near your base. It cannot attack mission objectives.'
    s.GOLDEN_GOOSE_MUTATIONS.pop("coop_silence",None)
    s.EFFECT_DESCRIPTIONS['heroes_of_the_storm']='Enemy heroes wander the map. When one dies, your units lose their abilities for a short time. Some heroes may be cloaked.' 
    from slay_adventure_gear import gear_catalog,effect_parts,ECONOMY_RELICS
    for effect,row in gear_catalog()['relic'].items():
        if row.get('authored_description') and not row.get('initial_only') and effect_parts(effect)==[effect]:
            if effect in ECONOMY_RELICS:
                if 'blessing_description' in row:
                    s.EFFECT_DESCRIPTIONS[effect]=row['blessing_description']['enUS']
            else:
                s.EFFECT_DESCRIPTIONS[effect]=row['description']['enUS']
    old_deprecated=s._is_deprecated_item
    s._is_deprecated_item=lambda n,d=None:removed(n) or old_deprecated(n,d)
    old_eligible=s._eligible_to_buy
    s._eligible_to_buy=lambda c,n:not removed(n) and old_eligible(c,n)
    old_can=s.can_buy_shop_item
    def can(c,n):
        if removed(n):return False
        if n in s.MERCENARY_CUSTOM_UPGRADE_ITEMS and s._purchased_count(c,n)>=mercenary_cap(s,n,c):return False
        return old_can(c,n)
    s.can_buy_shop_item=can
    old_description=s.shop_entry_description
    def description(n):
        from slay_zhcn import LANGUAGE
        if n == "Progressive Regenerative Bio-Steel (Terran)":
            return ("人类机械单位脱离战斗后恢复生命。每级提高恢复速度，最高3级。" if LANGUAGE == "zhCN"
                    else "Terran mechanical units regenerate life out of combat. Each level increases the regeneration rate, up to level 3.")
        if n in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:
            descriptions={
                s.MERC_ELITE:('你的所有佣兵生命值和伤害提高25%。','All of your mercenaries gain 25% damage and health.'),
                s.MERC_ARMORED:('你的所有佣兵护甲增加1。','All of your mercenaries gain 1 armor.'),
                s.MERC_REGENERATIVE:('你的所有佣兵每秒恢复1点生命值。','All of your mercenaries regenerate 1 life per second.'),
                s.MERC_SNIPER:('你的所有佣兵射程提高25%，每级最多增加1格。','All mercenaries gain 25% range, up to 1 per level.'),
                s.MERC_AFFORDABLE:('你的所有佣兵招募时消耗的晶体矿和高能瓦斯减半。','All of your mercenaries cost half as many minerals and vespene gas.'),
                s.MERC_REPEAT_CONTRACTOR:('你的所有佣兵招募冷却时间缩短30秒。','Reduce all mercenary recruitment cooldowns by 30 seconds.'),
                s.MERC_SPOTTERS:('你的所有佣兵视野增加5。','All of your mercenaries gain 5 vision range.'),
                s.MERC_SUPPORT_CREW:('佣兵附近的己方非佣兵单位生命值、伤害和护甲提高15%，射程提高15%（每级最多增加0.25格）。','Non-mercenaries near mercenaries gain 15% health, damage and armor plus 15% range (up to 0.25 per level).'),
            }
            zh,en=descriptions[n];cap=mercenary_cap(s,n)
            extra = ('雷诺上限为%d级。' if LANGUAGE=='zhCN' else ' Raynor limit: %d.') % (2*cap) if cap>1 else ''
            return (zh+f'最高{cap}级。' if LANGUAGE=='zhCN' else en+f' Maximum level: {cap}.')+extra
        if n == FAST_DELIVERY:
            return ('每关可立即招募人类佣兵1/3次。雷诺可升至4级，第3/4级为5/7次。' if LANGUAGE=='zhCN' else 'Instant Terran mercenary hires per mission: 1/3. Raynor can reach levels 3/4 for 5/7 hires.')
        text=rules().get('descriptions',{}).get(n)
        if not text:return old_description(n)
        if isinstance(text,dict):
            if 'append' in text:return old_description(n)+'\n'+text.get('append' if LANGUAGE=='zhCN' else 'append_en',text['append'])
            return text.get(LANGUAGE,text.get('enUS',''))
        return text if LANGUAGE=='zhCN' else old_description(n)
    s.shop_entry_description=description
    old_price=s._price_for_item_before_track_discount
    def price(n,c=None):
        value=base_price(s,n,c)
        return old_price(n,c) if value is None else value
    s._price_for_item_before_track_discount=price
    old_counts=s._logic_owned_item_counts
    def counts(c):
        result=old_counts(c).copy()
        for n,num in innate_for(c).items():result[n]=max(num,result.get(n,0))
        return result
    s._logic_owned_item_counts=counts
    old_inject=s.augment_network_items
    def inject(c,items,table):
        old_inject(c,items,table)
        if not s.enabled(c) or not s.state_ready(c):return
        by_code=Counter(i.item for i in items)
        for name,count in innate_for(c).items():
            data=table.get(name)
            if data is None or data.code is None:continue
            for _ in range(max(0,count-by_code[data.code])):items.append(s.NetworkItem(data.code,0,0,int(data.classification)))
    s.augment_network_items=inject
    old_inventory=s.inventory_rows
    s.inventory_rows=lambda c:[r for r in old_inventory(c) if r.get('canonical_name',r.get('name')) not in innate_for(c)]
    old_owned=s._specific_parent_is_owned
    def parent_owned(ctx, name, owned, table):
        if name in owned:
            return True
        cache = getattr(ctx, '_slay_read_cache', None)
        if cache is None:
            family = associated(s, owned)
        else:
            # Callers can supply either the army alone or the army plus the new offers.
            key = ('parent_family', frozenset(owned))
            if key not in cache:
                cache[key] = associated(s, owned)
            family = cache[key]
        return name in family or old_owned(ctx, name, owned, table)
    s._specific_parent_is_owned = parent_owned
    # A settled victory opens the next node by itself. The post-battle reward
    # queue is optional and stays claimable from the route, so it must not gate
    # can_launch: every reward offer is derived from persisted state (run seed +
    # mission id), so claiming later cannot change or duplicate what is queued.
    old_render=s.shop_render_states
    def render(c,names,**kw):
        result=old_render(c,names,**kw)
        for n,(b,can_buy,p) in list(result.items()):
            if removed(n) or n in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:result[n]=(b,s.can_buy_shop_item(c,n),p)
        return result
    s.shop_render_states=render
