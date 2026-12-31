"""获取通知：真实新增的单位/科技/遗物/消耗品进内存队列，再由 `acquired` 帧发出。

* 收口点 —— 只包装 `slay_features.award` 与 `slay_adventure_gear.add_gear`；
* 真实新增 —— 增量对比，返回 True 但没新增（遗物被消耗、支援栏回收）不记录；
* 来源链 —— 遗物副作用给出的东西带着来源名，嵌套 add_gear 继承外层标题；
* 顺序   —— 触发物排在自己触发的副作用之前，直接授予保持原顺序；
* 不落盘 —— 队列只挂在 ctx 上，读档/重连不会重放；
* 发帧   —— session.emit 在下一帧之前先冲刷队列。
"""
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
sys.path[:0] = [str(RUNTIME), str(RUNTIME / "Runtime" / "Archipelago")]
os.environ.setdefault("SKIP_REQUIREMENTS_UPDATE", "1")

import slay_acquisitions as acquisitions
from test_victory_reward_optional import JourneyCase


class FakeRules:
    """Just enough of the world module for the two wrappers."""

    def __init__(self, ready=True):
        self.data = {}
        self.ready = ready

    def state_ready(self, ctx):
        return self.ready

    def state(self, ctx):
        return self.data


def gear_record(rules):
    return rules.data.setdefault("rooms", {}).setdefault("expedition", {}).setdefault(
        "gear", dict(relics=[], potions=[], support=[]))


def awarding(*granted):
    """Stand-in for the wrapped award: only the listed names really arrive."""
    def award(module, ctx, names):
        purchases = module.state(ctx).setdefault("purchases", {})
        for name in names:
            if name in granted:
                purchases[name] = purchases.get(name, 0) + 1
        return "awarded"
    return award


class AwardWrapperTest(unittest.TestCase):
    def setUp(self):
        self.rules, self.ctx = FakeRules(), SimpleNamespace()
        self.addCleanup(acquisitions.drain, self.rules, self.ctx)

    def award(self, names, original):
        with patch.object(acquisitions, "_AWARD", original):
            return acquisitions._award(self.rules, self.ctx, names)

    def test_only_real_increases_are_recorded(self):
        self.assertEqual(self.award(["Tech A", "Tech B"], awarding("Tech A")), "awarded")
        items = acquisitions.drain(self.rules, self.ctx)
        self.assertEqual([item["id"] for item in items], ["Tech A"])
        self.assertEqual(items[0]["kind"], "tech")
        self.assertEqual(items[0]["count"], 1)

    def test_repeated_names_merge_into_one_entry(self):
        def original(module, ctx, names):
            purchases = module.state(ctx).setdefault("purchases", {})
            for name in names:
                purchases[name] = purchases.get(name, 0) + 1
            return True
        self.award(["Tech A", "Tech A"], original)
        items = acquisitions.drain(self.rules, self.ctx)
        self.assertEqual([(item["id"], item["count"]) for item in items], [("Tech A", 2)])

    def test_direct_grants_precede_their_side_effects(self):
        nested = awarding("Side Tech")

        def original(module, ctx, names):
            purchases = module.state(ctx).setdefault("purchases", {})
            for name in names:
                purchases[name] = purchases.get(name, 0) + 1
            with patch.object(acquisitions, "_AWARD", nested):
                acquisitions._award(module, ctx, ["Side Tech"])
            return True
        self.award(["Direct A", "Direct B"], original)
        items = acquisitions.drain(self.rules, self.ctx)
        self.assertEqual([item["id"] for item in items], ["Direct A", "Direct B", "Side Tech"])

    def test_side_effect_source_names_the_triggering_relic(self):
        def original(module, ctx, names):
            purchases = module.state(ctx).setdefault("purchases", {})
            purchases["Tech A"] = purchases.get("Tech A", 0) + 1
            acquisitions.record(module, ctx, "Side Tech")
            return True
        acquisitions._sources(self.ctx).append("玉兽的护符")
        self.addCleanup(acquisitions._sources(self.ctx).clear)
        self.award(["Tech A"], original)
        items = acquisitions.drain(self.rules, self.ctx)
        self.assertEqual([(item["id"], item.get("source")) for item in items],
                         [("Tech A", "玉兽的护符"), ("Side Tech", "玉兽的护符")])

    def test_queue_stays_empty_while_state_is_loading(self):
        rules = FakeRules(ready=False)
        with patch.object(acquisitions, "_AWARD", awarding("Tech A")):
            self.assertEqual(acquisitions._award(rules, self.ctx, ["Tech A"]), "awarded")
        self.assertEqual(acquisitions.drain(rules, self.ctx), [])


class GearWrapperTest(unittest.TestCase):
    def setUp(self):
        self.rules, self.ctx = FakeRules(), SimpleNamespace()
        self.addCleanup(acquisitions.drain, self.rules, self.ctx)

    def add_gear(self, name, original, *args, **kwargs):
        with patch.object(acquisitions, "_ADD_GEAR", original):
            return acquisitions._add_gear(self.rules, self.ctx, name, *args, **kwargs)

    def test_real_addition_is_recorded(self):
        def original(module, ctx, name, *args, **kwargs):
            gear_record(module)["relics"].append(name.split("::", 1)[1])
            return True
        self.assertTrue(self.add_gear("relic::initial_consumable_case", original))
        items = acquisitions.drain(self.rules, self.ctx)
        self.assertEqual([(item["id"], item["kind"], item["name"], item.get("source")) for item in items],
                         [("relic::initial_consumable_case", "relic", "消耗品收纳袋", None)])

    def test_true_without_adding_is_not_recorded(self):
        # A relic eaten by the silver furnace, or support salvaged for credits.
        def original(module, ctx, name, *args, **kwargs):
            return True
        self.assertTrue(self.add_gear("relic::abacus", original))
        self.assertEqual(acquisitions.drain(self.rules, self.ctx), [])

    def test_rejected_grant_is_not_recorded(self):
        def original(module, ctx, name, *args, **kwargs):
            return False
        self.assertFalse(self.add_gear("potion::assembly_line", original))
        self.assertEqual(acquisitions.drain(self.rules, self.ctx), [])

    def test_flags_reach_the_wrapped_function(self):
        seen = {}

        def original(module, ctx, name, *args, **kwargs):
            seen.update(kwargs)
            return False
        self.add_gear("relic::initial_silver_furnace", original, allow_event=True, ignore_races=True)
        self.assertEqual(seen, dict(allow_event=True, ignore_races=True))

    def test_nested_gear_inherits_the_outer_title(self):
        def potion(module, ctx, name, *args, **kwargs):
            gear_record(module)["potions"].append(name.split("::", 1)[1])
            return True

        def case(module, ctx, name, *args, **kwargs):
            gear_record(module)["relics"].append(name.split("::", 1)[1])
            with patch.object(acquisitions, "_ADD_GEAR", potion):
                acquisitions._add_gear(module, ctx, "potion::assembly_line")
            return True
        self.assertTrue(self.add_gear("relic::initial_consumable_case", case))
        items = acquisitions.drain(self.rules, self.ctx)
        self.assertEqual([(item["id"], item["kind"], item.get("source")) for item in items],
                         [("relic::initial_consumable_case", "relic", None),
                          ("potion::assembly_line", "potion", "消耗品收纳袋")])

    def test_source_stack_unwinds_after_failure(self):
        def original(module, ctx, name, *args, **kwargs):
            raise RuntimeError("grant failed")
        with self.assertRaises(RuntimeError):
            self.add_gear("relic::initial_consumable_case", original)
        self.assertIsNone(acquisitions.current_source(self.ctx))

    def test_queue_stays_empty_while_state_is_loading(self):
        rules = FakeRules(ready=False)

        def original(module, ctx, name, *args, **kwargs):
            gear_record(module)["relics"].append(name.split("::", 1)[1])
            return True
        with patch.object(acquisitions, "_ADD_GEAR", original):
            self.assertTrue(acquisitions._add_gear(rules, self.ctx, "relic::abacus"))
        self.assertEqual(acquisitions.drain(rules, self.ctx), [])


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.rules, self.ctx = FakeRules(), SimpleNamespace()

    def test_drain_clears_the_queue_and_repeats_empty(self):
        acquisitions._record(self.rules, self.ctx, "relic::abacus")
        self.assertEqual([item["id"] for item in acquisitions.drain(self.rules, self.ctx)], ["relic::abacus"])
        self.assertEqual(acquisitions.drain(self.rules, self.ctx), [])
        self.assertEqual(acquisitions.drain(self.rules, self.ctx), [])

    def test_queue_never_enters_the_saved_state(self):
        acquisitions._record(self.rules, self.ctx, "relic::abacus")
        acquisitions._record(self.rules, self.ctx, "potion::assembly_line")
        self.assertEqual(self.rules.data, {})
        self.assertEqual(len(acquisitions.drain(self.rules, self.ctx)), 2)
        self.assertEqual(self.rules.data, {})

    def test_entries_are_json_serializable(self):
        acquisitions._record(self.rules, self.ctx, "relic::abacus")
        acquisitions._record(self.rules, self.ctx, "potion::combat_1")
        items = acquisitions.drain(self.rules, self.ctx)
        frame = {"event": "acquired", "batch": "acq-1", "items": items}
        restored = json.loads(json.dumps(frame, ensure_ascii=True))
        self.assertEqual(restored["items"], items)
        for item in items:
            self.assertIsInstance(item["id"], str)
            self.assertIsInstance(item["name"], str)
            self.assertIn(item["kind"], ("unit", "tech", "relic", "potion", "support", "blessing", "unlock", "item"))
            self.assertIsInstance(item["icon"], str)
            self.assertIsInstance(item["quality"], int)

    def test_unknown_ids_fall_back_to_the_raw_name(self):
        entry = acquisitions._record(self.rules, self.ctx, "Some Future Item")
        self.assertEqual((entry["id"], entry["kind"], entry["name"]), ("Some Future Item", "tech", "Some Future Item"))

    def test_explicit_record_entry_takes_a_kind_and_source(self):
        acquisitions.record(self.rules, self.ctx, "relic::abacus", kind="blessing", count=2, source="悬赏奖励")
        items = acquisitions.drain(self.rules, self.ctx)
        self.assertEqual([(item["kind"], item["count"], item["source"]) for item in items],
                         [("blessing", 2, "悬赏奖励")])


class InstallTest(unittest.TestCase):
    def test_install_wraps_the_funnels_once(self):
        import slay_adventure_gear
        import slay_features
        from worlds.sc2 import slay_the_starcraft  # noqa: F401 - runs the install chain
        self.assertIs(slay_features.award, acquisitions._award)
        self.assertIs(slay_adventure_gear.add_gear, acquisitions._add_gear)
        award, add_gear = slay_features.award, slay_adventure_gear.add_gear
        for _ in range(3):
            acquisitions.install(SimpleNamespace())
        self.assertIs(slay_features.award, award)
        self.assertIs(slay_adventure_gear.add_gear, add_gear)
        # The captured originals are the world's own chain, never our wrapper.
        self.assertIsNot(acquisitions._AWARD, acquisitions._award)
        self.assertIsNot(acquisitions._ADD_GEAR, acquisitions._add_gear)


class EmitFlushTest(unittest.TestCase):
    def setUp(self):
        stdout = sys.stdout
        with redirect_stdout(io.StringIO()):
            self.session = runpy.run_path(str(RUNTIME / "session.py"))
        sys.stdout = stdout
        self.emit = self.session["emit"]
        self.sink = io.StringIO()
        self.addCleanup(self.emit.__globals__.update, protocol=self.emit.__globals__["protocol"])
        self.emit.__globals__["protocol"] = self.sink
        self.addCleanup(self.session["bind_acquisition_flush"], None)

    def frames(self):
        return [json.loads(line) for line in self.sink.getvalue().splitlines()]

    def test_queued_items_are_flushed_before_the_next_frame(self):
        queued = [dict(id="relic::abacus", kind="relic", name="算盘")]
        self.session["bind_acquisition_flush"](lambda: list(queued))
        self.emit("route", missions=[])
        self.assertEqual([frame["event"] for frame in self.frames()], ["acquired", "route"])
        batch = self.frames()[0]["batch"]
        self.assertIsInstance(batch, str)
        self.assertTrue(batch)
        self.assertEqual(self.frames()[0]["items"], queued)

    def test_empty_queue_adds_no_frame_and_batches_are_unique(self):
        self.session["bind_acquisition_flush"](list)
        self.emit("route", missions=[])
        self.assertEqual([frame["event"] for frame in self.frames()], ["route"])
        self.sink.seek(0), self.sink.truncate(0)
        batches = []
        for _ in range(2):
            self.session["bind_acquisition_flush"](lambda: [dict(id="x", kind="tech", name="X")])
            self.emit("route", missions=[])
            batches.append(self.frames()[0]["batch"])
            self.sink.seek(0), self.sink.truncate(0)
        self.assertNotEqual(batches[0], batches[1])

    def test_a_broken_drain_never_blocks_the_frame(self):
        def broken():
            raise RuntimeError("drain failed")
        self.session["bind_acquisition_flush"](broken)
        with self.assertLogs("Starcraft2", level="ERROR"):
            self.emit("notice", message="still delivered")
        self.assertEqual([frame["event"] for frame in self.frames()], ["notice"])


class JourneyAcquisitionTest(JourneyCase):
    """Real relic effects over a hand-written journey."""

    async def asyncSetUp(self):
        self.rules, self.ctx, _ = self.open_journey([1], [1])
        self.ctx.slay_config.update(commander_mode=True, commander_id="raynor", races=["terran"],
                                    enable_relics=True, enable_potions=True, run_seed=84152)
        for name in ("_persist_state", "_request_live_item_refresh"):
            patcher = patch.object(self.rules, name, return_value=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(acquisitions.drain, self.rules, self.ctx)

    async def test_jade_charm_reports_its_five_technologies(self):
        import slay_adventure_gear as gear
        rules, ctx = self.rules, self.ctx
        self.assertTrue(gear.add_gear(rules, ctx, "relic::initial_jade_charm"))
        items = acquisitions.drain(rules, ctx)
        self.assertEqual(items[0]["id"], "relic::initial_jade_charm")
        self.assertEqual((items[0]["kind"], items[0]["name"]), ("relic", "玉兽的护符"))
        self.assertNotIn("source", items[0])
        granted = items[1:]
        self.assertEqual(len(granted), 5)
        for item in granted:
            self.assertEqual(item["kind"], "tech")
            self.assertEqual(item["source"], "玉兽的护符")
            self.assertTrue(item["name"] and item["name"] != item["id"])
            self.assertTrue(item["description"])
            self.assertTrue(item["icon"])
        self.assertIn("initial_jade_charm", gear.gear(rules, ctx)["relics"])
        json.dumps(items, ensure_ascii=True)
        self.assertFalse([key for key in rules.state(ctx) if "acq" in key])

    async def test_giant_capsule_reports_the_relic_and_units_it_gives(self):
        import slay_adventure_gear as gear
        rules, ctx = self.rules, self.ctx
        self.assertTrue(gear.add_gear(rules, ctx, "relic::initial_giant_capsule"))
        items = acquisitions.drain(rules, ctx)
        self.assertEqual((items[0]["id"], items[0]["name"]), ("relic::initial_giant_capsule", "巨大扭蛋"))
        self.assertEqual(items[0].get("source"), None)
        self.assertEqual([item["kind"] for item in items[1:]].count("relic"), 1)
        self.assertEqual([item["kind"] for item in items[1:]].count("unit"), 2)
        for item in items[1:]:
            self.assertEqual(item["source"], "巨大扭蛋")
            self.assertTrue(item["icon"] and item["name"])

    async def test_a_relic_eaten_by_the_silver_furnace_is_not_reported(self):
        import slay_adventure_gear as gear
        from slay_relic_rewards import pool
        rules, ctx = self.rules, self.ctx
        self.assertTrue(gear.add_gear(rules, ctx, "relic::initial_silver_furnace"))
        self.assertEqual([item["id"] for item in acquisitions.drain(rules, ctx)],
                         ["relic::initial_silver_furnace"])
        eaten = pool(rules, ctx, quality=1)[0]
        self.assertTrue(gear.add_gear(rules, ctx, "relic::" + eaten))
        self.assertNotIn(eaten, gear.gear(rules, ctx)["relics"])
        self.assertEqual(acquisitions.drain(rules, ctx), [])

    async def test_award_reports_units_and_skips_filtered_names(self):
        import slay_features
        rules, ctx = self.rules, self.ctx
        slay_features.award(rules, ctx, ["Increased Upgrade Research Speed"])
        self.assertEqual(acquisitions.drain(rules, ctx), [])
        slay_features.award(rules, ctx, ["Marine"])
        items = acquisitions.drain(rules, ctx)
        self.assertEqual([(item["id"], item["kind"]) for item in items], [("Marine", "unit")])
        self.assertTrue(items[0]["name"] and items[0]["description"])
        self.assertEqual(rules.state(ctx)["purchases"]["Marine"], 1)


if __name__ == "__main__":
    unittest.main()
