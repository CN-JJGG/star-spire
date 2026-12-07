# 主菜单 / 存档 / 设置 / 控制台 —— 源码一致性审计

审计范围：`apps/web/src/screens/home`、`screens/saves`、`screens/settings`、`screens/console`、`apps/web/src/ui/**`。
基线：`../基线源代码/Desktop/HomeMenu.cs · MenuPlate.cs · Landing.cs · SaveBrowser.cs · OptionsDialog.cs · DisplayOptions.cs · CommandDeck.cs · NativeIcon.cs · WikiWindow.cs` 与 `BridgeWindow.xaml` / `MenuStyles.xaml` / `SettingsStyles.xaml`。
本报告只读，未改动任何源码。

## 结论

布局算式（HomeMenu.cs:50-84 → `screens/home/layout.ts`）逐条对得上，存档页三栏与 39 行高也对得上；但设置页缺了「选择安装目录」与可用的「控制台与运行日志」，确认框倒计时到点后不恢复，快捷键冲突提示打到别的按钮上，存档槽既不能选也读不到——**功能层面不合格**。

## 严重（会导致功能错误 / 崩溃 / 与源码行为不符）

1. **读取旅程：存档槽不可选，读取时也不带 slot**
   前端 `screens/saves/index.tsx:372`（`slotRows.map` 渲染成纯 `div`）与 `:306`（`open()` 只按 save.id 跳转）
   ↔ 源码 `SaveBrowser.cs:88-89`（`SlotRows.ItemsSource=… ; SlotRows.SelectedIndex=0`）、`SaveBrowser.cs:102`（`EnterCampaign(save,(SlotRows.SelectedItem as JourneySlot)?.Id)`）、`BridgeWindow.xaml:320`（`x:Name="SlotRows"` 是 ListBox）。
   应该是：底部「旅程存档」是可选列表，默认选中第 0 行（合成的「继续当前进度」），点「读取」时把选中的 slot id 一起传入。

2. **双击旅程行直接读取 —— 缺失**
   前端 `screens/saves/index.tsx:336-343`（`LobbyListItem` 只有 `onClick={setSelected}`）
   ↔ 源码 `BridgeWindow.xaml:311`（`MouseDoubleClick="OpenSelectedSave"`）、`SaveBrowser.cs:100-102`（含 `ItemsControl.ContainerFromElement` 的落空保护）。
   应该是：双击行 = 用当前选中的 slot 打开该旅程；双击空白处不触发。

3. **左侧分组用了别处的控件，选中态表现也不对**
   前端 `screens/saves/index.tsx:321-328`（`SettingsTab` + `active`）
   ↔ 源码 `SaveBrowser.cs:69`（`new Button{Content=group.Title, Tag=group.Key, Height=36, Margin=new Thickness(0,0,0,5), Padding=new Thickness(4)}`）+ `BridgeWindow.xaml:11-15`（默认 Button 模板 = CommandSkin 三态）、`SaveBrowser.cs:79`（选中 = `FontWeight.Bold`，不改底图）。
   应该是：默认 Button（CommandSkin），高度 36、下边距 5、内边距 4，选中只加粗，不换成 `row-selected` 皮肤。

4. **设置页「选择安装目录」整段缺失**
   前端 `screens/settings/index.tsx:294`（只有一行文本 `星际Ⅱ安装目录　{folder || "未检测到"}`；全仓 grep 无 `选择安装目录` / `Versions` / `SC2_x64`）
   ↔ 源码 `OptionsDialog.cs:66-75`（`ActionButton("选择安装目录", …)`，校验 `Versions/Base*/SC2_x64.exe` 后才接受，失败 `ShowNotice("请选择含有 Versions 和 SC2_x64.exe 的游戏目录。")`）。
   应该是：一行标签 + 一个「选择安装目录」按钮 + 目录合法性校验与提示。附带后果：`screens/settings/index.tsx:210`（`if (installed && folder !== installed)`）因为 folder 永远不变，写 `slay_install.json` 的分支是死代码；源码 `OptionsDialog.cs:111-116` 的 `slay_install.before-directory-selection.json` 备份也没有。

5. **设置页「控制台与运行日志」被做成禁用按钮**
   前端 `screens/settings/index.tsx:356-359`（`<MiniAction … disabled title="运行日志在旅程内…">控制台与运行日志`）
   ↔ 源码 `OptionsDialog.cs:92`（`body.Children.Add(ActionButton("控制台与运行日志",()=>{w.Close();OpenConsole();}));`，可用，点开关 820×520 控制台）。
   应该是：可点击，关闭设置并打开控制台。

6. **画面确认框倒计时到点后不恢复**
   前端 `screens/settings/index.tsx:469-473`（`if (seconds <= 0) window.clearInterval(timer);` 之后没有任何 `answer(false)`）、`:481`（文本停在「正在恢复原设置」）
   ↔ 源码 `OptionsDialog.cs:137`（`if(t<=0)Resolve(false);`）。
   应该是：15 秒到点即判定「恢复」，关窗并回滚画面设置。当前实现会让对话框永远停在那儿，设置也不会回滚。

7. **快捷键冲突提示显示在错误的按钮上**
   前端 `screens/settings/index.tsx:143`（单一 `conflict` 布尔）、`:323-328`（`conflict ? "已被占用，请重新输入" : …`，而 `capturing` 仍非空）
   ↔ 源码 `OptionsDialog.cs:101`（`keyButton.Content="已被占用，请重新输入"; return;`，只有被编辑的那一个按钮改文案）。
   应该是：只改正在捕获的那个按钮的文案；其余三个继续显示各自的键名。现在另外三个按钮都会显示「已被占用，请重新输入」。

8. **/saves、/settings、/console 都没有 Esc 关闭**
   前端：三个屏幕里 grep `Escape` 无命中（全仓只有 `home/index.tsx:194` 与 `ui/overlay.tsx:175` 两处处理）
   ↔ 源码 `OptionsDialog.cs:145-146`（`if(SaveBrowser.IsVisible)DismissSaves(this,e);`）、`:98`（`if(capturing==null){if(e.Key==Key.Escape){…w.Close();}`）、`:173`（控制台 `PreviewKeyDown` 里 Esc 或 `console_hotkey` 关窗）。
   应该是：Esc 关掉当前最上层的读取旅程 / 设置 / 控制台。

9. **控制台日志被上游截到 200 行，源码是 650**
   前端 `screens/console/index.tsx:17`（`MAX_LINES = 650`，注释指 OptionsDialog.cs:160）但数据来自 `session/store.ts:54`（`.slice(-200)`），650 永远达不到
   ↔ 源码 `OptionsDialog.cs:160`（`while(consoleLines.Count>650)consoleLines.Dequeue();`）。
   应该是：环形上限 650 行。当前丢掉的 450 行在源码里是保留的。

## 中等（数值、尺寸、颜色、字号与源码不符）

1. **主菜单命令的前景色没有接主题强调色**
   `ui/links.tsx:59`（`color: var(--ss-home-command-fg)` = `#A9C8DE`，见 `styles/tokens.css:120`）↔ `MenuStyles.xaml:9`（`Foreground = {DynamicResource FactionAccent}`）+ `DisplayOptions.cs:81-82`（terran `#45C2FF` / zerg `#C77BEF` / protoss `#F5C45C`）。`screens/settings/display.ts:166-168` 设了 `--ss-faction-accent`，但没有任何 CSS 消费它。应该是：HomeCommand 文字用主题强调色，切换主题即变。

2. **MenuLink 的下划线常亮在 0.8**
   `ui/links.tsx:35-36,45`（`s.focus` 与 `s.focusHover` 同时挂上，`focusOn` 从未使用）↔ `MenuStyles.xaml:2-7`（默认 `Opacity=0`，`IsMouseOver` → `.8`，`IsKeyboardFocused` → `1`）。应该是三态由伪类切换；现在是恒定 0.8。

3. **语言选项用了 Tile**
   `screens/home/index.tsx:434,437`（`<Tile … selected={…}>`）↔ `HomeMenu.cs:105-107`（`new Button{Content=caption, HorizontalAlignment=Left, MinWidth=145, Margin=new Thickness(0,4,0,4)}`，即默认 Button）。应该是默认 Button + MinWidth 145 + 上下 4px 边距，不要 `#07111B` 底 + 3px 指示条。

4. **存档行的文字缩进 24px（应为 12px），行宽少 4px**
   `screens/saves/index.tsx:336-343`（`LobbyListItem`：`ui/lobby.tsx` 里 `padding:0 12px` + 标签 `margin:0 12px`，行 `width:calc(100% - 4px)`）
   ↔ `BridgeWindow.xaml:312`（ListBoxItem 模板：`Grid Height="39"` + `CommandSkin row-normal` + `TextBlock Margin="12,0"`）。应该是行内文字左缩进 12px、行宽占满。

5. **存档页底部按钮用了 BlueAction**
   `screens/saves/index.tsx:392-397`（`BlueAction style={{width:145,height:36}}`）↔ `BridgeWindow.xaml:325`（`<Button … Width="145" Height="36">`，默认 Button = CommandSkin）。应该是 CommandSkin 三态，不是 `mediumbluebutton` 贴图。

6. **「取消」是 `navigate(-1)`**
   `screens/saves/index.tsx:396`（`navigate(-1)`）↔ `SaveBrowser.cs:104-106`（`SaveBrowser.Visibility=Collapsed; ReadJourney.Focus();`）。应该是回到主菜单并聚焦「读取旅程」；现在会退回上一条历史（在旅程内打开时直接掉进星图）。

7. **读取旅程是整页路由，源码是叠在 Landing 之上的浮层**
   `screens/saves/index.tsx:65-85`（`position:absolute; inset:0` 覆盖整个应用）↔ `BridgeWindow.xaml:303-304`（`Grid x:Name="SaveBrowser" Background="#B4000000"` 是 `Landing` 的子节点，下面仍透出星空；面板 1080×645）。应该是半透明叠层、主菜单仍在下面。

8. **设置页下拉没有 Height 30，SettingsStyles 的控件皮肤整套没移植**
   `screens/settings/index.tsx:93`（`combo: { minWidth: 0 }`，无高度）↔ `OptionsDialog.cs:38`（`ComboBox{…,Height=30}`）、`SettingsStyles.xaml:13-14`（Foreground `#DAEEF9`、MinHeight 32、禁用 `.47`）、`:3-12`（ComboBoxItem `#C4D9E6` / Padding 12,6 / row-normal·row-selected·row-hover）、`:34-40`（CheckBox 18×18 `#4D8BB0` + 勾 `#8EE3FF`）、`:41-51`（Slider Height 26、轨道 5px `#07121C`、已填充 `#3DA9E0`、拇指 16×16 圆角 8 `#194663`/`#68D7FF`）。现在是 Fluent 默认外观。

9. **选中页签没有 SemiBold + 白色前景**
   `screens/settings/index.tsx:235-246` + `ui/tabs.tsx:26-40`（`active` 只换皮肤）↔ `OptionsDialog.cs:52-56`（`tab.FontWeight=selected?SemiBold:Normal; tab.Foreground=selected?Brushes.White:Brushes.LightSteelBlue; tab.Style=…SettingsTabSelected…`）。而且 `SettingsTabSelected`（`ui/tabs.tsx:47-60`）在应用里没有任何调用点。

10. **开发者页勾选在战斗中应禁用**
    `screens/settings/index.tsx:335-347`（无禁用逻辑）↔ `OptionsDialog.cs:88`（`body.Children[^1].IsEnabled=!deck.InBattle;`）。前端也没有 `InBattle` 这个状态。

11. **控制台日志用了等宽字体**
    `screens/console/index.tsx:46`（`Consolas, "Cascadia Mono", "Courier New"`）↔ `OptionsDialog.cs:171`（普通 `TextBox`，继承窗口的 `Microsoft YaHei UI` 13.5）。与 AGENTS「字体只有 Microsoft YaHei UI」冲突。

12. **控制台 / 设置 / 资料库都是整屏路由，源码是浮窗**
    `screens/console/index.tsx:31`、`screens/settings/index.tsx:65-72`（800×550 但占满整屏居中）、`screens/console/wiki.tsx:56-63` ↔ `OptionsDialog.cs:165`（820×520）、`:25`（800×550）、`WikiWindow.cs:36-38`（1080–1380 × 680–880）。浮窗还要**禁用主视图**（`OverlayPanel.cs:33` `shell.MainViews.IsEnabled=false`），整屏路由做不到。

13. **音效播放缺 active / battle / Muted 前置条件**
    `screens/home/audio.ts:104-110`（`click` 只判 `effects`、`fxVolume`）↔ `CommandDeck.cs:150`（`if (!ready || Muted || !active || battle || !EffectsEnabled || EffectsVolume == 0) return;`）。现在窗口失焦或进战斗后点击仍会响。

14. **`deck.setRace` 无调用者**
    `screens/home/audio.ts:93`，全仓 grep 无调用 ↔ `CommandDeck.cs:58-61` + `ResolveKey`（`:135-146`）：protoss/zerg 阵营下 `nav`/`card` 要换成 `click_protoss`/`click_zerg`。现在永远走 terran 的 `nav`/`card`。

15. **`deck.setTheme` 是空实现**
    `screens/home/audio.ts:100-102`（无操作）↔ `CommandDeck.cs:63-71`（`ambience.Open(Theme/Music/<track>.mp3)`）+ `:112-124`（`audible = active && !battle && !Muted`，`wantMusic = audible && MusicVolume > 0`）。`public/theme/Music` 目录存在，里面是否有 `terran.mp3` 等 —— **待确认**；若有，这里就是缺失的背景音乐。

16. **首页提示框尺寸与源码不符，且与 `ui/notify.tsx` 重复实现**
    `screens/home/notice.tsx:31-32`（480×220）↔ `OverlayPanel.cs:53`（`ToolWindow(title,530,270)`）。同时 `ui/notify.tsx:26-27` 另写了一份 530×270 的 ShowNotice —— 同一文案两种尺寸。

17. **存档预览立绘的宽度是自定的**
    `screens/saves/index.tsx:359`（`width: 480, maxWidth: "55%"`）↔ `BridgeWindow.xaml:317`（`<Image Name="SavePortrait" Stretch="Uniform" HorizontalAlignment="Right"/>`，无固定宽高，靠 Uniform 缩放）+ `SaveBrowser.cs:91`（解码宽 480 只是 `OfficerImage` 的采样宽）。应该是等比缩放、贴右，不强制 55%。

18. **制作名单的条目间距是自定的**
    `screens/home/index.tsx:411`（`marginTop: bodySize * 1.9`）↔ `HomeMenu.cs:143-149`（条目之间是 `LineBreak()` 两次，间距 = 两个行高）。应该用空行，不是一个 `em` 系数。

19. **首页淡入曲线与源码不是同一条**
    `screens/home/index.tsx:28`（`cubic-bezier(0.25, 0.46, 0.45, 0.94)`，注释写「QuadraticEase EaseOut」）↔ `HomeMenu.cs:86-87`（`QuadraticEase{EasingMode=EaseOut}`，0.22→1 / 300ms）。二次缓出是 `t*(2-t)`，与这条贝塞尔对不上，属近似。

20. **设置页自由选关的初值可能读到空**
    `screens/settings/index.tsx:131,141`（`route` 只在首次渲染取，`useState` 初值不随帧更新）↔ `OptionsDialog.cs:22-24`（打开对话框那一刻读内存里的 `lastHud`）。route 帧晚到就会丢状态 —— 需实测确认触发时序。

## 轻微（文案、注释、命名）

1. `screens/console/index.tsx:31` 的 `padding: "15px"`：源码 `OptionsDialog.cs:165` 的 `dock` 还有 `Margin(15)`，叠在 `OverlayFrame` 的 DockPanel Margin 17 之内；现在只有 17。
2. `screens/saves/index.tsx:264` 注释写 `BridgeWindow.xaml.cs:440-451`，该文件只有约 150 行，行号不可信；对应源码其实是 `BridgeWindow.xaml.cs:93`（`case "save_prompt":ManualSaveDialog(…)`）。
3. `styles/tokens.css:119` 注释「取值见 ui/HomeCommand.tsx」，该文件不存在（实现在 `ui/links.tsx`）。
4. `screens/home/layout.ts:66` 在 height<=0 时也返回 null；源码 `HomeMenu.cs:51` 只判 `e.NewSize.Width<=0`。
5. `screens/settings/index.tsx:48` `ACTION_STYLE.minWidth: 55`：源码 `OptionsDialog.cs:14-17` 的 ActionButton 只有 Height 34 / Padding 12,3 / Margin 3，没有 MinWidth。
6. `screens/console/wiki.tsx:61` 浮窗标题「战术资料库 Wiki」，源码 `WikiWindow.cs:36` 是「星际尖塔 · 战术资料库 Wiki」。
7. `screens/home/index.tsx:52`（`justifySelf: "center"`）：源码 HomeConsole 是 `HorizontalAlignment=Stretch` + `MaxWidth=620`，应铺满再限宽。
8. `screens/saves/index.tsx:164-169` 手动存档输入框没有全选；源码 `SaveBrowser.cs:41` 是 `input.Focus(); input.SelectAll();`。
9. `screens/settings/index.tsx:495-501` 的 `permissionText` 追加了一段自写说明；源码 `OptionsDialog.cs:122` 只 `ShowNotice(ex.Message,"设置")`。
10. `screens/console/index.tsx:125` 发送按钮 `marginLeft: 6`：源码是 DockPanel `Dock=Right` 紧贴，无外边距。
11. `screens/home/index.tsx:252` `onMouseEnter` 不判按钮是否禁用；源码 `BridgeWindow.xaml.cs:43` 判 `button.IsEnabled`（禁用的「读取旅程」不该播 hover 音）。
12. `MenuPlate.cs:1-51` 在 XAML 与其余 .cs 里没有任何使用点（grep 只有自身定义），主菜单按钮并没有用它；`NativeIcon.cs` 同理（Web 端 `img` 天然按原尺寸布局）。**待确认**是否有意省略。

## 自造装饰（源码里找不到出处的样式，逐条列出）

1. `screens/home/index.tsx:28` —— `cubic-bezier(0.25, 0.46, 0.45, 0.94)`。源码 `HomeMenu.cs:86-87` 只给了 `QuadraticEase EaseOut` + 300ms，没有三次贝塞尔控制点。
2. `screens/home/index.tsx:411` —— `marginTop: bodySize * 1.9`。源码 `HomeMenu.cs:145` 是两次 `LineBreak()`。
3. `screens/home/index.tsx:311,324` —— `World` 用 `prologue-planet.png` 的圆图顶替。源码 `BridgeWindow.xaml:280` 是 `art:OrbitPlanet`（实时 3D）；注释已承认是替代，但不是同一种表现。
4. `screens/home/notice.tsx:31-32` —— 480×220。源码 `OverlayPanel.cs:53` 是 530×270。
5. `screens/saves/index.tsx:359` —— `width: 480, maxWidth: "55%"`。源码 `BridgeWindow.xaml:317` 无宽度约束。
6. `screens/saves/index.tsx:123` + `:383-398` —— `justify-content: space-between` 与左侧 `leftActions`。源码 `BridgeWindow.xaml:324` 只有一个 `HorizontalAlignment="Right"` 的 StackPanel。
7. `screens/saves/index.tsx:383-390` —— 底部的「手动存档」按钮。`SaveBrowser` 里没有这个入口（手动存档来自 `save_prompt` 帧与 `OpenRouteMenu`，见 `OptionsDialog.cs:189`）。
8. `screens/settings/index.tsx:294` —— `"未检测到"` 兜底文案。源码 `OptionsDialog.cs:70` 直接拼 `"星际Ⅱ安装目录　"+folder`。
9. `screens/settings/index.tsx:48` —— `minWidth: 55`。
10. `screens/settings/index.tsx:356-359` —— 禁用的「控制台与运行日志」+ `title` 提示；`:360-362` 的说明段也无出处。
11. `screens/settings/index.tsx:495-501` —— `permissionText` 追加的「写入被系统拒绝…」一段。
12. `screens/console/index.tsx:31`（整屏 `padding: 15px`）、`:39-51`（`fontFamily: Consolas…`、`lineHeight: 1.55`、`padding: 6px 8px`、1px 边框）、`:105-108`（标题栏右侧「命令帮助」「资料库」两个 MiniAction —— 源码控制台窗口没有这两个按钮）。
13. `screens/console/help.tsx:25` —— `lineHeight: 1.6`。源码 `OptionsDialog.cs:179` 的 `TextBox` 没有行高设置。
14. `screens/console/wiki.tsx:117` —— 空状态第二行「把 _素材库/assets/Wiki 同步到 public/assets/wiki 后重新打开。」。源码 `WikiWindow.cs:22` 只弹一句 `ShowNotice("未找到 Wiki/index.html 文件。", "资料库")` 并关窗。
