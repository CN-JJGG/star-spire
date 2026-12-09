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
