"""Battle results use disposable in-memory state and a simulated AP transport."""
import asyncio
from copy import deepcopy
from queue import Queue
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import test_save_durability  # Add the portable runtime to sys.path.
from NetUtils import NetworkItem
import slay_checkpoint_attempt as battle


class LocalAPReconnectTest(unittest.IsolatedAsyncioTestCase):
    async def test_client_reconnects_after_loopback_socket_aborts(self):
        import CommonClient as client
        from websockets.legacy.client import connect
        from websockets.legacy.server import serve

        recovered = asyncio.Event()
        connections = 0

        async def handler(socket):
            nonlocal connections
            connections += 1
            if connections == 1:
                socket.transport.abort()
                return
            await socket.send('[{"cmd":"TestRecovered"}]')
            await socket.wait_closed()

        async def received(ctx, packet):
            if packet['cmd'] == 'TestRecovered':
                recovered.set()

        async with serve(handler, '127.0.0.1', 0, ping_interval=None) as listener:
            ctx = client.CommonContext(None, None)
            ctx.username = 'test'
            ctx.current_reconnect_delay = ctx.starting_reconnect_delay = .02
            ctx.handle_connection_loss = lambda message: None
            addr = f'ws://127.0.0.1:{listener.sockets[0].getsockname()[1]}'
            with patch.object(client.websockets, 'connect', connect), patch.object(client, 'process_server_cmd', received):
                try:
                    await ctx.connect(addr)
                    await asyncio.wait_for(recovered.wait(), 2)
                    self.assertEqual(connections, 2)
                finally:
                    await ctx.shutdown()


class CheckpointAttemptTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(slay_state={"rooms": {"credits": 10}}, slay_config={},
                                   items_received=[], locations_info={42: NetworkItem(1, 42, 1, 0)},
                                   announcements=Queue(), checked_locations=set(), locations_checked=set(),
                                   slot=1, server=SimpleNamespace(socket=SimpleNamespace(open=True)),
                                   server_locations={40, 42, 43}, locations_for_mission_id=lambda mid: [40, 42, 43])
        self.rules = SimpleNamespace(state=lambda ctx: ctx.slay_state,
                                     _persist_state=lambda ctx: True, endless_mode=lambda ctx: False,
                                     _request_live_item_refresh=lambda ctx: None)
        self.ctx.send_msgs = AsyncMock(side_effect=self.receive)

    async def receive(self, messages):
        for message in messages:
            if message['cmd'] == 'LocationChecks':
                self.ctx.checked_locations.update(message['locations'])

    def reserve(self, rules, ctx, mid, locations):
        rules.state(ctx)['rooms']['credits'] += 5 * len(locations)

    def test_attempt_reward_is_visible_locally_and_restart_clears_it(self):
        with patch.object(battle, 'reserve', side_effect=self.reserve):
            attempt = battle.Attempt()
            attempt.observe(self.rules, self.ctx, 3, [42, 42, 99])
            attempt.observe(self.rules, self.ctx, 3, [42])
            with attempt.scope(self.rules, self.ctx):
                self.assertEqual(self.ctx.slay_state['rooms']['credits'], 15)
                self.assertEqual([i.location for i in self.ctx.items_received], [42])
            with battle.Attempt().scope(self.rules, self.ctx):
                self.assertEqual(self.ctx.slay_state['rooms']['credits'], 10)
                self.assertEqual(self.ctx.items_received, [])
        self.assertEqual(self.ctx.checked_locations, set())
        self.assertEqual(self.ctx.locations_checked, set())
        self.ctx.send_msgs.assert_not_awaited()

    async def test_victory_survives_disconnect_and_ap_ack_is_not_a_disk_receipt(self):
        with patch.object(battle, 'reserve', side_effect=self.reserve), \
             patch('slay_adventure_shop.record_victory') as record:
            attempt = battle.Attempt()
            attempt.observe(self.rules, self.ctx, 3, [42])
            battle.prepare(self.rules, self.ctx, 3, -1, [40, 42], False, attempt=attempt)
            self.assertEqual(self.ctx.slay_state['rooms']['credits'], 10)
            self.ctx.server.socket.open = False
            failed = AsyncMock(side_effect=ValueError('save not written'))
            self.assertFalse(await battle.settle(self.rules, self.ctx, failed))
            self.ctx.server.socket.open = True
            self.assertFalse(await battle.settle(self.rules, self.ctx, failed))
            self.assertEqual(self.ctx.checked_locations, {40, 42})
            self.assertEqual(self.ctx.slay_state['rooms']['credits'], 10)
            record.assert_not_called()
            self.ctx.slay_state = deepcopy(self.ctx.slay_state)
            self.ctx.slay_state['rooms']['credits'] += 2
            ok = AsyncMock()
            self.assertTrue(await battle.settle(self.rules, self.ctx, ok))
            self.assertTrue(await battle.settle(self.rules, self.ctx, ok))
            self.assertEqual(self.ctx.slay_state['rooms']['credits'], 22)
            self.assertIsNone(battle.pending(self.rules, self.ctx))
            self.ctx.send_msgs.assert_awaited_once()
            ok.assert_awaited_once_with(require_goal=False)
            record.assert_called_once()

    async def test_completion_cache_updates_when_acked_victory_is_settled(self):
        from slay_battle_supplies import pending as pending_supplies
        from worlds.sc2.client import SC2Context, get_location_id
        from worlds.sc2 import slay_the_starcraft as rules

        mid = 3
        victory_location = get_location_id(mid, 0)
        self.ctx.slay_settle_victory = AsyncMock()
        self.ctx.slay_state["rooms"][battle.KEY] = {
            "mid": mid, "floor": -1, "locations": [victory_location],
            "goal": False, "played": True, "before": {}, "after": {},
        }
        self.ctx.checked_locations.add(victory_location)
        self.ctx.is_mission_completed = lambda mission: SC2Context.is_mission_completed(self.ctx, mission)
        self.ctx.missing_locations = set()
        self.ctx.slay_config["starting_credits"] = 10
        confirm = AsyncMock()
        with patch.multiple(
            rules, state=self.rules.state, endless_mode=self.rules.endless_mode,
            _persist_state=self.rules._persist_state, _request_live_item_refresh=self.rules._request_live_item_refresh,
            enabled=lambda ctx: True, state_ready=lambda ctx: True,
            nodes=lambda ctx: {mid: {"credit_reward": 75}},
            chosen_path=lambda ctx: [mid], node=lambda ctx, mission: {},
            item_credit_reward=lambda ctx: 0, _received_credit_replacement_locations=lambda ctx: set(),
            _sync_launcher_manifest_credits=lambda ctx, balance: None,
        ), patch("slay_adventure_shop.record_victory") as record, \
                patch("slay_initial_relics.cursed_penalty", return_value=0), \
                patch("slay_initial_relics.sync_battles"):
            self.assertEqual(rules.completed_mission_ids(self.ctx), set())
            self.assertEqual(rules.credits(self.ctx), 10)
            self.assertEqual(pending_supplies(rules, self.ctx), [])

            self.assertTrue(await battle.settle(rules, self.ctx, confirm))
            self.assertTrue(self.ctx.is_mission_completed(mid))
            self.assertEqual(rules.completed_mission_ids(self.ctx), {mid})
            self.assertEqual(rules.credits(self.ctx), 85)
            self.assertEqual(pending_supplies(rules, self.ctx), [mid])
            self.assertTrue(await battle.settle(rules, self.ctx, confirm))

        confirm.assert_awaited_once_with(require_goal=False)
        record.assert_called_once()

    async def test_stukov_skipped_battles_award_samples_once(self):
        from slay_stukov_lab import lab
        from worlds.sc2.mission_tables import SC2Mission

        self.ctx.slay_config.update(game_mode="expedition", commander_mode=True,
                                    commander_id="stukov", stukov_experiments=True)
        self.rules.enabled = self.rules.state_ready = lambda _ctx: True
        self.rules._logic_owned_item_counts = lambda _ctx: {}
        confirm = AsyncMock()
        missions = [SC2Mission.WELCOME_TO_THE_JUNGLE, SC2Mission.THE_DIG]
        with patch.object(battle, 'reserve', side_effect=self.reserve), \
                patch('slay_adventure_shop.charge_upkeep'), \
                patch('slay_gear_rules.launch_mission', side_effect=lambda _ctx, mid: next(m for m in missions if m.id == mid)), \
                patch('slay_battle_potions.settle_attempt') as settle_potions:
            for count, mission in enumerate(missions, 1):
                for _ in range(2):
                    battle.prepare(self.rules, self.ctx, mission.id, -1, [40], False, played=False)
                    self.assertTrue(await battle.settle(self.rules, self.ctx, confirm))
                    self.ctx.slay_state = deepcopy(self.ctx.slay_state)
                    self.assertEqual(lab(self.rules, self.ctx)['raw_samples'], {'protoss': count})
                    self.assertEqual(lab(self.rules, self.ctx)['protoss_victories'], count)
                self.assertIsNone(battle.pending(self.rules, self.ctx))
            settle_potions.assert_not_called()
        self.assertEqual([draw['id'] for draw in lab(self.rules, self.ctx)['protoss_draws']], [str(mission.id) for mission in missions])

    async def test_stukov_legacy_credit_is_spendable_once(self):
        import slay_stukov_lab as lab
        self.ctx.slay_config.update(game_mode="expedition", commander_mode=True,
                                    commander_id="stukov", stukov_experiments=True)
        self.rules.enabled = self.rules.state_ready = lambda _ctx: True
        self.rules._logic_owned_item_counts = lambda _ctx: {}
        data = lab.lab(self.rules, self.ctx)
        data["protoss_victories"] = 3
        data["protoss_unlocked"] = ["zealot"]
        saved = deepcopy(self.ctx.slay_state)
        for _ in range(2):
            self.assertEqual(lab.pending_protoss(self.rules, self.ctx), 1)
        draw, = lab.protoss_research_state(self.rules, self.ctx)[1]
        self.assertEqual(saved, self.ctx.slay_state)
        self.assertNotIn("zealot", draw["order"])
        self.assertTrue(lab.choose_protoss(self.rules, self.ctx, draw["id"], draw["order"][0]))
        self.assertFalse(lab.choose_protoss(self.rules, self.ctx, draw["id"], draw["order"][0]))
        self.assertEqual(lab.pending_protoss(self.rules, self.ctx), 0)
