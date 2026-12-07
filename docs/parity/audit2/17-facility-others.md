# 审计 #17 — facility-others（凯瑞甘 / 阿塔尼斯 / 蒙斯克 / 斯托科夫 / 德哈卡）

**被审对象**：`star-spire/apps/web/src/screens/facility/{kerrigan,artanis,mengsk,stukov,dehaka}.tsx`；
这五屏共用 `facility/parts.tsx`、`facility/index.tsx`、`facility/types.ts`，凡影响这五屏的共用件问题一并记入并标「共用件」。

**基线（唯一权威，只读）**：`基线源代码/Desktop/Facility.cs`、`BridgeWindow.xaml`、`RouteHud.cs`、`Market.cs`、
`CommandDeck.cs`、`BridgeWindow.xaml.cs`；协议：`基线源代码/Archipelago/facility.py`、`session.py`。

## 结论

**数值层几乎无可指摘**：标题 / owner / 六个强调色 / 皮肤前缀 / 渐变角 / 两栏星数（凯瑞甘 4.3:5.7、阿塔尼斯 4.7:5.3）/ 蒙斯克 4+3 列与 compact 开关 /
阿塔尼斯四道同心弧、四色、座次点圈数与角度 / 斯托科夫三培养皿的文案与「2%·3%」算式 / 点数条颜色与高度，逐值都能指回源码行。
**但外壳与交互层不合格**：设施路由既没有 54px 顶栏也没有 51px 底部导航（屏里还空出 54px），玩家进了设施没有返回路径；
通用按钮把 Navigation 音效套到了每一颗按钮上（购买会连响两声）、页签状态不跨进出保留、物品 ToolTip 固定用 lobby 皮肤；
德哈卡用独立路由顶掉了 FacilityPanel 内的覆盖层。**结论：不合格。**

数量：**严重 2 · 中等 4 · 轻微 7**。

---

## 严重

### S1 设施路由没有 54px 顶栏与 51px RaceDock，屏内却空出 54px —— 进去以后没有返回路径
- 前端：`facility/index.tsx:31-39`（`root` = `position:absolute; inset:0; top:"var(--ss-panel-offset)"`，该令牌 = 54px，
  见 `styles/tokens.css:109`）；`index.tsx:80-102` 的整棵树只有 `tint / FacilityHeader / body`，
  **没有 `<Hud/>` 也没有 `<RaceDock/>`**。全仓只有 `route/index.tsx:71,97` 与 `story/index.tsx:990,1015` 渲染这两块。
- 基线：`BridgeWindow.xaml:54` —— 顶栏 `Border Height="54"`（菜单 / 日志 / 标题 / 军费）常驻；
  `BridgeWindow.xaml:466-470` —— `RaceDock Height="51"`（Grid.Row=2，星图/商店/军备库/设施/帝国财政/帝国政策）在设施面板下方仍然可见；
  `Facility.cs:184` —— `DockSelection(NavFacility)` 负责点亮「设施」那一格；`RouteHud.cs:56-57` 甚至把该格文案换成 `FacilityTitle(cmdId)`（"凯瑞甘进化腔" 等）。
- 应该是什么：设施屏必须复用 `<Hud/>` + `<RaceDock frame=… active="facility"/>`，内容区从 54px 起、底部让出 51px；
  当前那 54px 是**空白**（页面底色），底部完全无导航 —— 用户点进设施后只能靠浏览器后退离开，基线不存在这种死路。

### S2 德哈卡：用独立路由顶掉了 FacilityPanel 内的覆盖层，设施外壳与退出落点都不对
- 前端：`facility/index.tsx:76-78` —— `if (frame.commander === "dehaka") return <Navigate to="../primal" replace />;`；
  `facility/dehaka.tsx:1-8` —— 组件直接 `return null`，且**没有任何文件 import 它**（死代码）；
  `primal/index.tsx:265-279` —— 原始进化腔是 `position:absolute; inset:0` 的整屏。
- 基线：`Facility.cs:206-210` —— `if (id == "dehaka") { OpenPrimal(msg, running); return; }`，而它之前已经
  `FacilityPanel.Visibility = Visible`、`DockSelection(NavFacility)`、写好 owner/标题/皮肤（`:183-196`）；
  `BridgeWindow.xaml:256` —— `PrimalStage` 是 FacilityPanel 内的 `Grid.RowSpan="2" Panel.ZIndex="2"` 覆盖层（盖住 94px 横幅，但盖不住全局 54px 顶栏与 51px 底座）；
  `Facility.cs:98-103` / `:107-113` —— 进腔发 `primal_open`（带 visit），离开时 `IsVisibleChanged` 发 `primal_close` 并 `chamberPage.Leave()`；
  `Facility.cs:211` —— 下次进设施才把 PrimalStage 收起。
- 应该是什么：德哈卡仍然是「设施屏」：进设施 → 在设施内容区渲染进化腔覆盖层（保留顶栏/底座、点亮设施格），退出覆盖层 → 仍在设施面板，不换路由。
  现状：`replace` 把 `/facility` 从历史里抹掉，退出进化腔落到星图或更早的页面；且 `primal` 路由既无顶栏也无底座（与 S1 同源）。
  **待确认**：若产品已决定原始进化腔走独立路由，则至少要在该路由补回 `<Hud/>`/`<RaceDock/>`，并让「离开」回到设施而不是上一页。

---

## 中等

### M1 每一颗 FactionButton 都先播一次 Navigation；购买/加点再叠 Upgrade，重置则连响两次
- 前端（共用件）：`facility/parts.tsx:255-259` —— `onClickCapture={() => deck.click("Navigation")}` 写在**通用按钮**上，对所有使用处生效。
- 基线：`Facility.cs:454-457`（购买只 `deck.Click(ClickCue.Upgrade)`）、`:492`（重置只 `Navigation`）、`:523-526`（加点只 `Upgrade`）、
  `:247-260` / `:379-392`（页签才 `Navigation`）。`FactionButton` 本身（`:78-86`）不发声。
- 应该是什么：把 `onClickCapture` 从通用件删掉；只在页签（Facility.cs:251 / :383）与「重置加点」（:492）显式播 `Navigation`，购买/加点保持只播 `Upgrade`。
  现状：买一件军需会先响 nav 再响 upgrade；按「重置加点」会响两次 nav（capture + `parts.tsx:544`）。

### M2 斯托科夫页签不跨「进出设施」保留（基线是 BridgeWindow 的实例字段）
- 前端：`facility/stukov.tsx:40-44` 读 `tabs.culture`；状态挂在 `facility/index.tsx:56` 的 `useState`，随设施屏卸载一起丢。
- 基线：`Facility.cs:376` —— `bool cultureTab;` 是 `BridgeWindow` 的字段，只在切换页签/进设施时被读改，进出设施不重置（`:379-392`）。
- 应该是什么：页签状态提到会话级（store / 上层 provider），离开设施再回来仍是上次那一页。
  现状：从「感染培养处」切去星图再回设施，回到「斯托科夫进化腔」；且 `index.tsx:20-21` 的注释声称"M13 判它必须跨进出保留"，实现只做到了"屏内保留"。

### M3 切换页签不滚回顶部（基线每次 Select 都 ScrollToTop）
- 前端：`facility/stukov.tsx:53-58` —— `setCultureTab` 只改状态，`index.tsx:86` 的滚动容器没有复位。
- 基线：`Facility.cs:385-390` —— `Select(bool culture)` 里 `FacilityScroll.ScrollToTop(); FacilityContent.Children.Clear();`。
- 应该是什么：切页签时把滚动容器 `scrollTop = 0`（在设施屏里暴露一个 ref 或用 `key` 重挂载滚动容器）。
  现状：在进化腔页往下滚到一半，切到培养处，视口停在页面中段。

### M4 卡片 ToolTip 固定用 `tooltip-lobby`，基线按当前阵营换皮
- 前端：`facility/parts.tsx:414` —— `<GameTooltip relationship="description" …>` 不传 `frame`；
  `ui/primitives.tsx:198-199` 默认 `frame = "tooltip-lobby"`。
- 基线：`BridgeWindow.xaml:6-9` —— ToolTip 模板的皮肤取 `{DynamicResource GameTipFrame}`；
  `RouteHud.cs:63-65` —— 每次 route 帧把 `GameTipFrame` 设为 `"tooltip-" + dockRace`（terran / protoss / zerg）。
  凯瑞甘与德哈卡是 zerg、阿塔尼斯是 protoss（`Backend/slay_commanders.py:10-14`），三屏的工具提示皮都应是 `tooltip-zerg` / `tooltip-protoss`。
- 应该是什么：设施屏把当前指挥官种族传下去（或按 `frame.commander` 推），`GameTooltip` 用 `tooltip-<race>`；现状五屏全部是 lobby 的靛色底皮。

---

## 轻微

### L1 斯托科夫「感染点数」进度条少 4px 上间距
- 前端：`facility/stukov.tsx:100` —— `<ProgressBar … margin="0 4px 8px" />`（上 0 / 左右 4 / 下 8）。
- 基线：`Facility.cs:422-426` —— `new ProgressBar { …, Margin = new Thickness(4, 0, 4, 8) }`（上 4 / 左右 4 / 下 8）。
- 应该是什么：`margin: "4px 4px 8px 4px"`。标题与条之间少了 4px，整页比基线紧一档。

### L2 加点面板头行的间距被加了两次（12 → 24）
- 前端：`facility/parts.tsx:193-194` —— `traitsHead { …, gap:"12px" }` **且** `traitsLevel { …, marginRight:"12px" }`。
- 基线：`Facility.cs:496-499` —— `lvlStack.Margin = new Thickness(0,0,12,0)`，DockPanel 右侧只停靠按钮，间距就是 12。
- 应该是什么：删掉 `gap` 或 `marginRight` 之一。现状进度条右端离「重置加点」24px，基线是 12px。

### L3 进设施没有 220ms 淡入
- 前端：`facility/index.tsx:80-102` —— 直接渲染，无进场动画。
- 基线：`Facility.cs:178-182` —— 面板由隐到显且 `AnimateMenu` 为真时 `CommandDeck.Reveal(FacilityPanel)`（`CommandDeck.cs:163-168`：220ms 0→1 透明度）。
- 应该是什么：设施面板首挂载时补一条 220ms 的 opacity 过渡（尊重 `prefers-reduced-motion`）。

### L4 SectionHeader 右侧小标签底色 0.157 vs 40/255 = 0.15686
- 前端：`facility/parts.tsx:149` —— `rgba(200, 220, 255, 0.157)`。
- 基线：`Facility.cs:126` —— `Color.FromArgb(40, 200, 220, 255)`。
- 应该是什么：肉眼不可辨，仅登记；若要 1:1 用 `rgba(200,220,255,0.156863)`。

### L5 `dehaka.tsx` 是死文件
- 前端：`facility/dehaka.tsx:1-8` —— 导出 `DehakaFacility`，但 `facility/index.tsx:8-13` 的 import 里没有它，文件不参与任何渲染路径。
- 基线：`Facility.cs:206-210` 的行为实际落在 `index.tsx:76-78`。
- 应该是什么：删掉该文件（或用它承载 S2 的覆盖层），不要留一个"注释说实现、代码返回 null"的入口误导后续审计。

### L6 FactionButton 禁用态：只叠了 0.45 透明度，Fluent 自带的 disabled 前景色可能盖掉基线的 AliceBlue（待确认）
- 前端：`facility/parts.tsx:235`（`disabled: { opacity: 0.45 }`）+ `:253` 把 Fluent `Button` 的 `disabled` 属性原样传下去。
- 基线：`Facility.cs:61-66` —— 禁用只 `Opacity = 0.45`，前景仍是 `Brushes.AliceBlue`。
- 待确认：Fluent v9 的 disabled 会把前景改成它自己的 `colorNeutralForegroundDisabled`（本仓令牌 #8999A4，`tokens.css:12`），若确实生效，
  禁用按钮的文字是灰蓝而不是"半透明的浅蓝"。需要实机截图（或 DevTools 看 computed color）才能定性。

### L7 `bonuses` 的帧形状前后不一致（待确认，且基线同样会炸）
- 前端：`facility/types.ts:69` 声明成 `{ terran:number; zerg:number; infested:number }`，`stukov.tsx:45,89` 按对象取；
  但仓里的会话样例 `apps/web/src/fixtures/session.jsonl:22` 里 `"bonuses"` 是**两个中文字符串的数组**。
- 基线：`Facility.cs:404-408` 也是 `bonus.GetProperty("terran")` 取对象字段 —— 若真实帧是数组，两边都会失败（WPF 抛异常、前端显示 `undefined 种` / `NaN%`）。
- 待确认：以 `Archipelago/facility.py:122-124` 的 `bonuses(s,c)` 实现为准；仓库里没有 `Archipelago/slay_stukov.py`（只有 `Backend/slay_stukov_culture.py` 等），
  无法从基线核实返回类型。若样例帧是手写的，应改样例；若是真实协议，则前端与基线都要改（但基线不能改，按基线取值）。

---

## 缺失项清单

| # | 缺什么 | 前端 | 基线 |
|---|---|---|---|
| 1 | 设施屏的 54px 顶栏与 51px RaceDock（及 NavFacility 选中态） | `facility/index.tsx:31-39,80-102` | `BridgeWindow.xaml:54,466-470`；`Facility.cs:184`；`RouteHud.cs:56-57` |
| 2 | 德哈卡在设施面板内的进化腔覆盖层、退出回设施 | `facility/index.tsx:76-78`（改跳路由） | `Facility.cs:206-210,98-113`；`BridgeWindow.xaml:256` |
| 3 | 页签状态跨进出保留 | `facility/index.tsx:56` + `stukov.tsx:43` | `Facility.cs:376` |
| 4 | 切页签滚回顶部 | `stukov.tsx:53-58` | `Facility.cs:388-390` |
| 5 | 按阵营换 ToolTip 皮肤 | `parts.tsx:414` + `primitives.tsx:199` | `BridgeWindow.xaml:7`；`RouteHud.cs:65` |
| 6 | 设施面板进场淡入（220ms） | `facility/index.tsx:80` | `Facility.cs:181`；`CommandDeck.cs:163-168` |
| 7 | 培养皿点数条 4px 上间距 | `stukov.tsx:100` | `Facility.cs:422-426` |
| 8 | 加点头行 12px 间距（现为 24） | `parts.tsx:193-194` | `Facility.cs:496-499` |
| 9 | `dehaka.tsx` 未被引用（死文件） | `dehaka.tsx:1-8` | — |

---

## 附：本区逐值核对为「一致」的关键项（供复核，不重复计入）

- 标题 / owner / 肤色前缀：`Facility.cs:13-21,34-40,186-193` ↔ `parts.tsx:23-40,52-57` —— 六条全等。
- 强调色：`:167-174` ↔ `parts.tsx:43-49` —— #9ACD32 / #6CEBC6 / #F57A66 / #DE92FA / #76D4FF / #7ECCF5，全等。
- 面板渐变：`:199` ↔ `parts.tsx:69-75` —— 每通道 /7（截断）+ #050B12，WPF 32° ↔ CSS 122°，等价。
- 94px 横幅：`BridgeWindow.xaml:232-252` ↔ `parts.tsx:632-649` —— 94 行高、横幅 82、内行 margin 12/8/16/8、76 框 + 1.5px #688BA4、钱包 7/14 padding + #B00A1925。
- 两栏：`:151-162` ↔ `parts.tsx:308-317` —— 左星 + 12px 空列 + 右星。
- 凯瑞甘：`:218-222` ↔ `kerrigan.tsx:7-24` —— 4.3/5.7、「进化序列」2 列非紧凑、"每场战斗胜利后更新"。
- 阿塔尼斯：`:223-227` ↔ `artanis.tsx:85-101` —— 4.7/5.3、右栏同名。
- 阿塔尼斯议席：`:537-591` ↔ `artanis.tsx:45-80` —— 四色、四效果文案（index 2 不带 %）、四弧 `62/104/146/188 × 1.42`、
  `rings=max(4,⌈√(count+1)⌉)`、`n=3+2·ring`、`angle=π−(i+(j+.5)/n)·π/4`、`radius=62+124·ring/(rings−1)`、`size=min(8.5,62/rings)`、未亮 opacity .14、亮描白 0.6 —— 逐值一致。
- 蒙斯克：`:228-231` ↔ `mengsk.tsx:5-30` —— 权限 4 列 compact / 军需 3 列非 compact，标题与副标题全等。
- 斯托科夫：`:377-428` ↔ `stukov.tsx:40-105` —— 页签 2 列 maxWidth 520、margin 4/2/4/10；左 4.2/右 5.8；
  三皿 key/label/算式（2% / 2% / min(33,3%)）、种数 18 Bold Gold；点数条 #122622 高 6；培养卡片 compact 3 列。
- 加点面板：`:482-535` ↔ `parts.tsx:510-591` —— 卡条 = points>0 ? accent : null、「N 点」13 Bold、名称 14.5、增量 12.5、
  －/＋ 的禁用条件与发送体（`allocate` + key + step），重置先 Navigation 再发 `step:0` —— 全等（音效重复见 M1）。
- 货架卡：`:438-480` ↔ `parts.tsx:396-477` —— 图标 38/44、名称 14.5、品质 11.5、说明 13、价格行「状态+14px 矿图+Wheat 价格」、
  按钮底停靠 8px、禁用 = running || !eligible、点击发 `facility_buy` 带一次性 token（`token_hex(12)`，`facility.py:82-87,145-146`）。
- 战斗锁：五屏所有写操作都以 `running` 门控，`running` 来自 `session.py:546` 的 `running() or battle_committed(...)` —— 与 `Facility.cs` 的 `!running && …` 一致。
- 品质色/名：`Market.cs:75-76` ↔ `parts.tsx:79-122` —— 九档全等（0/8 Wheat、6 Turquoise、7 YellowGreen、2 LightGreen、3 DeepSkyBlue、4 Orchid、5 Gold、其余 Silver）。
