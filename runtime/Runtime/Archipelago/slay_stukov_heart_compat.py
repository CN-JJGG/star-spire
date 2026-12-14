"""Reviewed original-technology sharing and native single-owner global stats."""
from pathlib import Path
from functools import lru_cache
from copy import deepcopy
import json
import shutil
import xml.etree.ElementTree as E

ROOT=Path(__file__).resolve().parent
FEATURE=ROOT/'slay_stukov_heart/compat'

@lru_cache(maxsize=1)
def catalog():return json.loads((FEATURE/'compatibility.json').read_text('utf-8'))

def install(s):
    if getattr(s,'_stukov_compat_installed',False):return
    s._stukov_compat_installed=True
    from slay_expedition import lang
    # Only tech with a native mapping. Do not inherit the donor's recruitment,
    # transformation or production gates. Permanent cloak is innate on the ghost.
    from slay_stukov_culture import NEW_INFECTED_HOSTS, CULTURES
    associations = dict(catalog()['associations'])
    for host, techs in {
        'ghost': ('Ocular Implants', 'Lockdown', 'Resource Efficiency', 'Bargain Bin Prices'),
        'hellbat': ('Infernal Plating', 'Jump Jets', 'Optimized Logistics', 'Progressive Stimpack',
                    'Smart Servos', 'Thermite Filaments', 'Twin-Linked Flamethrower'),
        'cyclone': ('Mag-Field Accelerators', 'Mag-Field Launchers', 'Rapid Fire Launchers',
                    'Resource Efficiency', 'Targeting Optics'),
        'viking': ('Aesir Turbines', 'Anti-Mechanical Munition', 'Phobos-Class Weapons System',
                   'Ripwave Missiles', 'Shredder Rounds', 'Smart Servos', 'W.I.L.D. Missiles'),
    }.items():
        unit = NEW_INFECTED_HOSTS[host]
        for tech in techs:
            key = f'{tech} ({CULTURES[unit]})'
            associations[key] = tuple(dict.fromkeys((*associations.get(key, ()), unit)))
    old_parents=s._unit_specific_parent_names
    def parents(name,*args,**kwargs):
        return tuple(dict.fromkeys([*old_parents(name,*args,**kwargs),*associations.get(name,())]))
    s._unit_specific_parent_names=parents
    old_description=s.shop_entry_description
    def description(name):
        text=old_description(name)
        if name not in associations or not associations[name]:return text
        names=[s.shop_entry_display_name(unit) for unit in associations[name]]
        for suffix in (' (Unit)',' (Units)','（单位）','（单位商品）'):
            names=[name.removesuffix(suffix) for name in names]
        return text+lang('\nAlso applies to: ','\n兼享单位：')+'、'.join(names)
    s.shop_entry_description=description
    from slay_stukov_heart_products import commander_selected
    policy=catalog()['shop_policy']
    def useful(ctx,name):
        if not commander_selected(getattr(ctx,'slay_config',{})):return True
        if name in policy['covered_innate']:return False
        cap=policy['commander_max_level'].get(name)
        return cap is None or int(s._logic_owned_item_counts(ctx).get(name,0))<cap
    old_can=s.can_buy_shop_item
    s.can_buy_shop_item=lambda ctx,name,*a,**k:useful(ctx,name) and old_can(ctx,name,*a,**k)
    old_eligible=s._eligible_to_buy
    s._eligible_to_buy=lambda ctx,name,*a,**k:useful(ctx,name) and old_eligible(ctx,name,*a,**k)
    old_candidates=s.shop_candidates
    s.shop_candidates=lambda ctx,*a,**k:[name for name in old_candidates(ctx,*a,**k) if useful(ctx,name)]

def _field(n,name,default=None):
    child=n.find(name)
    return n.get(name,child.get('value',default) if child is not None else default)

def _family(tag):
    for prefix,family in (('CUpgrade','Upgrade'),('CUnit','Unit'),('CWeapon','Weapon'),('CEffect','Effect'),('CAbil','Abil'),('CBehavior','Behavior'),('CRequirement','Requirement'),('CValidator','Validator'),('CActor','Actor'),('CButton','Button')):
        if tag.startswith(prefix):return family
    return tag

def _merge_locale(source,target):
    values=dict(line.split('=',1) for line in source.read_text('utf-8-sig').splitlines() if '=' in line)
    lines=target.read_text('utf-8-sig').splitlines() if target.is_file() else []
    output=[]
    for line in lines:
        key=line.split('=',1)[0]
        output.append(key+'='+values.pop(key) if key in values else line)
    output.extend(k+'='+v for k,v in values.items())
    target.parent.mkdir(parents=True,exist_ok=True);target.write_text('\n'.join(output)+'\n','utf-8')

def _buttons(unit,buttons):
    if not buttons:return
    cards=unit.findall('CardLayouts')
    card=next((c for c in cards if c.get('index','0')=='0'),None)
    if card is None:card=E.SubElement(unit,'CardLayouts',index='0')
    for button in buttons:
        if any(_field(b,'AbilCmd')==button['AbilCmd'] for c in unit.findall('CardLayouts') for b in c.findall('LayoutButtons')):continue
        occupied={(int(_field(b,'Row','0')),int(_field(b,'Column','0'))) for b in card.findall('LayoutButtons')}
        free=next(((r,c) for r,c in ((2,4),(2,3),(1,4),(1,3),(2,2),(1,2),(2,1),(1,1),(2,0),(1,0)) if (r,c) not in occupied),None)
        if free is None:
            passive=next((b for b in card.findall('LayoutButtons') if _field(b,'Type')=='Passive'),None)
            if passive is None:raise RuntimeError('No native command space on '+unit.get('id'))
            free=(int(_field(passive,'Row','0')),int(_field(passive,'Column','0')))
            card.remove(passive)
            page_id=str(max(int(c.get('index','0')) for c in unit.findall('CardLayouts'))+1)
            page=E.SubElement(unit,'CardLayouts',index=page_id)
            moved=deepcopy(passive)
            for k in ('Row','Column'):
                moved.attrib.pop(k,None)
                for child in list(moved.findall(k)):moved.remove(child)
            moved.set('Row','1');moved.set('Column','0');page.append(moved)
            E.SubElement(page,'LayoutButtons',Face='AP_SH_CompatMoreAbilities',Type='CancelSubmenu',Row='0',Column='4')
            E.SubElement(card,'LayoutButtons',Face='AP_SH_CompatMoreAbilities',Type='Submenu',SubmenuCardId=page_id,Row=str(free[0]),Column=str(free[1]))
            card=page;free=(1,1)
        E.SubElement(card,'LayoutButtons',**button,Row=str(free[0]),Column=str(free[1]))

def _presentation_only(node):
    """A native UI override is not the owner of gameplay definitions."""
    allowed = {'CUnit': {'GlossaryCategory', 'HotkeyCategory', 'GlossaryAlias', 'HotkeyAlias'},
               'CButton': {'Hotkey', 'HotkeyAlias', 'AlertIcon'}}
    fields = [child for child in node if isinstance(child.tag, str)]
    return (node.tag in allowed and set(node.attrib) == {'id'} and bool(fields)
            and all(child.tag in allowed[node.tag] for child in fields))


def install_native(player_mod,trigger_mod):
    """Run last, against installer staging, after donor/products/hero sources."""
    player_mod=Path(player_mod);trigger_mod=Path(trigger_mod)
    data=player_mod/'Base.SC2Data/GameData'
    target=data/'SlayStukovCompat.xml'
    # The canonical installer registers the large native layer in the trigger
    # dependency's GameData/StukovHeart folder. Keep each record in its actual
    # owner instead of assuming the private catalogs were copied into Player.
    paths=[]
    for mod in (player_mod,trigger_mod):
        paths.extend(sorted((mod/'Base.SC2Data/GameData').glob('*.xml')))
        includes=mod/'Base.SC2Data/GameData.xml'
        if includes.is_file():
            paths.extend(mod/'Base.SC2Data'/n.get('path').replace('\\','/') for n in E.parse(includes).getroot() if n.tag=='Catalog' and n.get('path'))
    final_ui_catalogs={'SlayHotkeyFixes.xml','SlayCatalogUIUnitData.xml','SlayCatalogUIButtonData.xml'}
    docs={p:E.parse(p,parser=E.XMLParser(target=E.TreeBuilder(insert_comments=True,insert_pis=True)))
          for p in dict.fromkeys(paths) if p!=target and p.name not in final_ui_catalogs}
    original_documents={path:E.tostring(doc.getroot()) for path,doc in docs.items()}
    index={}
    for path,doc in docs.items():
        for n in doc.getroot():
            if n.get('id') and not _presentation_only(n):index[(_family(n.tag),n.get('id'))]=(n,path)
    combined=E.Element('Catalog')
    for source in [FEATURE/'Base.SC2Data/GameData/SlayStukovCompat.xml',*sorted((FEATURE/'Base.SC2Data/CompatDefinitions').glob('*.xml'))]:
        for n in E.parse(source).getroot():
            key=(_family(n.tag),n.get('id'))
            if key[0]=='Upgrade' and key in index:
                current,path=index[key]
                existing={(x.get('Reference'),x.get('Operation','Add'),x.get('Value')) for x in current.findall('EffectArray')}
                for effect in n.findall('EffectArray'):
                    token=(effect.get('Reference'),effect.get('Operation','Add'),effect.get('Value'))
                    if token not in existing:current.append(deepcopy(effect));existing.add(token)
            elif key not in index:
                new=deepcopy(n);combined.append(new);index[key]=(new,target)
    adapters=json.loads((FEATURE/'adapters.json').read_text('utf-8'))
    mercenary=json.loads((FEATURE/'mercenary-compatibility.json').read_text('utf-8'))
    for row in mercenary['placeholder_slots']:
        ability,path=index[('Abil',row['ability'])]
        info=next(n for n in ability.findall('InfoArray') if n.get('index')==row['slot'])
        produced=[_field(n,'value','') for n in info.findall('Unit') if _field(n,'value','')]
        if produced!=row['base_units']:raise RuntimeError('Source mercenary squad changed before Cell Division: '+row['ability']+':'+row['slot'])
        entries={int(n.get('index',str(i))):n for i,n in enumerate(info.findall('Unit'))}
        if row['index'] not in entries:E.SubElement(info,'Unit',index=str(row['index']),value='')
    for ident,patch in adapters['unit_changes'].items():
        unit,path=index[('Unit',ident)]
        for tag,values in (('AbilArray',patch['abilities']),('BehaviorArray',patch['behaviors']),('WeaponArray',patch.get('weapons',[]))):
            for link in values:
                if not any(_field(n,'Link')==link for n in unit.findall(tag)):E.SubElement(unit,tag,Link=link)
        for n in list(unit.findall('BehaviorArray')):
            if _field(n,'Link') in patch['remove_behaviors']:unit.remove(n)
        for old,new in patch.get('ability_replacements',{}).items():
            for node in unit.findall('AbilArray'):
                if _field(node,'Link')==old:
                    node.set('Link',new)
                    for child in list(node.findall('Link')):node.remove(child)
            for node in unit.findall('CardLayouts/LayoutButtons'):
                command=_field(node,'AbilCmd','')
                if command.startswith(old+','):
                    new_command=new+command[len(old):]
                    face=next((b['Face'] for b in patch['buttons'] if b.get('AbilCmd')==new_command),new)
                    node.set('AbilCmd',new_command);node.set('Face',face)
                    for key in ('AbilCmd','Face'):
                        for child in list(node.findall(key)):node.remove(child)
        _buttons(unit,patch['buttons'])
    for ident,effects in adapters['effect_changes'].items():
        effect,path=index[('Effect',ident)]
        existing={c.get('value') for c in effect.findall('EffectArray')}
        for value in effects:
            if value not in existing:E.SubElement(effect,'EffectArray',value=value);existing.add(value)
    for ident,events in adapters['actor_events'].items():
        actor,path=index[('Actor',ident)]
        tokens={(n.get('Terms'),n.get('Send')) for n in actor.findall('On')}
        for event in events:
            if (event.get('Terms'),event.get('Send')) not in tokens:E.SubElement(actor,'On',**event)
    for ident,settings in adapters.get('actor_burrow_parent',{}).items():
        actor,path=index[('Actor',ident)]
        actor.set('parent',settings['parent'])
        if not any(n.get('value')==settings['macro'] for n in actor.findall('Macros')):E.SubElement(actor,'Macros',value=settings['macro'])
    for ident,settings in adapters.get('actor_standard_status',{}).items():
        actor,path=index[('Actor',ident)]
        for node in list(actor.findall('CustomUnitStatusFrame')):actor.remove(node)
        flag=next((n for n in actor.findall('UnitFlags') if n.get('index')=='SuppressDefaultStatusBar'),None)
        if flag is None:flag=E.SubElement(actor,'UnitFlags',index='SuppressDefaultStatusBar')
        flag.set('value','0')
    replacements={r['old']:r['new'] for r in adapters['requirement_replacements']}
    for (family,ident),(node,path) in index.items():
        if family!='Requirement' or path==target:continue
        for n in node.iter():
            for key,value in list(n.attrib.items()):
                if key!='id' and value in replacements:n.set(key,replacements[value])
    for path,doc in docs.items():
        if E.tostring(doc.getroot())==original_documents[path]:continue
        E.indent(doc,space='    ');doc.write(path,encoding='utf-8',xml_declaration=True)
    E.indent(combined,space='    ');E.ElementTree(combined).write(target,encoding='utf-8',xml_declaration=True)
    includes=player_mod/'Base.SC2Data/GameData.xml'
    doc=E.parse(includes) if includes.is_file() else E.ElementTree(E.Element('Includes'))
    if not any(n.get('path')=='GameData/SlayStukovCompat.xml' for n in doc.getroot().findall('Catalog')):
        E.SubElement(doc.getroot(),'Catalog',path='GameData/SlayStukovCompat.xml')
    E.indent(doc,space='    ');doc.write(includes,encoding='utf-8',xml_declaration=True)
    scripts=trigger_mod/'Base.SC2Data/Scripts';scripts.mkdir(parents=True,exist_ok=True)
    for source in (FEATURE/'Base.SC2Data/Scripts').glob('*.galaxy'):shutil.copy2(source,scripts/source.name)
    for hook in adapters['runtime_alias_hooks']:
        path=trigger_mod/'Base.SC2Data'/hook['file'];text=path.read_text('utf-8-sig')
        line=hook.get('append') or hook['at_function_start']
        start=text.index(hook['function']+'(')
        end=text.index('\n}',start)
        if line in text[start:end]:continue
        if hook.get('after'):
            point=text.index(hook['after'],start)+len(hook['after'])
        else:
            point=text.index('{',start)+1
        text=text[:point]+'\n    '+line+text[point:];path.write_text(text,'utf-8')
    for locale in ('enUS','zhCN'):
        source=FEATURE/(locale+'.SC2Data/LocalizedData/GameStrings.txt')
        if source.is_file():_merge_locale(source,player_mod/(locale+'.SC2Data/LocalizedData/GameStrings.txt'))
