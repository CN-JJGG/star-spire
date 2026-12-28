"""Developer briefing wins must only credit the Leviathan on confirmed victories."""
from copy import deepcopy
import sys
from unittest.mock import AsyncMock, patch

from test_victory_reward_optional import JourneyCase
import slay_checkpoint_attempt as battle
import slay_kerrigan as kh
from facility import Facility
from worlds.sc2.client import get_location_id

with patch.object(sys, "stdout"):
    from session import skip_battle


class DeveloperVictoryTest(JourneyCase):
    async def asyncSetUp(self):
        self.s, self.c, _ = self.open_journey([1], [])
        c = self.c
        c.slay_config.update(commander_mode=True, commander_id="kerrigan", races=["zerg"],
                             run_seed=54, developer_skip_battles=True)
        c.server_locations = {get_location_id(i, 0) for i in (1, 2, 3)}
        c.missing_locations = c.server_locations.copy()
        c.sc2_run_task = None
        c.final_mission_ids = set()
        self.confirm = AsyncMock()

        async def acknowledge(messages):
            for msg in messages:
                c.checked_locations.update(msg["locations"])
                c.missing_locations.difference_update(msg["locations"])

        c.send_msgs = acknowledge
        c.slay_settle_victory = lambda: battle.settle(self.s, c, self.confirm)
        self.enterContext(patch.object(self.s, "_persist_state", return_value=True))
        self.enterContext(patch.object(self.s, "_request_live_item_refresh"))
        self.enterContext(patch.object(battle, "reserve"))
        self.enterContext(patch("slay_battle_supplies.victory_items", return_value=[]))
        self.freeze = self.enterContext(patch.object(kh, "freeze", side_effect=AssertionError("old Bank")))

    async def test_skip_credits_once_only_after_ack(self):
        s, c = self.s, self.c
        c.slay_config["nodes"]["1"]["boss"] = True
        kh.ledger(s, c).update(history=[dict(id="0", world=2, name="领地", action="hold", desc="")])
        before = kh.snapshot(s, c)
        self.confirm.side_effect = OSError("not yet saved")
        self.assertIn("自动重试", await skip_battle(s, c, 1, -1))
        row = battle.pending(s, c)
        self.assertFalse(row["played"])
        self.assertTrue(row["developer_victory"])
        self.assertNotIn("kh_stats", row)
        self.assertFalse(kh.ledger(s, c).get("pending"))
        row["kh_stats"] = {"Died": 1, "Captains": 5}
        c.slay_state = deepcopy(c.slay_state)
        self.confirm.side_effect = None
        self.assertTrue(await c.slay_settle_victory())
        self.assertTrue(await c.slay_settle_victory())
        self.assertTrue(await skip_battle(s, c, 1, -1))
        view = Facility(s, c).snapshot()["leviathan"]
        self.assertEqual([p["id"] for p in view["pending"]], ["1"])
        self.assertEqual(view["power"], 3)
        self.assertEqual(view["points"], before["points"] + 2)
        self.assertEqual(s.state(c)["rooms"]["credit_bonus"], 20)
        self.assertEqual(s.current_frontier(c), [2])
        self.freeze.assert_not_called()

    async def test_skip_requires_permission_and_is_not_a_generic_unplayed_receipt(self):
        s, c = self.s, self.c
        c.slay_config["developer_skip_battles"] = False
        self.assertTrue(await skip_battle(s, c, 1, -1))
        self.assertIsNone(battle.pending(s, c))
        c.slay_config["developer_skip_battles"] = True
        self.assertTrue(await skip_battle(s, c, 1, 0))
        self.assertIsNone(battle.pending(s, c))
        battle.prepare(s, c, 1, -1, [get_location_id(1, 0)], False, played=False)
        self.assertTrue(await c.slay_settle_victory())
        self.assertFalse(kh.ledger(s, c).get("pending"))
        self.assertFalse(kh.ledger(s, c).get("power"))
        self.freeze.assert_not_called()

    async def test_normal_then_high_risk_with_occupied_planet(self):
        s, c = self.s, self.c
        c.slay_config["nodes"]["2"]["high_risk"] = True
        self.assertEqual(await skip_battle(s, c, 1, -1), "")
        panel = Facility(s, c)
        first = panel.snapshot()["leviathan"]
        self.assertEqual(first["power"], 1)
        token = f"kerrigan:{first['revision']}:planet:1.hold.0"
        self.assertTrue(panel.buy(token))
        self.assertFalse(panel.buy(token))
        income = kh.income(kh.ledger(s, c))
        self.assertGreater(income, 0)
        old_cash = s.state(c)["rooms"]["credit_bonus"]
        c.mission_id_to_location_ids[2].append(1)
        c.checked_locations.add(get_location_id(2, 1))
        with patch("slay_raynor_bounty._sides", return_value=[1]):
            self.assertEqual(await skip_battle(s, c, 2, -1), "")
        view = panel.snapshot()["leviathan"]
        self.assertEqual(view["power"], 1 + 3 + 2)
        self.assertEqual(s.state(c)["rooms"]["credit_bonus"], old_cash + income)
        self.assertEqual([p["id"] for p in view["pending"]], ["2"])
        self.assertTrue(panel.buy(f"kerrigan:{view['revision']}:talent:1"))
        self.assertEqual(panel.snapshot()["leviathan"]["talents"][0]["rank"], 1)

    async def test_other_commander_skip_does_not_activate_leviathan(self):
        s, c = self.s, self.c
        c.slay_config["commander_id"] = "raynor"
        with patch.object(kh, "victory") as grant:
            self.assertEqual(await skip_battle(s, c, 1, -1), "")
            grant.assert_not_called()
        self.assertEqual(s.current_frontier(c), [2])
