"""Independent strains, one-way mechanical evolution, and reachable cards."""
from pathlib import Path
from collections import defaultdict
import copy,json,os,sys
from lxml import etree as E
sys.path.insert(0,str(Path(__file__).resolve().parent))
from import_native import atom,dump,NATIVE,EVIDENCE,MODULE,PREFIX

MECHANICAL_FOREIGN_ABILITIES = {
    'InfestedGoliath': {'330mmBarrageCannons', 'InfestedThorOverclock', 'StukovInfestedSiegeTankDeepTunnel'},
    'InfestedThor': {'InfestedGoliathMorphtoThor', 'InfestedGoliathMorphtoSiegeTank', 'StukovInfestedSiegeTankDeepTunnel'},
    'StukovInfestedSiegeTank': {'330mmBarrageCannons', 'InfestedThorOverclock', 'InfestedGoliathMorphtoThor', 'InfestedGoliathMorphtoSiegeTank'},
    'StukovInfestedSiegeTankUprooted': {'330mmBarrageCannons', 'InfestedThorOverclock', 'InfestedGoliathMorphtoThor', 'InfestedGoliathMorphtoSiegeTank'},
}

def update_evolution_metadata(interface, docs, extra):
    interface.pop('cumulative_goliath_forms', None)
    interface['definition_count'] = sum(1 for tree in docs.values() for n in tree.getroot() if n.get('id')) + sum(1 for n in extra if n.get('id'))
    interface['stacking_policy'] = 'independent native Upgrade levels; Marine/Reaper combined appearances preserved; mechanical branches are one-way Goliath evolutions, not cumulative weapon/ability shells'
    interface['goliath_evolution_policy'] = {
        'source_unit': PREFIX+'InfestedGoliath',
        'tank_upgrade': PREFIX+'InfestedTankMorph', 'thor_upgrade': PREFIX+'InfestedThorMorph',
        'tank_train_seconds': 30, 'thor_train_seconds': 40, 'consume_source_unit': True,
        'tank_thor_cross_morph': False, 'cross_form_weapon_stacks': False,
        'direct_production_for_stukov': False, 'non_stukov_shared_tank_preserved': True,
    }

def restore_mechanical_evolution(docs, extra):
    """Retire old cross-form grants without rebuilding accepted command cards."""
    changed = set()
    for path, tree in docs.items():
        before = E.tostring(tree)
        for unit in tree.getroot():
            suffix = unit.get('id', '').removeprefix(PREFIX)
            if unit.tag == 'CUnit' and suffix in MECHANICAL_FOREIGN_ABILITIES:
                foreign = {PREFIX + x for x in MECHANICAL_FOREIGN_ABILITIES[suffix]}
                for node in list(unit):
                    if (node.tag == 'BehaviorArray' and node.get('Link', '').startswith((PREFIX+'StackTankOn', PREFIX+'StackThorOn'))) or (node.tag == 'AbilArray' and node.get('Link') in foreign):
                        unit.remove(node)
                for card in unit.findall('CardLayouts'):
                    for button in list(card):
                        if (button.get('AbilCmd') or '').split(',')[0] in foreign:
                            card.remove(button)
                empty = {c.get('CardId') for c in unit.findall('CardLayouts') if c.get('CardId') and all(b.get('Type') == 'CancelSubmenu' for b in c)}
                for card in list(unit.findall('CardLayouts')):
                    if card.get('CardId') in empty:
                        unit.remove(card)
                    else:
                        for button in list(card):
                            if button.get('Type') == 'Submenu' and button.get('SubmenuCardId') in empty:
                                card.remove(button)
            if unit.tag == 'CUpgrade' and unit.get('id') == PREFIX+'InfestedThorMorph':
                for effect in list(unit.findall('EffectArray')):
                    if effect.get('Reference') == 'Abil,AP_SH_BiomassStatusTest4,MaxCount' and effect.get('Operation') == 'Add' and effect.get('Value') == '6':
                        unit.remove(effect)
        if E.tostring(tree) != before:
            changed.add(path)
    for node in list(extra):
        if node.tag == 'CBehaviorBuff' and node.get('id', '').startswith((PREFIX+'StackTankOn', PREFIX+'StackThorOn')):
            extra.remove(node)
    return changed

def main():
    gd=NATIVE/'Base.SC2Data/GameData'
    docs={p:E.parse(str(p)) for p in gd.glob('*.xml') if p.name!='AP_SH_StackingData.xml'}
    previous = gd/'AP_SH_StackingData.xml'
    extra = E.parse(str(previous)).getroot() if previous.exists() else E.Element('Catalog')
    changed = restore_mechanical_evolution(docs, extra)
    if {PREFIX+'CombinedMarineStrains', PREFIX+'CombinedReaperStrains', PREFIX+'MoreCommands'} <= {n.get('id') for n in extra}:
        for path in changed:
            atom(path, E.tostring(docs[path], encoding='utf-8', xml_declaration=True, pretty_print=True))
        atom(previous, E.tostring(extra, encoding='utf-8', xml_declaration=True, pretty_print=True))
        interface = json.loads((MODULE/'native-interface.json').read_text('utf-8'))
        update_evolution_metadata(interface, docs, extra)
        dump(MODULE/'native-interface.json', interface)
        print(json.dumps({'status': 'already_adapted', 'mechanical_evolution_restored_files': len(changed)}));return
    objects={x.get('id'):x for t in docs.values() for x in t.getroot() if x.get('id')}
    def find(f,id):
        return next((x for t in docs.values() for x in t.getroot() if x.tag.startswith('C'+f) and x.get('id')==PREFIX+id),None)
    changes=[]
    # Shared source model swaps are assigned a stable combined appearance. Both
    # strains keep all original native gameplay gates, effects and upgrade levels.
    for suffix,validators,units,model,upgrades in [
        ('Marine',['HaveEndlessHordeStrain','HavePlaguebringerStrain'],['InfestedMarineStukov','InfestedMarineHorde','InfestedMarinePlague'],'InfestedMarinePlagueStrain',['EndlessHordeStrain','PlaguebringerStrain']),
        ('Reaper',['ReaperHaveShrapnelStrain','ReaperHaveSepsisStrain'],['InfestedReaper'],'InfestedReaperSepsisStrain',['BioShrapnelStrain','SepticInfectionStrain'])]:
        vid=PREFIX+'Combined'+suffix+'Strains'
        v=E.SubElement(extra,'CValidatorCombine',id=vid);E.SubElement(v,'Type',value='And')
        for child in validators:E.SubElement(v,'CombineArray',value=PREFIX+child)
        for unit in units:
            actor=find('Actor',unit)
            if actor is None:continue
            for event in ['ActorCreation']+['Upgrade.'+PREFIX+x+'.Add' for x in upgrades]:
                E.SubElement(actor,'On',Terms=event+'; ValidateUnit '+vid,Send='ModelSwap '+PREFIX+model)
        changes.append({'combined_visual':suffix,'model':PREFIX+model,'purchase_order_independent':True})
    # Every source card entry remains reachable when all upgrades coexist. Layout
    # collisions from campaign-exclusive talent/strain slots become native pages.
    more=E.SubElement(extra,'CButton',id=PREFIX+'MoreCommands')
    E.SubElement(more,'Icon',value=r'Assets\Textures\btn-upgrade-zerg-stukov-flyingqueenunlocksmoreupgrades_13.dds')
    E.SubElement(more,'Name',value='Button/Name/AP_SH_MoreCommands')
    E.SubElement(more,'Tooltip',value='Button/Tooltip/AP_SH_MoreCommands')
    repacked=[]
    for t in docs.values():
        for u in t.getroot():
            if u.tag!='CUnit':continue
            cards=list(u.findall('CardLayouts'))
            nextid=0; pages=[]
            for card in cards:
                entries=[]; seen=set()
                for raw in card.findall('LayoutButtons'):
                    n=copy.deepcopy(raw)
                    for child in list(n):
                        if isinstance(child.tag,str) and child.get('value') is not None:
                            n.set(child.tag,child.get('value')); n.remove(child)
                    key=tuple(sorted((a,v) for a,v in n.attrib.items() if a not in {'index','Row','Column'}))
                    if key in seen:continue
                    seen.add(key);n.attrib.pop('index',None); entries.append(n)
                if not entries:pages.append(copy.deepcopy(card));continue
                oldid=card.get('CardId');chunks=[]
                while entries:
                    capacity=13 if chunks or oldid else 14
                    take=entries[:capacity];entries=entries[capacity:];chunks.append(take)
                ids=[oldid]
                for i in range(1,len(chunks)):
                    while 'S'+str(nextid).zfill(3) in {c.get('CardId') for c in cards}:nextid+=1
                    ids.append('S'+str(nextid).zfill(3));nextid+=1
                for i,chunk in enumerate(chunks):
                    out=E.Element('CardLayouts')
                    if ids[i]:out.set('CardId',ids[i])
                    for j,n in enumerate(chunk):n.set('Row',str(j//5));n.set('Column',str(j%5));out.append(n)
                    if i+1<len(chunks):E.SubElement(out,'LayoutButtons',Face=PREFIX+'MoreCommands',Type='Submenu',SubmenuCardId=ids[i+1],Row='2',Column='3' if ids[i] else '4')
                    if ids[i] and not any(n.get('Type')=='CancelSubmenu' for n in chunk):E.SubElement(out,'LayoutButtons',Face='Cancel',Type='CancelSubmenu',Row='2',Column='4')
                    pages.append(out)
            if cards:
                for c in cards:u.remove(c)
                for i,c in enumerate(pages):c.set('index',str(i));u.append(c)
                repacked.append({'unit':u.get('id'),'pages':len(pages),'buttons':sum(len(c) for c in pages)})
    for path,t in docs.items():atom(path,E.tostring(t,encoding='utf-8',xml_declaration=True,pretty_print=True))
    atom(gd/'AP_SH_StackingData.xml',E.tostring(extra,encoding='utf-8',xml_declaration=True,pretty_print=True))
    includes=E.parse(str(NATIVE/'Base.SC2Data/GameData.xml'))
    if not any(x.get('path')=='GameData/AP_SH_StackingData.xml' for x in includes.getroot()):E.SubElement(includes.getroot(),'Catalog',path='GameData/AP_SH_StackingData.xml')
    atom(NATIVE/'Base.SC2Data/GameData.xml',E.tostring(includes,encoding='utf-8',xml_declaration=True,pretty_print=True))
    for locale,name,tooltip in [('enUS','More commands','Show the next command page.'),('zhCN','更多指令','显示下一页指令。')]:
        for file in ['GameStrings.txt','ObjectStrings.txt']:
            p=NATIVE/f'{locale}.SC2Data/LocalizedData'/file
            rows=dict(line.split('=',1) for line in p.read_text('utf-8').splitlines() if '=' in line)
            rows['Button/Name/AP_SH_MoreCommands']=name;rows['Button/Tooltip/AP_SH_MoreCommands']=tooltip
            for x in extra:
                f='Validator' if x.tag.startswith('CValidator') else ('Behavior' if x.tag.startswith('CBehavior') else 'Button')
                rows.setdefault(f+'/Name/'+x.get('id'),x.get('id')[6:]);rows[f+'/EditorPrefix/'+x.get('id')]='[AP SH]'
            atom(p,'\n'.join(k+'='+v for k,v in sorted(rows.items()))+'\n')
    dump(EVIDENCE/'stacking-adaptation.json',{'changes':changes,'command_cards':repacked,'policy':'independent strain upgrades; Marine/Reaper combined visuals; Goliath evolves one way into Tank or Thor, without cross-form grants','runtime_validation':False})
    interface=json.loads((MODULE/'native-interface.json').read_text('utf-8'))
    interface['stacking_adaptation']='native/evidence/stacking-adaptation.json'
    interface['install']['catalog_paths']=[x.get('path') for x in includes.getroot()]
    update_evolution_metadata(interface, docs, extra)
    dump(MODULE/'native-interface.json',interface)
    print(json.dumps({'stacking_changes':len(changes),'command_cards_repacked':len(repacked),'extra_objects':len(extra)}))

if __name__=='__main__':main()
