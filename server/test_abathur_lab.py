"""Abathur preview plans are local to the launcher, independent of journeys."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer
from slay_web.app import make_app

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime" / "Runtime" / "Archipelago"))
import slay_console_security as security  # noqa: E402

# 测试自带的口令与公钥（patch 进去）；仓库里没有真实口令。
TEST_PASSWORD = "spire-test-passphrase"
TEST_PUBLIC_KEY = security.derive_public_key(TEST_PASSWORD)


class AbathurLabTest(unittest.IsolatedAsyncioTestCase):
    async def test_locked_and_symmetric_nodes(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("slay_web.layout.config_dir", return_value=root))
        self.enterContext(patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY))
        security.reset_throttle()
        self.addCleanup(security.reset_throttle)
        route = "/api/experiments/abathur"
        async with TestClient(TestServer(make_app(fixtures=True))) as client:
            plan = {"name": "双翼蟑螂", "parts": {"back": "wings", "arms": "blades"}}
            self.assertEqual((await client.post(route, json=plan)).status, 403)
            # 明文 code 解锁分支已移除：带 code 一律拒绝，且不解锁
            for code in ({"code": "wrong"}, {"code": "/abathur-lab"}):
                self.assertEqual((await client.post(route, json=code)).status, 400)
            self.assertFalse((await (await client.get(route)).json())["unlocked"])
            # 解锁只走控制台口令
            unlock = await client.post("/api/console/command", json={"command": "/abathur-lab", "password": TEST_PASSWORD})
            self.assertEqual(unlock.status, 200)
            self.assertEqual((await unlock.json())["scope"], "experiment:abathur")
            self.assertTrue((await (await client.get(route)).json())["unlocked"])
            self.assertEqual((await client.post(route, json=plan)).status, 200)
            native = {"name": "虫群蟑螂", "parts": {"head": "jaws", "arms": "sickles", "legs": "legs"}}
            for candidate in (native, {"name": "躯壳", "parts": {}}, plan):
                result = await client.post(route, json=candidate)
                self.assertEqual((await result.json())["plan"], candidate)
            for bad in ({"parts": {"legs": "sickles"}}, {"name": "  "}, {"name": "<n/>"}, {"name": "虫"*17},
                        {"parts": {"left": "blades"}}, {"parts": {"arms": "wings"}},
                        {"parts": {"back": ["wings", "brood"]}}):
                self.assertEqual((await client.post(route, json=plan | bad)).status, 400)
        async with TestClient(TestServer(make_app(fixtures=True))) as client:
            self.assertEqual(await (await client.get(route)).json(), {"unlocked": True, "plan": plan})
