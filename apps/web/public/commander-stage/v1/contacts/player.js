// Use the portrait camera as the reference for key, fill and rim.
function lightPortrait(scene,camera){
  scene.add(camera);
  scene.add(new T.AmbientLight(0xe1edff,.9));
  for(const [x,y,z,color,power] of [
    [-.56,.72,1,0xffeee1,2.86],
    [.75,.2,.68,0xd2e4ff,1.45],
    [.65,.56,-.82,0xa7d6ff,3.15],
  ]){
    const lamp=new T.DirectionalLight(color,power);
    lamp.position.set(x,y,z);
    camera.add(lamp,lamp.target);
  }
}

// Optical framing adjustments only. Keep the original perspective and camera tracks.
const framing={
  horner:[.94,0,0],swann:[.88,0,0],stetmann:[.94,0,0],hill:[.94,0,0],
  tosh:[.94,0,0],hanson:[.95,0,0],valerian:[.94,0,0],mira:[.95,0,0],
  zeratul:[.86,0,0],artanis:[.84,0,0],kerrigan:[.9,0,0],
  tychus:[1.31,0,-.045],stukov:[.86,-.07,0]
};
import * as T from "../Commanders/vendor/three.module.js";

// Several legacy SC2 slots point to packed normals or team colour masks.
const specMap = part => part.spec?.includes("_spec") ? part.spec : null;
const url = name => new URL(name, import.meta.url);
export async function play(canvas, id, signal) {
  const response = await fetch(url(id+".bin"), {signal});
  if (!response.ok) throw Error("Missing portrait: "+id);
  const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
  const {cam,bones,tracks,parts,clip,duration} = await new Response(stream).json();
  signal.throwIfAborted();
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(cam.fovDegrees,1,cam.near,cam.far);
  camera.position.fromArray(cam.position);
  camera.quaternion.fromArray(cam.rotationXYZW).normalize();
  const joints = bones.map(([,p,q,s])=>{
    const b=new T.Bone();
    b.position.fromArray(p); b.quaternion.fromArray(q); b.scale.fromArray(s);
    return b;
  });
  bones.forEach(([parent],i)=>(joints[parent] ?? scene).add(joints[i]));
  const skeleton=new T.Skeleton(joints,bones.map(b=>new T.Matrix4().fromArray(b[4])));
  const curves=tracks.map(([i,prop,times,values])=>{
    const Track=prop==="quaternion"?T.QuaternionKeyframeTrack:T.VectorKeyframeTrack;
    const curve=new Track(prop,times,values).createInterpolant();
    const target=(joints[i] ?? camera)[prop];
    return t=>target.fromArray(curve.evaluate(t));
  });
  const [zoom,dx,dy]=framing[id] ?? [1,0,0];
  camera.zoom=zoom;
  camera.setViewOffset(1,1,dx,dy,1,1);
  lightPortrait(scene,camera);
  const resources=new Set([skeleton]);
  let frame,observer,renderer;
  function dispose(){
    cancelAnimationFrame(frame);
    observer?.disconnect();
    for(const resource of resources) resource.dispose();
    renderer?.dispose();
    renderer?.forceContextLoss();
  }
  signal.addEventListener("abort",dispose,{once:true});
  const textures=new Map();
  const loader=new T.TextureLoader(), pending=[];
  for(const part of parts) for(const name of [part.map,part.glow,part.normal,specMap(part)]){
    if(!name || textures.has(name)) continue;
    let texture;
    pending.push(new Promise((resolve,reject)=>{
      texture=loader.load(url(name).href,resolve,undefined,reject);
    }));
    texture.flipY=false;
    texture.colorSpace=name===part.normal || name===part.spec ? T.NoColorSpace : T.SRGBColorSpace;
    texture.anisotropy=4;
    texture.wrapS=texture.wrapT=T.RepeatWrapping;
    resources.add(texture);
    textures.set(name,texture);
  }
  await Promise.all(pending);
  signal.throwIfAborted();
  for(const p of parts){
    const geo=new T.BufferGeometry();
    geo.setAttribute("position",new T.Float32BufferAttribute(p.pos,3));
    geo.setAttribute("uv",new T.Float32BufferAttribute(p.uv,2));
    geo.setAttribute("skinIndex",new T.Uint16BufferAttribute(p.joints,4));
    geo.setAttribute("skinWeight",new T.Uint8BufferAttribute(p.weights,4,true));
    geo.setIndex(p.faces);geo.computeVertexNormals();
    const mat=new T.MeshPhongMaterial({
      map:textures.get(p.map)??null,color:p.map?0xffffff:0x283542,
      emissiveMap:textures.get(p.glow)??null,emissive:p.glow?0xffffff:0,
      emissiveIntensity:1.25,side:T.DoubleSide,
      normalMap:textures.get(p.normal)??null,normalScale:new T.Vector2(.49,-.49),
      specularMap:textures.get(specMap(p))??null,shininess:Math.max(18,p.shine),
      specular:new T.Color().setScalar(specMap(p)?Math.min(.095,p.strength*.07):0),
      alphaTest:p.cutout ? .36 : 0,transparent:p.glass,opacity:p.glass ? .095 : 1,depthWrite:!p.glass
    });
    mat.alphaToCoverage=!!p.cutout;
    resources.add(geo);resources.add(mat);
    const mesh=new T.SkinnedMesh(geo,mat);
    mesh.bind(skeleton,new T.Matrix4());
    mesh.frustumCulled=false;

    scene.add(mesh);
  }
  renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true,powerPreference:"low-power"});
  renderer.setClearColor(0,0);
  renderer.outputColorSpace=T.SRGBColorSpace;
  renderer.setSize(512,512,false);
  renderer.toneMapping=T.LinearToneMapping;
  renderer.toneMappingExposure=1.02;
  let last=0,time=0;
  function tick(now){
    if(now-last>=1000/30){
      time=(time+Math.min((now-last)/1000,.1))%duration;
      last=now;
      for(const apply of curves)apply(time);
      camera.quaternion.normalize();
      renderer.render(scene,camera);
      canvas.dataset.clip=clip;
    }
    frame=requestAnimationFrame(tick);
  }
  observer=new IntersectionObserver(([entry])=>{
    cancelAnimationFrame(frame);
    if(entry.isIntersecting && !signal.aborted)frame=requestAnimationFrame(tick);
  });
  observer.observe(canvas);
}
