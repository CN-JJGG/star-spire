"""Bundle every referenced official presentation asset plus M3 texture closure.

Private folders retain basenames/variation suffixes; only folder names are hashed.
This does not require the source official component to be active in a level.
"""
from pathlib import Path
from collections import deque,Counter
import sys,json,re,struct,hashlib,os
from lxml import etree as E
sys.path.insert(0,str(Path(__file__).resolve().parent))
from import_native import ROOT,MODULE,NATIVE,EVIDENCE,atom,dump
sys.path.insert(0,str(ROOT/'StarCraftIIAgent/tools'))
from sc2_casc import CascProcess

EXT=r'(?:m3a?|dds|tga|png|ogg|wav|mp3)'
def normal(v):return v.replace('\\','/').lower()
def private(v):
    v=normal(v);folder,name=v.rsplit('/',1)
    return 'AP_SH/Official/'+hashlib.sha256(folder.encode()).hexdigest()[:12]+'/'+name
def asset_value(v):
    if '^' in v or '##' in v:return None
    m=re.search(r'(AP_SH[\\/].+\.'+EXT+r')$',v,re.I)
    if m:return m.group(1)
    m=re.search(r'((?:Assets|LocalizedData)[\\/].+\.'+EXT+r')$',v,re.I)
    if m:return m.group(1)
    return None

def m3_sections(data):
    if data[:4]!=b'43DM':raise ValueError('unsupported M3 magic '+repr(data[:4]))
    index,count=struct.unpack_from('<II',data,4)
    if index+count*16>len(data):raise ValueError('invalid M3 index bounds')
    rows=[list(struct.unpack_from('<4sIII',data,index+i*16)) for i in range(count)]
    positions=sorted(set(r[1] for r in rows))
    if not positions or positions[0]!=0 or positions[-1]>=index:raise ValueError('invalid M3 section offsets')
    chunks={p:data[p:(positions[i+1] if i+1<len(positions) else index)] for i,p in enumerate(positions)}
    return rows,chunks

def m3_paths(data):
    rows,chunks=m3_sections(data);out=[]
    for i,(tag,offset,count,version) in enumerate(rows):
        if tag!=b'RAHC':continue
        raw=chunks[offset].split(b'\0',1)[0]
        try:value=raw.decode('ascii')
        except UnicodeDecodeError:continue
        if asset_value(value):out.append((i,value))
    return out

def m3_sync_resource_lengths(data):
    """Keep each resource CHAR reference's count equal to its rewritten string.

    Section repetitions and Reference.entries are separate M3 fields. Updating
    only the former leaves consumers with the original path length. Patch the
    schema-declared reference words in place; retain every other model byte.
    """
    sys.path.insert(0,str(ROOT/'StarCraftIIAgent/tools/vendor/m3addon'))
    import m3
    rows,chunks=m3_sections(data)
    resources={i for i,unused in m3_paths(data)}
    out=bytearray(data);changes=[]
    def walk(description,offset,path):
        field_offset=offset
        for field in description.fields:
            if isinstance(field,m3.ReferenceField):
                entries,index=struct.unpack_from('<II',data,field_offset)
                if entries and index in resources and entries!=rows[index][2]:
                    struct.pack_into('<I',out,field_offset,rows[index][2])
                    changes.append({'field':path+'.'+field.name,'offset':field_offset,
                                    'before':entries,'after':rows[index][2],
                                    'resource_index':index})
            elif isinstance(field,m3.EmbeddedStructureField):
                walk(field.structureDescription,field_offset,path+'.'+field.name)
            field_offset+=field.size
    for i,(tag,offset,count,version) in enumerate(rows):
        name=tag.decode('ascii')[::-1].lstrip('\0')
        description=m3.structures[name].getVersion(version)
        if description.isPrimitive:continue
        for instance in range(count):
            walk(description,offset+instance*description.size,name+str(i)+'['+str(instance)+']')
    return bytes(out),changes

def m3_rewrite(data,replacements):
    rows,chunks=m3_sections(data);changes=[]
    for i,value in m3_paths(data):
        replacement=replacements.get(normal(value))
        if not replacement or normal(value)==normal(replacement):continue
        encoded=replacement.replace('/','\\').encode('ascii')+b'\0'
        padding=(-len(encoded))%16
        chunks[rows[i][1]]=encoded+b'\xaa'*padding
        rows[i][2]=len(encoded)
        changes.append({'before':value,'after':replacement})
    if not changes:return m3_sync_resource_lengths(data)[0],changes
    offsets={};out=bytearray()
    for position in sorted(chunks):offsets[position]=len(out);out.extend(chunks[position])
    index=len(out);struct.pack_into('<I',out,4,index)
    for row in rows:row[1]=offsets[row[1]];out.extend(struct.pack('<4sIII',*row))
    checked,unused=m3_sections(out)
    if len(checked)!=len(rows):raise ValueError('M3 rewrite changed index count')
    return m3_sync_resource_lengths(bytes(out))[0],changes

def main():
    index=json.loads((EVIDENCE/'casc-asset-index.json').read_text('utf-8'))
    index={normal(k):v for k,v in index.items()}
    basenames={}
    for name in index:basenames.setdefault(name.rsplit('/',1)[-1],[]).append(name)
    canonical_aliases={
        'assets/textures/btn-upgrade-kerrigan-siesmicspines.dds':'assets/textures/btn-upgrade-kerrigan-seismicspines.dds',
        'assets/textures/infestedstukov_static.dds':'assets/textures/smx1_infestedstukov_static.dds',
        'assets/storymodecharacters/zerg/smx1_kerriganinfested/smx1_kerriganinfested.m3':'assets/storymodecharacters/zerg/smx1_kerriganinfestedt1/smx1_kerriganinfestedt1.m3',
        'assets/storymodecharacters/zerg/smx1_kerrigandezerged/smx1_kerrigandezerged.m3':'assets/storymodecharacters/zerg/smx1_kerrigandezergedt1/smx1_kerrigandezergedt1.m3',
        'assets/effects/zerg/stukovaleksanderweaponlaunch/stukovaleksanderweaponlaunch.m3':'assets/effects/zerg/tentaclelaunch/tentaclelaunch.m3',
        'assets/textures/wireframe-mod-l2d_terran-reapermercenary.dds':'assets/textures/wireframe-terran-reaper.dds',
    }
    previous_file=EVIDENCE/'vendored-official-assets.json'
    previous=json.loads(previous_file.read_text('utf-8')) if previous_file.exists() else {}
    records=previous.get('official_assets',[])
    seen={normal(r['virtual']) for r in records}
    replacements=json.loads((EVIDENCE/'official-asset-replacements.json').read_text('utf-8')) if (EVIDENCE/'official-asset-replacements.json').exists() else {}
    previous_models={r['file']:r for r in previous.get('M3_files',[])}
    queue=deque();requested={};missing=[];models={};model_errors=[];ignored_animation=previous.get('animation_only_material_tables',[])
    docs={p:E.parse(str(p)) for p in (NATIVE/'Base.SC2Data/GameData').glob('*.xml')}
    def request(value,reason):
        key=normal(value)
        if key.startswith('ap_sh/'):
            path=NATIVE/'Base.SC2Assets'/value.replace('\\','/')
            retained=EVIDENCE/'unreferenced-assets'/value.replace('\\','/')
            if not path.is_file() and retained.is_file():atom(path,retained.read_bytes())
            if path.is_file() and path.suffix.lower()=='.m3':models[str(path)]=path
            if not path.is_file():missing.append({'virtual':value,'reason':reason,'status':'private_payload_missing'})
            return
        if key in seen:
            destination=replacements.get(key)
            if destination:
                existing=NATIVE/'Base.SC2Assets'/destination
                retained=EVIDENCE/'unreferenced-assets'/destination
                if not existing.is_file() and retained.is_file():atom(existing,retained.read_bytes())
                if existing.is_file():
                    if existing.suffix.lower()=='.m3':models[str(existing)]=existing
                    return
            # A previous inventory row is not proof that its bytes are still
            # present after deliberate dead-support media pruning.
            seen.remove(key)
        seen.add(key);queue.append((value,reason))
    texture_keys=[k for k in index if k.startswith('assets/textures/')]
    texture_families=[]
    for p,t in docs.items():
        for n in t.getroot().iter():
            if not isinstance(n.tag,str):continue
            for a,value in n.attrib.items():
                asset=asset_value(value)
                if asset:request(asset,{'xml':p.name,'field':n.tag+'.'+a})
            if n.tag=='TextureDeclares' and n.get('Prefix'):
                prefix=normal(n.get('Prefix')).rsplit('/',1)[-1]
                if len(prefix)<4 or '#' in prefix:continue
                matches=[k for k in texture_keys if k.rsplit('/',1)[-1].startswith(prefix)]
                if matches:
                    texture_families.append({'prefix':n.get('Prefix'),'files':len(matches)})
                    for match in matches:request(match,{'texture_declare':n.get('Prefix')})
    for path in (NATIVE/'Base.SC2Assets').rglob('*.m3'):models[str(path)]=path
    scanned=set()
    dll=ROOT/'星际尖塔工作区/工具/CascLib-native/CascLib.dll'
    with CascProcess(dll,ROOT,timeout=60) as casc:
        while queue or set(models)-scanned:
            while queue:
                virtual,reason=queue.popleft();norm=normal(virtual)
                candidates=index.get(norm,[])
                canonical=norm
                # Inventory lists this legacy VO, but repeated local reads prove
                # its payload is absent. Keep the already documented neutral
                # Thor distress fallback for additional default-derived sounds.
                if norm=='localizeddata/sounds/terranunitvo/thor/thor_help00.ogg':
                    canonical='assets/sounds/thor_emergencyrepair_01.wav';candidates=index.get(canonical,[])
                if not candidates and norm in canonical_aliases:
                    canonical=canonical_aliases[norm];candidates=index.get(canonical,[])
                if not candidates and len(basenames.get(norm.rsplit('/',1)[-1],[]))==1:
                    canonical=basenames[norm.rsplit('/',1)[-1]][0];candidates=index[canonical]
                if not candidates and norm.endswith('.tga'):
                    canonical=norm[:-4]+'.dds';candidates=index.get(canonical,[])
                variants=[]
                if not candidates and norm.endswith('.m3'):
                    variants=[k for k in index if re.fullmatch(re.escape(norm[:-3])+r'_\d\d\.m3',k)]
                if variants:
                    replacements[norm]=private(norm)
                    for variant in sorted(variants):request(variant,{'variation_base':virtual})
                    records.append({'virtual':virtual,'status':'variation_base','private_path':private(norm),'variations':sorted(variants),'reason':reason});continue
                if not candidates:missing.append({'virtual':virtual,'reason':reason,'status':'no_local_CASC_name'});continue
                data=None;errors=[];selected=None
                for candidate in candidates:
                    try:data=casc.read(candidate)
                    except ValueError as exc:errors.append(str(exc));continue
                    if data:selected=candidate;break
                if not data:missing.append({'virtual':virtual,'reason':reason,'status':'not_installed','errors':errors});continue
                destination=private(canonical);target=NATIVE/'Base.SC2Assets'/destination
                atom(target,data);replacements[norm]=destination;replacements[canonical]=destination
                records.append({'virtual':virtual,'canonical_virtual':canonical,'private_path':destination,'CASC_source':selected,'source_sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'reason':reason})
                if target.suffix.lower()=='.m3':models[str(target)]=target
                elif target.suffix.lower()=='.m3a':ignored_animation.append({'file':destination,'note':'animation-only material tables do not bind renderer textures'})
            for key in sorted(set(models)-scanned):
                scanned.add(key);path=models[key]
                try:
                    for i,value in m3_paths(path.read_bytes()):request(value,{'M3':str(path.relative_to(NATIVE/'Base.SC2Assets')),'CHAR_index':i})
                except Exception as exc:model_errors.append({'file':str(path.relative_to(NATIVE/'Base.SC2Assets')),'error':str(exc)})
    rewrites=[]
    for path in models.values():
        try:
            data,changes=m3_rewrite(path.read_bytes(),replacements)
            if changes:atom(path,data)
            rel=str(path.relative_to(NATIVE/'Base.SC2Assets'))
            inherited=previous_models.get(rel,{}).get('changed_paths',[])
            rewrites.append({'file':rel,'changed_paths':inherited+changes,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
        except Exception as exc:model_errors.append({'file':str(path.relative_to(NATIVE/'Base.SC2Assets')),'error':str(exc)})
    xml_changes=0
    for path,t in docs.items():
        for n in t.getroot().iter():
            if not isinstance(n.tag,str):continue
            for a,value in list(n.attrib.items()):
                asset=asset_value(value)
                if asset and normal(asset) in replacements:
                    new=value[:len(value)-len(asset)]+replacements[normal(asset)].replace('/','\\')
                    if new!=value:n.set(a,new);xml_changes+=1
                elif a=='Prefix' and normal(value).startswith('assets/'):
                    folder,name=normal(value).rsplit('/',1);n.set(a,'AP_SH\\Official\\'+hashlib.sha256(folder.encode()).hexdigest()[:12]+'\\'+name)
        atom(path,E.tostring(t,encoding='utf-8',xml_declaration=True,pretty_print=True))
    result={'official_assets':records,'M3_files':rewrites,'unresolved':missing,'M3_errors':model_errors,'texture_families':texture_families,'animation_only_material_tables':ignored_animation,'XML_paths_rewritten':xml_changes,'source_components_need_not_be_active':True,'runtime_validation':False}
    dump(EVIDENCE/'vendored-official-assets.json',result)
    dump(EVIDENCE/'official-asset-replacements.json',replacements)
    print(json.dumps({'official_files':sum('CASC_source' in r for r in records),'M3_files':len(rewrites),'xml_paths_rewritten':xml_changes,'unresolved':len(missing),'M3_errors':len(model_errors),'bytes':sum(r.get('bytes',0) for r in records)}))
    if missing:print(json.dumps(missing[:12],ensure_ascii=False))
    if model_errors:print(json.dumps(model_errors[:8],ensure_ascii=False))

if __name__=='__main__':main()
