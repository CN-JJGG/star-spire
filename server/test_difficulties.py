"""通过 HTTP 验证 Web 难度预设，文件写入临时运行目录。"""
from __future__ import annotations

import asyncio
import json
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from slay_web import difficulties, layout
from slay_web.app import make_app

CONFIG = "/api/config/desktop-difficulties"
IMPORT = "/api/difficulties/import"
EXPORT = "/api/difficulties/export"
SAVE = "/api/difficulties/preset"
RESOLVE = "/api/difficulties/resolve"
RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
PRESET = {"Name": "星区自定义", "Mode": "expedition", "Index": 2,
          "Data": {"difficulty": "hard", "starting_credits": 800, "act_mutations_1": 1}}


class DifficultyGenerationTest(unittest.TestCase):
    def test_partial_expedition_override_keeps_battle_bonuses(self):
        ap = str(RUNTIME / "Runtime" / "Archipelago")
        with patch.object(sys, "path", [ap, *sys.path]):
            generator = runpy.run_path(str(RUNTIME / "generate.py"))
            options = generator["generation_options"]({
                "version": 1, "mode": "expedition", "preset": 2, "commander": "raynor",
                "races": ["terran"], "player": "Player", "name": "Test",
                "custom": {"difficulty": "hard", "act_blessings_1": 0},
            })
        args = (options["minimum_mutators"], options["minimum_blessings"], options["difficulty_preset"],
                options["mutation_frequency"], options["blessing_frequency"])
        counts = generator["effect_counts"]
        settings = options["content_options"]
        self.assertEqual(counts(0, "battle", False, *args, settings=settings), (2, 0))
        self.assertEqual(counts(0, "battle", True, *args, settings=settings), (3, 0))
        self.assertEqual(counts(0, "boss", True, *args, settings=settings), (5, 0))
        self.assertEqual(counts(0, "boss", True, *args, settings={**settings, "act_mutations_1": 6}), (9, 0))

    def test_preset_factor_counts_are_halved_and_nightmare_matches_old_brutal(self):
        ap = str(RUNTIME / "Runtime" / "Archipelago")
        with patch.object(sys, "path", [ap, *sys.path]):
            generator = runpy.run_path(str(RUNTIME / "generate.py"))
        counts = generator["effect_counts"]
        # 减半前各档每幕的固定因子数量（Casual/Easy/Standard 共用一条曲线）。
        before = {0: (1, 2, 3, 7), 1: (1, 2, 3, 7), 2: (1, 2, 3, 7), 3: (2, 3, 4, 8), 4: (3, 4, 5, 9)}
        for preset, old in before.items():
            for act, count in enumerate(old):
                with self.subTest(preset=preset, act=act):
                    # 统一除以 2，四舍五入（(n+1)//2）。
                    self.assertEqual(counts(act, "battle", False, 2, 2, preset)[0], (count + 1) // 2)
        for act, count in enumerate(before[4]):
            with self.subTest(nightmare=act):
                self.assertEqual(counts(act, "battle", False, 2, 2, 5)[0], count)
        # 祝福曲线不变；高危/Boss 的额外 +1/+3 仍叠加在减半后的数量上。
        self.assertEqual(counts(0, "battle", False, 2, 2, 5), (3, 1))
        self.assertEqual(counts(1, "battle", True, 2, 2, 5), (5, 0))
        self.assertEqual(counts(2, "boss", True, 2, 2, 5), (8, 0))


class DifficultyTransferTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(root)}))
        self.path = root / "Config" / "desktop-difficulties.json"
        self.client = TestClient(TestServer(make_app(fixtures=True)))
        self.addAsyncCleanup(self.client.close)
        await self.client.start_server()

    async def test_retired_nova_switch_does_not_block_other_presets(self):
        legacy = {**PRESET, "Data": {**PRESET["Data"], "developer_nova_campaign": True}}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        original = json.dumps({"items": [legacy]}).encode()
        self.path.write_bytes(original)
        response = await self.client.get(CONFIG)
        self.assertEqual(await response.json(), {"items": [PRESET]})
        self.assertEqual(self.path.read_bytes(), original)
        draft = await self.resolve_preset(legacy["Mode"], legacy["Index"], legacy["Data"])
        self.assertEqual(draft["data"], PRESET["Data"])
        other = {**PRESET, "Name": "新预设"}
        response = await self.client.put(SAVE, json=other)
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(self.path.read_bytes())["items"], [PRESET, other])
        legacy["Data"].update(developer_nova_campaign=False, starting_credits=910)
        response = await self.client.post(IMPORT + "?overwrite=true", json=difficulties.document([legacy]))
        self.assertEqual(response.status, 200)
        items = (await (await self.client.get(EXPORT)).json())["items"]
        self.assertEqual(items[0]["Data"], {**PRESET["Data"], "starting_credits": 910})
        self.assertEqual(items[1], other)

    async def test_download_reimports_and_is_idempotent(self):
        response = await self.client.put(CONFIG, json={"items": [PRESET]})
        self.assertEqual(response.status, 200)
        response = await self.client.get(EXPORT)
        content = await response.read()
        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(response.charset, "utf-8")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["Content-Disposition"], 'attachment; filename="star-spire-difficulties.json"')
        self.assertIn(PRESET["Name"].encode(), content)
        self.assertEqual(json.loads(content), {"format": "star-spire-custom-difficulties", "version": 1, "items": [PRESET]})

        await self.client.put(CONFIG, json={"items": []})
        for added, unchanged in [(1, 0), (0, 1)]:
            response = await self.client.post(IMPORT, data=content, headers={"Content-Type": "application/json"})
            self.assertEqual(response.status, 200)
            self.assertEqual(await response.json(), {"items": [PRESET], "added": added, "updated": 0, "unchanged": unchanged})
        self.assertEqual(json.loads(self.path.read_bytes()), {"items": [PRESET]})
        response = await self.client.get(CONFIG)
        self.assertEqual(await response.json(), {"items": [PRESET]})

    async def test_existing_web_config_and_single_download(self):
        other_mode = {**PRESET, "Mode": "adventure", "Data": {"difficulty": "easy", "minimum_mutators": 3}}
        self.path.parent.mkdir()
        existing = {key: value for key, value in PRESET.items() if key != "Mode"}
        original = json.dumps({"items": [existing, other_mode]}).encode()
        self.path.write_bytes(original)
        response = await self.client.get(EXPORT, params={"mode": "expedition", "name": PRESET["Name"]})
        self.assertEqual(response.status, 200)
        self.assertEqual((await response.json())["items"], [PRESET])
        self.assertEqual(self.path.read_bytes(), original)
        response = await self.client.get(EXPORT, params={"mode": "endless", "name": PRESET["Name"]})
        self.assertEqual(response.status, 404)
        response = await self.client.get(EXPORT, params={"name": PRESET["Name"]})
        self.assertEqual(response.status, 400)

    async def test_scoped_import_and_delete_respect_mode_for_shared_names(self):
        other = {**PRESET, "Mode": "adventure", "Data": {"difficulty": "easy", "minimum_mutators": 3}}
        response = await self.client.post(IMPORT, params={"mode": "adventure"}, json=difficulties.document([PRESET, other]))
        self.assertEqual(response.status, 400)
        self.assertFalse(self.path.exists())
        for item in (PRESET, other):
            response = await self.client.post(IMPORT, params={"mode": item["Mode"]}, json=difficulties.document([item]))
            self.assertEqual(response.status, 200)
        key = {"mode": "expedition", "name": PRESET["Name"]}
        response = await self.client.delete(SAVE, params=key)
        self.assertEqual(await response.json(), {"items": [other]})
        self.assertEqual((await self.client.delete(SAVE, params=key)).status, 404)
        self.assertEqual(json.loads(self.path.read_bytes()), {"items": [other]})

    async def test_journey_defaults_keep_separate_mode_selections(self):
        config = "/api/config/desktop-journey-defaults"
        saved = {"mode": "adventure", "selections": {"adventure": {"index": 3}, "expedition": {"index": 2, "name": PRESET["Name"]}}}
        self.assertEqual((await self.client.put(config, json=saved)).status, 200)
        self.assertEqual(await (await self.client.get(config)).json(), saved)
        self.assertFalse(self.path.exists())

    async def test_conflict_keeps_entire_file_until_overwrite(self):
        self.path.parent.mkdir()
        original = json.dumps([PRESET]).encode("utf-8-sig")
        self.path.write_bytes(original)
        updated = {**PRESET, "Index": 4}
        new = {**PRESET, "Name": "另一份预设"}
        document = difficulties.document([new, updated])
        response = await self.client.post(IMPORT, json=document)
        self.assertEqual(response.status, 409)
        error = await response.json()
        self.assertEqual(error["code"], "DIFFICULTY_CONFLICT")
        self.assertEqual(error["conflicts"], [{"Name": PRESET["Name"], "Mode": PRESET["Mode"]}])
        self.assertEqual(self.path.read_bytes(), original)
        response = await self.client.post(IMPORT, params={"overwrite": "true"}, json=document)
        self.assertEqual(response.status, 200)
        self.assertEqual(await response.json(), {"items": [updated, new], "added": 1, "updated": 1, "unchanged": 0})

    async def test_invalid_uploads_leave_storage_untouched(self):
        await self.client.put(CONFIG, json={"items": [PRESET]})
        original = self.path.read_bytes()
        for payload in [[PRESET], {"items": [PRESET]}, {**difficulties.document([]), "version": 2}]:
            response = await self.client.post(IMPORT, json=payload)
            self.assertEqual(response.status, 400)
        for items in [
            [PRESET, PRESET],
            [{key: value for key, value in PRESET.items() if key != "Mode"}],
            [{**PRESET, "Name": "标准"}],
            [{**PRESET, "Index": True}],
            [{**PRESET, "Index": 6}],
            [{**PRESET, "Mode": "adventure"}],
            [{**PRESET, "Data": {**PRESET["Data"], "starting_credits": 1.5}}],
            [{**PRESET, "Data": {**PRESET["Data"], "act_blessings_4": 21}}],
            [{**PRESET, "Data": {**PRESET["Data"], "mutation_quality": 6}}],
            [{**PRESET, "Data": {**PRESET["Data"], "developer_free_select": 1}}],
        ]:
            with self.subTest(items=items):
                response = await self.client.post(IMPORT, json=difficulties.document(items))
                self.assertEqual(response.status, 400)
                self.assertEqual((await response.json())["code"], "INVALID_DIFFICULTY_FILE")
                self.assertEqual(self.path.read_bytes(), original)
        duplicate_key = json.dumps(difficulties.document([])).replace('"version": 1', '"version": 2, "version": 1')
        for raw, status in [(b"\xff", 400), (duplicate_key.encode(), 400),
                            (b" " * (difficulties.MAX_FILE_BYTES + 1), 413)]:
            response = await self.client.post(IMPORT, data=raw, headers={"Content-Type": "application/json"})
            self.assertEqual(response.status, status)
        response = await self.client.post(IMPORT, data="[]")
        self.assertEqual(response.status, 415)
        response = await self.client.put(CONFIG, json={"items": [{**PRESET, "Data": {"difficulty": "invalid"}}]})
        self.assertEqual(response.status, 400)
        self.assertEqual(self.path.read_bytes(), original)

    async def test_existing_invalid_file_is_not_replaced_by_import(self):
        self.path.parent.mkdir()
        self.path.write_bytes(b"{broken")
        response = await self.client.post(IMPORT, json=difficulties.document([PRESET]))
        self.assertEqual(response.status, 503)
        self.assertEqual((await response.json())["code"], "DIFFICULTY_STORE_INVALID")
        self.assertEqual(self.path.read_bytes(), b"{broken")

    async def test_failed_replace_preserves_current_config(self):
        response = await self.client.put(CONFIG, json={"items": [PRESET]})
        self.assertEqual(response.status, 200)
        original = self.path.read_bytes()
        second = {**PRESET, "Name": "另一份预设"}
        with patch.object(Path, "replace", side_effect=PermissionError("file in use")):
            response = await self.client.post(IMPORT, json=difficulties.document([second]))
        self.assertEqual(response.status, 503)
        self.assertEqual((await response.json())["code"], "IO_FAILED")
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    async def resolve_preset(self, mode, index, data=None):
        # 预览走实际生成器，配置导入和保存仍落在测试目录。
        with patch.object(layout, "portable_root", return_value=RUNTIME), patch.object(layout, "python_exe", return_value=Path(sys.executable)):
            response = await self.client.post(RESOLVE, json={"Mode": mode, "Index": index, "Data": data})
        self.assertEqual(response.status, 200, await response.text())
        return await response.json()

    async def test_sparse_expedition_preset_is_unchanged_after_resaving(self):
        preset = {**PRESET, "Data": {"difficulty": "hard", "mutation_frequency": 2}}
        response = await self.client.post(IMPORT, json=difficulties.document([preset]))
        self.assertEqual(response.status, 200)
        before = await (await self.client.get(EXPORT)).read()
        draft = await self.resolve_preset(preset["Mode"], preset["Index"], preset["Data"])
        self.assertEqual(draft["values"]["act_mutations_1"], 4)
        self.assertEqual(draft["values"]["act_blessings_1"], 2)
        self.assertEqual(draft["data"], preset["Data"])

        response = await self.client.put(SAVE, json={**preset, "Data": draft["data"]})
        self.assertEqual(response.status, 200)
        self.assertEqual((await response.json())["unchanged"], 1)
        self.assertEqual(await (await self.client.get(EXPORT)).read(), before)

        edited = {**draft["data"], "starting_credits": 900}
        response = await self.client.put(SAVE, json={**preset, "Data": edited})
        self.assertEqual(response.status, 200)
        result = await response.json()
        self.assertEqual(result["items"][0]["Data"], edited)
        draft_after = await self.resolve_preset(preset["Mode"], preset["Index"], edited)
        self.assertEqual(draft_after["values"], {**draft["values"], "starting_credits": 900})

    async def test_custom_copy_preserves_builtin_defaults(self):
        for mode in ("expedition", "adventure", "endless"):
            with self.subTest(mode=mode):
                builtin = await self.resolve_preset(mode, 4)
                custom = await self.resolve_preset(mode, 4, builtin["data"])
                self.assertEqual(builtin, custom)
                if mode == "expedition":
                    self.assertEqual(custom["values"]["act_mutations_1"], 2)
                else:
                    self.assertEqual(custom["values"]["minimum_mutators"], 0)

    async def test_save_keeps_presets_added_since_list_was_read(self):
        response = await self.client.put(SAVE, json=PRESET)
        self.assertEqual(response.status, 200)
        stale = (await (await self.client.get(CONFIG)).json())["items"][0]
        imported = {**PRESET, "Name": "另一份预设"}
        response = await self.client.post(IMPORT, json=difficulties.document([imported]))
        self.assertEqual(response.status, 200)
        edited = {**stale, "Index": 4}
        response = await self.client.put(SAVE, json=edited)
        self.assertEqual(response.status, 200)
        self.assertEqual(await response.json(), {"items": [edited, imported], "added": 0, "updated": 1, "unchanged": 0})

    async def test_editor_and_journey_validate_the_same_difficulty_options(self):
        invalid = {**PRESET["Data"], "act_mutations_1": True}
        responses = [
            await self.client.put(SAVE, json={**PRESET, "Name": "难" * 101}),
            await self.client.put(SAVE, json={**PRESET, "Data": invalid}),
            await self.client.post(RESOLVE, json={"Mode": PRESET["Mode"], "Index": 2, "Data": invalid}),
            await self.client.post("/api/journeys", json={"mode": PRESET["Mode"], "preset": 2, "custom": invalid}),
        ]
        for response in responses:
            self.assertEqual(response.status, 400)
            self.assertEqual((await response.json())["code"], "INVALID_DIFFICULTY_FILE")
        self.assertFalse(self.path.exists())

    async def test_concurrent_requests_keep_both_imports(self):
        second = {**PRESET, "Name": "另一份预设"}
        results = await asyncio.gather(
            *(self.client.post(IMPORT, json=difficulties.document([item])) for item in (PRESET, second))
        )
        self.assertEqual([response.status for response in results], [200, 200])
        response = await self.client.get(CONFIG)
        self.assertCountEqual((await response.json())["items"], [PRESET, second])
