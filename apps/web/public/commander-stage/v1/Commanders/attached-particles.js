import * as T from './vendor/three.module.js';

const mix=T.MathUtils.lerp;
function curve(a,b,c,mid,t){
    return t<mid?mix(a,b,t/mid):mix(b,c,(t-mid)/(1-mid));
}

// Each emitter owns a bounded ring. A particle has the same age and sampled
// properties at a given lobby time regardless of frame drops or paused motion.
export async function attachParticles(s,bone,root,texture,geometries,materials){
    const uniforms={cells:{value:new T.Vector2(...s.cells)}};
    const snippets={},declarations=[];
    for(const [key,layer] of Object.entries(s.layers)){
        const map=await texture(layer.path,layer.color);
        uniforms[key]={value:map};
        uniforms[key+'Tile']={value:new T.Vector2(...layer.tile)};
        uniforms[key+'Offset']={value:new T.Vector2(...layer.offset)};
        uniforms[key+'Gain']={value:layer.gain};
        declarations.push('uniform sampler2D '+key+'; uniform vec2 '+key+'Tile,'+key+'Offset; uniform float '+key+'Gain;');
        const uv=layer.source===6?'sheetUv':layer.source===4?'localXY':'spriteUv';
        snippets[key]='texture2D('+key+','+uv+'*'+key+'Tile+'+key+'Offset).rgb*'+key+'Gain';
    }
    uniforms.glow={value:s.emission};
    const material=new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,
        blending:T.CustomBlending,blendSrc:T.OneFactor,blendDst:s.blend===1?T.OneMinusSrcAlphaFactor:T.OneFactor,
        blendSrcAlpha:T.OneFactor,blendDstAlpha:T.OneMinusSrcAlphaFactor,
        vertexShader:`
            attribute vec3 center; attribute vec4 tint; attribute vec3 display;
            uniform vec2 cells; varying vec2 spriteUv,sheetUv,localXY; varying vec4 shade;
            void main(){
                shade=tint;
                spriteUv=vec2(position.x+.5,.5-position.y);
                vec2 cell=vec2(mod(display.z,cells.x),floor(display.z/cells.x));
                sheetUv=(cell+spriteUv)/cells;
                float c=cos(display.y),sn=sin(display.y);
                vec2 delta=mat2(c,sn,-sn,c)*position.xy*display.x;
                vec4 view=modelViewMatrix*vec4(center,1.);
                float scale=length(modelViewMatrix[0].xyz);
                view.xy+=delta*scale;
                localXY=center.xy+vec2(dot(modelViewMatrix[0].xy,delta),dot(modelViewMatrix[1].xy,delta))/max(scale,.0001);
                gl_Position=projectionMatrix*view;
            }`,
        fragmentShader:declarations.join('\n')+`
            uniform float glow; varying vec2 spriteUv,sheetUv,localXY; varying vec4 shade;
            void main(){
                vec3 color=(${snippets.diff||'vec3(0.)'})+glow*(${snippets.emis1||'vec3(0.)'});
                float opacity=shade.a;
                ${s.blend===1?'opacity*=1.-smoothstep(.20,.50,length(spriteUv-.5));':''}
                ${(s.blend===3 || s.blend===1) && snippets.alpha1?'opacity*=clamp(('+snippets.alpha1+').r,0.,1.);':''}
                gl_FragColor=vec4(color*shade.rgb,1.);
                #include <colorspace_fragment>
                gl_FragColor=vec4(gl_FragColor.rgb*opacity,opacity*${s.blend===1?'1.':'clamp(max(color.r,max(color.g,color.b)),0.,1.)'});
            }`});
    materials.set(material,material);
    const g=new T.InstancedBufferGeometry();geometries.push(g);
    g.setAttribute('position',new T.Float32BufferAttribute([-.5,-.5,0,.5,-.5,0,.5,.5,0,-.5,.5,0],3));
    g.setIndex([0,1,2,0,2,3]);
    for(const [name,n] of [['center',3],['tint',4],['display',3]]){
        g.setAttribute(name,new T.InstancedBufferAttribute(new Float32Array(s.limit*n),n).setUsage(T.DynamicDrawUsage));
    }
    const mesh=new T.Mesh(g,material);
    mesh.frustumCulled=false;mesh.matrixAutoUpdate=false;mesh.renderOrder=1;root.add(mesh);
    const bind=new T.Matrix4().fromArray(s.bind);
    const maxLife=Math.max(...s.life);
    const samples=new Map();
    function spawn(n){
        let seed=(Math.imul(n+1,2654435761)^Math.imul(s.bone+1,1597334677))>>>0;
        const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
        const x=(rand()-.5)*s.shape[0],y=(rand()-.5)*s.shape[1],z=(rand()-.5)*s.shape[2];
        const ax=s.direction[0]+(2*rand()-1)*s.spread[0],ay=s.direction[1]+(2*rand()-1)*s.spread[1];
        const speed=mix(...s.speed,rand()),life=mix(...s.life,rand());
        const sizeT=rand(),rotT=rand(),colorT=s.randomColor?rand():0,alphaT=s.randomAlpha?rand():0;
        return {x,y,z,life,vx:Math.sin(ay)*Math.cos(ax)*speed,vy:-Math.sin(ax)*speed,vz:Math.cos(ay)*Math.cos(ax)*speed,
            sizes:s.size[0].map((v,i)=>mix(v,s.size[1][i],sizeT)),
            rotations:s.rotation[0].map((v,i)=>mix(v,s.rotation[1][i],rotT)),
            colors:s.colors[0].map((v,i)=>v.map((c,k)=>mix(c,s.colors[1][i][k],k===3?alphaT:colorT))),
            first:s.randomFrame?Math.floor(mix(s.frameRange[0],s.frameRange[1]+1,rand())):s.frameRange[0]};
    }
    return ms=>{
        mesh.matrix.multiplyMatrices(bone.matrixWorld,bind);mesh.matrixWorldNeedsUpdate=true;
        const t=ms/1000,last=Math.floor(t*s.rate),first=Math.max(last-s.limit+1,
            Math.ceil((t-maxLife)*s.rate),s.prewarm?-Infinity:0);
        for(const key of samples.keys())if(key<first || key>last)samples.delete(key);
        let count=0;
        for(let n=first;n<=last;n++){
            let p=samples.get(n);
            if(!p){p=spawn(n);samples.set(n,p);}
            const age=t-n/s.rate,f=age/p.life;
            if(f<0 || f>=1)continue;
            const travel=s.drag?-Math.expm1(-s.drag*age)/s.drag:age;
            g.attributes.center.setXYZ(count,p.x+p.vx*travel,p.y+p.vy*travel,p.z+p.vz*travel-.5*s.gravity*age*age);
            const frame=f<s.frameMid?mix(p.first,s.frameRange[1],f/s.frameMid):
                mix(s.frameRange[2],s.frameRange[3],(f-s.frameMid)/(1-s.frameMid));
            g.attributes.display.setXYZ(count,curve(...p.sizes,s.sizeMid,f),curve(...p.rotations,s.rotationMid,f),Math.floor(frame));
            for(let k=0;k<4;k++)g.attributes.tint.array[count*4+k]=curve(
                p.colors[0][k],p.colors[1][k],p.colors[2][k],k===3?s.alphaMid:s.colorMid,f);
            count++;
        }
        g.instanceCount=count;
        for(const attr of [g.attributes.center,g.attributes.tint,g.attributes.display])attr.needsUpdate=true;
    };
}
