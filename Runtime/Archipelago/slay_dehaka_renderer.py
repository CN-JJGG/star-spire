"""Native launcher GLB/DNA viewport. No browser, server or extra dependency.

glTF loading and texture preparation run outside the UI thread. Kivy owns the
single framebuffer and uploads only the active host and selected organs. CPU
assets use a bounded six-entry LRU; all GL resources and scheduled callbacks are released on close.
"""
from slay_dehaka_locale import L, F, localized, english
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import bisect
import json
import logging
import math
import struct
import time
from threading import Lock

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import (BindTexture, Callback, ClearBuffers, ClearColor, Color,
                           Fbo, Line, Mesh, Rectangle, RenderContext)
from kivy.graphics.opengl import glEnable, glDisable, GL_DEPTH_TEST, GL_CULL_FACE
from kivy.graphics.transformation import Matrix
from kivy.uix.widget import Widget

ROOT = Path(__file__).resolve().parent / 'slay_dehaka_preview/model-preview'
IDENTITY = (1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.)
FMT = [(b'a_position', 3, 'float'), (b'a_normal', 3, 'float'),
       (b'a_uv', 2, 'float'), (b'a_joints', 4, 'float'),
       (b'a_weights', 4, 'float'), (b'a_material', 1, 'float'),
       (b'a_color', 4, 'float'), (b'a_params', 4, 'float')]
STRIDE = sum(x[1] for x in FMT)
MODEL_TEXTURE_LAYERS = 4
ATLAS_MAX_PIXELS = 4_194_304
FBO_MAX_PIXELS = 2_400_000


def kivy_matrix(values):
    matrix = Matrix()
    matrix.set(flat=values)
    return matrix


def mul(a, b):
    return tuple(sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
                 for c in range(4) for r in range(4))


def transform(m, v):
    return tuple(sum(m[k * 4 + r] * v[k] for k in range(4)) for r in range(4))


def trs(t=(0, 0, 0), q=(0, 0, 0, 1), s=(1, 1, 1)):
    x, y, z, w = q
    return ((1-2*y*y-2*z*z)*s[0], (2*x*y+2*w*z)*s[0], (2*x*z-2*w*y)*s[0], 0,
            (2*x*y-2*w*z)*s[1], (1-2*x*x-2*z*z)*s[1], (2*y*z+2*w*x)*s[1], 0,
            (2*x*z+2*w*y)*s[2], (2*y*z-2*w*x)*s[2], (1-2*x*x-2*y*y)*s[2], 0,
            t[0], t[1], t[2], 1)


def lerp(a, b, f, quaternion=False):
    if quaternion and sum(x*y for x, y in zip(a, b)) < 0:
        b = tuple(-x for x in b)
    value = tuple(x + (y-x)*f for x, y in zip(a, b))
    if quaternion:
        length = math.sqrt(sum(x*x for x in value)) or 1
        value = tuple(x/length for x in value)
    return value


class GLB:
    def __init__(self, path):
        raw = path.read_bytes()
        magic, version, length = struct.unpack_from('<III', raw)
        if magic != 0x46546c67 or version != 2 or length != len(raw):
            raise ValueError(L('GLB 文件不完整。'))
        p = 12
        while p < len(raw):
            size, kind = struct.unpack_from('<II', raw, p)
            block = raw[p+8:p+8+size]
            if kind == 0x4e4f534a:
                self.doc = json.loads(block)
            elif kind == 0x004e4942:
                self.binary = block
            p += size+8
        self._accessors = {}

    def accessor(self, index):
        if index in self._accessors:
            return self._accessors[index]
        a = self.doc['accessors'][index]
        view = self.doc['bufferViews'][a['bufferView']]
        code = {5120:'b', 5121:'B', 5122:'h', 5123:'H', 5125:'I', 5126:'f'}[a['componentType']]
        count = {'SCALAR':1, 'VEC2':2, 'VEC3':3, 'VEC4':4, 'MAT4':16}[a['type']]
        size = struct.calcsize('<'+code*count)
        stride = view.get('byteStride', size)
        offset = view.get('byteOffset', 0) + a.get('byteOffset', 0)
        rows = [struct.unpack_from('<'+code*count, self.binary, offset+i*stride) for i in range(a['count'])]
        if a.get('normalized') and a['componentType'] != 5126:
            maximum = {5120:127, 5121:255, 5122:32767, 5123:65535, 5125:4294967295}[a['componentType']]
            rows = [tuple(max(-1., x/maximum) for x in row) for row in rows]
        self._accessors[index] = rows
        return rows

    def image(self, texture):
        from PIL import Image
        image_index = self.doc['textures'][texture['index']]['source']
        source = self.doc['images'][image_index]
        if 'bufferView' not in source:
            raise ValueError(L('模型贴图必须随 GLB 打包。'))
        view = self.doc['bufferViews'][source['bufferView']]
        offset = view.get('byteOffset', 0)
        return Image.open(BytesIO(self.binary[offset:offset+view['byteLength']])).convert('RGBA')


class ModelAsset:
    """Worker-side glTF data, retaining the visible materials' native texels."""
    def __init__(self, path, info):
        from PIL import Image
        self.info, self.path = info, path
        glb = GLB(path)
        self.nodes = glb.doc.get('nodes', [])
        self.parents = {}
        for index, node in enumerate(self.nodes):
            for child in node.get('children', []):
                self.parents[child] = index
        self.names = {node.get('extras', {}).get('name', node.get('name', '')): i for i, node in enumerate(self.nodes)}
        self.names.update({node.get('name', ''):i for i, node in enumerate(self.nodes)})
        self.skins = glb.doc.get('skins', [])
        self.inverse = [glb.accessor(s['inverseBindMatrices']) if 'inverseBindMatrices' in s
                        else [IDENTITY]*len(s['joints']) for s in self.skins]
        self.bone_count = sum(len(s['joints']) for s in self.skins) or 1
        self.skin_offset = []
        offset = 0
        for skin in self.skins:
            self.skin_offset.append(offset)
            offset += len(skin['joints'])
        self.clips = {}
        for animation in glb.doc.get('animations', []):
            channels = []
            for channel in animation['channels']:
                sampler = animation['samplers'][channel['sampler']]
                channels.append((channel['target']['node'], channel['target']['path'],
                                 [x[0] for x in glb.accessor(sampler['input'])],
                                 glb.accessor(sampler['output']), sampler.get('interpolation', 'LINEAR')))
            self.clips[animation.get('name', 'Idle')] = channels
        all_materials = glb.doc.get('materials', []) or [{}]
        used_materials = sorted({prim.get('material',0)
            for node in self.nodes if 'mesh' in node
            and node.get('extras',{}).get('sc2_visible_idle') is not False
            and node.get('name') not in info.get('hidden_mesh_nodes',[])
            for prim in glb.doc['meshes'][node['mesh']]['primitives']
            if prim.get('mode',4)==4}) or [0]
        material_remap = {old:new for new,old in enumerate(used_materials)}
        materials = [all_materials[index] for index in used_materials]
        self.material_count=len(materials)
        self.original_material_count=len(all_materials)
        self.source_texture_sizes=[]
        self.material_options=[];self.emissive_factors=[];self.specular_factors=[]
        patches=[]
        material_params = []
        for index, material in enumerate(materials):
            pbr = material.get('pbrMetallicRoughness', {})
            extensions=material.get('extensions',{})
            specular=extensions.get('KHR_materials_specular',{})
            mode={'OPAQUE':0.,'MASK':1.,'BLEND':2.}.get(material.get('alphaMode','OPAQUE'),0.)
            # Kivy chooses glUniform*iv versus *fv from the Python value type.
            # JSON legitimately stores 2 or [1,1,1], but these GLSL uniforms
            # are vec4/vec3 and always require floating-point components.
            self.material_options.append(tuple(map(float,(
                extensions.get('KHR_materials_emissive_strength',{}).get('emissiveStrength',1.),
                specular.get('specularFactor',1.),material.get('normalTexture',{}).get('scale',1.),mode))))
            self.emissive_factors.append(tuple(map(float,material.get('emissiveFactor',[0.,0.,0.]))))
            self.specular_factors.append(tuple(map(float,specular.get('specularColorFactor',[1.,1.,1.]))))
            params = [pbr.get('roughnessFactor', .65), pbr.get('metallicFactor', 0),
                      1. if material.get('normalTexture') else 0., material.get('alphaCutoff', .5) if material.get('alphaMode') == 'MASK' else 0.]
            material_params.append((pbr.get('baseColorFactor', [1,1,1,1]), params))
            layers=[glb.image(texture) if texture else None for texture in [pbr.get('baseColorTexture'),
                material.get('normalTexture'),material.get('emissiveTexture'),specular.get('specularColorTexture')]]
            self.source_texture_sizes.extend(image.size for image in layers if image is not None)
            width=max((image.width for image in layers if image is not None),default=4)
            height=max((image.height for image in layers if image is not None),default=4)
            factor=min(1.,2048/max(width,height))
            patches.append((max(4,round(width*factor)),max(4,round(height*factor)),layers))

        # A rectangular shelf atlas preserves non-square source maps. Only
        # visible materials are resident; four pixels of repeated edge texels
        # keep linear filtering inside each material, without neighbouring bleed.
        pad=4;scale=1.
        while True:
            sizes=[(max(4,round(w*scale))+pad*2,max(4,round(h*scale))+pad*2) for w,h,_ in patches]
            widest=max(w for w,h in sizes)
            candidates=[]
            for width in sorted({widest,1536,2048,3072,4096}):
                if width<widest or width>4096:continue
                x=y=row_height=used_width=0;places={}
                for index in sorted(range(len(sizes)),key=lambda i:sizes[i][1],reverse=True):
                    w,h=sizes[index]
                    if x+w>width:x=0;y+=row_height;row_height=0
                    places[index]=(x,y,w-pad*2,h-pad*2)
                    x+=w;used_width=max(used_width,x);row_height=max(row_height,h)
                height=y+row_height
                if height<=4096 and used_width*height<=ATLAS_MAX_PIXELS:
                    candidates.append((used_width*height,used_width,height,places))
            if candidates:
                _,atlas_width,atlas_height,places=min(candidates,key=lambda row:row[0]);break
            scale*=.8
        self.atlas_size=(atlas_width,atlas_height)
        self.atlas_tile=max(max(w,h) for _,_,w,h in places.values())
        self.texture_bytes=atlas_width*atlas_height*4*MODEL_TEXTURE_LAYERS
        self.cols=self.rows=1
        self.atlas_rects=[]
        fills=[(255,255,255,255),(128,128,255,255),(0,0,0,255),(255,255,255,255)]
        atlases=[Image.new('RGBA',self.atlas_size,fill) for fill in fills]
        for index,(_,_,layers) in enumerate(patches):
            x,y,width,height=places[index];x+=pad;y+=pad
            self.atlas_rects.append(((x+.5)/atlas_width,(y+.5)/atlas_height,
                                     (width-1)/atlas_width,(height-1)/atlas_height))
            for layer,source in enumerate(layers):
                image=source.resize((width,height),Image.Resampling.LANCZOS) if source is not None else Image.new('RGBA',(width,height),fills[layer])
                atlas=atlases[layer];atlas.paste(image,(x,y))
                atlas.paste(image.crop((0,0,1,height)).resize((pad,height)),(x-pad,y))
                atlas.paste(image.crop((width-1,0,width,height)).resize((pad,height)),(x+width,y))
                atlas.paste(image.crop((0,0,width,1)).resize((width,pad)),(x,y-pad))
                atlas.paste(image.crop((0,height-1,width,height)).resize((width,pad)),(x,y+height))
                for dx,dy,px,py in [(-pad,-pad,0,0),(width,-pad,width-1,0),(-pad,height,0,height-1),(width,height,width-1,height-1)]:
                    atlas.paste(Image.new('RGBA',(pad,pad),image.getpixel((px,py))),(x+dx,y+dy))
        self.atlas_pngs = []
        for image in atlases:
            stream = BytesIO()
            image.save(stream, format='PNG')
            self.atlas_pngs.append(stream.getvalue())
        self.meshes, self.points = [], []
        for ni, node in enumerate(self.nodes):
            if 'mesh' not in node:
                continue
            if node.get('extras',{}).get('sc2_visible_idle') is False or node.get('name') in info.get('hidden_mesh_nodes',[]):
                continue
            for prim in glb.doc['meshes'][node['mesh']]['primitives']:
                if prim.get('mode',4) != 4:
                    continue
                a = prim['attributes']
                positions = glb.accessor(a['POSITION'])
                n = len(positions)
                normals = glb.accessor(a['NORMAL']) if 'NORMAL' in a else [(0,1,0)]*n
                uvs = glb.accessor(a['TEXCOORD_0']) if 'TEXCOORD_0' in a else [(0,0)]*n
                joints = glb.accessor(a['JOINTS_0']) if 'JOINTS_0' in a else [(0,0,0,0)]*n
                weights = glb.accessor(a['WEIGHTS_0']) if 'WEIGHTS_0' in a else [(0,0,0,0)]*n
                material = material_remap[prim.get('material',0)]
                color, params = material_params[material]
                vertices = []
                skin_offset = self.skin_offset[node['skin']] if 'skin' in node else 0
                for p, normal, uv, j, w in zip(positions,normals,uvs,joints,weights):
                    vertices.extend((*p,*normal,*uv,*(v+skin_offset for v in j),*w,float(material),*color,*params))
                indices = [x[0] for x in glb.accessor(prim['indices'])] if 'indices' in prim else list(range(n))
                self.meshes.append((vertices, indices, ni, 'skin' in node))
                self.points.extend(positions)
        self.anatomy = info.get('anatomy', {})
        self.world = []
        self.update_pose('Idle', 0)
        # Bind-posed source coordinates are glTF Y-up. Include actual node transforms.
        posed = []
        for vertices, _, ni, skinned in self.meshes:
            for k in range(0, len(vertices), STRIDE):
                p = (*vertices[k:k+3],1.)
                if skinned:
                    js = vertices[k+8:k+12]; ws = vertices[k+12:k+16]
                    bp = [transform(self.bones[int(j)], p) for j in js]
                    posed.append(tuple(sum(b[r]*w for b,w in zip(bp,ws)) for r in range(3)))
                else:
                    posed.append(transform(self.world[ni], p)[:3])
        mins = [min(p[c] for p in posed) for c in range(3)]
        maxs = [max(p[c] for p in posed) for c in range(3)]
        self.bounds_min=tuple(mins);self.bounds_max=tuple(maxs)
        motion_bounds=info.get('tentacle_motion_bounds')
        if motion_bounds:
            self.bounds_min=tuple(motion_bounds['min']);self.bounds_max=tuple(motion_bounds['max'])
            mins=self.bounds_min;maxs=self.bounds_max
        self.center = tuple((a+b)*.5 for a,b in zip(mins,maxs))
        self.size = max(b-a for a,b in zip(mins,maxs)) or 1.

    def update_pose(self, clip, elapsed):
        values = {}
        channels = self.clips.get(clip, [])
        if not channels and self.clips:
            channels = next((v for k,v in self.clips.items() if 'idle' in k.lower()), next(iter(self.clips.values())))
        duration = max((c[2][-1] for c in channels if c[2]), default=0)
        t = elapsed % duration if duration else 0
        for ni, path, times, output, interpolation in channels:
            if not times:
                continue
            at = max(0,min(len(times)-2,bisect.bisect_right(times,t)-1))
            after = min(at+1,len(times)-1)
            f = 0 if interpolation == 'STEP' else (t-times[at])/(times[after]-times[at] or 1)
            if interpolation == 'CUBICSPLINE':
                value = output[at*3+1] # source exports normally use LINEAR
            else:
                value = lerp(output[at],output[after],max(0,min(1,f)),path=='rotation')
            values.setdefault(ni,{})[path] = value
        world = {}
        def visit(index):
            if index in world:
                return world[index]
            node = self.nodes[index]
            v = values.get(index,{})
            local = tuple(node['matrix']) if 'matrix' in node and not v else trs(v.get('translation',node.get('translation',(0,0,0))),v.get('rotation',node.get('rotation',(0,0,0,1))),v.get('scale',node.get('scale',(1,1,1))))
            world[index] = mul(visit(self.parents[index]),local) if index in self.parents else local
            return world[index]
        self.world = [visit(i) for i in range(len(self.nodes))]
        control=self.info.get('tentacle_control')
        if control:
            start=self.names.get(control['start_bone']);tip=self.names.get(control['tip_bone'])
            hardpoint=self.names.get(control['hardpoint_bone'])
            if start is not None and tip is not None:
                dock=tuple(self.world[start][12+c]+control['dock_offset_gltf'][c] for c in range(3))
                amount=0.
                if clip=='Attack':
                    phase=min(1.,max(0.,elapsed/float(control['outbound_seconds'])))
                    amount=phase*phase*(3.-2.*phase)
                elif clip=='Return':
                    phase=min(1.,max(0.,elapsed/float(control['return_seconds'])))
                    amount=1.-phase*phase*(3.-2.*phase)
                target=tuple(dock[c]+control['attack_offset_gltf'][c]*amount for c in range(3))
                delta=tuple(target[c]-self.world[tip][12+c] for c in range(3))
                for index,matrix in enumerate(self.world):
                    ancestor=index
                    while ancestor!=tip and ancestor in self.parents:ancestor=self.parents[ancestor]
                    if ancestor==tip:
                        values=list(matrix)
                        for c in range(3):values[12+c]+=delta[c]
                        self.world[index]=tuple(values)
                if hardpoint is not None:
                    values=list(self.world[hardpoint]);values[12:15]=dock;self.world[hardpoint]=tuple(values)
                self.tentacle_pose={'dock':dock,'target':target,'extension':amount}
        self.bones = [mul(self.world[node], inverse) for skin,inverses in zip(self.skins,self.inverse) for node,inverse in zip(skin['joints'],inverses)] or [IDENTITY]


VS = '''
attribute vec3 a_position; attribute vec3 a_normal; attribute vec2 a_uv;
attribute vec4 a_joints; attribute vec4 a_weights; attribute float a_material;
attribute vec4 a_color; attribute vec4 a_params;
uniform mat4 camera; uniform mat4 studio_view; uniform mat4 model_matrix; uniform mat4 bones[BONE_COUNT];
uniform float skinned; uniform float dna_mode;
varying vec3 normal; varying vec3 position; varying vec2 uv;
varying float material; varying vec4 color; varying vec4 params;
void main(){
  mat4 m = model_matrix;
  if(skinned>.5){m = model_matrix*(bones[int(a_joints.x)]*a_weights.x + bones[int(a_joints.y)]*a_weights.y + bones[int(a_joints.z)]*a_weights.z + bones[int(a_joints.w)]*a_weights.w);}
  vec4 p=m*vec4(a_position,1.);
  position=dna_mode>.5?p.xyz:(studio_view*p).xyz;
  normal=normalize(mat3(m)*a_normal);
  if(dna_mode<.5)normal=normalize(mat3(studio_view)*normal);
  uv=a_uv; material=a_material;
  color=a_color; params=a_params; gl_Position=camera*p;
}'''
FS = '''
#ifdef GL_ES
precision highp float;
#extension GL_OES_standard_derivatives : enable
#endif
uniform sampler2D texture0; uniform sampler2D normal_map; uniform sampler2D emissive_map; uniform sampler2D specular_map;
uniform vec2 atlas_grid; uniform float surface_alpha; uniform float selected_band;
uniform float dna_mode; uniform vec3 organ_tint; uniform vec3 gene_tint;
uniform vec4 atlas_rects[MATERIAL_COUNT]; uniform vec4 material_options[MATERIAL_COUNT];
uniform vec3 material_emissive[MATERIAL_COUNT]; uniform vec3 material_specular[MATERIAL_COUNT];
varying vec3 normal; varying vec3 position; varying vec2 uv;
varying float material; varying vec4 color; varying vec4 params;
const float PI=3.14159265;
vec3 linear_color(vec3 c){return mix(pow((c+.055)/1.055,vec3(2.4)),c/12.92,step(c,vec3(.04045)));}
vec3 display_color(vec3 c){return mix(1.055*pow(max(c,vec3(0.)),vec3(1./2.4))-.055,12.92*c,step(c,vec3(.0031308)));}
vec3 tone_map(vec3 c){return clamp((c*(2.51*c+.03))/(c*(2.43*c+.59)+.14),0.,1.);}
vec3 fresnel(float v,vec3 f0){return f0+(1.-f0)*pow(1.-v,5.);}
vec3 studio_light(vec3 n,vec3 v,vec3 l,vec3 radiance,vec3 albedo,vec3 f0,float roughness,float metal){
 vec3 h=normalize(v+l);float nl=max(dot(n,l),0.);float nv=max(dot(n,v),.001);
 float nh=max(dot(n,h),0.);float vh=max(dot(v,h),0.);float a=roughness*roughness;float a2=a*a;
 float denominator=nh*nh*(a2-1.)+1.;float d=a2/max(PI*denominator*denominator,.0001);
 float k=(roughness+1.)*(roughness+1.)/8.;float g=(nv/(nv*(1.-k)+k))*(nl/(nl*(1.-k)+k));
 vec3 f=fresnel(vh,f0);vec3 spec=d*g*f/max(4.*nv*nl,.001);
 return ((1.-f)*(1.-metal)*albedo/PI+spec)*radiance*nl;
}
void main(){
 if(dna_mode>.5){
   vec2 tile=vec2(mod(material,atlas_grid.x),floor(material/atlas_grid.x));
   vec2 tex=(tile+vec2(fract(uv.x),1.-fract(uv.y)))/atlas_grid;
   vec4 base=texture2D(texture0,tex)*color;vec3 n=normalize(normal);
   if(!gl_FrontFacing)n=-n;
   float light=.36+.58*max(0.,dot(n,normalize(vec3(2.,4.,3.))))+.27*max(0.,dot(n,normalize(vec3(-3.,1.,-2.))));
   vec3 rgb=base.rgb*light*organ_tint*1.30+texture2D(emissive_map,tex).rgb;
   if(material>.5)rgb*=gene_tint;
   if(abs(material-selected_band)<.1)rgb+=vec3(.36,.48,.27);
   gl_FragColor=vec4(rgb,base.a*surface_alpha);return;
 }
 int mat=int(material+.5);vec4 rect=atlas_rects[mat];
 // glTF already stores top-left UVs and PNG rows upload in that order.
 vec2 tex=rect.xy+fract(uv)*rect.zw;
 vec4 sampled=texture2D(texture0,tex);float alpha=sampled.a*color.a;
 vec4 options=material_options[mat];
 if(options.w>.5&&options.w<1.5&&alpha<params.w)discard;
 vec3 n=normalize(normal);
 if(!gl_FrontFacing)n=-n;
 if(params.z>.5){
   vec3 dp1=dFdx(position),dp2=dFdy(position);vec2 duv1=dFdx(uv),duv2=dFdy(uv);
   vec3 dp2perp=cross(dp2,n),dp1perp=cross(n,dp1);
   vec3 t=dp2perp*duv1.x+dp1perp*duv2.x;vec3 b=dp2perp*duv1.y+dp1perp*duv2.y;
   float length2=max(dot(t,t),dot(b,b));
   if(length2>1.e-18){
     float invmax=inversesqrt(length2);vec3 tangent=texture2D(normal_map,tex).xyz*2.-1.;
     tangent.xy*=options.z;n=normalize(mat3(t*invmax,b*invmax,n)*tangent);
   }
 }
 vec3 albedo=linear_color(sampled.rgb)*color.rgb*organ_tint;
 float roughness=clamp(params.x,.18,1.);float metal=clamp(params.y,0.,1.);
 vec3 specular=linear_color(texture2D(specular_map,tex).rgb)*material_specular[mat]*options.y;
 vec3 f0=mix(.04*specular,albedo,metal);vec3 v=normalize(-position);
 // Studio lights stay relative to the camera, so turning a unit never puts
 // its entire visible side into the fixed world light's shadow.
 vec3 hemi=mix(vec3(.26,.27,.30),vec3(.65,.74,.86),clamp(n.y*.5+.5,0.,1.));
 vec3 rgb=albedo*hemi*.62;
 rgb+=studio_light(n,v,normalize(vec3(-.55,.8,1.)),vec3(3.5,3.30,3.05),albedo,f0,roughness,metal);
 rgb+=studio_light(n,v,normalize(vec3(.8,.15,.65)),vec3(1.30,1.55,1.85),albedo,f0,roughness,metal);
 rgb+=studio_light(n,v,normalize(vec3(.35,.65,-.9)),vec3(1.30,1.75,2.40),albedo,f0,roughness,metal);
 rgb+=linear_color(texture2D(emissive_map,tex).rgb)*material_emissive[mat]*options.x;
 gl_FragColor=vec4(display_color(tone_map(rgb*1.05)),(options.w>1.5?alpha:1.)*surface_alpha);
}'''


def dna_geometry(entries=()):
    vertices, indices, anchors = [], [], {}
    def tube(a,b,r,color,band,sides=7):
        direction=[b[i]-a[i] for i in range(3)]
        length=math.sqrt(sum(x*x for x in direction)) or 1
        d=[x/length for x in direction]
        up=(0,1,0) if abs(d[1])<.9 else (1,0,0)
        u=(d[1]*up[2]-d[2]*up[1], d[2]*up[0]-d[0]*up[2], d[0]*up[1]-d[1]*up[0])
        length=math.sqrt(sum(x*x for x in u)) or 1;u=tuple(x/length for x in u)
        v=(d[1]*u[2]-d[2]*u[1],d[2]*u[0]-d[0]*u[2],d[0]*u[1]-d[1]*u[0])
        start=len(vertices)//STRIDE
        for center in (a,b):
            for j in range(sides):
                angle=2*math.pi*j/sides
                normal=tuple(math.cos(angle)*u[c]+math.sin(angle)*v[c] for c in range(3))
                p=tuple(center[c]+r*normal[c] for c in range(3))
                vertices.extend((*p,*normal,.5,.5,0,0,0,0,0,0,0,0,float(band),*color,.7,0,0,0))
        for j in range(sides):
            k=(j+1)%sides
            indices.extend((start+j,start+k,start+sides+j,start+k,start+sides+k,start+sides+j))
    entries=list(entries)[:10]
    core_rungs,rungs_per_gene=8,3
    count=core_rungs+rungs_per_gene*len(entries)
    colors={'abundant_metabolism':(.30,.79,.48,1),'aggressive_expression':(.89,.41,.35,1),
            'homeostasis':(.40,.62,.90,1)}
    for i in range(count):
        t=i*.32
        band=0 if i<core_rungs else 1+(i-core_rungs)//rungs_per_gene
        y=(i-(count-1)/2)*.105
        p=(.37*math.cos(t),y,.37*math.sin(t));q=(-p[0],y,-p[2])
        entry=entries[band-1] if band else None
        color=colors.get(entry['module'],(.24,.64,.54,1)) if entry else (.74,.48,.24,1)
        if entry and entry.get('expression')=='dominant':color=tuple(v*.65 for v in color[:3])+(1,)
        tube(p,q,.025,color,band)
        anchors.setdefault(band,[]).append((0,y,0))
        if i<count-1:
            ny=y+.105;nt=t+.32
            tube(p,(.37*math.cos(nt),ny,.37*math.sin(nt)),.037,(.73,.82,.56,1),band)
            tube(q,(-.37*math.cos(nt),ny,-.37*math.sin(nt)),.037,(.44,.56,.66,1),band)
    projected={key:tuple(sum(x[c] for x in value)/len(value) for c in range(3)) for key,value in anchors.items()}
    projected[-1]=(0,(count-1)*.105/2,0)
    return vertices,indices,projected


class EvolutionViewport(Widget):
    """One native FBO embedded directly in the launcher's organ editor."""
    def __init__(self, on_landmarks=None, on_dna_pick=None, on_dna_drag=None, **kwargs):
        super().__init__(**kwargs)
        self.on_landmarks,self.on_dna_pick=on_landmarks,on_dna_pick
        self.on_dna_drag=on_dna_drag
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='DehakaModel')
        self._cache_lock=Lock()
        self.cache=OrderedDict();self.token=0;self.closed=False
        self.asset=None;self.mode='organ';self.unit_id='';self.model_stage=None;self.clip='Idle';self.elapsed=0
        self.yaw=.45;self.pitch=.13;self.zoom=1.;self.paused=False;self.layer='all'
        self.status=L('正在载入模型');self.error='';self.frame_count=0
        self.draw_count=0
        self.active_band=1;self.projected={};self.slot_kind='body';self.visuals=[]
        self._loading_unit=None;self._future=None
        self._organ_assets={};self._organ_contexts={};self._organ_future=None
        self._organ_apply_event=None;self._organ_token=0;self._organ_selection=None
        self._organ_manifest={};self.organ_error=''
        self._apply_event=None
        self._contexts=[];self._textures=[];self._drag=None;self._touch=None
        self._dna_drag_band=None;self._dna_item_drag=False
        self.callback_error_count=0;self.last_callback_error=''
        self._landmark_event=Clock.create_trigger(self._notify_landmarks,0)
        self.fbo=Fbo(size=(400,400),with_depthbuffer=True)
        self.canvas.add(self.fbo)
        with self.canvas:
            Color(1,1,1,1)
            self.image=Rectangle(texture=self.fbo.texture,pos=self.pos,size=self.size)
        self.bind(pos=self._layout,size=self._layout)
        self._layout()
        self.event=Clock.schedule_interval(self._frame,1/30)
        self._dna_entries=[];self._dna_mesh=dna_geometry()
        self._shader_bones=1
        self.suspended=False
        from kivy.core.window import Window
        self._window=Window
        Window.bind(on_minimize=self._suspend,on_restore=self._resume)

    def _suspend(self,*_):
        self.suspended=True

    def _resume(self,*_):
        self.suspended=False

    def _layout(self,*_):
        if self.closed:return
        self.image.pos=self.pos;self.image.size=self.size
        quality=1.35 if self.mode=='organ' else 1.
        width=max(64,round(self.width*quality));height=max(64,round(self.height*quality))
        fit=min(1.,math.sqrt(FBO_MAX_PIXELS/(width*height)),2048/max(width,height))
        self.fbo.size=(max(64,int(width*fit)),max(64,int(height*fit)))
        self.image.texture=self.fbo.texture

    def set_unit(self,unit_id,stage=None):
        if self.closed:return
        if self.unit_id==unit_id and self.model_stage==stage and (self.asset is not None or self._loading_unit==unit_id):
            return
        self._release_touch()
        if self._apply_event:
            self._apply_event.cancel();self._apply_event=None
        self.unit_id=unit_id;self.model_stage=stage;self.token+=1;token=self.token
        self._cancel_organ_load()
        self._organ_assets={};self._organ_contexts={};self._organ_selection=None
        self._loading_unit=unit_id
        if self._future:self._future.cancel()
        self.asset=None;self.elapsed=0;self.status=L('正在载入模型');self.error=''
        self.projected={}
        if self.mode=='organ':self.fbo.clear();self._contexts=[];self._textures=[]
        def load():
            manifest_path=ROOT/'asset-manifest.json'
            if manifest_path.is_file():
                manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
                info=manifest['units'].get(unit_id)
            else:
                key={'AP_DH_DehakaCoop':'dehaka','AP_PrimalZergling':'primalzergling'}.get(unit_id)
                info={'model':f'assets/{key}.glb','key':key} if key else None
            if not info:
                raise FileNotFoundError(L('该单位模型尚未就绪。'))
            if stage:
                selected=next((row for row in info.get('stages',[]) if row['id']==stage),None)
                if selected:
                    info=dict(info,**selected)
            path=(ROOT/info['model']).resolve()
            if ROOT.resolve() not in path.parents:
                raise ValueError(L('模型路径无效。'))
            key=str(path)+str(path.stat().st_mtime_ns)
            with self._cache_lock:
                if key in self.cache:
                    asset=self.cache.pop(key);self.cache[key]=asset
                    return asset
            anatomy_path=ROOT/'anatomy-map.json'
            if not isinstance(info.get('anatomy'),dict) and anatomy_path.is_file():
                info=dict(info,anatomy=json.loads(anatomy_path.read_text(encoding='utf-8')).get('units',{}).get(info.get('key'),{}))
            asset=ModelAsset(path,info)
            with self._cache_lock:
                if not self.closed:
                    self.cache[key]=asset
                    while len(self.cache)>6:self.cache.popitem(last=False)
            return asset
        future=self.executor.submit(load);self._future=future
        def done(f):
            if self.closed or token!=self.token:
                return
            def apply(_):
                self._apply_event=None
                if self.closed or token!=self.token:return
                self._loading_unit=None
                self._future=None
                try:
                    self.asset=f.result();self.status=L('拖动旋转 · 滚轮缩放');self.error=''
                    if self.mode=='organ':self._build_model()
                    self._request_organs()
                except Exception as exc:
                    self.error=str(exc);self.status=L('模型加载失败')
                self._landmark_event()
            self._apply_event=Clock.schedule_once(apply,0)
        future.add_done_callback(done)

    def set_mode(self,mode):
        if self.closed:return
        if mode not in ('organ','gene'):raise ValueError('Unknown evolution viewport mode')
        if self.mode==mode and self._contexts:return
        self._release_touch()
        self.mode=mode;self.yaw=.45;self.pitch=.13;self.zoom=1.
        self._layout()
        self.projected={}
        if mode=='gene':self._build_dna()
        elif self.asset:self._build_model()
        else:
            self.fbo.clear();self._contexts=[];self._textures=[]
            self._landmark_event()

    def _begin(self,bones,materials=3):
        self.fbo.clear();self._textures=[];self._contexts=[]
        self._organ_contexts={}
        self._shader_bones=bones
        self.fbo.shader.vs=VS.replace('BONE_COUNT',str(max(1,bones)))
        self.fbo.shader.fs=FS.replace('MATERIAL_COUNT',str(max(1,materials)))
        if not self.fbo.shader.success:
            raise RuntimeError(L('显卡无法编译模型着色器。'))
        with self.fbo:
            ClearColor(.025,.038,.033,1)
            ClearBuffers(clear_color=True,clear_depth=True)
            Callback(self._begin_draw)

    def _begin_draw(self, *_):
        self.draw_count+=1
        glEnable(GL_DEPTH_TEST)
        glDisable(GL_CULL_FACE)

    def _texture(self,data):
        # Atlases are always PNG. Avoid CoreImage's all-format discovery: PIL
        # retains failed optional plugin import tracebacks, which otherwise
        # keep the first model's build frame and completed Future alive.
        from kivy.core.image.img_pil import ImageLoaderPIL
        loader=ImageLoaderPIL('__inline__.png',rawdata=BytesIO(data),inline=True,
                              ext='png',nocache=True)
        image=CoreImage(loader,nocache=True)
        texture=image.texture;texture.wrap='clamp_to_edge'
        self._textures.append(image)
        return texture

    def _build_model(self):
        asset=self.asset
        if not asset:return
        self._begin(asset.bone_count+1,asset.material_count)
        textures=[self._texture(png) for png in asset.atlas_pngs]
        with self.fbo:
            BindTexture(texture=textures[1],index=1)
            BindTexture(texture=textures[2],index=2)
            BindTexture(texture=textures[3],index=3)
            for vertices,indices,ni,skinned in asset.meshes:
                # All primitives share their source skeleton. Unskinned node
                # transforms are baked once; skinned data stays GPU animated.
                if not skinned:
                    vertices=list(vertices)
                    matrix=asset.world[ni]
                    for i in range(0,len(vertices),STRIDE):
                        vertices[i:i+3]=transform(matrix,(*vertices[i:i+3],1))[:3]
                        vertices[i+3:i+6]=transform(matrix,(*vertices[i+3:i+6],0))[:3]
                        vertices[i+12:i+16]=[1.,0.,0.,0.]
                        vertices[i+8:i+12]=[float(asset.bone_count),0.,0.,0.]
                Mesh(vertices=vertices,indices=indices,fmt=FMT,mode='triangles',texture=textures[0])
            Callback(lambda *_:glDisable(GL_DEPTH_TEST))
        self.fbo['normal_map']=1;self.fbo['emissive_map']=2;self.fbo['specular_map']=3
        self.fbo['atlas_grid']=(float(asset.cols),float(asset.rows))
        self.fbo['skinned']=1.;self.fbo['dna_mode']=0.
        self.fbo['surface_alpha']=.48 if self.layer=='internal' else 1.
        self.fbo['organ_tint']=self._tint()
        for index in range(asset.material_count):
            self.fbo[f'atlas_rects[{index}]']=asset.atlas_rects[index]
            self.fbo[f'material_options[{index}]']=asset.material_options[index]
            self.fbo[f'material_emissive[{index}]']=asset.emissive_factors[index]
            self.fbo[f'material_specular[{index}]']=asset.specular_factors[index]
        self.fbo[f'bones[{asset.bone_count}]']=Matrix()
        # A separate identity entry also serves static meshes in a skinned GLB.
        self._contexts=[self.fbo]
        self._append_organs()
        self._frame(0)

    def _cancel_organ_load(self):
        self._organ_token+=1
        if self._organ_apply_event:
            self._organ_apply_event.cancel();self._organ_apply_event=None
        if self._organ_future:self._organ_future.cancel()
        self._organ_future=None

    def _organ_host(self,module_id):
        if not self.asset:return None
        return self._organ_manifest.get('modules',{}).get(module_id,{}).get('hosts',{}).get(self.asset.info.get('key'))

    def _request_organs(self):
        if self.closed or not self.asset:return
        if not self._organ_manifest:
            path=ROOT/'external-organ-manifest.json'
            if not path.is_file():return
            self._organ_manifest=json.loads(path.read_text(encoding='utf-8'))
        modules=self._organ_manifest.get('modules',{})
        wanted=tuple(sorted({m for m in self.visuals if m in modules and self._organ_host(m)}))
        selection=(self.asset.info.get('key'),wanted)
        if selection==self._organ_selection and (self._organ_future or all(m in self._organ_assets for m in wanted)):
            return
        self._cancel_organ_load();self._organ_selection=selection
        self._organ_assets={m:a for m,a in self._organ_assets.items() if m in wanted}
        if not wanted:
            if self.mode=='organ' and self._organ_contexts:self._build_model()
            return
        self.organ_error='';token=self._organ_token
        infos={m:self._organ_manifest['models'][modules[m]['model_id']] for m in wanted}
        def load():
            assets={}
            for module_id,info in infos.items():
                if self.closed or token!=self._organ_token:return {}
                path=(ROOT/info['model']).resolve()
                if ROOT.resolve() not in path.parents:raise ValueError(L('器官模型路径无效。'))
                key=str(path)+str(path.stat().st_mtime_ns)
                with self._cache_lock:
                    asset=self.cache.pop(key,None)
                    if asset is not None:self.cache[key]=asset
                if asset is None:
                    asset=ModelAsset(path,info)
                    with self._cache_lock:
                        if not self.closed and token==self._organ_token:
                            self.cache[key]=asset
                            while len(self.cache)>6:self.cache.popitem(last=False)
                assets[module_id]=asset
            return assets
        future=self.executor.submit(load);self._organ_future=future
        def done(f):
            if self.closed or token!=self._organ_token:return
            def apply(_):
                self._organ_apply_event=None
                if self.closed or token!=self._organ_token:return
                self._organ_future=None
                try:
                    self._organ_assets=f.result()
                    if self.mode=='organ':self._build_model()
                except Exception as exc:
                    self.organ_error=str(exc)
                    logging.getLogger(__name__).exception('External organ model load failed')
            self._organ_apply_event=Clock.schedule_once(apply,0)
        future.add_done_callback(done)

    def _append_organs(self):
        for module_id,asset in self._organ_assets.items():
            if module_id not in self.visuals or not self._organ_host(module_id):continue
            self._append_organ(module_id,asset)

    def _append_organ(self,module_id,asset):
        # Separate contexts preserve each source skeleton without joining rigs
        # or exceeding the per-shader vertex uniform limit.
        context=RenderContext()
        context.shader.vs=VS.replace('BONE_COUNT',str(asset.bone_count+1))
        context.shader.fs=FS.replace('MATERIAL_COUNT',str(asset.material_count))
        if not context.shader.success:raise RuntimeError(L('显卡无法编译器官着色器。'))
        textures=[self._texture(png) for png in asset.atlas_pngs]
        with context:
            BindTexture(texture=textures[1],index=1)
            BindTexture(texture=textures[2],index=2)
            BindTexture(texture=textures[3],index=3)
            Callback(self._begin_draw)
            for vertices,indices,ni,skinned in asset.meshes:
                if not skinned:
                    vertices=list(vertices);matrix=asset.world[ni]
                    for i in range(0,len(vertices),STRIDE):
                        vertices[i:i+3]=transform(matrix,(*vertices[i:i+3],1))[:3]
                        vertices[i+3:i+6]=transform(matrix,(*vertices[i+3:i+6],0))[:3]
                        vertices[i+12:i+16]=[1.,0.,0.,0.]
                        vertices[i+8:i+12]=[float(asset.bone_count),0.,0.,0.]
                Mesh(vertices=vertices,indices=indices,fmt=FMT,mode='triangles',texture=textures[0])
            Callback(lambda *_:glDisable(GL_DEPTH_TEST))
        context['normal_map']=1;context['emissive_map']=2;context['specular_map']=3
        context['atlas_grid']=(float(asset.cols),float(asset.rows))
        context['skinned']=1.;context['dna_mode']=0.;context['surface_alpha']=1.
        context['organ_tint']=(1.,1.,1.);context['selected_band']=0.
        for index in range(asset.material_count):
            for field,values in [('atlas_rects',asset.atlas_rects),('material_options',asset.material_options),
                                 ('material_emissive',asset.emissive_factors),('material_specular',asset.specular_factors)]:
                context[f'{field}[{index}]']=values[index]
        context[f'bones[{asset.bone_count}]']=Matrix()
        self.fbo.add(context);self._organ_contexts[module_id]=context;self._contexts.append(context)

    def _organ_matrix(self,host):
        node=self.asset.names.get(host['bone'])
        if node is None:return None
        point=self.asset.world[node][12:15]
        forward=transform(self.asset.world[node],(0.,-1.,0.,0.))
        yaw=math.atan2(forward[0],forward[2])-float(host.get('head_idle_yaw_radians',0.))
        rotation=(0.,math.sin(yaw*.5),0.,math.cos(yaw*.5))
        offset=transform(trs(q=rotation),(*host.get('offset_gltf',(0.,0.,0.)),0.))
        scale=float(host['scale'])
        return trs(t=tuple(point[i]+offset[i] for i in range(3)),q=rotation,s=(scale,)*3)

    def _build_dna(self):
        self._begin(1)
        from PIL import Image
        stream=BytesIO();Image.new('RGBA',(3,1),(255,255,255,255)).save(stream,format='PNG')
        white=self._texture(stream.getvalue())
        stream=BytesIO();Image.new('RGBA',(3,1),(0,0,0,255)).save(stream,format='PNG')
        black=self._texture(stream.getvalue())
        with self.fbo:
            BindTexture(texture=white,index=1);BindTexture(texture=black,index=2)
            Mesh(vertices=self._dna_mesh[0],indices=self._dna_mesh[1],fmt=FMT,mode='triangles',texture=white)
            Callback(lambda *_:glDisable(GL_DEPTH_TEST))
        self.fbo['normal_map']=1;self.fbo['emissive_map']=2
        self.fbo['atlas_grid']=(3.,1.);self.fbo['skinned']=0.;self.fbo['dna_mode']=1.
        self.fbo['surface_alpha']=1.;self.fbo['organ_tint']=(1.,1.,1.)
        self.fbo['gene_tint']=self._gene_tint()
        self.fbo['model_matrix']=Matrix()
        self._contexts=[self.fbo]
        self._frame(0)

    def _tint(self):
        return (.80,.94,.80) if 'layered_carapace' in self.visuals else (1.,.91,.82) if 'vital_heart' in self.visuals else (1.,1.,1.)

    def _gene_tint(self):
        return (1.,1.,1.)

    def set_gene_entries(self,entries):
        if self.closed:return
        entries=[dict(module=row['module'],expression=row['expression']) for row in entries[:10]]
        if entries==self._dna_entries:return
        self._dna_entries=entries;self._dna_mesh=dna_geometry(entries)
        if self.mode=='gene':self._build_dna()

    def set_configuration(self,visuals,layer='all'):
        changed=set(self.visuals)!=set(visuals)
        self.visuals=list(visuals);self.layer=layer
        if changed:
            self._request_organs()
            if self.mode=='organ' and self.asset:self._build_model()
        if self._contexts and self.mode=='organ':
            self.fbo['surface_alpha']=.48 if layer=='internal' else 1.
            self.fbo['organ_tint']=self._tint()
        elif self._contexts and self.mode=='gene':
            self.fbo['gene_tint']=self._gene_tint()

    def select_dna_band(self,band):
        self.active_band=band
        if self.on_dna_pick:self.on_dna_pick(band)

    def _camera_matrices(self):
        if self.mode=='gene':center=(0,0,0);size=3.5
        elif self.asset:
            center=self.asset.center;size=self.asset.size
            low=list(self.asset.bounds_min);high=list(self.asset.bounds_max)
            for module_id in self._organ_contexts:
                host=self._organ_host(module_id);organ=self._organ_assets.get(module_id)
                matrix=self._organ_matrix(host) if host else None
                if matrix is None or organ is None:continue
                corners=[transform(matrix,(x,y,z,1.)) for x in (organ.bounds_min[0],organ.bounds_max[0])
                         for y in (organ.bounds_min[1],organ.bounds_max[1]) for z in (organ.bounds_min[2],organ.bounds_max[2])]
                low=[min(low[i],*(p[i] for p in corners)) for i in range(3)]
                high=[max(high[i],*(p[i] for p in corners)) for i in range(3)]
            center=tuple((low[i]+high[i])*.5 for i in range(3));size=max(high[i]-low[i] for i in range(3)) or 1.
        else:return IDENTITY,IDENTITY
        rotation=mul(trs(q=(0,math.sin(self.yaw/2),0,math.cos(self.yaw/2))),trs(q=(math.sin(self.pitch/2),0,0,math.cos(self.pitch/2))))
        translation=trs(t=tuple(-v for v in center))
        view=mul(trs(t=(0,0,-size*2.05/self.zoom)),mul(rotation,translation))
        aspect=max(1,self.width)/max(1,self.height)
        near=size*.005;far=size*30;f=1/math.tan(math.radians(33)/2)
        projection=(f/aspect,0,0,0,0,f,0,0,0,0,(far+near)/(near-far),-1,0,0,2*far*near/(near-far),0)
        return mul(projection,view),view

    def _camera(self):
        return self._camera_matrices()[0]

    def _project(self,matrix,p):
        x,y,z,w=transform(matrix,(*p,1.))
        return ((x/w+1)*.5,(y/w+1)*.5) if w>0 else None

    def _frame(self,dt):
        if self.closed or self.paused or self.suspended or not self.get_root_window() or not self._contexts:return
        self.elapsed+=min(dt,.1);self.frame_count+=1
        if self.mode=='gene' and self._touch is None:
            self.yaw=(self.yaw+min(dt,.1)*.30)%math.tau
        camera,studio_view=self._camera_matrices()
        self.fbo['camera']=kivy_matrix(camera)
        self.fbo['studio_view']=kivy_matrix(studio_view)
        self.fbo['selected_band']=float(self.active_band)
        projected={}
        if self.mode=='organ' and self.asset:
            asset=self.asset;asset.update_pose(self.clip,self.elapsed)
            for index,matrix in enumerate(asset.bones):
                self.fbo[f'bones[{index}]']=kivy_matrix(matrix)
            self.fbo['model_matrix']=Matrix()
            for module_id,context in self._organ_contexts.items():
                organ=self._organ_assets.get(module_id);host=self._organ_host(module_id)
                matrix=self._organ_matrix(host) if host else None
                if organ is None or matrix is None:continue
                organ.update_pose('Idle',self.elapsed)
                context['camera']=kivy_matrix(camera);context['studio_view']=kivy_matrix(studio_view)
                context['model_matrix']=kivy_matrix(matrix)
                for index,bone in enumerate(organ.bones):context[f'bones[{index}]']=kivy_matrix(bone)
            for slot,entry in asset.anatomy.items():
                if not isinstance(entry,dict):continue
                nodes=[asset.names[n] for n in entry.get('nodes',[]) if n in asset.names]
                if nodes:
                    p=tuple(sum(asset.world[i][12+c] for i in nodes)/len(nodes) for c in range(3))
                    projected[slot]=self._project(camera,p)
        elif self.mode=='gene':
            projected={band:self._project(camera,p) for band,p in self._dna_mesh[2].items()}
        self.projected=projected
        # Tab changes also rebuild the overlay widgets. Dispatch only after the
        # caller finishes that update; a presentation error must never cancel
        # the permanent animation Clock event.
        self._landmark_event()
        self.fbo.ask_update()

    def _notify_landmarks(self,*_):
        if self.closed or not self.on_landmarks:return
        try:
            self.on_landmarks(self.projected)
            self.last_callback_error=''
        except Exception as exc:
            self.callback_error_count+=1
            signature=f'{type(exc).__name__}: {exc}'
            if signature!=self.last_callback_error:
                logging.getLogger(__name__).exception('Evolution overlay update failed')
            self.last_callback_error=signature

    def _release_touch(self):
        was_drag=self._dna_item_drag;band=self._dna_drag_band
        if self._touch is not None:
            self._touch.ungrab(self)
        self._touch=None;self._drag=None
        self._dna_drag_band=None;self._dna_item_drag=False
        if was_drag and self.on_dna_drag:self.on_dna_drag('cancel',band,None)

    def dna_band_at(self, x, y, radius=28):
        """Narrow segment hit area leaves the surrounding canvas for rotation."""
        if self.mode!='gene':return None
        distances=[(math.hypot(self.x+p[0]*self.width-x,self.y+p[1]*self.height-y),band)
                   for band,p in self.projected.items() if p and band>=-1]
        if distances and min(distances)[0]<=radius:return min(distances)[1]
        return None

    def on_touch_down(self,touch):
        if not self.collide_point(*touch.pos):return super().on_touch_down(touch)
        if touch.is_mouse_scrolling:
            self.zoom=max(.55,min(1.7,self.zoom*(1.1 if touch.button=='scrollup' else 1/1.1)))
            return True
        touch.grab(self);self._touch=touch;self._drag=(touch.x,touch.y,touch.x,touch.y)
        self._dna_drag_band=self.dna_band_at(touch.x,touch.y)
        self._dna_item_drag=False
        return True

    def on_touch_move(self,touch):
        if touch.grab_current is not self:return super().on_touch_move(touch)
        if self._dna_drag_band is not None and self._dna_drag_band>0 and self.on_dna_drag:
            if not self._dna_item_drag and math.hypot(touch.x-self._drag[0],touch.y-self._drag[1])>7:
                self._dna_item_drag=True
            if self._dna_item_drag:self.on_dna_drag('move',self._dna_drag_band,self.to_window(*touch.pos))
            return True
        self.yaw+=touch.dx*.008;self.pitch=max(-.7,min(.7,self.pitch-touch.dy*.006))
        return True

    def on_touch_up(self,touch):
        if touch.grab_current is not self:return super().on_touch_up(touch)
        touch.ungrab(self)
        band=self._dna_drag_band;item_drag=self._dna_item_drag
        clicked=self.mode=='gene' and self._drag and math.hypot(touch.x-self._drag[0],touch.y-self._drag[1])<8
        self._touch=None;self._drag=None
        self._dna_drag_band=None;self._dna_item_drag=False
        if item_drag and self.on_dna_drag:self.on_dna_drag('end',band,self.to_window(*touch.pos))
        elif clicked and band is not None and band>=0:self.select_dna_band(band)
        return True

    def dispose(self):
        if self.closed:
            return
        self.closed=True;self.token+=1;self.event.cancel();self._landmark_event.cancel()
        self._cancel_organ_load()
        self._release_touch()
        self.unbind(pos=self._layout,size=self._layout)
        self._window.unbind(on_minimize=self._suspend,on_restore=self._resume)
        if self._apply_event:
            self._apply_event.cancel();self._apply_event=None
        if self._future:
            self._future.cancel()
        self._future=None;self._loading_unit=None
        self.executor.shutdown(wait=False,cancel_futures=True)
        self.fbo.clear();self._contexts=[];self._textures=[]
        with self._cache_lock:
            self.cache.clear()
        self.asset=None
        self._organ_assets={};self._organ_contexts={};self._organ_selection=None;self._organ_manifest={}
        self._dna_entries=[];self._dna_mesh=([],[],{})
        self.on_landmarks=None;self.on_dna_pick=None;self.on_dna_drag=None
        self.image.texture=None
        self.canvas.clear()
        self.fbo=None

