"""Offline conversion of the workspace M3 sources into independently selectable skinned meshes."""
from pathlib import Path
import struct,sys,json,io,math,collections
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'StarCraftIIAgent/tools/vendor/m3addon'))
import m3
from PIL import Image
out=Path(__file__).resolve().parents[1]/'apps/web/public/commander-stage/v1/abathur'
ref=root/'星际尖塔工作区/Legacy-Grafts/ref'
ap=root/'Mods/ArchipelagoTriggers.SC2Mod/Base.SC2Assets/AP_SH/Official'

def vec(p,n=3):
    v=[getattr(p,c) for c in 'xyzw'[:n]]
    if n==4:
        size=math.sqrt(sum(x*x for x in v))
        return [x/size for x in v]
    return v

def part(kind,i):
    if kind=='roach':
        if i in (1,2):return 'shell'
        if i in (11,12,13):return 'jaws'
        if i in (7,17):return 'sickles'
        return 'legs'
    if kind=='hydralisk':
        if 12<=i<=19:return 'crest'
        if 20<=i<=27:return 'blades'
    if kind=='mutalisk' and 1<=i<=14:return 'wings'

def build(path,diffuse):
    m=m3.loadModel(str(path),checkExpectedValue=False)
    binary=bytearray()
    views=[]; access=[]; meshes=[]; nodes=[]; anim=[]
    def view(data):
        views.append(dict(buffer=0,byteOffset=len(binary),byteLength=len(data)))
        binary.extend(data)
        binary.extend(bytes(-len(binary)%4))
        return len(views)-1
    def acc(rows,dtype='f',bounds=False):
        n=len(rows[0])
        content=b''.join(struct.pack('<'+str(n)+dtype,*row) for row in rows)
        field=dict(bufferView=view(content),componentType=5126 if dtype=='f' else 5123,
                   count=len(rows),type={1:'SCALAR',2:'VEC2',3:'VEC3',4:'VEC4',16:'MAT4'}[n])
        if bounds:
            field.update(min=list(map(min,zip(*rows))),max=list(map(max,zip(*rows))))
        access.append(field)
        return len(access)-1
    typ=m3.structures['VertexFormat'+hex(m.vFlags)].getVersion(0)
    vs=typ.createInstances(m.vertices,len(m.vertices)//typ.size)
    joints=[]; weights=[]; groups=collections.defaultdict(list)
    for r in m.divisions[0].regions:
        assert r.firstVertexIndex==len(joints)
        for v in vs[r.firstVertexIndex:r.firstVertexIndex+r.numberOfVertices]:
            w=[getattr(v,'boneWeight'+str(i))/255 for i in range(4)]
            joints.append([m.boneLookup[r.firstBoneLookupIndex+getattr(v,'boneLookupIndex'+str(i))] if w[i] else 0 for i in range(4)])
            weights.append(w)
        faces=m.divisions[0].faces[r.firstFaceVertexIndexIndex:r.firstFaceVertexIndexIndex+r.numberOfFaceVertexIndices]
        for k in range(0,len(faces),3):
            tri=[i+r.firstVertexIndex for i in faces[k:k+3]]
            vote=collections.Counter()
            for i in tri:
                for j,w in zip(joints[i],weights[i]):
                    vote[part(path.stem,j)]+=w
            component=vote.most_common(1)[0][0]
            if component:groups[component].extend(tri)
    channels=[('translation','location',3),('scale','scale',3),('rotation','rotation',4)]
    roots=[]
    for i,b in enumerate(m.bones):
        nodes.append(dict(name=b.name,**{k:vec(getattr(b,f).initValue,n) for k,f,n in channels}))
        if b.parent<0:roots.append(i)
        else:nodes[b.parent].setdefault('children',[]).append(i)
    ibm=acc([[getattr(getattr(b.matrix,c),d) for c in 'xyzw' for d in 'xyzw'] for b in m.absoluteInverseBoneRestPositions])
    for name,tri in groups.items():
        indices=list(dict.fromkeys(tri)); remap={x:i for i,x in enumerate(indices)}
        vertices=[vs[i] for i in indices]
        attrs=dict(POSITION=acc([vec(v.position) for v in vertices],bounds=True),
                   NORMAL=acc([vec(v.normal) for v in vertices]),
                   TEXCOORD_0=acc([[v.uv0.x/2048,v.uv0.y/2048] for v in vertices]),
                   JOINTS_0=acc([joints[i] for i in indices],'H'),
                   WEIGHTS_0=acc([weights[i] for i in indices]))
        roots.append(len(nodes));nodes.append(dict(name=name,mesh=len(meshes),skin=0))
        meshes.append(dict(primitives=[dict(attributes=attrs,indices=acc([[remap[i]] for i in tri],'H'),material=0)]))
    for st in m.sequenceTransformationCollections:
        clip={'Stand_full':'Idle','Walk_full':'Walk','Attack_full':'Attack'}.get(st.name)
        if not clip:continue
        curves=dict(zip(st.animIds,st.animRefs))
        tracks=[]; samples=[]
        for i,b in enumerate(m.bones):
            for k,f,n in channels:
                index=curves.get(getattr(b,f).header.animId)
                if index is None:continue
                track=(st.sd4q if n==4 else st.sd3v)[index&65535]
                frames=dict(zip(track.frames,track.keys))
                if not frames:continue
                times=sorted(frames)
                tracks.append(dict(sampler=len(samples),target=dict(node=i,path=k)))
                samples.append(dict(input=acc([[x/1000] for x in times],bounds=True),output=acc([vec(frames[x],n) for x in times])))
        anim.append(dict(name=clip,channels=tracks,samplers=samples))
    img=io.BytesIO()
    Image.open(diffuse).convert('RGB').save(img,'PNG')
    image=view(img.getvalue())
    data=dict(asset={'version':'2.0'},scenes=[dict(nodes=roots)],scene=0,nodes=nodes,animations=anim,meshes=meshes,
              skins=[dict(joints=list(range(len(m.bones))),inverseBindMatrices=ibm)],accessors=access,
              buffers=[dict(byteLength=len(binary))],bufferViews=views,images=[dict(bufferView=image,mimeType='image/png')],
              textures=[dict(source=0)],materials=[dict(doubleSided=True,pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),metallicFactor=0,roughnessFactor=.54))])
    js=json.dumps(data,separators=(',',':')).encode()
    js+=b' '*(-len(js)%4)
    (out/(path.stem+'.glb')).write_bytes(struct.pack('<4sIIII',b'glTF',2,len(js)+len(binary)+28,len(js),0x4e4f534a)+js+struct.pack('<II',len(binary),0x004e4942)+binary)
    print(path.stem,{k:len(v)//3 for k,v in groups.items()})
build(ref/'roach.m3',ref/'roach_diffuse.dds')
for sub,name in [('333e7cc50e36','hydralisk'),('fff79f1d8573','mutalisk')]:
    build(ap/sub/(name+'.m3'),ap/'8b04c27bdbbe'/(name+'_diffuse.dds'))

