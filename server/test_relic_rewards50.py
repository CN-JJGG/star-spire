"""Exercise the launcher's actual gear, receipt, checkpoint and reward paths."""
from copy import deepcopy
from unittest.mock import AsyncMock, patch

from test_victory_reward_optional import JourneyCase

import slay_adventure_gear as gear
from slay_adventure_shop import record_victory
import slay_checkpoint_attempt as battle
import slay_checkpoint_cards as cards
from slay_expedition import records
from slay_gear_rules import mission_snapshot
import slay_relic_rewards50 as rewards


class RelicRewards(JourneyCase):
    async def asyncSetUp(self):
        self.s, self.c, _ = self.open_journey([], [])
        self.c.slay_config.update(game_mode="expedition", commander_mode=True, commander_id="raynor",
                                  run_seed=11, races=["terran"], starting_credits=0)
        self.enterContext(patch.object(self.s, "_persist_state", return_value=True))

    def give(self, *numbers):
        for number in numbers:
            self.assertTrue(gear.add_gear(self.s, self.c, f"relic::spire_{number:02d}"))

    async def test_cashbox_purchase_and_deduplicated_victories(self):
        s, c = self.s, self.c
        c.slay_config.update(starting_credits=240)
        with patch.object(s, "can_buy_shop_item", return_value=True), patch.object(s, "price_for_item", return_value=180):
            self.assertTrue(s.purchase(c, "relic::spire_09")[0])
        self.assertEqual(rewards._data(s, c)["box_funds"], 60)
        self.assertEqual(s.credits(c), 0)
        self.give(2, 6)
        import slay_relic_shop50 as market
        market.refresh(s, c, 0)
        c.slay_config["nodes"]["2"]["high_risk"] = True
        c.slay_config["nodes"]["4"] = dict(act=1, layer=3, next=[])
        for mid, expected in enumerate((0, 65, 130, 735), 1):
            for _ in range(2):
                record_victory(s, c, mid)
                self.assertEqual(s.credits(c), expected)
            c.slay_state = deepcopy(s.state(c))
        self.assertEqual(rewards._data(s, c)["box_funds"], 0)
        self.assertEqual(rewards._data(s, c)["box_battles"], 4)
        self.assertEqual(rewards._data(s, c)["stamps"], 0)

    async def test_map_and_compass_count_committed_nodes_once(self):
        s, c = self.s, self.c
        c.slay_config["nodes"]["1"]["high_risk"] = True
        records(s, c)["encounters"] = {"10": "chest"}
        self.give(7, 46)
        self.assertFalse(rewards.enter(s, c, 10, unknown=True))
        for mid in (11, 12, 13):
            self.assertTrue(rewards.enter(s, c, mid, unknown=True))
            self.assertFalse(rewards.enter(s, c, mid, unknown=True))
        self.assertEqual(s.credits(c), 0)
        for _ in range(2):
            self.assertTrue(s.commit_mission(c, 1))
            self.assertEqual(s.credits(c), 110)
            self.assertEqual(rewards._data(s, c)["compass_nodes"], 4)
        self.assertEqual(gear.gear(s, c)["relics"], ["spire_07", "spire_46_plus"])
        command = mission_snapshot(s, c, 1)["field50"].split()
        self.assertEqual(command[1][45], "1")
        self.assertEqual(command[2:4], ["520", "260"])
        for _ in range(2):
            record_victory(s, c, 1)
        self.assertEqual(cards.charges(s, c), 4)

    async def test_timed_receipt_after_reconnect_and_act_transition(self):
        from worlds.sc2.client import get_location_id
        s, c = self.s, self.c
        c.slay_config["starting_credits"] = 351
        c.slay_config["nodes"]["2"]["act"] = 2
        self.give(14, 12, 47)
        self.assertEqual(cards.charges(s, c), 5)
        rewards._data(s, c)["scale_battles"] = 3
        self.assertTrue(s.commit_mission(c, 1))
        attempt = battle.Attempt()
        attempt.victory_loop = 20 * 60 * 16 + 1
        locations = {get_location_id(1, 0)}
        c.missing_locations = c.server_locations = locations
        battle.prepare(s, c, 1, -1, locations, False, attempt=attempt)
        c.slay_state = deepcopy(s.state(c))
        c.checked_locations |= locations
        c.missing_locations = set()
        self.assertFalse(rewards.sync(s, c))
        self.assertEqual(s.credits(c), 351)
        for _ in range(2):
            self.assertTrue(await battle.settle(s, c, AsyncMock()))
            self.assertFalse(rewards.sync(s, c))
        self.assertEqual(s.credits(c), 601)  # 351 + 300 victory credits - 50
        self.assertEqual(rewards._data(s, c)["scale_rewards"], 1)
        self.assertEqual(cards.charges(s, c), 6)
        relics = gear.gear(s, c)["relics"]
        self.assertEqual(len(relics), 4)
        self.assertEqual(gear.catalog_entry(gear.RELIC + relics[-1])["quality"], 3)

    async def test_foresight_mysteries_count_after_commit_not_preview(self):
        import slay_events as events
        import slay_expedition as expedition
        s, c = self.s, self.c
        for mid in ("1", "2"):
            c.slay_config["nodes"][mid]["room_type"] = "mystery"
        # Bind the launcher's service-room completion callback to the isolated journey.
        with patch.object(s, "_load_local_config", return_value=c.slay_config), \
                patch.object(s, "_load_local_state", return_value=s.state(c)):
            s.initialize_context(c)
        self.give(46)
        self.assertTrue(gear.add_gear(s, c, "relic::tassadar_vision", allow_event=True))
        self.assertEqual(s.node(c, 1)["room_type"], "event")
        event = events.encounter(c, 1, preview=True)
        self.assertEqual(rewards._data(s, c)["compass_nodes"], 0)
        option = next(o for o in event["options"] if events.option_available(s, c, o) and not o.get("keep_open"))
        self.assertTrue(events.resolve(c, 1, option["id"]))
        self.assertEqual(rewards._data(s, c)["compass_nodes"], 1)
        self.assertEqual(s.node(c, 2)["room_type"], "chest")
        for _ in range(2):
            expedition.enter_cache(c, 2)
            self.assertEqual(rewards._data(s, c)["compass_nodes"], 2)

    async def test_scale_boundary_and_stopwatch(self):
        s, c = self.s, self.c
        c.slay_config["starting_credits"] = 400
        self.give(12, 47)
        record_victory(s, c, 1, victory_loop=15 * 60 * 16)
        record_victory(s, c, 2, victory_loop=15 * 60 * 16 + 1)
        record_victory(s, c, 3, victory_loop=20 * 60 * 16)
        self.assertEqual(s.credits(c), 600)
        c.slay_config["nodes"]["4"] = dict(act=1, layer=3, next=[])
        record_victory(s, c, 4, played=False, developer_victory=True, victory_loop=16)
        self.assertEqual(s.credits(c), 925)
        c.slay_config["starting_credits"] = 0
        s.state(c)["spent"] = 515
        c.slay_config["nodes"]["5"] = dict(act=1, layer=4, next=[])
        record_victory(s, c, 5, victory_loop=20 * 60 * 16 + 1)
        self.assertEqual(s.credits(c), 0)

    async def test_act_acknowledged_after_fourth_win_does_not_pay_twice(self):
        from worlds.sc2.client import get_location_id
        s, c = self.s, self.c
        c.slay_config["nodes"]["2"]["act"] = 2
        self.give(12)
        rewards._data(s, c)["scale_battles"] = 3
        self.assertTrue(s.commit_mission(c, 1))
        record_victory(s, c, 1)
        self.assertEqual(s.credits(c), 325)
        c.checked_locations.add(get_location_id(1, 0))
        self.assertTrue(rewards.sync(s, c))
        self.assertEqual(rewards._data(s, c)["scale_act"], 2)
        self.assertEqual(rewards._data(s, c)["scale_rewards"], 1)
        self.assertEqual(s.credits(c), 625)

    async def test_scale_falls_back_only_when_reward_tier_exhausted(self):
        s, c = self.s, self.c
        c.slay_config["starting_credits"] = 601
        self.give(12)
        data = rewards._data(s, c)
        with patch("slay_relic_rewards.pool", side_effect=[[], ["spire_04"]]) as pools:
            rewards._scale_reward(s, c, data)
            self.assertEqual([call.kwargs["quality"] for call in pools.call_args_list], [3, 2])
            self.assertIn("spire_04", gear.gear(s, c)["relics"])
            self.assertEqual(s.credits(c), 601)
        with patch("slay_relic_rewards.pool", return_value=[]):
            rewards._scale_reward(s, c, data)
            self.assertEqual(s.credits(c), 926)

    async def test_act_change_without_fourth_win(self):
        from worlds.sc2.client import get_location_id
        s, c = self.s, self.c
        c.slay_config["nodes"]["2"]["act"] = 2
        self.give(12)
        self.assertTrue(s.commit_mission(c, 1))
        c.checked_locations.add(get_location_id(1, 0))
        record_victory(s, c, 1)
        self.assertEqual(s.credits(c), 625)
        self.assertFalse(rewards.sync(s, c))

    async def test_support_rewards_and_nightmare_overflow(self):
        s, c = self.s, self.c
        self.give(14, 19)
        self.assertEqual(cards.charges(s, c), 4)
        bag = gear.gear(s, c)["support"]
        self.assertEqual(len(bag), 1)
        record_victory(s, c, 1)
        self.assertEqual(len(bag), 2)
        for item in bag:
            self.assertIn(gear.catalog_entry(gear.POTION + item)["quality"], (2, 3))
        from slay_battle_potions import begin_attempt
        with patch.object(s, "_potion_bank_uses", return_value=set()) as uses:
            begin_attempt(s, c, 2, None)
            serial = gear.gear(s, c)["combat_slots"][0]["serial"]
            uses.return_value = {serial}
            record_victory(s, c, 2)
        self.assertEqual(len(bag), 1)
        bag.extend(bag * 5)
        c.slay_config["nightmare"] = True
        record_victory(s, c, 3)
        self.assertEqual((len(bag), s.credits(c)), (6, 120))

    async def test_clip_full_slot_reserve(self):
        s, c = self.s, self.c
        gear.gear(s, c)["support"] = ["combat_1"] * 6
        self.give(14)
        from slay_battle_supplies import stored
        self.assertEqual(len(stored(s, c)), 1)
        self.assertEqual(cards.charges(s, c), 3)

    async def test_support_saved_by_spoon_is_still_a_use(self):
        from slay_battle_potions import begin_attempt
        s, c = self.s, self.c
        self.give(14, 19)
        self.assertTrue(gear.add_gear(s, c, "relic::strange_spoon"))
        # Seed 11 and serial 5 pass the real spoon preservation roll.
        s.state(c)["potion_serial"] = 4
        with patch.object(s, "_potion_bank_uses", return_value={4}) as uses:
            begin_attempt(s, c, 1, None)
            self.assertEqual(gear.gear(s, c)["combat_slots"][0]["serial"], 5)
            uses.return_value = {4, 5}
            record_victory(s, c, 1)
            self.assertEqual(len(gear.gear(s, c)["support"]), 1)
            begin_attempt(s, c, 2, None)
            record_victory(s, c, 2)
            self.assertEqual(len(gear.gear(s, c)["support"]), 2)

    async def test_lock_reroll_cap_and_nightmare_cooldown(self):
        s, c = self.s, self.c
        self.give(22)
        c.slay_config.update(nightmare=True, tech_draw_limit=1)
        rewards.prepare(s, c, 1)
        cards.ledger(s, c)["spent"] += 1
        record_victory(s, c, 1)
        self.assertFalse(cards.rows(s, c))
        c.slay_config["tech_draw_limit"] = 0
        record_victory(s, c, 2)
        self.assertFalse(cards.rows(s, c))
        c.slay_config["tech_draw_limit"] = 1
        for mid in range(3, 7):
            c.slay_config["nodes"][str(mid)] = dict(act=1, layer=mid - 1, next=[])
            rewards.prepare(s, c, mid)
            record_victory(s, c, mid)
        self.assertEqual([row["mid"] for row in cards.rows(s, c).values()], [3, 6])
        self.assertEqual(s.credits(c), 100)
        self.assertIsNone(cards.active(s, c, in_battle=True))
        self.assertEqual(len(cards.active(s, c)["cards"]), 2)

    async def test_lock_draw_is_an_organ_for_dehaka(self):
        s, c = self.s, self.c
        c.slay_config.update(commander_id="dehaka", races=["zerg"])
        self.give(22)
        record_victory(s, c, 1)
        row = cards.active(s, c)
        self.assertTrue(row["postbattle"])
        self.assertFalse(row["victory"])
        self.assertEqual(len(row["cards"]), 3)
        self.assertTrue(set(row["cards"]).issubset(cards.pool(s, c, victory=False)))
        self.assertTrue(set(row["cards"]).isdisjoint(cards.pool(s, c, victory=True)))
