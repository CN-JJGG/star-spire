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
        self.s._effective_mutations.return_value=[]
        self.s._mutation_allowed_for_mission.return_value=True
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
        self.bag={'support':[], 'relics':[], 'potions':[]}
        g=patch.object(gear,'gear',return_value=self.bag)
        g.start()
        self.addCleanup(g.stop)

    def view(self):
        return bar.snapshot(self.s,self.c)

    def pay(self,q):
        self.assertTrue(bar.buy(self.s,self.c,q['token']))

    def test_shopping_before_accept_and_reaccept(self):
        self.s._is_mercenary_unit.side_effect=lambda n:n=="War Pigs"
        st=self.c.slay_state
        st.update(shop_cycle_purchase_victory_count=0,shop_cycle_purchases={"Marine":1})
        bounty.record_purchase(self.s,self.c,"Marine")
        bounty.record_purchase(self.s,self.c,"War Pigs")
        st["shop_cycle_purchases"]={}
        with patch.object(bounty,"ensure_board",return_value=self.d), patch.object(
                bounty,"transaction",side_effect=lambda s,c,f:f()):
            for n in (1,2):
                self.d.update(board=[dict(id="test",kind="shopping",target=2)],active=[])
                self.assertTrue(bounty.accept(self.s,self.c,"test"))
                self.assertEqual(self.d["active"][0]["bought"],n)
                self.assertEqual(bounty.victory_checks(self.s,self.c,dict(mid=73),None)["test"],n<2)
                bounty.record_purchase(self.s,self.c,"Marine")
        self.s.victory_count.return_value=1
        self.assertEqual(bounty._shopping_count(self.s,self.c,self.d),0)

    def test_factor_frontier_exclusions(self):
        self.s.current_frontier.return_value=[17,18]
        self.s.node.side_effect=lambda c,m:dict(mutators=["coop_barrier"] if m==17 else ["AP_BM_Tarrasque"])
        self.s._effective_mutations.return_value=["coop_fear"]
        self.s._mutation_allowed_for_mission.side_effect=lambda c,m,e:not(m==18 and e=="coop_avenger")
        effects,_=bounty._offers(self.s,self.c)
        self.assertTrue(effects)
        self.assertFalse(set(effects)&{"coop_barrier","coop_fear","AP_BM_Tarrasque","coop_avenger"})
        for effect in effects:
            self.assertNotIn(effect,bounty._factor_desc(effect))

    def test_contract_bank_snapshot_survives_next_floor(self):
        import tempfile
        self.s.test_potion_run_token.return_value=123
        kinds=[k for k in bounty.KIND_CODES if k not in ("factor","potions","shopping","gas","all_bonus")]
        with tempfile.TemporaryDirectory() as td:
            for offset in range(0,len(kinds),5):
                group=kinds[offset:offset+5]
                active=[dict(kind=k,id=k,accepted_cycle=0,target=10,mission=73) for k in group]
                self.d["active"]=active
                files=[]
                for i,b in enumerate(active):
                    path=Path(td)/str(i)
                    value=bounty._receipt(123,b)
                    path.write_text(f'<Bank><Section name="RelicStats"><Key name="BountyContract{i}"><Value int="{value}"/></Key></Section></Bank>')
                    files.append(path)
                with patch("slay_battle_potions.bank_paths",return_value=files):
                    checks=bounty.freeze_bounties(self.s,self.c,dict(mid=73),None)
                    for path in files:path.unlink()
                    self.assertEqual(checks,dict.fromkeys(group,True))
                    self.assertEqual(bounty.freeze_bounties(self.s,self.c,dict(mid=73),None),dict.fromkeys(group,None))
                    files[0].write_text(f'<Bank><Section name="RelicStats"><Key name="BountyContract0"><Value int="{-bounty._receipt(123,active[0])}"/></Key></Section></Bank>')
                    self.assertIs(bounty.freeze_bounties(self.s,self.c,dict(mid=73),None)[group[0]],False)

    def test_air_contract_uses_killer_and_form_after_death(self):
        script = (AP / "APRogueRelicExpansion.galaxy").read_text("utf-8-sig")
        air = script.split("bool APRG_BountyAirKill(", 1)[1].split("\n}", 1)[0]
        self.assertIn("libNtve_gf_KillingPlayer() != player", air)
        self.assertIn("UnitGroupHasUnit(g_aprgJetpacksProcessed, u)", air)
        self.assertNotIn("UnitHasBehavior", air)
        self.assertIn('"PlaneArray[Air]", owner) == "1"', air)
        self.assertIn('"PlaneArray[Ground]", owner) != "1"', air)
        death = script.split("void APRG_BountyOnDeath(unit u, int player) {", 1)[1].split("\n}", 1)[0]
        self.assertNotIn("c_targetFilterAir", death)
        self.assertLess(death.index("g_aprgBountyKillsStruct += 1"), death.index("APRG_BountyAirKill("))
        self.assertEqual(script.count("g_aprgBountyAir += 1"), 1)
        self.assertIn("if (kind == 8) { g_aprgBountyAirTarget = MaxI(g_aprgBountyAirTarget, tgt); }", script)
        self.assertIn("kind == 8 && g_aprgBountyAir >= tgt", script)

    def test_air_and_structure_contracts_have_independent_kinds_and_receipts(self):
        import tempfile
        self.s.test_potion_run_token.return_value = 123
        active = [dict(id=kind, kind=kind, kind_code=bounty.KIND_CODES[kind],
                       target=4, tier=1, accepted_cycle=0)
                  for kind in ("kill_air", "kill_structure", "kill_armored", "kill_light")]
        self.d["active"] = active
        with patch.object(bar, "commands", return_value=[]):
            commands = [line.split() for line in bounty.native_commands(self.s, self.c, 17)]
        self.assertEqual([(int(line[1]), int(line[2])) for line in commands],
                         [(0, 8), (1, 4), (2, 3), (3, 9)])
        receipts = [int(line[7]) for line in commands]
        self.assertEqual(len(set(receipts)), 4)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'contracts.SC2Bank'
            with patch('slay_battle_potions.bank_paths', return_value=[path]):
                for air_done in (False, True):
                    values = [receipts[0] if air_done else -receipts[0], *receipts[1:]]
                    keys = ''.join(f'<Key name="BountyContract{i}"><Value int="{value}"/></Key>'
                                   for i, value in enumerate(values))
                    path.write_text(f'<Bank><Section name="RelicStats">{keys}</Section></Bank>')
                    checks = bounty.freeze_bounties(self.s, self.c, dict(mid=17), None)
                    self.assertEqual(checks, dict(kill_air=air_done, kill_structure=True,
                                                  kill_armored=True, kill_light=True))

    def test_shopping_old_save(self):
        self.s._is_mercenary_unit.side_effect=lambda n:n=="War Pigs"
        self.c.slay_state.update(shop_cycle_purchase_victory_count=0,
                                 shop_cycle_purchases={"Marine":3,"War Pigs":2})
        self.d["active"]=[dict(kind="shopping",accepted_cycle=0,bought=1)]
        self.assertEqual(bounty._shopping_count(self.s,self.c,self.d),3)

    def test_duplicate_gift_once(self):
        self.d['trust']={'0':14}
        self.s._logic_owned_item_counts.return_value={bar.CONTACT_ITEMS[0][0]:1}
        self.s.price_for_item.return_value=120
        q=self.view()['contacts'][0]['gift']
        self.pay(q)
        self.assertFalse(bar.buy(self.s,self.c,q['token']))
        self.assertEqual(self.s.credits(self.c),4000-q['price']+96)
        self.s.price_for_item.assert_called_once_with(bar.CONTACT_ITEMS[0][0])

    def test_duplicate_bounty_and_reload(self):
        import json
        self.d['trust']={'1':34}
        self.s._logic_owned_item_counts.return_value={bar.CONTACT_ITEMS[1][1]:2}
        self.s.price_for_item.return_value=85
        rooms={}
        job=dict(id='x',tier=1,patron=1,penalty=0)
        self.assertIn('+68',bar.fulfill(self.s,self.c,self.d,job,rooms))
        saved=json.loads(json.dumps(self.d))
        saved['trust']['1']=34
        bar.fulfill(self.s,self.c,saved,job,rooms)
        self.assertEqual(rooms['credit_bonus'],68)

    def test_contract_and_new_tech(self):
        rooms={}
        self.d['tech']=['ally0']
        self.s.price_for_item.return_value=100
        self.assertEqual(bar._raise_trust(self.s,self.c,self.d,'9',35,rooms),80)
        self.assertEqual(bar._raise_trust(self.s,self.c,self.d,'0',35,rooms),0)
        self.assertEqual(bar._raise_trust(self.s,self.c,{'trust':{'9':35}},'9',36,rooms),0)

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

    def test_contract_targets_and_thresholds(self):
        from worlds.sc2.client import get_location_id
        import random
        self.s.current_frontier.return_value=[73]
        self.s.node.return_value={"mutators":["Void Rifts"]}
        self.s._effective_mutations.return_value=["Void Rifts"]
        self.c.mission_id_to_location_ids={73:set(range(8))}
        offers=bounty._offers(self.s,self.c)
        self.assertEqual([n for _,n,_ in offers[1]],[2,3,4,5])
        contracts={}
        for key, code in bounty.KIND_CODES.items():
            if code<10:continue
            contracts[key]=bounty._make_bounty(self.s,self.c,random.Random(12),key,4,
                                              set(bounty.KIND_CODES)-{key},offers)
            self.assertEqual(contracts[key]["kind"],key)
        self.d["active"]=list(contracts.values())
        row=dict(mid=73,locations=[get_location_id(73,n) for n in range(2,6)],potion_uses=[1])
        attempt=SimpleNamespace(spent_gas=1500)
        self.s._is_mercenary_unit.side_effect=lambda n:n=="War Pigs"
        bounty.record_purchase(self.s,self.c,"War Pigs")
        bounty.record_purchase(self.s,self.c,"Marine")
        effect = contracts["factor"]["effect"]
        self.assertNotIn(effect, self.s.node.return_value["mutators"])
        self.assertEqual(list(bounty.contract_effects(self.c.slay_state,self.c)), [effect])
        self.s._effective_mutations.return_value=[effect]
        self.assertEqual(contracts["shopping"]["bought"],1)
        before=bounty.victory_checks(self.s,self.c,row,attempt)
        self.assertEqual(before,dict(shopping=True,potions=True,factor=True,gas=True,all_bonus=True))
        row["potion_uses"].append(2)
        row["locations"].pop()
        attempt.spent_gas+=1
        bounty.record_purchase(self.s,self.c,"Marine")
        self.s._effective_mutations.return_value=[]
        self.assertFalse(any(bounty.victory_checks(self.s,self.c,row,attempt).values()))
        row["mid"]=74
        self.assertIsNone(bounty.victory_checks(self.s,self.c,row,attempt)["timed_bonus"])
        self.assertIsNone(bounty.victory_checks(self.s,self.c,row,attempt)["all_bonus"])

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
        self.assertEqual(ability.find("Cost/Cooldown").get("TimeUse"), "120")
        self.assertEqual(ability.find("AutoCastFilters").get("value"), "Self;")
        for key, row in supplies.entries():
            if key not in bar.DROPS or bar.DROPS[key][-1].startswith('@'):
                continue
            text = row["description"]["zhCN"]
            self.assertTrue(text.endswith("援军不占人口，自动进攻，持续至阵亡。"))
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

    def test_mixed_escorts_and_odin(self):
        self.s.node.return_value={'act':2}
        self.d.update(trust={'9':35,'10':35,'11':49},pledges=[11])
        rows=self.view()['contacts']
        self.assertEqual(rows[9]['escort'],'艾尔龙骑士 ×3、艾尔狂热者 ×2')
        self.assertEqual(rows[10]['escort'],'刺蛇 ×4、蟑螂 ×2')
        self.assertEqual(rows[11]['escort'],'奥丁 ×1')
        self.d['tech']=['bulk']
        self.d['trust']['11']=50
        self.assertEqual(self.view()['contacts'][11]['escort'],'奥丁 ×1')
        self.assertEqual(bar.commands(self.s,self.c,self.d,17)[0].split()[3:6],['34','0','2048'])
        self.assertIn(b'RyOdinAvailable(p)',bar.dispatch())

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

    def test_support_tech_and_ray_units(self):
        self.s.node.return_value={'act':2}
        self.d['trust']={str(i):50 for i in range(len(bar.CONTACTS))}
        v=self.view()
        self.assertTrue(all(r['gift']['reason'] for r in v['contacts']))
        self.assertEqual({r['kind'] for r in v['goods']},{'支援','科技'})
        offers=dict(bar.pool(self.s,self.c,self.d))
        self.assertFalse({'fast','deal','friends'} & offers.keys())
        self.assertTrue(all(k in bar.TECH or k in set(map(str,bar.DROPS)) or k.startswith("recruit:") for k in offers))
        self.assertEqual(sum(len(r['unlock']) for r in v['contacts']),len(bar.DROPS))

    def test_evolved_pair_masks_and_independent_limits(self):
        self.s.node.return_value={'act':2}
        self.c.slay_state['rooms']['expedition']['gear']={'relics':['overmind_sequence']}
        self.d['trust']={str(i):35 for i in range(13)}
        for first in range(13):
            for second in range(13):
                if first==second:continue
                self.d['pledges']=[first,second]
                self.d['trust'][str(first)]=50
                command=bar.commands(self.s,self.c,self.d,17)[0].split()
                self.assertEqual(int(command[5]),(1<<first)|(1<<second))
                self.assertEqual(int(command[3]),1<<(6+first))
                self.assertEqual(int(command[7]),(1<<26)-1)
                self.d['trust'][str(first)]=35
        self.d['pledges']=[]
        for i in [11,9]:self.pay(self.view()['contacts'][i]['pledge'])
        self.assertEqual(self.d['pledges'],[11,9])
        self.assertTrue(self.view()['contacts'][0]['pledge']['reason'])
        self.pay(self.view()['contacts'][11]['pledge'])
        self.assertEqual(self.d['pledges'],[9])
        self.d['trust']={'0':14,'1':15,'2':34,'3':35}
        self.assertEqual(int(bar.commands(self.s,self.c,self.d,17)[0].split()[7]),4+16+192)

    def test_free_escorts_keep_supply_exemption_on_morph(self):
        source = (AP/"APRogue.galaxy").read_text(encoding="utf8")
        bar_source = (AP/"SpireRaynor.galaxy").read_text(encoding="utf8")
        self.assertIn("if (escort) { APRG_ExemptReinforcement(u); }", bar_source)
        self.assertIn("UnitGroupHasUnit(g_aprgSupplyExempt, u)", source)
        self.assertIn("TriggerAddEventUnitAbility(g_aprgSupplyMorph, null, null, c_abilMorphStageUnitEnd", source)

    def test_mercenary_limits_and_wire_format(self):
        from worlds.sc2 import slay_the_starcraft as s
        from slay_balance import FAST_DELIVERY
        from slay_hero_level_caps import research_cap
        names = (*s.MERCENARY_CUSTOM_UPGRADE_ITEMS, FAST_DELIVERY)
        cfg = self.c.slay_config
        cfg["game_mode"] = "adventure"
        counts = dict.fromkeys(names, 9)
        with patch.object(s,"enabled",return_value=True), patch.object(s,"state_ready",return_value=True), \
             patch.object(s,"state",return_value={"purchases":counts}), patch.object(s,"_logic_owned_item_counts",return_value=counts):
            for cid, limits in (("raynor",[4,6,1,1,1,4,1,6,4]), ("mengsk",[2,3,1,1,1,2,1,3,2])):
                cfg["commander_id"] = cid
                self.assertEqual([research_cap(s,n,self.c) for n in names], limits)
                first, second = s.mercenary_upgrade_packed(self.c), s.mercenary_upgrade_packed2(self.c)
                self.assertEqual([(first >> (5*i)) & 31 for i in range(6)], limits[:6])
                self.assertEqual([second & 31, second >> 5 & 31, 2 + (second >> 10)], limits[6:])

    def test_escort_cooldowns_and_odin_forms(self):
        import xml.etree.ElementTree as ET
        self.s.node.return_value={'act':2}
        for val,tychus,expected in [(35,35,120),(49,50,120),(50,35,180),(50,50,180)]:
            self.d.update(trust={str(i):tychus if i==11 else val for i in range(len(bar.CONTACTS))})
            rows=self.view()['contacts']
            self.assertEqual([r['cooldown'] for r in rows],
                             [240 if i==11 else expected for i in range(len(bar.CONTACTS))])
        catalog=ET.parse(AP/'SpireCommandAndOdin.xml')
        for ability,form in [('Piercing','SpireOdinAP'),('Normal','AP_Odin'),('Break','SpireOdinWreck'),
                             ('Repair','AP_Odin'),('RepairFree','AP_Odin')]:
            self.assertEqual(catalog.find(f"CAbilMorph[@id='SpireOdin{ability}']/InfoArray").get('Unit'),form)
        self.assertEqual(catalog.find("CUnit[@id='SpireOdinAP']/WeaponArray").get('Link'),'SpireOdinLance')
        self.assertIn('OdinWrecked',catalog.find("CModel[@id='SpireOdinWreck']/Model").get('value'))
        self.assertIn('AMFilterOdinAA',catalog.find("CActorAction[@id='SpireOdinLanceAttack']/LaunchAttachQuery").get('Methods'))
        for i in range(len(bar.CONTACTS)):
            self.assertIn(f'ryEscortReady[{i}]=now+RyEscortDelay({i})',bar.dispatch().decode())

    def test_shop_unit_roll_and_purchase(self):
        rolls=[bar.stock(self.s,self.c,self.d,0,n,[]) for n in range(100)]
        items=[k for row in rolls for k in row if k.startswith('recruit:')]
        self.assertTrue(20<len(items)<50)
        self.d.update(day=0,shelf=[items[0]])
        q=self.view()['goods'][0]['buy']
        unit=items[0].split(':')[1]
        def grant(s,c,names):
            c.slay_state.setdefault('purchases',{}).update({n:1 for n in names})
        with patch('slay_features.award',side_effect=grant) as issue:
            self.pay(q)
        issue.assert_called_once_with(self.s,self.c,[unit])
        self.assertEqual(self.c.slay_state['purchases'][unit],1)
        self.assertFalse(bar.buy(self.s,self.c,q['token']))
        self.s._logic_owned_item_counts.return_value={unit:1}
        self.assertNotIn(items[0],dict(bar.pool(self.s,self.c,self.d)))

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
