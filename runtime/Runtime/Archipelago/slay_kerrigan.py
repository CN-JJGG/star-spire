"""Leviathan journey state. Victories use shop_economy's immutable battle receipt."""
import random
import zlib
import slay_kerrigan_army as army_lab
from collections import Counter
from xml.etree import ElementTree as ET

from slay_commanders import data, recruitment_id
from slay_expedition import records, transaction
from slay_kerrigan_catalog import (QUEENS, QUEEN_TECH, QUEEN_QUALITY, FIRST_SUPPORT, TALENTS,
                                   THREATS, GENES, FORMS, WORLDS, SQUADS, RELICS, icon)

DISPOSITIONS = {'hold':('占领',3),'infect':('感染',2),'eat':('吞噬',2),'destroy':('毁灭',3),'spare':('放过',2)}
MILESTONES = ((5,20),(12,50),(18,75),(23,100))
HOLD_LIMITS = {2:3,3:3,4:4,5:4,6:4,7:4,9:4}
REQUIRED = (0,3,7,12,16)
DOCTRINE_COSTS = ((300,2),(400,3))  # per unit: credits + mutation points, then credits + hero points
# Keep KaTalent 1..27 on the wire. Niadra's overseer uses KaEye rather
# than KaS8 and is the last digit, despite being the eighth display row.
SPECIALTY_IDS = (*range(1,8),28,*range(8,28))
QUEEN_SKILLS = {
    i:tuple(skill for skill,row in zip(SPECIALTY_IDS,army_lab.SPECIALTIES,strict=True) if row[0]==str(i))
    for i in range(1,len(QUEENS)+1)
}

def enabled(c):
    return recruitment_id(getattr(c,'slay_config',{})) == 'kerrigan'

def ledger(s,c):
    d=data(s,c).setdefault('leviathan',{})
    if 'recruited' not in d:
        # Old saves recorded appointments, not paid unlocks. Remove the
        # ineligible evolutions from the points calculation, without crediting
        # a second refund to the balance on each reload.
        d['recruited']=[]
        if d.get('queens'):d['queens']=[1]
        if 'up' in d:d['up']=[1] if 1 in d['up'] else []
        if d.get('seal')!=1 or 1 in d.get('up',[]):d.pop('seal',None)
        d.pop('will',None)
        d.pop('doctrine',None)
        d.pop('specialty',None)
        d.pop('specialty_v1',None)
    if 'conquest_version' not in d:
        # Preserve earned points, former infantry, occupied worlds and unspent choices.
        # Never replay a purchase, grant, or victory when loading a legacy save.
        roster=[]
        past=d.get('history',[])
        military=0
        for n,p in enumerate(past,1):
            if p['action']=='hold':
                p.setdefault('since',n)
                if p['world']==3:
                    military+=1
                    if military<=3:roster.append(1)
            if p['action']=='infect':roster.append(1)
        d.setdefault('army',roster[:20])
        d.setdefault('wins',len(past))
        d['overflow']=2*d.get('overflow',0)
        d['conquest_version']=2
    return d

def council(d):
    unlocked={1,*(n for n in d.get('recruited',()) if type(n) is int and 2<=n<=len(QUEENS))}
    appointed=list(dict.fromkeys(n for n in d.get('queens',[1]) if n in unlocked))
    return unlocked,appointed,unlocked.intersection(d.get('up',()))

def doctrine_ranks(d):
    """Legacy whole-queen purchases retain both their unlocks and original point price."""
    ledger=d.get('doctrine',{})
    if not isinstance(ledger,dict):return {}
    unlocked=council(d)[0]
    return {str(i):ledger[str(i)] for i in unlocked
            if type(ledger.get(str(i))) is int and ledger[str(i)] in (1,2)}

def specialty_ranks(d):
    ledger=d.get('specialty',{})
    if not isinstance(ledger,dict):ledger={}
    legacy=doctrine_ranks(d)
    ranks={}
    for i in council(d)[0]:
        base=legacy.get(str(i),0)
        for skill in QUEEN_SKILLS[i]:
            n=ledger.get(str(skill))
            ranks[skill]=max(base,n) if type(n) is int and n in (1,2) else base
    return ranks

def doctrine_cost(d):
    legacy=doctrine_ranks(d)
    paid=specialty_ranks(d)
    # Unversioned saves already paid 1 mutation / 2 hero points per unit.
    # Freeze those ranks on the first purchase at the new tariff. Never
    # recalculate credits, which are already accounted for in state.spent.
    original=d.get('specialty_v1',d.get('specialty',{}))
    if not isinstance(original,dict):original={}
    mutation=2*len(legacy)
    evolution=5*sum(n==2 for n in legacy.values())
    for i,skills in QUEEN_SKILLS.items():
        base=legacy.get(str(i),0)
        for skill in skills:
            rank=paid.get(skill,0)
            old=original.get(str(skill))
            if type(old) is not int or old not in (1,2):old=0
            if base<1<=rank:mutation+=1 if old>=1 else DOCTRINE_COSTS[0][1]
            if base<2<=rank:evolution+=2 if old==2 else DOCTRINE_COSTS[1][1]
    return mutation,evolution

def doctrine_gate(d,ultimate):
    if ultimate:return 2
    return int(d.get('power',0)>=50 or int(d.get('ranks',{}).get('36',0))>0)

def queen_price(c,i):
    from slay_balance import tech_prices
    from slay_run_options import normalize_shop_prices
    if i==1:return 0
    base=tech_prices(c)[QUEEN_QUALITY[i-1]-1]
    percent=normalize_shop_prices(dict(c.slay_config))['shop_tech_price_percent']
    return max(1,(int(base)*percent+50)//100)

def queen_offer(key):
    i=QUEEN_TECH[key]
    name,base,_,_,pic=QUEENS[i-1]
    return dict(name='虫母招募 · '+name,description='本次旅程解锁'+name+'，在虫母议会任命后生效。'+base,
                icon=icon(pic),quality=QUEEN_QUALITY[i-1],queenId=str(i))

def queen_stock(s,c,shelf,cycle):
    # Roll the Evolution Chamber first so the point shop can offer a different
    # recruit. Keep both rolls out of the general facility and reward pools.
    unlocked,_,_=council(ledger(s,c))
    pool=[key for key,i in QUEEN_TECH.items() if i not in unlocked]
    if not pool:return None
    seen=shelf.setdefault('queen_seen',{})
    rng=random.Random(f"{c.slay_config.get('run_seed')}:{cycle}:council")
    rng.shuffle(pool)
    key=min(pool,key=lambda k:seen.get(k,-1))
    seen[key]=cycle
    return key

def recruit(s,c,key):
    if not enabled(c) or key not in QUEEN_TECH:return False
    d=ledger(s,c)
    i=QUEEN_TECH[key]
    if i in council(d)[0]:return False
    # Buying a recruitment never restores stale seats, marks or ranks.
    for field in ('queens','up'):
        if i in d.get(field,()):d[field]=[n for n in d[field] if n!=i]
    if d.get('seal')==i:d.pop('seal')
    if i==5:d.pop('will',None)
    if 'doctrine' in d:d['doctrine']=doctrine_ranks(d)
    if 'specialty' in d:d['specialty']={str(k):v for k,v in specialty_ranks(d).items() if v}
    if 'specialty_v1' in d:
        history=d['specialty_v1']
        d['specialty_v1']={k:min(v,history[k]) for k,v in d.get('specialty',{}).items()
                           if isinstance(history,dict) and type(history.get(k)) is int and history[k] in (1,2)}
    d['recruited'].append(i)
    d['revision']=d.get('revision',0)+1
    return True

def relics(s,c):
    # Relic disabling was retired. Old disabled_items entries must not
    # suppress either the chamber slots or the in-game benefits.
    owned=records(s,c).get('gear',{}).get('relics',())
    return {i for i in range(1,len(RELICS)+1) if 'kh_swarm_'+str(i) in owned}

def stage(power):
    return sum(power>=line[0] for line in THREATS)-1

def power_change(d,delta,sector=None,conquered=None):
    power=d.get('power',0)
    sector=sector or d.get('act',1)
    line={1:30,2:60}.get(sector)
    if line and delta>0:
        full=min(delta,max(0,line-power))
        reduced,d['half']=divmod(delta-full+d.get('half',0),2)
        delta=full+reduced
    total=max(0,power+delta)
    if conquered is not None:
        floor=max((v for n,v in MILESTONES if n<=conquered),default=0)
        total=max(total,floor)
    d['power']=min(total,100)
    d['overflow']=d.get('overflow',0)+max(0,total-100)
    return d['power']-power

def ranks(d):
    return [int(d.get('ranks',{}).get(str(i),0)) for i in range(1,49)]

def native_skills(s,c):
    if not enabled(c):return set()
    return {row[4] for row,r in zip(TALENTS,ranks(ledger(s,c))) if r and row[4]}

def requirements(i):
    return REQUIRED[tier(i)]

def tier(i):
    return (0,0,1,1,1,2,2,2,3,3,3,4)[i%12]

def valid_tree(levels,limit):
    if sum(levels[11::12])>limit:return False
    for group in range(0,48,12):
        spent=0
        for offset,r in enumerate(levels[group:group+12]):
            if r and spent<requirements(offset):return False
            spent+=r
    return True

def history(d,choice):
    return [x['world'] for x in d.get('history',[]) if x['action']==choice]

def act(s,c):
    # Always use the playable sector, never the one being previewed.
    nodes=s.nodes(c)
    frontier=s.current_frontier(c)
    return int(nodes.get(frontier[0],{}).get('act',1) if frontier else ledger(s,c).get('act',1))

def slots(d,rel,evolved):
    return min(8,1+stage(d.get('power',0))+(1 in rel)+(d.get('form')==3)
               +int(bool(d.get('ranks',{}).get('36')))+int(evolved and d.get('power')==100))

def territory_duration(d,p,rel,index):
    age=max(0,d.get('wins',len(d.get('history',())))-p.get('since',index))
    return max(0,(12 if 11 in rel else 10)-age)

def territories(d,rel=()):
    for i,p in enumerate(d.get('history',()),1):
        if p['action']!='hold':continue
        left=territory_duration(d,p,rel,i)
        if left>0:
            yield left,20+{1:10,8:15}.get(p['world'],0)

def income(d,rel=()):
    return sum(amount for _,amount in territories(d,rel))

def gene_due(d,planet,rel):
    return bool(planet.get('bonus') or 6 in rel or len(history(d,'eat'))%2==0)

def army_offers(c,planet,rel):
    # A preview, cancel or load must never roll another squad.
    rng=random.Random(f"{c.slay_config.get('run_seed')}:legion:{planet['id']}:{planet.get('won',0)}")
    weights=[row[2] for row in SQUADS]
    for i in {3:(5,7),4:(4,)}.get(planet['world'],()):
        weights[i-1]*=2
    result=[]
    for _ in range(2 if 10 in rel else 1):
        code=rng.choices(range(1,8),weights=weights)[0]
        weights[code-1]=0
        name,desc,_=SQUADS[code-1]
        result.append(dict(id=str(code),name=name,desc=desc))
    return result

def capped(d,w):
    return w in HOLD_LIMITS and (history(d,'hold').count(w)>=HOLD_LIMITS[w]
        or w==3 and len(d.get('army',()))>=20)

def mission_key(c,mid):
    attempt=getattr(c,'slay_kh_attempt',0)
    return zlib.crc32(f"Kh:{c.slay_config.get('run_seed')}:{mid}:{attempt}".encode())%2000000000+1

def freeze(c,mid):
    from slay_battle_potions import bank_paths
    def modified(path):
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return 0
    for path in sorted(bank_paths(), key=modified, reverse=True):
        try:
            section=ET.parse(path).find(".//Section[@name='Leviathan']")
            if section is None:continue
            v={k.get('name'):int(k.find('Value').get('int','0')) for k in section.findall('Key') if k.find('Value') is not None}
            if v.get('Battle')==mission_key(c,mid):return v
        except (ValueError,OSError,ET.ParseError):
            continue
    return {}

def _planet(c,mid,node):
    from worlds.sc2.mission_tables import lookup_id_to_mission
    from slay_zhcn import tr
    m=lookup_id_to_mission.get(int(node.get('launch_mission_id') or mid))
    name=getattr(m,'mission_name','')
    sector=int(node.get('act',1))
    world=random.Random(f"{c.slay_config.get('run_seed')}:planet:{mid}").randint(1,8)
    for index,keys in ((5,('All-In','Gates of Hell','Shatter the Sky','Belly of the Beast','Fire in the Sky','Old Soldiers')),
            (6,('Harvest of Screams','Shoot the Messenger','Enemy Within')),
            (4,('Waking the Ancient','The Crucible','Supreme')),
            (7,('The Dig','The Infinite Cycle','Temple of Unification','Phantoms of the Void')),
            (8,('Media Blitz','Death From Above','The Reckoning','Brothers in Arms'))):
        if name.startswith(keys):world=index
    # One guaranteed before the epilogue, then two victories before its finale.
    if sector>=4 or sector==3 and (node.get('boss') or node.get('high_risk')):world=9
    return dict(id=str(mid),world=world,name=(tr(name) if name else f'战区 {mid}')+' · 卫星殖民地')

def credits(s,c,amount):
    room=s.state(c).setdefault('rooms',{})
    room['credit_bonus']=int(room.get('credit_bonus',0))+amount

def victory(s,c,mid,*,developer=False):
    from slay_boss_factors import is_boss
    from slay_checkpoint_attempt import pending
    from worlds.sc2.locations import LocationType,lookup_location_id_to_type
    d=ledger(s,c)
    node=s.node(c,mid) or {}
    row=pending(s,c) or {}
    stats=row.get('kh_stats',{}) if not developer and row.get('mid')==mid else {}
    army_lab.award(s,c,d,stats.get("Companies",0),mid)
    boss=is_boss(node,c.slay_config)
    sector=int(node.get('act',1))
    gain=6 if sector>=4 else 3 if boss else 2 if node.get('high_risk') else 1
    checks=set(c.locations_for_mission_id(mid))
    done=set(row.get('locations',()))
    if not developer: done.update(getattr(c,'checked_locations',()))
    from slay_raynor_bounty import _sides
    from worlds.sc2.client import get_location_id
    sides={get_location_id(mid,n) for n in _sides(c,mid)} & checks
    challenge={n for n in checks if lookup_location_id_to_type.get(n)==LocationType.CHALLENGE}
    gain+=int(any(group and group<=done for group in (sides,challenge)))
    rel=relics(s,c)
    guards=max(0,min(10,stats.get('Guards',0)))
    captains=max(0,min(5,stats.get('Captains',0)))
    cash=income(d,rel)+guards*(15 if 4 in rel else 0)+captains*(90 if 8 in rel else 25)
    credits(s,c,cash)
    gain=power_change(d,gain-int(bool(stats.get('Died'))),sector)
    d.update(act=sector,wins=d.get('wins',0)+1,undo={},revenge=max(0,d.get('revenge',0)-1),
             mercy=max(0,d.get('mercy',0)-1),harvest=0,rift=max(0,d.get('rift',0)-1),
             extra=d.get('extra',0)+2*boss,revision=d.get('revision',0)+1,
             last=f'上场战斗 · 霸权 {gain:+d}　额外军费 +{cash}'+('　异变 +2' if boss else ''))
    planet=_planet(c,mid,node)
    planet.update(sector=sector,won=d['wins'])
    if any(p['id']==planet['id'] for p in d.get('pending',())):
        planet['id']+=f"-{d['wins']}"
    d.setdefault('pending',[]).append(planet)

def _genes(c,d,planet,rel):
    if not gene_due(d,planet,rel):return []
    pool=sorted(set(range(1,13))-set(d.get('genes',())))
    rng=random.Random(f"{c.slay_config.get('run_seed')}:dna:{planet['id']}")
    rng.shuffle(pool)
    pool.sort(key=lambda n:n!=WORLDS[planet['world']-1][3])
    return [dict(id=str(i),name=GENES[i-1][0],desc=GENES[i-1][1]) for i in pool[:3+(3 in rel)]]

def _options(d,planet,rel,evolved):
    if planet.get('bonus'):
        if set(range(1,13)).issubset(d.get('genes',())):
            return [dict(id='eat',name='获得异变点数',desc='已集齐所有星球基因，改为获得1点异变点数。')]
        return [dict(id='eat',name='吸收基因',desc='选择一种尚未获得的星球基因。')]
    w=planet['world']
    _,hold,destroy,_=WORLDS[w-1]
    actions=len(d.get('history',[]))+1
    holds=len(history(d,'hold'))+1
    infected=len(history(d,'infect'))+1
    duration=12 if 11 in rel else 10
    gene='本次不吸收基因，下次吞噬时可选。'
    if gene_due(d,planet,rel):
        gene='选择一种基因。' if len(d.get('genes',[]))<12 else '基因已集齐，额外获得1点异变。'
    hold_bonus='特性已满，补偿100军费。' if capped(d,w) else hold+'。'
    prize='每占领3颗抽取一次科技' + ('并获得1点异变' if 11 in rel else '')
    size=len(d.get('army',()))
    legion='加入一支5人口感染小队。' if size<20 else '军团已满，可替换一队或保留原编制，另得75军费。'
    if size<20 and (size+1)%5==0:
        legion+=f'军团扩编，每批上限提高至{(2+(size+1)//5)*5}人口。'
    texts=[
        f'立即获得75军费，此后{duration}场胜利每场获得20军费。'+hold_bonus+prize+f'（{holds%3 or 3}/3）。',
        legion+f'每感染2颗获得1点异变（{infected%2 or 2}/2）。',
        f"凯瑞甘等级 +{2+2*(2 in rel)}，异变点数 +{1+evolved}。"+gene,
        '获得225军费、'+destroy+'。下一战触发帝国报复。'+('额外提升2级并获得1点异变。' if 7 in rel else '')+
            ('本次触发稀有遗物三选一。' if 7 in rel and d.get('eater',0)==3 else ''),
        '异变点数 +1，检查点重抽 +1。下一战帝国威胁降低一档，首次进攻、核打击与斩首推迟120秒。'+
            ('低霸权补偿50军费。' if d.get('power',0)<4 else '')]
    result=[]
    for (key,(name,gain)),desc in zip(DISPOSITIONS.items(),texts):
        sim=d.copy()
        delta=power_change(sim,gain,planet.get('sector'),actions)
        overflow=sim['overflow']-d.get('overflow',0)
        change=f'霸权 +{delta}' if not overflow else (f'霸权 +{delta}，' if delta else '')+f'霸权溢出 +{overflow}'
        if sim.get('half') and delta<gain:change+='（余半点）'
        result.append(dict(id=key,name=name,desc=change+'　'+desc))
    return result

def snapshot(s,c):
    from slay_overmind import has
    from slay_commanders import kerrigan_experience, kerrigan_build
    d=ledger(s,c)
    xp=kerrigan_experience(s,c)
    evolved=has(s,c,'sequence')
    level=min(200 if evolved else 100,xp)
    rel=relics(s,c)
    power=d.get('power',0)
    step=stage(power)
    sector=act(s,c)
    form=d.get('form',0)
    limit=2+int(evolved and form>0)
    levels=ranks(d)
    seats=slots(d,rel,evolved)
    from slay_item_quality import QUALITIES
    unlocked,appointed,upgraded=council(d)
    standby=appointed[seats:]
    appointed=appointed[:seats]
    shelf=data(s,c).get('facility',{})
    offers=set(shelf.get('offers',()))-set(shelf.get('sold',())) if shelf.get('commander')=='kerrigan' and shelf.get('cycle')==s.victory_count(c) else set()
    on_sale={QUEEN_TECH[k] for k in offers if k in QUEEN_TECH}
    points=1+xp//5+2*sum(level>=n for n in (30,60,90,120))+d.get('extra',0)+d.get('overflow',0)//20
    paid=specialty_ranks(d)
    mutation_spent,evolution_spent=doctrine_cost(d)
    points-=sum(levels)+2*len(upgraded)+mutation_spent
    evolution=kerrigan_build(s,c)[2]
    wallet=s.credits(c)
    queens=[]
    for i,(name,base,strong,ult,pic) in enumerate(QUEENS,1):
        marked=9 in rel and d.get('seal')==i and i in appointed and i not in upgraded
        gate=doctrine_gate(d,marked or (i in upgraded and power>=75)) if i in appointed else 0
        complete=all(paid.get(s,0)>=1 for s in QUEEN_SKILLS[i])
        doctrine=[]
        for skill in QUEEN_SKILLS[i]:
            rank=paid.get(skill,0)
            cost,amount=DOCTRINE_COSTS[min(1,rank)]
            eligible=gate>rank and (rank==0 or complete)
            doctrine.append(dict(id=str(skill),rank=rank,live=min(gate,rank,2 if complete else 1),
                                 eligible=eligible,credits=cost if rank<2 else 0,points=amount if rank<2 else 0,
                                 available=eligible and wallet>=cost and (points if rank==0 else evolution)>=amount))
        queens.append(dict(id=str(i),name=name,first=FIRST_SUPPORT[i-1],desc=base,enhanced=strong,ultimate=ult,active=i in appointed,standby=i in standby,
                           unlocked=i in unlocked,quality=QUALITIES[QUEEN_QUALITY[i-1]][1] if i!=1 else '',
                           doctrine=doctrine,
                           onSale=i not in unlocked and i in on_sale,price=queen_price(c,i),
                           upgraded=i in upgraded,marked=marked,icon=icon(pic)))
    talents=[]
    from slay_hero_training import NATIVE, ledger as training_ledger, retired_cost
    from slay_zhcn import tr
    skills=native_skills(s,c)
    owned=s._logic_owned_item_counts(c)
    from slay_run_options import disabled_items
    disabled=set(disabled_items(s,c))
    for i,(name,cap,desc,pic,skill) in enumerate(TALENTS):
        proposal=levels.copy()
        proposal[i]+=1
        can=points>0 and proposal[i]<=cap and valid_tree(proposal,limit)
        if skill:
            key=NATIVE['kerrigan'][skill]
            base=tr(s.shop_entry_display_name(key)).split('（')[0]
            action='强化' if skill in skills or owned.get(key) else '解锁并强化'
            desc=f'{action}「{base}」。'+desc
        if skill and NATIVE['kerrigan'][skill] in disabled:
            can=False
            desc='技能已停用，关联天赋暂不生效。'+desc
        proposal[i]-=2
        undo=d.get('undo',{}).get(str(i+1),0)>0 and valid_tree(proposal,limit)
        talents.append(dict(id=str(i+1),name=name,desc=desc,icon=icon(pic),branch=i//12,tier=tier(i),
                            rank=levels[i],max=cap,requires=requirements(i),canLearn=can,canUndo=undo))
    from slay_kerrigan_combat import FORMS as POWERS
    forms=[]
    for i,(name,desc,pic) in enumerate(FORMS,1):
        void=i==4
        ok=not form and power>=(100 if void else 75) and any(levels[11::12]) and sector>=(4 if void else 3)
        desc+=' '+POWERS[i-1][1]+' 施法距离10，冷却75秒。'
        forms.append(dict(id=str(i),name=name,desc=desc,icon=icon(pic),active=i==form,
            available=bool(ok and (not void or history(d,'eat').count(9)>=3)),
            requirement='进入虚空终章，霸权100，掌握终极天赋，吞噬3颗虚空侵蚀星球' if void else '抵达星灵领域，霸权至少75，掌握一个终极天赋'))
    pending=[dict(id=p['id'],name=p['name'],kind=WORLDS[p['world']-1][0],options=_options(d,p,rel,evolved),
                  genes=_genes(c,d,p,rel),squads=[] if p.get('bonus') else army_offers(c,p,rel)) for p in d.get('pending',())]
    planets=[]
    held=Counter()
    for i,p in enumerate(d.get('history',[]),1):
        desc=p['desc']
        if p['action']=='hold':
            left=territory_duration(d,p,rel,i)
            if left or p['world'] not in (1,8):held[p['world']]+=1
            desc=(f'领地收入剩余{left}场。' if left else '领地收入已结束。')+desc
        planets.append(dict(name=p['name'],kind=WORLDS[p['world']-1][0],choice=DISPOSITIONS[p['action']][0],desc=desc))
    planets.reverse()
    bonuses=[f'领地收入 +{income(d,rel)} 军费 / 胜利 · 有效领地 {sum(1 for _ in territories(d,rel))} 颗',
             f"感染军团 {len(d['army'])*5}/100 人口 · 每战按编制循环出击",
             f"已征服 {len(planets)} 颗 · 征服5、12、18、23颗星球后，霸权至少为20、50、75、100。",
             '每5级获得1点异变，满级后继续累计。30、60、90、120级各额外获得2点。']
    refund=retired_cost(training_ledger(s,c,'kerrigan'))
    if refund:bonuses.append(f'旧版点数商店的重复技能已保留，返还 {refund} 点英雄点数。')
    if sector in (1,2):
        bonuses.append(f'本区霸权超过{sector*30}后，新增霸权减半。'+('已累计半点。' if d.get('half') else ''))
    if 7 in rel:bonuses.append(f"星球吞噬者 · 毁灭进度 {d.get('eater',0)}/4")
    if d.get('last'):bonuses.insert(0,d['last'])
    if power>=20:bonuses.append('虫群生产速度提高10%')
    for w,count in held.items():
        count=min(count,HOLD_LIMITS.get(w,count))
        bonuses.append(f'{WORLDS[w-1][0]} ×{count} · {WORLDS[w-1][1]}')
    for flag,label in [('revenge','帝国报复'),('mercy','帝国威胁降低一档，首次进攻、核打击与斩首推迟120秒'),('rift','虚空抗性'),('harvest','额外晶体矿')]:
        if d.get(flag):
            suffix=f" +{d[flag]}" if flag=='harvest' else f" · 剩余{d[flag]}战" if d[flag]>1 else ''
            bonuses.append('下一战 · '+label+suffix)
    army=[dict(id=str(i),name=SQUADS[code-1][0],desc=SQUADS[code-1][1]) for i,code in enumerate(d['army'],1)]
    return dict(research=army_lab.teams(s,c,d),wallet=wallet,evolution=evolution,evolutionSpent=evolution_spent,
                doctrineCosts=DOCTRINE_COSTS,doctrines=army_lab.COUNCIL,
        specialties=army_lab.SPECIALTIES,army=army,matrix=10 in rel,level=level,power=power,title=THREATS[step][1],threat=THREATS[step][2],
        next=f'{THREATS[step+1][0]} · {THREATS[step+1][1]}' if step<4 else f"每溢出20霸权获得1点异变（{d.get('overflow',0)%20}/20）",
        points=points,slots=seats,reset=sector not in d.get('resets',[]) and bool(sum(levels)),
        ultimateLimit=limit,revision=d.get('revision',0),queens=queens,talents=talents,forms=forms,
        genes=[dict(name=GENES[i-1][0],desc=GENES[i-1][1]) for i in d.get('genes',[])],planets=planets,
        pending=pending,bonuses=bonuses,will=d.get('will',0),hasSeal=9 in rel)

def draft(s,c,rng,quality=0):
    from slay_initial_relics import sample_technologies
    from slay_relic_rewards import pool
    queue=records(s,c).setdefault('initial_relics',{}).setdefault('pending',[])
    reserved={item for r in queue for group in r['options'] for item in group}
    if quality:
        candidates=['relic::'+rid for rid in pool(s,c,quality=quality)]
        rng.shuffle(candidates)
    else:
        candidates=sample_technologies(rng,s,c,3+len(reserved))
    choices=[[key] for key in candidates if key not in reserved][:3]
    if choices:
        queue.append(dict(relic='commander_swarm_fury',options=choices,kh=True))
    else:
        credits(s,c,150 if quality else 100)

def dispose(s,c,d,p,action,gene,rel,squad=0,replace=0):
    from slay_adventure_gear import add_gear
    from slay_overmind import has
    from slay_checkpoint_cards import ledger as cards
    world=p['world']
    evolved=has(s,c,'sequence')
    desc=next(row['desc'] for row in _options(d,p,rel,evolved) if row['id']==action)
    d['pending'].remove(p)
    def mutation(amount=1):
        d['extra']=d.get('extra',0)+amount
    if action=='eat' and gene_due(d,p,rel):
        if gene:d.setdefault('genes',[]).append(gene)
        else:mutation()
        if p.get('bonus'):return
    low_power=d.get('power',0)<4
    power_change(d,DISPOSITIONS[action][1],p.get('sector'),len(d.get('history',[]))+1)
    rng=random.Random(f"{c.slay_config.get('run_seed')}:conquer:{p['id']}")
    if action=='hold':
        full=capped(d,world)
        credits(s,c,75+100*full)
        if world==3 and not full:d['army'].append(1)
        if (1+len(history(d,'hold')))%3==0:
            draft(s,c,rng)
            if 11 in rel:mutation()
    elif action=='eat':
        d['levels']=d.get('levels',0)+2+2*(2 in rel)
        mutation(1+evolved)
    elif action=='destroy':
        credits(s,c,225+{1:75,8:100}.get(world,0))
        d['revenge']=d.get('revenge',0)+1
        if world==2:d['harvest']=d.get('harvest',0)+300
        if world==4:mutation()
        if world==7:
            book=cards(s,c)
            book['bonus_charges']=book.get('bonus_charges',0)+2
        if world==9:d['rift']=d.get('rift',0)+1
        if world in (3,5,6):
            code={3:rng.choice((2826,2827,2830,2831)),5:2826,6:2829}[world]
            if not add_gear(s,c,'potion::tactical_'+str(code)):
                credits(s,c,100)
                desc+='支援品无法入库，补偿100军费。'
        if 7 in rel:
            d['levels']=d.get('levels',0)+2
            mutation()
            if d.get('eater',0)<4:
                d['eater']=d.get('eater',0)+1
                if d['eater']==4:draft(s,c,rng,3)
    elif action=='infect':
        if len(d['army'])==20:
            credits(s,c,75)
            if replace:d['army'][replace-1]=squad
        else:d['army'].append(squad)
        desc+=('保留原编制。' if not squad else '获得'+SQUADS[squad-1][0]+'。')
        if len(history(d,'infect'))%2:mutation()
    else:
        mutation()
        book=cards(s,c)
        book['bonus_charges']=book.get('bonus_charges',0)+1
        if low_power:credits(s,c,50)
        d['mercy']=d.get('mercy',0)+1
    d.setdefault('history',[]).append(dict(p,action=action,desc=desc,since=d['wins']))

def execute(s,c,token):
    if not enabled(c) or not isinstance(token,str):return False
    parts=token.split(':')
    if len(parts)!=4 or parts[0]!='kerrigan':return False
    _,rev,op,key=parts
    d=ledger(s,c)
    if rev!=str(d.get('revision',0)):return False
    ui=snapshot(s,c)
    rel=relics(s,c)
    roster=council(d)[1]
    appointed=roster[:ui['slots']]
    standby=roster[ui['slots']:]
    i=int(key) if key.isascii() and key.isdigit() and len(key)<=2 else -1
    if i>=0 and str(i)!=key:return False
    def change():
        if op=='research':
            if not army_lab.research(s,c,d,key):return False
        elif op=='specialty' and i in SPECIALTY_IDS:
            quote=next(row for q in ui['queens'] for row in q['doctrine'] if row['id']==key)
            if not quote['available'] or rev!=str(d.get('revision',0)):return False
            state=s.state(c)
            state['spent']=int(state.get('spent',0))+quote['credits']
            # Both point balances are derived from this single persistent rank.
            d['specialty']={str(k):v for k,v in specialty_ranks(d).items() if v}
            if 'specialty_v1' not in d:d['specialty_v1']=d['specialty'].copy()
            d['specialty'][key]=quote['rank']+1
        elif op=='planet':
            args=key.split('.')
            if len(args)!=3:return False
            pid,action,gene=args
            p=next((p for p in d.get('pending',[]) if p['id']==pid),None)
            if not p or action not in DISPOSITIONS or (p.get('bonus') and action!='eat'):return False
            allowed=[a['id'] for a in _genes(c,d,p,rel)] if action=='eat' else []
            squad=replace=0
            if action=='infect':
                offers=army_offers(c,p,rel)
                valid={o['id'] for o in offers}
                if len(d['army'])==20:
                    if gene!='0':
                        chosen,_,slot=gene.partition('-')
                        if chosen not in valid or slot not in {str(n) for n in range(1,21)}:return False
                        squad,replace=int(chosen),int(slot)
                elif gene=='0' and len(offers)==1:squad=int(offers[0]['id'])
                elif gene in valid:squad=int(gene)
                else:return False
                gene='0'
            if gene not in (allowed or ['0']):return False
            dispose(s,c,d,p,action,int(gene),rel,squad,replace)
        elif op in ('talent','undo') and 1<=i<=48:
            item=ui['talents'][i-1]
            if not item['canLearn' if op=='talent' else 'canUndo']:return False
            delta=1 if op=='talent' else -1
            d.setdefault('ranks',{})[key]=item['rank']+delta
            undo=d.setdefault('undo',{})
            undo[key]=undo.get(key,0)+delta
        elif op=='reset' and ui['reset'] and key=='all':
            d.update(ranks={},undo={})
            d.setdefault('resets',[]).append(act(s,c))
        elif op=='form' and 1<=i<=4 and ui['forms'][i-1]['available']:
            d['form']=i
        elif op=='queen' and 1<=i<=len(QUEENS) and ui['queens'][i-1]['unlocked']:
            if i in appointed:
                appointed.remove(i)
                if d.get('seal')==i:d.pop('seal')
            elif i in standby:standby.remove(i)
            elif len(appointed)<ui['slots']:appointed.append(i)
            else:return False
        elif op=='upgrade' and i in appointed and ui['power']>=75 and ui['points']>=2 and not ui['queens'][i-1]['upgraded'] and not ui['queens'][i-1]['marked']:
            d.setdefault('up',[]).append(i)
        elif op=='seal' and 9 in rel and i in appointed and not ui['queens'][i-1]['upgraded']:
            if d.get('seal')==i:d.pop('seal')
            else:d['seal']=i
        elif op=='will' and 0<=i<=6 and 5 in appointed and ((ui['power']>=75 and 5 in d.get('up',[])) or ui['queens'][4]['marked']):
            d['will']=i
        else:return False
        d['queens']=appointed+standby
        if d.get('seal') not in d['queens']:d.pop('seal',None)
        d['revision']=ui['revision']+1
        return True
    return transaction(s,c,change)

def packet(s,c,mid):
    from slay_overmind import has
    d=ledger(s,c)
    rel=relics(s,c)
    _,appointed,upgraded=council(d)
    active=appointed[:slots(d,rel,has(s,c,'sequence'))]
    worlds=Counter(history(d,'hold'))
    up=upgraded.intersection(active) if d.get('power',0)>=75 else set()
    if 9 in rel and d.get('seal') in active and d['seal'] not in upgraded:up.add(d['seal'])
    def bits(size,values):
        return ''.join('1' if i in values else '0' for i in range(1,size+1))
    # A disabled legacy skill must not be re-enabled by a native upgrade in KhTalentsInit.
    from slay_hero_training import K,NATIVE
    from slay_run_options import disabled_items
    disabled=set(disabled_items(s,c))
    effective=ranks(d)
    for i,(_,_,_,_,skill) in enumerate(TALENTS):
        if skill and NATIVE[K][skill] in disabled:effective[i]=0
    profile=(''.join(map(str,effective))+bits(8,active)+bits(8,up)+bits(9,rel)+bits(12,d.get('genes',[]))
             +''.join(str(min(9,worlds[i])) for i in range(1,10)))
    assert len(profile)==94 and profile.isdigit()
    # Preserve the first twelve words. Always reserve word 13 for mercenaries.
    army='8'+str(int(10 in rel))+''.join(map(str,d['army']))
    paid=specialty_ranks(d)
    tiers=['0']*len(SPECIALTY_IDS)
    for i in active:
        gate=doctrine_gate(d,i in up)
        if not all(paid[s]>=1 for s in QUEEN_SKILLS[i]):gate=min(gate,1)
        for skill in QUEEN_SKILLS[i]:tiers[skill-1]=str(min(paid[skill],gate))
    mercs=army_lab.profile(s,c,d) or ' '+16*'0'
    return '?SpireSwarm '+ ' '.join(map(str,(profile,d.get('power',0),d.get('form',0),0,
        int(bool(d.get('revenge'))),int(bool(d.get('mercy'))),d.get('will',0) if 5 in up else 0,
        mission_key(c,mid),d.get('harvest',0),int(bool(d.get('rift'))),army)))+mercs+' '+''.join(tiers)
