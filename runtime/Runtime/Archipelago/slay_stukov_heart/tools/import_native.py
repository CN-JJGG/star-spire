"""Deterministic isolated Heart of the Stukov catalog/resource import.

No installation, trigger registration, Bank or generated Galaxy writes.
"""
from __future__ import annotations
import argparse, copy, hashlib, json, os, re, sys
from functools import lru_cache
from collections import Counter, defaultdict
from pathlib import Path
from lxml import etree as E

ROOT = Path(__file__).resolve().parents[4]
MODULE = Path(__file__).resolve().parents[1]
DONOR = ROOT / '星际尖塔工作区/斯托科夫之心(最终优化版之版中版中版)/Mods/HeartoftheStukovBase.SC2Mod'
NATIVE = MODULE / 'native'
EVIDENCE = NATIVE / 'evidence'
AGENT = ROOT / 'StarCraftIIAgent'
PREFIX = 'AP_SH_'
MERGE_ALIAS_FIXES=[]
EXCLUDE = {'CGame','CGameUI','CCampaign','CCharacter','CMap','CObjective','CLocation','CArmyCategory','CArmyUnit','CUser'}
ASSET_EXTS = {'.m3','.m3a','.dds','.ogg','.wav','.mp3','.tga','.png','.jpg','.ttf','.otf','.sc2layout'}

def family(tag):
    for f in ('Accumulator','AttachMethod','TargetFind','TargetSort','ScoreResult','ScoreValue','Soundtrack','DataCollection','Preload','Alert','Camera','Abil','Actor','Behavior','Button','Effect','Model','Mover','Sound','Unit','Upgrade','Validator','Weapon','HeroAbil','Texture','Turret','Footprint','Race','Skin','Light','TacCooldown','Tactical'):
        if tag.startswith('C'+f): return f
    if tag.startswith('CRequirement'): return 'Requirement' if tag == 'CRequirement' else 'RequirementNode'
    return tag[1:]

def atom(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = data.encode('utf-8') if isinstance(data,str) else data
    if path.exists() and path.read_bytes() == data: return
    if path.exists():
        before = EVIDENCE / 'before' / path.relative_to(MODULE)
        before.parent.mkdir(parents=True, exist_ok=True)
        if not before.exists(): before.write_bytes(path.read_bytes())
    tmp = path.with_name(path.name+'.import.tmp')
    tmp.write_bytes(data)
    os.replace(tmp,path)

def dump(path, data): atom(path, json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def sha(data): return hashlib.sha256(data).hexdigest()

def catalog(mod):
    rows={}
    for p in sorted((mod/'Base.SC2Data/GameData').glob('*.xml')):
        for x in E.parse(str(p)).getroot():
            if isinstance(x.tag,str) and x.get('id'):
                rows[(family(x.tag),x.get('id'))]=(x,p)
    return rows

def strings(locale):
    result={}
    official=EVIDENCE/'official'
    official_files=list(official.glob(f'**/{locale}.SC2Data/LocalizedData/*Strings.txt'))
    for p in official_files+list((DONOR/f'{locale}.SC2Data/LocalizedData').glob('*.txt')):
        if p.name not in {'GameStrings.txt','ObjectStrings.txt','GameHotkeys.txt'}: continue
        for line in p.read_text('utf-8-sig').splitlines():
            if '=' in line:
                k,v=line.split('=',1); result[k]=v
    return result

def rewrite_data_references(text, maps):
    """Namespace every typed reference inside a dynamic text expression.

    A reference can follow arithmetic, be the second operand, or start with a
    digit (330mmBarrageCannons). Never rewrite prose, field paths, precision,
    player context, or the expression itself.
    """
    def expression(match):
        value=match.group(3)
        value=re.sub(r'\b([A-Za-z]+)(\s*,\s*)([A-Za-z0-9_]+)(\s*,)',
            lambda m:m.group(1)+m.group(2)+maps.get(m.group(1),{}).get(m.group(3),m.group(3))+m.group(4),value)
        macro_families={'BehaviorStackCount':'Behavior','UpgradeEffectArrayValue':'Upgrade'}
        value=re.sub(r'\$(BehaviorStackCount|UpgradeEffectArrayValue):([A-Za-z0-9_]+)',
            lambda m:'$'+m.group(1)+':'+maps.get(macro_families[m.group(1)],{}).get(m.group(2),m.group(2)),value)
        return match.group(1)+match.group(2)+value+match.group(2)
    return re.sub(r'<d\b[^>]*>',lambda tag:re.sub(r'''(\b(?:ref|time)\s*=\s*)(["'])(.*?)\2''',expression,tag.group(0)),text)

def repair_locale_strings(table, locale, maps):
    """Apply reviewed same-locale text repairs without changing catalog data."""
    repairs=json.loads((MODULE/'locale-repairs.json').read_text('utf-8'))
    result=dict(table)
    for row in repairs['locales'].get(locale,[]):
        key=row['key']
        if row['mode']=='fill':
            if not result.get(key):result[key]=row['value']
        elif row['mode']=='exact':
            if result.get(key)==row['expected']:result[key]=row['value']
        elif row['mode']=='replace':
            if key in result:
                for old,new in row['replacements']:
                    result[key]=result[key].replace(old,new)
        else:raise ValueError('Unknown locale repair mode: '+row['mode'])
    return {key:rewrite_data_references(value,maps) for key,value in result.items()}

def load_report():
    return json.loads((ROOT/'星际尖塔工作区/翻译准备/1.3.0验证/斯托科夫之心检查-20261027/斯托科夫之心机读清单.json').read_text('utf-8'))

def merge(base,patch):
    """SC2 keyed array/structure merge, retaining inherited unmodified fields."""
    result=copy.deepcopy(base)
    for a,v in patch.attrib.items():
        if a not in {'id','parent','default','index','removed'}:
            for old in list(result):
                if old.tag==a:
                    MERGE_ALIAS_FIXES.append({'element':patch.tag,'object':patch.get('id'),'field':a,'source_attribute':v,'inherited_child':dict(old.attrib)})
                    result.remove(old)
        result.set(a,v)
    repeated=Counter(c.tag for c in patch if isinstance(c.tag,str))
    base_repeated=Counter(c.tag for c in result if isinstance(c.tag,str))
    for c in patch:
        if not isinstance(c.tag,str):
            if isinstance(c,E._ProcessingInstruction) and c.target=='token':
                tok=dict(re.findall(r'([A-Za-z_][A-Za-z0-9_]*)="([^"]*)"',c.text))
                for old in list(result):
                    if isinstance(old,E._ProcessingInstruction) and old.target=='token':
                        prior=dict(re.findall(r'([A-Za-z_][A-Za-z0-9_]*)="([^"]*)"',old.text))
                        if prior.get('id')==tok.get('id'):result.remove(old)
                result.append(copy.deepcopy(c))
            continue
        if c.tag in result.attrib:
            MERGE_ALIAS_FIXES.append({'element':patch.tag,'object':patch.get('id'),'field':c.tag,'source_child':dict(c.attrib),'inherited_attribute':result.get(c.tag)})
            del result.attrib[c.tag]
        matches=[n for n in result if n.tag==c.tag]
        key=c.get('index')
        if key is not None:
            exact=[n for n in matches if n.get('index')==key]
            if not exact and key.isdigit():
                implicit=[n for n in matches if n.get('index') is None]
                exact=implicit[int(key):int(key)+1]
            matches=exact
        elif c.tag in {'On','AbilArray','BehaviorArray','ValidatorArray','CombineArray','AffectedUnitArray','WeaponArray','SoundArray','EffectArray','InfoArray','CardLayouts','Macros','Aliases','OperandArray'} or repeated[c.tag]>1 or base_repeated[c.tag]>1:
            # Unindexed arrays append under SC2 semantics. Canonical scalar-array
            # keys can be overridden only when their link/value keys coincide.
            matches=[n for n in matches if dict(n.attrib)==dict(c.attrib)]
        if matches:
            old=matches[0]; pos=list(result).index(old); result.remove(old)
            if c.get('removed')!='1': result.insert(pos,merge(old,c))
        elif c.get('removed')!='1': result.append(copy.deepcopy(c))
    return result

def official_catalog(reference_only=False):
    result={}
    base=EVIDENCE/'official'
    order=['mods/core.sc2mod','mods/liberty.sc2mod','mods/swarm.sc2mod','mods/void.sc2mod','campaigns/liberty.sc2campaign','campaigns/swarm.sc2campaign','campaigns/swarmstory.sc2campaign','campaigns/void.sc2campaign','mods/novastoryassets.sc2mod']
    if reference_only:order=['mods/libertymulti.sc2mod','mods/swarmmulti.sc2mod','mods/voidmulti.sc2mod','mods/starcoop/starcoop.sc2mod','mods/missionpacks/novacampaign.sc2mod']
    for component in order:
        for p in sorted((base/component/'base.sc2data/gamedata').glob('*.xml')):
            for x in E.parse(str(p)).getroot():
                if isinstance(x.tag,str) and x.get('id'):
                    k=family(x.tag),x.get('id')
                    result[k]=(merge(result[k][0],x),p) if k in result else (copy.deepcopy(x),p)
    return result

def import_closure(rows,official,active=None):
    active=official if active is None else active
    selected={k:v for k,v in rows.items() if v[0].tag not in EXCLUDE}
    for k,(x,p) in list(selected.items()):
        if k in active:
            base=active[k][0]
            selected[k]=(merge(base,x),p)
    required={('Upgrade',v) for v in ('CerberusMines','ClusterWarheads','AdvancedWeaponryRaven')}
    story={'Adrian','AdrianBurrowed','MartintheMarine','BrocktheHERC','ZaGara','ZaGaraBurrowed','NarudEpilogue','NarudXelNaga','Hybrid','HybridChannel','HybridDestroyer','HybridDominator','MartinPlaceholder','UnknownUnit'}
    reachable={k for k in selected if k[0] in {'Upgrade','HeroAbil','Unit'}}|required
    walker=TypedRewrite({},{})
    for step in range(128):
        add=set(required)-set(selected)
        before_reachable=set(reachable)
        # Only referenced gameplay/presentation closures are expanded. Dormant
        # source campaign templates remain namespaced but cannot pull unrelated
        # commanders and their entire tech trees into this package.
        changed=True
        while changed:
            changed=False
            for k in list(reachable):
                if k not in selected:continue
                x,p=selected[k]
                for target in walker.links(x,x.tag,k[0]):
                    if target in selected and target not in reachable:reachable.add(target);changed=True
        for (f,id),(x,p) in selected.items():
            if (f,id) not in reachable:continue
            for target in walker.links(x,x.tag,f):
                if f in {'Validator','Requirement','RequirementNode'} and target[0] in {'Unit','Upgrade','Behavior','Abil'}:continue
                if f=='Actor' and target[0]=='Unit' and target[1] not in {k[1] for k in rows if k[0]=='Unit'}:continue
                private_chain=target[0] in {'Effect','Behavior','Weapon'} or target[0]=='Abil' and target[1].lower() not in {'attack','move','stop','holdfire','holdposition','movepatrol'}
                if target in official and private_chain:add.add(target)
                if target in official and target[0]=='Unit' and f in {'Effect','Abil'}:add.add(target)
                if target in official and target[0]=='Unit' and f=='Unit' and x.get('parent')==target[1] and not target[1].startswith(('MISSILE','PLACEHOLDER','ITEM')):add.add(target)
                if target in official and target not in active:add.add(target)
            if f=='Upgrade':
                for n in x.findall('EffectArray'):
                    ref=n.get('Reference','').split(',')
                    if len(ref)>1 and (ref[0],ref[1]) in official: add.add((ref[0],ref[1]))
        # Actor listeners point backwards from effects/units/behaviors. Include
        # their source listeners before rewriting IDs so visuals remain live.
        names=defaultdict(set)
        for f,id in reachable:names[f].add(id)
        for (f,id),(x,p) in {**official,**selected}.items():
            if f!='Actor' or (f,id) in reachable: continue
            if x.get('unitName') and x.get('unitName') not in names['Unit']:continue
            # GenericAttack supplies its On rows in the parent. A concrete
            # Action may only declare effectLaunch/effectAttack, so inspecting
            # local Terms alone misses the reverse gameplay -> Action edge.
            primary_action=(x.tag=='CActorAction' and any(x.get(a) in names['Effect'] for a in ('effectLaunch','effectAttack','effectHit')))
            if x.get('unitName') in names['Unit'] or primary_action or any(f!='Upgrade' and id in names[f] for n in x.iter() if isinstance(n.tag,str) for f,id in actor_terms(n.get('Terms',''))):
                if (f,id) not in selected:add.add((f,id))
                reachable.add((f,id))
        add-=set(selected)
        if not add and before_reachable==reachable: break
        for k in add:
            if k in official:selected[k]=(copy.deepcopy(official[k][0]),official[k][1]);reachable.add(k)
    global CLOSURE_REACHABLE
    CLOSURE_REACHABLE=reachable
    return selected

def actor_terms(value):
    patterns=[(r'(?:UnitBirth|UnitDeath|UnitConstruction|UnitRevive|UnitMorph|UnitTypeChange)\.([A-Za-z_][A-Za-z0-9_]*)','Unit'),(r'(?:Effect)\.([A-Za-z_][A-Za-z0-9_]*)','Effect'),(r'(?:Behavior)\.([A-Za-z_][A-Za-z0-9_]*)','Behavior'),(r'(?:Abil|AbilMorph|AbilTrain|AbilBuild|AbilTransport)\.([A-Za-z_][A-Za-z0-9_]*)','Abil'),(r'(?:WeaponStart|WeaponStop|Weapon)\.([A-Za-z_][A-Za-z0-9_]*)','Weapon'),(r'(?:Upgrade)\.([A-Za-z_][A-Za-z0-9_]*)','Upgrade'),(r'\bValidate(?:Unit|Effect|Player)\s+([A-Za-z_][A-Za-z0-9_]*)','Validator'),(r'\b(?:MorphTo|MorphFrom|IsUnit)\s+([A-Za-z_][A-Za-z0-9_]*)','Unit'),(r'Turret(?:Enable|Disable)\.([A-Za-z_][A-Za-z0-9_]*)','Turret'),(r'ProgressLevel\.([A-Za-z_][A-Za-z0-9_]*)','Actor')]
    return [(f,id) for pattern,f in patterns for id in re.findall(pattern,value)]

class TypedRewrite:
    def __init__(self,byfamily,assets):
        self.maps=byfamily;self.assets=assets
        schema=E.parse(str(AGENT/'tools/schemas/sc2-xsd/Catalog.xsd'))
        self.types={x.get('name'):x for x in schema.getroot() if isinstance(x.tag,str) and x.tag.endswith('complexType')}
        self.ns={'x':'http://www.w3.org/2001/XMLSchema'}
    @lru_cache(None)
    def shape(self,typ):
        x=self.types.get(typ)
        if x is None:return ({},{})
        fields={};attrs={}
        ext=x.find('x:complexContent/x:extension',self.ns)
        if ext is not None:
            a,b=self.shape(ext.get('base'));fields.update(a);attrs.update(b)
        scope=ext if ext is not None else x
        for a in scope.findall('x:attribute',self.ns):attrs[a.get('name')]=a.get('type','')
        for field in scope.findall('x:choice/x:element',self.ns)+scope.findall('x:sequence/x:element',self.ns):
            key=field.get('name'); t=field.get('type')
            if t:fields[key]=t
            else:
                inline=field.find('x:complexType',self.ns)
                if inline is not None:
                    fake=typ+'.'+key;self.types[fake]=inline;fields[key]=fake
        return fields,attrs
    def map(self,f,id):return self.maps.get(f,{}).get(id,id)
    def actor(self,value,send=False):
        for f,id in actor_terms(value):
            value=re.sub(r'(?<![A-Za-z0-9_])'+re.escape(id)+r'(?![A-Za-z0-9_])',self.map(f,id),value)
        if send:
            def creation(m):
                actor,payload=m.group(1),m.group(2)
                original=actor.removeprefix(PREFIX)
                tf='Sound' if original in {'SoundEmitter','SoundOneShot','SoundContinuous','Sound'} else ('Model' if original in {'Model','ModelAddition','ModelAnimationStyleOneShot','ModelAnimationStyleContinuous'} else None)
                if tf:payload=self.map(tf,payload)
                return 'Create '+self.map('Actor',actor)+' '+payload
            value=re.sub(r'\bCreate\s+([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)',creation,value)
            for cmd,f in [('ModelSwap','Model'),('Create','Actor'),('CreateCopy','Actor'),('Destroy','Actor')]:
                value=re.sub(r'\b('+cmd+r'\s+)([A-Za-z_][A-Za-z0-9_]*)',lambda m:m.group(1)+self.map(f,m.group(2)),value)
        return value
    def asset(self,value):
        norm=value.replace('\\','/').lower()
        hit=self.assets.get(norm) or self.assets.get(re.sub(r'\.tga$','.dds',norm))
        return hit[1].replace('/','\\') if hit else value
    def attr(self,n,a,value,typ,rootfamily):
        if a=='id':return self.map(rootfamily,value)
        if a=='parent':return self.map(rootfamily,value)
        if a=='Terms':return self.actor(value)
        if a=='Send':return self.actor(value,True)
        if rootfamily=='Actor' and n.tag=='On' and a=='Target' and not value.startswith(('_',':','$')):return self.map('Actor',value)
        if re.search(r'\.(?:m3a?|dds|ogg|wav|mp3|tga|png|jpg|sc2layout)$',value,re.I):return self.asset(value)
        if a=='Reference' and ',' in value:
            parts=value.split(',',2)
            if len(parts)>1:parts[1]=self.map(parts[0],parts[1])
            return ','.join(parts)
        if a=='Value' and n.tag=='EffectArray' and n.get('Reference'):
            parts=n.get('Reference').split(',',2)
            if len(parts)==3:
                field=re.split(r'\[',parts[2].split('.')[-1])[0]
                link_family={'Unit':'Unit','Weapon':'Weapon','Behavior':'Behavior','Effect':'Effect','EffectArray':'Effect','Abil':'Abil','Model':'Model','Sound':'Sound','Face':'Button','DefaultButtonFace':'Button'}.get(field)
                if link_family:return self.map(link_family,value)
        if a=='AbilCmd' or 'CAbilCmd' in typ:
            parts=value.split(',',1);parts[0]=self.map('Abil',parts[0]);return ','.join(parts)
        match=re.match(r'(?:simple_)?C([A-Za-z]+)Link(?:Array)?$',typ)
        fam=match.group(1) if match else None
        if fam and fam in self.maps:
            return ' '.join(self.map(fam,v) for v in value.split())
        # Actor references can be aliases/system refs; map only bare exact IDs.
        if 'ActorRef' in typ or 'ActorLink' in typ or 'ActorKey' in typ:return self.map('Actor',value)
        if 'ActorSiteOps' in typ:return ' '.join(self.map('Actor',part) for part in value.split())
        if 'AttachMethods' in typ:return ' '.join(self.map('AttachMethod',part) for part in value.split())
        if 'ActorCreateKey' in typ:
            parts=value.split(' ',1);parts[0]=self.map('Actor',parts[0]);return ' '.join(parts)
        if a in {'unitName','Unit','MorphUnit','AmmoUnit'}:return self.map('Unit',value)
        if a in {'attack','launch','impact','finish'}:return self.map('Effect',value)
        if a in {'model','impactModel','launchModel'}:return self.map('Model',value)
        if rootfamily=='Actor':
            if a.lower().startswith('effect'):return self.map('Effect',value)
            token_family={'abil':'Abil','ability':'Abil','weapon':'Weapon','buff':'Behavior','behavior':'Behavior','effect':'Effect','actor':'Actor','sound':'Sound','modelname':'Model','validator':'Validator'}.get(a.lower())
            if token_family:return self.map(token_family,value)
        if a=='Link' and n.tag=='Count':
            context=n.getparent().tag if n.getparent() is not None else ''
            inferred=context.removeprefix('CRequirementCount') if context.startswith('CRequirementCount') else n.get('Type','')
            return self.map(inferred,value)
        # Localization links and embedded catalog references use separate syntax.
        if re.match(r'^[A-Za-z]+/(?:Name|Tooltip|Description|EditorPrefix|LifeArmorName|ShieldArmorName|Category)/',value):
            parts=value.split('/');parts[-1]=PREFIX+parts[-1] if not parts[-1].startswith(PREFIX) else parts[-1];return '/'.join(parts)
        return value
    def node(self,n,typ,rootfamily):
        fields,attrs=self.shape(typ)
        for a,v in list(n.attrib.items()):n.set(a,self.attr(n,a,v,attrs.get(a,''),rootfamily))
        for child in n:
            if isinstance(child.tag,str):self.node(child,fields.get(child.tag,''),rootfamily)
            elif isinstance(child,E._ProcessingInstruction) and child.target=='token':
                declaration=dict(re.findall(r'([A-Za-z_][A-Za-z0-9_]*)="([^"]*)"',child.text))
                match=re.fullmatch(r'(?:simple_)?C([A-Za-z]+)Link',declaration.get('type',''))
                if match and 'value' in declaration:
                    declaration['value']=self.map(match.group(1),declaration['value'])
                    child.text=' '.join(key+'="'+value+'"' for key,value in declaration.items())
    def links(self,n,typ,rootfamily):
        if n.tag in {'GlossaryStrongArray','GlossaryWeakArray','AffectedUnitArray','TechTreeButtons','UnitGlossaryCamera','UnitGlossaryModel','ActorKey','DataCollection'}:return
        fields,attrs=self.shape(typ)
        for a,v in n.attrib.items():
            f=None;t=attrs.get(a,'')
            m=re.match(r'(?:simple_)?C([A-Za-z]+)Link(?:Array)?$',t)
            if m:f=m.group(1)
            if 'ActorCreateKey' in t:f='Actor';v=v.split(' ',1)[0]
            if 'ActorKey' in t or 'ActorRef' in t or 'ActorSiteOps' in t:f='Actor'
            if 'AttachMethods' in t:f='AttachMethod'
            if a=='parent':f=rootfamily
            if a=='Link' and n.tag=='Count':
                ctx=n.getparent().tag
                if ctx.startswith('CRequirementCount'):f=ctx.removeprefix('CRequirementCount')
            if a in {'unitName','Unit','MorphUnit','AmmoUnit'}:f='Unit'
            if rootfamily=='Actor' and a.lower().startswith('effect'):f='Effect'
            if a=='Reference' and ',' in v:
                bits=v.split(',');f=bits[0];v=bits[1]
            if f and f not in {'String','DataCollection'}:
                for target in v.split():
                    if target and not target.startswith(('_','#',':')) and target not in {'0','1','None'}:yield f,target
        for c in n:
            if isinstance(c.tag,str):yield from self.links(c,fields.get(c.tag,''),rootfamily)

def inventory(rows,report):
    known={v['id']:v for v in report['unit_branches']+report['additional_units']}
    story={'Adrian','AdrianBurrowed','MartintheMarine','BrocktheHERC','ZaGara','ZaGaraBurrowed','NarudEpilogue','NarudXelNaga','Hybrid','HybridChannel','HybridDestroyer','HybridDominator','MartinPlaceholder','UnknownUnit'}
    units=[]
    for (f,id),(x,p) in rows.items():
        if f!='Unit': continue
        flags={v.get('index'):v.get('value') for v in x.findall('Flags')}
        attrs={v.get('index') for v in x.findall('Attributes') if v.get('value')=='1'}
        role='auxiliary'
        if id in story: role='campaign_character'
        elif id=='InfestedStukov': role='hero'
        elif any(z in id for z in ('Burrowed','Uprooted','Flying')) or id=='InfestedLiberatorAG': role='alternate_form'
        elif id.startswith(('SICommand','SIBarracks','SIFactory','SIStarport','SIArmory','SIEngineering','SIRefinery','SITechLab','SIMissileTurret','SIInfestedBunker','SIPerdition','ScourgeNest','InfestedFusionCore','InfestedMercCompound','NydusNetwork','InfestationSite','SICivilianStructure')): role='building'
        elif 'MISSILE' in (x.get('parent') or '') or id.endswith('Weapon') or 'Missile' in id: role='projectile'
        elif 'Cocoon' in id or 'Egg' in id: role='cocoon'
        elif 'Structure' in attrs or flags.get('Structure')=='1' or id.startswith(('SICommand','SIBarracks','SIFactory','SIStarport','SIArmory','SIEngineering','SIRefinery','SITechLab','SIMissile','SIInfestedBunker','SIPerdition','ScourgeNest','InfestedFusionCore','InfestedMercCompound','NydusNetwork','InfestationSite','SICivilianStructure')): role='building'
        elif id in known: role='unit'
        elif id in {'MZAleksander','MZAleksanderCrashed','StukovApocalisk'}: role='support'
        elif any(z in id for z in ('Burrowed','Uprooted','Flying')): role='alternate_form'
        k=known.get(id,{})
        units.append({'source_id':id,'native_id':PREFIX+id,'role':role,'source_tag':x.tag,'source_parent':x.get('parent'),'source_line':x.sourceline,'existing_ap_id':k.get('ap_corresponding'),'abilities':[n.get('Link') or n.get('value') for n in x.findall('AbilArray') if n.get('removed')!='1'],'weapons':[n.get('Link') for n in x.findall('WeaponArray') if n.get('removed')!='1'],'biomass':bool(k.get('biomass'))})
    return units

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--inventory-only',action='store_true'); args=parser.parse_args()
    assert (ROOT/'StarCraftIIAgent').is_dir(), ROOT
    rows=catalog(DONOR)
    active=official_catalog();official={**official_catalog(True),**active}
    selected=import_closure(rows,official,active)
    ids={id:PREFIX+id for f,id in selected}
    report=load_report()
    units=inventory(selected,report)
    byfamily=defaultdict(dict)
    for f,id in selected: byfamily[f][id]=PREFIX+id
    mapping={'schema_version':1,'prefix':PREFIX,'donor':str(DONOR),'source_scope':'root typed catalogs plus required verified official catalog/actor closure; nested unregistered other.xml excluded','catalogs':byfamily,'records':[{'family':f,'source_id':id,'native_id':PREFIX+id,'tag':x.tag,'source_file':str(p.relative_to(ROOT)),'source_line':x.sourceline,'provider':'donor' if p.is_relative_to(DONOR) else 'local_CASC'} for (f,id),(x,p) in selected.items()]}
    dump(MODULE/'catalog-id-map.json',mapping)
    dump(EVIDENCE/'unit-inventory.json',units)
    dump(EVIDENCE/'materialization-field-aliases.json',MERGE_ALIAS_FIXES)
    dump(EVIDENCE/'reachable-native-objects.json',[{'family':f,'source_id':id,'native_id':PREFIX+id} for f,id in sorted(CLOSURE_REACHABLE) if (f,id) in selected])
    interface={'schema_version':1,'prefix':PREFIX,'state':'import_in_progress','donor':str(DONOR),'native_root':str(NATIVE),'catalog_map':'catalog-id-map.json','units':units,'catalog_counts':dict(Counter(f for f,id in selected)),'install':{'catalog_source':'native/Base.SC2Data/GameData','catalog_destination':'ArchipelagoTriggers.SC2Mod/Base.SC2Data/GameData','assets_source':'native/Base.SC2Assets','assets_destination':'ArchipelagoTriggers.SC2Mod/Base.SC2Assets','locales':['enUS','zhCN'],'registration':'GameData.xml includes; supplied native/Base.SC2Data/GameData.xml; merge all listed paths into existing Includes'},'excluded_campaign_types':sorted(EXCLUDE),'forbidden_imports':['CGame.TriggerLibs','StukovData Bank identity','Library63AE1DF8','Lib63AE1DF8.galaxy','MapScript.galaxy'],'source_wiring_corrections':{'DiamondbackBiomass':'AP_SH_BiomassCapacity','DiamonbackBiomass':'AP_SH_BiomassCapacity','ViralContamination_button':'AP_SH_ViralContamination','MicrobicInfection_button':'AP_SH_MicrobicInfection'},'stacking_policy':'independent native Upgrade levels; no campaign Bank selection/reset imported; morph exclusivity adapted separately'}
    dump(MODULE/'native-interface.json',interface)
    if args.inventory_only:
        print(json.dumps({'mapped':len(selected),'units':len(units),'map':str(MODULE/'catalog-id-map.json')})); return
    # Asset files are private under AP_SH/, retaining a deterministic virtual path map.
    assets={}
    for p in DONOR.rglob('*'):
        if p.is_file() and p.suffix.lower() in ASSET_EXTS:
            rel=p.relative_to(DONOR).as_posix()
            virtual='AP_SH/'+rel
            if rel.lower().startswith('base.sc2assets/'): virtual='AP_SH/'+rel.split('/',1)[1]
            assets[rel.lower()]=(rel,virtual,p)
    def rewrite(value):
        normal=value.replace('\\','/').lower()
        if normal in assets: return assets[normal][1].replace('/','\\')
        # An official filename is an opaque resource path, not a catalog token.
        if re.search(r'\.(?:m3a?|dds|ogg|wav|mp3|tga|png|jpg|sc2layout)$',value,re.I): return value
        # Localized anchors keep family/path structure and isolate final object identity.
        if '/' in value and not re.search(r'\.(?:m3a?|dds|ogg|wav|mp3|tga|png|jpg)$',value,re.I):
            parts=value.split('/')
            if parts[-1] in ids: parts[-1]=ids[parts[-1]]; return '/'.join(parts)
        # Token rewrite is exact: it covers actor terms, message arguments, references,
        # AbilCmd tuples, site-op arrays and unit/effect IDs without substring collisions.
        return re.sub(r'(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_]*)(?![A-Za-z0-9_])',lambda m:ids.get(m.group(1),m.group(1)),value)
    output=defaultdict(list)
    typed=TypedRewrite(byfamily,assets)
    localized_references=set()
    for (f,id),(source,p) in selected.items():
        x=copy.deepcopy(source)
        for a in list(x.attrib):
            if a.lower() in {'default','defaultclass'}:del x.attrib[a]
        typed.node(x,x.tag,f)
        for n in x.iter():
            if isinstance(n.tag,str):
                for a,v in n.attrib.items():
                    if re.match(r'^[A-Za-z]+/(?:Name|Tooltip|Description|EditorPrefix|LifeArmorName|ShieldArmorName|Category)/',v):localized_references.add(v)
        x.set('id',PREFIX+id)
        # Type family chooses a deterministic standard filename, independent of
        # official lower-case CASC spelling.
        names={'RequirementNode':'RequirementNode','AttachMethod':'AttachMethod','TargetFind':'TargetFind','Accumulator':'Accumulator','Tactical':'Tactical'}
        output[names.get(f,f)+'Data.xml'].append(x)
    paths=[]
    for name,nodes in output.items():
        rel='GameData/AP_SH_'+name
        cat=E.Element('Catalog'); cat.extend(nodes)
        atom(NATIVE/'Base.SC2Data'/rel,E.tostring(cat,encoding='utf-8',xml_declaration=True,pretty_print=True))
        paths.append(rel)
    include=E.Element('Includes')
    for path in paths: E.SubElement(include,'Catalog',path=path)
    atom(NATIVE/'Base.SC2Data/GameData.xml',E.tostring(include,encoding='utf-8',xml_declaration=True,pretty_print=True))
    for rel,virtual,p in assets.values(): atom(NATIVE/'Base.SC2Assets'/virtual,p.read_bytes())
    for locale in ('enUS','zhCN'):
        s=strings(locale)
        def loc_key(k):
            parts=k.split('/');parts[-1]=PREFIX+parts[-1] if not parts[-1].startswith(PREFIX) else parts[-1];return '/'.join(parts)
        def loc_text(v):
            return rewrite_data_references(v,byfamily)
        result={loc_key(k):loc_text(v) for k,v in s.items() if k.split('/')[-1] in ids or loc_key(k) in localized_references}
        result=repair_locale_strings(result,locale,byfamily)
        # Every catalog object receives readable editor identity; source text is
        # retained in its own locale and never copied from the other locale.
        for f,id in selected:
            key=f+'/Name/'+PREFIX+id
            if key not in result: result[key]=s.get(f+'/Name/'+id,id)
            result[f+'/EditorPrefix/'+PREFIX+id]='[AP SH]'
        atom(NATIVE/f'{locale}.SC2Data/LocalizedData/GameStrings.txt','\n'.join(k+'='+v for k,v in sorted(result.items()))+'\n')
        atom(NATIVE/f'{locale}.SC2Data/LocalizedData/ObjectStrings.txt','\n'.join(k+'='+v for k,v in sorted(result.items()) if '/Name/' in k or '/EditorPrefix/' in k)+'\n')
    dump(EVIDENCE/'asset-map.json',[{'source':rel,'native_virtual_path':virtual,'sha256':sha(p.read_bytes()),'size':p.stat().st_size} for rel,virtual,p in assets.values()])
    dump(EVIDENCE/'source-fingerprints.json',[{'source':str(p.relative_to(DONOR)),'sha256':sha(p.read_bytes())} for p in sorted({v[1] for v in rows.values()})])
    interface['state']='native_baseline_imported_pending_closure_validation'
    interface['install']['catalog_paths']=paths
    interface['asset_counts']=dict(Counter(Path(rel).suffix.lower() for rel,_,_ in assets.values()))
    dump(MODULE/'native-interface.json',interface)
    print(json.dumps({'catalogs':len(selected),'units':len(units),'asset_files':len(assets),'xml_files':len(output)}))

if __name__=='__main__': main()
