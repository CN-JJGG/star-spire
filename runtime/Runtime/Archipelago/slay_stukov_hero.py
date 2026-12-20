"""Stukov starting hero, evolution chamber products and battle synchronization."""
from functools import lru_cache
from pathlib import Path
import copy
import json
import shutil
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
RELIC = 'commander_infested_vodka'
TRACK = 'Stukov'
STUKOV_HERO_UNLOCK = 'slay_stukov_hero::unlock'
LEVEL_ITEMS = {n: 'slay_stukov_hero::level_' + str(n) for n in (1, 2, 5)}
HERO_LEVEL_CAP = 150
LAB_REPLACED_ABILITIES = {"AP_SH_DevastatingShot", "AP_SH_AssimilationStrike"}
LAB_CAPACITY_ITEM = "slay_stukov_hero::InfestedDominance"
LAB_CAPACITY_QUALITY = 9
SAMPLE_GRANT_ITEM = "slay_stukov_hero::K5TwoDrones"
LAB_PASSIVES = {
    SAMPLE_GRANT_ITEM: (
        "Sample Grant", "样本补助",
        "Requires level 35. Each victory grants 1 extra raw sample per enemy race. Does not add Protoss research choices.",
        "需要斯托科夫达到 35 级。每次胜利时，每个敌对种族额外提供 1 份原始样本。星灵研究次数不变。",
    ),
    "slay_stukov_hero::K5Mend": (
        "Graft Plating", "嫁接护甲",
        "Grafted marines, siege tanks and karaks gain 1 Armor.",
        "已嫁接的陆战队员、攻城坦克和卡拉兽获得1点护甲。",
    ),
    "slay_stukov_hero::K5WildMutation": (
        "Plague Catalyst", "瘟疫催化",
        "Reduces Spread Plague's cooldown by 5 seconds for all strains.",
        "三种毒株的「传播瘟疫」冷却时间都缩短5秒。",
    ),
    LAB_CAPACITY_ITEM: (
        "Expanded Incubation", "扩充培养槽",
        "Each purchase adds 1 mutation capacity. Starts at 200 credits and increases by 50 per purchase, up to 500.",
        "每次购买使突变容量上限增加 1 点。初始价格 200 军费，每次购买后提高 50 军费，最高 500 军费。可无限购买。",
    ),
}


def permanent_capacity_tech(ctx, name):
    from slay_stukov_lab import enabled

    return name == LAB_CAPACITY_ITEM and enabled(ctx)


def capacity_tech_price(s, ctx):
    purchased = int(s.state(ctx).get("purchases", {}).get(LAB_CAPACITY_ITEM, 0))
    return min(500, 200 + 50 * max(0, purchased))


def lab_passive_text(ctx, name):
    from slay_stukov_lab import enabled
    from slay_expedition import lang

    if name not in LAB_PASSIVES or not enabled(ctx):
        return None
    name_en, name_zh, description_en, description_zh = LAB_PASSIVES[name]
    return lang(name_en, name_zh), lang(description_en, description_zh)


@lru_cache(maxsize=1)
def specs():
    rows=json.loads((ROOT / 'slay_stukov_heart/hero-interface.json').read_text('utf-8'))['items']
    return {key:dict(row,category=TRACK) for key,row in rows.items()}


def allowed_for_config(config):
    return bool(config.get('game_mode') in ('adventure','expedition') and config.get('commander_mode')
                and config.get('commander_id')=='stukov')


def _active(s, ctx, mid=None):
    return allowed_for_config(getattr(ctx,'slay_config',{})) and s._logic_owned_item_counts(ctx).get(STUKOV_HERO_UNLOCK,0)>0


def replaced_in_lab(ctx, row):
    from slay_stukov_lab import enabled
    return row.get("native_ability") in LAB_REPLACED_ABILITIES and enabled(ctx)


def stock_offers(s,ctx,cycle=None,reroll_nonce=None,previous=(),keep=(),exclude=()):
    """The same two-plus-expansion hero quota, independent of other pool RNG."""
    from slay_run_options import selected_shop_races
    from slay_shop_stock import stock_scope,sample
    from slay_adventure_shop import expansion
    import random
    if not s.enabled(ctx) or not s.state_ready(ctx) or not allowed_for_config(getattr(ctx,'slay_config',{})) or 'zerg' not in selected_shop_races(ctx):return []
    with stock_scope(ctx):
        if not _active(s,ctx):return [STUKOV_HERO_UNLOCK] if s.can_buy_shop_item(ctx,STUKOV_HERO_UNLOCK) else []
        rows=specs()
        if ctx.slay_config.get('developer_mode') or ctx.slay_config.get('unlock_all'):
            return [name for name, row in rows.items() if name!=STUKOV_HERO_UNLOCK and not replaced_in_lab(ctx, row)
                    and not permanent_capacity_tech(ctx, name)]
        limit=2+expansion(s,ctx)
        retained=list(dict.fromkeys(name for name in keep if name in rows and name!=STUKOV_HERO_UNLOCK
                                    and not replaced_in_lab(ctx, rows[name]) and not permanent_capacity_tech(ctx, name)))[:limit]
        pool=[name for name in rows if name!=STUKOV_HERO_UNLOCK and name not in retained and name not in exclude and s.can_buy_shop_item(ctx,name)]
        st=s.state(ctx)
        cycle=s.victory_count(ctx) if cycle is None else cycle
        nonce=st.get('shop_reroll_nonce',0) if reroll_nonce is None else reroll_nonce
        rng=random.Random(f"{ctx.slay_config.get('run_seed')}:stukov-hero:{cycle}:{nonce}")
        return retained+sample(rng,pool,limit-len(retained),previous)


def native_command(s, ctx, mid):
    from slay_run_options import disabled_items
    from slay_stukov_lab import enabled as lab_enabled
    disabled = set(disabled_items(s, ctx))
    # The lab settles this talent with victory rewards. Bit 16 is legacy only.
    if lab_enabled(ctx):
        disabled.add(SAMPLE_GRANT_ITEM)
    counts = s._logic_owned_item_counts(ctx)
    # The first bit enables the commander army/HUD runtime. Only the second
    # bit enables deployment of the starting hero.
    enabled = int(allowed_for_config(getattr(ctx,'slay_config',{})))
    owned = enabled and STUKOV_HERO_UNLOCK not in disabled and counts.get(STUKOV_HERO_UNLOCK, 0) > 0
    from slay_commanders import kerrigan_build
    level,points,_=kerrigan_build(s,ctx,'stukov') if owned else (0,[0]*6,0)
    # Protocol bits are stable. Bit 9 was retired with Stukov's duplicate Overlord talent.
    mask = sum(1 << row['bit'] for name, row in specs().items()
               if row['kind'] == 'ability' and name not in disabled
               and counts.get(name, 0) > 0 and not replaced_in_lab(ctx, row))
    return '?SlayStukovHero ' + ' '.join(map(str, (enabled, int(owned), min(HERO_LEVEL_CAP, level) if owned else 0, mask if owned else 0,*points)))


def install(s):
    if getattr(s, '_stukov_hero_installed', False):
        return
    s._stukov_hero_installed = True
    from worlds.sc2.item import ItemData, ZergItemType
    from worlds.sc2.mission_tables import SC2Race
    from slay_expedition import lang
    from slay_adventure_shop import remaining
    import slay_gear_rules as gear_rules
    import slay_balance as balance
    rows = specs()
    from slay_zhcn import register_translations
    register_translations({'Stukov':'斯托科夫'})
    order=list(s.SHOP_CATEGORY_ORDER)
    if TRACK not in order:order.insert(order.index('Kerrigan')+1,TRACK)
    s.SHOP_CATEGORY_ORDER=tuple(order)
    old_owned=s._progression_owned
    s._progression_owned=lambda ctx,name:bool(s.enabled(ctx) and s.state_ready(ctx) and _active(s,ctx)) if name==STUKOV_HERO_UNLOCK else old_owned(ctx,name)
    old_counts=s._logic_owned_item_counts
    def owned_counts(ctx):
        result=old_counts(ctx).copy()
        if not allowed_for_config(getattr(ctx,'slay_config',{})):
            for name in rows:result.pop(name,None)
        return result
    s._logic_owned_item_counts=owned_counts
    import sys
    developer=sys.modules.get('slay_developer_mode')
    if developer is not None and hasattr(developer,'catalog'):
        old_developer_catalog=developer.catalog
        developer.catalog=lambda module,full=True:tuple(dict.fromkeys((*old_developer_catalog(module,full),*rows)))
    table = dict(s._item_table())
    for name, row in rows.items():
        table[name] = ItemData(None, ZergItemType.Mutation_1, -1, SC2Race.ZERG,
                               quantity=row['max_level'], parent=None if row['kind'] == 'unlock' else STUKOV_HERO_UNLOCK)
        s.PROGRESSION_DISPLAY_NAMES[name] = row['name']['enUS']
        s.PROGRESSION_DESCRIPTIONS[name] = row['description']['enUS']
        s._AP_ITEM_DOCS.setdefault(name, {}).update(description=row['description']['enUS'],
                                                 icon=str(ROOT / row['ui_icon']))
        balance.rules()['items'][name] = {'quality': row.get('quality', 3)}
    s._item_table = lru_cache(maxsize=1)(lambda: table)
    old_category = s.shop_category_for_item
    s.shop_category_for_item = lambda name, *a, **k: TRACK if name in rows else old_category(name, *a, **k)
    old_parents = s._unit_specific_parent_names
    s._unit_specific_parent_names = lambda name, *a, **k: ([STUKOV_HERO_UNLOCK] if name in rows and name != STUKOV_HERO_UNLOCK else []) if name in rows else old_parents(name, *a, **k)
    old_desc, old_name, old_icon = s.shop_entry_description, s.shop_entry_display_name, s.shop_entry_icon
    s.shop_entry_description = lambda name: lang(rows[name]['description']['enUS'], rows[name]['description']['zhCN']) if name in rows else old_desc(name)
    s.shop_entry_display_name = lambda name: lang(rows[name]['name']['enUS'], rows[name]['name']['zhCN']) if name in rows else old_name(name)
    s.shop_entry_icon = lambda name: str(ROOT / rows[name]['ui_icon']) if name in rows else old_icon(name)
    old_price = s._price_for_item_before_track_discount
    def price(name, ctx=None):
        if name not in rows:
            return old_price(name, ctx)
        if ctx is not None and permanent_capacity_tech(ctx, name):
            return capacity_tech_price(s, ctx)
        value = rows[name]['price']
        return s._same_shop_50_percent_price(value, s._shop_cycle_purchase_count(ctx, name)) if ctx is not None and rows[name]['kind'] == 'level' else value
    s._price_for_item_before_track_discount = price
    old_can = s.can_buy_shop_item
    def can(ctx, name, *args, **kwargs):
        if name not in rows:
            return old_can(ctx, name, *args, **kwargs)
        if (not s.enabled(ctx) or not s.state_ready(ctx) or not allowed_for_config(getattr(ctx,'slay_config',{}))
                or replaced_in_lab(ctx, rows[name]) or permanent_capacity_tech(ctx, name)):
            return False
        from slay_run_options import disabled_items,selected_shop_races
        if 'zerg' not in selected_shop_races(ctx):return False
        disabled=set(disabled_items(s, ctx))
        if name in disabled:
            return False
        if ctx.slay_config.get('game_mode') == 'expedition' and remaining(s, ctx) <= 0:
            return False
        counts = s._logic_owned_item_counts(ctx)
        if counts.get(name, 0) >= rows[name]['max_level']:
            return False
        if rows[name]['kind'] != 'unlock' and counts.get(STUKOV_HERO_UNLOCK, 0) <= 0:
            return False
        from slay_commanders import kerrigan_build
        level=kerrigan_build(s,ctx,'stukov')[0]
        if rows[name]['kind']=='level' and level>=HERO_LEVEL_CAP:return False
        return level >= rows[name].get('required_level', 0)
    s.can_buy_shop_item = can
    old_eligible = s._eligible_to_buy
    s._eligible_to_buy = lambda ctx, name: can(ctx, name) if name in rows else old_eligible(ctx, name)
    old_candidates = s.shop_candidates
    def candidates(ctx, *args, **kwargs):
        result = [name for name in old_candidates(ctx,*args,**kwargs) if name not in rows or can(ctx,name)]
        result.extend(name for name in rows if name not in result and can(ctx, name))
        return result
    s.shop_candidates = candidates
    old_stock=s.shop_stock
    def stock(ctx,*args,**kwargs):
        return [name for name in old_stock(ctx,*args,**kwargs) if name not in rows]
    s.shop_stock=stock
    old_sections=s.shop_sections
    def sections(ctx,*args,**kwargs):
        unlocked=_active(s,ctx)
        allowed=allowed_for_config(getattr(ctx,'slay_config',{}))
        return [(category,kept) for category,names in old_sections(ctx,*args,**kwargs)
                if (kept:=[name for name in names if name not in rows or allowed and
                           not replaced_in_lab(ctx, rows[name]) and not permanent_capacity_tech(ctx, name) and
                           (name!=STUKOV_HERO_UNLOCK if unlocked else name==STUKOV_HERO_UNLOCK)])]
    s.shop_sections=sections
    old_purchase=s.purchase
    def purchase(ctx,name,*args,**kwargs):
        if name in rows and not can(ctx,name):return False,lang('Unavailable to this commander or not unlocked.','该商品不属于当前指挥官，或尚未解锁。')
        result=old_purchase(ctx,name,*args,**kwargs)
        if result[0] and name==STUKOV_HERO_UNLOCK:
            from slay_performance import invalidate
            invalidate(ctx)
            stock(ctx)
        return result
    s.purchase=purchase
    old_structural=s.shop_purchase_changes_stock
    s.shop_purchase_changes_stock=lambda name:name==STUKOV_HERO_UNLOCK or old_structural(name)
    import slay_features as features,slay_expedition as expedition
    old_award,old_grant=features.award,expedition.grant
    features.award=lambda module,ctx,names:old_award(module,ctx,[name for name in names if name not in rows or allowed_for_config(getattr(ctx,'slay_config',{})) and not replaced_in_lab(ctx, rows[name])])
    expedition.grant=lambda module,ctx,names:old_grant(module,ctx,[name for name in names if name not in rows or allowed_for_config(getattr(ctx,'slay_config',{})) and not replaced_in_lab(ctx, rows[name])])
    old_inventory=s.inventory_rows
    def inventory(ctx):
        result=old_inventory(ctx)
        if not allowed_for_config(getattr(ctx,'slay_config',{})):
            return [entry for entry in result if entry.get('canonical_name') not in rows]
        for entry in result:
            name=entry.get('canonical_name')
            if name in rows:
                row=rows[name]
                passive = lab_passive_text(ctx, name)
                display_name, description = passive or (s.shop_entry_display_name(name), s.shop_entry_description(name))
                entry.update(name=display_name,description=description,
                    icon=s.shop_entry_icon(name),race='Zerg',section=TRACK,
                    category='Unit Unlocks' if row['kind']=='unlock' else 'Upgrades & Abilities',
                    type='Upgrade' if passive else 'Hero' if row['kind']=='unlock' else 'Hero Level' if row['kind']=='level' else 'Hero Ability')
        return result
    s.inventory_rows=inventory
    old_commands = gear_rules.mission_native_commands
    gear_rules.mission_native_commands = lambda module, ctx, mid: old_commands(module, ctx, mid) + [native_command(module, ctx, mid)]


async def sync(bot):
    """Use the existing guarded live-purchase synchronization and retry rules."""
    if not (bot.setup_done and bot.slay_engine_ready and bot.slay_extensions_ready):
        return
    revision = getattr(bot.ctx, 'slay_item_revision', 0)
    if revision == getattr(bot, 'slay_stukov_hero_revision', None):
        return
    from worlds.sc2 import slay_the_starcraft as s
    from slay_performance import read_scope
    if not s.enabled(bot.ctx) or not s.state_ready(bot.ctx):
        return
    import time
    now = time.monotonic()
    if now < getattr(bot, 'slay_stukov_hero_retry_after', 0):
        return
    try:
        from slay_checkpoint_attempt import battle_view
        with battle_view(s, bot), read_scope(bot.ctx):
            command = native_command(s, bot.ctx, bot.mission_id)
        if command != getattr(bot, 'slay_stukov_hero_command', None):
            await bot.chat_send(command)
        bot.slay_stukov_hero_command = command
        bot.slay_stukov_hero_revision = revision
        bot.slay_stukov_hero_retry_after = 0
    except Exception:
        bot.slay_stukov_hero_retry_after = now + 2
        __import__('logging').getLogger('Starcraft2').exception('Stukov hero synchronization failed; retained for retry')


def _presentation_only(node):
    """A native UI override is not the owner of gameplay definitions."""
    allowed = {'CUnit': {'GlossaryCategory', 'HotkeyCategory', 'GlossaryAlias', 'HotkeyAlias'},
               'CButton': {'Hotkey', 'HotkeyAlias', 'AlertIcon'}}
    fields = [child for child in node if isinstance(child.tag, str)]
    return (node.tag in allowed and set(node.attrib) == {'id'} and bool(fields)
            and all(child.tag in allowed[node.tag] for child in fields))


def _normalize_battlecruiser_cards(documents, feature):
    policy = ET.parse(feature / 'rally-and-battlecruiser.xml').getroot()
    patch = policy.find("CUnit[@id='AP_SH_InfestedBattlecruiser']")
    if patch is None:
        raise RuntimeError('Infested battlecruiser command-card policy is missing')
    count = 0
    for document in documents.values():
        for unit in document.getroot():
            if unit.tag != 'CUnit' or unit.get('id') != patch.get('id') or not unit.findall('CardLayouts'):
                continue
            for card in list(unit.findall('CardLayouts')):
                unit.remove(card)
            for card in patch.findall('CardLayouts'):
                unit.append(copy.deepcopy(card))
            count += 1
    return count


def install_native(player_mod, trigger_mod):
    """Install after native import and player summons; preserve the public hero ID."""
    feature = ROOT / 'slay_stukov_heart/runtime'
    for source in feature.rglob('*'):
        if source.is_file() and source.parts[len(feature.parts)].endswith(('.SC2Data','.SC2Assets')):
            target = Path(trigger_mod) / source.relative_to(feature)
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.name in ('GameStrings.txt', 'ObjectStrings.txt') and target.is_file():
                additions = dict(line.split('=', 1) for line in source.read_text('utf-8-sig').splitlines() if '=' in line)
                output = []
                for line in target.read_text('utf-8-sig').splitlines():
                    key = line.split('=', 1)[0]
                    output.append(key + '=' + additions.pop(key) if key in additions else line)
                output.extend(key + '=' + value for key, value in additions.items())
                target.write_text('\n'.join(output) + '\n', 'utf-8')
            else:
                shutil.copy2(source, target)
    _install_emitter_layout(player_mod, trigger_mod)
    includes=Path(trigger_mod)/'Base.SC2Data/GameData.xml'
    include_doc=ET.parse(includes) if includes.is_file() else ET.ElementTree(ET.Element('Includes'))
    for source in sorted((feature/'Base.SC2Data/GameData').glob('*.xml')):
        member='GameData/'+source.name
        if not any(n.get('path','').replace('\\','/')==member for n in include_doc.getroot().findall('Catalog')):
            ET.SubElement(include_doc.getroot(),'Catalog',path=member)
    ET.indent(include_doc,space='    ')
    includes.parent.mkdir(parents=True,exist_ok=True)
    include_doc.write(includes,encoding='utf-8',xml_declaration=True)
    # Player summons are registered by the canonical installer under the
    # trigger dependency, not necessarily the Player standard UnitData file.
    # Resolve the effective last owner in the same two-component load order.
    paths=[]
    for mod in map(Path,(player_mod,trigger_mod)):
        paths.extend(sorted((mod/'Base.SC2Data/GameData').glob('*.xml')))
        registered=mod/'Base.SC2Data/GameData.xml'
        if registered.is_file():
            paths.extend(mod/'Base.SC2Data'/n.get('path').replace('\\','/') for n in ET.parse(registered).getroot() if n.tag=='Catalog' and n.get('path'))
    final_ui_catalogs={'SlayHotkeyFixes.xml','SlayCatalogUIUnitData.xml','SlayCatalogUIButtonData.xml'}
    documents={path:ET.parse(path,parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True,insert_pis=True)))
               for path in dict.fromkeys(paths) if path.name not in final_ui_catalogs}
    original_documents={path:ET.tostring(document.getroot()) for path,document in documents.items()}
    candidates=[(path,doc,n) for path,doc in documents.items() for n in doc.getroot() if n.tag=='CUnit' and n.get('id')=='AP_InfestedStukov' and not _presentation_only(n)]
    if not candidates:
        raise RuntimeError('AP_InfestedStukov compatibility unit is missing')
    unit_path,doc,old=candidates[-1]
    root=doc.getroot()
    for document in documents.values():_emitter_buttons(document.getroot())
    _normalize_battlecruiser_cards(documents, feature)
    # Use a complete unit record so stale, overlapping command cards do not merge.
    native = ET.parse(ROOT / 'slay_stukov_heart/native/Base.SC2Data/GameData/AP_SH_UnitData.xml').getroot()
    hero = copy.deepcopy(next(n for n in native if n.get('id') == 'AP_SH_InfestedStukov'))
    hero.set('id', 'AP_InfestedStukov')
    for key, value in {'Race': 'Zerg', 'LifeMax': '500', 'LifeStart': '500', 'EnergyMax': '200',
                       'EnergyStart': '200', 'EnergyRegenRate': '1.5', 'LifeRegenRate': '1',
                       'ReviveType': 'AP_InfestedStukov'}.items():
        node = hero.find(key)
        if node is None:
            node = ET.SubElement(hero, key)
        node.set('value', value)
    # The donor's command slots were mutually exclusive. Slay permits purchasing
    # multiple abilities, so every active command gets its own accessible slot.
    for node in list(hero.findall('CardLayouts')):
        hero.remove(node)
    cards = ET.parse(feature / 'hero-command-card.xml').getroot()
    for node in cards:
        hero.append(copy.deepcopy(node))
    _normalize_hero_abilities(hero)
    _normalize_hero_prototypes(documents, cards)
    root.remove(old)
    root.append(hero)
    # Keep the established standard actor, adding native spell/aura events.
    candidates=[(path,document,n) for path,document in documents.items() for n in document.getroot() if isinstance(n.tag,str) and n.tag.startswith('CActor') and n.get('unitName')=='AP_InfestedStukov']
    if not candidates:raise RuntimeError('AP_InfestedStukov compatibility actor is missing')
    actor_path,actor_doc,actor=candidates[-1]
    actors = ET.parse(ROOT / 'slay_stukov_heart/native/Base.SC2Data/GameData/AP_SH_ActorData.xml').getroot()
    source_actor = next(n for n in actors if n.get('id') == 'AP_SH_InfestedStukov')
    native_map=json.loads((ROOT/'slay_stukov_heart/catalog-id-map.json').read_text('utf-8'))['catalogs']
    # The existing persistent actor keeps its identity and event lifecycle,
    # while using the final private model wrapper for the same official M3.
    model=actor.find('Model')
    if model is None:model=ET.SubElement(actor,'Model')
    model.set('value','AP_SH_InfestedStukov')
    for field in ('BuildModel','PlacementModel'):
        node=actor.find(field)
        if node is None:node=ET.SubElement(actor,field)
        node.set('value','AP_SH_InfestedStukov')
    for field in ('PortraitModel','UnitIcon','HeroIcon','LifeArmorIcon','ShieldArmorIcon','GroupIcon','Wireframe'):
        replacement=source_actor.find(field)
        if replacement is None:continue
        for node in list(actor.findall(field)):actor.remove(node)
        actor.append(copy.deepcopy(replacement))
    for field in ('SoundArray','DeathArray'):
        for replacement in source_actor.findall(field):
            for node in list(actor.findall(field)):
                if node.get('index','0')==replacement.get('index','0'):actor.remove(node)
            incoming=copy.deepcopy(replacement)
            if field=='SoundArray' and '##unitName##' in incoming.get('value',''):
                original=incoming.get('value').replace('##unitName##','InfestedStukov')
                # The public hero has another unitName. Keep a private sound
                # when the optional template resolves; clear an absent generic
                # event instead of generating an AP_... dangling sound ID.
                incoming.set('value',native_map['Sound'].get(original,''))
            actor.append(incoming)
    death=next((n for n in actor.findall('DeathArray') if n.get('index')=='Normal'),None)
    if death is not None:
        death.attrib.pop('ModelLink',None)
        node=death.find('ModelLink')
        if node is None:node=ET.SubElement(death,'ModelLink')
        node.set('value','AP_SH_InfestedStukov')
    # Preserve the established lifecycle events while swapping their hero
    # glow/revive definitions to the same complete private resource closure.
    for field in ('PortraitActor','PortraitModel'):
        node=actor.find(field)
        if node is None:node=ET.SubElement(actor,field)
        node.set('value','AP_SH_InfestedStukovPortrait')
    ambience=native_map['Sound'].get('InfestedStukov_Ambience')
    if not ambience:
        # Audited legacy PS-only dangling ID: no official Sound definition or
        # matching CASC media exists. The donor has no such ambient event.
        for event in list(actor.findall('On')):
            if event.get('Send')=='Create SoundEmitter InfestedStukov_Ambience':actor.remove(event)
    for node in actor.iter():
        for key,value in list(node.attrib.items()):
            for original in ('StukovHeroGlow','ZergHeroRevive','InfestedStukovRegenAuraSplat'):
                replacement=native_map['Actor'].get(original)
                if replacement:value=value.replace('AP_PS_'+original,replacement)
            if ambience:value=value.replace('SoundEmitter InfestedStukov_Ambience','SoundEmitter '+ambience)
            node.set(key,value)
    existing = {(n.get('Terms'), n.get('Send')) for n in actor.findall('On')}
    next_event=max((int(n.get('index',str(i))) for i,n in enumerate(actor.findall('On'))),default=-1)+1
    for node in source_actor.findall('On'):
        if node.get('Terms', '').startswith(('Abil.', 'Effect.', 'Behavior.')) and (node.get('Terms'), node.get('Send')) not in existing:
            event=copy.deepcopy(node);event.set('index',str(next_event));next_event+=1
            actor.append(event)
    # Group fields stably so replacing existing resource pointers does not
    # move them across newly appended events on a second installation.
    actor[:]=sorted(actor,key=lambda node:str(node.tag))
    for path,document in documents.items():
        if ET.tostring(document.getroot())==original_documents[path]:continue
        ET.indent(document,space='    ')
        path.write_bytes(ET.tostring(document.getroot(), encoding='utf-8', xml_declaration=True))


def _normalize_hero_abilities(hero):
    removed = {'AP_PS_StukovCrystalChannel', 'AP_PS_StukovBossBlast',
               'AP_SH_StukovCrystalChannel', 'AP_SH_StukovBossBlast', 'AP_SH_PlaceInfestedBeacon'}
    seen = set()
    abilities = []
    for node in list(hero.findall('AbilArray')):
        link = node.get('Link') or (node.find('Link').get('value') if node.find('Link') is not None else '')
        hero.remove(node)
        if not link or link in removed or link in seen:
            continue
        seen.add(link)
        node.set('Link', link)
        for child in list(node):
            if child.tag == 'Link': node.remove(child)
        node.set('index', str(len(abilities)))
        abilities.append(node)
    hero.extend(abilities)


def _normalize_hero_prototypes(documents, cards):
    for document in documents.values():
        for unit in document.getroot():
            if unit.tag != 'CUnit' or unit.get('id') != 'AP_SH_InfestedStukov' or _presentation_only(unit):
                continue
            _normalize_hero_abilities(unit)
            for card in list(unit.findall('CardLayouts')):
                unit.remove(card)
            unit.extend(copy.deepcopy(list(cards)))


def _install_emitter_layout(player_mod, trigger_mod):
    path = Path(trigger_mod) / 'Base.SC2Data/UI/Layout/DescIndex.SC2Layout'
    desc = ET.Element('Desc')
    member = 'UI/Layout/APRogueSHRallyHud.SC2Layout'
    emitter_seen = False
    for candidate in (Path(player_mod) / 'Base.SC2Data/UI/Layout/DescIndex.SC2Layout', path):
        if candidate.is_file():
            for node in ET.parse(candidate).getroot():
                if node.tag=='Include' and node.get('path','').replace('\\','/').casefold()==member.casefold():
                    if emitter_seen:continue
                    node=copy.deepcopy(node);node.set('path',member);emitter_seen=True
                if not any(n.tag == node.tag and n.attrib == node.attrib for n in desc):
                    desc.append(copy.deepcopy(node))
    if not any(n.get('path', '').replace('\\', '/').casefold() == member.casefold() for n in desc):
        ET.SubElement(desc, 'Include', path=member)
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(desc, space='    ')
    ET.ElementTree(desc).write(path, encoding='utf-8', xml_declaration=True)


def _emitter_buttons(root):
    """The global HUD caster owns the emitter; ordinary selections keep their cards."""
    aliases = {'AP_SH_PlaceInfestedBeacon', 'AP_SIStukovPlaceHordeRally'}
    def field(n, key, default=''):
        child = n.find(key)
        return n.get(key, child.get('value', default) if child is not None else default)
    for unit in root:
        if unit.tag != 'CUnit' or _presentation_only(unit) or unit.get('id') in {'AP_InfestedStukov', 'AP_SH_InfestedStukov', 'APRogueSHRallyCaster'}:
            continue
        # Remove only the emitter ability; other order abilities retain their
        # authored relative order and their own smart/right-click handling.
        for ability in list(unit.findall('AbilArray')):
            if field(ability, 'Link') in aliases:
                unit.remove(ability)
        for card in unit.findall('CardLayouts'):
            for button in list(card.findall('LayoutButtons')):
                if field(button, 'AbilCmd').split(',')[0] in aliases:
                    # Every registered provider is processed. Removing the row
                    # avoids guessing an inherited command-card array index.
                    card.remove(button)
