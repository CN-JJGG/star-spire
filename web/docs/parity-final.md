# 最终对账：现在算不算「完全移植」

> 口径沿用 [parity-gaps.md](parity-gaps.md) §0：只统计 Kivy 侧**用户可触达**的行为与控件，
> ✅ 已移植 / ⚠️ 部分 / ❌ 缺失 / ⛔ 不适用 / ➕ React 超前。
> 本轮把清单里**所有 ❌ 与 ⚠️ 行逐条重读当前源码**重判（77 行，含 1.18 的结论行），行号都是当前版本。

## 1. 结论

**没有做到「完全移植」。** 200 条可判定项里已有 153 条 1:1（✅）、36 条能用但有字段或行为差（⚠️）、
2 条仍缺（❌）、8 条不适用（⛔）、1 条是 React 超前（➕）。缺的 2 条是卡片信息行
与设置页「感谢参与方」入口。分解、`launch accepted=false` 的提示与练习入口已补（2026-12-06：
`actions/inventory.py` 的 `salvage`、`actions/battle.py` 的 notice + `session/store.ts` 保留简报、
`actions/practice.py` + `screens/story/Briefing.tsx` 的「练习模式」；证据 `web/tests/test_salvage_practice.py`、
`web/tests/final_cdp.py`、`web/tests/practice_probe.py`）。指挥官详情六项与装备档案 / 遗物详情已补（2026-12-06：
`screens/facility/CommanderPanel.tsx`、`screens/inventory/GearArchive.tsx`，帧字段 `facility.detail` /
inventory 的 `archive`）。BGM 与「纯前端杂项」那一批也已补；冒险完成总结与启动中遮罩的**面板**也补了；
总结的正文已接后端（route 帧 `summary`），启动遮罩的收起帧也已接 route 帧 `launching`（均 2026-12-06，见 §3）。
所以「完全移植」的剩余工作主要是**打通协议与后端出口**，而不是补界面。

## 2. 剩余项（数量 + 分类）

总数：**❌ 2 条 + ⚠️ 35 条**（清单第 2 节的 32 条可执行口径里，22 条已闭环、10 条仍有工作）。
❌ 的完整清单与「补它要动哪些文件」见 [parity-gaps.md](parity-gaps.md) §3，这里只按类归并：

| 类别 | ❌ 条数 | 代表项 | 主要落点 |
|---|---|---|---|
| A. 旅程创建字段 | 0 | ✅ 已补（2026-12-06，见 parity-gaps §1.12）： 战争迷雾、游戏速度、固定三族工人祝福、扩展商店栏位 / 开局亚顿之矛 / 开局凯瑞甘 | `Runtime/Archipelago/generate.py`、`slay_launcher.py`、`web/frontend/src/screens/setup/` |
| B. 商店 / 仓库信息层 | 0 | ✅ 已补（2026-12-06）：持有 ×N / 等级 / 来源在商店与仓库卡都显示（同一份 `holding_text` / `origin_text`，即 `slay_command_ui.py:219-230` 的原文，仓库行见 `actions/inventory.py` 的 `snapshot()`）；分解已补（`actions/inventory.py` 的 `salvage` + 仓库卡片「分解」，见 parity-gaps §1.6）；装备档案与遗物详情已补（`screens/inventory/GearArchive.tsx`），Esc 三层也已接 | `screens/inventory/index.tsx` |
| C. 指挥官选择页 | 0 | ✅ 已补（2026-12-06）：头像/背景、初始遗物、禁用军需品、特色军需品、特色消耗品、起始单位链接 —— 详情卡挂在设施页的 `facility.detail`；旅程创建页另画指挥官卡片（头像/种族/一句说明/选中态）与「确认 · 开始旅程」页脚 | `screens/facility/CommanderPanel.tsx`、`screens/setup/index.tsx`、`actions/facility.py` 的 `commander_detail()` / `commander_roster()`、`server.py` 的 `GET /commanders` |
| D. 流程反馈 | 0 | ✅ 总结与遮罩收起帧都已闭环（route 帧 `summary` / `launching`，2026-12-06）；面板两条都已补（`screens/home/AdventureSummary.tsx`、`LaunchOverlay.tsx`），遮罩仍缺关卡名与阶段文案 | `session.py` |
| E. 音频 | 0 | BGM 播放/暂停 —— 已补：`server.py` 的 `/theme` + `session/useBgm.ts`（见 parity-gaps §1.3） | `web/tests/bgm_cdp.py`（CDP 证据） |
| F. 主菜单 / 设置小件 | 1 | 设置页「感谢参与方」入口；有存档禁用「开始冒险」与应用/取消 + 15 秒确认已补（`screens/home/index.tsx`、`screens/settings/index.tsx`），「随机命名」此前已补 | `screens/settings/index.tsx` |

⚠️ 的 35 条不算缺失，但「完全移植」同样差一截，按原因归并：

| 组 | 条数 | 内容 |
|---|---|---|
| 音频 / 显示设置只落盘 | 6 | 音效开关、界面音量、分辨率、帧率、按钮音效与悬停皮肤、BGM 的「游戏运行时暂停」 |
| 外壳与导航 | 4 | 顶栏缺运行日志/难度/页面名/菜单按钮、导航整组缺 5 项、「菜单」按钮、页面淡入 |
| 会话与页面 | 3 | 页面可达性、旅程创建页的指挥官简报栏、状态栏文案 |
| 控制台 | 2 | 打开后不聚焦输入框、关闭不回到上一屏 |
| 星图 | 2 | 缩放只有滚轮没有滑杆、商店/仓库入口按钮的可用性只在按钮上接了门槛 |
| 商店 / 仓库 | 6 | 检视栏品质行、移除单位的总费用与资格禁用、消耗品 combat 文案、临时禁用的文案与状态位、奖励卡计数徽章、`[b]` 不加粗 |
| 事件详情 | 2 | `open_link` 富文本半套、`event_detail` 帧无富文本分段 |
| 指挥官 | 3 | 选择页大幅简化、种族/初始兵种只出现在设施页、缺「确认 · 开始旅程」页脚 |
| 进化腔 | 1 | 模块详情面板（3D 层、动画与幼体↔巨兽已接） |
| 旅程创建 | 1 | 缺「难度设定 / 额外设置 / 开发者选项」分组页 |
| 协议帧 | 0 | ✅ 已补（2026-12-06）：`accepted=false` 由 `actions/battle.py` 发 notice（简报留在原地，`session/store.ts`）；`practice_done` 由 `actions/practice.py` 的 pump 翻成 notice |
| 键盘 | 2 | F2/F3 热键没接 `merchant_open` 门槛（按钮已接） |
| 其它 | 2 | 保存旅程无回读校验、旋转星球缩略图仍是 CSS（非 GLSL） |
| 流程反馈 | 1 | 启动中遮罩（收起帧已补 2026-12-06，仍缺关卡名/阶段文案）；冒险完成总结已闭环 |

## 3. 每类的阻塞原因

**技术（协议 / 后端没有入口）** —— 共 0 条（2026-12-06：最后一条 B 类「分解」已补 —— `actions/inventory.py` 的
`salvage` 直接调 `slay_dehaka_genetics.salvage`，返回的文案原样进 notice）。
- A 类与「随机命名」已闭环（2026-12-06）：`generate.py` 收六个键，名字池改为前端本地副本（`screens/setup/names.json`，测试比对），见 parity-gaps §1.12。
- D 类剩下的启动遮罩仍判 ⚠️（收起帧已补）：route 帧 `launching` 来自 `session.py` 的 `launching()`
  （任务还活着且本关 bot 尚未 `setup_done`，与 Kivy `manager.launching` 同一条件：`worlds/sc2/client_gui.py:153/:1695` 置位、
  `slay_command_ui.py:1479-1488` 的 `finish_launching` 看门狗与 `slay_launch.py:380` 的 finally 清掉；翻转由
  `watch_victories` 补发 route 帧），前端 `screens/home/LaunchOverlay.tsx` 从 `launch.accepted` 挂到它变 false；
  仍缺 launch 的关卡名与 `ctx.slay_launch_stage` 阶段文案（`session.py` 里没有 emit 点）。
  `expedition.summary` 已接（route 帧 `summary`，2026-12-06，见 parity-gaps §1.5）。
- F 类的「有存档禁用」已用既有 `/journeys` 端点 + route `stateReady` 补上，不再需要 `hasRun`。

**需要后端数据出口** —— 0 条：C 类六项已闭环（2026-12-06）——`actions/facility.py` 的 `commander_detail()`
把 `slay_commanders.COMMANDERS / supply_groups / forbidden_items` 连同立绘（`/assets/commanders/*`，`server.py:28-34`）
发进 `facility.detail`，前端 `screens/facility/CommanderPanel.tsx` 只排版。

**纯前端** —— 剩 1 条：设置页 credits 入口（卡片信息行已闭环：商店与仓库卡都显示 `holding` / `origin`，2026-12-06）。
B 类的列表视图、商店房间图标、F 类的应用/取消草稿态与有存档禁用已闭环（2026-12-06）。

**资源** —— 0 条：BGM 已补（`server.py` 的 `/theme` 静态路由只挂 `Theme/Music`，播放器是 `session/useBgm.ts`）；`Theme/Audio` 的界面音效仍无人消费。
（进化腔的 3D 分带、分层与动画已接：`scene.js` 收 `layer`，`cycle_clip` / `cycle_stage` / `pick` / `move` 都通了。）

**需人工确认（产品取舍，不是技术障碍）** ——
① ~~商店「列表视图 + 分类总览」~~ —— 已按 Kivy 恢复（视图按钮 + 36 条/页 + 分类分组，见 parity-gaps §1.6）；
② 指挥官选择页是否恢复成 Kivy 那样的全屏页（现在折在旅程创建页的一排按钮里）；
③ ~~战争迷雾 / 游戏速度 / 开局特权三类字段会改变平衡，要不要对玩家开放~~ —— 2026-12-06 已开放（旅程创建页「额外设置」，默认值同 Kivy）；
④ ~~应用/取消 + 15 秒回滚与「即时落盘」二选一~~ —— 已改成草稿态 + 15 秒保留确认（`screens/settings/index.tsx`）；
⑤ 界面音效优先级（BGM 已接，点击/悬停音仍无人消费）。

## 4. 口径与复现

- 统计范围：`parity-gaps.md` §1.1–§1.15 的数据行（§1.16–§1.18 的结论行不计），共 200 行。
- 判定依据一律是**当前源码**的 `文件:行号`；重判的 77 行在 `parity-gaps.md` 里逐行给了 React 落点与判定理由。
- 文档数字门禁：`python web/scripts/check-docs.py` 通过（本文件不含与真源冲突的计数陈述）。
- 2026-12-06 这一批改了产品代码：`screens/inventory/GearArchive.tsx`、`screens/facility/CommanderPanel.tsx`、
  `screens/story/parts.tsx`（`Rich` 的 `onRef`）、`web/backend/slay_web/actions/{inventory,facility}.py`、
  `protocol/events.ts`（只追加）、`fixtures/`、`web/tests/test_gear_l2.py`；两份对账文档只改状态与计数。
## 收尾：按性质分类（比一个总数有用）

第 3 轮结束时的状态。**不要把下面三类混成一个“还差 N 条”**。

### A. 本轮修完的结构性缺口

| 项 | 依据 |
| --- | --- |
| HUD 物资格/遗物格直开详情 | 旧快照 slay_adventure_gear.py:691/707 |
| Esc 三层（详情→档案→仓库） | 捕获闸，未改 ui/Sheet.tsx |
| 选择页指挥官卡 + 「确认 · 开始旅程」页脚 | slay_commander_ui.py:100/130-133 |
| 选择页全屏立绘 + ratio/face_from_top 裁切 | slay_commander_ui.py:281-287 |
| 德哈卡页指挥官卡（此前被分支跳过） | slay_commander_ui.py:224-228 |
| 商店与仓库的「持有/等级/来源」 | slay_command_ui.py:219-230（同一份 holding_text） |
| 冒险完成总结（route.summary 原文 11 行） | slay_expedition.py:1004-1015 |
| 商店/列表视图、启动遮罩、卡片 group、15 秒确认、有存档禁用开始 | slay_command_ui.py:1617-1626/1501-1516、slay_display.py:228-263、slay_theme.py:603 |
| 创建页六项选项 + 随机命名 | slay_launcher.py:1342-1436 |
| 装备档案/详情、指挥官详情 | slay_room_ui.py:192-266、slay_commander_ui.py:120-262 |
| 分解（salvage） | slay_command_ui.py:546-584 |
| 练习模式（此前 Web 根本没有入口） | slay_free_select.py:24-49 + session.py:100-102 |
| launch accepted=false 不静默 | battle.py:177-182 |

### B. 仍然缺（可做，只是没做）

1. ✅ **launch 遮罩的收起帧**（2026-12-06）：route 帧加 `launching`（`session.py` 的 `launching()`：任务还活着且本关 bot 尚未 `setup_done`；
   Kivy `manager.launching` 的同一条件：`worlds/sc2/client_gui.py:153/:1695` 置位、`slay_command_ui.py:1479-1488`
   的 `finish_launching` 看门狗与 `slay_launch.py:380` 清掉；翻转由 `watch_victories` 补发 route 帧），
   `screens/home/LaunchOverlay.tsx` 从 `launch.accepted` 挂到它变 false。
   仍缺：关卡名与 `ctx.slay_launch_stage` 阶段行（launch 帧/route 帧都没有这两个字段）。
2. ✅ **英文单复数**（2026-12-06，按 Kivy 无 plural 机制的最小做法）：`i18n/en.json` 里「数字 + 复数名词」
   的词条改成 `item(s)` / `point(s)` 这类写法（`facility.*` 与 `inventory.countSuffix`），需要 1/多两套语序的
   机制没有引入。证据：`web/tests/polish_cdp.py`（词条代入 1 的静态扫描 + n=1 的设施帧）。TIP_STATUS 只有
   中英两套映射仍未动。
3. **选择页专长 specialty** 未上卡（英文枚举、雷诺为 None，无本地化名）。
4. ✅ **窄屏布局**（2026-12-06）：Kivy 的 narrow 断点是 `slay_commander_ui.py:278` 的 `root.width < dp(1050)`
   （收窄内边距、左栏 61%）；Web 在 `setup.css` 加 900px 断点：立绘 `display:none`、表单满宽，
   宽屏仍保 720px 底。证据：`web/tests/polish_cdp.py`（1100×800 表单 720px + 立绘可见；800×700 满宽 + 立绘收起）。
5. **background_<theme>.png** 未用（立绘已盖满右侧，背景只会藏在表单后）。

### C. 无硬件验证（不是代码缺失）

- 真机 L4 全链路（SC2 启动、战斗、练习打一局、分解真存档、accepted=false 真实触发）。
- 这台机器上做不了：没有存档、没跑通过 --record，所以“真帧”结论仍来自源码 + L2 + fixture。
