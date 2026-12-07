# 审计 02 · setup-lobby（选指挥官页 / CommanderLobby）

审计对象：`apps/web/src/screens/setup/**`（重点 CommanderScreen）
基线：`基线源代码/Desktop/CommanderLobby.cs`、`BridgeWindow.xaml:331-465`、`CommanderStage.cs`、`JourneySetup.cs`、`OptionsDialog.cs:140-156`
协议：`Archipelago/generate.py`（presets / validate_new_commander）

---

## 结论

结构骨架与皮肤拆分（OfficerTile 53×67、InfoSkin/UnitSkin/SupplySkin、144/* 分栏、78 圆、分组头、机制横幅）已经 1:1 落到位，但**三处硬伤**：8 位 hex 把 WPF 的 `#AARRGGBB` 当成 CSS 的 `#RRGGBBAA` 抄，信息框与两个浮窗底色变成近透明红；`LobbySizeChanged` 的缩放 + inset 算式整体没实现，改成固定 1120×746 居中缩放；遗物按钮被改成「切到初始军备页」，遗物浮窗整个缺失。

---

## 严重

### S1 · 8 位 hex 直抄 ARGB → 信息框 / 浮窗底色错成近透明红
- 前端：`screens/setup/CommanderScreen.tsx:136` `background: "linear-gradient(#e6061220, #dd040c17)"`
  前端：`screens/setup/DifficultyStep.tsx:16`、`screens/setup/ExtraStep.tsx:13` `background: "#fc051021"`
- 基线：`BridgeWindow.xaml:411-417`（OfficerInfoFrame `Background` 渐变 `#E6061220` → `#DD040C17`）；`BridgeWindow.xaml:446`（浮窗 `Background="#FC051021"`）
- 应该是：WPF 的 8 位写法是 `#AARRGGBB`，CSS 的 8 位是 `#RRGGBBAA`。现值被解析成
  `rgb(230,6,18)` 12.5% alpha（信息框）与 `rgb(252,5,16)` 12.9% alpha（浮窗）——即**红色半透明**，
  而基线是深海军蓝不透明底（`rgba(6,18,32,.902)`→`rgba(4,12,23,.867)`、`rgba(5,16,33,.988)`）。
  同一错误还在 `styles/tokens.css:59` `--ss-credit-bg: #a80a1c2a`（非本区，供参考）。
  修法：改成 `rgba()` 或 6 位 hex + rgba 叠层。

### S2 · 1120×746 缩放与 inset 算式整体缺失
- 前端：`CommanderScreen.tsx:88-97`（`useFitScale`：`min(innerWidth/1120, innerHeight/746)`）、`:104`（`layout` 固定 `width:1120px;height:746px;left/top:50%`）、`:242`（`translate(-50%,-50%) scale(s)`）、`:125`（controls 固定 `left:72px`）、`:106`（stage 固定 `left:595px`）
- 基线：`CommanderLobby.cs:124-133` `LobbySizeChanged`：
  `scale=min(w/1120,h/746)`；**`width=e.NewSize.Width/scale`（逻辑宽度随窗口变，不是常量 1120）**；
  `inset=max(34,(width-min(width,1520))*.5+width*.058)`；
  `LobbyControls.Margin=(inset,91,0,50)`；
  `Stage.Margin=(max(inset+535,width*.455),54,max(0,(width-1720)*.38),0)`，`OfficerArt.Margin=Stage.Margin`
- 应该是：页面按 `w/scale × h/scale` 铺满窗口（无黑边），控件左边距走 inset 公式、舞台左边距走
  `max(inset+535, width*.455)`。现在的实现只在 1120:746（≈1.501）时等价：
  - 16:9 的 1920×1080：scale=1.448，基线逻辑宽 1326 → 舞台左 `max(111,604)=604`、控件左 111；
    前端把内容压进 1622×1080 的居中带，左右各留 ~149px、顶栏（`BridgeWindow.xaml:384` 是整窗宽）断在带内，
    且控件左仍是 `72*1.448≈104`。
  - 逻辑宽 1720 时基线 inset=199.76（控件右移 ~200），前端恒为 72。
  - 竖直方向同理：基线 `bottom:50` 相对"窗口/scale"，前端固定 746 会在高窗口上下留边。
- 说明：`CommanderScreen.tsx:26-28` 的注释把「省掉逐块 margin」当成等价，**不等价**；`useFitScale`
  保留了缩放但丢掉了按窗口重算的 margin。

### S3 · 遗物交互臆造 + 遗物浮窗（DossierRelicPanel）缺失
- 前端：`CommanderScreen.tsx:333` `<ItemAction className={s.relic} onClick={() => onTab("supplies")}>`
- 基线：`BridgeWindow.xaml:426-437` RelicButton → `CommanderLobby.cs:141-143` `RelicClick` → `:144-160` `ShowOfficerRelic`：
  `ShowDialog("relic",owner,"指挥官遗物")`，显示 `DossierRelicPanel`（`BridgeWindow.xaml:456-460`：
  68×68 遗物框 + 所有者/标题 + `LineHeight=26` 的分段正文，数字与"×××："加粗浅蓝）。
- 应该是：点遗物按钮**打开遗物浮窗**（700×500，只有「关闭」），不是切页。前端完全没有
  `DossierRelicPanel` 这套 DOM，也没有 `ShowOfficerRelic` 的富文本分段（`CommanderLobby.cs:150-158`）。
- 连带：初始军备页里「指挥官遗物」那一格（`CommanderLobby.cs:213` `if(group.Key=="指挥官遗物"){ShowOfficerRelic(...)}`）
  在前端 `CommanderScreen.tsx:431` 连 onClick 都没有。

---

## 中等

### M1 · 行 5 高度 70 vs 42，信息框高度错
- 前端：`CommanderScreen.tsx:175` `actions: { height:"42px", flex:"0 0 42px" }`
- 基线：`BridgeWindow.xaml:401` 第 6 行 `Height="70"`；`BridgeWindow.xaml:443` 里面那排按钮 `Height="42"` + `VerticalAlignment="Bottom"`
- 应该是：行占 70、按钮条贴底占 42，按钮上方留 28px 空；第 4 行（信息框）因此是
  `605-68-105-59-31-70=272`。前端让第 4 行吃成 300（与 M2 叠加后净差 1px，见 M2）。

### M2 · LobbyHint 被挪出 68px 行 → 指挥官行/名字/页签整体下移约 29px
- 前端：`CommanderScreen.tsx:273-279`：`titleRow`（68px，内含标题+返回）之后**另起一个** `<div className={s.hint}>`
- 基线：`BridgeWindow.xaml:402` 第 0 行（`Height="68"`）里的 StackPanel 同时装「选择指挥官+返回」**和** `LobbyHint`（`Margin="0,4"`）
- 应该是：hint 属于 68px 行内，指挥官横条从 68 开始。现在从 `68+hint(≈29)` 开始：
  头像行、`OfficerName`、页签行全部下移 ~29px；与 M1 的 28px 正好抵消，所以信息框最终高度
  只差 1px（271 vs 272）——**两个错误互相掩盖，改一个必须同时改另一个**。

### M3 · 单位池 / 初始军备卡片点了没反应，`detail` 浮窗缺失
- 前端：`CommanderScreen.tsx:425`（UnitCardAction）、`:431`（ItemAction）——两个都没有 onClick
- 基线：`CommanderLobby.cs:213-215`：`ShowDialog("detail",tile,group.Key)`，并把 `ListHeading/PickerList` 收起、
  `ChoiceTitle`=`entry.Name`、`SetUnitDetail(ChoiceDetail,entry.Detail,14,false)`、`ChoiceArt`=`ReadArt(file,0`
  （`OriginalSize=true`，即原始尺寸预览）。`ShowDialog` 对 detail 的处理见 `:280-291`（「关闭」单钮、Picker 保留、左列宽 0）。
- 应该是：点任一格开详情浮窗。前端没有任何 detail 分支（`index.tsx:29` 的 dialog 联合只有 mode/difficulty/profile）。

### M4 · RacePanel 缺阵营背景图与 accent 边框
- 前端：`CommanderScreen.tsx:140` `racePanel` 只有右边框 + `rgba(5,14,24,0.212)` 底
- 基线：`CommanderLobby.cs:82-88`：`OfficerInfoFrame.BorderBrush`=accent@140、`RacePanel.BorderBrush`=accent@88、
  `RacePanel.Background`=`Blizzard("sc2_ui_coop_detail_background_<id>.png")` 的 `ImageBrush{Stretch=UniformToFill}`（缺图时透明），
  选角时逐条重设（`:76-115`）
- 应该是：每位指挥官一张阵营背景图 + accent 边（`:85`），切换指挥官时重刷。前端既无背景图也无 accent 边。

### M5 · 3D 舞台的遮罩/运动/失败回退三件事没接
- 前端：`CommanderScreen.tsx:42-86` 只做 `document.write` + `select`，`:244` iframe 常开
- 基线：`CommanderStage.cs:94-108` `SetOverlay(covered)`：浮窗打开时**抓一帧静态图并隐藏实时 viewer**，
  关闭时恢复；`:151` `SetMotion(motion && IsLoaded && IsVisible && !covered)`；
  `CommanderLobby.cs:30-42` 把 `LobbyOverlay.IsVisible || ToolsOverlay.IsVisible` 接到 `SetOverlay`、
  把 `IsActive && AnimateMenu` 接到 `SetMotion`；`:36-37 / :116-123` `RenderFailed` → `ShowModelFallback`
  （隐藏舞台、显示 900px 立绘、hint 改成「模型暂时无法播放，已显示指挥官立绘。」）。
- 应该是：开模式/难度/资料浮窗时舞台冻结成静帧（基线还靠这个省 GPU）；浏览器里至少应传
  `{type:'motion',value:false}`/`{type:'fps',value}`（`CommanderStage.cs:149-157` 有这两个消息），
  并在 `stage.js` 报 `failed` 时退回立绘。

### M6 · 顶栏「随机命名」按钮缺失
- 前端：`CommanderScreen.tsx:248-251` 存档名称 Label + TextBox 之后直接进种子行
- 基线：`BridgeWindow.xaml:390` `<Button Content="随机命名" Width="74" Height="28" Style=MiniAction Margin="6,0,0,0" Click="RandomName"/>`；
  `JourneySetup.cs:46-50` 用 `generate.py --name` 取值写入 `CampaignName`
- 应该是：名称框右边一枚 74×28 小蓝钮，点了换随机名（失败写 `Status`）。前端 `api` 层也没有对应端点
  （`grep 随机命名|randomName|--name` 在 `apps/web/src` 无命中）。

### M7 · 玩家资料窗缺「从图片选择…」
- 前端：`ExtraStep.tsx:22-23` 定义了 `pick` 样式但 JSX（`:61-90`）从未渲染
- 基线：`BridgeWindow.xaml:461` `<Button Style=MiniAction Content="从图片选择…" Width="116" Height="30" HorizontalAlignment="Left" Click="ChoosePortrait"/>`；
  `CommanderLobby.cs:315-318` 打开 OpenFileDialog 选图，`:326-330` 提交时把图重编码成 `desktop-avatar.png` 并把 avatar 记成 `"custom"`
- 应该是：头像格下面一枚 116×30 按钮。另：`:329` 的「拷到配置目录再存 custom」整条分支前端没有，
  现在直接把路径/Id 原样存进 `desktop_profile.avatar`（`index.tsx:160-165`），而顶栏渲染用
  `assets/commanders/${avatar}_icon.png`（`CommanderScreen.tsx:263`），路径型 avatar 必然 404。

### M8 · 浮窗底栏按钮排布反了
- 前端：`DifficultyStep.tsx:129-145` 全部 `justify-content: flex-end`，顺序 自定义难度 / 确定 / 取消
- 基线：`BridgeWindow.xaml:448` `<DockPanel LastChildFill="False">`：`CustomizeDifficulty` 是 `Dock="Right"`（最右），
  `DialogOk`、`DialogCancel` 未设 Dock（默认 Left，依次靠左）
- 应该是：`确定`(160) `取消`(160) 靠左，`自定义难度`(148) 靠右。前端挤在一起且左右颠倒。
  `ExtraStep.tsx:82-89` 的 确定/取消 同样应靠左。

### M9 · 键盘：列表方向键 / 焦点落点 / 关闭后焦点还原 / 页面级 Esc
- 前端：`DifficultyStep.tsx:71-80` 在遮罩 div 上 `autoFocus`，列表是 `role="listbox"` 的按钮堆（`:90-104`），无方向键；
  `ExtraStep.tsx:46-55` 同；`index.tsx:123-168` 关窗只 `setDialog(null)`
- 基线：`CommanderLobby.cs:278` `PickerList.Focus()`（焦点进列表）、`:289` `DialogOk.Focus()`；
  ListBox 的上下键改选并触发 `PreviewChoice`（`:292-297`）；`:280-281` 记 `dialogOwner`，
  `:338` `CloseDialog` 后 `dialogOwner?.Focus()`；`OptionsDialog.cs:142` `LobbyOverlay.IsVisible` 时 Esc → `CloseDialog()`；
  `:145-149` 无浮窗时 Esc → `OpenRouteMenu()`（OfficerPage 上也生效）
- 应该是：打开后聚焦列表、↑↓ 换选中并联动右侧预览、确定键（Enter）确认；关闭后焦点回到触发按钮；
  页面上无浮窗时 Esc 打开航线菜单。前端只有 Esc 关窗，其它均缺（页面级 Esc 无任何处理，
  `App.tsx:74-97` 无 keydown）。

### M10 · 「生成中」被做成居中模态窗（臆造），基线与它不一样
- 前端：`BusyModal.tsx:31-44`（Fluent `Dialog` + `Spinner` + 420px 小窗）
- 基线：`BridgeWindow.xaml.cs:163-183` `Generate`：`OfficerPage.IsEnabled=false`、
  `LobbyHint.Text="群岛正在生成旅程…"`、`Status.Text="群岛正在生成种子与服务器文件…"`，
  页面保持原样、没有独立窗口；`:41` 期间 `Closing` 被取消并提示「请等待群岛生成战役完成。」
- 应该是：页内禁用 + 提示语替换，不新增浮窗。前端还因此把 hint 文案搬到浮窗里
  （`index.tsx:52` `"群岛正在生成种子与服务器文件…"`），页内 hint 反而还是旧文案。

### M11 · 模式 / 难度按钮没有按 ready 禁用
- 前端：`CommanderScreen.tsx:363-368` 只 `disabled={busy}`
- 基线：`CommanderLobby.cs:46`（读取前置 `ModeButton.IsEnabled=DifficultyButton.IsEnabled=false`）、
  `:53` `ModeButton.IsEnabled=DifficultyButton.IsEnabled=ready`
- 应该是：`!ready` 时两枚都禁用；否则预设还没读到时点开是空列表。

### M12 · 自定义难度窗打开时基线是**隐藏** LobbyOverlay
- 前端：`index.tsx:69-93` `openCustomDifficulty` 直接 `overlay.push(...)`，`dialog` 仍是 `"difficulty"`，双层叠加
- 基线：`CustomDifficulty.cs:97` `LobbyOverlay.Visibility=Visibility.Hidden; w.Closed+=(_,_)=>LobbyOverlay.Visibility=Visibility.Visible;`
- 应该是：打开期间隐藏下面的 700×500 浮窗，关闭后恢复（并且 `CustomDifficulty.cs:94` 保存后重开难度列表
  并选中新档：`OpenPicker("difficulty",…); PickerList.SelectedIndex=defaults.Length+index`）。

---

## 轻微

### L1 · 顶栏内层 Grid 高度 45 vs 49
- 前端 `CommanderScreen.tsx:112` `height:"45px"`；基线 `BridgeWindow.xaml:384-385`：Border 53 − Grid `Margin="32,4"`（上 4、下 0）→ 49。`:117` 的 spacer 也应保持。

### L2 · 顶栏 TextBox 高 28 vs 30
- 前端 `TextBox.tsx:51` `input.height:"28px"`；基线 `BridgeWindow.xaml:389/394` `Height="30"`、`Padding="8,1"`。

### L3 · LobbyListItem 左内边距 24 vs 12
- 前端 `ui/lobby.tsx:17` `padding:"0 12px"` + `:30` `label margin:"0 12px"`（叠加）；基线 `BridgeWindow.xaml:350` 模板只有 `ContentPresenter Margin="12,0"`。

### L4 · 目录卡间距与单位卡图尺寸
- 前端 `ui/primitives.tsx:34` `gap:"0 2px"` + 卡片 `margin:"2px"` → 卡间 6px；基线 `CommanderLobby.cs:209` 的 `WrapPanel` 每格 `Margin=2` → 4px。
- 前端 `CommanderScreen.tsx:427` 单位图固定 45×45；基线 `:195` `Image{Stretch=UniformToFill, Margin=1}` 落在 48−2(边框)−3(内 1.5) = 43 的格子里。

### L5 · 目录 ItemAction 内边距没覆盖
- 前端 `CommanderScreen.tsx:431` 只给 width/height/margin，用了 `ui/actions.tsx:201` 的 `5px 7px`；基线 `CommanderLobby.cs:208` 卡片内 `Padding=new Thickness(6,4,6,4)`。

### L6 · 信息区缩进
- 前端 `CommanderScreen.tsx:150` `margin:"14px 16px"`；基线 `BridgeWindow.xaml:439` `Margin="16,14"`（左上为正，右下为 0），内层 StackPanel `Margin="0,0,4,0"`（`:440`）没复刻。

### L7 · stukov 主阵营图标尺寸
- 前端 `CommanderScreen.tsx:324` 主图标恒 70；基线 `CommanderLobby.cs:96` `FactionIcon.Width=Height=mixed?52:70`，副图标 52（`:97`）。现在 stukov 是 70+52。

### L8 · 头像回退规则
- 前端 `CommanderScreen.tsx:263` 恒 `assets/commanders/${avatar}_icon.png`；基线 `CommanderLobby.cs:300-301`：`avatar` 是 `kerrigan/artanis` 才用同名图，其它一律 `raynor_icon`；`custom` 且文件在才用 `desktop-avatar.png`。

### L9 · 遗物名没有等比缩字（Viewbox DownOnly）
- 前端 `CommanderScreen.tsx:149` `whiteSpace:"nowrap"` 直接排；基线 `BridgeWindow.xaml:433-435` `Viewbox Stretch=Uniform StretchDirection=DownOnly`，长遗物名自动缩到 144 列以内。现在会溢出/裁切。

### L10 · 遗物按钮缺 ToolTip
- 基线 `CommanderLobby.cs:100` `RelicButton.ToolTip=item.Description`；前端 `CommanderScreen.tsx:333-339` 无 tooltip（目录里的遗物格也无）。

### L11 · 切页不回顶 / 空列表吞掉机制横幅 / 无图时无文字兜底
- 前端 `CommanderScreen.tsx:385-446`：`Catalog` 没有滚回顶部（基线 `CommanderLobby.cs:219` `CatalogScroll.ScrollToTop()`）；
  `:406` `if (rows.length===0) return ...` 在横幅（`:413`）之前 return，而基线是先加横幅（`:175`）再加空态文案（`:179`）；
  `:427/:433` 恒渲染 `AssetImage`，基线 `:191-202` 是 `hasIcon` 为假时退回「名字 TextBlock」（11.5，省略号）。

### L12 · 无障碍与 tooltip 重复
- 基线 `CommanderLobby.cs:170` 给三页签设 `AutomationProperties.ItemStatus`（"已选择"/""），`:212` 给每格设 `AutomationProperties.Name`；前端 `aria-label` 有，`ItemStatus` 无。
- 前端 `ui/lobby.tsx:110` `title={label}` 与外面包的 `GameTooltip`（`CommanderScreen.tsx:284`）重复，会弹两层提示。

### L13 · 选中格悬停时被 hover 帧盖住
- 前端 `ui/lobby.tsx:118-124`：底图按 selected 选帧，hover 图叠在上面且 `:112-114` 恒显示；基线 `BridgeWindow.xaml:351` 触发器顺序 IsMouseOver→IsSelected，选中态**始终**是 selected 帧。

---

## 缺失项清单（整块没有对应实现）

1. **遗物浮窗** `DossierRelicPanel`（`BridgeWindow.xaml:456-460` + `CommanderLobby.cs:144-160`）——含 68×68 遗物框、"某某　·　初始遗物"、26 号标题、按 `。！？` 分段的正文。
2. **单位/军备详情浮窗** `detail`（`CommanderLobby.cs:134-140, 213-215` + `ShowDialog` 的 `type is "detail"` 分支，`ChoiceArt.OriginalSize`）。
3. **随机命名**（`BridgeWindow.xaml:390`、`JourneySetup.cs:46-50`）。
4. **从图片选择头像**（`BridgeWindow.xaml:461`、`CommanderLobby.cs:315-318`）与 "custom 头像落盘" 分支（`:326-330`）。
5. **3D 舞台失败回退** `ShowModelFallback`（`CommanderLobby.cs:116-123`、`CommanderStage.cs:26` 的 `RenderFailed`）。
6. **舞台遮罩/运动控制** `SetOverlay`/`SetMotion`/`fps` 消息（`CommanderStage.cs:94-108,148-157`）。
7. **读取失败的重试态**：`CommanderLobby.cs:49` 失败时 `StartGame.Content="重新读取"` 并可重点（前端 `index.tsx:40-42` 只有一句 hint，无重试）。
8. **页面级 Esc → 航线菜单**（`OptionsDialog.cs:145-149`）；以及 `种子非法时 `SeedInput.Focus()``（`CommanderLobby.cs:65`）。

---

## 已核对且一致（避免误报）

- OfficerTile：53×67 外框、41×52 内画、圆角、`Margin 0,0,4,0`、预览 .72 + 锁标 —— `ui/lobby.tsx:51-89` ↔ `BridgeWindow.xaml:351,406`。
- InfoSkin/UnitSkin/SupplySkin：74/80/98 × 26、`Margin 0,0,-8,0`、13px SemiBold、`#C4DCED`/选中 `#07192D`、三态贴图 —— `ui/triTabs.tsx` ↔ `BridgeWindow.xaml:347-349`，tokens `#c4dced`/`#07192d` 对得上。
- 信息框 144/* 分栏、78×78 径向圆、`#385C7B` 右边框、标题 19.5/正文 14.5/22、分隔线 `0x34` alpha —— `CommanderScreen.tsx:138-155` ↔ `BridgeWindow.xaml:410-440`。
- 分组头 3×13 pip + 13.5 标题 + `0x2E` alpha 横线、机制横幅（文案与 dehaka 特例、regex、间距色值）—— `CommanderScreen.tsx:157-172,456-488` ↔ `CommanderLobby.cs:180-266`。
- 浮窗 700×500 + 内层 `25,23` + 三行 Auto/*/52 + 25 号标题 + 列表 `#040E18`/`#32506A`/行高 38 + 表头 `#102A41` + 仪表 316×184 + 指针角 `[-90,-67.5,-45,0,45]` —— `DifficultyStep.tsx` ↔ `BridgeWindow.xaml:445-455`、`CommanderLobby.cs:269-297`。
- 难度/模式数据与摘要：`presets.json` 五档名与 `LoadSetup/LoadCustomPresets`（`JourneySetup.cs:31-45`、`CustomDifficulty.cs:14-33`）一致，含"expedition 下不显示因子/祝福倍率"。
- 生成请求体 `setupRequest` 字段（version/mode/preset/custom/commander/races/layers=30/choices=4/name/player/seed）—— `journey.ts:82-98` ↔ `JourneySetup.cs:51-57`；种子校验 `/^[0-9]*$/` ↔ `CommanderLobby.cs:65`。
