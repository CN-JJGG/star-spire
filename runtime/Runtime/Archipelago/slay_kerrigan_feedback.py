"""Player-facing feedback for the council. Keep scheduler flags and cooldowns hidden."""
from xml.etree import ElementTree as ET

# Icon keys are relative to the existing packed SpireCards catalog.
ARMOR='ability-zerg-armoraura'
ACID='ability-zerg-acidspores'
FURY='ability-kerrigan-fury'
SPORE='ability-zerg-swarmseeds-color'
CARAPACE='ability-zerg-carapace'
SPINE='upgrade-zerg-groovedspines'
HEAL='ability-zerg-transfusion-color'
WILD='ability-kerrigan-wildmutation'
BILE='ability-zerg-debilitatingbile'
CREEP='ability-kerrigan-malignantcreep'
EYE='unit-zerg-overseer'
WING='unit-zerg-mutalisk'
CLAW='ability-zerg-cliffjump-zergling'
LEAP='ability-kerrigan-leapingstrike'
LARVA='unit-zerg-larva'

def texture(key):
    return 'Assets\\Textures\\SpireCards\\btn-'+key+'.dds'

# Duration is set on the actual behavior by KaTime. The same effect can be
# granted for different durations, so don't print a second, fixed countdown.
PROC={
 'Crack':(ACID,'群体围猎','生命护甲降低2点。','Pack Hunt','Life armor reduced by 2.'),
 'Aura':(ARMOR,'伴生甲片','生命护甲提高2点。','Symbiotic Plating','Gain 2 life armor.'),
 'Mute':('ability-zerg-consume','封空毒云','能量受到压制。','Skylock','Energy suppressed.'),
 'Disarm':('ability-zerg-blindingcloud','缴械','暂时无法进行普通攻击。','Disarmed','Cannot attack.'),
 'Root':('ability-zerg-burrow','棘刺缠绕','无法移动。','Entangled','Unable to move.'),
 'Stun':('ability-kerrigan-kineticblast','震晕','无法移动、攻击或施法。','Stunned','Cannot move, attack or cast.'),
 'Acid':(BILE,'毒刺带','移动速度降低25%。','Toxic Spines','Move speed reduced by 25%.'),
 'Weaken':('ability-zerg-corruption-color','腐蚀','近战与远程武器伤害降低25%。','Corrosion','Melee and ranged weapon damage reduced by 25%.'),
 'Silk':('ability-kerrigan-revive','应急蜕皮','正在蜕皮，暂时无敌且无法行动。','Emergency Molt','Invulnerable and unable to act while molting.'),
 'Reveal':(EYE,'猎物显影','暂时无法隐形。','Revealed','Cannot cloak.'),
 'Wall':(CARAPACE,'活体甲墙','为6格内的友方常规部队分担45%的武器伤害。','Living Wall','Absorb 45% of weapon damage for regular allies within 6.'),
 'Charge':(LEAP,'冲锋','移动速度翻倍。','Charge','Double movement speed.'),
 'Regen':(HEAL,'快速再生','每秒恢复20点生命。','Rapid Regeneration','Restore 20 life per second.'),
 'Scent':('ability-zerg-dehaka-consume','嗅血','攻速提高20%，每秒恢复5点生命。','Blood Scent','Gain 20% attack speed and regenerate 5 life per second.'),
 'Belt':(SPINE,'登陆甲膜','接下来3次攻击各附加30点伤害。','Landing Spines','Your next 3 attacks deal 30 bonus damage each.'),
 'Spines':(SPINE,'寄生蝗群','普攻伤害提高3点。','Parasitic Swarm','Gain 3 weapon damage.'),
 'Stim':(FURY,'战斗狂热','攻击速度提高35%。','Frenzy','Gain 35% attack speed.'),
 'Mark1':(CLAW,'咬痕','被跳虫咬伤，追猎针和裂解双针造成额外伤害。','Bite Mark','Takes additional damage from hunting needles and Split Needles.'),
 'Mark4':('ability-zerg-causticspray','破城酸液','常规部队的主武器每次命中附加4点伤害，最多8次。','Siege Acid','Regular troops deal 4 bonus damage on up to 8 primary weapon hits.'),
 'Mark5':(WILD,'掠空追击','下次普攻额外造成20%伤害。','Aerial Pursuit','Next attack deals 20% extra damage.'),
 'Mark6':(CREEP,'潜行伏击','接下来3次普攻伤害提高18%。','Ambush','Your next 3 attacks deal 18% more damage.'),
 'Mark8':(CLAW,'蜂拥撕裂','死亡时为突袭甲壳已冷却的参与跳虫提供 15 点屏障，持续 4 秒，冷却 30 秒。','Swarm Rend','On death, triggers Raider Carapace for participants if ready (15 points for 4 seconds, 30-second cooldown).'),
 'Mark9':(EYE,'脆弱节点','受到贯穿攻击时可引发额外爆裂。','Weak Point','Piercing hits can trigger an extra burst.'),
 'Mark10':('ability-kerrigan-broodlingnest','寄生卵','携带寄生卵，死亡时孵出巢虫。','Parasite Egg','Spawns broodlings on death.'),
 'Mark11':(CLAW,'双颚交击','后续裂颚额外造成7点伤害。','Double Bite','Further jaw strikes deal 7 extra damage.'),
 'Mark13':('ability-zerg-deeptunnel','出洞伏击','下次普攻附加40点伤害。','Tunnel Ambush','Next attack deals 40 bonus damage.'),
 'Count5':(SPINE,'食腐刺','每次普攻消耗1枚腐刺，额外造成12点伤害。最多4枚。','Carrion Spines','Each attack consumes 1 spine to deal 12 bonus damage. Stores up to 4.'),
 'Count7':('ability-kerrigan-apocalypse','震中迁移','接下来的余震将在指定位置爆发。','Epicenter','Remaining aftershocks erupt at the chosen position.'),
 'Count17':(SPINE,'弑王骨枪','蓄满5层且冷却结束后，下次重击附加240点伤害，对重甲或建筑额外附加120点。','Kingslayer','At 5 stacks, the next available strike deals 240 bonus damage, plus 120 against armored targets or structures.'),
}
for n in (20,25,35):
    PROC['Haste'+str(n)]=(FURY,'狂热','攻击速度提高%d%%。'%n,'Haste',f'Attack speed increased by {n}%.')
    PROC['Slow'+str(n)]=(BILE,'神经抑制','攻击速度降低%d%%。'%n,'Suppression',f'Attack speed reduced by {n}%.')
    PROC['Guard'+str(n)]=(ARMOR,'甲壳防护','受到的伤害降低%d%%。'%n,'Guard',f'Damage taken reduced by {n}%.')
SHIELDS=(15,20,25,30,35,40,45,50,60,65,75,90,100,110,120,150,165,400)
for n in SHIELDS:
    PROC['Shield'+str(n)]=(CARAPACE,f'甲壳屏障（{n}）',f'最多吸收{n}点伤害。耗尽或到期时消失。',f'Carapace Barrier ({n})',f'Absorbs up to {n} damage. Ends when depleted or expired.')

def behavior_strings(zh):
    out={}
    for key,(_,name,desc,en,detail) in PROC.items():
        out['Behavior/Name/Ka'+key]=name if zh else en
        out['Behavior/Tooltip/Ka'+key]=desc if zh else detail
    return out

NEGATIVE={'Crack','Mute','Disarm','Root','Stun','Acid','Weaken','Reveal','Mark1','Mark4','Mark8','Mark9','Mark10','Mark11','Slow20','Slow25','Slow35'}

# Each tuple gives the KaType forms, original native passive (if the main
# card is full), and the entry cell. The same forms retain their AP commands.
FORMS=(
 'Zergling ZerglingBurrowed', 'Hydralisk HydraliskBurrowed', 'Queen QueenBurrowed',
 'Baneling BanelingBurrowed','Impaler ImpalerBurrowed','Lurker LurkerBurrowed',
 'GuardianSCBW','DevourerSCBW','BroodLord','Mutalisk','Viper','Overseer',
 'Ultralisk UltraliskBurrowed','Pygalisk PygaliskBurrowed','NydusWorm','EchidnaWorm',
 '@APRogueQuakeBeast @APRogueQuakeBeastBurrowed','SwarmHost SwarmHostBurrowed SwarmHostRooted',
 'Roach RoachBurrowed Corruptor Infestor InfestorBurrowed InfestedAbomination InfestedAbominationBurrowed DefilerSCBW DefilerSCBW@Burrowed Scourge Ravager RavagerBurrowed',
 '', 'MercZergling MercZerglingBurrowed','HunterKiller HunterKillerBurrowed',
 'MercUltralisk MercUltraliskBurrowed','Yggdrasil')
# Stable ordinal in SPECIALTIES. Eye uses KaEye instead of a numbered KaS.
TYPES=(1,2,3,4,2,5,6,12,7,8,9,10,11,12,13,14,1,15,16,17,6,3,12,14,18,4,9,2)
ICONS=(CARAPACE,SPINE,ARMOR,BILE,'upgrade-zerg-missileattacks-level1','ability-zerg-dehaka-impaler-tenderize',
 'upgrade-kerrigan-seismicspines',EYE,'ability-zerg-causticspray',ACID,'ability-kerrigan-broodlingnest',
 'upgrade-zerg-explosiveglaive','ability-zerg-consume','ability-zerg-dehaka-attackair','upgrade-zerg-chitinousplating',
 'upgrade-zerg-burrowcharge',ARMOR,'ability-zerg-deeptunnel','building-zerg-spinecrawler','ability-kerrigan-apocalypse',
 'ability-zerg-burrow',HEAL,SPORE,'ability-kerrigan-revive','ability-zerg-dehaka-creeperhost-spawncreepers',
 'ability-zerg-defilerplague','ability-zerg-corruption-color',SPINE)
BONDS=(CLAW,SPINE,ACID,WING,ARMOR,CREEP,'ability-kerrigan-revive',HEAL)
CELLS=dict(zip((u.split()[0] for u in FORMS if u),[11,11,14,13,14,14,24,24,14,11,14,23,11,14,4,21,21,11,11,11,11,11,12]))
CELLS.update(UltraliskBurrowed=21,RoachBurrowed=21,RavagerBurrowed=23)
CELLS.update(Corruptor=12,Infestor=14,InfestedAbomination=23,DefilerSCBW=14,Scourge=14,Ravager=23)
NATIVE={
 'Zergling':(8,'HotSZerglingFrenzy','HotSZerglingFrenzy'),
 'Hydralisk':(8,'AncillaryCarapaceHydralisk','HotSHydraliskHealth'),
 'Mutalisk':(7,'ExplosiveGlaive','HotSExplosiveGlaive'),
 'Ultralisk':(10,'TissueAssimilation','HotSTissueAssimilation'),
 'SwarmHost':(9,'RapidIncubation','HotSRapidIncubation'),
 'Roach':(5,'TunnelingClaws','HotSTunnelingClaws'),
 'Corruptor':(7,'CorruptorIncubateScourge','CorruptorScourgeIncubation'),
 'Yggdrasil':(10,'OverlordSightUpgrade','OverlordSightUpgrade'),
 'BanelingBurrowed':(10,'BanelingHeal','HotSBanelingHeal')}
for merc,parent in [('MercZergling','Zergling'),('HunterKiller','Hydralisk'),('MercUltralisk','Ultralisk')]:
    NATIVE[merc]=NATIVE[parent]
    NATIVE[merc+'Burrowed']=({'Zergling':3,'Hydralisk':3,'Ultralisk':9}[parent],*NATIVE[parent][1:])
    CELLS[merc+'Burrowed']=11
CELLS.update({"@APRogueQuakeBeastBurrowed":21},BanelingBurrowed=11,SwarmHostBurrowed=23,SwarmHostRooted=23)
EN_COUNCIL = ('Zagara', 'Niadra', 'Kryssa', 'Lokar', 'Ryloth', 'Naktul', 'Izsha', 'Kilyssa')
EN_BONDS = (
    ('Pack Hunt', 'When 3 different regular units hit the same enemy within 2 seconds, reduce its armor by 2 for 5 seconds. Attackers gain a 20-point barrier for 5 seconds. Cooldown: 8 seconds per target and 8 seconds per recipient. Zerglings instead trigger Raider Carapace (15 points for 4 seconds, shared 30-second cooldown).'),
    ('Crossfire', 'When regular troops first bring an enemy to half life, up to 2 regular ranged allies in range each fire a free shot for 45% weapon damage. Cooldown: 5 seconds per shooter.'),
    ('Siege Acid', 'The first hit by a regular unit coats an armored target or structure in acid for 6 seconds. Primary weapon hits deal 4 bonus damage, up to 8 hits. Cooldown: 10 seconds per target. Ordinary defenses also stop firing for 1 second.'),
    ('Aerial Pursuit', 'After killing an enemy combat unit, the killer and up to 4 regular troops within 5 range recover 6% life. Their next basic attack within 6 seconds deals an extra 20% weapon damage. Cooldown: 8 seconds per unit.'),
    ('Carapace Resonance', 'When a regular unit drops below 50% life, it takes 20% less damage for 4 seconds, then recovers 8% maximum life. Cooldown: 24 seconds per unit. Must return above half life to trigger again. Cannot prevent fatal damage.'),
    ('Ambush', 'When a regular unit first attacks from friendly creep, unburrows or exits a tunnel, its first 3 primary attacks in the next 5 seconds each deal an extra 18% weapon damage. Cooldown: 14 seconds per unit. For flyers, checks the ground directly below.'),
    ('Emergency Molt', 'Fatal damage leaves a regular unit at 1 life inside an untargetable cocoon for 2 seconds. It cannot act until it emerges, recovering 25% life and clearing slows. Limit: 1 rescue per unit per battle and 2 per army every 30 seconds. Excludes self-destruction and deliberate sacrifices.'),
    ('Nutrient Recycling', 'Whenever 1 regular unit dies, up to 4 regular allies within 5 range recover 12 life and gain 20% attack speed for 5 seconds. Cooldown: 4 seconds per recipient. Includes self-destruction but excludes spawned units.'),
)
# A missing middle tier has a separate active command and its own localized tooltip.
EN_SPEC = (
    ('Raider Carapace', '+10 life and +1 basic attack damage. When attacked, gain a 15-point barrier for 4 seconds. Each Zergling has a 30-second cooldown shared with Pack Hunt and Swarming Rend. Attacks leave a Bite mark for 5 seconds.',
     'Shell Reprisal', 'If the barrier breaks, bite ground enemies in a frontal cone of range 2 for 24 damage. Otherwise recover 15 life when it expires.',
     'Swarming Rend', 'When 3 different Zerglings hit the same target within 2 seconds, deal 30 extra damage. If it dies within 3 seconds, trigger Raider Carapace if ready (15 points for 4 seconds, shared 30-second cooldown). Rend cooldown: 6 seconds per target and per Zergling.'),
    ('Pursuit Spines', '+10 life and +1 basic attack damage. Shots deal 3 bonus damage against bitten enemies. After 2 hits, extend Bite by 2 seconds, once per mark.', None, None,
     'Chain Hunt', 'Poisoned spines drain 12 life per second for 4 seconds. If the target dies during this time, fire a free spine at another enemy. Up to 2 bonus shots per cast, dealing direct damage only.'),
    ('Protective Resin', '+32 life and +1 armor. Every 9 seconds, shield up to 2 regular allies below 60% life within 7 range. Each barrier absorbs 65 damage for 5 seconds.',
     'Field Hatchery', 'When the resin breaks or expires, restore 40 life and spawn 1 temporary Zergling for 10 seconds. Limit: 8 per player.',
     'Retaliatory Spores', 'While shielded, return a spore to attackers within 7 range on each hit, up to 3 spores. Each deals 18 damage and applies Bite. Resin can protect 1 more ally.'),
    ('Acid Sac', '+13 life and +10 detonation damage. Explosions leave a pool of radius 2.5 for 5 seconds, dealing 15 ground damage per second. Pools do not stack.', None, None,
     'Double Blast', 'Direct detonation triggers another blast after 0.8 seconds for 60% damage. Acid pools reduce ordinary enemies’ weapon damage by 25% for 2 seconds after they leave.'),
    ('Piercing Spines', '+16 life and +2 basic attack damage. Every 2 shots, pierce up to 3 more enemies on the same plane within 4 range behind the target for 45% weapon damage.', None, None,
     'Spine Barrage', 'Every shot pierces for 55% weapon damage. Heartseeker deals 40 bonus damage to armored enemies. The next 2 primary attacks each fire a short spine for 30% damage.'),
    ('Armor Splitter', '+45 life and +7 basic attack damage. Starting with shot 2, deal 45 bonus damage to the same armored target or structure. Switching targets resets this effect.', None, None,
     'Shattering Spike', 'The spike shatters after 1 second, dealing 110 damage to up to 5 other ground enemies within 2.5 range. If the primary target dies, refund 8 seconds of cooldown.'),
    ('Crossed Spines', '+40 life and +1 armor. Every 2 burrowed attacks, launch a row of spines on each side for 65% damage. Only the strongest row damages each enemy.', None, None,
     'Thorn Vortex', 'Every attack launches flanking spines. Briar Wall deals 25 additional damage per second. Overlapping walls do not stack.'),
    ('Reveal Prey', '+2 sight and +26 life. Every 8 seconds, reveal the position of an armored or cloaked enemy within 8 range for 6 seconds.',
     'Weak Point', 'The first hit by a regular ally ruptures the target for 55 damage, dealing 25 damage to other enemies within 2.5 range.',
     'Relay Tracker', 'On death, transfer Reveal Prey to the enemy with the most life within 6 range and reset Weak Point. Up to 2 transfers per reveal.'),
    ('Acid Cannon', '+60 life and +7 basic attack damage. Shells splash up to 5 other ground enemies within 2.5 range for 55% weapon damage. Deal 30 bonus damage to the primary target if it is a structure.', None, None,
     'Follow-Up Bombardment', 'A second shell deals 120 damage 1.5 seconds after impact. It seeks another defense within 4 range or lands at the original location. Acid mist deals double damage to structures.'),
    ('Interceptor Spores', '+65 life and +2 armor. Attacks splash for 50% weapon damage within 2 range. Affected aircraft deal 25% less weapon damage to friendly flyers for 5 seconds.', None, None,
     'Air Lockdown', 'A toxic cloud follows the target for 5 seconds, remaining in place if it dies. Deals 20 extra damage per second. Ordinary aircraft are disarmed for 1 second upon first entering. Cooldown: 12 seconds per target.'),
    ('Armored Brood', '+80 life and +7 basic attack damage. Native Broodlings gain a 50-point barrier for 5 seconds on landing and +3 basic attack damage.', None, None,
     'Brood Burst', 'Enhanced Broodlings explode on death or expiration, dealing 16 damage within 1.5 range or 40 to structures. Each target takes up to 4 hits per second.'),
    ('Returning Glaives', '+26 life and +3 basic attack damage. The first two bounces deal 85% and 60% of primary damage. Retains all additional bounces.', None, None,
     'Vengeful Return', 'The returning glaive deals 30 damage to each original target still within 2 range of its impact point. Against just 1 enemy, return damage increases to 90.'),
    ('Siphon Glands', '+30 life and +75 maximum energy. Casting on an enemy deals 45 damage to up to 5 enemies within 3 range of impact. Cooldown: 6 seconds.', None, None,
     'Symbiotic Discharge', 'Each successful drain restores 25 energy to up to 3 other allied casters within 5 range. Siphon Glands chains to up to 2 additional targets.'),
    ('Aerial Mark', '+40 life and +2 detection range. Every 8 seconds, reveal and mark up to 3 enemies in detection range for 6 seconds, prioritizing cloaked and burrowed targets.', None, None,
     'Flanking Maneuver', 'Each Intercept Volley shooter gains a 65-point barrier for 5 seconds. If the target dies within 3 seconds, immediately repeat the volley on another marked target, once per cast.'),
    ('Armored Escort', '+145 life and +2 armor. Absorb 30% of weapon damage to regular light units, Hydralisks and Queens within 4 range, up to 100 damage per second.', None, None,
     'Furious Reprisal', 'Every 120 damage intercepted, deal 150 ground damage in a frontal cone of range 3.5 and recover 80 life. Cooldown: 4 seconds. Carapace Wall changes the cone into a ring.'),
    ('Bone Crusher', '+55 life and +2 armor. The first melee hit deals 70 extra damage and stuns ordinary ground enemies for 0.5 seconds. Cooldown: 7 seconds.', None, None,
     'Bloody Path', 'Impact deals 65 damage to up to 4 enemies within 3 range behind the target and restores 55 life. Intercept resets Bone Crusher on arrival.'),
    ('Companion Plating', '+1 armor. While an allied Ultralisk or Pygalisk is within 4 range, gain a 20-point barrier that refreshes every 10 seconds.',
     'Covering Strike', 'When a basic attack hits an Ultralisk or Pygalisk, up to 4 Zerglings within 5 range strike their current melee targets again for +10 damage. Cooldown: 5 seconds each.',
     'Follow the Beast', 'When an Ultralisk deploys Carapace Wall or a Pygalisk uses Intercept, up to 8 Zerglings within 6 range gain 35% attack speed and 20% weapon life steal for 6 seconds. Cooldown: 12 seconds each.'),
    ('Breakout Membrane', '+165 life. Regular units exiting the tunnel gain a 90-point barrier for 7 seconds. Cooldown: 18 seconds per target.', None, None,
     'Subterranean Fortress', 'For 8 seconds after Eruption, the Nydus Worm restores 14 life per second to up to 8 wounded regulars within 5 range. Shielded troops emerging from tunnels deal 40 extra damage on their first attack.'),
    ('Nest Spines', '+200 life and +2 armor. Retains resource drop-off and creep generation. Every 2 seconds, fire two defensive spines for 35 damage each at the nearest ground or air enemy within 6 range.',
     'Miner Spores', 'When a Drone within 7 range is attacked, grant up to 12 Drones a 75-point barrier for 7 seconds. Cooldown: 18 seconds per Drone.',
     'Flak Web', 'Spines also hit up to 2 flyers for 65 damage each. Miner Spores fires a retaliatory spike for 120 damage at attackers within 8 range. Cooldown: 10 seconds per nest.'),
    ('Aftershock', '+70 life and +1 armor. Every 2 burrowed attacks, deal 75 additional ground damage around the impact point.', None, None,
     'Fault Collapse', 'Aftershocks deal 65 extra damage to armored units and structures. When Epicenter ends, the area collapses for 180 damage and stuns ordinary enemies for 0.75 seconds.'),
    ('Ambush Sac', 'Burrow time reduced by 50%. Attack 1 after burrowing deals 45 bonus damage. Cooldown: 8 seconds.',
     'Seismic Sense', 'After 3 seconds burrowed, detect cloaked and burrowed enemies within 6 range. Every 10 seconds, fire a revealing spine for 70 damage at up to 3 cloaked enemies in range.',
     'Tunnel Ambush', 'Burrow instantly the first time after crossing a tunnel. The first 2 attacks deal ambush damage. Cooldown: 18 seconds per unit. Compatible with Breakout Membrane and Ambush.'),
    ('Triage Spores', '+50 life and +50 maximum energy. Every 8 seconds, heal a regular unit below 50% life within 7 range for 75 life without using Inject Larva energy. Cooldown: 6 seconds per target.', None, None,
     'Mass Molt', 'Triage also heals up to 4 wounded allies within 3 range for 35 life each. Healing Nest clears slows on its first heal and grants a 50-point barrier for 5 seconds.'),
    ('Medical Sac', '+40 life. Every 6 seconds, deliver healing spores to the 2 most injured allies within 6 range, restoring 35 life each.',
     'Mobile Blood Bank', 'Store 1 spare spore every 12 seconds, up to 3. When a nearby ally falls below 35% life, spend 1 spore to heal it for 80 life. Cooldown: 8 seconds per target.',
     'Cocoon Relief', 'When an ally emerges from Emergency Molt within 6 range, grant a 100-point barrier for 6 seconds and restore 1 spare spore. Only the nearest Overseer responds.'),
    ('Regenerative Tendons', '+40 life. Below 60% life, regenerate 8 life per second.',
     'Blood Reservoir', 'At full life, gain a 30-point barrier for 6 seconds every 6 seconds.',
     'Blood Transfer', 'When Blood Reservoir activates, restore 25 life to up to 3 other wounded allies within 4 range.'),
    ('Parasitic Swarm', '+55 life and +3 Locust attack damage. When Locusts die or expire, they deal 24 damage to up to 4 ground enemies within 2 range.', None, None,
     'Rolling Incubation', 'Between regular broods, the first 2 Locust kills each hasten the next brood by 3 seconds. Locusts from Forced Hatch heal their host for 15 life on their first hit.'),
    ('Nutrient Burst', 'When detonation hits an enemy, restore 40 life to up to 5 wounded regular allies within 4 range. Cooldown: 4 seconds per target.',
     'Residual Brood', 'A successful hit spawns 2 temporary Zerglings for 10 seconds. Shares a limit of 8 per player with Field Hatchery.',
     'Nourishing Acid', 'Healing increases to 60 and grants a 45-point barrier for 5 seconds. Hitting at least 4 enemies leaves an acid sac that explodes after 3 seconds for 80 damage.'),
    ('Parasite Chamber', '+45 life. Every 8 seconds, the next basic attack implants an egg. If the target dies within 6 seconds, hatch 2 extra Broodlings for 10 seconds.',
     'Living Nest', 'If the target survives until the egg expires, it takes 100 damage and spawns 1 Broodling instead. Limit: 1 egg per target.',
     'Seize Ground', 'Extra Broodlings heal their parent for 8 life per attack, up to 4 times each. Eggs on structures hatch 2 additional Broodlings.'),
    ('Carrion Spines', '+1 basic attack damage. A regular ally dying within 4 range grants 2 carrion spines, up to 4 stored. Each death supplies up to 6 Hydralisks. Attacks spend 1 spine to deal 12 bonus damage to the primary target.',
     'Scatter Spines', 'Spending a carrion spine also deals 16 damage to 2 nearby enemies on the same plane.',
     'Parasitic Rain', 'Every 4 spines spent, fire 1 explosive spine for 50 damage at up to 4 enemies in range. Cooldown: 8 seconds per Hydralisk.'),
)
EN_MERC = (
    (
        ('Rending Jaws', '+65 life and +5 attack damage. Every 3 consecutive hits against the same enemy deal 35 bonus damage, then reset the count.'),
        ('Leech Plating', '+1 armor and 20% melee life steal. On entering combat, gain a 60-point barrier for 5 seconds. Resets after 8 seconds out of combat.'),
        ('Barbed Claws', 'The first attack roots ordinary ground enemies for 2 seconds. Deal 45 extra damage instead if the target cannot be rooted. Cooldown: 8 seconds per target.'),
        ('Blood Scent', 'While an enemy below half life is within 4 range, gain 20% attack speed and regenerate 5 extra life per second. Lingers for 3 seconds.'),
        ('Double Bite', 'Rending Jaws adds a bite for 80% weapon damage and increases subsequent Rending Jaws damage taken by 20% for 5 seconds.'),
        ('Flesh Stitch', 'Below 45% life, gain a 110-point barrier and recover 100 life over 5 seconds. Cooldown: 22 seconds. Cannot prevent fatal damage.'),
        ('Gut Hook', 'Rending Jaws splashes 45 damage onto up to 4 ground enemies within 2.5 range behind the target. Deal 55 extra damage to an armored primary target.'),
        ('Pack Defense', 'Below half life, share 30% of incoming weapon damage equally among up to 3 other Devouring Ones above half life within 4 range. Shared damage is halved and cannot be shared again or kill.'),
        None,
        ('Last Brood', 'Each fallen Devouring One spawns 2 temporary Zerglings for 12 seconds and heals up to 4 Devouring Ones within 4 range for 70 life each. Limit: 8 temporary Zerglings per pack.'),
        ('Blade Rush', 'The first hit starts an 8-second hunt. Rending Jaws triggers every 2 hits. A kill allows a pounce for 90 damage on another reachable target within 4 range, up to 3 times per hunt. Cooldown: 24 seconds per unit. Holding position bites in place.'),
        ('Siege Survival', 'Burrow on fatal damage and emerge after 3 seconds at 70% life, dealing 130 ground damage nearby, doubled against structures. Limit: 1 per unit per battle. Does not trigger death effects.'),
    ),
    (
        ('Armor Spikes', '+80 life and +8 attack damage. Every 3 attacks, fire 2 heavy spines at the primary target for 24 damage each. Can hit aircraft.'),
        ('Split Shot', '+1 armor. Each attack fires a secondary spine for 60% weapon damage at another valid enemy in range. If none is available, deal 10 bonus damage to the primary target.'),
        ('Hunting Sight', 'Attacks mark enemies for 5 seconds, preventing cloaking. Shots deal 12 bonus damage to marked armored or massive targets.'),
        ('Burst Spikes', 'Secondary spines splash 18 damage onto up to 3 other targets on the same plane within 2 range. Recover 12 life instead if no secondary spine fires.'),
        ('Bone Drill', 'Heavy spines ignore 5 armor. For every 25% maximum life the primary target has lost, heavy spines deal 10 extra damage each, up to 30.'),
        ('Toxic Spines', 'Attacks leave a toxic cloud of radius 3 for 5 seconds, dealing 20 damage per second and slowing ordinary enemies by 25%. Cooldown: 10 seconds per unit.'),
        ('Throat Strike', 'After 3 consecutive hits on the same enemy, deal 100 bonus damage. Silence ordinary casters for 3 seconds or deal a further 50 damage to other targets. Cooldown: 10 seconds per target.'),
        ('Anti-Air Volley', 'Every 6 seconds, fire two flak spines for 36 damage each at up to 4 air targets in range. If no flyers are present, hold the volley until they appear.'),
        None,
        ('Suppression', 'After attacking in place for 2 seconds, fire secondary spines at 3 targets and gain a 120-point barrier. Moving ends multi-target fire. Gain at most 1 barrier every 18 seconds, lasting 8 seconds.'),
        ('Kingslayer', 'After 5 hits on the primary target, the next attack fires an armor-piercing lance for 240 damage, plus 120 against armored or massive targets. Cooldown: 8 seconds per unit. Switching targets retains the charge.'),
        ('Spine Rain', 'Every 16 seconds, if at least 3 enemies are in range, unleash 3 volleys, each hitting up to 6 enemies for 48 damage. If only 1 target remains, each remaining volley deals 85 damage to it.'),
    ),
    (
        ('Ancient Armor', '+450 life and +3 armor. Reduce incoming weapon damage by 7 per hit, to a minimum of 1.'),
        ('Royal Aura', '+20 attack damage. Up to 12 regular allies within 5 range gain 2 armor. The beast regenerates 10 life per second.'),
        ('Scythe Sweep', 'Attacks hit other enemies within a frontal cone of range 3 for 60% weapon damage. Deal 25 extra damage to an armored primary target.'),
        ('Regenerative Spine', 'Below 60% life, regenerate 18 extra life per second. Clear incoming slows. Cooldown: 10 seconds.'),
        ('Tremor', 'Every 3 attacks, cause a quake of radius 3, dealing 110 damage and stunning ordinary ground enemies for 1 second.'),
        ('Guard Shell', 'Intercept 35% of weapon damage to regular allies below half life within 5 range. Intercept up to 160 damage per second and take half of it. Only the stronger effect applies alongside Ultralisks.'),
        ('Boiling Rage', 'Every 300 life lost, reset the attack timer and gain 35% attack speed for 5 seconds. Cooldown: 8 seconds.'),
        ('Immortal Remains', 'When the original resurrection triggers, grant up to 16 allies within 6 range a 165-point barrier for 8 seconds. Revive with a 400-point barrier for 10 seconds.'),
        None,
        ('Hold the Line', 'If at least 4 allies within 6 range are below 60% life, roar automatically. Disarm ordinary enemies for 2 seconds and heal each ally for 150 life over 6 seconds. Cooldown: 28 seconds.'),
        ('Landslide', 'Every 15 seconds, the next primary attack unleashes 3 fissures extending 6 range ahead, dealing 150 damage each. Enemies take up to 2 hits, structures and massive units take 3.'),
        ('Ancestral Protection', 'Regular allies within 5 range survive fatal damage at 1 life with a 150-point barrier for 5 seconds. Save up to 3 every 30 seconds. Reviving the beast restores all charges. Each ally can be saved only once per battle.'),
    ),
    (
        ('Spore Cannon', '+300 life and +2 armor. Gain a cannon with 6 range that fires two spores every 1.4 seconds for 32 damage each against air or ground enemies, even when empty.'),
        ('Symbiotic Hold', 'Biological passengers recover 35 life per second. Unloading grants each ally a 100-point barrier for 7 seconds. Cooldown: 22 seconds per target.'),
        ('Secondary Battery', 'Every 2 main volleys, fire 2 secondary spores at another target for 30 damage each. If no other target is present, fire 1 at the primary target.'),
        ('Repair Spores', 'Every 4 seconds, heal the 3 friendly biological units with the lowest life percentage within 5 range for 35 life each, even when empty.'),
        ('Interceptor Spores', 'Every 7 seconds, strike up to 4 air enemies within 7 range for 90 damage each and reduce attack speed by 20% for 4 seconds.'),
        ('Landing Shell', 'Unloaded regulars resist slows for 6 seconds and deal 30 extra damage on their first 3 attacks during this time. Shares a per-target cooldown with Symbiotic Hold.'),
        ('Corrosive Salvo', 'Every 3 main volleys, rain acid on the target. Deal 80 damage within 2.5 range and reduce ordinary enemies’ armor by 3 for 5 seconds.'),
        ('Brood Nest', 'Every 12 seconds, spawn 2 temporary Mutalisks for 14 seconds. They pursue enemies within 8 range of the nest. Limit: 6 per player. Retreat within 3 seconds of the nest’s death.'),
        None,
        ('Emergency Drop', 'If at least 3 regular units within 5 range are below 50% life, drop a healing sac on up to 8 wounded allies, restoring 120 life each and clearing slows. Squad cooldown: 22 seconds.'),
        ('Flying Fortress', 'After firing in place for 3 seconds, deploy the cannon to fire 4 spores per volley plus two at another target. Moving retracts it immediately. Does not increase range.'),
        ('Migratory Hive', 'Every 25 seconds, the first nearby skirmish creates moving creep of radius 6 for 12 seconds. Heal up to 12 allies on it for 20 life per second. Allies gain a 120-point barrier for 6 seconds on first entry.'),
    ),
)
MERC_ART=(CLAW,SPINE,'upgrade-zerg-cleave',SPORE)
def definitions():
    from slay_kerrigan_army import COUNCIL, SPECIALTIES, COMPANIES
    for i,(row,icon,en) in enumerate(zip(COUNCIL,BONDS,EN_BONDS,strict=True),1):
        yield f'Bond{i}',icon,row[4],row[0]+' · '+row[5],en[0],EN_COUNCIL[i-1]+' · '+en[1]
    for i,(row,icon,en) in enumerate(zip(SPECIALTIES,ICONS,EN_SPEC,strict=True),1):
        owner=COUNCIL[int(row[0])-1][0]
        for level in range(1,4):
            text=[owner+' · '+row[3]]
            detail=[EN_COUNCIL[int(row[0])-1]+' · '+en[1]]
            for tier in range(2,level+1):
                if tier==2 and len(row)==10:continue  # active has its own button
                text.append(f'<c val="FFD888">{row[2*tier]}</c>　{row[2*tier+1]}')
                detail.append(f'<c val="FFD888">{en[2*tier-2]}</c>　{en[2*tier-1]}')
            yield f'Spec{i}L{level}',icon,row[2],'<n/><n/>'.join(text),en[0],'<n/><n/>'.join(detail)
    for m,c in enumerate(COMPANIES,1):
        for j,((name,desc),en) in enumerate(zip(c['tech'],EN_MERC[m-1],strict=True)):
            if j!=8:
                icon=(MERC_ART[m-1],ARMOR,EYE,FURY,SPINE,HEAL,ACID,CARAPACE,WILD,BILE,LEAP,CREEP)[j]
                yield f'Lab{m}R{j}',icon,name,desc,*en

def button_strings(zh):
    out={}
    for key,_,name,description,en,detail in definitions():
        out['Button/Name/Ka'+key]=name if zh else en
        out['Button/Tooltip/Ka'+key]=description if zh else detail
    return out

def catalog():
    from slay_kerrigan_army import SPECIALTIES
    rows=[]
    def count(name,link,upgrade=False):
        t='Upgrade' if upgrade else 'Behavior'
        state='CompleteOnly' if upgrade else 'CompleteOnlyAtUnit'
        if upgrade:
            rows.append(f'<CUpgrade id="{link}"><MaxLevel value="1"/></CUpgrade>')
        rows.append(f'<CRequirementCount{t} id="{name}"><Flags index="TechTreeCheat" value="0"/><Count Link="{link}" State="{state}"/></CRequirementCount{t}>')
    def gate(name,op,*nodes):
        parts=''.join(f'<OperandArray index="{i}" value="{node}"/>' for i,node in enumerate(nodes))
        rows.append(f'<CRequirement{op} id="{name}">{parts}</CRequirement{op}>')
    def require(name,node):
        rows.append(f'<CRequirement id="{name}"><NodeArray index="Show" Link="{node}"/></CRequirement>')
    count('KaCouncilCount','KaEligible')
    require('KaCouncil','KaCouncilCount')
    gate('KaOutside','Not','KaCouncilCount')
    for n in range(1,4):count(f'KaRanked{n}',f'KaArmy{n}')
    gate('KaRegularUnit','Or','KaRanked1','KaRanked2','KaRanked3')
    for q in range(1,29):
        for level in range(1,4):
            link=f'KaQ{q}L{level}'
            count(link+'Count',link,True)
    for key,icon,*_ in definitions():
        link='Ka'+key
        rows.append(f'<CButton id="{link}"><Name value="Button/Name/{link}"/><Tooltip value="Button/Tooltip/{link}"/><Icon value="{texture(icon)}"/></CButton>')
        if key.startswith('Spec'):
            i,level=map(int,key[4:].split('L'))
            q=28 if i==8 else i-(i>8)
            if level==1:count(f'KaTrait{i}', 'KaEye' if i==8 else 'KaS'+str(i-(i>8)))
            gate(link,'And',f'KaTrait{i}',f'KaQ{q}L{level}Count')
        elif key.startswith('Lab'):
            count(link+'Owned',link,True)
            gate(link,'And',link+'Owned','KaCouncilCount')
        else:
            count(link+'Owned',link,True)
            gate(link,'And',link+'Owned','KaRegularUnit')
        require(link,link)
    for tech in sorted({row[2] for row in NATIVE.values()}):
        link='KaHome'+tech
        gate(link,'And','KaOutside','AP_CountUpgrade'+tech+'CompleteOnly')
        require(link,link)
    return '\n'.join(rows)

def extend_cards(tree):
    for t,forms in enumerate(FORMS,1):
        for form in forms.split():
            uid=form[1:] if form.startswith('@') else 'AP_'+form
            unit=tree.find(f"CUnit[@id='{uid}']")
            if unit is None:unit=ET.SubElement(tree,'CUnit',id=uid)
            root=unit.find("CardLayouts[@index='0']")
            if root is None:root=ET.SubElement(unit,'CardLayouts',index='0')
            page=unit.find("CardLayouts[@CardId='KaPs']")
            def button(card,face,cell,req,**attrs):
                return ET.SubElement(card,'LayoutButtons',Face=face,Row=str(cell//10),Column=str(cell%10),Requirements=req,**attrs)
            if page is None:
                page=ET.SubElement(unit,'CardLayouts',index='1',CardId='KaPs')
                cell=CELLS.get(form,14)
                if form in NATIVE:
                    index,face,tech=NATIVE[form]
                    button(root,'AP_'+face,cell,'KaHome'+tech,index=str(index),Type='Passive')
                    button(page,'AP_'+face,23,'AP_Have'+tech,Type='Passive')
                button(root,'KaPass',cell,'KaCouncil',Type='Submenu',SubmenuCardId='KaPs')
                ET.SubElement(page,'LayoutButtons',Face='Cancel',Type='CancelSubmenu',Row='2',Column='4')
            else:
                root.find("LayoutButtons[@Face='KaPass']").set('Requirements','KaCouncil')
                for b in page.findall("LayoutButtons[@Type='Passive']"):
                    b.set('Row','2')
                    b.set('Column',str(2+int(b.get('Column'))))
            cells=[0,1,2,3,4,10,11,12,13,14,20,21]
            def show(face,n):
                button(page,face,cells[n],face,Type='Passive')
            if t>20:
                for j in range(12):
                    if j!=8:show(f'KaLab{t-20}R{j}',j)
            else:
                slots=[i for i,typ in enumerate(TYPES,1) if typ==t]
                for n,i in enumerate(slots):
                    for level in range(1,4):show(f'KaSpec{i}L{level}',n)
                if t not in (15,16):
                    for q in range(1,9):show(f'KaBond{q}',len(slots)+q-1)
    return tree
