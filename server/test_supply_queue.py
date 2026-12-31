"""Exercise the real settlement queue on isolated journeys (including legacy ledgers)."""
from copy import deepcopy
from unittest.mock import AsyncMock

from test_victory_reward_optional import JourneyCase
import slay_battle_supplies as supplies
import slay_adventure_gear as gear
import slay_checkpoint_attempt as battle
from slay_expedition import records
from worlds.sc2.client import StarcraftClientProcessor, get_location_id


class SupplyQueueTest(JourneyCase):
    def journey(self, commander="kerrigan", *, seed=7, completed=(1,), high_risk=False):
        s, c, _ = self.open_journey([1], list(completed))
        c.slay_config.update(commander_mode=True, commander_id=commander, races=["zerg"],
                             run_seed=seed, enable_potions=True, enable_relics=True)
        c.slay_config["nodes"]["1"]["high_risk"] = high_risk
        return s, c, self.open_rewards(s, c)

    async def test_drop_cards_claim_both_once_after_reopening(self):
        s, c, queue = self.journey(high_risk=True)
        gear.gear(s,c)["support"][:] = ["combat_1"] * 6
        first=queue.offer(replay=True)
        self.assertEqual(first["layout"],"cards")
        self.assertTrue(first["claimAll"])
        self.assertEqual(len(first["options"]),2)
        self.assertIn("暂存",first["options"][0]["group"])
        for card in first["options"]:
            for field in ("title","description","icon","rarity","quality","group"):
                self.assertTrue(card[field])
        c.slay_state=deepcopy(c.slay_state)
        resumed=self.open_rewards(s,c)
        cards=resumed.offer(replay=True)["options"]
        self.assertEqual([x["title"] for x in cards],[x["title"] for x in first["options"]])
        self.assertTrue(resumed.submit(cards[0]["id"]))
        self.assertFalse(resumed.submit(cards[1]["id"]))
        self.assertFalse(queue.submit(first["options"][0]["id"]))
        self.assertEqual(resumed.pending()[1],0)
        ledger=records(s,c)["battle_supplies"]
        self.assertEqual(ledger["claimed"],[1])
        self.assertTrue(ledger["history"]["1"]["relic_received"])
        self.assertEqual(ledger["stored_potions"]["1"],ledger["history"]["1"]["potion"])

    async def test_reopening_the_same_offer_keeps_tokens_but_changed_or_consumed_offers_expire(self):
        s,c,queue=self.journey()
        frame=queue.offer(replay=True)
        first=frame["options"][0]["id"]
        c.slay_state=deepcopy(c.slay_state)
        self.assertEqual(frame,queue.offer(replay=True))
        data=records(s,c)["battle_supplies"]
        data["offers"]["1"]["potion"]=data["drops"]["1"]["potion"]="combat_1"
        self.assertFalse(queue.submit(first))
        fresh=queue.offer(replay=True)
        self.assertNotEqual(fresh["options"][0]["id"],first)
        self.assertEqual(fresh,queue.snapshot())
        self.assertTrue(queue.submit(fresh["options"][0]["id"]))
        self.assertFalse(queue.submit(fresh["options"][0]["id"]))
        self.assertEqual(gear.gear(s,c)["support"],["combat_1"])

    async def test_legacy_drop_roll_restores_item_without_redrawing(self):
        s,c,queue=self.journey()
        records(s,c)["battle_supplies"]={"claimed":[],"offers":{"1":{"items":[],"offer_version":5,
            "recruiter":"kerrigan","potion":None}},"drops":{"1":{"potion":"combat_1","relic":None,"balance_version":3}}}
        f=queue.offer(replay=True)
        self.assertEqual(f["options"][0]["title"],gear.title(s,"potion::combat_1"))
        self.assertTrue(queue.submit(f["options"][0]["id"]))
        self.assertEqual(gear.gear(s,c)["support"],["combat_1"])
        self.assertEqual(self.open_rewards(s,c).pending()[1],0)

    async def test_legacy_received_drop_is_not_offered_or_paid_twice(self):
        s,c,queue=self.journey()
        supplies.receive_drops(s,c,1,supplies.offers(s,c,1))
        before=list(gear.gear(s,c)["support"])
        self.assertEqual(len(before),1)
        self.assertEqual(queue.pending(settle_empty=True)[1],0)
        self.assertIsNone(queue.snapshot())
        self.assertEqual(gear.gear(s,c)["support"],before)

    async def test_cantina_is_first_when_only_the_draft_remains(self):
        s,c,queue=self.journey("raynor",seed=0)
        c.slay_config.update(races=["terran"])
        records(s,c)["battle_supplies"]={"claimed":[],"offers":{},"drops":{"1":{"potion":None,"relic":None,"balance_version":3}}}
        signature,count=queue.pending(settle_empty=True)
        self.assertEqual(count,1)
        frame=queue.offer(signature=signature)
        self.assertTrue(frame["title"].startswith("朋友的支援"))
        self.assertEqual(len(frame["options"]),3)
        self.assertTrue(queue.submit(frame["options"][0]["id"]))
        self.assertEqual(queue.pending()[1],0)

    async def test_perfect_victory_caps_technology_and_skips_empty_receipt(self):
        s,c,queue=self.journey(completed=())
        c.mission_id_to_location_ids[1]=[0,1,2,3]
        c.server_locations={get_location_id(1,n) for n in (0,1,2,3)}
        c.missing_locations=c.server_locations.copy()
        c.sc2_run_task=None
        c.final_mission_ids=set()
        c.slay_config["tech_draw_limit"]=1
        records(s,c)["battle_supplies"]={"claimed":[],"offers":{},"drops":{"1":{"potion":None,"relic":None,"balance_version":3}}}
        async def acknowledge(messages):
            for msg in messages:
                c.checked_locations.update(msg["locations"])
                c.missing_locations.difference_update(msg["locations"])
        c.send_msgs=acknowledge
        c.slay_settle_victory=lambda: battle.settle(s,c,AsyncMock())
        proc=StarcraftClientProcessor(c)
        proc.output=lambda msg:None
        proc("/victory")
        self.assertTrue(s.state(c)["auto_victory_next"])
        self.assertFalse(battle.prepare_perfect(s,c,1,-1))
        self.assertTrue(await battle.submit_perfect(s,c))
        self.assertEqual(c.checked_locations,c.server_locations)
        self.assertIsNone(battle.pending(s,c))
        for _ in range(4):
            sig,count=queue.pending(settle_empty=True)
            if not count:break
            frame=queue.offer(signature=sig)
            self.assertEqual(frame["layout"],"cards")
            self.assertNotEqual(frame["title"],"战后军需补给")
            self.assertEqual(frame,queue.offer(replay=True))
            self.assertTrue(queue.submit(frame["options"][0]["id"]))
        self.assertEqual(queue.pending(settle_empty=True)[1],0)
        self.assertIsNone(queue.snapshot())
        self.assertEqual(s.current_frontier(c),[2])
