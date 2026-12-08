"""Materialize the product vector, native purchase gates and production routes.

Writes only slay_stukov_heart/integration. The installer merges these reviewed
patches into a deployment copy after the complete donor catalog is installed.
"""
from pathlib import Path
from copy import deepcopy
from collections import defaultdict
from lxml import etree as E
import json
import hashlib
from product_economy import adapt as adapt_economy

HERE=Path(__file__).resolve().parents[1]
PAYLOAD=HERE.parent
ROOT=PAYLOAD.parents[1]
OUT=HERE/'integration'
NATIVE=HERE/'native/Base.SC2Data/GameData'
PLAYER=ROOT/'Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData'
DATA=json.loads((HERE/'products.json').read_text('utf-8-sig'))
ROWS=DATA['items']
ORDER=DATA['protocol_order']
INDEX={n:i for i,n in enumerate(ORDER)}
COUNT=len(ORDER)
VERSION=DATA['protocol_version']
UNIT_ROWS={n:r for n,r in ROWS.items() if r['kind'] in ('unit','worker','building','defense','mercenary')}
BY_SOURCE={r['source_unit']:n for n,r in UNIT_ROWS.items()}
U={n.get('id'):n for n in E.parse(str(NATIVE/'AP_SH_UnitData.xml')).getroot() if isinstance(n.tag,str)}
A={n.get('id'):n for n in E.parse(str(NATIVE/'AP_SH_AbilData.xml')).getroot() if isinstance(n.tag,str)}
PU={n.get('id'):n for n in E.parse(str(PLAYER/'UnitData.xml')).getroot() if isinstance(n.tag,str)}
PA={n.get('id'):n for n in E.parse(str(PLAYER/'AbilData.xml')).getroot() if isinstance(n.tag,str)}
PR={n.get('id'):n for n in E.parse(str(PLAYER/'RequirementData.xml')).getroot() if isinstance(n.tag,str)}
UP={n.get('id'):n for n in E.parse(str(NATIVE/'AP_SH_UpgradeData.xml')).getroot() if isinstance(n.tag,str)}
NB={n.get('id'):n for n in E.parse(str(NATIVE/'AP_SH_ButtonData.xml')).getroot() if isinstance(n.tag,str)}

def native_icon(source,fallback):
    uid='AP_SH_'+source
    seen=set()
    while uid in NB and uid not in seen:
        seen.add(uid);node=NB[uid];icon=node.find('Icon')
        if icon is not None:return icon.get('value')
        uid=node.get('parent')
    return fallback


def save_xml(name,nodes):
    root=E.Element('Catalog')
    root.extend(nodes)
    E.indent(root,space='    ')
    (OUT/name).write_bytes(E.tostring(root,encoding='utf-8',xml_declaration=True))


def build():
    OUT.mkdir(parents=True,exist_ok=True)
    documents={family:{} for family in ('Unit','Abil','Requirement','Button','Upgrade','Effect','Behavior','Validator')}
    strings={'enUS':{},'zhCN':{}}
    routes=[]
    def add(family,node):
        documents[family][node.get('id')]=node
        return node
    def text(family,uid,en,zh):
        for locale,value in [('enUS',en),('zhCN',zh)]:
            strings[locale][family+'/Name/'+uid]=value
            strings[locale][family+'/EditorPrefix/'+uid]='Stukov Heart'
    def tooltip(uid,en,zh):
        key='RequirementNode/Tooltip/'+uid
        strings['enUS'][key]=en;strings['zhCN'][key]=zh
        return key
    def upgrade(uid,en,zh):
        node=E.Element('CUpgrade',id=uid)
        E.SubElement(node,'Name',value='Upgrade/Name/'+uid)
        E.SubElement(node,'MaxLevel',value='1')
        text('Upgrade',uid,en,zh)
        return add('Upgrade',node)
    def count(uid,upgrade_id,en,zh):
        node=E.Element('CRequirementCountUpgrade',id=uid)
        E.SubElement(node,'Flags',index='TechTreeCheat',value='0')
        E.SubElement(node,'Tooltip',value=tooltip(uid,en,zh))
        E.SubElement(node,'Count',Link=upgrade_id,State='CompleteOnly')
        text('RequirementNode',uid,en,zh)
        return add('Requirement',node).get('id')
    def expression(kind,uid,links):
        if len(links)==1:return links[0]
        node=E.Element('CRequirement'+kind,id=uid)
        for i,link in enumerate(links):E.SubElement(node,'OperandArray',index=str(i),value=link)
        E.SubElement(node,'Tooltip',value='')
        text('RequirementNode',uid,'Purchase requirement','购买需求')
        add('Requirement',node)
        return uid
    def requirement(uid,show,use=None):
        node=E.Element('CRequirement',id=uid)
        E.SubElement(node,'NodeArray',index='Show',Link=show)
        if use:E.SubElement(node,'NodeArray',index='Use',Link=use)
        text('Requirement',uid,'Purchased supply','已购买军需品')
        add('Requirement',node)
        return uid
    enabled_id='AP_SH_ProductsEnabled'
    upgrade(enabled_id,'Infested Army Supplies','被感染的部队军需品')
    enabled=count('AP_SH_CountProductsEnabled',enabled_id,'Stukov commander supplies','斯托科夫指挥官军需品')
    never_id='AP_SH_ProductNever'
    upgrade(never_id,'Unavailable Supply','未解锁军需品')
    never=count('AP_SH_CountProductNever',never_id,'Unavailable','当前不可用')
    never_req=requirement('AP_SH_ProductNeverRequirement',never)
    neg=E.Element('CRequirementNot',id='AP_SH_NotProductsEnabled')
    E.SubElement(neg,'OperandArray',index='0',value=enabled)
    E.SubElement(neg,'Tooltip',value='')
    text('RequirementNode',neg.get('id'),'Outside Stukov supplies','非斯托科夫军需品')
    add('Requirement',neg)
    enabled_req=requirement('AP_SH_ProductsEnabledRequirement',enabled)
    disabled_req=requirement('AP_SH_ProductsDisabledRequirement',neg.get('id'))
    unlocks={};gates={};mixed={}
    for name,row in UNIT_ROWS.items():
        source=row['source_unit'];uid='AP_SH_ProductUnlock_'+source
        unlocks[source]=uid
        upgrade(uid,row['name']['enUS']+' Unlocked',row['name']['zhCN']+'已解锁')
        if row.get('retired_production'):
            unlock_en,unlock_zh='Recruit infested mercenaries at the Predator Den.','在掠食者巢穴招募被感染的佣兵。'
        elif row.get('starting_loadout'):
            unlock_en,unlock_zh='Available from the start for Stukov.','斯托科夫开局即可使用。'
        elif row.get('automatic_infrastructure'):
            unlock_en,unlock_zh='Unlocks automatically with the associated army units.','随相关部队自动解锁。'
        else:
            unlock_en,unlock_zh='Purchase '+row['name']['enUS']+' in the shop.','在商店购买'+row['name']['zhCN']+'后解锁。'
        c=count(uid+'_Count',uid,unlock_en,unlock_zh)
        show=expression('And',uid+'_Visible',[enabled,c])
        gates[source]=requirement(uid+'_Requirement',show,show)
        old_show=expression('Or',uid+'_ExistingVisible',['AP_SH_NotProductsEnabled',c])
        mixed[source]=requirement(uid+'_ExistingRequirement',old_show,old_show)

    def patch_abil(uid):
        if uid in documents['Abil']:return documents['Abil'][uid]
        return add('Abil',deepcopy(A[uid] if uid in A else PA[uid]))
    def patch_unit(uid):
        if uid in documents['Unit']:return documents['Unit'][uid]
        return add('Unit',deepcopy(U[uid] if uid in U else PU[uid]))
    def rootlink(req,index):
        for dictionary in [documents['Requirement'],PR]:
            n=dictionary.get(req)
            if n is not None:
                found=n.find("NodeArray[@index='"+index+"']")
                return found.get('Link') if found is not None else None
        # Native requirements belong to the complete imported donor catalog.
        for path in NATIVE.glob('*RequirementData.xml'):
            for n in E.parse(str(path)).getroot():
                if n.get('id')==req:
                    found=n.find("NodeArray[@index='"+index+"']")
                    return found.get('Link') if found is not None else None
        return None
    def gate_button(button,source,original=None,legacy=False,extra_show=()):
        base_req=mixed[source] if legacy else gates[source]
        show=rootlink(base_req,'Show')
        use=rootlink(base_req,'Use')
        if extra_show:show=expression('And',base_req+'_AndExtra_'+str(len(documents['Requirement'])),[show,*extra_show])
        # Existing source building/attached-addon prerequisites remain Use-only.
        old_use=rootlink(original,'Use') if original else None
        old_use=old_use or (rootlink(original,'Show') if original else None)
        if old_use==use:old_use=None
        if old_use:use=expression('And',base_req+'_AndUse_'+str(len(documents['Requirement'])),[use,old_use])
        if extra_show or old_use:
            base_req=requirement(base_req+'_Combined_'+str(len(documents['Requirement'])),show,use)
        button.set('Requirements',base_req);button.set('State','Available')
        return base_req

    # Gate every donor producer; cocoons still hatch after their parent order.
    producer_map={
        'AP_SH_InfestedBarracksTrain':{'Train1':'InfestedMarineStukov','Train2':'InfestedMarauder','Train3':'InfestedReaper'},
        'AP_SH_InfestedFactoryTrain':{'Train1':'InfestedVulture','Train2':'InfestedDiamondback','Train3':'InfestedGoliath','Train4':'InfestedAbomination'},
        'AP_SH_InfestedStarportTrain':{'Train1':'NovaInfestedBanshee','Train2':'InfestedLiberator','Train3':'InfestedRaven','Train4':'InfestedBattlecruiser'},
        'AP_SH_InfestedCommandTrain':{'Train1':'InfestedSCV'},
    }
    for abil,mapping in producer_map.items():
        n=patch_abil(abil)
        for info in n.findall('InfoArray'):
            source=mapping.get(info.get('index'))
            if source:
                b=info.find('Button');gate_button(b,source,b.get('Requirements'))
                routes.append(dict(product=BY_SOURCE[source],unit=UNIT_ROWS[BY_SOURCE[source]]['unit_id'],producer_ability=abil,slot=info.get('index'),requirement=b.get('Requirements'),kind='donor_train'))
            elif (abil,info.get('index')) in [('AP_SH_InfestedBarracksTrain','Train4'),('AP_SH_InfestedFactoryTrain','Train5')]:
                shared='AP_AllowSwarmQueen' if abil.endswith('BarracksTrain') else 'AP_CountUpgradeHotSHaveInfestorCompleteOnly'
                req=requirement(abil+'_Shared_'+info.get('index'),expression('And',abil+'_SharedShow',[enabled,shared]))
                info.find('Button').set('Requirements',req);info.find('Button').set('State','Available')

    build=patch_abil('AP_SH_InfestedBuildSCV')
    for info in build.findall('InfoArray'):
        target=info.get('Unit','').removeprefix('AP_SH_')
        if target=='InfestedMercCompound':
            info.find('Button').set('Requirements',never_req)
            routes.append(dict(product=BY_SOURCE[target],unit='AP_SH_'+target,producer_ability=build.get('id'),slot=info.get('index'),requirement=never_req,kind='retired_private_contract_build'))
            continue
        if target in BY_SOURCE:
            b=info.find('Button');gate_button(b,target,None if target=='NydusNetworkStukov' else b.get('Requirements'))
            routes.append(dict(product=BY_SOURCE[target],unit='AP_SH_'+target,producer_ability=build.get('id'),slot=info.get('index'),requirement=b.get('Requirements'),kind='worker_build'))
    # Two buildings were only available through another unit in the donor.
    for slot,source,time,face in [('Build21','ScourgeNest','3','AP_SH_PlaceScourgeNest'),('Build22','InfestedPerditionTurret','5','AP_SH_MorphtoPerditionTurret')]:
        info=E.SubElement(build,'InfoArray',index=slot,Unit='AP_SH_'+source,Time=time)
        b=E.SubElement(info,'Button',DefaultButtonFace=face);gate_button(b,source)
        routes.append(dict(product=BY_SOURCE[source],unit='AP_SH_'+source,producer_ability=build.get('id'),slot=slot,requirement=b.get('Requirements'),kind='worker_build'))
    worker=patch_unit('AP_SH_InfestedSCV')
    E.SubElement(worker,'AbilArray',Link='APRogueBuildMercenaryContracts')
    for b in worker.findall('.//LayoutButtons'):
        if b.get('AbilCmd')=='TerranBuild,Halt':b.set('AbilCmd',build.get('id')+',Halt')
        if b.get('AbilCmd')==build.get('id')+',Build13':
            b.set('AbilCmd','APRogueBuildMercenaryContracts,Build2')
            b.set('Face','AP_ZergMercenaryCompound')
            b.set('Requirements','APRogueCanBuildZergMercenaryStructure')
    advanced=next(c for c in worker.findall('CardLayouts') if c.get('CardId')=='TBl2')
    for source,slot,face,row,col in [('ScourgeNest','Build21','AP_SH_PlaceScourgeNest','1','2'),('InfestedPerditionTurret','Build22','AP_SH_MorphtoPerditionTurret','1','3')]:
        E.SubElement(advanced,'LayoutButtons',Face=face,Type='AbilCmd',AbilCmd=build.get('id')+','+slot,Row=row,Column=col)
    # Attach the same full construction chain to the established Stukov worker.
    old_worker=add('Unit',E.Element('CUnit',id='AP_SISCV'))
    default=E.SubElement(old_worker,'CardLayouts',index='0')
    old_default=next(c for c in PU['AP_SISCV'].findall('CardLayouts') if not c.get('CardId'))
    for i,b in enumerate(old_default.findall('LayoutButtons')):
        if b.get('Type')=='Submenu' and b.get('SubmenuCardId')=='TBl1':
            E.SubElement(default,'LayoutButtons',index=str(i),Requirements=disabled_req)
            E.SubElement(default,'LayoutButtons',index='64',Face=b.get('Face'),Type='Submenu',SubmenuCardId='SHB1',Requirements=enabled_req,Row=b.get('Row'),Column=b.get('Column'))
        if b.get('Face')=='Halt' and b.get('AbilCmd')=='AP_SIAdvancedBuild,30':
            E.SubElement(default,'LayoutButtons',index=str(i),Requirements=disabled_req)
            E.SubElement(default,'LayoutButtons',index='66',Face='Halt',Type='AbilCmd',AbilCmd=build.get('id')+',Halt',Requirements=enabled_req,Row=b.get('Row'),Column=b.get('Column'))
    advanced_any=expression('Or','AP_SH_AnyAdvancedBuilding',[unlocks[x]+'_Count' for x in ('SIFactory','SIStarport','InfestedFusionCore','SIArmory','InfestedMercCompound','NydusNetworkStukov','ScourgeNest','InfestedPerditionTurret')])
    advanced_req=requirement('AP_SH_AdvancedBuildingPageRequirement',expression('And','AP_SH_AdvancedBuildingPageVisible',[enabled,advanced_any]))
    E.SubElement(default,'LayoutButtons',index='65',Face='TerranBuildAdvanced',Type='Submenu',SubmenuCardId='SHB2',Requirements=advanced_req,Row='2',Column='1')
    for child in worker.findall('CardLayouts'):
        if child.get('CardId') not in ('TBl1','TBl2'):continue
        copied=deepcopy(child)
        copied.set('CardId','SHB1' if child.get('CardId')=='TBl1' else 'SHB2')
        copied.attrib.pop('index',None)
        old_worker.append(copied)
    E.SubElement(old_worker,'AbilArray',Link=build.get('id'))
    E.SubElement(old_worker,'AbilArray',Link='APRogueBuildMercenaryContracts')

    # Native addon forms share the one Tech Lab purchase/association.
    for abil in ['AP_SH_SIBarracksAddOns','AP_SH_SIFactoryAddOns','AP_SH_SIStarportAddOns']:
        n=patch_abil(abil)
        for info in n.findall('InfoArray'):
            b=info.find('Button')
            if b is not None:gate_button(b,'SITechLab',b.get('Requirements'))
            routes.append(dict(product=BY_SOURCE['SITechLab'],unit=info.get('Unit'),producer_ability=abil,slot=info.get('index'),requirement=b.get('Requirements'),kind='addon_build'))

    # Direct unlock routes for HERC, civilian, tank and Thor products; source
    # Goliath morph routes remain separately available via their strain upgrades.
    extra_groups=[('Barracks',['AP_SH_SIBarracks'],['InfestedHERC']),
                  ('Factory',['AP_SH_SIFactory'],['StukovInfestedSiegeTank','InfestedThor']),
                  ('Civilian',['AP_SH_SICivilianStructure'],['StukovCivilian'])]
    extra_abilities={}
    for label,producers,sources in extra_groups:
        aid='AP_SH_Product'+label+'Train';n=E.Element('CAbilTrain',id=aid)
        E.SubElement(n,'Flags',index='WaitForFood',value='0')
        for i,source in enumerate(sources,1):
            row=ROWS[BY_SOURCE[source]]
            target='AP_SH_StukovInfestedSiegeTankUprooted' if source=='StukovInfestedSiegeTank' else row['unit_id']
            source_time='40' if source=='InfestedThor' else '30' if label=='Factory' else '15'
            info=E.SubElement(n,'InfoArray',index='Train'+str(i),Time=source_time)
            face='AP_SH_ProductTrain_'+source
            btn=E.Element('CButton',id=face)
            E.SubElement(btn,'Name',value='Button/Name/'+face)
            E.SubElement(btn,'Tooltip',value='Button/Tooltip/'+face)
            if row.get('source_icon'):
                asset=row['source_icon']
                if (HERE/'native/Base.SC2Assets/AP_SH'/asset.replace('\\','/')).is_file():asset='AP_SH\\'+asset
                E.SubElement(btn,'Icon',value=native_icon(row.get('source_button',''),asset))
            add('Button',btn);text('Button',face,row['name']['enUS'],row['name']['zhCN'])
            for locale in strings:strings[locale]['Button/Tooltip/'+face]=row['description'][locale]
            button=E.SubElement(info,'Button',DefaultButtonFace=face);gate_button(button,source)
            E.SubElement(info,'Unit',value=target)
            routes.append(dict(product=BY_SOURCE[source],unit=target,producer_ability=aid,slot=info.get('index'),requirement=button.get('Requirements'),kind='added_direct_train'))
        add('Abil',n);text('Abil',aid,'Infested Reinforcements','被感染的增援')
        extra_abilities[label]=(aid,sources)
        for producer in producers:
            unit=patch_unit(producer);E.SubElement(unit,'AbilArray',Link=aid)
            card=next(iter(unit.findall('CardLayouts')))
            for i,source in enumerate(sources,1):E.SubElement(card,'LayoutButtons',Face='AP_SH_ProductTrain_'+source,Type='AbilCmd',AbilCmd=aid+',Train'+str(i),Row='2',Column=str(i+1 if label=='Barracks' else i+1 if label=='Factory' else 3))

    # Established AP production buildings get only the genuinely new orders in
    # a dedicated page. Existing Marine/tank/Diamondback/Banshee/Liberator orders
    # keep their original slots and are redirected at the final morph below.
    for label,producer,source_abil,slots,extras in [
        ('Barracks','AP_SIBarracks','AP_SH_InfestedBarracksTrain',['Train2','Train3'],[('Barracks','InfestedHERC',1)]),
        ('Factory','AP_SIFactory','AP_SH_InfestedFactoryTrain',['Train1','Train3','Train4'],[('Factory','InfestedThor',2)]),
        ('Starport','AP_SIStarport','AP_SH_InfestedStarportTrain',['Train3','Train4'],[])]:
        new_aid='AP_SH_ProductLegacy'+label+'Train'
        filtered=deepcopy(documents['Abil'][source_abil]);filtered.set('id',new_aid)
        for info in list(filtered.findall('InfoArray')):
            if info.get('index') not in slots:filtered.remove(info)
        add('Abil',filtered);text('Abil',new_aid,'Infested Reinforcements','被感染的增援')
        unit=patch_unit(producer)
        E.SubElement(unit,'AbilArray',Link=new_aid)
        face='AP_SH_Product'+label+'Page'
        button=E.Element('CButton',id=face)
        E.SubElement(button,'Name',value='Button/Name/'+face)
        E.SubElement(button,'Tooltip',value='Button/Tooltip/'+face)
        page_row=ROWS[BY_SOURCE['SI'+label]]
        E.SubElement(button,'Icon',value=native_icon(page_row['source_button'],'Assets\\Textures\\btn-building-stukov-infested'+label.lower()+'.dds'))
        add('Button',button);text('Button',face,'Infested Reinforcements','被感染的增援')
        for locale in strings:strings[locale]['Button/Tooltip/'+face]='Train purchased infested reinforcements.' if locale=='enUS' else '训练已购买的被感染增援单位。'
        default=next(iter(unit.findall('CardLayouts')))
        occupied={(b.get('Row'),b.get('Column')) for b in default.findall('LayoutButtons')}
        pos=next(((str(r),str(c)) for r,c in [(2,2),(1,2),(1,0),(1,1)] if (str(r),str(c)) not in occupied),None)
        if pos is None:raise ValueError('No safe legacy production submenu position: '+producer)
        page_links=[rootlink(info.find('Button').get('Requirements'),'Show') for info in filtered.findall('InfoArray')]
        page_links.extend(rootlink(gates[source],'Show') for group,source,slot in extras)
        page_visible=expression('Or',face+'_Visible',[x for x in page_links if x])
        E.SubElement(default,'LayoutButtons',Face=face,Type='Submenu',SubmenuCardId='SHP'+label[:1],Requirements=requirement(face+'_Requirement',page_visible),Row=pos[0],Column=pos[1])
        page=E.SubElement(unit,'CardLayouts',CardId='SHP'+label[:1])
        for j,info in enumerate(filtered.findall('InfoArray')):
            E.SubElement(page,'LayoutButtons',Face=info.find('Button').get('DefaultButtonFace'),Type='AbilCmd',AbilCmd=new_aid+','+info.get('index'),Row=str(j//5),Column=str(j%5))
        offset=len(filtered.findall('InfoArray'))
        for j,(group,source,slot) in enumerate(extras,offset):
            aid=extra_abilities[group][0]
            E.SubElement(unit,'AbilArray',Link=aid)
            E.SubElement(page,'LayoutButtons',Face='AP_SH_ProductTrain_'+source,Type='AbilCmd',AbilCmd=aid+',Train'+str(slot),Row=str(j//5),Column=str(j%5))
            routes.append(dict(product=BY_SOURCE[source],unit='AP_SH_'+source,producer_ability=aid,slot='Train'+str(slot),kind='legacy_reinforcement_page'))

    # Existing AP train/morph/build slots retain their original charge, prices
    # and times. A private upgrade redirects final produced units per player.
    redirect=upgrade('AP_SH_ProductProductionRedirect','Stukov Production','斯托科夫生产线')
    old_to_source={r['existing_ap_id']:r['source_unit'] for r in UNIT_ROWS.values() if r.get('existing_ap_id')}
    old_to_source.update({'AP_SISCV':'InfestedSCV','AP_SIBarracks':'SIBarracks','AP_SIFactory':'SIFactory','AP_SIStarport':'SIStarport'})
    old_to_source['AP_StukovInfestedSiegeTankUprooted']='StukovInfestedSiegeTankUprooted'
    redirect_rows=[]
    for abil,node in PA.items():
        for info in node.findall('InfoArray'):
            targets=[(u,'value',i) for i,u in enumerate(info.findall('Unit'))]
            if info.get('Unit'):targets.append((info,'Unit',None))
            for target,attr,unit_index in targets:
                old=target.get(attr)
                if old not in old_to_source:continue
                source=old_to_source[old];new=UNIT_ROWS[BY_SOURCE[source]]['unit_id'] if source in BY_SOURCE else 'AP_SH_'+source
                slot=info.get('index','0')
                field='InfoArray['+slot+'].Unit'+('['+str(unit_index)+']' if unit_index is not None else '')
                E.SubElement(redirect,'EffectArray',Operation='Set',Reference='Abil,'+abil+','+field,Value=new)
                redirect_rows.append(dict(ability=abil,slot=slot,field=field,old_unit=old,native_unit=new,retained_time=info.get('Time'),retained_resources=[dict(x.attrib) for x in info.findall('Resource')]))
                if source in BY_SOURCE and source!='InfestedSCV':
                    patched=patch_abil(abil)
                    pin=next(x for x in patched.findall('InfoArray') if x.get('index','0')==slot)
                    b=pin.find('Button')
                    if b is not None:gate_button(b,source,b.get('Requirements'),legacy=True)
    # Preserve the existing final unit costs on reused commodity identities.
    for old,source in old_to_source.items():
        if old not in PU:continue
        unit=patch_unit('AP_SH_'+source)
        if not any(x.get('value')==old for x in unit.findall('TechAliasArray')):E.SubElement(unit,'TechAliasArray',value=old)
        for old_cost in PU[old].findall('CostResource'):
            same=next((x for x in unit.findall('CostResource') if x.get('index')==old_cost.get('index')),None)
            if same is not None:unit.remove(same)
            unit.append(deepcopy(old_cost))

    for uid in ('AP_SH_EndlessHordeStrain','AP_SH_BattleReady','AP_SH_StrandEfficiency'):
        add('Upgrade',deepcopy(UP[uid]))
    economy=adapt_economy(documents,U,A,PU,PA,patch_unit,patch_abil,redirect,gate_button)
    (OUT/'economy-adaptation.json').write_text(json.dumps(economy,ensure_ascii=False,indent=2)+'\n','utf-8')

    # Donor bases may retain their egg/order, but every SCV hatch completes as
    # the established AP worker. Its native AP cocoon/order stays unchanged.
    worker_hatch=patch_abil('AP_SH_MorphtoInfestedUnit')
    worker_hatch.find("InfoArray[@index='Train1']/Unit").set('value','AP_SISCV')
    routes.append(dict(product=BY_SOURCE['InfestedSCV'],unit='AP_SISCV',producer_ability='AP_SIMorphtoInfestedSCV',slot='Train1',kind='existing_ap_worker'))

    # Eight source mercenary squads join the established Zerg mercenary page.
    merc=patch_abil('AP_SH_SummonInfestedMercenaries')
    merc_names=DATA['mercenaries']
    contract=count('AP_SH_CountExistingZergContracts','APRogueUnlockZergContracts','Zerg mercenary contracts','异虫佣兵契约')
    for name in merc_names:
        source=ROWS[name]['source_unit'];node=documents['Requirement'][gates[source]]
        for link in node.findall('NodeArray'):
            link.set('Link',expression('And',gates[source]+'_Contract_'+link.get('index'),[link.get('Link'),contract]))
    elite_names=[n for n in merc_names if ROWS[n].get('elite_contract')]
    elite=E.Element('CAbilTrain',id='AP_SH_ProductEliteMercenaries')
    E.SubElement(elite,'Flags',index='IgnoreUnitCost',value='1')
    for name in elite_names:
        row=ROWS[name];recipe=row['recruitment'];source=row['source_unit']
        info=E.SubElement(elite,'InfoArray',index=row['source_slot'],Time=str(recipe['seconds']),Effect='AP_MercGroundDrop')
        for resource,key in [('Minerals','minerals'),('Vespene','vespene')]:E.SubElement(info,'Resource',index=resource,value=str(recipe[key]))
        charge=E.SubElement(info,'Charge')
        for key,val in [('CountMax','1'),('CountStart','1'),('CountUse','1'),('Location','Player'),('Link','AP_SH_EliteContract_'+source)]:E.SubElement(charge,key,value=val)
        face='AP_SH_ProductRecruit_'+source
        button=E.Element('CButton',id=face)
        E.SubElement(button,'Name',value='Button/Name/'+face);E.SubElement(button,'Tooltip',value='Button/Tooltip/'+face)
        E.SubElement(button,'Icon',value=row['source_icon']);add('Button',button)
        text('Button',face,row['name']['enUS'],row['name']['zhCN'])
        for locale in strings:strings[locale]['Button/Tooltip/'+face]=row['description'][locale]
        b=E.SubElement(info,'Button',DefaultButtonFace=face);gate_button(b,source)
        E.SubElement(info,'Unit',value=row['unit_id'])
        routes.append(dict(product=name,unit=row['unit_id'],producer_ability=elite.get('id'),slot=row['source_slot'],requirement=b.get('Requirements'),kind='zerg_mercenary',squad_size=1))
        forms=[r['native_id'] for r in DATA['unit_coverage'] if r.get('product')==name and r['disposition'] in ('product','linked_form')]
        for uid in forms:
            unit=patch_unit(uid);food=unit.find('Food')
            if food is None:food=E.SubElement(unit,'Food')
            food.set('value',str(-recipe['supply']))
    add('Abil',elite);text('Abil',elite.get('id'),'Elite Infested Mercenaries','精英感染佣兵')
    for name in merc_names:
        row=ROWS[name]
        if row.get('elite_contract'):continue
        info=next(x for x in merc.findall('InfoArray') if x.get('index')==row['source_slot'])
        gate_button(info.find('Button'),row['source_unit'])
        routes.append(dict(product=name,unit=row['unit_id'],producer_ability=merc.get('id'),slot=info.get('index'),requirement=info.find('Button').get('Requirements'),kind='zerg_mercenary',squad_size=len(info.findall('Unit'))))
    merc_unit=patch_unit('AP_ZergMercenaryCompound')
    for aid in [merc.get('id'),elite.get('id'),'AP_SH_RespawnUndyingMercs','AP_SH_RespawnEnthralledMutalisks']:
        if not any(x.get('Link')==aid for x in merc_unit.findall('AbilArray')):E.SubElement(merc_unit,'AbilArray',Link=aid)
    # Preserve the existing classification switches. Only enslaved Zerg get
    # a fourth category; the classic Queen joins Brood War and infested Terrans
    # join Infested. The native player-modify effects own the new tab state.
    category_for_source = {
        'TheUndying':'Infested','InfestedFirebat':'Infested',
        'InfestedGhost':'Infested','InfestedColonistTransportNova':'Infested',
        'Ravager':'Cerberus','EnthralledInfestor':'Cerberus',
        'EnthralledMutalisk':'Cerberus','QueenMP':'BroodWar',
        'BrocktheHERC':'Infested','Adrian':'Cerberus','ZaGara':'Infested',
    }
    selected = 'AP_SH_ZergMercCompoundCerberusSelected'
    upgrade(selected,'Cerberus Mercenary Tab Selected','已选择塞伯鲁斯佣兵')
    selected_count = count(selected+'_Count',selected,'Cerberus mercenaries','塞伯鲁斯佣兵')
    selected_not = E.Element('CRequirementNot',id=selected+'_Not')
    E.SubElement(selected_not,'OperandArray',index='0',value=selected_count)
    E.SubElement(selected_not,'Tooltip',value='')
    add('Requirement',selected_not)
    selected_req = requirement('AP_SH_CerberusTabSelectedRequirement',selected_count)
    category_nodes = {'BroodWar':'AP_CountUpgradeZergMercCompoundBroodWarSelectedCompleteOnly',
                      'Infested':'AP_CountUpgradeZergMercCompoundInfestedSelectedCompleteOnly',
                      'Cerberus':selected_count}
    for category in ('BroodWar','Infested'):
        names = [n for n in merc_names if category_for_source[ROWS[n]['source_unit']]==category]
        own = expression('Or','AP_SH_'+category+'MercOwned',[unlocks[ROWS[n]['source_unit']]+'_Count' for n in names])
        new_owned = expression('And','AP_SH_'+category+'MercAvailable',[enabled,contract,own])
        old = 'AP_CountUpgradeZergMercCompound'+category+'CompleteOnly'
        show = expression('Or','AP_SH_'+category+'MercCategoryAvailable',[old,new_owned])
        requirement('AP_ZergMercCompoundCanSwitch'+category,show,
                    'AP_NotCountUpgradeZergMercCompound'+category+'SelectedCompleteOnly')
    cerb_names = [n for n in merc_names if category_for_source[ROWS[n]['source_unit']]=='Cerberus']
    own = expression('Or','AP_SH_CerberusMercOwned',[unlocks[ROWS[n]['source_unit']]+'_Count' for n in cerb_names])
    visible = expression('And','AP_SH_CerberusMercAvailable',[enabled,contract,own])
    can_select = requirement('AP_SH_CerberusMercCanSelect',visible,selected_not.get('id'))
    face = 'AP_SH_ProductCerberusMercenaries'
    button = E.Element('CButton',id=face)
    E.SubElement(button,'Name',value='Button/Name/'+face)
    E.SubElement(button,'Tooltip',value='Button/Tooltip/'+face)
    E.SubElement(button,'Icon',value=ROWS[BY_SOURCE['EnthralledInfestor']]['source_icon'])
    add('Button',button);text('Button',face,'Cerberus','塞伯鲁斯')
    strings['enUS']['Button/Tooltip/'+face]='Recruit enslaved Zerg mercenaries.'
    strings['zhCN']['Button/Tooltip/'+face]='招募被奴役的异虫佣兵。'
    effect_id = 'AP_SH_CerberusMercSelect'
    effect = E.Element('CEffectModifyPlayer',id=effect_id)
    E.SubElement(effect,'WhichPlayer',Value='Caster')
    for old in ('BroodWar','SC2','Infested'):
        E.SubElement(effect,'Upgrades',Upgrade='AP_ZergMercCompound'+old+'Selected',Count='-1')
    E.SubElement(effect,'Upgrades',Upgrade=selected,Count='1')
    add('Effect',effect)
    clear_id = 'AP_SH_CerberusMercDeselect'
    clear = E.Element('CEffectModifyPlayer',id=clear_id)
    E.SubElement(clear,'WhichPlayer',Value='Caster')
    E.SubElement(clear,'Upgrades',Upgrade=selected,Count='-1')
    add('Effect',clear)
    for old in ('BroodWar','SC2','Infested'):
        node=E.Element('CEffectSet',id='AP_ZergMercCompound'+old+'TabSet')
        E.SubElement(node,'EffectArray',index='0',value=clear_id)
        add('Effect',node)
    ability = E.Element('CAbilEffectInstant',id='AP_SH_CerberusMercTab')
    E.SubElement(ability,'Effect',index='0',value=effect_id)
    E.SubElement(ability,'CmdButtonArray',index='Execute',DefaultButtonFace=face,Requirements=can_select)
    E.SubElement(ability,'Cost',index='0')
    add('Abil',ability)
    E.SubElement(merc_unit,'AbilArray',Link=ability.get('id'))
    # Match the existing tab-not-selected behavior's inverted requirement
    # validator so its automatic first-tab selection stops in Cerberus too.
    validator = E.Element('CValidatorPlayerRequirement',id='AP_SH_NotCerberusMercTabSelected')
    E.SubElement(validator,'Value',value=selected_req)
    add('Validator',validator)
    behavior = E.Element('CBehaviorBuff',id='AP_ZergMercCompoundTabNotSelected')
    E.SubElement(behavior,'RemoveValidatorArray',index='3',value=validator.get('id'))
    add('Behavior',behavior)
    card=next(iter(merc_unit.findall('CardLayouts')))
    # Remove the former shared Stukov page when updating an existing install.
    E.SubElement(card,'LayoutButtons',Face='AP_SH_ProductMercenaryPage',Type='Submenu',
                 SubmenuCardId='SHMC',Row='1',Column='3',removed='1')
    E.SubElement(merc_unit,'CardLayouts',CardId='SHMC',removed='1')
    E.SubElement(card,'LayoutButtons',Face=face,Type='AbilCmd',
                 AbilCmd=ability.get('id')+',Execute',Row='2',Column='3')
    for index,b in enumerate(card.findall('LayoutButtons')):
        if b.get('Face') in ('AP_ZergMercCellDivisionOff','AP_ZergMercCellDivisionActive'):
            b.set('index',str(index));b.set('Row','1');b.set('Column','3')
    slots={'BroodWar':[(0,4)],'Infested':[(0,3),(0,4),(1,0),(1,1)],
           'Cerberus':[(0,0),(0,1),(0,2),(0,3)]}
    cursor=defaultdict(int)
    infested_elites=[]
    for name in merc_names:
        row=ROWS[name];source=row['source_unit'];category=category_for_source[source]
        producer=elite if row.get('elite_contract') else merc
        info=next(x for x in producer.findall('InfoArray') if x.get('index')==row['source_slot'])
        item_req=gates[source]
        show=expression('And','AP_SH_'+source+'MercTabVisible',
                        [enabled,contract,unlocks[source]+'_Count',category_nodes[category]])
        use=expression('And','AP_SH_'+source+'MercTabUsable',
                       [enabled,contract,unlocks[source]+'_Count'])
        tab_req=requirement('AP_SH_'+source+'MercTabRequirement',show,use)
        info.find('Button').set('Requirements',tab_req)
        if row.get('elite_contract') and category=='Infested':
            infested_elites.append((name,info));continue
        pos=slots[category][cursor[category]];cursor[category]+=1
        E.SubElement(card,'LayoutButtons',Face=info.find('Button').get('DefaultButtonFace'),
                     Type='AbilCmd',AbilCmd=producer.get('id')+','+row['source_slot'],
                     Requirements=tab_req,Row=str(pos[0]),Column=str(pos[1]))
        if category=='BroodWar':
            # This card is also the existing hotkey-editor grouping.
            page=next(c for c in merc_unit.findall('CardLayouts') if c.get('CardId')=='BroodWar')
            E.SubElement(page,'LayoutButtons',Face=info.find('Button').get('DefaultButtonFace'),
                         Type='AbilCmd',AbilCmd=producer.get('id')+','+row['source_slot'],
                         Requirements=tab_req,Row=str(pos[0]),Column=str(pos[1]))
    # Hidden developer heroes keep their existing stock and ownership gates.
    # Their overflow page belongs to Infested and has sticky recruitment/back.
    hero_face='AP_SH_ProductInfestedElitePage'
    hero_button=E.Element('CButton',id=hero_face)
    E.SubElement(hero_button,'Name',value='Button/Name/'+hero_face)
    E.SubElement(hero_button,'Tooltip',value='Button/Tooltip/'+hero_face)
    E.SubElement(hero_button,'Icon',value=ROWS[infested_elites[0][0]]['source_icon'])
    add('Button',hero_button);text('Button',hero_face,'Infested Heroes','被感染的英雄')
    strings['enUS']['Button/Tooltip/'+hero_face]='Recruit unlocked infested heroes.'
    strings['zhCN']['Button/Tooltip/'+hero_face]='招募已解锁的被感染英雄。'
    owned=expression('Or','AP_SH_InfestedEliteOwned',[unlocks[ROWS[n]['source_unit']]+'_Count' for n,_ in infested_elites])
    visible=expression('And','AP_SH_InfestedEliteVisible',[enabled,contract,owned,category_nodes['Infested']])
    hero_req=requirement('AP_SH_InfestedElitePageRequirement',visible)
    E.SubElement(card,'LayoutButtons',Face=hero_face,Type='Submenu',SubmenuCardId='SHME',
                 SubmenuIsSticky='1',Requirements=hero_req,Row='1',Column='2')
    page=E.SubElement(merc_unit,'CardLayouts',CardId='SHME')
    for i,(name,info) in enumerate(infested_elites):
        E.SubElement(page,'LayoutButtons',Face=info.find('Button').get('DefaultButtonFace'),
                     Type='AbilCmd',AbilCmd=elite.get('id')+','+ROWS[name]['source_slot'],Row='0',Column=str(i))
    E.SubElement(page,'LayoutButtons',Face='Cancel',Type='CancelSubmenu',Row='2',Column='4')
    # The Stukov SCV can build the donor compound even on Terran maps. Give it
    # the same player-scoped elite ability so its shared one-use stock cannot
    # be duplicated by constructing a second mercenary facility.
    source_compound=patch_unit('AP_SH_InfestedMercCompound')
    E.SubElement(source_compound,'AbilArray',Link=elite.get('id'))
    elite_face='AP_SH_ProductEliteMercenaryPage'
    btn=E.Element('CButton',id=elite_face);E.SubElement(btn,'Name',value='Button/Name/'+elite_face)
    E.SubElement(btn,'Icon',value=ROWS[elite_names[0]]['source_icon']);add('Button',btn)
    text('Button',elite_face,'Elite Infested Mercenaries','精英感染佣兵')
    elite_visible=expression('And','AP_SH_EliteMercenaryPageVisible',[enabled,expression('Or','AP_SH_AnyEliteMercUnlocked',[unlocks[ROWS[n]['source_unit']]+'_Count' for n in elite_names])])
    elite_req=requirement('AP_SH_EliteMercenaryPageRequirement',elite_visible)
    card=next(iter(source_compound.findall('CardLayouts')))
    occupied={(b.get('Row'),b.get('Column')) for b in card.findall('LayoutButtons')}
    pos=next((p for p in [('2','4'),('2','3'),('2','2'),('1','4'),('1','3'),('2','1')] if p not in occupied),None)
    if pos is None:raise ValueError('No source mercenary elite page slot')
    E.SubElement(card,'LayoutButtons',Face=elite_face,Type='Submenu',SubmenuCardId='SHEL',Requirements=elite_req,Row=pos[0],Column=pos[1])
    page=E.SubElement(source_compound,'CardLayouts',CardId='SHEL')
    for i,name in enumerate(elite_names):
        row=ROWS[name]
        E.SubElement(page,'LayoutButtons',Face='AP_SH_ProductRecruit_'+row['source_unit'],Type='AbilCmd',AbilCmd=elite.get('id')+','+row['source_slot'],Row='0',Column=str(i))
    E.SubElement(page,'LayoutButtons',Face='Cancel',Type='CancelSubmenu',Row='2',Column='4')

    # The shop grants research directly; prevent an unbought second native path.
    for aid,node in A.items():
        if node.tag!='CAbilResearch':continue
        n=patch_abil(aid)
        for info in n.findall('InfoArray'):
            b=info.find('Button')
            if b is not None:b.set('Requirements',never_req)

    # Infrastructure becomes available with any associated purchased army type.
    all_units=[n for n,r in UNIT_ROWS.items() if r['kind'] in ('unit','worker','defense','mercenary')]
    groups={
        'SICommandCenter':list(UNIT_ROWS),'SIRefinery':list(UNIT_ROWS),
        'SIBarracks':['InfestedMarineStukov','InfestedReaper','InfestedMarauder','InfestedHERC'],
        'SIFactory':['InfestedVulture','InfestedDiamondback','InfestedGoliath','StukovInfestedSiegeTank','InfestedThor','InfestedAbomination','ScourgeNest'],
        'SIStarport':['NovaInfestedBanshee','InfestedLiberator','InfestedRaven','InfestedBattlecruiser'],
        'SIEngineeringBay':['SICivilianStructure','SIInfestedBunker','SIMissileTurret','InfestedPerditionTurret'],
        'SIArmory':['InfestedGoliath','StukovInfestedSiegeTank','InfestedThor','InfestedBattlecruiser'],
        'InfestedFusionCore':['InfestedBattlecruiser'],
        'SICivilianStructure':['StukovCivilian'],
        'SITechLab':['InfestedReaper','InfestedMarauder','InfestedGoliath','InfestedDiamondback','StukovInfestedSiegeTank','InfestedThor','NovaInfestedBanshee','InfestedRaven','InfestedBattlecruiser'],
        # The imported compound remains private data. The existing Zerg
        # contract structure is the sole player recruitment producer.
        'InfestedMercCompound':[],
        'NydusNetworkStukov':[r['source_unit'] for r in UNIT_ROWS.values() if r['kind'] in ('unit','worker','mercenary')],
        # Preserve complete donor intrinsic build/morph loadouts. These derived
        # defense unlocks do not grant the corresponding mercenary contract.
        'ScourgeNest':['InfestedGoliath'],
        'InfestedPerditionTurret':['InfestedFirebat'],
    }
    associated={}
    for source,dependencies in groups.items():
        names=[source,*dependencies]
        names=[BY_SOURCE.get(x,x) for x in names]
        associated[source]=list(dict.fromkeys(n for n in names if n in ROWS))
    associated['SIBarracks']=list(dict.fromkeys([*associated['SIBarracks'],*associated['SIFactory'],*associated['SIStarport'],*associated['SITechLab']]))
    # Shared infrastructure must not require its own optional shop card.
    for source in ['SIEngineeringBay','SIArmory']:
        associated[source]=list(dict.fromkeys([*associated[source],*(n for n,r in ROWS.items() if r['kind']=='progressive_technology')]))

    galaxy=['// Hand-authored generator output: product purchases and native production gates.',
        'int[16]['+str(COUNT)+'] g_apshProductCounts;',
        'bool g_apshProductsInitialized = false;',
        'void APSH_ProductSetLevel(int player, string id, int level) {',
        '    TechTreeUpgradeAddLevel(player, id, level - TechTreeUpgradeCount(player, id, c_techCountCompleteOnly));','}']
    merc_indices=[INDEX[name] for name in merc_names]
    galaxy+=['bool APSH_ProductHasMercenaryFavor(int player) {',
        '    if (player < 0 || player >= 16 || TechTreeUpgradeCount(player, "AP_SH_ProductsEnabled", c_techCountCompleteOnly) == 0 || !APRG_HasProgression(APRG_PROGRESSION_ZERG_CONTRACTS)) { return false; }',
        '    return '+' || '.join('g_apshProductCounts[player]['+str(i)+'] > 0' for i in merc_indices)+';', '}',
        'int APSH_ProductMercenaryFavor(int player, unit contractBuilding) {',
        '    point p;', '    unitgroup created;', '    unit u;', '    int i;', '    int spawned;',
        '    spawned = 0;',
        '    if (!APSH_ProductHasMercenaryFavor(player) || contractBuilding == null || !UnitIsAlive(contractBuilding) || UnitGetOwner(contractBuilding) != player) { return 0; }']
    for name in merc_names:
        row=ROWS[name];producer=elite if row.get('elite_contract') else merc
        info=next(x for x in producer.findall('InfoArray') if x.get('index')==row['source_slot'])
        squad={}
        for unit in info.findall('Unit'):
            uid=unit.get('value')
            if uid:squad[uid]=squad.get(uid,0)+1
        if not squad:raise ValueError('Empty real mercenary squad: '+name)
        galaxy+=['    if (g_apshProductCounts[player]['+str(INDEX[name])+'] > 0) {',
            '        p = APRG_FindGroundPointNear(UnitGetPosition(contractBuilding), 3.0, 8.0);',
            '        if (p == null) { p = APRG_PlayerSafeSpawnPoint(player, UnitGetPosition(contractBuilding)); }',
            '        if (p != null) {']
        for uid,quantity in squad.items():
            galaxy+=['            created = APRG_CreatePlayerUnitsAtPoint('+str(quantity)+', "'+uid+'", player, p, 0.0);',
                '            i = UnitGroupCount(created, c_unitCountAlive);', '            while (i > 0) {',
                '                u = UnitGroupUnitFromEnd(created, i);',
                '                if (u != null) { APRG_StripVoidEntityBehavior(u); UnitSetState(u, c_unitStateUsingSupply, false); spawned = spawned + 1; }',
                '                i = i - 1;', '            }']
        galaxy+=['        }','    }']
    galaxy+=['    return spawned;','}']
    from protocol_v7 import galaxy_parser_lines
    galaxy+=galaxy_parser_lines(COUNT,[INDEX[n] for n,r in ROWS.items() if r.get('retired_production')])
    galaxy+=['    player = PlayerGroupNextPlayer(lib5BD4895D_gv_aP_Core_affectedPlayers, -1);','    while (player >= 0) {']
    galaxy+=['        if (enabled) { APSH_ProductSetLevel(player, "'+enabled_id+'", 1); APSH_ProductSetLevel(player, "AP_SH_ProductProductionRedirect", 1); }',
             '        else { APSH_ProductSetLevel(player, "'+enabled_id+'", 0); APSH_ProductSetLevel(player, "AP_SH_ProductProductionRedirect", 0); }']
    for name in ORDER:
        row=ROWS[name];i=INDEX[name]
        galaxy+=['        level = MinI('+str(row['max_level'])+', values['+str(i)+']);','        g_apshProductCounts[player]['+str(i)+'] = level;']
        if name in UNIT_ROWS:
            source=row['source_unit']
            if source in associated:
                galaxy+=['        derived = level;']
                galaxy+=['        derived = MaxI(derived, values['+str(INDEX[n])+']);' for n in associated[source] if n!=name]
                galaxy+=['        level = MinI(1, derived);']
            galaxy+=['        APSH_ProductSetLevel(player, "'+unlocks[source]+'", level);']
            forms=[r['native_id'] for r in DATA['unit_coverage'] if r.get('product')==name and r['disposition'] in ('product','linked_form')]
            if source=='StukovInfestedSiegeTank':forms+=['AP_SH_StukovInfestedSiegeTankUprooted']
            allow='level > 0'
            if source in ('InfestedThor','StukovInfestedSiegeTank'):
                strain='InfestedThorMorph' if source=='InfestedThor' else 'InfestedTankMorph'
                allow+=' || values['+str(INDEX['stukov_heart::upgrade::'+strain])+'] > 0'
            if source=='StukovCivilian':allow+=' || values['+str(INDEX[BY_SOURCE['SICivilianStructure']])+'] > 0'
            if source=='InfestedMarineStukov':allow+=' || values['+str(INDEX['stukov_heart::upgrade::colonist_compound'])+'] >= 2'
            if source=='InfestedFirebat':allow+=' || values['+str(INDEX[BY_SOURCE['InfestedPerditionTurret']])+'] > 0'
            for uid in dict.fromkeys(forms or [row['unit_id']]):galaxy+=['        TechTreeUnitAllow(player, "'+uid+'", '+allow+');']
            if row.get('starting_loadout'):
                galaxy+=['        TechTreeUnitAllow(player, "AP_SH_InfestedSCV", false);']
        for tier,uid in enumerate(row.get('native_upgrades',[]),1):
            if row.get('upgrade_mode')=='cumulative_tiers':
                galaxy+=['        if (level >= '+str(tier)+') { APSH_ProductSetLevel(player, "'+uid+'", 1); } else { APSH_ProductSetLevel(player, "'+uid+'", 0); }']
            else:galaxy+=['        APSH_ProductSetLevel(player, "'+uid+'", level);']
    # Reallow infrastructure alternate forms based on the derived gate, not only
    # the optional explicit facility purchase.
    for source in associated:
        for row in DATA['unit_coverage']:
            if row.get('product')==BY_SOURCE[source] and row['disposition']=='linked_form':galaxy+=['        TechTreeUnitAllow(player, "'+row['native_id']+'", TechTreeUpgradeCount(player, "'+unlocks[source]+'", c_techCountCompleteOnly) > 0);']
    galaxy+=['        player = PlayerGroupNextPlayer(lib5BD4895D_gv_aP_Core_affectedPlayers, player);','    }','    return true;','}',
        'void APSH_ProductsInit() {','    trigger config;','    if (g_apshProductsInitialized) { return; }','    g_apshProductsInitialized = true;',
        '    config = TriggerCreate("APSH_ProductsConfig_Func");','    TriggerAddEventChatMessage(config, c_playerAny, "?SlayStukovHeartProducts", false);','}']
    (OUT/'APStukovHeartProducts.galaxy').write_text('\n'.join(galaxy)+'\n','utf-8')
    # Legacy AP catalogs are authored as narrow patches. Their current balance,
    # abilities and other extension pages must survive installation unchanged.
    for uid,node in list(documents['Unit'].items()):
        if uid.startswith('AP_SH_'):continue
        narrow=E.Element(node.tag,**dict(node.attrib))
        for child in node.findall('AbilArray'):
            if child.get('Link','').startswith('AP_SH_') or (uid=='AP_SISCV' and child.get('Link')=='APRogueBuildMercenaryContracts'):narrow.append(deepcopy(child))
        for card in node.findall('CardLayouts'):
            if uid=='AP_SISCV' or card.get('CardId','').startswith(('SHP','SHM')):
                narrow.append(deepcopy(card));continue
            retained=[deepcopy(b) for b in card.findall('LayoutButtons') if b.get('Face','').startswith('AP_SH_Product') or (uid=='AP_ZergMercenaryCompound' and (b.get('Face','').startswith('AP_SH_') or b.get('Face') in ('AP_ZergMercCellDivisionOff','AP_ZergMercCellDivisionActive')))]
            if retained:
                c=E.SubElement(narrow,'CardLayouts',**dict(card.attrib));c.extend(retained)
        documents['Unit'][uid]=narrow
    for uid,node in list(documents['Abil'].items()):
        if uid.startswith('AP_SH_'):continue
        narrow=E.Element(node.tag,**dict(node.attrib))
        for info in node.findall('InfoArray'):
            button=info.find('Button')
            if button is not None and button.get('Requirements','').startswith('AP_SH_Product'):
                copy_info=E.SubElement(narrow,'InfoArray',index=info.get('index','0'))
                E.SubElement(copy_info,'Button',Requirements=button.get('Requirements'),State='Available')
        documents['Abil'][uid]=narrow
    # One gameplay description feeds launcher cards, unit hovers and production
    # buttons. Keep these presentation-only patches narrow on legacy AP units.
    for name,row in UNIT_ROWS.items():
        native_id=row['unit_id']
        unit_ids=[native_id]
        if row.get('starting_loadout'):unit_ids.append('AP_SH_'+row['source_unit'])
        alias=row.get('existing_ap_id')
        if alias in PU or alias in U:unit_ids.append(alias)
        for uid in dict.fromkeys(unit_ids):
            node=documents['Unit'].get(uid)
            if node is None:
                node=add('Unit',E.Element('CUnit',id=uid))
            description=node.find('Description')
            if description is None:description=E.SubElement(node,'Description')
            key='Unit/Tooltip/'+uid
            description.set('value',key)
            for locale in strings:strings[locale][key]=row['description'][locale]
        button_ids=['AP_SH_'+row['source_unit']]
        if row.get('source_button'):button_ids.append('AP_SH_'+row['source_button'])
        if row.get('source_ability') and row.get('source_slot'):
            ability=A.get('AP_SH_'+row['source_ability'])
            if ability is not None:
                source_info=ability.find("InfoArray[@index='"+row['source_slot']+"']/Button")
                if source_info is not None:button_ids.append(source_info.get('DefaultButtonFace',''))
        for uid in dict.fromkeys(button_ids):
            if uid not in NB:continue
            button=documents['Button'].get(uid)
            if button is None:button=add('Button',E.Element('CButton',id=uid))
            tip=button.find('Tooltip')
            if tip is None:tip=E.SubElement(button,'Tooltip')
            key='Button/Tooltip/'+uid
            tip.set('value',key)
            for locale in strings:strings[locale][key]=row['description'][locale]
    # Production patches do not own native/compatibility behavior wiring.
    # Reintroducing a donor buff here can duplicate its compatibility adapter.
    for node in documents['Unit'].values():
        for child in list(node.findall('BehaviorArray')):node.remove(child)
    for family,nodes in documents.items():save_xml('Product'+family+'Data.xml',list(nodes.values()))
    for locale,entries in strings.items():
        folder=OUT/(locale+'.SC2Data/LocalizedData');folder.mkdir(parents=True,exist_ok=True)
        (folder/'GameStrings.txt').write_text(''.join(k+'='+v+'\n' for k,v in entries.items()),'utf-8')
        (folder/'ObjectStrings.txt').write_text(''.join(k+'='+v+'\n' for k,v in entries.items() if '/Name/' in k or '/EditorPrefix/' in k),'utf-8')
    (OUT/'strings.json').write_text(json.dumps(strings,ensure_ascii=False,indent=2)+'\n','utf-8')
    ap_units={'Aberration':(2005,5),'Infested Marine':(2016,15),'Infested Bunker':(2017,16),
              'Infested Siege Tank':(2020,19),'Infested Diamondback':(2021,20),'Infested Banshee':(2022,21),
              'Infested Liberator':(2023,22),'Infested Missile Turret':(2024,23)}
    manifest=dict(schema_version=1,protocol='?SlayStukovHeartProducts '+str(VERSION)+' <'+str(COUNT)+' base4 digits>',protocol_version=VERSION,protocol_count=COUNT,init='APSH_ProductsInit',
        script='Scripts/APStukovHeartProducts',unit_gates=unlocks,associated_infrastructure=associated,routes=routes,availability_policy=DATA.get('availability_policy',{}),
        production_redirect=redirect_rows,existing_mercenary_structure='AP_ZergMercenaryCompound',
        economy_adaptation='economy-adaptation.json',
        existing_item_bitfields=[dict(product=name,code=code,item_type='ZergItemType.Unit',flag_word=6,number=number,bit=1<<number,
            protocol_index=INDEX[name],private_upgrade=unlocks[ROWS[name]['source_unit']],source_unit=ROWS[name]['source_unit'],native_unit=ROWS[name]['unit_id']) for name,(code,number) in ap_units.items()],
        protocol_rows=[dict(index=INDEX[n],product=n,max_level=r['max_level'],unit=r.get('unit_id'),private_upgrade=unlocks.get(r.get('source_unit')) if n in UNIT_ROWS else None,native_upgrades=r.get('native_upgrades',[]),upgrade_mode=r.get('upgrade_mode','level')) for n,r in ROWS.items()],
        source_hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [NATIVE/'AP_SH_UnitData.xml',NATIVE/'AP_SH_AbilData.xml',NATIVE/'AP_SH_UpgradeData.xml',NATIVE/'AP_SH_ButtonData.xml',PLAYER/'UnitData.xml',PLAYER/'AbilData.xml',HERE/'products.json']},
        operation='merge full matching typed IDs before including new catalogs; never duplicate the same typed ID in two catalogs')
    (OUT/'native-products-interface.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n','utf-8')
    from production_repairs import apply as apply_production_repairs
    apply_production_repairs(HERE, allow_formal=True)
    from production_v6 import apply as apply_production_v6
    apply_production_v6(HERE, allow_formal=True)
    from production_v7 import apply as apply_production_v7
    apply_production_v7(HERE, allow_formal=True)
    from scv_v7 import apply as apply_scv_v7
    apply_scv_v7(HERE.parent, PLAYER.parents[1], allow_formal=True)
    from infrastructure_v8 import apply as apply_infrastructure_v8
    apply_infrastructure_v8(HERE, allow_formal=True)
    from construction_bridge_v8 import apply as apply_construction_bridge_v8
    apply_construction_bridge_v8(HERE.parent, allow_formal=True)
    from retire_elite_products import apply as apply_elite_retirement
    apply_elite_retirement(HERE)
    print(json.dumps({'catalog_nodes':{k:len(v) for k,v in documents.items()},'routes':len(routes),'redirects':len(redirect_rows),'unit_gates':len(unlocks)}))


if __name__=='__main__':build()
