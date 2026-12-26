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
        self.assertEqual(self.d['power'],2)
        self.assertFalse(self.panel.buy('kerrigan:1:planet:1.eat.99'))
        g=self.view()['pending'][0]['genes'][0]['id']
        self.issue('planet','1.eat.'+g)
        self.assertEqual(self.d['genes'],[int(g)])
        self.assertEqual(self.d['power'],14)
        self.assertEqual(self.d['levels'],3)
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

    async def test_destroy_grants_choices(self):
        self.d['pending']=[dict(id='1',world=1,name='工业')]
        self.issue('planet','1.destroy.0')
        self.assertTrue(self.d['revenge'])
        self.assertGreaterEqual(self.s.state(self.c)['rooms']['credit_bonus'],500)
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
        self.assertEqual(self.d['power'],14)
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
