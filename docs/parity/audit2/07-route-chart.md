# 星图区域（route-chart）源码一致性审计 — 只读审计员 #07

范围：`apps/web/src/screens/route/Chart.tsx`（452 行）、`apps/web/src/screens/route/layout.ts`（165 行）；相邻但不在本次计数内的 `Node.tsx` / `Hud.tsx` / `index.tsx` 只在必要时引用。
基线（唯一权威）：`../基线源代码/Desktop/RouteChart.cs`（231 行）、`RouteNode.cs`、`RouteHud.cs`、`Encounter.cs`、`Landing.cs`、`BridgeWindow.xaml`、`BridgeWindow.xaml.cs`。
协议：`../基线源代码/Archipelago/session.py`（route 帧）、`route_view.py`（chart 字段）。
本报告只读，未改动任何源码。行号为当前工作树（2026-12-07）实测。

## 结论

几何与常量几乎逐值对上（三重 clamp、层高 165、节点 245、容器 `max(360, 层数×165+56)`、贝塞尔半径 43 与控制柄 `min(72, Δy×0.44)`、`.05–1.5` 与 `1.12^(delta/120)` 全在），但**交互有三处方向性问题**：滚轮缩放方向与基线相反、`running` 锁把基线仍允许的平移/缩放/悬停一起锁死、自由选关过滤后不清选中会试玩到「不是高亮那一关」；此外换图时强制回 1 倍、缩放按钮步长、悬停命中偏移与基线不等价。

> 已核对通过（不计入问题）：`NodeDiameter 86 / StatusWidth 49 / NameWidth 108 / NodeWidth 245 / CenterOffset 93`（layout.ts:11-16 ↔ RouteNode.cs:9-11）；`height = max(360, rows×165+56)` 与 `minimumLaneWidth = 24 + 最宽层×(245+8)`（layout.ts:98-100 ↔ RouteChart.cs:177-178）；`left = CenterOffset+12 / right = width-(NodeWidth-CenterOffset)-12` 与三重 clamp `min(maxX, max(prev+253, left+(right-left)×fraction))`（layout.ts:103-127 ↔ RouteChart.cs:108-122）；层按 layer 降序、层内先 lane 后 fraction（layout.ts:95,110-121 ↔ RouteChart.cs:175,181,198）；`y = 63 + row×LayerPitch`（layout.ts:111 ↔ RouteChart.cs:186）；连线端点收在半径 43、控制柄 `min(72, |Δy|×0.44)`（layout.ts:78-84 ↔ RouteChart.cs:130-134）；缩放 `clamp(current×1.12^(delta/120), .05, 1.5)`（Chart.tsx:22-23,125 ↔ RouteChart.cs:51）；视口渐变四色标与 alpha、两张底图 opacity .88/.27、扇区条/缩放台的 padding-margin-圆角-描边（Chart.tsx:40-73,197-203 ↔ xaml:91-95,102,108）；扇区背景 act→文件映射的三个键（Chart.tsx:32-36 ↔ RouteChart.cs:91）；RouteIcon 五种 kind 与星球回落 `planet_trev`（layout.ts:28-43 ↔ RouteChart.cs:15-22）。

---

## 严重

1. **滚轮缩放方向与基线相反**
   前端 `Chart.tsx:147`（`zoomAt(..., event.deltaY)`）→ `Chart.tsx:125`（`1.12^(delta/120)`）。
   基线 `RouteChart.cs:35-38`（`ZoomChart(..., e.Delta)`）、`RouteChart.cs:49-51`。
   WPF 的 `e.Delta` 向上滚为正（放大），浏览器 `deltaY` 向上滚为负。同一个手势：基线放大、前端缩小。应该是把 `deltaY` 取反（或统一成「上滚 = 正」）再进公式；现在整张星图的滚轮方向是反的。

2. **`running` 时把整张星图（平移 / 滚轮缩放 / 悬停高亮）一起锁死，基线只锁节点点击**
   前端 `Chart.tsx:205-209`（`style={frame.running ? { pointerEvents: "none" } : undefined}`，作用在 `scroller` 上；`:265` 节点再叠一层 `!frame.running`）。
   基线 `RouteChart.cs:170`（`Chart.IsEnabled = !running`，只禁用 **Canvas 及其子按钮**）；`ChartScroll` 上的 `ChartWheel/ChartDown/ChartMove/ChartUp`（`RouteChart.cs:35-75`）保持可用，`InspectChartPointer`（`RouteChart.cs:136-149`）也不受 IsEnabled 影响。
   应该是：只让节点不可点（前端 `:265` 已做到），`scroller` 不要整体 `pointer-events:none`；否则战斗启动/进行中无法拖动查看地图、无法缩放、看不到相邻航线高亮 —— 而基线正是允许「边打边看航线」的。

3. **自由选关过滤后不复位选中项，可能试玩到「不是高亮那一关」**
   前端 `Chart.tsx:418-422`（`selected` 初值 0，`rows` 随 query 变化但 `selected` 不变）、`Chart.tsx:428-432`（没有第 `selected` 行时不高亮任何项）、`Chart.tsx:437-445`（`const row = rows[selected] ?? rows[0]`）。
   基线 `Encounter.cs:15-20`（`Filter()` 每次 `list.ItemsSource = ...` 后立刻 `list.SelectedIndex = 0`）、`Encounter.cs:22-26`（`list.SelectedValue` 取 mission）。
   应该是：每次筛选后把选中项复位到 0（当前是「无高亮 + 发第一行」或「高亮行与发出行不一致」两种错法）。

---

## 中等

1. **换图 / 换扇区时强制把缩放回到 1 倍，基线保留当前倍率**
   前端 `Chart.tsx:108-118`（identity 变化 → `scaleRef.current = 1; setScale(1)`，随后按未缩放坐标定位 `focusRef.current - clientHeight*0.68`）。
   基线 `RouteChart.cs:216-228`（RenderRoute 只重排，不动 `ChartTransform`；定位用 `focus*ChartTransform.ScaleY - ViewportHeight*.68`）；只有「定位当前」才归 1（`RouteChart.cs:43-47`）。
   应该是：换图保留倍率，纵向定位按 `focus × 当前 scale` 计算。现在放大看图层后切扇区会被强行拉回 1 倍，并且基线那句 `*ScaleY` 在前端等于恒乘 1。

2. **缩放按钮按 ±120 算，基线是 ±140**
   前端 `Chart.tsx:307`（`-120`）、`Chart.tsx:313`（`120`）。
   基线 `RouteChart.cs:40-41`（`ZoomChart(center, 140)` / `-140`）。
   应该是 ±140（`1.12^(140/120)≈1.1426`，现在是每档 `1.12`）。

3. **滚轮 delta 未归一化成「一格 = 120」**
   前端 `Chart.tsx:147`。
   基线 `RouteChart.cs:36,51`（WPF 每格恒 ±120）。
   应该是把浏览器 deltaY 折算成 ±120 的整数格（Chromium 常见 100/120、Firefox 按行），否则不同设备/浏览器的缩放比不一致。（`docs/parity/route-story.md` M6 已登记，仍存在。）

4. **悬停命中与缩放锚点漏掉「内容居中」的横向偏移**
   前端 `Chart.tsx:160-161`（`x = (scrollLeft + clientX - rect.left)/scale`）、`Chart.tsx:127`（缩放锚点同式）、`Chart.tsx:256`（内容用 `marginLeft = max(0,(size.w - width*scale)/2)` 居中）。
   基线 `RouteChart.cs:53-58`（`ChartScroll.TranslatePoint(cursor, Chart)` 与反向 `Chart.TranslatePoint(logical, ChartScroll)`，天然含对齐偏移）、`RouteChart.cs:138`（`e.GetPosition(Chart)`）。
   应该是：命中与锚点减去 `marginLeft`（`x = (scrollLeft + clientX - rect.left - marginLeft)/scale`）。`width ≥ size.w`，所以只有缩小到 `scale < size.w/width` 之后才会显现：整张图右移半屏，悬停会在错误的节点上点亮相邻航线，缩放时画面也会轻微漂移。

5. **开发者事件浮窗的流程与基线不同：基线是「下拉选择 → 进入事件」，前端是「点哪条立刻发」**
   前端 `Chart.tsx:377-405`（每条 `BlueAction` 的 onClick 直接 `send({action:"start_developer_event"})`）。
   基线 `Encounter.cs:34-50`（`ToolWindow("触发开发者事件",470,300)` + `ComboBox{MinHeight=34,Margin=0,12,0,16}` + `ActionButton("进入事件")`）。
   应该是：一个列表选择区 + 一个「进入事件」确认钮；现在没有「进入事件」这一步，误点即触发。

6. **扇区背景三张图在构建产物里都不存在（待确认）**
   前端 `Chart.tsx:32-36`（`assets/commanders/background_swarm|void|nebula.png`）、`Chart.tsx:199`。
   基线 `RouteChart.cs:89-95`（`OfficerImage(file,1920)`）、`Landing.cs:16-21`（`<slay_assets>/commanders/<name>.png`）。
   事实：`apps/web/dist/assets/commanders/` 只有 9 张（6 个指挥官头像 + 3 张种族图），没有 `background_*`；仓库里 `public/` 为空（assets 已 gitignore），本机也没有 `D:/tmp/bsp1/.../slay_assets` 可核对；`scripts/sync-assets.py:35-38` 只整目录同步，不做筛选。
   **待确认**：发布包里是否真有这三张图。若没有，act 2/3/4 的扇区底图会一直是 `AssetImage` 的占位块（`ui/AssetImage.tsx:35-49`），而基线的对应图是存在的。

7. **首次挂载时可能在错误的视口宽度上做居中（待确认）**
   前端 `Chart.tsx:79`（初始 `size = {w:820}`）、`Chart.tsx:97-105`（ResizeObserver 才有真实宽度）、`Chart.tsx:108-118`（identity effect 只跑一次，`rAF` 里用 `scrollWidth - clientWidth` 居中）。
   基线 `RouteChart.cs:151-154`（SizeChanged 重排）、`RouteChart.cs:221-228`（`BeginInvoke` 在布局完成后居中）。
   应该是：真实宽度到位后再定位（或让该 effect 依赖 `size.w` 首次变化）。**待确认**：ResizeObserver 回调与 `requestAnimationFrame` 的先后在某些挂载路径下可能恰好让首帧用 820 宽算居中，之后不会再重算（identity 不变）。

---

## 轻微

- **同层连线的切线方向在 Δy=0 时不同**：前端 `layout.ts:74` `Math.sign(deltaY) || 1`；基线 `RouteChart.cs:126` `Math.Sign(delta.Y)` 此时给 0。应该是保留 0（横向弧线而不是强制向下弯）。（`route-story.md` m1 已登记。）
- **拖拽阈值写死 4px**：`Chart.tsx:230`；基线 `RouteChart.cs:69` 用 `SystemParameters.MinimumHorizontal/VerticalDragDistance`（系统值，DPI 无关单位）。高 DPI 下不等价。（m2 已登记。）
- **拖拽光标 `grabbing`**：`Chart.tsx:41`；基线 `RouteChart.cs:71` `Cursors.ScrollAll`（四向箭头）。（m4 已登记。）
- **两个开发者按钮左右顺序反了**：前端 `Chart.tsx:289-301` 在右对齐组里先「自由选关」后「触发事件」（从左到右为 自由选关 / 触发事件）；基线 `BridgeWindow.xaml:100-101` 两个 `DockPanel.Dock="Right"` 依次入队，最右是「自由选关」，其左是「触发事件」。应该是 `触发事件` 在左、`自由选关` 在最右。
- **扇区页签与「定位当前」少了点击音**：`Chart.tsx:283`（扇区只 `send`）、`Chart.tsx:178-187`（定位当前无 `deck` 调用）；基线 `RouteHud.cs:74`（`deck.Click(ClickCue.Zoom)` 后再发 sector）、`RouteChart.cs:47`（`deck.Click(ClickCue.Zoom)`）。
- **锁定节点读不到名字（待确认）**：`Chart.tsx:265` 让 `enabled=false` → `Node.tsx:80-88` disabled 按钮包在 `GameTooltip` 里；基线 `RouteNode.cs:123-124` 显式 `ToolTipService.SetShowOnDisabled(button, true)`。**待确认**：Fluent 的 disabled 按钮是否仍触发 hover；若不触发，锁着的关卡名就永远看不到（基线能看）。
- **缺图回落与基线不同**：`layout.ts:25,41-42` 遇缺图由 `AssetImage` 给占位块；基线 `RouteChart.cs:25` 回落 `Stars.Source`（星野底图）。（m8 已登记。）
- **`routeIcon` 多了一步 `trimEnd()`**：`layout.ts:29`；基线 `RouteChart.cs:14` 只做 `Regex.Replace(mission, @" \((Terran|Zerg|Protoss)\)$", "")`。世界名带双空格时基线查不到星球表（回落 `planet_trev`），前端能查到。差异很小，但确实不是同式。
- **`splitFaction` 的括号优先级与基线不同（待确认）**：`layout.ts:160-163` 取 `max(lastIndexOf('（'), lastIndexOf('('))`；基线 `RouteNode.cs:101-104` 优先找全角 `'（'`，找不到才退回半角 `'('`。名字里同时出现两种左括号时结果会不同。**待确认** 是否有意修正。
- **没有 `ChartCaptureLost` 的等价处理**：`Chart.tsx:239-247` 只在 `pointerup/pointerleave` 收尾；基线 `RouteChart.cs:81-84` 在丢失鼠标捕获时清 `chartDown/dragging/Cursor`。窗口失焦或指针被系统抢走时，前端可能停在 `dragging` 状态（光标一直是 grabbing，直到下次离开）。
- **`developer_play` 的 `windowed` 写死 false**：`Chart.tsx:444`；基线 `Encounter.cs:25` 取 `displayOptions.GameWindowed`。前端注释已说明 Web 端无画面选项，属已知降级。
- **选关列表没有键盘导航**：`Chart.tsx:428-432`（`Tile` 的 onClick 切 `selected`，方向键/Enter 不生效）；基线 `Encounter.cs:14` 是 `ListBox`，方向键可移动选择。应该是列表能键盘选（或直接复用 `Strip`/`ListBox` 控件）。
- **重定位 identity 多算了 `viewAct`（待确认）**：前端 `Chart.tsx:89-92`（`chart ids|sector|viewAct`）；基线 `RouteChart.cs:168`（`name|sector|missions ids`，不含 viewAct）。同 id 换扇区时前端会重新居中，基线不会。**待确认** 这算有意修正还是抄错。
- **扇区背景解码宽度**：`Chart.tsx:199` 直接加载原图；基线 `RouteChart.cs:94` `OfficerImage(file,1920)` 限定 `DecodePixelWidth=1920`。属性能项，视觉一致。

---

## 缺失项清单

1. 滚轮「一格 = ±120」归一化与方向（严重 1 / 中等 3）—— 基线 `RouteChart.cs:35-36,51`。
2. `running` 时仍允许平移 / 缩放 / 悬停（严重 2）—— 基线 `RouteChart.cs:35-75,136-149,170`。
3. 自由选关筛选后选中复位（严重 3）—— 基线 `Encounter.cs:19`。
4. 换图保留缩放倍率、定位按当前 scale（中等 1）—— 基线 `RouteChart.cs:216-228`。
5. 缩放按钮 ±140（中等 2）—— 基线 `RouteChart.cs:40-41`。
6. 居中内容下的命中/锚点偏移（中等 4）—— 基线 `RouteChart.cs:53-58,138`。
7. 开发者事件「下拉选择 → 进入事件」两步（中等 5）—— 基线 `Encounter.cs:39-43`。
8. 扇区背景三张图（中等 6，待确认）—— 基线 `RouteChart.cs:91-94`。
9. 点击音 `deck.Click(ClickCue.Zoom)`（轻微）—— 基线 `RouteChart.cs:47`、`RouteHud.cs:74`。
10. 禁用节点的 ToolTip（轻微，待确认）—— 基线 `RouteNode.cs:124`。
11. `ChartCaptureLost` 等价（轻微）—— 基线 `RouteChart.cs:81-84`。
12. `SystemParameters` 拖拽阈值（轻微）—— 基线 `RouteChart.cs:69`。
13. 选关列表的键盘导航（轻微）—— 基线 `Encounter.cs:14`。

**计数：严重 3 · 中等 7 · 轻微 14 · 缺失项 13。**
