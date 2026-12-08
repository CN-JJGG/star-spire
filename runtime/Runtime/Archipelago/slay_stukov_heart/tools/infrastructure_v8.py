"""Bounded V8 construction permission closure; candidate-only by default.

The product protocol is an ownership vector, not a recursive facility vector.
Resolve the prerequisite graph before generating raw-values expressions.
No game, Editor, API, save, shop pool, prices, production times or stats touched.
"""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import re
from lxml import etree as E

R=Path(r'C:/Program Files (x86)/StarCraft II')
FORMAL=R/'Slay the StarCraft v1.3.0/Payload/slay_stukov_heart'
PLAYER=R/'Mods/ArchipelagoPlayer.SC2Mod/Base.SC2Data/GameData'

def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def field(n,k,default=None):
    if n is None:return default
    c=n.find(k)
    return n.get(k,c.get('value',default) if c is not None else default)
def slot(v):return str(int(v[5:])-1) if v.startswith(('Train','Build')) and v[5:].isdigit() else v
def overlay(base,patch):
    result=deepcopy(base);result.attrib.update(patch.attrib)
    for child in patch:
        if not isinstance(child.tag,str):continue
        choices=result.findall(child.tag);idx=child.get('index')
        if idx is not None:old=next((n for n in choices if slot(n.get('index',''))==slot(idx)),None)
        elif child.tag in ('AbilArray','TechAliasArray','BehaviorArray','OperandArray','Unit'):
            old=next((n for n in choices if dict(n.attrib)==dict(child.attrib)),None)
        else:old=next(iter(choices),None)
        if old is None:result.append(deepcopy(child))
        else:
            position=list(result).index(old);result.remove(old);result.insert(position,overlay(old,child))
    return result
def merged(paths):
    result={}
    for p in paths:
        if not Path(p).is_file():continue
        for n in E.parse(str(p)).getroot():
            if isinstance(n.tag,str) and n.get('id'):
                uid=n.get('id');result[uid]=overlay(result[uid],n) if uid in result else deepcopy(n)
    return result
def descendants(uid,table):
    result=set()
    def visit(link):
        if not link or re.fullmatch(r'-?\d+',link) or link in result:return
        assert link in table,'Unresolved requirement '+link
        result.add(link)
        for n in table[link].findall('OperandArray'):visit(n.get('value'))
    visit(uid);return result
def requirement_roots(req):
    return {n.get('index'):n.get('Link','') for n in req.findall('NodeArray')}
def tables(module):
    native=module/'native/Base.SC2Data/GameData'
    if not native.is_dir():native=FORMAL/'native/Base.SC2Data/GameData'
    integration=module/'integration'
    req=merged([*sorted((R/'StarCraftIIAgent/DataEditorXML').glob('* Requirement Nodes.txt')),
                PLAYER/'RequirementNodeData.xml',native/'AP_SH_RequirementNodeData.xml',
                PLAYER/'RequirementData.xml',native/'AP_SH_RequirementData.xml',
                integration/'ProductRequirementData.xml'])
    units=merged([PLAYER/'UnitData.xml',native/'AP_SH_UnitData.xml',integration/'ProductUnitData.xml'])
    abilities=merged([PLAYER/'AbilData.xml',native/'AP_SH_AbilData.xml',integration/'ProductAbilData.xml'])
    return units,abilities,req

def plan(module):
    module=Path(module);data=load(module/'products.json');interface=load(module/'integration/native-products-interface.json')
    rows=data['items'];order=data['protocol_order'];index={n:i for i,n in enumerate(order)}
    unitrows={n:r for n,r in rows.items() if r['kind'] in ('unit','worker','building','defense','mercenary')}
    bysource={r['source_unit']:n for n,r in unitrows.items()}
    associated={source:set(names) for source,names in interface['associated_infrastructure'].items()}
    # The progressive compound card must also permit constructing its subject.
    associated['SICivilianStructure'].add('stukov_heart::upgrade::colonist_compound')
    units,abilities,req=tables(module)
    aliases={}
    def unit_aliases(uid,seen=()):
        if uid not in units or uid in seen:return set()
        node=units[uid]
        return {uid,*[n.get('value') for n in node.findall('TechAliasArray')]}|unit_aliases(node.get('parent'),(*seen,uid))
    for name,row in unitrows.items():
        if row.get('automatic_infrastructure') and not row.get('retired_production'):
            uid=row['unit_id']
            for alias in unit_aliases(uid):aliases.setdefault(alias,set()).add(row['source_unit'])
    for coverage in data['unit_coverage']:
        name=coverage.get('product')
        if name in unitrows and unitrows[name].get('automatic_infrastructure') and not unitrows[name].get('retired_production'):
            for alias in unit_aliases(coverage['native_id']):aliases.setdefault(alias,set()).add(unitrows[name]['source_unit'])
    edges=[]
    for route in interface['routes']:
        aid=route['producer_ability'];ability=abilities.get(aid)
        if ability is None:continue
        info=next((n for n in ability.findall('InfoArray') if slot(n.get('index',''))==slot(route['slot'])),None)
        if info is None:continue
        rid=field(info.find('Button'),'Requirements');requirement=req.get(rid)
        if requirement is None:continue
        use=requirement_roots(requirement).get('Use','')
        for uid in sorted(descendants(use,req)):
            n=req[uid];count=n.find('Count')
            if n.tag!='CRequirementCountUnit' or count is None or count.get('State') not in ('CompleteOnly','CompleteOnlyAtUnit'):continue
            for facility in sorted(aliases.get(count.get('Link'),())):
                if bysource[facility]==route['product']:continue
                associated[facility].add(route['product'])
                edges.append(dict(facility=facility,product=route['product'],ability=aid,slot=route['slot'],requirement=rid,node=uid,count=dict(count.attrib)))
    direct={s:set(n) for s,n in associated.items()}
    # Fixed point includes all parent facilities and their dependent products;
    # iteration uses source identity, never source_unit as a native catalog ID.
    changed=True
    while changed:
        changed=False
        for source,names in associated.items():
            additions=set()
            for name in names:
                child=unitrows.get(name,{}).get('source_unit')
                if child in associated:additions.update(associated[child])
            if not additions.issubset(names):names.update(additions);changed=True
    associated={s:sorted(n,key=index.__getitem__) for s,n in associated.items()}
    return dict(data=data,interface=interface,units=units,abilities=abilities,requirements=req,
                associated=associated,direct={s:sorted(n,key=index.__getitem__) for s,n in direct.items()},edges=edges)

def rewrite_script(text,model):
    index={n:i for i,n in enumerate(model['data']['protocol_order'])};rows=model['data']['items']
    bysource={r['source_unit']:n for n,r in rows.items() if 'source_unit' in r and r['kind'] in ('unit','worker','building','defense','mercenary')}
    changes=[]
    for source,names in model['associated'].items():
        name=bysource[source];i=index[name]
        pattern=r'(        g_apshProductCounts\[player\]\['+str(i)+r'\] = level;\n)(.*?)(        APSH_ProductSetLevel\(player, "AP_SH_ProductUnlock_'+re.escape(source)+r'", level\);)'
        match=re.search(pattern,text,re.S);assert match,'Missing product block '+source
        old=match.group(2)
        assert not old or re.fullmatch(r'        derived = level;\n(?:        derived = MaxI\(derived, values\[\d+\]\);\n)*        level = MinI\(1, derived\);\n',old),'Unexpected product block '+source
        generated='        derived = level;\n'+''.join('        derived = MaxI(derived, values['+str(index[n])+']);\n' for n in names if n!=name)+'        level = MinI(1, derived);\n'
        if old!=generated:changes.append(dict(source=source,index=i,old_sources=[int(v) for v in re.findall(r'values\[(\d+)\]',old)],sources=[index[n] for n in names]))
        text=text[:match.start(2)]+generated+text[match.end(2):]
    return text,changes

def apply(payload_or_module,allow_formal=False):
    supplied=Path(payload_or_module).resolve();module=supplied/'slay_stukov_heart' if (supplied/'slay_stukov_heart').is_dir() else supplied
    assert allow_formal or module!=FORMAL.resolve(),'Use an isolated candidate'
    model=plan(module);path=module/'integration/APStukovHeartProducts.galaxy';old=path.read_text('utf-8-sig')
    script,changes=rewrite_script(old,model);path.write_text(script,'utf-8')
    interface=model['interface'];interface['associated_infrastructure']=model['associated']
    (module/'integration/native-products-interface.json').write_text(json.dumps(interface,ensure_ascii=False,indent=2)+'\n','utf-8')
    # Keep the reviewed policy in metadata; defense remains a purchased defense.
    for source,names in model['associated'].items():
        name=next(n for n,r in model['data']['items'].items() if r.get('source_unit')==source and r['kind'] in ('building','defense'))
        model['data']['items'][name]['auto_unlock_from']=[n for n in names if n!=name]
    (module/'products.json').write_text(json.dumps(model['data'],ensure_ascii=False,indent=2)+'\n','utf-8')
    evidence_path=module/'integration/infrastructure-v8-evidence.json'
    previous=load(evidence_path) if evidence_path.is_file() else {}
    evidence=dict(status='source fixed',operation='Resolve ownership-to-infrastructure fixed point; preserve native physical Use requirements',
                  changes=changes or previous.get('changes',[]),prerequisite_edges=model['edges'],associated=model['associated'],
                  script_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),editor_accepted=False,packaged_runtime_passed=False,game_api_used=False)
    evidence_path.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n','utf-8')
    return evidence

if __name__=='__main__':
    import sys
    print(json.dumps(apply(Path(sys.argv[1])),ensure_ascii=False,indent=2))
