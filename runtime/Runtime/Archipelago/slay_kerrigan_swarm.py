"""Native, scoped buffs and localization for the Leviathan combat package."""
from pathlib import Path

_NOTICES = {
    "March": "帝国远征军已抵达战场。拦截运输舰可以削减增援。",
    "Retaliate": "帝国派遣了报复部队！",
    "Mark": "帝国斩首行动！皇家卫队将在8秒后空投至标记区域。",
    "Ghost": "发现幽灵！在核弹落下之前击杀引导者。",
    "Abort": "引导已中断，核聚变打击取消。",
    "Fleet": "帝国旗舰已进入星球轨道！",
    "Hero": "帝国指挥官阵亡，下一次远征推迟30秒。",
    "Leviathan": "孵化利维坦",
    "LeviActive": "利维坦",
    "LeviRebirth": "利维坦重生",
    "LeviPrice": '<c val="78CCFF">400矿</c>  <c val="9EEA83">250气</c>',
    "Escort": "护卫增援",
    "EscortWait": "等待空位",
    "Help": '<c val="FFDC92">孵化利维坦</c><n/><c val="78CCFF">400矿</c>  <c val="9EEA83">250气</c><n/>在主巢旁孵化一只永久存在的利维坦。与凯瑞甘的召唤共享1只上限。',
    "Cost": "晶体矿或高能瓦斯不足。",
    "Nydus": "纳可图尔已完成第一座虫道网络并返还费用。",
}
_NOTICES_EN = {
    "March": "The Dominion expedition has arrived. Intercept the transports to thin out their forces.",
    "Retaliate": "The Dominion has launched a retaliatory strike!",
    "Mark": "Kerrigan is being targeted! The Royal Guard will drop into the marked area in 8 seconds.",
    "Ghost": "Ghost detected! Kill the Ghost before the nuke lands.",
    "Abort": "Targeting interrupted. Nuclear strike averted.",
    "Fleet": "The Dominion flagship has entered orbit!",
    "Hero": "Dominion commander slain. The next expedition is delayed by 30 seconds.",
    "Leviathan": "Hatch Leviathan",
    "LeviActive": "Leviathan",
    "LeviRebirth": "Reviving",
    "LeviPrice": '<c val="78CCFF">400 M</c>  <c val="9EEA83">250 G</c>',
    "Escort": "Escorts",
    "EscortWait": "At capacity",
    "Help": '<c val="FFDC92">Hatch Leviathan</c><n/><c val="78CCFF">400 Minerals</c>  <c val="9EEA83">250 Vespene Gas</c><n/>Hatches a permanent Leviathan near your main base. Shares a limit of 1 with Kerrigan’s summon.',
    "Cost": "Not enough minerals or vespene gas.",
    "Nydus": "Naktul has completed your first Nydus Network and refunded its cost.",
}
_BUFFS = {
    "Rush": ("扎加拉的突袭", "增援部队移动速度提高20%。"),
    "Execution": ("掠食器官", "对生命值低于30%的目标造成的伤害提高15%。"),
    "Legion": ("感染军团", "按编制循环出击，军团扩编后每批最多6队（30人口）。由电脑控制，不占玩家人口，最多存活90秒。"),
    "LegionGuard": ("感染甲壳", "刚刚部署，受到的伤害降低20%，持续10秒。"),
    "LegionMatrix": ("感染母体", "感染军团最大生命和伤害提高15%。"),
    "Will1": ("侵略虫群", "攻击速度和移动速度提高10%。"),
    "Will2": ("再生修补", "每秒恢复1点生命，护甲提高1点。"),
    "Will3": ("天空领主", "空中单位伤害和移动速度提高20%。"),
    "Will4": ("守护巢群", "防御建筑每秒恢复5点生命，射程提高2。"),
    "Will5": ("疯狂孵化", "生产速度提高30%。主巢每30秒额外孵化1只幼虫，附近已有18只幼虫时暂停。"),
    "Will6": ("灵能共鸣", "能量恢复速度提高50%。"),
    "Giant": ("巨型化", "巨型单位最大生命提高20%。"),
    "Stasis": ("生化停滞", "无法行动，持续3秒。"),
    "LeviathanBase": ("克里莎的庇护", "最大生命提高20%，每秒额外恢复3点生命。"),
    "Leviathan": ("利维坦之母", "最大生命提高40%，每秒额外恢复5点生命。"),
    "Brood": ("虫群援军", "临时援军，由电脑控制，不占用人口，最多存活75秒。"),
    "Captain": ("帝国远征军指挥官", "最大生命提高50%，伤害提高15%。击杀该指挥官可使下一次远征推迟30秒。"),
    "Tunnel": ("地下帝国", "最大生命提高50%。"),
}
_BUFFS_EN = {
    "Rush": ("Zagara’s Rush", "Reinforcements move 20% faster."),
    "Execution": ("Predatory Organs", "Deal 15% more damage against targets below 30% life."),
    "Legion": ("Infested Legion", "Up to 6 squads (30 supply) deploy in rotation at full strength. Computer-controlled, cost no supply and last up to 90 seconds."),
    "LegionGuard": ("Infested Plating", "Reduces damage taken by 20% for 10 seconds after deployment."),
    "LegionMatrix": ("Infestation Matrix", "Increases maximum life and damage of the Infested Legion by 15%."),
    "Will1": ("Aggressive Swarm", "Attack and movement speeds increased by 10%."),
    "Will2": ("Regeneration", "Regenerates 1 life per second and gains 1 armor."),
    "Will3": ("Sky Lords", "Air units gain 20% damage and movement speed."),
    "Will4": ("Brood Defense", "Defensive structures regenerate 5 life per second and gain 2 range."),
    "Will5": ("Hatching Frenzy", "Production speed increased by 30%. Your main base spawns 1 extra Larva every 30 seconds until there are 18 nearby."),
    "Will6": ("Psionic Resonance", "Energy regeneration increased by 50%."),
    "Giant": ("Gigantism", "Massive units gain 20% maximum life."),
    "Stasis": ("Biological Stasis", "Stunned for 3 seconds."),
    "LeviathanBase": ("Broodmother’s Protection", "Maximum life increased by 20%. Regenerates 3 additional life per second."),
    "Leviathan": ("Mother of Leviathans", "Maximum life increased by 40%. Regenerates 5 additional life per second."),
    "Brood": ("Swarm Reinforcements", "Computer-controlled reinforcements. Cost no supply and last up to 75 seconds."),
    "Captain": ("Dominion Expedition Commander", "Gains 50% maximum life and 15% damage. Killing the commander delays the next expedition by 30 seconds."),
    "Tunnel": ("Underground Empire", "Maximum life increased by 50%."),
}
_ICONS = {
    "Rush": "btn-upgrade-zerg-hotsmetabolicboost",
    "Execution": "btn-ability-zerg-frenzy",
    "Legion": "btn-unit-zerg-infestedmarine",
    "LegionGuard": "btn-ability-kerrigan-wildmutation",
    "LegionMatrix": "btn-ability-zerg-infestation",
    "Will1": "btn-ability-kerrigan-fury",
    "Will2": "btn-ability-zerg-transfusion-color",
    "Will3": "btn-unit-zerg-mutalisk",
    "Will4": "btn-building-zerg-spinecrawler",
    "Will5": "btn-unit-zerg-larva",
    "Will6": "btn-ability-kerrigan-kineticblast",
    "Giant": "btn-upgrade-zerg-chitinousplating",
    "Stasis": "btn-ability-zerg-debilitatingbile",
    "LeviathanBase": "btn-unit-zerg-leviathan",
    "Leviathan": "btn-unit-zerg-leviathan",
    "Brood": "btn-ability-kerrigan-wildmutation",
    "Captain": "btn-unit-terran-marine-mengsk",
    "Tunnel": "btn-building-zerg-nydusworm",
}


def strings(locale="zhCN"):
    notices, buffs, queen = {
        "zhCN": (_NOTICES, _BUFFS, "瑞罗斯"),
        "enUS": (_NOTICES_EN, _BUFFS_EN, "Ryloth"),
    }[locale]
    values = {"Slay/Kh/" + k: v for k, v in notices.items()}
    for name, (title, tooltip) in buffs.items():
        values["Behavior/Name/Kh" + name] = title
        values["Behavior/Tooltip/Kh" + name] = tooltip
        if name.startswith("Will"):
            values["Slay/Kh/" + name] = f"{queen} · {title}"
    from slay_kerrigan_field import strings as field_strings
    return values | field_strings(locale)


def catalog():
    """Build the standalone overlay, without touching the shared unit catalog."""
    result = ['<?xml version="1.0" encoding="utf-8"?>', "<Catalog>"]
    def buff(name, attrs="", body="", extra="", cap=1, parent=""):
        base = f' parent="{parent}"' if parent else ""
        result.append(f'  <CBehaviorBuff id="Kh{name}"{base}>')
        result.append(f'    <MaxStackCount value="{cap}"/><MaxStackCountPerCaster value="{cap}"/>')
        if name in _BUFFS:
            result.append(f'    <Name value="Behavior/Name/Kh{name}"/><Tooltip value="Behavior/Tooltip/Kh{name}"/>')
            result.append(fr'    <InfoIcon value="Assets\Textures\SpireCards\{_ICONS[name]}.dds"/>')
        else:
            result.append('    <InfoFlags index="Hidden" value="1"/>')
        if attrs or body:
            result.append(f'    <Modification {attrs}>{body}</Modification>')
        if extra:
            result.append("    " + extra)
        result.append('  </CBehaviorBuff>')
    def damage(amount):
        return ''.join(f'<DamageDealtFraction index="{kind}" value="{amount}"/>' for kind in ("Melee","Ranged","Splash","Spell"))
    def regen(vital, value):
        return f'<VitalRegenArray index="{vital}" value="{value}"/>'
    def hp(value):
        return f'<VitalMaxFractionArray index="Life" value="{value}"/>'
    def train(value):
        return f'<RateMultiplierArray index="Progress" value="{value}"/>'
    buff("Will1", 'AdditiveAttackSpeedFactor="0.1" AdditiveMoveSpeedFactor="0.1"')
    buff("Will2", 'LifeArmorBonus="1"', regen("Life", 1))
    buff("Will3", 'MoveSpeedMultiplier="1.2"', damage(0.2))
    buff("Will4", 'WeaponRange="2"', regen("Life", 5))
    buff("Will5", body=train(1.3))
    buff("Will6", body='<VitalRegenFractionArray index="Energy" value="0.5"/>')
    buff("Overlord", body=train(1.1))
    buff("Ground", 'AdditiveMoveSpeedFactor="0.08"')
    buff("Sky", 'MoveSpeedMultiplier="1.15"')
    buff("Composite", 'LifeArmorBonus="1"')
    buff("Burrow", body=regen("Life", 5))
    buff("Creep", 'AttackSpeedMultiplier="1.1"')
    buff("Giant", body=hp(0.2))
    buff("Symbiosis", body=regen("Life", 1))
    buff("Energy", body='<VitalRegenFractionArray index="Energy" value="0.2"/>')
    buff("Ruins", body='<VitalRegenFractionArray index="Energy" value="0.10"/>', cap=4)
    buff("Ice", 'AdditiveMoveSpeedFactor="0.03"', cap=4)
    buff("Lava", body=damage(0.03), cap=4)
    buff("Primal", body=hp(0.03), cap=4)
    buff("Tunnel", body=hp(0.5))
    buff("LeviathanBase", body=hp(0.2) + regen("Life",3))
    buff("Leviathan", body=hp(0.4) + regen("Life",5))
    buff("Legion", extra='<Duration value="90"/>', parent="TimedLife")
    buff("LegionHealth", body=hp(0.10))
    buff("LegionSpeed", 'AttackSpeedMultiplier="1.10"')
    buff("LegionGuard", extra='<Duration value="10"/><DamageResponse Location="Defender" Chance="1" ModifyFraction="0.8"/>')
    buff("LegionMatrix", body=hp(0.15) + damage(0.15))
    buff("Brood", extra='<Duration value="75"/>', parent="TimedLife")
    buff("Captain", body=hp(0.5) + damage(0.15))
    buff("Rush", 'MoveSpeedMultiplier="1.2"')
    buff("Stasis", body='<StateFlags index="Stun" value="1"/>', extra='<Duration value="3"/>')
    result.append('  <CValidatorUnitCompareVital id="KhTargetLow"><WhichUnit Value="Target"/><Compare value="LT"/><Type value="Fraction"/><Vital value="Life"/><Value value="0.3"/></CValidatorUnitCompareVital>')
    buff("Execution", extra='<DamageResponse Location="Attacker" Chance="1" ModifyFraction="1.15"><ValidatorArray value="KhTargetLow"/></DamageResponse>')
    kinds = ["HybridBehemoth","HybridDestroyer","HybridDominator","HybridDominatorVoid","HybridNemesis","HybridReaver"]
    for k in kinds:
        result.append(f'  <CValidatorUnitType id="Kh{k}"><WhichUnit Value="Source"/><Value value="{k}"/></CValidatorUnitType>')
    result.append('  <CValidatorCombine id="KhHybrid"><Type value="Or"/>' + ''.join(f'<CombineArray value="Kh{k}"/>' for k in kinds) + '</CValidatorCombine>')
    for i in range(1,13):
        buff("Void" + str(i), extra=f'<DamageResponse Location="Defender" Chance="1" ModifyFraction="{1-i*.05:.2f}"><ValidatorArray value="KhHybrid"/></DamageResponse>')
    # The AP unit already swaps to this id for Birth, then back to its combat
    # model. Its tentacle actors publish AP-prefixed scope references.
    result.extend([
        '  <CModel id="AP_LeviathanBirth" parent="OneShotSpellFX">',
        r'    <Model value="Assets\Effects\Zerg\LeviathanBirth\LeviathanBirth.m3"/>',
        '    <SelectionRadius value="3.333"/><Radius value="2"/><ShadowRadius value="3.333"/>',
        '    <Flags index="AutoUnload" value="1"/>',
        '  </CModel>',
    ])
    for suffix in "ABCD":
        tentacle = "AP_HotSLeviathanTentacle" + suffix
        result.append(f'  <CActorSite id="{tentacle}LaunchSite"><Host Subject="::scope.{tentacle}"/></CActorSite>')
    # The AP summon already owns the firing animation and missile actor. Bind
    # the launch/impact pair once, explicitly reusing that existing missile.
    result.extend([
        '  <CActorAction id="KhNiadraAcidSpines" parent="GenericAttack" effectLaunch="AP_PS_SwarmQueenAcidSpinesLaunchMissile" effectImpact="AP_PS_SwarmQueenAcidSpinesDamage">',
        '    <Missile value="AP_PS_SwarmQueenAcidSpinesMissile"/>',
        '    <LaunchAttachQuery Methods="Weapon"/>',
        '    <LaunchAssets Model="AcidSpinesAttackLaunch" Sound="AcidSpines_AttackLaunch"/>',
        '    <ImpactMap index="None" Sound="AcidSpines_AttackImpact"/>',
        '    <ShieldFlashType value="Header"/>',
        '    <ImpactPhysics Name="AcidSpinesImpact" MatchKeys="Basic" Physics="QueenAttackDeathForce"/>',
        '  </CActorAction>',
        '  <CActorModel id="KhBiostasisImpact" parent="ModelAnimationStyleOneShot">',
        '    <Model value="SquibTransfusion"/><Host Subject="_Unit"/><HostSiteOps Ops="SOpAttachCenter"/>',
        '    <On Terms="Behavior.KhStasis.On" Send="Create"/><On Terms="ActorCreation" Send="TimerSet 3 End"/>',
        '    <On Terms="TimerExpired; TimerName End" Send="Destroy"/><On Terms="UnitDeath" Send="Destroy"/>',
        '  </CActorModel>',
        __import__('slay_kerrigan_field').catalog(),
        '</Catalog>',
    ])
    return '\n'.join(result) + '\n'


if __name__ == "__main__":
    Path(__file__).with_name('SpireKerriganSwarm.xml').write_text(catalog(), encoding='utf-8', newline='\n')
