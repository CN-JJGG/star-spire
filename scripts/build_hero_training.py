"""Generate the training overlays from hero_skills.json. No changes to the upstream mods."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET
base=Path(__file__).resolve().parents[1]/'runtime/Runtime/Archipelago'
exp=base/'slay_stukov_experiments'
skills=json.loads((base/'hero_skills.json').read_text('utf8'))
data=exp/'Base.SC2Data/GameData'
root=ET.Element('Catalog')
def elem(p,tag,**kwargs):
    return ET.SubElement(p,tag,{k:str(v) for k,v in kwargs.items()})
def obj(tag,id,**kw):return elem(root,'C'+tag,id=id,**kw)
def val(p,tag,v,**kwargs):return elem(p,tag,value=v,**kwargs)
strings={}
hot={}
def button(key,title,desc,icon,shortcut=''):
    b=obj('Button',key)
    val(b,'Icon',r'Assets\Textures'+'\\'+icon+'.dds')
    for k,v in [('Name',title),('Tooltip',desc)]:
        path='Button/'+k+'/'+key
        val(b,k,path)
        strings[path]=v
    if shortcut:hot['Button/Hotkey/'+key]=shortcut
    return b
def gate(key):
    obj('Upgrade',key)
    c=obj('RequirementCountUpgrade',key)
    val(c,'Flags',0,index='TechTreeCheat')
    elem(c,'Count',Link=key,State='CompleteOnly')
    elem(obj('Requirement',key),'NodeArray',index='Show',Link=key)
    return key
gate('HTKMode')
gate('HTSMode')
elem(obj('Upgrade','HTRewindFree'),'EffectArray',Operation='Set',Reference='Abil,HTK14,Cost[0].Vital[Energy]',Value=0)
def old(id,extra=None):
    node=obj('RequirementNot',id+'Off')
    val(node,'OperandArray','HTKMode' if id=='HTKLegacy' else 'HTSMode',index=0)
    if extra:
        node=obj('RequirementAnd',id+'Both')
        val(node,'OperandArray',id+'Off',index=0)
        val(node,'OperandArray',extra,index=1)
    elem(obj('Requirement',id),'NodeArray',index='Show',Link=node.get('id'))
old('HTKLegacy')
old('HTSLegacy')
def condition(kind,key,*operands,show=True):
    node=obj('Requirement'+kind,key)
    for pos,link in enumerate(operands):
        val(node,'OperandArray',link,index=pos)
    if show:elem(obj('Requirement',key),'NodeArray',index='Show',Link=key)
    return key
# The legacy card has only one relic slot. When both relics are present,
# retain Blink there and expose Ice Stim through ULT1 even without an ultimate.
condition('Not','HTNoBlink','APRogueCountBlinkUnlocked',show=False)
condition('And','HTLegacyStim','HTKLegacyOff','APRogueRelicIceCount','HTNoBlink')
condition('And','HTLegacyBoth','HTKLegacyOff','APRogueRelicIceCount','APRogueCountBlinkUnlocked')
condition('Not','HTNotBoth','HTLegacyBoth',show=False)
condition('And','HTLegacyUlt','HTKLegacyOff','HTNotBoth')
button('HTAuto','自动施法','右键切换自动施法，左键手动释放。','btn-ability-kerrigan-abilityefficiency','C')
button('HTPassive','被动技能','查看当前生效的英雄专精和部队强化。','btn-ability-zerg-genemutation-carapace','V')
button('HTBack','返回','返回上一页。','btn-ability-zerg-burrow','Escape')
# History-dependent casts keep the native toggle with a scripted order.
check=obj('ValidatorUnitCompareBehaviorCount','HTScheduled')
elem(check,'WhichUnit',Value='Caster')
val(check,'Behavior','HTGate')
val(check,'Compare','GT')
val(check,'Value',0)
obj('BehaviorBuff','HTGate')
# Match the native sentry and queen: SC2 picks a target and checks the
# condition on the autocast path only. Manual orders keep their own rules.
def k_auto_data():
    enemy='Visible,Enemy;Self,Player,Ally,Neutral,Structure,Missile,Stasis,Dead,Hidden,Invulnerable'
    friendly='Visible;Self,Enemy,Neutral,Structure,Missile,Stasis,Dead,Hidden,Invulnerable'
    air='Air,'+enemy
    friends='Biological,'+friendly+',Heroic'
    def check(kind,name,who,**fields):
        rule=obj('ValidatorUnitCompare'+kind,'HTAuto'+name)
        elem(rule,'WhichUnit',Value=who)
        for k,v in fields.items():val(rule,k,v)
    def area(name,n,r,filters,validator='',at='CasterUnit'):
        rule=obj('ValidatorLocationEnumArea','HTAuto'+name)
        elem(rule,'WhichLocation',Value=at)
        val(rule,'Compare','GE')
        val(rule,'Count',n)
        val(rule,'SearchFilters',filters)
        elem(rule,'AreaArray',Compare='GE',Radius=r,**({'Validator':'HTAuto'+validator} if validator else {}))
    check('BehaviorCount','Recent','Target',Behavior='HTRecent',Compare='GT',Value=0)
    check('BehaviorCount','UnderFire','Caster',Behavior='HTRecent',Compare='GT',Value=0)
    check('BehaviorCount','Unmarked','Target',Behavior='HTMark',Compare='EQ',Value=0)
    check('Vital','Low','Caster',Vital='Life',Type='Fraction',Compare='LT',Value='0.45')
    check('Vital','Barrier','Caster',Vital='Life',Type='Fraction',Compare='LT',Value='0.55')
    check('Vital','Drain','Target',Vital='Energy',Compare='GE',Value=50)
    check('Field','Caster','Target',Field='EnergyMax',Compare='GT',Value=0)
    area('Hurt',3,6,friendly,'Recent')
    area('Pair',2,7,enemy)
    area('Crowd',3,7,enemy)
    area('Fight',1,9,enemy)
    area('Wave',4,9,enemy)
    area('Army',4,6,friends)
    area('Air',2,2.5,air,at='TargetUnitOrPoint')
    area('Mages',2,8,enemy,'Caster')
    heal=obj('ValidatorCombine','HTAutoMend')
    val(heal,'Type','Or')
    for key in ('Low','Hurt'):val(heal,'CombineArray','HTAuto'+key)
    val(obj('TargetSortVital','HTLifeFirst'),'Descending',1)
    return {
        7:(9,enemy,''), 8:(7,enemy,'Crowd'), 9:(1,'','Mend'),
        10:(6,friends,'Fight Army'), 11:(6,'Ground,'+enemy,'Pair'), 12:(1,'','Wave'),
        15:(7,enemy,'Pair'), 16:(8,'Armored,'+enemy,'Unmarked'), 17:(1,'','Barrier UnderFire'),
        18:(8,enemy+',Heroic','Drain'), 19:(9,air,'Air'), 20:(1,'','Hurt'),
        21:(8,enemy,'Caster Mages'),
    }
k_rules=k_auto_data()
def auto(ab,on,k_index):
    val(ab,'Flags',1,index='AutoCast')
    val(ab,'Flags',int(on),index='AutoCastOn')
    if k_index not in k_rules:
        # Stukov and the exact impact point of Kerrigan's aftershock use
        # battle history which is not a native target predicate.
        val(ab,'AutoCastValidatorArray','HTScheduled')
        return
    radius,filters,checks=k_rules[k_index]
    req='HTAutoLearned'+str(k_index)
    elem(obj('Requirement',req),'NodeArray',index='Use',Link=f'HTK{k_index}Ready')
    v=obj('ValidatorPlayerRequirement',req)
    elem(v,'WhichPlayer',Value='Caster')
    val(v,'Find',1)
    val(v,'Value',req)
    # The focused-attack fallback invokes the same validators by name.
    rule_id=f'HTKAutoCheck{k_index}'
    rule=obj('ValidatorCombine',rule_id)
    val(rule,'Type','And')
    val(rule,'CombineArray',req)
    for test in checks.split():val(rule,'CombineArray','HTAuto'+test)
    if filters:
        target=obj('ValidatorUnitFilters',rule_id+'Target')
        elem(target,'WhichUnit',Value='Target')
        val(target,'Filters',filters)
        val(rule,'CombineArray',rule_id+'Target')
    val(ab,'AutoCastValidatorArray',rule_id)
    val(ab,'AutoCastRange',radius)
    if filters:val(ab,'AutoCastFilters',filters)
    else:val(ab,'Flags',0,index='RequireTargetVision')
    if k_index in (7,16):
        val(elem(ab,'TargetSorts',RequestCount=1),'SortArray','HTLifeFirst')
def buff(key,secs,body=''):
    b=obj('BehaviorBuff','HT'+key)
    if secs:val(b,'Duration',secs)
    val(b,'InfoFlags',1,index='Hidden')
    b.extend(ET.fromstring('<x>'+body+'</x>'))
    return b
def mod(key,secs,body):
    buff(key,secs,'<Modification>'+body+'</Modification>')
for points in (12,32,55,65,75,30,60,43,88,101,4,2,1,3):
    e=obj('EffectDamage','HTHit'+str(points))
    val(e,'Amount',points)
    val(e,'Kind','Spell')
    
for key,t in [('Mark',6),('Recent',2),('Trace',1),('Field',10),('Child',0),('Tagged',5),('Pulse',1),('Coated',8)]:
    buff(key,t)
for key,secs,frac,types in [('Cover',1.25,.7,['Ranged']),('Reflect',3,.8,['Ranged']),('Pair',1.25,.88,['Splash'])]:
    body=''.join('<Kind index="'+k+'" value="'+str(int(k in types))+'"/>' for k in ('Spell','Melee','Ranged','Splash'))
    buff(key,secs,'<DamageResponse Location="Defender" Chance="1" ModifyFraction="'+str(frac)+'">'+body+'</DamageResponse>')
for key,t,hp in [('Barrier',5,100),('Rebirth',5,80)]:
    buff(key,t,f'<DamageResponse Location="Defender" Chance="1" ModifyFraction="0" ModifyLimit="{hp}"/>')
for key,t,body in [
 ('Crack',6,'<LifeArmorBonus value="-2"/>'),('CrackBoss',6,'<LifeArmorBonus value="-1"/>'),
 ('Slow',3,'<MoveSpeedMultiplier value="0.75"/>'),('Quarantine',3,'<MoveSpeedMultiplier value="0.55"/>'),
 ('Guard',1.25,'<MoveSpeedMultiplier value="1.15"/><LifeArmorBonus value="1"/>'),
 ('March',1.25,'<MoveSpeedMultiplier value="1.15"/>'),('Sprint',5,'<MoveSpeedMultiplier value="1.3"/>'),
 ('Rush',1.25,'<AttackSpeedMultiplier value="1.2"/>'),
 ('Air',5,'<AttackSpeedMultiplier value="0.7"/><StateFlags index="SuppressCloak" value="1"/>'),
 ('Mute',3,'<StateFlags index="Silence" value="1"/>'),
 ('Mend',4,'<VitalRegenArray index="Life" value="20"/>'),
 ('Detect',7,'<Detect value="5"/>')]:
    mod(key,t,body)
for key,life in [('Minion',12),('Troop',20),('Shell',6),('Radar',7)]:
    b=buff(key,life)
    if key in ('Minion','Troop'):
        m=elem(b,'Modification')
        for f in ['Summoned','SuppressFoodUsed']+(['SuppressArmySelect'] if key=='Troop' else []):
            val(m,'StateFlags',1,index=f)
    val(b,'ExpireEffect','TimedLifeFate')
buff('CreepLock',30)
buff('Focus',2)
buff('Decay',5.1,'<Period value="1"/><PeriodicEffect value="HTHit12"/>')
mod('Pounce',4,'<DamageDealtFraction index="Melee" value="0.6"/><DamageDealtFraction index="Ranged" value="0.6"/>')
for name,bhv,lifetime in [('HTSensor','HTDetect',7),('HTCreepSource','HTCreep',15)]:
    u=obj('Unit',name)
    for flag in ['Unselectable','Invulnerable','NoDraw','NoMinimap']:
        val(u,'FlagArray',1,index=flag)
    val(u,'LifeMax',1)
    val(u,'LifeStart',1)
    val(u,'Sight',5 if lifetime==7 else 0)
    elem(u,'BehaviorArray',Link=bhv)
    elem(u,'BehaviorArray',Link=name+'Fate')
    val(buff(name[2:]+'Fate',lifetime),'ExpireEffect','TimedLifeFate')
c=obj('BehaviorCreepSource','HTCreep')
for f in ['Start','Birth','Grown']:val(c,f,'Footprint4x4CreepSourceGrown')
u=obj('Unit','HTDecoy')
val(u,'LifeMax',100)
val(u,'LifeStart',100)
val(u,'Radius',.4)
val(u,'FlagArray',1,index='Uncommandable')
val(u,'PlaneArray',1,index='Ground')
actor=obj('ActorUnit','HTDecoy',parent='GenericUnitStandard',unitName='HTDecoy')
val(actor,'Model','Egg')
strings['Unit/Name/HTDecoy']='残蜕'
# The command emits a native point or unit effect. Galaxy handles the conditional result.
p=obj('EffectCreatePersistent','HTPoint')
elem(p,'WhichLocation',Value='TargetPoint')
val(p,'PeriodCount',1)
val(p,'PeriodDurations',.0625)
val(p,'PeriodicEffectArray','HTMarker')
obj('EffectSet','HTMarker')
for k,unit in [('HTUnit','TargetUnit'),('HTSelf','Caster')]:
    e=obj('EffectApplyBehavior',k)
    elem(e,'WhichUnit',Value=unit)
    val(e,'Behavior','HTTrace')
K=['','AP_PrimalSlash','AP_PsiStrikeWalk','AP_Apocalypse','AP_K5Leviathan','AP_K5DropPods',
   'AP_KerriganVoidCoopCrushingGripWave','AP_MindBolt','AP_PsionicLift','AP_PrimalHeal','AP_WildMutation','AP_SpawnBanelings','AP_KerriganVoidCoopEconDrop']
S=['','AP_SH_TacticalNydusDummy','SpireExperiment_SEViralAscension','AP_SH_MassInfestation',
   'SpireExperiment_SEEliteGuardPromotion','SpireExperiment_SECellularDuplication','SpireExperiment_SESpreadPlague',
   'AP_SH_DeployRevitalizer','SpireExperiment_SECorrosiveBlast','SpireExperiment_SESlowTakeover',
   'AP_SH_StukovInfestedTerrans','AP_SH_DynamicAssault','AP_SH_AcidWave']
sf=['','APRogueSHHeroTacticalNydusWorm','SpireExperiment_SEViralAscension','APRogueSHHeroMassInfestation',
    'SpireExperiment_SEEliteGuard','SpireExperiment_SECellularDuplication','SpireExperiment_SESpreadPlague',
    'APRogueSHHeroDeployRevitalizer','SpireExperiment_SEDevastatingShot','SpireExperiment_SESlowTakeover',
    'APRogueSHHeroStukovInfestedTerrans','APRogueSHHeroDynamicAssault','APRogueSHHeroAcidWave']
kf=K.copy()
kf[2]='AP_PsiStrike'
# Keep the same command slots during a morph without making an extra cast
# possible. The native burrow disabler already covers the other ten skills.
form_commands=('KtPower',K[6],K[12])
for link in ('AP_K5KerriganBurrowedDisabler','HTKMoving'):
    behavior=obj('BehaviorBuff',link)
    val(behavior,'InfoFlags',1,index='Hidden')
    mod=elem(behavior,'Modification')
    for cmd in (*form_commands, *(f'HTK{i}' for i in range(13,23))):
        val(mod,'AbilLinkDisableArray',cmd)
for h in ('K','S'):
    for i in (*range(1,13),*range(23,31)):
        gate(f'HT{h}{i}Ready')
    for i in range(31,40):gate(f'HT{h}Base{i}')
button('HTManualNext','更多主动技能','查看其他手动技能。','btn-ability-kerrigan-abilityefficiency','X')
button('HTAutoNext','更多自动技能','查看其他自动施法技能。','btn-ability-kerrigan-abilityefficiency','G')
button('HTBaseNext','更多被动','查看其余已生效的被动技能。','btn-ability-zerg-genemutation-carapace','G')
for name in ('HTAuto','HTPassive','HTBack','HTManualNext','HTAutoNext','HTBaseNext'):
    val(root.find(f"CButton[@id='{name}']"),'Hotkey','Button/Hotkey/'+name)
script=[]
for h,ab,faces,units in [
    ('K',K,kf,['AP_K5Kerrigan','AP_K5KerriganBurrowed','AP_K5KerriganPsiStrike']),
    ('S',S,sf,['AP_InfestedStukov'])]:
    isK=h=='K'
    rows=skills['kerrigan' if isK else 'stukov']
    first=7 if isK else 6
    radius=[3,0,0,0,0,0,2.5,0,2.5,2.5] if isK else [3,0,0,5,0,1.5,0,2.5,3,4]
    ranges=[9,0,7,8,0,8,9,0,8,8] if isK else [10,10,7,8,8,6,9,9,7,8]
    kinds='PIUUIUPIPP' if isK else 'PPUPUPUPPU'
    energies=[0,50,50,100,100,100,0,0,0,0,0,0,0] if isK else [0]*13
    energies[first:]=[50,50,30,50,50,0] if isK else [0,35,0,0,35,20,35]
    for i in range(first,13):
        instant=isK and i in (9,12)
        a=obj('AbilEffectInstant' if instant else 'AbilEffectTarget',ab[i])
        auto(a,isK or i not in (10,11),i if isK else None)
    for i,r in enumerate(rows,13):
        id='HT'+h+str(i)
        faces.append(id)
        button(id,r['name'],r['desc'],r['icon'])
        if i>22:continue
        ab.append(id)
        energies.append(r['energy'])
        kind=kinds[i-13]
        target=kind!='I'
        a=obj('AbilEffectTarget' if target else 'AbilEffectInstant',id)
        val(a,'Effect',{'I':'HTSelf','P':'HTPoint','U':'HTUnit'}[kind],index=0)
        if target:
            val(a,'Arc',360)
            val(a,'Range',ranges[i-13])
            obj('ActorRange',id+'Range',parent='RangeAbil',abil=id)
            if kind=='U':
                filters='Visible;Enemy,Neutral,Missile,Structure,Dead,Hidden,Invulnerable,Stasis' if not isK and i!=19 else 'Visible;Self,Player,Ally,Neutral,Missile,Structure,Dead,Hidden,Invulnerable,Stasis'
                val(a,'TargetFilters',filters)
            if id=='HTS14':
                quad=obj('ActorQuad',id+'Cursor',parent='ZergGuideVisualQuad',abil=id)
                val(quad,'Quad','-0.5,-0.5,0.5,0.5')
                val(quad,'Width',2)
                val(quad,'Height',8)
                elem(quad,'On',Terms='ActorCreation',Send='Create GuideRegionQuadPerpendicular')
            elif radius[i-13]:
                obj('ActorSplat',id+'Cursor',parent='ZergCursorSplat',abil=id)
                elem(obj('EffectEnumArea',id+'Area'),'AreaArray',Radius=radius[i-13])
                val(a,'CursorEffect',id+'Area',index=0)
        cost=elem(a,'Cost')
        val(cost,'Vital',r['energy'],index='Energy')
        elem(cost,'Cooldown',TimeUse=r['cooldown'],Link=id)
        elem(a,'CmdButtonArray',index='Execute',DefaultButtonFace=id,Requirements=gate(id+'Ready'))
        if i>=15:auto(a,True,i if isK else None)
    script.append('if (htHero == '+('1' if isK else '2')+') {')
    for i in range(1,23):
        script.append(f'    htCmd[{i}] = "{ab[i]}"; htCost[{i}] = {energies[i]};')
    script.append('}')
    passive=(['连锁反应','感染巢虫','英勇刚毅','技能专精','狂怒','狂放之力','狂放之速'] if isK else
        ['瘟疫催化','嫁接护甲','腺体病原体','再生光环','能量虹吸','志愿征召','愤怒菌毯','生物质回收','瓦斯效率'])
    desc=(['普攻弹射至附近敌人。','攻击感染敌人，阵亡时孵出巢虫。','强化凯瑞甘的生存能力。','降低技能消耗与冷却时间。','持续攻击提高攻击速度。','每级伤害和最大能量提高18%，复活时间增加基础值的30%。最多3级。','每级移速提高6%、攻速提高12%，复活时间增加基础值的30%。最多3级。'] if isK else
          ['传播瘟疫的冷却时间缩短5秒。','嫁接的陆战队员、攻城坦克和卡拉兽护甲提高1点。','击杀时强化友军，强化中的友军击杀时继续传播。','持续恢复附近友军生命。','能量不足时可用生命施法。','提高被感染的移民营上限，并降低人口消耗。','菌毯降低敌方移速与受治疗效果。','感染机械每30秒获得1点生物质。','提高被感染的SCV瓦斯采集量。'])
    for j,name in enumerate(passive):
        button('HT'+h+str(j+31),name,desc[j],rows[j+8]['icon'])
    manual=[1,2,13,14,*range(3,first)]
    automatic=[*range(first,13),*range(15,23)]
    for seq,keys in ((manual,'QWETZQWE' if isK else 'QWERZXD'),(automatic,'QWERTZXCVBDFQWE')):
        for j,i in enumerate(seq):
            key='HT'+h+'Face'+str(j)+'N'+str(i)
            b=obj('Button',key,parent=faces[i])
            ref=faces[i].replace('APRogueSHHero','AP_SH_')
            val(b,'HotkeyAlias',key)
            val(b,'Name','Button/Name/'+ref)
            val(b,'Tooltip','Button/Tooltip/'+ref)
            val(b,'Hotkey','Button/Hotkey/'+key)
            hot['Button/Hotkey/'+key]=keys[j]
    # Do not draw empty continuation tabs on early journeys.
    continuations={'HTAutoNext':automatic[12:], 'HTBaseNext':range(36,31+len(passive))}
    if isK:continuations['HTManualNext']=manual[5:]
    for face,ids in continuations.items():
        req=face+h
        any_known=obj('RequirementOr',req)
        for pos,i in enumerate(ids):
            val(any_known,'OperandArray',f'HT{h}{i}Ready' if i<31 else f'HT{h}Base{i}',index=pos)
        elem(obj('Requirement',req),'NodeArray',index='Show',Link=req)
    if isK:
        condition('Or','HTKAutoLearned',*(f'HTK{i}Ready' for i in automatic),'APRogueRelicIceCount',show=False)
        condition('Or','HTKPassiveLearned',*(f'HTK{i}Ready' for i in range(23,31)),
                  *(f'HTKBase{i}' for i in range(31,31+len(passive))),show=False)
        condition('And','HTKAutoOpen','HTKMode','HTKAutoLearned')
        condition('And','HTKPassOpen','HTKMode','HTKPassiveLearned')
        condition('And','HTKManualOpen','HTKMode','HTManualNextK')
    for unit in units:
        u=obj('Unit',unit)
        if isK:
            for cmd in (form_commands[:1] if unit==units[0] else form_commands):
                elem(u,'AbilArray',Link=cmd)
            if unit==units[2]:elem(u,'BehaviorArray',Link='HTKMoving')
        for pos,k in enumerate(ab[13:]):elem(u,'AbilArray',Link=k,**({} if isK else {'index':23+pos if pos<9 else 16}))
        u=obj('Unit',unit)
        main=elem(u,'CardLayouts',index=0)
        # Keep existing selectors in other campaigns. Native lab gates on Stukov's legacy-only buttons stay intact.
        if isK:
            offset=5 if unit==units[0] else 6
            buried=unit==units[1]
            indexes=list(range(offset,offset+7))+[13 if buried else (5 if unit==units[2] else 12)]
            # Keep the old Burrow button in its native corner. Only the training
            # card uses the vacated Mend cell. Index edits address the upstream
            # player card only, never later trigger-mod Blink / Stim overlays.
            elem(main,'LayoutButtons',index=14 if buried else 13,Requirements='HTLegacyUlt')
            elem(main,'LayoutButtons',Face='BurrowUp' if buried else 'BurrowDown',Type='AbilCmd',
                 AbilCmd='AP_K5KerriganUnburrow,Execute' if buried else 'AP_K5KerriganBurrow,Execute',
                 Row=2,Column=2,Requirements='HTKMode')
            elem(main,'LayoutButtons',Face='AP_KerriganUltimateAbilites',Type='Submenu',SubmenuCardId='ULT1',
                 Row=1,Column=4,Requirements='HTLegacyBoth')
            ult=elem(u,'CardLayouts',index=1)
            elem(ult,'LayoutButtons',Face='APRogueRelicIceStim',Type='AbilCmd',AbilCmd='APRogueRelicIceStim,Execute',
                 Row=1,Column=0,Requirements='HTLegacyBoth')
        else:indexes=[6,7,9,10,12,13,14,15]
        for idx in indexes:elem(main,'LayoutButtons',index=idx,Requirements='HT'+h+'Legacy')
        if not isK:
            for idx,req in [(16,'HTLegacyVirus'),(17,'HTLegacyPrimal')]:elem(main,'LayoutButtons',index=idx,Requirements=req)
        for k,face,col in [('HTAuto','HTAuto',2),('HTPass','HTPassive',1)]:
            gate_id=('HTKAutoOpen' if k=='HTAuto' else 'HTKPassOpen') if isK else 'HTSMode'
            elem(main,'LayoutButtons',Face=face,Type='Submenu',SubmenuCardId=k,Row=col,Column=4,Requirements=gate_id)
        autoPage=elem(u,'CardLayouts',index=2 if isK else 3,CardId='HTAuto')
        if isK:elem(autoPage,'LayoutButtons',Face='APRogueRelicIceStim',Type='AbilCmd',AbilCmd='APRogueRelicIceStim,Execute',Requirements='APRogueRelicIceRequirement',Row=2,Column=0)
        passPage=elem(u,'CardLayouts',index=3 if isK else 4,CardId='HTPass')
        def extra(pg,idx,face,col):
            page=elem(u,'CardLayouts',index=4+idx,CardId=face)
            elem(pg,'LayoutButtons',Face=face,Type='Submenu',SubmenuCardId=face,Row=2,Column=col,
                 Requirements='HTKManualOpen' if face=='HTManualNext' else face+h)
            return page
        more=extra(main,0,'HTManualNext',1) if isK else None
        other=extra(autoPage,1,'HTAutoNext',3)
        base=extra(passPage,2,'HTBaseNext',3)
        for pg in (autoPage,passPage,more,other,base):
            if pg is None:continue
            elem(pg,'LayoutButtons',Face='HTBack',Type='CancelSubmenu',Row=2,Column=4)
        for seq,pg,overflow,count in [(manual,main,more,5 if isK else 7),(automatic,autoPage,other,12)]:
            for j,i in enumerate(seq):
                row,col=divmod(j-count,5) if j>=count else (divmod(j+4,4) if pg is main else divmod(j+int(j>=10),5))
                layout=elem(pg if j<count else overflow,'LayoutButtons',Row=row,Column=col,
                     Face='HT'+h+'Face'+str(j)+'N'+str(i),Type='AbilCmd',
                     AbilCmd=ab[i]+(',Build1' if not isK and i==3 else ',Execute'),Requirements=f'HT{h}{i}Ready')
                if not isK and i==2:
                    key=f'HTSPrimal{j}'
                    face=obj('Button',key,parent='SpireExperiment_PrimalViralAscension')
                    for prop in ('Name','Tooltip'):val(face,prop,'Button/'+prop+'/SpireExperiment_PrimalViralAscension')
                    val(face,'HotkeyAlias',key)
                    val(face,'Hotkey','Button/Hotkey/'+key)
                    hot['Button/Hotkey/'+key]='QWERZX'[j]
                    for suffix,node in [('Regular','SpireExperiment_BeforePrimal'),('Final','SpireExperiment_PrimalCount')]:
                        req=key+suffix
                        both=obj('RequirementAnd',req)
                        val(both,'OperandArray','HTS2Ready',index=0)
                        val(both,'OperandArray',node,index=1)
                        elem(obj('Requirement',req),'NodeArray',index='Show',Link=req)
                    layout.set('Requirements',key+'Regular')
                    elem(main,'LayoutButtons',**dict(layout.attrib,Requirements=key+'Final',Face=key))
        if isK:
            for number in range(1,5):
                link=f'KtForm{number}'
                elem(more,'LayoutButtons',Row=1,Column=0,Type='AbilCmd',Face=link,AbilCmd='KtPower,Execute',Requirements=link)
        for pg,ids in [(passPage,range(23,36)),(base,range(36,31+len(passive)))]:
            for j,i in enumerate(ids):
                elem(pg,'LayoutButtons',Row=j//5,Column=j%5,Type='Passive',Face=f'HT{h}{i}',
                     Requirements=f'HT{h}{i}Ready' if i<31 else f'HT{h}Base{i}')
old('HTLegacyVirus','SpireExperiment_BeforePrimal')
old('HTLegacyPrimal','SpireExperiment_PrimalCount')
cards=ET.Element('Catalog')
for e in list(root.findall('CUnit')):
    if e.get('id').startswith('HT'):continue
    root.remove(e)
    cards.append(e)
ET.indent(cards)
ET.ElementTree(cards).write(exp/'Base.SC2Data/Scripts/HeroTrainingCards.xml',encoding='utf-8',xml_declaration=True)
ET.indent(root)
ET.ElementTree(root).write(data/'ZZZHeroTraining.xml',encoding='utf-8',xml_declaration=True)
for loc in ('zhCN','enUS'):
    for name,values in [('GameStrings',strings),('GameHotkeys',hot)]:
        p=exp/(loc+'.SC2Data')/'LocalizedData'/(name+'.txt')
        before=p.read_bytes()
        nl=b'\r\n' if b'\r\n' in before else b'\n'
        retain=[l for l in before.splitlines() if not l.startswith((b'Button/Name/HT',b'Button/Tooltip/HT',b'Button/Hotkey/HT',b'Unit/Name/HTDecoy='))]
        p.write_bytes(nl.join(retain+[f'{key}={v}'.encode() for key,v in values.items()])+nl)
(exp/'Base.SC2Data/Scripts/HeroTrainingIds.galaxy').write_text('void HTConfigure() {\n'+'\n'.join(script)+'\n}\n','utf8')
