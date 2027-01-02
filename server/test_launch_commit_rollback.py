"""Cancelling a launch while it still prepares must not lock the route.

`play_mission()` commits the battle node before the launch task exists, so a
cancel (or a failure) during map/hotkey preparation used to leave the node
committed: `battle_committed()` stayed true, the facility frames kept `running`
and every shop/bounty action was refused. The commit is a transaction now: it is
rolled back when the attempt ends before the battle boundary and sealed for good
once the battle owns the branch.
"""
import asyncio
from contextlib import nullcontext
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

AP = Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"
sys.path.insert(0, str(AP))

from test_victory_reward_optional import JourneyCase
import slay_adventure_gear as gear
import slay_battle_potions as potions
from slay_expedition import lang
import slay_game_init
import slay_hotkey_profiles
import slay_launch
import slay_launch_api
import slay_launch_txn
import slay_raynor_bounty as bounty
from facility import Facility
from worlds._sc2common.bot import main as bot_main
from worlds.sc2 import client as sc2_client
from worlds.sc2.slay_launcher import RUN_DIR_ENV

with patch.object(sys, "stdout"):
    from session import battle_committed


class LaunchRollbackCase(JourneyCase):
    """A real rules/context pair driving the real launch coroutine."""

    async def asyncSetUp(self):
        self.s, self.c, _ = self.open_journey([1], [1])
        c = self.c
        c.slay_config.update(game_mode="expedition", commander_mode=True, commander_id="raynor",
                             run_seed=31, races=["terran"])
        c.sc2_run_task = None
        c.final_mission_ids = set()
        self.notices = []
        c.gui_error = lambda title, message: self.notices.append((title, message))
        run = tempfile.TemporaryDirectory()
        self.addCleanup(run.cleanup)
        self.run = Path(run.name)
        self.enterContext(patch.dict(os.environ, {RUN_DIR_ENV: str(self.run)}))
        self.state_file = self.run / "slay_state.json"
        self.bot = SimpleNamespace(mission_completed=False, setup_done=True, slay_floor_token=None)
        self.enterContext(patch.object(sc2_client, "ArchipelagoBot", Mock(return_value=self.bot)))
        self.enterContext(patch.object(sc2_client, "Bot", Mock(return_value=object())))
        # The lazy SC2World.settings lookup would register host.yaml autosave
        # even though both the lobby bot and the game host are mocked here.
        self.enterContext(patch.object(sc2_client, "SC2World", SimpleNamespace(
            settings=SimpleNamespace(game_windowed_mode=True))))
        self.enterContext(patch.object(slay_launch, "configure_launch_logging", Mock()))
        self.enterContext(patch.object(slay_launch, "install_process_runtime", Mock()))
        self.enterContext(patch.object(slay_launch, "launcher_window_state", AsyncMock()))
        self.enterContext(patch.object(slay_game_init, "prime_barrier", Mock()))
        self.enterContext(patch.object(slay_launch_api, "launch_scope",
                                       lambda *_args: nullcontext()))
        self.begin_attempt = self.enterContext(patch.object(potions, "begin_attempt",
                                                            Mock(wraps=potions.begin_attempt)))
        self.profile = SimpleNamespace(finish=Mock(return_value={}))
        self.prepare_hotkeys = self.enterContext(patch.object(
            slay_hotkey_profiles, "prepare_for_launch", Mock(return_value=self.profile)))
        self.host_game = self.enterContext(patch.object(bot_main, "_host_game", AsyncMock()))
        self.stages = []

    # -- journey state ---------------------------------------------------
    def seed_commit_side_effects(self):
        """Arm every counter a real commit consumes, then persist it."""
        s, c = self.s, self.c
        bag = gear.gear(s, c)
        bag["pending"] = ["combat_1"]
        s.state(c).update(saving_grace_charges=1, risky_investment_charges=1,
                          godmode_next=True, godmode_mission_id=-1,
                          test_effects_next=["investors"], test_clear_next=True)
        self.assertTrue(s._persist_state(c))
        return copy.deepcopy(s.state(c))

    def saved_state(self):
        return json.loads(self.state_file.read_text("utf-8"))

    def expedition_records(self):
        return self.s.state(self.c).get("rooms", {}).get("expedition", {})

    def facility_running(self):
        """The expression session.py puts in every facility/route frame."""
        running = self.c.sc2_run_task is not None and not self.c.sc2_run_task.done()
        return running or battle_committed(self.s, self.c)

    # -- launch ----------------------------------------------------------
    def start_mission(self, mission=2):
        """Commit through the real play_mission and hand back its transaction."""
        launched = []

        async def record(ctx, mission_id, transaction=None):
            launched.append((ctx, mission_id, transaction))

        with patch.object(sc2_client, "starcraft_launch", record):
            self.assertTrue(self.c.play_mission(mission))
        task = self.c.sc2_run_task
        self.c.sc2_run_task = None
        return task, launched

    def prepare_files(self, error=None):
        def prepare(*_args, progress=None):
            if error is not None:
                raise error
            return SimpleNamespace(_slay_installation=None, path=None)
        return prepare

    def watch_progress(self, cancel_after=None):
        """Cancel the launch on the n-th preparation stage, like the UI button."""
        seen = []

        def progress(text, token, elapsed):
            self.stages.append((text, token))
            if token is None:
                return
            seen.append(token)
            if cancel_after is not None and len(seen) == cancel_after:
                slay_launch.cancel_preparation(self.c, token)
        return progress

    def run_launch(self, transaction, mission=2, *, cancel_after=None, prepare_error=None,
                   host_error=None):
        """Run one real launch attempt and return its task."""
        c = self.c
        c.slay_launch_progress = self.watch_progress(cancel_after)
        self.enterContext(patch.object(slay_launch, "prepare_files",
                                       self.prepare_files(prepare_error)))
        if host_error is not None:
            self.host_game.side_effect = host_error
        c.sc2_run_task = asyncio.create_task(slay_launch.launch(c, mission, transaction))
        return c.sc2_run_task


class LaunchCommitRollbackTest(LaunchRollbackCase):
    async def test_cancel_while_preparing_the_map_restores_the_whole_commit(self):
        s, c = self.s, self.c
        before = self.seed_commit_side_effects()
        record_task, launched = self.start_mission(2)
        await record_task
        _, mission, transaction = launched[0]
        self.assertEqual(mission, 2)
        self.assertIsNotNone(transaction)
        # The commit already moved the branch: that is what the route showed.
        self.assertEqual(s.chosen_path(c), [1, 2])
        self.assertTrue(battle_committed(s, c))
        self.assertTrue(self.facility_running())
        self.assertTrue(s.state(c)["temporary_blessings"]["2"])
        self.assertEqual(s.state(c)["godmode_mission_id"], 2)
        self.assertEqual(self.saved_state()["chosen"], [1, 2])
        self.assertEqual(self.expedition_records()["gear"]["pending"], [])
        self.assertIn("2", self.expedition_records()["gear_missions"])
        self.assertIn("active_potion_mission", self.expedition_records())
        self.assertEqual(s.state(c)["saving_grace_charges"], 0)

        task = self.run_launch(transaction, cancel_after=1)
        with self.assertRaises(asyncio.CancelledError):
            await task
        await asyncio.gather(c.slay_file_preparation, return_exceptions=True)

        # Every committed side effect is back, exactly as it was before the click.
        self.assertEqual(c.slay_state, before)
        self.assertEqual(self.saved_state(), json.loads(json.dumps(before)))
        self.assertEqual(s.chosen_path(c), [1])
        self.assertEqual(s.state(c)["temporary_blessings"], before.get("temporary_blessings", {}))
        self.assertEqual(self.expedition_records()["gear"]["pending"], ["combat_1"])
        self.assertNotIn("2", self.expedition_records().get("gear_missions", {}))
        self.assertNotIn("active_potion_mission", self.expedition_records())
        self.assertEqual(s.state(c)["saving_grace_charges"], 1)
        self.assertEqual(s.state(c)["risky_investment_charges"], 1)
        self.assertTrue(s.state(c)["godmode_next"])
        self.assertEqual(s.state(c)["godmode_mission_id"], -1)
        self.assertEqual(s.state(c)["test_effects_next"], ["investors"])
        self.assertTrue(s.state(c)["test_clear_next"])
        self.assertEqual(s.state(c).get("test_mission_overrides"),
                         before.get("test_mission_overrides"))
        self.assertNotIn("checkpoint_rewards", c.slay_config)

        # The route is unlocked again: no battle lock, no running flag.
        self.assertFalse(battle_committed(s, c))
        self.assertFalse(self.facility_running())
        self.assertNotIn("running", Facility(s, c).snapshot())
        self.begin_attempt.assert_not_called()
        self.host_game.assert_not_awaited()

        # The bounty bar the report named is usable again.
        board = bounty.ensure_board(s, c)
        self.assertTrue(board.get("board"))
        self.assertTrue(bounty.accept(s, c, board["board"][0]["id"]))

        # A fresh read of the file (client restart) keeps the branch withdrawn.
        c.slay_state = self.saved_state()
        self.assertFalse(battle_committed(s, c))
        self.assertEqual(s.chosen_path(c), [1])

    async def test_cancel_while_preparing_hotkeys_restores_before_finish(self):
        s, c = self.s, self.c
        before = self.seed_commit_side_effects()
        record_task, launched = self.start_mission(2)
        await record_task
        transaction = launched[0][2]

        task = self.run_launch(transaction, cancel_after=2)
        with self.assertRaises(asyncio.CancelledError):
            await task

        self.assertEqual(c.slay_state, before)
        self.assertEqual(self.saved_state(), json.loads(json.dumps(before)))
        self.assertFalse(battle_committed(s, c))
        self.assertEqual([stage for stage, _ in self.stages][:2],
                         [lang("Preparing mission files", "正在准备地图和模组"),
                          lang("Preparing hotkey profile", "正在准备快捷键配置")])
        self.profile.finish.assert_called_once_with()
        self.begin_attempt.assert_not_called()
        self.host_game.assert_not_awaited()

    async def test_preparation_error_before_the_boundary_restores_the_branch(self):
        s, c = self.s, self.c
        before = self.seed_commit_side_effects()
        record_task, launched = self.start_mission(2)
        await record_task
        transaction = launched[0][2]

        task = self.run_launch(transaction, prepare_error=OSError("map cache write failed"))
        await task

        self.assertEqual(c.slay_state, before)
        self.assertFalse(battle_committed(s, c))
        self.assertFalse(self.facility_running())
        self.assertEqual(s.chosen_path(c), [1])
        self.assertIsNotNone(c.slay_launch_error)
        self.assertTrue(any("map cache write failed" in message for _, message in self.notices))
        self.begin_attempt.assert_not_called()

    async def test_launch_ended_after_the_boundary_keeps_the_battle_locked(self):
        s, c = self.s, self.c
        self.seed_commit_side_effects()
        record_task, launched = self.start_mission(2)
        await record_task
        transaction = launched[0][2]

        task = self.run_launch(transaction, host_error=asyncio.CancelledError())
        with self.assertRaises(asyncio.CancelledError):
            await task

        self.assertTrue(transaction.sealed)
        self.begin_attempt.assert_called_once()
        self.assertEqual(s.chosen_path(c), [1, 2])
        self.assertTrue(battle_committed(s, c))
        self.assertEqual(self.saved_state()["chosen"], [1, 2])

    async def test_battle_error_after_the_boundary_keeps_the_battle_locked(self):
        s, c = self.s, self.c
        self.seed_commit_side_effects()
        record_task, launched = self.start_mission(2)
        await record_task
        transaction = launched[0][2]

        task = self.run_launch(transaction, host_error=RuntimeError("SC2 connection lost"))
        await task

        self.assertTrue(transaction.sealed)
        self.assertEqual(s.chosen_path(c), [1, 2])
        self.assertTrue(battle_committed(s, c))
        self.assertIsNotNone(c.slay_launch_error)
        self.assertTrue(any("SC2 connection lost" in message for _, message in self.notices))

    async def test_retrying_the_committed_battle_keeps_its_lock(self):
        s, c = self.s, self.c
        self.seed_commit_side_effects()
        record_task, launched = self.start_mission(2)
        await record_task
        self.assertIsNotNone(launched[0][2])

        # The retry of the battle already on the route is not a new branch.
        retry_task, retry = self.start_mission(2)
        await retry_task
        self.assertIsNone(retry[0][2])
        self.assertEqual(s.chosen_path(c), [1, 2])

        task = self.run_launch(None, cancel_after=1)
        with self.assertRaises(asyncio.CancelledError):
            await task

        self.assertEqual(s.chosen_path(c), [1, 2])
        self.assertTrue(battle_committed(s, c))
        self.assertTrue(self.facility_running())

    async def test_refused_commit_leaves_the_journey_untouched(self):
        s, c = self.s, self.c
        before = self.seed_commit_side_effects()
        c.missions_unlocked = True
        launched = []
        with patch.object(sc2_client, "starcraft_launch", lambda *args: launched.append(args)):
            self.assertFalse(c.play_mission(3))
        self.assertEqual(launched, [])
        self.assertIsNone(c.sc2_run_task)
        self.assertEqual(c.slay_state, before)
        self.assertEqual(self.saved_state()["chosen"], [1])
        self.assertEqual(s.chosen_path(c), [1])
        self.assertEqual(s.state(c)["temporary_blessings"], before.get("temporary_blessings", {}))
        self.assertTrue(s.state(c)["godmode_next"])
        self.assertEqual(s.state(c)["saving_grace_charges"], 1)
        self.assertNotIn("gear_missions", self.expedition_records())
        self.assertFalse(battle_committed(s, c))

    async def test_sealed_transaction_never_rolls_back_again(self):
        s, c = self.s, self.c
        self.seed_commit_side_effects()
        record_task, launched = self.start_mission(2)
        await record_task
        transaction = launched[0][2]
        self.assertTrue(transaction.seal())
        self.assertFalse(transaction.seal())
        self.assertFalse(slay_launch_txn.rollback_launch_commit(transaction, c))
        self.assertEqual(s.chosen_path(c), [1, 2])
        self.assertTrue(battle_committed(s, c))


class EndlessCommitRollbackTest(LaunchRollbackCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        c, s = self.c, self.s
        c.slay_config.update(game_mode="endless", commander_mode=False)
        s.state(c)["chosen"] = []
        s.state(c)["endless"] = {"floor": 0, "selected": None, "history": [],
                                 "choices": [{"mission_id": 2, "difficulty_override": 3}]}
        self.assertTrue(s._persist_state(c))
        self.assertTrue(s.can_launch(c, 2))

    async def test_new_endless_selection_rolls_back_selected_and_difficulty(self):
        s, c = self.s, self.c
        self.assertIsNone(s.state(c)["endless"]["selected"])
        self.assertEqual(c.difficulty_override, -1)
        transaction = slay_launch_txn.capture(s, c, 2)
        self.assertIsNotNone(transaction)
        self.assertTrue(s.commit_mission(c, 2))
        self.assertEqual(s.state(c)["endless"]["selected"], 2)
        self.assertEqual(c.difficulty_override, 3)
        self.assertTrue(slay_launch_txn.rollback_launch_commit(transaction, c))
        self.assertIsNone(s.state(c)["endless"]["selected"])
        self.assertEqual(c.difficulty_override, -1)
        self.assertIsNone(self.saved_state()["endless"]["selected"])
        self.assertFalse(battle_committed(s, c))

    async def test_retrying_the_selected_endless_battle_keeps_its_lock(self):
        s, c = self.s, self.c
        self.assertTrue(s.commit_mission(c, 2))
        self.assertIsNone(slay_launch_txn.capture(s, c, 2))
        self.assertTrue(battle_committed(s, c))


if __name__ == "__main__":
    unittest.main()
