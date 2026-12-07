"""协议的 Python 侧镜像。与 session.py 的 emit/action、前端的 protocol/*.ts 三方对齐。

规范化的第一步：先有名字常量，再把 671 行的 session() 按 action 拆到 actions/ 下，
拆的时候每个模块从这里取名字，避免字符串再散落一遍。
"""
from __future__ import annotations

EVENTS = (
    "ready", "route", "briefing", "shop", "inventory", "facility", "primal", "primal_error",
    "choices", "event_detail", "effects", "developer_shop", "notice", "console",
    "mengsk_fiscal", "mengsk_policy",
    "save_prompt", "launch", "error",
)

SNAPSHOTS = ("route", "shop", "inventory", "facility")

ACTIONS = (
    "select", "launch", "preview", "skip_battle", "choose", "sector", "shop", "refresh", "reward",
    "buy", "lock_tech", "reroll_shop", "shop_service", "inventory", "use_material", "discard_material", "salvage",
    "facility", "facility_buy", "allocate", "primal_open", "primal_edit", "primal_close",
    "mengsk_fiscal", "mengsk_slider", "mengsk_policy", "mengsk_slot",
    "bounty_accept", "bounty_cancel", "bounty_refresh", "stored", "collect", "console", "effects", "briefing",
    "event_detail", "inspect", "start_developer_event", "developer_shop", "developer_buy",
    "developer_play", "practice", "set_free_select", "save_prompt", "save_slot", "generate", "load_save", "close_run",
    "set_language", "set_developer_mode", "set_developer_events", "set_developer_skip_battles", "close",
)

# 战斗锁：这些动作在关卡进行中只读（session.py 的 _FACILITY_AND_SHOP_ACTIONS）
LOCKED_WHILE_RUNNING = frozenset({
    "buy", "lock_tech", "reroll_shop", "shop_service", "developer_buy", "facility_buy",
    "allocate", "primal_edit", "mengsk_slider", "mengsk_slot",
    "bounty_accept", "bounty_cancel", "bounty_refresh",
})

# 幂等动作：值没变时**有意**不回帧（actions/settings.py）。前端每次进设置页都会把这三个
# 开关各推一遍，回 ack 就成了每次进页弹一条提示；状态没变也没有可说的。
# 其余动作必须回一帧 —— 跑探针（web/tests/action_matrix_probe.py）时把这份表传给 --allow：
#   --allow close,set_developer_mode,set_developer_events,set_developer_skip_battles
SILENT_BY_DESIGN = frozenset({
    "set_developer_mode", "set_developer_events", "set_developer_skip_battles",
})
