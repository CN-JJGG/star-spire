# 页面清单（Kivy 真页面 → React 落点）

本文件是 `web/scripts/check-pages.py` 的**唯一人工输入**。机器判两件事：

1. Kivy 源码里解析出来的每一个真页面（`add_client_tab` / `destinations` / `Popup(title=...)`），
   必须有一行在「Kivy 出处」列写出它的 `文件.py:行号` 认领；
2. 每一行的「React」列必须写反引号路径且文件真实存在，或者明写 `缺`。

全过打印 `PAGES_OK N/N` 退出 0；任一不满足打印 `PAGES_MISSING` 退出 1。
命中 `check-pages.py` 的 `EXEMPT` 表的条目打 `EXEMPT`（不算通过，也不算失败）。
Kivy 源码不在（干净 checkout）时降级：只判第 2 条。

```
python web/scripts/check-pages.py            # 判定
python web/scripts/check-pages.py --list      # 只列 Kivy 页面与清单覆盖，不做判定
```

## 写这一列的口径

- **Kivy 出处**：`文件.py:行号`（相对 `Runtime/Archipelago`），同一格可以逗号列多个，如 `kvui.py:932,943`。
  「行号」就是那一行 `add_client_tab(...)` / `Popup(title=...)` —— Kivy 是冻结的参考源，行号只在源码被改动时才需要跟。
- **React**：相对 `web/frontend/src` 的路径；目录（`screens/home`）与无扩展名（`screens/home/index`）都能解析。
- **缺** = React 侧没有任何对应界面。这是唯一会让门禁变红的写法，别拿它当"待办"随手写。
- **豁免** = 上游 Archipelago 客户端自带的页面（不是本作 UI）。在 `check-pages.py` 的 `EXEMPT` 表里
  按 `文件.py:行号` 登记理由，清单行照旧留着认领 —— 删行变绿等于把门禁关掉，不许。
- **压进别的页**（把两页做成一页）不写 `缺`，写落点文件并在「备注」写清「压进 X」——
  前提是真的长得出来。逐屏重建时按备注拆开，拆完再改这一行。
- 备注列机器不看，写给人看。

## 页签（Kivy `add_client_tab`）

| 页面 | Kivy 出处 | React | 备注 |
|---|---|---|---|
| 主菜单 | `slay_theme.py:541` | `screens/home/index.tsx` | Kivy 页签名 Slay Home；菜单按钮、行星主视觉都在这一屏 |
| 旅程设置 | `slay_launcher.py:1513` | `screens/setup/index.tsx` | Slay Setup；字段分组见 slay_launcher.py:1226 的三组 |
| 难度设置（统一设置页） | `slay_theme.py:519` | `screens/settings/index.tsx` | Slay Settings；Kivy 把 difficulty/extra/developer 并成一页（:507-515） |
| 选指挥官 | `slay_commander_ui.py:293` | `screens/setup/CommanderScreen.tsx` | Slay Commander；React 是 nav 的 commander 屏，不是页签 |
| 当前航线（星图） | `install_slay.py:1969` | `screens/route/Route.tsx` | 页签由 install_slay.py 打补丁写进 kvui.py，只有装上运行才有，静态解析看不到 |
| 运行日志页签 | `kvui.py:932,943` | `screens/console/index.tsx` | 上游 kvui 的 All/Archipelago 与分模块日志页签；React 合成一条日志流 |
| 命令帮助 | `slay_console.py:93` | `screens/console/HelpDialog.tsx` | min(1000,90%)×min(720,90%)；搜索框 34、关闭按钮 34 |
| Hints 页签 | `kvui.py:946` | 缺 | **豁免**（`check-pages.py` 的 `EXEMPT`）：上游 Archipelago 客户端把 hint 消息单列一页，不是本作 UI；React 没有 hint 这一路帧。补它要先给 backend 加事件名，不在本轮范围。 |
| 设置分组弹窗 | `slay_launcher.py:1457` | `screens/setup/index.tsx` | 没有统一设置页签时的退路（:1438-1466）；React 直接把字段铺在旅程设置页 |

## 导航项（Kivy `slay_theme.destinations`）

| 页面 | Kivy 出处 | React | 备注 |
|---|---|---|---|
| 导航目的地五项 | `slay_theme.py:551,552,557` | `ui/Menu.tsx` | 主菜单/旅程设置/当前航线/难度设置/控制台与运行日志；条目顺序 slay_theme.py:641-667 |
| 导航菜单弹窗 | `slay_theme.py:640` | `ui/Menu.tsx` | Esc / 菜单热键呼出；「主菜单」在有存档时变「关闭当前存档」（:642-647） |
| 保存旅程（命名） | `slay_theme.py:660` | `screens/route/SaveDialog.tsx` | Kivy 直接写盘；React 先问存档名（save_prompt） |
| 顶栏（菜单/旅程设置/当前航线/页名/主菜单） | `slay_theme.py:563,604` | `App.tsx` | destinations 的第二个渲染点；有存档时旅程设置置灰（:521-524） |

## 弹窗与浮层（Kivy `Popup(title=...)`）

| 页面 | Kivy 出处 | React | 备注 |
|---|---|---|---|
| 更新日志 | `slay_home.py:54` | `screens/home/Changelog.tsx` | |
| Wiki | `slay_home.py:81` | `screens/home/index.tsx` | React 不开弹窗，直接 window.open(/wiki/index.html) |
| 语言 | `slay_home.py:94` | `screens/home/Language.tsx` | |
| 鸣谢 | `slay_theme.py:429` | `screens/home/Credits.tsx` | |
| 简报 | `slay_theme.py:665` | `screens/story/Briefing.tsx` | 菜单里的「简报」，经 action briefing 打开 |
| 选择星际2安装目录 | `slay_theme.py:267` | `screens/settings/InstallDir.tsx` | |
| 启动器设置（画面/声音） | `slay_display.py:229` | `screens/settings/index.tsx` | |
| 保留画面设置？ | `slay_display.py:247` | `screens/settings/index.tsx` | 15 秒倒计时，超时按「恢复」处理 |
| 启动中（正在准备旅程） | `slay_launcher.py:1562` | `screens/home/LaunchOverlay.tsx` | |
| 错误弹窗 | `slay_launcher.py:1574` | `ui/ErrorReport.tsx` | Kivy 只是一层可关的 Popup；React 补了返回主菜单/重试连接 |
| 读取存档：没有存档 | `slay_launcher.py:1943` | `App.tsx` | React 是一个面板，空态给「开始新旅程」 |
| 读取存档：列表 | `slay_launcher.py:1969` | `App.tsx` | 行高 64、左对齐（:1973） |
| 商店 / 背包（全屏） | `slay_command_ui.py:327` | `screens/shop/index.tsx` `screens/inventory/index.tsx` | Kivy 一个 CardConsole 两个模式；React 拆两屏 |
| 商店条目详情 | `slay_command_ui.py:156` | `screens/shop/index.tsx` | Kivy 是 .48×.55 弹窗，React 用右侧检视栏 |
| 相关科技 | `slay_command_ui.py:168` | `screens/shop/index.tsx` | 检视栏里的 related[]，点一条发 event_detail |
| 库存条目详情（窄屏弹窗） | `slay_command_ui.py:476` | `screens/inventory/index.tsx` `screens/shop/index.tsx` | .76×.72；React 并入检视栏 |
| 分解普通异虫 | `slay_command_ui.py:568` | `screens/inventory/index.tsx` | 确认框，文案照 Kivy |
| 移除兵种 | `slay_command_ui.py:675` | `screens/shop/index.tsx` | 商店「移除与丢弃」段（shop.sell.* 词条） |
| 正在读取冒险（未就绪） | `slay_command_ui.py:722` | `screens/shop/index.tsx` `screens/inventory/index.tsx` | 压成等待态空屏（shop.waiting / inventory.waiting） |
| 航线状态 | `slay_command_ui.py:1422` | `screens/route/RouteNode.tsx` | 锁定/迷雾节点点击时的原因卡 |
| 冒险完成 | `slay_command_ui.py:1623` | `screens/home/AdventureSummary.tsx` | .65×.85，auto_dismiss=False |
| 事件窗（event_shell） | `slay_room_ui.py:74` | `screens/story/Choices.tsx` | min(670,92%)×min(820,92%)，插画 min(155,15%) |
| 消耗品 / 遗物详情 | `slay_room_ui.py:208` | `screens/inventory/GearArchive.tsx` | gear_details（:192-236） |
| 装备档案 | `slay_room_ui.py:247` | `screens/inventory/GearArchive.tsx` | gear_collection（:238-266） |
| 事件链接：物品/单位详情 | `slay_event_scene.py:203` | `App.tsx` | event_detail 帧 + EventDetail 面板；富文本 [ref=] 已接线 |
| 一攻一防升级（升级项列表） | `slay_event_scene.py:234` | `App.tsx` | 压进通用 event_detail；Kivy 那张升级项列表还没单做 |
| 一攻一防升级：单项说明 | `slay_event_scene.py:232` | `App.tsx` | 同上，压进 event_detail |
| 进化腔（德哈卡 3D） | `slay_dehaka_ui.py:176` | `screens/facility/PrimalChamber.tsx` | 3D 走 /stage/primal/scene.html |

## React 拆出来、Kivy 没有独立页的

| 页面 | Kivy 出处 | React | 备注 |
|---|---|---|---|
| 馈赠目录 | `slay_event_scene.py:203` | `screens/story/GiftCatalog.tsx` | Kivy 在事件窗里按 command 换内容，React 拆成独立组件（App 的 choices 分支） |
| 战利品结算 | `slay_event_scene.py:203` | `screens/story/Supplies.tsx` | 同上，command=reward |
| 设施面板（指挥官/蒙斯克/德哈卡…） | — | `screens/facility/index.tsx` | Kivy 是嵌在航线页里的控件，没有独立 Popup |
| 开发者房间 | — | `screens/developer/index.tsx` | Kivy 只有设置页的开发者选项 |

## 现在的账

- Kivy 解析出 43 个真页面（页签 7 / 导航项 5 / 弹窗 31），清单 45 行逐条认领，没有漏认的。
- 今天跑出来是 `PAGES_OK 45/45`（退出 0），其中 1 行打 `EXEMPT`。
- 唯一一个 `缺` 是 Hints 页签：上游 Archipelago 客户端页面，不是本作 UI，已在 `EXEMPT` 表登记。
  真要补它得动 `web/backend`（新事件名）与 `screens/console`，不在本轮改动范围内。
- 其余「压进别的页」的条目都写在备注里，逐屏重建时按备注拆。
- 还没接进 CI：建议在 `web/.github/workflows/frontend.yml` 里和 check-protocol 并排加一步
  `python web/scripts/check-pages.py`（这份文件不在本轮改动范围，留给维护者）。
