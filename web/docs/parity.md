# 渲染对齐（Kivy → React）

## 度量规则

- Kivy `dp(x)` 在默认密度下 = x 像素 → **CSS 一律 1:1 抄写源码数字**（`dp(34)` → `34px`）。
- 颜色必须走 `tokens.css` 的 `--accent/--surface/--base/--text/--edge/--muted/--gold/--danger/--ok`，
  对应 `slay_theme.PALETTES`（terran/zerg/protoss 三套用 `[data-theme]` 切换）。
- 图标/贴图一律 `/assets/icons/<文件名>`（与 Kivy 同一批 slay_assets 文件），不要在 `src/` 里复制图片。
- 字体：`--font-display` = SC2 Eurostile，`--font-body` = Noto Sans CJK（`/fonts/*.otf`）。
- 文案：中文原文照抄 Kivy 源码里的 `lang('en','中文')` 右侧，或 session.py 的 emit 文案。

## 允许不等价的地方（写进文件头注释）

| Kivy 做法 | React 做法 |
|---|---|
| canvas 指令画按钮/面板（`Color+Line+Rectangle`） | CSS 渐变 + border + box-shadow |
| 自写 GLSL 球体（`slay_home.build_home`） | CSS 径向渐变 + 缓慢旋转的 conic 高光，或 three.js（如果数值必须一致） |
| CRT 扫描线叠层（`slay_room_ui.display_filter`） | 一层 `repeating-linear-gradient` + `@keyframes` 位移 |
| 全局 hover 命中测试（`slay_theme._hover_controls`） | CSS `:hover` |
| 中文断行 `slay_text.py` | `line-break: strict; word-break: keep-all` |

## 逐屏对照表

| 屏 | Kivy 源 | 关键数值 |
|---|---|---|
| 星图 | `slay_command_ui.build_chart` / `decorate_node` | 节点 205×165，层距 235（无尽 205），层内间距 228+，缩放 0.05–1.5，名称牌 `BorderImage` 边 8 |
| 主菜单 | `slay_home.build_home` | 菜单项高 40，字号 20/16，前言框 padding 22，spacing 12 |
| 商店 | `slay_command_ui.open_console` | 卡片网格最小宽 220，页签高 36 |
| 事件 | `slay_room_ui.event_shell` / `slay_event_scene` | 弹窗 min(670, 92% 宽) × min(820, 92% 高)，插画高 min(155, 15% 高)，选项行 90 |
| 简报 | `slay_mission_briefing.open_briefing` | 星球缩略图 160 高 |
| 设施 | `slay_commander_ui` / `slay_mengsk_statecraft.ui_snapshot` | 开关行 44 宽，模块高 110/148 |
| 进化腔 | `slay_dehaka_ui` + `Theme/Commanders/primal/scene.html` | 3D 走 iframe `/stage/primal/scene.html` |
| 控制台 | `slay_console.attach_console` | 页签高 36，帮助弹窗 min(1000,90%) × min(720,90%) |
