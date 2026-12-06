# 后端规范化：从 671 行的 session() 到 action 分派表

现状（`session.py`，817 行）：
- `session()` 一个协程 **671 行**，内部是一长串 `if action == …: / elif action in (…)`；
- 两处逐字重复的 `unavailable_reason`（事件选项不可用原因），约 40 行 × 2；
- 每处理完一个动作就调用闭包 `report()` 重发全量快照。

## 目标形状（行为逐字不变）

```
session.py
├─ loop：读 stdin → dispatch(action, payload) → 若有帧则 emit
├─ actions/
│   ├─ route.py     select / sector / preview / set_free_select / skip_battle
│   ├─ shop.py      shop / buy / lock_tech / reroll_shop / shop_service / refresh
│   ├─ inventory.py inventory / use_material / discard_material / stored / collect
│   ├─ facility.py  facility / facility_buy / allocate / primal_* / mengsk_* / bounty_*
│   ├─ events.py    event_detail / effects / start_developer_event / choose(礼物·事件·宝箱)
│   ├─ battle.py    launch / developer_play / launch(windowed)
│   ├─ saves.py     save_prompt / save_slot
│   └─ console.py   console / inspect / close
└─ protocol.py      （已存在）名字常量
```

每个 handler 的签名统一：`def run(env, payload) -> list[dict]`，
`env` 里带 `rules/ctx/run/shop/inventory/facility/gear/…` 与 `emit` 用的队列。

## 验收方式（没有真机存档也能做）

1. **纯搬运**：一次提交只移动代码，不改一个表达式。diff 里只允许出现缩进、`env.` 前缀与函数签名。
2. **黄金帧**：用 `--record` 录一段真实会话（`frames.jsonl`），重构前后各回放一次，
   `diff` 两份 `frames.jsonl` 必须为空。
3. 契约门禁 `check-protocol.py` 保持绿。

## 顺序

1. 先抽 `actions/route.py`（最大、最独立）；
2. 再抽 `shop.py` / `inventory.py`（已有 `Shop.snapshot()` 这种投影类，边界清楚）；
3. `facility.py` 最后（蒙斯克/进化腔分支最多）。
