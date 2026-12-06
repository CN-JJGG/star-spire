"""Persist native AP item extensions and merge the production catalog on install."""
from pathlib import Path
import xml.etree.ElementTree as E
import copy
CARDS={'Primal Zergling':('PRIMAL_ZERGLING',28,27), 'Primal Hydralisk':('PRIMAL_HYDRALISK',29,28)}
def patch_archipelago(root):
    root=Path(root)/'worlds/sc2/item'
    names=root/'item_names.py';original=text=names.read_text(encoding='utf-8-sig')
    for name,(key,code,bit) in CARDS.items():
        if key+' = ' not in text:text+='\n'+key+' = '+repr(name)+'\n'
    if text!=original:names.write_text(text,encoding='utf-8')
    table=root/'item_tables.py';original=text=table.read_text(encoding='utf-8-sig')
    for name,(key,code,bit) in CARDS.items():
        if 'item_names.'+key+':' not in text:
            entry='    item_names.'+key+': ItemData('+str(code)+' + SC2HOTS_ITEM_ID_OFFSET, ZergItemType.Unit, '+str(bit)+', SC2Race.ZERG, classification=ItemClassification.progression),\n'
            text=text.replace('item_table = {','item_table = {\n'+entry,1)
    if text!=original:table.write_text(text,encoding='utf-8')
    desc=root/'item_descriptions.py';original=text=desc.read_text(encoding='utf-8-sig')
    descriptions = {'Primal Zergling': 'Fast, durable melee attacker. Can attack ground units. Created by merging two Zerglings.', 'Primal Hydralisk': 'Durable, high-damage ranged attacker. Can attack ground and air units. Created by merging two Hydralisks.'}
    descriptions = {'Primal Zergling': 'Fast, durable melee attacker. Can attack ground units. Created by merging two Zerglings.', 'Primal Hydralisk': 'Durable, high-damage ranged attacker. Can attack ground and air units. Created by merging two Hydralisks.'}
    for name,(key,code,bit) in CARDS.items():
        description=descriptions[name]
        entry='    item_names.'+key+': '+repr(description)+','
        lines=text.splitlines(keepends=True)
        existing=[i for i,line in enumerate(lines) if line.lstrip().startswith('item_names.'+key+':')]
        if existing:
            assert len(existing)==1, key
            i=existing[0]; lines[i]=entry+'\n'; text=''.join(lines)
        else:
            text=text.replace('item_descriptions = {','item_descriptions = {\n'+entry,1)
    if text!=original:desc.write_text(text,encoding='utf-8')
def merge_catalog(text,feature):
    root=E.fromstring(text)
    for item in E.fromstring(feature):
        target=next((n for n in root if n.tag==item.tag and n.get('id')==item.get('id')),None)
        if target is None:root.append(copy.deepcopy(item));continue
        if item.tag!='CUnit':
            position=list(root).index(target);root.remove(target);root.insert(position,copy.deepcopy(item));continue
        for field in item:
            old=next((n for n in target if n.tag==field.tag and n.get('index')==field.get('index')),None)
            if field.tag=='CardLayouts':
                if old is not None:target.remove(old)
                target.append(copy.deepcopy(field))
            elif field.tag=='AbilArray':
                ability=next((n for n in target.findall('AbilArray') if n.get('Link')==field.get('Link')),None)
                if ability is None:target.append(copy.deepcopy(field))
                else:ability.attrib.update(field.attrib)
            elif field.tag=='BehaviorArray':
                if not any(n.get('Link')==field.get('Link') for n in target.findall('BehaviorArray')):target.append(copy.deepcopy(field))
            else:
                if old is not None:target.remove(old)
                target.append(copy.deepcopy(field))
    E.indent(root,space='    ')
    return E.tostring(root,encoding='unicode')

