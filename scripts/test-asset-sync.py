#!/usr/bin/env python3
"""素材同步与安装根的自检（只读：不碰 apps/web/public，不写仓库内任何文件）。

    python scripts/test-asset-sync.py

三件事：
1. `layout.portable_root()` 只认 `SLAY_PORTABLE_ROOT` 与仓库自带的 `runtime/`。
2. `process.resolve_script()` 只在安装根之内找脚本，不接受另一棵树的副本。
3. `sync-assets.py` 在目标与来源是同一份文件（public/ 是 junction）时不复制、不删除。

所有同步测试都把公共目录指向临时目录：**测试绝不能写 apps/web/public**，
那里是指向 runtime/ 的 junction，写进去就是改写运行时里的原文件。
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

from slay_web import layout, process

_spec = importlib.util.spec_from_file_location("sync_assets", ROOT / "scripts" / "sync-assets.py")
sync_assets = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync_assets)


def make_install(base: Path) -> Path:
    """造一份最小安装根：只建判据文件，不生成任何素材。"""
    root = base / "install"
    for folder in ("Runtime/Archipelago", "Runtime/Python"):
        (root / folder).mkdir(parents=True)
    (root / "Runtime" / "Archipelago" / "Generate.py").write_text("", "utf-8")
    (root / "Runtime" / "Python" / "python.exe").write_text("", "utf-8")
    (root / "session.py").write_text("", "utf-8")
    return root


class PortableRootTest(unittest.TestCase):
    def test_default_is_repo_runtime(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SLAY_PORTABLE_ROOT", None)
            self.assertEqual(layout.portable_root(), layout.REPO_RUNTIME.resolve())
            self.assertEqual(layout.portable_root().name, "runtime")

    def test_explicit_override_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_install(Path(tmp))
            with patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(root)}):
                self.assertEqual(layout.portable_root(), root.resolve())
                self.assertEqual(layout.ap_dir(), root.resolve() / "Runtime" / "Archipelago")
                self.assertEqual(layout.saves_dir(), root.resolve() / "Saves")


class ResolveScriptTest(unittest.TestCase):
    def test_scripts_come_from_one_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = make_install(base)
            (root / "generate.py").write_text("", "utf-8")
            # 旁边再放一棵"老树"，只在它里面放 route_view.py：不许跨树拼装。
            other = make_install(base / "old")
            (other / "route_view.py").write_text("", "utf-8")

            with patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(root)}):
                folder, path = process.resolve_script("generate.py")
                self.assertEqual(folder, root.resolve())
                self.assertEqual(path, root.resolve() / "generate.py")
                with self.assertRaises(process.RuntimeMissing) as caught:
                    process.resolve_script("route_view.py")
                self.assertEqual(caught.exception.code, "RUNTIME_MISSING")
                self.assertIn(str(root.resolve()), caught.exception.hint)

    def test_archipelago_copy_is_second_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_install(Path(tmp))
            copy = root / "Runtime" / "Archipelago" / "generate.py"
            copy.write_text("", "utf-8")
            with patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(root)}):
                folder, path = process.resolve_script("generate.py")
                self.assertEqual(folder, (root / "Runtime" / "Archipelago").resolve())
                self.assertEqual(path, copy)
                # Archipelago 里的脚本本身就在 sys.path 上：不走 runpy 引导。
                self.assertEqual(process.command("generate.py", []), [str(layout.python_exe()), str(copy)])


class SyncAssetsTest(unittest.TestCase):
    """全部在临时目录里跑：`sync_assets.PUBLIC` 被指到临时 public/。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.install = self.base / "runtime"
        self.assets = self.install / "Runtime" / "Archipelago" / "slay_assets"
        self.assets.mkdir(parents=True)
        self.theme = self.install / "Theme"
        self.theme.mkdir()
        self.public = self.base / "public"
        self.public.mkdir()
        for patcher in (
            patch.object(sync_assets, "PUBLIC", self.public),
            patch.dict(os.environ, {"SLAY_PORTABLE_ROOT": str(self.install)}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def oracle(self, source: Path, name: str) -> Path:
        """把目标做成指向来源的链接（junction / 符号链接）。"""
        name_path = self.public / name
        sync_assets.junction(source, name_path)
        if not name_path.is_dir():
            name_path.symlink_to(source, target_is_directory=True)
        self.assertTrue(sync_assets.same_tree(name_path, source))
        return name_path

    def test_same_file_is_never_copied(self):
        """目标已经是同一份文件时：只报告，不复制、不删除。"""
        link = self.oracle(self.assets, "assets")
        marker = self.assets / "changelog.json"
        marker.write_text('[]\n', "utf-8")

        self.assertEqual(sync_assets.sync(check_only=True), 1)   # Theme/ 什么都没建，正好报缺
        self.assertTrue(link.is_dir(), "目标目录被拆掉了")
        self.assertEqual(marker.read_text("utf-8"), '[]\n', "同一份文件被复制/截断了")

    def test_force_does_not_copy_onto_itself(self):
        """--force 也不许把源复制到自己身上（复制同一文件=把源截断）。"""
        self.oracle(self.assets, "assets")
        self.oracle(self.theme, "theme")
        marker = self.assets / "changelog.json"
        marker.write_text('[]\n', "utf-8")
        self.assertEqual(sync_assets.sync(force=True), 0)
        self.assertEqual(marker.read_text("utf-8"), '[]\n')

    def test_remove_does_not_touch_source(self):
        source = self.base / "source"
        source.mkdir()
        (source / "keep.txt").write_text("keep", "utf-8")
        link = self.oracle(source, "assets")

        sync_assets.remove(link)
        self.assertFalse(os.path.lexists(link))
        self.assertEqual((source / "keep.txt").read_text("utf-8"), "keep")

    def test_copy_fallback_writes_into_copy_only(self):
        """退化成分制时（目标不是链接），落一份副本，源保持原样。"""
        sounds = self.assets / "sounds"
        sounds.mkdir()
        (sounds / "ui_pushbuttonselect.wav").write_bytes(b"RIFF")
        target = self.public / "assets"
        (target / "sounds").mkdir(parents=True)

        sync_assets.sync_audio()
        self.assertEqual((sounds / "ui_pushbuttonselect.wav").read_bytes(), b"RIFF")
        self.assertEqual((target / "sounds" / "ui_pushbuttonselect.wav").read_bytes(), b"RIFF")


if __name__ == "__main__":
    unittest.main()
