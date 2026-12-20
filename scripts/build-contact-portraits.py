"""Build Raynor contact assets from the extracted SC2 portrait package."""
from pathlib import Path
import sys,json,gzip,math
root=Path(__file__).resolve().parents[2]
src=root/'outputs/RaynorContacts'
sys.path.insert(0,str(src))
from source import file,m3,layer; data=json.loads((src/'contacts-void.json').read_text())
sys.path.append(str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages'))
from PIL import Image
import numpy as np
from functools import cache
@cache
def normal_map(path):
 if not path:return None
 im=Image.open(src/path).convert('RGBA')
 im.thumbnail((768,768))
 # SC2 stores tangent X in alpha and Y in green.
 a=np.array(im,dtype=np.float32)/127.5-1
 x,y=a[:,:,3],a[:,:,1]
 z=np.sqrt(np.clip(1-x*x-y*y,0,1))
 name=Path(path).stem+'-xyz.webp'
 Image.fromarray(((np.stack([x,y,z],axis=2)+1)*127.5).astype('uint8')).save(dest/name,quality=94)
 return name
dest=Path(__file__).resolve().parents[1]/'apps/web/public/commander-stage/v1/contacts'
dest.mkdir(exist_ok=True,parents=True)
def vec(v,n=3):
 a=[getattr(v,c) for c in 'xyzw'[:n]]
 if n==4:
  length=math.sqrt(sum(x*x for x in a)) or 1
  return [x/length for x in a]
 return a
@cache
def texture(path,mask='',channel=0):
 if not path:return None
 name=Path(path).stem+('-'+Path(mask).stem+str(channel) if mask else '')+'.webp'
 im=Image.open(src/path).convert('RGB')
 if mask:
  alpha=Image.open(src/mask).convert('RGBA').getchannel({3:'R',4:'G',5:'B'}.get(channel,'A'))
  im.putalpha(alpha.resize(im.size))
 im.thumbnail((1024,1024))
 im.save(dest/name,quality=92)
 return name
for key,cam in json.loads((src/'stand-void.json').read_text()).items():
 r=data[key]
 m=m3.loadModel(str(file(r['model'])),False)
 anim=m3.loadModel(str(file(r['animations'][0])),False) if r['animations'] else m
 st=next(s for s in anim.sequenceTransformationCollections if s.name==cam['sequence'] or (cam['sequence']=='init' and 'stand' in s.name.lower()))
 curves=dict(zip(st.animIds,st.animRefs))
 bones=[];tracks=[]
 def track(i,prop,a,quat=False):
  idx=curves.get(a.header.animId)
  n=4 if quat else 3
  if idx is None:return vec(a.initValue,n)
  block=(st.sd4q if quat else st.sd3v)[idx&65535]
  frames={t/1000:vec(k,n) for t,k in zip(block.frames,block.keys)}
  times=sorted(frames)
  if len(times)>1 and any(frames[t]!=frames[times[0]] for t in times):
   tracks.append([i,prop,times,[c for t in times for c in frames[t]]])
  return frames[times[0]]
 for i,b in enumerate(m.bones):
  inv=m.absoluteInverseBoneRestPositions[i].matrix
  bones.append([b.parent,track(i,'position',b.location),track(i,'quaternion',b.rotation,True),track(i,'scale',b.scale),[getattr(getattr(inv,c),d) for c in 'xyzw' for d in 'xyzw']])
 typ=m3.structures['VertexFormat'+hex(m.vFlags)].getVersion(0)
 vs=typ.createInstances(m.vertices,len(m.vertices)//typ.size)
 div=m.divisions[0];parts=[]
 for o in div.objects:
  ref=m.materialReferences[o.materialReferenceIndex]
  if ref.materialType==3:ref=m.materialReferences[m.compositeMaterials[ref.materialIndex].sections[0].materialReferenceIndex]
  if ref.materialType!=1:continue
  mat=m.standardMaterials[ref.materialIndex]
  diff=layer(mat,'diffuse');alpha=layer(mat,'alphaMask');emis=layer(mat,'emissive')
  if '_bg' in diff or mat.blendMode>=2 or 'smoke' in diff or 'lens' in mat.name.lower():continue
  reg=div.regions[o.regionIndex];pos=[];uv=[];joints=[];weights=[]
  for v in vs[reg.firstVertexIndex:reg.firstVertexIndex+reg.numberOfVertices]:
   pos.extend(vec(v.position));uv.extend([v.uv0.x/2048,v.uv0.y/2048])
   for j in '0123':
    w=getattr(v,'boneWeight'+j)
    joints.append(m.boneLookup[reg.firstBoneLookupIndex+getattr(v,'boneLookupIndex'+j)] if w else 0)
    weights.append(w)
  faces=div.faces[reg.firstFaceVertexIndexIndex:reg.firstFaceVertexIndexIndex+reg.numberOfFaceVertexIndices]
  glow=emis and emis!=diff and 'spec' not in emis and (key!='tychus' or 'cigar' in emis)
  parts.append(dict(pos=pos,uv=uv,joints=joints,weights=weights,faces=faces,
   map=texture(diff,alpha,mat.alphaMaskLayer[0].colorChannelSetting if alpha else 0),
   glow=texture(emis) if glow else None,cutout=bool(alpha),glass=key=='hanson' and mat.name=='Standard_243',
   normal=normal_map(layer(mat,'normal')),spec=texture(layer(mat,'specular')),shine=mat.specularity,strength=mat.specMult))
 shot=next(c for c in r['cameras'] if c['name'] in ('CameraPortrait','CameraPortait'))
 for t in shot['tracks']:
  if t['sequence']==st.name and len(t['ms'])>1:
   tracks.append([-1,'position' if t['channel']=='location' else 'quaternion',[x/1000 for x in t['ms']],[v for row in t['values'] for v in row]])
 seq=next(s for s in anim.sequences if s.name==st.name.removesuffix('_full'))
 duration=(seq.animEndInMS-seq.animStartInMS)/1000
 assert duration>0 and tracks
 payload=dict(cam=cam,bones=bones,tracks=tracks,parts=parts,clip=st.name,duration=duration)
 (dest/(key+'.bin')).write_bytes(gzip.compress(json.dumps(payload,separators=(',',':'),allow_nan=False).encode(),mtime=0))
 Image.open(src/'transparent'/(key+'.png')).resize((384,384),Image.Resampling.LANCZOS).save(dest/(key+'.webp'),quality=92)
 print(key,st.name,duration,len(tracks))
