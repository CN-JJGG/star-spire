"""设置页的安装目录端点：只读写 Config/slay_install.json（见 slay_web/installation.py）。

读写各一次、非法路径被拒、落盘内容正确；HTTP 层再验一次 GET/POST 的返回体与 400。
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

import _support  # noqa: F401  把 web/backend 放进 sys.path
from slay_web import installation
from slay_web.hub import Hub
from slay_web.server import build_app


class InstallationConfig(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.portable = self.root / "portable"
        (self.portable / "Config").mkdir(parents=True)
        self.sc2 = self.root / "StarCraft II"
        (self.sc2 / "Versions" / "Base12345").mkdir(parents=True)
        (self.sc2 / "Versions" / "Base12345" / "SC2_x64.exe").write_text("", encoding="utf-8")
        previous = os.environ.get("SLAY_PORTABLE_ROOT")
        self.addCleanup(
            lambda: os.environ.__setitem__("SLAY_PORTABLE_ROOT", previous)
            if previous is not None else os.environ.pop("SLAY_PORTABLE_ROOT", None)
        )
        os.environ["SLAY_PORTABLE_ROOT"] = str(self.portable)

    def test_write_then_read_round_trips(self) -> None:
        saved = installation.save_installation(str(self.sc2))
        self.assertEqual(saved, self.sc2.resolve())
        config = json.loads((self.portable / "Config" / "slay_install.json").read_text("utf-8"))
        self.assertEqual(config, {"sc2_root": str(self.sc2.resolve()), "sc2_root_user_selected": True})
        path, updated = installation.read_installation()
        self.assertEqual(path, self.sc2.resolve())
        self.assertTrue(updated)

    def test_without_config_it_reports_the_auto_detected_path(self) -> None:
        path, updated = installation.read_installation()
        self.assertFalse(updated)
        self.assertFalse((self.portable / "Config" / "slay_install.json").exists())
        self.assertIsInstance(path, Path)

    def test_relative_missing_or_non_directory_paths_are_refused(self) -> None:
        file = self.root / "not-a-folder.txt"
        file.write_text("", encoding="utf-8")
        for value in ("D:/Game/StarCraft II", str(self.root / "missing"), str(file), ""):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    installation.save_installation(value)
        self.assertFalse((self.portable / "Config" / "slay_install.json").exists())

    def test_directory_without_versions_is_refused(self) -> None:
        bare = self.root / "bare"
        bare.mkdir()
        with self.assertRaises(ValueError):
            installation.save_installation(str(bare))


class InstallationEndpoint(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.portable = self.root / "portable"
        self.portable.mkdir()
        self.sc2 = self.root / "StarCraft II"
        (self.sc2 / "Versions" / "Base12345").mkdir(parents=True)
        (self.sc2 / "Versions" / "Base12345" / "SC2_x64.exe").write_text("", encoding="utf-8")
        previous = os.environ.get("SLAY_PORTABLE_ROOT")
        self.addCleanup(
            lambda: os.environ.__setitem__("SLAY_PORTABLE_ROOT", previous)
            if previous is not None else os.environ.pop("SLAY_PORTABLE_ROOT", None)
        )
        os.environ["SLAY_PORTABLE_ROOT"] = str(self.portable)
        self.client = TestClient(TestServer(build_app(Hub(), asyncio.Queue(), dist=self.root / "dist")))
        self.addAsyncCleanup(self.client.close)
        await self.client.start_server()

    async def test_get_then_post_then_get(self) -> None:
        before = await (await self.client.get("/config/install")).json()
        self.assertFalse(before["updated"])
        response = await self.client.post("/config/install", json={"path": str(self.sc2)})
        self.assertEqual(response.status, 200)
        self.assertEqual(await response.json(), {"path": str(self.sc2.resolve()), "updated": True})
        after = await (await self.client.get("/config/install")).json()
        self.assertEqual(after, {"path": str(self.sc2.resolve()), "updated": True})

    async def test_invalid_path_returns_400_with_a_readable_error(self) -> None:
        response = await self.client.post("/config/install", json={"path": "relative/path"})
        self.assertEqual(response.status, 400)
        self.assertIn("绝对路径", (await response.json())["error"])
        self.assertFalse((self.portable / "Config" / "slay_install.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
