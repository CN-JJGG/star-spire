"""原始进化腔：headless 导入、草稿隔离、取消、确认、旧存档迁移与一次正向提交。

用法（工作区根目录）：star-spire/runtime/Runtime/Python/python.exe -B star-spire/server/test_primal_chamber.py

测试只用文件内合成的小 fixture，不读取本机 Runs/Saves，也不 skip：
存档写入走仓库内临时目录里的真实 JSON 文件，从而覆盖“确认后落盘”。
"""
import ast
import json
import shutil
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
sys.path[:0] = [str(RUNTIME), str(RUNTIME / "Runtime" / "Archipelago")]

import primal_chamber  # noqa: E402
import slay_dehaka_genetics as genetics  # noqa: E402

CONFIG = {"game_mode": "expedition", "commander_mode": True, "commander_id": "dehaka", "run_seed": "fixture"}
UNIT = "AP_PrimalZergling"  # 初始名单单位，天然解锁
NEST = "AP_DH_DehakaGlevigStructure"  # 旧巢穴键，开腔时并入首领
LEADER = "AP_DH_DehakaGlevig"


def gene_module():
    """A shipped gene module id (expression restricted)."""
    return next(row["id"] for row in genetics.catalog()["modules"] if row["kind"] == "gene")


class SaveFile:
    """A journey save that really round-trips through a JSON file."""

    def __init__(self, path):
        self.path = path
        self.path.write_text(json.dumps({"rooms": {}}), encoding="utf-8")

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def write(self, state):
        self.path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    def text(self):
        return self.path.read_text(encoding="utf-8")


class FakeRules:
    """The launcher frame: state lives in ctx, persistence goes to the save file."""

    def __init__(self, save):
        self.save = save
        self.writes = 0

    def state(self, ctx):
        return ctx.slay_state

    def state_ready(self, ctx):
        return True

    def _persist_state(self, ctx):
        self.save.write(ctx.slay_state)
        self.writes += 1
        return True

    def _request_live_item_refresh(self, ctx):
        return None


def record(state):
    """The expedition room the primal chamber edits."""
    return state["rooms"]["expedition"]["dehaka_genetics"]


def loadout(state):
    return record(state)["loadouts"]


def saved_state():
    """A small pre-gene-list save: genes still sit in organ slots, nests use the old key."""
    return {"rooms": {"expedition": {"dehaka_genetics": {
        "version": 2,
        "initialized": True,
        "unlocked": ["vital_heart", "layered_carapace"],
        "owned_modules": {"vital_heart": 1, "layered_carapace": 2, gene_module(): 1},
        "organ_capacity": 4,
        "loadouts": {
            UNIT: {"body:0": "vital_heart", "gene:0": gene_module()},
            NEST: {"carapace:0": "layered_carapace"},
        },
    }}}}


class PrimalChamberTest(unittest.TestCase):
    def setUp(self):
        root = Path(tempfile.mkdtemp(prefix="primal-chamber-", dir=Path(__file__).resolve().parent))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.save = SaveFile(root / "slay_state.json")
        self.rules = FakeRules(self.save)

    def ctx(self, slay_config=None):
        return SimpleNamespace(slay_state=deepcopy(self.save.read()),
                               slay_config=dict(CONFIG) if slay_config is None else slay_config)

    def test_module_import_is_headless(self):
        """primal_chamber 可用，草稿/确认在本模块定义，且导入不拖进 Kivy 界面模块。"""
        self.assertTrue(callable(primal_chamber.make_draft))
        self.assertTrue(callable(primal_chamber.confirm_draft))
        self.assertTrue(callable(primal_chamber.PrimalChamber))
        self.assertEqual(primal_chamber.make_draft.__module__, "primal_chamber")
        self.assertEqual(primal_chamber.confirm_draft.__module__, "primal_chamber")
        tree = ast.parse((RUNTIME / "primal_chamber.py").read_text("utf-8"))
        defined = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("make_draft", defined)
        self.assertIn("confirm_draft", defined)
        imported = {alias.name.split(".")[0] for node in ast.walk(tree)
                    if isinstance(node, ast.Import) for alias in node.names}
        imported |= {node.module.split(".")[0] for node in ast.walk(tree)
                     if isinstance(node, ast.ImportFrom) and node.module}
        legacy = {"kivy", "slay_dehaka_ui", "slay_command_ui", "slay_theme"}
        self.assertEqual(imported & legacy, set())
        self.assertNotIn("kivy", sys.modules)

    def test_draft_is_isolated_copy(self):
        """草稿（含嵌套槽位）与存档完全隔离，改动不落盘。"""
        self.save.write(saved_state())
        ctx = self.ctx()
        text = self.save.text()
        draft = primal_chamber.make_draft(self.rules, ctx)
        self.assertIsNot(draft, ctx.slay_state)
        self.assertEqual(draft["loadouts"][UNIT], {"body:0": "vital_heart"})
        draft["loadouts"][UNIT]["body:0"] = "layered_carapace"
        draft["loadouts"]["AP_PrimalRoach"] = {"gland:2": "vital_heart"}
        draft["gene_loadouts"][UNIT].append({"module": gene_module(), "expression": "dominant"})
        self.assertEqual(loadout(ctx.slay_state)[UNIT], {"body:0": "vital_heart"})
        self.assertEqual(loadout(self.save.read())[UNIT], {"body:0": "vital_heart", "gene:0": gene_module()})
        self.assertEqual(self.rules.writes, 0)
        self.assertEqual(self.save.text(), text)

    def test_unchanged_draft_confirms_without_writing(self):
        """未改动草稿确认即“配置未改变。”，且不写存档。"""
        self.save.write(saved_state())
        ctx = self.ctx()
        text = self.save.text()
        draft = primal_chamber.make_draft(self.rules, ctx)
        ok, message = primal_chamber.confirm_draft(self.rules, ctx, draft)
        self.assertTrue(ok, message)
        self.assertEqual(message, "配置未改变。")
        self.assertEqual(self.rules.writes, 0)
        self.assertEqual(self.save.text(), text)

    def test_discard_restores_saved_configuration(self):
        """取消回到存档配置，dirty 跟随草稿。"""
        self.save.write(saved_state())
        ctx = self.ctx()
        chamber = primal_chamber.PrimalChamber(self.rules, ctx)
        self.assertFalse(chamber.dirty)
        chamber.draft["loadouts"][UNIT]["body:0"] = "layered_carapace"
        self.assertTrue(chamber.dirty)
        self.assertEqual(chamber.change({"op": "discard"}), "已恢复保存的配置。")
        self.assertFalse(chamber.dirty)
        self.assertEqual(chamber.draft["loadouts"][UNIT], {"body:0": "vital_heart"})
        self.assertEqual(self.rules.writes, 0)

    def test_legacy_structure_migrates_on_open(self):
        """旧结构：基因从器官槽位迁入基因列表，旧巢穴键并入首领。"""
        self.save.write(saved_state())
        ctx = self.ctx()
        draft = primal_chamber.make_draft(self.rules, ctx)
        self.assertEqual(draft["loadouts"][UNIT], {"body:0": "vital_heart"})
        self.assertEqual(draft["gene_loadouts"][UNIT], [{"module": gene_module(), "expression": "dominant"}])
        self.assertNotIn(NEST, draft["loadouts"])
        self.assertIn("layered_carapace", draft["loadouts"][LEADER].values())

    def test_stale_baseline_is_rejected(self):
        """baseline 与存档不一致（其他窗口改过）时拒绝确认，且不写存档。"""
        self.save.write(saved_state())
        ctx = self.ctx()
        draft = primal_chamber.make_draft(self.rules, ctx)
        stale = {"loadouts": {"AP_PrimalRoach": {"gland:2": "vital_heart"}}, "gene_loadouts": {}}
        ok, message = primal_chamber.confirm_draft(self.rules, ctx, draft, stale)
        self.assertFalse(ok)
        self.assertEqual(message, "配置已在其他窗口更新，请重新打开进化腔。")
        self.assertEqual(self.rules.writes, 0)

    def test_commit_persists_confirmed_loadout(self):
        """正向提交：已解锁单位的合法改动确认后落盘，重新读取仍在。"""
        self.save.write(saved_state())
        chamber = primal_chamber.PrimalChamber(self.rules, self.ctx())
        self.assertEqual(chamber.change({"op": "organ", "unit": UNIT, "slot": "carapace:3",
                                         "module": "layered_carapace"}), "改造已暂存，确认后生效。")
        self.assertEqual(self.rules.writes, 0, "暂存阶段不得写存档")
        self.assertTrue(chamber.dirty)
        self.assertEqual(chamber.change({"op": "save"}), "改造已确认；下次启动关卡时应用。")
        self.assertEqual(self.rules.writes, 1)
        self.assertFalse(chamber.dirty)
        expected = {"body:0": "vital_heart", "carapace:3": "layered_carapace"}
        self.assertEqual(loadout(self.save.read())[UNIT], expected)
        self.assertEqual(loadout(self.ctx().slay_state)[UNIT], expected)

    def test_disabled_commander_confirmation_fails(self):
        """未启用德哈卡时确认直接失败，不写存档。"""
        self.save.write(saved_state())
        ctx = self.ctx({"game_mode": "expedition"})
        ok, message = primal_chamber.confirm_draft(self.rules, ctx, {"loadouts": {}, "gene_loadouts": {}})
        self.assertFalse(ok)
        self.assertTrue(message)
        self.assertEqual(self.rules.writes, 0)


if __name__ == "__main__":
    unittest.main()
