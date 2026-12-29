"""Native ability, behaviour and presentation catalog for the Leviathan army."""
from xml.etree import ElementTree as ET
from pathlib import Path
import slay_kerrigan_feedback as feedback

# Unit, cell, cooldown, distance, cast target, art, English description.
SKILLS = {
 1:('Hydralisk',13,10,6,'enemy',0,'Split needles deal 45 damage to two targets, or 75 against bitten targets.'),
 2:('Baneling',14,10,5,'ground',1,'Spit acid for 45 damage and create an acid pool without detonating.'),
 3:('Hydralisk',14,12,6,'enemy',2,'Pierce the target for 65 damage and up to four other targets for 35 each.'),
 4:('ImpalerBurrowed',13,14,9,'ground',2,'Pin an armored enemy with a heavy spike for 240 damage.'),
 5:('LurkerBurrowed',13,16,8,'point',3,'Raise a line of spines for 6 seconds.'),
 6:('GuardianSCBW',21,18,9,'ground',1,'Shell a position for 160 damage and leave acid for 5 seconds.'),
 7:('DevourerSCBW',21,16,7,'air',3,'Suppress energy for 1.5 seconds on ordinary aircraft and deal 110 area damage.'),
 8:('BroodLord',13,18,10,'ground',4,'Bombard an area and release 4 broodlings for 12 seconds.'),
 9:('Mutalisk',24,10,4,'enemy',0,'Strike up to 4 enemies and heal for 45 life.'),
 10:('Viper',12,14,7,'energy',3,'Drain up to 70 energy, deal 80 damage and suppress energy on ordinary targets for 1.5 seconds.'),
 11:('Overseer',11,12,7,'enemy',2,'Coordinate an aerial volley against marked prey.'),
 12:('Ultralisk',12,24,4,'ally',5,'Guard nearby allies for 8 seconds and absorb 45% of weapon damage.'),
 13:('Pygalisk',12,12,6,'ground',2,'Intercept a ground attacker and deal 110 damage.'),
 14:('NydusWorm',22,16,3,'ground',4,'Erupt around the exit for 125 ground damage.'),
 15:('@APRogueQuakeBeastBurrowed',14,16,7,'point',4,'Redirect the next 3 aftershocks.'),
 16:('Queen',12,22,7,'heal',5,'Create a healing zone for 8 seconds.'),
 17:('SwarmHostBurrowed',14,22,8,'enemy',4,'Hatch up to 4 Locusts with 50-point barriers for 12 seconds, up to 16 live Locusts. Does not reset regular incubation.'),
 18:('MercZergling',13,24,6,'ground',2,'Up to 4 Devouring Ones pounce for 85 damage each.'),
 19:('HunterKiller',23,20,6,'enemy',0,'Coordinate a focused volley from two Hunter Killers and up to 6 Hydralisks.'),
 20:('MercUltralisk',12,32,7,'point',4,'Charge through enemies for 180 damage and deal 160 damage on arrival.'),
 21:('Yggdrasil',20,36,8,'point',5,'Spread a cloud that heals allies and damages enemies for 10 seconds.'),
}
NAMES=['Split Needles','Acid Spit','Heartseeker','Siege Spike','Briar Wall','Siege Bile','Skylock','Brood Bomb','Returning Glaive','Siphon','Intercept Volley','Carapace Wall','Intercept','Eruption','Epicenter','Healing Nest','Forced Hatch','Pack Hunt','Killing Volley','Royal Stampede','Flying Hive']
ART=['btn-ability-kerrigan-kineticblast','btn-ability-zerg-debilitatingbile','btn-ability-kerrigan-leapingstrike','btn-ability-kerrigan-apocalypse','btn-ability-kerrigan-wildmutation','btn-ability-zerg-transfusion-color']
# Separate the ability card art from the shared cast/impact presentation.
CAST_ICONS = {
    1: 'btn-upgrade-zerg-groovedspines',
    2: 'btn-ability-zerg-debilitatingbile',
    3: 'btn-ability-zerg-dehaka-impaler-tenderize',
    4: 'btn-upgrade-zerg-hotsgroovedspines',
    5: 'btn-upgrade-kerrigan-seismicspines',
    6: 'btn-ability-zerg-dehaka-guardian-explosivespores',
    7: 'btn-ability-zerg-dehaka-attackair',
    8: 'btn-ability-kerrigan-broodlingnest',
    9: 'btn-upgrade-zerg-explosiveglaive',
    10: 'btn-ability-zerg-consume',
    11: 'btn-unit-zerg-overseer',
    12: 'btn-ability-zerg-carapace',
    13: 'btn-upgrade-zerg-burrowcharge',
    14: 'btn-ability-zerg-deeptunnel',
    15: 'btn-ability-kerrigan-apocalypse',
    16: 'btn-ability-zerg-transfusion-color',
    17: 'btn-ability-zerg-dehaka-creeperhost-spawncreepers',
    18: 'btn-ability-zerg-cliffjump-zergling',
    19: 'btn-upgrade-zerg-missileattacks-level1',
    20: 'btn-upgrade-zerg-cleave',
    21: 'btn-ability-zerg-darkswarm',
}
PASSIVES={'Baneling':(15,'AP_BanelingBurrowMove','AP_HasBanelingBurrowedMovement',14, 'AP_CentrifugalHooksUpgrade','AP_HaveCentrificalHooks'),
 'SwarmHostBurrowed':(9,'AP_EnduringLocusts','AP_HaveLocustLifetimeIncrease',13,'AP_SwarmHostGenerateCreep','AP_HotSHaveSwarmHostSplitB')}
def strings(locale):
    from slay_kerrigan_army import SPECIALTIES, COMPANIES
    zh=locale=='zhCN'
    out={}
    skills=[(x[4],x[5]) for x in SPECIALTIES if len(x)==10]+[x['tech'][8] for x in COMPANIES]
    for i,((title,_),en,skill) in enumerate(zip(skills,NAMES,SKILLS.values()),1):
        text=skill[-1]
        out['Button/Name/KaCast'+str(i)]=title if zh else en
        cd=skill[2]
        mode='手动施放' if skill[4]=='point' else '可自动施放'
        if i>=18:mode+='，全队共享冷却'
        en_mode='Manual' if skill[4]=='point' else 'Autocast'
        if i>=18:en_mode+=', shared squad cooldown'
        out['Button/Tooltip/KaCast'+str(i)]=(TOOLS[i-1]+f'<n/><n/><c val="FFD888">{mode}，冷却 {cd} 秒。</c>') if zh else text+f'<n/><n/><c val="FFD888">{en_mode}, cooldown {cd}s.</c>'
    out['Button/Name/KaPass']='被动进化' if zh else 'Passive evolutions'
    out['Button/Tooltip/KaPass']='查看该单位的被动进化。' if zh else 'View this unit’s passive evolutions.'
    for n,h,w,ar in [(1,10,8,0),(2,15,12,0),(3,20,16,1)]:
        out[f'Behavior/Name/KaArmy{n}']='虫群议会' if zh else 'Swarm Council'
        out[f'Behavior/Tooltip/KaArmy{n}']=(f'生命提高{h}%，武器伤害提高{w}%'+(f'，护甲提高{ar}。' if ar else '。')) if zh else (f'Life +{h}%, weapon damage +{w}%'+(f', armor +{ar}.' if ar else '.'))
    out.update(feedback.behavior_strings(zh))
    out.update(feedback.button_strings(zh))
    return out
TOOLS=['双针各造成45点伤害，带咬痕时提高至75点。','喷吐强酸造成45点伤害并留下酸池，保留自身。','穿透主目标造成65点伤害，并对沿途至多四个敌人各造成35点伤害。','向重甲目标发射重刺造成240点伤害。','制造持续6秒的棘墙。','炮击目标造成160点伤害，留下持续5秒的酸雾。','使普通敌机受到1.5秒能量压制，并造成110点范围伤害。','轰击目标并投放4只持续12秒的巢虫。','飞刃攻击至多4个目标并恢复45点生命。','抽取至多70点能量并造成80点伤害，普通目标受到1.5秒能量压制。','命令空军集火猎标目标。','展开甲墙8秒，为友军分担45%的武器伤害。','拦截地面敌人并造成110点伤害。','喷发造成125点地面范围伤害。','将接下来3次余震转移到选定区域。','生成持续8秒的治疗区。','额外孵化至多4只带50点屏障的蝗虫，存活12秒。场上达到16只时停止补充，不重置常规孵化。','至多4只噬兽各扑击一次，造成85点伤害。','调动两只屠猎者和至多6只刺蛇发起齐射。','冲锋造成180点伤害，终点额外造成160点伤害。','孢子云治疗友军并伤害敌人，持续10秒。']

def catalog():
    rows=[]
    add=rows.append
    add(feedback.catalog())
    for actor in ET.parse(Path(__file__).with_name("SpireKerriganZones.xml")).getroot():
        add(ET.tostring(actor,encoding="unicode"))
    def buff(k,hp=0,atk=0,armor=0,energy=0,duration=0,mod='',body='',extra='',stack=1):
        key='Ka'+str(k)
        flags='<InfoFlags index="Hidden" value="1"/>'
        if str(k) in feedback.PROC:
            icon=feedback.texture(feedback.PROC[str(k)][0])
            flags=f'<Name value="Behavior/Name/{key}"/><Tooltip value="Behavior/Tooltip/{key}"/><InfoIcon value="{icon}"/><Alignment value="{"Negative" if k in feedback.NEGATIVE else "Positive"}"/>'
        if key.startswith('KaArmy'):
            flags=fr'<Name value="Behavior/Name/{key}"/><Tooltip value="Behavior/Tooltip/{key}"/><InfoIcon value="Assets\Textures\SpireCards\{ART[4]}.dds"/>'
        if duration:flags+=f'<Duration value="{duration}"/>'
        if armor:mod+=f' LifeArmorBonus="{armor}"'
        for vital,value in [('Life',hp),('Energy',energy)]:
            if value:body+=f'<VitalMaxArray index="{vital}" value="{value}"/>'
        if atk:body+=''.join(f'<DamageDealtUnscaled index="{n}" value="{atk}"/>' for n in ('Melee','Ranged'))
        add(f'<CBehaviorBuff id="{key}"><MaxStackCount value="{stack}"/><MaxStackCountPerCaster value="{stack}"/>{flags}<Modification {mod}>{body}</Modification>{extra}</CBehaviorBuff>')
    for n,h,w,ar in [(1,.1,.08,0),(2,.15,.12,0),(3,.2,.16,1)]:
        buff('Army'+str(n),armor=ar,body=f'<VitalMaxFractionArray index="Life" value="{h}"/>'+''.join(f'<DamageDealtFraction index="{x}" value="{w}"/>' for x in ('Melee','Ranged')))
    # KaS1–27 use talent order. Niadra’s Overseer (KaEye) is separate.
    # Flat life, weapon damage, armor, energy.
    stats=[
        (10,1),(10,1),(32,0,1),(13,10),
        (16,2),(45,7),(40,0,1),
        (60,7),(65,0,2),(80,7),
        (26,3),(30,0,0,75),(40,),
        (145,0,2),(55,0,2),(0,0,1),
        (165,),(200,0,2),(70,0,1),(),
        (50,0,0,50),(40,),(40,),
        (55,),(),(45,),(0,1),
    ]
    for i,stat in enumerate(stats,1):buff('S'+str(i),*stat)
    buff('Eye',26,mod='SightBonus="2"')
    buff('Detect',mod='Detect="6"',body='<StateFlags index="Detector" value="1"/>')
    buff('Observer',mod='Detect="13"',body='<StateFlags index="Detector" value="1"/>')
    buff('M1',65,5,1)
    buff('M2',80,8,1)
    buff('M3',450,20,3,body='<VitalRegenArray index="Life" value="10"/>',extra='<DamageResponse Location="Defender" Chance="1" ModifyAmount="-7" ClampMinimum="1"/>')
    buff('M4',300,0,2)
    buff('Rescue',extra='<DamageResponse Chance="1" Location="Defender" ModifyFraction="0" Fatal="1" Handled="KaSave" ModifyMinimumDamage="0"/>')
    add('<CEffectApplyBehavior id="KaSave"><Unit Value="Source"/><Behavior value="KaFatal"/></CEffectApplyBehavior>')
    buff('Fatal',duration=0.1)
    for key in ['Eligible','Ready','Used','Hatch','New','Fire','Tracking','Buried','Temporary','Scar','Locust','Creep','Staying','Point','Anchor','Source','CanSave','Return','Walking','Captive']:
        buff(key)
    for n in range(1,22):buff('Open'+str(n))
    # SC2 clamps UnitBehaviorSetDurationRemaining to the catalog duration.
    # KaTime sets the actual duration on application. These are upper bounds.
    for n in range(1,67):buff('Wait'+str(n),duration=45)
    for n in range(1,18):buff('Count'+str(n),stack=250)
    for n in range(1,17):buff('Mark'+str(n),duration=7)
    buff('RelayCount',stack=2,duration=6)
    buff('BroodKills',stack=2)
    buff('BroodHits',stack=4,duration=1)
    for n in feedback.SHIELDS:
        tag='KaShield'+str(n)
        add(f'<CEffectRemoveBehavior id="{tag}Break"><WhichUnit Value="Source"/><BehaviorLink value="{tag}"/><Count value="1"/></CEffectRemoveBehavior>')
        buff('Shield'+str(n),duration=10,extra=f'<DamageResponse Chance="1" Location="Defender" ModifyFraction="0" ModifyLimit="{n}" ModifyMinimumDamage="1" Exhausted="{tag}Break"/>')
        add(f'<CActorModel id="{tag}FX" parent="ModelAddition"><Model value="AP_Nova_Blink_Shield"/><On Terms="Behavior.{tag}.On" Send="Create"/><On Terms="Behavior.{tag}.Off" Send="Destroy"/><On Terms="UnitDeath" Send="Destroy"/><HostSiteOps Ops="SOpAttachCenter"/></CActorModel>')
    for n in [20,25,35]:
        buff('Haste'+str(n),duration=6,mod=f'AdditiveAttackSpeedFactor="{n/100}"')
        buff('Slow'+str(n),duration=4,mod=f'AttackSpeedMultiplier="{1-n/100}"')
        buff('Guard'+str(n),duration=8,extra=f'<DamageResponse Chance="1" Location="Defender" ModifyFraction="{1-n/100}"/>')
    for name,ar in [('Crack',-2),('Aura',2)]:buff(name,armor=ar,duration=6)
    buff('Mute',duration=3,body='<StateFlags index="SuppressEnergy" value="1"/>')
    buff('Disarm',duration=2,body='<StateFlags index="SuppressAttack" value="1"/>')
    buff('Root',duration=2,mod='MoveSpeedMultiplier="0"')
    buff('Stun',duration=1,body='<StateFlags index="Stun" value="1"/>')
    buff('Acid',duration=3,mod='MoveSpeedMultiplier="0.75"')
    buff('Weaken',duration=5,body=''.join(f'<DamageDealtFraction index="{n}" value="-0.25"/>' for n in ('Melee','Ranged')))
    buff('Silk',duration=3,body='<StateFlags index="Stun" value="1"/><StateFlags index="Invulnerable" value="1"/>')
    buff('Reveal',duration=6,body='<StateFlags index="SuppressCloak" value="1"/>')
    buff('Wall',duration=8)
    buff('Charge',duration=3,mod='MoveSpeedMultiplier="2"')
    buff('Regen',duration=5,body='<VitalRegenArray index="Life" value="20"/>')
    buff('Scent',duration=3,mod='AdditiveAttackSpeedFactor="0.2"',body='<VitalRegenArray index="Life" value="5"/>')
    buff('Duty',duration=0.0625)
    buff('Born',duration=14,extra='<ExpireEffect value="TimedLifeFate"/>')
    buff('Belt',duration=6)
    buff('Spines',atk=3)
    buff('Air',mod='SightBonus="2"')
    buff('Stim',duration=8,mod='AdditiveAttackSpeedFactor="0.35"')
    for flag,model in [('Silk','Egg'),('Wall','AP_K5KerriganFuryBuff'),('Stim','AP_K5KerriganFuryBuff')]:
        add(f'<CActorModel id="Ka{flag}FX" parent="ModelAddition"><Model value="{model}"/><On Terms="Behavior.Ka{flag}.On" Send="Create"/><On Terms="Behavior.Ka{flag}.Off" Send="Destroy"/><On Terms="UnitDeath" Send="Destroy"/><HostSiteOps Ops="SOpAttachOrigin"/></CActorModel>')
    add('<CEffectApplyBehavior id="KaTouch"><Behavior value="KaDuty"/></CEffectApplyBehavior>')
    add(fr'<CButton id="KaPass"><Hotkey value="Button/Hotkey/KaPass"/><Name value="Button/Name/KaPass"/><Tooltip value="Button/Tooltip/KaPass"/><Icon value="Assets\Textures\SpireCards\btn-building-zerg-evolutionchamber.dds"/></CButton>')
    for limit in (150,180,250):
        add(f'<CValidatorUnitCompareVital id="KaHp{limit}"><Compare value="GT"/><Vital value="Life"/><Value value="{limit}"/></CValidatorUnitCompareVital>')
    for limit in (70,75):
        add(f'<CValidatorUnitCompareVital id="KaWounded{limit}"><Compare value="LT"/><Type value="Fraction"/><Vital value="Life"/><Value value="{limit/100}"/></CValidatorUnitCompareVital>')
    for key,limit,layer in [('Ground',3,',Ground'),('Pack',2,''),('Air',2,',Air')]:
        add(f'<CValidatorLocationEnumArea id="KaCrowd{key}"><WhichLocation Value="TargetUnitOrPoint"/><AreaArray Compare="GE" Radius="3"/><Compare value="GE"/><Count value="{limit}"/><SearchFilters value="Visible,Enemy{layer};Dead,Hidden,Invulnerable,Missile" /></CValidatorLocationEnumArea>')
    for name,first,second in [('Pierce','KaHp250','KaCrowdGround'),('Bile','KaHp180','KaCrowdGround'),('Bite','KaHp150','KaCrowdPack'),('Cloud','KaHp150','KaCrowdAir')]:
        add(f'<CValidatorCombine id="KaAim{name}"><Type value="Or"/><CombineArray value="{first}"/><CombineArray value="{second}"/></CValidatorCombine>')
    aims={1:'KaAimBite',2:'KaAimBile',3:'KaAimPierce',4:'KaHp180',6:'KaAimBile',7:'KaAimCloud',9:'KaCrowdPack',12:'KaWounded70',14:'KaAimBile',16:'KaWounded75',18:'KaAimBite',19:'KaAimBite'}
    animations={}
    for i,(link,cell,cd,r,kind,art,desc) in SKILLS.items():
        ability='KaCast'+str(i)
        add(f'<CRequirementCountBehavior id="{ability}Count"><Count Link="KaOpen{i}" State="CompleteOnlyAtUnit"/></CRequirementCountBehavior><CRequirement id="{ability}"><NodeArray index="Show" Link="{ability}Count"/><NodeArray index="Use" Link="{ability}Count"/></CRequirement>')
        add(fr'<CButton id="{ability}"><Hotkey value="Button/Hotkey/{ability}"/><Name value="Button/Name/{ability}"/><Tooltip value="Button/Tooltip/{ability}"/><Icon value="Assets\Textures\SpireCards\{CAST_ICONS[i]}.dds"/></CButton>')
        filt=('-;Enemy,Neutral,Self,Structure' if kind in ('ally','heal') else ('CanHaveEnergy,HasEnergy' if kind=='energy' else '-')+';Player,Self,Ally,Neutral')+',Dead,Hidden,Missile,Invulnerable,Stasis'
        if kind=='air':filt+=',Ground'
        if kind=='ground':filt+=',Air'
        if kind=='heal':filt=filt.replace('-;','Biological;')
        if i==4:filt=filt.replace('-;','Armored;')
        opt=''
        if kind!='point':
            auto=filt.replace('-;', 'Visible,Enemy;').replace('Armored;', 'Visible,Enemy,Armored;').replace('CanHaveEnergy,HasEnergy;', 'Visible,Enemy,CanHaveEnergy,HasEnergy;')
            if kind in ('ally','heal'):
                auto=filt.replace('-;', 'Player;').replace('Biological;', 'Player,Biological;')
            opt=f'<TargetFilters value="{filt}"/><Flags index="AutoCast" value="1"/><Flags index="AutoCastOn" value="1"/><AutoCastRange value="{r}"/><AutoCastFilters value="{auto}"/>'
        if i in aims:
            opt+=f'<AutoCastValidatorArray index="0" value="{aims[i]}"/>'
        if i in (1,3,4,5,6,7,8,9,10,12,13,16,18,19,20):
            actor='AP_'+link.removesuffix('Burrowed')
            anim='Spell' if i in (10,16) else 'Attack'
            animations.setdefault(actor,[]).append(f'<On Terms="Abil.{ability}.SourceCastStart" Send="AnimPlay KaVolley {anim}"/>')
        loc='HTPoint' if kind=='point' else 'KaTouch'
        owner=' Location="Player"' if i>=18 else ''
        add(f'<CAbilEffectTarget id="{ability}"><Effect index="0" value="{loc}"/><Range value="{r}"/><Arc value="360"/><Flags index="RequireTargetVision" value="1"/>{opt}<Cost><Cooldown Link="{ability}" TimeUse="{cd}"{owner}/></Cost><CmdButtonArray index="Execute" DefaultButtonFace="{ability}"/></CAbilEffectTarget>')
    for actor,events in animations.items():
        add(f'<CActorUnit id="{actor}">'+''.join(events)+'</CActorUnit>')
    return '\n'.join(rows)


def command_cards():
    """Merged last, after mission and campaign command card substitutions."""
    rows=[]
    add=rows.append
    nodes={
        'AP_HasBanelingBurrowedMovement':'BanelingBurrowMoveCompleteOnlyTechTreeCheat',
        'AP_HaveCentrificalHooks':'CentrificalHooksCompleteOnlyTechTreeCheat',
        'AP_HaveLocustLifetimeIncrease':'LocustLifetimeIncreaseCompleteOnly',
        'AP_HotSHaveSwarmHostSplitB':'HotSHaveSwarmHostSplitBCompleteOnly',
    }
    for i,(link,cell,*_) in SKILLS.items():
        ability='KaCast'+str(i)
        if link in PASSIVES:
            a,face,req,b,other,req2=PASSIVES[link]
            add(f'<CRequirementNot id="{ability}Off"><OperandArray index="0" value="KaCouncilCount"/></CRequirementNot>')
            for r in (req,req2):
                add(f'<CRequirementAnd id="Ka{r}"><OperandArray index="0" value="{ability}Off"/><OperandArray index="1" value="AP_CountUpgrade{nodes[r]}"/></CRequirementAnd><CRequirement id="Ka{r}"><NodeArray index="Show" Link="Ka{r}"/></CRequirement>')
        for subtype in ([link,'SwarmHostRooted'] if i==17 else [link]):
            unit=subtype[1:] if subtype.startswith('@') else 'AP_'+subtype
            add(f'<CUnit id="{unit}"><CardLayouts index="0"><LayoutButtons Face="{ability}" Type="AbilCmd" AbilCmd="{ability},Execute" Requirements="{ability}" Row="{cell//10}" Column="{cell%10}"/>')
            if link in PASSIVES:
                _,face,req,_,other,req2=PASSIVES[link]
                col=13 if i==2 else 23
                add(f'<LayoutButtons index="{a}" Face="{face}" Type="Passive" Requirements="Ka{req}" Row="{cell//10}" Column="{cell%10}"/><LayoutButtons index="{b}" Face="{other}" Type="Passive" Requirements="Ka{req2}" Row="{col//10}" Column="{col%10}"/>')
                add(f'<LayoutButtons Face="KaPass" Type="Submenu" SubmenuCardId="KaPs" Row="{col//10}" Column="{col%10}" Requirements="{ability}"/></CardLayouts><CardLayouts index="1" CardId="KaPs"><LayoutButtons Face="{face}" Type="Passive" Requirements="{req}" Row="0" Column="0"/><LayoutButtons Face="{other}" Type="Passive" Requirements="{req2}" Row="0" Column="1"/><LayoutButtons Face="Cancel" Type="CancelSubmenu" Row="2" Column="4"/>')
            add('</CardLayouts></CUnit>')
    tree=ET.fromstring('<Catalog>'+''.join(rows)+'</Catalog>')
    # SC2 accepts only one modification of a given unit per source document.
    seen={}
    for entry in tree.findall('CUnit'):
        k=entry.get('id')
        if k in seen:
            seen[k].find('CardLayouts').extend(entry.find('CardLayouts'))
            tree.remove(entry)
        else:
            seen[k]=entry
    return feedback.extend_cards(tree)

def hotkeys():
    return {'Button/Hotkey/KaPass':'Ctrl+Y', **{
        f'Button/Hotkey/KaCast{i}':('Ctrl+I' if i==3 else 'Ctrl+U') for i in SKILLS
    }}
