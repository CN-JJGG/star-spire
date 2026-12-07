# 只读审计 #09 — route-hud

审计对象：`star-spire/apps/web/src/screens/route/Hud.tsx`（含其挂载点 `screens/route/index.tsx`、`screens/story/index.tsx` 与 `src/shell/dock.tsx` 的接线）
基线：`../基线源代码/Desktop/RouteHud.cs`、`BridgeWindow.xaml:31-41/52-87/466-470`、`BridgeWindow.xaml.cs`、`OptionsDialog.cs`、`Bag.cs`、`Encounter.cs`、`Facility.cs`、`CommandSkin.cs`、`Archipelago/session.py`
只读审计：未运行 pnpm / git / GUI；行号均为实际读取所得。

## 结论

**顶栏与 RaceDock 的几何/色值/文案（54px、#081622、#2E5470、军费负色 #FF8E82 / 正色 #F6D892、creditFloor<0 才出 tooltip、支援 6×34、RaceDock 51px 与 nav-{race}-{lit,idle}、帝国政策计数、菜单 330×370）逐项对得上，但控件皮肤整层用错、设置/资料/静音三钮在真实挂载点永久禁用且菜单丢掉「设置」，加上 54px 顶栏只挂在星图/剧情两屏，route-hud 目前不是可用的全局顶栏。**

---

## 严重

### S1. 顶栏「静音 / 资料 / 设置」永久禁用，菜单里也没有「设置」
- 前端：`screens/route/Hud.tsx:293-301` 三钮分别 `disabled={!onAudio}` / `disabled={!onWiki}` / `disabled={!onSettings}`；`Hud.tsx:196` 的「设置」项包在 `{onSettings && …}` 里。两个挂载点都没传这三个回调：`screens/route/index.tsx:71-85`、`screens/story/index.tsx:990-1002`（只有 `onConsole/onSaves/onReturnHome/onInventory`）。
- 基线：`BridgeWindow.xaml:71-73` 三钮常驻，分别 `Click="SwitchAudio"` / `Wiki` / `MenuSettings`；`BridgeWindow.xaml.cs:43` 的 SwitchAudio 同时把文案切成「静音 / 开启声音」；`OptionsDialog.cs:185` 的「设置」无条件加入菜单。
- 应该：接入 `/settings`（`App.tsx:82` 已有路由）、`openWiki()`（`screens/home/wiki.tsx:57`，对应 `WikiWindow.cs`）、`useAudio().toggle/muted`（`audio/useAudio.ts:78-82`，对应 `CommandDeck.cs` 的 Toggle）；菜单始终含「设置」。现状是路线屏菜单只有 5 项（继续旅程 / 手动存档 / 读取分存档 / 运行日志 / 保存并返回主菜单），基线在旅程中是 6 项。

### S2. 54px 顶栏只挂在星图与剧情两屏，其余旅程屏没有顶栏
- 前端：`Hud.tsx:12` 自述「任何有旅程在跑的屏幕都能复用」，但全仓仅 `screens/route/index.tsx:11` 与 `screens/story/index.tsx:10` 引入；`screens/shop/index.tsx:400`、`screens/inventory/index.tsx:227` 的 `PanelFrame` 让出 54px，却没有渲染 `<Hud/>`；`App.tsx:83-95` 的 `/session/:run/*` 布局层也没有统一顶栏。
- 基线：顶栏是 `Route` 的第一个子元素（`BridgeWindow.xaml:52-54`），Market / FacilityPanel / BagPanel 是它的**兄弟**、`RowSpan="2" Margin="0,54,0,0"`（`BridgeWindow.xaml:171/231/262`），所以进商店、军备库、设施、帝国财政时顶栏一直在。
- 应该：在 `/session/:run` 布局层统一挂 `<Hud/>`（或每屏各挂），至少覆盖 shop / inventory / facility / mengsk / primal / saves / console。现状是这些屏顶部留 54px 空带，军费、状态、菜单、资料、静音入口全部消失。**待确认**：是否计划由 shell 统一补，但缺口本身已成立。

### S3. 顶栏与菜单项全部用了 BlueAction（mediumbluebutton），基线是默认 Button（CommandSkin 任务栏贴图）
- 前端：`Hud.tsx:252-301` 顶栏各钮、`Hud.tsx:195-244` 菜单 6 项全用 `BlueAction`；`ui/actions.tsx:112-115` 的 BlueAction = `mediumbluebutton_up/over/down`。
- 基线：顶栏 `BridgeWindow.xaml:58-59,68-73` 是默认 `Button`（隐式样式 `BridgeWindow.xaml:11-15` 用 `art:CommandSkin`）；菜单 `OptionsDialog.cs:14-17` 的 ActionButton 同样是默认 Button（`Height=34`、`Padding=12,3`、`Margin=3`）。`CommandSkin.cs:10-12` 默认 State="up"，`CommandSkin.cs:24` 落到 `sc2_ui_glues_bluebuttons_taskbarsmallup.png`；`medium*button` 只属于 `GoldAction/BlueAction`（`BridgeWindow.xaml:16-17`）。
- 应该：顶栏与菜单恢复默认 Button + CommandSkin；菜单按钮 34 高、Padding 12,3、Margin 3；禁用态是 CommandSkin `disabled` + 前景 `#8999A4`（`BridgeWindow.xaml:14`），不是 BlueAction 的 `opacity .55`（`actions.tsx:84,102` + `styles/tokens.css:13`）。BlueAction 还自带 `minWidth:62` 与 `margin-right:3`（`actions.tsx:88-91`），把顶栏按钮宽度也带偏了。

---

## 中等

### M1. 支援格点击丢掉 `RequestBag("战斗支援")` 的分类语义
- 前端：`Hud.tsx:348` `onClick={() => onInventory?.()}`（循环里的 `index` 没有带出）；`screens/route/index.tsx:80-84` 只发 `{action:"inventory"}` 再跳转。
- 基线：`RouteHud.cs:101` `RequestBag("战斗支援",index)` → `Bag.cs:15-18` 对 `group=="战斗支援"` 设 `categorized=true; arsenalCategory="消耗品与遗物"` 后发 inventory；`Bag.cs:21-31` 的 ShowInventory 据此绘制。
- 应该：点支援格进入军备库并落到「分类查看 / 消耗品与遗物」。Web 的 inventory 默认 `categorized=false`（`screens/inventory/index.tsx:201`），当前会打开「全部陈列」。附注：基线 `RequestBag` 的 `index` 参数实际未被使用（`Bag.cs:15-18`），丢的是分类状态而不是槽位号；`route/index.tsx:81` 注释里「index」的说法与基线不符。

### M2. Esc 在星图/剧情屏不会打开菜单
- 前端：`Hud.tsx` 没有任何 keydown；`ui/overlay.tsx:173-180` 只在浮窗内用 Esc 关栈顶；全仓 grep `Escape` 只有 home / settings / story 的 Encounter 有监听，路线屏没有。
- 基线：`OptionsDialog.cs:145-148`，`client!=null` 时 Esc / menu hotkey 直接 `OpenRouteMenu()`。
- 应该：路线屏挂一个 Esc（以及快捷键表里的 `menu_hotkey`）打开菜单；浮窗已开时 overlay 的 `stopPropagation` 已保证不会同时触发。否则键盘用户进不了菜单。

### M3. 「查看航线 / 返回事件」文案与显隐反了（剧情屏接线）
- 前端：`Hud.tsx:143-145` 把该钮定义成「只有事件场景在场时才有」的 prop；`screens/story/index.tsx:994` 在 `scene && !mapShown` 时传 label「返回事件」，切到地图（`mapShown=true`）后传 `undefined`，按钮消失。
- 基线：`Encounter.cs:135-136` 事件出现即 `EffectsAction.Visibility=Visible`，文案「查看航线」；`RouteHud.cs:28-32` 点击后只把 Encounter 收起，文案变「返回事件」，**按钮仍在**。
- 应该：事件在场时是「查看航线」；切回地图后按钮保留、文案「返回事件」。现在是文案反了 + 第二次点击的入口被移除。

### M4. Status 没有按 `running` 推导，剧情屏会误报「关卡启动中或进行中」
- 前端：`Hud.tsx:142/276` 用外部 `status` prop；`screens/route/index.tsx:75` 传 `frame.running ? … : ""` 正确；`screens/story/index.tsx:993` 传的是 `route.missions?.length && scene ? "关卡启动中或进行中" : ""`。
- 基线：`BridgeWindow.xaml.cs:92` 只看 route 帧的 `running`：`Status.Text=running ? "关卡启动中或进行中" : ""`。
- 应该：Hud 从 `frame.running` 自行推导（帧已在 props 里），或所有调用点统一传 `running`。现状是剧情事件（非战斗）也显示战斗状态，战斗已启动但无场景时反而不显示。

### M5. 军费/支援图走相对路径，深链下 404
- 前端：`Hud.tsx:180` `path="theme/Blizzard/Factions/icon_minerals.png"`、`Hud.tsx:342` `path={entry.icon ? "assets/" + … : ""}`；`ui/AssetImage.tsx:52-53` 直接把 path 当 `src`，没有过 `ui/paths.ts:10` 的 `pub()`。
- 基线：`BridgeWindow.xaml:80` 打包资源 `Theme/Blizzard/Factions/icon_minerals.png`；`RouteHud.cs:93-96` 用 `Path.Combine(Assets,path)` 读盘。
- 后果：`BrowserRouter`（`main.tsx:3`）下路线是 `/session/:run/route`，`src` 解析成 `/session/:run/theme/…`、`/session/:run/assets/…` → 404 → `AssetImage.tsx:35-49` 退回带 1px 边框的占位块。应与 #01-home 的 M1 同根因处理（在 AssetImage 内部统一 `pub`，或调用处包 `pub()`）。

### M6. 标题与支援格的 ToolTip 不是 GameTooltip，基线是全局游戏皮肤
- 前端：`Hud.tsx:259/262` 用原生 `title`，`Hud.tsx:344` 支援格也是原生 `title`；只有军费包了 `GameTooltip`（`Hud.tsx:269-272`）。
- 基线：`BridgeWindow.xaml.cs:18` 把 `GameTipStyle` 设为全局 ToolTip 隐式样式（`BridgeWindow.xaml:3-10`），`GameTipFrame` 在 `RouteHud.cs:65` 设为 `tooltip-<dockRace>`，所以标题、支援格等所有 tooltip 都带同款框。
- 应该：标题与支援格改用 `<GameTooltip frame={`tooltip-${race}`}>`；现状是浏览器原生灰框，视觉和基线不一致。

### M7. 支援格尺寸偏小，且没有 hover / 键盘焦点边框
- 前端：`Hud.tsx:102` `34×34` + `border:1px`，全局 `box-sizing:border-box`（`styles/base.css:2-6`）→ 内容 32×32，图也是 32（`Hud.tsx:343-347`）；`AssetImageButton` 没有悬停/焦点描边。
- 基线：`RouteHud.cs:90` 内层 Button `Width=34 Height=34`，外面再包 1px Border（`RouteHud.cs:103`）→ 36×36；内层 NodeButton 悬停边 `#508EA6`、键盘焦点 `#9DE5FF`（`BridgeWindow.xaml:49`）。
- 应该：外框 36 或让内容维持 34；补 hover / `:focus-visible` 边框，否则 6 个支援格比基线小一圈且没有可点击反馈。

---

## 轻微

### L1. 序号角标圆角方向错了
- 前端：`Hud.tsx:109` `borderRadius:"0 0 0 2px"`（CSS 顺序 = 左上/右上/右下/**左下**）。
- 基线：`RouteHud.cs:99` `new CornerRadius(2,0,0,0)`（WPF 顺序 = **左上**/右上/右下/左下）。
- 应该：`"2px 0 0 0"`。

### L2. 菜单的内边距比基线少 3px
- 前端：`Hud.tsx:117` `padding:15px`、`gap:6px`，按钮自身没有 Margin。
- 基线：`OptionsDialog.cs:184` StackPanel `Margin=15`，且每个 ActionButton `Margin=3`（`OptionsDialog.cs:15`）→ 左右实际 18、项间距 6。
- 应该：按钮保留 3px 外边距（或容器 18px），否则整列贴左 3px。

### L3. RaceDock 导航钮固定 34 高，基线随 UniformGrid 拉伸
- 前端：`Hud.tsx:119-131`（51 − 1 顶边 − 4×2 − 1×2 − 3×2 = 34），`ui/tabs.tsx:122` 的 RouteDestination 固定 `height:34px`。
- 基线：`BridgeWindow.xaml:466-469` 的 51 与 Margin 4/3 给出 37 高，UniformGrid 内 Button 默认拉伸到 37。
- 应该：去掉固定 34 或改 37；现状底部导航条比基线矮 3px。

### L4. 注释里的基线行号大面积对不上
- 前端：`Hud.tsx:99` 引 `RouteHud.cs:117`、`Hud.tsx:103` 引 `RouteHud.cs:130`、`Hud.tsx:307` 引 `RouteHud.cs:109-132`、`Hud.tsx:339` 引 `RouteHud.cs:128`；本仓库的 `RouteHud.cs` 只有 106 行，DrawSupport 实为 `86-105`（标签 88、小格 90、角标 99、点击 101）。`Hud.tsx:10-11` 说面板「xaml:316 起」，实际是 `171/231/262`（316 是存档浏览器）。
- 基线：`RouteHud.cs:86-105`、`BridgeWindow.xaml:171/231/262`。
- 应该：修正注释；否则后续按注释回查会读错行。

### L5. 支援项没有 icon 时会画一个带边框的占位块
- 前端：`Hud.tsx:342` 空 icon 传空串 → `AssetImage.tsx:35-49` 画 `#0B1C2E` + `#395F80` 1px 边框的占位。
- 基线：`RouteHud.cs:94` 只在 `File.Exists` 时加 Image，没有图就是空白格（角标与 tooltip 仍在）。
- 应该：空 icon 时渲染透明格，不要占位边框。

### L6. RaceDock 先换屏、后等帧，会出现短暂空屏
- 前端：`Hud.tsx:380-383` 的 `go()` 先 `send` 再 `onNavigate`；`screens/route/index.tsx:97` 立即 `navigate`。商店帧未到时 `screens/shop/index.tsx:395-404` 显示「尚未收到商店数据」。
- 基线：`BridgeWindow.xaml:470` 的 NavShop 只 `Send({action:"shop"})`（`Bag.cs:19`），面板由 `BridgeWindow.xaml.cs:106` 收到 shop 帧后 `ShowShop`（`Market.cs:307`）才显示。
- 应该：等对应帧到达再切屏（或沿用上一帧）。注：这不是战斗锁——`session.py:28-34` 的锁只覆盖购买类动作（buy/facility_buy/…），打开商店/设施本身不被拒绝，只是商品只读。

### L7. 「保存并返回主菜单」的备用分支永远走不到
- 前端：`Hud.tsx:236-244` 有 `onReturnHome ? onReturnHome() : send({action:"close"})`；两个挂载点都传了 `onReturnHome`（route:79、story:997）。
- 基线：`OptionsDialog.cs:192` `client!=null` 时一律 `Send({action:"close"})`，`close` 会先 `autosave()` 再退出（`session.py:437-439`）。
- 判定：Web 的导航会卸载 SessionProvider，其 cleanup 调 DELETE（`session/client.tsx:55-59` → `session/http.ts:81-84`），服务端 delete 也会先发 close（`server/slay_web/session.py:113-117`），所以**结果等价**；只是 Hud 里那条 `send close` 分支是死代码。改成统一回调即可，不必按缺陷处理。

### L8. 菜单末项文案写死「保存并返回主菜单」
- 前端：`Hud.tsx:243`。
- 基线：`OptionsDialog.cs:192` 在 `client==null` 时是「返回主菜单」。
- 判定：Hud 只在有旅程时使用，现状触发不到；作为可复用组件的契约不完整，**待确认**是否要支持无旅程场景。

### L9. 顶栏的 `zIndex:2` 没有基线依据
- 前端：`Hud.tsx:62`。
- 基线：`BridgeWindow.xaml:54` 的 Border 没有 Panel.ZIndex，层级由兄弟顺序决定。
- 判定：目前不造成差异，但属臆造样式；可删。

---

## 缺失项清单

- **设置 / 资料 / 静音三个入口**：回调未接、按钮永久禁用；菜单缺「设置」（S1）。
- **其余旅程屏的 54px 顶栏**：shop / inventory / facility / mengsk / primal / saves / console 均未挂 `<Hud/>`（S2）。
- **Esc / menu hotkey 打开菜单**：无任何监听（M2）。
- **支援格的 `RequestBag("战斗支援")` 分类状态**：只发普通 inventory（M1）。
- **「查看航线」态**：事件在场时应显示并可切回地图；现为「返回事件」且切走后按钮消失（M3）。
- **Status 的 running 依据**：剧情屏用 `missions.length && scene` 代替 `running`（M4）。
- **音频按钮的「开启声音」态**：Hud 只有 `audioLabel` 外部传入，没有静音状态来源；基线 `BridgeWindow.xaml.cs:43` 会随 deck.Muted 切换。
- **标题 / 支援格的 GameTooltip 皮肤**：仍用原生 title（M6）。
- **支援格的 hover / focus 边框**：基线 NodeButton 有 #508EA6 / #9DE5FF（M7）。
- **帝国政策导航钮的 active 态**：`Hud.tsx:386/414-418` 支持 `policy`，但 `src/shell/dock.tsx:18-25` 把 `mengsk` 固定映射成 `fiscal`，政策页上「帝国政策」永远不高亮（组件没错，接线未用）。
- **资源 URL 统一 `pub()`**：军费图标与支援图标在 `/session/:run/route` 下会 404（M5）。
- **ChartTitle 的存档名来源**：route 帧没有 `name` 字段（`protocol/frames.ts:36-65`），`screens/route/index.tsx:27,34-49` 只能反查 `/api/journeys`；失败或未返回时会一直显示「当前旅程」，基线 `RenderRoute(msg, save.Name, running)` 直接拿到存档名（`RouteChart.cs:156-158`）。**待确认**：是补协议字段还是接受这个回退。
- **一次性 token**：Hud 不承担领取动作，支援格只负责打开背包；基线 `RequestBag` 的 `index` 也未被使用（`Bag.cs:15-18`），故这里没有 token 语义可丢——记录以免误判为缺失。
