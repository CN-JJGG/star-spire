import * as T from './vendor/three.module.js';

import {loadWarp} from './warp.js';
import {lobbyLights,sceneVector} from './lighting.js';
import {attachParticles} from './attached-particles.js';
const commanders=new Set(['raynor','kerrigan','artanis','mengsk','stukov','dehaka']);

async function fetchFile(path, signal) {
    const response = await fetch(path,{signal});
    if (!response.ok) throw Error(path + ' ' + response.status);
    return response;
}

async function loadActor(id, signal, renderer) {
    const [meta, skin, settings] = await Promise.all([
        fetchFile(id+'.json',signal).then(r=>r.json()),
        fetchFile(id+'.skin.gz',signal).then(r=>new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()),
        fetchFile(id+'.materials.json',signal).then(r=>r.json())
    ]);
    const group=new T.Group(), root=new T.Group();
    group.add(root);
    root.rotation.x=-Math.PI/2;
    const shot=settings.shot,lights=lobbyLights(settings.lights,shot.ambient);
    group.rotation.y=T.MathUtils.degToRad(shot.facing+90);
    group.position.copy(sceneVector(shot.position));
    group.scale.set(shot.scale[0],shot.scale[2],shot.scale[1]);
    const bones=Array.from({length:meta.bones},()=>new T.Bone());
    const skeleton=new T.Skeleton(bones);
    const textures=new Map(), materials=new Map();
    const geometry=[];
    let offset=0;
    function read(Type,n) {
        const count=n*Type.BYTES_PER_ELEMENT;
        const array=new Type(skin.slice(offset,offset+count));
        offset+=count;
        return array;
    }
    const poses=read(Float32Array,meta.frames*meta.bones*16);
    function dispose(){
        lights.dispose();
        geometry.forEach(g=>g.dispose());
        materials.forEach(m=>m.dispose());
        textures.forEach(t=>{t.image?.close();t.dispose();});
        skeleton.dispose();
    }
    async function texture(path,color,uv=0) {
        if(!path)return null;
        const key=JSON.stringify([path,color,uv]);
        if(!textures.has(key)){
            const t=new T.Texture();
            t.channel=uv;
            textures.set(key,t);
            t.userData.ready=(async()=>{
                const response=await fetchFile(path,signal);
                const bitmap=await createImageBitmap(await response.blob(),{premultiplyAlpha:'none',colorSpaceConversion:'none'});
                if(signal.aborted){bitmap.close();throw signal.reason;}
                t.image=bitmap;t.flipY=false;
                t.colorSpace=color?T.SRGBColorSpace:T.NoColorSpace;
                t.wrapS=t.wrapT=T.RepeatWrapping;
                t.anisotropy=Math.min(4,renderer.capabilities.getMaxAnisotropy());
                t.needsUpdate=true;
            })();
        }
        const t=textures.get(key);await t.userData.ready;
        return t;
    }
    async function material(name) {
        if(materials.has(name))return materials.get(name);
        const m=settings.materials[name];
        const [diff,norm,spec,emission,alpha,decal]=await Promise.all([
            texture(m.diff,true,m.diffUV),texture(m.norm,false,m.normUV),texture(m.spec,false,m.specUV),
            texture(m.emis1,true,m.emis1UV),texture(m.alpha1,false,m.alpha1UV),texture(m.decal,true,m.decalUV)
        ]);
        const additive=m.blend===2 || m.blend===3;
        const multiply=m.blend===4;
        const options={map:diff,alphaMap:alpha,alphaTest:m.alphaTest,transparent:m.blend!==0,
            blending:multiply?T.MultiplyBlending:additive?T.AdditiveBlending:T.NormalBlending,
            premultipliedAlpha:multiply,depthWrite:m.blend===0,
            side:m.twoSided?T.DoubleSide:T.FrontSide};
        const mat=m.unlit?new T.MeshBasicMaterial(options):new T.MeshPhongMaterial({...options,normalMap:norm,specularMap:spec,
            normalScale:new T.Vector2(1,-1),shininess:Math.max(1,m.shine),
            specular:new T.Color().setScalar(spec?m.specStrength:0),
            emissive:emission?0xffffff:0,emissiveMap:emission,emissiveIntensity:m.emissionStrength});
        if(!m.unlit){
            const glowPasses=[];
            for(const pass of m.glowPasses||[]){
                const layers={};
                for(const [key,layer] of Object.entries(pass.layers))
                    layers[key]={...layer,texture:await texture(layer.path,key==='emis1',layer.uv)};
                glowPasses.push({layers,strength:pass.strength});
            }
            lights.attach(mat,decal,glowPasses,m);
        }
        materials.set(name,mat);return mat;
    }
    try{
        for(const p of meta.parts){
            const g=new T.BufferGeometry();geometry.push(g);
            const attr=(name,Type,size,transform)=>{
                let a=read(Type,p.n*size);
                if(transform)a=a.map(transform);
                g.setAttribute(name,new T.BufferAttribute(a,size));
            };
            attr('position',Float32Array,3);
            attr('normal',Float32Array,3,v=>v/127.5-1);
            attr('uv',Float32Array,2);
            if(p.uv1)attr('uv1',Float32Array,2);
            if(p.uv2)attr('uv2',Float32Array,2);
            attr('skinIndex',Uint16Array,4);attr('skinWeight',Float32Array,4);
            g.setIndex(new T.BufferAttribute(read(Uint16Array,p.indices),1));
            const mesh=new T.SkinnedMesh(g,await material(p.material.name));
            mesh.castShadow=settings.materials[p.material.name].castShadow;
            mesh.receiveShadow=settings.materials[p.material.name].receiveShadow;
            mesh.bindMode=T.DetachedBindMode;mesh.frustumCulled=false;mesh.bind(skeleton,new T.Matrix4());root.add(mesh);
        }
        if(offset!==skin.byteLength)throw Error('模型数据长度错误');
        const updateEmitters=[];
        for(const emitter of settings.particles||[]){
            updateEmitters.push(await attachParticles(emitter,bones[emitter.bone],root,texture,geometry,materials));
        }
        function pose(t){
            lights.update(Math.min(t,meta.intro));
            const inIntro=t<meta.intro;
            const loopFrames=meta.frames-meta.introFrames;
            const frame=inIntro?t/meta.intro*meta.introFrames:
                meta.introFrames+((t-meta.intro)%meta.duration)*loopFrames/meta.duration;
            const frameA=Math.floor(frame),blend=frame-frameA;
            const a=frameA*meta.bones*16,b=(frameA+1===meta.frames?meta.introFrames:frameA+1)*meta.bones*16;
            for(let i=0;i<bones.length;i++){
                const e=bones[i].matrixWorld.elements;
                for(let j=0;j<16;j++){
                    const k=i*16+j;e[j]=poses[a+k]+blend*(poses[b+k]-poses[a+k]);
                }
            }
            for(const update of updateEmitters)update(t);
        }
        return {group,lightGroup:lights.group,shot,pose,dispose,id,settledTime:meta.intro};
    }catch(e){dispose();throw e;}
}

export function start(canvas,host) {
    const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true,powerPreference:'high-performance'});
    renderer.setClearColor(0,0);renderer.outputColorSpace=T.SRGBColorSpace;
    renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
    const scene=new T.Scene(),camera=new T.PerspectiveCamera(27,1,.02,15);
    const warpAssets=loadWarp().catch(error=>{console.warn(error);return null;});
    let warp,actor,job,moving=false,raf=0,elapsed=0,lastTime=0,frameLimit=60;
    function frame(now){
        raf=0;if(!actor)return;
        if(moving && lastTime && now-lastTime+0.5<1000/frameLimit){raf=requestAnimationFrame(frame);return;}
        if(moving && lastTime)elapsed+=now-lastTime;
        lastTime=now;
        const entry=warp?.actorStart||0;
        actor.group.visible=elapsed>=entry;actor.pose(elapsed);
        warp?.update(elapsed);renderer.render(scene,camera);
        if(moving)raf=requestAnimationFrame(frame);
    }
    function redraw(){
        cancelAnimationFrame(raf);lastTime=0;frame(performance.now());
    }
    function resize(){
        const w=Math.max(1,canvas.clientWidth),h=Math.max(1,canvas.clientHeight);
        const ratio=Math.min(2,window.devicePixelRatio,Math.sqrt(3600000/(w*h)));
        if(renderer.getPixelRatio()!==ratio)renderer.setPixelRatio(ratio);
        renderer.setSize(w,h,false);
        camera.aspect=w/h;
        if(actor){
            const s=actor.shot;
            // Convert the authored horizontal shot to Three's vertical FOV
            // before cropping it to the dedicated commander viewport.
            camera.fov=T.MathUtils.radToDeg(2*Math.atan(Math.tan(T.MathUtils.degToRad(s.fov/2))*9/16));
            camera.near=s.near;camera.far=s.far;
            camera.position.copy(sceneVector(s.eye));camera.lookAt(sceneVector(s.target));
            // The launcher hosts the actor in the right-hand pane of the lobby.
            camera.filmOffset=camera.getFilmWidth()*(-s.eye[0])/Math.abs(s.eye[1]);
        }
        camera.updateProjectionMatrix();redraw();
    }
    new ResizeObserver(resize).observe(canvas);
    async function select(id,request){
        job?.abort();const current=new AbortController();job=current;
        if(warp){scene.remove(warp.group);warp=null;}
        if(actor){scene.remove(actor.group,actor.lightGroup);actor.dispose();actor=null;}
        try{
            if(!commanders.has(id))throw Error('未知指挥官');
            const next=await loadActor(id,current.signal,renderer);
            const effect=await warpAssets;
            if(current.signal.aborted){next.dispose();return;}
            warp=effect?.(id);if(warp)scene.add(warp.group);
            actor=next;elapsed=moving?0:Math.max(warp?.end||0,actor.settledTime);scene.add(actor.group,actor.lightGroup);resize();
            const gl=renderer.getContext(),info=gl.getExtension('WEBGL_debug_renderer_info');
            host?.postMessage({type:'loaded',request,id,renderer:info?gl.getParameter(info.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)});
        }catch(e){if(!current.signal.aborted){host?.postMessage({type:'failed',request,error:String(e)});console.error(e);}}
    }
    canvas.addEventListener('webglcontextlost',evt=>{
        evt.preventDefault();cancelAnimationFrame(raf);host?.postMessage({type:'failed',error:'显卡渲染上下文已丢失'});
    });
    canvas.addEventListener('webglcontextrestored',()=>location.reload());
    host?.addEventListener('message',({data})=>{
        if(data.type==='select')select(data.id,data.request);
        if(data.type==='fps')frameLimit=Math.max(1,Number(data.value)||60);
        if(data.type==='motion'){moving=data.value;if(!moving && actor && warp && elapsed<warp.actorStart)elapsed=warp.end;redraw();}
    });
    window.captureCommander=()=>{if(!actor)return null;renderer.render(scene,camera);return canvas.toDataURL('image/png');};
    host?.postMessage({type:'ready'});
}

