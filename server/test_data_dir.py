"""SLAY_DATA_DIR 将存档、配置与子进程环境指向独立数据根。"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from slay_web import layout, process


class DataRootTest(unittest.TestCase):
    def test_layout_dirs_follow_data_root(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"SLAY_DATA_DIR": tmp}):
            root = Path(tmp)
            self.assertEqual(layout.data_root(), root.resolve())
            self.assertEqual(layout.saves_dir(), root.resolve() / "Saves")
            self.assertEqual(layout.config_dir(), root.resolve() / "Config")

    def test_process_environment_and_install_read_data_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "StarCraft II"
            (game / "Versions").mkdir(parents=True)
            (root / "Config").mkdir()
            (root / "Config" / "slay_install.json").write_text(
                json.dumps({"sc2_root": str(game), "sc2_root_user_selected": True}), encoding="utf-8")
            env = {"SLAY_DATA_DIR": str(root)}
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(process.game_directory(Path("unused")), game)
                child = process.environment()
            self.assertEqual(child["SLAY_DATA_DIR"], str(root.resolve()))
            self.assertEqual(child["SC2PATH"], str(game))


if __name__ == "__main__":
    unittest.main()
