export function attachBounce(material){
    const compile=material.onBeforeCompile,key=material.customProgramCacheKey();
    material.onBeforeCompile=function(shader,renderer){
        compile.call(this,shader,renderer);
        const anchor='reflectedLight.indirectDiffuse=lobbyAmbient*diffuseColor.rgb;';
        if(!shader.fragmentShader.includes(anchor))throw Error('漫反射环境光接入失败');
        shader.fragmentShader=shader.fragmentShader.replace(anchor,anchor+`
                    vec3 wn=inverseTransformDirection(normal,viewMatrix);
                    vec3 w=wn*wn;
                    vec3 skyBounce=w.x*(wn.x<0.?vec3(.10,.17,.30):vec3(.09,.08,.07))
                        +w.y*(wn.y>0.?vec3(.20,.23,.29):vec3(.038,.031,.027))
                        +w.z*(wn.z>0.?vec3(.14,.15,.17):vec3(.065,.085,.13));
                    reflectedLight.indirectDiffuse+=skyBounce*diffuseColor.rgb;`);
    };
    material.customProgramCacheKey=()=>key+'|coop-bounce';
}

export function attachModelAO(mat){
    if(mat.transparent)return;
    const compile=mat.onBeforeCompile,key=mat.customProgramCacheKey();
    mat.onBeforeCompile=function(shader,renderer){
        compile.call(this,shader,renderer);
        const vertex='#include <begin_vertex>',fragment='#include <opaque_fragment>';
        if(!shader.vertexShader.includes(vertex)||!shader.fragmentShader.includes(fragment))throw Error('模型 AO 着色器接入失败');
        shader.vertexShader='attribute float modelAO; varying float vModelAO;\n'+shader.vertexShader.replace(vertex,vertex+'\nvModelAO=modelAO;');
        shader.fragmentShader='varying float vModelAO;\n'+shader.fragmentShader.replace(fragment,
            'outgoingLight=max(vec3(0.),outgoingLight-(1.-vModelAO)*(reflectedLight.indirectDiffuse+0.38*reflectedLight.directDiffuse));\n'+fragment);
    };
    mat.customProgramCacheKey=()=>key+'|model-ao-u8';
}

