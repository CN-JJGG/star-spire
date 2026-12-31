"""Leviathan contract tests against a disposable AP journey and real facilities."""
import json
import unittest
from unittest.mock import patch
from pathlib import Path
from test_victory_reward_optional import JourneyCase
from facility import Facility
import slay_kerrigan as kh
import slay_hero_training as training
from slay_kerrigan_catalog import TALENTS, relic_entries, ICONS
from slay_adventure_shop import record_victory
from slay_initial_relics import pending, choose_pending
from slay_adventure_gear import gear, available_catalog


class LeviathanTests(JourneyCase):
    async def asyncSetUp(self):
        self.s,self.c,_=self.open_journey([1],[1])
        self.c.slay_config.update(commander_mode=True,commander_id='kerrigan',races=['zerg'],
                                  enable_relics=True,run_seed=84152)
        for name in ('_persist_state','_request_live_item_refresh'):
            mock=patch.object(self.s,name,return_value=True)
            mock.start()
            self.addCleanup(mock.stop)
        self.d=kh.ledger(self.s,self.c)
        self.panel=Facility(self.s,self.c)

    def issue(self,op,key):
        token=f"kerrigan:{self.d.get('revision',0)}:{op}:{key}"
        self.assertTrue(self.panel.buy(token),token)
        self.assertFalse(self.panel.buy(token),token)

    def view(self):
        return kh.snapshot(self.s,self.c)

    def put_planet(self, n, world=2, sector=1):
        self.d['pending']=[dict(id=str(n),name='星球',world=world,sector=sector,won=n)]

    async def test_army_tiers_spend_once_and_share_the_training_budget(self):
        from slay_commanders import kerrigan_build
        s,c,d=self.s,self.c,self.d
        d.update(power=50,levels=19,queens=[1],extra=10)
        kh.credits(s,c,2000)
        wallet=s.credits(c)
        points=self.view()['points']
        self.assertEqual(kh.packet(s,c,1).split()[12:],['0'*16,'0'*28])
        self.issue('specialty',1)
        self.assertEqual(s.credits(c),wallet-300)
        self.assertEqual(self.view()['points'],points-2)
        self.assertEqual(kh.packet(s,c,1).split()[13],'1'+'0'*27)
        self.assertFalse(self.panel.buy('kerrigan:1:specialty:1'))
        d['power']=75
        self.issue('upgrade',1)
        self.assertFalse(self.panel.buy('kerrigan:2:specialty:1'))
        balance=kerrigan_build(s,c)[2]
        for i in (2,3,4):self.issue('specialty',i)
        self.issue('specialty',1)
        self.assertEqual(self.view()['evolution'],balance-3)
        self.assertEqual(kerrigan_build(s,c)[2],balance-3)
        self.assertEqual(s.credits(c),wallet-1600)
        self.assertEqual(self.view()['points'],points-10)
        self.assertFalse(self.panel.buy('kerrigan:6:specialty:1'))
        self.issue('queen',1)
        self.assertEqual(kh.packet(s,c,1).split()[13],'0'*28)
        self.assertEqual(kerrigan_build(s,c)[2],balance-3)
        d.update(json.loads(json.dumps(d)))
        self.issue('queen',1)
        self.assertEqual(kh.packet(s,c,1).split()[13],'2111'+'0'*24)
        self.assertEqual(s.credits(c),wallet-1600)
        self.assertEqual(self.view()['evolution'],balance-3)
        self.assertEqual(self.view()['points'],points-10)

    async def test_specialty_progress_round_trips_through_the_real_journey_file(self):
        s,c,d=self.s,self.c,self.d
        d.update(power=85,levels=25,extra=15,queens=[2],recruited=[2],up=[2])
        kh.credits(s,c,1500)
        before=self.view()
        with patch.object(s,'_state_file',return_value=self.run/'slay_state.json'), \
             patch.object(s,'_persist_state',s._write_local_state):
            for rev,skill in enumerate((28,5,6,7,28)):
                token=f"kerrigan:{rev}:specialty:{skill}"
                self.assertTrue(self.panel.buy(token))
                c.slay_state=s._load_local_state(c)
                self.assertFalse(self.panel.buy(token))
        restored=self.view()
        self.assertEqual(restored['revision'],5)
        self.assertEqual(restored['wallet'],before['wallet']-1600)
        self.assertEqual(restored['evolution'],before['evolution']-3)
        self.assertEqual(restored['points'],before['points']-8)
        self.assertEqual(kh.packet(s,c,1).split()[13],'0000111'+'0'*20+'2')

    async def test_each_queen_and_skill_gate_matches_wire_order(self):
        s,c,d=self.s,self.c,self.d
        d.update(power=100,levels=90,extra=100,recruited=list(range(2,9)),up=list(range(1,9)))
        kh.credits(s,c,20000)
        wallet=s.credits(c)
        for i,skills in enumerate(((1,2,3,4),(5,6,7,28),(8,9,10),(11,12,13),
                                   (14,15,16),(17,18,19,20),(21,22,23),(24,25,26,27)),1):
            d['queens']=[i]
            quotes=self.view()['queens'][i-1]['doctrine']
            self.assertEqual([int(q['id']) for q in quotes],list(skills))
            self.assertEqual(kh.packet(s,c,1).split()[13],'0'*28)
            expected=['0']*28
            for rank in (1,2):
                for skill in skills:
                    if rank==1 and skill!=skills[0]:
                        self.assertFalse(self.panel.buy(f"kerrigan:{d['revision']}:specialty:{skills[0]}"))
                    self.issue('specialty',skill)
                    expected[skill-1]=str(rank)
                    self.assertEqual(kh.packet(s,c,1).split()[13],''.join(expected))
        self.assertEqual(kh.doctrine_cost(d),(56,84))
        self.assertEqual(s.credits(c),wallet-19600)

    async def test_old_per_unit_purchases_keep_their_paid_points_on_upgrade_and_reload(self):
        s,c,d=self.s,self.c,self.d
        d.update(power=80,levels=25,extra=15,queens=[1],up=[1],
                 specialty={'1':2,'2':1,'3':1,'4':1})
        kh.credits(s,c,1800)
        before=self.view()
        self.assertEqual(kh.doctrine_cost(d),(4,2))
        self.assertEqual(before['doctrineCosts'],((300,2),(400,3)))
        self.issue('specialty',2)
        d.update(json.loads(json.dumps(d)))
        self.issue('specialty',3)
        self.assertEqual(kh.doctrine_cost(d),(4,8))
        self.assertEqual(self.view()['points'],before['points'])
        self.assertEqual(self.view()['evolution'],before['evolution']-6)
        self.assertEqual(self.view()['wallet'],before['wallet']-800)

    async def test_old_whole_queen_purchase_is_credited_without_changing_cost(self):
        s,c,d=self.s,self.c,self.d
        d.update(power=80,levels=25,queens=[1,2],recruited=[2],up=[1,2],doctrine={'1':2,'2':1})
        kh.credits(s,c,500)
        self.assertEqual(kh.doctrine_cost(d),(4,5))
        self.assertEqual(kh.packet(s,c,1).split()[13],'2222111'+'0'*20+'1')
        self.issue('specialty',28)
        d.update(json.loads(json.dumps(d)))
        self.assertEqual(kh.doctrine_cost(d),(4,8))
        self.assertEqual(kh.packet(s,c,1).split()[13],'2222111'+'0'*20+'2')
        self.assertFalse(self.panel.buy('kerrigan:1:doctrine:1'))

    async def test_army_research_shares_live_quotes_with_training_and_survives_reset(self):
        s,c,d=self.s,self.c,self.d
        d.update(power=75,levels=19,queens=[1],up=[1],extra=10)
        kh.credits(s,c,2000)
        for i in (1,2,3,4):self.issue('specialty',i)
        initial=self.view()['evolution']
        for _ in range(initial-8):
            self.assertTrue(self.panel.allocate('life',1))
        book=training.data(s,c).setdefault('training',{}).setdefault('kerrigan',{})
        book.update(offer_cycle=s.victory_count(c),offers=[13])
        def offer():
            frame=self.panel.snapshot()
            self.assertEqual(frame['remaining'],frame['leviathan']['evolution'])
            return frame['training']['rows'][0]
        row=offer()
        self.assertEqual(row['price'],7)
        self.assertTrue(self.panel.buy(row['token']))
        self.assertEqual(self.view()['evolution'],1)
        self.assertFalse(self.panel.buy('kerrigan:4:specialty:1'))
        self.assertTrue(self.panel.buy(offer()['undo']))
        stale=offer()['token']
        self.assertTrue(stale)
        self.issue('specialty',1)
        self.assertEqual(self.view()['evolution'],5)
        self.assertFalse(self.panel.buy(stale))
        self.assertEqual(offer()['status'],'点数不足')
        self.assertTrue(self.panel.allocate('reset',0))
        self.assertEqual(self.view()['evolutionSpent'],3)
        self.assertEqual(self.view()['evolution'],initial-3)
        self.assertTrue(self.panel.buy(offer()['token']))
        self.assertEqual(self.view()['evolution'],initial-10)

    async def test_seal_unlocks_eligibility_but_does_not_buy_army_research(self):
        s,c,d=self.s,self.c,self.d
        gear(s,c)['relics']=['kh_swarm_9']
        d.update(power=10,extra=8,queens=[1])
        kh.credits(s,c,2000)
        self.assertFalse(self.panel.buy('kerrigan:0:specialty:1'))
        self.assertFalse(self.panel.buy('kerrigan:0:specialty:5'))
        self.issue('seal',1)
        self.assertEqual(kh.packet(s,c,1).split()[13],'0'*28)
        for i in (1,2,3,4):self.issue('specialty',i)
        self.assertTrue(self.panel.allocate('life',1))
        self.assertLess(self.view()['evolution'],2)
        self.assertFalse(self.panel.buy('kerrigan:5:specialty:1'))
        d['levels']=10
        self.issue('specialty',1)
        self.assertEqual(kh.packet(s,c,1).split()[13],'2111'+'0'*24)
        self.issue('seal',1)
        self.assertEqual(kh.packet(s,c,1).split()[13],'0'*28)
        d.update(ranks={'36':1})
        self.assertEqual(kh.packet(s,c,1).split()[13],'1111'+'0'*24)
        self.issue('reset','all')
        self.assertEqual(kh.packet(s,c,1).split()[13],'0'*28)
        self.assertEqual(kh.doctrine_cost(d),(8,3))
        self.issue('seal',1)
        self.assertEqual(kh.packet(s,c,1).split()[13],'2111'+'0'*24)

    async def test_army_research_insufficient_funds_and_failed_save(self):
        s,c,d=self.s,self.c,self.d
        d.update(power=100,queens=[1],doctrine={'1':True,'3':2,'2':7,'01':2},
                 specialty={'2':True,'3':-4,'5':2,'01':2,'29':1},ranks={'1':1})
        self.assertEqual(kh.doctrine_cost(d),(0,0))
        self.assertFalse(self.panel.buy('kerrigan:0:specialty:1'))
        d['extra']=10
        s.state(c)['spent']=s.credits(c)+500
        self.assertFalse(self.panel.buy('kerrigan:0:specialty:1'))
        kh.credits(s,c,5000)
        old=s.credits(c)
        with patch.object(s,'_persist_state',side_effect=OSError('IO')):
            with self.assertRaises(OSError):
                self.panel.buy('kerrigan:0:specialty:1')
        self.assertEqual(s.credits(c),old)
        self.assertEqual(kh.doctrine_cost(kh.ledger(s,c)),(0,0))

    async def test_all_routes_reach_finale_even_with_deaths(self):
        # No bonus from side objectives, map factors, relics or deathless play.
        for route,(_,reward) in kh.DISPOSITIONS.items():
            for died in (0,1):
                d={}
                for n in range(1,24):
                    sector=(n-1)//7+1
                    gain=6 if sector==4 else 3 if n%7==0 else 1
                    kh.power_change(d,gain-died,sector)
                    old=d['power']
                    kh.power_change(d,reward,sector,n)
                    self.assertGreaterEqual(d['power'],old)
                    if n in dict(kh.MILESTONES):
                        self.assertGreaterEqual(d['power'],dict(kh.MILESTONES)[n],(route,n))
                    if n==7:self.assertLessEqual(d['power'],31)
                    if n==14:self.assertLessEqual(d['power'],62)
                self.assertEqual(d['power'],100,(route,died))

    async def test_power_thresholds_carry_and_legacy_ledger(self):
        d=self.d
        d.update(power=29,overflow=19)
        self.assertEqual(kh.power_change(d,2,1),1)
        self.assertEqual(d['half'],1)
        self.assertEqual(kh.power_change(d,1,1),1)
        self.assertEqual(d['half'],0)
        d.update(power=99)
        kh.power_change(d,2,3)
        self.assertEqual((d['power'],d['overflow']),(100,20))
        d.pop('conquest_version')
        d.pop('army')
        d.pop('wins')
        d.update(history=[dict(world=w,action=action) for w,action in ((2,'hold'),(1,'infect'),(3,'hold'))])
        kh.ledger(self.s,self.c)
        self.assertEqual((d['army'],d['overflow'],d['wins']),([1,1],40,3))
        old=json.dumps(d,sort_keys=True)
        kh.ledger(self.s,self.c)
        self.assertEqual(json.dumps(d,sort_keys=True),old)

    async def test_occupation_income_and_third_world(self):
        s,c,d=self.s,self.c,self.d
        gear(s,c)['relics']=['kh_swarm_11']
        for n,world in enumerate((2,1,8),1):
            self.put_planet(n,world)
            self.issue('planet',f'{n}.hold.0')
        self.assertEqual(d['power'],9)
        self.assertEqual(d['extra'],1)
        self.assertTrue(pending(s,c)[-1]['kh'])
        self.assertEqual(s.state(c)['rooms']['credit_bonus'],225)
        self.assertEqual(kh.income(d),85)
        for i in range(12):
            before=s.state(c)['rooms']['credit_bonus']
            kh.victory(s,c,1,developer=True)
            self.assertEqual(s.state(c)['rooms']['credit_bonus']-before,85)
            if i==9:self.assertEqual(kh.income(d),0)
        self.assertEqual(kh.income(d,{11}),0)

    async def test_company_research_and_command_cards(self):
        import slay_kerrigan_army as lab
        import slay_kerrigan_field as field
        from slay_commanders import BROOD_WAR_MERCS
        from xml.etree import ElementTree as et

        s,c,d=self.s,self.c,self.d
        with patch.object(s,'_logic_owned_item_counts',return_value={}):
            self.assertEqual(lab.profile(s,c,d),"")
            self.assertFalse(lab.research(s,c,d,"0.2"))
        with patch.object(s,'_logic_owned_item_counts',return_value=dict.fromkeys(BROOD_WAR_MERCS,1)):
            kh.credits(s,c,100000)
            for _ in range(2):
                lab.award(s,c,d,15,2)
            for i in range(4):
                self.assertEqual(lab.teams(s,c,d)[i]['wins'],1)
                self.assertFalse(lab.research(s,c,d,f"{i}.10"))
                for k in (2,5,6,9,10):
                    self.issue("research",f"{i}.{k}")
                wallet=s.credits(c)
                self.issue("research",f"{i}.11")
                self.assertEqual(s.credits(c),wallet)
                options=lab.teams(s,c,d)[i]["options"]
                self.assertTrue(options[11]["active"])
                self.assertFalse(options[10]["active"])
            self.assertEqual(lab.profile(s,c,d)," "+str(sum(1<<k for k in (0,1,2,5,6,9,11)))*4)
        cards=field.command_cards()
        catalog=et.fromstring("<Catalog>"+field.catalog()+"</Catalog>")
        self.assertEqual(len(catalog.findall("CAbilEffectTarget")),21)
        self.assertEqual(len(lab.SPECIALTIES),28)
        self.assertEqual([len(team["tech"]) for team in lab.COMPANIES],[12]*4)
        automatic=set()
        for key in field.SKILLS:
            self.assertIsNotNone(cards.find(f".//LayoutButtons[@Face='KaCast{key}']"))
            ability=catalog.find(f"CAbilEffectTarget[@id='KaCast{key}']")
            if ability.find("Flags[@index='AutoCast'][@value='1']") is not None:
                automatic.add(key)
                self.assertIsNotNone(ability.find("Flags[@index='AutoCastOn'][@value='1']"))
                self.assertIsNotNone(ability.find("AutoCastFilters"))
            if key>=18:
                self.assertEqual(ability.find("Cost/Cooldown").get("Location"),"Player")
        self.assertEqual(automatic,set(range(1,22))-{5,15,20,21})
        self.assertIsNone(cards.find("CUnit[@id='AP_ZergMercenaryCompound']"))
        for unit in ("AP_Baneling","AP_SwarmHostBurrowed","AP_SwarmHostRooted"):
            page=cards.find(f"CUnit[@id='{unit}']/CardLayouts[@CardId='KaPs']")
            faces={b.get('Face') for b in page.findall("LayoutButtons[@Type='Passive']")}
            self.assertEqual(len([f for f in faces if f.startswith('AP_')]),2)
            self.assertTrue({f'KaBond{q}' for q in range(1,9)} <= faces)
            self.assertEqual(sum(f.startswith('KaSpec') for f in faces),6 if unit=='AP_Baneling' else 3)
            self.assertIsNotNone(page.find("LayoutButtons[@Type='CancelSubmenu'][@Row='2'][@Column='4']"))

    async def test_army_choices_migration_caps_and_wire(self):
        s,c,d=self.s,self.c,self.d
        gear(s,c)['relics']=['kh_swarm_10']
        for i in range(1,21):
            self.put_planet(i)
            offers=self.view()['pending'][0]['squads']
            self.assertEqual(len({row['id'] for row in offers}),2)
            self.assertEqual(offers,kh.army_offers(c,json.loads(json.dumps(d['pending'][0])),{10}))
            self.assertFalse(self.panel.buy(f"kerrigan:{d.get('revision',0)}:planet:{i}.infect.0"))
            self.issue('planet',f"{i}.infect."+offers[0]['id'])
        self.assertEqual(len(self.view()['army']),20)
        self.assertEqual(d['extra'],10)
        self.assertEqual(kh.packet(s,c,1).split()[11],'81'+''.join(map(str,d['army'])))
        before=d['army'].copy()
        self.put_planet(21)
        new=next(row['id'] for row in self.view()['pending'][0]['squads'] if int(row['id'])!=before[19])
        for bad in ('9-1',new+'-21',new+'-0',new,new+'-01'):
            self.assertFalse(self.panel.buy(f"kerrigan:{d['revision']}:planet:21.infect.{bad}"))
        self.issue('planet',f'21.infect.{new}-20')
        self.assertEqual(d['army'],before[:19]+[int(new)])
        self.put_planet(22)
        self.issue('planet','22.infect.0')
        self.assertEqual(d['army'],before[:19]+[int(new)])
        self.assertEqual(s.state(c)['rooms']['credit_bonus'],150)
        self.put_planet(23,3)
        self.issue('planet','23.hold.0')
        self.assertEqual(len(d['army']),20)
        self.assertEqual(s.state(c)['rooms']['credit_bonus'],325)

    async def test_swallow_cadence_and_spare_does_not_remove_seats(self):
        d=self.d
        d['power']=75
        initial=self.view()['slots']
        for n in range(1,5):
            self.put_planet(n,9,3)
            genes=self.view()['pending'][0]['genes']
            self.assertEqual(bool(genes),bool(n%2))
            self.issue('planet',f'{n}.eat.'+(genes[0]['id'] if genes else '0'))
        self.assertEqual(len(d['genes']),2)
        self.assertEqual(d['levels'],8)
        self.put_planet(5,9,3)
        self.issue('planet','5.spare.0')
        self.assertEqual(self.view()['slots'],initial)
        self.assertEqual(kh.packet(self.s,self.c,1).split()[6],'1')
        self.assertEqual(d['power'],85)
        kh.victory(self.s,self.c,1,developer=True)
        self.assertEqual(kh.packet(self.s,self.c,1).split()[6],'0')

    async def test_swarm_combat_trigger_contracts(self):
        import xml.etree.ElementTree as ET
        root=Path(kh.__file__).parent
        native=(root/'SpireKerriganSwarm.galaxy').read_text('utf8')
        catalog=ET.parse(root/'SpireKerriganSwarm.xml')
        for key in ('KaWait1','KaWait46','KaMark14','KaCount6','KaShield15','KaGuard25'):
            self.assertIsNotNone(catalog.find(f"CBehaviorBuff[@id='{key}']"))
        damage=native.split('bool KaDamage(bool test,bool run){',1)[1].split('bool KaBattery',1)[0]
        shot=native.split('void KaArmyShot(',1)[1].split('void KaMercShot(',1)[0]
        self.assertEqual(catalog.find("CBehaviorBuff[@id='KaShield15']/DamageResponse").get('ModifyLimit'),'15')
        self.assertIn('t==1&&KhQueen[1]){KaRaiderShield(v);',damage)
        self.assertIn('!KaOnce(u,8,30.0)',native)
        self.assertIn('KaShield(u,15,4.0)',native)
        self.assertIn('if(KaType(u)==1){KaRaiderShield(u);}',native)
        self.assertIn('!UnitHasBehavior(h,"KaShield15")',native)
        self.assertNotIn('KaOnce(h,8,10.0)',shot)
        self.assertIn('KaPierce(h,v,4.0,0.55*d,3,false)',shot)
        self.assertIn('extra+=0.30*d',shot)
        self.assertIn('KaOnce(h,46,10.0)',native)
        self.assertIn('KaOnce(h,50,8.0)',native)
        for suffix in "abc":
            self.assertIn(f'KaRaiderShield(DataTableGetUnit(true,"Kal"+k+"{suffix}"))',native)
        self.assertIn('UnitBehaviorCount(best,"KaCount6")>=120&&KaOnce(best,22,4.0)',native)

    async def test_swarm_persistent_zone_contracts(self):
        import re
        import xml.etree.ElementTree as ET
        root=Path(kh.__file__).parent
        native=(root/'SpireKerriganSwarm.galaxy').read_text('utf8')
        area=native.split('const int KaFieldCapacity=',1)[1].split('void KaPierce(',1)[0]
        self.assertNotIn('Wait(',area)
        self.assertNotIn('SpireNightPaused){return;',area)
        self.assertIn('ActorScopeKill(KaFieldScope[i])',area)
        self.assertIn('KaZonePosition(KaFieldRing[i],p)',area)
        self.assertIn('KaZonePosition(KaFieldFx[i],p)',area)
        self.assertIn('KaFieldLast[i]=now',area)
        self.assertIn('KaZone(u,p,null,2,5)',native)
        self.assertIn('KaZone(h,p,null,2,5)',native)
        self.assertIn('KaZoneSource(KaFieldCaster[slot])',area)
        self.assertIn('KaOnce(v,46+kind,0.95)',area)
        self.assertIn('KtHit(h,v,15.0,0)',area)
        calls={(int(k),int(t)) for k,t in re.findall(r'KaZone\([^;]*?,(\d+),(\d+)\);',native)}
        self.assertEqual(calls,{(2,5),(5,6),(6,5),(7,5),(14,8),(16,8),(21,10),(22,12),(23,5),(25,3)})
        fx=ET.parse(root/'SpireKerriganZones.xml')
        import slay_kerrigan_swarm
        published=ET.fromstring(slay_kerrigan_swarm.catalog())
        for actor in fx.getroot():
            self.assertEqual(len(published.findall(f"{actor.tag}[@id='{actor.get('id')}']")),1)
        loop=fx.find("CActorModel[@id='KhStasisLoop']")
        self.assertEqual(loop.find("Model").get('value'),'AP_HotSBioStasisBlob')
        self.assertEqual({event.get('Terms') for event in loop.findall('On')},
                         {'Behavior.KhStasis.On','Behavior.KhStasis.Off','UnitDeath'})
        for actor,model in [('KaZoneAcid','AP_NoxiousCloud'),('KaZoneHeal','AP_QueenBurstHealModel')]:
            row=fx.find(f"CActorModel[@id='{actor}']")
            self.assertEqual(row.find('Model').get('value'),model)
            self.assertIn('PlayForever',row.find('On').get('Send'))
        self.assertEqual(fx.find("CActorSplat[@id='KaZoneFootprint']/HoldTime").get('value'),'-1')
        self.assertIn('KaZoneActor(i,"KaZoneAcid",p,r/3.0',area)
        self.assertIn('KaZoneActor(i,"KaZoneFootprint",p,r,',area)
        # Shift cast phase against the shared timer and pause mid-effect.
        for delay in (0,1,2,3):
            for duration in (5,6,8,10,12):
                left=16*duration
                count=1
                due=16
                now=delay
                previous=0
                while left>0:
                    step=now-previous
                    previous=now
                    if not 32<=now<64:
                        left-=step
                        due-=step
                        if due<=0 and left>0:
                            due+=16
                            count+=1
                    now+=4
                self.assertEqual(count,duration)
                self.assertGreaterEqual(previous,16*duration+32)

    async def test_perception_research(self):
        from slay_checkpoint_cards import eligible_cards
        from slay_hero_level_caps import grantable, research_cap
        from slay_zerg_research import command, PERCEPTION
        from slay_meta_tech import TECH
        from slay_kerrigan_combat import catalog, strings
        from xml.etree import ElementTree
        s,c=self.s,self.c
        self.assertEqual((TECH[PERCEPTION][2],research_cap(s,PERCEPTION,c)),(1,1))
        self.assertTrue(Path(s.shop_entry_icon(PERCEPTION)).is_file())
        self.assertTrue(s.can_buy_shop_item(c,PERCEPTION))
        self.assertEqual(grantable(s,c,[PERCEPTION,PERCEPTION]),[PERCEPTION])
        self.assertEqual(s.price_for_item(PERCEPTION,c),s.price_for_item("Progressive Feeding Rooms",c))
        self.assertIn(PERCEPTION,eligible_cards(s,c))
        self.assertEqual(command(s,c).split('@')[1][36],'0')
        s.state(c)['purchases'][PERCEPTION]=1
        self.assertEqual(command(s,c).split('@')[1][36],'1')
        self.assertFalse(s.can_buy_shop_item(c,PERCEPTION))
        self.assertNotIn(PERCEPTION,eligible_cards(s,c))
        c.slay_config['commander_id']='stukov'
        self.assertEqual(command(s,c).split('@')[1][36],'0')
        s.state(c)['purchases'].pop(PERCEPTION)
        self.assertFalse(s.can_buy_shop_item(c,PERCEPTION))
        self.assertNotIn(PERCEPTION,eligible_cards(s,c))
        node=ElementTree.fromstring(catalog()).find("CBehaviorBuff[@id='KtPerception']")
        self.assertEqual(node.get('parent'),'Detector11')
        for locale in ('zhCN','enUS'):
            self.assertTrue(strings(locale)[node.find('Tooltip').get('value')])

    async def test_three_rank_zerg_research_shop_rewards_armory_and_legacy(self):
        from inventory import Inventory
        from slay_checkpoint_cards import eligible_cards
        from slay_hero_level_caps import grantable, research_cap
        from slay_meta_tech import active_level
        from slay_zerg_research import command
        s,c=self.s,self.c
        names=['Progressive Feeding Rooms','Progressive Resistant Colonies','Progressive Territorial Warfare']
        for n in names:
            self.assertEqual((s._item_table()[n].quantity,research_cap(s,n,c)),(3,3))
        for level in (2,3,4,10,15):
            with self.subTest(level=level):
                purchases=s.state(c)['purchases']={**dict.fromkeys(names,level),'Spine Crawler':1}
                expected=min(level,3)
                allowed=names if level==2 else []
                self.assertEqual([n for n in names if s.can_buy_shop_item(c,n)],allowed)
                cards=eligible_cards(s,c)
                self.assertEqual([n for n in names if n in cards],allowed)
                self.assertEqual(grantable(s,c,names*2),allowed)
                self.assertEqual(active_level(s,c,names[0]),expected)
                payload=command(s,c).split('@')[1]
                self.assertEqual([int(payload[i]) for i in (1,23,24)],[expected]*3)
                counts={row['name']:row['count'] for row in Inventory(s,c).snapshot()['rows']}
                self.assertEqual([counts[n] for n in ('渐进式哺育室','抗性集群','领地战争')],[expected]*3)
                self.assertEqual([purchases[n] for n in names],[level]*3)

    async def test_legacy_reckless_shop_ranks_and_ability_packet(self):
        from slay_hero_level_caps import research_cap, research_maxed
        s,c=self.s,self.c
        from slay_zhcn import tr
        self.assertIn('移速提高6%、攻速提高12%',tr(s.PROGRESSION_DESCRIPTIONS[s.KERRIGAN_RECKLESS_SPEED]))
        self.assertIn('最大能量提高18%',tr(s.PROGRESSION_DESCRIPTIONS[s.KERRIGAN_RECKLESS_POWER]))
        for count in (0,1,2,3,4,255):
            purchases=s.state(c)['purchases']={s.KERRIGAN_UNLOCK:1}
            for name in (s.KERRIGAN_RECKLESS_SPEED,s.KERRIGAN_RECKLESS_POWER):
                purchases[name]=count
                self.assertEqual(research_cap(s,name,c),3)
                self.assertEqual(research_maxed(s,c,name),count>=3)
                if count>=3:self.assertFalse(s.can_buy_shop_item(c,name))
            flags=s.kerrigan_upgrade_flags(c)
            self.assertEqual((flags&255,(flags>>8)&255),(min(3,count),)*2)
            self.assertEqual(purchases[s.KERRIGAN_RECKLESS_SPEED],count)
        speed=next(t for t in self.panel.snapshot()['traits'] if t['key']=='speed')
        self.assertEqual(speed['step'],-0.05)

    async def test_direct_larva_unlock_transmitted_without_intermediate_unit(self):
        from worlds.sc2.client import calculate_items
        from worlds.sc2.mission_tables import SC2Race
        from worlds.sc2.item import ZergItemType
        s,c=self.s,self.c
        c.slot_data_version=4
        c.slay_config['format_version']=35
        for i,name in ((0,'Impaler'),(1,'Lurker'),(2,'Brood Lord'),(3,'Viper'),(6,'Guardian'),(7,'Devourer')):
            s.state(c)['purchases']={s.KERRIGAN_UNLOCK:1,name:1}
            words=s.apply_purchased_kerrigan_tech(c,calculate_items(c)[SC2Race.ZERG])
            self.assertEqual(words[ZergItemType.Morph.flag_word],1<<i,name)
            self.assertEqual(words[ZergItemType.Unit.flag_word],0,name)

    async def test_old_save_and_facility(self):
        view=self.panel.snapshot()['leviathan']
        self.assertEqual(len(view['talents']),48)
        self.assertEqual(view['slots'],1)
        self.assertTrue(view['queens'][0]['active'])
        for r in view['queens']+view['forms']+view['talents']:
            self.assertTrue(Path(r['icon']).is_file(),r['icon'])
        for row in relic_entries().values():
            self.assertTrue((ICONS.parent/row['icon']).is_file())
        self.assertFalse(self.panel.buy('kerrigan:0:queen:2'))
        self.issue('queen',1)
        self.assertFalse(self.panel.buy('kerrigan:1:queen:2'))
        self.assertEqual('00000000',kh.packet(self.s,self.c,1).split()[1][48:56])
        self.assertEqual([q['id'] for q in view['queens'] if q['unlocked']],['1'])
        self.c.slay_config['commander_id']='stukov'
        self.assertFalse(self.panel.buy('kerrigan:2:queen:2'))

    async def test_queen_shelf_payments_and_receipts(self):
        s,c=self.s,self.c
        s.state(c).setdefault("rooms",{})["credit_bonus"]=10000
        bought=set()
        self.d['power']=100
        with patch.object(s,'victory_count',return_value=0) as cycle:
            for n in range(7):
                cycle.return_value=n
                frame=self.panel.snapshot()
                queen,=[q for q in frame['leviathan']['queens'] if q['onSale']]
                i=int(queen['id'])
                self.assertFalse(queen['unlocked'])
                self.assertNotIn(i,bought)
                offer,=[o for o in frame['offers'] if o['name'].startswith('虫母招募')]
                self.assertTrue(offer['eligible'])
                self.assertTrue(Path(offer['icon']).is_file())
                self.assertIn(queen['name'],offer['name'])
                self.assertEqual(offer['price'],queen['price'])
                self.assertEqual(offer['quality'],kh.QUEEN_QUALITY[i-1])
                self.assertEqual(offer['queenId'],queen['id'])
                before=s.credits(c)
                self.assertTrue(self.panel.buy(offer['token']))
                self.assertFalse(self.panel.buy(offer['token']))
                self.assertEqual(before-s.credits(c),offer['price'])
                bought.add(i)
                c.slay_state=json.loads(json.dumps(c.slay_state))
                self.d=kh.ledger(s,c)
                fresh=Facility(s,c)
                sold=fresh.snapshot()
                after=sold['leviathan']['queens'][i-1]
                self.assertTrue(after['unlocked'])
                self.assertFalse(after['active'] or after['onSale'])
                self.assertFalse(next(o for o in sold['offers'] if o['name']==offer['name'])['eligible'])
                self.issue('queen',i)
                self.assertEqual(kh.packet(s,c,1).split()[1][48+i-1],'1')
                self.issue('queen',i)
                self.assertEqual(kh.packet(s,c,1).split()[1][48+i-1],'0')
            self.assertEqual(bought,set(range(2,9)))
            cycle.return_value=7
            self.assertFalse(set(self.panel.stock()['offers']) & set(kh.QUEEN_TECH))
            self.assertFalse(set(s.state(c).get('purchases',{})) & set(kh.QUEEN_TECH))

    async def test_queen_migration_stale_quotes_and_save_rollback(self):
        s,c=self.s,self.c
        s.state(c).setdefault("rooms",{})["credit_bonus"]=10000
        shelf=self.panel.stock()
        old=[n for n in shelf['offers'] if n not in kh.QUEEN_TECH]
        shelf.update(offers=list(old),sold=old[:1])
        shelf.pop('queen_seen')
        frame=self.panel.snapshot()
        self.assertEqual(shelf['offers'][:-1],old)
        self.assertEqual(shelf['sold'],old[:1])
        row,=[o for o in frame['offers'] if 'queenId' in o]
        before=s.credits(c)
        with patch.object(s,'_persist_state',return_value=False),self.assertRaises(OSError):
            self.panel.buy(row['token'])
        self.assertEqual(kh.ledger(s,c)['recruited'],[])
        self.assertEqual(self.panel.stock()['sold'],old[:1])
        self.assertEqual(s.credits(c),before)
        retry,=[o for o in self.panel.snapshot()['offers'] if 'queenId' in o]
        with patch.object(s,'victory_count',return_value=shelf['cycle']+1):
            self.assertFalse(self.panel.buy(retry['token']))
            self.assertEqual(kh.ledger(s,c)['recruited'],[])
            self.assertEqual(s.credits(c),before)

    async def test_recruitment_does_not_restore_stale_abilities(self):
        self.s.state(self.c).setdefault('rooms',{})['credit_bonus']=10000
        row,=[o for o in self.panel.snapshot()['offers'] if o.get('queenId')]
        key=int(row['queenId'])
        self.d.update(power=100,queens=[1,key],up=[key],seal=key)
        self.assertTrue(self.panel.buy(row['token']))
        queen=self.view()['queens'][key-1]
        self.assertTrue(queen['unlocked'])
        self.assertFalse(queen['active'] or queen['marked'] or queen['upgraded'])
        self.assertEqual(kh.packet(self.s,self.c,1).split()[1][48:64],'1000000000000000')

    async def test_queen_rotation_without_purchase_and_other_pools(self):
        import slay_commanders as cmd
        keys=set(kh.QUEEN_TECH)
        self.assertTrue(keys.isdisjoint(cmd.facility_catalog(self.s,'kerrigan')))
        self.assertTrue(keys.isdisjoint(self.s._item_table()))
        rotation=[]
        with patch.object(self.s,'victory_count') as cycle:
            for n in range(7):
                cycle.return_value=n
                key,=keys.intersection(self.panel.stock()['offers'])
                self.assertIn(key,Facility(self.s,self.c).stock()['offers'])
                rotation.append(key)
        self.assertEqual(set(rotation),keys)
        self.assertEqual(self.d['recruited'],[])
        self.c.slay_config['commander_id']='raynor'
        self.assertFalse(keys.intersection(self.panel.stock()['offers']))

    async def test_legacy_appointments_refund_once_and_no_forged_bonuses(self):
        self.d.clear()
        self.d.update(power=100,extra=10,queens=[3,5],up=[3,5],seal=5,will=2)
        gear(self.s,self.c)['relics']=['kh_swarm_9','kh_swarm_1']
        self.s.state(self.c)['rooms']['disabled_items']=['relic::kh_swarm_9','kh_swarm_1']
        frame=self.view()
        self.assertTrue(frame['hasSeal'])
        self.assertEqual(frame['slots'],6)
        self.assertEqual(frame['points'],self.view()['points'])
        self.assertEqual(self.d['up'],[])
        self.assertEqual(self.d['queens'],[1])
        self.d.update(queens=[1,5,3,5],up=[3,5],seal=5,will=2)
        for op in ('queen','upgrade','seal','will'):
            self.assertFalse(self.panel.buy(f'kerrigan:0:{op}:5'))
        profile=kh.packet(self.s,self.c,1).split()
        self.assertEqual(profile[1][48:64],'1000000000000000')
        self.assertEqual(profile[7],'0')
        self.issue('seal',1)
        self.assertFalse(self.panel.buy('kerrigan:1:upgrade:1'))
        self.issue('seal',1)
        self.issue('upgrade',1)
        self.assertFalse(self.panel.buy('kerrigan:3:seal:1'))
        self.assertEqual(self.view()['points'],frame['points']-2)

    async def test_queen_difficulty_recheck_and_insufficient_funds(self):
        s,c=self.s,self.c
        c.slay_config.update(difficulty_preset=4)
        self.assertEqual([kh.queen_price(c,i) for i in range(1,9)],[0,450,600,350,600,350,450,250])
        c.slay_config.update(tech_price_5=900,shop_tech_price_percent=120)
        self.assertEqual(kh.queen_price(c,3),1080)
        with patch.object(s,'credits',return_value=10000) as balance:
            row,=[r for r in self.panel.snapshot()['offers'] if r['name'].startswith('虫母招募')]
            balance.return_value=row['price']-1
            self.assertFalse(self.panel.buy(row['token']))
            self.assertFalse(any(o['eligible'] for o in self.panel.snapshot()['offers'] if o['name']==row['name']))
            balance.return_value=row['price']
            row=next(o for o in self.panel.snapshot()['offers'] if o['name']==row['name'])
            self.assertTrue(row['eligible'])
            c.slay_config['shop_tech_price_percent']=100
            self.assertFalse(self.panel.buy(row['token']))
            self.assertEqual(self.d['recruited'],[])
            self.assertFalse(self.panel.stock()['sold'])

    async def test_receipts_and_genes(self):
        for _ in range(2):record_victory(self.s,self.c,1)
        self.assertEqual(len(self.d['pending']),1)
        self.assertEqual(self.d['power'],1)
        self.assertFalse(self.panel.buy('kerrigan:1:planet:1.eat.99'))
        g=self.view()['pending'][0]['genes'][0]['id']
        self.issue('planet','1.eat.'+g)
        self.assertEqual(self.d['genes'],[int(g)])
        self.assertEqual(self.d['power'],3)
        self.assertEqual(self.d['levels'],2)
        record_victory(self.s,self.c,2,played=False)
        self.assertEqual(self.d['pending'],[])
        self.assertEqual(json.loads(json.dumps(self.d)),self.d)

    async def test_exhausted_bonus_gene_offer_matches_compensation(self):
        self.d.update(genes=list(range(1,13)),pending=[dict(id='1b',world=4,bonus=True,name='额外基因')])
        before=self.view()
        row,=before['pending']
        self.assertEqual(row['genes'],[])
        self.assertIn('1点异变点数',row['options'][0]['desc'])
        self.issue('planet','1b.eat.0')
        self.assertEqual(self.view()['points'],before['points']+1)
        self.assertEqual(self.d['pending'],[])

    async def test_destroy_only_grants_one_draft_after_four_with_relic(self):
        self.d['pending']=[dict(id='1',world=1,name='工业')]
        self.issue('planet','1.destroy.0')
        self.assertTrue(self.d['revenge'])
        self.assertEqual(self.s.state(self.c)['rooms']['credit_bonus'],300)
        self.assertFalse(pending(self.s,self.c))
        gear(self.s,self.c)['relics']=['kh_swarm_7']
        for n in range(2,7):
            self.d['pending']=[dict(id=str(n),world=4,name='原始')]
            self.issue('planet',f'{n}.destroy.0')
            self.assertEqual(len(pending(self.s,self.c) or []),int(n>=5))
        self.assertEqual(self.d['eater'],4)
        queue=pending(self.s,self.c)
        self.assertTrue(queue)
        self.assertTrue(queue[-1]['options'][0][0].startswith('relic::'))
        rid=queue[-1]['options'][0][0][7:]
        while pending(self.s,self.c):
            self.assertTrue(self.open_rewards(self.s,self.c).snapshot())
            self.assertTrue(choose_pending(self.s,self.c,0))
        self.assertIn(rid,gear(self.s,self.c)['relics'])

    async def test_every_talent_and_refund(self):
        for branch in range(4):
            self.d.clear()
            self.d['extra']=65
            for i in range(branch*12,branch*12+12):
                for _ in range(TALENTS[i][1]):self.issue('talent',i+1)
            self.assertTrue(set(kh.native_skills(self.s,self.c))<=set(training.NATIVE['kerrigan']))
            self.issue('undo',branch*12+12)
            self.issue('reset','all')
            self.assertFalse(self.view()['reset'])
            self.assertEqual(sum(kh.ranks(self.d)),0)
            self.assertFalse(kh.native_skills(self.s,self.c))

    async def test_innate_hero_has_shop_and_sends_learned_skills(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        s,c=self.s,self.c
        self.assertTrue(s._progression_owned(c,s.KERRIGAN_UNLOCK))
        self.assertFalse(s._logic_owned_item_counts(c).get(s.KERRIGAN_UNLOCK))
        self.d['levels']=50
        self.d['ranks']={'15':1}
        frame=self.panel.snapshot()
        self.assertEqual(len(frame['training']['rows']),4)
        offer=next(row for row in frame['training']['rows'] if row['token'])
        self.assertTrue(self.panel.buy(offer['token']))
        bot=SimpleNamespace(ctx=c,setup_done=True,slay_engine_ready=True,
                            slay_extensions_ready=False,chat_send=AsyncMock())
        await training.sync(bot)
        bot.chat_send.assert_not_awaited()
        bot.slay_extensions_ready=True
        await training.sync(bot)
        bot.chat_send.assert_awaited_once()
        command,hero,legacy,flags=bot.chat_send.await_args.args[0].split()
        self.assertEqual((command,hero,legacy,len(flags)),('?SpireHeroes','1','0',39))
        self.assertEqual(flags[6],'1')
        self.assertEqual(flags[int(offer['id'])-1],'1')
        bot.training_next=0
        await training.sync(bot)
        bot.chat_send.assert_awaited_once()

    async def test_skill_and_talent_packets_follow_the_same_switch(self):
        from slay_run_options import disabled_items
        self.d['ranks']={str(i):1 for i in range(1,49)}
        keys=training.NATIVE[training.K]
        self.assertTrue(training.tree_skills().isdisjoint(disabled_items(self.s,self.c)))
        self.assertEqual(kh.packet(self.s,self.c,1).split()[1][:48],'1'*48)
        off=self.s.state(self.c).setdefault('rooms',{}).setdefault('disabled_items',[])
        off.extend(training.tree_skills())
        code=kh.packet(self.s,self.c,1).split()[1]
        self.assertEqual(code[:48],''.join('0' if row[4] else '1' for row in TALENTS))
        self.assertEqual(sum(kh.ranks(self.d)),48)
        off.remove(keys[1])
        code=kh.packet(self.s,self.c,1).split()[1]
        self.assertTrue(all(code[i]=='1' for i,row in enumerate(TALENTS) if row[4]==1))

    async def test_forms_and_relics(self):
        gear(self.s,self.c)['relics']=['kh_swarm_'+str(i) for i in range(1,10)]+['overmind_sequence']
        self.d.update(extra=15,power=100,ranks={'36':1},recruited=[2,3,4,5],queens=[1,2,3,4,5],
            history=[dict(world=9,action='eat',name='虚空',desc='吞噬') for _ in range(3)])
        with patch.object(kh,'act',return_value=4):
            self.issue('form',4)
            self.assertEqual(self.view()['ultimateLimit'],3)
            self.assertFalse(any(r['available'] for r in self.view()['forms']))
        self.issue('seal',5)
        self.issue('will',3)
        self.issue('upgrade',1)
        packet=kh.packet(self.s,self.c,3)
        code=packet.split()[1]
        self.assertEqual(len(code),94)
        self.assertEqual(code[56:64],'10001000')
        self.assertEqual(code[64:73],'111111111')
        self.assertLess(len(packet),220)
        self.assertTrue(set(relic_entries())<=set(available_catalog(self.c,'relic',include_legendary=True)))
        self.c.slay_config.update(commander_id='raynor',races=['terran'])
        self.assertFalse(set(relic_entries())&set(available_catalog(self.c,'relic',include_legendary=True)))


    async def test_dispatch_and_battle_record(self):
        import slay_gear_rules as gear_rules
        import tempfile
        from slay_checkpoint_attempt import KEY
        s,c=self.s,self.c
        packets=gear_rules.mission_native_commands(s,c,1)
        self.assertEqual([p for p in packets if p.startswith('?SpireSwarm ')],[kh.packet(s,c,1)])
        battle=kh.mission_key(c,1)
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"report.SC2Bank"
            content=''.join(f'<Key name="{k}"><Value int="{v}"/></Key>' for k,v in
                            [('Battle',battle),('Guards',2),('Captains',3),('Died',1)])
            path.write_text(f'<Bank><Section name="Leviathan">{content}</Section></Bank>')
            with patch('slay_battle_potions.bank_paths',return_value=[path,path.with_name("gone")]):
                self.assertEqual(kh.freeze(c,2),{})
                row=kh.freeze(c,1)
                self.assertEqual(row['Captains'],3)
                c.slay_kh_attempt=441
                self.assertNotEqual(kh.mission_key(c,1),battle)
                self.assertEqual(kh.freeze(c,1),{})
                self.assertEqual(kh.packet(s,c,1).split()[8],str(kh.mission_key(c,1)))
        self.d.update(power=15)
        s.state(c).setdefault('rooms',{})[KEY]=dict(mid=1,kh_stats=row)
        record_victory(s,c,1)
        self.assertEqual(self.d['power'],15)
        self.assertIn('+75',self.d['last'])

    async def test_queued_retaliations_and_void_progression(self):
        d,s,c=self.d,self.s,self.c
        self.assertFalse(self.panel.buy('kerrigan:0:talent:01'))
        d['pending']=[dict(id=str(i),world=9,name='星球') for i in (60,61)]
        for i in (60,61):self.issue('planet',str(i)+'.destroy.0')
        self.assertEqual(d['revenge'],2)
        self.assertEqual(kh.packet(s,c,1).split()[5],'1')
        record_victory(s,c,1)
        self.assertEqual(d['revenge'],1)
        self.assertTrue(d['rift'])
        record_victory(s,c,2)
        self.assertFalse(d['revenge'])
        self.assertFalse(d['rift'])
        for sector,boss in ((3,True),(4,False)):
            self.assertEqual(kh._planet(c,1,dict(act=sector,boss=boss))['world'],9)
