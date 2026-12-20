"""Commander unlock chain: progression store, HTTP API and victory frame observer."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from slay_web import store
from slay_web.app import Sessions, make_app


class ProgressionStoreTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("slay_web.layout.config_dir", return_value=root))

    async def test_codes_do_not_grant_clears(self):
        async with TestClient(TestServer(make_app())) as client:
            url = "/api/progression/unlock"
            self.assertEqual((await client.post(url, json={"code": "/unlock-invalid"})).status, 400)
            for key in reversed(store.CHAIN_ORDER):
                for _ in range(2):
                    response = await client.post(url, json={"code": "/unlock-" + key})
                    self.assertEqual(response.status, 200)
                    self.assertTrue(store.commander_unlocked(key))
                    self.assertEqual(store.progression()["clears"], {})
                if key == "mengsk":
                    self.assertEqual(store.progression()["unlocked"], ["raynor", "mengsk"])
            for key, code in [("stukov", "/stukov-experiments"), ("dehaka", "/dehaka-primal"), ("abathur", "/abathur-lab")]:
                path = "/api/experiments/" + key
                self.assertEqual((await client.post(path, json={"code": code})).status, 200)
                self.assertTrue((await (await client.get(path)).json())["unlocked"])
            store.record_clear("raynor")
            self.assertEqual(store.progression()["unlocked"], list(store.CHAIN_ORDER))

    def test_chain_unlocks_in_order_and_ignores_unknown_commanders(self):
        self.assertEqual(store.progression(), {"clears": {}, "cleared": [], "unlocked": ["raynor"]})
        self.assertFalse(store.commander_unlocked("kerrigan"))
        self.assertFalse(store.record_clear("stukov"))  # 非主线不计入解锁链
        self.assertFalse(store.record_clear("nobody"))

        self.assertTrue(store.record_clear("raynor"))
        self.assertEqual(store.progression()["unlocked"], ["raynor", "kerrigan"])
        self.assertFalse(store.commander_unlocked("artanis"))

        store.record_clear("kerrigan")
        store.record_clear("kerrigan")
        state = store.progression()
        self.assertEqual(state["clears"], {"raynor": 1, "kerrigan": 2})
        self.assertEqual(state["cleared"], ["raynor", "kerrigan"])
        self.assertEqual(state["unlocked"], ["raynor", "kerrigan", "artanis"])

        store.record_clear("artanis")
        self.assertTrue(store.commander_unlocked("mengsk"))

    def test_victory_frame_records_a_clear_but_skipped_battles_do_not(self):
        Sessions._observe_frame({"event": "victory", "commander": "raynor", "played": True})
        self.assertEqual(store.progression()["clears"], {"raynor": 1})
        Sessions._observe_frame({"event": "victory", "commander": "kerrigan", "played": False})
        Sessions._observe_frame({"event": "route", "commander": "artanis", "played": True})
        Sessions._observe_frame({"event": "victory", "played": True})
        self.assertEqual(store.progression()["clears"], {"raynor": 1})

    async def test_api_exposes_progress_and_rejects_locked_commanders(self):
        async with TestClient(TestServer(make_app())) as client:
            self.assertEqual(await (await client.get("/api/progression")).json(),
                             {"clears": {}, "cleared": [], "unlocked": ["raynor"]})
            locked = await client.post("/api/journeys", json={"commander": "kerrigan"})
            self.assertEqual(locked.status, 403)
            self.assertEqual((await locked.json())["code"], "COMMANDER_LOCKED")

            store.record_clear("raynor")
            self.assertEqual((await (await client.get("/api/progression")).json())["unlocked"],
                             ["raynor", "kerrigan"])
            # 解锁后不再被 403 拦截（后续生成步骤不在本用例里跑）。
            self.assertTrue(store.commander_unlocked("kerrigan"))
