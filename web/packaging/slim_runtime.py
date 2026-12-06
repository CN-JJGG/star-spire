"""运行时瘦身：按排除清单把 Runtime/Python 复制成一份小的，**源目录一个字节都不动**。

  python -X utf8 web/packaging/slim_runtime.py                  # -> web/_build/python
  python -X utf8 web/packaging/slim_runtime.py --dst <目录>      # build_release.py 就这么用
  python -X utf8 web/packaging/slim_runtime.py --no-check       # 只复制，不跑 import 自检

复制前拍源目录 (size, mtime_ns) 全量快照，复制后逐一比对；不等就 assert 失败。
目标目录里跑一次真 import（aiohttp / websockets / orjson / yaml / slay_web.entry），
失败把缺的模块名报出来，退出码 1。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]          # web/packaging/slim_runtime.py -> 星际尖塔重构版/
BUILD = ROOT / "web" / "_build"
SRC = ROOT / "Runtime" / "Python"
BACKEND = ROOT / "web" / "backend"
PROBE = Path(__file__).with_name("_import_probe.py")

# 包级排除：只在 Lib/site-packages 下按目录名匹配（stdlib 的 Lib/test 不受影响）
PACKAGES = ("kivy", "kivymd", "kivy_deps", "pygments", "docutils", "win32", "win32com",
            "win32comext", "pythonwin", "setuptools", "wheel", "pkg_resources")
# 这些包删了，它的元数据也一起删 —— 否则 importlib.metadata 还看得见一个不存在的包
DIST_INFO = ("kivy", "kivymd", "kivy_deps", "pygments", "docutils", "pywin32", "pypiwin32",
             "setuptools", "wheel")
# kivy_deps 的 DLL 真正落在 share/{angle,glew,sdl2}；site-packages/kivy_deps 只有 10 KB 的壳
SHARE = ("angle", "glew", "sdl2")
# pywin32 的 DLL 胶水，和 win32/win32com 是同一个发行物
PYWIN32 = ("pywin32_system32", "PyWin32.chm", "pywin32.pth", "pywin32.version.txt")

CHECK_MODULES = ("aiohttp", "websockets", "orjson", "yaml", "slay_web.entry")


def fmt(n: float) -> str:
    return f"{n / 1e6:9.2f} MB"


def skip_reason(rel: Path) -> str | None:
    """按相对路径判一条规则；返回规则名（就是报告里的那一行）或 None。"""
    parts = rel.parts
    name = rel.name
    if "__pycache__" in parts:
        return "__pycache__"
    if name.endswith(".pyi"):
        return "*.pyi"
    if len(parts) >= 2 and parts[0] == "share" and parts[1] in SHARE:
        return "kivy_deps(share)"
    if len(parts) >= 3 and parts[0] == "Lib" and parts[1] == "site-packages":
        top = parts[2]
        if top in PACKAGES:
            return top
        if top in PYWIN32:
            return "pywin32(胶水)"
        if top.endswith((".dist-info", ".egg-info")):
            norm = top.split("-")[0].lower()
            if any(norm == kept or norm.startswith(kept + ".") for kept in DIST_INFO):
                return "dist-info"
        if "tests" in parts[2:-1]:
            return "tests"
    return None


def snapshot(src: Path) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    for dirpath, _dirnames, filenames in os.walk(src):
        for name in filenames:
            path = Path(dirpath) / name
            try:
                st = path.stat()
            except OSError:
                continue
            out[str(path.relative_to(src))] = (st.st_size, st.st_mtime_ns)
    return out


def _guard(dst: Path) -> None:
    """只允许删/写 web/_build 之下的目录 —— --dst 写错别把别处删了。"""
    resolved = dst.resolve()
    if resolved != BUILD.resolve() and BUILD.resolve() not in resolved.parents:
        raise SystemExit(f"拒绝操作 web/_build 之外的目录：{resolved}")


def copy_runtime(dst: Path, quiet: bool = False) -> dict:
    if not (SRC / "python.exe").is_file():
        raise SystemExit(f"源运行时不存在：{SRC}")
    _guard(dst)
    before = snapshot(SRC)
    before_bytes = sum(size for size, _ in before.values())

    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)

    saved: dict[str, int] = {}
    saved_files: dict[str, int] = {}
    after_bytes = 0
    for rel_s, (size, _mtime) in before.items():
        rel = Path(rel_s)
        reason = skip_reason(rel)
        if reason:
            saved[reason] = saved.get(reason, 0) + size
            saved_files[reason] = saved_files.get(reason, 0) + 1
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / rel, target)          # 只读源：copyfile 只打开源读
        after_bytes += size

    after = snapshot(SRC)
    assert after == before, "源运行时被改动了：复制前后 (size, mtime_ns) 快照不一致"

    after_files = sum(1 for rel in before if skip_reason(Path(rel)) is None)
    if not quiet:
        saved_bytes = before_bytes - after_bytes
        print(f"SLIM_RUNTIME {SRC} -> {dst}")
        print(f"BEFORE {fmt(before_bytes)}  {len(before):5d} files")
        print(f"AFTER  {fmt(after_bytes)}  {after_files:5d} files")
        print(f"SAVED  {fmt(saved_bytes)}  {len(before) - after_files:5d} files"
              f"  ({saved_bytes / before_bytes * 100:.1f}%)")
        for reason in sorted(saved, key=lambda r: -saved[r]):
            print(f"  {reason:<20} {fmt(saved[reason])}  {saved_files[reason]:5d} files")
        print("SRC_UNTOUCHED ok（源目录 size+mtime 快照逐一相同）")
    return {"before": before_bytes, "after": after_bytes, "files_before": len(before),
            "files_after": after_files, "rules": saved, "rule_files": saved_files}


def check(dst: Path) -> int:
    """在瘦身后的运行时里真的 import 一遍。"""
    env = dict(os.environ, PYTHONPATH=str(BACKEND), PYTHONNOUSERSITE="1",
               PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    cmd = [str(dst / "python.exe"), "-X", "utf8", "-s", str(PROBE), str(BACKEND), *CHECK_MODULES]
    proc = subprocess.run(cmd, cwd=str(dst), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)
    line = next((l for l in proc.stdout.splitlines() if l.startswith("IMPORT_PROBE ")), "")
    if not line:
        print(f"IMPORT_FAIL 探针没有输出（exit={proc.returncode}）")
        print(proc.stdout[-2000:] + proc.stderr[-2000:])
        return 1
    data = json.loads(line[len("IMPORT_PROBE "):])
    if data["failed"]:
        for item in data["failed"]:
            print(f'IMPORT_MISSING {item["module"]}: 缺 {item["missing"]}（{item["error"]}）')
        return 1
    if not data["pythonpath_honored"]:
        print("NOTE python313._pth 生效，PYTHONPATH 被忽略；探针自己插了 web/backend（这不是配置错误）")
    print(f'IMPORT_OK {", ".join(data["modules"])}  (python {data["python"]}, '
          f'{data["module_files"]} 个模块文件共 {data["module_bytes"] / 1e6:.1f} MB)')
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Runtime/Python 瘦身复制（只读源）")
    parser.add_argument("--dst", type=Path, default=BUILD / "python", help="目标目录（须在 web/_build 下）")
    parser.add_argument("--no-check", action="store_true", help="跳过 import 自检")
    args = parser.parse_args(argv)
    stats = copy_runtime(args.dst)
    if args.no_check:
        return 0
    return check(args.dst)


if __name__ == "__main__":
    sys.exit(main())
