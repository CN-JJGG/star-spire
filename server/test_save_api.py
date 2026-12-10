"""HTTP contract for the new save directory and archive lifecycle."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from slay_web.app import make_app
from test_save_archive import SAVE_ID, bundle


class SaveApiTest(unittest.IsolatedAsyncioTestCase):
    async def test_journeys_list_their_own_player_and_avatar(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(root)}))
        client = TestClient(TestServer(make_app(fixtures=True)))
        self.addAsyncCleanup(client.close)
        await client.start_server()
        first = await client.post("/api/journeys", json={"commander": "raynor", "player": "第一局", "avatar": "kerrigan"})
        second = await client.post("/api/journeys", json={"commander": "artanis", "player": "阿塔尼斯", "avatar": "artanis"})
        self.assertEqual((first.status, second.status), (200, 200))
        saves = await (await client.get("/api/journeys")).json()
        by_id = {row["id"]: (row["player"], row["avatar"]) for row in saves["items"]}
        self.assertEqual(by_id[(await first.json())["id"]], ("第一局", "kerrigan"))
        self.assertEqual(by_id[(await second.json())["id"]], ("阿塔尼斯", "artanis"))

    async def test_journeys_and_slots_isolate_bad_metadata(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(root)}))

        def write(path: str, value: object) -> None:
            file = root / "Saves" / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())

        manifest = {"save_name": "Old save", "game_mode": "adventure"}
        write("legacy/manifest.json", manifest)
        write("legacy/run.json", {"commander_id": "raynor"})
        manifest_only = ["missing", "broken", "nonobject", "unreadable"]
        for run in manifest_only:
            write(f"{run}/manifest.json", manifest)
        write("broken/run.json", b"{")
        write("nonobject/run.json", [])
        (root / "Saves/unreadable/run.json").mkdir()
        write("invalid-json/manifest.json", b"{")
        write("invalid-shape/manifest.json", [])
        write("incomplete/manifest.json", {"save_name": "Missing mode"})
        write("wrong-type/manifest.json", {**manifest, "save_name": 42})

        for key, slot in {
            "older": {"id": "older", "name": "Older", "time": "2026-01-01T00:00:00Z"},
            "newer": {"id": "newer", "name": "Newer", "time": "2026-02-01T00:00:00Z"},
            "bad-json": b"{",
            "bad-shape": None,
            "bad-time": {"id": "bad-time", "time": 1},
            "no-time": {"id": "no-time", "name": "Legacy"},
        }.items():
            write(f"legacy/checkpoints/{key}/slot.json", slot)

        client = TestClient(TestServer(make_app()))
        self.addAsyncCleanup(client.close)
        await client.start_server()
        journeys = await client.get("/api/journeys")
        self.assertEqual(journeys.status, 200)
        self.assertEqual({row["id"]: row["commander"] for row in (await journeys.json())["items"]},
                         {"legacy": "raynor", **dict.fromkeys(manifest_only, "")})
        slots = await client.get("/api/journeys/legacy/slots")
        self.assertEqual(slots.status, 200)
        self.assertEqual([slot["id"] for slot in (await slots.json())["items"]], ["newer", "older", "no-time"])

    async def test_import_export_rename_delete_use_saves_only(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(root)}))
        old = root / "Runs" / SAVE_ID
        old.mkdir(parents=True)
        (old / "manifest.json").write_text('{"save_name":"old","game_mode":"adventure"}', encoding="utf-8")
        client = TestClient(TestServer(make_app()))
        self.addAsyncCleanup(client.close)
        await client.start_server()
        base = "/api/journeys"
        save = f"{base}/{SAVE_ID}"
        headers = {"Content-Type": "application/zip"}
        self.assertEqual(await (await client.get(base)).json(), {"items": []})
        invalid = await client.post(base + "/import", data=b"bad", headers=headers)
        self.assertEqual(invalid.status, 400, await invalid.text())
        imported = await client.post(base + "/import", data=bundle(), headers=headers)
        self.assertEqual(imported.status, 201, await imported.text())
        self.assertEqual((await imported.json())["id"], SAVE_ID)
        self.assertTrue((root / "Saves" / SAVE_ID / "seed.zip").is_file())
        conflict = await client.post(base + "/import", data=bundle(), headers=headers)
        self.assertEqual(conflict.status, 409, await conflict.text())
        renamed = await client.patch(save, json={"name": "更新名称"})
        self.assertEqual(renamed.status, 200, await renamed.text())
        self.assertEqual((await renamed.json())["name"], "更新名称")
        exported = await client.get(save + "/export")
        self.assertEqual(exported.status, 200, await exported.text(errors="replace") if exported.status != 200 else "")
        raw = await exported.read()
        self.assertEqual((await client.delete(save)).status, 204)
        self.assertTrue(old.is_dir())
        self.assertEqual(await (await client.get(base)).json(), {"items": []})
        reopened = await client.post(base + "/import", data=raw, headers=headers)
        self.assertEqual(reopened.status, 201, await reopened.text())
        summary = await reopened.json()
        self.assertEqual((summary["name"], summary["player"], summary["avatar"]),
                         ("更新名称", "Test", "kerrigan"))
