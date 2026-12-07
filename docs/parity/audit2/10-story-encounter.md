# 事件场景 Encounter · 1:1 审计（只读 #10 story-encounter）

被审对象：`apps/web/src/screens/story/index.tsx`（Encounter `:302-432`、EventDetail `:828-859`、屏壳的叠层/顶栏判定 `:918-1025`），连带 `screens/story/parts.tsx`（EventText `:34-93`、DefaultAction `:177-203`、digitOf `:205-208`）与 `screens/story/scene.ts`（parseScene `:28-51`）。
基线：`../基线源代码/Desktop/Encounter.cs`、`BridgeWindow.xaml`（:52-124 Route/Encounter、:466 RaceDock）、`BridgeWindow.xaml.cs`（:63-117 分发、:132-154 ShowRoom）、`RouteHud.cs`（:28-32 EffectsClick）、`OverlayPanel.cs`（:14-35）、`OptionsDialog.cs`（:13-17 ToolWindow/ActionButton）、`Market.cs`（:77-78 CardText、:115-125 ItemIcon）；协议 `../基线源代码/Archipelago/session.py`（:325-346 gift、:700-786 event/outcome、:635 preview）、`event_copy.py`（:117-140）。
方法：逐行对读 + 数值/字符串逐项比对；按要求未跑 GUI、未跑构建、未跑 pnpm。

## 结论

四标签解析、数字键按位置、三栏卡片、gift/outcome 分支与 540×450 详情浮窗的骨架都对上了，**但「查看航线／返回事件」这条返回路径整体失效**（文案反、点一下再也回不去、事件下面也没有星图）；另有事件恢复、Route 收起时机、详情浮窗生命周期、状态文案与详情内边距五处偏差。整体：解析层可信，场景层的返回与叠层结构不是 1:1。

### 已核对通过（记录结论，不计入问题）

- markup 四标签逐 token 一致：`Encounter.cs:85` 的正则与 `scene.ts:15` 同源；`[shake]/[/shake]`（:86-87 ↔ :34-37）、`[ref=]/[/ref]`（:88-89 ↔ :38-41）、`[color=]/[/color]`（:90-91 ↔ :42-45）、`[u]/[/u]` 丢弃（:92-93 ↔ :46）全部对上。
- 转义顺序与颜色换算：`Encounter.cs:93` 的 `&bl;→[、&br;→]、&amp;→&` 与 `scene.ts:23-25` 同序；WPF 8 位色 AARRGGBB → CSS RRGGBBAA 的换序（:90 ↔ `scene.ts:18-20`）正确。
- 数字键按「位置」取卡：`Encounter.cs:184-186` 取 `SceneText.Children.OfType<Button>()` 中第 n 个带 `Tag` 的按钮（= 第 n 个选项，不可用项仍占位），`index.tsx:345-350` + `parts.tsx:205-208` 同义。
- Esc 只切可见性、不发 action：`Encounter.cs:183` 走 `EffectsClick`（`RouteHud.cs:28-32`，无 `Send`）↔ `index.tsx:340-343` 只调 `onEscape`。（文案/回退见 S1。）
- 场景层几何：`SceneColumn` Margin 32,18 + gift 左下 / 否则右中 + width `min(810|740, 60%|54%)` + MaxHeight `H-50`（`Encounter.cs:126-131` / `BridgeWindow.xaml:120` ↔ `index.tsx:357-372`）。
- gift 分支：gift 不画标题、`AncientSignature` 仅 gift 出现、姓名/头衔映射（`Encounter.cs:119-125` ↔ `:374`/`:424-429`）、立绘 `UniformToFill|Uniform`（:122 ↔ `:363`）、遮罩 `#AA06111C→透明` 且 gift 0°/非 gift 180°（:124 ↔ `:366-371`）。
- 正文框：标题 24 Wheat（:138 ↔ `:163`）、Grid Margin 0,2,0,6 + 阵营 panel 皮 + Padding 18,13 + 16px（:139-142 ↔ `:165-166`/`:377-379`）。
- 三栏卡片：MinHeight 60 / Margin 0,6,0,0（:147 ↔ `:168`）、`auto/1fr/auto` 且 Margin 14,9（:153-156 ↔ `:171`）、44×44 图标 + 右 12（:158 ↔ `:396`）、标题 15.5 Wheat（:159 ↔ `:174`）、角标 Padding 7,2 / r3 / #52829E / 11.5 SemiBold / LightCyan（:160-166 ↔ `:176-186`）、卡片皮与 hover 换态（:151/170-171 ↔ `:382`/`:388-390`）。
- preview「返回航线」与 outcome「继续航行」都发 `refresh`（:176-177 ↔ `:412-421`）。
- 事件详情骨架：540×450（`Encounter.cs:53` ToolWindow ↔ `overlay.push :971-972`）、头部 44 图标 + 16 描述（:56-59 ↔ `:834-837`）、关联科技标题 16 Wheat（:62 ↔ `:838`）、每行 28 图标 + 14 标签 + owned 颜色（:68-69 ↔ `:846-849`）、点击发 `event_detail`（:65 ↔ `:842`）、底部「关闭」（:78 ↔ `:855`）。

## 严重

### S1 「查看航线／返回事件」做反了，且隐藏后按钮消失 —— 回不到事件

- 前端：`index.tsx:994` —— `effects={scene && !mapShown ? { label: "返回事件", onClick: () => setMapShown(true) } : undefined}`；`:1006-1008` 只在 `!mapShown` 时渲染 `<Encounter>`；`:983` 只在 `scene.seq` 变化时重置。
- 基线：`Encounter.cs:136` 事件一出现就把按钮文案设为「查看航线」；`BridgeWindow.xaml:68` 该按钮常驻 54 顶栏；`RouteHud.cs:28-32` 的 `EffectsClick` 是**双向切换**：可见时点一下 → 隐藏 + 文案「返回事件」，再点一下 → 重新显示 + 文案「查看航线」，按钮本身一直在。
- 应该是：事件可见时读「查看航线」，点击只把 Encounter 设 Collapsed；隐藏后同一颗按钮读「返回事件」，点击恢复显示（且只在 route 帧才整体 Collapsed，`xaml.cs:82`）。现状有三处：① 可见时写着「返回事件」，点一下反而把事件藏起来（文案与动作相反）；② `mapShown=true` 后 `effects` 变 `undefined`，`Hud.tsx:280` 不再渲染该按钮，页面上没有任何回到事件的入口，只能等服务器再发一帧 choices；③ 无法像基线那样点第二下回到事件。

### S2 事件不再叠在星图上（独立 story 路由），隐藏事件后内容区是空的

- 前端：`index.tsx:1004-1012` 的 `s.content` 只渲染场景 / Room / 奖励卡 / 简报四种层，没有任何星图层（全文件 grep `RouteChart|Chart` 无命中）；`shell/frameRoutes.ts:51` 把带 scene 的 choices 判成 `screen:"story"`，`shell/useScreenNav.ts:35-40` 随即 `navigate("/session/:run/story")`，星图屏被换掉。
- 基线：`BridgeWindow.xaml:90-123` —— Encounter（:117）是星图内容 `Grid`（:90，其中 :96 就是 `ChartScroll/Chart`）的**兄弟层**；`Encounter.cs:134-135` 只把 Encounter 与 Route 点亮，星图一直在下面；`RouteHud.cs:29-30` 只切 `Encounter.Visibility`，所以「查看航线」掀开看到的就是星图，且仍在同一屏。
- 应该是：事件作为星图之上的一层，隐藏它必须露出星图。现状两个后果：① 按 Esc 后 `s.content` 渲染空内容（`:1006` 条件失败，`:985` 也不兜底），既没星图也没入口；② 事件期间点底栏「星图」会 `send(refresh)+navigate("/route")`（`:1017-1020`），与基线「星图=refresh 但不离开事件、route 回来后重开事件」（`xaml.cs:80-84`）不同。

## 中等

### M1 缺 resumeScene：任何 route 帧都会把事件收掉，基线会重开

- 前端：`:951-962` 只用 `storySeq > route.seq` 判可见；没有 `lastScene`，也没有 route 分支里的恢复逻辑（grep `lastScene|resume|running` 在该文件无命中）。
- 基线：`Encounter.cs:113` `lastScene=message.Clone()`；`BridgeWindow.xaml.cs:80-84` 每个 route 帧都算 `resumeScene = EffectsAction.IsVisible && lastScene.scene!="outcome" && mission 仍在 missions 里`，先收起 Encounter，渲染星图后再 `ShowEncounter(lastScene)`，且 `!running` 才恢复。
- 应该是：route 帧到达时，若事件原本在屏上、场景不是 outcome、mission 仍在星图上且没有战斗在跑，就原样重开事件（含文案/滚动重置）。现状：点星图、商店返回、存档回来等任何 route 帧都会让事件消失，玩家得回星图重新选节点；同时缺「running 时不恢复」这条战斗锁。

### M2 choices 列表 / 奖励卡期间基线整条 Route（54 顶栏）收起，端口仍在渲染

- 前端：`:989-1003` 的 `<Hud>` 只看 `route` 是否存在；`:1014-1022` 的 `<RaceDock>` 条件是 `route && !room` —— 即「choices 列表」藏底栏、**奖励卡仍显示底栏**，两种情况都保留顶栏。
- 基线：`BridgeWindow.xaml.cs:135-154` —— 非 scene 的 choices：Room 可见、`Route.Visibility=Collapsed`（:152）；`layout=="cards"` 分支同样 `Route.Visibility=Collapsed`（:143）。顶栏在 Route 里（`BridgeWindow.xaml:52-87`），底栏 RaceDock 的 Visibility 直接绑 `Route.Visibility`（`BridgeWindow.xaml:466`），所以两者一起消失。
- 应该是：choices（含 cards）期间不渲染 Hud 与 RaceDock，只留 Room/DraftPanel。（Room/卡片本体归卡片区审计，此处只记路由/面板层。）

### M3 顶栏状态文案的判据是臆造的：用 missions.length 冒充 route.running

- 前端：`:993` `status={route.missions?.length && scene ? "关卡启动中或进行中" : ""}`。
- 基线：`BridgeWindow.xaml.cs:92` `Status.Text = running ? "关卡启动中或进行中" : ""`，`running` 取自 route 帧的 `running` 字段（`:70`），与 missions 无关。
- 应该是：`route.running ? "关卡启动中或进行中" : ""`（`frames.ts:39` 有该字段，星图屏 `screens/route/index.tsx:75` 就是这么写的）。现状：`missions` 是星图上当前可选节点、通常非空，于是**每次打开事件顶栏都会挂出「关卡启动中或进行中」**，而根本没有战斗在跑。

### M4 事件详情浮窗绑在 story 屏的挂载上：重进会重开旧浮窗，离开期间到的帧会丢

- 前端：`:964-976` 用 `useRef(-1)` 去重 + 取 `state.latest["event_detail"]`；而 store 的 `latest` 永不清理（`session/store.ts:50-68`），组件重挂载时 ref 又从 -1 开始。
- 基线：`BridgeWindow.xaml.cs:97` 的 `case "event_detail": ShowEventDetail(msg)` 在会话主帧循环里（:63-117），来一帧开一扇，与当前显示哪块面板无关；不存在「重进某屏补弹」。
- 应该是：按帧 seq 全局只处理一次（已处理 seq 放到会话级状态 / 让浮窗宿主订阅帧），且不依赖 story 屏是否挂载。现状：① 去「日志 / 背包 / 存档」再回 story，同一份旧 `event_detail` 会再弹一次；② 帧在别的屏到达时当时不弹，等下次进 story 才弹（可能已是几分钟前的详情）。

### M5 事件详情的内容区少了 22px 内边距

- 前端：`styles.detail`（`:269-275`）无 padding，`EventDetail`（`:832`）直接铺在 overlay 的 `body` 上（`ui/overlay.tsx:136`，无内边距，只有 17px 的 `dock`，`:135`）。
- 基线：`Encounter.cs:54` `new StackPanel{Margin=new Thickness(22)}`，外面还有 OverlayFrame 的 `DockPanel Margin=17`（`BridgeWindow.xaml:49`）；合计左右上内缩约 39px。
- 应该是：详情正文再加 22px。现状：图标/描述贴着浮窗边框，长描述换行宽度比基线宽 44px。

## 轻微

### L1 详情浮窗的「关闭」按钮：基线整行宽，前端右对齐小按钮

- 前端：`:854-856` `detailFooter{justifyContent:"flex-end"}`。
- 基线：`Encounter.cs:78` `DockPanel.SetDock(close,Dock.Bottom)` —— DockPanel 子元素默认 Stretch，按钮横贯整行。
- 应该是：底部整行宽的「关闭」。

### L2 新一帧事件不滚回顶部

- 前端：`:372` `sceneColumn` 是同一个滚动容器，`:983` 只重置 `mapShown`，没有 `scrollTop=0`。
- 基线：`Encounter.cs:178` `SceneColumn.ScrollToTop()`，每份新 encounter 都回顶。
- 应该是：`frame.seq` 变化时滚回 0。现状：先看长事件再进下一个，会停在上一份的滚动位置。

### L3 outcome 场景没有淡入

- 前端：`:417-421` 直接渲染。
- 基线：`Encounter.cs:179` `if(outcome && AnimateMenu) SceneText.BeginAnimation(OpacityProperty, Fade(0,1,200))`。
- 应该是：outcome 帧 200ms 透明度 0→1（受动画开关约束，见 L4）。

### L4 AnimateMenu 开关没移植：抖动与淡入无条件播放

- 前端：`parts.tsx:51-67` 只要出现 `[shake]` 就挂 CSS 动画，没有读任何设置。
- 基线：`Encounter.cs:94` `if(shake && AnimateMenu)`、`:179` 同上；`HomeMenu.cs:85` `AnimateMenu => menuMotion && SystemParameters.ClientAreaAnimation`（设置项 + 系统「减少动画」）。
- 应该是：接设置里的 `menuMotion` 与 `prefers-reduced-motion`，关掉时 `[shake]` 出静态文字。待确认：设置屏是否已存这个开关（web 侧 grep `animateMenu` 无结果）。

### L5 [shake] 区间里的 [ref=]：基线不生成链接，前端仍可点

- 前端：`parts.tsx:55-88` 对 `run.shake` 只换字形渲染，`run.ref` 照样包 `<button>`。
- 基线：`Encounter.cs:94-107` 是 if / else-if 链 —— 抖动分支先命中，`link` 永远走不到 else，抖动文字是纯文本。
- 应该是：抖动段忽略 ref（跟随基线），或确认基线是 bug 后两侧统一。

### L6 抖动相位按「本段第几个字」算，基线按「整个 TextBlock 已加多少 Inline」算

- 前端：`parts.tsx:62` `animationDelay: ${(j*37)%100}ms`。
- 基线：`Encounter.cs:100` `BeginTime=TimeSpan.FromMilliseconds((label.Inlines.Count*37)%100)`，计数跨 run 累加。
- 应该是：相位用「本条 EventText 内累计字数」而不是段内下标。待确认：只有一段抖动且从行首开始时两者等价，肉眼多半看不出。

### L7 事件详情描述被当 markup 解析（基线是纯文本）

- 前端：`:836` `<EventText markup={field(frame.description)} size={16} />`。
- 基线：`Encounter.cs:58` `CardText(Field(msg,"description"),16,AliceBlue)` —— 不解析标签。
- 风险：`event_copy.detail()` 的 description 是 `tr(...)` 纯文案（`event_copy.py:135`），一旦词条里出现 `[color=…]` 这类字面量，基线原样显示、前端会吞掉。待确认：词条是否可能含 `[`。

### L8 奖励卡正文被当 markup 渲染，且引用画了链接却点不动（跨区，同组件）

- 前端：`:712`、`:746-750` 的 `<EventText>` 未传 `onRef`；`parts.tsx:80-89` 的按钮 `onClick={() => onRef?.(key)}` 什么也不做，只留下下划线。
- 基线：奖励卡简报正文是纯 TextBlock（`RewardCards.cs:18` `DraftBriefingStory.Text=...`），不解析也不出链接；`EventText` 只用于事件正文与选项描述（`Encounter.cs:141`/`:159`）。
- 应该是：奖励卡正文回到纯文本（或至少不要画不可点的链接）。属卡片区，记在这里是因为分叉点在 `EventText` 组件。

### L9 缺图时的退化不同

- 前端：`:363` `<AssetImage …>` 无图时给占位底板（ui 的 AssetImage 默认 #0b1c2e + #395f80 边）；`:396` 选项图标只要 icon 非空就渲染。
- 基线：`Encounter.cs:123` `EncounterArt.Source = File.Exists(path) ? ReadArt(path,0) : null` —— 缺图就是空白，露出 `#071322` 底；`:158` 选项图标 `if(File.Exists(icon))` 才加。
- 应该是：缺图不铺占位（或让占位与 `#071322` 同色）。待确认：AssetImage 缺图的实际画法。

### L10 禁用选项的视觉与悬停（待确认）

- 前端：`:387` `disabled={busy || option.available === false}` 交给 Fluent Button；`ui/actions.tsx:166-169` 的 NodeButton 没有像 MediumButton 那样加 `disabledOpacity`，但 Fluent 自带的禁用前景色仍会生效；禁用元素通常也收不到 mouseenter，`:389-390` 的 hover 皮肤不会亮。
- 基线：`Encounter.cs:173` 只设 `IsEnabled=false`，`NodeButton` 模板（`BridgeWindow.xaml:49`）没有 disabled 触发器，外观与可用时一致；模板的 `IsMouseOver` 触发器在禁用时仍会亮边（不可用原因写在描述红字里，`session.py:726`）。
- 应该是：不可用选项外观不变、只是点不动。待确认：实机确认 Fluent 禁用色是否把标题/描述一起变灰、hover 边是否还亮。

## 缺失项清单

1. `EffectsAction` 的双向切换与「返回事件」态（`RouteHud.cs:28-32`、`Encounter.cs:136`）—— 无（S1）。
2. 星图作为事件底图（`BridgeWindow.xaml:90-123`）—— 无（S2）。
3. route 帧恢复事件 `resumeScene/lastScene`（`xaml.cs:80-84`、`Encounter.cs:113`）—— 无（M1）。
4. `running` 参与事件恢复与顶栏状态（`xaml.cs:70/92`）—— 无（M1/M3）。
5. choices / cards 期间收起 Route（`xaml.cs:143/152`）—— 无（M2）。
6. 事件详情浮窗的会话级生命周期（`xaml.cs:97`）—— 无（M4）。
7. 详情 22px 内边距（`Encounter.cs:54`）—— 无（M5）。
8. 关闭按钮整行（`Encounter.cs:78`）—— 无（L1）。
9. 新事件滚回顶部（`Encounter.cs:178`）—— 无（L2）。
10. outcome 淡入 200ms（`Encounter.cs:179`）—— 无（L3）。
11. 动画开关 `AnimateMenu`（`HomeMenu.cs:85`、`Encounter.cs:94/179`）—— 无（L4）。
12. 抖动段抑制链接（`Encounter.cs:94-107`）—— 无（L5）。
13. 缺图不铺占位（`Encounter.cs:123/158`）—— 无（L9）。
14. 数字键 1-9 只映射到选项、不含「返回航线 / 继续航行」—— **已实现且与基线一致**（记录，不算缺失）。

## 各档数量

- 严重 2 条（S1、S2）
- 中等 5 条（M1-M5）
- 轻微 10 条（L1-L10）
- 缺失项 14 条（其中第 14 项为「已实现」记录）
