import * as T from './vendor/three.module.js';

export function sceneVector([x,y,z]) {
    return new T.Vector3(x,z,-y);
}

// Cutscene tangent handles carry both a time and a value.
function curveValue(keys,time,initial) {
    if (!keys?.length) return initial;
    if (time<=keys[0][0]) return keys[0][1];
    const right=keys.findIndex(k=>k[0]>time);
    if (right<0) return keys.at(-1)[1];
    const a=keys[right-1], b=keys[right];
    const cubic=(x,y,z,w,t)=>((1-t)**3*x+3*(1-t)**2*t*y+3*(1-t)*t*t*z+t**3*w);
    let lo=0,hi=1;
    for(let i=0;i<14;i++){
        const t=(lo+hi)/2;
        if(cubic(a[0],a[4],b[2],b[0],t)<time)lo=t;else hi=t;
    }
    return cubic(a[1],a[5],b[3],b[1],(lo+hi)/2);
}

export function lobbyLights(lamps,ambient) {
    const group=new T.Group(), shadows=[];
    const spots=lamps.map(lamp=>({
        pos:sceneVector(lamp.position), axis:new T.Vector3(), diffuse:new T.Vector3(),
        spec:new T.Vector3(), bounds:new T.Vector2(),
        cone:new T.Vector2(Math.cos(lamp.falloff),Math.cos(lamp.hotspot))
    }));
    lamps.forEach((lamp,index)=>{
        if(!lamp.shadow || !lamp.intensity)return;
        const light=new T.SpotLight(0xffffff,1,lamp.far,lamp.falloff);
        light.position.copy(spots[index].pos);
        light.castShadow=true;light.shadow.mapSize.set(1024,1024);
        light.shadow.camera.near=.05;light.shadow.bias=-.00015;light.shadow.normalBias=.0006;
        shadows.push({index,light});
        group.add(light,light.target);
    });
    function update(time){
        lamps.forEach((lamp,i)=>{
            const s=spots[i],value=(name,fallback)=>curveValue(lamp.curves[name],time,fallback);
            const active=time>=lamp.start && time<lamp.end;
            s.diffuse.fromArray(lamp.rgb).multiplyScalar(active?lamp.intensity:0);
            s.spec.fromArray(lamp.specular).multiplyScalar(active?lamp.specIntensity:0);
            const x=T.MathUtils.degToRad(value('rotationX',lamp.rotation[0]));
            const y=T.MathUtils.degToRad(value('rotationY',lamp.rotation[1]));
            s.axis.set(-Math.sin(y),-Math.cos(x)*Math.cos(y),-Math.sin(x)*Math.cos(y));
            s.bounds.set(value('attenuationStart',lamp.near),value('range',lamp.far));
        });
        for(const {index,light} of shadows){
            const s=spots[index];
            light.target.position.copy(s.pos).add(s.axis);
            light.distance=s.bounds.y;
            light.shadow.autoUpdate=time>=lamps[index].start && time<lamps[index].end;
        }
    }
    function attach(material,decal,passes,settings){
        if(decal?.channel)material.defines={...material.defines,['USE_UV'+decal.channel]:''};
        const coords=new Set(passes.flatMap(p=>Object.values(p.layers).map(l=>l.uv)));
        for(const uv of coords)if(uv)material.defines={...material.defines,['USE_UV'+uv]:''};
        material.onBeforeCompile=shader=>{
            if(passes.length){
                const declarations=[...coords].map(i=>`varying vec2 passUV${i};`).join('\n');
                const assignments=[...coords].map(i=>`passUV${i}=uv${i||''};`).join('\n');
                shader.vertexShader=declarations+'\n'+shader.vertexShader.replace('#include <uv_vertex>','#include <uv_vertex>\n'+assignments);
                let uniforms='',apply='';
                passes.forEach(({layers,strength},i)=>{
                    const values={};
                    for(const [kind,layer] of Object.entries(layers)){
                        const name='glow'+i+kind;
                        uniforms+=`uniform sampler2D ${name}; uniform vec4 ${name}Coords;uniform vec2 ${name}Adjust;\n`;
                        shader.uniforms[name]={value:layer.texture};
                        shader.uniforms[name+'Coords']={value:new T.Vector4(...layer.tile,...layer.offset)};
                        shader.uniforms[name+'Adjust']={value:new T.Vector2(layer.multiply,layer.add)};
                        const channel=kind==='emis1'?'rgb':'r';
                        values[kind]=`(texture2D(${name},passUV${layer.uv}*${name}Coords.xy+${name}Coords.zw).${channel}*${name}Adjust.x+${name}Adjust.y)`;
                    }
                    uniforms+=`uniform float glowStrength${i};\n`;
                    shader.uniforms['glowStrength'+i]={value:strength};
                    apply+=`totalEmissiveRadiance+=${values.emis1}*glowStrength${i}*clamp(${values.alpha1||'1.'},0.,1.)*clamp(${values.alpha2||'1.'},0.,1.);\n`;
                });
                shader.fragmentShader=declarations+'\n'+uniforms+shader.fragmentShader.replace(
                    '#include <emissivemap_fragment>','#include <emissivemap_fragment>\n'+apply);
            }
            if(decal){
                const uv=decal.channel?'uv'+decal.channel:'uv';
                shader.vertexShader='varying vec2 lobbyDecalUv;\n'+shader.vertexShader.replace(
                    '#include <uv_vertex>', '#include <uv_vertex>\nlobbyDecalUv='+uv+';');
                shader.uniforms.lobbyDecal={value:decal};
                shader.fragmentShader='varying vec2 lobbyDecalUv;uniform sampler2D lobbyDecal;\n'+
                    shader.fragmentShader.replace('#include <map_fragment>',`#include <map_fragment>
                    vec4 emblem=texture2D(lobbyDecal,lobbyDecalUv);
                    diffuseColor.rgb=mix(diffuseColor.rgb,emblem.rgb,emblem.a);`);
            }
            shader.uniforms.lobbySpots={value:spots};
            shader.uniforms.lobbyAmbient={value:new T.Vector3(...ambient)};
            shader.uniforms.diffuseResponse={value:new T.Vector3(...(settings.diffuseResponse||[1,1,1]))};
            shader.uniforms.specularResponse={value:settings.specularResponse||1};
            shader.fragmentShader=shader.fragmentShader.replace('#include <common>',`
                #include <common>
                struct LobbySpot {vec3 pos;vec3 axis;vec3 diffuse;vec3 spec;vec2 bounds;vec2 cone;};
                uniform LobbySpot lobbySpots[${spots.length}];
                uniform vec3 lobbyAmbient;
                uniform vec3 diffuseResponse;
                uniform float specularResponse;
            `).replace('#include <lights_fragment_begin>',`
                vec3 viewDir=normalize(vViewPosition);
                vec3 specColor=specular;
                #ifdef USE_SPECULARMAP
                    specColor*=texture2D(specularMap,vSpecularMapUv).rgb;
                #endif
                reflectedLight.indirectDiffuse=lobbyAmbient*diffuseColor.rgb;
                for(int i=0;i<${spots.length};i++){
                    LobbySpot spot=lobbySpots[i];
                    vec3 toLight=(viewMatrix*vec4(spot.pos,1.)).xyz+vViewPosition;
                    float distanceToLight=max(length(toLight),0.00001);
                    vec3 L=toLight/distanceToLight;
                    float angle=dot(-L,mat3(viewMatrix)*spot.axis);
                    float cone=smoothstep(spot.cone.x,max(spot.cone.x+.00001,spot.cone.y),angle);
                    float reach=1.-smoothstep(spot.bounds.x,max(spot.bounds.x+.00001,spot.bounds.y),distanceToLight);
                    #ifdef USE_SHADOWMAP
                    if(receiveShadow && reach*cone>0.){
                        ${shadows.map(({index},j)=>`if(i==${index}){
                            SpotLightShadow shadow=spotLightShadows[${j}];
                            reach*=getShadow(spotShadowMap[${j}],shadow.shadowMapSize,shadow.shadowIntensity,
                                shadow.shadowBias,shadow.shadowRadius,vSpotLightCoord[${j}]);
                        }`).join('\n')}
                    }
                    #endif
                    float diffuseTerm=max(dot(normal,L),0.);
                    reflectedLight.directDiffuse+=cone*reach*diffuseTerm*spot.diffuse*BRDF_Lambert(diffuseColor.rgb)*diffuseResponse;
                    if(diffuseTerm>0.){
                        float highlight=pow(max(dot(normal,normalize(L+viewDir)),0.),shininess);
                        vec3 H=normalize(L+viewDir);
                        vec3 reflectance=F_Schlick(.04*specColor,1.,max(dot(viewDir,H),0.));
                        reflectedLight.directSpecular+=cone*reach*diffuseTerm*highlight*spot.spec*reflectance*specularResponse;
                    }
                }
            `).replace('#include <lights_fragment_maps>','').replace('#include <lights_fragment_end>','');
        };
        const signature=passes.map(p=>Object.entries(p.layers).map(([k,l])=>k+l.uv).join(',')).join('/');
        material.customProgramCacheKey=()=>`lobby-spots-${spots.length}-${shadows.map(s=>s.index)}-decal-${decal?.channel??'none'}-${signature}`;
    }
    return {attach,update,group,dispose(){for(const {light} of shadows)light.dispose();}};
}
