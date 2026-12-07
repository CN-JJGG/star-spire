# 军备库 Inventory · 1:1 审计（只读 #15 inventory）

被审对象：`apps/web/src/screens/inventory/`（`index.tsx` / `parts.tsx` / `types.ts`），连带 `shell/dock.tsx`、`shell/panels.ts`、`App.tsx`、`ui/primitives.tsx`、`ui/actions.tsx`、`ui/overlay.tsx` 的接线。
基线：`../基线源代码/Desktop/Bag.cs`、`BridgeWindow.xaml`、`BridgeWindow.xaml.cs`、`RouteHud.cs`、`Market.cs`、`OptionsDialog.cs`、`OverlayPanel.cs`、`NativeIcon.cs`；协议 `../基线源代码/Archipelago/inventory.py`、`session.py`。
方法：逐行对读 + 数值/字符串逐项比对；未运行 GUI、未跑构建、未执行 pnpm / git。

## 结论

军备库的**数据陈列本身**（五段/七段顺序、分类页签、单位卡三列与关联科技徽标、遗物/消耗品详情、右键 use/discard 文案、running 只读、原始进化的器官/基因）基本与 `Bag.cs` 对上，但**整屏的骨架少了两块基线里一直可见的 chrome**：54px 顶栏和底部 51px RaceDock，导致军备库没有页内返回/切屏入口；此外右键菜单被换成模态浮窗、支援格进入不切分类、有缓存帧时不再刷新。整体：数据层 1:1，外壳层不合格。

### 已核对通过（记录结论，不计入问题）

- 段落顺序：`Bag.cs:13` 的 `InventoryOrder` 与 `index.tsx:23` 的 `ORDER` 一致；原始进化多出的器官/基因：`Bag.cs:46` 与 `index.tsx:25` 一致；分类页签两类列表：`Bag.cs:43` ↔ `index.tsx:27-28`；`消耗品 + 遗物` 合并成一页：`Bag.cs:47` ↔ `index.tsx:240`。
- 页签切换即重画：`Bag.cs:39-45` ↔ `index.tsx:314-320`（唯一的差别是没回滚，见 M3）。
- 段落标题「类别　数量」17 LightBlue：`Bag.cs:49` ↔ `index.tsx:49/328`；空段「尚未获得」13 LightSlateGray：`Bag.cs:50` ↔ `index.tsx:51/330`。
- 卡片盒子：Margin 3、MinHeight 74/50、非单位 Width 258/224：`Bag.cs:102/106` ↔ `index.tsx:122`；左色条宽 3 / 圆角 1.5 / 停用灰：`Bag.cs:110` ↔ `index.tsx:130`；body Margin 10,5,9,5、列 Auto / 2* /（单位）3*：`Bag.cs:113-115/122` ↔ `index.tsx:60-68/131`。
- 名称文案（战斗效果前缀 group、counter 前置「　」、count「 ×n」、`（停用）`）：`Bag.cs:119` ↔ `index.tsx:102-107`，逐字符一致（含 U+3000）。
- 单位卡三列：说明列 2*、关联科技列 3*、徽标 WrapPanel Margin 10,0,0,0：`Bag.cs:120-131` ↔ `index.tsx:137-155`；徽标 34px、提示「名字（已获得/未获得）」：`Bag.cs:127-129` ↔ `index.tsx:139-153`。
- 单位说明三段排版（简介 #E4EFFA / 台词 #E6C88E 斜体 / 定位 #5CCAF5 + #91E6FF、末行「定位：」判定、compact 省台词）：`Bag.cs:56-84` ↔ `parts.tsx:84-133`。
- 品质色/品质名两张表逐项一致：`Market.cs:75-76` ↔ `parts.tsx:9-35`（0/8 Wheat、6 Turquoise、7 YellowGreen、2 LightGreen、3 DeepSkyBlue、4 Orchid、5 Gold、默认 Silver；名字 初始/精良/稀有/史诗/传说/单位遗物/事件遗物/指挥官遗物/普通）。
- 遗物/消耗品详情内容：标题=名字、`类别　·　品质　counter` 15px、说明 15px AliceBlue、面板 Margin 22、480×330：`Bag.cs:132-143` ↔ `index.tsx:244-263`。
- 右键动作条件与文案：只在非 running、`action` 为 arm/toggle 时出「设为首位支援 / 下关停用 / 恢复启用」，`discard` 时出「丢弃一件 → 确认丢弃 X」，token 一律用后端给的：`Bag.cs:147-159` ↔ `index.tsx:266-290`。
- running 只读：`Bag.cs:22/147` ↔ `index.tsx:234/267`（详情仍可开，与基线同）。
- 原始进化帧没有时把 器官/基因 归到 科技：`Bag.cs:25` ↔ `index.tsx:216-218`。
- 面板皮肤按 dockRace：`Bag.cs:26` ↔ `index.tsx:221/303`；BagPanel 背景 #07121B / 皮肤 Margin 10,8,10,10 / DockPanel Margin 30,22,30,24：`BridgeWindow.xaml:262-264` ↔ `index.tsx:33-37`。
- 标题 24 Bold #D4EEFC、分隔线 Height 3 Margin 0,6,0,6 Opacity .7、滤镜条 Margin 0,4,0,8、滚动区：`BridgeWindow.xaml:266-269` ↔ `index.tsx:38-47/305-322`。

## 严重

### S1 底部 RaceDock 整条缺失：军备库没有页内返回 / 切屏入口

- 前端：`App.tsx:74-98` 只挂 `renderScreen(...)`，没有任何常驻导航；`screens/inventory/index.tsx:299-351` 只渲染 `PanelFrame`，全文没有 `RaceDock`/`JourneyDock`；`shell/dock.tsx:39` 的 `JourneyDock`（专门为「从星图跳过去的屏」补这条栏而写）**没有任何调用点**（grep 全仓只命中定义）；`shell/panels.ts:29-40` 的 `panelBox("bag")` 还给了 `bottom:0`，等于假定不需要让出 51px。
- 基线：`BridgeWindow.xaml:466-470` —— `RaceDock` 在 `MainViews` 的 Grid.Row=2、Height 51，`Visibility="{Binding Visibility,ElementName=Route}"`；`Bag.cs:26-30` 的 `ShowInventory` 只收起 `FacilityPanel` 与 `Market`，**Route 一直可见**，且 `Bag.cs:27` 明确 `DockSelection(NavArsenal)`（把「军备库」点亮）。所以军备库屏底部始终有 星图/商店/军备库（facility / 帝国财政 / 帝国政策 按 commander 显示）六个钮，点「星图」就是回航线的路径。
- 应该是：军备库屏底部渲染同一条 51px RaceDock，`active="inventory"`，面板盒子底部让出 51px；点各钮先发对应动作再切屏（`RouteHud.cs:19-22`）。现状：屏内无任何返回/切屏控件，只能靠浏览器后退，且无法从军备库直接进军商店/设施。

### S2 54px 顶栏缺失：军费 / 状态 / 菜单 / 日志 / 设置 / 支援格全部看不到

- 前端：`index.tsx:301-304` 用 `PanelFrame` 从 `--ss-panel-offset:54px`（`tokens.css:109`）往下铺，但整屏没有渲染 `Hud`；`App.tsx:74-98` 也没有常驻顶栏。结果是屏幕顶部留一条 54px 的纯背景空带。
- 基线：`BridgeWindow.xaml:52-87` —— 54px 命令栏是 `Route` 的一部分（`Border Height="54" Background="#081622"`），内含 菜单 / 日志 / 航线标题 / 扇区名 / 军费（含透支底线提示）/ 状态字 / 待领取 / 支援 6 格 / 静音 / 资料 / 设置；`BridgeWindow.xaml:262` 的 `BagPanel` 只是 `Margin="0,54,0,0"` 盖住其下方的 Route 内容，顶栏仍露在外面。`RouteHud.cs:101` 的支援格点击本身就是进军备库的入口（`RequestBag("战斗支援",i)`）。
- 应该是：军备库屏上方保留同一条 54px 顶栏（`screens/route/Hud.tsx:71` 已实现，可按同样 props 复用）；现在军备库里看不到军费/状态，也不能从顶栏的支援格或「设置/日志/菜单」直接操作。

## 中等

### M1 从「支援格」进入时不切到「分类查看 · 消耗品与遗物」

- 前端：`screens/route/index.tsx:81-84`（`onInventory` 只 `send({action:"inventory"})` + `navigate`）、`screens/route/Hud.tsx:353-354`（支援格 `onClick={() => onInventory?.()}`，不带任何意图）、`screens/inventory/index.tsx:201`（`categorized` 默认 false、`category` 默认「消耗品与遗物」）。
- 基线：`RouteHud.cs:101` `tile.Click += ... RequestBag("战斗支援",index)`；`Bag.cs:15-18` `if(group=="战斗支援"){categorized=true;arsenalCategory="消耗品与遗物";}`。
- 应该是：从支援格进入时落在「分类查看 / 消耗品与遗物」这一页；现在落在「全部陈列」，玩家还得再点两次才能看到支援/消耗品（这也是支援格被点开的主要目的）。

### M2 已有缓存帧时进入军备库不再请求，数据显示旧值

- 前端：`index.tsx:203-211` —— `if (!frame && !requested.current)` 才 `send({action:"inventory"})`；`useLatest("inventory")`（`session/store.ts:77-80`）会一直保留上一帧。
- 基线：`Bag.cs:20` `OpenInventory → RequestBag()`，`Bag.cs:17` 每次 `Send(new {action="inventory"})`；`ShowInventory`（`Bag.cs:21-31`）每次都用刚到的新帧重画。
- 应该是：每次进屏都请求一次。现状：在商店/设施/事件里改变了军备（或在别处完成战斗）之后从导航回到军备库，看到的是进入前的旧帧，直到触发下一次 inventory 帧才刷新。与 M1 叠加时更明显（连页签状态都是旧的）。

### M3 切换「全部陈列 / 分类查看 / 分类页签」后不回滚到顶部

- 前端：`index.tsx:292-297`（`tabButton` 只调 `choose`）、`index.tsx:314-320`；`.scroll`（`index.tsx:47`）是普通 `overflow-y:auto` 容器，重渲染不会动 `scrollTop`。
- 基线：`Bag.cs:33` —— `ActionButton(text,()=>{choose();DrawArsenal();ArsenalScroll.ScrollToTop();})`，两种页签都显式回到顶部。
- 应该是：每次切换后 `scrollTop = 0`。现状：在长列表底部切换分类，会停在新分类的同样滚动位置（常常直接是空白区），看起来像「没有内容」。

### M4 分类状态不跨次保留

- 前端：`index.tsx:201-202` 用 `useState`，屏幕卸载即丢；`App.tsx:89` 的 route 换屏会卸载。
- 基线：`categorized` / `arsenalCategory` 是 `BridgeWindow` 的字段（`Bag.cs:11-12`），整局保留；每次 `ShowInventory` 只在原始进化关闭时把 器官/基因 归到 科技（`Bag.cs:25`）。
- 应该是：离开军备库再回来仍停在上次的陈列方式与页签。现状每次都回到「全部陈列」。

### M5 右键菜单被做成 300px 模态浮窗，并自造了标题与「返回」

- 前端：`index.tsx:163-193`（`RowMenu`：使用 / 丢弃一件（就地换成确认丢弃）/ **返回**）、`index.tsx:271-289`（`overlay.push({title: row.name, width:300})`）；`ui/overlay.tsx:162-190` 是 `Dialog modalType="modal"`，带遮罩、焦点陷阱。
- 基线：`Bag.cs:148-158` —— 原生 `ContextMenu`，挂在卡片上，无标题、无「返回」，不遮罩主视图；「丢弃一件」是父项，`确认丢弃 name` 是它的子菜单项；点外部或 Esc 关闭。
- 应该是：就地弹出的轻量上下文菜单（无标题、无返回、不变暗整屏）。现状把一次右键变成了一次全屏模态交互，还多了两个基线没有的界面元素。

### M6 未获得的关联科技徽标没有转灰

- 前端：`parts.tsx:62-82` —— `owned ? rankColor(quality) : "#4a6274"` + `opacity: .62`，图片本身仍是彩色。
- 基线：`Market.cs:118-124` —— `if(!owned && source is BitmapSource)` 用 `ToGrayscaleWithAlpha`（`Market.cs:102-113`）转灰后再画，边框固定 #4A6274、整块 Opacity .62。
- 应该是：未获得徽标是灰度图 + .62。现状彩色图套灰边，仍未获得/已获得两张卡主要靠边框色区分，识别度低于基线。

### M7 军备库提示框皮肤写死 `tooltip-lobby`

- 前端：`index.tsx:110-118`（卡片 `<GameTooltip ...>` 未传 `frame`）、`index.tsx:140-152`（徽标同样）、`ui/primitives.tsx:199`（`frame = "tooltip-lobby"` 默认值）。
- 基线：`BridgeWindow.xaml.cs:18` 把 `GameTipStyle` 注册成 `ToolTip` 的**隐式样式**（所以 `ItemTip` 与纯字符串提示都吃它）；模板 `BridgeWindow.xaml:3-10` 的 `CommandSkin State="{DynamicResource GameTipFrame}"`；`RouteHud.cs:65` 每次渲染 HUD 设 `GameTipFrame="tooltip-"+dockRace`。`Bag.cs:102/128` 的两种提示都在这个样式下。
- 应该是：`frame={`tooltip-${race}`}`（`index.tsx:221` 已经算好 race，规则同 `Bag.cs:107`）。现状 protoss / zerg 旅程里军备库提示框是泰伦边框，与同屏其他提示不一致。

### M8 卡片悬停不换皮肤、不出悬停音效

- 前端：`index.tsx:129` 固定 `<CommandSkin state={race + "-card"} />`，没有 `onMouseEnter/Leave`；`screens/inventory/` 全文没有 `deck.click(...)`。实际的悬停反馈来自 `UnitCardAction` 的 CSS（`ui/actions.tsx:63-68`：换底色/边框），是另一套视觉。
- 基线：`Bag.cs:111-112` —— `MouseEnter` 把 `skin.State` 切到 `<race>-card-hover` 并 `deck.Click(ClickCue.Hover)`；`MouseLeave` 还原；`Bag.cs:103` 还把提示停留时长设为 60s。
- 应该是：悬停切 `-card-hover` 皮肤 + 播 Hover 音效（音频层 `audio/deck.ts:11/235` 已有该 cue；`screens/facility/parts.tsx:294` 是同类写法）。现状：卡皮不参与悬停，且整屏静音。

### M9 军备库卡片外面多了一层 `UnitCardAction` 外框

- 前端：`index.tsx:120-157` 用 `UnitCardAction` 包住 `CommandSkin`；`ui/actions.tsx:58-72` 给它 `#AA06111D` 底、`#355A7A` 1px 边、`1.5px` 内层 margin、顶部 gloss 与 `:active` 态。
- 基线：`Bag.cs:102-113` —— 卡片是裸 `Grid`，子元素只有 `CommandSkin`（卡皮）、左色条、body；没有额外底色/边框/角。`UnitCardAction`（`BridgeWindow.xaml:364-379`）是**商店卡**的控件。
- 应该是：军备库卡只用 `CommandSkin` 卡皮。现在是「卡皮 + 商店卡框」双层描边，边框比基线粗一圈、底色也不一样。

### M10 详情浮窗的「关闭」按钮用了阵营按钮皮

- 前端：`index.tsx:259` `<FactionButton prefix={race} onClick={handle.close}>关闭</FactionButton>`；`ui/faction.tsx:34-45` 取 `<prefix>-btn-up/-btn-over`。
- 基线：`Bag.cs:141` `ActionButton("关闭",window.Close)` → `OptionsDialog.cs:14-17` 的普通 `Button`（走 `BridgeWindow.xaml:11-15` 的隐式样式，up/over/down 蓝皮，Height 34、Padding 12,3、Margin 3）。
- 应该是：默认蓝按钮——前端已有 `DefaultAction`（`ui/faction.tsx:65+`，注释就写着「没写 Style 的默认按钮」）。现状在泰伦旅程里是泰伦按钮、zerg 旅程里是虫族按钮，与基线的通用按钮不同。

### M11 详情浮窗图标被套上品质边框并按 120 固定

- 前端：`index.tsx:250-253` `<ItemIcon icon={row.icon} quality={row.quality} size={120} />`；`parts.tsx:49-82` 会画 1.5px 品质色边框、#0B141D 底、3px 内边距，并让图片 `object-fit: contain` 铺满 120。
- 基线：`Bag.cs:137` —— `NativeIcon{Source = File.Exists(path) ? ReadArt(path,0) : ItemArt(path)}`，只设 `HorizontalAlignment=Center`，**没有边框/底色，也不缩放**（`NativeIcon.cs:8-14` 默认 `OriginalSize=true`，按位图原始尺寸量）。
- 应该是：原图居中、无 ItemIcon 壳。现状小图标会被放大到 120（并套一圈品质色），大图标又被压到 120 内。

## 轻微

### L1 段落标题 / 空态文本缺 `CardText` 的 3,2 外边距
- 前端：`index.tsx:49-51`（`margin:"2px 0"`、空态无 margin）。
- 基线：`Bag.cs:49-50` 走 `CardText`（`Market.cs:77-78`：`Margin=new Thickness(3,2,3,2)`）。
- 应该是：左右各 3px、上下 2px。差的 3px 会让标题与卡片左缘对齐关系略有出入。

### L2 页签高度与间距（待确认）
- 前端：`ui/tabs.tsx:23-40` `minHeight:30` + `padding:0 14px`；`index.tsx:43` `gap:2px`。
- 基线：`Bag.cs:33` 先用 `ActionButton` 造按钮（`OptionsDialog.cs:15`：`Height=34`、`Margin=3`），再换成 `SettingsTab` 样式（该样式只设 `MinHeight=30`，不覆盖本地 `Height`/`Margin`，`BridgeWindow.xaml:42-43`）。
- 应该是：34px 高、每个钮左右各有 3px 外边距。前端是 30px 高、2px 间隙。待确认：Fluent Button 的实际渲染高度（min-height 30 + 内容）是否落在 30。

### L3 滚动条可见性：基线隐藏、前端显示，且多一层滚动容器
- 前端：`index.tsx:47` `overflowY:"auto"`（显示滚动条）；外层 `PanelFrame` 又是 `overflow:auto`（`ui/primitives.tsx:51`）。
- 基线：`BridgeWindow.xaml:269` `ArsenalScroll VerticalScrollBarVisibility="Hidden"`（可滚但不画条），面板本身不滚。
- 应该是：滚动条隐藏。现在的滚动条会占宽，长列表时右侧多一条基线没有的条。

### L4 `ItemIcon` 的 size 语义：外扩 vs 内缩
- 前端：`parts.tsx:49-58` 在全站 `box-sizing:border-box`（`styles/base.css:5`）下，`width/height=size` + `padding:3px` + `border:1.5px` → 图片可视区 = size-9。
- 基线：`Market.cs:115-125` Border `Width/Height=size`、`Margin=3`（外扩）、`Child Image Stretch=Uniform` → 边框盒 size、图片可视区 = size-3，且四周占位 size+6。
- 应该是：同样的 size 下图标应更大、且与相邻文字之间多 3px。现在的单位卡图标（52）实际画成 43px，与基线差约 6px。

### L5 左色条相对外框的偏移
- 前端：`index.tsx:58` `left:4px; top:6px; bottom:6px`，但它挂在 `UnitCardAction` 的 `inner`（`ui/actions.tsx:71` `margin:1.5px`）里 → 相对外框 5.5 / 7.5。
- 基线：`Bag.cs:110` 色条是卡片 Grid 的直接子元素，`Margin=new Thickness(4,6,0,6)` → 相对卡片 4 / 6。
- 应该是：相对卡片外框 4 / 6（与 S/M9 的额外外框一起修）。

### L6 文字列左边距
- 前端：`index.tsx:70` `marginLeft:6px`。
- 基线：`Bag.cs:113-117` Grid 两列之间没有间距，文字列的留白来自 `ItemIcon` 的 `Margin=3`。
- 应该是：≈3px。现状多 3px（叠加 L4 后图标与文字整体偏右）。

### L7 单位说明块少 3px 上边距
- 前端：`index.tsx:135` `<UnitDetail ... lineHeight={13*1.52} />`，没有上边距。
- 基线：`Bag.cs:86-90` `MakeUnitDetailBlock` 的 TextBlock `Margin=new Thickness(0,3,0,0)`。
- 应该是：说明与名字之间 3px。

### L8 详情面板的内部间距
- 前端：`index.tsx:76` `gap:10px` + `index.tsx:257` 说明 span 无 margin。
- 基线：`Bag.cs:135-140` `StackPanel Margin=22`（无 gap），各 `CardText` 自带 `Margin 3,2`。
- 应该是：元素间距 ≈4px（上下 2 + 2），不是 10px。

### L9 提示框内边距与宽度
- 前端：`parts.tsx:137` `padding:6px 8px`、`maxWidth:360px`；外壳 `GameTooltip` 无 padding。
- 基线：`BridgeWindow.xaml:4-8` `GameTipStyle`：`Padding 17,12`、`MaxWidth 390`；正文 TextBlock 再 `Margin 8,6`、`MaxWidth=360`（`Market.cs:128`）。
- 应该是：左右留白 ≈25px、上下 ≈18px。现状提示框文字贴边，且总宽少了约 30px。

### L10 详情浮窗尺寸：基线是上限，前端是固定值
- 前端：`index.tsx:246-248` `width:480,height:330` → `ui/overlay.tsx:171` 直接写到 surface 的 `width/height`。
- 基线：`OverlayPanel.cs:17-19` `MaxWidth=width;MaxHeight=height`（`Bag.cs:134` 传 480/330），窗口按内容收缩。
- 应该是：内容短时窗口更小。现状短说明也会撑出 480×330 的大空窗。

### L11 `count` 的类型比较（待确认）
- 前端：`index.tsx:106` `count !== undefined && count !== 1`。
- 基线：`Bag.cs:118-119` 用 `Field(row,"count")` 取**字符串**，与 `"1"` 比较。
- 应该是：若后端把 `count` 序列化成字符串 `"1"`，前端会显示「 ×1」而基线不显示。`inventory.py:45-47/75/91` 目前给的是 int，所以现状等价；待确认新后端（`server/`）的序列化。

### L12 帧未到时的占位文案是新增状态
- 前端：`index.tsx:223-232` 渲染「尚未收到军备库数据。」。
- 基线：没有这个状态——`BagPanel` 默认 `Visibility="Collapsed"`（`BridgeWindow.xaml:262`），没帧就什么都不显示；帧到了才 `ShowInventory`。
- 应该是：保留一句占位可以接受（其它屏也这么做），但要知道这是 web 端新增的，不是 1:1 行为。

## 缺失项清单

### D1 底部 RaceDock / 页内导航（= S1）
军备库屏应有 51px 六钮导航（星图/商店/军备库/设施/财政/政策），军备库点亮；现状整条不存在，`shell/dock.tsx:39` 的 `JourneyDock` 是死代码。

### D2 54px 顶栏（= S2）
菜单 / 日志 / 航线标题 / 扇区 / 军费与底线 / 状态 / 待领取 / 支援栏 / 静音 / 资料 / 设置；现状这条带子完全空着。

### D3 支援格入口的分类意图（= M1）
`RequestBag("战斗支援")` 的 `categorized=true` + `消耗品与遗物` 没有被带进屏。

### D4 悬停音效 `ClickCue.Hover`（= M8）
`Bag.cs:111` 有；`audio/deck.ts` 已提供，军备库未接。顺带 `Bag.cs:103` 的 60s 提示时长也没有对应实现。

### D5 面板 Reveal 过场（`Bag.cs:29`）
基线在面板由隐藏变可见且 `AnimateMenu` 时调用 `CommandDeck.Reveal(BagPanel)`；前端军备库直接出现，无任何过场。

### D6 上下文菜单控件形态与键盘入口（= M5）
基线的 `ContextMenu` 还自带 Shift+F10 / 菜单键的键盘打开路径；前端只有 `onContextMenu`（`index.tsx:124-127`），键盘无法打开这张「菜单」。

### D7 切换页签回滚到顶（= M3）
`ArsenalScroll.ScrollToTop()` 没有对应实现。

### D8 卡片的无障碍名（`Bag.cs:104`）
基线 `AutomationProperties.SetName(card,name)` 明确只播报名字；前端没有 `aria-label`（`index.tsx:120-128`），读屏会把标题里的「　counter ×n（停用）」整串读出来。待确认 Fluent Button 的可访问名计算是否包含所有子文本。

---
审计范围说明：只读，未修改任何源码；未执行 pnpm / git / GUI / 构建。带「待确认」的条目均注明了无法离线判定的具体原因。行号以 `star-spire/apps/web/src/` 与 `基线源代码/Desktop/`（协议为 `Archipelago/`）为准。
