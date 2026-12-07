# 贴皮控件 ui-controls · 1:1 审计（只读 #21）

被审对象：`apps/web/src/ui/{actions,faction,links,tabs,triTabs,Skin,commandSkin}.tsx|ts`（连带 `src/styles/base.css`、`src/styles/tokens.css`，以及 `ui/lobby.tsx` / `ui/primitives.tsx` 里被导出的同类控件）
基线：`../基线源代码/Desktop/BridgeWindow.xaml`、`CommandSkin.cs`、`MenuStyles.xaml`、`SettingsStyles.xaml`、`Facility.cs`、`RouteHud.cs`；协议 `../基线源代码/Archipelago/session.py`
方法：7 份控件源码逐行对读 7 个 XAML Style + 2 个资源字典 + 3 个 .cs 模板；贴图逐张核对 `apps/web/dist/theme/Blizzard`（159 个文件）；未跑 `pnpm`、未开 GUI、未 git。

## 结论

控件层的问题不是「少一个 CSS 类」，而是**三层各写一半、彼此对不上**：组件导出了、props 也对了，但

1. 九宫格核心 `CommandSkin` 在不传 `natural` 时算出**负数切片**，整套贴图边框失效（S1）；
2. `base.css` 的 `.ss-skin` 与控件自己的 Griffel padding 抢同一个元素，`.ss-skin-label { padding: inherit }` 让内边距要么归零要么翻倍（S2）；
3. 基线「没有 down 态」的控件在按下瞬间被 `.ss-skin` 规则整块变透明，而为此准备的 `[data-no-down]` 从没被任何控件设置过（S3）。

计数：**严重 3 · 中等 6 · 轻微 7 · 缺失 6**。

两条流传的「偶然发现」本次证伪 / 重定位：

- 「`.ss-skin-label` 没有 CSS 规则导致文字全错位」——规则**存在**（`base.css:76-86`）。真正的错位来自 `padding: inherit` 与 `.ss-skin{padding:0}` 的冲突，见 S2。
- 「JSX 里写 \uE72E 印出字面量」——本区域源码里**没有**这种写法，唯一出现是注释里的一句说明（`lobby.tsx:126`）；实际锁标是内联 SVG（`lobby.tsx:127-132`）。

### 已核对通过（记录结论，不计入问题）

- `CommandSkin.cs:13-49` 状态→贴图切换表：panel/market-frame、primal-、五阵营、draft、row-、nav-、tooltip- 全部逐条一致（`commandSkin.ts:13-30`）；`sc2_ui_glues_bluebuttons_taskbarsmall{up,over,down,disabled}.png`、`hud_btn_bg_ability_blank`、`ui_battlenet_glues_pageassets_listitem_{normal,hover,selected}`、`ui_battlenet_tooltip_outline`、`ui_tooltip_frame_{terran,zerg,protoss}`、`nav-*`、`Primal/*`、`Factions/*` 在 `dist/theme/Blizzard` 里逐一存在。
- 两套 cap 表（切片 `CommandSkin.cs:44/50-65` ↔ `commandSkin.ts:33-81`；铺开 `CommandSkin.cs:66-77` ↔ `commandSkin.ts:84-94`）逐值一致，且 `commandSkin.test.ts` 覆盖了它们：draft 16 / panel 18 / tooltip 宽÷3 / 其余 12；faction btnX protoss 44 其余 26、y 16；primal 44/36/22/14；tooltip 的 DrawCaps 取切片宽。
- `GoldAction` / `BlueAction`（xaml:16-17 ↔ `actions.tsx:88-115`）：Padding 9,4 · Margin 0,0,3,0 · MinWidth 62 · 三态贴图 `medium{orange,blue}button_{up,over,down}.png`（三张都在 dist）· 禁用 Opacity .55 全部对上。
- `MiniAction`（xaml:345 ↔ `actions.tsx:117-144`）：Padding 9,3 · Margin 0,0,3,0 · MinWidth 55 · FontSize 12.5 · SemiBold · #E3F4FF · hover 变白 · `minibutton_blue_{up,over,down}` 对上。
- `NodeButton` / `PlayerAction`（xaml:49/346 ↔ `actions.tsx:151-180`）：1px 透明边、hover #508EA6、焦点 #9DE5FF、Padding 4,1 对上；`skin={null}` 时 `ActionButton` 仍包 `.ss-skin-label`，等价 XAML 的裸 `ContentPresenter`。
- `ItemAction`（xaml:352-362 ↔ `actions.tsx:184-230`）：Padding 7,5 落在内层、底色 #82081626→`rgba(8,22,38,.51)`、hover #BA0E253A / #7AD7FF、焦点 #9EE6FF、顶部 1px #14FFFFFF 全对。
- `UnitCardAction`（xaml:364-379 ↔ `actions.tsx:234-281`）：#AA06111D / #355A7A / 2px 圆角、Grid Margin 1.5、pressed #EE061422、焦点 #A5ECFF 对上（悬停 Gloss 一项见 M5）。
- `SectorTab` 的 30 / 112 / 14,0 / 2,0（`RouteHud.cs:78` ↔ `tabs.tsx:76-79`）、Rail 72×2 #77DCF2、`Tag=True` 的 #183745 / #BEF2FF / SemiBold（xaml:28 ↔ `tabs.tsx:90-97`）对上。
- `RouteDestination` 的文字底条（xaml:37 Margin 8,6 / #AE071820 ↔ `tabs.tsx:132-144` 的 `rgba(7,24,32,.68)`）与 `DockHover` 逻辑（`RouteHud.cs:20-21` ↔ `Hud.tsx:384-385`）对上。
- `SettingsTab` / `SettingsTabSelected`（xaml:42/43 ↔ `tabs.tsx:7-69`）的 #C9E2F3 / #F1FAFF / MinHeight 30 / 内容 14,0 对上；row-normal / hover / selected 三张贴图都在 dist。
- 三枚三角页签（xaml:347-349 ↔ `triTabs.tsx`）：74/80/98×26 · 13px · SemiBold · Margin 0,0,-8,0 · #C4DCED · 选中 #07192D · `coop-tab-{left,middle,right}-{up,over,selected}` 九张全在。
- `LobbyListItem`（xaml:350 ↔ `lobby.tsx:9-46`）：Margin 2 / 38 高 / FontSize 14 / #CCE2F2 / 内容 12,0 / 选中白+SemiBold / 禁用 .45 对上。
- `FactionButton`（`Facility.cs:42-87` ↔ `faction.tsx:10-43`）：MinHeight 31 · AliceBlue · SemiBold · hover 白 · 禁用 Opacity .45 对上（文字内缩差 1-2px 见 L1）。
- `ProgressBar`（`Facility.cs:422-426` ↔ `faction.tsx:96-127`）：Height 6 · Margin 4,0,4,8 · 前景 accent · 底 #122622 · 无边框 · 圆角 0 对上，且比 WPF 版多了 role / aria-valuenow。
- `MenuLink` / `HomeCommand` 的配色与 hover / focus / pressed 前景（`MenuStyles.xaml:2-25` ↔ `links.tsx`）逐值对上；HomeCommand 的 Marker 5×5 #36BCEB .23、Rule 1px #49A6C4 .28、Label 30/8 边距与按下下移 1px 都对上。

## 严重

### S1 不传 `natural` 时 `caps()` 返回 −1，`border-image-slice` 变成非法值，九宫格整层失效

- 前端：`Skin.tsx:45-51`（`size = natural ?? measured`，非 tooltip 永远是 `undefined` → `caps(state, 0, 0)`）；`commandSkin.ts:54-57`：

```
  x: Math.min(x, Math.floor((width - 1) / 2))   // width = 0 → Math.floor(-0.5) = -1
```

  于是 `capX = capY = -1`；`Skin.tsx:58-62` 写出 `borderWidth: 10px` + `borderImageSlice: "-1 -1 fill"`。
- 基线：`CommandSkin.cs:35-36` 的同一个夹取是 `Math.Min(capX,(bitmap.PixelWidth-1)/2)`，`PixelWidth` 恒 ≥ 1，**永远不会为负**；切片只影响 `CroppedBitmap`，尺寸为 0 的情况在 WPF 里根本不会出现。
- 应该是：宽度未知时不夹取（`width <= 0` 直接返回未夹的 cap），或按 tooltip 那样先量图再渲染。
- 影响：除 `screens/facility/parts.tsx:165,292` 两处显式传了 `natural` 外，**所有** `<CommandSkin state="panel|primal-*|terran-card|row-*">` 与全部 `SkinStack`（SettingsTab / RouteDestination / 三角页签 / FactionButton / DefaultAction / LobbyListItem）都命中。负数是非法 `border-image-slice`（规范只允许 ≥ 0），浏览器会丢弃该声明回落到初值 `100%`，九宫格退化成「整张图塞进四条边」。测试没拦住，是因为 `commandSkin.test.ts` 只测了 `caps(state, 400, 100)`，没有 `(state, 0, 0)` 这一路。
- 待确认：具体视觉（无边框 / 四角拉伸 / 是否透出 `border-color: currentColor` 的字色描边）需在浏览器里看一眼；但「切片为负」本身是确定的。

### S2 `.ss-skin` 与控件自身的 padding 抢同一元素，`.ss-skin-label` 的 `padding: inherit` 使内边距归零或翻倍

- 前端：`base.css:69-74` `.ss-skin { padding: 0 }`；`base.css:76-86` `.ss-skin-label { padding: inherit }`；控件的内边距却写在同一个按钮元素上：`actions.tsx:90`（4px 9px）、`actions.tsx:122-130`（3px 9px）、`faction.tsx:50-61`（10px 18px）、`tabs.tsx:15` 与 `:78`（0 14px）、`tabs.tsx:124`（6px 8px）、`lobby.tsx:17`（0 12px）、`links.tsx:12`（7px 10px）。`base.css:67-68` 的注释写明「内边距交给标签层」。
- 基线：`BridgeWindow.xaml:13` —— `<ContentPresenter Margin="{TemplateBinding Padding}"/>`，Padding 只作用一次、落在 ContentPresenter 的 Margin 上，外壳本身没有内边距。
- 应该是：外壳 padding 恒为 0，标签层拿到组件的那一份内边距（例如把 padding 作为 CSS 变量传给 `.ss-skin-label`），而不是让两边对同一属性竞争。
- 影响：两条规则同元素同特异性（单类），结果取决于样式表注入顺序。base.css 是 `App.tsx:13-14` 的静态导入，Griffel 运行时追加到 head → 实际多半是 **Griffel 胜**：按钮本身吃到 padding，标签再 `inherit` 一遍 → **内边距翻倍**（BlueAction 18px、DefaultAction 36px、LobbyListItem 24px）；若 base.css 胜，则 `inherit` 拿到 0 → **完全没有内边距**，文字贴边。两种都不是 `TemplateBinding Padding` 的单次效果，这正是「文字整体错位」的根因。
- 待确认：实际是翻倍还是归零，需在浏览器里量一次；两者都判为缺陷。

### S3 基线「没有 down 态」的控件，按下瞬间整块贴图消失

- 前端：`base.css:101-107` —— `:active` 时只把 `[data-state="down"]` 置 1，并把 `up` / `over` 置 0；而 `SettingsTab`（`tabs.tsx:34`）、`SettingsTabSelected`（`:65`）、`RouteDestination`（`tabs.tsx:160` 只给 up/over）、`LobbyListItem`（`lobby.tsx:42`）、`FactionButton`（`faction.tsx:39`）、三枚三角页签（`triTabs.tsx:35`）都**不渲染 down 层**。`base.css:121-127` 备了 `[data-no-down]` 规则，但全仓**没有任何控件设置这个属性**（唯一出现是 `actions.tsx:41` 的类型声明）。
- 基线：`BridgeWindow.xaml:18-30 / 31-41 / 42-43 / 347-349 / 350` 这些模板没有 `IsPressed` 触发器 —— 按下时贴图保持 up/over 不变，**不会消失**。
- 应该是：没有 down 层的控件挂 `data-no-down`（`ActionButton` 按 `skin` 是否含 down 自动加），或把 `:active` 规则限定为「存在 down 层时」。
- 影响：点一下 RaceDock 的六个导航钮、设置页每一行、选角页每一行，按钮底图在手按住的 100–200ms 内整块透明，露出背后的深色底。每次点击都闪一次，是当前最容易被用户看见的控件层缺陷。

## 中等

### M1 `Tile` 的 hover / focus / selected 样式写好了但从不挂载

- 前端：`primitives.tsx:60-81` 定义了 `hover`（边框 #8DD5F9）、`focus`（2px）、`selected`（边框 #63CAFF + 文字 #FFFFFF）三条，但 `primitives.tsx:84-91` 只 `mergeClasses(s.root, props.className)`，`selected` 只用来决定要不要画指示条。
- 基线：`BridgeWindow.xaml:48` —— IsMouseOver 改 Rim #8DD5F9；IsKeyboardFocused 改 BorderThickness 2；IsSelected 同时改 Rim #63CAFF、Indicator 可见、Foreground 白。
- 应该是：选中行边框变 #63CAFF 且文字变白；悬停边框变亮；键盘焦点 2px。现状只有底部一条 3px 指示条，其余完全不变 —— 也就是「组件导出了、props 对了、没有任何样式生效」的典型沉默缺失。
- 调用点：`screens/route/Chart.tsx:445`、`screens/shop/index.tsx:319`、`screens/home/index.tsx:434-437`。

### M2 键盘焦点被统一映射成 hover 层，两处与基线不符

- 前端：`base.css:93-100`（`:focus-visible` 与 `:hover` 共用 over 层），局部覆盖见 `tabs.tsx:88`（`box-shadow: inset 0 0 0 1px var(--ss-tile-rim-selected)`）。
- 基线：`BridgeWindow.xaml:42` SettingsTab 的 IsKeyboardFocused → `row-selected`（不是 row-hover）；`:27` SectorTab 的 IsKeyboardFocused → `BorderThickness=1`（沿用暗色 #253D50，不是亮青色环）。
- 应该是：SettingsTab 的 `SkinStack` 需要第四层（focus = row-selected），`base.css` 得允许按控件覆盖 focus 的目标层；SectorTab 的焦点环要么照抄「加粗暗边框」，要么明确记为有意增强（属于可访问性改善，但与本审计的 1:1 前提冲突，需产品决定）。
- 影响：Tab 键走设置页时，当前行的样式与鼠标悬停完全一样，与基线「选中行高亮」的意图相反。

### M3 MenuLink 的焦点下划线永远停在 0.8，`focusOn` 与 `data-link-focus` 没有任何规则消费

- 前端：`links.tsx:27-36` 定义 `focus`（底部 1px #79DBFF）/ `focusHover`(.8) / `focusOn`(1)；`links.tsx:45` 只 `mergeClasses(s.focus, s.focusHover)` 并挂 `data-link-focus`。全仓 grep：`focusOn` 无引用，`base.css` 里没有 `[data-link-focus]` 规则。
- 基线：`MenuStyles.xaml:5` —— IsMouseOver → Focus.Opacity = .8；IsKeyboardFocused → **1**（触发器顺序在 hover 之后，两者同时成立时取 1）。
- 应该是：键盘焦点下划线为 1；只有「仅悬停、未聚焦」时是 .8。现状键盘用户永远看不到最亮那一档，且 `data-link-focus` 这个钩子白留了。

### M4 默认按钮的禁用态没有使用专用 disabled 贴图

- 前端：`faction.tsx:66-74` `DefaultAction` 固定 `SkinStack up="up" over="over" down="down"`，禁用时只靠 `base.css:93-107` 的 `:not([data-disabled])` 屏蔽 hover/active，再降 `--ss-disabled-opacity`（.55）+ 换字色。
- 基线：`BridgeWindow.xaml:14` —— `IsEnabled=False` 时 `Skin` 的 **State 直接换成 `disabled`**，用的是 `sc2_ui_glues_bluebuttons_taskbarsmalldisabled.png`（该图**在 dist 里存在**），Foreground #8999A4。
- 应该是：禁用时 up 层换成 `"disabled"`（`commandSkin.ts:13-30` 已支持，能拼出这张图）。现状禁用按钮显示的是 up 贴图压暗，菱形高光位置与原图不同，和 WPF 并排能看出差别。

### M5 UnitCardAction 悬停时 Gloss 不变色，令牌定义了没人用

- 前端：`actions.tsx:261` `gloss` 固定 `rgba(255,255,255,0.149)`（≈ #26FFFFFF），悬停规则里没有它。
- 基线：`BridgeWindow.xaml:374` —— IsMouseOver 时 `Gloss.BorderBrush = #60A8ECFF`（同时 Frame 底色 #DC0C2438、边框 #8AE3FF）。
- 应该是：悬停时顶部 1px 高光换成 #60A8ECFF。`tokens.css:94` 已经定义了 `--ss-unit-card-gloss-hover: rgba(168,236,255,0.38)`（正好 0x60 / 0xA8 / 0xEC），**但这个令牌全仓无人引用** —— 又是「值都备好了、规则没写」。

### M6 Fluent 的 transparent appearance 自带 hover 底色，压在贴图之上

- 前端：所有贴皮控件都走 `ActionButton`（`actions.tsx:49-65`），内部 `appearance="transparent"`；Fluent v9 的 Button 对 transparent 也有 `:hover { background-color: var(--colorSubtleBackgroundHover) }`，其特异性（类+伪类）高于控件 root 里那句单类 `background: transparent`。
- 基线：WPF 模板只有 `CommandSkin` / `Image` 一层，鼠标移上去不会出现灰色底衬。
- 应该是：给贴皮按钮显式压掉 Fluent 的 hover / active 背景（例如在各 root 里写 `:hover { background-color: transparent }`，或不走 `appearance` 这条路）。
- 影响：S1 让九宫格中心透明之后，这层灰底会直接透出来，看起来像「按钮底色变了」；即使 S1 修好，半透明边缘也会叠色。
- 待确认：需在浏览器里确认 Fluent 的 hover 规则确实命中（本审计未开 GUI）。

## 轻微

### L1 FactionButton 的文字内缩比基线多 2 / 1 px

- 前端：`faction.tsx:14` `padding: "4px 10px"`。
- 基线：`Facility.cs:52` 模板里 ContentPresenter 的 Margin 是 `8,3,8,3`；`Facility.cs:82` 的 `Padding=10,4` 在模板里**没有被使用**（模板没有 TemplateBinding Padding）。
- 应该是：8 / 3。现状 10 / 4，多出 2px 横、1px 纵。

### L2 导出的 `OfficerTile` 少了 `ss-officer-normal`，悬停时两张框叠着

- 前端：`lobby.tsx:118-124` —— normal 框只有 `s.frame`，hover 框才有 `ss-officer-hover`；`base.css:116-119` 靠 `.ss-officer-normal` 在悬停时把 normal 藏掉。
- 基线：`BridgeWindow.xaml:351` 是**换 Source**（只有一个 Image），不存在叠图。
- 应该是：normal 框加 `ss-officer-normal`。在用的 `screens/setup/CommanderScreen.tsx:516` 自己写的版本是对的（加了该类），所以问题只在这个导出件上 —— 谁下次直接 import `OfficerTile` 就会踩到。

### L3 RouteDestination 的 `minWidth: 76` / `height: 34` 在基线里找不到出处

- 前端：`tabs.tsx:120-122`。
- 基线：`BridgeWindow.xaml:31-41` 的 Style 没有 Width / Height / MinWidth；`:469-470` 六个按钮放在 `UniformGrid Rows="1"` 里均分宽度，高度由 RaceDock（`:466` 51 高）减去边框与 `Margin 5,3` 得出。
- 应该是：高度 34 可视为等价推导（51−1−2×3−1 ≈ 34），但 `minWidth` 是新增约束；调用点又统一传了 `flex: 1`（`Hud.tsx:393-416`），窗口很窄时 6×76=456 会把 UniformGrid 的均分变成溢出。
- 待确认：1280 宽下无差别，缩到最小宽度 820 时需实测。

### L4 死代码：`plateImage` / `SkinRenderArgs` / `RenderArgs` / `edges` / `sliceCap` 再导出

- 前端：`Skin.tsx:77-89`（`SkinRenderArgs`、`plateImage`、`export { sliceCap }`）、`actions.tsx:19-21`（`@deprecated RenderArgs`）、`commandSkin.ts:96-100`（`edges`）。
- 基线：`CommandSkin.cs:78-84` 的 `Edges` 是 OnRender 的必需步骤；浏览器用 `border-image-width` 已经承担了这件事，`edges` 没有调用点（只有测试在测它）。
- 应该是：删除或明确标注「仅测试 / 仅文档」。留着的风险是有人以为状态层还走 render-prop，而那套已经废弃（`actions.tsx:16-21` 的注释自己都写了「新代码不要用它」）。

### L5 三角页签的 `-8px` 负边距可能给两遍

- 前端：`triTabs.tsx:16` `margin: "0 0 -8px 0"`，调用点又传 `style={{ marginRight: "-8px" }}`（`CommanderScreen.tsx:381-389`）。
- 基线：`BridgeWindow.xaml:347-349` 只有 Style 里的 `Margin 0,0,-8,0` 一份，XAML 调用处（`:409`）没有再写 Margin。
- 应该是：只剩一份。内联 style 会覆盖类里的 margin，实际是 -8 还是两者叠加取决于 Griffel 生成顺序 —— 需实测三枚页签的总宽是不是 74+80+98−16。

### L6 HomeCommand 的逗号选择器在 Griffel 里可能只有前半段被作用域化

- 前端：`links.tsx:72` `":focus-visible .ss-home-marker, :focus-visible .ss-home-rule"`。
- 基线：`MenuStyles.xaml:20` 一个触发器同时设两个元素的 Opacity = 1。
- 应该是：拆成两条键（`":focus-visible .ss-home-marker"`、`":focus-visible .ss-home-rule"`），避免嵌套选择器只给第一段加 `&` 前缀导致第二段失配。
- 待确认：Griffel 对带逗号的嵌套键的处理未在本仓库验证（未跑构建）。

### L7 注释里的行号引用错位

- 前端：`tabs.tsx:71` 的段落注释写「BridgeWindow.xaml:18-30 SectorTab」，而 30 / 112 / 14,0 / 2,0 实际来自 `RouteHud.cs:78`（`tabs.tsx:76-79` 各行的尾注确实写对了）。
- 基线：`BridgeWindow.xaml:18-30` 只定义颜色与模板；`RouteHud.cs:78` 才有 `tab.Height=30; tab.MinWidth=112; tab.Padding=(14,0,14,0); tab.Margin=(2,0,2,0);`。
- 应该是：注释同时标两处，避免后续「照 XAML 改」的人把尺寸删掉。

## 缺失项（规则 / 样式根本没写）

### X1 `.ss-skin` 没有任何「禁用态」视觉规则

`base.css:87-127` 只做了 `:not([data-disabled])` 的**排除**，没有一条规则在 `[data-disabled]` 时换 disabled 贴图或降透明度。禁用效果全靠各控件自己写（`faction.tsx:62`、`actions.tsx:84`、`tabs.tsx:95`、`lobby.tsx:29`），`_disabled` 贴图（`sc2_ui_glues_bluebuttons_taskbarsmalldisabled.png`）因此从未被使用。基线见 `BridgeWindow.xaml:14`。

### X2 `[data-no-down]` 规则是死的

`base.css:121-127` 写了两条，`actions.tsx:41` 声明了类型，但**没有任何组件设置该属性**（grep 全仓仅这两处）。这是 S3 的直接成因。

### X3 `data-link-focus` 没有对应 CSS

`links.tsx:45` 挂了属性，`base.css` 里没有任何 `[data-link-focus]` 选择器；`links.tsx:36` 的 `focusOn` 类同样无人使用。M3 的直接成因。

### X4 Tile 的三条状态样式没有调用点

`primitives.tsx:76-78` 的 `hover` / `focus` / `selected` 从未被 `mergeClasses`；`--ss-tile-rim-hover`、`--ss-tile-rim-selected`、`--ss-tile-fg-selected` 三个令牌因此只有 `selected` 那半个在别处（SectorTab 焦点环）被借用。

### X5 三个令牌定义了却无人引用

- `tokens.css:94` `--ss-unit-card-gloss-hover`（→ M5）
- `tokens.css:134` `--ss-settings-row-height: 30px`、`:135` `--ss-settings-row-padding: 0 14px` —— `tabs.tsx:11,15` 反而硬编码了同样的值。令牌与实现会各自漂移，改令牌不生效。
- 对照组：`--ss-tile-rim-selected` 名义上属于 Tile，却被 SectorTab 的焦点环借用（`tabs.tsx:88`），语义已经串了。

### X6 `skinFile` 的 `disabled` 分支没有消费者

`commandSkin.ts:13-30` 能把 `"disabled"` 拼成 `…taskbarsmalldisabled.png`，`CommandSkinState` 也列了它（`Skin.tsx:8`），但全仓没有任何控件在禁用时切到这个 state（见 M4）。测试也没有覆盖这个分支（`commandSkin.test.ts` 只测了 up / down / panel / row / nav / tooltip / draft / primal / faction 九种）。

---

## 附：导出控件 ↔ 基线 Style 对照表

| 导出 | 文件 | 基线 | 结论 |
|---|---|---|---|
| `ActionButton`（内核） | actions.tsx:49-65 | xaml:11-15 | S1 / S2 / M6 |
| `GoldAction` | actions.tsx:108-115 | xaml:16 | 通过（S1/S2/M6 通用） |
| `BlueAction` | actions.tsx:113-115 | xaml:17 | 通过（S1/S2/M6 通用） |
| `MiniAction` | actions.tsx:134-144 | xaml:345 | 通过（S1/S2/M6 通用） |
| `NodeButton` | actions.tsx:166-169 | xaml:49 | 通过 |
| `PlayerAction` | actions.tsx:177-180 | xaml:346 | 通过 |
| `ItemAction` | actions.tsx:216-230 | xaml:352-362 | 通过 |
| `UnitCardAction` | actions.tsx:265-281 | xaml:364-379 | M5 |
| `FactionButton` | faction.tsx:34-43 | Facility.cs:42-87 | L1 + S3 |
| `DefaultAction` | faction.tsx:66-75 | xaml:11-15 | M4 + S3 |
| `ProgressBar` | faction.tsx:96-127 | Facility.cs:422-426 | 通过 |
| `MenuLink` | links.tsx:40-48 | MenuStyles.xaml:2-7 | M3 + X3 |
| `HomeCommand` | links.tsx:85-94 | MenuStyles.xaml:8-25 | L6 |
| `LobbyListItem` | lobby.tsx:34-46 | xaml:350 | S1 + S3 |
| `OfficerTile` | lobby.tsx:99-135 | xaml:351 | L2 |
| `Tile` | primitives.tsx:84-91 | xaml:48 | M1 + X4 |
| `SettingsTab` | tabs.tsx:25-38 | xaml:42 | M2 + S1/S2/S3 |
| `SettingsTabSelected` | tabs.tsx:56-69 | xaml:43 | S1 / S2 / S3 |
| `SectorTab` | tabs.tsx:101-113 | xaml:18-30 + RouteHud.cs:78 | M2 + S3 + L7 |
| `RouteDestination` | tabs.tsx:152-164 | xaml:31-41 | S1 / S3 + L3 |
| `InfoSkin` / `UnitSkin` / `SupplySkin` | triTabs.tsx:42-54 | xaml:347-349 | S1 / S3 + L5 |
| `CommandSkin` | Skin.tsx:32-75 + commandSkin.ts | CommandSkin.cs:13-84 | **S1** + X6 |
| `SkinStack` / `PlateStack` | Skin.tsx:96-132 | —（WPF 用触发器换 Source） | S1 / S3 的放大器 |

## 建议修复顺序

1. S1（`caps` 的负夹取）—— 一行改动，恢复全部九宫格。
2. S3 + X2（`data-no-down` 由 `ActionButton` 按有无 down 层自动设置）—— 点击不再闪。
3. S2（padding 归一处，标签拿变量而不是 `inherit`）—— 所有贴皮按钮文字归位。
4. M1 / M4 / X6（Tile 状态类接线；禁用态切贴图）。
5. 其余按档位排。
