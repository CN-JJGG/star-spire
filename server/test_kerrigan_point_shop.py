"""Use the real shop, recruit and item-grant paths in disposable journeys."""
import json
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from test_victory_reward_optional import JourneyCase
from facility import Facility
import slay_adventure_gear as gear
import slay_hero_training as training
import slay_kerrigan as kh


class KerriganPointShopTests(JourneyCase):
    async def asyncSetUp(self):
        self.s,self.c,_=self.open_journey([1],[1])
        self.c.slay_config.update(commander_mode=True,commander_id='kerrigan',races=['zerg'],
                                  enable_potions=True,enable_relics=True,run_seed=84152)
        for name in ('_persist_state','_request_live_item_refresh','victory_count'):
            mock=patch.object(self.s,name,return_value=0 if name=='victory_count' else True)
            setattr(self,name,mock.start())
            self.addCleanup(mock.stop)
        self.s.state(self.c).setdefault('rooms',{})['credit_bonus']=10000
        kh.ledger(self.s,self.c)['levels']=60
        self.panel=Facility(self.s,self.c)

    def book(self):
        return training.ledger(self.s,self.c,training.K)

    def view(self):
        return self.panel.snapshot()['training']

    @staticmethod
    def extra(frame,kind):
        return next(r for r in frame['extras'] if r['category']==kind)

    def cap_supplies(self,count):
        supplies=training.extra_pools(self.s,self.c)['consumable']
        self.s.state(self.c)['rooms']['disabled_items']=supplies[count:]

    async def test_migration_and_one_purchase_per_slot(self):
        s,c=self.s,self.c
        frame=self.view()
        skills=[r['id'] for r in frame['rows']]
        self.assertEqual(len(skills),4)
        pools=training.extra_pools(s,c)
        old=[pools['consumable'][0],pools['queen'][0]]
        self.book().update(spent=3,reserve=50,extras=dict(cycle=0,consumable=old[0],queen=old[1],sold=[]))
        before=training.packet(s,c)
        balance=training.kerrigan_build(s,c)[2]
        keys=[r['id'] for r in self.view()['extras']]
        self.assertEqual(keys[:2],old)
        self.assertEqual(len(set(keys)),4)
        self.assertEqual([r['id'] for r in self.view()['rows']],skills)
        paid=0
        for index,key in enumerate(keys):
            row=self.view()['extras'][index]
            self.assertEqual(row['id'],key)
            self.assertTrue(self.panel.buy(row['token']))
            self.assertFalse(self.panel.buy(row['token']))
            paid+=row['price']
            self.assertEqual(training.kerrigan_build(s,c)[2],balance-paid)
            self.assertEqual(training.packet(s,c),before)
            self.assertFalse(training.execute(s,c,'kerrigan',self.book()['revision'],0,'extra',key))
            c.slay_state=json.loads(json.dumps(c.slay_state))
            self.panel=Facility(s,c)
            rows=self.view()['extras']
            self.assertEqual([r['id'] for r in rows],keys)
            sold=rows[index]
            self.assertTrue(sold['owned'])
            self.assertEqual(sold['status'],'已招募' if key in kh.QUEEN_TECH else '本层已购')
            self.assertFalse(sold['token'] or sold['undo'])
        self.assertEqual(self.book()['spent'],3+paid)
        self.assertEqual(gear.gear(s,c)['support'],[gear.split(k)[1] for k in keys if k not in kh.QUEEN_TECH])
        self.assertEqual(kh.ledger(s,c)['recruited'],[kh.QUEEN_TECH[k] for k in keys if k in kh.QUEEN_TECH])
        self.victory_count.return_value=1
        fresh=self.view()['extras']
        self.assertEqual(len(fresh),4)
        self.assertFalse(set(keys).intersection(r['id'] for r in fresh))
        self.assertTrue(all(r['token'] and not r['owned'] for r in fresh))

    async def test_migrate_already_sold_and_recruited(self):
        s,c=self.s,self.c
        self.view()
        pools=training.extra_pools(s,c)
        potion,queen=pools['consumable'][0],pools['queen'][0]
        self.book()['extras']=dict(cycle=0,consumable=potion,queen=queen,sold=[potion])
        self.assertTrue(kh.recruit(s,c,queen))
        rows=self.view()['extras']
        self.assertEqual(len(rows),4)
        self.assertEqual([r['id'] for r in rows[:2]],[potion,queen])
        self.assertTrue(all(r['owned'] and not r['token'] for r in rows[:2]))
        self.assertEqual(self.book()['extras']['sold'],[potion,queen])
        self.assertEqual(self.view()['spent'],0)

    async def test_shared_draw_without_category_quotas(self):
        s,c=self.s,self.c
        pools=training.extra_pools(s,c)
        for n in range(5):
            with self.subTest(queens=n):
                self.victory_count.return_value=n
                s.state(c)['rooms']['disabled_items']=pools['consumable'][4-n:]+pools['queen'][n:]
                rows=self.view()['extras']
                self.assertEqual(len(rows),4)
                self.assertEqual({r['id'] for r in rows},set(pools['consumable'][:4-n]+pools['queen'][:n]))
        self.victory_count.return_value=5
        s.state(c)['rooms']['disabled_items']=pools['consumable'][1:]+pools['queen'][1:]
        self.assertEqual(len(self.view()['extras']),2)

    async def test_unrestricted_draw_and_unsold_slots(self):
        s,c=self.s,self.c
        counts=set()
        for cycle in range(24):
            self.victory_count.return_value=cycle
            rows=self.view()['extras']
            keys=[r['id'] for r in rows]
            self.assertEqual(len(keys),4)
            self.assertEqual(len(set(keys)),4)
            counts.add(sum(r['category']=='queen' for r in rows))
            self.assertEqual(keys,[r['id'] for r in self.view()['extras']])
        self.assertIn(0,counts)
        self.assertTrue(any(n>=2 for n in counts))
        not_offered=next(k for k in training.extra_pools(s,c)['consumable'] if k not in keys)
        self.assertFalse(training.execute(s,c,'kerrigan',self.book().get('revision',0),cycle,'extra',not_offered))
        self.assertEqual(self.view()['spent'],0)

    async def test_all_eligible_grants_and_prices(self):
        s,c=self.s,self.c
        pools=training.extra_pools(s,c)
        self.assertEqual(set(pools['queen']),set(kh.QUEEN_TECH))
        for kind,keys in pools.items():
            counts=Counter()
            for key in keys:
                with self.subTest(key=key):
                    row=training.extra_offer(s,kind,key)
                    counts[row['quality']]+=1
                    self.assertTrue(row['name'] and row['description'] and row['icon'])
                    self.assertTrue(Path(row['icon']).is_file(),row['icon'])
                    self.assertEqual(row['price'],training.EXTRA_COSTS[kind][row['quality']-1])
                    if kind=='consumable':
                        effect=gear.split(key)[1]
                        self.assertEqual(gear.catalog_entry(key)['relic_races'],['zerg'])
                        self.assertTrue(gear.add_gear(s,c,key))
                        self.assertEqual(gear.gear(s,c)['support'].pop(),effect)
            if kind=='consumable':
                self.assertEqual(counts,{1:9,2:7,3:4,4:2})
            else:
                self.assertEqual(counts,{2:1,3:2,4:2,5:2})

    async def test_no_double_charges_between_chamber_and_points(self):
        s,c=self.s,self.c
        frame=self.panel.snapshot()
        chamber,=[r for r in frame['offers'] if r.get('queenId')]
        extra=self.extra(frame['training'],'queen')
        self.assertNotEqual(kh.QUEEN_TECH[extra['id']],int(chamber['queenId']))
        self.cap_supplies(3)
        for use_points in (True,False):
            kh.ledger(s,c)['recruited']=list(range(2,8))
            self.victory_count.return_value+=1
            frame=self.panel.snapshot()
            chamber,=[r for r in frame['offers'] if r.get('queenId')]
            extra=self.extra(frame['training'],'queen')
            self.assertEqual(kh.QUEEN_TECH[extra['id']],int(chamber['queenId']))
            credits,points=s.credits(c),frame['remaining']
            first,second=(extra,chamber) if use_points else (chamber,extra)
            self.assertTrue(self.panel.buy(first['token']))
            self.assertFalse(self.panel.buy(second['token']))
            sold=self.panel.snapshot()
            self.assertEqual(s.credits(c),credits-(0 if use_points else chamber['price']))
            self.assertEqual(sold['remaining'],points-(extra['price'] if use_points else 0))
            self.assertEqual(self.extra(sold['training'],'queen')['status'],'已招募')
            self.assertFalse(any(r['eligible'] for r in sold['offers'] if r.get('queenId')))
            self.assertTrue(sold['leviathan']['queens'][7]['unlocked'])
            self.assertFalse(sold['leviathan']['queens'][7]['active'])
            self.victory_count.return_value+=1
            self.assertFalse(any(r['category']=='queen' for r in self.view()['extras']))

    async def test_full_slots_and_disabled_pool(self):
        s,c=self.s,self.c
        stored=gear.gear(s,c)
        for nightmare in (False,True):
            c.slay_config['nightmare']=nightmare
            stored['relics']=['supply_manifest']
            row=self.extra(self.view(),'consumable')
            stored['support']=['combat_1']*6
            wallet=s.credits(c)
            self.assertFalse(self.panel.buy(row['token']))
            locked=self.extra(self.view(),'consumable')
            self.assertEqual(locked['status'],'支援栏已满')
            self.assertFalse(locked['token'])
            self.assertEqual(s.credits(c),wallet)
            self.assertEqual(stored['support'],['combat_1']*6)
            stored['support'].clear()
        rows=self.view()['extras']
        s.state(c)['rooms']['disabled_items']=[r['id'] for r in rows]
        for r in rows:
            self.assertFalse(self.panel.buy(r['token']))
        self.assertEqual(len(self.view()['extras']),4)
        self.assertFalse({r['id'] for r in rows}.intersection(r['id'] for r in self.view()['extras']))
        self.assertEqual(self.view()['spent'],0)
        self.assertFalse(stored['support'])

    async def test_empty_pools_and_commander_isolation(self):
        s,c=self.s,self.c
        frame=self.view()
        ids=[row['id'] for row in frame['rows']]
        pools=training.extra_pools(s,c)
        disabled=[gear.catalog_entry(key)['native_consumable'] for key in pools['consumable']]
        s.state(c)['rooms']['disabled_items']=disabled+pools['queen']
        self.assertEqual(self.view()['extras'],[])
        self.assertEqual([row['id'] for row in self.view()['rows']],ids)
        c.slay_config.update(commander_id='stukov',stukov_experiments=True)
        with patch.object(training,'unlocked',return_value=True):
            stukov=training.snapshot(self.panel,{},60,60)
        self.assertNotIn('extras',stukov)
        self.assertEqual(len(stukov['rows']),4)
        self.assertFalse(training.execute(s,c,'kerrigan',0,0,'extra',pools['queen'][0]))

    async def test_expedition_skill_undo_never_refunds_extras(self):
        s,c=self.s,self.c
        c.slay_config.update(game_mode='expedition',enable_potions=False)
        frame=self.view()
        skill=next(r for r in frame['rows'] if r['token'])
        self.assertTrue(self.panel.buy(skill['token']))
        support=self.extra(self.view(),'consumable')
        self.assertTrue(self.panel.buy(support['token']))
        self.assertEqual(self.view()['spent'],skill['price']+support['price'])
        undo=next(r['undo'] for r in self.view()['rows'] if r['id']==skill['id'])
        self.assertTrue(self.panel.buy(undo))
        self.assertEqual(self.view()['spent'],support['price'])
        self.assertTrue(self.extra(self.view(),'consumable')['owned'])
        self.assertEqual(gear.gear(s,c)['support'],[gear.split(support['id'])[1]])

    async def test_stale_quotes_budget_and_rollback(self):
        s,c=self.s,self.c
        row=self.extra(self.view(),'consumable')
        self.victory_count.return_value=1
        self.assertFalse(self.panel.buy(row['token']))
        self.cap_supplies(3)
        for kind in ('queen','consumable'):
            row=self.extra(self.view(),kind)
            with patch.object(s,'_persist_state',return_value=False),self.assertRaises(OSError):
                self.panel.buy(row['token'])
            self.assertFalse(gear.gear(s,c)['support'])
            self.assertFalse(kh.ledger(s,c)['recruited'])
            self.assertEqual(self.view()['spent'],0)
        other=Facility(s,c)
        row=self.extra(other.snapshot()['training'],'consumable')
        skill=next(r for r in self.view()['rows'] if r['token'])
        self.assertTrue(self.panel.buy(skill['token']))
        self.assertFalse(other.buy(row['token']))
        rows=self.view()['extras']
        self.book()['spent']+=training.kerrigan_build(s,c)[2]
        for r in rows:
            self.assertFalse(self.panel.buy(r['token']))
        for r in self.view()['extras']:
            self.assertFalse(r['token'])
            self.assertEqual(r['status'],'点数不足')
