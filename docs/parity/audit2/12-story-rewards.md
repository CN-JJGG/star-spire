# 奖励卡 / 军需补给点 / Room 选项列表 · 1:1 审计（只读 #12 story-rewards）

被审对象：`apps/web/src/screens/story/index.tsx`（RewardCards `:656-824`、Room `:861-914`、屏壳 `:918-1025`），连带 `screens/story/parts.tsx`（DefaultAction）、`screens/story/scene.ts`（rankColor/itemArt）、`ui/tabs.tsx`（RouteDestination/SettingsTab）、`shell/panels.ts`。
基线：`../基线源代码/Desktop/RewardCards.cs`、`BridgeWindow.xaml`（:125-133 Room/DraftPanel、:31-43 RouteDestination/SettingsTab、:11-17 默认 Button）、`BridgeWindow.xaml.cs`（:132-160 ShowRoom/ChooseRoom、:30-40 全局点击音、:141 CommandDeck.Reward）、`Market.cs`（:75 RankColor、:79-91 ItemArt）；协议 `../基线源代码/Archipelago/supply_cache.py`、`rewards.py`、`session.py`（:470-486、:699-708）。
方法：逐行对读 + 逐值比对；未开 GUI、未跑构建、未跑 pnpm。

## 结论

卡片几何、品级框、品级色、footer 四类元素与 Room 的静态版式全部逐值对上，**但面板层与命令层有两处结构性不等价**：奖励卡 / 选项列表期间基线的整条 Route（54 顶栏 + 51 RaceDock）是收起的，端口仍在渲染并可点；Room 的确认命令被写死成「reward 或 choose」二选一，协议里 `command:"collect"` 的「待领取物资」列表会被改写成 `choose` 发出去。另有提交锁、滚动、音效三处缺口。整体：**视觉可信，交互层不是 1:1。**

### 已核对通过（记录结论，不计入问题）

- `DraftFrames` 五个框名与取法：`RewardCards.cs:9-10` ↔ `index.tsx:658`；`unitCard ? 0 : quality-1`（`RewardCards.cs:55` ↔ `index.tsx:732`）；`Math.Clamp(quality,1,5)`（`RewardCards.cs:29` ↔ `index.tsx:719`）。
- 品级色全程一致：`Market.cs:75` 的 `0|8 Wheat / 6 Turquoise / 7 YellowGreen / 2 LightGreen / 3 DeepSkyBlue / 4 Orchid / 5 Gold / _ Silver` ↔ `scene.ts:72-92` 八个十六进制值精确（#F5DEB3 / #40E0D0 / #9ACD32 / #90EE90 / #00BFFF / #DA70D6 / #FFD700 / #C0C0C0）。
- 卡片外框：`Grid MaxWidth=276 Margin 6,0`（`RewardCards.cs:30`）↔ `index.tsx:253` 的 `width:calc(100% - 12px); maxWidth:276px; margin:0 auto`；`DraftCards UniformGrid Rows=1 MaxWidth 1120 MaxHeight 650`（xaml:132）↔ `index.tsx:251` + `:717` 的 `repeat(n, minmax(0,1fr))`。
- 卡身三段：顶部 3px 色条 `Height=3 Margin 5,4,5,0 r1.5`（`RewardCards.cs:33`）↔ `index.tsx:254`；`DockPanel Margin 15,20,15,13`（`:36`）↔ `:256` 的 `margin:"20px 15px 13px"`；底钮 Dock=Bottom 撑满（`:52`）↔ `:755-763` 的 `width:100%`。
- 符号框 92×92 + 内图 74×74（`RewardCards.cs:54-56`）↔ `index.tsx:259-260` / `:730-739`（左 9 上 9 = (92-74)/2，等价 WPF 里 74 宽图在 Grid 居中）。
- 文字四行：标题 17 White / 品级 16 `#+color` / 分组 14 LightSteelBlue(#B0C4DE) / 描述 15 LightGreen(#90EE90) 左对齐，行高 size*1.48、Margin 2,6,2,8、≥17 走 SemiBold（`RewardCards.cs:58-73`）↔ `index.tsx:740-753` + `DraftLabel :807-824`。
- take 钮：文案表（军需补给点→领取补给 / unit→选择单位 / 基因抽取 / 器官抽取 / 政体改组 / 政策法案颁布 / 帝国政务简报 / 默认选择科技）逐项一致（`RewardCards.cs:39-43` ↔ `index.tsx:661-678`）；禁用条件 `optDisabled || preview`（`:46` ↔ `:759`）；前景 AliceBlue #F0F8FF、15px、SemiBold、RouteDestination + `nav-terran-idle` / `nav-terran-lit`（`:47-51` ↔ `:261` + `:755-758`）。
- footer 四类元素与顺序（`RewardCards.cs:78-105` ↔ `index.tsx:770-801`）：① 军需补给点空态文案 + 返回航线；② drops（30×30 图 + `kind · title` 14 AliceBlue + ToolTip + 丢弃）；③ navigation 逐个出钮；④「剩余刷新次数　n」16 Gainsboro(#DCDCDC) + 刷新（count>0 才可用）。顺序、字号、颜色、`count<=0` 的判据全部对上。
- 空态判据等价：`DraftCards.Children.Count==0`（`RewardCards.cs:79`）↔ `options.length===0`（`index.tsx:773`）。
- 卡片头：DraftTitle 24 SemiBold #E2F2F8 居中 mb12（xaml:132 ↔ `:244`）；DraftBriefing MaxWidth 900 / Margin 16,0,16,12 / 标题 18 / 正文 15 #C4DFF0 / 滚动 MaxHeight 112（xaml:132 ↔ `:245-248`）；空正文整块 Collapsed（`RewardCards.cs:19` ↔ `:708`）。
- Room 静态版式：RoomTitle 22 SemiBold #75C9EF mb8（xaml:128 ↔ `:152`）、Options 背景 #0C1C29 / 边框 #39607A / 前景 White / MaxHeight 140（xaml:129 ↔ `:154`）、描述 Margin 0,10 / MaxHeight 82 / #C4DFF0（xaml:130 ↔ `:156`）、确认+返回同一行（xaml:131 ↔ `:902`）、外层 Grid Margin 36,22（xaml:127 ↔ `:243`）、底皮恒 `terran-panel`（xaml:126 ↔ `:705` / `:884`）。
- 分发判据：带 scene 的 choices 走事件、`layout==="cards"` 走卡片、其余走列表（xaml.cs:135-138 ↔ `index.tsx:957-960`）；较新的 route 帧收起（xaml.cs:69 ↔ `:951-955`）；返回航线在 `choiceCommand=="reward"` 时隐藏（xaml.cs:146 ↔ `:908`）。
- 协议字段：`options[].quality/rarity/color/group/icon/disabled/unit`、`navigation` / `refresh{id,count}` / `drops{id,icon,kind,title,description}` / `preview` / `unit` 与 `rewards.py:63-64,110`、`supply_cache.py:19-23` 对齐，无自造字段。

## 严重

### S1 奖励卡 / 选项列表期间顶栏（54）与 RaceDock（51）仍在，基线整条 Route 收起

- 前端：`screens/story/index.tsx:989-1003`（只要 route 帧在就渲染 `<Hud>`，cards / room 都没排除）、`:1014`（`route && !room` 才藏 RaceDock —— 于是 **卡片期间 RaceDock 是显示的**，只有列表期间才藏）。
- 基线：`BridgeWindow.xaml.cs:143` cards 分支 `Room.Visibility=Visible;Route.Visibility=Collapsed;`；`:152` 列表分支 `Room.Visibility=Visible;Route.Visibility=Collapsed;`。54px 顶栏是 Route 的第一个子元素（`BridgeWindow.xaml:52-87`），RaceDock 的可见性直接绑 Route（`BridgeWindow.xaml:466` 的 `Visibility="{Binding Visibility,ElementName=Route}"`）。所以 cards 与 list 期间**既没有顶栏也没有底栏**，整窗只有 Room。
- 应该是：`layout==="cards"` 与非 cards 的 choices 一律不渲染 Hud 与 RaceDock。现状的后果不只是多两条边栏：`index.tsx:717` 的卡片区被这 105px 挤掉，而 `draftCards` 又是 `maxHeight:650; flex:1`，1280×810 下可用高比基线少约一成；同时顶栏的菜单 / 日志 / 设置与底栏六个导航钮在「正在选奖励」时全部可点（基线此刻整块 Route 是 Collapsed，点不到）。
- 备注：`docs/parity/audit2/10-story-encounter.md` M2 已就「choices 期间仍渲染 Hud / RaceDock」记过一条，但从事件场景角度写；本条补齐 **cards 分支同样成立**、且 RaceDock 的条件写反（`!room` 而不是 `!room && !cards`）这一处代码级原因。修复时两处应一起改。

### S2 Room / 卡片把确认命令写死成「reward 或 choose」，`command:"collect"` 被改写成 `choose`

- 前端：`index.tsx:872`（`const command = frame.command ?? "choose"`）→ `:876-879` `command === "reward" ? send({action:"reward",option}) : send({action:"choose",mission,option})`；卡片侧同构：`:691-699`。除 `reward` 之外的一切命令都落进 `choose`。
- 基线：`BridgeWindow.xaml.cs:131` `string choiceCommand="choose"`；`:134` `choiceCommand=message.TryGetProperty("command",out var cmd)?cmd.GetString():"choose"`；`:158` `Send(new {action=choiceCommand,mission=roomId,option=item.Id})` —— **命令是透传的**，不枚举。
- 协议里确实存在第三种命令：`session.py:470-476` 的「待领取物资」发 `emit("choices",mission=0,title="待领取物资",command="collect",options=...)`（无 layout → 走 Room 分支）；对应分支只认 `action=="collect"`（`:471`）。前端发出去的 `{action:"choose",mission:0,option:<token>}` 会在 `:595` 之后被当成「房间内确认」，mid=0 既不是当前房间也不是 choose 的任何合法分支，结果是**点了没反应**（最多回来一条提示）。
- 应该是：`send({ action: command, mission: frame.mission, option: id })` 原样透传 frame.command（缺省才回落 `"choose"`）。这样 reward / collect / choose 三条都通，也让后续新增命令不必再改前端。
- 待确认：本审计未跑 GUI，未实测「待领取物资」的点击回包；结论来自 `session.py:470-476` 的分支与前端二分法的不相交性，属静态可判定。

### S3 没有一次性锁：Room 的「确认选择」与卡片页的「返回航线」可以在同一帧里连发两条命令

- 前端：Room —— `index.tsx:876-879` 的 `choose()` 没有任何 busy 状态，`:904-906` 的 `disabled` 只判 `!current`；卡片页 —— `index.tsx:774` 的「返回航线」没有 `disabled={busy}`（同 footer 里 `:782` 丢弃、`:789` navigation、`:796` 刷新都有）。于是「点一张卡 → 立刻点返回航线」会连发 `choose` + `refresh`。
- 基线：`RewardCards.cs:20-24` `Submit` 先 `if(!DraftPanel.IsEnabled)return; DraftPanel.IsEnabled=false;` 再 Send —— **整块 DraftPanel 一起关**，footer 里的返回航线 / 丢弃 / 刷新 / 导航同属这块，全部随之失效；`:14` 下一次 `DrawRewardCards` 才重开。Room 侧：`BridgeWindow.xaml.cs:157` `ConfirmChoice.IsEnabled=false;` 然后才 `:158` Send；`:153` 下一帧按 `SelectedItem!=null` 复位。
- 应该是：卡片页把 `busy` 一并盖到「返回航线」上（或整体用一个 disabled 容器），Room 补一个 `busy` 并在点击时立刻锁住确认钮。现状两条命令并发时，`refresh` 触发的 `report()`（`session.py:484-486`）会先回一帧 route，把还没结算的奖励帧顶掉 —— 玩家看到的是「点了领取，界面直接回星图」。
- 待确认：并发窗口很窄（要赶在下一帧前）；实际是否丢奖励取决于服务端分支顺序，本报告只断言「基线保证一帧一条命令、前端不保证」。

## 中等

### M1 Room 的列表项是自造的行皮肤，基线是 ListBox 的默认项；顺带丢了键盘选择

- 前端：`index.tsx:888-900` —— `role="listbox"` 里放 `<SettingsTab>/<SettingsTabSelected>`（`ui/tabs.tsx:25-69`，`row-normal / row-hover / row-selected` 三态贴图 + `minHeight:30`），并写死 `style={{minHeight:30, flexShrink:0}}`。`:154` 的容器还给了 `overflowY:auto`（会出滚动条）。
- 基线：`BridgeWindow.xaml:129` `<ListBox … Background="#0C1C29" BorderBrush="#39607A" Foreground="White" MaxHeight="140"/>` —— **没有** ItemContainerStyle / ItemTemplate；仓里 `BridgeWindow.xaml:47-48` 的 `Strip` / `Tile` 是 keyed 样式，`MenuStyles.xaml` 也没有隐式 ListBoxItem。所以基线落 WPF 默认容器：系统高亮选中条、无 `row-*` 皮肤、无 20px 左右内缩。同时 `ScrollViewer.VerticalScrollBarVisibility="Hidden"`（xaml:129）—— 滚动条是隐藏的。
- 应该是：按基线用「无皮肤条目」（至少不要套 `row-selected` 贴图），并且滚动条隐藏。现状在 terran 面板里叠了一层 listitem 皮肤，选中态还多一条左侧亮条，与基线的系统高亮不是一套视觉。
- 待确认：默认 WPF ListBoxItem 在高对比 / 系统主题下的实际观感，需实机看一眼才能定「保留默认」是否可接受；若产品决定统一走 `row-*`，那也该记一笔「有意偏离」，而不是当成基线。

### M2 卡片正文不能滚动：长描述被裁掉且无法够到

- 前端：`index.tsx:257` `cardLabels: { flex:1, minHeight:0, overflow:"hidden" }` —— 纯裁剪。
- 基线：`RewardCards.cs:74-75` `body.Children.Add(new ScrollViewer{Content=labels, VerticalScrollBarVisibility=Hidden, HorizontalScrollBarVisibility=Disabled, PanningMode=VerticalOnly})` —— 卡片高度不够时**能滚**（无滚动条，但可滚轮 / 拖）。
- 应该是：`cardLabels` 给 `overflowY:auto` + 隐藏滚动条。影响面：单位卡（`RewardCards.cs:69-72` 的 `MakeUnitDetailBlock(description,14,false)`，一段介绍 + 引言 + 定位，通常 4-6 行）叠标题 / 品级 / 分组，在 650px 上限内通常放得下；物品卡里 `description` 由 `supply_cache.py:20` 的 `shop_entry_description` 给，词条长时会溢出。叠上 S1 少掉的 105px，溢出概率明显变高。

### M3 奖励卡与卡片悬停完全没有音效

- 前端：`index.tsx:725` `onMouseEnter={() => setHover(option.id)}` 只换皮肤；`:702-804` 整个组件没有任何 `useAudio` / `deck.click`（整份 story 目录 grep 无命中音频）。
- 基线：三处 —— ① 打开奖励面板：`BridgeWindow.xaml.cs:141` `deck.Click(ClickCue.Reward)`（`CommandDeck.cs:141` → `reward_reveal`）；② 卡片悬停：`RewardCards.cs:34` `card.MouseEnter += … deck.Click(ClickCue.Hover)`；③ 点击卡片：全局 `AddHandler(Button.ClickEvent…)` 在 `BridgeWindow.xaml.cs:35` 判 `Chart.IsAncestorOf(button)||DraftCards.IsAncestorOf(button) ? ClickCue.CommandCard : ClickCue.Push` —— **奖励卡里的按钮命中 CommandCard**，Room 里的按钮命中 Push；另有 `:39` 全局 `MouseEnter` 对任何可用 Button 播 Hover。
- 应该是：卡片打开时 `deck.click("Reward")`、悬停 `deck.click("Hover")`、卡片内按钮 `deck.click("CommandCard")`、Room 内按钮 `deck.click("Push")`。`audio/` 已有 `CommandDeck`（`audio/deck.ts:235`）与 `useAudio`，设施页已按同法接线（`screens/facility/parts.tsx:259,294`），本屏是漏接。
- 备注：`11-story-briefing.md` M3 就简报屏记过同类缺口；本条只覆盖奖励卡 / Room，修复时两屏可共用一处。

### M4 卡片页底栏的 RaceDock 会连发两条命令（shop 之后又补一记 refresh）

- 前端：`index.tsx:1017-1020` 的 `onNavigate` 先 `send({ action: "refresh" })` 再 `navigate`；而 `Hud.tsx:380-383` 的 `go()` 已经先替每个钮发过它自己的动作（`:395` 星图=refresh、`:398` 商店=shop、`:401` 军备库=inventory、`:405` facility、`:410` mengsk_fiscal）。所以从 story 屏点「商店」= 先 shop、再 refresh。
- 基线：`BridgeWindow.xaml:470` 的六个导航钮各自只发一条（`Bag.cs:19` OpenShop=shop、`Bag.cs:20` OpenInventory=inventory、NavMap=Reload=refresh），**没有**「发完再统一刷新」的写法；面板由各自的 Show*() 帧点亮（`Market.cs:238-242`、`Bag.cs:21-31`）。
- 应该是：story 屏的 `onNavigate` 不要再发 refresh（RaceDock 已经发过），只负责换屏。现状在奖励卡期间点底栏，refresh 会走 `session.py:484-486` 的 `report()`，把卡片帧顶成 route 帧。
- 备注：这条只在 S1 存在时可达（基线此屏没有底栏）；S1 修好后自动失效，但 `route/index.tsx:97` 用的是不带 send 的 `onNavigate`，两处写法不一致本身也该统一。

### M5 Room / DraftPanel 的占位高度与基线不等价（待确认）

- 前端：`index.tsx:242-243` `room:{position:absolute; inset:0}` + `roomInner:{height:"100%"; margin:"22px 36px"}` —— 铺满内容区。
- 基线：`BridgeWindow.xaml:50` 的 `MainViews` 行定义是 `*` / `Auto` / `Auto`，Room 在 `Grid.Row="1"`（xaml:125），即 **Auto 行**；Route 收起后 row0 仍是 Star，Room 的高度由内容决定（标题 + ≤140 列表 + ≤82 描述 + 一行按钮，或 DraftPanel 的内容高），贴在该行而不是铺满窗口。
- 应该是：Room / DraftPanel 高度按内容；`Margin 36,22` 是内层 Grid（xaml:127），不是外层。
- 待确认：XAML 的 Auto 行在 WPF 里的实测表现（Background 与 CommandSkin 会不会撑高、MaxHeight 650 的 DraftCards 会不会把 Auto 行顶到 650）必须开一次 GUI 才能定；本审计不跑 GUI，故只记疑点。若基线确实按内容高度，则前端的全屏遮罩 `rgba(7,20,32,0.949)` 比基线覆盖范围大很多。

## 轻微

### L1 提交后整块 Draft 不变灰

- 前端：`index.tsx:759` 只有 take 钮读 busy，卡面文字 / 色条 / 符号不受影响。
- 基线：`RewardCards.cs:22` `DraftPanel.IsEnabled=false` —— 整块面板（含所有卡片与 footer）继承禁用态，文本随隐式样式变灰。
- 应该是：提交后整块 draft 压暗到下一帧（WPF 的 IsEnabled 继承没有现成 CSS 等价物，可用父级 `opacity:.55`）。观感差异，不影响功能。

### L2 空字段的处理比基线「多一层兜底」

- 前端：`index.tsx:742` `color={field(option.color) ? "#" + field(option.color) : "#F0F8FF"}`；`DraftLabel :808` `if (!text) return null`。
- 基线：`RewardCards.cs:67` `(Brush)new BrushConverter().ConvertFromString("#"+Field(item,"color"))` —— color 为空串时 `"#"` 会抛 FormatException（被 Guard 兜成提示框）；`RewardCards.cs:58-66` 的 `Label` 无论字串是否为空都 `labels.Children.Add`（空串 = 一行行高的空白占位）。
- 应该是：行为上前端更稳，但两处都是偏离：① 空 color 基线是崩 / 提示，不是白色兜底；② 标题为空时基线仍占一行高度，前端整块消失会让后续行上移。
- 待确认：`card_fields`（`rewards.py:12-14`）的 color 来自 QUALITIES[q][2]，正常不会为空，故本条多半只在畸形数据下可见。

### L3 drops 行的 ToolTip 皮肤

- 前端：`index.tsx:778` `<GameTooltip content=…>` 未传 frame，落 `ui/primitives.tsx:199` 的默认 `tooltip-lobby`。
- 基线：`RewardCards.cs:87` `loot.ToolTip=Field(drop,"description")` 走全站 GameTipStyle（xaml:3-10），其 GameTipFrame 已被 `RouteHud.cs:65` 设为 `tooltip-<dockRace>`。
- 应该是：`frame={"tooltip-" + skinPrefix(race)}`。同 `route-story.md` M8，此处记录以便按区收口。

### L4 Room 的列表容器会显示滚动条，基线隐藏

- 前端：`index.tsx:154` `overflowY:"auto"`。
- 基线：`BridgeWindow.xaml:129` `ScrollViewer.VerticalScrollBarVisibility="Hidden"`。
- 应该是：隐藏滚动条（`scrollbarWidth:"none"`），与卡片区一致。

### L5 刷新文案与按钮不参与整块禁用

- 前端：`index.tsx:794-798` 两个元素是 footer 的直接子节点，`disabled={busy || refresh.count<=0}` 只盖到按钮，文案照常高亮。
- 基线：`RewardCards.cs:101-104` 两者都是 DraftFooter 的子元素，随 `DraftPanel.IsEnabled=false` 一起变灰。
- 应该是：加进同一层禁用容器。与 L1 同源，单列是因为它影响「这条命令还能不能被点」的判读。

### L6 `shell/panels.ts` 里 Room 的盒模型与基线相反

- 前端：`shell/panels.ts:35-36` `case "room": return { top: TOOLBAR_HEIGHT, bottom: 0 }`（注释写「Room，xaml:125 Grid.Row=1」）。
- 基线：Room 出现时 Route 恒为 Collapsed（xaml.cs:143 / 152），**顶栏根本不在**；Room 是 row1 的 Auto 行（见 M5）。
- 应该是：`top: 0`。当前 `panelBox()` 只被 `__tests__/shell.test.ts` 引用，无运行时影响，但它把 S1 的错误固化成了「约定」，会误导后来的修复。

### L7 卡片符号底图 `fit="fill"` 与基线 `Stretch=Uniform`

- 前端：`index.tsx:731-735` 的 `<AssetImage … fit="fill"` 铺满 92×92。
- 基线：`RewardCards.cs:55` `symbol.Children.Add(new Image{Source=Blizzard(...)})` —— 未设 Stretch，WPF 默认 Uniform，在 92×92 格内等比居中。
- 应该是：`fit="contain"`。五个 `ui_console_commandbutton_*.png` 都是正方形，实际观感无差；记在此以免换成非方形贴图时被拉伸。

### L8 take 钮的禁用视觉（待确认）

- 前端：`index.tsx:759` `disabled` 传给 `RouteDestination`（`ui/tabs.tsx:152-164`）→ Fluent Button 的禁用前景色。
- 基线：RouteDestination 模板（`BridgeWindow.xaml:34-41`）**没有 IsEnabled 触发器** —— 只有 IsMouseOver / IsKeyboardFocused，禁用时外观与可用时一致，仅点不动；`take.Foreground=Brushes.AliceBlue`（`RewardCards.cs:47`）也不受 IsEnabled 影响。
- 应该是：禁用态保持 AliceBlue 原样。待确认：Fluent 的 disabled 前景色会不会盖过调用点写的 color（取决于类顺序），需实机看一眼。

## 缺失项清单

1. cards / list 期间收起 Route（顶栏 + RaceDock）—— **无**（S1）。
2. `choiceCommand` 透传（collect 等非 reward / choose 命令）—— **无**（S2）。
3. 一帧一条命令的一次性锁（`RewardCards.cs:21-22`、`xaml.cs:157`）—— **无**（S3）。
4. 卡片正文 ScrollViewer（`RewardCards.cs:74-75`）—— **无**（M2）。
5. 奖励面板打开音 `ClickCue.Reward`（`xaml.cs:141`）—— **无**（M3）。
6. 卡片悬停音 `ClickCue.Hover`（`RewardCards.cs:34`、`xaml.cs:39`）—— **无**（M3）。
7. 卡片内按钮 `ClickCue.CommandCard` / Room 内 `ClickCue.Push`（`xaml.cs:34-36`）—— **无**（M3）。
8. ListBox 的键盘选择（↑↓ 改 SelectedItem → 描述实时换）+ Space / Enter 触发默认钮 —— **无**（M1；Room 现在只能鼠标点）。
9. 提交后整块 Draft 的禁用视觉（`RewardCards.cs:22`）—— **无**（L1 / L5）。
10. 空 color 的失败路径与空标题的占位行 —— 前端改为兜底 / 隐藏（L2，属「有意偏离」需登记）。
11. `refresh` 之后重发 cards 的即时刷新：`session.py:706-708` 在 @reroll 后立刻重发 choices，前端靠下一帧刷新 —— **已实现且与基线一致**（记录，不算缺失）。
12. 军需补给点的空态 +「完成补给」navigation +「返回航线」三者共存：`supply_cache.py:22` 与 `RewardCards.cs:78-81` 在空卡时同时出两条路径 —— **已实现且与基线一致**（记录，不算缺失）。
13. chest 与 collect 的差异本身：chest 走 `supply_cache.cards / claim`（`session.py:699-708`），collect 走 `session.py:470-476` 的独立分支；前端两者共用一套 Room 渲染是对的，**差别只在发出的 action 名**（见 S2）。

## 各档数量

- 严重 3 条（S1、S2、S3）
- 中等 5 条（M1-M5，其中 M5 待确认）
- 轻微 8 条（L1-L8，其中 L8 待确认）
- 缺失项 13 条（第 11-13 为「已实现 / 一致」记录，实际缺口 10 条）
