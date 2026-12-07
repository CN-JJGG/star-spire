# 星图节点 RouteNode · 1:1 审计（只读 #08 route-node）

被审对象：`apps/web/src/screens/route/Node.tsx`（连带 `layout.ts` / `Chart.tsx` 的接线）
基线：`../基线源代码/Desktop/RouteNode.cs`、`RouteChart.cs`、`BridgeWindow.xaml`、`BridgeWindow.xaml.cs`、`RouteHud.cs`；协议 `../基线源代码/Archipelago/route_view.py`、`session.py`
方法：逐行对读 + 数值/字符串逐项比对；未运行 GUI、未跑构建。

## 结论

几何、六色、状态文字、名牌与徽章几何全部逐值对上（86/49/108/245/93、ChartInk 六色、alpha 196 底板、八边形/弧线/徽章 path 原文、`名字 · 状态` 提示），**但提示框这一路有 3 处行为不对**：禁用态提示弹不出来、提示皮肤写死 terran、点击后没有一次性锁。整体：可用的 1:1 移植，带 3 个该修的交互缺口，无阻断性缺陷。

### 已核对通过（记录结论，不计入问题）

- `RouteNode.cs:9-11` 四个常量全部在用且数值一致：NodeDiameter 86（layout.ts:11 / Node.tsx:22）、StatusWidth 49（layout.ts:12 / Node.tsx:13）、NameWidth 108（layout.ts:13 / Node.tsx:14）、NodeWidth = 49+86+108+2 = **245**（layout.ts:14 / Node.tsx:87 的 `width: NodeWidth`）、CenterOffset = 49+43+1 = **93**（layout.ts:16，Chart.tsx:261 用 `item.x - CenterOffset`，与 `RouteChart.cs:118 Canvas.SetLeft(node.Button, x-CenterOffset)` 同式）。
- 外层尺寸：`RouteNode.cs:41` 内容 Grid `NodeWidth-2`=243 + NodeButton 模板 `BorderThickness=1`（xaml:49）= 245×88；Node.tsx:87 `width:245 / height:88 / padding:0 / box-sizing:border-box` 对上（全站 `*` 已是 border-box）。
- ChartInk 六色逐个精确（`RouteNode.cs:13-18` → Node.tsx:70 + Chart.tsx:25）：ChartWire #466c83(70,108,131)、Plaque #071422(7,20,34)、Danger #ffb14d(255,177,77)、BossRed #ff6671(255,102,113)、OpenGold #70e0ff(112,224,255)、DoneTeal #52cea8(82,206,168)。
- 名牌底板 alpha **196**：`RouteNode.cs:19 Color.FromArgb(196,6,17,29)` = 0.768627 → Node.tsx:16 `rgba(6,17,29,0.769)`（差 0.0004，肉眼不可分，可接受）。
- 三份 Geometry 原文逐字符一致：BossPerimeterGeo（`RouteNode.cs:21` ↔ Node.tsx:107 的 `M 25,2 L 61,2 84,25 84,61 61,84 25,84 2,61 2,25 Z`）、RiskPerimeterGeo（:22 ↔ :107 `M 10,26 L 20,12 34,6 M 52,6 L 66,12 76,26`）、BossBadgeGeo（:23 ↔ :116）、RiskBadgeGeo（:24 ↔ :116）；描边 2.6/2.8、徽章 24×20 右上角、描边 Plaque + 1px、risk 的 `!` 11px Bold 全部对上。
- 状态列（`RouteNode.cs:89-98` ↔ Node.tsx:90-93）：右对齐、右边距 6、两行（状态 + BOSS/高危）、11px；颜色 LightCyan / DoneTeal / LightSteelBlue 与 accent 色一致。
- 名牌（`RouteNode.cs:115-121` ↔ Node.tsx:40、124-129）：Margin 4,0,2,0 / Padding 6,3,5,3 / 只左边 2px / 圆角 0,3,3,0 / 底色 NameBacking 全部对上；标题 13px、行高 17、MaxHeight 51、open 时 SemiBold、locked 时 LightSteelBlue、其余 AliceBlue 对上；族名 11px LightSteelBlue 对上（拆名逻辑见 layout.ts:159-165，正常输入等价）。
- 状态判定与文案（`RouteNode.cs:37-39` ↔ Node.tsx:70-75）：accent 优先级 boss > risk > open > done > locked；`可选/已完成/未解锁` + ` · BOSS / · 高危` 拼接一致；ToolTip 与无障碍名分别是 `名字 · 状态` / `名字，状态`（`RouteNode.cs:123/125` ↔ Node.tsx:79/85）。
- 启用规则（`RouteChart.cs:190` ↔ Chart.tsx:265）：`open || preview || free`，加上 `Chart.IsEnabled=!running` 的整图锁（`RouteChart.cs:170` ↔ Chart.tsx:208/265）。
- 节点指针几何（`RouteChart.cs:136-149` ↔ Chart.tsx:155-175）、定位（`RouteChart.cs:196 Canvas.SetTop(y-NodeDiameter/2-1)` ↔ Chart.tsx:261）一致。

## 严重

无。没有发现会让节点错位、错色、错状态或发错 action 的问题。

## 中等

### M1 禁用态没有提示框（锁定 / 未解锁 / 整图 running 时）
- 前端：`Node.tsx:79-87`（`<GameTooltip>` 包住 `disabled={!enabled}` 的 NodeButton，工具提示挂在被禁用元素上）；`Chart.tsx:265` 的 `enabled` 含 `!frame.running`，所以 running 期间**所有**节点都 disabled。
- 基线：`RouteNode.cs:123-124` —— `ToolTip = name + " · " + status` 之后紧跟 **`ToolTipService.SetShowOnDisabled(button, true)`**；`RouteChart.cs:190` 把 locked 节点 `IsEnabled=false`，`RouteChart.cs:170` running 时整图 `Chart.IsEnabled=false`。源码作者是刻意让禁用节点照样出提示的。
- 应该是：每一个节点（含锁定、含 running）悬停都能看到「名字 · 状态」。现状：Chromium 对 disabled 表单控件不派发指针事件，Fluent Tooltip 的触发器收不到 hover，锁着的节点没有任何提示；running 期间连 open 节点的提示也一起没了。
- 修法：在 NodeButton 外再包一层承接指针事件的 `<span>`（提示挂 span），或 disabled 时把提示挂到外层容器。
- 待确认：需在 Chromium 里实测一次（同结论见 MUI Tooltip 文档对 disabled 的说明）；本报告未开 GUI 验证。

### M2 提示框皮肤写死 terran，不跟当前阵营
- 前端：`Node.tsx:79` `<GameTooltip frame="tooltip-terran" …>`；Node.tsx 的 props（`Node.tsx:49-65`）里没有 race，组件拿不到阵营。
- 基线：`RouteHud.cs:65` `Application.Current.Resources["GameTipFrame"]="tooltip-"+dockRace;`（`RouteChart.cs:158 RenderRoute` 先调 `RenderLoadout`，所以星图上的提示框就是本局阵营皮）；模板在 `BridgeWindow.xaml:7` 用 `State="{DynamicResource GameTipFrame}"`；缺省值 `BridgeWindow.xaml.cs:17` = `tooltip-lobby`。
- 同仓已有正确写法：`Hud.tsx:270` `frame={`tooltip-${race}`}`，race 由 `Hud.tsx:26-28` 的 dockRace 规则算（protoss/zerg 之外一律 terran，与 `RouteHud.cs:62` 同）。
- 应该是：Node.tsx 也走 `tooltip-${dockRace(frame)}`；现在 protoss / zerg 旅程里，节点提示框是泰伦边框，与同屏 HUD 提示框不一致。

### M3 点击后没有「一次性锁」，同一帧可以连发两次
- 前端：`Node.tsx:84` `onClick={() => onActivate(node.id)}` → `Chart.tsx:267` → `index.tsx:88-94` 直接 `send`；没有任何本地锁，`enabled` 只看 `frame.running`（`Chart.tsx:265`），要等下一帧才变。
- 基线：`RouteChart.cs:194` —— `button.Click += (_, _) => { Chart.IsEnabled=false; Send(new { action=preview?"preview":"select", mission=id }); };`，**点下去先把整图关掉**，直到下一次 `RenderRoute` 的 `RouteChart.cs:170 Chart.IsEnabled=!running` 才恢复。这是源码里防止重复投递的一次性令牌。
- 应该是：点击后立刻锁整图（或至少锁该节点）到下一帧。双击/连点在现在会发两条 select/preview。
- 服务端兜底不完全：`session.py:639-643` 对已变化节点回「节点状态已变化，请重新选择。」，但 **preview 分支跳过这道检查**（`session.py:639` 的 `not preview`），`session.py:658` 的 inspect 也没有；所以连点一个 preview 节点会真的跑两次简报。
- 待确认：以 playtest 双击复现为准（本审计不跑 GUI）。

## 轻微

### L1 `!` 比源码低约 3px（行高是臆造值）
- 前端：`Node.tsx:34` —— `inset:0; fontSize:11; fontWeight:700; lineHeight:20px; paddingTop:3px`。
- 基线：`RouteNode.cs:81-85` —— TextBlock `Margin(0,3,0,0)`，在 24×20 的 Grid 里可用高 17，TextBlock 默认顶端对齐，11px 字从前 3px 开始往下画。
- 应该是：文本盒 17px 高、字形靠上；CSS 用 20px 行盒把字形居中，整体下移约 3px，字形底边会贴到三角形底边（y=18）附近。改成 `lineHeight:"17px"`（或 height:17 且不靠行高居中）更接近。待确认：受具体字体度量影响。

### L2 球面比源码小约 3px，描边由「居中」变「全内描」
- 前端：`Node.tsx:26` `inset:8px + border`（全站 border-box），`Node.tsx:98` `border: 2px|1.5px`。
- 基线：`RouteNode.cs:55-60` —— Ellipse `Margin 8`，`StrokeThickness 2.0/1.5` 的 WPF 描边**跨在** 70 直径的边线上（内外各一半）。
- 应该是：底图可见直径 ≈ 69/70（现 66），描边一半在内一半在外。halo 同理（`Node.tsx:24` inset 4 + 1px 内描 vs `RouteNode.cs:47-54` 1.2 居中描）。差值小但属于「1:1」范围。

### L3 targeting ring 用了 fill 拉伸，源码是 Uniform
- 前端：`Node.tsx:101` `<AssetImage path={TARGETING_RING} …>` 未传 fit，AssetImage 默认 `fit="fill"`（AssetImage.tsx:11/21）。
- 基线：`RouteNode.cs:64` `new Image { Source = targetingRing, … }` 未设 Stretch → WPF 默认 `Uniform`（保比例、居中留白）。
- 应该是：`fit="contain"`。只要该图不是正方形，现在会被拉成 86×86 的椭圆/变形。待确认：`apps/web/public/theme` 是链接，OPS 拒绝跟随，未能读到 `ui_planetpanel_planetselection_selected.png` 的像素尺寸。

### L4 球面加了源码没有的实心底色
- 前端：`Node.tsx:26` `background:"#0b1c2e"`。
- 基线：`RouteNode.cs:55-60` 只有 `Fill=RouteIcon(...)` 的 ImageBrush，没有底色；取不到图标时退的是 `RouteChart.cs:25` 的 `Stars.Source`（星野），不是纯色。
- 应该是：缺图时露出的是星野（或至少不吃这一层自造色）。占位退化的语义在 AssetImage 里已有（#0b1c2e + #395f80 边），这里相当于叠了两层不同的「缺图」。

### L5 光标形状与源码不同（待确认）
- 前端：NodeButton 走 Fluent Button，Node.tsx 未覆盖 cursor（actions.tsx:151-162 也没设）。
- 基线：`BridgeWindow.xaml:49` 的 NodeButton 样式**没有** `Cursor`；同文件 `BridgeWindow.xaml:346` 的 PlayerAction 才显式 `Cursor="Hand"` —— 说明节点保持默认箭头是作者有意的区分。
- 应该是：若 Fluent 默认给 `cursor:pointer`，节点会多出一个源码没有的手形光标。待确认：Fluent v9 的默认 cursor（未实机验证）。

### L6 焦点边框的触发时机不同
- 前端：actions.tsx:161 `:focus-visible` 才亮 `#9de5ff`。
- 基线：`BridgeWindow.xaml:49` 用 `IsKeyboardFocused`；WPF 按钮被鼠标按下时也会取得键盘焦点，所以点过的节点在源码里会亮。
- 应该是：鼠标点击后 web 不亮边框、源码亮。轻微，可不修，但要记录。

### L7 注释里的基线行号大面积对不上
- 前端：`Node.tsx:7、19、21、23、25、27、29、31、33、35、39、41、46、69、74、86、97、104、114`。抽查：说「RouteNode.cs:23 marker」实际是 45-46；「:26-31 halo」实际 47-54；「:39-41 ring」实际 63-64；「:17/19 BossPerimeterGeo」实际 21/22；「:18/20 徽章」实际 23/24；「:63-65 状态列」实际 89；「:85-90 标题」实际 105-110；「:96-102 名牌」实际 115-120。也有对的（如 `:41` 确实指向 `NodeWidth-2`）。
- 基线：`RouteNode.cs` 全文 128 行，实际位置见本报告「已核对通过」。
- 应该是：改成真实行号。审计与后续维护都靠这些引用定位「照抄了哪一段」，错行号会让下一次审计再回查一遍。

### L8 无障碍名可能被播报两遍（待确认）
- 前端：`Node.tsx:79` `relationship="description"` + `Node.tsx:85` `aria-label`，两者内容几乎相同（分隔符一个 `·` 一个 `，`）。
- 基线：`RouteNode.cs:125` 只设 `AutomationProperties.Name`，ToolTip 不是 description 关系。
- 应该是：信息已经全在 label 里，不需要再挂一条重复的 description。低风险。

## 缺失项清单

### D1 节点点击 / 悬停音效没接
- 前端：`Node.tsx` 全文没有 `deck.click(...)`；`Chart.tsx` 也没有。音频层已移植（`audio/deck.ts`，九个 cue 与 `CommandDeck.cs:7` 一致），别的屏是手动接的（`home/index.tsx:252`、`facility/parts.tsx:259/294`、`facility/raynor.tsx:69`）。
- 基线：`BridgeWindow.xaml.cs:34-36` —— 窗口级 `Button.ClickEvent`，`Chart.IsAncestorOf(button) ? ClickCue.CommandCard`；`BridgeWindow.xaml.cs:38-40` —— `MouseEnter` 且 `button.IsEnabled` → `ClickCue.Hover`。即星图节点点一下是 CommandCard、悬停是 Hover。
- 应该是：节点点击 CommandCard、悬停（enabled 时）Hover。待确认：web 是否存在全局委托（本次 grep 未找到 window/document 级监听，倾向「漏接」）。

### D2 键盘 Tab 顺序可能与源码不同（待确认）
- 前端：DOM 顺序 = `Chart.tsx:260` 的 `model.nodes`，即按 fraction 排（layout.ts:121）。
- 基线：按钮加入 Chart 的顺序是建节点时的 rows×lane 顺序（`RouteChart.cs:180-197` 建、`:219 foreach chartNodes.Values 添加），layer 内再按 fraction 排序只影响 `chartLayers` 的绘制/命中，不影响 Tab。
- 应该是：行内 lane 顺序与 fraction 顺序不一致时，两个实现的 Tab 走向不同。多数行两者一致，属边界。

### D3 逐帧重建节点，没有源码的「同一张图就不重画」短路
- 前端：`Chart.tsx:260` 每帧 map 出全部 `RouteNode`，Node.tsx 未 memo。
- 基线：`RouteChart.cs:171` —— `if(graph==renderedGraph && identity==lastFocus)return;` 同图同身份直接返回，节点不重建。
- 应该是：节点数量大或帧频高时，web 每帧重建全部节点（含 SVG path 与两个 svg）。属性能/实现差异，不影响视觉；责任在 Chart.tsx，记录在案。

---
审计范围说明：只读，未修改任何源码；未执行 pnpm / git / GUI。带「待确认」的条目均给出了无法离线判定的具体原因。
