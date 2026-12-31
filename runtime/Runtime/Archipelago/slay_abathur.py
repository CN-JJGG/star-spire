"""Journey-local Abathur builds and native SC2 specimen catalogs."""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
from xml.etree import ElementTree as ET

import slay_abathur_parts as lab

NODES = {"head": ("jaws",), "crown": ("crest",), "arms": ("sickles", "claws", "hooks"),
         "extra": ("blades", "tusks"), "legs": ("legs",), "back": ("wings", "brood", "optic"),
         "spine": ("wings", "brood", "optic"), "flanks": ("acid",)}
BODIES = tuple("roach hydralisk ravager mutalisk broodlord viper guardian devourer lurker leviathan brutalisk overlord drone swarmhost".split())
AERIAL = frozenset("mutalisk broodlord viper guardian devourer leviathan overlord".split())
ARMORED = frozenset(("ravager","swarmhost","brutalisk","leviathan"))
MODELS = Path(__file__).with_name("abathur_models")


def chassis(plan):
    body = plan.get("body","roach")
    if body == "scout":
        return "roach"
    if body == "bulwark":
        return "ravager"
    if body not in BODIES:
        raise ValueError("无效的躯体。")
    return body

BASE = {"head": "jaws", "arms": "sickles", "legs": "legs"}
KEY = "SpireAbathurSpecimen"


def check_unlock(root):
    """阿巴瑟实验版是否已解锁：只认 Config 下带签名的 experiment:abathur 授权。

    abathur_lab.json 只存装配方案，不再是解锁凭据（旧版只写 version 的文件一律无效）。
    """
    from slay_console_security import has_valid_grant
    if has_valid_grant(Path(root)/"Config", "experiment:abathur"):
        return
    raise ValueError("请先通过控制台解锁阿巴瑟。")


def validated(plan):
    if not isinstance(plan, dict):
        raise ValueError("无效的装配方案。")
    name, parts = plan.get("name"), plan.get("parts")
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 16
            or not name.isprintable() or any(c in name for c in "<>")):
        raise ValueError("单位名称需为 1 至 16 个可见字符，不能含尖括号。")
    body = chassis(plan)
    if not isinstance(parts, dict):
        raise ValueError("无效的躯体或组件。")
    parts = dict(parts)
    for old, part, new in (("head","crest","crown"), ("arms","blades","extra")):
        if parts.get(old) == part and new not in parts:
            parts[new] = parts.pop(old)
    if any(not isinstance(v,str) or not lab.fits(k,v) for k,v in parts.items()):
        raise ValueError("组件与节点不匹配。")
    result = {"name": name.strip(), "parts": parts}
    if "body" in plan:
        result["body"] = body
    return result


CAPACITY = 12
DEFAULTS = {
    "0": {"name":"工蜂", "body":"drone", "parts":{"arms":"claws","legs":"legs"}},
    "1": {"name":"王虫", "body":"overlord", "parts":{"back":"optic"}},
}


def roster(state):
    builds = {slot:validated(plan) for slot,plan in DEFAULTS.items()}
    saved = state.get("abathur_roster")
    if saved is None and state.get("abathur_plan"):
        saved = {"2":state["abathur_plan"]}
    for slot,plan in (saved or {}).items():
        if slot not in {str(i) for i in range(CAPACITY)}:
            raise ValueError("无效的实验体编号。")
        builds[slot] = validated(plan)
    return builds


def save_plan(s, ctx, plan, slot="2"):
    from slay_commanders import data, recruitment_id
    from slay_expedition import transaction
    if recruitment_id(ctx.slay_config) != "abathur":
        raise ValueError("仅限阿巴瑟旅程。")
    if slot not in tuple(map(str,range(CAPACITY))):
        raise ValueError("无效的实验体编号。")
    def update():
        state = data(s,ctx)
        builds = roster(state)
        unlocked = lab.inventory(state)
        discovered = lab.discoveries(state)
        if plan is None:
            if slot in DEFAULTS:
                builds[slot] = validated(DEFAULTS[slot])
            else:
                builds.pop(slot,None)
        else:
            build = validated(plan)
            if not build["parts"]:
                raise ValueError("请至少安装一个组件。")
            if slot in DEFAULTS and chassis(build) != DEFAULTS[slot]["body"]:
                raise ValueError("基础方案必须保留原躯体。")
            if slot == "0" and "legs" not in build["parts"]:
                raise ValueError("基础工蜂需要步足才能采集和建造。")
            lab.validate(state,chassis(build),build["parts"])
            builds[slot] = build
            discovered.extend(p["id"] for p in lab.PAIRS if lab.matches(p,build["parts"]))
        state["ab_discoveries"] = sorted(set(discovered))
        state["ab_components"]=sorted(unlocked)
        state.update(abathur_roster=builds, abathur_active=slot if slot in builds else None)
        state.pop("abathur_plan",None)
    transaction(s, ctx, update)


def deployment(s, ctx):
    if not lab.enabled(ctx):
        return None
    from slay_commanders import data
    state=data(s,ctx)
    builds=roster(state)
    ranks=lab.levels(state)
    for plan in builds.values():
        active={k:ranks[k] for k in plan["parts"].values() if ranks.get(k)}
        if active:
            plan["_ranks"]=active
    return builds


def anatomy(plan):
    parts = {k:lab.PARTS[v]["mesh"] for k,v in plan["parts"].items()}
    wings = "wings" in parts.values()
    flying = (wings or chassis(plan) in AERIAL) and not parts.get("legs")
    groups = {k+":"+v for k,v in parts.items() if k in ("back","spine")}
    if "legs" in parts:
        groups.update(("legs",parts["legs"]))
    if "head" in parts:
        groups.add(parts["head"])
    if "crown" in parts:
        groups.add("crown" if "head" in parts and parts["crown"]=="crest" else parts["crown"])
    if "arms" in parts:
        groups.add(parts["arms"])
    if "extra" in parts:
        groups.add("extra" if "arms" in parts and parts["extra"] == "blades" else parts["extra"])
    if "flanks" in parts:
        groups.add(parts["flanks"])
    return groups, flying


def _shape_components(model, table, region, section, count, plan):
    # REGN v3 gives independent skinned vertex ranges for mounted pieces.
    # Only move positions, never reindex triangles, bone weights or UVs.
    shapes = {}
    for slot, part in plan["parts"].items():
        if part not in lab.SHAPES:
            continue
        mesh = lab.PARTS[part]["mesh"]
        if slot in ("back", "spine"):
            mesh = slot+":"+mesh
        if slot=="crown" and "head" in plan["parts"]:
            mesh = "crown"
        shapes[mesh] = lab.SHAPES[part]
    if not shapes:
        return
    ranges = [struct.unpack_from("<II",model,region[1]+36*i+8) for i in range(region[2])]
    vertex_count = max(first+n for first,n in ranges)
    buffers = [section(i)[1] for i in range(count)
               if section(i)[0]==b"__8U" and section(i)[2]==vertex_count*32]
    if len(buffers)!=1:
        raise ValueError("实验体顶点格式不匹配。")
    for i,group in enumerate(table["regions"]):
        if group not in shapes and group!="base":
            continue
        first,n = ranges[i]
        for mesh in (("legs","jaws") if group=="base" else (group,)):
            if mesh not in shapes:
                continue
            vertices = range(first,first+n)
            if group=="base":
                start,size=table["groups"][mesh][0]
                vertices=set(struct.unpack_from(f"<{size}H",model,table["offset"]+2*start))
            sx,sy,sz,px,py,pz = shapes[mesh]
            for j in vertices:
                offset=buffers[0]+j*32
                x,y,z=struct.unpack_from("<3f",model,offset)
                # Fade into the shared seam of the shell and keep feet grounded.
                blend=1
                if mesh=="legs":
                    blend=max(0,min(1,(.35-z)*5))
                if mesh=="jaws":
                    blend=max(0,min(1,(-y-.45)*9))
                struct.pack_into("<3f",model,offset,
                    x+(x-(px if x>=0 else -px))*(sx-1)*blend,
                    y+(y-py)*(sy-1)*blend,z+(z-pz)*(sz-1)*blend)


def model_bytes(plan, textures=None):
    # Keep complete triangles and only draw equipped mesh batches. Never
    # submit a zero-area triangle buffer to the client for an empty slot.
    visible, flying = anatomy(plan)
    body = chassis(plan)
    path = MODELS / (body + ("-air.m3" if flying else "-land.m3"))
    model = bytearray(path.read_bytes())
    table = json.loads(path.with_suffix(".json").read_text("utf8"))
    if hashlib.sha256(model).hexdigest() != table["sha256"] or not visible <= table["groups"].keys():
        raise ValueError("实验体躯体与组件索引不匹配。")
    # Stub inactive diffuse slots with an existing texture. Tokens are fixed
    # width, so the binary section table remains valid across builds.
    used={table["donors"][key] for key in visible if key in table["donors"]}
    for source,token in table["textures"].items():
        if source not in used:
            model=model.replace((token+".dds").encode(),b"Drone.dds")
        elif textures is not None:
            textures[token]=source
    visible.add("torso")
    idx, count = struct.unpack_from("<II",model,4)
    def section(i):
        return struct.unpack_from("<4sIII",model,idx+16*i)
    div = next(section(i)[1] for i in range(count) if section(i)[0]==b"_VID")
    region = section(struct.unpack_from("<I",model,div+16)[0])
    bat_idx = struct.unpack_from("<I",model,div+28)[0]
    tag,start,n,version = section(bat_idx)
    if region[0]!=b"NGER" or region[3]!=3 or tag!=b"_TAB" or version!=1 or len(table["regions"])!=n:
        raise ValueError("躯体模型结构不匹配。")
    _shape_components(model,table,region,section,count,plan)
    # Region zero holds the shared, skinned appendages. Extra bodies have a
    # separate torso batch. Leave all other region offsets / bone lists intact.
    limit = struct.unpack_from("<I",model,region[1]+20)[0]
    spans = sorted((i,length,key) for key,group in table["groups"].items() for i,length in group if i<limit)
    face = table["offset"]
    indices = model[face:face+spans[0][0]*2]
    for i,length,key in spans:
        if key in visible:
            indices.extend(model[face+2*i:face+2*(i+length)])
    if indices:
        model[face:face+len(indices)]=indices
        struct.pack_into("<I",model,region[1]+20,len(indices)//2)
        visible.add("base")
    batches = b"".join(model[start+14*i:start+14*(i+1)] for i,key in enumerate(table["regions"]) if key in visible)
    if not batches:
        raise ValueError("躯体缺少可见组件。")
    model[start:start+n*14] = batches.ljust(n*14,b"\xaa")
    struct.pack_into("<I",model,div+24,len(batches)//14)
    struct.pack_into("<I",model,idx+16*bat_idx+8,len(batches)//14)
    return bytes(model)


TRAIN = "SpireAbathurTrain"
MENU = "SpireAbathurMenu"
ASSET = "Assets\\Spire\\Abathur\\"


# Portrait, wireframe suffix and response bank from the matching AP unit.
BODY_MEDIA = {
    "drone": ("DronePortrait","Drone","Drone_"),
    "overlord": ("OverlordPortrait","Overlord","Overlord_"),
    "hydralisk": ("HydraliskPortrait","Hydralisk","Hydralisk_"),
    "ravager": ("RavagerPortrait","Ravagers","Ravager_"),
    "mutalisk": ("MutaliskPortrait","Mutalisk","Mutalisk_"),
    "broodlord": ("AP_BroodLordEx1Portrait","BroodLord","BroodLord_"),
    "viper": ("AP_ViperEx1Portrait","Viper","LairViper_"),
    "guardian": ("AP_GuardianSCBW@Portrait","PrimalZergGuardian","AP_GuardianSCBW@"),
    "devourer": ("AP_DevourerSCBW@Portrait","DevourerEx3","AP_DevourerSCBW@"),
    "lurker": ("AP_LurkerEx1BPortrait","Lurker","Lurker_"),
    "leviathan": ("AP_LeviathanPortrait","Leviathan","AP_Leviathan_"),
    "swarmhost": ("SwarmHostPortrait","SwarmHost","SwarmHost_"),
}


def catalog_changes(read, builds):
    """Independent records per slot, with no replacement of normal larva or roach data."""
    trees = {}
    files = {}
    text = {}
    sub = ET.SubElement

    def entry(kind, tag, key, **attrs):
        path = f"Base.SC2Data/GameData/{kind}Data.xml"
        if path not in trees:
            trees[path] = ET.fromstring(read(path) or b"<Catalog/>")
        root = trees[path]
        node = root.find(f"{tag}[@id='{key}']")
        return node if node is not None else sub(root,tag,id=key,**attrs)

    def fields(node,**values):
        for name,val in values.items():
            sub(node,name,value=str(val))

    def button(key, title, tooltip, icon):
        fields(entry("Button","CButton",key), Icon=icon, AlertIcon=icon)
        text["Button/Name/"+key] = title
        text["Button/Tooltip/"+key] = tooltip

    button(MENU,"实验体孵化","打开当前旅程保存的实验体方案。",r"Assets\Textures\btn-unit-zerg-larva.dds")
    train = entry("Abil","CAbilTrain",TRAIN)
    fields(train,Activity="UI/Spawning")
    cards = []
    for base in ("AP_Hatchery","AP_Lair","AP_Hive"):
        building = entry("Unit","CUnit",base)
        sub(building,"AbilArray",Link=TRAIN)
        main = building.find("CardLayouts[@index='0']")
        if main is None:
            main = sub(building,"CardLayouts",index="0")
        sub(main,"LayoutButtons",Face=MENU,Type="Submenu",SubmenuCardId="AbSp",SubmenuIsSticky="1",Row="1",Column="2")
        card = sub(building,"CardLayouts",CardId="AbSp")
        sub(card,"LayoutButtons",Face="Cancel",Type="CancelSubmenu",Row="2",Column="4")
        sub(card,"LayoutButtons",Face="Cancel",Type="AbilCmd",AbilCmd="que5CancelToSelection,CancelLast",Row="2",Column="3")
        cards.append(card)

    for slot,plan in sorted(builds.items(),key=lambda pair:int(pair[0])):
        ranks = plan.get("_ranks",{})
        plan = validated(plan)
        idx = int(slot)
        key = KEY+str(idx+1)
        parts = plan["parts"]
        body = chassis(plan)
        spec = lab.stats(body,parts,ranks)
        flying,worker = spec["flying"],spec["worker"]
        ranged = bool(parts.keys() & {"head","crown"})
        melee = bool(parts.keys() & {"arms","extra"})
        name = plan["name"]
        # Use the native AP command faces. Some catalog names differ from body IDs.
        face = {"guardian":"primalguardian","devourer":"devourerex3"}.get(body,body)
        icon = "Assets\\Textures\\btn-unit-zerg-"+face+".dds"
        if body == "brutalisk":
            icon = ASSET+"BrutaliskIcon.dds"
            files[icon] = (MODELS/"BrutaliskIcon.dds").read_bytes()
        mode = "飞行" if flying else "地面"
        role = ("仅对空" if flying else "仅对地") if ranged or melee else "无攻击"
        skills = ("可采集资源和建造建筑。" if worker else "提供 8 点补给。" if body=='overlord' else "")
        info = f"方案 {idx+1:02}　{mode} · {role}<n/>{skills}" + ("近战　" if melee else "") + ("远程" if ranged else "")
        info += "<n/>"+"、".join(lab.PARTS[x]["name"]+("Ⅰ" if ranks.get(x)==1 else "Ⅱ" if ranks.get(x)==2 else "")
                                +(" ×2" if list(parts.values()).count(x)>1 else "") for x in dict.fromkeys(parts.values()))
        for pair in spec["pairs"]:
            info += f'<n/><c val="73E9CC">{pair["name"]}</c>　{pair["text"]}'
        button(key,"孵化"+name,info,icon)
        text["Unit/Name/"+key]=name
        text["Unit/Tooltip/"+key]=info
        command = f"Train{idx+1}"
        order = sub(train,"InfoArray",index=command,Time=str(spec["time"]))
        sub(order,"Button",DefaultButtonFace=key)
        sub(order,"Unit",value=key)
        for card in cards:
            sub(card,"LayoutButtons",Face=key,Type="AbilCmd",AbilCmd=TRAIN+","+command,
                Row=str(idx//5),Column=str(idx%5))

        donors = {}
        model = model_bytes(plan,donors)
        for token,source in donors.items():
            path = ASSET+token+".dds"
            if path not in files:
                files[path]=(MODELS/(source+".dds")).read_bytes()
        if body!="roach":
            # Fixed-length replacements leave M3 section offsets intact.
            texture = f"B{BODIES.index(body):03d}.dds"
            if model.count(b"Body.dds")!=1:
                raise ValueError("实验体外甲材质缺失。")
            model = model.replace(b"Body.dds",texture.encode())
            files[ASSET+texture]=(MODELS/(body+".dds")).read_bytes()
        for source in ("Drone","Overlord","Hooks","Tusks"):
            path = ASSET+source+".dds"
            if path not in files:
                files[path] = (MODELS/(source.lower()+".dds")).read_bytes()
        path = ASSET+key+".m3"
        files[path] = model
        fields(entry("Model","CModel",key),Model=path)
        actor = entry("Actor","CActorUnit",key,parent="AP_RoachBase",unitName=key)
        fields(actor, Model=key, BuildModel=key, PlacementModel=key,UnitIcon=icon,HeroIcon=icon)
        if body in BODY_MEDIA:
            portrait, frame, sounds = BODY_MEDIA[body]
            fields(actor,PortraitModel=portrait)
            for tag in ("GroupIcon","Wireframe"):
                sub(sub(actor,tag),"Image",index="0",value=r"Assets\Textures\Wireframe-Zerg-"+frame+".dds")
            for kind in ("Ready","What","Yes","Pissed"):
                voice = "What" if kind=="Pissed" and body in ("swarmhost","viper","leviathan") else kind
                sub(actor,"SoundArray",index=kind,value=sounds+voice)
        if flying:
            fields(actor,LifeArmorIcon=r"Assets\Textures\btn-upgrade-zerg-flyercarapace-level0.dds")
        unit = entry("Unit","CUnit",key,**({"parent":"AP_Drone"} if worker else {}))
        fields(unit,Name="Unit/Name/"+key, Race="Zerg", Sight=spec["sight"],
               LifeArmorName="Unit/LifeArmorName/ZergAirArmor" if flying else "Unit/LifeArmorName/ZergGroundArmor")
        fields(unit,LifeMax=spec["hp"],LifeStart=spec["hp"],LifeArmor=spec["armor"],
               LifeRegenRate=0.2734+spec["regen"],Speed=spec["speed"],Food=-spec["supply"])
        for resource in ("Minerals","Vespene"):
            sub(unit,"CostResource",index=resource,value=str(spec["gas" if resource=="Vespene" else "minerals"]))
        if spec["shield"]:
            fields(unit,ShieldMax=spec["shield"],ShieldStart=spec["shield"],ShieldRegenRate=spec["shieldRegen"],ShieldRegenDelay=5)
        if worker:
            # Keep the worker build pages and harvest commands. Burrowing would turn
            # this unique plan into a standard drone on resurfacing.
            sub(unit,"AbilArray",index="5",removed="1")
            sub(sub(unit,"CardLayouts",index="0"),"LayoutButtons",index="8",removed="1")
        else:
            fields(unit,Acceleration="3.25" if flying else "1000",
                   SpeedMultiplierCreep="1" if flying else "1.3",TurningRate="999",StationaryTurningRate="999",
                   Radius="0.625",InnerRadius="0.5",CargoSize=2,KillDisplay="Always")
            for flag in ["UseLineOfSight","ArmySelect"]:
                sub(unit,"FlagArray",index=flag,value="1")
            for attribute in ("Biological","Armored"):
                sub(unit,"Attributes",index=attribute,value="1")
            sub(unit,"PlaneArray",index="Air" if flying else "Ground",value="1")
            for layer in (["Flying"] if flying else ["Ground","ForceField","Small"]):
                sub(unit,"Collide",index=layer,value="1")
            if flying:
                fields(unit,Mover="Fly",Height="3.75",VisionHeight="4")
            for ability in ("stop","move","attack"):
                if ability!="attack" or melee or ranged:
                    sub(unit,"AbilArray",Link=ability)
            layout = sub(unit,"CardLayouts",index="0")
            for col,(face,cmd) in enumerate([("Move","move,Move"),("Stop","stop,Stop"),("MoveHoldPosition","move,HoldPos"),
                                               ("MovePatrol","move,Patrol"),("Attack","attack,Execute")]):
                if col!=4 or melee or ranged:
                    sub(layout,"LayoutButtons",Face=face,Type="AbilCmd",AbilCmd=cmd,Row="0",Column=str(col))
        sub(unit,"BehaviorArray",Link=key)
        buff = entry("Behavior","CBehaviorBuff",key)
        sub(buff,"InfoFlags",index="Hidden",value="1")
        mod = sub(buff,"Modification",AttackSpeedMultiplier=str(1+spec["haste"]/100))
        if spec.get("detector"):
            fields(mod, Detect=spec["detector"], DetectFilters="-;Missile")
            if not worker:
                sub(layout,"LayoutButtons",Face="Detector",Type="Passive",Row="2",Column="4")
        if spec["slow"]:
            slow=entry("Behavior","CBehaviorBuff",key+"Slow")
            fields(slow, Duration=spec["duration"],Icon=r"Assets\Textures\btn-unit-zerg-infestor.dds")
            fields(slow,Alignment="Negative")
            sub(slow,"Modification",MoveSpeedMultiplier=str(1-spec["slow"]/100))
            text["Behavior/Name/"+key+"Slow"]="神经迟缓"
            text["Behavior/Tooltip/"+key+"Slow"]=f'移动速度降低 {spec["slow"]}%。'
            fields(entry("Effect","CEffectApplyBehavior",key+"Slow"),Behavior=key+"Slow")
        if spec.get("drain"):
            heal=entry("Effect","CEffectModifyUnit",key+"Heal")
            sub(heal,"ImpactUnit",Value="Caster")
            fields(sub(heal,"VitalArray",index="Life"),Change=spec["drain"])
            if spec.get("flux"):
                fields(sub(heal,"VitalArray",index="Shields"),Change=spec["flux"])
        if worker and not (ranged or melee):
            sub(unit,"WeaponArray",index="0",removed="1")
        for shot in (True,False):
            if not (ranged if shot else melee):
                continue
            wid = key+("Shot" if shot else "Claw")
            sub(unit,"WeaponArray",index=str(int(not shot and ranged)),Link=wid)
            weapon = entry("Weapon","CWeaponLegacy",wid)
            plane = "Air" if flying else "Ground"
            damage=entry("Effect","CEffectDamage",wid+"Damage",parent="AP_AcidSalivaU" if shot else "AP_RoachUMelee")
            fields(damage,Amount=spec["rangedHit" if shot else "meleeHit"])
            bonuses = (("heavy","Armored"),("bio","Biological"),("light","Light"),("mech","Mechanical"),
                       ("psi","Psionic"),("bombard","Structure")) if shot else (
                       ("siege","Structure"),("pierce","Armored"),("rend","Light"),("carve","Biological"),("drill","Mechanical"))
            for stat,attribute in bonuses:
                if spec.get(stat):
                    sub(damage,"AttributeBonus",index=attribute,value=str(spec[stat]))
            effects=entry("Effect","CEffectSet",wid+"Impact")
            if spec["slow"]:
                sub(effects,"EffectArray",value=key+"Slow")
            if spec.get("drain"):
                sub(effects,"EffectArray",value=key+"Heal")
            splash=spec.get("splash",0)+spec.get("burst" if shot else "cleave",0)
            if splash:
                aoe=entry("Effect","CEffectDamage",wid+"Splash",parent="DU_WEAP_MISSILE")
                fields(aoe,Amount=spec["rangedHit" if shot else "meleeHit"],Kind="Splash",
                       SearchFilters=plane+";Self,Player,Ally,Neutral,Missile,Stasis,Dead,Hidden,Invulnerable")
                sub(aoe,"AreaArray",Radius=str(spec["radius"]),Fraction=str(splash/100))
                sub(aoe,"ExcludeArray",Value="Target")
                sub(effects,"EffectArray",value=wid+"Splash")
            sub(effects,"EffectArray",value=wid+"Damage")
            if shot:
                fields(entry("Effect","CEffectLaunchMissile",wid+"Launch"),ImpactEffect=wid+"Impact",AmmoUnit="AP_AcidSalivaWeapon")
                attack=entry("Actor","CActorAction",wid+"Attack",parent="GenericAttack",effectLaunch=wid+"Launch")
                sub(attack,"LaunchAttachQuery",Methods="Head")
                sub(attack,"LaunchSiteOps",Ops="SOpAttachHead")
                sub(attack,"LaunchAssets",Sound="Roach_AttackLaunchRanged")
            text["Weapon/Name/"+wid]="腐蚀喷射" if shot else "撕裂突击"
            fields(weapon,TargetFilters=plane+",Visible;Missile,Stasis,Dead,Hidden,Invulnerable",
                   Icon="Assets\\Textures\\btn-upgrade-zerg-"+("missileattacks" if shot else "meleeattacks")+"-level0.dds",
                   Range=spec["range"] if shot else spec["reach"],
                   MinimumRange=spec["reach"] if shot and melee else 0, Period=2,
                   Effect=wid+("Launch" if shot else "Impact"),DisplayEffect=wid+"Damage")
            sub(weapon,"Options",index="Hidden",value="0")
            if not shot:
                sub(weapon,"Options",index="Melee",value="1")
            sub(sub(weapon,"Cost"),"Cooldown",Link="Weapon/"+key)
            anim = "Attack" if shot else "AttackCover"
            sub(actor,"On",Terms="WeaponStart."+wid+".AttackStart",
                Send="AnimBracketStart "+anim+(" Attack" if shot else " Attack,Cover"))
            sub(actor,"On",Terms="WeaponStop."+wid+".AttackStop",Send="AnimBracketStop "+anim)
    for path,root in trees.items():
        files[path]=ET.tostring(root,encoding="utf-8",xml_declaration=True)
    for locale in ("zhCN","enUS"):
        path=f"{locale}.SC2Data/LocalizedData/GameStrings.txt"
        files[path]=(read(path) or b"\xef\xbb\xbf")+("\r\n"+"".join(f"{k}={v}\r\n" for k,v in text.items())).encode()
    return files


def write_variant(path, builds):
    import mpyq
    from slay_mapcache import _member_name, _stormlib
    with path.open("rb") as stream:
        arc = mpyq.MPQArchive(stream, listfile=False)
        files = catalog_changes(lambda name: arc.read_file(_member_name(name)), builds)
        count = arc.header["block_table_entries"] + len(files) + 2
        grow = count > arc.header["hash_table_entries"]
    lib = _stormlib()
    handle = C.c_void_p()
    if not lib.SFileOpenArchive(str(path), 0, 0, C.byref(handle)):
        raise OSError("无法打开实验体地图副本")
    try:
        if grow and not lib.SFileSetMaxFileCount(handle, count + 16):
            raise OSError("地图容量不足")
        member = path.with_name("specimen.tmp")
        for name, raw in files.items():
            member.write_bytes(raw)
            if not lib.SFileAddFileEx(handle, str(member), _member_name(name), 0x80000200, 2, 2):
                raise OSError(f"写入实验体数据失败 {name}")
    finally:
        if not lib.SFileCloseArchive(handle):
            raise OSError("无法保存实验体地图")
    with path.open("rb") as stream:
        arc = mpyq.MPQArchive(stream, listfile=False)
        for name, raw in files.items():
            if arc.read_file(_member_name(name)) != raw:
                raise OSError(f"实验体数据校验失败 {name}")


def specimen_map(game_map, builds):
    from worlds._sc2common.bot.maps import Map
    raw_builds = builds
    builds = roster({"abathur_roster":builds})
    for slot,plan in builds.items():
        ranks=raw_builds.get(slot,{}).get("_ranks")
        if ranks:
            plan["_ranks"]=ranks
    source = Path(game_map.path)
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256")
        digest.update(b"abathur-roster-4")
        for module in (Path(__file__),Path(lab.__file__)):
            digest.update(module.read_bytes())
        textures = {"drone","overlord","hooks","tusks"}
        for plan in builds.values():
            donors = {}
            digest.update(model_bytes(plan,donors))
            textures.update(donors.values())
            textures.add(chassis(plan))
            if chassis(plan) == "brutalisk":
                textures.add("BrutaliskIcon")
        for name in sorted(textures-{"roach"}):
            digest.update((MODELS/(name+".dds")).read_bytes())
        digest.update(json.dumps(builds,sort_keys=True).encode())
        target = source.with_name(f"{source.stem}_ab_{digest.hexdigest()[:20]}.SC2Map")
        if not target.is_file():
            with tempfile.TemporaryDirectory(prefix=".abathur-", dir=source.parent) as work:
                staged = Path(work) / source.name
                stream.seek(0)
                with staged.open("wb") as out:
                    shutil.copyfileobj(stream, out)
                write_variant(staged, builds)
                try:
                    os.link(staged, target)
                except FileExistsError:
                    pass
    return Map(target)

