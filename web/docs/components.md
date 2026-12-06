# 组件化契约（UI 复用层）

> 结论先说：**这是 React，但不是"每个屏各写一套 HTML"** —— 屏幕级区块集中在 `src/ui/`，
> 屏内只留布局与业务。这一层是本次重构的质量线，改 UI 前先读这一页。

## 为什么会有这一页

Kivy 那边 `slay_command_ui.CardConsole` **一个类同时服务商店与仓库**。
迁移时五个代理并行开发，各自照着同一份源码写了一遍 —— 结果是
`shop__grid / inv__grid`、`shop__pages / inv__pages`、`shop__search / inv__search`
三对几乎逐行相同的实现。这不是"不会写组件"，是**并行开发的必然产物**，所以要用约定收口。

## 已有控件

| 控件 | 文件 | 对应 Kivy | 用法要点 |
|---|---|---|---|
| `Panel` | `ui/Panel.tsx` | `slay_theme.panel()` | 面板底纹（default/flat/accent） |
| `Button` | `ui/Button.tsx` | `CommandButton` | default/primary/link |
| `Icon` | `ui/Icon.tsx` | `texture()/local_icon()` | 走 `/assets/icons/<名>`，缺图回落 ◆ |
| `Sheet` | `ui/Sheet.tsx` | `Popup` | 全屏遮罩 + Esc；焦点陷阱在外壳 |
| `Card` | `ui/blocks.tsx` | `CardConsole` 的卡片 | icon/title/badge/desc/meta/status/actions/quality/layout(grid·stack·reward)/onSelect |
| `CardGrid` | 同上 | `CardConsole` 网格 | 最小宽 220、行高 205 |
| `SearchField` | 同上 | 搜索框（高 40） | 受控 value/onChange |
| `Pagination` | 同上 | 翻页行（高 32） | page/pages/onChange |
| `Tabs` | 同上 | 分类页签（高 42） | items/active/onChange，vertical 支持侧栏 |
| `LockBanner` | 同上 | 战斗锁提示条 | 文案由调用方给 |
| `Empty` | 同上 | 空态文案 | |
| `Field` | 同上 | `slay_display.open_settings` 的输入行 | label/hint/value/onChange/type(text/number/range)/options(select)/disabled |
| `Toggle` | 同上 | `CheckBox` 行（宽 44） | checked/onChange/label/hint/disabled |
| `qualityOf()` | 同上 | `item_color` 的品质分档 | common/rare/epic/legendary → 描边 |

## 规则

1. **不许在屏里重写上面这些块**。需要"看起来差不多但不一样"的卡片，先加参数，不要复制。
2. **新增通用件的判据**：两个以上屏会用到，且描述的是"一块界面"（不是一次业务）。放 `ui/`。
3. **屏内 CSS 只写本屏特有布局**（例如星图的画布定位、简报纸栏宽度）；通用外观一律在 `ui/*.css`。
4. **内联 style** 只允许用于**运行时几何**（`transform`、动态宽高）；静态样式写进 CSS。
5. 表单原语已统一为 `Field` / `Toggle`（见上表）；新增表单不要再写裸 `<input>/<select>/<input type="checkbox">`。
   需要 `<select>` 时给 `Field` 传 `options`，不要自己写下拉框。

## 迁移进度

| 屏 | 状态 | 说明 |
|---|---|---|
| inventory | ✅ 已迁 | 113 行，通用块全部走 `ui/blocks`（参考实现） |
| shop | ✅ 已迁 | 删掉约 30 行重复 CSS；屏级只留覆盖（`.shop .block-card__actions .shop__detail`） |
| story（gift/supplies/choices） | ✅ 已迁 | 卡片走 `Card`（`layout="reward"` / `"stack"`）/ `CardGrid`；简报四页签走 `Tabs`（horizontal）；空态 `Empty` |
| facility | ✅ 已迁 | `parts.Card` → `SectionCard`（章节框语义）；锁条 `LockBanner`、空态 `Empty`，CSS 净 −5 行 |
| settings | ✅ 已迁 | 下拉/滑杆走 `Field`、开关走 `Toggle`、侧栏走 `Tabs`（vertical） |
| setup | ✅ 已迁 | 计数控件 `Field`+`Button`，模块 `Panel`，种族/指挥官 `Toggle` |
| console | ✅ 已迁 | 命令输入 `Field`、帮助搜索 `SearchField`、无匹配 `Empty`；`HELP_ZH` 未改 |
| home / route | — | 星图节点与主菜单是**画出来的**（canvas 等价物），不属于"区块"，不强行套 Card |

## 现状度量（迁移前，供对比）

- 44 个 TS/TSX 文件、约 6,961 行（含 CSS）、**32 个导出组件**。
- 原语层原来只有 4 个（Button/Panel/Icon/Sheet）。
- 屏内裸 `<button>` 15 处、裸 `<input>/<select>` 23 处、内联 `style={{}}` 12 处。
- `__card`/`__grid`/`__detail` 在 5 个屏里重复；`__pages`/`__search` 在 shop 与 inventory 里完全重复。

迁移完成后这些数字必须下降：共享控件 ≥ 10 个、屏内重复的卡片/分页/搜索样式为 0。

## 2026-12 迁移记录：表单原语 + story / settings / setup / console

### 新增控件（追加，未改动已有控件的 API）

| 控件 | 度量 / 对齐 | 参数 |
|---|---|---|
| `Field` | `slay_display.open_settings` 的输入行：高 32、边框 `var(--edge)`、focus 转 `var(--accent)` | label / hint / value / onChange / type（text·number·range）/ options（select）/ disabled / ariaLabel |
| `Toggle` | Kivy `CheckBox` 行：控件宽 44 | checked / onChange / label / hint / disabled |

两者都带 `aria-*`：`Field` 的 label 用 `htmlFor` 绑定、hint 用 `aria-describedby`；
`Toggle` 用 `role="switch"` + `aria-checked`。尺寸差异（设置页 36、计数控件 36）留在各屏 CSS。

### 各屏迁了什么

- **story**：`GiftCatalog` / `Supplies` / `Choices` 的卡片骨架改 `Card`（`layout="reward"` / `"stack"`：徽章走 `badge`、
  图标走 `icon`、按钮走 `actions`），网格改 `CardGrid`，空态改 `Empty`；简报四页签改 `Tabs`（horizontal）。
  屏内 CSS 只剩 180/260 高、头图/字号与固定宽度（底纹在 `Card` 的 `reward` 变体里）。
  简报没有卡片（Kivy 是 `row()` 列表），只迁了四页签与空态；`row()` 是单屏列表布局，按规则留在 `story.css`。
  可点卡片仍是原生 `<button>`，内部改用 `span` 承载标题/正文，避免 `p/h3/div` 嵌进按钮的无效 HTML。
- **settings**：4 个下拉、2 个滑杆改 `Field`（select 走 `options`，range 走 `type="range"`）；
  2 个复选框改 `Toggle`；侧栏 5 个页签改 `Tabs`（vertical）。
- **setup**：`CountControl` 的输入框 + 范围提示改 `Field`（hint 内联），预设仍走 `Button`；
  玩家名 / 存档名 / Seed / 难度下拉 / 8 个数字字段走 `Field`；指挥官与 3 个种族走 `Toggle`；
  难度滑杆与自定义难度开关也走 `Field`/`Toggle`；模块容器本来已是 `Panel`。
- **console**：命令输入改 `Field`（Enter 提交），帮助弹窗搜索改 `SearchField`，无匹配改 `Empty`；
  `help.ts` 的 `HELP_ZH` 28 条文案一字未动。

### 度量（四个目录：story / settings / setup / console）

| 指标 | 迁移前 | 迁移后 |
|---|---|---|
| 裸 `<input>/<select>` | 20 | **0** |
| 裸 `<button>` | 5 | 2（快捷键捕获、更新日志折叠——都是非表单的特殊交互） |
| `__card` 卡片骨架重复 | 2 处（gift / supply 各一份：flex+gap+padding+底纹+边框） | **0**（骨架在 `Card`，屏内只留尺寸/底纹） |
| 共享控件条目 | 12 | 14（+Field +Toggle） |

裸表单控件的统计口径：`screens/{story,settings,setup,console}` 下匹配 `<(input|select)` 的行数；
`ui/blocks.tsx` 里的实现不算（那是原语本身）。
