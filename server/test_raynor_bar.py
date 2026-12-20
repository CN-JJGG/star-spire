from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

AP=Path(__file__).resolve().parents[1]/'runtime/Runtime/Archipelago'
sys.path[:0]=[str(AP.parents[1]),str(AP)]
import slay_raynor_bar as bar
import slay_raynor_bounty as bounty
import slay_adventure_gear as gear
import slay_tactical_supplies as supplies

class BarTest(unittest.TestCase):
    def setUp(self):
        self.c=SimpleNamespace(slay_config=dict(run_seed=39,commander_mode=True,commander_id='raynor',enable_potions=True),slay_state={})
        self.s=Mock()
        self.s.state.side_effect=lambda c:c.slay_state
        self.s.victory_count.return_value=0
        self.s.endless_mode.return_value=False
        self.s.current_frontier.return_value=[17]
        self.s.chosen_path.return_value=[]
        self.s.node.return_value={'act':1}
        self.s._item_table.return_value={'Marine':1,'Siege Tank':2}
        self.s._logic_owned_item_counts.return_value={}
        self.s.credits.side_effect=lambda c:4000+c.slay_state['rooms'].get('credit_bonus',0)
        self.d=bounty.state(self.s,self.c)
        self.bag={'support':[]}
        g=patch.object(gear,'gear',return_value=self.bag)
        g.start()
        self.addCleanup(g.stop)

    def view(self):
        return bar.snapshot(self.s,self.c)

    def pay(self,q):
        self.assertTrue(bar.buy(self.s,self.c,q['token']))

    def test_replay_refresh_and_gifts(self):
        v=self.view()
        self.assertEqual(v,self.view())
        q=v['contacts'][0]['gift']
        self.pay(q)
        self.assertFalse(bar.buy(self.s,self.c,q['token']))
        self.assertEqual(self.s.credits(self.c),3850)
        self.d['gifts']={'0':0}  # Previous saves tracked one gift per floor.
        for value in range(1,5):
            contact=self.view()['contacts'][0]
            self.assertEqual((contact['value'],contact['giftGain'],contact['gift']['price']),(value,1,150))
            self.pay(contact['gift'])
        self.assertEqual(self.s.credits(self.c),3250)
        self.assertEqual(self.view()['contacts'][0]['gift']['price'],175)
        self.pay(self.view()['contacts'][0]['gift'])
        self.assertEqual(self.s.credits(self.c),3075)
        self.pay(self.view()['refresh'])
        self.assertFalse(self.view()['contacts'][0]['gift']['reason'])
        self.s.victory_count.return_value=1
        self.pay(self.view()['contacts'][0]['gift'])
        self.assertEqual(self.d['trust']['0'],7)

    def test_gift_price_thresholds_and_insufficient_funds(self):
        self.d['trust']={'0':0}
        for value,price in [(0,150),(5,175),(15,200),(25,225),(35,250),(49,250)]:
            self.d['trust']['0']=value
            self.s.credits.side_effect=lambda c:price-1
            q=self.view()['contacts'][0]['gift']
            self.assertEqual((q['price'],q['reason']),(price,'军费不足'))
            self.assertFalse(bar.buy(self.s,self.c,q['token']))
            self.assertEqual(self.d['trust']['0'],value)

    def test_sponsorship_and_bounty_stars(self):
        for tier in range(1,6):
            job = dict(id=1, patron=0, penalty=0, tier=tier)
            self.assertEqual(bar.describe(self.c,self.d,job)['trust'], 2*tier)
        self.d.update(day=0, shelf=['sponsorship'])
        self.pay(self.view()['goods'][0]['buy'])
        self.assertNotIn('sponsorship',dict(bar.pool(self.s,self.c,self.d)))
        for level, price in zip((0,5,15,25,35),(120,140,160,180,200)):
            self.d.setdefault('trust',{})['0']=level
            quote=self.view()['contacts'][0]['gift']
            self.assertEqual(quote['price'],price)
            before=self.s.credits(self.c)
            self.pay(quote)
            self.assertEqual(before-self.s.credits(self.c),price)
            self.assertEqual(self.d['trust']['0'],level+1)

    def test_full_support_no_charge_and_lock(self):
        r=next(r for r in self.view()['goods'] if r['kind']=='支援')
        self.pay(r['lock'])
        self.s.victory_count.return_value=2
        self.pay(self.view()['refresh'])
        row=next(g for g in self.view()['goods'] if g['locked'])
        self.assertEqual(row['title'],r['title'])
        self.bag['support']=['combat_1']*6
        self.assertFalse(bar.buy(self.s,self.c,row['buy']['token']))
        self.bag['support'].pop()
        self.pay(row['buy'])
        self.assertIn(self.bag['support'][-1],gear.gear_catalog()['potion'])
        self.assertEqual(self.d['locked'],[])

    def test_five_contracts_and_once_only(self):
        self.d['tech']=['intel','broker','trust']
        for _ in range(3):self.pay(self.view()['expand'])
        for b in bounty.ensure_board(self.s,self.c)['board'][:]:
            self.assertTrue(bounty.accept(self.s,self.c,b['id']))
        self.assertEqual(len(self.d['active']),5)
        self.assertIn('?SlayBounty 4 ', ' '.join(bounty.native_commands(self.s,self.c,1)))
        self.s.victory_count.return_value=1
        with patch.object(bounty,'_read_bank_bounty_slots',return_value={0,1,2,3,4}),patch.object(bounty,'_grant_reward',return_value='ok'):
            self.assertTrue(bounty.sync_victory(self.s,self.c))
            self.assertFalse(bounty.sync_victory(self.s,self.c))
        self.assertEqual(len(self.d['history']),5)
        self.assertGreaterEqual(sum(self.d['trust'].values()),10)

    def test_catalog_and_isolation(self):
        self.c.slay_config['commander_id']='stukov'
        self.assertFalse(self.view())
        self.assertEqual(bounty.native_commands(self.s,self.c,1),[])
        rows=dict(supplies.entries())
        for k in bar.DROPS:
            self.assertNotEqual(rows[k]['name']['enUS'],rows[k]['name']['zhCN'])
            self.assertFalse(gear.gear_race_allowed(self.c,'potion::tactical_'+str(k)))
            self.assertTrue((AP/f'slay_tactical_icons/slay-consumable-button-{k}.dds').is_file())
        self.assertEqual(len(rows),len(supplies.entries()))

    def test_escort_shared_cooldown_and_support_descriptions(self):
        import xml.etree.ElementTree as ET
        ability = ET.parse(AP/'SpireTacticalSupplies.xml').find("CAbilEffectTarget[@id='SpireRyEscort']")
        self.assertEqual(ability.find("Cost/Cooldown").get("Location"), "Player")
        self.assertEqual(ability.find("Cost/Cooldown").get("TimeUse"), "60")
        self.assertEqual(ability.find("AutoCastFilters").get("value"), "Self;")
        for key, row in supplies.entries():
            if key not in bar.DROPS or bar.DROPS[key][-1].startswith('@'):
                continue
            text = row["description"]["zhCN"]
            self.assertTrue(text.endswith("援军不占人口，自主进攻，持续至阵亡。"))
            self.assertNotIn("×", text)
        self.assertEqual(dict(supplies.entries())[2978]['description']['zhCN'], '立即获得 1000 晶体矿和 1000 高能瓦斯。')

    def test_pledge_catalog_and_offer_art(self):
        import xml.etree.ElementTree as ET
        catalog=ET.parse(AP/'SpireTacticalSupplies.xml')
        self.assertEqual(len(bar.PLEDGES),len(bar.CONTACTS))
        self.assertEqual(len(set(bar.PORTRAITS)),len(bar.CONTACTS))
        for i in range(len(bar.CONTACTS)):
            buff=catalog.find(f"CBehaviorBuff[@id='SpireRyPledge{i}']")
            self.assertEqual(buff.find('MaxStackCount').get('value'),'1')
            for locale in ('zhCN','enUS'):
                strings=supplies.game_strings(locale).decode('utf8')
                for field in ('Name','Tooltip'):
                    self.assertIn(buff.find(field).get('value')+'=',strings)
        icons=AP.parents[2]/'apps/web/public/assets/icons'
        for path in [*bar.UNIT_ICONS.values(),*bar.TECH_ICONS.values()]:
            self.assertTrue((icons/path).is_file(),path)
        for key,row in supplies.entries():
            if key in bar.DROPS:
                self.assertTrue((icons.parent/row['icon']).is_file(),key)

    def test_exclusive_pledge(self):
        self.s.endless_mode.return_value=False
        self.s.node.return_value={'act':2}
        def native():
            return int(bar.commands(self.s,self.c,self.d,1)[0].split()[5])
        self.d['pledges']=[3,1,0]
        self.assertEqual(native(),0)
        self.s.node.return_value={'act':2}
        self.d['trust']={str(i):50 for i in range(len(bar.CONTACTS))}
        self.assertEqual(native(),8)
        for i in range(len(bar.CONTACTS)):
            row=self.view()['contacts'][i]
            self.assertTrue(row['effect'])
            self.pay(row['pledge'])
            self.assertEqual(native(),1<<i)
            self.assertEqual(sum(r['chosen'] for r in self.view()['contacts']),1)
            self.assertFalse(bar.buy(self.s,self.c,row['pledge']['token']))
        self.pay(self.view()['contacts'][-1]['pledge'])
        self.assertEqual(native(),0)

    def test_act_gate_and_priority(self):
        self.d.update(trust={'0':5,'12':50},pledges=[12],contracts=[2951])
        v=self.view()
        self.assertEqual(sum(r['locked'] for r in v['contacts']),7)
        self.assertTrue(all(r['pledge']['reason'] and r['focus']['reason'] and r['gift']['reason'] for r in v['contacts'][6:]))
        self.assertEqual(bar.commands(self.s,self.c,self.d,17)[0].split()[4:6],['0','0'])
        self.assertNotIn('2941',dict(bar.pool(self.s,self.c,self.d)))
        self.pay(v['contacts'][0]['focus'])
        board=bounty.ensure_board(self.s,self.c,True)['board']
        self.assertEqual(board[0]['patron'],0)
        self.assertTrue(board[0]['priority'])
        self.assertTrue(all(b['patron']<6 for b in board))
        self.assertEqual(bar.describe(self.c,self.d,board[0])['trust'],2+2*board[0]['tier'])
        self.s.node.return_value={'layer':4}
        self.assertEqual(bar.unlocked_count(self.s,self.c),13)
        self.s.node.return_value={'layer':3}
        self.assertEqual(bar.unlocked_count(self.s,self.c),6)
        self.s.endless_mode.return_value=True
        self.c.slay_state['endless']={'floor':4}
        self.assertFalse(any(r['locked'] for r in self.view()['contacts']))
        self.assertIn('2941',dict(bar.pool(self.s,self.c,self.d)))

    def test_escort_stacking_and_cap(self):
        self.s.node.return_value={'act':2}
        self.d.update(trust={'12':49},pledges=[12])
        self.pay(self.view()['contacts'][12]['gift'])
        self.assertEqual(self.d['trust']['12'],50)
        self.assertIn('×4',self.view()['contacts'][12]['escort'])
        self.d['tech']=['bulk']
        self.assertIn('×5',self.view()['contacts'][12]['escort'])
        self.assertEqual(int(bar.commands(self.s,self.c,self.d,17)[0].split()[3]),34)

    def test_legacy_trust_and_orders(self):
        self.d.pop('trust_cap')
        self.d['trust']={'0':12,'1':6}
        v=self.view()
        self.assertEqual([r['value'] for r in v['contacts'][:2]],[50,25])
        self.assertTrue(int(bar.commands(self.s,self.c,dict(self.d,pledges=[0]),17)[0].split()[3])&32)
        order=next(u['order'] for u in v['contacts'][0]['unlock'] if u['quality']==2)
        self.assertEqual(order['price'],112)
        self.pay(order)
        self.assertEqual(len(self.bag['support']),1)
        self.assertTrue(self.view()['contacts'][1]['unlock'][0]['order']['reason'])
        self.s.victory_count.return_value=1
        self.pay(self.view()['contacts'][1]['unlock'][0]['order'])
        self.assertEqual(len(self.bag['support']),2)
        self.assertEqual(self.d['trust']['1'],25)

    def test_equal_tiers_and_developer_tools(self):
        self.assertFalse(any(q for q in self.view()['actions'] if ':test:' in q or ':level:' in q))
        self.c.slay_config['developer_mode']=True
        for r in self.view()['contacts']:
            self.assertEqual([u['quality'] for u in r['unlock']],[1,2,2,3,3,4])
            self.assertEqual([u['need'] for u in r['unlock']],[0,5,5,15,15,35])
        self.pay(self.view()['contacts'][0]['testLevels'][-1])
        self.assertEqual(self.d['trust']['0'],50)
        for i in range(6):
            self.pay(self.view()['contacts'][12]['unlock'][i]['test'])
        self.assertEqual(len(set(self.bag['support'])),6)
        self.assertTrue(self.view()['contacts'][0]['unlock'][0]['test']['reason'])
        self.assertEqual(self.s.credits(self.c),4000)
        self.assertNotIn('ordered',self.d)

    def test_runtime_cache_tracks_loaded_support_code(self):
        import slay_mapcache as cache
        original = cache._tactical_output_digest()
        with patch.object(bar, "dispatch", return_value=b"previous dispatcher"):
            self.assertNotEqual(original, cache._tactical_output_digest())
        with patch.object(supplies, "game_strings", return_value=b"previous strings"):
            self.assertNotEqual(original, cache._tactical_output_digest())

    def test_cantina_vision_gate(self):
        targets = {k for k,row in supplies.entries() if k in bar.DROPS and row["target"] == "point"}
        protected = {k for k in bar.DROPS if bar.requires_vision(k)}
        self.assertEqual(protected, targets - {2904})
        self.assertEqual({k for k in protected if bar.DROPS[k][-1].startswith("@")}, {2967,2982,2990,2993})
        self.assertFalse(bar.requires_vision(2805))
        tactical = (AP / "SpireTacticalSupplies.galaxy").read_text("utf8")
        self.assertIn("bool RyNeedsVision(int kind) {", tactical)
        self.assertNotIn(b"RyNeedsVision", bar.dispatch())
        self.assertIn("kind != 2904 && APRG_PotionNeedsTarget(kind)", tactical)
        for locale, prompt in (("zhCN", "选择视野内的目标位置"), ("enUS", "Select a location in vision")):
            strings = supplies.game_strings(locale).decode("utf8")
            for k in protected:
                self.assertIn(f"Slay/PotionTarget/{k}={prompt}\n", strings)

    def test_operations_have_labels_targets_and_behaviors(self):
        import xml.etree.ElementTree as ET
        native=ET.parse(AP/'SpireTacticalSupplies.xml')
        rows=dict(supplies.entries())
        for i in range(13):
            self.assertTrue(any(j==i and m.startswith('@') for j,_,_,_,m in bar.DROPS.values()))
        for k,(_,_,_,_,m) in bar.DROPS.items():
            if not m.startswith('@'):continue
            self.assertEqual(rows[k]['target'],'point' if k in bar.POINT_OPERATIONS else 'instant')
            self.assertTrue(rows[k]['description']['enUS'])
            if k not in (2908,2909,2918,2978):
                node=native.find(f"CBehaviorBuff[@id='SpireRyOp{k}']")
                self.assertEqual(node.find('MaxStackCount').get('value'),'1')
                self.assertEqual(node.find('Name').get('value'),f'Slay/PotionName/{k}')

    def test_draft_gate(self):
        for mid in range(150):
            draft=bar.victory_draft(self.s,self.c,mid)
            self.assertEqual(len(set(draft)),3)
            self.assertTrue(all(bar.DROPS[k][0]<6 and bar.DROPS[k][1]==1 for k in draft))
        self.c.slay_config['commander_id']='stukov'
        self.assertEqual(bar.victory_draft(self.s,self.c,1),[])

    def test_support_and_tech_only(self):
        self.s.node.return_value={'act':2}
        self.d['trust']={str(i):50 for i in range(len(bar.CONTACTS))}
        v=self.view()
        self.assertTrue(all(r['gift']['reason'] for r in v['contacts']))
        self.assertEqual({r['kind'] for r in v['goods']},{'支援','科技'})
        offers=dict(bar.pool(self.s,self.c,self.d))
        self.assertFalse({'fast','deal','friends'} & offers.keys())
        self.assertTrue(all(k in bar.TECH or k in set(map(str,bar.DROPS)) for k in offers))
        self.assertEqual(sum(len(r['unlock']) for r in v['contacts']),len(bar.DROPS))

    def test_old_shelf_rejects_unit_tokens_and_preserves_paid_contracts(self):
        self.s.node.return_value={'act':2}
        self.d.update(day=0,revision=1,contracts=[2951],shelf=['unit:Marine','2952','armor'],locked=['2952','unit:Marine'])
        self.assertEqual([g['title'] for g in self.view()['goods']],[bar.TECH['armor'][0]])
        for key in ('2952','unit:Marine'):
            self.assertFalse(bar.buy(self.s,self.c,'bar:0:1:take:'+key))
        self.assertEqual(self.s.credits(self.c),4000)
        self.pay(self.view()['goods'][0]['buy'])
        self.assertEqual(self.d['locked'],[])
        self.assertEqual(self.d['shelf'],[])
        self.assertEqual(len(self.view()['allies']),1)
        self.assertEqual(bar.commands(self.s,self.c,self.d,17)[0].split()[4],'1')

if __name__=='__main__':unittest.main()
