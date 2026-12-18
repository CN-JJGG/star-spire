import * as T from 'three';
import {GLTFLoader} from '../../../theme/Commanders/primal/GLTFLoader.js';
import {OrbitControls} from '../../../theme/Commanders/primal/OrbitControls.js';

const base='/Runtime/Archipelago/slay_dehaka_preview/model-preview/';
const catalog=async name=>{
    const response=await fetch(base+name+'.json');
    if(!response.ok)throw new Error('无法读取模型清单 '+name);
    return response.json();
};
const [models,anatomy,grafts]=await Promise.all(['asset-manifest','anatomy-map','external-organ-manifest'].map(catalog));
const canvas=document.querySelector('canvas');
const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,1.6));
renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.28;
const scene=new T.Scene(), camera=new T.PerspectiveCamera(35,1,.01,1000);
const orbit=new OrbitControls(camera,canvas);orbit.enablePan=false;orbit.enableDamping=true;orbit.autoRotateSpeed=1.1;
scene.add(new T.HemisphereLight(0xf2fff1,0x3c5b50,2.15));
for(const [color,strength,x,y,z] of [[0xffedd7,3.1,4,6,4],[0x8ae6bf,2.2,-3.5,2.5,-4]]){
    const light=new T.DirectionalLight(color,strength);light.position.set(x,y,z);scene.add(light);
}

// Bio-chamber holographic floor pedestal under the specimen
const pedestal=new T.Group();scene.add(pedestal);
const padOuter=new T.Mesh(new T.RingGeometry(.86,.93,48),new T.MeshBasicMaterial({color:0x66e6ad,transparent:true,opacity:.32,side:T.DoubleSide}));
padOuter.rotation.x=-Math.PI/2;
const padInner=new T.Mesh(new T.RingGeometry(.52,.56,32),new T.MeshBasicMaterial({color:0xeac572,transparent:true,opacity:.24,side:T.DoubleSide}));
padInner.rotation.x=-Math.PI/2;
const padDisc=new T.Mesh(new T.CircleGeometry(.85,48),new T.MeshBasicMaterial({color:0x1b4735,transparent:true,opacity:.18,side:T.DoubleSide}));
padDisc.rotation.x=-Math.PI/2;
pedestal.add(padOuter,padInner,padDisc);

// Compact precision 3D target beacon for hovered or selected anchor / DNA rung
const beacon=new T.Group();beacon.visible=false;scene.add(beacon);
const beaconRingMat=new T.MeshBasicMaterial({color:0x78f0bc,transparent:true,opacity:.85,side:T.DoubleSide,depthTest:false});
const beaconCoreMat=new T.MeshBasicMaterial({color:0xf2ce80,transparent:true,opacity:.92,depthTest:false});
const beaconRing=new T.Mesh(new T.RingGeometry(.072,.098,28),beaconRingMat);
const beaconDot=new T.Mesh(new T.SphereGeometry(.022,12,12),beaconCoreMat);
beacon.add(beaconRing,beaconDot);

const loader=new GLTFLoader(), dna=new T.Group();scene.add(dna);
const post=x=>chrome.webview.postMessage(x);
let state, key='', generation=0, organChange=0, graftKey='', asset, nodes=new Map(), mixer, action, anchors=[], addons=[];
let paused=false, scheduled=false, last=0, dnaKey='', pickedGene=[], currentInfo, framedSize=1;
let frameLimit=60, nextFrameTime=0, animate=true;
let hoverTarget={slot:'',index:-1}, interacting=false, autoSpin=false;
let dnaSpinVel=0, dnaDrag=false, dnaPrev=null, dnaScroll=0;
const center=new T.Vector3(), baseFloor=new T.Vector3(), v=new T.Vector3(), v2=new T.Vector3(), direction=new T.Vector3(), up=new T.Vector3(0,1,0);

orbit.addEventListener('start',()=>{interacting=true;});
orbit.addEventListener('end',()=>{interacting=false;});

// Quality & strain-based palette for DNA rungs (returns hex int & CSS string)
function geneColorHex(entry){
    if(!entry)return 0x264137;
    const mod=String(entry.module||'');
    let h=0;for(let i=0;i<mod.length;i++)h=(h*31+mod.charCodeAt(i))&0xffff;
    const q=Math.max(1,Number(entry.quality)||1);
    const domPal=[
        [0x54e095,0x6ae885,0x45d4a8],
        [0x39e5d4,0x42d6f0,0x5ee8b5],
        [0x4ab5ff,0x679dff,0x38d0ff],
        [0xffce4a,0xffb347,0xffe066],
    ];
    const recPal=[
        [0x9a75f5,0xb374f0,0x7f8cf7],
        [0xc46bf2,0xd973e8,0xa569ff],
        [0xef66c8,0xff6ea8,0xd664ee],
        [0xff8652,0xff6b6b,0xf7a44a],
    ];
    const table=entry.expression==='recessive'?recPal:domPal;
    const row=table[Math.min(q-1,table.length-1)];
    return row[h%row.length];
}
function hexCss(n){return '#'+n.toString(16).padStart(6,'0');}

function dispose(group){
    if(!group)return;
    group.removeFromParent();
    const textures=new Set(),materials=new Set(),geometries=new Set();
    group.traverse(o=>{if(o.isMesh){geometries.add(o.geometry);for(const m of [].concat(o.material)){materials.add(m);for(const t of Object.values(m))if(t?.isTexture)textures.add(t);}}});
    textures.forEach(t=>t.dispose());materials.forEach(m=>m.dispose());geometries.forEach(g=>g.dispose());
}
function resize(){const w=canvas.clientWidth||1,h=canvas.clientHeight||1;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}
new ResizeObserver(()=>{resize();if(state)buildPins();}).observe(canvas);
function reset(){
    const gene=state?.mode==='gene';
    if(gene){
        orbit.target.set(0,0,0);
        camera.position.set(0,0,5.25/Math.min(1,Math.max(.62,camera.aspect)));
        camera.near=.05;camera.far=100;camera.updateProjectionMatrix();
        camera.lookAt(0,0,0);
        dnaScroll=0;dnaSpinVel=0;
        return;
    }
    const radius=framedSize;
    orbit.target.copy(center);
    const distance=radius*(currentInfo?.cameraScale??1.6)/Math.min(1,Math.max(.55,camera.aspect));
    camera.position.copy(center).addScaledVector(v.set(.61,.25,1).normalize(),distance);
    orbit.minDistance=radius*.42;orbit.maxDistance=radius*4;camera.near=radius*.001;camera.far=radius*15;
    camera.updateProjectionMatrix();orbit.update();
}
function play(name){
    if(!asset)return;
    const clip=asset.animations.find(a=>a.name===name)||asset.animations[0];
    if(!clip)return;
    const next=mixer.clipAction(clip);
    if(action!==next){action?.fadeOut(.16);next.reset().fadeIn(.16).play();action=next;}
}
function helix(){
    const sequence=JSON.stringify([state.genes,state.index,hoverTarget.index]);
    if(dnaKey===sequence)return;
    dnaKey=sequence;
    const oldY=dna.rotation.y;
    [...dna.children].forEach(dispose);pickedGene=[];
    dna.rotation.y=oldY;

    const pitch=0.38, radius=0.56, twist=0.58;
    const activeCount=state.genes.length+2; // core(-2), genes(0..k-1), add(-1)
    const centerShift=(activeCount-1)*0.5;
    const padBefore=22, padAfter=22;
    const startIdx=-padBefore, endIdx=activeCount-1+padAfter;

    const point=(idx,side)=>new T.Vector3(
        radius*Math.cos(idx*twist+side),
        (idx-centerShift)*pitch,
        radius*Math.sin(idx*twist+side)
    );
    const stick=(a,b,r,color,opts={})=>{
        const mat=new T.MeshStandardMaterial({
            color,
            roughness:opts.rough??.34,
            metalness:opts.metal??.22,
            emissive:opts.emissive??0x000000,
            emissiveIntensity:opts.emissiveIntensity??0,
            transparent:(opts.opacity??1)<1,
            opacity:opts.opacity??1,
        });
        const mesh=new T.Mesh(new T.CylinderGeometry(r,r,a.distanceTo(b),12),mat);
        mesh.position.copy(a).lerp(b,.5);
        mesh.quaternion.setFromUnitVectors(up,b.clone().sub(a).normalize());
        dna.add(mesh);
        return mesh;
    };
    const capDot=(pos,r,color,emissive,opacity=1)=>{
        const mesh=new T.Mesh(
            new T.SphereGeometry(r,12,12),
            new T.MeshStandardMaterial({color,emissive,emissiveIntensity:.55,roughness:.3,transparent:opacity<1,opacity})
        );
        mesh.position.copy(pos);
        dna.add(mesh);
    };

    for(let idx=startIdx;idx<=endIdx;idx++){
        const a=point(idx,0), b=point(idx,Math.PI);
        const distFromActive=idx<0?-idx:idx>=activeCount?(idx-activeCount+1):0;
        const strandOp=distFromActive===0?1:Math.max(.14,1-distFromActive/15);

        if(idx>startIdx){
            stick(point(idx-1,0),a,.052,0x5fd9a6,{emissive:0x143d2d,emissiveIntensity:.35,opacity:strandOp});
            stick(point(idx-1,Math.PI),b,.052,0xb8be74,{emissive:0x363a18,emissiveIntensity:.28,opacity:strandOp});
        }

        if(idx===0){
            // Core gene rung
            const active=state.index===-2, hovered=hoverTarget.index===-2;
            const col=0xffd272;
            const mesh=stick(a,b,active||hovered?.092:.078,col,{
                emissive:hovered?0xffe59c:0x9e6814,emissiveIntensity:active||hovered?.95:.5
            });
            capDot(a,.085,col,0x9e6814);capDot(b,.085,col,0x9e6814);
            mesh.userData.index=-2;pickedGene.push(mesh);
        }else if(idx>=1 && idx<=state.genes.length){
            const gIdx=idx-1, entry=state.genes[gIdx];
            const baseCol=geneColorHex(entry);
            const active=gIdx===state.index, hovered=gIdx===hoverTarget.index;
            const mesh=stick(a,b,active||hovered?.092:.078,active||hovered?0xfff1a6:baseCol,{
                emissive:baseCol,emissiveIntensity:hovered?1.05:active?.85:.48
            });
            capDot(a,.082,baseCol,baseCol);capDot(b,.082,baseCol,baseCol);
            mesh.userData.index=gIdx;pickedGene.push(mesh);
        }else if(idx===state.genes.length+1){
            // Add-new-gene slot rung
            const active=state.index===-1, hovered=hoverTarget.index===-1;
            const col=active||hovered?0x88f7ca:0x4b876d;
            const mesh=stick(a,b,active||hovered?.068:.052,col,{
                emissive:0x2b6e52,emissiveIntensity:active||hovered?.8:.25
            });
            capDot(a,.062,col,0x2b6e52);capDot(b,.062,col,0x2b6e52);
            mesh.userData.index=-1;pickedGene.push(mesh);
        }else{
            // Infinite ambient structural helix continuation rungs
            const mesh=stick(a,b,.03,0x27443a,{emissive:0x0b1f18,emissiveIntensity:.2,opacity:Math.max(.12,strandOp*.72)});
        }
    }
}
function clearGrafts(){addons.forEach(a=>dispose(a.mesh));addons=[];}
async function updateGrafts(){
    if(!asset)return;
    const wanted=[...new Set(state.visuals)].filter(id=>grafts.modules[id]?.hosts?.[currentInfo.key]);
    const stamp=key+':'+wanted.join();
    if(stamp===graftKey)return;
    graftKey=stamp;const tick=++organChange;clearGrafts();
    await Promise.all(wanted.map(async id=>{
        const entry=grafts.modules[id],host=entry.hosts[currentInfo.key];
        const bone=nodes.get(host.bone);
        if(!bone)return;
        const gltf=await loader.loadAsync(base+grafts.models[entry.model_id].model);
        if(tick!==organChange){dispose(gltf.scene);return;}
        const mesh=gltf.scene;mesh.scale.setScalar(host.scale);scene.add(mesh);
        const motion=new T.AnimationMixer(mesh);
        if(gltf.animations.length)motion.clipAction(gltf.animations[0]).play();
        addons.push({mesh,bone,motion,host,offset:new T.Vector3(...host.offset_gltf)});
    }));
}
function configure(){
    if(!asset)return;
    const unitAnatomy=anatomy.units[currentInfo.key]||{};
    anchors=state.slots.filter(s=>state.layer==='all'||s.zone===state.layer).map(s=>({...s,
        bones:(unitAnatomy[s.anchor]?.nodes||[]).map(n=>nodes.get(n)).filter(Boolean)})).filter(s=>s.bones.length);
    const internal=state.layer==='internal';
    asset.scene.traverse(o=>{if(o.isMesh)for(const m of [].concat(o.material)){
        if(!m.userData.original)m.userData.original={o:m.opacity,t:m.transparent,c:m.color.clone()};
        const orig=m.userData.original;
        if(m.transparent!==(internal||orig.t)){m.transparent=internal||orig.t;m.needsUpdate=true;}
        m.opacity=orig.o*(internal?.46:1);m.color.copy(orig.c);
        if(state.visuals.includes('layered_carapace'))m.color.multiply(new T.Color(0xcbe6ca));
        else if(state.visuals.includes('vital_heart'))m.color.multiply(new T.Color(0xffe8d1));
    }});
    updateGrafts().catch(error=>post({type:'error',message:error.message}));
}
async function show(value){
    const oldMode=state?.mode;state=value;
    const isGene=state.mode==='gene';
    document.body.classList.toggle('gene-mode',isGene);
    orbit.enabled=!isGene;
    dna.visible=isGene;pedestal.visible=!isGene;
    const info=models.units[state.unit];
    if(!info)throw new Error('该单位缺少模型');
    const variant=info.stages?.find(s=>s.id===state.stage);
    const spec={...info,...variant};
    if(key!==spec.model){
        key=spec.model;const revision=++generation;
        ++organChange;graftKey='';clearGrafts();anchors=[];
        if(asset){mixer.stopAllAction();dispose(asset.scene);asset=null;}
        const gltf=await loader.loadAsync(base+spec.model);
        if(revision!==generation){dispose(gltf.scene);return;}
        asset=gltf;currentInfo=spec;mixer=new T.AnimationMixer(gltf.scene);action=null;nodes=new Map();
        gltf.scene.traverse(o=>{
            const name=o.userData.name||o.name;nodes.set(name,o);
            if(spec.hidden_mesh_nodes?.includes(name))o.visible=false;
            if(o.isMesh)o.frustumCulled=false;
        });
        scene.add(gltf.scene);play('Idle');mixer.update(0);gltf.scene.updateMatrixWorld(true);
        const box=new T.Box3();
        gltf.scene.traverseVisible(o=>{if(o.isMesh){o.computeBoundingBox?.();o.geometry.computeBoundingBox();box.union((o.boundingBox||o.geometry.boundingBox).clone().applyMatrix4(o.matrixWorld));}});
        box.getCenter(center);
        const sz=box.getSize(v);framedSize=Math.max(.1,...sz.toArray());
        baseFloor.set(center.x,box.min.y+.02,center.z);
        pedestal.position.copy(baseFloor);
        pedestal.scale.setScalar(Math.max(.45,Math.max(sz.x,sz.z)*.62));
        post({type:'model',clips:gltf.animations.map(a=>a.name)});
        if(!isGene)reset();
    }
    if(asset){asset.scene.visible=!isGene;configure();}
    if(isGene)helix();
    buildPins();
    if(oldMode!==state.mode)reset();start();
}
function anchorWorld(anchor){
    const out=new T.Vector3(0,0,0);
    for(const bone of anchor.bones)out.add(bone.getWorldPosition(v2));
    return out.multiplyScalar(1/anchor.bones.length);
}
function anchorPos(anchor){return anchorWorld(anchor).project(camera);}
function setHover(slot,index,emit=true){
    if(hoverTarget.slot===slot && hoverTarget.index===index)return;
    hoverTarget={slot:slot||'',index:typeof index==='number'?index:-1};
    for(const item of shown){
        const isHov=state?.mode==='gene'?(hoverTarget.index>=-2 && hoverTarget.index===item.r.index):(hoverTarget.slot && item.r.id===hoverTarget.slot);
        item.b.classList.toggle('hovered',!!isHov);
    }
    if(state?.mode==='gene')helix();
    if(emit)post({type:'hover',slot:hoverTarget.slot,index:hoverTarget.index});
}
let press;
canvas.addEventListener('pointerdown',e=>{
    press=[e.offsetX,e.offsetY];
    if(state?.mode==='gene'){dnaDrag=true;dnaPrev=[e.offsetX,e.offsetY];canvas.setPointerCapture?.(e.pointerId);}
});
canvas.addEventListener('pointerleave',()=>{if(!dnaDrag)setHover('',-1);});
canvas.addEventListener('wheel',e=>{
    if(state?.mode!=='gene')return;
    e.preventDefault();
    dnaScroll=Math.max(-3.2,Math.min(3.2,dnaScroll+e.deltaY*.0025));
},{passive:false});
canvas.addEventListener('pointermove',e=>{
    if(!state)return;
    if(state.mode==='gene' && dnaDrag && dnaPrev){
        const dx=e.offsetX-dnaPrev[0], dy=e.offsetY-dnaPrev[1];
        dnaPrev=[e.offsetX,e.offsetY];
        dna.rotation.y+=dx*0.012;
        dnaSpinVel=dx*0.012;
        dnaScroll=Math.max(-3.2,Math.min(3.2,dnaScroll-dy*0.008));
        canvas.style.cursor='grabbing';
        return;
    }
    if(interacting)return;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(state.mode==='gene'){
        const ray=new T.Raycaster();ray.setFromCamera(new T.Vector2(2*e.offsetX/w-1,1-2*e.offsetY/h),camera);
        const hit=ray.intersectObjects(pickedGene)[0];
        canvas.style.cursor=hit?'pointer':'grab';
        setHover('',hit?hit.object.userData.index:-1);
    }else{
        let best=null,min=24;
        for(const s of anchors){const pos=anchorPos(s);const dist=Math.hypot((pos.x+1)*w/2-e.offsetX,(1-pos.y)*h/2-e.offsetY);
            if(dist<min){best=s;min=dist;}}
        canvas.style.cursor=best?'pointer':'grab';
        setHover(best?best.id:'',-1);
    }
});
canvas.addEventListener('pointerup',e=>{
    if(dnaDrag){dnaDrag=false;dnaPrev=null;canvas.style.cursor='grab';}
    if(!press||Math.hypot(e.offsetX-press[0],e.offsetY-press[1])>5||!state)return;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(state.mode==='gene'){
        const ray=new T.Raycaster();ray.setFromCamera(new T.Vector2(2*e.offsetX/w-1,1-2*e.offsetY/h),camera);
        const hit=ray.intersectObjects(pickedGene)[0];if(hit)post({type:'pick',slot:'',index:hit.object.userData.index});
    }else{
        let best=null,min=24;
        for(const s of anchors){const pos=anchorPos(s);const dist=Math.hypot((pos.x+1)*w/2-e.offsetX,(1-pos.y)*h/2-e.offsetY);
            if(dist<min){best=s;min=dist;}}
        if(best)post({type:'pick',slot:best.id,index:-1});
    }
});
const lines=document.querySelector('#links'), pins=document.querySelector('#pins'), pager=document.querySelector('#pages');
let shown=[],page=0,pinKey='';
let organTargets=null, draggingPin=false;
function markTargets(){
    for(const {r,b} of shown){
        const active=state.mode==='organ' && Array.isArray(organTargets);
        b.style.boxShadow=active && organTargets.includes(r.id)?'inset 0 0 0 2px #bafa61':'';
        b.style.opacity=active && !organTargets.includes(r.id)?'.58':'';
    }
}
function buildPins(paging=false){
    const isGene=state.mode==='gene', height=canvas.clientHeight;
    const maxSide=Math.max(2,Math.min(5,Math.floor((height-44)/52)));
    const count=maxSide*2;
    const rows=isGene?[
        {id:'core',name:state.core,index:-2,filled:true,zoneLabel:'核心',swatch:'#ffd272'},
        ...state.genes.map((g,i)=>({...g,id:'entry'+i,index:i,filled:true,zoneLabel:g.expression==='dominant'?'显性':'隐性',swatch:hexCss(geneColorHex(g))})),
        {id:'add',name:'注入新基因',index:-1,zoneLabel:'新增',swatch:'#5ec99a'}
    ]:anchors.map(a=>({...a,zoneLabel:a.zone==='internal'?'体内':'体外'}));
    const selected=isGene?rows.findIndex(r=>r.index===state.index):rows.findIndex(r=>r.id===state.slot);
    const relation=state.unit+state.mode+state.slot+state.index+state.layer+count;
    if(!paging && relation!==pinKey && selected>=0)page=Math.floor(selected/count);
    pinKey=relation;const pages=Math.max(1,Math.ceil(rows.length/count));
    page=Math.min(page,pages-1);pins.replaceChildren();pager.replaceChildren();shown=[];
    if(pages>1){
        const btn=(label,step)=>{const b=document.createElement('button');b.textContent=label;
            b.onclick=()=>{page=(page+step+pages)%pages;buildPins(true);};return b;};
        const pill=document.createElement('span');pill.className='pill';pill.textContent=(page+1)+' / '+pages;
        pager.append(btn('‹',-1),pill,btn('›',1));
    }
    const slice=rows.slice(page*count,(page+1)*count);
    slice.forEach((r,i)=>{
        const b=document.createElement('button'),left=i%2===0;
        const active=isGene?r.index===state.index:r.id===state.slot;
        b.className='pin'+(active?' selected':'')+(r.zone?' zone-'+r.zone:'');b.title=r.name;
        if(r.swatch){const sw=document.createElement('span');sw.className='swatch';sw.style.background=r.swatch;b.append(sw);}
        if(r.icon&&r.filled){const img=document.createElement('img');img.src='/Runtime/Archipelago/slay_assets/icons/'+encodeURIComponent(r.icon.split(/[\\/]/).pop());b.append(img);}
        else{const dot=document.createElement('i');dot.textContent=isGene&&r.id==='core'?'◆':'+';b.append(dot);}
        const txt=document.createElement('span');txt.className='txt';
        const cap=document.createElement('span');cap.className='name';cap.textContent=r.name;txt.append(cap);
        if(r.zoneLabel){const zn=document.createElement('span');zn.className='zone';zn.textContent=r.zoneLabel;txt.append(zn);}
        b.append(txt);
        b.onmouseenter=()=>setHover(isGene?'':r.id,isGene?r.index:-1);
        b.onmouseleave=()=>setHover('',-1);
        b.onclick=()=>post({type:'pick',slot:isGene?'':r.id,index:isGene?r.index:-1});
        if(!isGene && r.filled && r.rank){
            const icon=b.querySelector('img');
            if(icon){icon.style.outline='2px solid '+r.rank;icon.style.outlineOffset='-1px';icon.style.borderRadius='3px';}
        }
        if(!isGene && r.editable){
            const mime='application/x-primal-cycle';
            const send=(action,drag)=>post({type:'organ',action,slot:r.id,drag});
            const img=b.querySelector('img');
            if(img)img.draggable=false;
            b.draggable=!!r.module;
            b.ondragstart=e=>{
                if(!r.module){e.preventDefault();return;}
                const d={module:r.module,slot:r.id,gene:-1};
                e.dataTransfer.setData(mime,JSON.stringify(d));
                e.dataTransfer.effectAllowed='move';
                draggingPin=true;send('start',d);
            };
            b.ondragend=()=>{draggingPin=false;send('end');};
            b.oncontextmenu=e=>{e.preventDefault();if(r.module)send('unload');};
            b.ondragover=e=>{
                if(!e.dataTransfer.types.includes(mime))return;
                e.preventDefault();
                e.dataTransfer.dropEffect=organTargets?.includes(r.id)?'move':'none';
            };
            b.ondrop=e=>{
                e.preventDefault();
                if(!organTargets?.includes(r.id))return;
                try{send('drop',JSON.parse(e.dataTransfer.getData(mime)));}catch{return;}
            };
        }
        const n=Math.ceil((slice.length-(left?0:1))/2);
        const fraction=(Math.floor(i/2)+.5)/n;
        b.style.top=Math.max(4,fraction*(height-34)-16)+'px';b.style[left?'left':'right']='7px';
        pins.append(b);shown.push({r,b,left,active,sideY:parseFloat(b.style.top)+16});
    });
    markTargets();
}
function drawLeaders(){
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h)return;
    const d=renderer.getPixelRatio();
    if(lines.width!==Math.round(w*d)||lines.height!==Math.round(h*d)){lines.width=Math.round(w*d);lines.height=Math.round(h*d);}
    const ctx=lines.getContext('2d');ctx.setTransform(d,0,0,d,0,0);ctx.clearRect(0,0,w,h);
    for(const {r,b,left,active,sideY} of shown){
        let pos;
        if(state.mode==='gene'){
            const rod=pickedGene.find(o=>o.userData.index===r.index);
            if(rod)pos=rod.getWorldPosition(v).project(camera);
        }else if(r.bones?.length)pos=anchorPos(r);
        if(!pos||Math.abs(pos.x)>1||Math.abs(pos.y)>1||pos.z>1)continue;
        const hovered=state.mode==='gene'?(hoverTarget.index>=-2 && hoverTarget.index===r.index):(hoverTarget.slot && hoverTarget.slot===r.id);
        const x=(1+pos.x)*w/2,y=(1-pos.y)*h/2,edge=left?7+b.offsetWidth:w-7-b.offsetWidth;
        const lineCol=hovered?'#7cf2c0':active?'#f2ce80':(r.swatch||'rgba(154,205,168,.42)');
        ctx.lineWidth=hovered?2.0:active?1.5:.9;
        ctx.strokeStyle=lineCol;
        if(state.mode==='gene'){ctx.beginPath();ctx.moveTo(edge,sideY);ctx.lineTo(edge+(x-edge)*.34,sideY);ctx.lineTo(x,y);ctx.stroke();}
        ctx.fillStyle=lineCol;
        ctx.beginPath();ctx.arc(x,y,hovered?3.5:active?2.8:2.0,0,Math.PI*2);ctx.fill();
        if(hovered||active){
            ctx.beginPath();ctx.arc(x,y,hovered?6.2:5.0,0,Math.PI*2);
            ctx.strokeStyle=hovered?'rgba(124,242,192,.55)':'rgba(242,206,128,.45)';ctx.stroke();
        }
    }
}
function updateBeacon(time){
    if(!state){beacon.visible=false;return;}
    let worldPos=null, isHovered=false;
    if(state.mode==='gene'){
        const idx=hoverTarget.index>=-2?hoverTarget.index:state.index;
        isHovered=hoverTarget.index>=-2;
        const rod=pickedGene.find(o=>o.userData.index===idx);
        if(rod)worldPos=rod.getWorldPosition(v);
    }else{
        const targetId=hoverTarget.slot||state.slot;
        isHovered=!!hoverTarget.slot;
        const anc=anchors.find(a=>a.id===targetId);
        if(anc)worldPos=anchorWorld(anc);
    }
    if(!worldPos){beacon.visible=false;return;}
    beacon.visible=true;beacon.position.copy(worldPos);beacon.lookAt(camera.position);
    const pulse=1+.1*Math.sin(time*.006);
    const scale=(state.mode==='gene'?.38:Math.max(.14,framedSize*.16))*pulse;
    beacon.scale.setScalar(scale);beaconRing.rotation.z=time*.0025;
    beaconRingMat.color.setHex(isHovered?0x78f0bc:0xf2ce80);
    beaconCoreMat.color.setHex(isHovered?0xbdffdf:0xffe49e);
}
function frame(time){
    scheduled=false;if(paused||document.hidden)return;
    start();if(time+.25<nextFrameTime)return;
    const interval=1000/frameLimit;
    nextFrameTime=nextFrameTime && time-nextFrameTime<interval ? nextFrameTime+interval : time+interval;
    const dt=last && animate ? Math.min(.1,(time-last)/1000) : 0;last=time;
    if(state?.mode==='gene'){
        if(!dnaDrag){
            if(animate)dna.rotation.y+=dt*.14+dnaSpinVel;
            dnaSpinVel*=.90;
        }
        dna.position.y+=(dnaScroll-dna.position.y)*.18;
    }else{
        orbit.autoRotate=animate && autoSpin && !interacting;
        orbit.update();
    }
    mixer?.update(dt);
    pedestal.rotation.y-=dt*.22;
    for(const {mesh,bone,host,motion,offset} of addons){
        mesh.visible=state.mode==='organ' && state.layer!=='internal';if(!mesh.visible)continue;
        bone.getWorldPosition(mesh.position);
        direction.set(0,-1,0).transformDirection(bone.matrixWorld);
        mesh.rotation.y=Math.atan2(direction.x,direction.z)-host.head_idle_yaw_radians;
        mesh.position.add(v.copy(offset).applyAxisAngle(up,mesh.rotation.y));motion.update(dt);
    }
    updateBeacon(animate ? time : 0);
    renderer.render(scene,camera);
    drawLeaders();
}
function start(){if(!paused&&!scheduled&&!document.hidden){scheduled=true;requestAnimationFrame(frame);}}
document.addEventListener('visibilitychange',start);
chrome.webview.addEventListener('message',e=>{
    const {op,value}=e.data;
    if(op==='targets'){
        organTargets=value;
        if(state?.mode==='organ' && value?.length && !shown.some(x=>value.includes(x.r.id)) && !draggingPin){
            const index=anchors.findIndex(s=>value.includes(s.id));
            if(index>=0){
                const perPage=2*Math.max(2,Math.min(5,Math.floor((canvas.clientHeight-44)/52)));
                page=Math.floor(index/perPage);
                buildPins(true);
            }
        }
        markTargets();
    }
    if(op==='scene')show(value).catch(error=>post({type:'error',message:error.message}));
    if(op==='clip')play(value);
    if(op==='reset')reset();
    if(op==='spin')autoSpin=value?value==='on':!autoSpin;
    if(op==='hover')setHover(value?.slot||'', typeof value?.index==='number'?value.index:-1, false);
    if(op==='display' && Number.isFinite(value?.fps)){
        frameLimit=Math.max(1,value.fps);nextFrameTime=0;animate=value.motion!==false;
    }
    if(op==='pause')paused=true;
    if(op==='resume'){paused=false;last=0;nextFrameTime=0;start();}
});
resize();post({type:'ready'});
