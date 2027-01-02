"""Launcher-side equipment rules; never sends custom effect IDs to Galaxy."""
import copy

def metadata(effect):
    from slay_adventure_gear import gear_catalog
    return gear_catalog().get('potion',{}).get(effect) or gear_catalog().get('relic',{}).get(effect,{})

def mechanics(effect):return metadata(effect).get('mechanics',{})

def rule_text(effect,rule=None):
    from slay_expedition import lang
    rule=mechanics(effect) if rule is None else rule;lines=[]
    if rule.get('initial_relic')=='roaring_conch':
        lines.append(lang('High-risk battle: +650 starting minerals and +650 starting vespene gas. Your first three buildings complete instantly.',
                          '高危战斗开局额外获得650晶体矿和650高能瓦斯，前三座建筑瞬间建造。'))
    if rule.get('combat_consumable'):lines.append(lang('Use this consumable inside the battle.','在战斗中点击消耗品按钮使用。'))
    if rule.get('shop_refreshes'):lines.append(lang('Immediately gain merchant refresh charges: +','立即获得当前星区商店刷新次数：+')+str(rule['shop_refreshes']))
    if rule.get('race_override'):lines.append(lang('Next battle race: ','下一关我方种族：')+{'terran':lang('Terran','人类'),'zerg':lang('Zerg','异虫'),'protoss':lang('Protoss','星灵')}[rule['race_override']])
    if rule.get('reveal_route'):lines.append(lang('Reveals the route while fog of war is enabled.','启用战争迷雾时揭示航线。'))
    if rule.get('potion_slots'):lines.append(lang('Supply capacity (maximum 10) +','物资栏位上限（最多10格） +')+str(rule['potion_slots']))
    if rule.get('credit_multiplier'):lines.append(lang('Battle victory credits ×','本关胜利军费 ×')+str(rule['credit_multiplier']))
    if rule.get('victory_credits'):lines.append(lang('Battle victory credits +','本关胜利军费 +')+str(rule['victory_credits']))
    if rule.get('race_override'):lines.append(lang('Cannot be used in the finale.', '终章不可使用。'))
    if not lines or rule.get('expansion_relic'):
        text=metadata(effect).get('description') or {}
        description=lang(text.get('enUS',''),text.get('zhCN',''))
        if description and description not in lines:lines.append(description)
    return '\n'.join(lines)

def equipment_help_style(s,name):
    """Launcher's art aliases are not necessarily texture names in SC2."""
    from pathlib import PurePosixPath
    from slay_adventure_gear import catalog_entry
    from slay_item_quality import grade, QUALITIES
    quality=grade(s,name)
    icon=PurePosixPath(catalog_entry(name).get("icon") or "")
    native=icon.stem if icon.parent.name=="icons" and icon.stem.startswith(("btn-","icon-","talent-")) else "btn-ability-terran-scannersweep-color"
    return dict(color=QUALITIES[quality][2], quality=quality, native_icon="Assets\\Textures\\"+native+".dds")

def owned_relic(s,ctx,effect,*,direct_only=False):
    from slay_legendary_research import RETIRED, ROWS
    if effect in RETIRED or effect in ROWS:return False
    from slay_adventure_gear import effect_parts
    from slay_expedition import records
    from slay_relic_catalog50 import EVOLUTIONS
    relics=records(s,ctx).get('gear',{}).get('relics',[])
    if effect in relics or (effect in EVOLUTIONS and EVOLUTIONS[effect] in relics):return True
    if direct_only:return False  # Developer purchases may overlap existing blessing effects.
    parts=effect_parts(effect)
    return bool(parts) and all(e in set(s.state(ctx).get('permanent_blessings',[]))|set(s.state(ctx).get('permanent_boons',[])) for e in parts)

def _source_candidates(s, ctx, include_pending):
    from slay_expedition import records
    data = records(s, ctx).get('gear', {})
    relics = tuple(data.get('relics', ()))
    pending = tuple(data.get('pending', ())) if include_pending else ()
    if not relics and not pending:
        return ()
    cache = getattr(ctx, '_slay_read_cache', None)
    key = ('gear_source_candidates', relics, pending)
    if cache is not None and key in cache:
        return cache[key]

    from slay_adventure_gear import (POTION, RELIC, available_catalog, gear_catalog,
                                     gear_race_allowed, kind_enabled, restricted_blessing_relic)
    from slay_commanders import track_allowed
    from slay_run_options import disabled_items

    # Event and restricted relics have their own ownership rules outside the shop catalog.
    allowed_relics = set()
    if relics and kind_enabled(ctx, RELIC):
        catalog = gear_catalog()['relic']
        for effect in relics:
            row = catalog.get(effect, {})
            if not row.get('disabled') and (row.get('event_only') or
                    ((row.get('unit_relic') or restricted_blessing_relic(ctx, effect)) and
                     gear_race_allowed(ctx, RELIC + effect) and track_allowed(s, ctx, RELIC + effect))):
                allowed_relics.add(effect)
    if any(e not in allowed_relics for e in relics):
        allowed_relics.update(available_catalog(ctx, 'relic', include_initial=True, include_legendary=True, include_units=True))
    allowed_potions = {'rich_minerals', 'odin'}  # Legacy prepared supplies.
    if any(e not in allowed_potions for e in pending):
        allowed_potions.update(available_catalog(ctx, 'potion', include_initial=True, include_legendary=True))
    disabled = set(disabled_items(s, ctx))
    entries = tuple((prefix, e) for prefix, equipped, allowed in
                    ((RELIC, relics, allowed_relics), (POTION, pending, allowed_potions))
                    for e in equipped if e in allowed and prefix + e not in disabled)
    if cache is not None:
        cache[key] = entries
    return entries


def _conch_high_risk(s, ctx, mid):
    if mid is None:
        return False
    cache = getattr(ctx, '_slay_read_cache', None)
    if cache is None:
        return bool(s._merged_nodes(ctx).get(int(mid), {}).get('high_risk'))
    if 'conch_high_risk_missions' not in cache:
        cache['conch_high_risk_missions'] = {key for key, row in s._merged_nodes(ctx).items() if row.get('high_risk')}
    return int(mid) in cache['conch_high_risk_missions']


def sources(s,ctx,mid,include_pending=True,validate=True):
    from slay_adventure_gear import effect_parts,POTION,RELIC
    result=[]
    for prefix,effect in _source_candidates(s, ctx, include_pending):
        if effect.startswith('initial_') and (effect!='initial_roaring_conch' or not _conch_high_risk(s, ctx, mid)):continue
        parts=effect_parts(effect)
        if validate and prefix==POTION and parts and not all(s._blessing_allowed_for_mission(ctx,mid,p) for p in parts):continue
        if validate and prefix==RELIC and parts:
            parts=[p for p in parts if s._blessing_allowed_for_mission(ctx,mid,p)]
            if not parts and not mechanics(effect):continue
        rule=mechanics(effect)
        if rule.get('race_override') and finale_race_locked(ctx,mid):continue
        if prefix==POTION and rule.get('race_override'):
            from worlds.sc2.mission_tables import lookup_id_to_mission
            original=lookup_id_to_mission[mid]
            if not any(m.get_short_name()==original.get_short_name() and m.race.name.lower()==rule['race_override'] for m in lookup_id_to_mission.values()):continue
        result.append({'name':prefix+effect,'effects':parts,'mechanics':rule})
    return result

def finale_race_locked(ctx, mid):
    """Keep the assigned race for epilogue missions and saved Act IV routes."""
    from worlds.sc2.mission_tables import SC2Campaign, lookup_id_to_mission
    config = getattr(ctx, 'slay_config', {})
    node = config.get('nodes', {}).get(str(mid), {})
    mission = lookup_id_to_mission.get(int(node.get('launch_mission_id', mid)))
    return (config.get('game_mode') == 'expedition' and node.get('act') == 4
            or mission is not None and mission.campaign == SC2Campaign.EPILOGUE)


def race_change_blocked(s, ctx, mid=None):
    if mid is not None: return finale_race_locked(ctx, mid)
    frontier = s.current_frontier(ctx)
    if frontier: return all(finale_race_locked(ctx, ident) for ident in frontier)
    path = s.chosen_path(ctx)
    return bool(path and finale_race_locked(ctx, path[-1]))


def income(entries):
    multiplier=1.;bonus=0
    for entry in entries:
        rules=entry['mechanics'];multiplier*=rules.get('credit_multiplier',1);bonus+=rules.get('victory_credits',0)
    return multiplier,bonus

def mission_scope(s,ctx,mid):
    """AP mission IDs repeat in Endless; a floor is part of consumable identity."""
    mode=getattr(ctx,'slay_config',{}).get('game_mode','adventure')
    if mode=='endless':return [mode,int(s.state(ctx).get('endless',{}).get('floor',0))]
    raw=getattr(ctx,'slay_config',{}).get('nodes',{}).get(str(mid),{})
    return [mode,int(raw.get('layer',0))]

def mission_snapshot(s,ctx,mid):
    from slay_expedition import records
    snapshot=records(s,ctx).get('gear_missions',{}).get(str(mid))
    if snapshot is None:return None
    if 'scope' in snapshot:
        if snapshot['scope']!=mission_scope(s,ctx,mid):return None
        return __import__('slay_developer_events').refresh_snapshot(s,ctx,mid,snapshot)
    # Old fixed routes have unique IDs. On an old Endless save, only the
    # currently selected battle can own a snapshot without a recorded floor.
    if s.endless_mode(ctx) and s.state(ctx).get('endless',{}).get('selected')!=int(mid):return None
    return __import__('slay_developer_events').refresh_snapshot(s,ctx,mid,snapshot)

def expire_active_potions(s,ctx,mid=None):
    """Called by real floor transitions, never by previews or help queries."""
    from slay_expedition import records
    rec=records(s,ctx);active=rec.get('active_potion_mission')
    if not active:return False
    if mid is not None and active['scope']==mission_scope(s,ctx,mid) and int(active['mid'])==int(mid):return False
    s.state(ctx).get('temporary_blessings',{}).pop(str(active['mid']),None)
    rec.pop('active_potion_mission',None)
    return True

def launch_mission(ctx,mid):
    """Swap only the physical map variant; canonical AP checks retain their IDs."""
    from worlds.sc2.mission_tables import lookup_id_to_mission
    from worlds.sc2 import slay_the_starcraft as s
    explicit = getattr(ctx, 'slay_catalog_mission_id', None)
    if explicit == mid:
        return lookup_id_to_mission[mid]
    config = getattr(ctx, 'slay_config', None) or {}
    node=config.get('nodes',{}).get(str(mid),{})
    target=node.get('launch_mission_id',mid) if config.get('game_mode')=='expedition' else mid
    original=lookup_id_to_mission[int(target)]
    if config.get('commander_id') == 'dehaka':
        # Keep the canonical AP location IDs while using the map's native swarm opening.
        return next((m for m in lookup_id_to_mission.values()
                     if m.map_file == original.map_file and m.race.name == 'ZERG'), original)
    if finale_race_locked(ctx,mid):return original
    snapshot=mission_snapshot(s,ctx,mid)
    entries=snapshot.get('sources',[]) if snapshot else sources(s,ctx,mid)
    race=next((e['mechanics'].get('race_override') for e in entries if e['mechanics'].get('race_override')),None)
    if not race:return original
    variants=sorted((m for m in lookup_id_to_mission.values() if m.get_short_name()==original.get_short_name() and m.race.name.lower()==race),key=lambda m:m.id)
    return variants[0] if variants else original

def install(s):
    if getattr(s,'_gear_rules_installed',False):return
    s._gear_rules_installed=True
    previous_masks=s.effect_masks_for_mission
    def research_masks(ctx,mid):
        masks=list(previous_masks(ctx,mid))
        if s.enabled(ctx) and s.state_ready(ctx):
            # Legacy boon and blessing records may still contain this effect.
            # Only owned legendary research can enable the cannon summon.
            bank, bit = s.EFFECT_BANK_BITS["boon_archon_cannons"]
            masks[bank] &= ~bit
            for effect in __import__("slay_legendary_research").active(s,ctx):
                if effect in s.EFFECT_BANK_BITS:
                    bank,bit=s.EFFECT_BANK_BITS[effect]
                    masks[bank]|=bit
        return tuple(masks)
    s.effect_masks_for_mission=research_masks
    from slay_expedition import records
    from slay_adventure_gear import enabled
    from slay_adventure_gear import effect_parts,gear,POTION
    old_nodes=s.nodes
    def nodes(ctx):
        result=old_nodes(ctx)
        if not enabled(ctx) or not s.state_ready(ctx):return result
        for mid,raw in list(result.items()):
            if raw.get('room_type'):continue
            row=dict(raw);result[mid]=row
            snapshot=mission_snapshot(s,ctx,mid)
            if snapshot is None and ctx.is_mission_completed(mid):continue
            entries=snapshot['sources'] if snapshot is not None else sources(s,ctx,mid,validate=False)
            mult,bonus=income(entries)
            keys={e['name'][7:] for e in entries if e['name'].startswith('relic::')}
            if 'old_compass' in keys:
                exp_data=records(s,ctx).get('relic_expansion',{})
                if (snapshot is not None and snapshot.get('old_compass')) or (snapshot is None and exp_data.get('old_compass_pending')):
                    mult*=1.25
            if 'lightning_rod' in keys and not getattr(ctx,'_slay_nodes_sev_guard',False):
                ctx._slay_nodes_sev_guard=True
                try:
                    bonus+=20*__import__('slay_relic_expansion').mutation_severity(s,ctx,mid)
                finally:
                    ctx._slay_nodes_sev_guard=False
            if 'old_ledger' in keys:
                from slay_adventure_gear import gear as _g_data, gear_catalog as _g_cat
                _cat_r=_g_cat()['relic']
                _common_cnt=sum(1 for _rk in _g_data(s,ctx).get('relics',[]) if int(_cat_r.get(_rk,{}).get('quality',0))==1)
                bonus+=20*min(10,_common_cnt)
            if 'copper_weight' in keys:
                if snapshot is not None and 'copper_weight_full' in snapshot:
                    if not snapshot.get('copper_weight_full'):bonus+=150
                else:
                    from slay_adventure_gear import gear as _g_data
                    if len(_g_data(s,ctx).get('support',[]))<6:bonus+=150
            row['credit_reward']=round(int(raw.get('credit_reward',0))*mult+bonus)
        return result
    s.nodes=nodes
    old_commit=s.commit_mission
    def commit(ctx,mid):
        if not enabled(ctx):return old_commit(ctx,mid)
        raw=old_nodes(ctx).get(mid,{})
        from slay_battle_supplies import expire
        if raw.get('room_type'):return old_commit(ctx,mid)
        before=copy.deepcopy(s.state(ctx));snapshot=mission_snapshot(s,ctx,mid)
        entries=snapshot['sources'] if snapshot is not None else sources(s,ctx,mid)
        if finale_race_locked(ctx,mid):
            entries=[e for e in entries if not e.get('mechanics',{}).get('race_override')]
        try:
            expire_active_potions(s,ctx,mid)
            if snapshot is not None:
                assigned=s.state(ctx).setdefault('temporary_blessings',{}).setdefault(str(mid),[])
                assigned.extend(p for e in entries if e['name'].startswith(POTION) for p in e['effects'] if p not in assigned)
            if not old_commit(ctx,mid):ctx.slay_state=before;return False
            rec=records(s,ctx);frozen=rec.setdefault('gear_missions',{})
            if snapshot is None:
                # Native potions are consumed by the inner gear commit. Local
                # economics potions are consumed here and never enter AP flags.
                consumed={e['name'][len(POTION):] for e in entries if e['name'].startswith(POTION) and not e['effects']}
                data=gear(s,ctx);data['pending']=[e for e in data['pending'] if e not in consumed]
                entries=[e for e in entries if not e['name'].startswith(POTION) or e['name'][len(POTION):] not in data['pending']]
                frozen[str(mid)]={'sources':entries,'scope':mission_scope(s,ctx,mid)}
            else:
                snapshot['scope']=mission_scope(s,ctx,mid)
                snapshot['sources']=entries
            # Restore the same consumed potion package after a failed launch,
            # client restart or replay. No inventory item is consumed again.
            potion_effects=[part for entry in entries if entry['name'].startswith(POTION) for part in entry['effects']]
            if potion_effects:
                assigned=s.state(ctx).setdefault('temporary_blessings',{}).setdefault(str(mid),[])
                assigned.extend(p for p in potion_effects if p not in assigned)
            rec['active_potion_mission']={'mid':int(mid),'scope':mission_scope(s,ctx,mid)}
            from slay_expedition import align_checkpoint_unit
            align_checkpoint_unit(s,ctx,mid,launch_mission(ctx,mid).race.name.lower())
            expire(s,ctx,mid);s._persist_state(ctx)
        except Exception:ctx.slay_state=before;raise
        return True
    s.commit_mission=commit
    old_endless_complete=s.complete_endless_mission
    def complete_endless(ctx,mid,floor):
        if not old_endless_complete(ctx,mid,floor):return False
        if expire_active_potions(s,ctx):s._persist_state(ctx)
        return True
    s.complete_endless_mission=complete_endless
    # Mission links use the existing base tooltip without the equipment section.
    old_signature=s.ui_signature
    def signature(ctx):
        native=old_signature(ctx)
        if not enabled(ctx) or not s.state_ready(ctx):return native
        data=records(s,ctx).get('gear',{})
        return native+(tuple(data.get('relics',[])),tuple(data.get('pending',[])),data.get('capacity',5),repr(records(s,ctx).get('gear_missions',{})))
    s.ui_signature=signature
    old_mutations=s._effective_mutations
    def mutations(ctx,mid):
        result=list(old_mutations(ctx,mid))
        if enabled(ctx) and s.state_ready(ctx):
            from slay_events import effect_history
            for row in effect_history(s,ctx):
                if row.get('lifetime')=='temporary' and int(row.get('remaining',0))<=0:continue
                if row.get('lifetime')=='instant':continue
                for eff in row.get('mutation_list',()):
                    if eff in s.EFFECT_BANK_BITS and eff not in result and s._mutation_allowed_for_mission(ctx,mid,eff):
                        result.append(eff)
                eid=row.get('id')
                if eid in s.EFFECT_BANK_BITS and eid not in s.BLESSING_SEVERITY and not str(eid).startswith(('boon_','tea_','snake_','self_help','event_')):
                    if eid not in result and s._mutation_allowed_for_mission(ctx,mid,eid):
                        result.append(eid)
        return result
    s._effective_mutations=mutations
    old_blessings=s._effective_blessings
    def blessings(ctx,mid):
        result=list(old_blessings(ctx,mid))
        if enabled(ctx) and s.state_ready(ctx):
            from slay_events import effect_history
            for row in effect_history(s,ctx):
                if row.get('lifetime')=='temporary' and int(row.get('remaining',0))<=0:continue
                if row.get('lifetime')=='instant':continue
                eid=row.get('id')
                if eid in s.EFFECT_BANK_BITS and (eid in s.BLESSING_SEVERITY or str(eid).startswith('boon_')):
                    if eid not in result and s._blessing_allowed_for_mission(ctx,mid,eid):
                        result.append(eid)
        return result
    s._effective_blessings=blessings


def economy_relic_mask(s,ctx,mid,entries=None):
    """Enhance only eligible relic sources. Composite and single entries share the same bit."""
    from slay_adventure_gear import RELIC, ECONOMY_RELICS, ECONOMY_RELIC_BITS
    if entries is None:
        frozen=mission_snapshot(s,ctx,mid)
        entries=frozen.get('sources',[]) if frozen is not None else sources(s,ctx,mid,include_pending=False)
    mask=0
    for entry in entries:
        key=entry['name']
        if key.startswith(RELIC) and key[len(RELIC):] in ECONOMY_RELICS:
            for effect in entry.get('effects',()):
                mask |= ECONOMY_RELIC_BITS.get(effect,0)
    return mask


def mission_help_entries(s,ctx,mid):
    """Read the exact applied effect lists and frozen equipment; never consume items."""
    from slay_expedition import records,lang
    from slay_adventure_gear import POTION,RELIC,title,effect_description
    from slay_zhcn import tr
    if not s.enabled(ctx) or not s.state_ready(ctx):return []
    state=s.state(ctx);rec=records(s,ctx);node=s.node(ctx,mid) or {}
    mutations=s._effective_mutations(ctx,mid)
    blessings=list(dict.fromkeys(s._effective_blessings(ctx,mid)+s._permanent_boon_effects(ctx)))
    frozen=mission_snapshot(s,ctx,mid)
    equipment=frozen.get('sources',[]) if frozen is not None else sources(s,ctx,mid)
    from slay_adventure_gear import ECONOMY_RELIC_BITS, ECONOMY_DESCRIPTIONS, ECONOMY_RELICS, economy_text
    economy=economy_relic_mask(s,ctx,mid,equipment)
    origins={};direct=set()
    def origin(effect,text):
        bucket=origins.setdefault(effect,[])
        if text not in bucket:bucket.append(text)
        direct.add(effect)
    events={}
    event_effects={}
    for encounter in state.get('rooms',{}).get('events',{}).values():
        chosen=encounter.get('selected')
        option=next((o for o in encounter.get('options',[]) if o.get('id')==chosen),{}) if chosen else {}
        if option.get('item'):
            events.setdefault(option['item'],[]).append(lang(encounter.get('title','Event'),encounter.get('title_zh','事件')))
        if option.get('event_relic'):
            events.setdefault(RELIC+option['event_relic'],[]).append(lang(encounter.get('title','Event'),encounter.get('title_zh','事件')))
    from slay_events import effect_history
    for row in effect_history(s,ctx):
        if row.get('lifetime')=='temporary' and int(row.get('remaining',0))<=0:continue
        if row.get('lifetime')=='instant':continue
        src=lang('Event','事件')+' · '+row.get('event','')
        for eff in row.get('mutation_list',()):event_effects.setdefault(eff,[]).append(src)
        eid=row.get('id')
        if eid in s.EFFECT_BANK_BITS:event_effects.setdefault(eid,[]).append(src)
    for eff,srcs in event_effects.items():
        for src in srcs:origin(eff,src)
    def equipment_source(entry):
        text=lang('Consumable','消耗品') if entry['name'].startswith(POTION) else lang('Relic','遗物')
        text+=' · '+title(s,entry['name'])
        # Acquisition and the effect's immediate source are distinct facts.
        if entry['name'] in events:
            text+=lang(' (acquired from event: ','（获得于事件：')+' / '.join(events[entry['name']])+lang(')', '）')
        return text
    for entry in equipment:
        for effect in entry.get('effects',[]):origin(effect,equipment_source(entry))
    raw=getattr(ctx,'slay_config',{}).get('nodes',{}).get(str(mid),{})
    if s.endless_mode(ctx):
        raw=next((n for n in state.get('endless',{}).get('choices',[]) if n.get('mission_id')==mid),raw)
    mission=lang('Mission','关卡')+' · '+tr(node.get('display_mission_name',node.get('mission_name',str(mid))))
    clear=s._test_override_for_mission(ctx,mid)['clear']
    if not clear:
        for effect in raw.get('mutators',[])+raw.get('blessings',[]):origin(effect,mission)
    for effect in s._test_override_for_mission(ctx,mid)['effects']:
        origin(effect,lang('Test console','测试控制台'))
    for effect in mutations+blessings:
        if effect in node.get('mutators',[])+node.get('blessings',[]) and effect not in direct:
            origin(effect,mission+lang(' (mission adjustment)','（本关调整）'))
        if effect in state.get('permanent_boons',[]):
            origin(effect,lang('Permanent boon','永久馈赠')+' · '+tr(s.EFFECT_DISPLAY_NAMES.get(effect,effect)))
        if effect in state.get('permanent_blessings',[]) and not any(effect in e.get('effects',[]) and e['name'].startswith(RELIC) for e in equipment):
            origin(effect,lang('Permanent blessing (legacy source not recorded)','永久赐福（旧存档未记录具体来源）'))
        if effect in state.get('permanent_mutations',[]):
            origin(effect,lang('Permanent mutation (legacy source not recorded)','永久因子（旧存档未记录具体来源）'))
    # Some native boon packages grant additional blessings at launch.
    chaos='boon_chaos_blessings' in blessings
    for effect in mutations+blessings:
        if effect not in origins:
            text=lang('Permanent boon · Chaos Blessings','永久馈赠 · 混沌祝福') if chaos and effect in blessings else lang('Temporary effect (legacy source not recorded)','临时效果（旧存档未记录具体来源）')
            origin(effect,text)
    entries=[dict(title=lang('This Mission: Mutations and Blessings','本关因子与祝福'),
                  body=mission+'\n'+lang(f'{len(mutations)} mutations · {len(blessings)} blessings',f'{len(mutations)} 个因子 · {len(blessings)} 个祝福')+'\n'+lang('Each entry below describes an active effect and its source.','下方各条目列出本关实际生效的效果及其来源。'))]
    for kind,effects in ((lang('Mutation','突变因子'),mutations),(lang('Blessing','祝福'),blessings)):
        for effect in effects:
            name=tr(s._mission_effect_name(ctx,mid,effect))
            description=s._mission_effect_description(ctx,mid,effect)
            if economy & ECONOMY_RELIC_BITS.get(effect,0):
                description=lang(*ECONOMY_DESCRIPTIONS[effect])
            if not description and effect.startswith('boon_'):
                description=s.shop_entry_description(s._boon_id(effect[5:]))
            color='FF7474' if effect in mutations else {1:'72E09D',2:'65B6FF',3:'BC7BEE'}.get(s.BLESSING_SEVERITY.get(effect,1),'FFD166')
            entries.append(dict(title=kind+' · '+name,color=color,effect=effect,
                                body=lang('Source: ','来源：')+' / '.join(origins[effect])+'\n\n'+tr(description)))
    for entry in equipment:
        rule=rule_text(entry['name'].split('::',1)[1],entry['mechanics'])
        if not rule and entry['name'].startswith(RELIC):
            if entry['name'][len(RELIC):] in ECONOMY_RELICS:
                text=economy_text(entry['effects'])
                rule=lang(text['enUS'],text['zhCN'])
            else:
                rule=effect_description(s,entry['name'])
        if entry['name']=='relic::gravel_drill':
            from slay_relic_expansion import temporary
            picks=temporary(s,ctx,mid)
            # Ice technologies may share the mission package; only show drill picks.
            snapshot=mission_snapshot(s,ctx,mid) or {}
            picks=snapshot.get('drill_tech',picks)
            rule+='\n\n'+lang('This mission: ','本关提供：')+(' / '.join(tr(s.shop_entry_display_name(n)) for n in picks) if picks else lang('No eligible technologies.','无符合条件的单位科技，不生效。'))
        if rule:
            entries.append(dict(title=lang('Equipment rules','装备附加效果')+' · '+title(s,entry['name']),
                                body=lang('Source: ','来源：')+equipment_source(entry)+'\n\n'+rule,
                                **equipment_help_style(s,entry['name'])))
    return entries



def mission_native_commands(s,ctx,mid):
    """Mandatory short gameplay configuration, sent just after LoadFinished."""
    level=max(0,min(3,s.purchased_count(ctx,s.NOVA_BOYFRIEND))) if s._progression_owned(ctx,s.NOVA_UNLOCK) else 0
    aiur=max((int(e["mechanics"].get("aiur_launcher_level",bool(e["mechanics"].get("aiur_launcher")))) for e in sources(s,ctx,mid)),default=0)
    glory=any(e['mechanics'].get('dragoon_battle_glory') for e in sources(s,ctx,mid))
    death=any(e["mechanics"].get("death_whirlwind") for e in sources(s,ctx,mid))
    research=__import__("slay_legendary_research").active(s,ctx)
    aiur=max(aiur,min(3,research.get("aiur_baneling_launcher",0)))
    glory=glory or "dragoon_battle_glory" in research
    death=death or "death_whirlwind" in research
    relic_commands=__import__("slay_relic_expansion").native_commands(s,ctx,mid)
    relic_mask=int(relic_commands[0].split()[1])
    tea_arms,tea_bitter=__import__("slay_tea_master").native_flags(s,ctx,mid)
    from slay_meta_tech import active_level, economy_config
    feeding = active_level(s, ctx, "Progressive Feeding Rooms")
    economy, tier = economy_config(s,ctx)
    from slay_void_curse import void_curse_command
    command = void_curse_command(s, ctx, mid)
    curse = [command] if command else []
    return [f"?SlayRomance {level} {int(aiur)} {int(glory)} {int(death)} {relic_mask} {tea_arms} {tea_bitter} 0 {economy} {tier} {feeding}"] + [__import__("slay_zerg_research").command(s, ctx)] + relic_commands + __import__("slay_self_help").native_commands(s,ctx,mid) + __import__("slay_snake").native_commands(s,ctx,mid) + __import__("slay_raynor_bounty").native_commands(s,ctx,mid) + curse

def mission_help_commands(s,ctx,mid,*,include_native=True):
    """Small UTF-8 chat packets, applied only after AP's LoadFinished handshake."""
    import html,re
    entries=mission_help_entries(s,ctx,mid)
    native=mission_native_commands(s,ctx,mid) if include_native else []
    if not entries:return native
    def native_text(value):
        value=re.sub(r'\[/?(?:b|i|color(?:=[^\]]+)?)\]','',str(value))
        return html.escape(value,quote=False).replace('\r','').replace('\n','<n/>')
    def packets(op,value):
        prefix='?SlayHelp '+op+' ';chunk=''
        for char in value:
            if len((prefix+chunk+char).encode('utf-8'))>220:
                yield prefix+chunk;chunk=''
            chunk+=char
        if chunk:yield prefix+chunk
    commands=['?SlayHelp reset']
    mutations=set(s._effective_mutations(ctx,mid))
    for entry in entries[:256]:
        commands.append('?SlayHelp begin')
        title=native_text(entry['title'])
        if entry.get('color'):title='<c val="'+entry['color']+'">'+title+'</c>'
        commands.extend(packets('title',title))
        commands.extend(packets('body',native_text(entry['body'])))
        icon='btn-ability-zerg-basicmutation.dds' if entry.get('effect') in mutations else 'btn-ability-protoss-psistorm-color.dds' if entry.get('effect') else 'btn-ability-terran-scannersweep-color.dds'
        commands.append('?SlayHelp icon '+(entry.get('native_icon') or 'Assets\\Textures\\'+icon))
        commands.append('?SlayHelp add')
    return commands+native
