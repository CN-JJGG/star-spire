# 迁移状态表（Kivy → React）

口径：**屏幕有 React 等价物** + **无头截图验收过** + **门禁绿** 才算完成。
每行只写事实，不写"应该可以"。

## 界面模块

| Kivy 模块 | 行数 | React 等价物 | 截图验收 | 备注 |
|---|---|---|---|---|
| `slay_home.py` | 303 | `screens/home` | ✅ | 前言正文待协议字段；更新日志/语言并入设置页 |
| `slay_command_ui.py` | 1745 | `screens/route` + `screens/shop` | ✅ | 连线/无尽分页/节点 selected 由 wave2 补 |
| `slay_console.py` | 136 | `screens/console` | ✅ | HELP_ZH 28 条逐字 |
| `slay_commander_ui.py` | 317 | `screens/facility` | ✅ | |
| `slay_mengsk_statecraft.py`（UI 部分） | ~1772 | `screens/facility/Panels` | ⚠️ | 明细字段大量 `TODO(protocol)` |
| 雷诺悬赏板 | — | `screens/facility/Panels`（bounty 段） | ✅ | **本快照里 Kivy 没有悬赏面板**（`slay_raynor_bounty.py` 只有数据层，UI grep 0 命中）→ 这是**新增界面**，不是移植；文案取自 `snapshot()` 字段与后端语义 |
| `slay_dehaka_ui.py` | 1055 | `screens/facility/PrimalChamber` | ⚠️ | 3D 用现成 `/stage/primal/scene.html`；拖拽未迁移 |
| `slay_mission_briefing.py` | 394 | `screens/story/Briefing` | ✅ | |
| `slay_event_scene.py` | 360 | `screens/story/Choices` | ✅ | 富文本链接未迁移 |
| `slay_room_ui.py` | 266 | `screens/story` + `ui/` | ✅ | CRT 用 CSS 动画 |
| `slay_battle_supplies.py` | 389 | `screens/story/Supplies` | ⚠️ | 奖励帧无 fixture，未单独截图 |
| `slay_adventure_gear.py`（UI 部分） | 825 | `screens/shop` + wave2 `GiftCatalog` | ⚠️ | 齿轮条与馈赠分页 wave2 补 |
| `slay_adventure_shop.py` | 334 | `screens/shop` | ⚠️ | 锁定 / 移除 / 丢弃已接线；刷新与扩栏沿用帧报价 |
| `slay_setup_layout.py` | 104 | `screens/setup` | ✅ | |
| `slay_display.py` | 264 | `screens/settings` | ✅ | 音量仅落盘，无人消费 |
| `slay_hotkeys.py` / `slay_hotkey_profiles.py` | 1192 | `screens/settings`（热键页） | ⚠️ | 只做了选择与校验；SC2 热键档由后端负责 |
| `slay_catalog_ui.py` | 968 | 不需要 | — | 数据管线（SQLite/XML），不是界面 |
| `slay_endless_ui.py` | 103 | — | — | 旧存档兼容适配器 |

## 后端 / 承载

| 项 | 状态 |
|---|---|
| 传输层（WS ⇄ session.py JSON 行） | ✅ `web/backend/slay_web/{server,session_proc,hub}.py` |
| 会话启动路径 | ✅ `slay_web/entry.py`（显式摆好 `sys.path` 后 `runpy` 执行根 `session.py`，cwd=RUNTIME）。实测：给不存在的存档目录，子进程仍能完成导入并按协议吐出 `{"event":"error",…}`，说明导入链与 JSON 通道都通 |
| 后端去 Kivy 依赖 | ✅ `KIVY_FREE_OK`；且**真实入口链**（`entry.py` → `runpy session.py` → 导入全部 handler）实测 0 条 Kivy 日志（唯一残留是 `event_copy.link/option_markup` 的惰性 `escape_markup`，只在生成事件文案时才导入）；第二轮退役复核：含 Kivy 模块 27（可达 22）、不可达 5、**可搬 0**（见 `kivy-retirement.md` §7） |
| `session()` 671 行拆分 | ✅ `session.py` 817→367，`web/backend/slay_web/actions/` 8 个模块 + 42 项 dispatch 表；字符串常量黄金检查 missing=0；门禁与冒烟复跑绿 |
| 桌面承载（替换 .NET exe） | ⏳ wave2 `host` |
| 视觉基线 + CI | ✅ 10/10 已刷新（2026-12-06，build → update → check 全绿） |
| 真机帧录制（`--record`） | ✅ 工具就绪，缺一次真机会话 |
| 协议四方对齐门禁 | ✅ `scripts/check-protocol.py`（19 events / 53 actions） |

## 未完成项的唯一阻塞点

1. **真机帧**：设施/蒙斯克/进化腔/奖励的字段形状只能靠 `--record` 跑一次真实会话校准。
2. **Kivy 删除**：要等 `KIVY_FREE_OK` 之后才能从启动链里摘掉 `slay_theme.install` / `SC2Manager` 的 monkeypatch。第二轮复核（§7）：UI 簇仍挂在 `session.py:39/81/159`、`worlds/sc2/client.py:1143/1836/1887`、`worlds/LauncherComponents.py:269` 这 7 条惰性边上；退役要先切这些根/上游分支，不能靠移动。
3. **打包**：`web/dist` + 后端进便携树、版本号与 `SlayRelease.json` 对齐 —— 依赖 1、2 的结论。
   **发布运行时 2026-12-05 已端到端验证**：瘦身后 `IMPORT_OK`、`RELEASE_SELFCHECK_OK`、
   无 kivy 运行时下事件房间路径 `KIVY_GUARD_OK`、`SELF_CHECK_OK`（证据与复现见 `packaging.md`）。
