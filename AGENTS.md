# AGENTS.md —— 星际尖塔移植项目

动手前先读 [`SOURCE-GUIDE.md`](SOURCE-GUIDE.md)。它写明哪份代码是权威、哪些目录不是这个客户端的界面。

## 三条最短的规则

1. **UI 的权威是 `../基线源代码/Desktop/`**：33 个 `.cs` + 4 个 `.xaml`（`Launcher.csproj`，net7.0-windows / WPF）。
   层级看 `.xaml`，行为与数值看 `.cs`。
2. **协议与数据的权威是 `../基线源代码/Archipelago/*.py`**（`session.py` / `shop.py` / `facility.py` / `route_view.py` / …）。
   帧里有哪些字段，读实现，不要猜。
3. **不要按这些做移植依据**：`*.kv` 与 `slay_*_ui.py`（Kivy 旧界面）、`Desktop/BattleUI/`（SC2 游戏内界面）、
   `Desktop/bin`、`Desktop/obj`（构建产物）、`基线源代码/星际尖塔重构版 (1)/`（旧项目副本）。

## 硬规则

- 一个源码控件对应一个前端控件，不要用一个通用件顶替多个。
- 不自造装饰，每一条都要能指到源码行号。
- 尺寸 1:1（`Width=320` → `320px`）；字体只有 `Microsoft YaHei UI`，根字号 13.5、`ToolTip` 14。
- 浮窗行为照 `OverlayPanel.cs`；Esc 关最上层浮窗，无浮窗时才是「打开菜单」。
