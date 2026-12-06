"""One read-only battle presentation for the desktop briefing and the map."""
import html
import re
from pathlib import Path

from slay_expedition import lang
from slay_zhcn import tr



from slay_void_curse import void_factions
from slay_web.assets_url import icons   # 帧里的图标统一成 /assets/…；commands() 只用 Path(...).stem


def _assets_icon(name):
    """slay_assets/icons 下的图标；作者正文里两处写死的名字与资产对不上，这里指到真实文件。"""
    from slay_assets_resolver import _effect_root
    return str(_effect_root() / 'icons' / name)


def battle_rows(s, ctx, mid):
    import slay_adventure_gear as gear
    from slay_gear_rules import mission_snapshot, sources
    from slay_events import effect_history
    from slay_assets_resolver import effect_icon
    from slay_relic_expansion import NATIVE, NATIVE2, NATIVE3, NATIVE4, combat_unit_count, full_tech_unit_count, mutation_severity
    from slay_expedition import records

    factors, relics, events = [], [], []
    try:
        _b_snap = __import__('slay_raynor_bounty').snapshot(s, ctx)
        if _b_snap:
            for _b in _b_snap.get('active', ()):
                events.append(dict(
                    name=f"悬赏：{_b['title']}（{'★'*int(_b['tier'])}）",
                    status='悬赏',
                    # 原写死的 btn-ability-terran-scanner-color.png 在 slay_assets 下不存在；
                    # 同一目录里实际有的是 scannersweep-color 版（作者内容写的名字与资产不符）。
                    icon=_assets_icon('btn-ability-terran-scannersweep-color.png'),
                    description=f"{_b['description']} 奖励：{_b['reward']['label']}｜违约金：{_b['penalty']} 军费",
                ))
    except Exception:
        pass
    try:
        for _m_row in __import__('slay_mengsk_statecraft').briefing_rows(s, ctx, mid):
            events.append(dict(
                name=_m_row['name'],
                status=_m_row.get('status', '帝国法令'),
                icon=_assets_icon('im_hq.png'),
                description=_m_row['description'],
            ))
    except Exception:
        pass
    if void_factions(s,ctx,mid):
        factors.append(dict(name=lang('Void Curse','虚空诅咒'), status=lang('Curse','诅咒'), blessing=False, severity=0,
                            icon=str(Path(effect_icon('void_rifts')).with_name('voidrifts_coop.png')), description=lang(
                                'Enemy forces gain campaign technology. Terrans field mercenaries, Zerg combine strains and field advanced morphs, and Protoss field faction-specific war council units.',
                                '埃蒙察觉到了你....并且加强了警备')))
    for blessing, ids in ((False, s._effective_mutations(ctx, mid)),
                          (True, list(s._effective_blessings(ctx, mid)) + list(s._permanent_boon_effects(ctx)))):
        kind = lang('Blessing', '祝福') if blessing else lang('Curse', '诅咒')
        for key in dict.fromkeys(ids):
            desc = s._mission_effect_description(ctx, mid, key)
            if not desc and key.startswith('boon_'):
                desc = s.shop_entry_description(s._boon_id(key[5:]))
            factors.append(dict(name=tr(s._mission_effect_name(ctx, mid, key)), description=tr(desc or ''),
                                icon=effect_icon(key), status=kind, blessing=blessing,
                                severity=s.GOLDEN_GOOSE_MUTATIONS.get(key, 0)))
    snapshot = mission_snapshot(s, ctx, mid)
    equipment = snapshot['sources'] if snapshot is not None else sources(s, ctx, mid)
    for item in equipment:
        name = item['name']
        if not name.startswith(gear.RELIC):
            continue
        key = gear.split(name)[1]
        rule = item.get('mechanics', {})
        if key not in NATIVE and key not in NATIVE2 and key not in NATIVE3 and key not in NATIVE4 and key not in ('abacus_bead','warp_stone','red_inkpad','bone_shard','snake_bite','gravel_drill','whistle_candy','initial_roaring_conch',
                                              'commander_unity','commander_infested_vodka',
                                              'commander_primal_genome','commander_mandate_seal') and not any(
            rule.get(k) for k in ('dragoon_battle_glory','death_whirlwind','aiur_launcher','aiur_launcher_level','race_override')
        ):
            continue
        if key == 'gravel_drill' and snapshot is not None and not snapshot.get('drill_tech'):
            continue
        if key == 'whistle_candy':
            candy_picks = snapshot.get('candy_tech', []) if snapshot is not None else []
            candy_stacks = min(3, int(records(s, ctx).get('relic_expansion', {}).get('candy_no_shop_wins', 0)) // 2)
            if (snapshot is not None and not candy_picks) or (snapshot is None and candy_stacks <= 0):
                continue
        description=gear.effect_description(s,name)
        if key=='commander_unity':
            from slay_commanders import unity_description
            description=unity_description(s,ctx,mid)
        elif key=='commander_infested_vodka':
            from slay_stukov import description as infested_bonuses
            description=lang('Command structures can train Infested SCVs and spread creep.',
                             '指挥中心和虫族主基地可孵化被感染的 SCV，并持续扩散菌毯。')+'\n'+infested_bonuses(s,ctx,mid)
        elif key=='commander_primal_genome':
            description=lang('Your starting Hatchery, Lair or Hive becomes a Primal Hive. Gain Dehaka and two Primal Drones. Dehaka revives at the starting base.',
                             '开局的孵化场、虫穴和主巢转为原始主巢，并获得德哈卡和两只原始工蜂。德哈卡在出生基地复活。')
        elif key=='gravel_drill' and snapshot is not None:
            description=lang('Technologies for this battle: ','本关提供：')+'、'.join(
                tr(s.shop_entry_display_name(pick)) for pick in snapshot['drill_tech'])
        elif key=='whistle_candy':
            if snapshot is not None and snapshot.get('candy_tech'):
                description=lang('Temporary technologies this battle: ','本关临时科技：')+'、'.join(
                    tr(s.shop_entry_display_name(pick)) for pick in snapshot['candy_tech'])
            else:
                candy_stacks=min(3,int(records(s,ctx).get('relic_expansion',{}).get('candy_no_shop_wins',0))//2)
                description=lang(f'Will grant {candy_stacks} random temporary unit technologies at mission start.',
                                 f'本关开局将随机提供 {candy_stacks} 项临时单位科技。')
        elif key=='light_pack':
            empty=int(snapshot['light_pack_empty']) if snapshot is not None and 'light_pack_empty' in snapshot else min(6,max(0,6-len(gear.gear(s,ctx).get('support',[]))))
            if empty<=0:
                continue
            description=lang(f'Empty support slots: {empty}. Unit movement speed +{empty*2}%, build and train speed +{empty*3}%.',
                             f'本关支援栏空位：{empty} 格；所有单位移动速度 +{empty*2}%，建造和训练速度 +{empty*3}%。')
        elif key=='anvil':
            cnt=min(8,full_tech_unit_count(s,ctx,mid))
            if cnt<=0:
                continue
            armor=format(cnt*0.5,'.10g')
            description=lang(f'Fully upgraded unit types: {cnt}. All units gain +{armor} armor and +{cnt*4}% life.',
                             f'当前已集齐全部单位科技的兵种：{cnt} 种；全军护甲 +{armor}，生命值 +{cnt*4}%。')
        elif key=='old_compass':
            active_compass=(snapshot is not None and snapshot.get('old_compass')) or (snapshot is None and records(s,ctx).get('relic_expansion',{}).get('old_compass_pending'))
            if not active_compass:
                continue
            description=lang('Activated by an unknown supply cache: +500 starting minerals, +250 starting vespene gas, and +20% victory credits this battle.',
                             '已由未知补给节点激活：本关开局额外获得 500 晶体矿和 250 高能瓦斯，胜利军费提高 20%。')
        elif key=='lightning_rod':
            sev=mutation_severity(s,ctx,mid)
            if sev<=0:
                continue
            description=lang(f'Active enemy mutation severity: {sev}. All units gain +{sev*2}% damage and +{sev*2}% life; +{sev*15} victory credits.',
                             f'本关敌方突变因子严重度：{sev}；全军伤害 +{sev*2}%，生命值 +{sev*2}%，胜利额外奖励 +{sev*15} 军费。')
        elif key=='single_ticket':
            cnt=combat_unit_count(s,ctx)
            if cnt<=8:
                description=lang(f'Combat unit types: {cnt}/8 (active). All units gain +25% damage and +25% life; supply cap -40 (minimum 120).',
                                 f'当前战斗兵种：{cnt}/8 种（已激活）；全军伤害 +25%，生命值 +25%，人口上限降低 40（最低 120）。')
            else:
                description=lang(f'Combat unit types: {cnt}/8 (over limit, stat bonus inactive). Supply cap -40 (minimum 120).',
                                 f'当前战斗兵种：{cnt}/8 种（超出上限，属性加成未激活）；本关人口上限降低 40（最低 120）。')
        relics.append(dict(name=gear.title(s,name), description=tr(description),
                           icon=str(gear.icon_path(name))))
    for row in effect_history(s,ctx):
        if row.get('lifetime') not in ('permanent','temporary') or (
            row.get('lifetime')=='temporary' and int(row.get('remaining',0)) <= 0
        ) or row.get('mission_id') not in (None,mid,str(mid)):
            continue
        key = row.get('effect',row.get('id',''))
        if row.get('source')=='relic' or not (row.get('affects_battle') or key in s.EFFECT_BANK_BITS or key in ('tea_arms','tea_bitter','snake_enemy','self_help')):
            continue
        desc=row.get('description') or s.EFFECT_DESCRIPTIONS.get(key,'')
        if isinstance(desc,dict):
            desc=lang(desc.get('enUS',''),desc.get('zhCN',''))
        entry=dict(name=row.get('event',''), description=tr(desc), status=(
            lang('Battles remaining: ','剩余战斗：')+str(row['remaining']) if row.get('lifetime')=='temporary' else ''))
        events.append(entry)
    return icons(factors), icons(relics), icons(events)


def markup(value):
    return html.escape(re.sub(r'\[/?(?:b|i|color(?:=[^\]]+)?)\]', '', value),quote=False).replace('\r','').replace('\n','<n/>')


def chunks(op, text):
    prefix='?SlayHelp '+op+' '
    chunk=''
    for char in text:
        if len((prefix+chunk+char).encode('utf8'))>220:
            yield prefix+chunk
            chunk=''
        chunk+=char
    if chunk:
        yield prefix+chunk


def commands(s,ctx,mid,*,include_native=True):
    from slay_gear_rules import mission_native_commands
    commands=mission_native_commands(s,ctx,mid) if include_native else []
    factors,relics,events=battle_rows(s,ctx,mid)
    commands.extend(['?SlayHelp reset','?SlayHelp hud '+str(len(factors))])
    for row in factors:
        color='83E8B0' if row['blessing'] else 'FF9988'
        title='<c val="'+color+'">'+markup(row['status'])+'</c>　'+markup(row['name'])
        commands.append('?SlayHelp begin')
        commands.extend(chunks('title',title))
        commands.extend(chunks('body',markup(row['description'])))
        commands.append('?SlayHelp tile '+Path(row['icon']).stem)
    if relics or events:
        sections=[]
        for header,rows in ((lang('Event effects','事件效果'),events),(lang('Relic effects','遗物效果'),relics)):
            if rows:
                sections.append('<c val="80D8F1">'+header+'</c><n/>'+'<n/><n/>'.join(
                    '<c val="F5D397">'+markup(row['name'])+'</c>　'+markup(row.get('status',''))+'<n/>'+markup(row['description']) for row in rows))
        commands.append('?SlayHelp begin')
        commands.extend(chunks('title',lang('Active battle effects','本关战斗效果')))
        commands.extend(chunks('summary','<n/><n/>'.join(sections)))
        commands.append('?SlayHelp add')
    if factors:
        counts=sum(r['blessing'] for r in factors)
        commands.append('?SlayHelp notify '+lang('Mission effects','本关效果')+'　'+lang('Curses ','诅咒 ')+str(len(factors)-counts)+'　'+lang('Blessings ','祝福 ')+str(counts))
    return commands
