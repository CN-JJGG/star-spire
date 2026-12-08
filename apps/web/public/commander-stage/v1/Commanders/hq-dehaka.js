import * as T from './vendor/three.module.js';

// Four RGBA8 texels pack the wide and near visibility of each vertex at each pose.
export async function loadHQDehaka(meta, fetchFile, signal, renderer){
    const prefix='bake/hq-dehaka';
    const layout=await fetchFile(prefix+'.json',signal).then(r=>r.json());
    const files=[layout.file??'hq-dehaka.bin',layout.nearDirectionFile??'hq-dehaka.near6.bin'];
    if(files.some(name=>typeof name!=='string'||!/^hq-dehaka[.a-z0-9-]*\.bin$/.test(name)))throw Error('德哈卡方向遮蔽文件名无效');
    const [raw,near]=await Promise.all(files.map(name=>fetchFile('bake/'+name,signal).then(r=>r.arrayBuffer())));
    const count=meta.parts.reduce((n,p)=>n+p.n,0);
    const times=layout.timesMs, end=meta.intro+meta.duration;
    const labels=['near','wide','wide+X','wide-X','wide+Y','wide-Y','wide+Z','wide-Z'];
    if(layout.directionSpace!=='Three.js stage world' || labels.some((label,i)=>layout.channelsInOrder?.[i]!==label))throw Error('德哈卡方向遮蔽的空间或通道顺序不匹配');
    if(layout.channels!==8 || layout.vertexCount!==count || layout.introMs!==meta.intro || layout.loopMs!==meta.duration ||
       !Array.isArray(times) || times.length<3 || times[0]!==0 || times.at(-1)!==end || !times.includes(meta.intro) ||
       times.some((t,i)=>!Number.isFinite(t)||(i>0&&t<=times[i-1]))) throw Error('德哈卡方向遮蔽的顶点布局或动画时间与模型不匹配');
    const length=times.length*count*8;
    if(raw.byteLength!==length)throw Error('德哈卡方向遮蔽长度错误：预期 '+length+' 字节，实际 '+raw.byteLength);
    const width=renderer.capabilities.maxTextureSize;
    const vertices=times.length*count;
    if(near.byteLength!==vertices*6)throw Error('德哈卡近场六方向遮蔽长度错误');
    const height=Math.ceil(vertices*4/width);
    if(height>renderer.capabilities.maxTextureSize)throw Error('德哈卡方向遮蔽数据超过显卡纹理尺寸');
    const pixels=new Uint8Array(width*height*4),packed=new Uint16Array(pixels.buffer);
    const wideData=new Uint16Array(raw),nearData=new Uint16Array(near);
    for(let v=0;v<vertices;v++){
        for(let i=0;i<4;i++)packed[v*8+i]=wideData[v*4+i];
        for(let i=0;i<3;i++)packed[v*8+4+i]=nearData[v*3+i];
    }
    const atlas=new T.DataTexture(pixels,width,height,T.RGBAFormat,T.UnsignedByteType);
    atlas.needsUpdate=true;
    const framePair=new T.Vector2();
    const uniforms={hqVisibility:{value:atlas},hqFrames:{value:framePair},hqBlend:{value:0}};
    function pose(t){
        const ms=t>=end?meta.intro+(t-meta.intro)%meta.duration:Math.max(t,0);
        let a=0,b=times.length-1;
        while(b-a>1){const i=(a+b)>>1;if(times[i]<=ms)a=i;else b=i;}
        framePair.set(a,b);uniforms.hqBlend.value=(ms-times[a])/(times[b]-times[a]);
    }
    function bindPart(geometry,offset,n){
        geometry.setAttribute('hqVertex',new T.Float32BufferAttribute(Float32Array.from({length:n},(_,i)=>offset+i),1));
    }
    function attach(mat,cavity){
        const compile=mat.onBeforeCompile,key=mat.customProgramCacheKey();
        mat.onBeforeCompile=function(shader,r){
            compile.call(this,shader,r);
            const vertex='#include <begin_vertex>',basis='vec3 w=wn*wn;',direct='reflectedLight.directDiffuse+=cone*reach*coopDiffuse*';
            if(!shader.vertexShader.includes(vertex)||!shader.fragmentShader.includes(basis)||!shader.fragmentShader.includes(direct))throw Error('德哈卡方向遮蔽着色器与当前光照实现不兼容');
            const vary='varying vec4 vHqA; varying vec4 vHqB; varying vec4 vHqNearXY; varying vec2 vHqNearZ;\n';
            shader.vertexShader=vary+`attribute float hqVertex;
                uniform highp sampler2D hqVisibility; uniform vec2 hqFrames; uniform float hqBlend;
                vec4 hqSample(int i) { return texelFetch(hqVisibility,ivec2(i%${width},i/${width}),0); }\n`+shader.vertexShader.replace(vertex,vertex+`
                int a=4*(int(hqFrames.x)*${count}+int(hqVertex)), b=4*(int(hqFrames.y)*${count}+int(hqVertex));
                vHqA=mix(hqSample(a),hqSample(b),hqBlend);
                vHqB=mix(hqSample(a+1),hqSample(b+1),hqBlend);
                vHqNearXY=mix(hqSample(a+2),hqSample(b+2),hqBlend);
                vHqNearZ=mix(hqSample(a+3).xy,hqSample(b+3).xy,hqBlend);`);
            // A: near, wide, +X, -X. B: +Y, -Y, +Z, -Z. Wide is already present in the six conditional lobes.
            shader.fragmentShader=vary+(cavity?'uniform sampler2D hqCavity;\n':'')+shader.fragmentShader.replace(basis,basis+
                (cavity?'float hqCav=texture2D(hqCavity,vNormalMapUv).r; w*=mix(0.60,1.0,hqCav);':'float hqCav=1.;')+`
                w*=mix(vec3(vHqA.w,vHqB.y,vHqB.w),vec3(vHqA.z,vHqB.x,vHqB.z),step(vec3(0.),wn));`)
                .replace(direct,`vec3 hqL=inverseTransformDirection(L,viewMatrix);
                    vec3 hqNear=mix(vec3(vHqNearXY.y,vHqNearXY.w,vHqNearZ.y),vec3(vHqNearXY.x,vHqNearXY.z,vHqNearZ.x),step(vec3(0.),hqL));
                    float hqDirectVisibility=dot(hqL*hqL,hqNear);
                    reflectedLight.directDiffuse+=cone*reach*coopDiffuse*mix(0.62,1.,hqDirectVisibility)*mix(.90,1.,hqCav)*`);
            if(cavity)shader.uniforms.hqCavity={value:cavity};
            Object.assign(shader.uniforms,uniforms);
        };
        mat.customProgramCacheKey=()=>key+'|hq-directional-dehaka-v1|'+Number(!!cavity);
    }
    function info(){return {bytes:length+vertices*6,atlasBytes:pixels.byteLength,poses:times.length,channels:14,frameA:framePair.x,frameB:framePair.y,blend:uniforms.hqBlend.value};}
    return {pose,bindPart,attach,info,dispose:()=>atlas.dispose()};
}
