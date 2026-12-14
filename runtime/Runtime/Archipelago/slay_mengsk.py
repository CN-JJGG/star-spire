"""Mengsk's supply track and independently packaged Iron Nest native feature."""
from functools import lru_cache
from pathlib import Path
import json, shutil
RELIC='commander_mandate_seal'
TRACK='Imperial Army'
UNLOCK='PROGRESSION::iron_nest_unlock'
RANGE='PROGRESSION::iron_nest_range'
CATEGORY='Iron Nest Command Post'
GUARD='PROGRESSION::iron_nest_guard'
SALVAGE='PROGRESSION::iron_nest_salvage'
from slay_imperial import EXTRA as IMPERIAL_EXTRA, EXTRA_EN as IMPERIAL_EN, EARTH
SUPPLY_BUNKER = 'PROGRESSION::imperial_supply_bunker'
ORBITAL_BUNKER = 'PROGRESSION::imperial_orbital_bunker'
BUNKER_FORTIFICATION = 'PROGRESSION::imperial_bunker_fortification'
BUNKER_FIREPOWER = 'PROGRESSION::imperial_bunker_firepower'
BUNKER_UPGRADES = (ORBITAL_BUNKER, BUNKER_FORTIFICATION, BUNKER_FIREPOWER)
BUNKER_ITEMS = (SUPPLY_BUNKER, *BUNKER_UPGRADES)
EXTRA = {**IMPERIAL_EXTRA,
 SUPPLY_BUNKER: ('Imperial Supply Bunker', '帝国补给地堡', 3, 1, 150, 'btn-building-terran-supplybunkermengsk', '建造地堡或使用紧急征召时，部署一座补给地堡。提供12点补给和6格驻军空间，继承地堡升级。'),
 ORBITAL_BUNKER: ('Orbital Supply Bunkers', '轨道补给地堡', 3, 1, 150, 'btn-upgrade-mengsk-engineeringbay-orbitaldrop', '建造补给地堡时从轨道部署，3秒后完成，仍消耗150晶体矿。'),
 BUNKER_FORTIFICATION: ('Supply Bunker Fortification Plan', '强化防御工事计划（补给地堡）', 3, 1, 150, 'btn-upgrade-mengsk-engineeringbay-neosteelfortifiedarmor', '补给地堡护甲增加2，每秒恢复3点生命值，在战斗中也生效。'),
 BUNKER_FIREPOWER: ('Supply Bunker Firepower Plan', '强化防御火力计划（补给地堡）', 3, 1, 150, 'btn-upgrade-mengsk-engineeringbay-dominionweaponslevel0', '补给地堡内驻军和尖牙炮塔的射程额外增加1。可与射弹加速器叠加。'),
}
TROOPER_ORBITAL_DROP = 'PROGRESSION::trooper_orbital_drop'
EXTRA[TROOPER_ORBITAL_DROP] = (
 'Trooper Orbital Drop Pods', '冲锋队轨道空投', 3, 1, 150,
 'btn-upgrade-mengsk-engineeringbay-orbitaldrop',
 '新训练的帝国冲锋队从轨道空投至生产建筑的集结点。未设集结点或落点不合法时，在生产建筑旁降落。',
)
EXTRA_EN = {**IMPERIAL_EN,
 SUPPLY_BUNKER: 'Replaces built and air-dropped Bunkers with Supply Bunkers. Each provides 12 supply and holds 6 cargo slots. Existing Bunker upgrades also apply.',
 ORBITAL_BUNKER: 'Deploys Supply Bunkers from orbit in 3 seconds. Costs 150 minerals.',
 BUNKER_FORTIFICATION: 'Supply Bunkers gain 2 armor and regenerate 3 life per second, including during combat.',
 BUNKER_FIREPOWER: 'Garrisoned units and Shrike Turrets gain 1 additional range. Stacks with Projectile Accelerators.',
}
EXTRA_EN[TROOPER_ORBITAL_DROP] = 'Newly trained Dominion Troopers deploy by drop pod at their producer’s rally point. Without a valid rally point, they land next to the producer.'
_requisition = 'PROGRESSION::iron_nest_requisition'
EXTRA[_requisition] = (*EXTRA[_requisition][:6], EXTRA[_requisition][6].replace('普通地堡', '地堡（解锁后为补给地堡）'))
EXTRA_EN[_requisition] = EXTRA_EN[_requisition].replace('a normal Bunker', 'a Bunker (a Supply Bunker once unlocked)')
ITEMS=(UNLOCK,RANGE,GUARD,SALVAGE,*EXTRA)
SHARED=frozenset(('Orbital Strike (Barracks)',))
UNITS=frozenset(('Imperial Witness',EARTH,'Dominion Trooper','Aegis Guard',"Emperor's Shadow",'Shock Division','Blackhammer','Pride of Augustgrad','Sky Fury'))
@lru_cache(maxsize=8192)
def specialty(s,name):
 if name in ITEMS:return True
 if name in SHARED:return False
 item=s._item_table().get(name)
 if (name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS or name in s.REDUNDANT_BASIC_STAT_UPGRADE_ITEMS
     or s._is_general_upgrade_item(name) or s._is_explicit_race_global_upgrade(name)):return False
 if s._is_mercenary_unit(name,item) or s.shop_category_for_item(name)=='Mercenaries':return False
 return name in UNITS or bool(set(s._unit_specific_parent_names(name))&UNITS)
def native_command(s,c,mid):
 from slay_gear_rules import mission_snapshot
 from slay_commanders import active
 snapshot=mission_snapshot(s,c,mid)
 enabled=any(e['name']=='relic::'+RELIC for e in snapshot.get('sources',[])) if snapshot is not None else active(s,c,RELIC)
 from slay_run_options import disabled_items
 disabled=set(disabled_items(s,c))
 unlocked=s._progression_owned(c,UNLOCK) and UNLOCK not in disabled
 count=0 if RANGE in disabled else min(5,max(0,s.purchased_count(c,RANGE)))
 if snapshot is not None:
  snapshot['iron_nest_unlock']=unlocked
  snapshot['iron_nest_range']=count
 guard=GUARD not in disabled and s.purchased_count(c,GUARD)>0
 if snapshot is not None:snapshot['iron_nest_guard']=guard
 salvage=SALVAGE not in disabled and s.purchased_count(c,SALVAGE)>0
 if snapshot is not None:snapshot['iron_nest_salvage']=salvage
 extra=[0 if name in disabled else min(spec[3],max(0,s.purchased_count(c,name))) for name,spec in EXTRA.items()]
 # Support purchases are permanent unlocks, not consumable mission receipts.
 # Reusing a preview/retry snapshot must not restore an earlier purchase level.
 if snapshot is not None:snapshot['iron_nest_support_v1']=list(extra)
 race_code={'dehaka':'ZerP','stukov':'ZerI'}.get(c.slay_config.get('commander_id'))
 return '?SlayMengsk '+str(2 if c.slay_config.get('commander_mode') and c.slay_config.get('commander_id')=='mengsk' else int(enabled or unlocked))+' '+str(count)+' '+str(int(guard))+' '+str(int(salvage))+' '+' '.join(map(str,extra[:-1]))+' '+(race_code or '-')+' '+str(extra[-1])
_LEGACY_SHARED_STRINGS = {'enUS': {'AP_ScienceVessel': 'Observer α',
          'Abil/Name/AP_PlanetaryFortress': 'Load-Unload',
          'Abil/Name/AP_TrooperMengskBuild': 'Calldown: Supply Bunker',
          'Button/Name/AP_Armory': 'Build Armory',
          'Button/Name/AP_AutomatedRefinery': 'Build Automatic Refinery',
          'Button/Name/AP_Banshee': 'Build Night Wolf',
          'Button/Name/AP_Barracks': 'Build Barracks',
          'Button/Name/AP_Battlecruiser': 'Build Pride of Augustgrad',
          'Button/Name/AP_Diamondback': 'Build Red Adder',
          'Button/Name/AP_EngineeringBay': 'Build Engineering Bay',
          'Button/Name/AP_Factory': 'Build Factory',
          'Button/Name/AP_Firebat': 'Train Prometheus Company',
          'Button/Name/AP_FusionCore': 'Build Fusion Core',
          'Button/Name/AP_Ghost': "Train Emperor's Shadow",
          'Button/Name/AP_GhostAcademy': 'Build Royal Academy',
          'Button/Name/AP_Goliath': 'Build Bulwark Company',
          'Button/Name/AP_HERC': 'Train Demolisher',
          'Button/Name/AP_Hellion': 'Build Pyre Vanguard',
          'Button/Name/AP_Marauder': 'Train Aegis Guard',
          'Button/Name/AP_Marine': 'Train Son of Korhal',
          'Button/Name/AP_Medic': 'Train Field-Response Team Theta',
          'Button/Name/AP_Medivac': 'Build Imperial Intercessor',
          'Button/Name/AP_MissileTurret': 'Build Missile Turret',
          'Button/Name/AP_PlanetaryFortress': 'Upgrade to Planetary Fortress',
          'Button/Name/AP_Raven': 'Build Imperial Witness',
          'Button/Name/AP_Refinery': 'Build Refinery',
          'Button/Name/AP_SCV': 'Recruit Laborer',
          'Button/Name/AP_ScienceVessel': 'Deploy Observer α',
          'Button/Name/AP_SiegeTank': 'Build Shock Division',
          'Button/Name/AP_Starport': 'Build Starport',
          'Button/Name/AP_Thor': 'Build Blackhammer',
          'Button/Name/AP_TrooperMengsk': 'Recruit Trooper',
          'Button/Name/AP_TrooperMengskBuild': 'Trooper Build',
          'Button/Name/AP_VikingMengskFighter': 'Build Sky Fury',
          'Button/Name/AP_Wraith': 'Build Winged Nightmare',
          'Button/Tooltip/AP_Armory': 'Provides upgrades for Factory and Starport units. <n/><n/><c '
                                      'val="ffff8a">Unlocks: </c><n/>- Blackhammer',
          'Button/Tooltip/AP_AutomatedRefinery': '<c val="ffff8a">Laboratory Upgrade</c>:<n>An improved '
                                                 'vespene refinery that automatically harvest vespene, '
                                                 'removing the need of Dominion Laborers.<n/><n/><c '
                                                 'val="#ColorAttackInfo">Does not require workers to harvest '
                                                 'vespene.</c>',
          'Button/Tooltip/AP_Banshee': "A Tactical strike aircraft that can cloak. Part of Mengsk's Royal "
                                       'Guard of Banshees. <n/><n/><c val="#ColorAttackInfo">Can attack '
                                       'ground.</c>',
          'Button/Tooltip/AP_Barracks': 'Royal Guard infantry training facility. <n/><n/><c '
                                        'val="ffff8a">Unlocks: </c><n/>- Sons of Korhal</c><n/>- '
                                        'Field-Response Team Theta<n/>- Royal Academy<n/>- Factory',
          'Button/Tooltip/AP_BarracksMengskFlying': 'Royal Guard infantry training facility. Must land first '
                                                    'to produce infantry.<n/><n/><c val="ffff8a">Unlocks: '
                                                    '</c><n/>- Sons of Korhal</c><n/>- Field-Response Team '
                                                    'Theta<n/>- Royal Academy<n/>- Factory',
          'Button/Tooltip/AP_Battlecruiser': 'Powerful warship that can use Yamato Cannon and Tactical Jump. '
                                             "Part of Mengsk's Royal Guard of Battlecruisers.<n/><n/><c "
                                             'val="#ColorAttackInfo">Can attack air and ground.</c>',
          'Button/Tooltip/AP_Diamondback': 'Fast hovertank with high damage output that can attack while '
                                           "moving. Part of Mengsk's Royal Guard of Diamondbacks.<n/><n/><c "
                                           'val="#ColorAttackInfo">Can attack ground.</c>',
          'Button/Tooltip/AP_EngineeringBay': 'Provides upgrades for Troopers and structures. <n/><n/><c '
                                              'val="ffff8a">Unlocks: </c><n/>- Missile Turret<n/>- '
                                              'Earthsplitter Ordinance',
          'Button/Tooltip/AP_Factory': 'Royal Guard vehicle production facility. <n/><n/><c '
                                       'val="ffff8a">Unlocks: </c><n/>- Pyre Vanguard</c><n/>- Red '
                                       'Adder</c><n/>- Maelstrom Squadron</c><n/>- Bulwark Company<n/>- '
                                       'Armory<n/>- Starport',
          'Button/Tooltip/AP_FactoryMengskFlying': 'Royal Guard vehicle production facility. Must first land '
                                                   'to produce units. <n/><n/><c val="ffff8a">Unlocks: '
                                                   '</c><n/>- Pyre Vanguard</c><n/>- Red Adder</c><n/>- '
                                                   'Maelstrom Squadron</c><n/>- Bulwark Company<n/>- '
                                                   'Armory<n/>- Starport',
          'Button/Tooltip/AP_Firebat': 'Bulky anti-infantry specialist armed with a flamethrower. Part of '
                                       "Mengsk's Royal Guard of Firebats.<n/><n/><c "
                                       'val="#ColorAttackInfo">Can attack ground.</c>',
          'Button/Tooltip/AP_FusionCore': 'Provides upgrades for Starport units. <n/><n/><c '
                                          'val="ffff8a">Unlocks: </c><n/>- Pride of Augustgrad',
          'Button/Tooltip/AP_Ghost': 'Royal Guard Specialist, expert on taking down specific targets. Can '
                                     "call down Tactical Missiles from Royal Academies. Part of Mengsk's "
                                     'Royal Guard of Ghosts.<n/><n/><c val="#ColorAttackInfo">Can attack air '
                                     'and ground.</c>',
          'Button/Tooltip/AP_GhostAcademy': 'Provides upgrades for infantry Royal Guards. Can build Tactical '
                                            "Missiles for Emeperor's Shadows.<n/><n/><c "
                                            'val="ffff8a">Unlocks:</c><n/>- Aegis Guards<n/>- Prometheus '
                                            "Company</c><n/>- Emperor's Shadow",
          'Button/Tooltip/AP_Goliath': 'Heavy fire support unit; capable of hitting both air and ground '
                                       "units simultaneously. Part of Mengsk's Royal Guard of Goliaths. "
                                       '<n/><n/><c val="#ColorAttackInfo">Can attack air and ground.</c>',
          'Button/Tooltip/AP_HERC': 'Royal Guard damage sponge, expert on tanking large amounts of damage in '
                                    'a few hits. Can use Tremor Dash to hook themselves to a different '
                                    "location at far ranges.Part of Mengsk's Royal Guard of repurposed "
                                    'HERCs.<n/><n/><c val="#ColorAttackInfo">Can attack ground.</c>',
          'Button/Tooltip/AP_Hellion': 'Fast Reconaissance unit, deals damage to a straight light. Can '
                                       "transform to close quarter combatant. Part of Mengsk's Royal Guard "
                                       'of Hellions. <n/><n/><c val="#ColorAttackInfo">Can attack '
                                       'ground.</c>',
          'Button/Tooltip/AP_Hydralisk': 'Enthralled Hydralisk. <n/><n/><c val="ffff8a">Can attack air and '
                                         'ground</c>',
          'Button/Tooltip/AP_Marauder': 'Heavy assault infantry armed with anti-armor punisher grenades. '
                                        "Part of Mengsk's Royal Guard of Marauders. <n/><n/><c "
                                        'val="#ColorAttackInfo">Can attack ground.</c>',
          'Button/Tooltip/AP_Marine': 'General purpose infantry, capable of hitting multiple units. Part of '
                                      "Mengsk's Royal Guard of Marines. <n/><n/><c "
                                      'val="#ColorAttackInfo">Can attack air and ground.</c>',
          'Button/Tooltip/AP_Medic': "Support unit, heals nearby biological units. Part of Mengsk's Royal "
                                     'Guard of Medics. <n/><n/><c val="ffff8a">Does not attack.</c>',
          'Button/Tooltip/AP_Medivac': 'Air transport for various troops. Heals nearby biological units. Can '
                                       'use Afterburners and can be upgraded with cloaking and generate '
                                       "shields. Part of Mengsk's Royal Guard of Medivacs.<n/><n/><c "
                                       'val="ffff8a">Does not attack.</c>',
          'Button/Tooltip/AP_MissileTurret': 'Anti-Air structure. <n/><n/><c val="#ColorAttackInfo">Can '
                                             'attack air.</c><n/><c val="FFE303">Detector</c>',
          'Button/Tooltip/AP_Mutalisk': 'Enthralled Mutalisk.<n/><n/><c val="ffff8a">Can attack air and '
                                        'ground.</c>',
          'Button/Tooltip/AP_PlanetaryFortress': 'Durable defensive fortress that can be garrisoned like a '
                                                 'bunker. Units inside can fire but has no range '
                                                 'bonuses.<n/> <n/>Can still train laborers and troopers, '
                                                 'but loses the ability to lift and use scans or MULES. '
                                                 '<n/>Can receive gathered resources.<n/><n/><c '
                                                 'val="ffff8a">Can attack ground.</c>',
          'Button/Tooltip/AP_Predator': 'Anti-infantry specialist that deals area damage with each '
                                        'attack.<n/><n/><c val="#ColorAttackInfo">Can attack ground '
                                        'units.</c>',
          'Button/Tooltip/AP_Raven': 'Aerial support unit. Can use Patriot Mode to indoctrinate nearby '
                                     'allies. <n/><n/><c val="FFE303">Detector</c><n/><c val="ffff8a">Does '
                                     'not attack.</c>',
          'Button/Tooltip/AP_Reaper': 'Raider that can jump up and down cliffs. Armed with multiple '
                                      'explosive weapons and uses D8 Charges against structures. Part of '
                                      "Mengsk's Royal Guard of Reapers.<n/><n/><c "
                                      'val="#ColorAttackInfo">Can attack ground units.</c>',
          'Button/Tooltip/AP_Refinery': 'Built on Vespene Geyser to harvest Vespene gas.',
          'Button/Tooltip/AP_SCV': 'Dominion Worker. Can gather resources, repair and build structures. Can '
                                   'be converted into a Trooper. <n/><n/><c val="#ColorAttackInfo">Can '
                                   'attack ground.</c>',
          'Button/Tooltip/AP_ScienceVessel': 'Elite Science Vessel Royal Guard. Aerial support unit. '
                                             'Irradiates nearby enemies and can use Nano Repair.<n/><n/><c '
                                             'val="FFE303">Detector</c><n/><c val="#ColorAttackInfo">Can '
                                             'attack ground and air.</c>',
          'Button/Tooltip/AP_SiegeTank': 'Heavy Tank. Can transform to Siege Mode to provide artillery '
                                         "support. Part of Mengsk's Royal Guard of Siege Tanks.<n/><n/><c "
                                         'val="FFFF8A">Can attack ground.</c>',
          'Button/Tooltip/AP_SiegeTankMengskSieged': 'Sieged Heavy Tank. Can transform to Tank Mode to move '
                                                     "around the battlefield. Part of Mengsk's Royal Guard "
                                                     'of Siege Tanks.<n/><n/><c val="FFFF8A">Can attack '
                                                     'ground.</c>',
          'Button/Tooltip/AP_Starport': 'Dominion and Royal Guard air units production facility.<n/><n/><c '
                                        'val="ffff8a">Unlocks: </c><n/>- Imperial Intercessor<n/>- Imperial '
                                        'Witness<n/>- Sky Fury<n/>- Winged Nightmare<n/>- Night Wolf<n/>- '
                                        'Fusion Core',
          'Button/Tooltip/AP_StarportMengskFlying': 'Dominion and Royal Guard air units production facility. '
                                                    'Must first land to produce units.<n/><n/><c '
                                                    'val="ffff8a">Unlocks: </c><n/>- Imperial '
                                                    'Intercessor<n/>- Imperial Witness<n/>- Sky Fury<n/>- '
                                                    'Winged Nightmare<n/>- Night Wolf<n/>- Fusion Core',
          'Button/Tooltip/AP_Thor': 'Heavy Assault Walker. Can transform to Overwatch Mode, covering a '
                                    "massive area with its powerful missile system. Part of Mengsk's Royal "
                                    'Guard of Thors. <n/><n/><c val="#ColorAttackInfo">Can attack air and '
                                    'ground. </c>',
          'Button/Tooltip/AP_ThorMengskSieged': "Heavy Walker that's currently immobile. Can transform to "
                                                'Walker Mode, allowing it to move again and fire enemies '
                                                "with its cannons. Part of Mengsk's Royal Guard of "
                                                'Thors.<n/><n/><c val="#ColorAttackInfo">Can attack air and '
                                                'ground.</c>',
          'Button/Tooltip/AP_TrooperMengsk': 'General purpose infantry. Can equip different weapons to fit '
                                             'in different scenarios. Can be converted to Laborer. '
                                             '<n/><n/><c val="#ColorAttackInfo">Can attack air and '
                                             'ground.</c>',
          'Button/Tooltip/AP_TrooperMengskAA': 'Specialized anti-air Trooper. Can be converted back to a '
                                               'Laborer. <n/><n/><c val="#ColorAttackInfo">Can attack air '
                                               'and ground.</c>',
          'Button/Tooltip/AP_TrooperMengskBuild': 'Build various combat structures.',
          'Button/Tooltip/AP_TrooperMengskFlamethrower': 'Specialized anti-light trooper. Can be converted '
                                                         'back to a Laborer. <n/><n/><c '
                                                         'val="#ColorAttackInfo">Can attack ground.</c>',
          'Button/Tooltip/AP_TrooperMengskImproved': 'Upgraded general purpose infantry. Can be converted '
                                                     'back to a Laborer.<n/><n/><c '
                                                     'val="#ColorAttackInfo">Can attack air and ground. </c>',
          'Button/Tooltip/AP_Ultralisk': 'Enthralled Ultralisk. <n/><c val="ffff8a">Can attack ground.</c>',
          'Button/Tooltip/AP_VikingMengskAssault': 'Durable assault mech. Can transform into fighter mode, '
                                                   "which can attack air units in. Part of Mengsk's Royal "
                                                   'Guard of Vikings.<n/><n/><c val="#ColorAttackInfo">Can '
                                                   'attack ground.</c>',
          'Button/Tooltip/AP_VikingMengskFighter': 'Durable anti-air flyer, equipped with powerful '
                                                   'anti-capital ship missiles. Can transform into Assault '
                                                   "Mode, which can attack ground units. Part of Mengsk's "
                                                   'Royal Guard of Vikings. <n/><n/><c '
                                                   'val="#ColorAttackInfo">Can attack air.</c>',
          'Button/Tooltip/AP_Wraith': "Highly mobile surgical attack flyer that's permanently cloaked and "
                                      "transfers a portion of damage taken to energy. Part of Mengsk's Royal "
                                      'Guard of Wraiths.<n/><n/><c val="ffff8a">Can attack air and '
                                      'ground.</c>',
          'Button/Tooltip/AP_Zergling': 'Enthralled Zergling. <n/><n/><c val="FFFF8A">Can attack ground.</c>',
          'Effect/Name/AP_Ghost': 'Ghost Mengsk',
          'Effect/Name/AP_TrooperMengskAA': 'Trooper Mengsk AA',
          'Effect/Name/AP_TrooperMengskFlamethrower': 'Trooper Mengsk Flamethrower Set',
          'Title/AP_ScienceVessel': 'Dominion Command Post',
          'Unit/Name/AP_ATALaserBatteryMengskLMWeapon': 'ATA Laser Battery',
          'Unit/Name/AP_ATSLaserBatteryMengskLMWeapon': '激光炮组 ATS',
          'Unit/Name/AP_Armory': 'Armory',
          'Unit/Name/AP_AutomatedRefinery': 'Automated Refinery',
          'Unit/Name/AP_Banshee': 'Night Wolf',
          'Unit/Name/AP_Banshee_BlackOpsAirstrikeFakeAttackWeapon': '火箭弹幕',
          'Unit/Name/AP_Barracks': 'Barracks',
          'Unit/Name/AP_Battlecruiser': 'Pride of Augustgrad',
          'Unit/Name/AP_BattlecruiserMengskYamato': '大和炮',
          'Unit/Name/AP_BattlecruiserMengskYamatoAoE': '大和炮（AoE）',
          'Unit/Name/AP_Diamondback': 'Red Adder',
          'Unit/Name/AP_EMPMengskWeapon': 'EMP',
          'Unit/Name/AP_EngineeringBay': 'Engineering Bay',
          'Unit/Name/AP_Factory': 'Factory',
          'Unit/Name/AP_Firebat': 'Prometheus Company',
          'Unit/Name/AP_FusionCore': 'Fusion Core',
          'Unit/Name/AP_Ghost': "Emperor's Shadow",
          'Unit/Name/AP_GhostAcademy': 'Royal Academy',
          'Unit/Name/AP_GhostMengskIrradiateWeapon': '焰能爆燃',
          'Unit/Name/AP_Goliath': 'Bulwark Company',
          'Unit/Name/AP_HERC': 'Demolisher',
          'Unit/Name/AP_Hellion': 'Pyre Vanguard',
          'Unit/Name/AP_Hydralisk': 'Enthralled Hydralisk',
          'Unit/Name/AP_MagrailMunitionMissile': 'Magrail Munitions',
          'Unit/Name/AP_Marauder': 'Aegis Guard',
          'Unit/Name/AP_Marine': 'Son of Korhal',
          'Unit/Name/AP_Medic': 'Field Response Team Theta',
          'Unit/Name/AP_Medivac': 'Imperial Intercessor',
          'Unit/Name/AP_MissileTurret': 'Missile Turret',
          'Unit/Name/AP_Mutalisk': 'Enthralled Mutalisk',
          'Unit/Name/AP_Nuke': 'Tactical Missile',
          'Unit/Name/AP_PlanetaryFortress': 'Planetary Fortress',
          'Unit/Name/AP_Predator': 'Fenrir',
          'Unit/Name/AP_PunisherGrenadesMengskLMWeapon': '惩罚者榴弹',
          'Unit/Name/AP_Raven': 'Imperial Witness',
          'Unit/Name/AP_Reaper': 'Death Head',
          'Unit/Name/AP_Refinery': 'Refinery',
          'Unit/Name/AP_SCV': 'Dominion Laborer',
          'Unit/Name/AP_ScienceVessel': 'Observer α',
          'Unit/Name/AP_SiegeTank': 'Shock Division',
          'Unit/Name/AP_SiegeTankMengskSieged': 'Shock Division',
          'Unit/Name/AP_Starport': 'Starport',
          'Unit/Name/AP_Thor': 'Blackhammer',
          'Unit/Name/AP_ThorMengskSiegedWeapon': 'Hellfire Barrage',
          'Unit/Name/AP_TrooperMengsk': 'Dominion Trooper',
          'Unit/Name/AP_TrooperMengskAA': 'Rocket Trooper',
          'Unit/Name/AP_TrooperMengskFlamethrower': 'Flamethrower Trooper',
          'Unit/Name/AP_TrooperMengskImproved': 'Assault Trooper',
          'Unit/Name/AP_TrooperMengskRocketAttackMissile': '冰雹',
          'Unit/Name/AP_TrooperMengskWeaponAAPickup': 'Hellstorm Launcher',
          'Unit/Name/AP_TrooperMengskWeaponFlamethrowerPickup': 'CPO-7 Salamander Flamethrower',
          'Unit/Name/AP_TrooperMengskWeaponImprovedPickup': 'B-2 Machine Gun',
          'Unit/Name/AP_Ultralisk': 'Enthralled Ultralisk',
          'Unit/Name/AP_VikingMengskFighter': 'Sky Fury',
          'Unit/Name/AP_VikingMengskFighterWeapon': '兰泽尔飞雷',
          'Unit/Name/AP_Wraith': 'Winged Nightmare',
          'Unit/Name/AP_Zergling': 'Enthralled Zergling',
          'Weapon/Name/AP_Banshee': 'Backlash Rockets',
          'Weapon/Name/AP_Diamondback': 'Thunderer Railgun',
          'Weapon/Name/AP_Firebat': 'Firestorm Flamethrower',
          'Weapon/Name/AP_Ghost': 'C-10 Canister Rifle',
          'Weapon/Name/AP_SiegeTank': '90mm Cannons',
          'Weapon/Name/AP_SiegeTankMengskSieged': 'Crucio Shockcannon',
          'Weapon/Name/AP_ThorMengskSieged': 'Hellfire Barrage',
          'Weapon/Name/AP_TrooperMengsk': 'Ferromag SMG',
          'Weapon/Name/AP_TrooperMengskFlamethrower': 'CPO-7 Salamander Flamethrower',
          'Weapon/Name/AP_TrooperMengskImproved': 'B-2 High-Cal LMG'},
 'zhCN': {'AP_ScienceVessel': '侦测器α',
          'Abil/Name/AP_PlanetaryFortress': '装载-卸载',
          'Abil/Name/AP_TrooperMengskBuild': '轨道空投：补给地堡',
          'Button/Name/AP_Armory': '建造军械库',
          'Button/Name/AP_AutomatedRefinery': '建造自动化精炼厂',
          'Button/Name/AP_Banshee': '建造夜狼中队',
          'Button/Name/AP_Barracks': '建造兵营',
          'Button/Name/AP_Battlecruiser': '建造奥古斯格勒的骄傲',
          'Button/Name/AP_Diamondback': '建造赤练蛇战车',
          'Button/Name/AP_EngineeringBay': '建造工程站',
          'Button/Name/AP_Factory': '建造重工厂',
          'Button/Name/AP_Firebat': '训练普罗米修斯连队',
          'Button/Name/AP_FusionCore': '建造聚变芯体',
          'Button/Name/AP_Ghost': '训练元首鬼影',
          'Button/Name/AP_GhostAcademy': '建造皇家军校',
          'Button/Name/AP_Goliath': '建造布瓦克连队',
          'Button/Name/AP_HERC': '训练爆破者',
          'Button/Name/AP_Hellion': '建造赫尔珀罗斯连队',
          'Button/Name/AP_Marauder': '训练壁垒卫士',
          'Button/Name/AP_Marine': '训练克哈之子',
          'Button/Name/AP_Medic': '训练塞塔战场急救队',
          'Button/Name/AP_Medivac': '建造帝国仲裁机',
          'Button/Name/AP_MissileTurret': '建造导弹塔',
          'Button/Name/AP_PlanetaryFortress': '升级为行星要塞',
          'Button/Name/AP_Raven': '建造帝国见证者',
          'Button/Name/AP_Refinery': '建造精炼厂',
          'Button/Name/AP_SCV': '征召帝国劳工',
          'Button/Name/AP_ScienceVessel': '部署侦测器α',
          'Button/Name/AP_SiegeTank': '建造冲击分队',
          'Button/Name/AP_Starport': '建造星港',
          'Button/Name/AP_Thor': '建造黑色战锤',
          'Button/Name/AP_TrooperMengsk': '征召冲锋队',
          'Button/Name/AP_TrooperMengskBuild': '建造战斗建筑',
          'Button/Name/AP_VikingMengskFighter': '建造天空之怒',
          'Button/Name/AP_Wraith': '建造带翼梦魇',
          'Button/Tooltip/AP_Armory': '为重工厂和星港单位提供升级方案。<n/><n/><c val="ffff8a">开启：</c><n/>- 可以在重工厂中建造黑色战锤',
          'Button/Tooltip/AP_AutomatedRefinery': '<c '
                                                 'val="ffff8a">实验室升级</c>：<n>改进型高能瓦斯精炼厂，可自动采集高能瓦斯，无需帝国劳工。<n/><n/><c '
                                                 'val="#ColorAttackInfo">无需工人采集高能瓦斯。</c>',
          'Button/Tooltip/AP_Banshee': '可隐形的战术打击飞机。蒙斯克女妖皇家卫队的一部分。<n/><n/><c '
                                       'val="#ColorAttackInfo">可攻击地面单位。</c>',
          'Button/Tooltip/AP_Barracks': '皇家卫队步兵训练设施。<n/><n/><c val="ffff8a">解锁：</c><n/>- 克哈之子</c><n/>- '
                                        '塞塔战场急救队<n/>- 皇家军校<n/>- 重工厂',
          'Button/Tooltip/AP_BarracksMengskFlying': '皇家卫队步兵训练设施。必须先降落才能生产步兵。<n/><n/><c '
                                                    'val="ffff8a">解锁：</c><n/>- 克哈之子</c><n/>- 塞塔战场急救队<n/>- '
                                                    '皇家军校<n/>- 重工厂',
          'Button/Tooltip/AP_Battlecruiser': '强大的皇家卫队战舰。可以使用大和炮与战术跳跃。在星港中建造。<n/><n/><c '
                                             'val="#ColorAttackInfo">可以对地和对空。</c>',
          'Button/Tooltip/AP_Diamondback': '皇家卫队快速、高伤害的悬浮式坦克。赤练蛇战车可在移动时使用轨道炮进行攻击。<n/><n/><c '
                                           'val="#ColorAttackInfo">可以对地</c>',
          'Button/Tooltip/AP_EngineeringBay': '为帝国冲锋队和建筑提供升级方案。<n/><n/><c val="ffff8a">开启：</c><n/>- '
                                              '劳工和冲锋队员可以建造导弹塔<n/>- 劳工和冲锋队员可以建造大地碎裂炮',
          'Button/Tooltip/AP_Factory': '皇家卫队战车生产设施。<n/><n/><c val="ffff8a">开启：</c><n/>- 赫尔珀罗斯连队</c><n/>- '
                                       '赤练蛇战车</c><n/>- 芬里尔连队</c><n/>- 布瓦克连队<n/>- 军械库<n/>- 星港',
          'Button/Tooltip/AP_FactoryMengskFlying': '皇家卫队战车生产设施。必须先着陆才能生产单位。<n/><n/><c '
                                                   'val="ffff8a">开启：</c><n/>- 赫尔珀罗斯连队</c><n/>- '
                                                   '赤练蛇战车</c><n/>- 芬里尔连队</c><n/>- 布瓦克连队<n/>- 军械库<n/>- 星港',
          'Button/Tooltip/AP_Firebat': '皇家卫队专业反步兵作战单位。<n/><n/><c val="#ColorAttackInfo">可以对地</c>',
          'Button/Tooltip/AP_FusionCore': '为星港单位提供升级方案。<n/><n/><c val="ffff8a">开启：</c><n/>- 可以在星港中建造奥古斯格勒的骄傲',
          'Button/Tooltip/AP_Ghost': '皇家卫队特工。可以使用“狙杀”、“焰能爆燃”和“EMP冲击波”。可以对“皇家军校”中建造并发射的战术飞弹进行制导。<n/><n/><c '
                                     'val="#ColorAttackInfo">可以对空和对地。</c>',
          'Button/Tooltip/AP_GhostAcademy': '为步兵皇家卫队提供升级。可为元首鬼影建造战术导弹。<n/><n/><c val="ffff8a">解锁：</c><n/>- '
                                            '壁垒卫士<n/>- 普罗米修斯连队</c><n/>- 元首鬼影',
          'Button/Tooltip/AP_Goliath': '重火力支援单位。蒙斯克精锐护卫队成员。<n/><n/><c val="#ColorAttackInfo">可以对地和对空。</c>',
          'Button/Tooltip/AP_HERC': '皇家卫队伤害吸收者，擅长在数次攻击中承受大量伤害。可以使用震地冲刺在远距离钩住自己移动到另一处地点。是蒙斯克皇家卫队改造赫克部队的一员。<n/><n/><c '
                                    'val="#ColorAttackInfo">可以攻击地面。</c>',
          'Button/Tooltip/AP_Hellion': '皇家卫队优秀的侦查单位，可对一条直线上的所有敌方单位造成火焰伤害。可变形为近距离战斗单位。<n/><n/><c '
                                       'val="#ColorAttackInfo">可以对地。</c>',
          'Button/Tooltip/AP_Hydralisk': '刺蛇奴仆。<n/><n/><c val="ffff8a">可攻击空中和地面单位</c>',
          'Button/Tooltip/AP_Marauder': '皇家卫队重型突击步兵。<n/><n/><c val="#ColorAttackInfo">可以对地。</c>',
          'Button/Tooltip/AP_Marine': '通用型步兵，能够打击多个单位。是蒙斯克皇家卫队陆战队员的一员。 <n/><n/><c '
                                      'val="#ColorAttackInfo">可以攻击空中和地面。</c>',
          'Button/Tooltip/AP_Medic': '支援型单位。治疗附近的生物单位。蒙斯克精锐护卫队成员。<n/><n/><c val="ffff8a">无法攻击。</c>',
          'Button/Tooltip/AP_Medivac': '各种部队的空中运输船。治疗附近的生物单位。可使用后燃推进，并可通过升级获得隐形能力和护盾。蒙斯克皇家卫队医疗运输机的一员。<n/><n/><c '
                                       'val="ffff8a">不会攻击。</c>',
          'Button/Tooltip/AP_MissileTurret': '防空建筑。<n/><n/><c val="#ColorAttackInfo">可以对空。</c><n/><c '
                                             'val="FFE303">侦测单位</c>',
          'Button/Tooltip/AP_Mutalisk': '项目科学家们曾要求异龙的栖息巢要足够大，以便研究它们的自然习性。后来多处设施越来越对不断增长的工作人员失踪数字感到忧心忡忡。<n/><n/><c '
                                        'val="ffff8a">可以对地和对空。</c>',
          'Button/Tooltip/AP_PlanetaryFortress': '坚固的防御堡垒，可以像地堡一样进驻单位。内部单位可以开火，但没有射程加成。<n/> '
                                                 '<n/>仍可训练劳工和冲锋队，但失去了起飞以及使用扫描或矿骡的能力。<n/>可以接收采集的资源。<n/><n/><c '
                                                 'val="ffff8a">可攻击地面单位。</c>',
          'Button/Tooltip/AP_Predator': '反步兵专家，每次攻击均造成范围伤害。<n/><n/><c val="#ColorAttackInfo">可攻击地面单位。</c>',
          'Button/Tooltip/AP_Raven': '空中支援单位。可使用爱国者模式教导附近的盟友。<n/><n/><c val="FFE303">侦测单位</c><n/><c '
                                     'val="ffff8a">不会攻击。</c>',
          'Button/Tooltip/AP_Reaper': '能够跃上跃下悬崖的劫掠者。装备多种爆炸武器，使用D8炸药攻击建筑。是蒙斯克死神皇家卫队的成员。<n/><n/><c '
                                      'val="#ColorAttackInfo">可攻击地面单位。</c>',
          'Button/Tooltip/AP_Refinery': '建造在瓦斯气泉上，用于采集高能瓦斯。',
          'Button/Tooltip/AP_SCV': '基础工作单位。用于采集资源、建造人类建筑和修理。可以切换成冲锋队员。<n/><n/><c '
                                   'val="#ColorAttackInfo">可以对地。</c>',
          'Button/Tooltip/AP_ScienceVessel': '精英科学船皇家卫队。空中支援单位。可辐射附近的敌人，并能使用纳米修复。<n/><n/><c '
                                             'val="FFE303">侦测单位</c><n/><c '
                                             'val="#ColorAttackInfo">可攻击地面和空中单位。</c>',
          'Button/Tooltip/AP_SiegeTank': '皇家卫队重型坦克。可以切换成攻城模式，提供远程火力支援。<n/><n/><c val="FFFF8A">可以对地。</c>',
          'Button/Tooltip/AP_SiegeTankMengskSieged': '攻城模式重型坦克。可变形为坦克模式在战场上移动。蒙斯克皇家卫队攻城坦克的一员。<n/><n/><c '
                                                     'val="FFFF8A">可攻击地面单位。</c>',
          'Button/Tooltip/AP_Starport': '帝国和皇家卫队的空中单位生产设施。<n/><n/><c val="ffff8a">解锁：</c><n/>- 帝国仲裁机<n/>- '
                                        '帝国见证者<n/>- 天空之怒<n/>- 带翼梦魇<n/>- 夜狼<n/>- 聚变芯体',
          'Button/Tooltip/AP_StarportMengskFlying': '帝国和皇家卫队的空中单位生产设施。必须先降落才能生产单位。<n/><n/><c '
                                                    'val="ffff8a">解锁：</c><n/>- 帝国仲裁机<n/>- 帝国见证者<n/>- '
                                                    '天空之怒<n/>- 带翼梦魇<n/>- 夜狼<n/>- 聚变芯体',
          'Button/Tooltip/AP_Thor': '皇家卫队重型攻击机甲。可以使用“掩护射击模式”。<n/><n/><c val="#ColorAttackInfo">可以对空和对地。</c>',
          'Button/Tooltip/AP_ThorMengskSieged': '无机动能力的皇家卫队重型攻击机甲。可对空中单位造成大量范围伤害。可以切换为行进模式，提供机动支援。<n/><n/><c '
                                                'val="#ColorAttackInfo">可以对空。</c>',
          'Button/Tooltip/AP_TrooperMengsk': '通用型步兵。可以装备多种武器以应对不同战况。可以切换成一身劳工服。<n/><n/><c '
                                             'val="#ColorAttackInfo">可以对地和对空。</c>',
          'Button/Tooltip/AP_TrooperMengskAA': '专业对空攻击手。可以切换为劳工。<n/><n/><c '
                                               'val="#ColorAttackInfo">可以对地和对空。</c>',
          'Button/Tooltip/AP_TrooperMengskBuild': '一列各种战斗建筑的名单。',
          'Button/Tooltip/AP_TrooperMengskFlamethrower': '专精反轻甲的冲锋队。可转换回劳工。<n/><n/><c '
                                                         'val="#ColorAttackInfo">可攻击地面单位。</c>',
          'Button/Tooltip/AP_TrooperMengskImproved': '升级后的通用型步兵。可以切换为劳工。<n/><n/><c '
                                                     'val="#ColorAttackInfo">可以对地和对空。</c>',
          'Button/Tooltip/AP_Ultralisk': '雷兽奴仆。<n/><c val="ffff8a">可攻击地面单位。</c>',
          'Button/Tooltip/AP_VikingMengskAssault': '坚固的火力支援单位。进入战机模式后可攻击空中单位。<n/><n/><c '
                                                   'val="#ColorAttackInfo">可以对地。</c>',
          'Button/Tooltip/AP_VikingMengskFighter': '坚固的皇家卫队支援型飞行器。装填了威力强大的反主力舰对空飞弹。可以切换至机甲模式来攻击地面单位。<n/><n/><c '
                                                   'val="#ColorAttackInfo">可以对空。</c>',
          'Button/Tooltip/AP_Wraith': '高度机动的精确打击飞行单位，永久隐形，并将受到的一部分伤害转化为能量。蒙斯克皇家卫队怨灵战机部队的一员。<n/><n/><c '
                                      'val="ffff8a">可攻击空中和地面单位。</c>',
          'Button/Tooltip/AP_Zergling': '在阿克图尔斯·蒙斯克统治期间，由塞伯鲁斯计划中最具天赋的科学家所组成的一批秘密骨干被赋予了一项特殊任务——从被隔离的玛古罗虫群中获取若干异虫变种以用于实验。跳虫就是其中获取的第一批标本。<n/><n/><c '
                                        'val="FFFF8A">可以对地。</c>',
          'Effect/Name/AP_Ghost': 'Ghost Mengsk',
          'Effect/Name/AP_TrooperMengskAA': 'Trooper Mengsk AA',
          'Effect/Name/AP_TrooperMengskFlamethrower': 'Trooper Mengsk Flamethrower Set',
          'Title/AP_ScienceVessel': '帝国总指挥所',
          'Unit/Name/AP_ATALaserBatteryMengskLMWeapon': '空对空激光炮组',
          'Unit/Name/AP_ATSLaserBatteryMengskLMWeapon': '激光炮组 ATS',
          'Unit/Name/AP_Armory': '军械库',
          'Unit/Name/AP_AutomatedRefinery': '自动化精炼厂',
          'Unit/Name/AP_Banshee': '夜狼',
          'Unit/Name/AP_Banshee_BlackOpsAirstrikeFakeAttackWeapon': '火箭弹幕',
          'Unit/Name/AP_Barracks': '兵营',
          'Unit/Name/AP_Battlecruiser': '奥古斯特格勒的骄傲',
          'Unit/Name/AP_BattlecruiserMengskYamato': '大和炮',
          'Unit/Name/AP_BattlecruiserMengskYamatoAoE': '大和炮（AoE）',
          'Unit/Name/AP_Diamondback': '赤练蛇战车',
          'Unit/Name/AP_EMPMengskWeapon': 'EMP',
          'Unit/Name/AP_EngineeringBay': '工程站',
          'Unit/Name/AP_Factory': '重工厂',
          'Unit/Name/AP_Firebat': '普罗米修斯连队',
          'Unit/Name/AP_FusionCore': '聚变芯体',
          'Unit/Name/AP_Ghost': '元首鬼影',
          'Unit/Name/AP_GhostAcademy': '皇家军校',
          'Unit/Name/AP_GhostMengskIrradiateWeapon': '焰能爆燃',
          'Unit/Name/AP_Goliath': '布瓦克连队',
          'Unit/Name/AP_HERC': '破坏者',
          'Unit/Name/AP_Hellion': '赫尔珀罗斯连队',
          'Unit/Name/AP_Hydralisk': '刺蛇奴仆',
          'Unit/Name/AP_MagrailMunitionMissile': '磁轨武器',
          'Unit/Name/AP_Marauder': '壁垒卫士',
          'Unit/Name/AP_Marine': '克哈之子',
          'Unit/Name/AP_Medic': '塞塔战场急救队',
          'Unit/Name/AP_Medivac': '帝国仲裁机',
          'Unit/Name/AP_MissileTurret': '导弹塔',
          'Unit/Name/AP_Mutalisk': '异龙奴仆',
          'Unit/Name/AP_Nuke': '战术飞弹',
          'Unit/Name/AP_PlanetaryFortress': '行星要塞',
          'Unit/Name/AP_Predator': '芬里尔',
          'Unit/Name/AP_PunisherGrenadesMengskLMWeapon': '惩罚者榴弹',
          'Unit/Name/AP_Raven': '帝国见证者',
          'Unit/Name/AP_Reaper': '死神之首',
          'Unit/Name/AP_Refinery': '精炼厂',
          'Unit/Name/AP_SCV': '帝国劳工',
          'Unit/Name/AP_ScienceVessel': '侦测器α',
          'Unit/Name/AP_SiegeTank': '冲击分队',
          'Unit/Name/AP_SiegeTankMengskSieged': '冲击分队',
          'Unit/Name/AP_Starport': '星港',
          'Unit/Name/AP_Thor': '黑色战锤',
          'Unit/Name/AP_ThorMengskSiegedWeapon': '地狱火齐射',
          'Unit/Name/AP_TrooperMengsk': '帝国冲锋队',
          'Unit/Name/AP_TrooperMengskAA': '火箭筒冲锋队',
          'Unit/Name/AP_TrooperMengskFlamethrower': '火焰器冲锋队',
          'Unit/Name/AP_TrooperMengskImproved': '突击手冲锋队',
          'Unit/Name/AP_TrooperMengskRocketAttackMissile': '冰雹',
          'Unit/Name/AP_TrooperMengskWeaponAAPickup': '地狱风暴发射器',
          'Unit/Name/AP_TrooperMengskWeaponFlamethrowerPickup': 'CPO-7火蜥火焰喷射器',
          'Unit/Name/AP_TrooperMengskWeaponImprovedPickup': 'B-2大口径轻机枪',
          'Unit/Name/AP_Ultralisk': '雷兽奴仆',
          'Unit/Name/AP_VikingMengskFighter': '天空之怒',
          'Unit/Name/AP_VikingMengskFighterWeapon': '兰泽尔飞雷',
          'Unit/Name/AP_Wraith': '带翼梦魇',
          'Unit/Name/AP_Zergling': '跳虫奴仆',
          'Weapon/Name/AP_Banshee': '反冲火箭',
          'Weapon/Name/AP_Diamondback': '雷霆轨道枪',
          'Weapon/Name/AP_Firebat': '烈焰风暴火焰喷射器',
          'Weapon/Name/AP_Ghost': 'C-10型霰弹步枪',
          'Weapon/Name/AP_SiegeTank': '90毫米口径火炮',
          'Weapon/Name/AP_SiegeTankMengskSieged': '穿冲震击炮',
          'Weapon/Name/AP_ThorMengskSieged': '地狱火齐射',
          'Weapon/Name/AP_TrooperMengsk': '费罗马SMG',
          'Weapon/Name/AP_TrooperMengskFlamethrower': 'CPO-7火蜥火焰喷射器',
          'Weapon/Name/AP_TrooperMengskImproved': 'B-2大口径轻机枪'}}

def _merge_native_strings(existing, rows, locale):
 legacy = _LEGACY_SHARED_STRINGS.get(locale,{})
 lines=[]
 for line in existing.splitlines():
  key,sep,value=line.partition('=')
  if key in rows or (sep and key in legacy and value==legacy[key]):continue
  lines.append(line)
 return '\n'.join(lines+[k+'='+v for k,v in rows.items()])+'\n'

def install_native(source,player_mod,trigger_mod):
 import xml.etree.ElementTree as E
 source=Path(source);player_mod=Path(player_mod);trigger_mod=Path(trigger_mod)
 guard_file=trigger_mod/'Base.SC2Data/GameData/SlayIronNestGuard.xml';guard_file.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source/'SlayIronNestGuard.xml',guard_file)
 target=trigger_mod/'Base.SC2Data/GameData/SlayMengsk.xml';target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source/'SlayMengsk.xml',target)
 shutil.copy2(source/'APRogueMengsk.galaxy',trigger_mod/'Base.SC2Data/Scripts/APRogueMengsk.galaxy')
 shutil.copytree(source/'slay_mengsk_assets',trigger_mod/'Base.SC2Assets',dirs_exist_ok=True)
 f=trigger_mod/'Base.SC2Data/GameData.xml';t=f.read_text('utf-8-sig')
 if 'GameData/SlayIronNestGuard.xml' not in t:t=t.replace('</Includes>','    <Catalog path="GameData/SlayIronNestGuard.xml"/>\n</Includes>');f.write_text(t,'utf-8')
 if 'GameData/SlayMengsk.xml' not in t:f.write_text(t.replace('</Includes>','    <Catalog path="GameData/SlayMengsk.xml"/>\n</Includes>'),'utf-8')
 # Real ability morph updates abilities, actor and statistics on the existing unit handle.
 # The hidden source ability is installed on native town halls; no command-card slots are consumed.
 f=player_mod/'Base.SC2Data/GameData/UnitData.xml';tree=E.parse(f,parser=E.XMLParser(target=E.TreeBuilder(insert_comments=True)));changed=False
 for unit in tree.getroot():
  if unit.tag=='CUnit' and unit.get('id') in ('AP_CommandCenter','AP_OrbitalCommand','AP_PlanetaryFortress'):
   if not any(n.get('Link')=='APRogueIronNestMorph' for n in unit.findall('AbilArray')):E.SubElement(unit,'AbilArray',Link='APRogueIronNestMorph');changed=True
 if changed:E.indent(tree,space='    ');tree.write(f,encoding='utf-8',xml_declaration=True)
 layout=player_mod/'Base.SC2Data/UI/Layout';layout.mkdir(parents=True,exist_ok=True)
 shutil.copy2(source/'slay_mengsk_layout/APRogueMengskTopBar.SC2Layout',layout/'APRogueMengskTopBar.SC2Layout')
 topindex=layout/'DescIndex.SC2Layout';toptext=topindex.read_text('utf-8-sig')
 if 'APRogueMengskTopBar.SC2Layout' not in toptext:topindex.write_text(toptext.replace('</Desc>','    <Include path="UI/Layout/APRogueMengskTopBar.SC2Layout"/>\n</Desc>'),'utf-8')
 shutil.copy2(source/'slay_mengsk_layout/APRogueIronNestStatus.SC2Layout',layout/'APRogueIronNestStatus.SC2Layout')
 f=layout/'DescIndex.SC2Layout';t=f.read_text('utf-8-sig')
 if 'APRogueIronNestStatus.SC2Layout' not in t:f.write_text(t.replace('</Desc>','    <Include path="UI/Layout/APRogueIronNestStatus.SC2Layout"/>\n</Desc>'),'utf-8')
 # Close the original actor at full morph completion.
 f=player_mod/'Base.SC2Data/GameData/ActorData.xml';tree=E.parse(f,parser=E.XMLParser(target=E.TreeBuilder(insert_comments=True)));changed=False
 for actor in tree.getroot():
  if actor.tag=='CActorUnit' and actor.get('id')=='AP_BansheeMengsk':
   cloak_sources={'AP_CloakFieldEffect':'AP_ArbiterMPCloakFieldEffect','AP_BansheeCloak':'AP_BansheeMengskCloak','AP_BansheeCloakCrossSpectrumDampeners':'AP_BansheeMengskCrossSpectrumDampeners'}
   for event in actor.findall('On'):
    terms=event.get('Terms','').split('.',2)
    if len(terms)==3 and terms[0]=='Behavior' and terms[1] in cloak_sources:
     terms[1]=cloak_sources[terms[1]]
     event.set('Terms','.'.join(terms))
     changed=True
  if actor.tag=='CActorSound' and actor.get('id')=='AP_GhostMengskNukeSeek':
   for event in actor.findall('On'):
    if event.get('Terms','').startswith('Effect.AP_NukeMengskFastPersistent.'):
     actor.remove(event)
     changed=True
  if actor.tag=='CActorUnit' and actor.get('id') in ('AP_CommandCenter','AP_OrbitalCommand','AP_PlanetaryFortress'):
   terms='AbilMorph.*.Finish; MorphFrom '+actor.get('id')+'; MorphTo APRogueIronNest'
   if not any(n.get('Terms')==terms for n in actor.findall('On')):E.SubElement(actor,'On',Terms=terms,Send='Destroy');changed=True
  if actor.tag=='CActorModel' and actor.get('id')=='AP_CommandCenterReactor':
   # The reactor is a separate hosted model and must not follow the Iron Nest morph.
   terms='AbilMorph.APRogueIronNestMorph.Finish; MorphTo APRogueIronNest'
   if not any(n.get('Terms')==terms and n.get('Send')=='Destroy' for n in actor.findall('On')):E.SubElement(actor,'On',Terms=terms,Send='Destroy');changed=True
  if actor.tag=='CActorModel' and actor.get('id')=='AP_CommandCenterBuild':
   # The finishing construction shell belongs to this same unit scope.
   for phase in ('Start','Finish'):
    terms='AbilMorph.APRogueIronNestMorph.'+phase+'; MorphTo APRogueIronNest'
    if not any(n.get('Terms')==terms for n in actor.findall('On')):E.SubElement(actor,'On',Terms=terms,Send='Destroy');changed=True
 if changed:E.indent(tree,space='    ');tree.write(f,encoding='utf-8',xml_declaration=True)
 for locale,rows in json.loads((source/'slay_mengsk_strings.json').read_text('utf-8')).items():
  # This import owns only project-prefixed strings, never ordinary SCV/unit names.
  rows={k:v for k,v in rows.items() if k.startswith('APRG/') or k.rsplit('/',1)[-1].startswith('APRogue')}
  for name in ['GameStrings.txt','ObjectStrings.txt']:
   f=trigger_mod/(locale+'.SC2Data')/'LocalizedData'/name
   t=f.read_text('utf-8-sig') if f.exists() else ''
   selected=rows if name=='GameStrings.txt' else {k:v for k,v in rows.items() if '/Name/' in k or '/RankName/' in k}
   merged=_merge_native_strings(t,selected,locale)
   if merged!=t:
    f.parent.mkdir(parents=True,exist_ok=True)
    # Old deployments can hard-link installed files to a release backup.
    if f.exists():f.unlink()
    f.write_text(merged,'utf-8')
 from slay_imperial import install_native as install_imperial_native
 install_imperial_native(source,player_mod,trigger_mod)


def install(s):
 if getattr(s,'_iron_nest_shop_installed',False):return
 s._iron_nest_shop_installed=True
 from slay_expedition import lang
 from slay_commanders import active,track_allowed,definition
 import slay_gear_rules as rules
 s.PROGRESSION_DISPLAY_NAMES.update({UNLOCK:'Unlock Iron Nest Command Post',RANGE:'Progressive Iron Nest Artillery Upgrade',GUARD:'Iron Nest Guard',SALVAGE:'Equipment Salvage (Iron Nest Guard)'})
 s.PROGRESSION_DESCRIPTIONS.update({UNLOCK:'Allows SCVs to construct one Iron Nest Command Post. Build cost and time match a Command Center.',RANGE:'Each level increases Iron Nest Command Post weapon range by 10. Maximum level: 5. Range: 30 / 40 / 50 / 60 / 70 / 80.'})
 s.PROGRESSION_DESCRIPTIONS[GUARD]='Unlock Iron Nest Guards at the Iron Nest Command Post. Cost: 180 minerals and 75 vespene gas.'
 s.PROGRESSION_DESCRIPTIONS[SALVAGE]='Iron Nest Guards drop two equipment pickups on death.'
 s.PROGRESSION_DISPLAY_NAMES.update({n:row[0] for n,row in EXTRA.items()})
 s.PROGRESSION_DESCRIPTIONS.update(EXTRA_EN)
 from slay_zhcn import TRANSLATIONS
 from slay_balance import rules as balance_rules
 for name in (*BUNKER_ITEMS,TROOPER_ORBITAL_DROP):
  label, chinese, quality = EXTRA[name][:3]
  TRANSLATIONS[label] = chinese
  balance_rules()['baseline_quality'][name] = quality
 if CATEGORY not in s.SHOP_CATEGORY_ORDER:
  order=list(s.SHOP_CATEGORY_ORDER);order.insert(order.index('Spear of Adun')+1,CATEGORY);s.SHOP_CATEGORY_ORDER=tuple(order)
 old_category=s.shop_category_for_item
 s.shop_category_for_item=lambda n,*a,**kw:CATEGORY if n in ITEMS else old_category(n,*a,**kw)
 def owns(c):return active(s,c,RELIC) or s._progression_owned(c,UNLOCK)
 old_can=s.can_buy_shop_item
 def can(c,n,*a,**kw):
  if n not in ITEMS:return old_can(c,n,*a,**kw)
  if not s.enabled(c) or not s.state_ready(c) or not track_allowed(s,c,n):return False
  from slay_adventure_shop import remaining
  if c.slay_config.get('game_mode')=='expedition' and remaining(s,c)<=0:return False
  if n==TROOPER_ORBITAL_DROP and (not c.slay_config.get('commander_mode') or c.slay_config.get('commander_id')!='mengsk'):return False
  if n in EXTRA:return owns(c) and s.purchased_count(c,n)<EXTRA[n][3]
  if n==SALVAGE:return owns(c) and s.purchased_count(c,GUARD)>0 and s.purchased_count(c,SALVAGE)<1
  if n==GUARD:return owns(c) and s.purchased_count(c,GUARD)<1
  return not owns(c) if n==UNLOCK else owns(c) and s.purchased_count(c,RANGE)<5
 s.can_buy_shop_item=can
 old_eligible=s._eligible_to_buy
 s._eligible_to_buy=lambda c,n:can(c,n) if n in ITEMS else old_eligible(c,n)
 old_candidates=s.shop_candidates
 def candidates(c,*a,**kw):
  result=list(old_candidates(c,*a,**kw));result.extend(n for n in ITEMS if can(c,n) and n not in result);return result
 s.shop_candidates=candidates
 old_stock=s.shop_stock
 def stock(c):
  result=list(old_stock(c))
  from slay_adventure_shop import rewards_pending
  if not s.enabled(c) or not s.state_ready(c) or rewards_pending(s,c):return result
  from slay_shop_stock import iron_stock
  limited=iron_stock(s,c,result,ITEMS,s.victory_count(c))
  if limited!=result and not (c.slay_config.get('developer_mode') or c.slay_config.get('unlock_all')):
   cached=s.state(c).get('shop_stock',[])
   s.state(c)['shop_stock']=[n for n in cached if n not in ITEMS]+[n for n in limited if n in ITEMS]
   s._persist_state(c)
  return limited
 s.shop_stock=stock
 old_roll=s._roll_shop_stock
 def roll(c,*a,**kw):
  from slay_shop_stock import iron_stock
  result=old_roll(c,*a,**kw)
  cycle=a[0] if a else kw.get('cycle',s.victory_count(c))
  return iron_stock(s,c,result,ITEMS,cycle,kw.get('reroll_nonce'))
 s._roll_shop_stock=roll
 old_price=s._price_for_item_before_track_discount
 def price(n,c=None):
  if n not in ITEMS:return old_price(n,c)
  if n in EXTRA:return s._same_shop_50_percent_price(EXTRA[n][4],s._shop_cycle_purchase_count(c,n)) if EXTRA[n][3]>1 else EXTRA[n][4]
  if n==UNLOCK:return old_price(s.SPEAR_UNLOCK,c)
  if n in (GUARD,SALVAGE):return 200
  count=s._shop_cycle_purchase_count(c,n) if c is not None else 0
  return s._same_shop_50_percent_price(200,count)
 s._price_for_item_before_track_discount=price
 old_desc=s.shop_entry_description
 def description(n):
  if n in EXTRA:return lang(EXTRA_EN[n],EXTRA[n][6])
  if n==SALVAGE:return lang(s.PROGRESSION_DESCRIPTIONS[n],'铁巢禁卫阵亡时掉落2件武器，供未装备武器的帝国冲锋队拾取。')
  if n==GUARD:return lang(s.PROGRESSION_DESCRIPTIONS[n],'解锁在铁巢指挥所训练铁巢禁卫，生产价格180晶体矿、75高能瓦斯。装备全套冲锋队武器，可同时攻击。')
  if n==UNLOCK:return lang(s.PROGRESSION_DESCRIPTIONS[n],'SCV可在基础建造栏建造铁巢指挥所，价格与建造时间和指挥中心相同。')
  if n==RANGE:return lang(s.PROGRESSION_DESCRIPTIONS[n],'每级使铁巢指挥所射程增加10，最多5级。\n第1至5级射程：40、50、60、70、80。')
  return old_desc(n)
 s.shop_entry_description=description
 old_icon=s.shop_entry_icon
 icons={UNLOCK:'im_hq.png',RANGE:'im_range.png',GUARD:'im_guard.png',SALVAGE:'im_salvage.png',**{n:row[5]+'.png' for n,row in EXTRA.items()}}
 s.shop_entry_icon=lambda n:str(Path(__file__).with_name('slay_assets')/'icons'/icons[n]) if n in ITEMS else old_icon(n)
 old_rows=s.inventory_rows
 def inventory(c):
  result=old_rows(c)
  for entry in result:
   if entry.get('canonical_name') in ITEMS:entry.update(race='Terran',category='Upgrades & Abilities',type='Upgrade',section=CATEGORY)
  return result
 s.inventory_rows=inventory
 old_cap=s._duplicate_owned_cap
 def cap(name, data):
  if name in EXTRA:return EXTRA[name][3]
  if name==RANGE:return 5
  if name in (UNLOCK,GUARD,SALVAGE):return 1
  return old_cap(name,data)
 s._duplicate_owned_cap=cap
 old_commands=rules.mission_native_commands
 def commands(module,c,mid):
  result=old_commands(module,c,mid)
  if not any(x.startswith('?SlayMengsk ') for x in result):result.append(native_command(module,c,mid))
  return result
 rules.mission_native_commands=commands
