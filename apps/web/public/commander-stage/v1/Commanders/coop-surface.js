// 在 lobbyLights.attach 后、首帧前调用。返回的 uniform.value 可在两次绘制间调整。
const skinNames = new Map([
    ['artanis', ['NewHead']], ['kerrigan', ['sm_ki_matHead']],
    ['raynor', ['Material #223']], ['mengsk', ['Arcturus_Head']],
    ['dehaka', ['Flesh', 'Mat_Head']],
]);

const nativeDiffuse = 'reflectedLight.directDiffuse+=cone*reach*diffuseTerm*spot.diffuse*';
const nativeSpec = 'reflectedLight.directSpecular+=cone*reach*diffuseTerm*highlight*spot.spec*reflectance*specularResponse;';

// 面向光源的半球内拓宽漫反射响应，系数 .75 使积分能量与 Lambert 相同。
const softDiffuse =
    'float coopDiffuse=mix(diffuseTerm,0.75*sqrt(diffuseTerm),saturate(coopSkin));\n' +
    'reflectedLight.directDiffuse+=cone*reach*coopDiffuse*spot.diffuse*';

const microfacet = `
        float nv=max(dot(normal,viewDir),1e-4);
        float nh=saturate(dot(normal,H));
        float rough=clamp(pow(2./(shininess+2.),0.25)*coopRoughnessScale,0.18,1.);
        float a2=rough*rough*rough*rough;
        float denom=nh*nh*(a2-1.)+1.;
        float distribution=a2/(PI*denom*denom);
        float gv=diffuseTerm*sqrt(a2+(1.-a2)*nv*nv);
        float gl=nv*sqrt(a2+(1.-a2)*diffuseTerm*diffuseTerm);
        float visibility=0.5/max(gv+gl,1e-5);
        vec3 f0=clamp(.04*specColor,0.,1.);
        vec3 fresnel=F_Schlick(f0,1.,saturate(dot(viewDir,H)));
        vec3 ggx=any(greaterThan(f0,vec3(0.))) ? fresnel*(distribution*visibility) : vec3(0.);
        reflectedLight.directSpecular+=cone*reach*diffuseTerm*spot.spec*specularResponse
            *mix(highlight*reflectance,ggx,saturate(coopGGX));
    `;

function replaceOnce(source, anchor, replacement) {
    if (source.split(anchor).length !== 2) throw Error('coopSurface: lobbyLights 着色器锚点不匹配: ' + anchor);
    return source.replace(anchor, replacement);
}

export function coopSurface(mat, materialName, commanderId) {
    if (!mat.isMeshPhongMaterial) return null;
    const uniforms = {
        coopGGX: { value: 1 },
        coopSkin: { value: skinNames.get(commanderId)?.includes(materialName) ? 0.65 : 0 },
        coopRoughnessScale: { value: 1 },
    };
    const previous = mat.onBeforeCompile, previousKey = mat.customProgramCacheKey;
    mat.onBeforeCompile = function(shader, renderer) {
        previous.call(this, shader, renderer);
        let source = shader.fragmentShader;
        // 空灯组的原生循环为零次。GLSL 仍要求声明数组的长度至少为一。
        if (shader.uniforms.lobbySpots?.value?.length === 0) {
            source = replaceOnce(source, 'uniform LobbySpot lobbySpots[0];', 'uniform LobbySpot lobbySpots[1];');
        }
        source = replaceOnce(source, '#include <common>', '#include <common>\nuniform float coopGGX, coopSkin, coopRoughnessScale;');
        source = replaceOnce(source, nativeDiffuse, softDiffuse);
        shader.fragmentShader = replaceOnce(source, nativeSpec, microfacet);
        Object.assign(shader.uniforms, uniforms);
    };
    mat.customProgramCacheKey = function() { return previousKey.call(this) + '|coop-ggx-skin-v1'; };
    mat.needsUpdate = true;
    return uniforms;
}
