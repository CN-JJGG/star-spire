"""Kerrigan talent catalog. Regenerate SpireKerriganTalents.xml after editing."""
from pathlib import Path
from xml.etree import ElementTree as ET

# The shared form command has four faces. Only the owner's current form is visible.
FORMS = (
    ('原始咆哮', '向目标位置跃进，对周围4格的敌人造成250点伤害，使普通敌军逃窜3秒。凯瑞甘受到的伤害降低35%，攻击速度提高40%，持续8秒。', 'kerrigan-leapingstrike'),
    ('灵能奇点', '在目标位置形成持续3秒的奇点，牵引4格内的普通敌军。每秒对范围内的敌人造成60点伤害，结束时再造成300点伤害。', 'kerrigan-kineticblast'),
    ('虫群降临', '孵化一座持续30秒的临时虫巢。立即及之后每6秒孵化4只跳虫、2只刺蛇和1只蟑螂，共5波。首尾两波各增援1只雷兽。援军生命提高25%，普通攻击伤害提高20%，存活30秒。', 'kerrigan-wildmutation'),
    ('虚空吞噬', '闪现至目标位置，获得可吸收300点伤害的护盾，持续12秒。对5格内的敌人造成300点伤害，对混合体额外造成150点伤害。每命中一个敌人恢复40点生命，最多恢复400点。', 'kerrigan-apocalypse'),
)
BUFFS = {
    'Guard': ('寄生重生', '本场首次受到致命伤害时，化为虫茧。8秒后恢复至50%生命。', 'zerg-carapace'),
    'Pinned': ('粉碎勒握', '英雄受到的伤害提高25%，持续3秒。', 'swarm-kerrigan-crushinggrip'),
    'Crushed': ('粉碎勒握', '受到的伤害提高50%，持续3秒。', 'swarm-kerrigan-crushinggrip'),
    'Blade': ('刀锋化身', '攻击速度提高35%，普通攻击对目标周围2格内的其他敌人造成50%溅射伤害，跳击最多返还25点能量。持续20秒。', 'kerrigan-fury'),
    'Shell': ('变异甲壳', '护盾上限提高200点，造成伤害的30%转化为护盾。连续3秒未造成伤害后，额外护盾每秒衰减40点。', 'kerrigan-wildmutation'),
    'Stasis': ('寄生重生', '正在虫茧中重组肉体，8秒后生命恢复至50%。', 'zerg-transfusion-color'),
    'Molt': ('紧急蜕皮', '获得可吸收300点伤害的护盾，持续6秒。', 'zerg-transfusion-color'),
    'Rage': ('完美生物', '攻击速度提高50%，持续8秒。', 'kerrigan-fury'),
    'Renew': ('愈合', '受到的伤害降低25%，持续4秒。', 'zerg-transfusion-color'),
    'Flee': ('原始咆哮', '逃离刀锋女王，移动速度降低20%，持续3秒。', 'kerrigan-leapingstrike'),
    'Roar': ('原始咆哮', '受到的伤害降低35%，攻击速度提高40%，持续8秒。', 'kerrigan-leapingstrike'),
    'Hiveborn': ('虫群降临', '生命上限提高25%，普通攻击伤害提高20%。', 'kerrigan-wildmutation'),
    'Veil': ('虚空护盾', '吸收最多300点伤害，持续12秒。', 'kerrigan-apocalypse'),
    'Free': ('无尽猎杀', '下次跳击返还能量消耗。', 'kerrigan-leapingstrike'),
    'Echo': ('灵能主宰', '下一次施放动能冲击、粉碎勒握、愈合或野性突变时返还消耗的能量并重置冷却。', 'kerrigan-kineticblast'),
    'Resonate1': ('虫群共鸣', '攻击速度提高8%。', 'kerrigan-wildmutation'),
    'Resonate2': ('虫群共鸣', '攻击速度提高16%。', 'kerrigan-wildmutation'),
}
_FORMS_EN = (
    ('Primal Roar', 'Leap to the target location, dealing 250 damage to enemies within 4 range and causing regular enemies to flee for 3 seconds. Kerrigan takes 35% less damage and attacks 40% faster for 8 seconds.'),
    ('Psionic Singularity', 'Create a singularity for 3 seconds. It pulls in regular enemies within 4 range and deals 60 damage per second to all enemies in the area, then deals another 300 damage when it collapses.'),
    ('Swarmfall', 'Hatch a temporary nest for 30 seconds. It spawns 4 Zerglings, 2 Hydralisks and 1 Roach immediately and every 6 seconds for a total of 5 waves. The first and last waves each include 1 Ultralisk. Reinforcements gain 25% life and 20% basic attack damage and last 30 seconds.'),
    ('Void Consumption', 'Blink to the target location and gain a shield that absorbs 300 damage for 12 seconds. Deal 300 damage to enemies within 5 range and an additional 150 damage to Hybrids. Restore 40 life per enemy hit, up to 400 life.'),
)
_BUFFS_EN = {
    'Guard': ('Parasitic Rebirth', 'The first fatal hit this mission triggers a cocoon. Re-emerge after 8 seconds with 50% life.'),
    'Pinned': ('Crushing Grip', 'This hero takes 25% more damage for 3 seconds.'),
    'Crushed': ('Crushing Grip', 'Takes 50% more damage for 3 seconds.'),
    'Blade': ('Avatar of Blades', 'Attack speed increased by 35%. Basic attacks deal 50% splash damage to other enemies within 2 range of the target. Leaping Strike refunds up to 25 energy. Lasts 20 seconds.'),
    'Shell': ('Mutated Carapace', 'Maximum shields increased by 200. Converts 30% of damage dealt into shields. After 3 seconds without dealing damage, bonus shields decay by 40 per second.'),
    'Stasis': ('Parasitic Rebirth', 'Regenerating inside a cocoon. After 8 seconds, life is restored to 50%.'),
    'Molt': ('Emergency Molt', 'Gains a shield that absorbs 300 damage for 6 seconds.'),
    'Rage': ('Perfect Being', 'Attack speed increased by 50% for 8 seconds.'),
    'Renew': ('Mend', 'Takes 25% less damage for 4 seconds.'),
    'Flee': ('Primal Roar', 'Flees from the Queen of Blades, moving 20% slower for 3 seconds.'),
    'Roar': ('Primal Roar', 'Takes 35% less damage and attacks 40% faster for 8 seconds.'),
    'Hiveborn': ('Swarmfall', 'Maximum life increased by 25% and basic attack damage by 20%.'),
    'Veil': ('Void Shield', 'Absorbs up to 300 damage for 12 seconds.'),
    'Free': ('Endless Hunt', 'The next Leaping Strike refunds its energy cost.'),
    'Echo': ('Psionic Dominion', 'The next Kinetic Blast, Crushing Grip, Mend or Wild Mutation refunds its energy cost and resets its cooldown.'),
    'Resonate1': ('Swarm Resonance', 'Attack speed increased by 8%.'),
    'Resonate2': ('Swarm Resonance', 'Attack speed increased by 16%.'),
}
_UNIT_TEXT = {
    'Button/Tooltip/KtPod': ('向目标区域空投20只噬兽、5只屠猎者和3只雷兽。它们不占用补给，持续60秒。',
                             'Drop 20 Devouring Ones, 5 Hunter Killers and 3 Ultralisks at the target location. They cost no supply and last 60 seconds.'),
    'Button/Tooltip/KtLeviathan': ('召唤一只永久存在的利维坦，可对地、对空并施放技能。与克里莎孵化的利维坦共享1只上限。',
                                   'Summon a permanent Leviathan that attacks ground and air units and can use abilities. Shares a limit of 1 with the Broodmother’s hatch ability.'),
    'Unit/Name/KtNest': ('临时虫巢', 'Temporary Nest'),
    'Unit/Description/KtNest': ('每6秒孵化跳虫、刺蛇和蟑螂，首尾两波各增援1只雷兽。虫巢持续30秒，提前被摧毁会中止孵化。',
                                'Spawns Zerglings, Hydralisks and Roaches every 6 seconds. The first and last waves each include 1 Ultralisk. Hatching stops after 30 seconds or when the nest is destroyed.'),
}
HEROES = ('AP_K5Kerrigan', 'AP_K5KerriganBurrowed', 'AP_K5KerriganPsiStrike')


def strings(locale='zhCN'):
    index, forms, buffs = {'zhCN': (0, FORMS, BUFFS), 'enUS': (1, _FORMS_EN, _BUFFS_EN)}[locale]
    result = {key: values[index] for key, values in _UNIT_TEXT.items()}
    for i, (name, desc, *_) in enumerate(forms, 1):
        result[f'Button/Name/KtForm{i}'] = name
        result[f'Button/Tooltip/KtForm{i}'] = desc
    for kind in ('Behavior','Upgrade'):
        result[kind+'/Name/KtPerception'] = ('灵能感知','Psionic Perception')[index]
        result[kind+'/Tooltip/KtPerception'] = ('凯瑞甘成为侦测单位，可发现11格内的隐形和潜地敌人。',
            'Kerrigan is a detector. Reveals cloaked and burrowed enemies within 11 range.')[index]
    for link, (name, desc, *_) in buffs.items():
        result['Behavior/Name/Kt' + link] = name
        result['Behavior/Tooltip/Kt' + link] = desc
    return result


def hotkeys():
    return {f'Button/Hotkey/KtForm{i}': 'F' for i in range(1, 5)}


def catalog():
    doc = ET.Element('Catalog')
    sub = ET.SubElement

    def define(tag, name, **attrs):
        return sub(doc, 'C' + tag, id='Kt' + name, **attrs)

    def val(node, key, value, **attrs):
        return sub(node, key, value=str(value), **attrs)

    def icon(name):
        return 'Assets\\Textures\\SpireCards\\btn-ability-' + name + '.dds'

    def buff(name, duration=0, **attrs):
        node = define('BehaviorBuff', name)
        if name in BUFFS:
            val(node, 'Name', 'Behavior/Name/Kt' + name)
            val(node, 'Tooltip', 'Behavior/Tooltip/Kt' + name)
            val(node, 'InfoIcon', icon(BUFFS[name][2]))
        else:
            val(node, 'InfoFlags', 1, index='Hidden')
        if duration:
            val(node, 'Duration', duration)
        if attrs:
            sub(node, 'Modification', **attrs)
        return node

    def response(node, fraction, **attrs):
        return sub(node, 'DamageResponse', Chance='1', Location='Defender',
                   ModifyFraction=str(fraction), **attrs)

    def upgrade(name, changes):
        node = define('Upgrade', name)
        for ref, amount, *op in changes:
            attrs = {'Operation': op[0]} if op else {}
            sub(node, 'EffectArray', Reference=ref, Value=str(amount), **attrs)
        return node

    perception = upgrade('Perception', [])
    val(perception, 'MaxLevel', 1)
    detector = define('BehaviorBuff', 'Perception', parent='Detector11')
    val(detector, 'MaxStackCount', 1)
    for kind, node in [('Behavior', detector), ('Upgrade', perception)]:
        val(node, 'Name', kind+'/Name/KtPerception')
        val(node, 'Tooltip', kind+'/Tooltip/KtPerception')
        val(node, 'InfoIcon' if kind=='Behavior' else 'Icon', r'Assets\Textures\SpireCards\btn-unit-zerg-overseer.dds')

    def flare(name, model, sound=None, scale=1):
        node = define('EffectCreatePersistent', name)
        sub(node, 'WhichLocation', Value='TargetPoint')
        val(node, 'ExpireDelay', '0.0625')
        for field, resource, parent in [('Model', model, 'ModelAnimationStyleOneShot'),
                                        ('Sound', sound, 'SoundOneShot')]:
            if not resource:
                continue
            actor = define('Actor' + field, name + field, parent=parent)
            val(actor, field, resource)
            sub(actor, 'HostSiteOps', Ops='SOpTargetPointStationary')
            sub(actor, 'On', Terms=f'Effect.Kt{name}.Start', Send='Create')
            if field == 'Model':
                sub(actor, 'On', Terms='ActorCreation', Send=f'SetScale {scale},{scale},{scale}')
                sub(actor, 'On', Terms='ActorCreation', Send='TimerSet 5 End')
                sub(actor, 'On', Terms='TimerExpired; TimerName End', Send='Destroy')

    # Per-player native upgrades. Never rewrite a shared campaign ability for all players.
    for n in range(1, 4):
        upgrade(f'Fury{n}', [(f'Behavior,AP_KerriganPrimalRage{i},Modification.AttackSpeedMultiplier',
                               round(1 + min(i, 4) * (0.18 + 0.01*n), 4), 'Set') for i in range(1, 6)])
    upgrade('Leap', [('Abil,AP_PrimalSlash,Range[0]', 9, 'Set'), ('Effect,AP_PrimalSlash,Amount', 50),
                     ('Effect,AP_ChainReaction1Damage,Amount', 10)])
    upgrade('Shift', [('Abil,AP_PsiStrikeWalk,Cost[0].Vital[Energy]', 10, 'Subtract'),
                      ('Effect,AP_PsiStrikeDamage,Amount', 25)])
    upgrade('Bolt', [('Effect,AP_MindBoltDamage,Amount', 100)])
    upgrade('Chain', [(f'Effect,AP_ChainReaction{i}Damage,Amount', 5) for i in range(2, 6)])
    upgrade('Doom', [('Effect,AP_ApocalypseDamage,Amount', 200)])
    upgrade('Wild', [('Behavior,AP_WildMutation,Duration', 5)])
    upgrade('Banes', [('Abil,AP_SpawnBanelings,Range[0]', 3),
                      ('Abil,AP_SpawnBanelings,Cost[0].Vital[Energy]', 10, 'Subtract'),
                      ('Abil,AP_SpawnBanelings,Cost[0].Cooldown.TimeUse', 5, 'Subtract')])
    upgrade('Mend', [('Effect,AP_PrimalHealBig,VitalArray[Life].Change', 50)])
    # Update both the campaign face and the training overlay, only for the owner.
    # The stock ability derives its effect from its ID. An upgrade to the
    # implicit effect link is ignored in-game. Route explicitly per caster.
    val(sub(doc, 'CAbilEffectTarget', id='AP_K5DropPods'), 'Effect', 'KtPodRoute', index='0')
    check = define('RequirementCountUpgrade', 'Pod')
    val(check, 'Flags', 0, index='TechTreeCheat')
    sub(check, 'Count', Link='KtPod', State='CompleteOnly')
    sub(define('Requirement', 'Pod'), 'NodeArray', index='Use', Link='KtPod')
    rule = define('ValidatorPlayerRequirement', 'Pod')
    sub(rule, 'WhichPlayer', Value='Caster')
    val(rule, 'Find', 1)
    val(rule, 'Value', 'KtPod')
    route = define('EffectSwitch', 'PodRoute')
    sub(route, 'CaseArray', Validator='KtPod', Effect='KtPod')
    val(route, 'CaseDefault', 'AP_K5DropPods')
    val(route, 'TargetLocationType', 'Point')
    upgrade('Pod', [('Button,AP_K5DropPods,Tooltip', 'Button/Tooltip/KtPod', 'Set'),
                    ('Button,HTKFace6N5,Tooltip', 'Button/Tooltip/KtPod', 'Set')])
    upgrade('Leviathan', [('Button,AP_K5Leviathan,Tooltip', 'Button/Tooltip/KtLeviathan', 'Set'),
                          ('Button,HTKFace5N4,Tooltip', 'Button/Tooltip/KtLeviathan', 'Set')])
    for n in (1, 2):
        upgrade(f'Creep{n}', [(f'Behavior,AP_makeCreep{size}{variant},Period', round(1 / (1+n*0.5), 5), 'Multiply')
                             for size in ('4x4', '8x6') for variant in ('', 'Enhanced')])
    basic = ('AP_PrimalSlash', 'AP_MindBolt', 'AP_PrimalHeal', 'AP_PsionicLift', 'AP_WildMutation', 'AP_SpawnBanelings')
    upgrade('Mind', [(f'Abil,{a},Cost[0].Cooldown.TimeUse', '0.8', 'Multiply') for a in basic + tuple(f'HTK{i}' for i in range(13, 23)) if a != 'HTK14'])
    for n in range(1, 4):
        upgrade(f'Bones{n}', [('Effect,AP_ChainReaction1Damage,Amount', 4*n)])
        upgrade(f'Regen{n}', [(f'Unit,{hero},EnergyRegenRate', round(1+.15*n, 2), 'Multiply') for hero in HEROES])
    upgrade('Tough', [(f'Unit,{hero},LifeRegenRate', 3, 'Multiply') for hero in HEROES])

    # Directly owned buffs survive form changes. Additional ranks use separate ids.
    for n in range(1, 4):
        buff(f'Fast{n}', AdditiveMoveSpeedFactor=f'{.06*n:.2f}')
        val(sub(buff(f'Energy{n}'), 'Modification'), 'VitalMaxArray', 25*n, index='Energy')
        val(sub(buff(f'Brood{n}'), 'Modification'), 'VitalMaxFractionArray', f'{.04*n:.2f}', index='Life')
        val(sub(buff(f'Grow{n}'), 'Modification'), 'RateMultiplierArray', f'{1+.08*n:.2f}', index='Progress')
        buff(f'Armor{n}', LifeArmorBonus=str(n))
        val(sub(buff(f'Heal{n}'), 'Modification'), 'VitalRegenArray', 2*n, index='Life')
    for n in (1, 2):
        buff(f'Shred{n}', 5, LifeArmorBonus=str(-n))
        buff(f'Resonate{n}', 1.25, AttackSpeedMultiplier=f'{1+.08*n:.2f}')
        response(buff(f'Adapt{n}', 4), f'{1-.10*n:.2f}')
        biomass = buff(f'Biomass{n}')
        val(biomass, 'MaxStackCount', 50)
        val(biomass, 'MaxStackCountPerCaster', 50)
        val(sub(biomass, 'Modification'), 'VitalMaxArray', 20*n, index='Life')
    for i in range(1, 10):
        node = buff(f'Perfect{i}')
        response(node, f'{1-.03*i:.2f}')
    for link, frac in [('Spell1', '.1'), ('Spell2', '.2'), ('MindForm', '.3')]:
        mod = sub(buff(link), 'Modification')
        for kind in ('Spell', 'Splash'):
            val(mod, 'DamageDealtFraction', frac, index=kind)
        if link == 'MindForm':
            val(mod, 'VitalMaxArray', 200, index='Energy')
    mod = sub(buff('Primal'), 'Modification')
    val(mod, 'VitalMaxFractionArray', '0.4', index='Life')
    for kind in ('Melee', 'Ranged'):
        val(mod, 'DamageDealtFraction', '0.3', index=kind)
    val(sub(buff('Empress'), 'Modification'), 'VitalMaxFractionArray', '0.15', index='Life')
    val(sub(buff('Void'), 'Modification'), 'VitalMaxArray', 300, index='Shields')
    val(sub(buff('Tough'), 'Modification'), 'VitalMaxArray', 200, index='Life')
    val(sub(buff('Shell'), 'Modification'), 'VitalMaxArray', 200, index='Shields')
    buff('Speed', 3, AdditiveMoveSpeedFactor='0.25')
    buff('Blade', 20, AdditiveAttackSpeedFactor='0.35')
    buff('Rage', 8, AdditiveAttackSpeedFactor='0.50')
    flee = buff('Flee', 3, MoveSpeedMultiplier='0.8')
    val(flee.find('Modification'), 'StateFlags', 1, index='SuppressAttack')
    response(buff('Roar', 8, AttackSpeedMultiplier='1.4'), '0.65')
    mod = sub(buff('Hiveborn'), 'Modification')
    val(mod, 'VitalMaxFractionArray', '0.25', index='Life')
    for kind in ('Melee', 'Ranged'):
        val(mod, 'DamageDealtFraction', '0.2', index=kind)
    # A separate barrier cannot consume the carapace or permanent void shields.
    response(buff('Veil', 12), 0, ModifyLimit='300', ModifyMinimumDamage='1', Exhausted='KtBreakVeil')
    remove = define('EffectRemoveBehavior', 'BreakVeil')
    sub(remove, 'WhichUnit', Value='Source')
    val(remove, 'BehaviorLink', 'KtVeil')
    val(remove, 'Count', 1)
    buff('Free')
    buff('Echo')
    buff('Raised')
    response(buff('Molt', 6), 0, ModifyLimit='300')
    response(buff('Renew', 4), '0.75')
    response(buff('Crushed', 3), '1.5')
    response(buff('Pinned', 3), '1.25')
    response(buff('Guard'), 0, Fatal='1', Handled='KtProtect', ModifyMinimumDamage='0')
    val(define('EffectApplyBehavior', 'Protect'), 'Behavior', 'KtStasis')
    mod = sub(buff('Stasis', 8), 'Modification')
    for flag in ('Stun', 'Invulnerable'):
        val(mod, 'StateFlags', 1, index=flag)
    for link, model in [('Blade', 'AP_K5KerriganFuryBuff'), ('Stasis', 'Egg'),
                        ('Roar', 'AP_K5KerriganFuryBuff'), ('Veil', 'AP_Nova_Blink_Shield')]:
        actor = define('ActorModel', link + 'Glow', parent='ModelAddition')
        val(actor, 'Model', model)
        sub(actor, 'On', Terms=f'Behavior.Kt{link}.On', Send='Create')
        sub(actor, 'On', Terms=f'Behavior.Kt{link}.Off', Send='Destroy')
        sub(actor, 'On', Terms='UnitDeath', Send='Destroy')
        sub(actor, 'HostSiteOps', Ops='SOpAttachCenter' if link == 'Veil' else 'SOpAttachOrigin')
        if link == 'Stasis':
            sub(actor, 'On', Terms='ActorCreation', Send='SetScale 1.6,1.6,1.6')


    val(define('EffectDamage', 'Strike'), 'Kind', 'Spell')
    flare('Burst', 'AP_MindBoltImpact', 'AP_Kerrigan_KineticBlast_AttackImpact', 1.6)
    flare('Sparks', 'AP_MindBoltImpact', scale=.9)
    flare('Cut', 'AP_PrimalSlashModel', 'AP_Spell_LeapingStrike_Impact', 1.6)
    flare('Storm', 'AP_PsionicLiftImpact', 'AP_Kerrigan_CrushingGrip_Impact', 2)
    flare('Light', 'AP_K5KerriganLevelUp', 'AP_KerriganLevelUpSound')
    flare('HealFX', 'AP_PrimalHealImpactModel', 'AP_Spell_Mend_Launch')
    flare('Arrival', 'AP_ZergDropPod', 'AP_ZergDropPod_Drop', 1.25)
    flare('Emerge', 'AP_SwarmHostDeepBurrow', 'AP_Spell_DeepTunnel_Unburrow', 1.35)
    flare('Rift', 'AP_KerriganApocalypseExplosion', 'AP_KerriganApocalypseExplodeSound', .55)
    # No food, no second-generation resurrection. Use package-local actors and sounds.
    for tag, duration in [('BroodLife', 30), ('PodLife', 60)]:
        node = buff(tag, duration)
        mod = sub(node, 'Modification')
        for flag in ('Summoned', 'SuppressFoodUsed'):
            val(mod, 'StateFlags', 1, index=flag)
        val(node, 'ExpireEffect', 'TimedLifeFate')
        val(define('EffectApplyBehavior', tag), 'Behavior', 'Kt' + tag)
    pod = define('EffectSet', 'PodOpen')
    for link, count in [('AP_MercZergling', 20), ('AP_HunterKiller', 5), ('AP_Ultralisk', 3)]:
        unit = define('EffectCreateUnit', 'Send' + link)
        sub(unit, 'WhichLocation', Value='TargetPoint')
        sub(unit, 'SpawnOwner', Value='Creator')
        for flag in ('ProvideFood', 'UseFood'):
            val(unit, 'CreateFlags', 0, index=flag)
        val(unit, 'SpawnEffect', 'KtPodLife')
        val(unit, 'SpawnUnit', link)
        val(unit, 'SpawnCount', count)
        val(unit, 'SpawnRange', 6)
        val(pod, 'EffectArray', 'KtSend' + link)
    delivery = define('EffectCreatePersistent', 'Pod')
    sub(delivery, 'WhichLocation', Value='TargetPoint')
    val(delivery, 'InitialEffect', 'KtArrival')
    val(delivery, 'ExpireDelay', '1.5')
    val(delivery, 'FinalEffect', 'KtPodOpen')

    nest = define('Unit', 'Nest')
    for field, value in [('Name', 'Unit/Name/KtNest'), ('Description', 'Unit/Description/KtNest'),
                         ('Race', 'Zerg'), ('LifeMax', 750), ('LifeStart', 750), ('Radius', 1)]:
        val(nest, field, value)
    val(nest, 'Attributes', 1, index='Biological')
    val(nest, 'FlagArray', 1, index='Uncommandable')
    val(nest, 'PlaneArray', 1, index='Ground')
    sub(nest, 'BehaviorArray', Link='KtBroodLife')
    sub(nest, 'BehaviorArray', Link='AP_makeCreep2x2Overlord')
    actor = define('ActorUnit', 'Nest', parent='GenericUnitStandard', unitName='KtNest')
    val(actor, 'Model', 'Hatchery')
    sub(actor, 'On', Terms='ActorCreation', Send='SetScale 0.52,0.52,0.52')

    # Append to the native macro. The two Kerrigan models use different cast
    # animations, just as they do for Kinetic Blast and Wild Mutation.
    spells = sub(doc, 'CActorEventMacro', id='AP_KerriganSpells')
    for condition, animation in (('ValidatePlayer', 'AnimPlay Spell Stand,Work'),
                                 ('!ValidatePlayer', '$Spell')):
        sub(spells, 'On', Terms=f'Abil.KtPower.SourceCastStart; {condition} AP_HaveKerriganInfestedCosmetic',
            Send=animation)

    # Move the caster on the campaign jump arc without firing Leaping Strike's
    # damage, cooldown reset or bonus talent effects.
    jump = define('EffectLaunchMissile', 'Pounce')
    sub(jump, 'LaunchLocation', Value='CasterUnit')
    sub(jump, 'ImpactLocation', Value='TargetUnitOrPoint')
    val(jump, 'Flags', 1, index='2D')
    val(jump, 'Flags', 1, index='Placement')
    val(jump, 'PlacementRange', 1)
    sub(jump, 'Movers', Link='AP_PrimalSlashUpgradedMover')
    val(jump, 'DeathType', 'Unknown')
    sub(spells, 'On', Terms='Effect.KtPounce.Start; At Caster',
        Send='AnimBracketStart Jump Jump,Start Jump Jump,End ClosingFull,ContentPlayOnce 1.500000 AsTimeScale')
    sub(spells, 'On', Terms='Effect.KtPounce.Stop; At Caster', Send='AnimBracketStop Jump')
    sub(sub(doc, 'CActorSound', id='AP_PrimalSlashJumpSound'), 'On',
        Terms='Effect.KtPounce.Start', Send='Create')

    # The AP chain creates its own impact sites. Resolve the last two beams
    # against those sites and the fifth target against the fourth AP delay.
    for bounce in (4, 5):
        action = sub(doc, 'CActorAction', id=f'AP_ChainReaction{bounce}Attack')
        sub(action, 'LaunchRequest', Subject=f'AP_ChainReaction{bounce-1}ImpactSite', Actor='Find')
    search = sub(doc, 'CEffectEnumArea', id='AP_ChainReaction4SearchForNewTarget')
    sub(search, 'ImpactLocation', Effect='AP_ChainReaction4Delay', Value='TargetPoint')

    # Keep the three existing manual buttons intact, add one form command and no new page.
    menu = sub(doc, 'CRequirementOr', id='HTManualNextK')
    ability = define('AbilEffectTarget', 'Power')
    val(ability, 'Effect', 'HTPoint', index='0')
    val(ability, 'Arc', 360)
    val(ability, 'Range', 10)
    val(ability, 'Flags', 1, index='RequireTargetVision')
    val(ability, 'CursorEffect', 'KtRadius', index='0')
    sub(sub(ability, 'Cost'), 'Cooldown', TimeUse='75', Link='KtPower')
    sub(ability, 'CmdButtonArray', index='Execute', DefaultButtonFace='KtForm1')
    define('ActorRange', 'Range', parent='RangeAbil', abil='KtPower')
    define('ActorSplat', 'Cursor', parent='ZergCursorSplat', abil='KtPower')
    sub(define('EffectEnumArea', 'Radius'), 'AreaArray', Radius='4', Effect='HTMarker')
    for i, (_, _, art) in enumerate(FORMS, 1):
        face = f'Form{i}'
        link = 'Kt' + face
        # Only the void form has a five-cell blast. Keep the common aim preview
        # at four for every other form and apply the change to its caster only.
        upgrade(face, [('Effect,KtRadius,AreaArray[0].Radius', 5, 'Set')] if i == 4 else [])
        req = define('RequirementCountUpgrade', face)
        val(req, 'Flags', 0, index='TechTreeCheat')
        sub(req, 'Count', Link=link, State='CompleteOnly')
        sub(define('Requirement', face), 'NodeArray', index='Show', Link=link)
        val(menu, 'OperandArray', link, index=str(i+2))
        btn = define('Button', face)
        val(btn, 'Icon', icon(art))
        for field in ('Name', 'Tooltip', 'Hotkey'):
            val(btn, field, f'Button/{field}/{link}')
    ET.indent(doc)
    return ET.tostring(doc, encoding='unicode') + '\n'


if __name__ == '__main__':
    Path(__file__).with_name('SpireKerriganTalents.xml').write_text(catalog(), encoding='utf8', newline='\n')
