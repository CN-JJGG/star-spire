# 存档页（screens/saves）对基线一致性审计

范围：`apps/web/src/screens/saves/**`（当前只有 `index.tsx`，474 行），以及它依赖的 `ui/lobby.tsx`、`ui/faction.tsx`、`ui/overlay.tsx`、`session/http.ts`、`shell/frameRoutes.ts`、`App.tsx`。
基线（唯一权威）：`../基线源代码/Desktop/SaveBrowser.cs`、`BridgeWindow.xaml:303-329`、`BridgeWindow.xaml:11-17/49`、`BridgeWindow.xaml.cs:46/51-60/93/121-123`、`OptionsDialog.cs:145-146`、`OverlayPanel.cs:26-46`、`CommandSkin.cs:24`、`Landing.cs:16-22`。
协议参照：`server/slay_web/app.py`、`server/slay_web/store.py`、`server/slay_web/session.py`。
本报告只读，未改动任何源码。

## 结论

三栏骨架、1080×645、110/1.2*/*、39 行高、四组筛选这些"看得见的数字"基本照抄对了，但**槽位这条数据链整体是断的**（接口没注册、选中的槽位从不进入会话），旅程内的手动存档弹窗没有任何渲染者，"读取分存档"被做成了整页三栏并会切走当前旅程，Esc/取消也没有基线那套关闭与回焦语义——**功能层面不合格**。

## 严重（功能错误 / 与源码行为不符）

### 1. 槽位列表接口没有路由，存档槽永远是空的
- 前端：`apps/web/src/screens/saves/index.tsx:284`（`api.slots(selected, …)`）→ `apps/web/src/session/http.ts:90-93`（`GET /api/journeys/{id}/slots`）；失败落到 `index.tsx:298` 的 `catch(() => setSlots([]))`。
- 服务端：`server/slay_web/app.py:143-145` 定义了 `slots()`，但 `app.py:160-170` 的注册表里**没有** `add_get("/api/journeys/{id}/slots")`；`/api/*` 又被 `app.py:179-181` 的 SPA 回退显式 404。
- 基线：`SaveBrowser.cs:12-26`（`SlotsFor`）、`:88`（`SlotRows.ItemsSource=…`）、`BridgeWindow.xaml:320`（真的 ListBox）。
- 应该是：注册该路由；否则 `slotRows` 只有 `index.tsx:316` 合成的那一行「继续当前进度」，基线里每个检查点都能出现在槽位列表。

### 2. 选中的槽位 id 从来没有进入会话，读档永远读最新
- 前端：`index.tsx:360`（`localStorage.setItem("ss:pendingSlot", …)`）——全仓 grep `pendingSlot` **只有这一处写入，没有任何读取**；`App.tsx:71` 是 `<SessionProvider run={sessionRun}>`，没传 `slot`；`session/client.tsx:21-46` 虽然接受 `slot` 参数，但调用方从不给。
- 服务端：`app.py:95`（`body.get("slot") or None`）与 `session.py:51`（`args = [run_dir] + ([slot] …)`）都已就绪，只是没人传。
- 基线：`SaveBrowser.cs:102`（`EnterCampaign(save, (SlotRows.SelectedItem as JourneySlot)?.Id)`）→ `BridgeWindow.xaml.cs:60`（命令行第二个参数就是 slot）。
- 应该是：点「读取」把选中槽位带到 `POST /api/sessions {run, slot}`（例如路由 query/state 传给 `SessionProvider`），而不是写进没人读的 localStorage。

### 3. 旅程内的「手动存档」弹窗没有任何渲染者
- 前端：`shell/frameRoutes.ts:81-83` 把 `save_prompt` 记成 `overlay: "save_prompt"`，但 `shell/useScreenNav.ts:35-40` 只处理 `screen`，`shell/FrameRouter.tsx` 也不渲染叠层；全仓 grep `save_prompt` 的渲染点只有 `screens/saves/index.tsx:306-313`，而它只在 /saves 挂载时才跑。
- 触发点：`screens/route/Hud.tsx:206-214`（菜单里的「手动存档」发 `save_prompt`）。
- 基线：`BridgeWindow.xaml.cs:93`（`case "save_prompt": ManualSaveDialog(Field(msg,"name"))`）——帧一到就在**任意界面**弹窗（`SaveBrowser.cs:29-42`）。
- 应该是：把手动存档弹窗挂到应用级叠层（OverlayHost/FrameRouter），帧到达即开；现在旅程里点「手动存档」没有反应。

### 4. 旅程内的「读取分存档」用错面板，且能切到别的旅程
- 前端：`App.tsx:93`（`/session/:run/saves` → 同一个 `screens/saves`）、`screens/route/Hud.tsx:215-225`（「读取分存档」→ `/session/:run/saves`）；`index.tsx:264` 默认选中**最近一次旅程**，`:358-362` 的 `open()` 无 `client != null` 守卫。
- 基线：`SaveBrowser.cs:43-56`——旅程内是独立对话框 `ToolWindow("读取本旅程的分存档",620,420)`：只有本旅程的槽位、没有左栏筛选/预览/「继续当前进度」合成行；「读取所选进度」在未选中时禁用（`:53-54`）；「取消」只关窗（`:53`）。
- 后果：在旅程里打开它会看到全部旅程的三栏页，默认预览的还可能不是当前旅程；点「读取」会直接跳到另一条 run（基线 `SaveBrowser.cs:100-102` 有 `client == null` 守卫，旅程内该按钮根本不会读档）。
- 应该是：单独实现 620×420 的旅程内对话框；或至少把面板/数据源限制为当前 run 并补 `client` 守卫。

### 5. 旅程内点「取消 / 返回」会退出当前旅程
- 前端：`index.tsx:365-367`（`dismiss` = `navigate("/home")`）。
- 基线：`SaveBrowser.cs:104-106`（`SaveBrowser.Visibility=Collapsed; ReadJourney.Focus();`）——只收起叠层，会话、星图、Landing 都不动；重开时只是把焦点还给「读取旅程」。
- 后果：从 `/session/:run/saves` 取消会卸载会话布局、回到主菜单，等于把当前旅程扔了。
- 应该是：在旅程内关闭对话框回到原屏幕；在主页关闭叠层并回焦「读取旅程」。

### 6. 全屏没有 Esc 关闭
- 前端：`screens/saves/index.tsx` 全文无 `Escape`/`keydown`（全仓 `Escape` 只在 `ui/overlay.tsx:175-179` 与 `screens/home` 出现）。
- 基线：`OptionsDialog.cs:145-146`（`if(key=="escape"||…){ if(SaveBrowser.IsVisible)DismissSaves(this,e); … }`），且 `BridgeWindow.xaml:303` 给整个叠层设了 `KeyboardNavigation.TabNavigation="Cycle"`。
- 应该是：Esc 关掉读取旅程并回焦；Tab 在叠层内循环，不跑到后面的主菜单。

## 中等（尺寸、间距、颜色、层级、交互细节不符）

1. **底部多出一颗「手动存档」，布局从"右对齐"变成"两端对齐"**
   前端 `index.tsx:451-460`（`space-between` + 左栏 `MiniAction`「手动存档」）↔ 基线 `BridgeWindow.xaml:324`（只有一个 `HorizontalAlignment="Right"` 的 StackPanel，装「读取」「取消」）。`SaveBrowser` 里没有手动存档入口——它来自 `OptionsDialog.cs:187` 的旅程菜单与 `BridgeWindow.xaml.cs:93` 的帧。应删掉这颗按钮，底栏只放右对齐两颗 145×36。

2. **预览立绘被写死 480 宽**
   前端 `index.tsx:414-420`（`width:"480px"`, `height:"100%"`）↔ 基线 `BridgeWindow.xaml:317`（`<Image Name="SavePortrait" Stretch="Uniform" HorizontalAlignment="Right"/>`，无宽高，靠 Uniform 等比缩放）；`SaveBrowser.cs:91` 的 480 只是解码采样宽。应该是等比铺满、贴右，不锁宽。

3. **旅程行的样式不是 XAML 那一行**
   前端 `index.tsx:394-397` 复用 `ui/lobby.tsx:9-31`：外边距 2、`width: calc(100% - 4px)`、`padding: 0 12px` + 标签 `margin: 0 12px`（文字实际左缩进 24）、基础高 38（被内联改成 39 → 行距 43）、选中 `color:#fff` + `fontWeight:600`（`lobby.tsx:27`）、前景 `--ss-lobby-fg #cce2f2`。
   基线 `BridgeWindow.xaml:312-314`：`Grid Height="39"`、无外边距、`CommandSkin row-normal/row-hover/row-selected`、`TextBlock Margin="12,0" TextTrimming="CharacterEllipsis"`；`BridgeWindow.xaml:311` 的 ListBox 前景 `#CADEF0`；选中只换皮肤触发器，**不改字色也不加粗**。
   应该是：行内缩进 12、行占满、39 高无额外 margin、选中只换 `row-selected` 贴图、前景 `#CADEF0`、超长省略号。

4. **槽位列表的选中态换了皮肤**
   前端 `index.tsx:430-445`：`<ul>/<li><button role="option">` + `CommandSkin state={row-selected|row-normal}`（`:441`）。
   基线 `BridgeWindow.xaml:320`：`SlotRows` 是**默认 ListBox/ListBoxItem**（只有 `Background #0A1928`、`Foreground #D6EAF7` 与一个只含 TextBlock 的 ItemTemplate），选中是系统高亮，不是 `row-selected` 贴图。应为默认列表项外观（**待确认**：默认高亮的具体颜色随系统主题，需实机截图比对）。

5. **「读取」的禁用态没有 disabled 贴图**
   前端 `ui/faction.tsx:66-75`（`DefaultAction` 只叠 up/over/down 三层，禁用只改字色 `#8999a4`）↔ 基线 `BridgeWindow.xaml:14`（`IsEnabled=False` 时 `Skin.State="disabled"` + 前景 `#8999A4`）与 `CommandSkin.cs:24`（`sc2_ui_glues_bluebuttons_taskbarsmalldisabled.png`）。另外 `styles/base.css:93-105` 只用 `[data-disabled]` 屏蔽 hover/active，没有 disabled 层。应是禁用时换成 disabled 贴图。

6. **筛选按钮选中是 600，基線是 Bold**
   前端 `index.tsx:385`（`fontWeight: group===item.key ? 600 : 400`）↔ `SaveBrowser.cs:79`（`button.FontWeight = Equals(key,button.Tag) ? FontWeights.Bold : Normal`）——Bold=700。数值差一档，肉眼可辨。

7. **切分类后保留原选中行，基线强制回到第 0 行**
   前端 `index.tsx:263-265`（当前行仍在结果里就保留）↔ `SaveBrowser.cs:81`（`SaveRows.SelectedIndex=SaveRows.Items.Count>0?0:-1;`，**无条件**第 0 行）。同理槽位：`SaveBrowser.cs:89` 每次 `UpdateSavePreview` 都重置为 0，前端只在 `selected` 变化时重置（`index.tsx:319-321`），换分类但选中行恰好没变时槽位索引不会回 0——行为一致纯属巧合。

8. **面板在小窗口会溢出，24px 边距失效**
   前端 `index.tsx:74-85`（`width:"100%"` + `margin:"24px"`，父级 `display:flex` 居中；100% 是父内容宽，再加左右外边距必然超宽，只靠 `maxWidth:1080` 夹住）↔ 基线 `BridgeWindow.xaml:304`（`Grid Margin="24" MaxWidth="1080" MaxHeight="645"`，WPF 先扣边距再限宽）。窗口宽度 < 1128 时会横向裁掉边缘。应改成 `max-width: min(1080px, calc(100% - 48px))` 一类写法。

9. **中栏旅程列表出现滚动条**
   前端 `index.tsx:98`（`overflowY:"auto"`）↔ 基线 `BridgeWindow.xaml:311`（`ScrollViewer.VerticalScrollBarVisibility="Hidden"`——可滚但不显示条）。应隐藏滚动条（`scrollbar-width:none` / 自定义）。

10. **打开时不聚焦、没有 Tab 循环、行不能用方向键选**
    前端 `index.tsx` 无 `autoFocus`/`focus()`，旅程行是普通按钮（`LobbyListItem`），没有 `ArrowUp/Down` 处理；`root` 也没有焦点陷阱。
    基线 `SaveBrowser.cs:76`（`SaveRows.Focus()`）、`BridgeWindow.xaml:303`（`KeyboardNavigation.TabNavigation="Cycle"`）、`OverlayPanel.cs:20-21/34`（Tab/Ctrl+Tab Cycle + `MoveFocus(First)`）。ListBox 的方向键本就能改选中并刷新预览。
    应该是：打开即聚焦旅程列表；方向键在列表内移动并更新预览/槽位；Tab 在叠层内循环。

11. **打开后首帧没有选中行，预览空一帧**
    前端 `index.tsx:233`（`selected` 初值 `null`）+ `:263-265` 的 effect 才补第一行 ↔ `SaveBrowser.cs:74/81`（`FilterSaves("all")` 当场把 `SelectedIndex` 设 0 并立刻 `UpdateSavePreview`）。应同步初始化。

12. **连接旅程期间没有「正在连接旅程…」状态，失败也没有回弹**
    前端 `index.tsx:358-362` 直接 `navigate`，页面随即卸载。
    基线 `BridgeWindow.xaml.cs:57`（`SaveTitle.Text="正在连接旅程…"`、`Landing.IsEnabled=false`）、`:120`（异常弹提示）、`:121-123`（finally 回主页或按 `resumeSlot` 重开）。应补加载态与失败回退。

13. **手动存档的两个按钮用了 BlueAction**
    前端 `index.tsx:216-217`（`<BlueAction>保存/取消`，即 `mediumbluebutton_*`）↔ 基线 `SaveBrowser.cs:37-38`（`ActionButton("保存"/"取消")`，默认 Button = `BridgeWindow.xaml:11-15` 的 taskbarsmall 三态）。应是 `DefaultAction`。

14. **立绘资源路径与基线约定不同（待确认）**
    前端 `index.tsx:348-349`：`"/assets/commanders/" + commander + ".png"`（经 `ui/paths.ts` 的 `pub()`）。
    基线 `Landing.cs:16-22`：`Path.Combine(runtime.Ap,"slay_assets","commanders", name+".png")`，调用点是 `OfficerImage(save.Commander,480)`（`SaveBrowser.cs:91`），文件名就是 `raynor.png`，没有 `_icon` 后缀。
    其它屏幕用的都是 `assets/commanders/<id>.png`（`screens/mengsk/index.tsx:131`），路径风格一致；但本仓库 `apps/web/public` 下**没有任何 png**（glob 为空），所以这四张图是否真被生成/托管需实机确认。若缺失，`ui/AssetImage.tsx:35-50` 会退成占位块——预览区右半边就是一块空框。

15. **槽位数据没有基线那层校验，且前端缓存不失效**
    前端 `index.tsx:275-278`（按 run id 缓存、永不清除）；服务端 `store.py:48-60` 只要 `checkpoints/*/slot.json` 可解析就收，不校验 `run == run_id`、`id == 目录名`、时间可解析。
    基线 `SaveBrowser.cs:15-24`：目录名必须是 Guid "N"、`run` 必须等于 `save.Id`、`id` 必须等于目录名、`time` 必须可解析，任一不符就丢弃；`OpenSaveBrowser` 每次打开都重新枚举（`:66`）。应是每次进屏重取，并按基线条件过滤。

## 轻微（文案、注释、死代码、类型）

1. 死样式：`index.tsx:137`（`slotRowSelected` 从未使用）、`:144-158`（`action` 从未使用，JSX 用的是 `DefaultAction`）。
2. `index.tsx:382` 的 `lineHeight:"16px"` 无出处：基线 `SaveBrowser.cs:69` 只给 Height 36 / Margin 0,0,0,5 / Padding 4，行高继承 13.5 字体。
3. 旅程行少了 `TextTrimming="CharacterEllipsis"`（`BridgeWindow.xaml:313`）；长名字现在会换行并被 39px 固定高度裁掉。
4. `http.ts:41` 把 `seed` 声明为 `number | null`，服务端 `store.py:38` 实际返回字符串（`_text(...)`）；`index.tsx:328` 靠 `String()` 兜住，类型是假的。
5. 槽位行是 `<li><button>`（`index.tsx:432-444`），焦点环/按下的默认外观与 WPF ListBoxItem 不同；且没有 `ScrollViewer` 的平滑滚动与选中自动滚动。
6. `/saves` 可直接输 URL 进入，即使一条存档都没有（`App.tsx:81`）；基线必须 `ReadJourney.IsEnabled`（`BridgeWindow.xaml.cs:46`）为真才打得开。
7. 动画：`index.tsx:371` 只对面板做 opacity 过渡，黑色遮罩立刻出现；基线 `SaveBrowser.cs:75` 的 `CommandDeck.Reveal` 动的是整个 `SaveBrowser`，且受 `SystemParameters.ClientAreaAnimation` 开关（`CommandDeck.cs:165`）；前端没有 `prefers-reduced-motion` 判断。
8. 双击判据与基线不同：前端 `index.tsx:399`（`onDoubleClick={() => row.id === selected && open()}`）要求该行已是选中行；基线 `SaveBrowser.cs:101` 只判"双击是否落在某个 Item 上"（`ItemsControl.ContainerFromElement`），选中在第一次点击时已由 ListBox 完成。正常双击结果相同，但语义不是同一套；也没有"双击空白处不触发"的显式保护（目前靠事件只挂在行上）。
9. 右栏 `border:1px`（`index.tsx:104`）没有 `box-sizing:border-box`，相对基线的 `Border` 会多占 2px 宽高。

## 缺失项清单

- [ ] `GET /api/journeys/{id}/slots` 路由（`app.py:143-145` 有实现，无注册）。
- [ ] 槽位 id → 会话启动参数（`BridgeWindow.xaml.cs:60`；前端只写 `ss:pendingSlot` 无人读）。
- [ ] 旅程内「读取本旅程的分存档」对话框 620×420：仅本旅程槽位、无合成行、「读取所选进度」未选中时禁用、取消只关窗（`SaveBrowser.cs:43-56`）。
- [ ] 选槽重开：关会话 → `resumeSlot` → 带 slot 重新 `EnterCampaign`（`BridgeWindow.xaml.cs:121-123`）。
- [ ] 应用级的「手动存档」弹窗（帧 `save_prompt` → `ManualSaveDialog`，`BridgeWindow.xaml.cs:93`）。
- [ ] Esc 关闭读取旅程 / 任意浮窗的最上层（`OptionsDialog.cs:145-146`、`OverlayPanel.cs:61-66`）。
- [ ] 打开即 `SaveRows.Focus()`（`SaveBrowser.cs:76`）+ 叠层内 Tab 循环（`BridgeWindow.xaml:303`）。
- [ ] 键盘方向键在旅程列表/槽位列表内移动并同步预览（WPF ListBox 内建行为）。
- [ ] 连接旅程中的「正在连接旅程…」状态、失败提示与回主页（`BridgeWindow.xaml.cs:57/120-123`）。
- [ ] 基线 `SlotsFor` 的四条过滤（Guid、run、id、time）（`SaveBrowser.cs:15-24`）与每次打开重新枚举（`:66`）。
- [ ] 「读取」「取消」的 disabled/hover 贴图（`BridgeWindow.xaml:14`，`CommandSkin.cs:24`）。
- [ ] 旅程行 12px 内缩、39px 无额外 margin、省略号、选中不改字色（`BridgeWindow.xaml:311-314`）。
