"""Run installed rules and desktop transactions on disposable journeys."""
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from test_nightmare_market_bridge import start
from worlds.sc2.client import calculate_items, get_location_id, SC2Race
from facility import Facility
from inventory import Inventory
import event_copy
import slay_adventure_gear as gear
import slay_adventure_shop as shop
import slay_checkpoint_cards as cards
import slay_commanders as commanders
import slay_developer_events as developer
import slay_event_rewards as rewards
import slay_events as events
import slay_expedition as expedition
import slay_legendary_research as legendary
import slay_raynor_bounty as bounty
from slay_gear_rules import owned_relic
from slay_performance import invalidate
from slay_zerg_research import command as zerg_command


def journey(*items, commander="raynor", nightmare=False):
    s,c,market=start(*items,commander=commander,nightmare=nightmare)
    commanders.initialize(s,c)
    return s,c,market


class LauncherProgression(TestCase):
    def test_starter_technology_reaches_battle_payload(self):
        s,c,_=journey()
        c.slot_data_version=4
        c.generic_upgrade_missions=0
        c.max_upgrade_level=5
        c.minerals_per_item=c.vespene_per_item=c.starting_supply_per_item=c.research_cost_reduction_per_item=0
        words=calculate_items(c)[SC2Race.TERRAN]
        self.assertTrue(words[5] & (1<<27))  # Scanner Sweep + Orbital Relay
        self.assertTrue(words[12] & 1)       # War Pigs
        s,c,_=journey(commander="kerrigan")
        self.assertEqual(zerg_command(s,c).split('@')[1][36],"1")

    def test_new_loadouts_and_no_reissue(self):
        for cid,items in (("raynor",("War Pigs","Scanner Sweep (Command Center)")),
                          ("kerrigan",("Psionic Perception",))):
            s,c,_=journey(commander=cid)
            for name in items:
                self.assertEqual(s._logic_owned_item_counts(c)[name],1)
                self.assertNotIn(name,cards.pool(s,c))
            del s.state(c)["purchases"][items[0]]
            invalidate(c)
            commanders.initialize(s,c)
            self.assertNotIn(items[0],s.state(c)["purchases"])

    def test_facility_charges_shared_voucher_once(self):
        s,c,_=journey("meal_voucher",nightmare=True)
        desk=Facility(s,c)
        free=[o for o in desk.snapshot()["offers"] if not o["price"] and o["eligible"]]
        self.assertGreaterEqual(len(free),2)
        wallet=s.credits(c)
        self.assertFalse(desk.buy("invalid"))
        self.assertFalse(shop.economy(s,c)["voucher_used"])
        self.assertTrue(desk.buy(free[0]["token"]))
        self.assertTrue(shop.economy(s,c)["voucher_used"])
        self.assertEqual(wallet,s.credits(c))
        self.assertFalse(desk.buy(free[1]["token"]))
        other=next(o for o in desk.snapshot()["offers"] if o["name"]==free[1]["name"])
        self.assertGreater(other["price"],0)
        self.assertGreater(s.price_for_item("Combat Shield (Marine)",c),0)
        self.assertTrue(desk.buy(other["token"]))
        self.assertEqual(wallet-other["price"],s.credits(c))

    def test_trust_removes_saved_and_locked_stock_without_adding_purchase(self):
        s,c,market=journey()
        name="Combat Shield (Marine)"
        self.assertIn(name,s.shop_candidates(c))
        s.shop_stock(c)
        s.state(c)["shop_stock"].append(name)
        hold=expedition.records(s,c).setdefault("desktop_shop_hold",{})
        hold["pending"]=name
        bounty.state(s,c)["trust"]={"3":35}
        invalidate(c)
        self.assertFalse(s.can_buy_shop_item(c,name))
        self.assertNotIn(name,s.shop_candidates(c))
        self.assertNotIn(name,s.shop_stock(c))
        self.assertNotIn(name,hold.values())
        self.assertNotIn(name,cards.pool(s,c))
        self.assertNotIn(name,[r["itemId"] for r in market.snapshot()["rows"]])
        self.assertNotIn(name,s.state(c)["purchases"])

    def test_checkpoint_last_card_queued_and_empty_are_settled_once(self):
        for nightmare in (False,True):
            s,c,_=journey(nightmare=nightmare)
            c.announcements=None
            locs=[get_location_id(1,i) for i in (1,2,3)]
            name="Combat Shield (Marine)"
            c.slay_config.update(checkpoint_reward_version=5,item_credit_reward=75,tech_draw_limit=4,
                checkpoint_rewards={f"1:{loc}":name for loc in locs})
            # Only the final Marine upgrade is left on the real shop/hero tracks.
            others=set(cards.pool(s,c))-{name}
            s.state(c)["purchases"].update(dict.fromkeys(others,255))
            invalidate(c)
            self.assertEqual(cards.pool(s,c),[name])
            wallet=s.credits(c)
            expedition.checkpoint(c,1,locs[:2])
            bot=SimpleNamespace(ctx=c)
            token,commands=cards._tick_commands(bot,s,None,mission_id=1)
            self.assertIn("?STbegin",commands)
            bot.slay_card_sent=token
            controller=SimpleNamespace(energy_max=4096+token,shield_max=17)
            self.assertEqual(cards._tick_commands(bot,s,controller,mission_id=1),(0,["?STclose"]))
            self.assertEqual(cards.pool(s,c),[])
            self.assertIsNone(cards.active(s,c))
            amount=150 if nightmare else 75
            self.assertEqual(s.credits(c)-wallet,amount)
            self.assertEqual(expedition.checkpoint(c,1,locs),[dict(kind="credits",amount=amount)])
            self.assertEqual(expedition.checkpoint(c,1,locs),[])
            self.assertEqual(s.credits(c)-wallet,amount*2)

    def test_legacy_legendary_becomes_research_without_relic_or_duplicate_boon(self):
        s,c,_=journey()
        name="Legendary Research: Concussed Shells"
        effect=legendary.ROWS[name]["effect"]
        bag=gear.gear(s,c)
        bag["relics"].append(effect)
        bag.setdefault("relic_effect_ownership",{})[effect]=[effect]
        s.state(c)["permanent_boons"]=[effect]
        snap=expedition.records(s,c).setdefault("gear_missions",{})["1"]={"sources":[dict(name="relic::"+effect)]}
        gear.gear(s,c)
        gear.gear(s,c)
        self.assertEqual(s.state(c)["purchases"][name],1)
        self.assertIn(effect,legendary.active(s,c))
        self.assertFalse(owned_relic(s,c,effect))
        self.assertNotIn(effect,s.state(c)["permanent_boons"])
        self.assertNotIn(effect,bag["relic_effect_ownership"])
        self.assertNotIn("relic::"+effect,[entry["name"] for entry in snap["sources"]])
        rows=[r for r in Inventory(s,c).snapshot()["rows"] if r["name"]==legendary.ROWS[name]["name"]]
        self.assertEqual([(r["category"],r["quality"]) for r in rows],[("科技",5)])
        for key in legendary.RETIRED:
            self.assertFalse(gear.random_relic_allowed(key))
            self.assertFalse(gear.developer_relic_allowed(key))

    def test_event_preview_reentry_and_payment(self):
        s,c,_=journey()
        mid=developer.prepare(c,"snake")
        row=events.encounter(c,mid)["options"][0]
        self.assertEqual((row["gain"],row["actual_gain"]),(2000,2000))
        self.assertIn("2000",event_copy.option_markup(row,c))
        self.assertIn("2000",events.effect(row))
        wallet=s.credits(c)
        self.assertTrue(events.resolve(c,mid,"agree"))
        self.assertFalse(events.resolve(c,mid,"agree"))
        self.assertEqual(s.credits(c)-wallet,2000)

    def test_event_duplicate_compensation_matches_preview(self):
        from slay_balance import base_price
        s,c,_=journey()
        row=dict(reward_items=["Marine"])
        expected=2*base_price(s,"Marine")
        self.assertEqual(rewards.preview(s,c,row),([],["Marine"],expected))
        wallet=s.credits(c)
        rewards.grant(s,c,row)
        self.assertEqual(row["conversion_credits"],expected)
        self.assertEqual(s.credits(c)-wallet,expected)

    def test_pending_event_credits_scale_once_and_never_scale_debits(self):
        option=dict(gain=50,actual_gain=0,loss=80,failure_loss=140,cost=90,debt=40,optional_cost=100,
                    reward_fallback_credits=75,potion_overflow_credits=80,unit_fallback_credits=65,
                    resolved_extra_rewards=[dict(credits=30),dict(overflow_credits=40)])
        history=dict(selected="taken",options=[deepcopy(option)])
        self.assertFalse(rewards.scale_credits(history))
        self.assertEqual(history["options"][0],option)
        record=dict(options=[option])
        self.assertTrue(rewards.scale_credits(record))
        self.assertFalse(rewards.scale_credits(record))
        self.assertEqual(option,dict(gain=100,actual_gain=0,loss=80,failure_loss=140,cost=90,debt=40,
            optional_cost=100,reward_fallback_credits=150,potion_overflow_credits=160,unit_fallback_credits=130,
            resolved_extra_rewards=[dict(credits=60),dict(overflow_credits=80)]))
