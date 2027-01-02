"""Second-sector ancient gifts and their journey state."""
import random
from slay_expedition import records

GIFTS = {
    'sequence': ('超级进化序列', '进化你的指挥官遗物，保留已有能力并获得一项专属效果。'),
    'stone': ('它山之石', '获得最多 5 种同种族的池外单位，每种附带 3 项自身科技。每缺少 1 种单位，额外获得 2 项当前可用的科技。'),
    'chaos': ('混乱基因', '每次战斗胜利额外获得一次抽取刷新。商店可同时锁定两项科技。'),
    'will': ('自由意志', '每次选定抽取的科技后，额外获得一项单位池内的随机科技。仅渐进式科技可重复获得。'),
    'core': ('异虫核心', '每获得一种单位，获得三件随机消耗品。'),
}
EVOLUTION = {
    'raynor':'训练普通单位时，有 30% 的概率将其变为对应的佣兵。可同时启用两份盟友承诺，增援和持续效果均可叠加。',
    'kerrigan':'凯瑞甘的等级上限提高至 200，六项属性的加点上限翻倍。吞噬额外获得1点异变，霸权达到100时增加1个虫母席位，最终进化后可掌握第三个终极天赋。',
    'artanis':'己方单位阵亡时，每占用 1 点补给，就对击杀者释放 1 发太阳轰炸，每发造成 20 点基础伤害。',
    'mengsk':'皇家卫队获得的经验提高50%，铁巢指挥所建造上限增加1座。',
    'stukov':'被感染机械单位的生物质上限翻倍，被感染的移民营建造上限增加 5。',
    'dehaka':'每场战斗胜利额外获得一次器官抽取和一次基因抽取。',
}

def has(s,ctx,key):
    effect='overmind_'+key
    rooms=s.state(ctx).get('rooms',{})
    disabled=rooms.get('disabled_items',())
    return effect in rooms.get('expedition',{}).get('gear',{}).get('relics',()) and effect not in disabled and 'relic::'+effect not in disabled

def level_cap(s,ctx,hero):
    if hero == 'stukov':
        from slay_stukov_hero import HERO_LEVEL_CAP
        return HERO_LEVEL_CAP
    return 200 if hero=='kerrigan' and ctx.slay_config.get('commander_id')==hero and has(s,ctx,'sequence') else 100

def options(s,ctx,mid):
    rng=random.Random(f"{ctx.slay_config.get('run_seed')}:overmind:{mid}")
    return [dict(id='overmind_'+k,relic='overmind_'+k,title=GIFTS[k][0],initial=True)
            for k in rng.sample(sorted(GIFTS),3)]

def acquired(s,ctx,key,mid):
    state=records(s,ctx)
    if key=='overmind_chaos':
        state['chaos_initial_wins']=s.victory_count(ctx)
    if key!='overmind_stone':return
    if 'overmind_stone_grants' not in state:
        grant_stone(s,ctx,mid)


def grant_stone(s,ctx,mid,legacy=False):
    from slay_balance import removed, unit
    from slay_commanders import specialty_items
    from slay_features import display_related_tech
    from slay_initial_relics import grant_items, sample
    from slay_legendary_research import ROWS
    from slay_local_item_ids import RESEARCH_NAMES
    from slay_reward_roster import roster
    from slay_run_options import disabled_items
    from slay_stukov_culture import ADVANCED
    from slay_checkpoint_cards import eligible_cards
    from slay_meta_tech import TECH
    from slay_performance import read_scope
    from slay_shop_stock import stock_scope

    state=records(s,ctx)
    rng=random.Random(f"{ctx.slay_config.get('run_seed')}:outside:{mid}")
    table=s._item_table()
    owned=s._owned_unlock_names(ctx)
    commander=ctx.slay_config.get('commander_id')
    home=set(roster(s,ctx) or ()) | set(specialty_items(s,commander))
    if commander=='stukov':home.update(ADVANCED)
    races=set(ctx.slay_config.get('races',()))
    disabled=set(disabled_items(s,ctx))
    manually_disabled=set(s.state(ctx).get('rooms',{}).get('disabled_items',()))
    old_units=list(state.get('overmind_foreign_units',())) if legacy else []
    old_grants=set(state.get('overmind_stone_grants',())) if legacy else set()

    def research(name):
        return [(tech,level) for tech,level in display_related_tech(ctx,name)
                if tech in table and tech not in manually_disabled and tech not in RESEARCH_NAMES
                and not unit(s,tech) and not removed(tech) and tech not in s.MERCENARY_CUSTOM_UPGRADE_ITEMS
                and not s._is_general_upgrade_item(tech) and not s._is_explicit_race_global_upgrade(tech)
                and not s._is_mercenary_general_upgrade(tech,table[tech])
                and (tech in ROWS or s._is_unit_specific_upgrade(tech,table))]

    with read_scope(ctx),stock_scope(ctx):
        counts=s._logic_owned_item_counts(ctx)
        def room(name):
            cap=TECH[name][3] if name in TECH else s._duplicate_owned_cap(name,table[name]) or 1
            return max(0,cap-max(counts.get(name,0),s.purchased_count(ctx,name)))
        packages={}
        for name in sorted((set(table)|set(s.PROTOSS_MERCENARY_ITEMS))-home-set(owned)-manually_disabled):
            if not unit(s,name) or s.purchased_count(ctx,name)>0:continue
            if name in s.PROTOSS_MERCENARY_ITEMS:race='protoss'
            else:
                item=table[name]
                if item.code is None or s._is_deprecated_item(name,item):continue
                race=item.race.name.lower()
            if race not in races:continue
            options={tech for tech,level in research(name) if room(tech)>0}
            if len(options)>=3:packages[name]=options
        units=old_units+sample(rng,set(packages)-set(old_units),5-len(old_units))
        unit_techs={}
        added=[]
        for name in units:
            related=research(name)
            prior=sorted({tech for tech,_ in related if tech in old_grants})[:3] if name in old_units else []
            options={tech for tech,_ in related if room(tech)>0}-set(prior)
            picks=sample(rng,options-set(added),3-len(prior))
            picks+=sample(rng,options-set(picks),3-len(prior)-len(picks))
            added.extend(tech for tech in picks if tech not in added)
            unit_techs[name]=prior+picks
        # Evaluate usable compensation against the original roster.
        pool={n:room(n) for n in eligible_cards(s,ctx) if n in table and n not in disabled
              and not unit(s,n) and not removed(n)}
        if commander=='dehaka':
            from slay_dehaka_shop import rows
            pool={n:r['max_purchase_level']-s.purchased_count(ctx,n) for n,r in rows().items() if n not in disabled}
        for n in added:
            if n in pool:pool[n]-=1
        compensation=[]
        for _ in range(2*(5-len(units))):
            available=sorted(n for n,levels in pool.items() if levels>0)
            if not available:break
            n=rng.choice([n for n in available if n not in compensation] or available)
            compensation.append(n)
            pool[n]-=1
    state['overmind_foreign_units']=units
    new=[n for n in units if n not in old_units]+added
    state['overmind_stone_grants']=list(state.get('overmind_stone_grants',()))+new+compensation
    ctx.slay_foreign_gift=frozenset(new)
    try:
        grant_items(s,ctx,new)
    finally:
        del ctx.slay_foreign_gift
    for n in compensation:grant_items(s,ctx,[n])
    state['overmind_stone_packages']=unit_techs
    state['overmind_stone_compensation']=compensation


def migrate_stone(s,ctx):
    state=records(s,ctx)
    if 'overmind_stone_grants' in state and 'overmind_stone_packages' not in state:
        from slay_expedition import transaction
        transaction(s,ctx,lambda:grant_stone(s,ctx,'migration',legacy=True))


def unit_drops(s,ctx,names):
    if not has(s,ctx,'core'):return
    from slay_balance import unit
    from slay_adventure_gear import available_catalog,add_gear,gear
    pool=sorted(available_catalog(ctx,'potion'))
    for name in names:
        if not (unit(s,name) or name.startswith("dehaka_unit::")) or not pool:continue
        state=records(s,ctx)
        serial=state.get('overmind_core_serial',0)
        state['overmind_core_serial']=serial+1
        rng=random.Random(f"{ctx.slay_config.get('run_seed')}:core:{serial}")
        for effect in rng.choices(pool,k=3):
            if not add_gear(s,ctx,'potion::'+effect):
                gear(s,ctx).setdefault('inventory_overflow',[]).append(effect)

def free_tech(s,ctx,loc,selected):
    if not has(s,ctx,'will'):return
    from slay_reward_roster import roster
    from slay_features import award,related_tech
    from slay_performance import invalidate
    from slay_run_options import disabled_items
    invalidate(ctx)
    table=s._item_table()
    counts=s._logic_owned_item_counts(ctx)
    disabled=set(disabled_items(s,ctx))
    choices=set()
    from slay_balance import unit
    from slay_unit_removal import orphaned_technology
    for member in sorted(roster(s,ctx) or ()):
        for name,level in related_tech(ctx,member):
            if orphaned_technology(s,ctx,name):continue
            if name not in table or unit(s,name) or name in disabled or s._is_deprecated_item(name,table[name]):continue
            cap=s._duplicate_owned_cap(name,table[name]) or 1
            if not (s._is_stackable_progressive_item(name) or name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS):cap=1
            copies=max(level,counts.get(name,0),s.purchased_count(ctx,name),int(selected==name))
            if copies<cap:choices.add(name)
    if choices:
        award(s,ctx,[random.Random(f"{ctx.slay_config.get('run_seed')}:will:{loc}").choice(sorted(choices))])
