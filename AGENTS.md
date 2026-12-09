# AGENTS.md —— 星际尖塔客户端

动手前先读 [`SOURCE-GUIDE.md`](SOURCE-GUIDE.md)。它写明哪份代码是权威、哪些目录不是这个客户端的界面。

## 当前阶段：美化（2026-12 起）

界面进入**美化阶段**，**不再要求与基线 UI 一致**：

| 维度 | 依据 |
|---|---|
| 视觉（布局、配色、字体、控件样式、动效） | **设计稿**。可自由调整，落点是 `apps/web/src/ui/` 与 `apps/web/src/styles/tokens.css` |
| 行为（路由、动作/帧字段、Esc 与浮窗语义、面板显隐、键盘） | **仍以基线为准**，见下面第 2 条 |
| `docs/parity/` 的审计条目 | 只对**功能类**问题有效；像素/间距类偏差不再作为待办 |

主菜单已改用 [monohud](https://github.com/jshguo-labs/monohud) 组件库（`apps/web/src/ui/monohud.ts` 是接入层），
其余屏仍是自制贴皮控件；后续视觉统一以设计稿为准。

## 三条最短的规则

1. **行为与协议的参照是 `../基线源代码/Desktop/`**：33 个 `.cs` + 4 个 `.xaml`（`Launcher.csproj`，net7.0-windows / WPF）。
   路由、状态机、字段、键盘语义从这里读；**视觉不再要求 1:1**。
2. **协议与数据的权威是 `../基线源代码/Archipelago/*.py`**（`session.py` / `shop.py` / `facility.py` / `route_view.py` / …）。
   帧里有哪些字段，读实现，不要猜。
3. **不要按这些做移植依据**：`*.kv` 与 `slay_*_ui.py`（Kivy 旧界面，**已从仓库删除**，只剩旧副本里有）、`Desktop/BattleUI/`（SC2 游戏内界面）、
   `Desktop/bin`、`Desktop/obj`（构建产物）、`基线源代码/星际尖塔重构版 (1)/`（旧项目副本）。

## 硬规则

- 控件化：一个视觉控件对应一个 `ui/` 导出组件，屏里只组合不手写样式；新控件要加到 `ui/index.ts`。
- 视觉参数集中在 `styles/tokens.css`；组件里不写颜色字面量。
- 新增装饰/交互必须有设计依据（设计稿或 monohud 的既有组件），不做即兴发挥。
- 浮窗行为照 `OverlayPanel.cs`；Esc 关最上层浮窗，无浮窗时才是「打开菜单」。
- 不回归功能：任何视觉改动都要让 `pnpm -C apps/web build` 与 `npx vitest run` 通过，并出图自检。
