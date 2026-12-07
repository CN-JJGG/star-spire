#!/usr/bin/env python3
"""页面门禁：Kivy 真页面 ↔ 人工清单 ↔ React 文件。

「整屏没做」被当成完成过一次，因为 acceptance.py 只数 action 接线，不看页面。
这个脚本补那一项：把 Kivy 源码里的真页面解析出来，逐页逼清单认领，再逼 React 文件存在。

Kivy 源（唯一权威，只读）解析三类真页面：
  add_client_tab('标题', ...)                        一个页签 = 一页
  slay_theme.py 的 destinations / append / insert    导航项（可见页名，删掉也算少一页）
  Popup(title=...)                                   一个弹窗 / 浮层 = 一页

判定（两条都要过）：
  1) 解析出来的每一项，docs/page-checklist.md 里必须有一行写 文件.py:行号 认领它；
  2) 清单每一行的 React 列必须写 `路径`（文件要真的在），或者明写「缺」。
例外是 EXEMPT 表登记的 文件.py:行号（上游 Archipelago 客户端的页面，不是本作 UI）：
那一行与那一页打 EXEMPT —— 不算通过也不算失败，但清单行仍要留着认领它。
任一不满足打印 PAGES_MISSING，退出 1；全过打印 PAGES_OK N/N，退出 0。

Kivy 源码不在（干净 checkout）时降级：只做第 2 条，第 1 条整段报 SKIP。

用法：
  python web/scripts/check-pages.py                 # 判定，末行 PAGES_OK / PAGES_MISSING
  python web/scripts/check-pages.py --list           # 只列不判，永远退出 0
  python web/scripts/check-pages.py --self-test      # 解析器自检（内联样本，不碰项目文件）
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path
from typing import NamedTuple

sys.dont_write_bytecode = True
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
RUNTIME = ROOT / "Runtime" / "Archipelago"
THEME = RUNTIME / "slay_theme.py"
SRC = WEB / "frontend" / "src"
CHECKLIST = WEB / "docs" / "page-checklist.md"
MISSING_WORD = "缺"

TAB, NAV, DIALOG = "tab", "nav", "dialog"
KIND_ZH = {TAB: "页签", NAV: "导航项", DIALOG: "弹窗"}

# 清单的表头行别当成页面
HEADERS = {"页面", "屏", "page", "页面/弹窗"}

# 明确豁免：不是本作 UI 的上游页面。删行会让门禁失去意义，所以键要留在清单里，判定另打 EXEMPT。
EXEMPT = {
    "kvui.py:946": "上游 Archipelago 客户端的 Hints 页签；React 没有 hint 这一路帧，也不该有这一页",
}


class Page(NamedTuple):
    kind: str
    key: str  # 文件.py:行号 —— 清单就靠它认领
    title: str


class Row(NamedTuple):
    name: str
    line: int
    kivy: str
    react: str


# ---------------------------------------------------------------- Kivy 解析


def _text(node):
    """字面量尽力取：'x' / lang('en','中') / tr('x') / 三元两支。取不到给空串。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.IfExp):
        return " / ".join(filter(None, (_text(node.body), _text(node.orelse))))
    if isinstance(node, ast.Call):
        return " · ".join(filter(None, (_text(arg) for arg in node.args[:2])))
    return ""


def _title(node):
    text = _text(node) if node is not None else ""
    if text:
        return text
    return "(无标题)" if node is None or isinstance(node, ast.Constant) else "(动态标题)"


def _call_kind(call):
    func = call.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    return {"add_client_tab": TAB, "Popup": DIALOG}.get(name)


def parse_source(text, name):
    """一个 .py 里的页签与弹窗。字符串里的假代码不算 —— 这是用 ast 而不是正则的理由。"""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [], f"{type(exc).__name__}: {exc}"
    pages = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        kind = _call_kind(node)
        if kind is None:
            continue
        if kind == TAB:
            title_node = node.args[0] if node.args else None
        else:
            title_node = next((kw.value for kw in node.keywords if kw.arg == "title"), None)
        pages.append(Page(kind, f"{name}:{node.lineno}", _title(title_node)))
    pages.sort(key=lambda page: int(page.key.rsplit(":", 1)[1]))
    return pages, None


def parse_destinations(text, name):
    """slay_theme.py 的 destinations：[(tab, lang('en','中')), ...]，含 append / insert。"""
    tree = ast.parse(text)
    pages = []

    def take(expr, line):
        if isinstance(expr, (ast.Tuple, ast.List)) and len(expr.elts) >= 2:
            caption = _text(expr.elts[1])
            if caption:
                pages.append(Page(NAV, f"{name}:{line}", caption))

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            named = any(isinstance(t, ast.Name) and t.id == "destinations" for t in node.targets)
            if named and isinstance(node.value, (ast.List, ast.Tuple)):
                for elt in node.value.elts:
                    take(elt, elt.lineno)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            base = node.func.value
            named = isinstance(base, ast.Name) and base.id == "destinations"
            if named and node.func.attr in {"append", "insert"} and node.args:
                take(node.args[-1], node.lineno)
    pages.sort(key=lambda page: int(page.key.rsplit(":", 1)[1]))
    return pages


def scan_kivy():
    """(页面清单, 解析失败的文件, Kivy 源码在不在)。"""
    if not RUNTIME.is_dir():
        return [], [], False
    pages = []
    broken = []
    for path in sorted(RUNTIME.glob("*.py")):
        found, error = parse_source(path.read_text("utf-8", errors="replace"), path.name)
        if error:
            broken.append(f"{path.name} —— {error}")
        pages.extend(found)
    if THEME.is_file():
        try:
            pages.extend(parse_destinations(THEME.read_text("utf-8", errors="replace"), THEME.name))
        except SyntaxError as exc:
            broken.append(f"{THEME.name} —— {type(exc).__name__}: {exc}")
    pages.sort(key=lambda page: (page.key.rsplit(":", 1)[0], int(page.key.rsplit(":", 1)[1])))
    return pages, broken, True


# ---------------------------------------------------------------- 清单解析

KEY_RE = re.compile(r"([A-Za-z0-9_][\w./-]*\.py):(\d+)((?:\s*[,/、]\s*\d+)*)")
TICK_RE = re.compile(r"`([^`]+)`")


def parse_checklist(text):
    """| 页面 | Kivy 出处 | React | 三列；格子里别放竖线。"""
    rows = []
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 3 or cells[0].lower() in HEADERS:
            continue
        if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell):
            continue  # |---|---| 分隔行
        rows.append(Row(cells[0], lineno, cells[1], cells[2]))
    return rows


def keys_in(cell):
    """「slay_theme.py:541,551」→ ['slay_theme.py:541', 'slay_theme.py:551']。"""
    keys = []
    for match in KEY_RE.finditer(cell):
        name, first, rest = match.group(1), match.group(2), match.group(3)
        keys.append(f"{name}:{first}")
        keys += [f"{name}:{extra}" for extra in re.findall(r"\d+", rest)]
    return keys


def exempt(row):
    """整行豁免：Kivy 出处里有 EXEMPT 的键就返回理由，不判 React 列、不计失败。"""
    return next((EXEMPT[key] for key in keys_in(row.kivy) if key in EXEMPT), "")


def resolve(relpath):
    """screens/home 这种写法依次试 home / home.tsx / home.ts / home/index.*"""
    path = SRC / relpath
    for candidate in (path, path.with_suffix(".tsx"), path.with_suffix(".ts"),
                      path / "index.tsx", path / "index.ts"):
        if candidate.is_file():
            return candidate
    return None


def judge(row):
    """这一行的失败原因；空串 = 通过。"""
    if MISSING_WORD in row.react:
        return "React 列写着「缺」"
    paths = TICK_RE.findall(row.react)
    if not paths:
        return "React 列既没有反引号路径，也没写「缺」"
    gone = [path for path in paths if resolve(path) is None]
    return "" if not gone else "React 文件不存在：" + "、".join(gone)


# ---------------------------------------------------------------- 输出


def describe(page):
    return f"{page.title}（{KIND_ZH[page.kind]}）← {page.key}"


def main():
    parser = argparse.ArgumentParser(description="Kivy 页面 ↔ 清单 ↔ React 文件")
    parser.add_argument("--list", action="store_true", help="只列 Kivy 页面与清单覆盖，不做判定")
    parser.add_argument("--self-test", action="store_true", help="解析器自检")
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    if not CHECKLIST.is_file():
        print(f"[ERROR] 找不到清单 {CHECKLIST}")
        return 1
    rows = parse_checklist(CHECKLIST.read_text("utf-8"))
    pages, broken, live = scan_kivy()
    covered = {key for row in rows for key in keys_in(row.kivy)}
    uncovered = [page for page in pages if page.key not in covered and page.key not in EXEMPT]
    skipped = {page.key for page in uncovered}
    judged = [(row, judge(row), exempt(row)) for row in rows]

    for note in broken:
        print(f"[WARN] 解析不了，页面清单可能少项：{note}")
    if live and not pages:
        print(f"[ERROR] {RUNTIME} 里一页都没解析出来，多半是解析坏了（先看上面的 WARN）")
        return 1
    if not live:
        print(f"[SKIP] Kivy 源码不在 {RUNTIME}，只校验清单里的 React 文件")

    if args.list:
        print()
        print(f"Kivy 页面 {len(pages)} 个：")
        for page in pages:
            mark = ("豁免" if page.key in EXEMPT
                    else "未进清单" if page.key in skipped else "已认领")
            print(f"  [{mark}] {KIND_ZH[page.kind]:3} {page.key:28} {page.title}")
        print()
        print(f"清单 {len(rows)} 行：")
        for row, reason, note in judged:
            mark, why = ("EXEMPT", note) if note else ("PASS" if not reason else "FAIL", reason)
            print(f"  [{mark}] 第 {row.line} 行 {row.name}" + ("" if not why else f" —— {why}"))
        return 0

    failed = len(uncovered) + sum(1 for _, reason, note in judged if reason and not note)
    total = len(rows) + len(uncovered)
    for row, _, note in judged:
        if note:
            print(f"  [EXEMPT] 第 {row.line} 行 {row.name} ← {row.kivy} —— {note}")
    if not failed:
        print(f"页面清单：Kivy {len(pages)} 页 / 清单 {len(rows)} 行 / React "
              f"{sum(len(TICK_RE.findall(row.react)) for row in rows)} 个文件都在")
        print(f"PAGES_OK {total}/{total}")
        return 0

    for page in uncovered:
        print(f"  未进清单  {describe(page)}  —— 清单里没有一行写 {page.key}")
    for row, reason, note in judged:
        if reason and not note:
            print(f"  {reason}  {row.name} ← {row.kivy or '（没写出处）'}（清单第 {row.line} 行）")
    print(f"PAGES_MISSING {failed}/{total}")
    return 1


# ---------------------------------------------------------------- 自检


SAMPLE = """
def build(manager):
    tab = manager.add_client_tab('Slay Home', home)
    destinations=[(tab, lang('Main Menu','主菜单')),(other, lang('Journey Setup','旅程设置'))]
    destinations.append((log_tab, lang('Console & Run Log','控制台与运行日志')))
    pop = Popup(title=lang('Update History','更新日志'), content=body, size_hint=(.78,.78))
    Popup(title='', content=root).open()
    Popup(title=tr(item_name), content=body).open()
    panel = "self.add_client_tab('Fake in a string', x)"
"""


def self_test():
    pages, error = parse_source(SAMPLE, "slay_theme.py")
    assert error is None, error
    found = [(page.kind, page.key, page.title) for page in pages]
    assert found == [
        (TAB, "slay_theme.py:3", "Slay Home"),
        (DIALOG, "slay_theme.py:6", "Update History · 更新日志"),
        (DIALOG, "slay_theme.py:7", "(无标题)"),
        (DIALOG, "slay_theme.py:8", "(动态标题)"),
    ], found
    nav = parse_destinations(SAMPLE, "slay_theme.py")
    assert [page.title for page in nav] == [
        "Main Menu · 主菜单", "Journey Setup · 旅程设置", "Console & Run Log · 控制台与运行日志",
    ], nav
    assert keys_in("`slay_theme.py:541` 主菜单 · `slay_theme.py:551,552`") == [
        "slay_theme.py:541", "slay_theme.py:551", "slay_theme.py:552",
    ]
    table = """
| 页面 | Kivy 出处 | React |
|---|---|---|
| 主菜单 | `slay_theme.py:541` | `screens/home/index.tsx` |
| 更新日志 | `slay_home.py:54` | 缺 |
"""
    rows = parse_checklist(table)
    assert [row.name for row in rows] == ["主菜单", "更新日志"], rows
    assert keys_in(rows[0].kivy) == ["slay_theme.py:541"]
    assert judge(rows[0]) == "" and judge(rows[1]) == "React 列写着「缺」"
    assert exempt(Row("Hints 页签", 1, "`kvui.py:946`", "缺")) == EXEMPT["kvui.py:946"]
    assert exempt(rows[0]) == ""
    print("SELF-TEST OK（4 个页签/弹窗、3 个导航项、2 行表格、1 条豁免都解析对）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
