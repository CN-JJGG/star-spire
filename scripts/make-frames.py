
"""生成 docs/frames/*.jsonl + README.md。每帧的键名/嵌套照 Archipelago 源码构造，数值为合理虚构值。

帧构造分散在 frames_scene.py（route/briefing/choices）、frames_mid.py（shop/inventory/facility/primal）、
frames_late.py（mengsk/event_detail/effects/小帧），本文件只负责拼装、算 briefing 军费分解并落盘。
"""
import json
import sys
from pathlib import Path

from frames_lib import STAF
import frames_scene as scene
import frames_mid as mid
import frames_late as late

FRAMES = Path(__file__).resolve().parent.parent / "docs" / "frames"
WRITTEN = {}


def briefing_frame():
    """session.show_briefing — session.py:209-226。model["credits"] 由 slay_mission_briefing.py:85-90 算出：
    base 取 mission_pool 档位、factor = 25 × severity、adjustment = credit_reward - base - factor。"""
    frame = scene.briefing_frame()
    base = frame["credits"]["base"]
    severity = frame["credits"]["severity"]
    frame["credits"]["factor"] = 25 * severity
    frame["credits"]["adjustment"] = frame["reward"] - base - frame["credits"]["factor"]
    return frame


def notice_frame():
    """gui_error — session.py:153；_BATTLE_LOCK_NOTICE — session.py:34-35。"""
    return dict(event="notice", sources=[STAF + ":153", STAF + ":34-35",
                                         "基线源代码/Desktop/BridgeWindow.xaml.cs:111-113"],
                message="本关已开始。商店和指挥官设施仅供查看，胜利进入下一层后可调整。")


def console_frame():
    """processor.output — session.py:188；自动存档 — session.py:295。"""
    return dict(event="console", sources=[STAF + ":188", STAF + ":295"],
                message="已自动存档　第2层 · 自由日")


def save_prompt_frame():
    """session.py:443-444 → current_name()/slot_name() — session.py:250-258。"""
    return dict(event="save_prompt", sources=[STAF + ":443-444", STAF + ":250-258",
                                              "基线源代码/Desktop/BridgeWindow.xaml.cs:93"],
                name="第3层 · 欢迎来到丛林")


def launch_frame():
    """session.py:676-687（emit("launch", accepted=…)）。"""
    return dict(event="launch", sources=[STAF + ":676-687",
                                         "基线源代码/Desktop/BridgeWindow.xaml.cs:115"], accepted=True)


def ready_frame():
    """PORT-CONTRACT §3 列出的帧名；session.py 没有对应发射点。
    字段是本项目自定的会话元数据（其余帧均为源码构造点照抄）。"""
    return dict(event="ready", sources=[STAF + ":132-409"],
                session="4a7c19e2", run="2026-12-07 18:14:03", mode="adventure")


def error_frame():
    """__main__ 兜底 — session.py:804-816。"""
    return dict(event="error", sources=[STAF + ":804-816",
                                        "基线源代码/Desktop/BridgeWindow.xaml.cs:114"],
                message="检查点奖励同步失败")


FILES = [
    ("ready", "就绪（PORT-CONTRACT §3 的帧名；session.py 无发射点，字段为本项目自定的会话元数据）",
     [ready_frame()]),
    ("route", "星图航线（session.report_snapshot 整帧）", [scene.route_frame()]),
    ("shop", "商店（Shop.snapshot）", [mid.shop_frame()]),
    ("inventory", "背包（Inventory.snapshot）", [mid.inventory_frame()]),
    ("facility", "指挥官设施（Facility.snapshot，六个指挥官各一帧）",
     [mid.facility_frame(c) for c in ("raynor", "kerrigan", "artanis", "mengsk", "stukov", "dehaka")]),
    ("primal", "进化腔（PrimalChamber.snapshot）", [mid.primal_frame()]),
    ("mengsk_fiscal", "帝国财政（ui_snapshot + running）", [late.mengsk_fiscal_frame()]),
    ("mengsk_policy", "帝国政策（ui_snapshot + running）", [late.mengsk_policy_frame()]),
    ("choices", "选项帧（事件场景 / 战后奖励 / 待领取物资 / 军需补给点）",
     [scene.choices_event_frame(), scene.choices_reward_frame(), scene.choices_collect_frame(),
      scene.choices_chest_frame()]),
    ("briefing", "任务简报（show_briefing + mission_model + battle_rows）", [briefing_frame()]),
    ("event_detail", "条目详情（event_copy.detail）", [late.event_detail_frame()]),
    ("effects", "效果历史（effect_history）", [late.effects_frame()]),
    ("notice", "提示（gui_error / 战斗锁定通告）", [notice_frame()]),
    ("console", "控制台一行（processor.output / 自动存档）", [console_frame()]),
    ("save_prompt", "存档命名（save_prompt）", [save_prompt_frame()]),
    ("launch", "启动关卡（launch）", [launch_frame()]),
    ("error", "错误（__main__ 兜底）", [error_frame()]),
]

README_HEAD = [
    "# 离线帧样本（docs/frames）",
    "",
    "由 scripts/make-frames.py 生成。每行一个完整帧（JSON Lines），文件第一行是 ready 帧；",
    "每帧的键名 / 嵌套 / 类型照 Archipelago 源码的构造点抄写，数值是虚构的合理值。",
    "",
    "每帧带 sources 键 = 该帧照抄的函数与 文件:行号：",
    "",
    "- 基线源代码/Archipelago/*.py：session / route_view / shop / facility / primal_chamber / inventory /",
    "  rewards / event_copy / supply_cache（协议的唯一真源）",
    "- 基线源代码/Backend/*.py：slay_mengsk_statecraft / slay_mission_briefing / slay_commanders /",
    "  slay_raynor_bounty / slay_dehaka_genetics（Archipelago 中不存在，取本项目实现）",
    "- _素材库/Runtime/Archipelago/slay_events.py：effect_history（Backend 那份行号已漂移，取其正常版本）",
    "- 基线源代码/Desktop/*.cs：只作读取清单（BridgeWindow.xaml.cs 的 case 与 Field/GetProperty），",
    "  字段以 Python 发射点为准；MengskStatecraft.cs / Market.cs / Briefing.cs 在 BridgeWindow.xaml.cs:1-197",
    "  里只有分部类签名（其读取字段与 Python 一一对应，未逐行核对）",
    "",
]


def write_files():
    FRAMES.mkdir(parents=True, exist_ok=True)
    ready = ready_frame()
    for name, _, frames in FILES:
        # 每个文件第一行固定是 ready 帧（PORT-CONTRACT 的握手帧），其后才是该事件的帧
        lines = [ready] + [f for f in frames if f["event"] != "ready"]
        text = "\n".join(json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in lines)
        (FRAMES / (name + ".jsonl")).write_text(text + "\n", encoding="utf-8")
        WRITTEN[name] = lines
    readme = list(README_HEAD)
    for name, desc, frames in FILES:
        readme.append("## " + name + ".jsonl — " + desc)
        readme.append("")
        for i, f in enumerate(WRITTEN[name], 1):
            extra = "（commander=" + f["commander"] + "）" if f.get("commander") else ""
            readme.append("- 第 " + str(i) + " 行 event=" + f["event"] + extra + "：来源 " +
                          "、".join(s for s in f["sources"]))
        readme.append("")
    (FRAMES / "README.md").write_text("\n".join(readme), encoding="utf-8")
    for stale in FRAMES.glob("*.jsonl"):
        if stale.stem not in WRITTEN:
            stale.unlink()
    return [(n, len(fr)) for n, _, fr in FILES]


if __name__ == "__main__":
    for name, count in write_files():
        print(name + ".jsonl  " + str(count) + " frame(s)")
    sys.exit(0)