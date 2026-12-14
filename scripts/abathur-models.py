"""Bake node combinations from the local project's extracted meshes, retaining Roach skeleton and sequences."""
import copy
import json, hashlib, struct
from pathlib import Path
import sys

repo = Path(__file__).resolve().parents[1]
root = repo.parent
sys.path.insert(0, str(root/'StarCraftIIAgent/tools/vendor/m3addon'))
import m3
ref = root/'星际尖塔工作区/Legacy-Grafts/ref'
assets = root/'Mods/ArchipelagoTriggers.SC2Mod/Base.SC2Assets/AP_SH/Official'
dest = repo/'runtime/Runtime/Archipelago/abathur_models'


def read(path):
    return m3.loadModel(str(path), checkExpectedValue=False)


def mesh(model, region=0):
    fmt = m3.structures['VertexFormat'+hex(model.vFlags)].getVersion(0)
    vertices = fmt.createInstances(model.vertices, len(model.vertices)//fmt.size)
    div = model.divisions[0]
    reg = div.regions[region]
    v = vertices[reg.firstVertexIndex:reg.firstVertexIndex+reg.numberOfVertices]
    bones = [model.boneLookup[reg.firstBoneLookupIndex+x.boneLookupIndex0] for x in v]
    indices = div.faces[reg.firstFaceVertexIndexIndex:reg.firstFaceVertexIndexIndex+reg.numberOfFaceVertexIndices]
    faces = [indices[i:i+3] for i in range(0,len(indices),3)]
    return fmt, v, [(tri, [bones[i] for i in tri]) for tri in faces]


hydra = mesh(read(assets/'333e7cc50e36/hydralisk.m3'))
muta = mesh(read(assets/'fff79f1d8573/mutalisk.m3'))
eggs = mesh(read(ref/'swarmhost.m3'), 1)


work = root/'星际尖塔工作区'
mod = assets.parent
ap = mod/'Assets/Models'
brood_assets = root/'感染之翼工作区/Infestation WoL.SC2Mod/Assets'
sources = {
 'overlord':assets/'b765e5f731ba/overlord.m3',
 'drone':work/'OldModelsMod.SC2Mod/Assets/Units/Zerg/SoA_Drone/SoA_Drone.m3',
 'swarmhost':assets/'2b819ca40c2e/swarmhost.m3',
 'roach':ref/'roach.m3',
 'hydralisk':assets/'333e7cc50e36/hydralisk.m3',
 'ravager':brood_assets/'Infested Units/Ravager_AbathurBrood.m3',
 'mutalisk':assets/'fff79f1d8573/mutalisk.m3',
 'broodlord':ref/'broodlord.m3',
 'viper':ref/'viper_collectionskin_webby.m3',
 'guardian':ap/'Guardian_CollectionSkin_Webby.m3',
 'devourer':ap/'Devourer_CollectionSkin_Webby.m3',
 'lurker':assets/'5e05694b0d0b/lurker.m3',
 'leviathan':ap/'Leviathan_Webby_Collection.m3',
 'brutalisk':work/'OldModelsMod.SC2Mod/Assets/Units/Zerg/SoA_Brutalisk/SoA_Brutalisk.m3',
}

# Base mesh regions and torso bones. Exclude donor heads, arms, legs and wings.
cores = {
 'overlord':(0,[0,1,4,5,10,11,12,13,14,15,16,17,18,19,20,21,22,23]),
 'drone':(0,[0,1,2,3,4,5,8,11,14,17,20]),
 'swarmhost':(0,[0,1,2,3,7,8,12,13,19,*range(31,79)]),
 'hydralisk':(0, [0,1,2,3,4,5,6,7,9,10,11]),
 'ravager':(0, [0,1,7,8,27,28,29,30]),
 'mutalisk':(0, [0,15,*range(18,22)]),
 'broodlord':(0, list(range(13))+[13,17,21,25]),
 'viper':(0,[0,1,6,7,8,9,32,34,35,40,42,44,46,48,66,67,72]),
 'guardian':(3,[0,4,6,7,8,9,10,15,32,33,49,60,63,68]),
 'devourer':(4,[0,1,2,3,4,6,8,9,27,28,34,40,41,42,43,44,46]),
 'lurker':(0,[0,1,12,16,17]),
 'leviathan':(4,[*range(17),35,85,86,87,88]),
 'brutalisk':(0,[1,2,3,11,12,13,14,15,16,17,18,19,20,21,22,29,30,31,32])
}
textureDir = assets/'8b04c27bdbbe'
def donor_region(body, model, region):
    fmt,vertices,faces=mesh(model,region)
    if body!='ravager':
        return fmt,vertices,faces
    # The organic brood has rigid tusks and bile sacs on Bone_Torso.
    # Classify connected islands in bind pose, never by RCZ bone indices.
    islands={}
    for tri,bones in faces:
        if any(b!=1 for b in bones):
            continue
        connected=set(tri)
        for j in tri:
            connected.update(islands.get(j,()))
        for j in connected:
            islands[j]=connected
    labels={}
    for cluster in {id(v):v for v in islands.values()}.values():
        points=[vertices[j].position for j in cluster]
        if min(p.y for p in points)<-.83:
            tag='tusk' if min(p.x for p in points)>0 else 'opposite'
        elif max(p.z for p in points)>1.45 and min(p.x for p in points)>.08:
            tag='sac'
        else:
            continue
        labels.update(dict.fromkeys(cluster,tag))
    assert set(labels.values())=={'tusk','opposite','sac'}
    return fmt,vertices,[(tri,[labels.get(j,b) for j,b in zip(tri,bones)]) for tri,bones in faces]


def source_geometry(body):
    m=read(sources[body])
    region,keep=cores[body]
    obj=next(o for o in m.divisions[0].objects if o.regionIndex==region)
    mat=m.standardMaterials[m.materialReferences[obj.materialReferenceIndex].materialIndex]
    tex=Path(mat.diffuseLayer[0].imagePath)
    file=next(f for f in (mod.parent/tex,textureDir/tex.name,ref/tex.name,work/'OldModelsMod.SC2Mod'/tex,brood_assets.parent/tex) if f.is_file())
    fmt,v,tris=donor_region(body,m,region)
    if body=="ravager":
        tris=[(t,[1 if b=="sac" else b for b in g]) for t,g in tris]
    tris=[(t,g) for t,g in tris if sum(b in keep for b in g)>=2]
    assert tris
    coords=[v[j].position for t,g in tris for j in t]
    limits=[(min(getattr(p,a) for p in coords),max(getattr(p,a) for p in coords)) for a in 'xyz']
    target={'overlord':(.97,1.17,.86),'drone':(.76,.91,.62),'swarmhost':(.96,1.0,.74),'hydralisk':(.55,1.09,.82),'mutalisk':(.68,.94,.70),'viper':(.78,1.09,.67),
            'leviathan':(.98,1.23,.71),'broodlord':(1.14,.97,.58),'ravager':(.88,.94,.83),
            'brutalisk':(.94,.94,.88),'devourer':(.88,.86,.80),'guardian':(1.04,.93,.55),
            'lurker':(.83,.96,.54)}[body]
    scale=[dim/(b-a) for dim,(a,b) in zip(target,limits)]
    for j in set(j for t,g in tris for j in t):
        for a,(lo,hi),s,pivot in zip('xyz',limits,scale,(0,.025,{'swarmhost':.48,'drone':.56,'ravager':.54,'devourer':.46,'lurker':.57,'mutalisk':.52}.get(body,.50))):
            p=v[j].position
            setattr(p,a,(getattr(p,a)-(lo+hi)*.5)*s+pivot)
        normal=[getattr(v[j].normal,a)/s for a,s in zip('xyz',scale)]
        size=sum(x*x for x in normal)**.5 or 1
        for a,x in zip('xyz',normal):
            setattr(v[j].normal,a,x/size)
    # Fold open cut edges into the thorax. Weld by position for UV seams,
    # while keeping separate vertices and texture coordinates per face.
    def coord(j):
        return tuple(round(getattr(v[j].position,a),5) for a in 'xyz')
    borders={}
    for t,_ in tris:
        for i,j in zip(t,(*t[1:],t[0])):
            a,b=coord(i),coord(j)
            if a==b: continue
            key=tuple(sorted((a,b)))
            borders[key]=None if key in borders else (i,j)
    rim={}
    for edge in borders.values():
        if not edge: continue
        for j in edge:
            if j in rim: continue
            vertex=copy.copy(v[j])
            vertex.position=copy.copy(vertex.position)
            for axis,mid in zip('xyz',(0,0,.48)):
                setattr(vertex.position,axis,mid+.36*(getattr(vertex.position,axis)-mid))
            rim[j]=len(v)
            v.append(vertex)
        i,j=edge
        tris.extend([([j,i,rim[i]],[0]*3),([j,rim[i],rim[j]],[0]*3)])
    # A closed segmented thorax joins the open neck, leg and wing sockets.
    # Use an interior patch of this donor's diffuse UVs rather than another material.
    from PIL import Image
    with Image.open(file) as teximage:
        im=teximage.convert('RGB')
    def inner_uv():
        def score(x,y):
            samples=[im.getpixel((round((x+i*.015)*im.width),round((y+j*.015)*im.height))) for i in (-1,0,1) for j in (-1,0,1)]
            return sum(abs(r-63)+abs(g-37)+abs(b-39) for r,g,b in samples)
        return min(((i/32,j/32) for i in range(2,31) for j in range(2,31)),key=lambda uv:score(*uv))
    u0,v0=inner_uv()
    rx,ry,rz={'swarmhost':(.33,.43,.28),'drone':(.245,.36,.205),'hydralisk':(.19,.41,.185),
              'overlord':(.32,.415,.31),'brutalisk':(.29,.395,.28),'viper':(.17,.42,.17),
              'mutalisk':(.205,.405,.18),'lurker':(.27,.39,.195),'leviathan':(.31,.425,.24),
              'devourer':(.285,.39,.25),'ravager':(.285,.39,.24)}.get(body,(.285,.37,.2))
    start=len(v)
    cuts=24
    rows=36
    for i in range(rows+1):
        a=math.pi*i/rows
        bulge=.86-.12*math.exp(-((i%6-3)/1.2)**2)
        for j in range(cuts if i not in (0,rows) else 1):
            angle=2*math.pi*j/cuts
            x=math.sin(a)*math.cos(angle)
            y=-math.cos(a)
            z=math.sin(a)*math.sin(angle)
            vv=copy.copy(v[0])
            for fld in ['position','normal','tangent','uv0']:
                setattr(vv,fld,copy.copy(getattr(vv,fld)))
            vv.position.x=x*rx*bulge
            vv.position.y=y*ry*.94+.015
            vv.position.z=.458+z*rz*bulge+.025*y
            ny=y+.62*math.sin(math.pi*i/3)*math.sin(a)
            d=(x*x+ny*ny+z*z)**.5
            vv.normal.x,vv.normal.y,vv.normal.z=x/d,ny/d,z/d
            vv.tangent.x,vv.tangent.y,vv.tangent.z=-math.sin(angle),0.,math.cos(angle)
            vv.uv0.x=int((u0+x*.042)*2048)
            vv.uv0.y=int((v0+y*.039)*2048)
            v.append(vv)
    def idx(i,j):
        if i==0:return start
        if i==rows:return len(v)-1
        return start+1+(i-1)*cuts+j%cuts
    for i in range(rows):
        for j in range(cuts):
            f,h,k,l=idx(i,j),idx(i+1,j),idx(i+1,j+1),idx(i,j+1)
            if h!=k:tris.append(([f,h,k],[0]*3))
            if f!=l:tris.append(([f,k,l],[0]*3))
    return (fmt,v,tris),file


def module(name, groups):
    fmt,vs,faces=mesh(read(donors.get(name) or sources[name]))
    out=[]
    for bones,scale,offset in groups:
        selected=[(t,g) for t,g in faces if all(i in bones for i in g)]
        for j in set(j for t,g in selected for j in t):
            for axis,shift in zip('xyz',offset):
                setattr(vs[j].position,axis,getattr(vs[j].position,axis)*scale+shift)
        out.extend(selected)
    return fmt,vs,out


donors={'zergling':assets/'c6cb084a8744/zergling.m3','ultralisk':assets/'963a33ac647c/ultralisk.m3'}
def mirror(part):
    fmt,vs,faces=part
    other={}
    for j in set(j for t,g in faces for j in t):
        vv=copy.copy(vs[j])
        for k in ('position','normal','tangent'):
            a=copy.copy(getattr(vv,k))
            a.x=-a.x
            setattr(vv,k,a)
        vv.sign=-vv.sign
        other[j]=len(vs)
        vs.append(vv)
    return fmt,vs,faces+[([other[j] for j in reversed(t)],[999]*3) for t,g in faces]
hooks=mirror(module('zergling',[(range(28,31),1.03,(.065,-.04,.10))]))
tusks=mirror(module('ultralisk',[(range(33,35),.40,(-.01,.03,-.015))]))
claws=module('drone',[(range(23,27),1.06,(.135,-.22,.17)),(range(27,31),1.06,(-.135,-.22,.17))])
optic=module('overlord',[([10],.58,(0,-.34,.48))])



from functools import lru_cache

# Positions and dimensions are in the shared bind pose, in M3 axes.
# Per-piece transforms are baked once, then used by both the GLB and M3.
@lru_cache(None)
def donor_mesh(name):
    return donor_region(name,read(donors.get(name) or sources[name]),cores.get(name,(0,))[0])


def graft(name,bones,center,size,mirrored=False):
    fmt,vs,faces=donor_mesh(name)
    selected=[tri for tri,group in faces if all(i in bones for i in group)]
    ids=sorted({j for tri in selected for j in tri})
    assert ids,(name,bones)
    remap={j:i for i,j in enumerate(ids)}
    vertices=[]
    dims=list(zip(*[(vs[j].position.x,vs[j].position.y,vs[j].position.z) for j in ids]))
    mid=[(min(row)+max(row))*.5 for row in dims]
    scale=[target/(max(row)-min(row)) for row,target in zip(dims,size)]
    if mirrored:scale[0]*=-1
    for j in ids:
        v=copy.copy(vs[j])
        v.position=copy.copy(v.position)
        for a,m,s,c in zip('xyz',mid,scale,center):
            setattr(v.position,a,(getattr(v.position,a)-m)*s+c)
        for key in ('normal','tangent'):
            vec=copy.copy(getattr(v,key))
            values=[getattr(vec,a)*(s if key=='tangent' else 1/s) for a,s in zip('xyz',scale)]
            length=math.sqrt(sum(v*v for v in values)) or 1.
            for a,x in zip('xyz',values):setattr(vec,a,x/length)
            setattr(v,key,vec)
        if mirrored:v.sign=-v.sign
        vertices.append(v)
    tris=[([remap[j] for j in (reversed(t) if mirrored else t)],[0]*3) for t in selected]
    # Close the donor's exposed cut back into the root, retaining its original UV island.
    edges={}
    def key(j):
        return tuple(round(getattr(vertices[j].position,a),5) for a in 'xyz')
    for t,_ in tris:
        for i,j in zip(t,(*t[1:],t[0])):
            edge=tuple(sorted((key(i),key(j))))
            edges[edge]=None if edge in edges else (i,j)
    rim={}
    for edge in edges.values():
        if not edge: continue
        for j in edge:
            if j in rim:continue
            v=copy.copy(vertices[j])
            v.position=copy.copy(v.position)
            for a,c in zip('xyz',center):
                setattr(v.position,a,c+.38*(getattr(v.position,a)-c))
            rim[j]=len(vertices)
            vertices.append(v)
        i,j=edge
        tris.extend([([j,i,rim[i]],[0]*3),([j,rim[i],rim[j]],[0]*3)])
    return fmt,vertices,tris


@lru_cache(None)
def grafts():
    result={}
    def add(key,src,bones,center,size,attach,negative=False):
        texture={'ultralisk':'tusks','zergling':'hooks'}.get(src,src)
        pieces=result.setdefault(key,(texture,[]))[1]
        for side,bone in enumerate(attach):
            x,y,z=center
            geom=graft(src,bones,(-x if side else x,y,z),size,negative!=bool(side))
            # Seat the root on the native slicer pivot, retaining the tip.
            if key in ('barbs','lances'):
                for v in geom[1]:
                    w=max(0.,min(1.,(v.position.y+.60)/.39))
                    w=w*w*(3-2*w)
                    v.position.x-=w*(-.063 if side else .063)
                    v.position.z+=(.419-v.position.z)*.65*w
            if key.endswith(':sail'):
                for v in geom[1]:
                    w=max(0.,min(1.,(.48-abs(v.position.x))/.29))
                    v.position.z-=.081*w*w*(3-2*w)
            pieces.append((bone,geom))
    # Jaws and crown use the head pivot; lower teeth respond to the jaw opening.
    add('maw','lurker',[2,3],(0,-.51,.41),(.45,.58,.33),[11])
    add('maw','lurker',[5],(0,-.64,.31),(.30,.30,.16),[12])
    add('beak','mutalisk',[16],(0,-.54,.42),(.34,.48,.34),[11])
    add('beak','mutalisk',[17],(0,-.59,.32),(.30,.35,.18),[12])
    add('horn','ravager',['tusk'],(.128,-.421,.65),(.192,.56,.422),[11,11])
    add('diadem','ultralisk',[37],(0,-.31,.634),(.59,.485,.394),[11])
    add('rippers','brutalisk',[7,8],(.39,-.46,.43),(.53,.88,.39),[17,7])
    add('pincers','broodlord',[21,22,23,24],(.49,-.43,.40),(.61,.82,.24),[17,7])
    add('lances','ultralisk',[23,24],(.294,-.563,.362),(.39,1.045,.30),[17,7])
    add('barbs','lurker',[6,7,8],(.284,-.497,.555),(.246,.96,.47),[17,7],True)
    add('proboscis','viper',[2,3],(0,-.54,.415),(.35,.59,.29),[11])
    add('proboscis','viper',[4],(0,-.61,.301),(.29,.45,.171),[12])
    add('salvo','hydralisk',[13,14],(0,-.52,.429),(.49,.52,.335),[11])
    add('salvo','hydralisk',[15],(0,-.64,.309),(.321,.328,.177),[12])
    add('miner','drone',[31],(0,-.552,.391),(.384,.364,.319),[11])
    add('fan','hydralisk',[16,17,18],(0,-.314,.636),(.75,.51,.422),[11])
    add('antenna','overlord',[2,3],(0,-.36,.617),(.54,.47,.395),[11])
    add('tiara','leviathan',[53,54,55],(.144,-.319,.687),(.335,.38,.45),[11,11],True)
    add('reavers','devourer',[23,24,25,26],(.42,-.43,.418),(.55,.696,.563),[17,7],True)
    add('clamps','guardian',[1,2,3],(.422,-.49,.373),(.44,.827,.424),[17,7],True)
    add('reapers','swarmhost',[20,21,22,23,24],(.445,-.453,.462),(.55,.742,.598),[17,7],True)
    add('scythes','hydralisk',[26,27],(.361,-.54,.58),(.23,.87,.388),[17,7])
    add('prongs','leviathan',[44,45,48],(.405,-.499,.593),(.402,.846,.313),[17,7],True)
    add('augers','swarmhost',[87],(.325,-.45,.281),(.305,.64,.323),[17,7],True)
    # Accessory leg sets keep the original articulated gait underneath.
    for x,y,z,links in ((.181,-.445,.201,[15,9]),(.413,-.043,.295,[19,4]),(.442,.14,.29,[21,6])):
        add('greaves','ultralisk',[6],(x,y,z),(.24,.25,.25),links,True)
        add('spurs','zergling',[28,29,30],(x+.047,y-.042,z+.043),(.19,.31,.25),links)
        add('shins','swarmhost',[3,4],(x+.018,y,z+.021),(.23,.234,.307),links,True)
        add('skids','viper',[50],(x+.027,y+.047,z+.041),(.148,.31,.137),links,True)
        add('stirrups','guardian',[60,61,62],(x+.043,y-.03,z+.02),(.207,.156,.256),links)
    add('vanes','viper',[34],(.317,.12,.473),(.267,.65,.322),[2,2],True)
    add('spines','guardian',[32,33,34,35],(.372,.05,.556),(.437,.49,.385),[2,2],True)
    add('chambers','swarmhost',[29],(.314,.02,.527),(.248,.46,.356),[2,2])
    add('vents','ravager',['sac'],(.33,.042,.545),(.268,.51,.32),[2,2])
    add('mantle','brutalisk',[13,14,15,16],(.446,.035,.584),(.51,.40,.46),[2,2])
    for rear in (False,True):
        prefix='spine:' if rear else 'back:'
        y=.32 if rear else -.061
        add(prefix+'streamers','leviathan',[12],(.268,y+.185,.663),(.338,.73,.234),[2,2],True)
        add(prefix+'petals','drone',[11,12,13],(.372,y,.702),(.498,.31,.236),[2,2])
        add(prefix+'sail','broodlord',[13,14,15,16],(.527,y,.668),(.941,.37,.222),[2,2])
        add(prefix+'bulwark','ultralisk',[43,44],(0,y,.719),(.78,.478,.386),[2])
        add(prefix+'tendrils','overlord',[6,7],(.355,y,.468),(.26,.285,.60),[2,2],True)
        add(prefix+'rudder','mutalisk',range(19,28),(0,y+.363,.743),(.398,1.125,.508),[2])
    return result


def export_grafts():
    model=read(ref/'roach.m3')
    for key,(tex,pieces) in grafts().items():
        offsets=[]
        vertices=[]
        tris=[]
        for target,(fmt,vs,faces) in pieces:
            start=len(vertices)
            vertices.extend(vs)
            offsets.append([model.bones[target].name.replace(" ","_"),len(tris)*3,len(faces)*3])
            tris.extend([([start+j for j in t],g) for t,g in faces])
        export_core('part-'+key.replace(':','-'),(fmt,vertices,tris),dest/(tex+'.dds'),offsets)

def export_core(body,geom,tex,bindings=None):
    # Identical resting mesh in the launcher and in the battle model.
    from PIL import Image
    import io
    _,vs,tris=geom
    ids=list(dict.fromkeys(i for t,_ in tris for i in t))
    remap={index:i for i,index in enumerate(ids)}
    binary=bytearray()
    views=[]
    access=[]
    def add(raw):
        views.append(dict(buffer=0,byteOffset=len(binary),byteLength=len(raw)))
        binary.extend(raw)
        binary.extend(b'\0'*(-len(binary)%4))
        return len(views)-1
    def attribute(rows,fmt='f'):
        data=b''.join(struct.pack('<'+fmt*len(row),*row) for row in rows)
        access.append(dict(bufferView=add(data),componentType=5126 if fmt=='f' else 5123,
                       count=len(rows),type={1:'SCALAR',2:'VEC2',3:'VEC3'}[len(rows[0])],
                       min=list(map(min,zip(*rows))),max=list(map(max,zip(*rows)))))
        return len(access)-1
    attrs={key:attribute([[getattr(getattr(vs[j],field),a) for a in 'xyz'] for j in ids])
           for key,field in [('POSITION','position'),('NORMAL','normal')]}
    attrs['TEXCOORD_0']=attribute([[vs[j].uv0.x/2048,vs[j].uv0.y/2048] for j in ids])
    indices=attribute([[remap[j]] for tri,g in tris for j in tri],'H')
    img=io.BytesIO()
    Image.open(tex).convert('RGB').save(img,'PNG')
    image=add(img.getvalue())
    data=dict(asset={'version':'2.0'},scenes=[dict(nodes=[0])],scene=0,nodes=[dict(mesh=0,name=body)],
        meshes=[dict(primitives=[dict(attributes=attrs,indices=indices,material=0)])],accessors=access,
        buffers=[dict(byteLength=len(binary))],bufferViews=views,images=[dict(bufferView=image,mimeType='image/png')],
        textures=[dict(source=0)],materials=[dict(doubleSided=True,pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),metallicFactor=0,roughnessFactor=.55))])
    if bindings:
        data["nodes"][0]["extras"]=dict(bindings=bindings)
    js=json.dumps(data,separators=(',',':')).encode()
    js+=b' '*(-len(js)%4)
    out=repo/'apps/web/public/commander-stage/v1/abathur/bodies'
    out.mkdir(exist_ok=True)
    (out/(body+'.glb')).write_bytes(struct.pack('<4sIIII',b'glTF',2,len(js)+len(binary)+28,len(js),0x4e4f534a)+js+struct.pack('<II',len(binary),0x004e4942)+binary)
    if not bindings and body not in ('claws','optic'):
        (dest/(body+'.dds')).write_bytes(tex.read_bytes())

import math

def clone(obj):
    if isinstance(obj,list):
        return [clone(v) for v in obj]
    if not hasattr(obj,'structureDescription'):
        return obj
    new=copy.copy(obj)
    for f in obj.structureDescription.fields:
        setattr(new,f.name,clone(getattr(obj,f.name)))
    return new


def animate(m,flying,regions):
    div=m.divisions[0]
    tracks=m.sequenceTransformationCollections
    durations={s.name:s.animEndInMS for s in m.sequences}
    # Flight has its own locomotion cycle, without footfalls or dust events.
    if flying:
        for seq in m.sequences:
            if not seq.name.startswith("Walk") or 'Burrow' in seq.name:
                continue
            st=next(t for t in tracks if t.name==seq.name+'_full')
            rest=tracks[0]
            for field in rest.structureDescription.fields:
                if field.name.startswith(('sd','anim')):
                    setattr(st,field.name,clone(getattr(rest,field.name)))
            seq.animEndInMS=durations[seq.name]=rest_duration=durations['Stand']
            seq.movementSpeed=0.0
            seq.frequency=100
            root_id=m.bones[1].location.header.animId
            curve=st.sd3v[st.animRefs[st.animIds.index(root_id)]&65535]
            curve.frames=[rest_duration*i//32 for i in range(33)]
            curve.keys=[]
            for i in range(33):
                point=clone(m.bones[1].location.initValue)
                point.z+=.055*math.sin(i*math.pi/8)
                point.y-=.035*math.cos(i*math.pi/8)
                curve.keys.append(point)
    for (side,rear,kind),indices in regions.items():
        idx=len(m.bones)
        b=clone(m.bones[2])
        b.name='Spire'+kind+('Rear' if rear else 'Front')+('L' if side>0 else 'R')
        b.parent=2
        pivot=(side*(.145 if rear else .21),.24 if rear else .025,.655)
        if kind=='Fin': pivot=(side*.165,.32 if rear else -.061,.65)
        if kind=='Tail': pivot=(0.,.32 if rear else -.061,.66)
        inv=clone(m.absoluteInverseBoneRestPositions[2])
        for a,x in zip('xyz',pivot):
            setattr(b.location.initValue,a,x+getattr(inv.matrix.w,a))
            setattr(inv.matrix.w,a,-x)
            setattr(b.scale.initValue,a,1.)
            setattr(b.rotation.initValue,a,0.)
        b.rotation.initValue.w=1.
        for j,c in enumerate([b.location,b.rotation,b.scale,b.ar1]):
            c.header.animId=0x51300000+16*idx+j
            c.header.animFlags=6 if j==1 else 0
        m.bones.append(b)
        m.absoluteInverseBoneRestPositions.append(inv)
        for region in indices:
            reg=div.regions[region]
            m.boneLookup[reg.firstBoneLookupIndex]=reg.rootBoneIndex=idx
        for st in tracks:
            label=st.name.rsplit('_',1)[0]
            dur=durations.get(label,0)
            if not dur or not st.name.endswith('_full'):continue
            curve=clone(tracks[0].sd4q[0])
            cycles=max(1,round(dur/(500 if flying else 1450)))
            if kind!='Wing':
                cycles=max(1,round(dur/(730 if label.startswith('Walk') else 1550)))
            n=cycles*12
            curve.frames=[dur*i//n for i in range(n+1)]
            curve.fend=dur
            curve.keys=[]
            for i in range(n+1):
                pulse=math.sin(2*math.pi*cycles*i/n + (.73 if rear else 0))
                angle=side*math.radians((17+30*pulse) if flying else (23+7*pulse))
                q=clone(b.rotation.initValue)
                if kind=='Fin':
                    angle=side*math.radians(7+(17 if label.startswith('Attack') else 10)*pulse)
                if kind=='Tail':
                    angle=math.radians((19 if label.startswith('Attack') else 10)*pulse)
                    q.z=math.sin(angle/2)
                else:
                    q.y=-math.sin(angle/2)
                q.w=math.cos(angle/2)
                curve.keys.append(q)
            st.animRefs.append((3<<16)+len(st.sd4q))
            st.animIds.append(b.rotation.header.animId)
            st.sd4q.append(curve)
            pairs=sorted(zip(st.animIds,st.animRefs))
            st.animIds=[p[0] for p in pairs]
            st.animRefs=[p[1] for p in pairs]
            m.sts[st.stsIndex].animIds=list(st.animIds)
    m.numberOfBonesToCheckForSkin=len(m.bones)


def bake(body, flying, core):
    m = read(ref/'roach.m3')
    div = m.divisions[0]
    fmt, original, faces = mesh(m)
    masks = {}
    div.faces = []
    groups = {'shell': [],'jaws': [],'sickles': [],'legs': []}
    for tri, bones in faces:
        tags = ['shell' if i in (1,2) else 'jaws' if i in (11,12,13) else
                'sickles' if i in (7,17) else 'legs' for i in bones]
        groups[max(tags,key=tags.count)].extend(tri)
    for name, indices in groups.items():
        if name != 'shell' or core:
            masks[name] = [(len(div.faces),len(indices))]
        div.faces.extend(indices)
    materials = {}
    region_keys=['base']

    def attach(group_key, source, species, bones, target, scale, offset):
        _, vertices, triangles = source
        indices = [i for tri, group in triangles if all(b in bones for b in group) for i in tri]
        assert indices
        ids = {idx:j for j,idx in enumerate(sorted(set(indices)))}
        if species not in materials:
            # Specular alpha on the host is a glow mask. Donors pack their maps
            # differently, so never substitute their specular maps for that mask.
            mat = read(ref/'roach.m3').standardMaterials[0]
            mat.name = 'Spire'+species
            mat.emisMult = 0.0
            for f in mat.structureDescription.fields:
                if 'Layer' not in f.name:
                    continue
                for layer in getattr(mat, f.name):
                    if (species.startswith('Wave') or species in ('Carapace','Drone','Overlord','Tusks','Hooks')) and layer.imagePath:
                        filename='Body' if species=='Carapace' else species
                        layer.imagePath = 'Assets/Spire/Abathur/'+filename+'.dds' if f.name=='diffuseLayer' else None
                    elif 'emissive' in f.name.lower():
                        layer.imagePath = None
                    elif layer.imagePath:
                        path = layer.imagePath.replace('Roach_', species+'_')
                        if species == 'EggMonster':
                            path = path.replace('_Diffuse','_Diff').replace('_Specular','_Spec').replace('_Normal','_Norm')
                        layer.imagePath = path
            mr = copy.copy(m.materialReferences[0])
            mr.materialIndex = len(m.standardMaterials)
            materials[species] = len(m.materialReferences)
            m.materialReferences.append(mr)
            m.standardMaterials.append(mat)
        out = []
        for j in ids:
            v = copy.copy(original[0])
            donor = vertices[j]
            for key in ('normal','tangent','sign','uv0','position'):
                setattr(v, key, copy.copy(getattr(donor,key)))
            for axis,shift in zip('xyz',offset):
                setattr(v.position,axis,getattr(v.position,axis)*scale+shift)
            for k in range(4):
                setattr(v,'boneWeight'+str(k),255 if k==0 else 0)
                setattr(v,'boneLookupIndex'+str(k),0)
            out.append(v)
        r = copy.copy(div.regions[0])
        r.firstVertexIndex = len(m.vertices)//fmt.size
        r.firstFaceVertexIndexIndex = len(div.faces)
        r.numberOfVertices, r.numberOfFaceVertexIndices = len(out),len(indices)
        r.numberOfBones = r.numberOfBoneLookupIndices = 1
        r.firstBoneLookupIndex = len(m.boneLookup)
        r.rootBoneIndex = target
        obj = copy.copy(div.objects[0])
        obj.regionIndex = len(div.regions)
        obj.materialReferenceIndex = materials[species]
        region_keys.append(group_key)
        div.objects.append(obj)
        div.regions.append(r)
        m.boneLookup.append(target)
        masks.setdefault(group_key,[]).append((len(div.faces),len(indices)))
        div.faces.extend(ids[i] for i in indices)
        m.vertices.extend(fmt.instancesToBytes(out))

    if core:
        attach('torso',core,'Carapace',range(1000),2,1.,(0,0,0))
    attach('crest',hydra,'Hydralisk',range(12,20),11,.55,(0,-.23,-.16))
    attach('crown',hydra,'Hydralisk',range(12,20),11,.43,(0,-.26,.03))
    for first, target, side in [(20,7,-1),(24,17,1)]:
        attach('blades',hydra,'Hydralisk',range(first,first+4),target,.68,(0,-.18,-.23))
        attach('extra',hydra,'Hydralisk',range(first,first+4),target,.65,(.05*side,-.17,-.08))
    attach('claws',claws,'Drone',range(23,27),17,1.,(0,0,0))
    attach('claws',claws,'Drone',range(27,31),7,1.,(0,0,0))
    for key,geo,side in [('hooks',hooks,range(28,31)),('tusks',tusks,range(33,35))]:
        attach(key,geo,key.title(),side,17,1.,(0,0,0))
        attach(key,geo,key.title(),[999],7,1.,(0,0,0))
    attach('back:optic',optic,'Overlord',[10],2,1.,(0,-.21,0))
    attach('spine:optic',optic,'Overlord',[10],2,1.,(0,.08,0))
    wings={}
    for first in (1,8):
        side=-1 if first==1 else 1
        wings[side,False,'Wing']=[len(div.regions)]
        attach('back:wings',muta,'Mutalisk',range(first,first+7),2,.77,(0,-.16,.02))
        wings[side,True,'Wing']=[len(div.regions)]
        attach('spine:wings',muta,'Mutalisk',range(first,first+7),2,.55,(0,.11,.18))
    attach('back:brood',eggs,'EggMonster',range(48,87),2,.44,(.023,-.39,.14))
    attach('spine:brood',eggs,'EggMonster',range(48,87),2,.49,(.025,-.03,.06))
    for side in (-1,1):
        attach('acid',eggs,'EggMonster',range(48,87),2,.29,(.32*side+.015,-.08,.10))
    texture_ids={}
    for key,(tex,pieces) in grafts().items():
        # Runtime substitutes Drone.dds in-place for unused texture references.
        token=texture_ids.setdefault(tex,"Wave"+format(len(texture_ids),"X"))
        assert len(token)==5, "M3 texture slots exhausted"
        for i,(target,geom) in enumerate(pieces):
            if key.endswith((':sail',':tendrils',':rudder',':streamers',':petals')):
                control=(1 if i==0 else -1, key.startswith("spine:"),"Tail" if key.endswith(':rudder') else "Fin")
                wings.setdefault(control,[]).append(len(div.regions))
            attach(key,geom,token,[0],target,1.,(0,0,0))
    animate(m,flying,wings)
    path = dest/f'{body}-{"air" if flying else "land"}.m3'
    original_method = m3.M3Structure.introduceIndexReferences
    seen = set()
    def once(obj, maker):
        if id(obj) not in seen:
            seen.add(id(obj))
            original_method(obj,maker)
    try:
        m3.M3Structure.introduceIndexReferences = once
        m3.saveAndInvalidateModel(m,str(path))
    finally:
        m3.M3Structure.introduceIndexReferences = original_method
    result = read(path)
    buf = path.read_bytes()
    faces = result.divisions[0].faces
    indices = struct.pack(f'<{len(faces)}H',*faces)
    assert buf.count(indices)==1
    assert len(result.bones)==54
    for st in result.sequenceTransformationCollections:
        assert set(st.animIds)==set(result.sts[st.stsIndex].animIds),st.name
    assert len(region_keys)==len(result.divisions[0].objects)
    manifest = dict(textures=texture_ids,donors={k:v[0] for k,v in grafts().items()},offset=buf.index(indices),sha256=hashlib.sha256(buf).hexdigest(),groups=masks,regions=region_keys)
    path.with_suffix('.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8')
    for mat in result.standardMaterials:
        if mat.name and mat.name.startswith('Spire'):
            assert mat.emisMult == 0 and not any(l.imagePath for l in mat.emissiveLayer)
    assert {'Stand','Walk','Attack'} <= {seq.name for seq in result.sequences}
    for i,region in enumerate(result.divisions[0].regions):
        assert region.firstBoneLookupIndex+region.numberOfBoneLookupIndices <= len(result.boneLookup)
        # Indices are local to REGN. Read only this slice instead of decoding
        # the entire model vertex buffer once for each of the 66 regions.
        start=region.firstFaceVertexIndexIndex
        faces=result.divisions[0].faces[start:start+region.numberOfFaceVertexIndices]
        assert len(faces)==region.numberOfFaceVertexIndices and len(faces)%3==0
        assert max(faces)<region.numberOfVertices
        assert region.firstVertexIndex+region.numberOfVertices<=len(result.vertices)//fmt.size
    for st in result.sequenceTransformationCollections:
        if not st.name.endswith('_full'):continue
        for bone in result.bones[-6:]:
            ref_id=st.animRefs[st.animIds.index(bone.rotation.header.animId)]
            assert ref_id>>16==3, (st.name,bone.name)
            curve=st.sd4q[ref_id & 65535]
            assert len(curve.frames)==len(curve.keys)>3
            assert max(max(getattr(q,a) for q in curve.keys)-min(getattr(q,a) for q in curve.keys)
                       for a in 'yz')>.08,(st.name,bone.name)
    print(path.name, len(result.divisions[0].regions), path.stat().st_size,flush=True)


if __name__ == '__main__':
    dest.mkdir(exist_ok=True)
    export_core('hooks',hooks,textureDir/'zergling_diffuse.dds')
    export_core('tusks',tusks,textureDir/'ultralisk_diffuse.dds')
    export_core('claws',claws,source_geometry('drone')[1])
    export_core('optic',optic,source_geometry('overlord')[1])
    # Build donor textures before the part GLBs, including on a clean checkout.
    for donor in {tex for tex,_ in grafts().values()}-{'tusks','hooks'}:
        (dest/(donor+'.dds')).write_bytes(source_geometry(donor)[1].read_bytes())
    export_grafts()
    for body in (sys.argv[1:] or sources):
        core=None
        if body in cores:
            core,tex=source_geometry(body)
            export_core(body,core,tex)
        for flying in (False,True):
            bake(body,flying,core)
