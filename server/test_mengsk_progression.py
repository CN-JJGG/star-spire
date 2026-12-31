"""Exercise the portable launcher's policy state machine without starting or connecting to SC2."""
import copy
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

runtime = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(runtime))
import slay_adventure_shop as shop
import slay_battle_supplies
import slay_mengsk_statecraft as pol
import slay_relic_expansion
import slay_run_options


class Policies(unittest.TestCase):
    def test_one_transport_for_the_whole_volunteer_squad(self):
        from xml.etree import ElementTree as ET
        import slay_mapcache as cache
        script = (runtime / 'APRogueMengskStatecraft.galaxy').read_text('utf-8-sig')
        pod = script.split('void APRG_MS_SpawnVolunteerPod(')[-1].split('// Reserve a separate', 1)[0]
        self.assertIn('APRG_MS_SpawnVolunteerPod(p, pt, 5, false, false, true)', script)
        self.assertIn('APRG_CreatePlayerUnitsAtLanding(', pod)
        self.assertNotIn('APRG_CreatePlayerUnitsSafe(', pod)
        self.assertIn('if (!landed)', pod)
        self.assertIn('if (!transport)', pod)
        self.assertEqual(pod.count('PlayerCreateEffectPoint('), 1)
        overlays = dict(cache._trigger_overlay_members(runtime.parents[1] / 'BattleUI'))
        for variant in ('Sonic', 'Vanguard', 'Sniper'):
            filename = 'SlayImperialSniper.xml' if variant == 'Sniper' else 'SlayImperial.xml'
            tree = ET.parse(overlays['Base.SC2Data/GameData/' + filename])
            unit = 'APRogueIM_Dominion' + variant + 'Trooper'
            actor = tree.find(f"CActorUnit[@id='{unit}']")
            self.assertEqual(actor.get('parent'), 'GenericUnitStandard')
            self.assertEqual(actor.get('unitName'), unit)
            self.assertIsNone(actor.find(f"On[@Terms='UnitBirth.{unit}'][@Send='Create']"))

    def test_shock_division_morph_ignores_price_differences(self):
        from xml.etree import ElementTree as ET
        data = ET.parse(runtime / 'SlayMengskStatecraft.xml')
        for key in ('AP_SiegeModeMengsk', 'AP_UnsiegeMengsk'):
            morph = data.find(f"CAbilMorph[@id='{key}']")
            self.assertEqual(morph.find("Flags[@index='IgnoreUnitCost']").get("value"), '1')
            self.assertIsNone(morph.find('Cost'))


    def setUp(self):
        self.path = []
        self.won = set()
        self.stocks = {}
        self.ctx = c = SimpleNamespace(slay_config=dict(commander_mode=True, commander_id="mengsk", game_mode="expedition", run_seed="regression"),
                                       slay_state={}, is_mission_completed=self.won.__contains__)
        self.rules = s = Mock()
        s.state.side_effect=lambda ctx: ctx.slay_state
        s.state_ready.return_value=True
        s.nodes.side_effect=lambda ctx: {i: self.node(ctx,i) for i in self.path}
        s.node.side_effect=self.node
        s.endless_mode.return_value=False
        s.chosen_path.side_effect=lambda ctx:self.path
        s.completed_mission_ids.side_effect=lambda ctx:self.won
        s._logic_owned_item_counts.side_effect=lambda ctx:self.stocks.copy()
        s.purchased_count.return_value=0
        s._unit_specific_parent_names.return_value=[]
        s._item_table.return_value={}
        s._is_stackable_progressive_item.return_value=False
        s.GOLDEN_GOOSE_MUTATIONS=()
        s.PROTOSS_MERCENARY_ITEMS=s.DEFENSIVE_STRUCTURE_ITEMS=set()
        s.credits.side_effect=lambda ctx:1000+ctx.slay_state.get("rooms",{}).get("credit_bonus",0)-ctx.slay_state.get("spent",0)
        s._persist_state.side_effect=lambda ctx:setattr(ctx,"slay_state",copy.deepcopy(ctx.slay_state))
        self.enterContext(patch.object(slay_run_options,"disabled_items",return_value=[]))
        self.enterContext(patch.object(shop,"lang",side_effect=lambda en,zh:zh))

    def node(self, ctx, mid):
        return {"act":1,"layer":mid}

    def state(self):
        return pol.state(self.rules,self.ctx)

    def test_individual_masks(self):
        s,c=self.rules,self.ctx
        self.assertEqual(len(pol.POLICIES),72)
        for index,pid in enumerate(pol.POLICIES):
            with self.subTest(pid=pid):
                c.slay_state={}
                d=self.state()
                d["owned_policies"]=[]
                d["pending_policy_drafts"]=[{"index":1,"cards":[pid]}]
                self.assertTrue(pol.resolve_policy_draft(s,c,1,pid))
                self.assertFalse(pol.resolve_policy_draft(s,c,1,pid))
                self.assertEqual(pol.active_policies(s,c),[pid])
                first=pol.native_commands(s,c,1)[0].split()
                self.assertEqual(len(first),23)
                expected=[0,0,0]
                expected[index//24]=1<<(index%24)
                self.assertEqual(list(map(int,first[12:15])),expected)
                pol.lock_mission(s,c,1)
                slot=self.state()["slotted"].index(pid)
                self.assertTrue(pol.slot_policy(s,c,slot,None)[0])
                self.assertEqual(pol.native_commands(s,c,1)[0].split(),first)
                self.assertEqual(pol.native_commands(s,c,2)[0].split()[12:15],["0"]*3)
                self.assertTrue(pol.slot_policy(s,c,slot,pid)[0])
                self.assertEqual(pol.active_policies(s,c,2),[pid])

    def test_existing_debt_is_not_refunded_or_double_charged(self):
        s, c = self.rules, self.ctx
        c.slay_state["spent"] = 1450
        self.path.append(1)
        self.won.add(1)
        with patch.object(pol, "build_mission_config", return_value={"net_credits": -50}):
            pol.sync_progression(s, c)
            self.assertEqual(s.credits(c), -450)
            self.state()["settled_battles"] = ["1"]
            pol.sync_progression(s, c)
            self.assertEqual(s.credits(c), -450)
            self.assertEqual(self.state()["settled_battles"], ["1"])

    def test_bonds_survive_government_change_while_in_debt(self):
        s, c = self.rules, self.ctx
        c.slay_state["spent"] = 1700
        d = self.state()
        d["government"] = "act2_industrial"
        d["pending_gov_acts"] = [3]
        cards = [pid for pid in pol.POLICIES if pid.startswith("econ_") and pid != "econ_war_bonds"][:2]
        d["owned_policies"] = [*cards, "econ_war_bonds"]
        d["slotted"] = [None, *cards, None, "econ_war_bonds"]
        self.assertTrue(pol.resolve_government_choice(s, c, 3, "act3_isb"))
        self.assertIn("econ_war_bonds", pol.active_policies(s, c))
        self.assertEqual(pol.credit_floor(s, c), -800)

    def test_round_settlement(self):
        s,c=self.rules,self.ctx
        d=self.state()
        d["government"]="act4_cabinet"
        d["sliders"]["trooper"]=2
        d["owned_policies"]=["econ_rolling_appropriations","sta_counter_insurgency","sta_neighborhood_watch","wild_joint_cabinet"]
        d["slotted"]=[None,None,None,"econ_rolling_appropriations",None,"sta_counter_insurgency","sta_neighborhood_watch","wild_joint_cabinet",None]
        frozen=pol.build_mission_config(s,c,1)
        self.assertTrue(frozen["has_rebels"])
        self.assertEqual(frozen["net_stability"],4)
        pol.lock_mission(s,c,1)
        d["slotted"]=[]
        self.path.append(1)
        self.won.add(1)
        self.assertTrue(pol.sync_progression(s,c))
        self.assertEqual(s.credits(c),1000+frozen["net_credits"]+120+80)
        self.assertEqual(self.state()["stability"],54)
        self.assertFalse(pol.sync_progression(s,c))

    def test_royal_guard_packet_and_fields(self):
        s,c=self.rules,self.ctx
        self.stocks.update(dict.fromkeys(pol.ROYAL_GUARD_MAP,1))
        self.stocks.update({name:1 for name, *_ in pol.TROOPER_WEAPONS})
        self.state()["active_modifiers"]=[{"key":key,"val":i,"battles":1} for i,key in enumerate(
            ["start_minerals","start_vespene","start_mandate","prod_boost","regular_buff","start_bunker","free_trooper_pod"],1)]
        packets=pol.native_commands(s,c,1)
        fields=list(map(int,packets[0].split()[1:]))
        self.assertEqual(fields[6:9],[20,63,63])
        self.assertEqual(fields[14:],[1,2,3,4,5,6,7,1])
        self.assertTrue(all(len(row.encode("utf8"))<=200 for row in packets))
        self.assertEqual([u for row in packets[1:] for u in row.split()[1:]], [r[0] for r in pol.ROYAL_GUARD_MAP.values()])
        galaxy=(runtime/"APRogueMengskStatecraft.galaxy").read_text("utf-8-sig")
        receiver=dict(re.findall(r"g_aprgMS(\w+)\[p\] = .*?StringWord\(msg, (\d+)\)",galaxy))
        names="Gov Royal Trooper Security Tax Stability RGCount OwnedWeapMask PeopleMask DeficitTier MaskA MaskB MaskC EvMin EvGas EvMan EvProd EvReg EvBunk EvPods Act".split()
        self.assertEqual([int(receiver[n]) for n in names],[*range(2,10),*range(11,24)])
        self.assertNotIn("DropWeapMask",receiver)  # Wire slot 10 is reserved for older clients.

if __name__=="__main__":
    unittest.main()

