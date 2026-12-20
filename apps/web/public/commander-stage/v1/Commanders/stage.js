import * as T from './vendor/three.module.js';

import {loadWarp} from './warp.js';
import {lobbyLights,sceneVector} from './lighting.js';
import {attachParticles} from './attached-particles.js';
import {coopLamps} from './coop-rig.js';
import {coopSurface} from './coop-surface.js';
import {attachBounce,attachModelAO} from './model-lighting.js';
import {fitCamera} from './fit-camera.js';
const commanders=new Set(['raynor','kerrigan','artanis','mengsk','stukov','dehaka','abathur']);
const order=['raynor','kerrigan','artanis','mengsk','stukov','dehaka','abathur'];
// Center and width on the reference 192px square full-body frame, in pixels.
// Headwear, armor and wing tips can extend past the tighter cuts.
const portraits={
    abathur: {avatar:[86,69,78], bust:[90,78,120]},
    raynor:  {avatar:[90,42,62], bust:[96,60,113]},
    kerrigan:{avatar:[83,74,53], bust:[89,85,99]},
    artanis: {avatar:[96,59,85], bust:[96,69,112]},
    mengsk:  {avatar:[94,36,53], bust:[96,55,98]},
    stukov:  {avatar:[83,40,57], bust:[93,56,106]},
    dehaka:  {avatar:[80,53,81], bust:[88,72,114]},
};

async function fetchFile(path, signal) {
    const response = await fetch(new URL(path,import.meta.url),{signal});
    if (!response.ok) throw Error(path + ' ' + response.status);
    return response;
}

async function loadActor(id, signal, renderer, framing, yieldPreload, compact) {
    const [meta, skin, settings, frame, ao] = await Promise.all([
        fetchFile(id+'.json',signal).then(r=>r.json()),
        fetchFile(id+'.skin.gz',signal).then(r=>r.headers.get('content-encoding')?.includes('gzip')
            ? r.arrayBuffer() // Vite marks .gz as HTTP encoding, so the browser already decodes it.
            : new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()),
        fetchFile(id+'.materials.json',signal).then(r=>r.json()),
        framing,
        id==='dehaka' ? null : fetchFile('bake/model-ao-'+id+'.bin',signal).then(r=>r.arrayBuffer()).then(b=>new Uint8Array(b))
    ]);
    const bounds=frame?.actors?.[id];
    if(!bounds)throw Error(id+' 缺少取景边界');
    if(ao && ao.length!==meta.parts.reduce((total,part)=>total+part.n,0))throw Error(id+' 顶点遮蔽数据长度错误');
    const group=new T.Group(), root=new T.Group();
    group.add(root);
    root.rotation.x=-Math.PI/2;
    const shot=settings.shot,lights=lobbyLights(coopLamps(settings,id),[0,0,0]);
    group.rotation.y=T.MathUtils.degToRad(shot.facing+90);
    group.position.copy(sceneVector(shot.position));
    group.scale.set(shot.scale[0],shot.scale[2],shot.scale[1]);
    const bones=Array.from({length:meta.bones},()=>new T.Bone());
    const skeleton=new T.Skeleton(bones);
    const textures=new Map(), materials=new Map();
    const geometry=[];
    let hq,offset=0,aoOffset=0;
    function read(Type,n) {
        const count=n*Type.BYTES_PER_ELEMENT;
        const array=new Type(skin.slice(offset,offset+count));
        offset+=count;
        return array;
    }
    const poses=read(Float32Array,meta.frames*meta.bones*16);
    function dispose(){
        hq?.dispose();lights.dispose();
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
            attachBounce(mat);
            coopSurface(mat,name,id);
            if(hq){
                const cavity=name==='Flesh'||name==='Mat_Head' ? await texture('bake/hq-dehaka-cavity.png',false,m.normUV) : null;
                hq.attach(mat,cavity);
            }else attachModelAO(mat);
        }
        materials.set(name,mat);return mat;
    }
    try{
        if(id==='dehaka'){
            const {loadHQDehaka}=await import('./hq-dehaka.js');
            hq=await loadHQDehaka(meta,fetchFile,signal,renderer);
        }
        for(const p of meta.parts){
            if(yieldPreload)await yieldPreload();
            signal.throwIfAborted();
            const g=new T.BufferGeometry();geometry.push(g);
            if(ao)g.setAttribute('modelAO',new T.BufferAttribute(ao.subarray(aoOffset,aoOffset+p.n),1,true));
            hq?.bindPart(g,aoOffset,p.n);aoOffset+=p.n;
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
            // Lobby fog overwhelms the transparent, close-cropped portraits.
            if(compact && id==='abathur')continue;
            updateEmitters.push(await attachParticles(emitter,bones[emitter.bone],root,texture,geometry,materials));
        }
        function pose(t){
            hq?.pose(t);lights.update(Math.min(t,meta.intro));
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
        return {group,lightGroup:lights.group,shot,bounds,pose,dispose,id,settledTime:meta.intro};
    }catch(e){dispose();throw e;}
}

export function start(canvas,host,{compact=false}={}) {
    const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true,powerPreference:compact?'low-power':'high-performance'});
    renderer.setClearColor(0,0);renderer.outputColorSpace=T.SRGBColorSpace;
    renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
    const scene=new T.Scene(),camera=new T.PerspectiveCamera(27,1,.02,15);
    const cycle=new AbortController();
    const framing=fetchFile('framing.json',cycle.signal).then(r=>r.json());framing.catch(()=>{});
    const warpAssets=compact?null:loadWarp().catch(error=>{console.warn(error);return null;});
    const cache=new Map(),warpEffects=new Set();
    let generation=0,released=false,queued=false,pumping=false,queue=[],target=null;
    let firstPreload=true;
    const pendingSelections=new Set();
    let warp,active,latest,moving=!compact,raf=0,elapsed=0,lastTime=0,frameLimit=compact?24:60,nextFrameTime=0;
    function frame(now){
        raf=0;if(!active)return;
        if(moving && now+0.25<nextFrameTime){raf=requestAnimationFrame(frame);return;}
        if(moving && lastTime)elapsed+=now-lastTime;
        lastTime=now;
        const interval=1000/frameLimit;
        nextFrameTime=nextFrameTime && now-nextFrameTime<interval ? nextFrameTime+interval : now+interval;
        const entry=warp?.actorStart||0;
        active.group.visible=elapsed>=entry;active.pose(elapsed);
        warp?.update(elapsed);renderer.render(scene,camera);
        if(moving)raf=requestAnimationFrame(frame);
    }
    function redraw(){
        cancelAnimationFrame(raf);lastTime=0;nextFrameTime=0;frame(performance.now());
    }
    let leftPadding=0,portrait=null;
    function frameShot(shot,w,h){
        camera.fov=T.MathUtils.radToDeg(2*Math.atan(Math.tan(T.MathUtils.degToRad(shot.fov/2))*9/16));
        camera.near=shot.near;camera.far=shot.far;
        camera.position.copy(sceneVector(shot.eye));camera.lookAt(sceneVector(shot.target));
        camera.aspect=w/h;camera.zoom=1;
        camera.filmOffset=camera.getFilmWidth()*(-shot.eye[0])/Math.abs(shot.eye[1]);
        // Preserve the old viewport center in screen pixels while drawing farther left.
        camera.setViewOffset(w,h,-leftPadding/2,0,w,h);
    }
    function resize(){
        const w=Math.max(1,canvas.clientWidth),h=Math.max(1,canvas.clientHeight);
        const ratio=compact
            ? Math.min(1.25,window.devicePixelRatio,Math.sqrt(540000/(w*h)))
            : Math.min(2,window.devicePixelRatio,Math.sqrt(3600000/(w*h)));
        if(renderer.getPixelRatio()!==ratio)renderer.setPixelRatio(ratio);
        renderer.setSize(w,h,false);
        if(active){
            if(compact){
                const crop=(portraits[active.id] ?? active.bounds.portraits)?.[portrait];
                fitCamera(camera,active.shot,active.bounds,crop?1:w/h);
                if(crop){
                    const [cx,cy,size]=crop;
                    const width=w>=h?size:size*w/h;
                    const height=w>=h?size*h/w:size;
                    camera.setViewOffset(192,192,cx-width/2,cy-height/2,width,height);
                }
            }else frameShot(active.shot,w,h);
        }
        redraw();
    }
    const observer=new ResizeObserver(resize);observer.observe(canvas);
    // Give menu input and paint a turn before each background model and shader warm-up.
    const idle=()=>new Promise(resolve=>window.requestIdleCallback?requestIdleCallback(resolve,{timeout:1500}):setTimeout(resolve,32));
    const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));

    // Off-screen warm-up in this renderer. The probe target keeps the canvas pass's program
    // key (isXRRenderTarget + sRGB), so the first visible frame reuses the compiled shaders,
    // uploaded textures and shadow maps instead of compiling a second, linear variant.
    async function warm(actor){
        const effect=await warpAssets;
        if(actor===active||released)return;
        target??=new T.WebGLRenderTarget(64,64);
        target.texture.colorSpace=renderer.outputColorSpace;target.isXRRenderTarget=true;
        const probe=new T.Scene(),probeCamera=new T.PerspectiveCamera(27,1,.02,15);
        fitCamera(probeCamera,actor.shot,actor.bounds,1);
        actor.group.visible=true;actor.pose(actor.settledTime);
        probe.add(actor.group,actor.lightGroup);
        const cue=effect?.(actor.id);
        if(cue){warpEffects.add(cue);cue.update(cue.actorStart);cue.group.traverse(object=>{object.visible=true;});probe.add(cue.group);}
        const previous=renderer.getRenderTarget();
        renderer.setRenderTarget(target);renderer.render(probe,probeCamera);renderer.setRenderTarget(previous);
        probe.remove(actor.group,actor.lightGroup);
        if(cue)probe.remove(cue.group);
    }

    function reportFailed(entry,error){
        if(entry.reported)return;entry.reported=true;
        host?.postMessage({type:'preloadFailed',id:entry.id,error:String(error)});
    }

    function entryFor(id,background=false){
        let entry=cache.get(id);
        if(entry)return entry;
        entry={id,state:'loading',actor:null,reported:false,promise:null};
        cache.set(id,entry);
        const gen=generation;
        entry.promise=(async()=>{
            try{
                const yieldPreload=background?()=>latest?.id===id?undefined:wait(0):null;
                const actor=await loadActor(id,cycle.signal,renderer,framing,yieldPreload,compact);
                if(background&&latest?.id!==id)await idle();
                if(gen!==generation||released){actor.dispose();throw Error('舞台已释放');}
                if(!compact)await warm(actor);
                if(gen!==generation||released){actor.dispose();throw Error('舞台已释放');}
                entry.actor=actor;entry.state='warm';
                host?.postMessage({type:'warmed',id});
                return actor;
            }catch(error){entry.state='failed';throw error;}
        })();
        entry.promise.catch(()=>{});
        return entry;
    }

    function preload(ids){
        if(released)return;
        for(const id of ids)if(commanders.has(id)&&!cache.has(id)&&!queue.includes(id))queue.push(id);
        queue.sort((a,b)=>order.indexOf(a)-order.indexOf(b));
        if(!queue.length)return;
        if(!queued){queued=true;void pump();}
    }

    async function pump(){
        if(pumping)return;pumping=true;
        try{
            while(queue.length&&!released){
                await wait(firstPreload?900:350);firstPreload=false;
                await idle();
                if(released||!queue.length)break;
                if(pendingSelections.size)continue;
                const id=queue.shift();
                if(cache.has(id))continue;
                const entry=entryFor(id,true);
                try{await entry.promise;}
                catch(error){if(!released&&latest?.id!==id)reportFailed(entry,error);}
            }
        }finally{pumping=false;queued=false;}
    }

    async function select(id,request){
        if(released)return;
        const gen=generation;latest={id,request};pendingSelections.add(request);
        let entry=null;
        try{
            if(!commanders.has(id) && (!compact || !/^[a-z0-9_-]+$/.test(id) || !Object.hasOwn((await framing).actors,id)))throw Error('未知指挥官');
            queue=queue.filter(queued=>queued!==id);
            let cached=cache.get(id);
            if(cached?.state==='failed'){cache.delete(id);cached=null;}
            entry=cached||entryFor(id);
            const next=await entry.promise;
            const effect=await warpAssets;
            if(gen!==generation||released)return;
            if(latest.id!==id||latest.request!==request)return;
            if(warp){scene.remove(warp.group);warp=null;}
            if(active)scene.remove(active.group,active.lightGroup);
            warp=effect?.(id);if(warp){warpEffects.add(warp);scene.add(warp.group);}
            active=next;elapsed=moving&&!compact?0:Math.max(warp?.end||0,active.settledTime);
            scene.add(active.group,active.lightGroup);resize();
            const gl=renderer.getContext(),info=gl.getExtension('WEBGL_debug_renderer_info');
            host?.postMessage({type:'loaded',request,id,renderer:info?gl.getParameter(info.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)});
        }catch(e){
            if(gen!==generation||released)return;
            if(latest.id===id&&latest.request===request)host?.postMessage({type:'failed',request,error:String(e)});
            else if(entry)reportFailed(entry,e);
            console.error(e);
        }finally{pendingSelections.delete(request);}
    }

    function release(){
        if(!released){
            released=true;generation++;cycle.abort();queue=[];cancelAnimationFrame(raf);raf=0;
            try{
                if(warp){scene.remove(warp.group);warp=null;}
                if(active){scene.remove(active.group,active.lightGroup);active=null;}
                for(const entry of cache.values()){entry.actor?.dispose();entry.actor=null;}
                cache.clear();
                for(const effect of warpEffects){
                    const geometries=new Set(),textures=new Set();
                    effect.group.traverse(object=>{
                        if(!object.material)return;
                        object.material.dispose();
                        for(const uniform of Object.values(object.material.uniforms||{}))if(uniform.value?.isTexture)textures.add(uniform.value);
                        if(object.geometry)geometries.add(object.geometry);
                    });
                    geometries.forEach(geometry=>geometry.dispose());textures.forEach(texture=>texture.dispose());
                }
                warpEffects.clear();
                target?.dispose();target=null;
                observer.disconnect();
                host?.removeEventListener?.('message',onMessage); // 浏览器桩没有 removeEventListener
                canvas.removeEventListener('webglcontextlost',onContextLost);
                canvas.removeEventListener('webglcontextrestored',onContextRestored);
                renderer.dispose();
            }catch(error){console.error(error);} // 清理失败也要让宿主收到 released
        }
        host?.postMessage({type:'released'});
    }
    function onContextLost(evt){
        if(released)return;
        evt.preventDefault();cancelAnimationFrame(raf);host?.postMessage({type:'failed',error:'显卡渲染上下文已丢失'});
    }
    function onContextRestored(){if(!released)location.reload();}
    canvas.addEventListener('webglcontextlost',onContextLost);
    canvas.addEventListener('webglcontextrestored',onContextRestored);
    function onMessage({data}){
        if(!data || typeof data!=='object')return;
        if(data.type==='select')select(data.id,data.request);
        if(data.type==='preload' && Array.isArray(data.ids))preload(data.ids);
        if(data.type==='release')release();
        if(data.type==='viewport' && Number.isFinite(data.leftPadding)){leftPadding=data.leftPadding;resize();}
        if(compact && data.type==='portrait' && (data.value==='avatar' || data.value==='bust')){
            portrait=data.value;resize();
        }
        if(data.type==='fps' && Number.isFinite(data.value)){frameLimit=Math.max(1,data.value||60);nextFrameTime=0;}
        if(data.type==='motion' && typeof data.value==='boolean'){moving=data.value;if(!moving && active && warp && elapsed<warp.actorStart)elapsed=warp.end;redraw();}
    }
    host?.addEventListener('message',onMessage);
    window.captureCommander=()=>{if(!active)return null;renderer.render(scene,camera);return canvas.toDataURL('image/png');};
    host?.postMessage({type:'ready'});
}

