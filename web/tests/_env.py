"""L2 的桩 env：动作处理器唯一的依赖面。

真 env 在 session.py:145-155 用 SimpleNamespace 构造，随后 :318-325 挂上
report/autosave/running/... 。这里每一条替身都注明它替的是哪个模块/函数，
处理器本身一行没改——测试跑的是 web/backend/slay_web/actions/*.py 的真代码。

替身 ↔ 真来源（加新桩属性时照着这张表补注释）：
    emit          session.py:13  emit()                   → Frames（收集帧）
    running       session.py:176 running()                → Running（开关）
    report        session.py:260 report()                 → Calls（只记次数）
    autosave      session.py:227 autosave()               → Calls
    run           session.py:69  session(run) 的入参       → Path
    rules         worlds.sc2.slay_the_starcraft           → Rules
    ctx           worlds.sc2.client.SC2Context            → Ctx
    processor     session.py:126 ctx.command_processor()  → Processor
    journey_saves journey_saves 模块                      → Saves
    gear          slay_adventure_gear                     → Gear
    inventory     inventory.Inventory                     → NotProvided（测试传真类）
    shop          shop.Shop                               → NotProvided（测试传真类）
    server/events/rewards/facility/chamber/supply_cache   → NotProvided
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _support import BACKEND, ROOT  # noqa: E402

# 测试里不要碰 AP 的 host.yaml：settings.Settings() 会在 atexit 里 autosave（settings.py:826-842），
# 在 unittest 下它断言失败，而且真的会把 host.yaml 写一遍。关掉注册。
try:  # pragma: no cover - 环境准备
    import settings as _ap_settings  # noqa: E402
    _ap_settings.skip_autosave = True
except Exception:
    pass

# 真模块（shop.py / inventory.py / journey_saves.py）在项目根，依赖的 slay_*.py 在 Runtime/Archipelago。
RUNTIME = ROOT / "Runtime" / "Archipelago"
for _path in (RUNTIME, ROOT, BACKEND):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))


class Frames:
    """桩掉 session.py:13 的 emit()：真实现是往 stdout 打一行 JSON 帧。"""

    def __init__(self) -> None:
        self.items: list[tuple[str, dict]] = []

    def __call__(self, event: str, **fields) -> None:
        self.items.append((event, dict(fields)))

    def names(self) -> list[str]:
        return [event for event, _ in self.items]

    def only(self, event: str) -> list[dict]:
        return [fields for name, fields in self.items if name == event]

    def one(self, event: str) -> dict:
        """取唯一的该事件帧；条数不对直接失败，免得断言漏看多发的帧。"""
        found = self.only(event)
        assert len(found) == 1, f"期望恰好一帧 {event}，实际 {len(found)}：{self.items}"
        return found[0]


class Running:
    """桩掉 session.py:176 的 running()：真实现是 ctx.sc2_run_task 还没结束。"""

    def __init__(self) -> None:
        self.active = False

    def __call__(self) -> bool:
        return self.active


class Calls:
    """桩掉 session.py:260 report() / :227 autosave()：真实现要发整张星图并写存档。"""

    def __init__(self) -> None:
        self.count = 0

    def __call__(self, *args, **kwargs) -> None:
        self.count += 1


class Processor:
    """桩掉 session.py:126 挂在 ctx.command_processor() 上的 output：真实现发 console 帧。"""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, text: str) -> None:
        self.calls.append(text)


class Saves:
    """桩掉 journey_saves 模块的 capture()：真实现要把 run 目录与 AP 存档一起快照。"""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.error: Exception | None = None

    def capture(self, run, rules, ctx, server, name, kind):
        self.calls.append((run, rules, ctx, server, name, kind))
        if self.error is not None:
            raise self.error
        return {"name": name}


class Gear:
    """桩掉 slay_adventure_gear：动作层问的是「后续区域能不能看」与指挥官详情的三个展示函数。

    装备档案（actions/inventory.py 的 archive）在桩里一律关掉：真实现要整本装备账本，
    档案的字段契约在 test_gear_l2 里用专门的桩模块覆盖。
    """

    def future_acts_visible(self, ctx) -> bool:
        return False

    def enabled(self, ctx) -> bool:
        return False

    def title(self, rules, name) -> str:
        return str(name)

    def effect_description(self, rules, name) -> str:
        return ""

    def icon_path(self, name) -> str:
        return str(name)


class Ctx:
    """桩掉 create_mission_context() 造的 SC2Context（session.py:38-67）。

    只放动作层真的读到的几个：slay_config、exit_event、is_mission_completed，
    以及 battle_committed 要看的 finished_game / final_mission_ids。
    """

    def __init__(self) -> None:
        self.slay_config = {"game_mode": "classic"}   # 真: ctx.slay_config（run.json 里的模式）
        self.exit_event = threading.Event()          # 真: asyncio.Event()（CommonContext.exit_event）
        self.finished_game = False                   # 真: ctx.finished_game（已通关）
        self.final_mission_ids = ()                  # 真: ctx.final_mission_ids
        self.completed = set()                       # 真: ctx.is_mission_completed 读 AP 已发送检查

    def is_mission_completed(self, mid) -> bool:
        return mid in self.completed


class Rules:
    """桩掉 worlds.sc2.slay_the_starcraft：只保留动作层真调到的那几个函数。

    真实现全部从 ctx 里的 AP 状态算；这里给「一条航线 + 一个节点」。
    """

    MID = 7

    def __init__(self, node=None, path=(), endless=False) -> None:
        self.node_ = {"room_type": "battle"} if node is None else dict(node)
        self.path = list(path)
        self.endless = endless

    def chosen_path(self, ctx):        # 真: 当前选中的航线
        return list(self.path)

    def node(self, ctx, mid):          # 真: 节点（room_type/act/layer/…）
        return dict(self.node_) if mid == self.MID else None

    def nodes(self, ctx):
        return {self.MID: dict(self.node_)}

    def endless_mode(self, ctx):       # 真: 无尽模式
        return self.endless

    def current_frontier(self, ctx):
        return [self.MID]

    def can_launch(self, ctx, mid):
        return mid == self.MID

    def credits(self, ctx):            # 真: 当前军费（session.py:316 的 route emit 也用它）
        return 800


class NotProvided:
    """没给替身的模块对象：碰到就炸，免得测试悄悄依赖一个空壳。"""

    def __init__(self, name: str) -> None:
        self.name = name

    def __getattr__(self, item):
        raise AssertionError(f"env.{self.name} 没有替身，测试必须显式提供（{item}）")


def make_env(*, running: bool = False, **overrides) -> SimpleNamespace:
    """造桩 env；overrides 覆盖个别属性，其余用上面的替身。"""
    flag = Running()
    flag.active = running
    env = SimpleNamespace(
        emit=Frames(),                       # session.py:13
        running=flag,                        # session.py:176
        report=Calls(),                      # session.py:260
        autosave=Calls(),                    # session.py:227
        stop=False,                          # session.py:155（console.close 会置 True）
        run=Path("."),                       # session.py:69
        rules=Rules(),                       # 规则模块
        ctx=Ctx(),                           # 任务上下文
        titles=[("act", "第一区")],           # session.py:141 expedition.act_titles
        active_act=1,                        # session.py:154
        view_act=1,                          # session.py:154
        free_select=False,                   # session.py:128 ctx.slay_config["developer_free_select"]
        free_battles=[],                     # session.py:136
        free_ids=set(),                      # session.py:137
        load_battle_catalog=lambda: [],      # session.py:130（真: slay_free_select.catalog）
        current_name=lambda: "第1层 · 旅程起点",  # session.py:245
        gear=Gear(),                         # slay_adventure_gear
        tr=lambda text: text,                # session.py:147 的 slay_zhcn.tr
        processor=Processor(),               # ctx.command_processor()
        journey_saves=Saves(),               # journey_saves 模块
        server=NotProvided("server"),        # AP 服务端子进程
        events=NotProvided("events"),        # slay_events
        rewards=NotProvided("rewards"),      # rewards.RewardQueue
        facility=NotProvided("facility"),    # facility.Facility
        chamber=NotProvided("chamber"),      # primal_chamber.PrimalChamber
        supply_cache=NotProvided("supply_cache"),  # supply_cache
        inventory=NotProvided("inventory"),  # inventory.Inventory
        shop=NotProvided("shop"),            # shop.Shop
    )
    env.__dict__.update(overrides)
    return env
