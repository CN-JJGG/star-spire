# 审计 20 — routing（路由 / 面板 / 浮窗 / 返回路径）

- 审计对象：`apps/web/src/App.tsx`、`screens/routes.tsx`、`shell/**`、`session/client.tsx`（含 `session/store.ts`、`session/connect.ts`）
- 基线（只读）：`基线源代码/Desktop/*.cs`、`*.xaml`；协议：`Archipelago/*.py`（本报告只在需要时引 `server/slay_web/*.py`）
- 方法：逐条对照 `BridgeWindow.xaml.cs:51-123` 的 `switch(msg.event)` 与 `BridgeWindow.xaml` 的 `MainViews` 层级；标「待确认」的是仅凭静态阅读无法定论的点。
- 结论：**路由壳的骨架在，但「帧 → 屏」只对第一次出现的帧生效，54 顶栏/51 底栏在兄弟面板屏消失，局内退出与读档槽位链路断裂；按当前实现，事件/商店/设施/控制台都会走进死路。**

---

## 严重

### S1. FrameRouter 取的是「最后插入的事件类型」，不是「最新一帧」——route 帧再也回不到星图
- 前端：`apps/web/src/shell/FrameRouter.tsx:13-14`（`Object.values(latest).at(-1)`）、`apps/web/src/session/store.ts:50-51,59-66`（`latest` 按 event 键合并，键序是首次出现顺序）、`apps/web/src/shell/useScreenNav.ts:30-40`（按 `seq href` 去重）。
- 基线：`BridgeWindow.xaml.cs:67-92` —— **每一个** `route` 帧都会关掉 `FacilityPanel/Market/BagPanel/BriefingPanel/Room`，点亮 `Route`，写 `Status`（:92）；`choices` :109-110、`briefing` :94-96 各自独立分发。也就是说基线没有「帧只在第一次出现时处理」这回事。
- 应该：store 显式保存 `lastFrame`（或 FrameRouter 取 `seq` 最大的帧），每帧都送进 `routeFrame()`；`route` 帧必须把任意局内屏切回 `/session/:run/route` 并收起兄弟面板。
- 实际后果：`route → choices → route` 之后 `latest` 键序仍是 `[route, choices]`，`.at(-1)` 永远是旧的 `choices` 帧；`route` 帧被静默忽略。于是「确认选择」「返回航线（发 refresh）」「商店买完」都不会回星图，玩家停在空白 `/story`（`story/index.tsx:985` 在无场景时只渲染空 div）。

### S2. `briefing` 帧在 /route 上不显示；`routeFrame` 的 overlay/effectsVisible 全无人消费
- 前端：`apps/web/src/shell/frameRoutes.ts:34-39,58-60`（`briefing` → `{...stay, overlay:"briefing"}`）、`FrameRouter.tsx:14`（只取 `.screen`）、`useScreenNav.ts:35`（`routeFrame(frame, {} as ViewState)`，overlay 被丢弃）；唯一消费 `briefing` 的是 `screens/story/index.tsx:924,961`。
- 基线：`BridgeWindow.xaml.cs:94-96` → `ShowBriefing(msg)`（`Briefing.cs:19`）；`BridgeWindow.xaml:135` 的 `BriefingPanel` 是 `Grid.RowSpan="3"`、`Panel.ZIndex="4"` 的全窗覆盖层，与当前在哪一屏无关。
- 应该：收到 `briefing` 帧时，在当前屏（包括 `/route`）之上打开战前简报层；「返回航线」发 `refresh`，`launch`/`route` 帧关闭它。
- 实际后果：在星图上点关卡 → 服务端回 `briefing` → 前端停在星图、什么也不弹，无法开始战斗。`effectsVisible` 同样无人读取（见 M5、L3）。

### S3. 商店 / 军备库 / 设施屏没有 54px 顶栏，只留一条空白
- 前端：`apps/web/src/screens/shop/index.tsx:44-48,539`（`PanelFrame` 只让出 `--ss-panel-offset`，屏内无 `Hud`）、`screens/inventory/index.tsx:32-35`、`screens/facility/index.tsx:30-39`、`ui/primitives.tsx:238-246`、`styles/tokens.css:109`（54px）。全仓只有 `route/index.tsx:71` 与 `story/index.tsx:990` 挂 `<Hud/>`。
- 基线：`BridgeWindow.xaml:52-87` 的 54 顶栏属于 `Route`；`Market`（`xaml:171`）、`FacilityPanel`（`xaml:231`）、`BagPanel`（`xaml:262`）都写 `Margin="0,54,0,0"`，**只盖住 54 以下**，顶栏一直露着（含 菜单/日志/ChartTitle/SectorName/军费/Status/查看航线/待领取/支援/静音/资料/设置）。
- 应该：这三屏复用同一 `<Hud/>`（PORT-CONTRACT §8.5 已写「由 Hud.tsx 提供并被其他屏复用」），54px 区不得留空。
- 实际后果：进商店后看不到军费与状态，也点不到菜单/设置/日志。

### S4. 51px RaceDock 只在 route/story 挂；商店、军备库、设施、帝国屏没有导航条 → 死路
- 前端：`apps/web/src/shell/dock.tsx:24-42` 的 `JourneyDock` **从未被渲染**（全仓无引用）；`shop/index.tsx:331-542`、`inventory/index.tsx:196-352`、`facility/index.tsx:51-104` 都没有 RaceDock，也没有 Escape/返回；`mengsk/index.tsx:176-205` 只放了「帝国财政 / 帝国政策」两个钮。
- 基线：`BridgeWindow.xaml:466-470` —— `RaceDock` 位于 `Grid.Row="2"`、`Height="51"`，`Visibility="{Binding Visibility,ElementName=Route}"`；`Market/FacilityPanel/BagPanel` 是 `Route` 的兄弟且 `Route` 一直可见，所以六个钮（星图/商店/军备库/设施/帝国财政/帝国政策）恒在；`NavMap` = `Reload`（`xaml:470` → `BridgeWindow.xaml.cs:160` 发 `refresh`）。`RouteHud.cs:13-24,52-64` 负责当前项置 lit。
- 应该：凡是 `Route` 仍可见的屏（商店/军备库/设施/帝国财政/政策）都挂同一条 51px dock，包含 `星图` 回到 `/route`；不是只画两枚页签。
- 实际后果：商店、军备库、设施、帝国财政按完后没有回星图的入口（浏览器后退不算）；mengsk 屏也回不去星图。

### S5. 会话结束（`closed`）与 `error` 帧不回主菜单、不清面板；前端停在死会话上
- 前端：`apps/web/src/session/client.tsx:33-60`（只 `frames.setConnected`，无导航）、`session/connect.ts:107-115,141-143`（`closed`/410 只置 `ended`）、`session/store.ts:57-58`（只有 `notice` 入通知）、`ui/notify.tsx:43-55`（只订阅 `notice`）。`FrameRouter` 对 `closed` 走 default `stay`。
- 基线：`BridgeWindow.xaml.cs:111-114`（`error` 直接 `throw` → catch :120 弹「群岛会话」）；`:118-123`（`finally` 关掉全部兄弟面板、`Route` 收起、`Landing.IsEnabled=true`，最后 `HomeClick`，只有 `resumeSlot` 时才重开）；`Landing.cs:44-47`。
- 应该：`closed` → 断开会话、`frames.reset()`、关面板并跳 `/home`；`error` → 弹提示后按会话结束处理；两者都不能留在 `/session/:run/route`。
- 实际后果：进程退出后界面仍显示旧星图，点任何按钮都发不出去；只能刷新页面。

### S6. 「读取分存档」的槽位没有交接给会话；实际永远加载最近进度
- 前端：`apps/web/src/screens/saves/index.tsx:353-361` 把槽位写进 `localStorage["ss:pendingSlot"]`（注释还写「由 SessionProvider 建会话时取走」）；`App.tsx:71` 只传 `run`；`session/client.tsx:21-60` 从头到尾没读 `pendingSlot`，`slot` 形参在 App 侧永远 `undefined`。
- 基线：`SaveBrowser.cs:43-51`（`InJourneyLoad`：选槽 → `resumeSlot=slot.Id` → `Send({action:"close"})`）；`BridgeWindow.xaml.cs:121-123`（会话 finally 后带 `resumeSlot` 重新 `EnterCampaign(save,next)`，:60 把它作为 `session.py` 的第二个参数）。
- 应该：选槽后先关当前会话，再以该 slot 重开会话（URL query 或 provider 读 pendingSlot 都行），并在重开后清掉待用槽位。
- 实际后果：局内「读取分存档」看似生效，实际读的是最近存档；这是**存档级**的行为偏差，不只是 UI。
- 附带：`/saves` 与 `/session/:run/saves` 共用同一屏（`App.tsx:81,93`），屏内仍是「读取旅程」的旅程列表；基线局内的 `InJourneyLoad` 只列**当前旅程**的槽位（`SaveBrowser.cs:43-51`），前端却允许局内换到别的旅程（会因 `run` 变化重开会话）。

### S7. 局内「设置 / 资料 / 静音」不可用，菜单里也没有「设置」
- 前端：`apps/web/src/screens/route/index.tsx:71-85` 与 `screens/story/index.tsx:990-1002` 只传 `frame/title/status/effects/onConsole/onSaves/onReturnHome/onInventory`，不传 `onSettings/onWiki/onAudio`；`route/Hud.tsx:293-301` 在回调为空时 `disabled`；`Hud.tsx:194-205` 的「设置」项仅在 `onSettings` 有值时才出现。
- 基线：`BridgeWindow.xaml:71-73` 的「静音 / 资料 / 设置」三钮常驻且可点；`OptionsDialog.cs:183-193` 的路线菜单固定包含「继续旅程 / 设置 / 手动存档 / 读取分存档 / 运行日志 / 保存并返回主菜单」；`HomeMenu.cs:39-41` 的 Esc 也回得到这些入口。
- 应该：局内顶栏三钮可用；菜单固定六项；设置/资料以浮窗打开，**不能**改用顶层 `/settings`（`App.tsx:66-71` 会把 `run` 变空并关掉会话，与基线 ToolWindow 语义相反）。

### 补充：run 变化时的重连（要求项）
- 已实现：`apps/web/src/session/client.tsx:33-60` 以 `[run, slot]` 为依赖，run 变化会 `frames.reset()` 并重建 `connectSession`；离开 `/session/*`（run=""）时 cleanup 关闭句柄。方向与基线「一个 App 生命周期一条会话」（`BridgeWindow.xaml.cs:52` `if(client!=null)return;`）一致。
- 缺口 1：`slot` 永远不传入（S6），所以「读档后带槽位重开」这条重连路径没有触发条件。
- 缺口 2：`closed` 不引发任何路由变化（S5）；基线在 `finally` 后按 `resumeSlot` 重开，否则 `HomeClick`。
- 缺口 3：重连没有次数/时限上限（`session/connect.ts:138-153`），对无效 run 会永久退避。

---

## 中等

### M1. 全局 Esc 与 menu/console/inventory/shop 热键没有接线
- 前端：`App.tsx`、`Hud.tsx` 均无 keydown；`story/index.tsx:336-354` 只处理 Encounter 的 Esc；`settings/index.tsx:276-286` 仅捕获态拦截；`ui/overlay.tsx:173-175` 只负责关栈顶浮窗。
- 基线：`OptionsDialog.cs:140-156` `LauncherShortcut`：`menu_hotkey`/Esc 先关 SaveBrowser（:146），否则 `client!=null` → `OpenRouteMenu()`（:147），`OfficerPage` → 菜单（:148），`homePage!="home"` → 回主菜单（:149）；`console_hotkey`（:144）；`inventory_hotkey`/`shop_hotkey` 仅在 `client!=null && !Room && !BriefingPanel`（:151-153）；`LobbyOverlay` 可见时 Esc 只关对话框（:142）。
- 应该：实现分层键处理（浮窗 → 对话框 → 局内菜单 → 主菜单），并且 Esc 在事件场景里仍先归 Encounter（`Encounter.cs:183`）而不能顺手打开菜单。

### M2. 换屏是「按钮先跳、帧后到」，而不是基线「由 Show*() 帧点亮」
- 前端：`route/Hud.tsx:380-383` `go()` 先 `send` 再 `onNavigate`；`route/index.tsx:76-84,97` 同样 `send`+立即 `navigate`。
- 基线：`BridgeWindow.xaml:470` 的导航钮只发动作（`RouteHud.cs:19-22`），面板由 `ShowShop`（`Market.cs:238-242`）、`ShowInventory`（`Bag.cs:21-31`）、`ShowFacility`（`Facility.cs:164`）真正点亮；动作失败时基线留在星图。
- 应该：导航以对应帧到达为准（或至少等帧确认），错误/延迟时不应先进空屏。当前进商店会先看到「本轮暂无商品」等空态。

### M3. 控制台屏是死路（无关闭/返回，Esc 也不关）
- 前端：`apps/web/src/screens/console/index.tsx:58-125` 只有「命令帮助 / 资料库」，无关闭；`route/index.tsx:76` 的「日志」是单向 `navigate`。
- 基线：`OptionsDialog.cs:163-174` —— 控制台是 `ToolWindow("控制台与运行日志",820,520)`，Esc 或再点「日志」关闭（`RouteConsoleClick` 是 toggle，`RouteHud.cs:27`）。
- 应该：控制台做成浮窗（可 Esc 关闭、可 toggle），或至少提供返回星图。

### M4. `save_prompt` 帧没有消费者——菜单「手动存档」点了没反应
- 前端：`route/Hud.tsx:206-214` 发 `save_prompt`；`shell/frameRoutes.ts:81-83` 把它映射成 overlay 后被丢弃；唯一消费在 `screens/saves/index.tsx:305-313`，且只有停在 `/saves` 时才会跑。
- 基线：`BridgeWindow.xaml.cs:93` → `ManualSaveDialog(Field(msg,"name"))`（`SaveBrowser.cs:28-35`：带建议名的输入框 → `save_slot`）。
- 应该：任意局内屏收到 `save_prompt` 都弹手动存档对话框，确认后发 `save_slot`（空名由后端回落）。

### M5. `effects` 帧没有窗口——「事件效果」整块缺失
- 前端：`shell/frameRoutes.ts:78-80` 只映射 overlay；全仓无 `useLatest("effects")`、无「事件效果」组件。
- 基线：`RouteHud.cs:36-51` `ShowEffects`：`ToolWindow("事件效果",580,430)`，逐条 `event · 来源` + `选项　时限` + 描述，底部「返回星图」。
- 应该：补这个浮窗，并接上触发它的入口（`effects` 帧）。

### M6. `launch` 被拒没有提示；战斗锁没并入 `accepted`
- 前端：`shell/status.ts:55-58` 的 `nextBattleLock` 只被测试引用；`Hud.tsx:207-218` 的手动存档/读档只看 `frame.running`；全仓没有「当前无法启动该关卡。」文案。
- 基线：`BridgeWindow.xaml.cs:115` —— `deck.SetBattle(accepted)`；`!accepted` 时 `deck.Click(Error)` + `ShowNotice("当前无法启动该关卡。")`；`running` 在 :79 也锁 `deck`。`OptionsDialog.cs:189` 的存档/读档禁用读的就是这把锁。
- 应该：`launch` 帧更新全局战斗锁（并与 `route.running` 合并）；拒绝对局给出提示。

### M7. Room（选项列表/奖励卡）的显隐与盒子都和基线不同
- 前端：`screens/story/index.tsx:985-1023` —— Room 期间仍渲染 `<Hud/>`（:990），Room 内容占满 `content`（:971 固定 540 宽的卡片）；`shell/panels.ts:36-40` 的 `panelBox("room").top=54`（无人调用，且与 XAML 不符）。
- 基线：`BridgeWindow.xaml:50,125` —— `MainViews` 行高 `* / Auto / Auto`，`Room` 在 `Grid.Row="1"`（内容自高的底部带，上面是背景图）；`BridgeWindow.xaml.cs:143,151-152` —— 奖励卡与选项列表都 `Route.Visibility=Collapsed`，所以**顶栏 54 与 RaceDock 51 都不在**。
- 应该：Room 显示期间不显示 54 顶栏与 RaceDock；Room 的盒子按 `Grid.Row=1` 处理（底部区域），不是「顶栏之下的全屏页」。把 options 列表建模成独立 `/story` 路由这一层是否保留**待确认**（PORT-CONTRACT §8.1 允许 `story` 屏，但与基线的视觉/返回语义有差距）。

### M8. 未知路径与无效 run 的深链保护不完整
- 前端：`App.tsx:75-79` —— `/` 路由下又挂了 `path="*" element={<Outlet/>}`，未知路径会命中它并渲染空白；顶层 `App.tsx:96` 的 `<Navigate to="/home">` 很可能永远轮不到（React Router 的排序结果**待确认**，但两种结果都不该是空白）。`App.tsx:66-68` 也不校验 `run` 是否存在；`session/client.tsx:42` + `session/connect.ts:138-153` 对不存在的 run 会 `retrying` 无限退避，界面无出路。
- 基线：没有 URL，`EnterCampaign` 只在拿到存档时启动（`BridgeWindow.xaml.cs:51-60`）。
- 应该：未知路径一律回 `/home`；`/session/:run/*` 先校验旅程，失败回 `/saves` 或 `/home` 并提示；重试要有上限与可见状态。

### M9. 「初始馈赠」不是一次性：每次重挂星图都会重发 `select`
- 前端：`screens/route/index.tsx:28,51-58` —— `giftOpened` 是组件 `useRef`，离开 `/route` 再回来就重置。
- 基线：`BridgeWindow.xaml.cs:54,85-90` —— `openGift` 是 `EnterCampaign` 的局部变量，整局只发一次。
- 应该：把「已开馈赠」放到会话级状态（store/provider），或按 route 帧里的已领取状态判断。

### M10. 事件场景期间的状态条文案取错字段
- 前端：`screens/story/index.tsx:993` —— `status={route.missions?.length && scene ? "关卡启动中或进行中" : ""}`，用的是 `missions` 长度，且忽略 `route.running`。
- 基线：`BridgeWindow.xaml.cs:92` —— `Status.Text = running ? "关卡启动中或进行中" : ""`。
- 应该：只由 `running`（或合并后的战斗锁）决定，与任务数量无关。

### M11. 简报层只盖内容区，基线的 `BriefingPanel` 盖整窗（含 54 顶栏）
- 前端：`screens/story/index.tsx:194-196,551` —— `briefingRoot` 是 `content` 内的 `absolute inset:0`，`<Hud/>` 在其外，仍可点。
- 基线：`BridgeWindow.xaml:135` —— `Grid.RowSpan="3"` + `Panel.ZIndex="4"`；`Briefing.cs:40` 盖住全局，顶栏/底栏不可点。
- 应该：简报打开时覆盖整窗，关掉后再恢复顶栏与 RaceDock。（与 S2 叠加：从星图根本打不开简报。）

---

## 轻微

### L1. `panels.ts` / `status.ts` / `dock.tsx` 三套状态机全是死代码
- 前端：`shell/panels.ts:20-89`、`shell/status.ts:28-58`、`shell/dock.tsx:34-42` 只被 `shell/__tests__/shell.test.ts` 引用（全仓无屏幕 import）；实际显隐由各屏各写一套。
- 基线：`BridgeWindow.xaml.cs:67-123` 是唯一分发处——状态机本身应该只有一个。
- 应该：要么让路由壳真正成为唯一分发点（推荐，顺带修 S1/S2），要么删掉这些未接线的导出；不要让测试对「无人调用的正确性」背书。**待确认** lead 是否已裁定「各屏自管显隐」。

### L2. `panelBox("room").top = 54` 与 XAML 不符
- 前端：`shell/panels.ts:36-40`（`room → {top:54}`），对应注释写「Room 只在标签栏之下（xaml:125 Grid.Row=1）」。
- 基线：`BridgeWindow.xaml:50,125` —— `Grid.Row="1"` 是 `Auto` 行，位于星图行（`*`）之下；它不是 54px 顶栏。Room 的顶部取决于星图行剩余高度，不是 54。
- 应该：Room 不套用 54 偏移；或者直接删掉这个未使用的函数。

### L3. `routeFrame` 用假 `ViewState` 调用，`effectsVisible` 无人读
- 前端：`shell/useScreenNav.ts:35` `routeFrame(frame, {} as ViewState)`；`shell/frameRoutes.ts:32-39` 的 `effectsVisible` 全仓无读取点。
- 基线：`BridgeWindow.xaml.cs:80-84` 的 `resumeScene`/`EffectsAction` 是一段真实状态；`RouteHud.cs:28-34` 的文案切换也依赖它。
- 应该：要么把 `effectsVisible` 接到 `Hud` 的 effects 按钮（`story/index.tsx:994` 目前自己算），要么删掉字段，避免两套真相。

### L4. 两个同名 `ScreenName` 集合不一致
- 前端：`shell/frameRoutes.ts:14-25` 没有 `home/saves/settings/console`；`screens/routes.tsx:7-19` 有。类型同名、含义不同。
- 基线：无对应概念（基线是 WPF 面板）。
- 应该：合成一个（或在 shell 里改名 `FrameScreen`），避免新增屏时只改一边。

### L5. `?probe=1` 是基线没有的旁路，会关掉全部帧跳转
- 前端：`shell/useScreenNav.ts:31-32`。
- 基线：无此开关（`BridgeWindow.xaml.cs:51-123` 没有「出图模式」）。
- 应该：移进开发构建或从路由逻辑里拿掉；留在生产里等于给深链/截图开了个隐蔽后门。

### L6. 顶层 `<Route path="*">` 与嵌套 `*` 重复，未知路径渲染空白
- 前端：`App.tsx:78` 与 `App.tsx:96`。
- 基线：无 URL。
- 应该：删掉 `App.tsx:78`，只保留 `App.tsx:96` 的 `Navigate to="/home"`（与 M8 同因）。

### L7. 回主菜单时帧 store 不重置
- 前端：`session/client.tsx:35-38` 只 `setConnected(false)`，不 `frames.reset()`。
- 基线：`Landing.cs:44-47` `HomeClick` 收起 `OfficerPage`、关 `SaveBrowser`、`SwitchPanel("home")`；`BridgeWindow.xaml.cs:121` 还会关掉全部局内面板。
- 应该：`run === ""` 时 `frames.reset()`，避免控制台行/通知/旧 route 帧跨越局次残留。

### L8. 局内首屏的连接态呈现与基线不同
- 前端：`screens/route/index.tsx:60-67` —— 没有 route 帧时整屏居中「正在连接本局群岛服务器…」。
- 基线：`BridgeWindow.xaml.cs:56-58,92` —— 连接期间仍停在 Landing（或 OfficerPage），只把 `Status` 写成连接文案，收到 route 帧才切屏。
- 应该：连接态不应提前进入星图路由（这会让刷新/深链时先看到一张空星图）。**待确认**是否属可接受的迁移差异。

### L9. 「保存并返回主菜单」直接换路由，不等会话收尾
- 前端：`route/Hud.tsx:236-244` `onReturnHome()` → `navigate("/home")`；真正的关闭依赖 `SessionProvider` cleanup 的 DELETE。
- 基线：`OptionsDialog.cs:192` —— `Send({action:"close"})`，等 `EnterCampaign` 的 `finally` 才 `HomeClick`（`BridgeWindow.xaml.cs:121-123`）。
- 应该：语义上已经由 `server/slay_web/session.py:114-117`（DELETE 会先发 `close`）兜住，但前端应在关闭完成后才显示主菜单，避免「主菜单已出、会话仍在写盘」。**待确认**是否可接受。

### L10. `saves` 路由不在 PORT-CONTRACT §8.1 的路由表里
- 前端：`App.tsx:81,93` 注册了 `/saves` 与 `/session/:run/saves`。
- 协议/契约：`docs/PORT-CONTRACT.md:7-13` 只列了 `/home /setup /saves /settings` 与 `/session/:run/{route|story|shop|inventory|facility|mengsk|primal|console}`，没有局内 `saves`。
- 应该：把局内读档的路径写进契约（并明确它是「分存档」而非旅程浏览器），否则下一轮又会被当成「臆造路由」。

---

## 缺失项清单

1. `/session/:run` 下所有 `Job` 之外的 **54px 顶栏常驻**（shop / inventory / facility；mengsk 只留了 54 空白）。
2. **51px RaceDock（六钮）常驻**：shop / inventory / facility 完全缺失；mengsk 只有 2 钮；`JourneyDock` 写了没挂。
3. **星图返回路径**（`NavMap`→`refresh`→route 帧→`/route`）在 4 个屏上不存在。
4. **BriefingPanel 的跨屏打开**（`briefing` 帧在 `/route` 上无消费者）。
5. **事件效果浮窗**（`effects` 帧无消费者）。
6. **手动存档对话框**（`save_prompt` 帧无消费者，仅 `/saves` 屏偶然处理）。
7. **全商品商店的帧入口**（`developer_shop` 分支缺失；见 `frameRoutes.ts:87-89` 与 `BridgeWindow.xaml.cs:105`）。
8. **控制台浮窗语义**（无关闭/返回/Esc；基线是 ToolWindow + toggle）。
9. **局内设置 / 资料 / 静音**（`Hud` 三钮 disabled；菜单缺「设置」）。
10. **全局键位**：Esc / menu_hotkey / console_hotkey / inventory_hotkey / shop_hotkey。
11. **会话结束回主菜单**（`closed`/`error` 无导航、无面板清理）。
12. **读档槽位重启会话**（`resumeSlot`/`ss:pendingSlot` 无人消费）。
13. **战斗锁的跨屏状态**（`nextBattleLock` 未接线，`launch.accepted` 不影响菜单禁用）。
14. **深链守卫**：未知路径 → /home；未知 run → 有界重试 + 可退出。
15. **状态条的 connecting/generating 接线**（`status.ts:36-49` 的 phase 分支无处设置；`route/index.tsx:60-67` 自造了居中文案）。
16. **Room 的 `Grid.Row=1` 底部带语义**（当前是全屏 `/story` + 顶栏常显）。
