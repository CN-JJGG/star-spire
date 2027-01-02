"""A battle that ended without a victory can be written off from its level screen.

* 临阵退缩 (reward=True)  —— settled as a perfect victory without replaying the level.
* 溜了溜了 (reward=False) —— the route advances, the level itself pays nothing.
* 只有失败后才有          —— the same call is refused while the level was not failed.
"""
import sys
from unittest.mock import AsyncMock, patch

from test_victory_reward_optional import JourneyCase
import slay_checkpoint_attempt as battle
from worlds.sc2.client import get_location_id

with patch.object(sys, "stdout"):
    from session import retreat_battle, skip_battle, battle_committed


class BattleRetreatTest(JourneyCase):
    async def asyncSetUp(self):
        self.s, self.c, _ = self.open_journey([1], [])
        c = self.c
        c.slay_config.update(commander_mode=True, commander_id="raynor", races=["terran"], run_seed=54)
        c.mission_id_to_location_ids[1].extend((1, 2))
        c.server_locations = {get_location_id(mid, 0) for mid in (1, 2, 3)} | {
            get_location_id(1, 1), get_location_id(1, 2)}
        c.missing_locations = c.server_locations.copy()
        c.sc2_run_task = None
        c.final_mission_ids = set()
        c.slay_battle_failed = 1
        self.confirm = AsyncMock()

        async def acknowledge(messages):
            for msg in messages:
                locations = msg.get("locations")
                if locations is None:
                    continue
                c.checked_locations.update(locations)
                c.missing_locations.difference_update(locations)

        c.send_msgs = acknowledge
        c.slay_settle_victory = lambda: battle.settle(self.s, c, self.confirm)
        self.enterContext(patch.object(self.s, "_persist_state", return_value=True))
        self.enterContext(patch.object(self.s, "_request_live_item_refresh"))
        self.reserve = self.enterContext(patch.object(battle, "reserve"))
        self.enterContext(patch("slay_battle_supplies.victory_items", return_value=[]))

    async def test_retreat_pays_every_checkpoint_without_replaying_the_level(self):
        s, c = self.s, self.c
        before = s.credits(c)
        self.assertEqual(await retreat_battle(s, c, 1, -1, reward=True), "")

        # 完整胜利: 本关全部已注册检查点都交，路线自己走到下一关。
        self.assertEqual(c.checked_locations, {get_location_id(1, n) for n in (0, 1, 2)})
        self.assertIsNone(battle.pending(s, c))
        self.assertEqual(s.current_frontier(c), [2])
        self.assertTrue(self.reserve.called)
        # 胜利军费照发：本关 credit_reward=300 记进余额。
        self.assertEqual(s.credits(c), before + 300)

    async def test_abandon_advances_the_route_and_pays_nothing(self):
        s, c = self.s, self.c
        before = s.credits(c)
        self.assertEqual(await retreat_battle(s, c, 1, -1, reward=False), "")

        # 只有推进路线必需的胜利检查点被交掉，支线检查点一个不发。
        self.assertEqual(c.checked_locations, {get_location_id(1, 0)})
        self.assertIsNone(battle.pending(s, c))
        self.assertEqual(s.current_frontier(c), [2])
        # 没有检查点预留 → 没有检查点奖励；胜利军费在同一笔写入里被抵掉。
        self.assertFalse(self.reserve.called)
        self.assertEqual(s.credits(c), before)
        # 跳过但不给奖励：不进入战后补给队列，也不留下可领取的战利品。
        import slay_battle_supplies as supplies
        self.assertEqual(supplies.pending(s, c), [])
        self.assertIsNone(supplies.offers(s, c, 1))

    async def test_retreat_needs_a_failed_battle(self):
        s, c = self.s, self.c
        c.slay_battle_failed = None
        self.assertEqual(battle.failed_mission(s, c), None)
        self.assertEqual(await retreat_battle(s, c, 1, -1, reward=True), "当前没有需要放弃的关卡。")
        self.assertEqual(await retreat_battle(s, c, 1, -1, reward=False), "当前没有需要放弃的关卡。")
        self.assertIsNone(battle.pending(s, c))
        self.assertEqual(c.checked_locations, set())
        self.assertEqual(s.current_frontier(c), [1])

    async def test_only_the_failed_level_can_be_written_off(self):
        s, c = self.s, self.c
        c.slay_battle_failed = 2
        self.assertEqual(battle.failed_mission(s, c), None)
        self.assertEqual(await retreat_battle(s, c, 1, -1, reward=True), "当前没有需要放弃的关卡。")
        c.slay_battle_failed = 1
        self.assertEqual(battle.failed_mission(s, c), 1)

    async def test_settling_the_level_clears_the_failure(self):
        s, c = self.s, self.c
        self.assertEqual(await retreat_battle(s, c, 1, -1, reward=False), "")
        # 本关已经完成：失败标记不再被当成可跳过的关卡。
        self.assertIsNone(battle.failed_mission(s, c))
        self.assertEqual(await retreat_battle(s, c, 1, -1, reward=False), "当前没有需要放弃的关卡。")

    async def test_skipping_the_final_battle_records_a_durable_clear(self):
        from worlds.sc2 import slay_the_starcraft as rules
        s, c = self.s, self.c
        c.final_mission_ids = {1}
        c.final_locations = [get_location_id(1, 0)]
        self.assertEqual(await retreat_battle(s, c, 1, -1, reward=True), "")
        self.assertIs(rules.state(c)["rooms"].get("journey_cleared"), True)

    async def test_skipping_an_act_boss_advances_and_stays_completed_after_resync(self):
        s, c = self.s, self.c
        c.final_mission_ids = set()
        c.slay_config["developer_skip_battles"] = True
        self.assertEqual(await skip_battle(s, c, 1, -1), "")
        # 跳关结算把本节点写入持久化完成列表；即使 AP 检查点缓存被清空，
        # 下一层仍然开放、商店/设施也不再显示战斗中。
        self.assertIn("1", c.slay_state.get("rooms", {}).get("completed", []))
        c.checked_locations = set()
        self.assertEqual(s.current_frontier(c), [2])
        self.assertFalse(battle_committed(s, c))

    async def test_developer_skipping_the_final_battle_counts_as_cleared(self):
        from worlds.sc2 import slay_the_starcraft as rules
        s, c = self.s, self.c
        c.final_mission_ids = {1}
        c.final_locations = [get_location_id(1, 0)]
        c.slay_config["developer_skip_battles"] = True
        self.assertEqual(await skip_battle(s, c, 1, -1), "")
        self.assertIs(rules.state(c)["rooms"].get("journey_cleared"), True)
