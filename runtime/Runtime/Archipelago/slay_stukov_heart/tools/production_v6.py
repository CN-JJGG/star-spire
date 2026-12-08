"""V6 isolated production/card repair. No installation or game/API execution."""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import re
from lxml import etree as E

R = Path(r'C:/Program Files (x86)/StarCraft II')
P = R / 'Slay the StarCraft v1.3.0/Payload'
BASE = P / 'slay_stukov_heart'
PLAYER = R / 'Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData'
TRIGGER = R / 'Mods/ArchipelagoTriggers.SC2Mod/Base.SC2Data'
ROLES = {'Barracks': ('AP_SIBarracks', 'AP_SH_SIBarracks'),
         'Factory': ('AP_SIFactory', 'AP_SH_SIFactory'),
         'Starport': ('AP_SIStarport', 'AP_SH_SIStarport')}


def xml(path): return E.parse(str(path))
def objects(path): return {n.get('id'): n for n in xml(path).getroot() if isinstance(n.tag, str) and n.get('id')}
def put(path, tree):
    E.indent(tree, space='    ')
    data = E.tostring(tree, encoding='utf-8', xml_declaration=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
def slot(value):
    return str(int(value[5:])-1) if value.startswith(('Train', 'Build')) and value[5:].isdigit() else value
def key(button): return tuple(button.get(k, '') for k in ('Face', 'Type', 'AbilCmd', 'SubmenuCardId'))
def field(node, name, default=''):
    child = node.find(name)
    return node.get(name, child.get('value', default) if child is not None else default)


def trigger_units():
    paths = sorted((TRIGGER / 'GameData').glob('*.xml'))
    paths += [TRIGGER / n.get('path').replace('\\', '/') for n in xml(TRIGGER / 'GameData.xml').getroot()
              if n.tag == 'Catalog' and n.get('path')]
    result = {}
    for path in dict.fromkeys(paths):
        for node in xml(path).getroot():
            if node.tag == 'CUnit' and node.get('id'):
                result.setdefault(node.get('id'), []).append(node)
    return result


def button(card, face, command=None, pos=(0,0), kind='AbilCmd', requirement=None, submenu=None):
    row = E.SubElement(card, 'LayoutButtons', Face=face, Type=kind, Row=str(pos[0]), Column=str(pos[1]))
    if command: row.set('AbilCmd', command)
    if requirement: row.set('Requirements', requirement)
    if submenu: row.set('SubmenuCardId', submenu)
    return row


def canonical_cards(unit, cards):
    for old in unit.findall('CardLayouts'): unit.remove(old)
    for index, card in enumerate(cards):
        card.set('index', str(index))
        for i, row in enumerate(card.findall('LayoutButtons')):
            row.set('index', str(i))
            row.attrib.pop('removed', None)
            # Rebinding an inherited slot must clear fields from its former
            # command (for example a passive's Requirements on the Repair slot).
            for name,value in {'AbilCmd':'','Behavior':'','Requirements':'','SubmenuAbilState':'',
                               'SubmenuCardId':'','SubmenuFullSubCmdValidation':'0','SubmenuIsSticky':'0'}.items():
                if name not in row.attrib and row.find(name) is None:row.set(name,value)
        unit.append(card)


def worker_cards(unit, player, donors):
    default = E.Element('CardLayouts')
    original = player['AP_SISCV'].find('CardLayouts')
    wanted = ('Move', 'Stop', 'MoveHoldPosition', 'MovePatrol', 'AttackWorker',
              'GatherTerr', 'ReturnCargo', 'AP_DualFusionWelders', 'AP_AdvancedConstruction',
              'AP_HostileEnvironmentAdaptation', 'AP_Repair')
    for face in wanted:
        default.append(deepcopy(next(n for n in original.findall('LayoutButtons') if n.get('Face') == face)))
    button(default, 'TerranBuild', pos=(2,0), kind='Submenu', submenu='TBl1')
    button(default, 'TerranBuildAdvanced', pos=(2,1), kind='Submenu', submenu='TBl2', requirement='AP_SH_ProductsEnabledRequirement')
    button(default, 'AP_SH_MoreCommands', pos=(2,3), kind='Submenu', submenu='V6WC')
    button(default, 'Halt', 'AP_SH_InfestedBuildSCV,Halt', (2,4))
    # Preserve the established AP build halt outside the Stukov supply protocol.
    button(default, 'Halt', 'AP_SIAdvancedBuild,30', (2,4), requirement='AP_SH_ProductsDisabledRequirement')
    default.append(deepcopy(next(n for n in original.findall('LayoutButtons') if n.get('AbilCmd') == 'CancelTerrazineHarvest,0')))
    basic = E.Element('CardLayouts', CardId='TBl1')
    advanced = E.Element('CardLayouts', CardId='TBl2')
    basic_slots = [('Build1','AP_SH_SICommandCenter',(0,0)), ('Build3','AP_SH_SIRefinery',(0,1)),
                   ('Build19','AP_SH_BuildInfestedAutomatedRefinery',(0,2)), ('Build15','AP_SH_SICivilianStructure',(0,3)),
                   ('Build4','AP_SH_SIBarracks',(1,0)), ('Build5','AP_SH_SIEngineeringBay',(1,1)),
                   ('Build7','AP_SH_SIInfestedBunker',(2,0)), ('Build6','AP_SH_SIMissileTurret',(2,1))]
    advanced_slots = [('Build11','AP_SH_SIFactory',(0,0)), ('Build14','AP_SH_SIArmory',(0,1)),
                      ('Build12','AP_SH_SIStarport',(1,0)), ('Build16','AP_SH_BuildInfestedFusionCore',(1,1)),
                      ('Build20','AP_SH_BuildNydusCanal',(1,2)), ('Build21','AP_SH_PlaceScourgeNest',(2,0)),
                      ('Build22','AP_SH_MorphtoPerditionTurret',(2,1))]
    for card, entries in ((basic,basic_slots),(advanced,advanced_slots)):
        for cmd,face,pos in entries: button(card,face,'AP_SH_InfestedBuildSCV,'+cmd,pos)
        button(card,'Cancel',pos=(2,4),kind='CancelSubmenu')
    for row in player['AP_SISCV'].findall('CardLayouts')[1].findall('LayoutButtons'):
        if row.get('Type')!='AbilCmd':continue
        copied=deepcopy(row);copied.set('Requirements','AP_SH_ProductsDisabledRequirement');basic.append(copied)
    button(basic,'AP_ZergMercenaryCompound','APRogueBuildMercenaryContracts,Build2',(0,4))
    more = E.Element('CardLayouts', CardId='V6WC')
    kept = set()
    for node in [player['AP_SISCV'], *donors.get('AP_SISCV', [])]:
        for row in node.findall('CardLayouts/LayoutButtons'):
            if row.get('Face') in ('Blink','APRogueRelicIceStim','AP_SCVCliffJump') and key(row) not in kept:
                copied = deepcopy(row); copied.attrib.pop('index',None)
                copied.set('Row','0');copied.set('Column',str(len(kept)));more.append(copied);kept.add(key(row))
    button(more,'Cancel',pos=(2,4),kind='CancelSubmenu')
    canonical_cards(unit,[default,basic,advanced,more])


def legacy_cards(unit, base, donors):
    cards = [deepcopy(c) for c in base.findall('CardLayouts')]
    if not cards: cards=[E.Element('CardLayouts')]
    default = cards[0]
    known = {key(n) for c in cards for n in c.findall('LayoutButtons')}
    for provider in donors:
        for card in provider.findall('CardLayouts'):
            if card.get('CardId'): continue
            for row in card.findall('LayoutButtons'):
                if row.get('Face') in ('Blink','APRogueRelicIceStim') and key(row) not in known:
                    default.append(deepcopy(row));known.add(key(row))
    for patch in unit.findall('CardLayouts'):
        identity=patch.get('CardId','')
        if patch.get('removed')=='1': continue
        if identity:
            current=next((c for c in cards if c.get('CardId','')==identity),None)
            if current is None:
                current=E.Element('CardLayouts',CardId=identity);cards.append(current)
        else: current=default
        for row in patch.findall('LayoutButtons'):
            if row.get('removed')=='1': continue
            copied=deepcopy(row)
            existing=next((n for n in current.findall('LayoutButtons') if key(n)==key(copied)),None)
            if existing is not None:
                position=list(current).index(existing);current.remove(existing);current.insert(position,copied)
            else:
                current.append(copied)
    canonical_cards(unit,cards)


def native_roots():
    result={}
    def include(node):
        uid=node.get('id')
        if node.tag!='CRequirement' or not uid:return
        if uid not in result:result[uid]=deepcopy(node);return
        target=result[uid];target.attrib.update(node.attrib)
        for child in node:
            if not isinstance(child.tag,str):continue
            old=next((n for n in target if n.tag==child.tag and n.get('index')==child.get('index')),None)
            if old is not None:target.remove(old)
            target.append(deepcopy(child))
    # Exact official requirement declarations are reference providers. Their
    # referenced active nodes are checked separately by the integration audit.
    for path in sorted((R/'StarCraftIIAgent/DataEditorXML').glob('* Requirements.txt')):
        try: document=xml(path).getroot()
        except E.XMLSyntaxError: continue
        for node in document:
            include(node)
    for path in (PLAYER/'RequirementData.xml',BASE/'native/Base.SC2Data/GameData/AP_SH_RequirementData.xml'):
        for node in xml(path).getroot():include(node)
    return result


def install_authoritative_merge(payload, units):
    path=payload/'slay_stukov_heart_products.py'
    text=path.read_text('utf-8-sig')
    declaration="    authoritative_path=integration/'production-card-replacements.json'\n    authoritative_cards=set(json.loads(authoritative_path.read_text('utf-8-sig'))['units']) if authoritative_path.is_file() else set()\n"
    if declaration not in text:
        anchor="    documents={};owners={};files={};original_documents={};native_button_owners={}"
        assert anchor in text,'Unknown products document setup'
        text=text.replace(anchor,declaration+anchor,1)
    old="                _merge_native_node(target,patch);touched.add(path)"
    new="""                if key[0]=='Unit' and key[1] in authoritative_cards:
                    fields=copy.deepcopy(patch)
                    for card in list(fields.findall('CardLayouts')):fields.remove(card)
                    _merge_native_node(target,fields)
                    for card in list(target.findall('CardLayouts')):target.remove(card)
                    for card in patch.findall('CardLayouts'):target.append(copy.deepcopy(card))
                else:_merge_native_node(target,patch)
                touched.add(path)"""
    if old in text:text=text.replace(old,new,1)
    else: assert new in text,'Unknown products card merge'
    path.write_text(text,'utf-8')
    record={'units':units,'mode':'replace the final provider CardLayouts field; never merge old mixed card rows',
            'reason':'V5 retained unindexed rows and sparse 20/21/63/64 cards in the installed source'}
    (payload/'slay_stukov_heart/integration/production-card-replacements.json').write_text(json.dumps(record,indent=2)+'\n','utf-8')


def apply(payload_or_module, allow_formal=False):
    supplied=Path(payload_or_module).resolve()
    module=supplied/'slay_stukov_heart' if (supplied/'slay_stukov_heart').is_dir() else supplied
    payload=module.parent
    assert allow_formal or payload!=P.resolve(),'Use an isolated candidate'
    integration=module/'integration'
    prior_evidence=json.loads((integration/'production-v6-evidence.json').read_text('utf-8')) if (integration/'production-v6-evidence.json').is_file() else {}
    player=objects(PLAYER/'UnitData.xml');donors=trigger_units()
    unit_path=integration/'ProductUnitData.xml';unit_tree=xml(unit_path);units={n.get('id'):n for n in unit_tree.getroot()}
    worker_cards(units['AP_SISCV'],player,donors)
    authoritative=['AP_SISCV']
    for uid in ('AP_SIBarracks','AP_SIFactory','AP_SIStarport','AP_ZergMercenaryCompound'):
        if uid in units:
            legacy_cards(units[uid],player[uid],donors.get(uid,[]));authoritative.append(uid)
    for role,alias in (('Barracks','Alias_Barracks'),('Factory','Alias_Factory'),('Starport','Alias_Starport')):
        node=units['AP_SI'+role]
        if not any(n.get('value')==alias for n in node.findall('TechAliasArray')):E.SubElement(node,'TechAliasArray',value=alias)
        canonical_cards(node,list(node.findall('CardLayouts')))
    abil_path=integration/'ProductAbilData.xml';abil_tree=xml(abil_path);abilities={n.get('id'):n for n in abil_tree.getroot()}
    native_a=objects(BASE/'native/Base.SC2Data/GameData/AP_SH_AbilData.xml')
    player_a=objects(PLAYER/'AbilData.xml')
    for role in ROLES:
        if 'AP_SH_SI'+role+'AddOns' in abilities:
            abilities['AP_SH_SI'+role+'AddOns'].find('InfoArray/Button').set('DefaultButtonFace','AP_SH_SITechLab'+role)
    morph='AP_SH_InfestedGoliathMorphtoThor'
    if morph not in abilities:
        node=deepcopy(native_a[morph]);abil_tree.getroot().append(node);abilities[morph]=node
    # Legacy AP Barracks had its addon button commented out. The new units must
    # have an actual way to construct their own attached infected Tech Lab.
    aid='AP_SH_V6_LegacyBarracksAddOns'
    addon=deepcopy(native_a['AP_SH_SIBarracksAddOns']);addon.set('id',aid)
    addon.find('BuildMorphAbil').set('value','AP_SIBarracksLiftOff')
    addon.find('InfoArray/Button').set('DefaultButtonFace','AP_SH_SITechLabBarracks')
    addon.find('InfoArray/Button').set('Requirements','AP_SH_ProductUnlock_SITechLab_Requirement')
    if aid in abilities:abil_tree.getroot().remove(abilities[aid])
    abil_tree.getroot().append(addon);abilities[aid]=addon
    barracks=units['AP_SIBarracks']
    if not any(n.get('Link')==aid for n in barracks.findall('AbilArray')):E.SubElement(barracks,'AbilArray',Link=aid)
    existing=next((n for n in barracks.find('CardLayouts').findall('LayoutButtons') if n.get('AbilCmd')==aid+',Build1'),None)
    if existing is None:button(barracks.find('CardLayouts'),'AP_SH_SITechLabBarracks',aid+',Build1',(2,0))
    canonical_cards(barracks,list(barracks.findall('CardLayouts')))

    req_path=integration/'ProductRequirementData.xml';req_tree=xml(req_path)
    for n in list(req_tree.getroot()):
        if n.get('id','').startswith('AP_SH_V6_'):req_tree.getroot().remove(n)
    req_nodes={n.get('id'):n for n in req_tree.getroot()}
    generated_requirements={n.get('id') for n in req_tree.getroot() if n.tag=='CRequirement'}
    original_reqs=native_roots()
    def rootlink(req,kind):
        node=req_nodes.get(req)
        if node is None:node=original_reqs.get(req)
        if node is None:raise ValueError('Unresolved original requirement: '+str(req))
        link=node.find("NodeArray[@index='"+kind+"']")
        return link.get('Link') if link is not None else None
    def add(node):
        uid=node.get('id')
        if uid in req_nodes:req_tree.getroot().remove(req_nodes[uid])
        req_tree.getroot().append(node);req_nodes[uid]=node
        return uid
    def combine(uid,links):
        links=list(dict.fromkeys(x for x in links if x))
        if not links:return None
        if len(links)==1:return links[0]
        n=E.Element('CRequirementAnd',id=uid)
        for i,link in enumerate(links):E.SubElement(n,'OperandArray',index=str(i),value=link)
        return add(n)
    def count(uid,link,state):
        node=E.Element('CRequirementCountUnit',id=uid)
        E.SubElement(node,'Flags',index='TechTreeCheat',value='0')
        E.SubElement(node,'Tooltip',value='Unit/Name/'+link)
        E.SubElement(node,'Count',Link=link,State=state)
        return add(node)
    def either(uid,links):
        if len(links)==1:return links[0]
        node=E.Element('CRequirementOr',id=uid)
        for i,link in enumerate(links):E.SubElement(node,'OperandArray',index=str(i),value=link)
        return add(node)
    own={}
    existing_units=set(player)|set(objects(BASE/'native/Base.SC2Data/GameData/AP_SH_UnitData.xml'))
    # AtUnit binds the lab to the current producer. Accept all actual infected
    # lab forms so reattaching an old generic or differently labelled lab does
    # not depend on the automatic role-name morph completing first.
    infected_labs=sorted(existing_units & {'AP_SH_SITechLab','AP_SH_SIBarracksTechLab','AP_SH_SIFactoryTechLab','AP_SH_SIStarportTechLab',
                                         'AP_SITechLab','AP_SIBarracksTechLab','AP_SIFactoryTechLab','AP_SIStarportTechLab'})
    for role in ROLES:
        own[role]=either('AP_SH_V6_Own'+role+'TechLab',[count('AP_SH_V6_Attached_'+x,x,'CompleteOnlyAtUnit') for x in infected_labs])
    armory=rootlink('AP_SH_HaveInfestedArmory','Use')
    records=[];new_requirements={}
    for aid,ability in list(abilities.items()):
        if aid=='APRogueBuildMercenaryContracts':continue
        source_aid=aid
        if aid.startswith('AP_SH_ProductLegacy') and aid.endswith('Train'):
            label=aid[len('AP_SH_ProductLegacy'):-len('Train')];source_aid='AP_SH_Infested'+label+'Train'
        if aid=='AP_SH_V6_LegacyBarracksAddOns':source_aid='AP_SH_SIBarracksAddOns'
        source=native_a.get(source_aid)
        if source is None:source=player_a.get(source_aid)
        for info in ability.findall('InfoArray'):
            face=info.find('Button')
            if face is None or not face.get('Requirements'):continue
            current=face.get('Requirements')
            if current.startswith('AP_SH_V6_'):
                # Regeneration normally resets the input. Reapplying the helper
                # uses the recorded original Show instead of nesting wrappers.
                old=next((x for x in json.loads((integration/'production-v6-evidence.json').read_text('utf-8'))['requirements']
                          if x['ability']==aid and x['slot']==info.get('index','0')),None)
                if old:current=old['previous_requirement']
            if not (current.startswith('AP_SH_') or aid.startswith('AP_SH_')):continue
            original=None
            contaminated=None
            if source is not None:
                raw=next((n for n in source.findall('InfoArray') if slot(n.get('index','0'))==slot(info.get('index','0'))),None)
                if raw is not None and raw.find('Button') is not None:original=raw.find('Button').get('Requirements')
            if original and original.startswith(('AP_SH_Product','AP_SH_V6_')):
                contaminated=original;original=None
                equivalent={('AP_SIBarracksTrain','0'):('AP_SH_InfestedBarracksTrain','Train1'),
                            ('AP_SIFactoryTrain','2'):('AP_SH_InfestedFactoryTrain','Train2'),
                            ('AP_SIStarportTrain','0'):('AP_SH_InfestedStarportTrain','Train1'),
                            ('AP_SIStarportTrain','1'):('AP_SH_InfestedStarportTrain','Train2')}.get((aid,slot(info.get('index','0'))))
                if equivalent:
                    original=native_a[equivalent[0]].find("InfoArray[@index='"+equivalent[1]+"']/Button").get('Requirements')
                elif aid=='AP_SIAdvancedBuild' and raw is not None:
                    target=raw.get('Unit','').removeprefix('AP_')
                    native_info=next((n for n in native_a['AP_SH_InfestedBuildSCV'].findall('InfoArray')
                                      if n.get('Unit','').removeprefix('AP_SH_')==target),None)
                    if native_info is not None and native_info.find('Button') is not None:original=native_info.find('Button').get('Requirements')
            native_use=rootlink(original,'Use') if original else None
            purchase_show=rootlink(current,'Show')
            original_show=rootlink(original,'Show') if original else None
            extra=[];role=None
            if 'InfestedBarracksTrain' in source_aid or 'LegacyBarracksTrain' in aid:role='Barracks'
            if 'InfestedFactoryTrain' in source_aid or 'LegacyFactoryTrain' in aid or aid=='AP_SH_ProductFactoryTrain':role='Factory'
            if 'InfestedStarportTrain' in source_aid or 'LegacyStarportTrain' in aid:role='Starport'
            if aid=='AP_SIBarracksTrain':role='Barracks'
            if aid=='AP_SIFactoryTrain':role='Factory'
            if aid=='AP_SIStarportTrain':role='Starport'
            if role and (original=='HaveAttachedTechLab' or (original and 'TechLab' in original) or aid=='AP_SH_ProductFactoryTrain'):
                extra.append(own[role])
            if aid=='AP_SIFactoryTrain' and slot(info.get('index','0'))=='1':extra.append(own['Factory'])
            if aid=='AP_SH_ProductFactoryTrain' and info.get('index')=='Train2':extra.append(armory)
            if aid=='AP_SH_InfestedGoliathMorphtoThor':extra.append(armory)
            name='AP_SH_V6_Production_'+re.sub('[^A-Za-z0-9_]','_',aid)+'_'+info.get('index','0')
            show=combine(name+'_Show',[purchase_show,original_show])
            use=combine(name+'_Use',[native_use,*extra])
            req=E.Element('CRequirement',id=name)
            if show:E.SubElement(req,'NodeArray',index='Show',Link=show)
            if use:
                E.SubElement(req,'CanBeSuppressed',index='Use',value='0')
                E.SubElement(req,'NodeArray',index='Use',Link=use)
            else:E.SubElement(req,'NodeArray',index='Use',Link='')
            add(req);face.set('Requirements',name)
            records.append({'ability':aid,'slot':info.get('index','0'),'previous_requirement':current,
                            'original_requirement':original,'original_use':native_use,'show':show,'use':use,'extra':extra,
                            'contaminated_current_ap_requirement':contaminated})
            new_requirements[aid,slot(info.get('index','0'))]=name
    # An external contract is visibility; the in-game construction restriction
    # is the existing unique-structure predicate.
    merc=E.Element('CRequirement',id='AP_SH_V6_BuildPredatorDen')
    E.SubElement(merc,'NodeArray',index='Show',Link='APRogueCountZergContracts')
    E.SubElement(merc,'NodeArray',index='Use',Link='APRogueNoZergMercenaryStructure')
    add(merc);new_requirements['APRogueBuildMercenaryContracts','1']=merc.get('id')
    card_records=[]
    for unit in units.values():
        for card in unit.findall('CardLayouts'):
            for row in card.findall('LayoutButtons'):
                cmd=row.get('AbilCmd','')
                if ',' not in cmd:continue
                aid,command=cmd.split(',',1)
                if (aid,slot(command)) not in new_requirements:continue
                replacement=new_requirements[aid,slot(command)]
                current=row.get('Requirements','')
                if aid=='APRogueBuildMercenaryContracts':current=''
                if current.startswith('AP_SH_V6_'):
                    previous=next((x for x in prior_evidence.get('card_requirements',[]) if x['unit']==unit.get('id')
                                   and x['card']==card.get('CardId','') and x['command']==cmd and x['face']==row.get('Face')),None)
                    current=previous['previous_requirement'] if previous else ''
                card_records.append({'unit':unit.get('id'),'card':card.get('CardId',''),'command':cmd,
                                     'face':row.get('Face'),'previous_requirement':current})
                if current and current!=replacement and not current.startswith('AP_SH_V6_'):
                    identity='AP_SH_V6_Card_'+unit.get('id')+'_'+card.get('index','0')+'_'+row.get('index','0')
                    info_show=rootlink(replacement,'Show');info_use=rootlink(replacement,'Use')
                    card_show=rootlink(current,'Show')
                    card_use=rootlink(current,'Use') if current not in generated_requirements else None
                    show=combine(identity+'_Show',[info_show,card_show]);use=combine(identity+'_Use',[info_use,card_use])
                    if show!=info_show or use!=info_use:
                        req=E.Element('CRequirement',id=identity)
                        if show:E.SubElement(req,'NodeArray',index='Show',Link=show)
                        E.SubElement(req,'NodeArray',index='Use',Link=use or '')
                        if use:E.SubElement(req,'CanBeSuppressed',index='Use',value='0')
                        add(req);replacement=identity
                row.set('Requirements',replacement)
    # Do not let the ability's old contract+uniqueness Use reintroduce shop text.
    merc_abil=deepcopy(player_a.get('APRogueBuildMercenaryContracts')) if 'APRogueBuildMercenaryContracts' in player_a else None
    if merc_abil is None:
        for path in sorted((TRIGGER/'GameData').glob('*.xml')):
            merc_abil=objects(path).get('APRogueBuildMercenaryContracts')
            if merc_abil is not None:break
    assert merc_abil is not None
    merc_info=next(n for n in merc_abil.findall('InfoArray') if slot(n.get('index','0'))=='1')
    merc_info.find('Button').set('Requirements',merc.get('id'))
    if merc_abil.get('id') in abilities:abil_tree.getroot().remove(abilities[merc_abil.get('id')])
    abil_tree.getroot().append(merc_abil)
    # Product/commander purchase predicates have no in-game requirement text.
    for n in req_tree.getroot():
        if n.get('id','').startswith(('AP_SH_ProductUnlock_','AP_SH_CountProductsEnabled','AP_SH_CountExistingZergContracts')):
            for tooltip in n.findall('Tooltip'):tooltip.set('value','')
    put(unit_path,unit_tree);put(abil_path,abil_tree);put(req_path,req_tree)
    install_authoritative_merge(payload,authoritative)
    # Explicit name anchors for all imported addon forms and the public AP forms.
    names={uid:('Infested Tech Lab','被感染的科技实验室') for uid in existing_units
           if uid in {'AP_SH_SITechLab','AP_SH_SIBarracksTechLab','AP_SH_SIFactoryTechLab','AP_SH_SIStarportTechLab',
                      'AP_SITechLab','AP_SIBarracksTechLab','AP_SIFactoryTechLab','AP_SIStarportTechLab'}}
    button_names={}
    button_path=integration/'ProductButtonData.xml';button_tree=xml(button_path);buttons={n.get('id'):n for n in button_tree.getroot()}
    for role in ROLES:
        face='AP_SH_SITechLab'+role;button_names[face]=('Build Infested Tech Lab','建造被感染的科技实验室')
        node=buttons.get(face)
        if node is None:node=E.SubElement(button_tree.getroot(),'CButton',id=face)
        name=node.find('Name')
        if name is None:name=E.SubElement(node,'Name')
        name.set('value','Button/Name/'+face)
        universal=node.find('Universal')
        if universal is None:universal=E.SubElement(node,'Universal')
        universal.set('value','1')
        for flag in ('ShowResources','ShowSupply','ShowTime','ShowCooldown'):
            value=node.find("TooltipFlags[@index='"+flag+"']")
            if value is None:value=E.SubElement(node,'TooltipFlags',index=flag)
            value.set('value','1')
    put(button_path,button_tree)
    for uid in names:
        node=units.get(uid)
        if node is None:node=E.SubElement(unit_tree.getroot(),'CUnit',id=uid);units[uid]=node
        name=node.find('Name')
        if name is None:name=E.SubElement(node,'Name')
        name.set('value','Unit/Name/'+uid)
    put(unit_path,unit_tree)
    for index,locale in enumerate(('enUS','zhCN')):
        for filename in ('GameStrings.txt','ObjectStrings.txt'):
            path=integration/(locale+'.SC2Data/LocalizedData')/filename
            rows=dict(line.split('=',1) for line in path.read_text('utf-8-sig').splitlines() if '=' in line)
            for uid,values in names.items():
                rows['Unit/Name/'+uid]=values[index];rows['Unit/EditorPrefix/'+uid]='[AP SH]'
                if uid.startswith('AP_SH_'):
                    rows['Actor/Name/'+uid]=values[index];rows['Behavior/Name/'+uid]=values[index]
            for uid,values in button_names.items():rows['Button/Name/'+uid]=values[index];rows['Button/EditorPrefix/'+uid]='[AP SH]'
            rows['Abil/Name/AP_SH_V6_LegacyBarracksAddOns']=('Infested Tech Lab','被感染的科技实验室')[index]
            rows['Abil/EditorPrefix/AP_SH_V6_LegacyBarracksAddOns']='[AP SH]'
            for n in req_tree.getroot():
                if n.get('id','').startswith('AP_SH_V6_'):
                    family='Requirement' if n.tag=='CRequirement' else 'RequirementNode'
                    rows[family+'/Name/'+n.get('id')]=('Infested technology','感染科技')[index]
                    rows[family+'/EditorPrefix/'+n.get('id')]='[AP SH]'
            path.write_text(''.join(k+'='+v+'\n' for k,v in rows.items()),'utf-8')
    tools=module/'tools';tools.mkdir(exist_ok=True)
    if (tools/'production_v6.py').resolve()!=Path(__file__).resolve():(tools/'production_v6.py').write_bytes(Path(__file__).read_bytes())
    generator=tools/'build_products_native.py'
    if generator.is_file():
        text=generator.read_text('utf-8-sig')
        hook="    from production_v6 import apply as apply_production_v6\n    apply_production_v6(HERE, allow_formal=True)\n"
        if hook not in text:
            point=text.index("    print(json.dumps({'catalog_nodes':")
            generator.write_text(text[:point]+hook+text[point:],'utf-8')
    evidence={'status':'source fixed','runtime_feedback':'V5 failed worker build UI and native production tech gates',
              'authoritative_units':authoritative,'requirements':records,'card_requirements':card_records,'worker_native_targets':15,'worker_predator_den':True,
              'worker_card_ids':['','TBl1','TBl2','V6WC'],'techlab_names':sorted(names),
              'editor_accepted':False,'packaged_runtime_passed':False,'game_api_used':False}
    (integration/'production-v6-evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n','utf-8')
    return evidence
