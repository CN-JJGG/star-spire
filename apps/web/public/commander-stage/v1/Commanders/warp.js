import * as T from './vendor/three.module.js';

// Add light in RGB while retaining coverage in the transparent WebView surface.
const additive={transparent:true,depthWrite:false,blending:T.CustomBlending,
    blendSrc:T.OneFactor,blendDst:T.OneFactor,blendSrcAlpha:T.OneFactor,blendDstAlpha:T.OneMinusSrcAlphaFactor};

function shellGeometry(shell){
    const geometry=new T.BufferGeometry();
    geometry.setAttribute('position',new T.Float32BufferAttribute(shell.positions,3));
    geometry.setAttribute('normal',new T.Float32BufferAttribute(shell.normals.map(n=>n/127.5-1),3));
    geometry.setIndex(shell.indices);
    return geometry;
}

function warpShell(geometry,shell,cue){
    const material=new T.ShaderMaterial({...additive,side:shell.twoSided?T.DoubleSide:T.FrontSide,
        uniforms:{color:{value:new T.Color()},tint:{value:new T.Color(...cue.tint)},
            fresnelRange:{value:new T.Vector2(shell.minimum,shell.maximum)},exponent:{value:shell.exponent}},
        vertexShader:`varying vec3 eye,viewNormal;
            void main(){
                vec4 view=modelViewMatrix*vec4(position,1.);
                eye=-view.xyz;viewNormal=normalMatrix*normal;gl_Position=projectionMatrix*view;
            }`,
        fragmentShader:`varying vec3 eye,viewNormal;uniform vec3 color,tint;uniform vec2 fresnelRange;uniform float exponent;
            void main(){
                float facing=abs(dot(normalize(eye),normalize(viewNormal)));
                float edge=pow(1.-clamp(facing,0.,1.),exponent);
                float gain=mix(fresnelRange.x,fresnelRange.y,${shell.invert?'1.-edge':'edge'});
                gl_FragColor=vec4(color*tint*gain,1.);
                #include <colorspace_fragment>
                gl_FragColor.a=max(gl_FragColor.r,max(gl_FragColor.g,gl_FragColor.b));
            }`});
    const mesh=new T.Mesh(geometry,material);
    mesh.name=shell.name;
    return mesh;
}

function sample(keys, time) {
    let i=1;
    while(i<keys.length && keys[i][0]<time)i++;
    if(i===keys.length)return keys[i-1][1];
    const [t0,a]=keys[i-1], [t1,b]=keys[i];
    const f=T.MathUtils.clamp((time-t0)/(t1-t0),0,1);
    return Array.isArray(a)?a.map((x,j)=>T.MathUtils.lerp(x,b[j],f)):T.MathUtils.lerp(a,b,f);
}

// Bake the short authored emission curves once. The GPU advances all particles
// against the same clock as the actor, independent of the monitor refresh rate.
function particles(system,cue,map,mask) {
    const origins=[],times=[],speeds=[];
    let carry=0,expiry=[];
    // Integrate the linear rate per key interval, including animation pre-roll.
    for(let k=1;k<system.rate.length;k++){
        const [start,a]=system.rate[k-1], [end,b]=system.rate[k];
        const dt=(end-start)/1000, count=(a+b)*dt/2, slope=(b-a)/dt;
        for(let n=1-carry;n<=count;n++){
            const age=2*n/(a+Math.sqrt(Math.max(0,a*a+2*slope*n)));
            const nativeTime=start+age*1000, birth=(nativeTime-cue.animationOffset+cue.start)/1000;
            if(nativeTime>=cue.animationOffset+cue.duration)break;
            expiry=expiry.filter(death=>death>birth);
            if(expiry.length>=system.limit)continue;
            const life=T.MathUtils.lerp(system.life,system.lifeMax,Math.random());
            const [x,y,z]=sample(system.position,nativeTime);
            let h,r;
            do {
                h=(Math.random()-.5)*system.height;
                r=Math.sqrt(Math.random())*system.radius;
            } while(Math.abs(h)<system.cutHeight/2 && r<system.cutRadius);
            const angle=Math.random()*Math.PI*2;
            origins.push(x+r*Math.cos(angle),z+h,-y-r*Math.sin(angle));
            times.push(birth,life);speeds.push(T.MathUtils.lerp(system.speed,system.speedMax,Math.random()));
            expiry.push(birth+life);
        }
        carry=(carry+count)%1;
    }
    const geometry=new T.InstancedBufferGeometry();
    geometry.setAttribute('position',new T.Float32BufferAttribute([-.5,-.5,0,.5,-.5,0,.5,.5,0,-.5,.5,0],3));
    geometry.setIndex([0,1,2,0,2,3]);
    for(const [key,data,width] of [['origin',origins,3],['timing',times,2],['speed',speeds,1]])
        geometry.setAttribute(key,new T.InstancedBufferAttribute(new Float32Array(data),width));
    geometry.instanceCount=speeds.length;
    const material=new T.ShaderMaterial({...additive,
        uniforms:{clock:{value:0},gain:{value:1},sizes:{value:new T.Vector3(...system.size)},alphas:{value:new T.Vector3(...system.alpha)},
            sizeMid:{value:system.sizeMid},alphaMid:{value:system.alphaMid},sprite:{value:map},mask:{value:mask},
            maskTile:{value:new T.Vector2(...system.maskTile)},tint:{value:new T.Color(...cue.tint)}},
        vertexShader:`attribute vec3 origin; attribute vec2 timing; attribute float speed;
            uniform float clock,sizeMid,alphaMid; uniform vec3 sizes,alphas;
            varying vec2 spriteUv,screenUv; varying float opacity;
            float curve(vec3 v,float mid,float f){return f<mid?mix(v.x,v.y,f/mid):mix(v.y,v.z,(f-mid)/(1.-mid));}
            void main(){
                float age=clock-timing.x,f=age/timing.y;
                if(f<0. || f>=1.){gl_Position=vec4(2.,2.,2.,1.);return;}
                opacity=curve(alphas,alphaMid,f);spriteUv=position.xy+.5;
                vec4 view=modelViewMatrix*vec4(origin+vec3(0.,age*speed,0.),1.);
                view.xy+=position.xy*curve(sizes,sizeMid,f);
                gl_Position=projectionMatrix*view;
                screenUv=gl_Position.xy/gl_Position.w*.5+.5;
            }`,
        fragmentShader:`uniform sampler2D sprite,mask; uniform vec2 maskTile; uniform vec3 tint; uniform float gain;
            varying vec2 spriteUv,screenUv; varying float opacity;
            void main(){
                vec4 s=texture2D(sprite,spriteUv);
                float strength=opacity${system.blend===3?'*s.a':''}${mask?'*texture2D(mask,screenUv*maskTile).r':''};
                gl_FragColor=vec4(s.rgb*tint*gain,1.);
                #include <colorspace_fragment>
                gl_FragColor=vec4(gl_FragColor.rgb*strength,strength*max(s.r,max(s.g,s.b)));
            }`});
    const mesh=new T.Mesh(geometry,material);mesh.frustumCulled=false;
    return mesh;
}

export async function loadWarp(){
    const response=await fetch(new URL('./warp.json', import.meta.url));
    if(!response.ok)throw Error('warp.json '+response.status);
    const {emitters,cues,shell}=await response.json();
    const geometry=shellGeometry(shell);
    const loader=new T.TextureLoader();
    const maps=await Promise.all(emitters.map(async e=>{
        const [map,mask]=await Promise.all([loader.loadAsync(new URL(e.texture, import.meta.url).href),e.mask?loader.loadAsync(new URL(e.mask, import.meta.url).href):null]);
        map.colorSpace=T.SRGBColorSpace;
        if(mask)mask.wrapS=mask.wrapT=T.RepeatWrapping;
        return [map,mask];
    }));
    const sets=new Map();
    return function forCommander(id){
        if(sets.has(id))return sets.get(id);
        const cue=cues[id], group=new T.Group();
        const clouds=emitters.map((e,i)=>particles(e,cue,...maps[i]));
        const sphere=warpShell(geometry,shell,cue);
        group.add(sphere,...clouds);
        const end=Math.max(cue.start+cue.duration,cue.lightStart+cue.lightDuration);
        const effect={group,actorStart:cue.actorStart,end,
            update(ms){
                group.visible=ms>=cue.start && ms<cue.start+cue.duration;
                if(!group.visible)return;
                const nativeTime=ms-cue.start+cue.animationOffset;
                const [r,g,b]=sample(shell.color,nativeTime);
                sphere.visible=r+g+b>0;
                if(sphere.visible){
                    const [x,y,z]=sample(shell.scale,nativeTime);
                    sphere.scale.set(x,z,y);
                    sphere.material.uniforms.color.value.setRGB(r,g,b,T.SRGBColorSpace);
                }
                for(const [index,cloud] of clouds.entries()){
                    cloud.material.uniforms.clock.value=ms*.001;
                    cloud.material.uniforms.gain.value=sample(emitters[index].gain,nativeTime);
                }
            }};
        sets.set(id,effect);return effect;
    };
}

