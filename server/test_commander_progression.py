"""Commander unlock chain: progression store, HTTP API and victory frame observer."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiohttp.test_utils import TestClient, TestServer

from slay_web import store
from slay_web.app import Sessions, make_app

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"))
import slay_console_security as security  # noqa: E402

# 测试自带的口令与公钥（patch 进去）；仓库里没有真实口令。
TEST_PASSWORD = "spire-test-passphrase"
TEST_PUBLIC_KEY = security.derive_public_key(TEST_PASSWORD)
LOCKED_COMMANDERS = ("kerrigan", "artanis", "mengsk", "abathur", "dehaka", "stukov")
CONSOLE = "/api/console/command"
COMMANDS = {
    "/unlock-kerrigan": "commander:kerrigan",
    "/unlock-artanis": "commander:artanis",
    "/unlock-mengsk": "commander:mengsk",
    "/abathur-lab": "experiment:abathur",
    "/unlock-abathur": "experiment:abathur",
    "/dehaka-primal": "experiment:dehaka",
    "/unlock-dehaka": "experiment:dehaka",
    "/stukov-experiments": "experiment:stukov",
    "/unlock-stukov": "experiment:stukov",
}


class ProgressionStoreTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("slay_web.layout.config_dir", return_value=self.root))
        self.enterContext(patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY))
        security.reset_throttle()
        self.addCleanup(security.reset_throttle)

    async def test_plaintext_unlock_endpoints_are_dead(self):
        async with TestClient(TestServer(make_app())) as client:
            url = "/api/progression/unlock"
            self.assertIn((await client.post(url, json={"code": "/unlock-invalid"})).status, (403, 404, 405))
            for key in reversed(store.CHAIN_ORDER):
                response = await client.post(url, json={"code": "/unlock-" + key})
                self.assertIn(response.status, (403, 404, 405))
                self.assertEqual(store.progression()["clears"], {})
                self.assertEqual(store.progression()["unlocked"], ["raynor"])
            for key, code in [("stukov", "/stukov-experiments"), ("dehaka", "/dehaka-primal")]:
                path = "/api/experiments/" + key
                self.assertIn((await client.post(path, json={"code": code})).status, (403, 404, 405))
                self.assertFalse((await (await client.get(path)).json())["unlocked"])
            # 阿巴瑟的 code 解锁分支已移除，只保留「已解锁后保存方案」
            self.assertEqual((await client.post("/api/experiments/abathur", json={"code": "/abathur-lab"})).status, 400)
            self.assertFalse(store.abathur_lab()["unlocked"])
            self.assertFalse((await (await client.get("/api/experiments/abathur")).json())["unlocked"])

    def test_legacy_unsigned_files_unlock_nothing(self):
        for name in ("kerrigan_code_unlock.json", "artanis_code_unlock.json", "mengsk_code_unlock.json",
                     "abathur_lab.json", "dehaka_lab_unlock.json", "stukov_lab_unlock.json"):
            (self.root / name).write_text(json.dumps({"version": 1}), encoding="utf-8")
        self.assertEqual(store.progression()["unlocked"], ["raynor"])
        self.assertFalse(store.abathur_lab()["unlocked"])
        self.assertFalse(store.dehaka_lab_unlocked())
        self.assertFalse(store.stukov_lab_unlocked())
        for commander in LOCKED_COMMANDERS:
            self.assertFalse(store.commander_available(commander))
        self.assertTrue(store.commander_available("raynor"))

    async def test_console_command_requires_the_right_password(self):
        async with TestClient(TestServer(make_app())) as client:
            wrong = await client.post(CONSOLE, json={"command": "/unlock-mengsk", "password": "not-the-passphrase"})
            self.assertEqual(wrong.status, 403)
            self.assertEqual(await wrong.json(),
                             {"error": "口令无效或无权执行该命令。", "code": "CONSOLE_AUTH_FAILED"})
            self.assertEqual(store.progression()["unlocked"], ["raynor"])
            self.assertFalse(store.commander_available("mengsk"))

            ok = await client.post(CONSOLE, json={"command": "/unlock-mengsk", "password": TEST_PASSWORD})
            self.assertEqual(ok.status, 200)
            body = await ok.json()
            self.assertEqual((body["ok"], body["command"], body["scope"]), (True, "/unlock-mengsk", "commander:mengsk"))
            self.assertTrue(body["message"])
            self.assertNotIn(TEST_PASSWORD, json.dumps(body, ensure_ascii=False))
            self.assertTrue(store.commander_unlocked("mengsk"))
            self.assertEqual((await (await client.get("/api/progression")).json())["unlocked"],
                             ["raynor", "mengsk"])

    async def test_console_command_rejects_unknown_commands_and_fields(self):
        async with TestClient(TestServer(make_app())) as client:
            for body in ({"command": "/unlock-raynor", "password": TEST_PASSWORD},
                         {"command": "/unlock-nobody", "password": TEST_PASSWORD},
                         {"command": "/credits 100", "password": TEST_PASSWORD},
                         {"command": None, "password": TEST_PASSWORD},
                         {"command": "/unlock-mengsk", "password": TEST_PASSWORD, "extra": 1},
                         {"command": "/unlock-mengsk"},
                         {"password": TEST_PASSWORD},
                         {"command": "/unlock-mengsk", "password": 123},
                         []):
                with self.subTest(body=body):
                    self.assertEqual((await client.post(CONSOLE, json=body)).status, 400)
            self.assertEqual(store.progression()["unlocked"], ["raynor"])

    async def test_every_protected_command_unlocks_its_scope(self):
        async with TestClient(TestServer(make_app())) as client:
            for command, scope in COMMANDS.items():
                with self.subTest(command=command):
                    response = await client.post(CONSOLE, json={"command": command, "password": TEST_PASSWORD})
                    self.assertEqual(response.status, 200)
                    self.assertEqual((await response.json())["scope"], scope)
                    self.assertTrue(store.has_console_grant(scope))
            self.assertEqual((await (await client.get("/api/progression")).json())["unlocked"],
                             list(store.CHAIN_ORDER))
            for key in ("abathur", "dehaka", "stukov"):
                self.assertTrue((await (await client.get("/api/experiments/" + key)).json())["unlocked"])
            for commander in LOCKED_COMMANDERS:
                self.assertTrue(store.commander_available(commander))
            # 阿巴瑟解锁后仍然可以保存装配方案
            plan = {"name": "双翼蟑螂", "parts": {"back": "wings", "arms": "blades"}}
            self.assertEqual((await client.post("/api/experiments/abathur", json=plan)).status, 200)
            self.assertEqual((await (await client.get("/api/experiments/abathur")).json())["plan"], plan)

    async def test_create_journey_blocks_every_locked_commander(self):
        generate = self.enterContext(patch("slay_web.process.generate", new=AsyncMock(return_value="run-1")))
        async with TestClient(TestServer(make_app())) as client:
            for commander in LOCKED_COMMANDERS:
                with self.subTest(commander=commander):
                    response = await client.post("/api/journeys", json={"commander": commander})
                    self.assertEqual(response.status, 403)
                    self.assertEqual((await response.json())["code"], "COMMANDER_LOCKED")
            self.assertEqual(generate.await_count, 0)
            self.assertEqual((await client.post("/api/journeys", json={"commander": "raynor"})).status, 200)
            await client.post(CONSOLE, json={"command": "/dehaka-primal", "password": TEST_PASSWORD})
            self.assertEqual((await client.post("/api/journeys", json={"commander": "dehaka"})).status, 200)
            self.assertEqual((await client.post("/api/journeys", json={"commander": "stukov"})).status, 403)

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
