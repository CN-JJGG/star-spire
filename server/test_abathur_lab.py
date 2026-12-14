"""Abathur preview plans are local to the launcher, independent of journeys."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer
from slay_web.app import make_app


class AbathurLabTest(unittest.IsolatedAsyncioTestCase):
    async def test_locked_and_symmetric_nodes(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("slay_web.layout.config_dir", return_value=root))
        route = "/api/experiments/abathur"
        async with TestClient(TestServer(make_app(fixtures=True))) as client:
            plan = {"name": "双翼蟑螂", "parts": {"back": "wings", "arms": "blades"}}
            self.assertEqual((await client.post(route, json=plan)).status, 403)
            self.assertEqual((await client.post(route, json={"code": "wrong"})).status, 400)
            self.assertFalse((await (await client.get(route)).json())["unlocked"])
            code = {"code": "/abathur-lab"}
            self.assertEqual((await client.post(route, json=code)).status, 200)
            self.assertEqual((await client.post(route, json=plan)).status, 200)
            native = {"name": "虫群蟑螂", "parts": {"head": "jaws", "arms": "sickles", "legs": "legs"}}
            for candidate in (native, {"name": "躯壳", "parts": {}}, plan):
                result = await client.post(route, json=candidate)
                self.assertEqual((await result.json())["plan"], candidate)
            for bad in ({"parts": {"legs": "sickles"}}, {"name": "  "}, {"name": "<n/>"}, {"name": "虫"*17},
                        {"parts": {"left": "blades"}}, {"parts": {"arms": "wings"}},
                        {"parts": {"back": ["wings", "brood"]}}):
                self.assertEqual((await client.post(route, json=plan | bad)).status, 400)
            await client.post(route, json=code)
        async with TestClient(TestServer(make_app(fixtures=True))) as client:
            self.assertEqual(await (await client.get(route)).json(), {"unlocked": True, "plan": plan})

