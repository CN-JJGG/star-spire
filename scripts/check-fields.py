#!/usr/bin/env python3
"""帧字段契约检查：前端读的字段，后端真的发吗？

check-protocol.py 只对"动作名 / 事件名"，这一份补它查不到的深层不匹配：
- 后端：解析 runtime/ 里每个 emit(...) 的关键字参数名，按事件名归档；
  emit("facility", **facility.snapshot(), running=...) 这类会追进 snapshot() 的返回 dict。
- 前端：解析 apps/web/src/screens/**/*.tsx 里对帧变量的字段读取
  （useLatest("route") / : RouteFrame / as RouteFrame 绑定出来的变量）。
- FAIL：前端读了某帧上不存在的字段（拼错或臆造）→ 退出码 1。
- WARN：后端发了、前端没读（还没移植，正常）。
- INFO：某帧字段集解析不完整（** 或动态构造），不假装通过，也写进 docs/PARITY-FIELDS.md。

输入只在仓库内：runtime/*.py（随客户端交付的协议真源）+ runtime/Runtime/Archipelago/*.py
（session.py 内 __import__ 的模块）。../基线源代码 是移植时的历史参照，不再被读取。
协议真源缺失就是 FAIL（退出码 1），不再静默 SKIP 冒充通过。
--write 生成 docs/PARITY-FIELDS.md；--self-test 跑解析器自检。
"""

from __future__ import annotations

import argparse
import ast
import textwrap
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "apps" / "web" / "src"
ARCH = ROOT / "runtime"
# runtime/ 根是 session.py 等配对外壳；Runtime/Archipelago 是它 __import__ 的模块
# （slay_mengsk_statecraft / slay_mission_briefing / slay_events …）
PY_ROOTS = (ARCH, ARCH / "Runtime" / "Archipelago")
DOC = ROOT / "docs" / "PARITY-FIELDS.md"

# 传输层自己加的字段，不属于任何帧的契约
TRANSPORT = {"event", "seq"}

# PORT-CONTRACT `5：屏幕目录 → 它该读的帧。只用于覆盖度报告（"这一屏还没读帧"），
# 字段归属看的是 tsx 里变量绑到哪个帧，不是目录名。
SCREEN_FRAMES: dict[str, tuple[str, ...]] = {
    "home": ("route", "launch", "notice"),
    "setup": ("launch", "notice", "error"),
    "route": ("route",),
    "story": ("briefing", "choices", "event_detail", "notice"),
    "shop": ("shop", "developer_shop", "notice"),
    "inventory": ("inventory",),
    "facility": ("facility",),
    "mengsk": ("mengsk_fiscal", "mengsk_policy"),
    "primal": ("primal", "primal_error"),
    "saves": ("save_prompt", "notice"),
    "console": ("console", "effects"),
}

# 组件上不该被当成"帧字段"的成员
NOT_FIELD = {"event", "seq", "length"}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------- #
# 文本工具：按括号 / 引号切参数
# --------------------------------------------------------------------------- #

def call_inner(text: str, open_idx: int) -> str | None:
    """text[open_idx] 是 ( 或 {，返回配对括号里的内容。"""
    opener = text[open_idx]
    closer = {"(": ")", "{": "}", "[": "]"}[opener]
    depth, quote, i = 0, None, open_idx
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
        i += 1
    return None


def split_top(text: str) -> list[str]:
    """按顶层逗号切分（忽略括号与字符串里的逗号）。"""
    out: list[str] = []
    depth, quote, buf, i = 0, None, [], 0
    while i < len(text):
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < len(text):
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


def first_branch(rhs: str) -> str:
    """rhs = "rewards.snapshot() if not running() else None" → 只留条件为真的那支。"""
    depth, quote = 0, None
    for i, ch in enumerate(rhs):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and rhs.startswith(" if ", i):
            return rhs[:i].strip()
    return rhs.strip()


# --------------------------------------------------------------------------- #
# 基线 Python：emit(...) → 每帧的字段集
# --------------------------------------------------------------------------- #

class Fields:
    """某帧的字段集。complete=False 表示解析器不敢断言"没解析到的就是不存在"。"""

    def __init__(self) -> None:
        self.names: set[str] = set()
        self.complete = True
        self.sources: list[str] = []
        self.notes: list[str] = []


class PyIndex:
    def __init__(self, roots: tuple[Path, ...]) -> None:
        self.files = [p for r in roots if r.exists() for p in sorted(r.glob("*.py"))]
        self.text = {p: read(p) for p in self.files}
        self.by_stem = {p.stem: p for p in self.files}
        self._cache: dict[tuple, tuple[set[str] | None, bool, str]] = {}

    def _block(self, path: Path, start: int, indent: int) -> str:
        lines = self.text[path].splitlines()
        block = [lines[start]]
        for line in lines[start + 1 :]:
            if line.strip() and indent_of(line) <= indent:
                break
            block.append(line)
        return "\n".join(block)

    def function_block(self, name: str, path: Path | None = None) -> str | None:
        for p in ([path] if path else self.files):
            for m in re.finditer(r"(?m)^([ \t]*)def " + re.escape(name) + r"\(", self.text[p]):
                return self._block(p, self.text[p][: m.start()].count("\n"), len(m.group(1)))
        return None

    def method_block(self, cls: str, method: str) -> str | None:
        for p in self.files:
            text = self.text[p]
            cm = re.search(r"(?m)^([ \t]*)class " + re.escape(cls) + r"\b", text)
            if not cm:
                continue
            class_line = text[: cm.start()].count("\n")
            class_block = self._block(p, class_line, len(cm.group(1)))
            fm = re.search(r"(?m)^([ \t]*)def " + re.escape(method) + r"\(", class_block)
            if not fm:
                continue
            return self._block(p, class_line + class_block[: fm.start()].count("\n"), len(fm.group(1)))
        return None

    # -- 表达式 → 键集 ----------------------------------------------------- #
    def expr(self, text: str, pos: int, scope: str, depth: int) -> tuple[set[str] | None, bool, str]:
        rest = text[pos:].lstrip()
        if rest.startswith("dict("):
            inner = call_inner(rest, 4)
            if inner is None:
                return None, False, "dict( 未闭合"
            return self.literal(inner, scope, depth)
        if rest.startswith("{"):
            inner = call_inner(rest, 0)
            if inner is None:
                return None, False, "{ 未闭合"
            # {key: model[key] for key in ("credits", …)}：键集是展开后的固定名字，完整
            comp = re.match(r"""\s*(["']?[\w]+["']?)\s*:\s*[\w.\[\]"]+\s+for\s+\w+\s+in\s*""", inner)
            if comp and comp.group(1).strip("\"'") in ("key", "k", "name"):
                tail = inner[comp.end() :]
                tup = call_inner(tail, 0) if tail.startswith("(") else None
                if tup is not None:
                    return set(re.findall(r"""["'](\w+)["']""", tup)), True, ""
            return self.literal(inner, scope, depth)
        line = rest.split("\n", 1)[0].strip()
        if not line:
            return None, False, "空表达式"
        return self.resolve(line, scope, depth)

    def literal(self, inner: str, scope: str, depth: int) -> tuple[set[str] | None, bool, str]:
        keys: set[str] = set()
        complete = True
        for item in split_top(inner):
            if item.startswith("**"):
                names, ok, _ = self.resolve(item[2:].strip(), scope, depth)
                if names is None:
                    complete = False
                else:
                    keys |= names
                    complete &= ok
                continue
            m = re.match(r"""([A-Za-z_]\w*)\s*=""", item) or re.match(r"""["']([^"']+)["']\s*:""", item)
            if m:
                keys.add(m.group(1))
            else:
                complete = False
        return keys, complete, ""

    def resolve(self, expr: str, scope: str, depth: int) -> tuple[set[str] | None, bool, str]:
        if depth > 4:
            return None, False, f"解析过深：{expr[:40]}"
        e = expr.strip()
        if not e:
            return None, False, "空表达式"
        if e.startswith("dict(") or e.startswith("{"):
            inner = call_inner(e, 4 if e.startswith("dict(") else 0)
            return self.literal(inner, scope, depth) if inner is not None else (None, False, "括号未闭合")
        m = re.fullmatch(r"([A-Za-z_]\w*)\.([A-Za-z_]\w*)\((.*)\)", e, re.S)
        if m:
            owner, func = m.group(1), m.group(2)
            p = self.by_stem.get(owner)
            if p is not None:
                return self.function_fields(func, p, depth)
            # owner 是变量：__import__("x") 或 ClassName(...)
            for pos, rhs in self._assignments(owner, scope):
                im = re.search(r"""__import__\(\s*["'](\w+)["']""", rhs)
                if im and im.group(1) in self.by_stem:
                    result = self.function_fields(func, self.by_stem[im.group(1)], depth)
                    if result[0] is not None:
                        return result
                    continue
                cm = re.match(r"([A-Za-z_]\w*)\s*\(", rhs)
                if cm:
                    block = self.method_block(cm.group(1), func)
                    if block is not None:
                        result = self.block_fields(block, depth)
                        if result[0] is not None:
                            return result
            return None, False, f"{e[:48]} 找不到定义（{owner} 不是本仓库模块，也不是已知变量）"
        m = re.fullmatch(r"([A-Za-z_]\w*)\((.*)\)", e, re.S)
        if m:
            return self.function_fields(m.group(1), None, depth)
        if re.fullmatch(r"[A-Za-z_]\w*", e):
            for pos, rhs in self._assignments(e, scope):
                names, ok, _ = self.expr(scope, pos, scope, depth + 1)
                if names is None:
                    names, ok, _ = self.resolve(rhs, scope, depth + 1)  # "a() if c else None"
                if names is not None:
                    return names, ok, ""
            return None, False, f"变量 {e} 在本文件里找不到可解析的赋值"
        return None, False, f"无法解析 {e[:40]!r}"

    def _assignments(self, name: str, scope: str) -> list[tuple[int, str]]:
        pattern = r"(?m)^[ \t]*" + re.escape(name) + r"\s*=(?!=)\s*(.+)$"
        return [(m.end(1) - len(m.group(1)), first_branch(m.group(1))) for m in re.finditer(pattern, scope)]

    def function_fields(self, name: str, path: Path | None, depth: int) -> tuple[set[str] | None, bool, str]:
        key = ("fn", name, str(path))
        if key in self._cache:
            return self._cache[key]
        block = self.function_block(name, path)
        if block is None:
            return None, False, f"找不到 def {name}()"
        result = self.block_fields(block, depth)
        if result[0] is not None:
            self._cache[key] = result
        return result

    def block_fields(self, block: str, depth: int) -> tuple[set[str] | None, bool, str]:
        lines = block.splitlines()
        offsets, off = [], 0
        for line in lines:
            offsets.append(off)
            off += len(line) + 1
        # 条件字段：`if key.startswith("item:"): return dict(..., **item_visuals(s,name))` 与函数末尾
        # 的 return 是同一帧的不同分支，各分支带的键都算这帧的字段（判别联合就是这么发的）。
        # Include returns inside if/else branches, excluding nested functions.
        body = ast.parse(textwrap.dedent(block)).body[0]
        returns = set()

        def collect(node):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                return
            if isinstance(node, ast.Return):
                returns.add(node.lineno)
            for child in ast.iter_child_nodes(node):
                collect(child)

        for stmt in body.body:
            collect(stmt)
        keys: set[str] = set()
        complete = True
        saw_return = False
        for lineno, (line, line_pos) in enumerate(zip(lines, offsets), 1):
            m = re.match(r"^([ \t]*)return\b", line)
            if not m or lineno not in returns:
                continue
            saw_return = True
            vm = re.match(r"^[ \t]*return\s+([A-Za-z_]\w*)\s*$", line)
            if vm:
                var = vm.group(1)
                hit = False
                for pos, _rhs in self._assignments(var, block):
                    names, ok, _ = self.expr(block, pos, block, depth + 1)
                    if names is None:
                        continue
                    hit = True
                    keys |= names
                    complete &= ok
                    break
                if not hit:
                    complete = False
                for sm in re.finditer(
                    r"""(?m)^[ \t]*""" + re.escape(var) + r"""\[\s*["'](\w+)["']\s*\]\s*=""", block
                ):
                    keys.add(sm.group(1))
                for um in re.finditer(r"(?m)^[ \t]*" + re.escape(var) + r"\.update\(", block):
                    inner = call_inner(block, block.index("(", um.end() - 1))
                    if inner is None:
                        complete = False
                        continue
                    names, ok, _ = self.literal(inner, block, depth + 1)
                    if names is None:
                        complete = False
                    else:
                        keys |= names
                        complete &= ok
                continue
            names, ok, _ = self.expr(block, line_pos + m.end(), block, depth + 1)
            if names is None:
                complete = False
            else:
                keys |= names
                complete &= ok
        if not saw_return:
            return None, False, "函数里没有顶层 return"
        if not keys:
            return None, False, "return 的不是可解析的 dict"
        return keys, complete, ""


def events_of(session_text: str, call_args: list[str]) -> set[str]:
    """emit 的第一个参数 → 事件名（target_event 这种变量也要解出来）。"""
    if not call_args:
        return set()
    first = call_args[0]
    m = re.fullmatch(r"""["']([a-z_]+)["']""", first)
    if m:
        return {m.group(1)}
    if re.fullmatch(r"[A-Za-z_]\w*", first):
        found: set[str] = set()
        for a, b in re.findall(
            re.escape(first) + r"""\s*=\s*"([a-z_]+)"\s*if[^\n]*?else\s*"([a-z_]+)\"""", session_text
        ):
            found |= {a, b}
        return found
    return set()


def emit_units(text: str) -> list[str]:
    """session.py 本身 + 它内部调用、自身也发帧的局部函数。

    基线有些帧是在局部 helper 里发的（emit_event_scene(record)，session.py:712-738）；
    只扫顶层 emit 会漏掉那些 choices 字段。helper 只在真被调用时才收进来。
    """
    units = [text]
    for fm in re.finditer(r"(?m)^([ \t]*)def (\w+)\(", text):
        block = index_block(text, fm.start(), len(fm.group(1)))
        if not re.search(r"(?<![\w.])emit\s*\(", block):
            continue
        if len(re.findall(r"\b" + re.escape(fm.group(2)) + r"\s*\(", text)) <= 1:
            continue  # 只有定义，没有调用
        units.append(block)
    return units


def index_block(text: str, start: int, indent: int) -> str:
    lines = text[start:].splitlines()
    block = [lines[0]]
    for line in lines[1:]:
        if line.strip() and indent_of(line) <= indent:
            break
        block.append(line)
    return "\n".join(block)


def parse_emits(index: PyIndex, session: Path) -> dict[str, Fields]:
    text = index.text[session]
    frames: dict[str, Fields] = {}
    hits = [(unit, m) for unit in emit_units(text) for m in re.finditer(r"(?<![\w.])emit\s*\(", unit)]
    for text, m in hits:
        inner = call_inner(text, text.index("(", m.start()))
        if inner is None:
            continue
        if re.fullmatch(r"[ \t]*def\s+", text[text.rfind("\n", 0, m.start()) + 1 : m.start()]):
            continue  # emit 自己的定义，不是发帧
        args = split_top(inner)
        events = events_of(text, args)
        if not events:
            continue
        for arg in args[1:]:
            if arg.startswith("**"):
                expr = arg[2:].strip()
                names, ok, why = index.resolve(expr, text, 0)
                if names is None:
                    ok = False
                    why = why or expr
                for event in events:
                    field = frames.setdefault(event, Fields())
                    if names:
                        field.names |= names
                    field.complete &= ok
                    if expr not in field.sources:
                        field.sources.append(expr)
                    if why and why not in field.notes:
                        field.notes.append(f"{expr}：{why}")
                continue
            km = re.match(r"([A-Za-z_]\w*)\s*=", arg)
            if km:
                for event in events:
                    frames.setdefault(event, Fields()).names.add(km.group(1))
    for field in frames.values():
        field.names -= TRANSPORT
        if not field.names:
            field.complete = False
            field.notes.append("没有任何关键字字段")
    return frames


# --------------------------------------------------------------------------- #
# 前端 TS：谁在哪个屏幕读了哪个帧的哪个字段
# --------------------------------------------------------------------------- #

def strip_ts_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)//.*$", "", text)


def frame_events_by_type(frames_ts: Path) -> dict[str, tuple[str, ...]]:
    """protocol/frames.ts：export interface RouteFrame extends FrameBase { event: "route"; … }

    帧类型可以靠 TS 继承拿 event：`interface ChoicesBase extends FrameBase { event: "choices" }`
    + `interface RewardChoicesFrame extends ChoicesBase { command: "reward" }`。
    所以接口的 event 要沿着 extends 链找，不能只看自己那一层（否则判别联合成员全被漏掉）。
    """
    if not frames_ts.exists():
        return {}
    text = strip_ts_comments(read(frames_ts))
    # 名字 → (extends 的父接口, 自己声明的事件)
    decls: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
    # ChoicesBase 这类中间层没有 export 前缀，但继承链要经过它，所以不能只认 export 的
    for m in re.finditer(r"\binterface (\w+)([^{}]*)\{", text):
        body = call_inner(text, m.end() - 1) or ""
        header = m.group(2)
        parents = tuple(re.findall(r"[A-Za-z_]\w*", header.split("extends", 1)[1])) if "extends" in header else ()
        em = re.search(r"\bevent\s*:\s*([^;]+);", body)
        own = tuple(sorted(set(re.findall(r"""["']([a-z_]+)["']""", em.group(1))))) if em else ()
        decls[m.group(1)] = (parents, own)

    resolved: dict[str, tuple[str, ...]] = {}

    def events_of(name: str, seen: frozenset[str] = frozenset()) -> tuple[str, ...]:
        if name in resolved:
            return resolved[name]
        if name not in decls or name in seen:
            return ()
        parents, own = decls[name]
        names = own
        if not names:
            found: list[str] = []
            for parent in parents:
                found += [e for e in events_of(parent, seen | {name}) if e not in found]
            names = tuple(sorted(found))
        resolved[name] = names
        return names

    out: dict[str, tuple[str, ...]] = {}
    for name in decls:
        if name in ("GenericFrame", "UnknownFrame", "FrameBase"):
            continue
        names = events_of(name)
        if names:
            out[name] = names
    # 判别联合（`export type ChoicesFrame = RewardChoicesFrame | …`）：自己不带 event，取成员并集
    for name, union in re.findall(r"export type (\w+Frame)\s*=\s*([\w\s|]+);", text):
        parts = re.findall(r"\w+", union)
        if parts and all(part in out for part in parts):
            out[name] = tuple(sorted({event for part in parts for event in out[part]}))
    return out


def scope_ranges(text: str) -> list[tuple[int, int]]:
    """文件里每个函数 / 箭头组件的 [起, 止] 区间，用来给同名变量分作用域。"""
    ranges: list[tuple[int, int]] = []
    for m in re.finditer(r"(?:export\s+)?(?:default\s+)?function\s+\w+\s*\(", text):
        params = call_inner(text, m.end() - 1)
        if params is None:
            continue
        brace = text.find("{", m.end() + len(params))
        if brace < 0:
            continue
        body = call_inner(text, brace)
        if body is not None:
            ranges.append((m.start(), brace + len(body) + 1))
    for m in re.finditer(r"(?:const|let)\s+\w+\s*=\s*(?:\([^)]*\)|\w+)\s*(?::[^=]+)?=>\s*\{", text):
        brace = m.end() - 1
        body = call_inner(text, brace)
        if body is not None:
            ranges.append((m.start(), brace + len(body) + 1))
    return ranges


def ts_reads(
    text: str,
    type_events: dict[str, tuple[str, ...]],
    local_types: dict[str, tuple[str, ...]] | None = None,
) -> list[tuple[str, str, int]]:
    """返回 [(事件, 字段, 行号)]。只认绑到帧上的变量，不认裸对象。"""
    local_types = local_types or {}
    text = strip_ts_comments(text)
    # 同一个文件里多个组件都可能用 frame 这个名字（story 的四个子组件就是），
    # 所以绑定按"所在函数块"分开 —— 否则 frame 会被并成 {briefing, choices, event_detail}。
    ranges = scope_ranges(text)

    def scope_of(pos: int) -> int:
        best, best_start = -1, -1
        for index, (start, _end) in enumerate(ranges):
            if start <= pos and best_start < start <= _end:
                best, best_start = index, start
        return best

    bindings: dict[tuple[int, str], set[str]] = {}

    def bind(ident: str, events: tuple[str, ...] | set[str], pos: int) -> None:
        bindings.setdefault((scope_of(pos), ident), set()).update(events)

    def events_at(ident: str, pos: int) -> set[str]:
        scope = scope_of(pos)
        return bindings.get((scope, ident)) or bindings.get((-1, ident)) or set()

    # const route = useLatest("route") / asObj(useLatest("mengsk_fiscal"))
    for m in re.finditer(
        r"""(?:const|let|var)\s+(\w+)\s*=\s*[^;\n]*?\b(?:useLatest|latest)(?:<[^>]*>)?\(\s*["']([a-z_]+)["']""",
        text,
    ):
        bind(m.group(1), (m.group(2),), m.start())
    # const route = useFrames().latest.route / .latest["route"]
    for m in re.finditer(
        r"""(?:const|let|var)\s+(\w+)\s*=\s*[^;=]*?\.latest(?:\[["']([a-z_]+)["']\]|\.([a-z_]+))""",
        text,
    ):
        bind(m.group(1), (m.group(2) or m.group(3),), m.start())
    # 形参 / 断言带帧类型：frame: RouteFrame、x as FacilityView（本地类型见 local_type_events）
    for m in re.finditer(r"\b(\w+)\s*:\s*(\w+)\b", text):
        events = type_events.get(m.group(2)) or local_types.get(m.group(2))
        if events:
            bind(m.group(1), events, m.start())
    for m in re.finditer(r"\b(\w+)\s+as\s+(\w+)\b", text):
        events = type_events.get(m.group(2)) or local_types.get(m.group(2))
        if events:
            bind(m.group(1), events, m.start())
    # const frame = route as RouteFrame / (x ?? null) as unknown as FacilityView
    for m in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*(?:[^;\n]*?\bas\s+)+(\w+)\b", text):
        events = type_events.get(m.group(2)) or local_types.get(m.group(2))
        if events:
            bind(m.group(1), events, m.start())

    reads: list[tuple[str, str, int]] = []
    seen: set[tuple[str, str, int]] = set()

    def add(event: str, field: str, pos: int) -> None:
        if field in NOT_FIELD:
            return
        line = text.count("\n", 0, pos) + 1
        key = (event, field, line)
        if key not in seen:
            seen.add(key)
            reads.append((event, field, line))

    for scope, ident in list(bindings):
        lo, hi = (0, len(text) - 1) if scope < 0 else ranges[scope]
        chunk = text[lo : hi + 1]
        for pattern in (
            r"\b" + re.escape(ident) + r"\s*(?:\?|!)?\s*\.\s*([A-Za-z_]\w*)",
            r"\b" + re.escape(ident) + r"""\s*\??\s*\[\s*["'](\w+)["']\s*\]""",
        ):
            for m in re.finditer(pattern, chunk):
                for event in events_at(ident, lo + m.start()):
                    add(event, m.group(1), lo + m.start())
        # 取值函数：num(frame, "credits") / str(frame, "commander") / field(msg, "title")
        for m in re.finditer(
            r"\b(?:str|num|bool|obj|arr|rows|has|[Ff]ield)\(\s*" + re.escape(ident) + r"""\s*,\s*["'](\w+)["']""",
            chunk,
        ):
            for event in events_at(ident, lo + m.start()):
                add(event, m.group(1), lo + m.start())
        for m in re.finditer(r"(?:const|let|var)\s*\{([^}]*)\}\s*=\s*" + re.escape(ident) + r"\b", chunk):
            for part in split_top(m.group(1)):
                name = part.split(":")[0].split("=")[0].strip()
                if re.fullmatch(r"[A-Za-z_]\w*", name):
                    for event in events_at(ident, lo + m.start()):
                        add(event, name, lo + m.start())
    return reads


def local_type_events(text: str, protocol: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    """屏幕里自己声明的帧类型 → 事件。

    认两种写法（协议类型没覆盖到 shop/facility/primal 等帧，屏幕只能就地声明）：
      interface FacilityView { event: "facility"; … }
      type X = ChoicesFrame;（别名到 protocol/frames.ts 的类型）
    声明里既没有 event 字面量也不是 protocol 类型的，不建立绑定，以免误报。
    """
    out: dict[str, tuple[str, ...]] = {}
    for m in re.finditer(r"(?m)^\s*(?:export\s+)?(?:interface|type)\s+(\w+)\b", text):
        name = m.group(1)
        # `GenomeProps { state: PrimalFrame; unit: Unit; tab: … }` 是组件参数包，不是帧：
        # 它只是「提到」PrimalFrame，把它当帧就会把 props.tab / props.unit 误读成帧字段。
        # 参数里真正的帧（state: PrimalFrame）由下面 ts_reads 的 `x: XFrame` 绑定照常认。
        if re.search(r"(Props|Args)$", name):
            continue
        rest = text[m.end() :]
        body = call_inner(rest, rest.index("{")) if "{" in rest[:200] else rest[:300]
        em = re.search(r"""\bevent\s*:\s*["']([a-z_]+)["']""", body or "")
        if em:
            out[name] = (em.group(1),)
            continue
        if name.endswith("Props") and rest.lstrip().startswith("{"):
            continue
        for tname, events in protocol.items():
            if re.search(r"\b" + re.escape(tname) + r"\b", body or ""):
                out[name] = events
                break
        if name in out:
            continue
        # 声明里没写 event（FacilityView 就是这样），靠类型名认：
        # 名字以帧名前缀开头（FacilityView / Facility… → facility），或前缀是唯一候选
        stem = re.sub(r"(Frame|View|Snapshot|Payload|Props|X)$", "", name).lower()
        exact = [e for e in protocol if stem and e.startswith(stem)]
        unique = [e for e in protocol if stem.startswith(e) and sum(o.startswith(e) for o in protocol) == 1]
        if stem and len(exact) == 1:
            out[name] = protocol[exact[0]]
        elif len(unique) == 1:
            out[name] = protocol[unique[0]]
    return out


def scan_screens(
    type_events: dict[str, tuple[str, ...]], known_events: set[str]
) -> tuple[dict[str, dict[str, list[str]]], dict[str, set[str]], list[str]]:
    """返回 (事件→字段→读取位置, 屏幕→读到的事件, 覆盖度提示)。"""
    readers: dict[str, dict[str, list[str]]] = {}
    screen_seen: dict[str, set[str]] = {}
    notes: list[str] = []
    screens = WEB / "screens"
    if not screens.exists():
        return readers, screen_seen, [f"找不到前端屏幕目录：{screens}"]
    # screens 是主战场；ui/ 也扫（notice / console 这类帧由控件层消费），fixtures 与测试不扫
    for path in sorted(WEB.rglob("*.tsx")):
        if "fixtures" in path.parts or path.name.endswith(".test.tsx"):
            continue
        rel = path.relative_to(ROOT).as_posix()
        text = read(path)
        screen = path.relative_to(screens).parts[0] if screens in path.parents else "ui"
        local = local_type_events(text, type_events)
        reads = ts_reads(text, type_events, local)
        screen_seen.setdefault(screen, set())
        for event, field, line in reads:
            screen_seen[screen].add(event)
            readers.setdefault(event, {}).setdefault(field, []).append(f"{rel}:{line}")
        if not reads and "占位" not in text and re.search(r"useFrames|useLatest|\.latest|\wFrame\b", text):
            notes.append(f"{rel} 提到帧但没检出字段读取（本脚本可能不认识这种写法）")
    for screen, frames in SCREEN_FRAMES.items():
        if screen in screen_seen and not (screen_seen[screen] & set(frames)):
            notes.append(f"screens/{screen} 还没读它该读的帧（{'/'.join(frames)}）")
    return readers, screen_seen, notes


# --------------------------------------------------------------------------- #
# 报告 / 文档
# --------------------------------------------------------------------------- #

def classify(frames: dict[str, Fields], readers: dict[str, dict[str, list[str]]]) -> tuple[list[str], list[str]]:
    """FAIL = 字段真的不存在；字段集不完整的帧只进 uncertain，不下结论。"""
    fails: list[str] = []
    uncertain: list[str] = []
    for event in sorted(readers):
        field = frames.get(event)
        for name, places in sorted(readers[event].items()):
            where = ", ".join(sorted(set(places))[:3])
            if field is None:
                uncertain.append(f"{event}.{name}（后端没解析出这帧）（{where}）")
            elif name in field.names:
                continue
            elif field.complete:
                fails.append(f"{event}.{name} 不存在（{where}）")
            else:
                uncertain.append(f"{event}.{name}（该帧字段集不完整，无法判定）（{where}）")
    return fails, uncertain


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="帧字段契约检查")
    ap.add_argument("--write", action="store_true", help="生成 docs/PARITY-FIELDS.md")
    ap.add_argument("--self-test", action="store_true", help="只跑解析器自检")
    ns = ap.parse_args(argv)

    if ns.self_test:
        return self_test()

    session = ARCH / "session.py"
    if not session.exists():
        print(f"FAIL  找不到协议真源：{session.relative_to(ROOT).as_posix()}")
        return 1
    if not WEB.exists():
        print(f"FAIL  找不到前端源码：{WEB.relative_to(ROOT).as_posix()}")
        return 1

    frames = parse_emits(PyIndex(PY_ROOTS), session)
    readers, screen_seen, notes = scan_screens(
        frame_events_by_type(WEB / "protocol" / "frames.ts"), set(frames)
    )
    read_pairs = {(event, field) for event, row in readers.items() for field in row}
    read_sites = sum(len(p) for row in readers.values() for p in row.values())
    unread = {event: sorted(field.names - set(readers.get(event, {}))) for event, field in frames.items()}
    unread_count = sum(len(v) for v in unread.values())

    fails, uncertain = classify(frames, readers)

    tag = "FAIL" if fails else "OK  "
    print(f"{tag}  前端读的字段后端都发（{len(read_pairs)} 个字段 / {read_sites} 处读取）")
    for line in fails:
        print(f"        {line}")

    tag = "WARN" if unread_count else "OK  "
    print(f"{tag}  后端发了前端还没读（{unread_count} 个字段 / {len(frames)} 帧）")
    for event in sorted(unread):
        if unread[event]:
            print(f"        {event}: {', '.join(unread[event])}")

    partial = sorted(e for e, f in frames.items() if not f.complete or not f.names)
    info_lines = [
        f"{e}：字段集不完整（{'；'.join(frames[e].notes) or '用了 ** 或动态构造'}）" for e in partial
    ]
    info_lines += uncertain + notes
    print(f"INFO  要人看一眼（{len(info_lines)}）")
    for line in info_lines:
        print(f"        {line}")

    if not readers:
        print("INFO  一条帧字段读取都没检出 —— 屏幕可能还是占位；这一刻给不出字段对不对的结论。")

    if ns.write:
        write_doc(frames, readers, fails, uncertain, notes)
        print(f"WROTE {DOC.relative_to(ROOT).as_posix()}")

    return 1 if fails else 0


def write_doc(frames, readers, fails, uncertain, notes) -> None:
    out: list[str] = [
        "# 帧字段对照（PARITY-FIELDS）",
        "",
        "> 由 `python scripts/check-fields.py --write` 自动生成，手工修改会在下次生成时丢失。",
        "> 后端字段来自 `runtime/*.py` 里每个 `emit(...)` 的关键字参数",
        "> （`**snapshot()` 会追进对应模块的返回 dict）；前端读取来自",
        "> `apps/web/src/**/*.tsx`（screens 与 ui，跳过 fixtures/测试）里绑到帧上的变量（PORT-CONTRACT 第 5 节）。",
        "",
        "字段集**不完整**的帧不足以断定「字段不存在」，下表如实标注；",
        "这类帧在 check-fields.py 里只报 INFO，不会误判 FAIL。",
        "",
        "## 汇总",
        "",
        "| 帧 | 字段 | 已读 | 未读 | 字段集 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for event in sorted(frames):
        field = frames[event]
        read = set(readers.get(event, {})) & field.names
        out.append(
            f"| `{event}` | {len(field.names)} | {len(read)} | {len(field.names) - len(read)} | "
            f"{'完整' if field.complete and field.names else '**不完整**'} |"
        )
    for event in sorted(set(readers) - set(frames)):
        out.append(f"| `{event}` | ? | {len(readers[event])} | ? | **未解析** |")
    out.append("")

    for event in sorted(frames):
        field = frames[event]
        sources = ", ".join("`" + s + "`" for s in field.sources) or "emit 关键字参数"
        state = "完整" if field.complete and field.names else "**不完整**（" + (
            "；".join(field.notes) or "** 或动态构造"
        ) + "）"
        out += [
            f"## `{event}`",
            "",
            f"- 来源：{sources}",
            f"- 字段集：{state}",
            "",
            "| 字段 | 读取者 |",
            "| --- | --- |",
        ]
        for name in sorted(field.names):
            places = readers.get(event, {}).get(name)
            out.append(f"| `{name}` | {'<br>'.join(sorted(set(places))) if places else '—（还没移植）'} |")
        out.append("")

    if uncertain:
        out += ["## 无法判定", "", "后端找不到对应字段，但该帧字段集不完整或整帧没解析出来：", ""]
        out += [f"- {line}" for line in uncertain]
        out.append("")
    if fails:
        out += ["## FAIL（字段真的不存在）", ""]
        out += [f"- {line}" for line in fails]
        out.append("")
    if notes:
        out += ["## 覆盖度提示", ""]
        out += [f"- {line}" for line in notes]
        out.append("")
    out += [
        "## 已知范围",
        "",
        "- 只查**顶层**字段；嵌套结构（`chart[]`、`rows[]`、`options[]` 里的键）不查。",
        "- 只认这几类绑定：`useLatest(\"x\")`、`.latest[\"x\"]`、`变量: XFrame`、`变量 as XFrame`。",
        "  其他读取方式（`Object.keys(frame)`、转发未标注类型的对象）不会进表。",
        "",
    ]
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(out), encoding="utf-8")


# --------------------------------------------------------------------------- #
# 自检：解析器本身要有结论，否则 0 读取的"通过"没有意义
# --------------------------------------------------------------------------- #

def self_test() -> int:
    def check(label: str, cond: bool) -> None:
        print(("ok    " if cond else "BAD   ") + label)
        if not cond:
            raise AssertionError(label)

    check(
        "split_top 跳过嵌套与字符串",
        split_top('a=1, b=dict(x=2, y="})"), c=3') == ["a=1", 'b=dict(x=2, y="})")', "c=3"],
    )
    check("call_inner 配对括号", call_inner('f("a)b", g(1))', 1) == '"a)b", g(1)')
    check("first_branch", first_branch("rewards.snapshot() if x else None") == "rewards.snapshot()")

    frames_ts = WEB / "protocol" / "frames.ts"
    if frames_ts.exists():
        type_events = frame_events_by_type(frames_ts)
        check("frames.ts 解析出 RouteFrame→route", type_events.get("RouteFrame") == ("route",))
        # ChoicesFrame 是判别联合（无自己的 event 字面量），成员各自声明 event
        check(
            "frames.ts 解析出 choices 联合成员",
            all(
                type_events.get(name) == ("choices",)
                for name in ("RewardChoicesFrame", "EventSceneChoicesFrame", "SupplyChoicesFrame")
            ),
        )

    session = ARCH / "session.py"
    if session.exists():
        frames = parse_emits(PyIndex(PY_ROOTS), session)
        check("解析出 route 帧", "route" in frames)
        check("route.commander", "commander" in frames.get("route", Fields()).names)
        check(
            "facility 追进 snapshot()",
            {"offers", "permissions", "creditFloor"} <= frames.get("facility", Fields()).names,
        )
        check(
            "shop 追进 snapshot()",
            {"rows", "refreshToken", "canRefresh"} <= frames.get("shop", Fields()).names,
        )
        check("inventory 追进 snapshot()", {"rows", "primal", "summary"} <= frames.get("inventory", Fields()).names)
        check("primal 追进 chamber.snapshot()", {"units", "capacity", "dirty"} <= frames.get("primal", Fields()).names)
        check("mengsk 解析出两帧", {"mengsk_fiscal", "mengsk_policy"} <= set(frames))
        check(
            "choices 合了 **offer / **cards",
            {"command", "layout", "navigation", "options"} <= frames.get("choices", Fields()).names,
        )
        check("primal 字段集完整", frames["primal"].complete)
        check("route 字段集完整", frames["route"].complete)

    sample = """
    const route = useLatest("route") as RouteFrame | null;
    const s = useFrames().latest["shop"];
    export function Card({ frame }: { frame: RouteFrame }) {
      return <p>{route?.credits} {route?.creditFloor} {s.rows} {frame.commander}</p>;
    }
    const { capacity, prepared } = route!;
    """
    got = {(e, f) for e, f, _ in ts_reads(sample, {"RouteFrame": ("route",), "ShopFrame": ("shop",)})}
    check("useLatest 绑定", ("route", "credits") in got and ("route", "creditFloor") in got)
    check("latest[] 绑定", ("shop", "rows") in got)
    check("形参类型绑定", ("route", "commander") in got)
    check("解构", ("route", "capacity") in got and ("route", "prepared") in got)

    facility = """
    interface FacilityView { event: "facility"; credits: number; commander: string }
    interface QuoteRow { name: string; price: number }
    function Pane({ frame, row }: { frame: FacilityView; row: QuoteRow }) {
      return <b>{num(frame, "credits")} {frame.commander} {str(row, "price")}</b>;
    }
    """
    local = local_type_events(facility, {})
    got2 = {(e, f) for e, f, _ in ts_reads(facility, {}, local)}
    check("本地帧类型 + 取值函数", ("facility", "credits") in got2 and ("facility", "commander") in got2)
    check("嵌套行类型不冒充帧", not any(f == "price" for _, f in got2))

    complete = Fields()
    complete.names = {"a"}
    bad, unsure = classify({"x": complete}, {"x": {"a": ["p.tsx:1"], "b": ["p.tsx:2"]}})
    check("完整帧上读了不存在的字段 → FAIL", len(bad) == 1 and "x.b" in bad[0] and not unsure)
    partial = Fields()
    partial.names = {"a"}
    partial.complete = False
    bad, unsure = classify({"x": partial}, {"x": {"b": ["p.tsx:2"]}})
    check("字段集不完整的帧只进 INFO", not bad and len(unsure) == 1)
    print("SELF-TEST PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
