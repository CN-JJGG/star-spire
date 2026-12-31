"""Contract checks between the hero overlay, the command card and the combat catalog."""
from pathlib import Path
import re
import sys
import unittest
from xml.etree import ElementTree as ET

AP = Path(__file__).resolve().parents[1] / 'runtime/Runtime/Archipelago'
sys.path.insert(0, str(AP))
import slay_kerrigan_combat as combat
import slay_kerrigan_catalog as catalog


class TalentCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.xml = ET.parse(AP / 'SpireKerriganTalents.xml').getroot()
        cls.script = (AP / 'SpireKerriganTalents.galaxy').read_text('utf8')

    def test_biomass_survives_rebinding_without_overstacking(self):
        self.assertIn('50次', catalog.TALENTS[44][2])
        self.assertIn('const int KT_BIOMASS_CAP=50;', self.script)
        self.assertIn('const int KT_BIOMASS_KILLS=20;', self.script)
        self.assertIn('KtKills/KT_BIOMASS_KILLS)-UnitBehaviorCount(h,buff)', self.script)
        for func in ('void KtApply(', 'bool KtDied('):
            self.assertIn('KtSyncBiomass(h);', self.script.split(func)[1].split('\n}')[0])
        for rank in (1, 2):
            buff = self.xml.find(f"CBehaviorBuff[@id='KtBiomass{rank}']")
            for limit in ('MaxStackCount', 'MaxStackCountPerCaster'):
                self.assertEqual(buff.find(limit).get('value'), '50')
            self.assertEqual(buff.find("Modification/VitalMaxArray[@index='Life']").get('value'), str(20*rank))

    def test_generated_and_localized(self):
        self.assertEqual(combat.catalog(), (AP / 'SpireKerriganTalents.xml').read_text('utf8'))
        all_keys = combat.strings() | combat.hotkeys()
        for element in self.xml.iter():
            if element.get('Reference', '').startswith('Button,'):
                self.assertTrue(all_keys[element.attrib['Value']])
            if element.tag in {'Name', 'Description', 'Tooltip', 'Hotkey'}:
                self.assertTrue(all_keys[element.attrib['value']])
        for buff in self.xml.findall('CBehaviorBuff'):
            if buff.find("InfoFlags[@index='Hidden']") is None:
                self.assertIsNotNone(buff.find('InfoIcon'))
                self.assertIsNotNone(buff.find('Name'))
                self.assertIsNotNone(buff.find('Tooltip'))

    def test_only_subscribe_to_combat_events_used_by_the_loadout(self):
        init = self.script.split('void KhTalentsInit(')[1]
        for callback in ('KtDamage', 'KtDied'):
            body = self.script.split('bool '+callback+'(')[1].split('\n}')[0]
            gate = init.split('t=TriggerCreate("'+callback+'");')[0].rsplit('if (', 1)[1]
            self.assertEqual(set(re.findall(r'KhRank\[(\d+)\]', body)),
                             set(re.findall(r'KhRank\[(\d+)\]', gate)))
            self.assertEqual('KhForm==4' in gate, 'KhForm==4' in body)
            self.assertNotIn('TriggerCreate', gate)
        death = self.script.split('bool KtDied(')[1].split('\n}')[0]
        self.assertLess(death.index('EventUnitDamageSourceUnit()!=h'), death.index('APRG_GameplayDeathAllowed'))

    def test_epilogue_heroes_are_neither_the_commander_nor_aura_recipients(self):
        check = self.script.split('bool KtCommander(')[1].split('\n}')[0]
        self.assertIn('!APRG_IsEpilogueStoryUnit(u)', check)
        self.assertIn('APRG_KerriganSupport_', check)
        tick = self.script.split('bool KtTick(')[1].split('\n}')[0]
        self.assertEqual(tick.count('!KtCommander(h)'), 2)
        self.assertLess(tick.index('!KtCommander(h)'), tick.index('h=g_aprgShopKerrigan'))
        aura = self.script.split('void KtArmyAura(')[1].split('\n}')[0]
        self.assertIn('!APRG_IsEpilogueStoryUnit(u)', aura)
        for event in ('KtDamage', 'KtCast', 'KtDied'):
            self.assertIn('!KtCommander(h)', self.script.split('bool '+event+'(')[1].split('\n}')[0])

    def test_coverage(self):
        scripts = self.script + (AP / 'SpireKerriganSwarm.galaxy').read_text('utf8')
        ids = {int(v) for v in re.findall(r'KhRank\[(\d+)\]', scripts)}
        for i, name in re.findall(r'KtNode\(\w+,(\d+),"(\w+)"\)', scripts):
            ids.add(int(i))
            for rank in range(1, catalog.TALENTS[int(i)-1][1]+1):
                self.assertIsNotNone(self.xml.find(f"CBehaviorBuff[@id='Kt{name}{rank}']"))
        self.assertEqual(ids, set(range(1, 49)))
        for link in re.findall(r'KtTech\("(\w+)"\)', self.script):
            self.assertIsNotNone(self.xml.find(f"CUpgrade[@id='Kt{link}']"))
        for link in re.findall(r'UnitCreateEffectPoint\(\w+,"(Kt\w+)"', self.script):
            kind = 'CEffectLaunchMissile' if link == 'KtPounce' else 'CEffectCreatePersistent'
            self.assertIsNotNone(self.xml.find(f"{kind}[@id='{link}']"), link)

    def test_native_talent_requirements_match_training(self):
        # Unlock the actual ability as well as its training page button.
        native = {
            1: 'PrimalSlash', 2: 'PsiStrike', 3: 'Apocalypse', 4: 'Leviathan', 5: 'DropPods',
            7: 'MindBolt', 8: 'CrushingGrip', 9: 'Mend', 10: 'WildMutation', 11: 'SpawnBanelings',
            31: 'ChainLightning', 33: 'HeroicFortitude', 35: 'Fury',
        }
        expected = {idx: native[row[4]] for idx, row in enumerate(catalog.TALENTS, 1) if row[4]}
        actual = {}
        for line in self.script.splitlines():
            grant = re.search(r'SetUpgradeLevelForPlayer\(p,"AP_K5(\w+)",1\)', line)
            if grant:
                for rank in re.findall(r'KhRank\[(\d+)\]', line):
                    actual[int(rank)] = grant[1]
        self.assertEqual(actual, expected)

    def test_active_feedback(self):
        for fx in ('Burst', 'Cut', 'Storm', 'Light', 'HealFX', 'Arrival', 'Emerge', 'Rift'):
            for kind in ('Model', 'Sound'):
                actor = self.xml.find(f"CActor{kind}[@id='Kt{fx}{kind}']")
                self.assertIsNotNone(actor.find(f"On[@Terms='Effect.Kt{fx}.Start'][@Send='Create']"))
                self.assertTrue(actor.find(kind).get('value'))
        self.assertIsNotNone(self.xml.find("CActorRange[@abil='KtPower']"))
        self.assertIsNotNone(self.xml.find("CActorSplat[@abil='KtPower']"))
        self.assertEqual(self.xml.find("CEffectEnumArea[@id='KtRadius']/AreaArray").get('Radius'), '4')

    def test_recovery_matches_cast_with_damage_not_recent_activity(self):
        source = self.script
        classifier = source.split('int KtSpellSlot(')[1].split('return 0;')[0]
        slots = {}
        for condition, slot in re.findall(r'if \((.*?)\) \{ return (\d+); \}', classifier):
            for key in re.findall(r'link=="(\w+)"', condition):
                self.assertNotIn(key, slots)
                slots[key] = int(slot)
        expected = {
            1: ('AP_PrimalSlash',),
            2: ('AP_PsiStrikeWalk', 'AP_PsiStrikeDamage'),
            3: ('AP_Apocalypse', 'AP_ApocalypseDamage'),
            6: ('AP_KerriganVoidCoopCrushingGripWave', 'AP_PsionicLiftDamageCoop', 'AP_PsionicLiftPeriodicDamage'),
            7: ('AP_MindBolt', 'AP_MindBoltDamage'),
            8: ('AP_PsionicLift', 'AP_PsionicLiftDamage'),
            13: ('HTK13', 'HTHit55'), 15: ('HTK15', 'HTHit32', 'HTHit43'),
            19: ('HTK19', 'HTHit65', 'HTHit88'), 22: ('HTK22', 'HTHit75', 'HTHit101'),
            23: ('KtPower',),
        }
        self.assertEqual(slots, {link: slot for slot, links in expected.items() for link in links})
        for links in expected.values():
            if not links[0].startswith('HTK'):
                self.assertIn(f'AbilityCommand("{links[0]}",0),c_unitAbilStageExecute', source)
        self.assertIn('AbilityCommand("HTK"+IntToString(i),0),c_unitAbilStageExecute', source)
        self.assertNotIn('KtHarvestUntil', source)
        self.assertIn('KtRecover(h,KtSpellSlot(damage))', source)
        self.assertIn('if (spell!=0 && !KtAlive(u)) { KtRecover(h,spell); }', source)
        self.assertIn('KtArea(h,at,2.0,u,amount*0.5,0)', source)
        self.assertIn('KtArea(h,at,2.5,u,amount*0.75,0)', source)
        self.assertIn('KtHit(h,target,amount,0)', source)
        self.assertIn('KtArea(h,at,2.5,u,amount*0.5,7)', source)
        self.assertIn('KtArea(h,at,1.75,null,80.0,8)', source)
        self.assertIn('KtArea(h,at,6.0,null,30.0,3)', source)

    def test_recovery_cap_is_per_cast_including_delayed_damage(self):
        source = self.script
        cast = source.split('bool KtCast(')[1].split('void KhTalentsInit(')[0]
        self.assertIn('i=KtSpellSlot(a);', cast)
        self.assertLess(cast.index('if (i>0) { KtHarvest[i]=0; }'), cast.index('KtPowerCast(h,at)'))
        self.assertIn('int[24] KtHarvest;', source)
        self.assertIn('int[24] KtPendingEnergy;', source)
        recovery = source.split('bool KtSettleRecovery(')[1].split('void KtHit(')[0]
        self.assertIn('if (slot==0 || KhRank[19]==0) { return; }', recovery)
        self.assertIn('KtPendingEnergy[slot]+=2*KhRank[19];', recovery)
        self.assertIn('gain=MinI(20-KtHarvest[slot],KtPendingEnergy[slot]);', recovery)
        self.assertIn('KtHarvest[slot]+=gain;', recovery)
        self.assertIn('KtPendingEnergy[slot]=0;', recovery)
        self.assertIn('KtRecoveryTarget==KhHero && KtAlive(KhHero)', recovery)
        self.assertIn('TriggerAddEventTimer(TriggerCreate("KtSettleRecovery"),KtRecoveryTimer)', source)
        self.assertNotIn('Wait(', recovery)

    def test_form_cast_appends_both_native_model_animations(self):
        macro = self.xml.find("CActorEventMacro[@id='AP_KerriganSpells']")
        events = [e for e in macro.findall('On') if e.get('Terms').startswith('Abil.KtPower.')]
        self.assertEqual(len(events), 2)
        self.assertEqual([event.attrib for event in events], [
            dict(Terms='Abil.KtPower.SourceCastStart; ValidatePlayer AP_HaveKerriganInfestedCosmetic',
                 Send='AnimPlay Spell Stand,Work'),
            dict(Terms='Abil.KtPower.SourceCastStart; !ValidatePlayer AP_HaveKerriganInfestedCosmetic',
                 Send='$Spell'),
        ])

    def test_roar_uses_native_arc_and_resolves_at_landing(self):
        jump = self.xml.find("CEffectLaunchMissile[@id='KtPounce']")
        self.assertEqual(jump.find('Movers').get('Link'), 'AP_PrimalSlashUpgradedMover')
        self.assertIsNone(jump.find('FinishEffect'))
        macro = self.xml.find("CActorEventMacro[@id='AP_KerriganSpells']")
        for phase in ('Start', 'Stop'):
            event = macro.find(f"On[@Terms='Effect.KtPounce.{phase}; At Caster']")
            self.assertTrue(event.get('Send').startswith('AnimBracket'+phase+' Jump'))
        roar = self.script.split('void KtPowerCast(')[1].split('if (KhForm==2)')[0]
        self.assertNotIn('UnitSetPosition(h,', roar)
        self.assertLess(roar.index('"KtPounce"'), roar.index('Wait(0.5625'))
        self.assertLess(roar.index('at=UnitGetPosition(h)'), roar.index('KtArea(h,'))

    def test_chain_uses_previous_ap_impact_and_delay(self):
        for bounce in (4, 5):
            action = self.xml.find(f"CActorAction[@id='AP_ChainReaction{bounce}Attack']")
            self.assertEqual(action.find('LaunchRequest').attrib,
                             dict(Subject=f'AP_ChainReaction{bounce-1}ImpactSite', Actor='Find'))
            self.assertIsNone(action.find('On'))
        search = self.xml.find("CEffectEnumArea[@id='AP_ChainReaction4SearchForNewTarget']")
        self.assertEqual(search.find('ImpactLocation').attrib,
                         dict(Effect='AP_ChainReaction4Delay', Value='TargetPoint'))
        self.assertIsNone(search.find('AreaArray'))

    def test_form_targeting_and_protection(self):
        power = self.xml.find("CAbilEffectTarget[@id='KtPower']")
        self.assertEqual(power.find("Flags[@index='RequireTargetVision']").get('value'), '1')
        self.assertEqual(power.find('Range').get('value'), '10')
        self.assertEqual(power.find('Cost/Cooldown').get('TimeUse'), '75')
        self.assertEqual(power.find('CursorEffect').get('value'), 'KtRadius')
        for n in (1, 2, 3):
            self.assertIsNone(self.xml.find(f"CUpgrade[@id='KtForm{n}']/EffectArray"))
        void = self.xml.find("CUpgrade[@id='KtForm4']/EffectArray")
        self.assertEqual(void.attrib, {'Reference': 'Effect,KtRadius,AreaArray[0].Radius',
                                       'Value': '5', 'Operation': 'Set'})
        self.assertIn('KtTech("Form"+IntToString(KhForm))', self.script)
        self.assertIn('Visible;Dead,Hidden,Invulnerable,Stasis,Missile,Item', self.script)
        self.assertIn('Structure,Heroic,Missile,Dead,Stasis,Hidden,Invulnerable', self.script)
        blast = self.script.split('int KtBlast(')[1].split('int KtArea(')[0]
        self.assertIn('!APRG_IsSlayDamageProtected(u)', blast)
        self.assertIn('MinI(48,UnitGroupCount', blast)
        self.assertIn('KtHybrid(u)', blast)
        self.assertIn('KtHit(h,u,amount+hybridBonus,spell)', blast)
        self.assertIn('KtBlast(h,at,5.0,null,300.0,150.0,23)', self.script)
        self.assertIn('IntToFixed(MinI(i,10))*40.0', self.script)

    def test_roar_and_void_buffs(self):
        roar = self.xml.find("CBehaviorBuff[@id='KtRoar']")
        self.assertEqual(roar.find('Duration').get('value'), '8')
        self.assertEqual(roar.find('DamageResponse').get('ModifyFraction'), '0.65')
        self.assertEqual(roar.find('Modification').get('AttackSpeedMultiplier'), '1.4')
        flee = self.xml.find("CBehaviorBuff[@id='KtFlee']")
        self.assertEqual(flee.find('Duration').get('value'), '3')
        self.assertEqual(flee.find("Modification/StateFlags[@index='SuppressAttack']").get('value'), '1')
        self.assertIn('KtArea(h,at,4.0,null,250.0,23)', self.script)
        veil = self.xml.find("CBehaviorBuff[@id='KtVeil']")
        self.assertEqual(veil.find('Duration').get('value'), '12')
        response = veil.find('DamageResponse')
        self.assertEqual(response.get('ModifyLimit'), '300')
        remove = self.xml.find(f"CEffectRemoveBehavior[@id='{response.get('Exhausted')}']")
        self.assertEqual(remove.find('BehaviorLink').get('value'), 'KtVeil')
        for link in ('KtVeil', 'KtRoar'):
            actor = self.xml.find(f"CActorModel[@id='{link}Glow']")
            self.assertIsNotNone(actor.find(f"On[@Terms='Behavior.{link}.On'][@Send='Create']"))
            self.assertIsNotNone(actor.find(f"On[@Terms='Behavior.{link}.Off'][@Send='Destroy']"))
            self.assertIsNotNone(actor.find("On[@Terms='UnitDeath'][@Send='Destroy']"))

    def test_singularity_pulses_and_nest_budget(self):
        cast = self.script.split('void KtPowerCast(')[1].split('void KtGrip(')[0]
        self.assertEqual(cast.count('KtNormal(u) && !APRG_IsSlayDamageProtected(u)'), 2)
        self.assertIn('PointPathingIsConnected(at,UnitGetPosition(u))', cast)
        pulse = cast.split('if (KhForm==2)')[1].split('if (KhForm==3)')[0]
        self.assertIn('for (j=0;j<6;j+=1)', pulse)
        self.assertIn('Wait(0.5,c_timeGame)', pulse)
        self.assertIn('if (j%2==1) { KtArea(h,at,4.0,null,60.0,23); }', pulse)
        self.assertIn('KtArea(h,at,4.0,null,300.0,23)', pulse)
        nest = cast.split('if (KhForm==3)')[1].split('if (KhForm==4)')[0]
        self.assertIn('if (KtAlive(KtActiveNest)) { return; }', nest)
        self.assertIn('if (j>0) { Wait(6.0,c_timeGame); }', nest)
        self.assertIn('if (!KtAlive(nest) || UnitGetOwner(nest)!=KtOwner || SpireNightPaused)', nest)
        self.assertIn('if (j==0 || j==4) { KtTroops(nest,a,"AP_Ultralisk",1); }', nest)
        waves = int(re.search(r'for \(j=0;j<(\d+);', nest)[1])
        self.assertEqual(waves, 5)
        counts = {k: int(n) for k, n in re.findall(r'KtTroops\(nest,a,"AP_(\w+)",(\d+)\)', nest)}
        self.assertEqual(counts, {'Ultralisk': 1, 'Zergling': 4, 'Hydralisk': 2, 'Roach': 1})
        capacity = waves * sum(counts.values()) - (waves - 2) * counts['Ultralisk']
        self.assertIn(f'{capacity}-UnitGroupCount(KtNestArmy,c_unitCountAlive)', self.script)
        self.assertIn('UnitGroupAddUnitGroup(KtNestArmy,group)', self.script)
        self.assertIn('UnitBehaviorAdd(u,"KtBroodLife",h,1)', self.script)
        life = self.xml.find("CBehaviorBuff[@id='KtBroodLife']")
        self.assertEqual(life.find('Duration').get('value'), '30')
        self.assertEqual(life.find('ExpireEffect').get('value'), 'TimedLifeFate')
        self.assertEqual(life.find("Modification/StateFlags[@index='SuppressFoodUsed']").get('value'), '1')
        buff = self.xml.find("CBehaviorBuff[@id='KtHiveborn']/Modification")
        self.assertEqual(buff.find("VitalMaxFractionArray[@index='Life']").get('value'), '0.25')
        for kind in ('Melee', 'Ranged'):
            self.assertEqual(buff.find(f"DamageDealtFraction[@index='{kind}']").get('value'), '0.2')

    def test_form_card(self):
        cards = ET.parse(AP / 'slay_stukov_experiments/Base.SC2Data/Scripts/HeroTrainingCards.xml')
        unit = "CUnit[@id='AP_K5Kerrigan']"
        self.assertIsNotNone(cards.find(f"{unit}/AbilArray[@Link='KtPower']"))
        extra = cards.find(f"{unit}/CardLayouts[@CardId='HTManualNext']")
        page = extra.findall("LayoutButtons[@AbilCmd='KtPower,Execute']")
        taken = {(b.get('Row'), b.get('Column')) for b in extra if b not in page}
        self.assertEqual(len(page), len(catalog.FORMS))
        for i, btn in enumerate(page, 1):
            link = f'KtForm{i}'
            self.assertNotIn((btn.get('Row'), btn.get('Column')), taken)
            self.assertEqual(btn.get('Requirements'), link)
            self.assertEqual(btn.get('Face'), link)
            self.assertIsNotNone(self.xml.find(f"CRequirementOr[@id='HTManualNextK']/OperandArray[@value='{link}']"))
            self.assertIsNotNone(self.xml.find(f"CRequirementCountUpgrade[@id='{link}']/Count[@Link='{link}']"))

    def test_pod_is_replaced_not_supplemented(self):
        effect = self.xml.find("CAbilEffectTarget[@id='AP_K5DropPods']/Effect")
        route = self.xml.find(f"CEffectSwitch[@id='{effect.get('value')}']")
        self.assertEqual(route.find('CaseDefault').get('value'), 'AP_K5DropPods')
        self.assertEqual(route.find('CaseArray').attrib, {'Validator': 'KtPod', 'Effect': 'KtPod'})
        self.assertIsNotNone(self.xml.find("CRequirementCountUpgrade[@id='KtPod']/Count[@Link='KtPod']"))
        self.assertEqual({n.find('SpawnUnit').get('value'): int(n.find('SpawnCount').get('value'))
                          for n in self.xml.findall('CEffectCreateUnit')},
                         {'AP_MercZergling': 20, 'AP_HunterKiller': 5, 'AP_Ultralisk': 3})
        for n in self.xml.findall('CEffectCreateUnit'):
            self.assertEqual(n.find("CreateFlags[@index='UseFood']").get('value'), '0')

    def test_fury_never_reduces_base_or_previous_rank(self):
        previous = [1 + .15 * n for n in range(1, 6)]
        for rank in range(1, 4):
            effects = self.xml.findall(f"CUpgrade[@id='KtFury{rank}']/EffectArray")
            multipliers = [float(n.get('Value')) for n in effects]
            self.assertEqual(len(multipliers), 5)
            self.assertTrue(all(a <= b for a, b in zip(previous, multipliers)))
            previous = multipliers
        self.assertEqual(previous, [1.21, 1.42, 1.63, 1.84, 1.84])


if __name__ == '__main__':
    unittest.main()
