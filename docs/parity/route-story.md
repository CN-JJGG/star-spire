# 星图 / 剧情屏 1:1 审计（RouteChart · RouteNode · RouteHud · Encounter · Briefing · RewardCards）

被审对象：apps/web/src/screens/route/**、apps/web/src/screens/story/**、apps/web/src/ui/**
基线：../基线源代码/Desktop/RouteChart.cs、RouteNode.cs、RouteHud.cs、Encounter.cs、Briefing.cs、RewardCards.cs、BridgeWindow.xaml、BridgeWindow.xaml.cs

## 结论

几何与配色是逐值对上的（四项尺寸常量全部在用、ChartInk 六色精确、节点八边形/弧线/名牌/角标全部 1:1），但 story 屏把源码里「同一个窗口内的一层」做成了独立全屏路由屏：顶栏与 RaceDock 在事件里消失、「查看航线」按钮整个缺失、非卡片版选项列表（Room）根本没实现、数字键还会选错卡。**不合格。**

### 已核对通过（记录核对结论，不计入问题）

- RouteNode.cs:9-11 的 NodeDiameter=86 / StatusWidth=49 / NameWidth=108 / NodeWidth=245 / CenterOffset=93 **全部用上**：layout.ts:11-16 定义；Node.tsx:13-18 组三列 49/86/108；Chart.tsx:253 用 `item.x - CenterOffset` 定位，与 RouteChart.cs:118 的 `Canvas.SetLeft(node.Button, x - CenterOffset)` 同式。
- ChartInk 六色逐个核对：ChartWire #466c83(70,108,131)、Plaque #071422(7,20,34)、Danger #ffb14d(255,177,77)、BossRed #ff6671(255,102,113)、OpenGold #70e0ff(112,224,255)、DoneTeal #52cea8(82,206,168) —— Node.tsx:68/113 与 Chart.tsx:25 全部精确。源码 RouteNode.cs:13-18 里**没有**第三组红（#7A0000 一类）；若指的是 Plaque(7,20,34)，已按 #071422 用在徽章描边上。
- 节点几何全部对上：halo inset 4 / 1.2px / opacity .55；sphere inset 8 / 边框 2.0|1.5；Boss 与 Risk 的 path 字符串、2.6|2.8 描边、24x20 徽章、`!` 11px SemiBold；名牌 margin 4,0,2,0 / padding 6,3,5,3 / 左 2px / 圆角 0,3,3,0；标题 13px / 行高 17 / MaxHeight 51；族名 11px；角标 11.5 SemiBold / #E0FFFF / #52829E 边 / rgba(12,26,36,.549)。
- 军费负色 #FF8E82、正色 #F6D892（Hud.tsx:181 vs RouteHud.cs:69），透支底线 ToolTip 条件（Hud.tsx:176 vs RouteHud.cs:70），军费胶囊 Padding 11,4 / r3 / #A80A1C2A / #678BA3（Hud.tsx:78-85 vs xaml:78-84）。
- 支援 6 格的数量、序号角标 10px / LightCyan / rgba(4,12,20,.745) / 圆角 2,0,0,0 / Padding 3,0,2,0（Hud.tsx:104-115 vs RouteHud.cs:99）；空格的＋与 SlateGray（Hud.tsx:334 vs RouteHud.cs:102）。
- RaceDock 皮肤前缀 `nav-{dockRace}-{lit|idle}`、hover 一律 -lit、选中 White 其余 LightSteelBlue（Hud.tsx:386-388 vs RouteHud.cs:19-22）；51px 高、#0B141B、顶部 1px #426279、MaxWidth 832|1080、Margin 18,4、外框 1px #577387 + 四段竖向渐变（Hud.tsx:119-131 vs xaml:466-469）。
- 扇区页签 Height 30 / MinWidth 112 / Padding 14,0 / Margin 2,0（tabs.tsx:67-70 vs RouteHud.cs:78）。
- DraftFrames 五个框名与 `unitCard ? 0 : quality-1` 取法（index.tsx:624/698 vs RewardCards.cs:9-10/55）；品级色表（scene.ts:72-92 vs Market.cs:75）。

## 严重

### S1 事件场景整屏覆盖，54px 顶栏与 51px RaceDock 一起消失
- 前端：screens/story/index.tsx:133（root 写死 `position:absolute; inset:0`）、:136（encounter 同样 inset 0）、:328。
- 源码：BridgeWindow.xaml:52 的 Route DockPanel 里，xaml:54-87 是 Height 54 顶栏，xaml:117-123 的 Encounter 只是它下面的一个填充 Grid，xaml:466 的 RaceDock（Height 51，Visibility 绑 Route.Visibility）在窗口底。
- 应该是：事件场景只占「顶栏下、dock 上」的中间区域；顶栏（菜单/日志/标题/军费/支援）与 RaceDock 在事件期间照常可见可点。现在进入事件后整条顶栏与导航栏都不见了。

### S2 「查看航线 / 返回事件」按钮缺失，Esc 被改成向服务器发 refresh
- 前端：story/index.tsx:302-309（Esc 直接 `send({action:'refresh'})`）；story/index.tsx 全文没有对应按钮；route/index.tsx:71-85 也没给 Hud 传 `effects`。
- 源码：xaml:68 `Button Name=EffectsAction Visibility=Collapsed Content=查看航线 Height=34 Padding=12,2 Margin=0,0,8,0`；RouteHud.cs:28-32 EffectsClick 只切 `Encounter.Visibility` 并在「查看航线 / 返回事件」间换文案；Encounter.cs:135 在事件里把它设为 Visible；Encounter.cs:183 的 Esc 走的是 **EffectsClick**。
- 应该是：Esc 与按钮都只切换可见性、不发任何 action；发 refresh 等于把场景丢掉（其后再无「返回事件」入口）。

### S3 非卡片版 choices（Room 选项列表）完全没实现，屏是空的
- 前端：story/index.tsx:866 —— `if (!scene && !cards && !shownBriefing) return <div data-screen=story />`，即遇到非 cards 的 choices 帧就是一块空白。
- 源码：BridgeWindow.xaml.cs:132-154 ShowRoom —— `draft = Field(message,'layout')=='cards'`；不是 cards 时显示 RoomList（xaml:125-133：RoomTitle 22 SemiBold #75C9EF、Options ListBox MaxHeight 140、描述 MaxHeight 82 #C4DFF0、确认选择 / 返回航线），并把 `Route.Visibility` 收起。
- 应该是：`layout != cards` 的帧渲染 RoomList；`ReturnFromRoom` 在 `choiceCommand == 'reward'` 时隐藏（xaml.cs:146）；`ConfirmChoice.IsEnabled = Options.SelectedItem != null`（xaml.cs:149）。

### S4 数字键 1-9 会选到错的卡
- 前端：story/index.tsx:311-316 —— `options.filter(o => o.available !== false)[index]`。
- 源码：Encounter.cs:184-186 —— `buttons = SceneText.Children.OfType<Button>().Where(b => b.Tag is string)`，取 `buttons[index]`，**按按钮位置**；该项 disabled 就什么都不发生。
- 应该是：第 n 键 = 第 n 张卡（与角标 1..n 对齐）。现在只要前面有一个 `available:false`，按 2 会选中第 3 张。

## 中等

### M1 节点 ToolTip 皮肤写死 terran
- 前端：screens/route/Node.tsx:77 `frame='tooltip-terran'`。
- 源码：RouteHud.cs:65 `Application.Current.Resources['GameTipFrame'] = 'tooltip-' + dockRace`，xaml:7 的 ToolTip 模板取 DynamicResource。
- 应该是：`tooltip-${dockRace}`（zerg / protoss 时换图）。当前异虫/星灵下节点提示仍是人族皮。

### M2 战前简报左卡皮肤跟了阵营
- 前端：story/index.tsx:531 `state={skin + '-card'}`。
- 源码：xaml:146 固定 `State='terran-card'`（跟阵营的只有 BriefSkin 面板 Briefing.cs:23 与列表卡 Briefing.cs:69）。
- 应该是：左卡恒为 terran-card。

### M3 支援格整体比源码小 2px
- 前端：Hud.tsx:102 `supportCell` 34x34 且 1px 边框算在这 34 里，:340-351 内图 32x32。
- 源码：RouteHud.cs:90 `Button Width=34 Height=34 Margin=1` + :103 `Border BorderThickness=1` → 外框 36x36、内层 34x34、图 34。
- 应该是：外 36（或把 1px 边框画在 34 之外），内空 34。

### M4 顶栏「静音 / 资料 / 设置」永远是禁用态
- 前端：Hud.tsx:293-301 以 `disabled={!onAudio}` / `!onWiki` / `!onSettings` 兜底；route/index.tsx:71-85 三个回调一个都没传。
- 源码：xaml:71-73 三个按钮始终可用（SwitchAudio / Wiki / MenuSettings），没有禁用态。
- 应该是：三个按钮接上实现；接不上时至少不要把源码里可用的按钮画成灰的（会让人以为功能坏了）。

### M5 扇区背景图必然 404
- 前端：Chart.tsx:32-36 → `assets/commanders/background_swarm.png` / background_void / background_nebula。
- 源码：RouteChart.cs:94 `OfficerImage(file,1920)` → Landing.cs:18 读 `<slay_assets>/commanders/<name>.png`。
- 事实：apps/web/public/assets/ 下只有 adventure_gear_catalog.json、icons/、unit_descriptions_zhcn.json，**没有 commanders/**。
- 待确认：sync-assets.py 是否该同步 commanders/*.png；若不该，则三张背景应按源码的「文件不存在就置空」（RouteChart.cs:92-94 其实只判断切换、不判断存在，图在包里）处理，而不是留一个 404 占位。

### M6 滚轮缩放步长与源码不同
- 前端：Chart.tsx:141 直接传 `event.deltaY`（浏览器按像素给，常见 100 或其它），:119 再套 `1.12^(delta/120)`。
- 源码：RouteChart.cs:35-36 与 :51 —— WPF 的 `e.Delta` 每格恒为 ±120，`1.12^(delta/120)`。
- 应该是：把 deltaY 归一化成 ±1 格（±120）再算，否则一格滚轮的缩放比是 1.099 而源码是 1.12，且不同浏览器/设备不一致。

### M7 节点按钮高度少 2px
- 前端：Node.tsx:84 `height: NodeDiameter`（86），NodeButton 模板自带 1px 透明边（xaml:49）。
- 源码：RouteNode.cs:41 的 row 高由 marker 撑到 86，按钮边框在其外 → 外高 88。
- 应该是：86（内容）+ 2（1px 边）= 88，否则 86 的 marker 会被压进 84 的内容区。

### M8 掉落行的 ToolTip 皮肤
- 前端：story/index.tsx:744 用 GameTooltip 默认 `tooltip-lobby`。
- 源码：此时 GameTipFrame 已被 RouteHud.cs:65 设成 `tooltip-<dockRace>`，全局资源直到下次改。
- 应该是：`tooltip-${skinPrefix(race)}`。

### M9 点支援格不带索引
- 前端：Hud.tsx:348 `onInventory?.()`；route/index.tsx:80-84 发 `inventory` 再跳屏。
- 源码：RouteHud.cs:129 `RequestBag('战斗支援', index)` —— 打开背包并定位到第 index 项。
- 应该是：把 index 一起带过去（点第 3 格与点第 1 格不该一样）。

### M10 DefaultAction 重复实现，且注释与仓库事实相反
- 前端：story/parts.tsx:139-199 自拼一套 DefaultAction，注释写「src/ui 还没有对应的导出件 DefaultAction」。
- 事实：ui/index.ts:20 已 `export { DefaultAction } from './faction'`，实现见 ui/faction.tsx:66（对应 xaml:11-15 的 Padding 18,10）。
- 应该是：ui 层给出两个规格（xaml:11-15 的默认钮 / OptionsDialog.cs:14 的 Height 34 + Padding 12,3 + Margin 3），各屏引用同名件；不要让 story 自己再拼一个同名控件，否则「一个源码控件 = 一个前端控件」直接破功。

### M11 RouteDestination 的文字色被写死
- 前端：ui/tabs.tsx:118 `color: var(--ss-window-fg)`（#edf4ff）；RaceDock 在 Hud.tsx:388 覆盖，奖励卡的 take 钮（story/index.tsx:721-729）没覆盖。
- 源码：RewardCards.cs:47 `take.Foreground = Brushes.AliceBlue`（#F0F8FF）；RouteHud.cs:22 的 White / LightSteelBlue 由 DockSelection 逐钮覆盖。
- 应该是：take 钮给 AliceBlue（或在调用点覆盖）。待确认是否改成 RouteDestination 暴露 color，而不是调用点各自写。

### M12（待确认）关于「94px 头部」
- RouteHud.cs 全文没有 94px 头部：它的顶部相关代码只有 54px 顶栏那一组（RouteHud.cs:52-85）与 51px RaceDock（xaml:466）。94px 头部条属设施页（xaml:232-258，前端 screens/facility/parts.tsx:583 `height: 94px`）。
- 若口令指的是 RouteHud 的顶栏 → Hud.tsx:56 的 54px 正确，本项可忽略；若确实要 94px → 源码里找不到出处，不应加。

## 轻微

- m1 screens/route/layout.ts:74 `Math.sign(deltaY) || 1` vs RouteChart.cs:126 `Math.Sign(delta.Y)`：竖直差为 0（同层连线）时 C# 给 0、前端强制 1，切线方向会不同。
- m2 Chart.tsx:222 拖拽阈值写死 4px；RouteChart.cs:69 用 `SystemParameters.MinimumHorizontal/VerticalDragDistance`（系统值、设备无关单位），高 DPI 下不等价。
- m3 Chart.tsx:196 渐变写 `linear-gradient(130deg, …)`；xaml:95 是 StartPoint 0,0 → EndPoint 1,.85。角度是近似，四个色标与 alpha 都对（A2/2B/23/B2 → .635/.169/.137/.698）。
- m4 Chart.tsx:41 拖拽光标用 `grabbing`；RouteChart.cs:71 是 `Cursors.ScrollAll`（四向箭头）。
- m5 story/index.tsx:599 「跳过战斗」缺 ToolTip；xaml:166 有「直接结算本关胜利和胜利奖励」。
- m6 story/index.tsx:712 单位卡描述用 EventText；RewardCards.cs:70 用 `MakeUnitDetailBlock(...,14,false)`（单位专属排版）。
- m7 story/index.tsx:534-536 星球是静态图；xaml:145 是 OrbitPlanet（3D，Briefing.cs:30-31 还会 SetMotion）。前端注释已声明，属已知降级。
- m8 layout.ts:28-43 找不到图时靠 AssetImage 占位；RouteChart.cs:25 回落 `Stars.Source`。占位观感与源码不同。
- m9 route/index.tsx:34-49 用 journeys 接口反查旅行名当 ChartTitle；源码是 `RenderRoute(msg, save.Name, running)`（BridgeWindow.xaml.cs:83）直接传。属协议缺口下的取舍。

## 自造装饰（源码里找不到出处）

1. story/index.tsx:217-218 + 613-617 —— 全屏 `rgba(2,8,16,0.72)` 遮罩 + 18px 居中「关卡启动中或进行中」。源码 BridgeWindow.xaml.cs:115 只有 `deck.SetBattle(accepted)`，失败才 ShowNotice；xaml 里没有任何启动遮罩。
2. story/index.tsx:170 `sceneAction: alignSelf:flex-start; margin-top:6px`。源码两处就是普通 ActionButton（Encounter.cs:176-177，自带 Margin 3），没有靠左与额外上边距。
3. screens/route/Node.tsx:24 sphere 的 `background:#0b1c2e`。RouteNode.cs:55-60 的 Ellipse 只有 Fill(贴图)+Stroke，缺图时源码走 Stars 图，不是色块。
4. Node.tsx:34 `stateText` 的 `lineHeight:15px`。RouteNode.cs:89-97 未设行高。
5. Node.tsx:32 `bang` 的 `lineHeight:20px`（同行的 paddingTop 3px 有出处）。RouteNode.cs:82-85 只给 Margin 0,3,0,0。
6. Hud.tsx:113 序号角标 `lineHeight:13px`。RouteHud.cs:99 未设行高。
7. Hud.tsx:117 `menuCol` 的 `gap:6px`。OptionsDialog.cs:184 只有面板 Margin 15 + 按钮自带 Margin 3，源码没有额外的间距项（6px 是两个 3px 的等价推演）。
8. story/parts.tsx:53 每次渲染注入 `<style>` 定义全局 `@keyframes ss-scene-shake`。动画参数（100ms、±0.85、alternate infinite、delay=(i*37)%100）来自 Encounter.cs:98-100，但「全局一次性样式注入」这个做法源码没有。

## 统计

| 档位 | 数量 |
| --- | --- |
| 严重 | 4 |
| 中等 | 12 |
| 轻微 | 9 |
| 自造装饰 | 8 |
