"""A settled victory unlocks the next node on its own; the post-battle reward stays optional.

The route half and the reward half are checked separately:

* 胜利落盘   —— `settle()` writes the win, the frontier moves, the next node launches.
* 可选       —— the reward frame is offered once per queue and never required.
* 真实启动   —— `can_launch()` on the next node stays true with rewards still queued.
* 不丢/不重复 —— the queue is re-derived from persisted state and each win is claimed once.
"""
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
import zlib

import test_save_durability  # Add the portable runtime to sys.path.
import slay_checkpoint_attempt as battle
from rewards import RewardQueue


NODES = {
    "1": dict(act=1, layer=0, next=[2], mission_name="Liberation Day", credit_reward=300),
    "2": dict(act=1, layer=1, next=[3], mission_name="The Outlaws"),
    "3": dict(act=1, layer=2, next=[], mission_name="Zero Hour"),
}


class JourneyCase(unittest.IsolatedAsyncioTestCase):
    """A real rules/context pair over a hand-written three-node act."""

    def open_journey(self, chosen, completed):
        from MultiServer import Context
        from worlds.sc2 import slay_the_starcraft as rules
        from worlds.sc2.client import SC2Context, get_location_id

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run = Path(temp.name)
        with patch.object(Context, "_load_game_data"):
            self.ap = Context("localhost", 0, "", "", 1, 1, False)
        self.ap.save_filename, self.ap.saving = self.run / "server.apsave", True
        ctx = SC2Context(None, None)
        self.addAsyncCleanup(ctx.shutdown)
        ctx.slay_settle_victory = True
        ctx.slay_config = dict(enabled=True, game_mode="adventure", nodes=deepcopy(NODES))
        ctx.slay_state_loaded = True
        rules.state(ctx)["chosen"] = list(chosen)
        ctx.mission_id_to_location_ids = {mid: [0] for mid in (1, 2, 3)}
        ctx.team, ctx.slot = identity = (0, 1)
        ctx.server = SimpleNamespace(socket=SimpleNamespace(open=True, closed=False, close=AsyncMock()))
        ctx.checked_locations = {get_location_id(mid, 0) for mid in completed}
        return rules, ctx, identity

    def chart(self, rules, ctx):
        import route_view
        reachable = {mid for mid in rules.current_frontier(ctx) if rules.can_launch(ctx, mid)}
        return {row["id"]: row["state"] for row in
                route_view.chart_snapshot(rules, ctx, rules.nodes(ctx), reachable, str, 1)}

    def open_rewards(self, rules, ctx):
        return RewardQueue(rules, ctx)


class SettledVictoryUnlocksRouteTest(JourneyCase):
    async def test_next_node_launches_before_any_reward_is_claimed(self):
        from MultiServer import Context  # noqa: F401
        from worlds.sc2.client import get_location_id
        import journey_saves
        from worlds.sc2.slay_launcher import RUN_DIR_ENV

        rules, ctx, identity = self.open_journey(chosen=[1], completed=[])
        victory = get_location_id(1, 0)
        ctx.missing_locations = ctx.server_locations = {victory, get_location_id(2, 0)}

        async def acknowledge(messages):
            for message in messages:
                if message["cmd"] == "LocationChecks":
                    locations = set(message["locations"])
                    self.ap.location_checks[identity].update(locations)
                    ctx.checked_locations.update(locations)
                    ctx.missing_locations -= locations

        ctx.send_msgs = acknowledge
        server = SimpleNamespace(output_tail=[])

        def save(token_line):
            self.assertTrue(self.ap.save(now=True))
            raw = self.ap.save_filename.read_bytes()
            server.output_tail.append(f"SLAY_SAVE {token_line.split()[1]} {journey_saves._digest(raw)}")

        server.process = SimpleNamespace(poll=lambda: None, stdin=SimpleNamespace(write=save, flush=lambda: None))

        async def confirm(**kwargs):
            return await journey_saves.flush_server(self.run, server, ctx, **kwargs)

        with patch.dict(os.environ, {RUN_DIR_ENV: str(self.run)}), \
                patch.object(battle, "reserve"), \
                patch("slay_battle_supplies.victory_items", return_value=[]):
            # Before the win is confirmed the node is still the current one.
            self.assertEqual(self.chart(rules, ctx), {1: "open", 2: "locked", 3: "locked"})
            battle.prepare(rules, ctx, 1, -1, [victory], False)
            self.assertTrue(await battle.settle(rules, ctx, confirm))

            # 胜利落盘: the win is written and the settlement row is gone.
            self.assertIsNone(battle.pending(rules, ctx))
            self.assertTrue(ctx.is_mission_completed(1))

            # 真实启动: the next node is the frontier and it can be launched,
            # with the reward still sitting unclaimed in the queue.
            self.assertEqual(rules.current_frontier(ctx), [2])
            self.assertTrue(rules.can_launch(ctx, 2))
            self.assertFalse(battle.pending(rules, ctx))
            self.assertFalse(rules.state(ctx).get("rooms", {}).get(battle.KEY))
            self.assertEqual(self.chart(rules, ctx), {1: "done", 2: "open", 3: "locked"})

            rewards = self.open_rewards(rules, ctx)
            signature, pending = rewards.pending()
            self.assertEqual(pending, 1)

            # 真实启动: the commitment the launch branch performs, taken while the
            # reward above is still queued (that is what used to return False).
            self.assertTrue(rules.commit_mission(ctx, 2))
            self.assertEqual(rules.chosen_path(ctx), [1, 2])
            self.assertEqual(rules.current_frontier(ctx), [2])
            self.assertEqual(rewards.pending(), (signature, 1))

            # 可选: the frame is offered once, then the route keeps the screen.
            offer = rewards.offer(signature=signature)
            self.assertIsNotNone(offer)
            self.assertIsNone(rewards.offer())
            self.assertEqual(rewards.pending(), (signature, 1))

            # The same queue is readable again (restart, refresh) without gain or loss.
            revived = self.open_rewards(rules, ctx)
            self.assertEqual(revived.pending(), (signature, 1))
            frame = revived.offer(replay=True)
            self.assertIsNotNone(frame)

            # Claiming is still possible later, and the route does not regress.
            self.assertTrue(revived.submit(frame["options"][0]["id"]))
            self.assertEqual(revived.pending()[1], 0)
            self.assertEqual(rules.current_frontier(ctx), [2])
            self.assertEqual(self.chart(rules, ctx), {1: "done", 2: "open", 3: "locked"})


class UnclaimedRewardQueueTest(JourneyCase):
    async def test_old_rewards_survive_reopen_and_are_claimed_once(self):
        rules, ctx, _ = self.open_journey(chosen=[1, 2], completed=[1, 2])
        rewards = self.open_rewards(rules, ctx)

        # Both wins are still queued, oldest first: nothing is lost by leaving.
        signature, pending = rewards.pending()
        self.assertEqual(pending, 2)
        self.assertEqual(rewards.pending(), (signature, 2))

        def ledger():
            # Every claim is its own transaction; re-read instead of holding the dict.
            return rules.state(ctx)["rooms"]["expedition"]["battle_supplies"]

        with patch("slay_battle_supplies.victory_items", return_value=[]):
            frame = rewards.offer(replay=True)
            self.assertIsNotNone(frame)
            self.assertEqual(ledger()["claimed"], [])

            # Claiming the first queued win retires only that win.
            self.assertTrue(rewards.submit(frame["options"][0]["id"]))
            self.assertEqual(rewards.pending()[1], 1)
            self.assertEqual(ledger()["claimed"], [1])
            self.assertEqual(sorted(ledger()["history"]), ["1"])

            # Dismissing (as after a claim) keeps the rest quiet but claimable.
            rewards.dismiss()
            self.assertIsNone(rewards.offer())
            # A stale token cannot pay the same win twice.
            self.assertFalse(rewards.submit(frame["options"][0]["id"]))
            self.assertEqual(rewards.pending()[1], 1)

            # 仍可领取: a reopened queue still contains the older win, then empties.
            later = rewards.offer(replay=True)
            self.assertIsNotNone(later)
            self.assertTrue(rewards.submit(later["options"][0]["id"]))
            self.assertEqual(rewards.pending()[1], 0)
            self.assertEqual(ledger()["claimed"], [1, 2])
            self.assertEqual(sorted(ledger()["history"]), ["1", "2"])

        # The route advanced on the wins alone, not on the claims.
        self.assertEqual(rules.current_frontier(ctx), [3])
        self.assertTrue(rules.can_launch(ctx, 3))


if __name__ == "__main__":
    unittest.main()
