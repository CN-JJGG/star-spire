"""fixture 真实性门禁：fixture 的键必须是该事件 emit 点真发得出来的键。

三次事故都是手写 fixture 与真机帧走偏：ShopRow.name 存了机器键、shop 的 sections
后端根本不发、首领节点 world 写成 The Devil's Playground。所以这里只认 emit 的
关键字参数当真值；emit 里的 **xxx.snapshot() 按接收者进源码读 return 的键
（SOURCES），而不是把 snapshot 的键抄进例外表 —— 例外表一宽，要挡的 bug 就一起过去了。

只读：只读 fixture、emit 源码和 AP 任务表，不写任何文件。
值校验（token 形态、钱数、name/title、chart 整数）在 value_suspects，报告指到 文件:行号；
改规则先跑 --selftest（5 个内存坏样例 + 1 个好样例）。
用法：python web/scripts/check-fixtures.py [fixture 目录 | --selftest]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
APP = ROOT / "app"
SESSION = APP / "session.py"
ACTIONS = WEB / "backend" / "slay_web" / "actions"
FIXTURES = WEB / "frontend" / "src" / "fixtures"
RUNTIME = ROOT / "Runtime" / "Archipelago"
MISSION_TABLES = RUNTIME / "worlds" / "sc2" / "mission_tables.py"

# emit 里 **接收者.snapshot() 的键在哪个函数取；page 见 actions/facility.py:69。
SOURCES = {
    "shop": (APP / "shop.py", "Shop"),
    "facility": (APP / "facility.py", "Facility"),
    "page": (APP / "facility.py", "Facility"),
    "inventory": (APP / "inventory.py", "Inventory"),
    "rewards": (APP / "rewards.py", "RewardQueue"),
    "chamber": (APP / "primal_chamber.py", "PrimalChamber"),
    "supply_cache": (APP / "supply_cache.py", None),
    "ms_mod": (RUNTIME / "slay_mengsk_statecraft.py", None),
}

# 例外：emit 关键字参数之外还合法存在的顶层键，必须写死并写清原因。
# 目前只有信封键；rows/options 这类 **dict 展开的键由 SOURCES 从源码解析，不进这里。
EXCEPTIONS: dict[str, dict[str, str]] = {
    "*": {"event": "emit() 的信封键（session.py:14），不是任何 emit 的关键字参数"},
}

# 显示字段里出现机器键，就是「把 id 写成 name」那类漂移。
MACHINE_KEY = re.compile(r"^[a-z][a-z0-9_]*::")
DISPLAY_KEYS = {"name", "title"}
KW = re.compile(r"^([A-Za-z_]\w*)\s*=(?!=)", re.S)

# 值校验的真值同样只认 emit 点：
#   token   shop.py:121 的 secrets.token_hex(12)；inventory.py:75 给不可操作的行发空串。
#   options[].id  rewards.py 的 token_hex(12) 报价键；事件分支自己挑的是语义键（chest / page:1 / overmind_*）。
TOKEN = re.compile(r"^[0-9a-f]{24}$")
SEMANTIC_ID = re.compile(r"^[a-z][a-z0-9_]*(?::\d+)?$")
MONEY = ("price", "credits", "refreshCost", "slotsPrice")
# name 是显示名、title 是更长的显示名时只允许这些装饰后缀（inventory.py:38 的「 · 已进化」）。
TITLE_SUFFIX = re.compile(r"^(?: · |（| \(|: |：)")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def close_index(text: str, start: int) -> int:
    """text[start] 是 ( [ { 之一，返回配对闭括号的下标（跳过字符串）。"""
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack = [pairs[text[start]]]
    quote = None
    i = start + 1
    while i < len(text) and stack:
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch in pairs:
            stack.append(pairs[ch])
        elif ch in ")]}":
            if ch == stack[-1]:
                stack.pop()
        i += 1
    return i - 1 if not stack else len(text) - 1


def split_args(text: str) -> list[str]:
    """按顶层逗号切；括号与字符串内部不切。"""
    parts, buf, depth, quote = [], [], 0, None
    i = 0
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
        elif ch in ('"', "'"):
            quote = ch
            buf.append(ch)
        elif ch in "([{":
            depth += 1
            buf.append(ch)
        elif ch in ")]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    if "".join(buf).strip():
        parts.append("".join(buf).strip())
    return parts


def top_level_strings(expr: str) -> list[str]:
    out: list[str] = []
    depth, quote, buf = 0, None, []
    i = 0
    while i < len(expr):
        ch = expr[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                if depth == 0:
                    out.append("".join(buf))
                quote = None
            else:
                buf.append(ch)
        elif ch in ('"', "'"):
            quote = ch
            buf = []
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        i += 1
    return out


def strip_inner_defs(body: str) -> str:
    """去掉函数里的内层 def，免得闭包的 return 混进来。"""
    out, skip = [], None
    for index, line in enumerate(body.splitlines()):
        indent = len(line) - len(line.lstrip())
        if skip is not None:
            if line.strip() and indent <= skip:
                skip = None
            else:
                continue
        if index and re.match(r"\s*def\s+\w+\s*\(", line):
            skip = indent
            continue
        out.append(line)
    return "\n".join(out)


def function_body(text: str, name: str, cls: str | None) -> str | None:
    if cls:
        head = re.search(rf"^class\s+{re.escape(cls)}\b.*?:", text, re.M)
        if not head:
            return None
        rest = text[head.end():]
        end = re.search(r"^(?:class|def)\s+\w+", rest, re.M)
        block = rest[: end.start()] if end else rest
    else:
        block = text
    m = re.search(rf"^([ \t]*)def\s+{re.escape(name)}\s*\(", block, re.M)
    if not m:
        return None
    indent = len(m.group(1))
    start = block.rfind("\n", 0, m.start()) + 1
    out = []
    for index, line in enumerate(block[start:].splitlines()):
        if index and line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        out.append(line)
    return "\n".join(out)


def dict_keys(expr: str, body: str, seen: set[str]) -> set[str]:
    """dict(...) 或 {...} 字面量的顶层键。"""
    expr = expr.strip()
    if expr.startswith("dict("):
        inner = expr[5: close_index(expr, 4)]
        literal = True
    elif expr.startswith("{"):
        inner = expr[1: close_index(expr, 0)]
        literal = False
    else:
        return set()
    keys: set[str] = set()
    for part in split_args(inner):
        if part.startswith("**"):
            keys |= local_keys(part[2:].strip(), body, seen)
        elif literal:
            m = KW.match(part)
            if m:
                keys.add(m.group(1))
        else:
            key = part.partition(":")[0].strip().strip("'\"")
            if re.fullmatch(r"[A-Za-z_]\w*", key):
                keys.add(key)
    return keys


def local_keys(name: str, body: str, seen: set[str]) -> set[str]:
    """body 里 name 被赋成 dict/字面量时它的键，外加 name[k]= 与 name.update(...)。"""
    if name in seen:
        return set()
    seen = seen | {name}
    keys: set[str] = set()
    for m in re.finditer(rf"^\s*{re.escape(name)}\s*=\s*(dict\(|\{{)", body, re.M):
        start = m.start(1)
        end = close_index(body, start + 4) if body.startswith("dict(", start) else close_index(body, start)
        keys |= dict_keys(body[start: end + 1], body, seen)
    for m in re.finditer(rf"^\s*{re.escape(name)}\s*=\s*([A-Za-z_]\w*)\s*$", body, re.M):
        keys |= local_keys(m.group(1), body, seen)
    sub = re.compile(r"^\s*" + re.escape(name) + r"""\[["']([^"']+)["']\]\s*=""", re.M)
    for m in sub.finditer(body):
        keys.add(m.group(1))
    for m in re.finditer(rf"^\s*{re.escape(name)}\.update\(", body, re.M):
        start = m.end() - 1
        keys |= dict_keys("dict" + body[start: close_index(body, start) + 1], body, seen)
    return keys


def function_keys(path: Path, name: str, cls: str | None) -> set[str] | None:
    if not path.is_file():
        return None
    body = function_body(read(path), name, cls)
    if body is None:
        return None
    body = strip_inner_defs(body)
    keys: set[str] = set()
    for m in re.finditer(r"\breturn\b", body):
        i = m.end()
        while i < len(body) and body[i] in " \t":
            i += 1
        if body.startswith("dict(", i):
            keys |= dict_keys(body[i: close_index(body, i + 4) + 1], body, set())
        elif i < len(body) and body[i] == "{":
            keys |= dict_keys(body[i: close_index(body, i) + 1], body, set())
        else:
            line = body[i:].split("\n", 1)[0].strip()
            m2 = re.fullmatch(r"([A-Za-z_]\w*)", line)
            if m2:
                keys |= local_keys(m2.group(1), body, set())
    return keys


def resolve_receiver(receiver: str | None, text: str):
    if receiver is None:
        return None
    if receiver in SOURCES:
        return SOURCES[receiver]
    alias = re.search(rf"^\s*{re.escape(receiver)}\s*=\s*env\.(\w+)\s*$", text, re.M)
    return SOURCES.get(alias.group(1)) if alias else None


def expansion_keys(expr: str, text: str, depth: int = 0) -> set[str] | None:
    """把 **expr 解析成键；解析不了返回 None（调用方按跳过处理，不瞎猜）。"""
    expr = expr.strip()
    if depth > 3:
        return None
    comp = re.search(r"\bfor\s+\w+\s+in\s*\(([^)]*)\)", expr)
    if expr.startswith("{") and comp:
        return set(top_level_strings(comp.group(1)))
    call = re.match(r"([A-Za-z_][\w.]*)\(", expr)
    if call:
        parts = call.group(1).split(".")
        receiver, name = (parts[-2], parts[-1]) if len(parts) > 1 else (None, parts[0])
        source = resolve_receiver(receiver, text)
        return function_keys(source[0], name, source[1]) if source else None
    if re.fullmatch(r"[A-Za-z_]\w*", expr):
        m = re.search(rf"^\s*{re.escape(expr)}\s*=\s*(.+)$", text, re.M)
        if m:
            return expansion_keys(m.group(1).split(" if ")[0].strip(), text, depth + 1)
    return None


def emit_calls(text: str):
    for m in re.finditer(r"(?<![A-Za-z0-9_])emit\(", text):
        if text[: m.start()].rstrip().endswith("def"):
            continue
        start = m.end() - 1
        yield text[start + 1: close_index(text, start)]


def event_of(text: str, args: str) -> list[str]:
    token = next((p for p in split_args(args) if not KW.match(p) and not p.startswith("*")), "")
    if token[:1] in ('"', "'"):
        return [token[1:-1]]
    if not re.fullmatch(r"[A-Za-z_]\w*", token):
        return []
    names: list[str] = []
    for m in re.finditer(rf"^\s*{re.escape(token)}\s*=\s*(.+)$", text, re.M):
        names += top_level_strings(m.group(1))
    return names


def resolve_args(text: str, args: str) -> tuple[set[str], set[str]]:
    keys: set[str] = set()
    unresolved: set[str] = set()
    skipped_event = False
    for part in split_args(args):
        if part.startswith("**"):
            expr = part[2:].strip()
            found = expansion_keys(expr, text)
            if found is None:
                unresolved.add(expr)
            else:
                keys |= found
        elif KW.match(part):
            keys.add(KW.match(part).group(1))
        elif not skipped_event:
            skipped_event = True
    return keys, unresolved


def collect() -> dict[str, dict]:
    events: dict[str, dict] = {}
    for path in [SESSION, *sorted(ACTIONS.glob("*.py"))]:
        if not path.is_file():
            continue
        text = read(path)
        for args in emit_calls(text):
            for event in event_of(text, args):
                keys, unresolved = resolve_args(text, args)
                slot = events.setdefault(event, {"keys": set(), "unresolved": set(), "points": 0})
                slot["keys"] |= keys
                slot["unresolved"] |= unresolved
                slot["points"] += 1
    return events


def mission_names() -> dict[str, str]:
    """AP 任务名（含去掉 (Terran)/(Zerg)/(Protoss) 的基名）-> 显示名。"""
    if not MISSION_TABLES.is_file():
        return {}
    table: dict[str, str] = {}
    for m in re.finditer(r'^\s+[A-Z0-9_]+\s*=\s*\d+,\s*"([^"]+)"', read(MISSION_TABLES), re.M):
        name = re.sub(r" \((?:Terran|Zerg|Protoss)\)$", "", m.group(1))
        table.setdefault(name.casefold(), name)
    return table


def walk(node, path: str = ""):
    if isinstance(node, dict):
        for key, value in node.items():
            where = f"{path}.{key}" if path else key
            yield where, key, value
            yield from walk(value, where)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk(value, f"{path}[{index}]")


def steps(where: str) -> list:
    """把 "rows[2].token" 拆成 ["rows", 2, "token"]，给 line_of 用。"""
    out = []
    for part in where.split("."):
        head, _, rest = part.partition("[")
        if head:
            out.append(head)
        out += [int(n) for n in re.findall(r"\d+", rest)]
    return out


def skip_value(text: str, i: int) -> int:
    """i 在值的起点，跳到值之后（字符串、数组、对象或标量）。"""
    while text[i] in " \t\r\n":
        i += 1
    if text[i] == '"':
        return json.decoder.scanstring(text, i + 1)[1]
    if text[i] in "[{":
        depth = 0
        while i < len(text):
            ch = text[i]
            if ch == '"':
                i = json.decoder.scanstring(text, i + 1)[1]
                continue
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
        return i
    while i < len(text) and text[i] not in ",}] \t\r\n":
        i += 1
    return i


def line_of(text: str, path: list) -> int:
    """沿 JSON 路径回到原文取行号 —— 报告要能指到 文件:行号，json.loads 不给位置。"""
    i = 0
    for step in path:
        while text[i] in " \t\r\n":
            i += 1
        if isinstance(step, int):
            i += 1  # [
            for _ in range(step):
                i = skip_value(text, i)
                while text[i] in " \t\r\n":
                    i += 1
                i += 1  # ,
        else:
            i += 1  # {
            while True:
                while text[i] in " \t\r\n":
                    i += 1
                key, i = json.decoder.scanstring(text, i + 1)
                while text[i] in " \t\r\n":
                    i += 1
                i += 1  # :
                if key == step:
                    break
                i = skip_value(text, i)
                while text[i] in " \t\r\n":
                    i += 1
                i += 1  # ,
    while text[i] in " \t\r\n":
        i += 1
    return text.count("\n", 0, i) + 1


def value_suspects(frame: dict):
    """嵌套值校验：键对不代表内容对。产出 (JSON 路径, 说明)。"""
    for where, key, value in walk(frame):
        if key == "token":
            if not (value == "" or (isinstance(value, str) and TOKEN.match(value))):
                yield where, "token 必须是 24 位小写 hex（token_hex(12)：shop.py:121 / facility.py:84 / inventory.py:88）；只有不可操作的行才发空串"
        elif key in MONEY:
            # briefing 的 credits 是拆解对象（session.py:174 透传 slay_mission_briefing.py:90）；
            # 其余 credits 才是军费数字（shop.py 等）。
            if frame.get("event") == "briefing" and key == "credits" and isinstance(value, dict) and "base" in value:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                yield where, f"{key} 必须是数字，实际是 {type(value).__name__}"
            elif key == "price" and value < 0:
                yield where, f"price 不能为负，实际是 {value}"
        elif key == "lane_count" and (isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 6):
            yield where, f"lane_count 必须是 1–6 的整数（route_view.py:47 的 max(2,int(...))），实际是 {value!r}"
    for index, option in enumerate(frame.get("options") or []):
        if isinstance(option, dict) and "id" in option:
            value = option["id"]
            if not (isinstance(value, str) and (TOKEN.match(value) or SEMANTIC_ID.match(value))):
                yield f"options[{index}].id", f"id 要么是 24 位 hex 报价键（rewards.py:31），要么是语义键（chest / page:1 / overmind_*），实际是 {value!r}"
    for index, node in enumerate(frame.get("chart") or []):
        if isinstance(node, dict) and "id" in node and (isinstance(node["id"], bool) or not isinstance(node["id"], int)):
            yield f"chart[{index}].id", f"chart[].id 必须是整数（route_view.py:46 的 mid），实际是 {node['id']!r}"
    for index, row in enumerate(frame.get("rows") or []):
        name, title = (row.get("name"), row.get("title")) if isinstance(row, dict) else (None, None)
        if not (isinstance(name, str) and isinstance(title, str)) or name == title:
            continue
        if title.startswith(name) and TITLE_SUFFIX.match(title[len(name):]):
            continue
        yield f"rows[{index}].title", f'name="{name}" 与 title="{title}" 不是同一个显示名：只允许相等，或 name 后面接「 · …」「（…）」这类装饰'


def selftest() -> int:
    """5 个内存坏样例（每条规则一个）必须被抓到，1 个好样例必须一条不报。"""
    row = {"name": "陆战队员", "title": "陆战队员", "price": 120, "token": "0123456789abcdef01234567"}
    clean = {"rows": [row], "credits": 800, "slotsPrice": 750,
             "options": [{"id": "chest"}, {"id": "page:1"}, {"id": "overmind_chaos"}, {"id": row["token"]}],
             "chart": [{"id": -1, "lane_count": 3}]}
    cases = [
        ("rows[0].token", {**clean, "rows": [{**row, "token": "tok-1"}]}),
        ("options[0].id", {**clean, "options": [{"id": "Tok 1"}]}),
        ("rows[0].price", {**clean, "rows": [{**row, "price": "120"}]}),
        ("rows[0].title", {**clean, "rows": [{**row, "title": "突击队"}]}),
        ("chart[0].lane_count", {**clean, "chart": [{"id": -1, "lane_count": 7}]}),
    ]
    failures = []
    if list(value_suspects(clean)):
        failures.append(f"好样例被误报：{list(value_suspects(clean))}")
    for expected, frame in cases:
        text = json.dumps(frame, ensure_ascii=False, indent=2)
        hits = [where for where, _ in value_suspects(frame)]
        if hits != [expected]:
            failures.append(f"{expected} 应被抓到且只抓到它，实际 {hits}")
        elif not 1 <= line_of(text, steps(expected)) <= len(text.splitlines()):
            failures.append(f"{expected} 定位不到行号")
        else:
            print(f"[selftest] 抓到 {expected}")
    for line in failures:
        print(f"[selftest] {line}")
    if failures:
        print("SELFTEST_FAIL")
        return 1
    print(f"SELFTEST_OK  {len(cases)} 个坏样例全部抓到，好样例 0 报错")
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv[1:]:
        return selftest()
    folder = Path(argv[1]) if len(argv) > 1 else FIXTURES
    if not folder.is_dir():
        print(f"[FAIL] 找不到 fixture 目录 {folder}")
        return 2
    events = collect()
    missions = mission_names()
    if not missions:
        print(f"[warn] 读不到 AP 任务表 {MISSION_TABLES}，跳过 world 校验")
    suspects = 0
    for path in sorted(folder.glob("*.json")):
        text = read(path)
        try:
            frame = json.loads(text)
        except ValueError as exc:
            print(f"SUSPECT  {path.name}: JSON 解析失败（{exc}）")
            suspects += 1
            continue
        if not isinstance(frame, dict) or "event" not in frame:
            continue
        event = str(frame.get("event"))
        info = events.get(event)
        if not info:
            print(f"SUSPECT  {path.name}: event={event} 没有任何 emit 点")
            suspects += 1
            continue
        if info["unresolved"]:
            print(f"[跳过] {path.name}: emit 展开解析不了 {sorted(info['unresolved'])}，本帧不判键也不判值")
            continue
        allowed = info["keys"] | set(EXCEPTIONS.get("*", {})) | set(EXCEPTIONS.get(event, {}))
        print(f"-- {path.name}  event={event}  emit 点 {info['points']}")
        found = 0
        for key in sorted(set(frame) - allowed):
            reason = EXCEPTIONS.get("*", {}).get(key) or EXCEPTIONS.get(event, {}).get(key)
            print(f"  SUSPECT  {key}" + (f"（{reason}）" if reason else "（emit 里没有这个键）"))
            found += 1
        for where, key, value in walk(frame):
            if key == "world" and isinstance(value, str) and value.strip() and missions:
                if value.casefold() not in missions:
                    guess = missions.get(re.sub(r"^the ", "", value.casefold()))
                    hint = f'；AP 里是 "{guess}"' if guess else ""
                    print(f'  SUSPECT  {where} = "{value}" 不是 AP 任务名{hint}')
                    found += 1
            elif key in DISPLAY_KEYS and isinstance(value, str) and MACHINE_KEY.match(value):
                print(f'  SUSPECT  {where} = "{value}" 是机器键（正常帧这里是显示名；真机也这样就说明该条目缺显示名）')
                found += 1
        for where, reason in value_suspects(frame):
            print(f"  SUSPECT  {path.name}:{line_of(text, steps(where))}  {where}  {reason}")
            found += 1
        missing = sorted(info["keys"] - set(frame) - {"event"})
        if missing:
            print(f"  MISSING  {' '.join(missing)}　（信息级，不算失败）")
        suspects += found
    if suspects:
        print(f"\nFIXTURES_SUSPECT {suspects}")
        return 1
    print("\nFIXTURES_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
