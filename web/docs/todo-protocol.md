# TODO(protocol) 总表

> 质量审计汇总（快照 2026-12-05 23:12；2026-12-06 清掉故事屏那 8 条）。
> 现状：`grep -rn "TODO(protocol)" web/frontend/src | wc -l` = 8 处（本次开工时 17 处），加 `TODO(parity)` 1 处。
> #13-#20 全部处理完；#17 改成了精确缺口说明（不带 TODO 标记），其余补了真字段。
> 行号会随同期的迁移改版漂移，改动前请以源码为准。

## 1. 协议缺口（后端该补的字段）

| # | 屏 | 位置 | 字段 / 动作 | 阻塞原因 | 现在的降级 |
| --- | --- | --- | --- | --- | --- |
| 1 | 控制台 | `screens/console/help.ts:5` | 命令签名：参数名 + 是否必填 + `PARAM_ZH` | 帮助帧里没有 `inspect.signature` 的结果；`PARAM_ZH` 只给中文名、不给必填性 | 只显示命令名与说明，不显示 `<必填>/[可选]` |
| 2 | 指挥官设施 | `screens/facility/Panels.tsx:16` | 各分支 snapshot 的缺失字段（雷纳/蒙斯克/凯瑞甘/斯托科夫/阿塔尼斯） | 帧字段不全，约定「没有的字段一律占位」 | `Todo` 组件渲染「TODO(protocol) · 字段名」 |
| 3 | 指挥官设施 | `screens/facility/index.tsx:22` | 指挥官头像 / 背景地址 | `ASSETS/commanders/<cid>.png`、`background_<bg>.png` 没有 `/assets` 路由 | 本屏不画头像与背景 |
| 4 | 指挥官设施 | `screens/facility/parts.tsx:78` | （无字段）占位组件的实现本身 | — | 帧里没有的字段统一走这里，不编数据 |
| 5 | 主菜单 | `screens/home/index.tsx:11` | 前言正文 `manager.slay_briefing_text` | 协议里没有该字段 | 用 `PREFACE` 常量硬编码 |
| 6 | 仓库 | `screens/inventory/index.tsx:15` | `summary`；`row.status` | `summary` 未进 `ShopFrame`；`status` 分不清「立即使用 / 为下一关准备」 | 摘要缺省，状态只显示一档 |
| 7 | 星图 | `screens/route/RouteNode.tsx:15` | 事件房正文 `slay_events.record_text(event_record)`；`hidden()` 改写房间名；战斗节点 `mission_tooltip_section` 的未收集清单 | 这些字段帧里都没有 | 事件房回落到常量「未知信号点」 |
| 8 | 星图 | `screens/route/RouteNode.tsx:62` | 同上：`event_record` → `record_text(record)` | 同上 | `tooltipText()` 的 event 分支直接返回常量 |
| 9 | 设置 | `screens/settings/index.tsx:38` | 音量 / 界面音效 / 背景音乐 | 没有消费方（宿主或后端都没接） | 前端只落盘 |
| 10 | 旅程创建 | `screens/setup/index.tsx:35` | 随机旅程名 | `slay_run_names.json` 不在 `/assets` 里 | 「随机命名」未移植 |
| 11 | 旅程创建 | `screens/setup/types.ts:133` | 标准模式楼层数 `length` | `generate.py` 的 request 没有这个字段（生成端固定 30/12） | 滑块值发出后无人读取 |
| 12 | 旅程创建 | `screens/setup/types.ts:140` | `standard_max_layers(races)` | 前端算不出（按 AP 任务数算） | 固定取滑块初值 31 |
| 13 ✅ | 故事·简报 | `screens/story/Briefing.tsx` | ~~球体贴图名~~ 帧里已有 `world`（`session.py:168`）→ `route/planets.ts`；~~equipment 缺 kind/status/count~~ | 已清（2026-12-06）：`session.py:161` 不再用 battle_rows 覆盖装备，改由 `mission_model` 发（`slay_mission_briefing.py:66-79`） | 贴图走真材料；装备分 relic/potion 两组 |
| 14 ✅ | 故事·选择 | `screens/story/Choices.tsx` | ~~`credits`~~ 已进 choices 帧；`options.badge` 无来源 | 已清（2026-12-06）：`actions/battle.py`、`actions/events.py` 的 choices emit 带 `credits=rules.credits(ctx)`（与 `session.py:316` 同源）；badge 只有 reward 帧发（`rewards.card_fields`），Kivy 的 `event_option` badge 参数无调用方 | 页头读帧里的军费 |
| 15 ✅ | 故事·馈赠 | `screens/story/GiftCatalog.tsx` | ~~`command="catalog"` 双轨~~ | 过时：`actions/events.py:77-78` 早已发 `command="catalog"` | 翻页只认 `navigation`，`options` 兼容分支已删 |
| 16 ✅ | 故事·奖励 | `screens/story/Supplies.tsx` | ~~`{action:"reward"}` 的 `option`~~ | 过时：`protocol/actions.ts` 已有 `option?`，后端 `actions/events.py:34` 读它 | 直接发 `Action`，交叉类型已删 |
| 17 ⚠️ | 故事·共用 | `screens/story/parts.tsx` | icon 两种路径写法（相对 vs 绝对） | 仍缺，且不在本次可改范围：统一要在 `BattleUI/effects.py:136-137` 出口改成 `slay_assets/` 相对 | 代码里已改成精确缺口说明；`assetUrl` 两种都认 |
| 18 ✅ | 故事·类型 | `screens/story/types.ts` | ~~`battle_rows` 的 kind/status/count~~ | 已清：同 #13，`mission_model` 的装备行自带这三项 | 遗物/物资分两组 |
| 19 ✅ | 故事·类型 | `screens/story/types.ts` | ~~`Checkpoint` 两套字段~~ | 已清：后端就是 `checkpoint_rows` 的 `id/objective/reward/checked/type`（`slay_mission_briefing.py:46-47`），fixture 已改 | 只认一套 |
| 20 ✅ | 故事·类型 | `screens/story/types.ts` | ~~`credits` 数字 vs 对象~~ | 已清：session.py 发对象，两处 fixture 改成 `{base,severity,factor,adjustment}`；`check-fixtures.py` 的 MONEY 规则对 briefing.credits 放行 | 只认对象 |

## 2. 前端缺口（不是协议问题，记在同一处）

| # | 屏 | 位置 | 缺什么 | 阻塞原因 |
| --- | --- | --- | --- | --- |
| 1 | 仓库 | `screens/inventory/index.tsx:16` | `TODO(parity)`：分类页签（SECTIONS）与「分解」按钮 | 未移植，Kivy 侧 `open_console(shop=False)` 的分组 |

## 3. 怎么用这张表

1. 后端按「字段」列补帧；补完删掉源码里对应的 `TODO(protocol)` 注释，并在本表划掉该行。
2. #9（音量）需要先定谁消费，再决定改哪边；#16 已随 `protocol/actions.ts` 的 `option` 补齐。
3. #15 已清：`gift_catalog()` 发 `command="catalog"`，`GiftCatalog.tsx` 的 `options` 翻页兼容已删。
4. #7 与 #8 是同一件事的两处注释（文件头 + 函数内），补字段时一起删。