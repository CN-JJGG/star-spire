import * as T from 'three';
import { GLTFLoader } from '../../../theme/Commanders/primal/GLTFLoader.js';
import { OrbitControls } from '../../../theme/Commanders/primal/OrbitControls.js';

const send = data => chrome.webview.postMessage(data);
const canvas = document.querySelector('canvas');
const renderer = new T.WebGLRenderer({canvas, alpha:true, antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
renderer.toneMapping = T.ACESFilmicToneMapping;
const scene = new T.Scene(), camera = new T.PerspectiveCamera(36, 1, .03, 60);
const orbit = new OrbitControls(camera, canvas);
orbit.enablePan = false;
orbit.minDistance = 1.6;
orbit.maxDistance = 6;
function reset() {
  orbit.target.set(0,.52,.1);
  camera.position.set(2.65,2.10,3.32);
  orbit.update();
}
reset();
scene.add(new T.HemisphereLight(0xe0fff4,0x73597b,2.4));
for (const [color,x,y,z] of [[0xffedd7,4,6,4],[0x6affcd,-3,2,-4]]) {
  const light = new T.DirectionalLight(color,x > 0 ? 2.8 : 1.7);
  light.position.set(x,y,z);
  scene.add(light);
}
for (const radius of [.86,.90,1.06]) {
  const ring = new T.Mesh(new T.RingGeometry(radius-.006,radius,96),
    new T.MeshBasicMaterial({color:0x79ffc4,transparent:true,opacity:.28,side:T.DoubleSide}));
  ring.rotation.x = -Math.PI/2;
  ring.position.y = -.065;
  scene.add(ring);
}
const loader = new GLTFLoader();
const base = '/Runtime/Archipelago/slay_dehaka_preview/model-preview/assets/';
async function load(id) {
  if (id.startsWith('organ-')) return loader.loadAsync(base + id + '.glb');
  const g = await loader.loadAsync(new URL('./'+id+'.glb',import.meta.url).href);
  g.scene.rotation.x=-Math.PI/2;
  return g;
}
function animate(g) {
  const mixer = new T.AnimationMixer(g.scene);
  let current;
  const play = name => {
    const clip = g.animations.find(a=>a.name===name) ?? g.animations.find(a=>a.name==='Idle') ?? g.animations[0];
    if (!clip || current===clip) return;
    current=clip;
    mixer.stopAllAction();
    mixer.clipAction(clip).reset().play();
    mixer.update(0);
  };
  play('Idle');
  g.scene.updateMatrixWorld(true);
  return {mixer,play};
}
const host = await load('roach');
// The bind pose is fixed. Loading another piece during an attack must
// never bake that frame's joint offset into its attachment.
host.scene.updateMatrixWorld(true);
const jointRest=new Map();
host.scene.traverse(n=>jointRest.set(n.name,n.matrixWorld.clone().invert()));
const main = animate(host);
scene.add(host.scene);
const bone = name => host.scene.getObjectByName(name);
const anchors = {head:bone('BoneHead'), arms:bone('bone_root'),legs:bone('bone_root'), back:bone('BoneButt'), flanks:bone('BoneButt')};
Object.assign(anchors,{crown:anchors.head, extra:anchors.arms, spine:anchors.back});
const limbs = ['BoneSlicer_L','BoneSlicer_R'].map(bone);
const limbRest = limbs.map(b=>b.matrixWorld.clone().invert());
const rest = Object.fromEntries(Object.entries(anchors).map(([k,b])=>[k,b.matrixWorld.clone().invert()]));
// These three components share the shell's skin, so every boundary vertex
// follows the same skeleton regardless of the active animation.
const native={jaws:'head',sickles:'arms',legs:'legs'};
for (const id of Object.keys(native)) bone(id).visible=false;
host.scene.traverse(o=>{if(o.isMesh)o.frustumCulled=false;});
const shell = bone('shell');
const defs = {
  hooks: ['bodies/hooks','arms',[0,0,0],1],
  tusks: ['bodies/tusks','extra',[0,0,0],1],
  claws: ['bodies/claws','arms',[0,0,0],1],
  optic: ['bodies/optic','back',[0,0,.21],1],
  rearOptic: ['bodies/optic','spine',[0,0,-.08],1],
  crown: ['hydralisk','crown',[0,.512,.446],.395,'Head','crest'],
  extra: ['hydralisk','extra',[0,.58,.17],.65,'SpineUp03','blades'],
  rearWings: ['mutalisk','spine',[0,.59,-.35],.55,'Bone_Body01','wings'],
  rearBrood: ['organ-brood_sac','spine',[0,.64,-.30],.24],
  crest: ['hydralisk','head',[0,.405,.52],.50,'Head'],
  blades: ['hydralisk','arms',[0,.46,.18],.68,'SpineUp03'],
  wings: ['mutalisk','back',[0,.59,-.045],.77,'Bone_Body01'],
  brood: ['organ-brood_sac','back',[0,.66,.13],.22],
  acid: [null,'flanks'],
};
// Socket covers use the same rest transform as the neighbouring shell.
const bulb=new T.SphereGeometry(1,20,14);
// A shared, periodic membrane pattern keeps the seams and sacs from looking smooth.
const pixels=new Uint8Array(128*128*4);
for(let y=0;y<128;y++)for(let x=0;x<128;x++) {
  const u=x*Math.PI/64,v=y*Math.PI/64;
  const a=u*7+Math.sin(3*v)+.35*Math.cos(13*v+u);
  const fold=Math.abs(Math.sin(a)+.25*Math.sin(3*a+v*5));
  const light=(.18+.72*Math.min(1,fold*2.3))*(.78+.18*Math.sin(v*4+Math.cos(3*u))+.04*Math.sin(u*49+v*35));
  pixels.set([255*light,255*light,255*light,255],4*(128*y+x));
}
const membrane=new T.DataTexture(pixels,128,128);
membrane.magFilter=T.LinearFilter;
membrane.minFilter=T.LinearMipmapLinearFilter;
membrane.generateMipmaps=true;
membrane.needsUpdate=true;
const tissue=new T.MeshStandardMaterial({color:0x542c35,map:membrane,roughness:.68});
const chitin=new T.MeshStandardMaterial({color:0x473839,map:membrane,roughness:.52});
const venom=new T.MeshStandardMaterial({color:0x88ac26,map:membrane,roughness:.52});
function lobe(parent,mat,x,y,z,w,h,d) {
  const piece=new T.Mesh(bulb,mat);
  piece.position.set(x,y,z);
  piece.scale.set(w,h,d);
  parent.add(piece);
  return piece;
}
function socket(slot) {
  const cover=new T.Group();
  cover.matrixAutoUpdate=false;
  cover.matrix.copy(rest[slot]);
  anchors[slot].add(cover);
  return cover;
}
const core=socket('arms');
lobe(core,tissue,0,.42,.056,.235,.185,.305);
lobe(core,chitin,0,.43,.26,.16,.137,.112);
for(const side of [-1,1]) {
  for (let i=0;i<3;i++) {
    lobe(core,chitin,side*.162,.365,.163-i*.138,.079,.097,.077);
  }
}
function paired(id) {
  const pair=socket(id==='acid'?'flanks':'back');
  pair.visible=false;
  for(const side of [-1,1]) {
    if(id==='wings') {
      lobe(pair,tissue,side*.125,.578,-.059,.104,.138,.115);
      lobe(pair,chitin,side*.153,.611,-.056,.096,.10,.103);
      continue;
    }
    const sac=new T.Group();
    sac.position.set(side*.261,.493,-.114);
    sac.rotation.z=-side*.34;
    sac.scale.set(.85,.89,.84);
    pair.add(sac);
    lobe(sac,chitin,0,0,0,.119,.18,.183);
    for(let i=-1;i<2;i++) {
      lobe(sac,venom,side*.065,.025,.088*i,.089,.139-.026*Math.abs(i),.071);
      lobe(sac,tissue,side*.065,-.072,.088*i,.071,.059,.069);
    }
    lobe(sac,chitin,side*.042,.117,-.012,.078,.046,.144);
  }
  return pair;
}
// Convert the M3 bind-pose scaling into the preview's Y-up world.
function shapeMatrix(slot) {
  const shape=state.shapes?.[slot];
  if(!shape)return null;
  const [x,y,z,px,py,pz]=shape;
  return new T.Matrix4().makeScale(x,z,y).setPosition(px*(1-x),pz*(1-z),-py*(1-y));
}
const bindPositions = new WeakMap();
function reshape(geometry,slot) {
  const pos=geometry.attributes.position;
  if(!bindPositions.has(pos))bindPositions.set(pos,pos.array.slice());
  const original=bindPositions.get(pos);
  pos.array.set(original);
  const shape=state.shapes?.[slot];
  if(shape){
    const [sx,sy,sz,px,py,pz]=shape;
    for(let i=0;i<pos.count;i++){
      const x=pos.getX(i),y=pos.getY(i),z=pos.getZ(i);
      const blend=slot==='head'?T.MathUtils.clamp((-y-.45)*9,0,1):slot==='legs'?T.MathUtils.clamp((.35-z)*5,0,1):1;
      pos.setXYZ(i,x+(x-(x>=0?px:-px))*(sx-1)*blend,y+(y-py)*(sy-1)*blend,z+(z-pz)*(sz-1)*blend);
    }
  }
  pos.needsUpdate=true;
}
const cache = new Map();
let state={parts:{},motion:'Idle',effects:true}, serial=0;
async function articulated(id) {
  const g=await load('bodies/'+id);
  g.scene.updateMatrixWorld(true);
  const src=g.scene.children[0], rear=id.startsWith('part-spine-');
  const tail=id.endsWith('-rudder'), mobile=tail || /-(sail|tendrils|streamers|petals)$/.test(id);
  const pieces=src.userData.bindings.map(([name,start,count],i)=>{
    const geometry=src.geometry.clone();
    geometry.setDrawRange(start,count);
    const mesh=new T.Mesh(geometry,src.material);
    mesh.visible=mesh.frustumCulled=mesh.matrixAutoUpdate=false;
    const bind=new T.Matrix4().multiplyMatrices(jointRest.get(name),src.matrixWorld);
    mesh.matrix.copy(bind);
    bone(name).add(mesh);
    const side=i===0?1:-1;
    const pivot=new T.Matrix4().makeTranslation(tail?0:side*.165,rear?.32:-.061,tail?.66:.65);
    return {mesh,side,base:bind.multiply(pivot),undo:pivot.clone().invert()};
  });
  const rotate=new T.Matrix4();
  let phase=rear?.73:0;
  return {
    show(v){for(const {mesh} of pieces) mesh.visible=v;},
    update(dt){
      if(!mobile)return;
      phase+=dt*2*Math.PI/(state.motion==='Walk'?.73:1.55);
      const pulse=Math.sin(phase), attack=state.motion==='Attack';
      for(const {mesh,side,base,undo} of pieces){
        if(tail)rotate.makeRotationZ(T.MathUtils.degToRad((attack?19:10)*pulse));
        else rotate.makeRotationY(T.MathUtils.degToRad(-side*(7+(attack?17:10)*pulse)));
        mesh.matrix.copy(base).multiply(rotate).multiply(undo);
        mesh.matrixWorldNeedsUpdate=true;
      }
    }
  };
}
async function component(id) {
  if(id.startsWith('part-'))return articulated(id);
  if (native[id]) return {update(){},show(value){bone(id).visible=value;if(value)reshape(bone(id).geometry,native[id]);}};
  if (id==='acid') {
    const sacs=paired(id);
    let phase=0;
    return {
      show(value){
        sacs.visible=value;
        if(value){
          const [x,y,z,px,py,pz]=state.shapes?.flanks??[1,1,1,0,0,0];
          sacs.matrix.copy(rest.flanks).multiply(new T.Matrix4().makeScale(x,z,y)
            .setPosition(0,pz*(1-z),-py*(1-y)));
          sacs.matrixWorldNeedsUpdate=true;
          for(const side of sacs.children)side.position.x=Math.sign(side.position.x)*(.261+px*(1/x-1));
        }
      },
      update(dt){
        phase+=dt*2.2;
        for(const side of sacs.children)side.scale.y=.89+.05*Math.sin(phase);
      }
    };
  }
  const [file,slot,pos,size,source,mesh=id]=id.startsWith('body:') ? ['bodies/'+id.slice(5),'back',[0,0,0],1] : defs[id];
  const g=await load(file);
  if (['claws','hooks','tusks'].includes(id)) {
    // These pairs use the two slicer pivots in the native M3. Split once,
    // keeping the original skin texture and both articulated transforms.
    const src=g.scene.children[0];
    const pos=src.geometry.attributes.position, idx=src.geometry.index;
    const sides=[[],[]];
    for(let i=0;i<idx.count;i+=3) {
      const a=idx.getX(i), b=idx.getX(i+1), c=idx.getX(i+2);
      sides[Number(pos.getX(a)+pos.getX(b)+pos.getX(c)<0)].push(a,b,c);
    }
    g.scene.updateMatrixWorld(true);
    const pieces=sides.map((indices,i)=>{
      const part=new T.Mesh(src.geometry.clone().setIndex(indices),src.material);
      part.matrixAutoUpdate=false;
      part.frustumCulled=false;
      part.visible=false;
      part.matrix.multiplyMatrices(limbRest[i],src.matrixWorld);
      limbs[i].add(part);
      return part;
    });
    return {show(v){for(const part of pieces){
      part.visible=v;
      if(v)reshape(part.geometry,slot);
    }},update(){}};
  }
  const anim=animate(g);
  if(source && !g.scene.getObjectByName(mesh))throw Error(id);
  g.scene.traverse(o=>{
    if (!o.isMesh) return;
    o.frustumCulled=false;
    if(source)o.visible=o.name===mesh;
  });
  const group=new T.Group();
  group.matrixAutoUpdate=false;
  group.visible=false;
  group.add(g.scene);
  scene.add(group);
  const origin=source && g.scene.getObjectByName(source);
  const bind=origin?.matrixWorld.clone();
  const offset=new T.Matrix4().makeScale(size,size,size);
  if (origin) offset.multiply(new T.Matrix4().makeTranslation(...new T.Vector3().setFromMatrixPosition(bind).negate().toArray()));
  offset.setPosition(new T.Vector3().setFromMatrixPosition(offset).add(new T.Vector3(...pos)));
  const roots=mesh==='wings' ? paired('wings') : null;
  if (id==='rearWings') for (const c of roots.children) c.position.z-=.25;
  let shape;
  const inverse = new T.Matrix4();
  let phase=0;
  function update(dt) {
    const clip = mesh==='blades' ? state.motion : 'Idle';
    anim.play(clip);
    // The airborne downstroke clips through the ground on a roach.
    // Sweep smoothly through the raised portion of this GLB's Idle clip.
    if (mesh==='wings') {
      phase=(phase+dt*(id==='rearWings'?4.8:4.4)*(state.flying && state.motion==='Walk'?1.6:1))%(2*Math.PI);
      anim.mixer.setTime(.27+.12*Math.cos(phase));
    } else anim.mixer.update(dt);
    group.matrix.multiplyMatrices(anchors[slot].matrixWorld,rest[slot]);
    if(shape)group.matrix.multiply(shape);
    group.matrix.multiply(offset);
    if(origin) {
      // Cancel whole-body donor motion without cancelling articulation.
      origin.updateWorldMatrix(true,false);
      const local=inverse.copy(group.matrixWorld).invert().multiply(origin.matrixWorld);
      group.matrix.multiply(bind).multiply(local.invert());
    }
    group.matrixWorldNeedsUpdate=true;
  }
  return {update, show(value){
    shape=source&&mesh==='crest'?shapeMatrix('crown'):id.startsWith('body:')?null:shapeMatrix(slot);
    group.visible=value;if(roots)roots.visible=value;}};
}
const visible=new Map();
async function setParts(ids) {
  const revision=++serial;
  const results=await Promise.allSettled(ids.map(id=>{
    if(!cache.has(id))cache.set(id,component(id).catch(e=>{cache.delete(id);throw e;}));
    return cache.get(id);
  }));
  if(revision!==serial)return;
  shell.visible=!ids.some(id=>id.startsWith('body:'));
  core.visible=shell.visible;
  visible.forEach(c=>c.show(false));visible.clear();
  results.forEach((res,i)=>{
    if(res.status==='fulfilled'){visible.set(ids[i],res.value);res.value.show(true);}
    else console.error(res.reason);
  });
  pending = {revision, ok:visible.size===ids.length};
}
chrome.webview.addEventListener('message',({data})=>{
  if(data.reset)return reset();
  if(!data.parts)return;
  if(!!data.picking!==!!state.picking) {
    reset();
    if(data.picking)camera.position.lerp(orbit.target,.48);
    orbit.update();
  }
  camera.zoom=data.motion==='Attack' ? .69 : data.flying ? .85 : 1;
  camera.updateProjectionMatrix();
  state=data;
  main.play(state.motion==='Walk' && !state.parts.legs ? 'Idle' : state.motion);
  const p=data.parts;
  const ids=Object.entries(p).flatMap(([slot,id])=>{
    if(!native[id] && !defs[id] && id!=='acid'){
      const prefix=slot==='spine'||slot==='back'?slot+'-':'';
      const part='part-'+prefix+id;
      return slot==='legs'?['legs',part]:[part];
    }
    if(slot==='spine')return id==='wings'?'rearWings':id==='optic'?'rearOptic':'rearBrood';
    if(id==='crest' && p.head)return 'crown';
    if(id==='blades' && p.arms)return 'extra';
    return id;
  });
  if(data.body && data.body!=='roach')ids.push('body:'+data.body);
  setParts(ids);
});
window.addEventListener('keydown',e=>{if(e.key==='Escape')send({type:'escape'});});
const offsets={head:[0,.41,.45],arms:[.23,.45,.26],legs:[.23,.28,.08],back:[.15,.65,.06],spine:[0,.63,-.32],crown:[0,.64,.37],extra:[.32,.50,.17],flanks:[.34,.52,-.11]};
const point=new T.Vector3(), matrix=new T.Matrix4();
let last=0,pinTime=0,pending;
function draw(t) {
  requestAnimationFrame(draw);
  if(document.hidden || t-last<32)return;
  const dt=state.effects?Math.min(.06,(t-last)/1000):0;
  last=t;
  const flying=state.flying;
  host.scene.position.y=flying ? .16+(state.effects ? .035*Math.sin(t*(state.motion==='Walk' ? .006 : .003)):0):0;
  main.mixer.update(dt);
  host.scene.updateMatrixWorld(true);
  visible.forEach(c=>c.update(dt));
  orbit.update();
  renderer.render(scene,camera);
  if(pending && pending.revision===serial) {
    send(pending.ok ? {type:'loaded'} : {type:'failed',error:'部分组件加载失败，请重新试装'});
    pending=null;
  }
  if(state.picking || t-pinTime<64)return;
  pinTime=t;
  const points={};
  for(const [k,pos] of Object.entries(offsets)) {
    point.set(...pos).applyMatrix4(matrix.multiplyMatrices(anchors[k].matrixWorld,rest[k])).project(camera);
    points[k]=[T.MathUtils.clamp((point.x+1)*50,0,100),T.MathUtils.clamp((1-point.y)*50,0,100)];
  }
  send({type:'pins',points});
}
new ResizeObserver(()=>{
  renderer.setSize(innerWidth,innerHeight,false);
  camera.aspect=innerWidth/Math.max(1,innerHeight);
  camera.updateProjectionMatrix();
}).observe(document.body);
send({type:'ready'});
requestAnimationFrame(draw);
