#!/usr/bin/env python3
"""Kivy 可达性：从真实入口出发算可达模块，用「不可达」给整块搬走签字。

入口：web/backend/slay_web/entry.py —— 它 runpy 项目根的 session.py（runpy 字面量也算一条边）。
搜索根：项目根 / Runtime/Archipelago（含 worlds/**）/ web/backend。第三个不是拍脑袋：
session.py:71-72 自己把 web/backend 插进 sys.path，生产子进程也只给那两个目录 + 这个包。

边怎么算（宁可多算：多算只会少搬，不会误搬）：
  import X / from X import y        任意位置，**包括函数内惰性导入**（运行时可能走到）
  __import__("x") / importlib.import_module("x")，含 __import__("a" if c else "b") 两支
  runpy.run_path(<常量路径>)        常量折叠只认 Path(__file__).resolve().parents[N] / str(...) 这类写法
算不出来的一律不猜：非字面量的动态导入记进 unresolved，写进报告当遗留风险。

用法：
  python web/scripts/kivy_reachability.py            # 三份清单 + 可搬/扣留
  python web/scripts/kivy_reachability.py --json     # 同上，机器可读（README/报告从这里取数）
  python web/scripts/kivy_reachability.py --actions  # 35 个 action 的处理器模块逐个算闭包，全绿打印 ACTIONS_KIVY_FREE
  python web/scripts/kivy_reachability.py --verify   # 真入口链 + 导入 guard，成功打印 NO_LEGACY_IMPORTS
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
RUNTIME = ROOT / "Runtime" / "Archipelago"
BACKEND = WEB / "backend"
ENTRY = BACKEND / "slay_web" / "entry.py"
LEGACY = RUNTIME / "_kivy_legacy"

ROOTS = (BACKEND, RUNTIME, ROOT)
# 不是我们的代码：便携运行时、打包中间产物、字节码缓存、已经退役的目录
SKIP_NAMES = {".git", "__pycache__", "site-packages", "_build", "node_modules", "_kivy_legacy"}
SKIP_PREFIX = (ROOT / "Runtime" / "Python",)
KIVY_PKGS = {"kivy", "kivymd"}


# ---------------------------------------------------------------- 路径 <-> 模块名

def iter_py():
    for path in ROOT.rglob("*.py"):
        if SKIP_NAMES & set(path.parts):
            continue
        if any(path.is_relative_to(skip) for skip in SKIP_PREFIX):
            continue
        yield path


def module_of(path: Path) -> str:
    """最深（最短）的那个搜索根决定模块名；包 __init__ 去掉 .__init__。"""
    best: list[str] | None = None
    for root in ROOTS:
        if not path.is_relative_to(root):
            continue
        parts = list(path.relative_to(root).with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts.pop()
        if parts and (best is None or len(parts) < len(best)):
            best = parts
    return ".".join(best or [path.stem])


def locate(name: str) -> tuple[Path, bool] | None:
    rel = name.replace(".", os.sep)
    for root in ROOTS:
        for candidate, is_pkg in ((root / f"{rel}.py", False), (root / rel / "__init__.py", True)):
            if candidate.is_file():
                return candidate, is_pkg
    return None


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


# ---------------------------------------------------------------- 常量折叠（只为 runpy 路径）

class _Parents:
    def __init__(self, path: Path) -> None:
        self.path = path


class _Unresolved(Exception):
    pass


_FOLD_ERRORS = (_Unresolved, TypeError, ValueError, IndexError, OSError)  # 折叠是尽力而为，认不出就不认


def _eval(node: ast.expr, env: dict[str, object], here: Path):
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int)):
        return node.value
    if isinstance(node, ast.Name):
        if node.id == "__file__":
            return str(here)
        if node.id in env:
            return env[node.id]
        raise _Unresolved(node.id)
    if isinstance(node, ast.Attribute):
        base = _eval(node.value, env, here)
        if node.attr == "parent":
            return Path(base).parent
        if node.attr == "parents":
            return _Parents(Path(base))
        raise _Unresolved(node.attr)
    if isinstance(node, ast.Subscript):
        base = _eval(node.value, env, here)
        if isinstance(base, _Parents):
            return base.path.parents[int(_eval(node.slice, env, here))]
        raise _Unresolved("subscript")
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return Path(_eval(node.left, env, here)) / str(_eval(node.right, env, here))
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id in {"Path", "PurePath"}:
            return Path(*[_eval(arg, env, here) for arg in node.args])
        if isinstance(func, ast.Name) and func.id == "str" and node.args:
            return str(_eval(node.args[0], env, here))
        if isinstance(func, ast.Attribute):
            base = _eval(func.value, env, here)
            if func.attr == "resolve":
                return Path(base).resolve()
            if func.attr == "with_name" and node.args:
                return Path(base).with_name(str(_eval(node.args[0], env, here)))
            if func.attr == "joinpath":
                return Path(base).joinpath(*[str(_eval(arg, env, here)) for arg in node.args])
        raise _Unresolved(getattr(func, "id", getattr(func, "attr", "call")))
    raise _Unresolved(type(node).__name__)


def _module_env(tree: ast.Module, here: Path) -> dict[str, object]:
    env: dict[str, object] = {}
    for node in tree.body:
        targets = []
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        for target in targets:
            if isinstance(target, ast.Name):
                try:
                    env[target.id] = _eval(value, env, here)
                except _FOLD_ERRORS:
                    pass
    return env


def _literals(node: ast.expr | None) -> set[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _literals(node.body) | _literals(node.orelse)
    if isinstance(node, ast.BoolOp):
        found: set[str] = set()
        for value in node.values:
            found |= _literals(value)
        return found
    return set()


# ---------------------------------------------------------------- 一条文件的边

def parse(path: Path) -> tuple[ast.Module | None, str | None]:
    try:
        return ast.parse(path.read_text("utf-8-sig", errors="replace"), filename=str(path)), None
    except SyntaxError as exc:                             # 坏文件不猜，记下来
        return None, f"{type(exc).__name__}: {exc}"


def edges(tree: ast.Module, path: Path, module_only: bool = False,
          skip_static: bool = False) -> tuple[set[str], set[Path], list[tuple[int, str]]]:
    """返回 (import 的模块名, runpy 指向的文件, 每一条 import 的 (行号, 名字))。

    module_only 只看模块级语句（上游代码的惰性导入不当边用）；skip_static 跳过
    if TYPE_CHECKING: 里的导入（运行时永不执行）。
    """
    env = _module_env(tree, path)
    modname = module_of(path)
    package = modname if path.name == "__init__.py" else modname.rpartition(".")[0]
    names: set[str] = set()
    files: set[Path] = set()
    sites: list[tuple[int, str]] = []
    skip: set[ast.AST] = _def_scoped(tree) if module_only else set()
    if skip_static:
        skip |= _type_checking_scoped(tree)
    for node in ast.walk(tree):
        if node in skip:
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:                       # import a.b.c 真的导入了 a、a.b、a.b.c
                parts = alias.name.split(".")
                full = [".".join(parts[: i + 1]) for i in range(len(parts))]
                names.update(full)
                sites.extend((node.lineno, name) for name in full)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                pkg = package
                for _ in range(node.level - 1):
                    pkg = pkg.rpartition(".")[0]
                base = f"{pkg}.{base}" if base and pkg else (base or pkg)
            if not base:
                continue
            names.add(base)
            sites.append((node.lineno, base))
            for alias in node.names:
                if alias.name != "*":                      # from X import y：y 也可能是子模块
                    names.add(f"{base}.{alias.name}")
                    sites.append((node.lineno, f"{base}.{alias.name}"))
        elif isinstance(node, ast.Call):
            func = node.func
            found: set[str] = set()
            if isinstance(func, ast.Name) and func.id == "__import__" and node.args:
                found = _literals(node.args[0])
            elif isinstance(func, ast.Attribute) and func.attr == "import_module" and node.args:
                found = _literals(node.args[0])
            elif isinstance(func, ast.Attribute) and func.attr == "run_path" and node.args:
                try:
                    files.add(Path(_eval(node.args[0], env, path)))
                except _FOLD_ERRORS:
                    pass
            names |= found
            sites.extend((node.lineno, name) for name in found)
    return names, files, sites


def kivy_names(tree: ast.Module) -> list[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names if a.name.split(".")[0] in KIVY_PKGS}
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in KIVY_PKGS:
            found |= {f"{node.module}.{a.name}" for a in node.names if a.name != "*"} or {node.module}
    return sorted(found)


def loose_dynamics(tree: ast.Module) -> list[tuple[int, str]]:
    """非字面量的 __import__ / import_module：静态分析看不见，只能列为风险。"""
    rows = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        dynamic = (isinstance(func, ast.Name) and func.id == "__import__") or (
            isinstance(func, ast.Attribute) and func.attr == "import_module")
        if dynamic and node.args and not _literals(node.args[0]):
            rows.append((node.lineno, ast.unparse(node)[:120]))
    return rows


# ---------------------------------------------------------------- 闭包遍历（--actions 复用）

def _def_scoped(tree: ast.Module) -> set[ast.AST]:
    """函数/类体内的节点：惰性导入就是靠这些边显形的。"""
    inner: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            inner |= set(ast.walk(node))
    return inner


def _is_type_checking(test: ast.expr) -> bool:
    return ((isinstance(test, ast.Name) and test.id == "TYPE_CHECKING")
            or (isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"))


def _type_checking_scoped(tree: ast.Module) -> set[ast.AST]:
    """if TYPE_CHECKING: 里的导入只是给类型检查器看的，运行时一步都不执行。"""
    guarded: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and _is_type_checking(node.test):
            for child in node.body:
                guarded |= set(ast.walk(child))
    return guarded


def walk(entries: list[Path], follow_lazy=lambda path: True,
         module_only: bool = False, skip_static: bool = False) -> tuple[
        dict[Path, tuple[ast.Module | None, str | None]],
        dict[Path, str], dict[Path, tuple[Path, str] | None], dict[Path, list[tuple[int, str]]]]:
    """从 entries 做导入闭包；返回 (解析缓存, 可达文件->模块名, 父边, 导入站点)。

    follow_lazy(path) 决定这份文件的函数内导入算不算边。--actions 只跟随我们自己的代码：
    上游 Archipelago 的惰性 Kivy 导入（Utils.messagebox / CommonClient.gui_error）是
    Kivy 运行时才执行的分支，不归本项目改，也不该让「删除 kivy」的验收永远变红。
    """
    parsed: dict[Path, tuple[ast.Module | None, str | None]] = {}
    reachable: dict[Path, str] = {}
    parent: dict[Path, tuple[Path, str] | None] = {entry: None for entry in entries}
    site_map: dict[Path, list[tuple[int, str]]] = {}
    queue = list(entries)
    while queue:
        path = queue.pop(0)
        if path in reachable or not path.is_file():
            continue
        tree, error = parsed.setdefault(path, parse(path))
        reachable[path] = module_of(path)
        if tree is None:
            continue
        names, files, sites = edges(tree, path, module_only=(module_only or not follow_lazy(path)),
                                    skip_static=skip_static)
        site_map[path] = sites
        for name in sorted(names):                       # 排序：同一份代码每次跑出同一条证据链
            hit = locate(name)
            if hit and hit[0] not in parent:
                parent[hit[0]] = (path, name)
                queue.append(hit[0])
        for extra in sorted(files):
            if extra not in parent:
                parent[extra] = (path, "runpy.run_path")
                queue.append(extra)
    return parsed, reachable, parent, site_map


def chain(parent: dict[Path, tuple[Path, str] | None], path: Path) -> list[str]:
    """到该文件的最短导入链（根在前）。"""
    steps: list[str] = []
    while path in parent:
        step = parent[path]
        if step is None:
            steps.append(rel(path))
            break
        steps.append(f"{rel(path)}  <- {step[1]}")
        path = step[0]
    return list(reversed(steps))


# ---------------------------------------------------------------- 分析

def analyse() -> dict:
    parsed, reachable, parent, site_map = walk([ENTRY])

    def why(path: Path) -> list[str]:
        """到该文件的最短导入链（根在前）——「为什么它算可达」的唯一证据。"""
        return chain(parent, path)

    kivy: dict[Path, list[str]] = {}
    mentions: dict[str, list[str]] = {}
    loose: dict[str, list[tuple[int, str]]] = {}
    for path in sorted(iter_py()):
        tree, _ = parsed.setdefault(path, parse(path))
        if tree is None:
            continue
        names = kivy_names(tree)
        if names:
            kivy[path] = names
        if path in reachable:
            rows = loose_dynamics(tree)
            if rows:
                loose[rel(path)] = rows
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith(".py"):
                mentions.setdefault(Path(node.value).name, []).append(rel(path))

    # 谁把 Kivy 模块拉进来的：按 import 站点列，报告要逐条指着它们说事
    sites: list[dict] = []
    for path, rows in site_map.items():
        for line, name in rows:
            hit = locate(name)
            if hit and hit[0] in kivy and hit[0] != path:
                sites.append({"from": rel(path), "line": line, "import": name, "target": rel(hit[0])})

    unreachable = {path: names for path, names in kivy.items() if path not in reachable}
    movable: list[dict] = []
    held: list[dict] = []
    for path in sorted(unreachable):
        if not path.is_relative_to(RUNTIME) or not path.name.startswith("slay_"):
            continue                                       # 只动 Archipelago 的 slay_*.py（硬规则）
        text = path.read_text("utf-8-sig", errors="replace")
        entry = {
            "path": rel(path),
            "module": module_of(path),
            "lines": len(text.splitlines()),
            "kivy": unreachable[path],
        }
        # 被别的文件按文件名点名（install_slay.py / slay_zhcn.install_resources / 打包脚本）→ 扣留
        owners = sorted({who for who in mentions.get(path.name, []) if Path(who) != Path(rel(path))})
        if owners:
            held.append({**entry, "referenced_by": owners})
        else:
            movable.append(entry)

    return {
        "entry": rel(ENTRY),
        "roots": [rel(root) for root in ROOTS],
        "reachable": sorted(reachable.values()),
        "reachable_files": sorted(rel(path) for path in reachable),
        "kivy": [{"path": rel(path), "kivy": kivy[path], "why": why(path)} for path in sorted(kivy)],
        "unreachable_kivy": [
            {"path": rel(path), "lines": len(path.read_text("utf-8-sig", errors="replace").splitlines()),
             "kivy": unreachable[path], "slay_archipelago": path.is_relative_to(RUNTIME) and path.name.startswith("slay_")}
            for path in sorted(unreachable)
        ],
        "kivy_import_sites": sorted(sites, key=lambda row: (row["target"], row["from"], row["line"])),
        "movable": movable,
        "held_back": held,
        "unresolved_dynamic": loose,
        "parse_errors": {rel(path): error for path, (tree, error) in parsed.items() if error},
    }


# ---------------------------------------------------------------- 动作闭包（--actions）

ACTIONS_DIR = BACKEND / "slay_web" / "actions"


def owned(path: Path) -> bool:
    """本项目能改的代码：web/backend、项目根顶层模块、Archipelago 根的 slay_*.py。

    worlds/**、Utils/CommonClient/Launcher 是上游 Archipelago，不归本项目改
    （它们的惰性 Kivy 导入只在 Kivy 运行时执行）。
    """
    if path.is_relative_to(BACKEND):
        return True
    if path.parent == ROOT and path.suffix == ".py":
        return True
    return path.parent == RUNTIME and path.name.startswith("slay_")


def kivy_at_import(tree: ast.Module) -> list[str]:
    """模块导入时就会执行的 kivy/kivymd 导入（不含 if TYPE_CHECKING: 与函数体）。"""
    guarded = _type_checking_scoped(tree)
    inner = _def_scoped(tree)
    found: set[str] = set()
    for node in ast.walk(tree):
        if node in guarded or node in inner:
            continue
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names if a.name.split(".")[0] in KIVY_PKGS}
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in KIVY_PKGS:
            found |= {f"{node.module}.{a.name}" for a in node.names if a.name != "*"} or {node.module}
    return sorted(found)


def action_roots() -> list[tuple[str, Path]]:
    """从 actions/__init__.py 的 _HANDLERS 读 action -> 处理器模块（不执行项目代码）。"""
    tree = ast.parse((ACTIONS_DIR / "__init__.py").read_text("utf-8-sig"))
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "_HANDLERS"):
            rows = []
            for key, value in zip(node.value.keys, node.value.values):
                if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name):
                    rows.append((key.value, ACTIONS_DIR / f"{value.value.id}.py"))
            return rows
    raise SystemExit(f"没在 {ACTIONS_DIR / '__init__.py'} 里找到 _HANDLERS")


def actions_report() -> dict:
    rows = []
    cache: dict[Path, tuple] = {}
    for action, module in action_roots():
        if module not in cache:                       # 35 个 action 只落在 8 个模块上，每个只走一次
            parsed, reachable, parent, _ = walk([module], follow_lazy=owned, skip_static=True)
            bad = {path for path in reachable
                   if parsed[path][0] is not None
                   and (kivy_at_import(parsed[path][0]) or (owned(path) and kivy_names(parsed[path][0])))}
            first = min(bad, key=lambda p: (len(chain(parent, p)), rel(p))) if bad else None
            cache[module] = (parsed, reachable, parent, bad, first)
        parsed, reachable, parent, bad, first = cache[module]
        rows.append({
            "action": action,
            "module": rel(module),
            "kivy": len(bad),
            "kivy_modules": sorted(rel(path) for path in bad),
            "why": chain(parent, first) if first else [],
            "lazy_risk": sorted(rel(path) for path in reachable
                                if not owned(path) and parsed[path][0] and kivy_names(parsed[path][0])),
        })
    return {"rows": rows, "free": sum(1 for row in rows if not row["kivy"]), "total": len(rows)}


def show_actions(result: dict) -> None:
    print(f"[actions] 根：{rel(ACTIONS_DIR)}/*.py（{result['total']} 个 action）")
    width = max(len(row["action"]) for row in result["rows"])
    for row in result["rows"]:
        via = "  <- ".join(row["why"]) if row["why"] else "-"
        print(f"    {row['action']:<{width}}  {Path(row['module']).name:<13} kivy={row['kivy']}  {via}")
    upstream = sorted({path for row in result["rows"] for path in row["lazy_risk"]})
    if upstream:
        print("\n[不计入失败] 上游 Archipelago 里只在 Kivy 运行时执行的惰性导入："
              + ", ".join(upstream))
    bad = [row for row in result["rows"] if row["kivy"]]
    if bad:
        print(f"\n[失败] {len(bad)} 个 action 的闭包含 Kivy：")
        for row in bad:
            print(f"    {row['action']}: {', '.join(row['kivy_modules'])}")
        print(f"ACTIONS_KIVY_FREE {result['free']}/{result['total']}")
    else:
        print(f"\nACTIONS_KIVY_FREE {result['free']}/{result['total']}")


# ---------------------------------------------------------------- 清单

def show(result: dict) -> None:
    print(f"[entry] {result['entry']}（根：{', '.join(result['roots'])}）")
    print(f"\n[1] 可达模块 {len(result['reachable'])} 个")
    for name in result["reachable"]:
        print(f"    {name}")
    print(f"\n[2] 含 Kivy 导入的模块 {len(result['kivy'])} 个")
    for row in result["kivy"]:
        mark = "可达" if row["path"] in set(result["reachable_files"]) else "  "
        print(f"    {mark}  {row['path']}  ({len(row['kivy'])} 条：{', '.join(row['kivy'][:3])}{'…' if len(row['kivy']) > 3 else ''})")
    print(f"\n[3] 不可达且含 Kivy 的模块 {len(result['unreachable_kivy'])} 个")
    for row in result["unreachable_kivy"]:
        tag = "可搬" if row["slay_archipelago"] else "不动（非 Archipelago/slay_*）"
        print(f"    {row['path']}  {row['lines']} 行  [{tag}]")
    print(f"\n[把 Kivy 拉进来的 import 站点 {len(result['kivy_import_sites'])} 处"
          f"（{len({row['from'] for row in result['kivy_import_sites']})} 个文件，--json 看逐条）]")
    print(f"\n[可搬 {len(result['movable'])} 个]")
    for row in result["movable"]:
        print(f"    {row['path']}  {row['lines']} 行  {', '.join(row['kivy'])}")
    print(f"\n[扣留 {len(result['held_back'])} 个 —— 被工具脚本按文件名引用]")
    for row in result["held_back"]:
        print(f"    {row['path']}  {row['lines']} 行  <- {', '.join(row['referenced_by'])}")
    if result["unresolved_dynamic"]:
        print("\n[看不见的动态导入（可达文件里）]")
        for path, rows in result["unresolved_dynamic"].items():
            for line, snippet in rows:
                print(f"    {path}:{line}  {snippet}")
    if result["parse_errors"]:
        print("\n[解析失败]")
        for path, error in result["parse_errors"].items():
            print(f"    {path}  {error}")


# ---------------------------------------------------------------- 验证：真入口链 + guard

GUARD = r'''
import importlib.abc, importlib.machinery, os, runpy, sys

LEGACY = {legacy!r}
ENTRY = {entry!r}
REAL = sys.stdout
_PREFIX = os.path.normcase(os.path.abspath(LEGACY)) + os.sep


def check(origin):
    if origin:
        name = os.path.normcase(os.path.abspath(str(origin)))
        if name.startswith(_PREFIX):
            raise RuntimeError("LEGACY_IMPORT " + str(origin))


class Guard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        check(getattr(spec, "origin", None))
        return None


def audit(event, args):
    if event == "import" and len(args) > 1:
        check(args[1])


sys.meta_path.insert(0, Guard())
sys.addaudithook(audit)
sys.argv = [ENTRY, {missing!r}]
try:
    runpy.run_path(ENTRY, run_name="__main__")
except ModuleNotFoundError:
    raise
except BaseException as exc:
    print("[entry chain] stopped at %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
print("NO_LEGACY_IMPORTS", file=REAL)
'''

SENSITIVITY = r'''
import importlib.abc, importlib.machinery, os, sys

LEGACY = {legacy!r}
_PREFIX = os.path.normcase(os.path.abspath(LEGACY)) + os.sep


def check(origin):
    if origin:
        name = os.path.normcase(os.path.abspath(str(origin)))
        if name.startswith(_PREFIX):
            raise RuntimeError("LEGACY_IMPORT " + str(origin))


class Guard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        check(getattr(importlib.machinery.PathFinder.find_spec(fullname, path), "origin", None))
        return None


sys.meta_path.insert(0, Guard())
sys.path.insert(0, LEGACY)
try:
    __import__({stem!r})
except RuntimeError as exc:
    print("GUARD_FIRES " + str(exc))
    raise SystemExit(0)
print("GUARD_ASLEEP")
raise SystemExit(3)
'''


def _python() -> str:
    portable = ROOT / "Runtime" / "Python" / "python.exe"
    return str(portable) if portable.is_file() else sys.executable


def _run(code: str, cwd: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(RUNTIME), str(ROOT), str(BACKEND)])
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("KIVY_HOME", None)
    return subprocess.run([_python(), "-X", "utf8", "-c", code], cwd=str(cwd), env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)


def verify() -> int:
    print(f"[verify] 入口链：{_python()}")
    ok = True

    legacy_py = sorted(LEGACY.rglob("*.py")) if LEGACY.is_dir() else []
    if legacy_py:
        stem = legacy_py[0].stem                      # 拿真搬走的那个试探：guard 不许是摆设
        probe = _run(SENSITIVITY.format(legacy=str(LEGACY), stem=stem), RUNTIME)
        fires = "GUARD_FIRES" in probe.stdout
        print(f"[verify] guard 灵敏度：{'触发' if fires else '没触发！'}（把 _kivy_legacy 挂上 sys.path 后 import {stem}）")
        print("        " + (probe.stdout.strip() or (probe.stderr.strip().splitlines() or ["?"])[-1]))
        ok &= fires
    else:
        print("[verify] 还没有 _kivy_legacy/*.py，跳过灵敏度试探")

    missing = str(ROOT / "_verify_missing_run_")
    chain = _run(GUARD.format(legacy=str(LEGACY), entry=str(ENTRY), missing=missing), RUNTIME)
    frames = [line for line in chain.stdout.splitlines() if line.startswith("{")]
    print(f"[verify] 入口链退出码 {chain.returncode}，协议帧 {len(frames)} 条，guard 命中 "
          f"{'是' if 'LEGACY_IMPORT' in chain.stderr else '否'}")
    for line in (chain.stdout.splitlines() + chain.stderr.splitlines())[-6:]:
        print("        " + line)
    ok &= chain.returncode == 0
    ok &= "NO_LEGACY_IMPORTS" in chain.stdout
    ok &= "LEGACY_IMPORT" not in chain.stderr
    ok &= bool(frames)
    if ok:
        print("NO_LEGACY_IMPORTS")
    else:
        print("[FAIL] 入口链没有干净通过")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="机器可读")
    parser.add_argument("--verify", action="store_true", help="真入口链 + 导入 guard")
    parser.add_argument("--paths", action="store_true", help="对每个 Kivy 模块打印最短导入链")
    parser.add_argument("--actions", action="store_true",
                        help="以 35 个 action 的处理器模块为根，逐个算闭包里有没有 Kivy")
    args = parser.parse_args()
    if args.verify:                                    # 不跑分析：verify 只认真实导入链
        return verify()
    if args.actions:
        result = actions_report()
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=1))
        else:
            show_actions(result)
        return 0 if not any(row["kivy"] for row in result["rows"]) else 1
    result = analyse()
    if args.paths:
        for row in result["kivy"]:
            print(f"[{row['path']}]")
            for step in row["why"]:
                print("    " + step)
    elif args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        show(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
