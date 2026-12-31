"""HTTP session ownership, checkpoint replay and idle shutdown on disposable saves."""
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from slay_web import app, process, session
from test_save_archive import SAVE_ID, SLOT_ID, bundle, current_files

RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
KEY = "a" * 32
OTHER_KEY = "b" * 32

# Exercise the real lock, slot restore and stdin/stdout protocol without starting SC2.
CHILD = """
import json, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from journey_saves import exclusive, restore
run = Path(sys.argv[2])
with exclusive(run):
    restore(run, sys.argv[3] if len(sys.argv) > 3 else None)
    print('{"event":"ready"}', flush=True)
    for line in sys.stdin:
        action = json.loads(line)['action']
        if action == 'choose':
            (run / 'slay_state.json').write_text('{"credits":9}', encoding='utf-8')
            print('{"event":"route"}', flush=True)
        if action == 'close':
            print('{"event":"saving"}', flush=True)
            while (run / '.hold-close').exists():
                time.sleep(.01)
            print('{"event":"saved"}', flush=True)
            break
"""


async def wait_until(predicate):
    async with asyncio.timeout(8):
        while not predicate():
            await asyncio.sleep(.01)


class SessionResumeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Match the launcher's canonical path even when Windows TEMP uses different casing.
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.run = root / "Saves" / SAVE_ID
        self.run.mkdir(parents=True)
        for name, data in current_files().items():
            (self.run / name).write_bytes(data)
        self.enterContext(patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(root)}))
        self.enterContext(patch.object(app, "SESSION_SWEEP_INTERVAL", .02))
        self.launch = self.enterContext(patch.object(process, "start", side_effect=self.start_child))
        application = app.make_app()
        self.pool = application["sessions"]
        self.client = TestClient(TestServer(application))
        self.addAsyncCleanup(self.client.close)
        await self.client.start_server()

    @staticmethod
    def start_child(script, args, *, capture):
        assert script == "session.py" and capture
        return subprocess.Popen([sys.executable, "-B", "-u", "-c", CHILD, str(RUNTIME), *args],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")

    def open(self, key=None, run=SAVE_ID, **options):
        return self.client.post("/api/sessions", json={"run": run, **options},
                                headers={} if key is None else {"X-Session-Resume-Key": key})

    async def opened(self, key=None, run=SAVE_ID, **options):
        response = await self.open(key, run, **options)
        self.assertEqual(response.status, 200, await response.text())
        body = await response.json()
        self.assertEqual(set(body), {"sid", "port"})
        self.assertEqual(body["port"], self.client.port)
        return body["sid"]

    async def assert_busy(self, request):
        response = await request
        self.assertEqual(response.status, 409, await response.text())
        body = await response.json()
        self.assertEqual(body["code"], "SAVE_BUSY")
        self.assertNotIn("sid", body)

    async def test_concurrent_slot_retry_and_refresh_preserve_progress_then_explicit_load_restores(self):
        slot = self.run / "checkpoints" / SLOT_ID
        slot.mkdir(parents=True)
        files = {name: (self.run / name).read_bytes() for name in
                 ("manifest.json", "run.json", "slay_state.json", "server.apsave")}
        files["slay_state.json"] = b'{"credits": 5}'
        for name, data in files.items():
            (slot / name).write_bytes(data)
        (slot / "slot.json").write_text(json.dumps({"id": SLOT_ID, "run": SAVE_ID, "files": {
            name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}), encoding="utf-8")

        first, retry = await asyncio.gather(self.opened(KEY, slot=SLOT_ID), self.opened(KEY, slot=SLOT_ID))
        self.assertEqual(first, retry)
        self.launch.assert_called_once_with("session.py", [str(self.run), SLOT_ID], capture=True)
        url = f"/api/sessions/{first}"
        ready = await (await self.client.get(url + "/frames?after=0")).json()
        self.assertEqual(ready["frames"], [{"event": "ready"}])
        state = self.run / "slay_state.json"
        self.assertEqual(json.loads(state.read_bytes()), {"credits": 5})
        self.assertEqual((await self.client.post(url + "/actions", json={"action": "choose"})).status, 200)
        self.assertEqual(await self.opened(KEY, SAVE_ID.upper()), first)
        self.assertEqual(await self.opened(KEY, slot=SLOT_ID), first)
        progress = await (await self.client.get(url + f"/frames?after={ready['next']}")).json()
        self.assertEqual(progress["frames"], [{"event": "route"}])
        self.assertEqual(json.loads(state.read_bytes()), {"credits": 9})
        self.launch.assert_called_once()
        await self.assert_busy(self.open(KEY, slot="3" * 32))
        await self.assert_busy(self.open(KEY, fixtures=True))
        await self.assert_busy(self.open(fixtures=True))
        # 同一旅程、同一分档的另一个窗口直接接管已有会话。
        self.assertEqual(await self.opened(OTHER_KEY), first)
        stale = await self.client.get(url + "/frames?after=0", headers={"X-Session-Resume-Key": KEY})
        self.assertEqual((stale.status, (await stale.json())["code"]), (409, "SESSION_SUPERSEDED"))
        self.assertEqual((await self.client.delete(url, headers={"X-Session-Resume-Key": KEY})).status, 409)
        self.assertEqual(await self.opened(OTHER_KEY), first)

        self.assertEqual((await self.client.delete(url)).status, 200)
        # A confirmed ticket sent after the old session is gone starts from the main save.
        current = await self.opened(KEY)
        self.assertNotEqual(current, first)
        self.launch.assert_called_with("session.py", [str(self.run)], capture=True)
        await self.client.get(f"/api/sessions/{current}/frames")
        self.assertEqual(json.loads(state.read_bytes()), {"credits": 9})
        self.assertEqual((await self.client.delete(f"/api/sessions/{current}")).status, 200)
        loaded = await self.opened(OTHER_KEY, slot=SLOT_ID)
        self.assertNotEqual(loaded, first)
        self.assertEqual((await (await self.client.get(f"/api/sessions/{loaded}/frames")).json())["frames"],
                         [{"event": "ready"}])
        self.assertEqual(self.launch.call_count, 3)
        self.assertEqual(json.loads(state.read_bytes()), {"credits": 5})

    async def test_legacy_owner_and_independent_runs(self):
        for invalid in ("", "a" * 31, "A" * 32):
            self.assertEqual((await self.open(invalid)).status, 400)
        sid = await self.opened()
        # 无续接键的旧客户端同样可以接续；带续接键的新窗口接管同一会话。
        self.assertEqual(await self.opened(), sid)
        self.assertEqual(await self.opened(KEY), sid)
        self.assertEqual((await self.client.delete(f"/api/sessions/{sid}")).status, 200)
        one, two = await asyncio.gather(self.opened(KEY), self.opened(KEY, "other", fixtures=True))
        self.assertNotEqual(one, two)
        self.assertEqual(await self.opened(KEY, "other", fixtures=True), two)
        demo = await self.opened(run="demo", fixtures=True)
        self.assertNotEqual(await self.opened(run="demo", fixtures=True), demo)

    async def test_snapshot_skips_transient_frames(self):
        item = session.Session("s", "run", None, None, False)
        item.push({"event": "route", "n": 1})
        item.push({"event": "notice", "message": "x"})
        item.push({"event": "settlement", "reward": 1})
        item.push({"event": "wallet", "credits": 1})
        item.push({"event": "route", "n": 2})
        snapshot = item.snapshot()
        self.assertEqual([f["event"] for f in snapshot], ["wallet", "route"])
        self.assertEqual(snapshot[-1]["n"], 2)

    async def test_new_window_takes_over_and_gets_state_snapshot(self):
        """刷新页面或新开前端窗口时接续同一会话并获取状态快照；旧窗口的请求被拒绝。"""
        first = await self.opened(KEY)
        url = f"/api/sessions/{first}"
        heard = {"X-Session-Resume-Key": KEY}
        ready = await (await self.client.get(url + "/frames?after=0", headers=heard)).json()
        self.assertEqual(ready["frames"], [{"event": "ready"}])
        self.assertEqual((await self.client.post(url + "/actions", json={"action": "choose"}, headers=heard)).status, 200)
        route = await (await self.client.get(url + f"/frames?after={ready['next']}", headers=heard)).json()
        self.assertEqual(route["frames"], [{"event": "route"}])
        # 旧窗口确认到最新（帧缓冲被释放为空）之后，刷新/新窗口仍应拿到当前状态快照。
        await self.client.get(url + "/frames?after=2&timeout=0", headers=heard)
        self.assertEqual(self.pool.get(first).frames, [])
        self.assertEqual([f["event"] for f in (await (await self.client.get(url + "/frames?after=0", headers=heard)).json())["frames"]],
                         ["ready", "route"])
        self.assertEqual((await (await self.client.get("/api/sessions/active")).json())["run"], SAVE_ID)

        other = {"X-Session-Resume-Key": OTHER_KEY}
        self.assertEqual(await self.opened(OTHER_KEY), first)
        self.launch.assert_called_once()
        snapshot = await (await self.client.get(url + "/frames?after=0", headers=other)).json()
        self.assertEqual([f["event"] for f in snapshot["frames"]], ["ready", "route"])
        stale = await self.client.get(url + "/frames?after=0", headers=heard)
        self.assertEqual((stale.status, (await stale.json())["code"]), (409, "SESSION_SUPERSEDED"))
        self.assertEqual((await self.client.post(url + "/actions", json={"action": "choose"}, headers=heard)).status, 409)
        self.assertEqual((await self.client.delete(url, headers=heard)).status, 409)
        self.assertIsNone(self.pool.get(first).proc.poll())
        self.assertEqual((await self.client.post(url + "/actions", json={"action": "choose"}, headers=other)).status, 200)
        self.assertEqual((await self.client.delete(url, headers=other)).status, 200)
        self.assertIsNone((await (await self.client.get("/api/sessions/active")).json())["run"])

    async def test_idle_reaper_waits_for_save_and_child_exit_before_releasing_run(self):
        sid = await self.opened(KEY)
        item = self.pool.get(sid)
        url = f"/api/sessions/{sid}"
        await self.client.get(url + "/frames")
        gate = self.run / ".hold-close"
        gate.touch()
        self.addAsyncCleanup(gate.unlink, missing_ok=True)
        item.last_activity -= app.SESSION_IDLE_TIMEOUT + 1
        # Background game output after the tab is gone is not a client heartbeat.
        item.push({"event": "console", "message": "background"})
        await wait_until(lambda: {"event": "saving"} in item.frames)
        await self.assert_busy(self.open(KEY))
        await self.assert_busy(self.open(OTHER_KEY))
        journey = f"/api/journeys/{SAVE_ID}"
        await self.assert_busy(self.client.get(journey + "/export"))
        await self.assert_busy(self.client.patch(journey, json={"name": "busy"}))
        await self.assert_busy(self.client.delete(journey))
        duplicate = await self.client.post("/api/journeys/import", data=bundle(), headers={"Content-Type": "application/zip"})
        self.assertEqual((duplicate.status, (await duplicate.json())["code"]), (409, "SAVE_CONFLICT"))
        self.assertEqual((await self.client.post(url + "/actions", json={"action": "choose"})).status, 410)
        self.assertIsNone(item.proc.poll())

        gate.unlink()
        await wait_until(lambda: sid not in self.pool.items)
        self.assertEqual(item.proc.poll(), 0)
        self.assertEqual(item.frames[-2:], [{"event": "saved"}, {"event": "closed", "code": 0}])
        self.assertEqual((await (await self.client.get("/api/health")).json())["sessions"], 0)
        self.assertEqual((await self.client.get(url + "/frames")).status, 404)
        self.assertEqual((await self.client.get(journey + "/export")).status, 200)
        self.assertEqual((await self.client.patch(journey, json={"name": "finished"})).status, 200)
        self.assertNotEqual(await self.opened(OTHER_KEY), sid)

    async def test_polls_and_actions_renew_and_pending_long_poll_survives_collection(self):
        self.assertGreater(app.SESSION_IDLE_TIMEOUT, app.MAX_TIMEOUT / 1000 + 4)  # Browser retry cap is 4 s.
        sid = await self.opened(KEY, fixtures=True)
        item = self.pool.get(sid)
        url = f"/api/sessions/{sid}"
        for request in (lambda: self.open(KEY, fixtures=True),
                        lambda: self.client.post(url + "/actions", json={"action": "refresh"}),
                        lambda: self.client.get(url + "/frames?after=0"),
                        lambda: self.client.get(url + f"/frames?after={item.next}&timeout=10")):
            before = time.monotonic()
            item.last_activity = before - 60
            self.assertEqual((await request()).status, 200)
            self.assertGreaterEqual(item.last_activity, before)

        orphan = await self.opened(run="orphan", fixtures=True)
        poll = asyncio.ensure_future(self.client.get(url + f"/frames?after={item.next}&timeout=5000"))
        await wait_until(lambda: item.pending_polls == 1)
        stale = time.monotonic() - app.SESSION_IDLE_TIMEOUT - 1
        item.last_activity = self.pool.get(orphan).last_activity = stale
        await wait_until(lambda: orphan not in self.pool.items)
        item.push({"event": "notice", "message": "awake"})
        self.assertEqual((await (await poll).json())["frames"], [{"event": "notice", "message": "awake"}])
        self.assertGreater(item.last_activity, stale)
        self.assertEqual(await self.opened(KEY, fixtures=True), sid)

    async def test_shutdown_waits_for_an_open_already_inside_the_save_lock(self):
        started, release = asyncio.Event(), asyncio.Event()
        real_start = session.Session.start

        async def delayed_start(item):
            started.set()
            await release.wait()
            await real_start(item)

        with patch.object(session.Session, "start", delayed_start):
            opening = asyncio.create_task(self.opened(KEY, fixtures=True))
            await asyncio.wait_for(started.wait(), 3)
            closing = asyncio.create_task(self.pool.close_all())
            await wait_until(lambda: self.pool.closing)
            release.set()
            sid = await opening
            await asyncio.wait_for(closing, 3)
        self.assertTrue(self.pool.get(sid).closed)
        self.assertEqual((await self.open(KEY, fixtures=True)).status, 410)
