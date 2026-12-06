"""迁移完成度验收（只读，不改任何产品文件）。

五项：屏幕对应 / 协议覆盖 / 共享控件纪律 / 门禁在场 / 文档在位。
默认打印判定表，末尾 ACCEPTANCE n/m；任一 FAIL 退出 1，--strict 时 SKIP 也退出 1。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]  # web/
SRC = WEB / "frontend" / "src"
DOCS = WEB / "docs"
WORKFLOW = WEB / ".github" / "workflows" / "frontend.yml"

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"

# 1. Kivy 模块 -> React 屏。抄自 docs/migration-status.md 的「界面模块」表。
#    state 为空 = 断言路径存在；"skip" = 明确不需要（数据管线 / 旧存档适配器）。
SCREEN_MAP = [
    ("slay_home.py", ["frontend/src/screens/home"], "", "前言正文待协议字段；更新日志/语言并入设置页"),
    ("slay_command_ui.py", ["frontend/src/screens/route", "frontend/src/screens/shop"], "", "连线/无尽分页/节点 selected 由 wave2 补"),
    ("slay_console.py", ["frontend/src/screens/console"], "", "HELP_ZH 28 条逐字"),
    ("slay_commander_ui.py", ["frontend/src/screens/facility"], "", ""),
    ("slay_mengsk_statecraft.py", ["frontend/src/screens/facility/Panels"], "", "UI 部分；明细字段大量 TODO(protocol)"),
    ("雷诺悬赏板", ["frontend/src/screens/facility/Panels"], "", "新增界面（Kivy 只有数据层），不是移植"),
    ("slay_dehaka_ui.py", ["frontend/src/screens/facility/PrimalChamber"], "", "3D 用 /stage/primal/scene.html；拖拽未迁移"),
    ("slay_mission_briefing.py", ["frontend/src/screens/story/Briefing"], "", ""),
    ("slay_event_scene.py", ["frontend/src/screens/story/Choices"], "", "富文本链接未迁移"),
    ("slay_room_ui.py", ["frontend/src/screens/story", "frontend/src/ui"], "", "CRT 用 CSS 动画"),
    ("slay_battle_supplies.py", ["frontend/src/screens/story/Supplies"], "", "奖励帧无 fixture，未单独截图"),
    ("slay_adventure_gear.py", ["frontend/src/screens/shop", "frontend/src/screens/story/GiftCatalog"], "", "UI 部分；齿轮条与馈赠分页"),
    ("slay_adventure_shop.py", ["frontend/src/screens/shop"], "", "服务区已接线（lock_tech / shop_service）"),
    ("slay_setup_layout.py", ["frontend/src/screens/setup"], "", ""),
    ("slay_display.py", ["frontend/src/screens/settings"], "", "音量仅落盘，无人消费"),
    ("slay_hotkeys.py + slay_hotkey_profiles.py", ["frontend/src/screens/settings"], "", "只做了选择与校验；SC2 热键档由后端负责"),
    ("slay_catalog_ui.py", [], "skip", "数据管线（SQLite/XML），不是界面"),
    ("slay_endless_ui.py", [], "skip", "旧存档兼容适配器"),
]

# 2. actions.ts 里前端确实没发的动作。白名单 = 判定豁免，原因写在这里，也抄进 docs/acceptance.md。
#    凡是「未接线」的都在原因里明说，别写成「只在后端用」。
ACTION_WHITELIST = {
    "refresh": "后端 route.refresh（重算星图）；每次 select/sector 后端都会主动推新 route 帧，前端不必单独发",
    "primal_close": "后端 facility.primal_close；前端靠清空 primal 帧关闭，未发该动作",
    "mengsk_policy": "后端 facility.mengsk 的 mengsk_policy 分支不带参数、不改状态，只把同一份 ui_snapshot"
                     "换个事件名再发一次（facility.py:57-59）；store 已把 mengsk_fiscal/mengsk_policy"
                     "合成一帧，抽卡走 reward、装配走 mengsk_slot —— 没有只属于它的用户动作",
    # event_detail 已接线（App.tsx 的事件详情面板 + store 的 case），不再豁免
    "inspect": "后端 battle.py 对 select/preview 战斗节点的内部改写（:151/:153/:160），没有哪个用户动作只发它；"
               "actions.ts 的 {action:\"inspect\"} 还不带 mission，handler 读到 mid=None 只会回「节点状态已变化」",
}

# 传输层自有、不进 applyFrame 的事件
TRANSPORT_EVENTS = {"ready"}

# 3. 通用块选择器：应当走 ui/blocks，屏级覆盖写成 .屏 .block-xxx
GENERIC_BLOCKS = ("card", "grid", "pages", "search", "lock")

# 4. frontend.yml 必须带的步骤（任一别名命中即算在场；给了两组的表示两组都要有）
GATES = [
    ("typecheck/build", ["build", "vite build"], ["typecheck", "tsc", "类型检查"]),
    ("check-protocol", ["check-protocol"], []),
    ("smoke", ["smoke"], []),
    ("unittest", ["unittest"], []),
    ("e2e", ["e2e"], []),
    ("baseline", ["baseline"], []),
    ("file-size", ["check-file-size", "file-size"], []),
]

# 5. 每个文档抽查一个章节标题；quality-report 可缺
DOCS_REQUIRED = [
    ("development.md", "校验体系", False),
    ("parity.md", "逐屏对照表", False),
    ("migration-status.md", "界面模块", False),
    ("components.md", "已有控件", False),
    ("host.md", "进程关系", False),
    ("packaging.md", "产物与体积账", False),
    ("e2e.md", "场景与断言", False),
    ("interaction.md", "边缘渐隐", False),
    ("backend-normalization.md", "目标形状", False),
    ("kivy-retirement.md", "可达性算法", False),
    ("parity-report.md", "已实测通过", False),
    ("quality-report.md", "质量", True),
]


@dataclass
class Row:
    target: str
    status: str
    evidence: str


def rel(path: Path) -> str:
    try:
        return path.relative_to(WEB).as_posix()
    except ValueError:
        return str(path)


def resolve(relpath: str) -> Path | None:
    """把 screens/home 这种写法解析成实际文件（.tsx/.ts/index.*）。"""
    base = WEB / relpath
    for cand in (base, base.with_suffix(".tsx"), base.with_suffix(".ts"),
                 base / "index.tsx", base / "index.ts"):
        if cand.exists():
            return cand
    return None


def check_screens() -> tuple[list[Row], str]:
    rows: list[Row] = []
    done = skipped = 0
    for kivy, paths, state, note in SCREEN_MAP:
        if state == "skip":
            skipped += 1
            rows.append(Row(kivy, SKIP, f"明确不需要：{note}"))
            continue
        missing = [p for p in paths if resolve(p) is None]
        if missing:
            rows.append(Row(kivy, FAIL, "缺 " + ", ".join(missing)))
        else:
            done += 1
            rows.append(Row(kivy, PASS, " + ".join(paths) + (f"（{note}）" if note else "")))
    return rows, f"{done}/{len(SCREEN_MAP) - skipped} 个 React 路径存在；{skipped} 个模块标 SKIP"


def parse_actions() -> set[str]:
    text = (SRC / "protocol" / "actions.ts").read_text("utf-8")
    names: set[str] = set()
    for chunk in re.findall(r"action:\s*([^}]+)", text.split("export type Action", 1)[-1]):
        names.update(re.findall(r'"([a-z_]+)"', chunk))
    return names


def scan_action_refs() -> dict[str, list[str]]:
    """screens/** 与 App.tsx 里出现的 action: "…"（send 的入参就是对象字面量）。"""
    files = sorted((SRC / "screens").rglob("*.tsx")) + sorted((SRC / "screens").rglob("*.ts"))
    files.append(SRC / "App.tsx")
    hits: dict[str, list[str]] = {}
    for path in files:
        for lineno, line in enumerate(path.read_text("utf-8", errors="replace").splitlines(), 1):
            for match in re.finditer(r'action\s*:\s*"([a-z_]+)"', line):
                hits.setdefault(match.group(1), []).append(f"{rel(path)}:{lineno}")
    return hits


def parse_events() -> list[str]:
    text = (SRC / "protocol" / "events.ts").read_text("utf-8")
    block = re.search(r"export const EVENTS\s*=\s*\[(.*?)\]\s*as const", text, re.S)
    return re.findall(r'"([a-z_]+)"', block.group(1)) if block else []


def parse_apply_cases() -> set[str]:
    text = (SRC / "session" / "store.ts").read_text("utf-8")
    start = text.find("export function applyFrame")
    end = text.find("\n}\n", start) if start >= 0 else -1
    body = text[start:end if end > 0 else len(text)]
    return set(re.findall(r'case\s+"([a-z_]+)"', body))


def check_protocol() -> tuple[list[Row], str]:
    rows: list[Row] = []
    actions = parse_actions()
    refs = scan_action_refs()
    missing = sorted(a for a in actions if a not in refs and a not in ACTION_WHITELIST)
    stale = sorted(a for a in ACTION_WHITELIST if a in refs)
    exempt = sorted(a for a in actions if a in ACTION_WHITELIST)
    rows.append(Row(
        "actions.ts",
        FAIL if missing else PASS,
        f"{len(actions)} 个 action：{len(actions) - len(exempt) - len(missing)} 接线 / "
        f"{len(exempt)} 白名单 / {len(missing)} 未处理"
        + (f"；白名单里其实已接线: {', '.join(stale)}" if stale else ""),
    ))
    for name in missing:
        rows.append(Row(f"action {name}", FAIL, "screens/** 与 App.tsx 里没有 action 引用，也不在白名单"))

    events = parse_events()
    cases = parse_apply_cases()
    missing_ev = [e for e in events if e not in cases and e not in TRANSPORT_EVENTS]
    transport = len(TRANSPORT_EVENTS & set(events))
    rows.append(Row(
        "events.ts",
        FAIL if missing_ev else PASS,
        f"{len(events)} 个 event：{len(events) - len(missing_ev) - transport} 在 applyFrame 有 case / "
        f"{len(missing_ev)} 缺 / {transport} 传输层除外",
    ))
    for name in missing_ev:
        rows.append(Row(f"event {name}", FAIL, "session/store.ts 的 applyFrame 没有对应 case"))

    detail = (
        f"action {len(actions)}：接线 {len(actions) - len(exempt) - len(missing)}、白名单 {len(exempt)}、未处理 {len(missing)}；"
        f"event {len(events)}：有 case {len(events) - len(missing_ev) - transport}、缺 {len(missing_ev)}"
    )
    return rows, detail


def check_css() -> tuple[list[Row], str]:
    files = sorted((SRC / "screens").rglob("*.css"))
    bad: list[Row] = []
    for path in files:
        text = path.read_text("utf-8", errors="replace")
        text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
        for match in re.finditer(r"([^{}]+)\{", text):
            selector = " ".join(match.group(1).split())
            if not selector or selector.startswith("@"):
                continue
            lineno = text.count("\n", 0, match.start()) + 1
            for part in selector.split(","):
                for cls in re.findall(r"\.([A-Za-z_][\w-]*)", part):
                    if cls.lower() in GENERIC_BLOCKS:
                        bad.append(Row(
                            f"{rel(path)}:{lineno}",
                            FAIL,
                            f"通用块选择器 .{cls} —— 应当走 ui/blocks；屏级覆盖写成 .屏 .block-xxx",
                        ))
    if bad:
        return bad, f"{len(files)} 个样式文件，{len(bad)} 处通用块选择器"
    return [], f"{len(files)} 个样式文件，0 处通用块选择器"


def check_gates() -> tuple[list[Row], str]:
    rows: list[Row] = []
    if not WORKFLOW.is_file():
        return [Row(rel(WORKFLOW), FAIL, "工作流文件不存在")], "缺 frontend.yml"
    text = WORKFLOW.read_text("utf-8", errors="replace").lower()
    ok = 0
    for name, required, alternatives in GATES:
        groups = [required] + ([alternatives] if alternatives else [])
        missing_group = next(
            (group for group in groups if not any(word.lower() in text for word in group)), None
        )
        if missing_group:
            rows.append(Row(name, FAIL, "frontend.yml 里没有匹配 " + " / ".join(missing_group) + " 的步骤"))
        else:
            ok += 1
            rows.append(Row(name, PASS, "frontend.yml"))
    return rows, f"{ok}/{len(GATES)} 道门禁在 web/.github/workflows/frontend.yml 里"


def check_docs() -> tuple[list[Row], str]:
    rows: list[Row] = []
    ok = skipped = 0
    for name, heading, optional in DOCS_REQUIRED:
        path = DOCS / name
        if not path.is_file():
            if optional:
                skipped += 1
                rows.append(Row(f"docs/{name}", SKIP, "可缺，未生成"))
            else:
                rows.append(Row(f"docs/{name}", FAIL, "文件不存在"))
            continue
        if heading not in path.read_text("utf-8", errors="replace"):
            rows.append(Row(f"docs/{name}", FAIL, f"缺章节标题「{heading}」"))
        else:
            ok += 1
            rows.append(Row(f"docs/{name}", PASS, f"§{heading}"))
    return rows, f"{ok}/{len(DOCS_REQUIRED) - skipped} 个文档有抽查章节；{skipped} 个可缺文档 SKIP"


CHECKS = [
    ("1 屏幕对应", check_screens),
    ("2 协议覆盖", check_protocol),
    ("3 共享控件纪律", check_css),
    ("4 门禁在场", check_gates),
    ("5 文档在位", check_docs),
]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass

    parser = argparse.ArgumentParser(description="迁移完成度验收（只读）")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    parser.add_argument("--strict", action="store_true", help="SKIP 也算失败")
    args = parser.parse_args(argv)

    items = []
    for name, check in CHECKS:
        rows, detail = check()
        status = FAIL if any(r.status == FAIL for r in rows) else (
            SKIP if rows and all(r.status == SKIP for r in rows) else PASS
        )
        items.append({"name": name, "status": status, "detail": detail, "rows": [asdict(r) for r in rows]})

    passed = sum(1 for item in items if item["status"] == PASS)
    total = len(items)
    failures = [item["name"] for item in items if item["status"] == FAIL]
    skips = [row["target"] for item in items for row in item["rows"] if row["status"] == SKIP]
    exit_code = 1 if failures or (args.strict and skips) else 0

    if args.json:
        print(json.dumps({
            "root": str(WEB),
            "items": items,
            "acceptance": f"{passed}/{total}",
            "passed": passed,
            "total": total,
            "failures": failures,
            "skips": skips,
            "strict": args.strict,
            "exit_code": exit_code,
        }, ensure_ascii=False, indent=2))
        return exit_code

    print(f"迁移完成度验收（只读）· {WEB}")
    for item in items:
        print(f"[{item['status']}] {item['name']} —— {item['detail']}")
        for row in item["rows"]:
            if row["status"] != PASS or item["status"] != PASS:
                print(f"    [{row['status']}] {row['target']} —— {row['evidence']}")
    print()
    print(f"ACCEPTANCE {passed}/{total}")
    if args.strict and skips:
        print(f"--strict：{len(skips)} 个 SKIP 计入失败")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
