"""Journey hero training. Only server-issued facility quotes can spend points."""
from functools import lru_cache
from pathlib import Path
import json
import random
from slay_commanders import data, kerrigan_build, recruitment_id
from slay_expedition import transaction

K, S = "kerrigan", "stukov"

# Stable one-based wire ids. 1..12 native, 13..30 new, 31+ existing passives.
K_NAMES = ("Leaping Strike", "Psionic Shift", "Apocalypse", "Spawn Leviathan", "Drop-Pods",
           "Immobilization Wave", "Kinetic Blast", "Crushing Grip", "Mend", "Wild Mutation",
           "Spawn Banelings", "Assimilation Aura", "Chain Reaction", "Infest Broodlings",
           "Heroic Fortitude", "Ability Efficiency", "Fury")
S_KEYS = ("K5SpawnBanelings", "@virus", "K5Apocalypse", "@elite_guard", "@cellular_duplication",
          "@plague", "K5ChainLightning", "@corrosive", "@conversion", "K5CrushingGrip",
          "K5HeroicFortitude", "K5PsiStrike", "K5WildMutation", "K5Mend", "K5Cooldowns",
          "K5InfestBroodlings", "K5Fury", "K5AutoExtractor", "K5CreepBonuses", "K5GasBonuses",
          "K5ZerglingRespawn")
NATIVE = {
    K: {i if i <= 12 else i+18: f"{name} (Kerrigan {'Ability' if i<=12 else 'Passive'})"
        for i,name in enumerate(K_NAMES,1)},
    S: {i if i <= 12 else i+18: key if key.startswith('@') else 'slay_stukov_hero::'+key
        for i,key in enumerate(S_KEYS,1)}
}
PRICES = {K: {7:4,8:5,9:6,10:6,31:7,32:7,33:8,34:9},
          S: {10:4,12:5,7:6,11:6,31:7,32:7,33:8,34:9}}

# The mutation tree owns these skills in Kerrigan journeys. The stable native
# ids are still used by the command card and by previously purchased unlocks.
@lru_cache(maxsize=1)
def tree_skills():
    from slay_kerrigan_catalog import TALENTS
    return frozenset(NATIVE[K][row[4]] for row in TALENTS if row[4])

def retired_cost(book):
    # Only paid training entries qualify. Exclude ordinary purchases, gifted items
    # and rolled-back purchases. Derive the balance without mutating the save.
    native=set(book.get('native',()))
    if not native:return 0
    return min(book.get('spent',0),sum(cost for i,cost in PRICES[K].items()
               if NATIVE[K][i] in native and NATIVE[K][i] in tree_skills()))

def spent_points(book,h):
    return book.get('spent',0)-(retired_cost(book) if h==K else 0)

@lru_cache(maxsize=1)
def skills():
    return json.loads(Path(__file__).with_name('hero_skills.json').read_text('utf8'))

def page(hero, i):
    if i >= 23: return 'passive'
    if i <= (6 if hero == K else 5) or i in (13,14): return 'manual'
    return 'auto'

def ledger(s,c,h):
    return data(s,c).get('training',{}).get(h,{})

def unlocked(s,c,h,counts):
    from slay_stukov_hero import STUKOV_HERO_UNLOCK
    from slay_stukov_lab import enabled
    if h == S and not enabled(c): return False
    from slay_run_options import disabled_items
    if (s.KERRIGAN_UNLOCK if h==K else STUKOV_HERO_UNLOCK) in disabled_items(s,c):return False
    return bool(counts.get(s.KERRIGAN_UNLOCK if h==K else STUKOV_HERO_UNLOCK))

def owned(s,c,h,counts,level,book):
    from slay_run_options import disabled_items
    from slay_stukov_hero import specs
    from slay_stukov_lab import lab,ASCENSION_TIERS
    disabled=set(disabled_items(s,c))
    have=set(book.get("learned",[]))
    for i,key in NATIVE[h].items():
        if key.startswith('@'):
            if key=='@plague' or (key=='@virus' and level>=120) or any(
                level>=lv and lab(s,c).get(field)==key[1:] for field,lv,_,_ in ASCENSION_TIERS):
                have.add(i)
        elif key not in disabled and counts.get(key,0)>0 and (h==K or level>=specs()[key].get('required_level',0)):
            have.add(i)
    if h==K:
        from slay_kerrigan import native_skills
        have.update(i for i in native_skills(s,c) if NATIVE[K][i] not in disabled)
        for i,key in enumerate((s.KERRIGAN_RECKLESS_POWER,s.KERRIGAN_RECKLESS_SPEED),36):
            if counts.get(key) and key not in disabled: have.add(i)
    return have

def listing(s,c,h,level):
    from slay_run_options import disabled_items
    from slay_stukov_hero import specs
    disabled=set(disabled_items(s,c))
    for i,row in enumerate(skills()[h],13):
        yield i,'',row['price'],row['level'],('需解锁病毒飞升' if h==S and i==30 and level<120 else '')
    for i,price in PRICES[h].items():
        key=NATIVE[h][i]
        if key in disabled or (h==K and key in tree_skills()):continue
        lv=specs()[key].get('required_level',0) if h==S else 1
        yield i,key,price,lv,''

def stock(s,c,h,cycle,level,have,catalog):
    book=data(s,c).setdefault('training',{}).setdefault(h,{})
    previous=set(book.get('offers',[]))
    stale=h==K and book.get('offer_cycle')==cycle and bool(previous-catalog.keys())
    if book.get('offer_cycle')!=cycle or stale:
        pool=[i for i in catalog if i not in have]
        rng=random.Random(f"{c.slay_config.get('run_seed')}:{h}:training:{cycle}")
        rng.shuffle(pool)
        # Prefer level-eligible skills and avoid repeats when the pool permits.
        pool.sort(key=lambda i:(bool(catalog[i][3]) or catalog[i][2]>level,i in previous))
        if stale:
            # Do not reroll the rest of this floor, including sold cards.
            pool=[i for i in book['offers'] if i in catalog]+[i for i in pool if i not in previous]
        book.update(offer_cycle=cycle,offers=pool[:4])
        s._persist_state(c)
    return book['offers']

def execute(s,c,h,rev,cycle,op,i=0):
    if recruitment_id(c.slay_config)!=h or cycle!=s.victory_count(c):return False
    counts=s._logic_owned_item_counts(c)
    if not unlocked(s,c,h,counts):return False
    book=ledger(s,c,h)
    if rev!=book.get('revision',0):return False
    level,_,balance=kerrigan_build(s,c,h)
    have=owned(s,c,h,counts,level,book)
    if op=='buy' and (book.get('offer_cycle')!=cycle or i not in book.get('offers',[])):return False
    def commit():
        b=data(s,c).setdefault('training',{}).setdefault(h,{})
        if op=='buy':
            row=next((r for r in listing(s,c,h,level) if r[0]==i),None)
            if not row or row[4] or level<row[3] or balance<row[2] or i in have:return False
            _,key,price,_,_=row
            if key:
                if counts.get(key) or s.state(c).get('purchases',{}).get(key):return False
                from slay_features import award
                award(s,c,[key])
                if s.state(c)['purchases'].get(key)!=1:raise ValueError('未能授予技能')
                b.setdefault('native',[]).append(key)
            else:
                b.setdefault('learned',[]).append(i)
            b['spent']=b.get('spent',0)+price
            if b.get('prepare')!=cycle:b['undo']={}
            b['prepare']=cycle
            b.setdefault('undo',{})[str(i)]=price
        elif op=='undo':
            if not isinstance(i,int) or b.get('prepare')!=cycle:return False
            if h==K and NATIVE[K].get(i) in tree_skills():return False
            price=b.get('undo',{}).get(str(i))
            if not price or b.get('spent',0)<price:return False
            if i in b.get('learned',[]):b['learned'].remove(i)
            else:
                key=NATIVE[h].get(i)
                purchases=s.state(c).get('purchases',{})
                if key not in b.get('native',[]) or purchases.get(key)!=1:return False
                del purchases[key]
                b['native'].remove(key)
            del b['undo'][str(i)]
            b['spent']-=price
        elif op=='reserve' and i in (0,25,50):b['reserve']=i
        else:return False
        b['revision']=rev+1
        return True
    return transaction(s,c,commit)

def snapshot(panel,counts,level,balance):
    from inventory import item_visuals
    from slay_stukov_hero import lab_passive_text
    from secrets import token_hex
    from slay_zhcn import tr
    s,c,h=panel.rules,panel.ctx,panel.commander
    if not unlocked(s,c,h,counts):return None
    book=ledger(s,c,h)
    have=owned(s,c,h,counts,level,book)
    def quote(*args):
        token=token_hex(12)
        panel.lab_actions[token]=(execute,(h,book.get('revision',0),s.victory_count(c),*args))
        return token
    rows=[]
    catalog={i:(key,price,lv,reason) for i,key,price,lv,reason in listing(s,c,h,level)}
    cycle=s.victory_count(c)
    for i in stock(s,c,h,cycle,level,have,catalog):
        if i not in catalog:continue
        key,price,lv,reason=catalog[i]
        if not key:
            skill=skills()[h][i-13]
            name,desc,icon=skill['name'],skill['desc'],'slay_assets/icons/'+skill['icon']+'.png'
            if skill['energy']: desc+=f"　消耗 {skill['energy']} 能量 · 冷却 {skill['cooldown']} 秒"
        else:
            name,desc=lab_passive_text(c,key) or (s.shop_entry_display_name(key),s.shop_entry_description(key))
            name,desc=tr(name).split('（')[0],tr(desc)
            icon=item_visuals(s,key)['icon']
        kind=page(h,i)
        active=i in have
        status='已掌握' if active else reason or (f'{lv} 级解锁' if level<lv else '点数不足' if balance<price else '')
        rows.append(dict(id=str(i),name=name,description=desc,icon=icon,price=price,level=lv,
                         category=kind,source='legacy' if key else 'new',
                         undo=quote('undo',i) if book.get('prepare')==s.victory_count(c) and str(i) in book.get('undo',{}) else '',
                         owned=active,status=status,token='' if status else quote('buy',i)))
    return dict(cycle=cycle,revision=book.get('revision',0),rows=rows,
                spent=spent_points(book,h),reserve=book.get('reserve',25),
                reserves=[quote('reserve',i) for i in (0,25,50)])

def packet(s,c):
    h=recruitment_id(c.slay_config)
    if h not in (K,S):return
    counts=s._logic_owned_item_counts(c)
    if not unlocked(s,c,h,counts):return
    book=ledger(s,c,h)
    level=kerrigan_build(s,c,h)[0]
    have=owned(s,c,h,counts,level,book)
    return '?SpireHeroes %d %d %s'%(1 if h==K else 2,book.get('reserve',25),
        ''.join('1' if i in have else '0' for i in range(1,40)))

async def sync(bot):
    if not bot.setup_done or not bot.slay_engine_ready or not bot.slay_extensions_ready:return
    if recruitment_id(bot.ctx.slay_config) not in (K,S):return
    import time
    now=time.monotonic()
    if now<getattr(bot,'training_next',0):return
    bot.training_next=now+2
    from slay_checkpoint_attempt import battle_view
    from worlds.sc2 import slay_the_starcraft as s
    from slay_performance import read_scope
    try:
        with battle_view(s,bot),read_scope(bot.ctx):
            command=packet(s,bot.ctx)
        if command and command!=getattr(bot,'training_packet',None):
            await bot.chat_send(command)
            bot.training_packet=command
    except Exception:
        __import__('logging').getLogger('Starcraft2').exception('Hero skill sync failed')
