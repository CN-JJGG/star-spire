"""Deterministic local encounters; canonical rewards and persistent choice records."""
import copy,random,math
from functools import lru_cache

EVENTS = {}

# Keep legacy IDs in saved_event_definition so historical saves still inspect cleanly.
import json
from pathlib import Path
EVENTS.update(json.loads((Path(__file__).parent/'slay_assets/event_catalog.json').read_text('utf-8')))
for _definition in EVENTS.values():
 _definition.setdefault('type','exchange')

def option_available(s,ctx,option):
 if option.get('event_relic'):
  from slay_adventure_gear import kind_enabled,RELIC
  if not kind_enabled(ctx,RELIC) or __import__('slay_gear_rules').owned_relic(s,ctx,option['event_relic']):return False
 elif option.get('event_relic_pool'):
  from slay_adventure_gear import kind_enabled,RELIC
  if not kind_enabled(ctx,RELIC) or not any(not __import__('slay_gear_rules').owned_relic(s,ctx,r) for r in option['event_relic_pool']):return False
 if (option.get('unit_bonus') or option.get('unit_bonuses') or option.get('unit_fallback_bonuses')) and not __import__('slay_self_help').targets(s,ctx):return False
 if __import__('slay_event_rewards').missing_requirements(s,ctx,option):return False
 if option.get('emergency'):
  return not any(option_available(s,ctx,o) for o in option.get('alternatives',[]))
 required=int(option.get('cost',0) or 0)
 if required>0 and s.credits(ctx)-required<__import__('slay_mengsk_statecraft').credit_floor(s,ctx):return False
 if option.get('discard_locked_unit'):
  pool=loss_pool(s,ctx,'unit')
  target=option.get('discard_target')
  if not pool or (target and target not in pool):return False
 if option.get('discard') and not loss_pool(s,ctx,option['discard']):return False
 item=option.get('item')
 if not item:return True
 from slay_adventure_gear import split,POTION,RELIC
 from slay_gear_rules import owned_relic
 kind,effect_id=split(item)
 if kind==POTION:
  if option.get('overflow_credits') or option.get('potion_overflow_credits'):return True
  return __import__('slay_adventure_gear').consumable_room(s,ctx,effect_id)
 if kind==RELIC:return not owned_relic(s,ctx,effect_id) or bool(option.get('overflow_credits'))
 return s.can_buy_shop_item(ctx,item)

def loss_pool(s,ctx,kind):
 import slay_stukov_culture as cultures
 from slay_adventure_gear import gear
 from slay_gear_rules import mechanics
 data=gear(s,ctx)
 if kind=='potion':return list(data['potions']+data.get('support',[]))
 if kind=='relic':
  return [e for e in data['relics'] if __import__('slay_adventure_gear').material_capacity(data,e)>=len(data['potions'])]
 categories={'unit':{'Terran Units','Zerg Units','Protoss Units'},'upgrade':{'Terran Upgrades','Zerg Upgrades','Protoss Upgrades','General Upgrades'}}
 return sorted(n for n,count in s.state(ctx).get('purchases',{}).items() if count>0 and n in s._item_table() and not cultures.protected(s,ctx,n) and s.shop_category_for_item(n,ctx) in categories[kind])

def discard_item(s,ctx,kind,name):
 from slay_adventure_gear import gear,effect_parts
 from slay_gear_rules import mechanics
 if name not in loss_pool(s,ctx,kind):return False
 if kind in ('unit','upgrade'):
  s.state(ctx)['purchases'][name]-=1
  if kind=='unit':
   from slay_unit_removal import record_loss
   record_loss(s,ctx,name)
 else:
  data=gear(s,ctx);key=__import__('slay_adventure_gear').consumable_storage(data,name)[0] if kind=='potion' else 'relics'
  data[key].remove(name)
  if kind=='potion':
   if name in data['pending']:data['pending'].remove(name)
  else:
   data['capacity']=__import__('slay_adventure_gear').material_capacity(data)
   contributed=data.get('relic_effect_ownership',{}).pop(name,effect_parts(name))
   for part in contributed:
    remaining=next((e for e in data['relics'] if part in effect_parts(e)),None)
    if remaining is not None:
     ownership=data.setdefault('relic_effect_ownership',{}).setdefault(remaining,[])
     if part not in ownership:ownership.append(part)
    else:
     for track in ('permanent_mutations','permanent_blessings','permanent_boons'):
      if part in s.state(ctx).get(track,[]):s.state(ctx)[track].remove(part)
 return True


def lang(en,zh):
 from slay_zhcn import LANGUAGE
 return zh if LANGUAGE=='zhCN' else en

def room_key(s,ctx,data,mid):
 return data.get('event_key') or ('e:' if s.endless_mode(ctx) else 'a:')+f"{data.get('layer',0)}:{mid}"

def _current_act(s,ctx,data):
 if not data:return None
 if data.get('act'):return min(3,max(1,int(data['act'])))
 return min(3,1+int(data.get('layer',0))//4)

def _event_available(s,ctx,ident,definition,data,enforce_conditions=True):
 from slay_adventure_gear import kind_enabled,gear,POTION,RELIC
 from slay_gear_rules import owned_relic
 if ident=='snake' and not kind_enabled(ctx,RELIC):return False
 if definition.get('commanders'):
  cid=str(ctx.slay_config.get('commander_id') or '').lower()
  if not ctx.slay_config.get('commander_mode') or cid not in definition['commanders']:return False
 act=_current_act(s,ctx,data)
 if act is not None and definition.get('acts') and act not in definition['acts']:return False
 options=definition['options']
 kinds=[o.get('reward','') if isinstance(o,dict) else o[5] for o in options]
 losses=[o.get('discard','') for o in options if isinstance(o,dict)]
 if any(o.get('slots') for o in options if isinstance(o,dict)) and not kind_enabled(ctx,POTION):return False
 if ('potion' in kinds+losses and not kind_enabled(ctx,POTION)) or ('relic' in kinds+losses and not kind_enabled(ctx,RELIC)):return False
 if not enforce_conditions:return True
 cond=definition.get('conditions',{})
 if 'min_units' in cond:
  req=int(cond['min_units']);u_count=len(loss_pool(s,ctx,'unit'))
  if req==1:
   if max(u_count,len(__import__('slay_self_help').targets(s,ctx)))<1:return False
  elif u_count<req:return False
 if 'min_upgrades' in cond and len(loss_pool(s,ctx,'upgrade'))<int(cond['min_upgrades']):return False
 if 'min_credits' in cond and s.credits(ctx)<int(cond['min_credits']):return False
 if 'min_potions' in cond and len(loss_pool(s,ctx,'potion'))<int(cond['min_potions']):return False
 if cond.get('need_potion_room') and len(gear(s,ctx).get('support',[]))>=6:return False
 if 'min_relics' in cond and len(loss_pool(s,ctx,'relic'))<int(cond['min_relics']):return False
 if 'exclude_relics' in cond and any(owned_relic(s,ctx,r) for r in cond['exclude_relics']):return False
 if 'exclude_all_relics' in cond and all(owned_relic(s,ctx,r) for r in cond['exclude_all_relics']):return False
 return True

def event_id(ctx,key,data=None):
 from worlds.sc2 import slay_the_starcraft as s
 seen={r.get('event_id') for k,r in s.state(ctx).get('rooms',{}).get('events',{}).items() if k!=key and not r.get('developer')}
 public={ident:definition for ident,definition in EVENTS.items() if not definition.get('commanders')}
 allowed=[ident for ident,definition in public.items() if _event_available(s,ctx,ident,definition,data,True)]
 pool=sorted(set(allowed)-seen) or sorted(allowed)
 if not pool:
  relaxed=[ident for ident,definition in public.items() if _event_available(s,ctx,ident,definition,data,False)]
  pool=sorted(set(relaxed)-seen) or sorted(relaxed) or sorted(public)
 return random.Random(f"{ctx.slay_config.get('run_seed','')}:event:{key}").choice(pool)

def _pick_mutations(s,ctx,mid,rng,spec):
 if not spec:return []
 count=int(spec.get('count',1))
 min_sev=int(spec.get('min_severity',1));max_sev=int(spec.get('max_severity',4))
 excluded=set(getattr(s,'DISABLED_MUTATIONS',()))|set(getattr(s,'SWARM_DEPENDENCY_MUTATIONS',()))|set(getattr(s,'VOID_DEPENDENCY_MUTATIONS',()))
 scores=getattr(s,'GOLDEN_GOOSE_MUTATIONS',{})
 pool=[m for m,sev in scores.items() if m in s.EFFECT_BANK_BITS and m not in excluded and min_sev<=int(sev)<=max_sev]
 allowed=[m for m in pool if s._mutation_allowed_for_mission(ctx,int(mid),m)] if mid is not None and mid>=0 else []
 pool=sorted(allowed or pool)
 if not pool:return []
 return rng.sample(pool,min(count,len(pool)))

def _effect_desc(s,eff):
 from slay_zhcn import tr
 name=tr(s.EFFECT_DISPLAY_NAMES.get(eff,eff))
 return name

def saved_event_definition(record):
 """Recover old option-ID corruption without rerolling saved rewards."""
 ident=record.get('event_id')
 if ident in EVENTS:return ident,EVENTS[ident]
 for key,definition in EVENTS.items():
  if record.get('title')==definition['title'] or record.get('title_zh')==definition['zh']:
   return key,definition
 return ident,dict(title=record.get('title','Encounter'),zh=record.get('title_zh','事件'),
                  description=('This encounter is retained from an earlier journey.','本事件保留自已有旅程。'),type=record.get('event_type','exchange'))

def encounter(ctx,mid,preview=False):
 from worlds.sc2 import slay_the_starcraft as s
 from slay_reward_roster import roster,available
 developer=__import__('slay_developer_events').mission(ctx,mid)
 data=developer or s.node(ctx,mid) or {}
 if data.get('room_type')!='event':return None
 key=room_key(s,ctx,data,mid)
 records=s.state(ctx).setdefault('rooms',{}).setdefault('events',{})
 old=records.get(key,{})
 replace_exclusive=bool(old and not developer and not old.get('selected') and saved_event_definition(old)[1].get('commanders'))
 if key in records and not replace_exclusive:
  saved=records[key]
  if not saved.get('selected'):
   allowed=roster(s,ctx)
   stale=[o for o in saved['options'] if o.get('reward')=='unit' and o.get('item') and allowed is not None and o['item'] not in allowed]
   from slay_adventure_gear import RELIC, random_relic_allowed
   candidates_to_check=[entry for option in saved['options'] for entry in (option,*option.get('resolved_extra_rewards',[]))]
   stale_relics=[o for o in candidates_to_check if (o.get('item') or '').startswith(RELIC) and
                 not random_relic_allowed(o['item'][len(RELIC):])]
   from slay_event_rewards import repair_saved_research, scale_credits, CREDIT_MULTIPLIER
   scaled=scale_credits(saved)
   if repair_saved_research(s,ctx,key,saved['options']) or stale or stale_relics or scaled:
    from slay_relic_rewards import pool as relic_pool
    for o in stale_relics:
     candidates=relic_pool(s,ctx)
     qualities=o.get('relic_qualities')
     from slay_adventure_gear import catalog_entry
     preferred=[e for e in candidates if not qualities or catalog_entry(RELIC+e).get('quality') in qualities]
     rng=random.Random(f"{ctx.slay_config.get('run_seed')}:event-relic:{key}:{o.get('id',o['item'])}")
     o['item']=RELIC+rng.choice(preferred or candidates) if candidates else None
     if not candidates:o['reward_fallback_credits']=int(o.get('overflow_credits') or 120 * CREDIT_MULTIPLIER)
    candidates=available(s,ctx,allowed) if stale else []
    for o in stale:
     rng=random.Random(f"{ctx.slay_config.get('run_seed')}:event-roster:{key}:{o['id']}")
     o['item']=rng.choice(candidates) if candidates else None
     if not candidates:o['unit_fallback_credits']=int(o.get('fallback_bonus',{}).get('credits',120 * CREDIT_MULTIPLIER))
    for o in saved['options']:
     if o.get('emergency'):o['alternatives']=copy.deepcopy([v for v in saved['options'] if not v.get('emergency')])
    s._persist_state(ctx)
    saved=s.state(ctx)['rooms']['events'][key]
  recovered,definition=saved_event_definition(saved)
  if recovered!=saved.get('event_id'):
   saved['event_id']=recovered;s._persist_state(ctx)
   saved=s.state(ctx)['rooms']['events'][key]
  if recovered not in EVENTS:return saved
  if saved.get('selected') or definition.get('type')!='negative' or saved.get('rules_version')==2:return saved
  # Upgrade unresolved old negative encounters; keep their event identity.
  saved_id=saved['event_id']
 else:saved_id=None
 if not developer and (mid<0 or not s.can_launch(ctx,mid) and not (preview and __import__('slay_tassadar').has(s,ctx,'vision'))):return None
 event_ident=saved_id or (developer['event_id'] if developer else event_id(ctx,key,data))
 definition=EVENTS[event_ident]
 from BaseClasses import ItemClassification
 from worlds.sc2.item.item_tables import key_item_table
 owned=s._owned_unlock_names(ctx);races=ctx.slay_config.get('races');pools={'unit':[],'upgrade':[]}
 allowed=roster(s,ctx)
 if allowed is not None:pools['unit']=available(s,ctx,allowed)
 for name,item in s._item_table().items():
  if item.code is None or name in key_item_table or item.classification & ItemClassification.trap:continue
  if races and str(getattr(item.race,'name','')).lower() not in set(races)|{'any'}:continue
  category=s.shop_category_for_item(name,ctx,owned)
  kind='unit' if category in ('Terran Units','Zerg Units','Protoss Units') else 'upgrade' if category in ('Terran Upgrades','Zerg Upgrades','Protoss Upgrades','General Upgrades') else None
  if allowed is not None and (kind=='unit' or name in allowed):continue
  if kind and s.can_buy_shop_item(ctx,name):pools[kind].append(name)
 from slay_adventure_gear import available_catalog,catalog_entry,gear,POTION,RELIC,random_relic_allowed
 from slay_gear_rules import owned_relic
 pools['potion']=[POTION+e for e in available_catalog(ctx,'potion') if e not in ('combat_20','combat_21')]
 pools['relic']=[RELIC+e for e in available_catalog(ctx,'relic') if random_relic_allowed(e) and not owned_relic(s,ctx,e)]
 rng=random.Random(f"{ctx.slay_config.get('run_seed','')}:event-rewards:{key}")
 def pick_potion(qualities=None):
  cand=list(pools['potion'])
  if qualities:
   qset=set(int(q) for q in qualities)
   sup=[p for p in cand if p.startswith('potion::combat_') and int(catalog_entry(p).get('quality',1)) in qset]
   anyq=[p for p in cand if int(catalog_entry(p).get('quality',1)) in qset]
   cand=sup or anyq or cand
  return rng.choice(sorted(cand)) if cand else None
 def pick_relic(qualities=None):
  cand=list(pools['relic'])
  if qualities:
   qset=set(int(q) for q in qualities)
   filt=[r for r in cand if int(catalog_entry(r).get('quality',1)) in qset]
   cand=filt or cand
  return rng.choice(sorted(cand)) if cand else None
 options=[]
 for raw in definition['options']:
  if isinstance(raw,dict):option=copy.deepcopy(raw)
  else:
   ident,en,zh,gain,cost,kind,outcome,outcome_zh=raw
   option=dict(id=ident,title=en,title_zh=zh,gain=gain,cost=cost,reward=kind,outcome=outcome,outcome_zh=outcome_zh)
  option.setdefault('gain',0);option.setdefault('cost',0);option.setdefault('loss',0);option.setdefault('slots',0)
  taken_upgrades=set()
  kind=option.get('reward','');item=None
  if kind=='potion':
   cnt=max(1,int(option.get('potion_count',1)))
   items=[p for p in (pick_potion(option.get('potion_qualities')) for _ in range(cnt)) if p]
   if items:
    item=items[0]
    if cnt>1:option['items']=items
   if option.get('overflow_credits'):option['potion_overflow_credits']=int(option['overflow_credits'])
  elif kind=='relic':
   item=pick_relic(option.get('relic_qualities'))
  elif kind=='upgrade':
   upool=sorted(pools['upgrade'])
   if upool:item=rng.choice(upool);taken_upgrades.add(item)
  elif kind=='unit':
   upool=sorted(pools['unit'])
   if upool:item=rng.choice(upool)
  option['item']=item
  if kind and item is None:
   if kind=='unit' and option.get('fallback_bonus'):
    fb=option['fallback_bonus'];option['unit_exhausted']=True
    rem_upg=sorted(set(pools['upgrade'])-taken_upgrades)
    if rem_upg:
     fb_item=rng.choice(rem_upg);taken_upgrades.add(fb_item);option['unit_fallback_item']=fb_item
    elif __import__('slay_self_help').targets(s,ctx) and fb.get('unit_bonuses'):
     option['unit_fallback_bonuses']=list(fb['unit_bonuses'])
    else:
     option['unit_fallback_credits']=int(fb.get('credits',150))
   elif kind in ('potion','relic') and option.get('overflow_credits'):
    option['reward_fallback_credits']=int(option['overflow_credits'])
   else:
    option.update(gain=int(option.get('overflow_credits') or 120),cost=0,title='Recover spare components',title_zh='回收备用零件',outcome='Reusable parts remain in the crate.',outcome_zh='箱子里还留着一些能用的零件。')
  if option.get('event_relic_pool'):
   avail_dolls=[r for r in option['event_relic_pool'] if not owned_relic(s,ctx,r)]
   if avail_dolls:
    if option.get('prefer_high_quality'):
     avail_dolls.sort(key=lambda r:int(catalog_entry(RELIC+r).get('quality',1)),reverse=True)
     option['event_relic']=rng.choice(avail_dolls[:min(2,len(avail_dolls))])
    else:
     option['event_relic']=rng.choice(avail_dolls)
  if option.get('discard_locked_unit'):
   up=loss_pool(s,ctx,'unit')
   if up:option['discard_target']=rng.choice(up)
  resolved_extras=[]
  for ex in option.get('extra_rewards',[]):
   ek=ex.get('kind')
   if ek=='credits':
    option['gain']+=rng.randint(int(ex.get('min',80)),int(ex.get('max',160)))
   elif ek=='upgrade':
    rem_upg=sorted(set(pools['upgrade'])-taken_upgrades)
    if rem_upg:
     u=rng.choice(rem_upg);taken_upgrades.add(u);resolved_extras.append({'kind':'upgrade','item':u})
    else:
     resolved_extras.append({'kind':'credits','credits':int(ex.get('overflow_credits',120))})
   elif ek=='potion':
    p=pick_potion(ex.get('qualities'))
    if p:resolved_extras.append({'kind':'potion','item':p,'overflow_credits':int(ex.get('overflow_credits',100))})
    else:resolved_extras.append({'kind':'credits','credits':int(ex.get('overflow_credits',100))})
  if resolved_extras:option['resolved_extra_rewards']=resolved_extras
  for spec_key in ('extra_mutations','fallback_mutation'):
   spec=option.get(spec_key)
   if not spec:continue
   picks=_pick_mutations(s,ctx,mid,rng,spec)
   if picks:
    option['rolled_'+spec_key]=picks
    if spec_key=='extra_mutations':
     dur=int(spec.get('duration',1))
     names_zh='、'.join(_effect_desc(s,m) for m in picks)
     names_en=', '.join(s.EFFECT_DISPLAY_NAMES.get(m,m) for m in picks)
     option.setdefault('effects',[]).append({'id':'event_mutations','mutation_list':picks,'duration':dur,'affects_battle':True,'description':{'enUS':f'Enemies gain: {names_en} ({dur} battle).','zhCN':f'敌方附加突变因子：{names_zh}（持续{dur}场战斗）。'}})
  chance=float(option.get('chance',1));option['won']=rng.random()<chance
  option['actual_gain']=option['gain'] if option['won'] else 0
  option['actual_loss']=option['loss'] if option['won'] else int(option.get('failure_loss',0))+option['loss']
  __import__('slay_event_rewards').prepare(s,ctx,option,rng)
  options.append(option)
 record=dict(key=key,event_id=event_ident,rules_version=2,title=definition['title'],title_zh=definition['zh'],event_type=definition['type'],options=options,selected=None)
 __import__('slay_event_rewards').scale_credits(record)
 for option in options:
  if option.get('emergency'):
   option['emergency']=True
   option['alternatives']=copy.deepcopy([o for o in options if not o.get('emergency')])
 if developer:record['developer']=True
 records[key]=record;s._persist_state(ctx)
 return record

def event_upkeep(s,ctx,mid,record):
 """Quote only the floor fee, separately from this encounter's own costs."""
 if record.get('developer') or (s.node(ctx,mid) or {}).get('bonus_signal'):return 0
 from slay_adventure_shop import mercenary_upkeep
 if not s.endless_mode(ctx):
  if not s.enabled(ctx) or not s.state_ready(ctx):return 0
  economy=s.state(ctx).get('rooms',{}).get('expedition',{}).get('shop_economy',{})
  if str(mid) in economy.get('service_receipts',()):return 0
 return mercenary_upkeep(s,ctx)

def upkeep_text(option,estimate=0):
 if option.get('keep_open'):return ''
 resolved=option.get('resolved')
 amount=option.get('paid_upkeep',0) if resolved else estimate
 if not amount:return ''
 from slay_adventure_shop import MERCENARY_UPKEEP_PER_TYPE as rate
 count=amount//rate
 label=lang('Floor upkeep paid','过层已扣佣兵维护费') if resolved else lang('Estimated floor upkeep','过层预计扣除佣兵维护费')
 return label+lang(f' {amount} credits ({count} mercenary types × {rate})',f' {amount} 军费（{count} 种 × {rate}）')

def effect(option):
 from slay_zhcn import tr
 from worlds.sc2 import slay_the_starcraft as s
 parts=[]
 if option.get('emergency'):parts.append(lang('Only available when every other price is unaffordable','仅无法承担其他任何代价时可用'))
 if option.get('debt'):parts.append(lang(f"Forfeit {option['debt']} credits from future income",f"后续收入扣还 {option['debt']} 军费"))
 if option.get('discard_locked_unit'):
  t=option.get('discard_target')
  tn=tr(s.shop_entry_display_name(t)) if t else lang('1 random unit','1 个随机单位')
  parts.append(lang(f'Permanently remove unit ({tn})',f'从部队中移除单位（{tn}）'))
 if option.get('discard'):
  names={'unit':('unit','单位'),'upgrade':('technology','科技'),'potion':('potion','消耗品'),'relic':('relic','遗物')}
  en,zh=names[option['discard']]
  parts.append(lang('Permanently lose one random '+en,'永久失去一个随机'+zh))
  if option.get('lost_name'):
   from slay_adventure_gear import POTION,RELIC
   name=({'potion':POTION,'relic':RELIC}.get(option['discard'],'')+option['lost_name'])
   parts.append(lang('Lost: ','已失去：')+tr(s.shop_entry_display_name(name)))
 if option.get('discard_any'):
  parts.append(lang('Lose 1 random technology or consumable','随机失去 1 项科技或消耗品'))
  if option.get('lost_name'):
   from slay_adventure_gear import POTION,RELIC
   name=({'potion':POTION,'relic':RELIC}.get(option.get('lost_kind'),'')+option['lost_name'])
   parts.append(lang('Lost: ','已失去：')+tr(s.shop_entry_display_name(name)))
 if option.get('reroll_option'):
  parts.append(lang('Rerolls the locked unit in Sprint Across','重新随机【跨越】锁定的单位'))
 if option['cost']:parts.append(lang(f"Spend {option['cost']} credits",f"花费 {option['cost']} 军费"))
 if option.get('optional_cost'):parts.append(lang(f"Spend {option['optional_cost']} credits if able (else enemy mutation)",f"尽量支付 {option['optional_cost']} 军费（不足则下场敌方附加突变）"))
 if option.get('chance',1)<1 and not option.get('resolved'):
  chance=round(option['chance']*100)
  if option['gain']:
   parts.append(lang(f"{chance}% chance: +{option['gain']} credits; otherwise lose {option.get('failure_loss',0)} credits",f"{chance}%概率获得{option['gain']}军费；否则损失{option.get('failure_loss',0)}军费"))
  else:
   parts.append(lang(f"{chance}% chance to avoid extra losses; otherwise lose {option.get('failure_loss',0)} more credits",f"{chance}%概率免于额外损失；否则再损失{option.get('failure_loss',0)}军费"))
 else:
  gain=option.get('actual_gain',option['gain']) if option.get('resolved') else option['gain']
  if gain:parts.append(lang(f"Gain {gain} credits",f"获得 {gain} 军费"))
 loss=option.get('paid_loss',option.get('actual_loss',0)) if option.get('resolved') else option.get('loss',0)
 if loss:parts.append(lang(f"Lose {loss} credits",f"损失 {loss} 军费"))
 if option.get('items'):
  parts.append(lang('Gain: ','获得：')+'，'.join(tr(s.shop_entry_display_name(x)) for x in option['items']))
 elif option.get('item'):
  parts.append(lang('Gain: ','获得：')+tr(s.shop_entry_display_name(option['item'])))
 if option.get('unit_fallback_item'):
  parts.append(lang('Pool full → Gain tech: ','单位池已空 → 改发科技：')+tr(s.shop_entry_display_name(option['unit_fallback_item'])))
 elif option.get('unit_fallback_bonuses'):
  parts.append(lang('Pool full → Random owned unit +20% stats','单位池已空 → 随机单位永久强化'))
 elif option.get('unit_fallback_credits'):
  parts.append(lang(f"Pool full → +{option['unit_fallback_credits']} credits",f"单位池已空 → +{option['unit_fallback_credits']} 军费"))
 for ex in option.get('resolved_extra_rewards',()):
  if ex.get('item'):parts.append(lang('Also gain: ','额外获得：')+tr(s.shop_entry_display_name(ex['item'])))
  elif ex.get('credits'):parts.append(lang(f"Also +{ex['credits']} credits",f"额外 +{ex['credits']} 军费"))
 if option.get('unit_bonus') or option.get('unit_bonuses'):
  from slay_self_help import STATS,name
  stats=([option['unit_bonus']] if option.get('unit_bonus') else [])+list(option.get('unit_bonuses',()))
  stat_zh='与'.join(STATS[st][2] for st in stats if st in STATS)
  stat_en='/'.join(STATS[st][1] for st in stats if st in STATS)
  target=name(s,option['bonus_target']) if option.get('bonus_target') else lang('one random owned unit/hero','随机一个已拥有单位／英雄')
  parts.append(target+lang(': permanent +20% '+stat_en, '的'+stat_zh+'永久提高20%'))
 if option.get('reward_items'):
  parts.append(__import__('slay_event_rewards').plain_text(s,None,option))
 if option.get('event_relic'):
  parts.append(lang('Gain event relic: ','获得事件遗物：')+__import__('slay_adventure_gear').title(s,'relic::'+option['event_relic']))
 if option.get('effects'):
  for entry in option['effects']:
   desc=entry.get('description','');desc=lang(desc.get('enUS',''),desc.get('zhCN','')) if isinstance(desc,dict) else desc
   dur=entry.get('duration',1)
   parts.append(desc+(lang(f" ({dur} battles)",f"（持续{dur}场战斗）") if entry.get('lifetime')!='permanent' and entry.get('duration') else ''))
 if option.get('slots'):parts.append(lang(f"Consumable capacity +{option['slots']}",f"消耗品栏上限 +{option['slots']}"))
 if parts:return ' · '.join(parts)
 if option.get('id')=='decline':return lang('Declining the trade is free.','拒绝交换不收取军费。')
 return lang('No cost or reward for this option','此选项无额外消耗或奖励')

def record_text(record):
 title=lang(record['title'],record['title_zh']);lines=[title]
 for option in record['options']:
  chosen=record.get('selected')==option['id']
  status=lang('Chosen','已选择') if chosen else lang('Forgone','已放弃') if record.get('selected') else lang('Option','选项')
  lines.append(status+' · '+lang(option['title'],option['title_zh'])+'\n'+'\n'.join(filter(None,(effect(option),upkeep_text(option)))))
 return '\n\n'.join(lines)

from slay_performance import batched_action

@batched_action
def resolve(ctx,mid,option_id):
 from worlds.sc2 import slay_the_starcraft as s
 from slay_features import award
 record=encounter(ctx,mid)
 developer=__import__('slay_developer_events').mission(ctx,mid)
 if getattr(ctx,'slay_game_active',False) and developer:return False
 if not record or record.get('selected') or (not developer and (mid<0 or not s.can_launch(ctx,mid))):return False
 option=next((o for o in record['options'] if o['id']==option_id),None)
 if option is None or not option_available(s,ctx,option):return False
 before=copy.deepcopy(s.state(ctx))
 try:
  rooms=s.state(ctx).setdefault('rooms',{})
  if option.get('keep_open'):
   # Interactive multi-step loop (e.g. Slippery Bridge: Hold On).
   count=int(record.get('hold_on_count',0))+1
   if option.get('discard'):
    pool=loss_pool(s,ctx,option['discard'])
    rng=random.Random(f"{ctx.slay_config.get('run_seed')}:event-loss:{record['key']}:{option_id}:{count}")
    lost=rng.choice(sorted(pool))
    if not discard_item(s,ctx,option['discard'],lost):ctx.slay_state=before;return False
    record['last_lost_name']=lost
   reroll_id=option.get('reroll_option')
   if reroll_id:
    target_opt=next((o for o in record['options'] if o['id']==reroll_id),None)
    if target_opt is not None:
     upool=loss_pool(s,ctx,'unit')
     prev=target_opt.get('discard_target')
     candidates=[u for u in upool if u!=prev] or upool
     if candidates:
      rng=random.Random(f"{ctx.slay_config.get('run_seed')}:event-reroll:{record['key']}:{count}")
      target_opt['discard_target']=rng.choice(sorted(candidates))
   record['hold_on_count']=count
   record['last_outcome']=option['outcome']
   record['last_outcome_zh']=option['outcome_zh']
   rooms['events'][record['key']]=copy.deepcopy(record)
   s._persist_state(ctx)
   s._request_live_item_refresh(ctx);return True
  if not developer:__import__('slay_relic_rewards50').enter_revealed(s,ctx,mid)
  option['paid_loss']=option.get('actual_loss',option.get('loss',0))
  rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+option.get('actual_gain',option['gain'])-option['paid_loss']
  option['resolved']=True
  s.state(ctx)['spent']=int(s.state(ctx).get('spent',0))+option['cost']+option.get('debt',0)
  if option.get('optional_cost'):
   opt_cost=int(option['optional_cost'])
   if s.credits(ctx)-opt_cost>=__import__('slay_mengsk_statecraft').credit_floor(s,ctx):
    s.state(ctx)['spent']=int(s.state(ctx).get('spent',0))+opt_cost
    option['paid_optional_cost']=opt_cost
   elif option.get('rolled_fallback_mutation'):
    spec=option.get('fallback_mutation',{});dur=int(spec.get('duration',1))
    picks=option['rolled_fallback_mutation']
    names_zh='、'.join(_effect_desc(s,m) for m in picks)
    names_en=', '.join(s.EFFECT_DISPLAY_NAMES.get(m,m) for m in picks)
    option.setdefault('effects',[]).append({'id':'event_mutations','mutation_list':picks,'duration':dur,'affects_battle':True,'description':{'enUS':f'Insufficient credits -> Enemies gain: {names_en} ({dur} battle).','zhCN':f'军费不足 -> 敌方附加突变因子：{names_zh}（持续{dur}场战斗）。'}})
  if option.get('discard_locked_unit'):
   target=option.get('discard_target')
   upool=loss_pool(s,ctx,'unit')
   if target not in upool:target=upool[0] if upool else None
   if not target or not discard_item(s,ctx,'unit',target):ctx.slay_state=before;return False
   option['lost_name']=target
  if option.get('discard'):
   pool=loss_pool(s,ctx,option['discard'])
   rng=random.Random(f"{ctx.slay_config.get('run_seed')}:event-loss:{record['key']}:{option_id}")
   name=rng.choice(sorted(pool))
   if not discard_item(s,ctx,option['discard'],name):ctx.slay_state=before;return False
   option['lost_name']=name
  if option.get('discard_any'):
   rng=random.Random(f"{ctx.slay_config.get('run_seed')}:event-loss-any:{record['key']}:{option_id}")
   avail=[(k,loss_pool(s,ctx,k)) for k in option['discard_any']]
   avail=[(k,p) for k,p in avail if p]
   if avail:
    k,p=rng.choice(avail);name=rng.choice(sorted(p))
    if not discard_item(s,ctx,k,name):ctx.slay_state=before;return False
    option['lost_kind']=k;option['lost_name']=name
  if option.get('slots'):
   from slay_adventure_gear import gear
   data=gear(s,ctx);data['extra_material_slots']=int(data.get('extra_material_slots',0))+option['slots']
   data['capacity']=min(10,data['capacity']+option['slots'])
  def grant_single_item(item_name,overflow_credits=0):
   from slay_adventure_gear import split,add_gear
   if not item_name:return
   if split(item_name)[0]:
    if not add_gear(s,ctx,item_name):
     if overflow_credits:
      rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+int(overflow_credits)
      option['potion_overflow_total']=int(option.get('potion_overflow_total',0))+int(overflow_credits)
     else:raise RuntimeError('Failed to grant gear '+item_name)
   elif ctx.slay_config.get('game_mode')=='expedition':
    from slay_expedition import grant
    grant(s,ctx,[item_name])
   else:award(s,ctx,[item_name])
  if option.get('items'):
   over=int(option.get('potion_overflow_credits',option.get('overflow_credits',0)))
   for x in option['items']:grant_single_item(x,over)
  elif option.get('item'):
   over=int(option.get('potion_overflow_credits',option.get('overflow_credits',0)))
   grant_single_item(option['item'],over)
  if option.get('unit_fallback_item'):
   grant_single_item(option['unit_fallback_item'],0)
  if option.get('unit_fallback_credits'):
   rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+int(option['unit_fallback_credits'])
  if option.get('reward_fallback_credits'):
   rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+int(option['reward_fallback_credits'])
  for ex in option.get('resolved_extra_rewards',()):
   if ex.get('item'):grant_single_item(ex['item'],int(ex.get('overflow_credits',0)))
   elif ex.get('credits'):rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+int(ex['credits'])
  if option.get('reward_items'):__import__('slay_event_rewards').grant(s,ctx,option)
  if option.get('unit_bonus') or option.get('unit_bonuses') or option.get('unit_fallback_bonuses'):
   __import__('slay_self_help').apply(s,ctx,record,option)
  if option.get('event_relic'):
   from slay_adventure_gear import add_gear
   if not add_gear(s,ctx,'relic::'+option['event_relic'],allow_event=True):ctx.slay_state=before;return False
   if option['event_relic']=='stone_sword':
    from slay_battle_supplies import completed_battles
    __import__('slay_relic_expansion').data(s,ctx)['stone_sword_seen']=list(completed_battles(s,ctx))
  if not developer:
   __import__('slay_relic_expansion').on_event_resolved(s,ctx,mid,record,option,rooms)
  if option.get('chance',1)<1:
   outcome_zh='赌赢了。' if option['won'] else '这次没赌中。'
   outcome_en='The gamble paid off.' if option['won'] else 'The gamble did not pay off.'
   option['outcome_zh']=outcome_zh+' '+option['outcome_zh'];option['outcome']=outcome_en+' '+option['outcome']
  from slay_battle_supplies import expire
  if not developer:expire(s,ctx,mid)
  # The roster may have changed during the trade. Snapshot the same fee that
  # record_room_completion / complete_endless_mission will charge, never a new cost.
  option['paid_upkeep']=event_upkeep(s,ctx,mid,record) if not developer else 0
  record['selected']=option_id
  record['effect_start_battle_count']=event_battle_count(s,ctx)
  record['effect_records']=effect_records(s,ctx,record,option)
  # Persist the actual paid/granted outcome and every alternative before advancing.
  rooms['events'][record['key']]=copy.deepcopy(record)
  if developer:
   s._persist_state(ctx)
  elif (s.node(ctx,mid) or {}).get('bonus_signal'):
   rooms['endless_signals_claimed']=int(rooms.get('endless_signals_claimed',0))+1
   s._persist_state(ctx)
  elif s.endless_mode(ctx):
   s.state(ctx)['endless']['selected']=mid
   if not s.complete_endless_mission(ctx,mid,s.state(ctx)['endless']['floor']):
    ctx.slay_state=before;return False
  else:
   s.state(ctx).setdefault('chosen',[]).append(mid)
   rooms.setdefault('completed',[]).append(str(mid))
   __import__('slay_adventure_shop').record_room_completion(s,ctx,mid)
   ctx.slay_completed_missions_signature=None
   s._persist_state(ctx)
 except Exception:
  ctx.slay_state=before;raise
 s._request_live_item_refresh(ctx);return True

@lru_cache(maxsize=1)
def signal_texture():
 """Original circular radar icon, identical before and after resolving an event."""
 from kivy.graphics.texture import Texture
 size=128;pixels=bytearray()
 for y in range(size):
  for x in range(size):
   nx=(x-63.5)/60;ny=(y-63.5)/60;r=math.hypot(nx,ny);a=math.atan2(ny,nx)
   if r>1:pixels.extend((0,0,0,0));continue
   ring=min(abs(r-v) for v in (.27,.52,.77,.98))<.014
   axis=abs(nx)<.008 or abs(ny)<.008
   scan=(a+.7)%(2*math.pi)<.5
   blip=any(math.hypot(nx-bx,ny-by)<.043 for bx,by in ((.35,.28),(-.45,.2),(.12,-.57)))
   pixels.extend((95,224,255,255) if blip else (30,115,153,255) if ring or axis else (12,63,86,255) if scan else (4,20,34,255))
 tex=Texture.create(size=(size,size),colorfmt='rgba');tex.blit_buffer(bytes(pixels),colorfmt='rgba',bufferfmt='ubyte');return tex

def open_event(manager,mid):
 from worlds.sc2 import slay_the_starcraft as s
 from slay_command_ui import label,control,texture
 from slay_theme import panel,ASSETS
 from kivy.uix.boxlayout import BoxLayout
 from kivy.uix.floatlayout import FloatLayout
 from kivy.uix.scrollview import ScrollView
 from kivy.uix.popup import Popup
 from kivy.uix.widget import Widget
 from kivy.uix.image import Image
 from kivy.graphics import Color,Rectangle,Line,Ellipse
 from kivy.metrics import dp
 from kivy.utils import escape_markup
 if getattr(manager,'slay_modal_open',False):return
 record=encounter(manager.ctx,mid)
 if not record:return
 if saved_event_definition(record)[1].get('layout')=='narrative_scene':
  return __import__('slay_event_scene').open_scene(manager,mid,record)
 manager._slay_begin_modal()
 _,definition=saved_event_definition(record)
 from kivy.core.window import Window
 from slay_theme import palette
 from slay_room_ui import event_shell
 popup,content,footer,top_status=event_shell(lang(record['title'],record['title_zh']))
 manager.slay_event_popup=popup;popup.event_record=record;popup.event_options=[]
 pending=[False]
 def auto_text(text,**kwargs):
  widget=label(text,size_hint_y=None,auto_height=True,halign='left',valign='top',**kwargs)
  widget.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(6)));return widget
 def render():
  content.clear_widgets();popup.event_options=[]
  resolved=bool(record.get('selected'))
  estimate=0 if resolved else event_upkeep(s,manager.ctx,mid,record)
  type_labels={'positive':('Opportunity','机遇'),'negative':('Trouble','险情'),'exchange':('Exchange','交换')}
  top_status.text=lang('Recorded','已记录') if resolved else lang(*type_labels.get(record.get('event_type','exchange'),type_labels['exchange']))+' · '+lang('Credits: ','军费：')+str(s.credits(manager.ctx))
  content.add_widget(auto_text(escape_markup(lang(*definition['description'])),font_size=dp(14),color=palette()['text']))
  if resolved:
   selected=next(o for o in record['options'] if o['id']==record['selected'])
   result=BoxLayout(orientation='vertical',padding=dp(10),size_hint_y=None)
   result.bind(minimum_height=result.setter('height'));panel(result)
   result.add_widget(auto_text(escape_markup(lang(selected['outcome'],selected['outcome_zh'])),font_size=dp(14),color=(.48,.89,.70,1)))
   content.add_widget(result)
  for number,option in enumerate(record['options'],1):
   chosen=record.get('selected')==option['id']
   status=(lang('Selected','已选择') if chosen else lang('Forgone','已放弃')) if resolved else str(number).zfill(2)
   choose_button=control('',size_hint_y=None,height=dp(80))
   choose_button.slay_active=chosen
   choose_button.disabled=resolved or not option_available(s,manager.ctx,option)
   foreground=palette()['text'] if not resolved or chosen else (.40,.45,.49,1)
   row=BoxLayout(orientation='horizontal',spacing=dp(12),padding=(dp(12),dp(8)),size_hint=(None,None))
   index=label(status,font_size=dp(12),size_hint_x=None,width=dp(52),color=(.48,.89,.70,1) if chosen else palette()['accent'] if not resolved else foreground)
   row.add_widget(index)
   detail=BoxLayout(orientation='vertical',spacing=dp(3))
   title=auto_text(escape_markup(lang(option['title'],option['title_zh'])),font_size=dp(15),color=foreground)
   detail_text='\n'.join(filter(None,(effect(option),upkeep_text(option,estimate))))
   effects=auto_text(escape_markup(detail_text),font_size=dp(12),color=(.55,.76,.83,1) if not resolved or chosen else foreground)
   detail.add_widget(title);detail.add_widget(effects);row.add_widget(detail)
   if not resolved:row.add_widget(label('›',font_size=dp(24),size_hint_x=None,width=dp(20),color=palette()['accent']))
   choose_button.add_widget(row)
   def layout_button(w,*_,r=row,d=detail):
    w.height=max(dp(76),d.minimum_height+dp(18));r.pos=w.pos;r.size=w.size
   choose_button.bind(pos=layout_button,size=layout_button)
   detail.bind(minimum_height=lambda *_,w=choose_button,fn=layout_button:fn(w))
   layout_button(choose_button)
   if not resolved:
    choose_button.bind(on_release=lambda _,key=option['id']:choose(key));popup.event_options.append(choose_button)
   content.add_widget(choose_button)
  footer.text=lang('Continue Journey','继续航行') if resolved else lang('Return to Route','返回航线')
 def choose(key):
  nonlocal record
  if pending[0]:return
  pending[0]=True
  if resolve(manager.ctx,mid,key):
   record=copy.deepcopy(s.state(manager.ctx)['rooms']['events'][record['key']]);popup.event_record=record
   manager._slay_invalidate_shop_cache();render()
  else:
   pending[0]=False;render()
 def close(*_):popup.dismiss()
 footer.bind(on_release=close)
 def dismissed(*_):
  manager.slay_event_popup=None;manager._slay_end_modal()
  if record.get('selected'):
   manager.slay_chart_buttons=();manager.first_check=True;__import__('slay_command_ui').refresh_route(manager)
 popup.bind(on_dismiss=dismissed);render();popup.open()


def effect_records(s,ctx,record,option):
 """Serializable event provenance. Timed duration counts completed battles only."""
 rows=[]
 def add(text,lifetime='permanent',duration=None):
  rows.append(dict(description=text,lifetime=lifetime,duration=duration,
                   source='event',event_id=record['event_id'],option_id=option['id']))
 if option.get('paid_upkeep'):add(upkeep_text(option),'instant')
 if option.get('discard') or option.get('slots') or option.get('debt'):
  add(effect({**option,'item':None,'cost':0,'gain':0,'actual_gain':0,'loss':0,'paid_loss':0}))
 if option.get('cost') or option.get('gain') or option.get('loss') or option.get('paid_loss'):
  add(effect({**option,'discard':None,'slots':0,'item':None,'debt':0,'effects':[]}),'instant')
 # Future event definitions can provide explicit persistent/timed effects.
 # Keep the effect identifier and duration separate from presentation text.
 for raw in option.get('effects',[]):
  entry=dict(raw)
  entry.update(source='event',event_id=record['event_id'],option_id=option['id'])
  if entry.get('duration') is not None:entry['lifetime']='temporary'
  else:entry.setdefault('lifetime','permanent')
  rows.append(entry)
 return rows

def event_battle_count(s,ctx):
 if s.endless_mode(ctx):return sum(not node.get('room_type') for node in s.state(ctx).get('endless',{}).get('history',[]))
 return sum(not (s.node(ctx,mid) or {}).get('room_type') for mid in s.completed_mission_ids(ctx))

def effect_history(s,ctx):
 result=[]
 for record in s.state(ctx).get('rooms',{}).get('events',{}).values():
  if not record.get('selected') or record.get('event_id')=='initial_gift':continue
  option=next((o for o in record['options'] if o['id']==record['selected']),None)
  if not option:continue
  rows=record.get('effect_records')
  if rows is None:rows=effect_records(s,ctx,record,option)
  elapsed=max(0,event_battle_count(s,ctx)-int(record.get('effect_start_battle_count',event_battle_count(s,ctx))))
  for row in rows:
   if row.get('lifetime')=='acquired' or str(row.get('description','')).startswith(('Acquired: ','已获得：','Acquired event relic: ','已获得事件遗物：')):continue
   row=dict(row)
   if row.get('lifetime')=='temporary':row['remaining']=max(0,int(row.get('duration',0))-elapsed)
   result.append(dict(event=lang(record['title'],record['title_zh']),
                      option=lang(option['title'],option['title_zh']),**row))
 result.extend(__import__('slay_commanders').active_effects(s,ctx))
 return result

def open_effects(manager):
 from worlds.sc2 import slay_the_starcraft as s
 from kivy.uix.boxlayout import BoxLayout
 from kivy.uix.scrollview import ScrollView
 from kivy.uix.popup import Popup
 from kivy.metrics import dp
 from slay_command_ui import control,label
 from slay_theme import panel
 from kivy.utils import escape_markup
 body=BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(10));panel(body)
 scroll=ScrollView(do_scroll_x=False)
 content=BoxLayout(orientation='vertical',spacing=dp(10),size_hint_y=None)
 content.bind(minimum_height=content.setter('height'));scroll.add_widget(content);body.add_widget(scroll)
 rows=effect_history(s,manager.ctx)
 for row in rows:
  life=row.get('lifetime','permanent')
  duration=lang('Permanent','永久') if life=='permanent' else lang('Applied immediately','即时结算') if life=='instant' else lang('Acquired item; use separately','获得物品，使用后另行生效') if life=='acquired' else lang('Remaining battles: ','剩余关卡：')+str(row.get('remaining',0))+'/'+str(row.get('duration',0))
  text='[b]'+escape_markup(row['event'])+'[/b] · '+(lang('Source: Relic','来源：遗物') if row.get('source')=='relic' else lang('Source: Event','来源：事件'))+'\n'+lang('Chosen option: ','所选选项：')+escape_markup(row['option'])+'\n'+duration+'\n'+escape_markup(str(row.get('description',row.get('id',''))))
  card=BoxLayout(orientation='vertical',padding=dp(12),size_hint_y=None);panel(card)
  line=label(text,markup=True,auto_height=True,size_hint_y=None,halign='left',valign='top')
  line.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(8)))
  line.bind(height=lambda w,v,card=card:setattr(card,'height',v+dp(24)))
  card.add_widget(line);content.add_widget(card)
 if not rows:content.add_widget(label(lang('No event effects yet.','尚无事件效果。'),size_hint_y=None,height=dp(80)))
 pop=Popup(title=lang('Event Effects','事件效果'),content=body,size_hint=(.76,.78))
 body.add_widget(control(lang('Close','关闭'),pop.dismiss,size_hint_y=None,height=dp(36)))
 manager.slay_event_effect_popup=pop;pop.open();return pop
