"""Battle results use disposable saves and a simulated AP transport."""
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
from queue import Queue
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
import zlib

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


class SettledBattleRouteTest(unittest.IsolatedAsyncioTestCase):
    async def test_refresh_after_shop_displays_persisted_victory(self):
        from MultiServer import Context
        from Utils import restricted_loads
        from worlds.sc2 import slay_the_starcraft as rules
        from worlds.sc2.client import SC2Context, get_location_id
        from worlds.sc2.slay_launcher import RUN_DIR_ENV
        import journey_saves
        import route_view
        from rewards import RewardQueue
        from shop import Shop

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        run = Path(temp.name)
        with patch.object(Context, "_load_game_data"):
            ap = Context("localhost", 0, "", "", 1, 1, False)
        ap.save_filename, ap.saving = run / "server.apsave", True
        ctx = SC2Context(None, None)
        self.addAsyncCleanup(ctx.shutdown)
        ctx.slay_settle_victory = True
        ctx.slay_config = dict(enabled=True, game_mode="adventure", nodes={
            "1": dict(act=1, layer=0, next=[2], mission_name="Liberation Day", credit_reward=300),
            "2": dict(act=1, layer=1, next=[], mission_name="The Outlaws"),
        })
        ctx.slay_state_loaded = True
        rules.state(ctx)["chosen"] = [1]
        ctx.mission_id_to_location_ids = {1: [0], 2: [0]}
        ctx.team, ctx.slot = identity = (0, 1)
        ctx.server = SimpleNamespace(socket=SimpleNamespace(open=True, closed=False, close=AsyncMock()))
        victory = get_location_id(1, 0)
        ctx.missing_locations = ctx.server_locations = {victory, get_location_id(2, 0)}

        async def acknowledge(messages):
            for message in messages:
                if message["cmd"] == "LocationChecks":
                    locations = set(message["locations"])
                    ap.location_checks[identity].update(locations)
                    ctx.checked_locations.update(locations)
                    ctx.missing_locations -= locations

        ctx.send_msgs = acknowledge
        server = SimpleNamespace(output_tail=[])

        def save(token_line):
            self.assertTrue(ap.save(now=True))
            raw = ap.save_filename.read_bytes()
            server.output_tail.append(f"SLAY_SAVE {token_line.split()[1]} {journey_saves._digest(raw)}")

        server.process = SimpleNamespace(poll=lambda: None, stdin=SimpleNamespace(write=save, flush=lambda: None))

        def chart():
            reachable = {mid for mid in rules.current_frontier(ctx) if rules.can_launch(ctx, mid)}
            return {row["id"]: row["state"] for row in route_view.chart_snapshot(rules, ctx, rules.nodes(ctx), reachable, str, 1)}

        async def confirm(**kwargs):
            # AP has acknowledged the check, but the local transaction still gates completion.
            self.assertIn(victory, ctx.checked_locations)
            self.assertEqual(chart(), {1: "open", 2: "locked"})
            return await journey_saves.flush_server(run, server, ctx, **kwargs)

        with patch.dict(os.environ, {RUN_DIR_ENV: str(run)}), patch.object(battle, "reserve"), \
                patch("slay_battle_supplies.victory_items", return_value=[]):
            self.assertEqual(chart(), {1: "open", 2: "locked"})
            battle.prepare(rules, ctx, 1, -1, [victory], False)
            self.assertTrue(await battle.settle(rules, ctx, confirm))
            disk_ap = restricted_loads(zlib.decompress(ap.save_filename.read_bytes()), allow_options=False)
            disk_local = json.loads((run / "slay_state.json").read_bytes())
            self.assertIn(victory, disk_ap["location_checks"][identity])
            self.assertEqual(disk_local["chosen"], [1])
            self.assertNotIn(battle.KEY, disk_local["rooms"])
            self.assertTrue(ctx.is_mission_completed(1))
            rewards = RewardQueue(rules, ctx)
            offer = rewards.snapshot()
            self.assertTrue(rewards.submit(offer["options"][0]["id"]))
            self.assertIsNone(rewards.snapshot())
            Shop(rules, ctx).snapshot()
            self.assertEqual(chart(), {1: "done", 2: "open"})
