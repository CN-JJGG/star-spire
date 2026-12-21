"""Durability tests use disposable Runs, never the user's save directory."""
import asyncio
from collections import deque
from contextlib import ExitStack
from copy import deepcopy
import json
import os
import pickle
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zlib

RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
sys.path[:0] = [str(RUNTIME), str(RUNTIME / "Runtime" / "Archipelago")]
os.environ.setdefault("SKIP_REQUIREMENTS_UPDATE", "1")
import journey_saves as saves
import MultiServer as ap
from slay_expedition import transaction


class DurabilityTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run = Path(temp.name) / "run1"
        self.run.mkdir()
        self.files = saves.REQUIRED + saves.SERVER_FILES
        config = {"run_id": "run1", "run_seed": 777, "player_name": "Alice"}
        self.initial = {
            "run.json": json.dumps(config).encode(),
            "manifest.json": json.dumps(dict(config, save_name="Original")).encode(),
            "slay_state.json": b'{"credits": 5}',
            "server.apsave": zlib.compress(pickle.dumps({"location_checks": {(0, 1): {42}}})),
        }
        for name, data in self.initial.items():
            (self.run / name).write_bytes(data)
        self.ctx = SimpleNamespace(slot=1, team=0, checked_locations={42}, locations_checked={42},
                                   server=SimpleNamespace(socket=SimpleNamespace(open=True)))
        self.server = SimpleNamespace(output_tail=deque(maxlen=12))
        self.server.process = SimpleNamespace(poll=lambda: None, stdin=SimpleNamespace(flush=lambda: None))
        self.reply = self.ack
        self.server.process.stdin.write = lambda line: self.reply(line.split()[1])
        self.rules = SimpleNamespace(_persist_state=lambda ctx: True)

    def ack(self, token):
        self.server.output_tail.append(f"SLAY_SAVE {token} {saves._digest(self.initial['server.apsave'])}")

    async def capture(self):
        return await saves.capture(self.run, self.rules, self.ctx, self.server, "snapshot", "manual")

    def contents(self):
        return {name: (self.run / name).read_bytes() for name in self.files}

    async def test_stale_failed_and_mismatched_receipts_cannot_publish(self):
        for reply in (lambda token: self.ack('a'*32),
                      lambda token: self.server.output_tail.append(f"SLAY_SAVE {token} failed"),
                      lambda token: self.server.output_tail.append(f"SLAY_SAVE {token} {'0'*64}")):
            self.reply = reply
            with self.subTest(reply=reply), patch.object(saves, 'SAVE_CONFIRM_TIMEOUT', .05):
                with self.assertRaises(ValueError):
                    await self.capture()
                self.assertFalse((self.run / saves.SLOTS).exists())
        self.assertEqual(self.contents(), self.initial)

    async def test_goal_requires_persisted_ap_status(self):
        with self.assertRaisesRegex(ValueError, '终局胜利尚未确认'):
            await saves.flush_server(self.run, self.server, self.ctx, require_goal=True)
        raw = zlib.compress(pickle.dumps({"location_checks": {(0, 1): {42}},
                                         "client_game_state": {(0, 1): 30}}))
        self.initial['server.apsave'] = raw
        (self.run / 'server.apsave').write_bytes(raw)
        self.assertEqual(await saves.flush_server(self.run, self.server, self.ctx, require_goal=True),
                         ('server.apsave', raw))

    async def test_save_wait_allows_the_event_loop_to_deliver_receipt(self):
        self.reply = lambda token: asyncio.get_running_loop().call_soon(self.ack, token)
        with patch.object(saves, 'SAVE_CONFIRM_TIMEOUT', .5):
            slot = await self.capture()
        self.assertTrue((self.run / saves.SLOTS / slot['id'] / 'slot.json').is_file())

    async def test_disconnected_exit_preserves_local_state_without_publishing_slot(self):
        self.ctx.server.socket.open = False
        state = self.run / 'slay_state.json'
        def write_local(ctx):
            state.write_text('{"credits": 99}', encoding='utf-8')
            return True
        self.rules._persist_state = write_local
        async def no_pending_autosave():
            return None
        with self.assertRaisesRegex(ValueError, '旅程连接已断开'):
            await saves.finish(self.run, self.rules, self.ctx, self.server, no_pending_autosave)
        self.assertEqual(json.loads(state.read_bytes()), {'credits': 99})
        self.assertEqual((self.run / 'server.apsave').read_bytes(), self.initial['server.apsave'])
        self.assertFalse((self.run / saves.SLOTS).exists())

    async def test_pending_check_or_failed_local_write_cannot_publish(self):
        self.ctx.locations_checked.add(43)
        with self.assertRaisesRegex(ValueError, '检查点'):
            await self.capture()
        self.ctx.locations_checked.remove(43)
        self.rules._persist_state = lambda ctx: False
        with self.assertRaisesRegex(ValueError, '尚未写入'):
            await self.capture()
        self.assertFalse((self.run / saves.SLOTS).exists())
        self.assertEqual(self.contents(), self.initial)

    async def test_slot_stage_failure_keeps_previous_slot_and_cleans_temp(self):
        previous = await self.capture()
        with patch.object(saves, '_write', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                await self.capture()
        self.assertEqual([p.name for p in (self.run / saves.SLOTS).iterdir()], [previous['id']])

    async def test_restore_validates_hash_and_restores_both_states_without_reverting_name(self):
        slot = (await self.capture())['id']
        (self.run / 'slay_state.json').write_bytes(b'{"credits": 99}')
        (self.run / 'server.apsave').write_bytes(b'New AP state')
        path = self.run / 'manifest.json'
        path.write_text(self.initial['manifest.json'].decode().replace('Original', 'Renamed'), encoding='utf8')
        old = self.contents()
        saved_file = self.run / saves.SLOTS / slot / 'slay_state.json'
        saved_file.write_bytes(b'corrupt')
        with self.assertRaises(ValueError):
            saves.restore(self.run, slot)
        self.assertEqual(self.contents(), old)
        saved_file.write_bytes(self.initial['slay_state.json'])
        saves.restore(self.run, slot)
        expected = dict(self.initial, **{'manifest.json': path.read_bytes()})
        self.assertEqual(self.contents(), expected)
        self.assertEqual(json.loads(path.read_bytes())['save_name'], 'Renamed')
        self.assertFalse((self.run / '.restore-journey').exists())

    async def test_restore_replace_failure_rolls_back_and_recovery_replays(self):
        slot = (await self.capture())['id']
        (self.run / 'slay_state.json').write_bytes(b'{"credits": 99}')
        (self.run / 'server.apsave').write_bytes(b'New AP state')
        before = self.contents()
        replace = Path.replace

        def fail_ap(path, target):
            if path.name == 'server.apsave':
                raise PermissionError('busy')
            return replace(path, target)

        with patch.object(Path, 'replace', fail_ap), self.assertRaises(PermissionError):
            saves.restore(self.run, slot)
        self.assertEqual(self.contents(), before)
        self.assertFalse((self.run / '.restore-journey').exists())
        (self.run / '.restore-journey').write_text(slot, encoding='ascii')
        saves.restore(self.run)
        self.assertEqual(json.loads((self.run / 'manifest.json').read_bytes()), json.loads(self.initial['manifest.json']))
        self.assertEqual((self.run / 'slay_state.json').read_bytes(), self.initial['slay_state.json'])
        self.assertEqual((self.run / 'server.apsave').read_bytes(), self.initial['server.apsave'])

    def test_lock_conflicts_with_independent_process_then_releases(self):
        code = ('import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); '
                'from journey_saves import exclusive; '
                '\ntry:\n with exclusive(Path(sys.argv[2])): pass\nexcept ValueError: sys.exit(4)')
        argv = [sys.executable, '-B', '-c', code, str(RUNTIME), str(self.run)]
        with saves.exclusive(self.run):
            self.assertEqual(subprocess.run(argv, timeout=10, check=False).returncode, 4)
        self.assertEqual(subprocess.run(argv, timeout=10, check=False).returncode, 0)

    @patch.object(ap.Context, "_load_game_data")
    def test_ap_failure_keeps_old_bytes_and_dirty_flag(self, _load_game_data):
        ctx = ap.Context('localhost', 0, '', '', 1, 1, False)
        path = self.run / 'server.apsave'
        ctx.save_filename, ctx.saving = path, True
        with self.assertLogs(level='ERROR'), patch.object(ap.os, 'replace', side_effect=PermissionError('busy')):
            self.assertFalse(ctx.save(now=True))
        self.assertEqual(path.read_bytes(), self.initial['server.apsave'])
        self.assertTrue(ctx.save_dirty)
        self.assertFalse(list(self.run.glob('.apsave-*')))
        self.assertTrue(ctx.save(now=True))
        self.assertFalse(ctx.save_dirty)
        self.assertIn('location_checks', pickle.loads(zlib.decompress(path.read_bytes())))

    @patch.object(ap.Context, "_load_game_data")
    def test_ap_save_serializes_snapshot_and_write(self, _load_game_data):
        ctx = ap.Context('localhost', 0, '', '', 1, 1, False)
        ctx.save_filename, ctx.saving = self.run / 'server.apsave', True
        first, release = threading.Event(), threading.Event()
        second = threading.Event()
        results = []

        def snapshot():
            if not first.is_set():
                first.set()
                release.wait(5)
                return {'seq': 1}
            second.set()
            return {'seq': 2}

        ctx.get_save = snapshot
        jobs = [threading.Thread(target=lambda: results.append(ctx.save(now=True))) for _ in range(2)]
        jobs[0].start()
        try:
            self.assertTrue(first.wait(5))
            jobs[1].start()
            self.assertFalse(second.wait(.1))
        finally:
            release.set()
            for job in jobs:
                if job.ident is not None:
                    job.join(5)
        self.assertEqual(results, [True, True])
        self.assertEqual(pickle.loads(zlib.decompress(ctx.save_filename.read_bytes())), {'seq': 2})

    def test_corrupt_state_and_failed_replace_preserve_original(self):
        from worlds.sc2 import slay_the_starcraft as rules
        ctx = SimpleNamespace(slay_state={}, slay_state_loaded=True)
        with tempfile.TemporaryDirectory() as folder, patch.object(rules, "enabled", return_value=True):
            path = Path(folder) / "slay_state.json"
            with patch.object(rules, "_state_file", return_value=path):
                for bad in (b"{", b"[]", b"null"):
                    path.write_bytes(bad)
                    with self.assertRaises(ValueError):
                        rules._load_local_state(ctx)
                    self.assertEqual(path.read_bytes(), bad)
                ctx.slay_state = {"purchases": {rules.MERC_ARMORED: 6}}
                self.assertTrue(rules._persist_state(ctx))
                before = path.read_bytes()
                self.assertEqual(rules._load_local_state(ctx)["purchases"][rules.MERC_ARMORED], 6)
                with patch.object(Path, "replace", side_effect=OSError("disk error")):
                    self.assertFalse(rules._persist_state(ctx))
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(list(path.parent.iterdir()), [path])

    def test_expedition_transaction_rolls_back_on_persist_failure(self):
        rules = SimpleNamespace(state=lambda ctx: ctx.slay_state, _persist_state=lambda ctx: False,
                                _request_live_item_refresh=lambda ctx: self.fail('uncommitted refresh'))
        ctx = SimpleNamespace(slay_state={'credits': 5})
        with self.assertRaises(OSError):
            transaction(rules, ctx, lambda: ctx.slay_state.update(credits=99))
        self.assertEqual(ctx.slay_state, {'credits': 5})

    def test_stukov_battle_saves_route_and_grafts_together(self):
        import slay_gear_rules as gear
        import slay_stukov_lab as lab
        from worlds.sc2 import slay_the_starcraft as rules
        from worlds.sc2.mission_tables import SC2Mission

        mission = SC2Mission.LAB_RAT.id
        state_path = self.run / "slay_state.json"
        original_replace = Path.replace
        for mode in ("expedition", "adventure"):
            with self.subTest(mode=mode), ExitStack() as stack:
                ctx = SimpleNamespace(
                    slay_config={"enabled": True, "commander_id": "stukov", "stukov_experiments": True,
                                 "game_mode": mode, "nodes": {str(mission): {"layer": 1}}},
                    slay_state=deepcopy(rules.DEFAULT_STATE), slay_state_loaded=True,
                    checked_locations=set(), locations_checked=set(), items_received=[],
                    mission_id_to_location_ids={mission: []}, locations_for_mission_id=lambda mid: [],
                    is_mission_completed=lambda mission_id: False, gui_error=Mock(),
                )
                lab.lab(rules, ctx).update(samples=["zealot"], loadout={"marine": "marine_zealot"})
                for name, value in {
                    "can_launch": True, "_arm_godmode_for_mission": None,
                    "_consume_test_overrides_for_mission": None, "_consume_auto_victory_for_mission": None,
                    "_logic_owned_item_counts": {"Infested Marine": 1}, "victory_count": 0,
                    "_state_file": state_path,
                }.items():
                    stack.enter_context(patch.object(rules, name, return_value=value))
                stack.enter_context(patch.object(gear, "sources", return_value=[]))
                before = deepcopy(ctx.slay_state)
                previous = json.dumps(before).encode()
                state_path.write_bytes(previous)
                writes = []
                fail = True

                def replace(src, target):
                    writes.append(json.loads(src.read_bytes()))
                    if fail:
                        raise OSError("simulated disk failure")
                    return original_replace(src, target)

                stack.enter_context(patch.object(Path, "replace", replace))
                self.assertFalse(rules.commit_mission(ctx, mission))
                self.assertEqual(ctx.slay_state, before)
                self.assertEqual(state_path.read_bytes(), previous)
                self.assertEqual(len(writes), 1)
                ctx.gui_error.assert_called_once()

                fail = False
                self.assertTrue(rules.commit_mission(ctx, mission))
                self.assertEqual(len(writes), 2)
                ctx.slay_state = json.loads(state_path.read_bytes())
                self.assertEqual(ctx.slay_state["chosen"], [mission])
                packet = lab.native_commands(rules, ctx, mission)
                self.assertTrue(packet and packet[0].split()[2].startswith("1"))
                lab.lab(rules, ctx)["loadout"] = {}
                self.assertTrue(rules.commit_mission(ctx, mission))
                self.assertEqual(lab.native_commands(rules, ctx, mission), packet)


if __name__ == '__main__':
    unittest.main()
