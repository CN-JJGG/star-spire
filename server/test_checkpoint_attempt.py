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
                                     node=lambda ctx, mid: ctx.slay_config.get("nodes", {}).get(str(mid), {}),
                                     mission_is_difficulty_outlier=lambda ctx, mid: self.rules.node(ctx, mid).get("high_risk", False),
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
                    self.assertEqual(lab(self.rules, self.ctx)['raw_samples'], {'protoss': 2 * count})
                    self.assertEqual(lab(self.rules, self.ctx)['protoss_victories'], count)
                self.assertIsNone(battle.pending(self.rules, self.ctx))
            settle_potions.assert_not_called()
        self.assertEqual([draw['id'] for draw in lab(self.rules, self.ctx)['protoss_draws']], [str(mission.id) for mission in missions])

    def test_stukov_sample_reward_by_encounter(self):
        import slay_stukov_lab as lab
        from slay_adventure_shop import record_victory

        self.ctx.slay_config.update(commander_id="stukov", stukov_experiments=True,
                                    game_mode="expedition", nodes={})
        self.rules.enabled = self.rules.state_ready = lambda _ctx: True
        self.rules._logic_owned_item_counts = lambda _ctx: {}
        cases = [({}, 2), ({"high_risk": True}, 3), ({"boss": True, "high_risk": True}, 4),
                 ({"act": 4}, 4)]
        with patch("slay_adventure_shop.charge_upkeep"), patch("slay_battle_potions.settle_attempt"), \
                patch("slay_gear_rules.launch_mission"), \
                patch.object(lab, "enemy_races", return_value=["zerg", "protoss", "zerg"]):
            total = 0
            for mid, (node, quantity) in enumerate(cases, 1):
                self.ctx.slay_config["nodes"][str(mid)] = node
                before = deepcopy(self.ctx.slay_state)
                self.assertEqual(lab.sample_count(self.rules, self.ctx, mid), quantity)
                self.assertEqual(before, self.ctx.slay_state)
                total += quantity
                for _ in range(2):
                    record_victory(self.rules, self.ctx, mid)
                    data = lab.lab(self.rules, self.ctx)
                    self.assertEqual(data["raw_samples"], {"zerg": total, "protoss": total})
                    self.assertEqual(data["protoss_victories"], mid)
                    self.assertEqual(len(data["protoss_draws"]), mid)

    def test_stukov_sample_grant_and_disabled_snapshot(self):
        import slay_stukov_lab as lab
        import slay_stukov_hero as hero
        from slay_adventure_shop import record_victory

        self.ctx.slay_config.update(commander_id="stukov", commander_mode=True, stukov_experiments=True,
                                    game_mode="expedition", nodes={"1": {}, "2": {"high_risk": True}, "3": {"boss": True}})
        self.rules.enabled = self.rules.state_ready = lambda _ctx: True
        self.rules._logic_owned_item_counts = lambda _ctx: {hero.STUKOV_HERO_UNLOCK: 1, hero.SAMPLE_GRANT_ITEM: 2}
        with patch("slay_adventure_shop.charge_upkeep"), patch("slay_battle_potions.settle_attempt"), \
                patch("slay_gear_rules.launch_mission"), patch.object(lab, "hero_level", return_value=34) as level, \
                patch("slay_run_options.disabled_items", return_value=[]) as disabled, \
                patch("slay_commanders.kerrigan_build", return_value=(35, [0]*6, 0)), \
                patch.object(lab, "enemy_races", return_value=["protoss", "zerg", "protoss"]):
            self.assertEqual(lab.sample_count(self.rules, self.ctx, 1), 2)
            level.return_value = 35
            self.assertEqual([lab.sample_count(self.rules, self.ctx, mid) for mid in (1, 2, 3)], [3, 4, 5])
            self.assertFalse(int(hero.native_command(self.rules, self.ctx, 1).split()[4]) & (1 << 16))
            lab.freeze(self.rules, self.ctx, 1)
            disabled.return_value = [hero.SAMPLE_GRANT_ITEM]
            self.assertEqual(lab.sample_count(self.rules, self.ctx, 2), 3)
            for _ in range(2):
                record_victory(self.rules, self.ctx, 1)
            data = lab.lab(self.rules, self.ctx)
            self.assertEqual(data["raw_samples"], {"protoss": 3, "zerg": 3})
            self.assertEqual(data["protoss_victories"], 1)
            disabled.return_value = []
            self.ctx.slay_config["stukov_experiments"] = False
            self.assertTrue(int(hero.native_command(self.rules, self.ctx, 2).split()[4]) & (1 << 16))
            self.assertEqual(lab.sample_count(self.rules, self.ctx, 2), 3)

    def test_stukov_sample_snapshot_and_endless_floor(self):
        import slay_stukov_lab as lab
        from slay_adventure_shop import record_victory

        self.ctx.slay_config.update(commander_id="stukov", stukov_experiments=True,
                                    game_mode="endless", nodes={"3": {"high_risk": True}})
        self.rules.enabled = self.rules.state_ready = self.rules.endless_mode = lambda _ctx: True
        self.rules._logic_owned_item_counts = lambda _ctx: {}
        self.ctx.slay_state["endless"] = {"floor": 7}
        with patch.object(lab, "hero_level", return_value=1), patch("slay_gear_rules.launch_mission"), \
                patch.object(lab, "enemy_races", return_value=["terran"]):
            lab.freeze(self.rules, self.ctx, 3)
            self.ctx.slay_config["nodes"]["3"]["high_risk"] = False
            for floor in (7, 7, 8, 8):
                self.ctx.slay_state["endless"]["floor"] = floor
                record_victory(self.rules, self.ctx, 3, floor, played=False)
                expected = 3 if floor == 7 else 5
                self.assertEqual(lab.lab(self.rules, self.ctx)["raw_samples"], {"terran": expected})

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

    async def test_stukov_research_queue_survives_reload_and_claims(self):
        import slay_stukov_lab as lab
        self.ctx.slay_config.update(commander_id="stukov", stukov_experiments=True)
        self.rules.enabled = self.rules.state_ready = lambda _ctx: True
        self.rules._logic_owned_item_counts = lambda _ctx: {}
        with patch.object(lab, "enemy_races", return_value=["protoss"]), patch("slay_gear_rules.launch_mission"):
            for mid in (1, 2, 3):
                lab.award_samples(self.rules, self.ctx, mid, str(mid))
        for mid in (1, 2, 3):
            self.ctx.slay_state = deepcopy(self.ctx.slay_state)
            remaining, queue = lab.protoss_research_state(self.rules, self.ctx)
            self.assertEqual(len(queue), 4 - mid)
            self.assertEqual(queue[0]["id"], str(mid))
            sample = next(item for item in queue[0]["order"] if item in remaining)
            self.assertTrue(lab.choose_protoss(self.rules, self.ctx, str(mid), sample))
            self.assertFalse(lab.choose_protoss(self.rules, self.ctx, str(mid), sample))
        self.assertEqual(lab.pending_protoss(self.rules, self.ctx), 0)
        self.assertEqual(len(set(lab.lab(self.rules, self.ctx)["protoss_unlocked"])), 3)

    async def test_stukov_free_grafts_isolated_and_frozen(self):
        import slay_stukov_lab as lab
        s, ctx = self.rules, self.ctx
        ctx.slay_config.update(commander_id="stukov", stukov_experiments=True, developer_mode=True)
        s.enabled = s.state_ready = lambda _ctx: True
        s._logic_owned_item_counts = lambda _ctx: {}
        data = lab.lab(s, ctx)
        data.update(cultivated={}, raw_samples={"protoss": 2}, loadout={})
        with patch.object(lab, "hero_level", return_value=1), patch.object(lab, "capacity", return_value=0):
            frame = lab.snapshot(s, ctx)
            self.assertTrue(frame["freeGrafts"])
            for host in frame["hosts"]:
                for option in host["options"]:
                    self.assertFalse(option["reason"])
                    self.assertTrue(lab.equip(s, ctx, host["id"], option["id"]))
            self.assertFalse(lab.equip(s, ctx, "tank", "marine_zealot"))
            self.assertTrue(lab.equip(s, ctx, "tank", "tank_immortal"))
            self.assertTrue(lab.equip(s, ctx, "marine", "marine_zealot"))
            with patch.object(lab, "enemy_races", return_value=[]), patch("slay_gear_rules.launch_mission"):
                lab.freeze(s, ctx, 5)
            self.assertTrue(lab.lab(s, ctx)["battles"]["5"]["packet"].startswith("11"))
            self.assertTrue(lab.equip(s, ctx, "tank", None))
            ctx.slay_config["developer_mode"] = False
            self.assertFalse(lab.equip(s, ctx, "tank", "tank_immortal"))
            data = lab.lab(s, ctx)
            self.assertEqual(lab.configured_grafts(s, ctx, {}, data), {})
            self.assertEqual(data["raw_samples"], {"protoss": 2})
            for key in ("cultivated", "loadout"):
                self.assertEqual(data[key], {})
            self.assertNotIn("wild_specimens", data)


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

        # Exercise a real supply instead of the former no-drop placeholder.
        ctx.slay_config.update(run_seed=7, enable_potions=True)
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
