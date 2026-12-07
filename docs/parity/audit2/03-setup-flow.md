# 只读审计 #03 — setup-flow（选角 / 旅程设置）

审计对象：`star-spire/apps/web/src/screens/setup/**`（index.tsx / CommanderScreen.tsx / DifficultyStep.tsx / CustomDifficulty.tsx / ExtraStep.tsx / BusyModal.tsx / TextBox.tsx / journey.ts / useSetup.ts / data.ts）
基线：`../基线源代码/Desktop/{CommanderLobby,JourneySetup,CustomDifficulty,CommanderStage}.cs`、`BridgeWindow.xaml:331-465`、`BridgeWindow.xaml.cs:30-41,163-183`、`Landing.cs:31-39`、`CommandDeck.cs`、协议侧 `Desktop/generate.py`、`Backend/slay_run_options.py`
只读审计：未运行 pnpm / git / GUI，未改任何源码。行号均为实际读取所得；未渲染验证的结论标「待确认」。

## 结论

**模式/难度/自定义难度的数据链路（preset / custom / Index / seed / races / layers）与 `generate.py` 的契约是对得上的，缺的是「眼睛看得见的那一层」和三个分支：三处 ARGB 8 位色值被当 CSS hex 用（浮窗底板与信息框整块变红）、遗物详情与单位详情两扇浮窗整体未移植且遗物卡的点击被改成切页签、3D 舞台失败时没有立绘兜底。**

---

## 严重

### S1. 三处 ARGB 8 位色值直接写进 CSS hex，浮窗底板与信息框底色变成红色
- 前端：`screens/setup/DifficultyStep.tsx:16` `background: "#fc051021"`；`screens/setup/ExtraStep.tsx:13` 同一行；`screens/setup/CommanderScreen.tsx:136` `background: "linear-gradient(#e6061220, #dd040c17)"`。
- 基线：`BridgeWindow.xaml:446` `<Grid Width="700" Height="500" Background="#FC051021">`；`BridgeWindow.xaml:411-417` `OfficerInfoFrame` 的 `#E6061220 → #DD040C17` 纵向渐变。
- 问题：WPF 的 8 位 hex 是 `#AARRGGBB`，CSS 的是 `#RRGGBBAA`。浏览器把 `#fc051021` 读成 `rgb(252,5,16)` + alpha 0x21（13%），`#e6061220` 读成 `rgb(230,6,18)`。于是：模式/难度浮窗与玩家资料浮窗的 700×500 底板是**一层红色薄膜**，选角页右侧信息框的底是**近不透明的暗红**（基线是深海军蓝）。
- 应该是：`rgba(5,16,33,0.988)`、`linear-gradient(rgba(6,18,32,0.902), rgba(4,12,23,0.867))`。同文件其它同源色值（`#AF01060C`→`rgba(1,6,12,0.686)`、`#36050E18`→`rgba(5,14,24,0.212)`、`#EA071726`→`rgba(7,23,38,0.918)`）都换算对了，只有这三处漏了 —— 属于机械错误，但落点在最显眼的两块底板上。

### S2. 遗物详情浮窗、单位详情浮窗整体缺失；遗物卡的点击被改成「切到初始军备页签」
- 前端：`CommanderScreen.tsx:333` `<ItemAction className={s.relic} onClick={() => onTab("supplies")}>`；`CommanderScreen.tsx:431-438` 军备页里的「指挥官遗物」卡有 `aria-label` 但**没有 onClick**；全目录 `grep "DossierRelic|showDialog|relic"` 只有这一个调用点。
- 基线：`CommanderLobby.cs:141-143` `RelicClick → ShowOfficerRelic((Button)s, CurrentOfficer)`；`CommanderLobby.cs:144-160` `ShowDialog("relic", owner, "指挥官遗物")` + 按 `。！？`/换行逐句切段、数字与「xx：」加粗；`CommanderLobby.cs:213-215` 目录卡 `if(group.Key=="指挥官遗物"){ShowOfficerRelic(...);return;}`；面板本体 `BridgeWindow.xaml:456-460`（68×68 图标框 `#122436/#AD936B`、Owner 14 `#B6CCDC`、标题 26 `#FFE2A2`、正文 16 `#E2EEF5`、顶部 1px `#477792A6` 分隔）。
- 同类缺失：`detail` 浮窗（`CommanderLobby.cs:134-140` 初始单位详情、`:213-215` 任意单位/军备卡的详情）—— 前端单位卡只有 `GameTooltip`（`CommanderScreen.tsx:426-428`），基线是「点开 700×500、标题为分组名、确定改成『关闭』、取消隐藏」的那一屏（`CommanderLobby.cs:280-291`）。
- 应该是：遗物卡/目录里的遗物卡 → 打开遗物浮窗；任意单位卡 → 打开 detail 浮窗。现在点遗物卡只是换了页签，**行为是臆造的**，而且玩家再也看不到遗物说明（`officer.Description` 在信息页只出现在「机制介绍」里，与遗物正文不是同一份排版）。

### S3. 3D 舞台没有失败兜底，「模型播不出来」时右半屏是空的
- 前端：`CommanderScreen.tsx:42-86` `useCommanderStage` 的 host 只处理 `ready`（`:58`）与 `failed`（`:59`，仅 `console.warn`）；iframe `:244` 常驻，没有任何替换为立绘的分支；全仓 `grep "模型暂时无法播放|OfficerArt|立绘"` 在 setup 下 **0 命中**。
- 基线：`CommanderLobby.cs:36` `Stage.RenderFailed += ShowModelFallback`；`:37` `Stage.Rendered += ()=>{Stage.Visibility=Visible; OfficerArt.Visibility=Collapsed;}`；`:116-123` `ShowModelFallback`：`Stage.Visibility=Hidden`、`OfficerArt.Source=OfficerImage(item.Id,900)`、`OfficerArt.Visibility=Visible`、`LobbyHint.Text="模型暂时无法播放，已显示指挥官立绘。"`（预览指挥官不覆盖提示）、`OfficerArt.ToolTip=reason`。`stage.js:193/196` 会 `postMessage({type:'failed', error})`（未知指挥官、贴图缺失、WebGL 上下文丢失都会走这里）。
- 应该是：收到 `failed` 就隐藏 iframe、显示 900px 立绘、把 hint 换成那句话、把原因放进 tooltip。现在 `failed` 被吞掉，玩家看到的是「右边一整块空的 #040C18」且没有任何解释；`public/` 为空、素材需要 `scripts/prepare-assets` 生成，这条分支在首次跑起来时就是默认路径（待确认：素材生成脚本是否一定会产出 `theme/Commanders/stage.html`）。

---

## 中等

### M1. 浮窗底栏三个按钮的排布与基线相反
- 前端：`DifficultyStep.tsx:129-145` `footer{justify-content:flex-end}`，顺序 `[自定义难度][确定][取消]`，全部贴右。
- 基线：`BridgeWindow.xaml:448` `<DockPanel LastChildFill="False">`，子元素依次 `CustomizeDifficulty(Dock=Right)`、`DialogOk`、`DialogCancel`（后两者未设 Dock，默认 Left）。WPF 的结果是：**确定在最左、取消紧随其后、自定义难度贴最右**。
- 应该是：按 DockPanel 语义排（待确认：这是基线无意为之还是设计意图，我没渲染验证）。
- 同样的问题存在于 `ExtraStep.tsx:82-90`（资料浮窗只有确定/取消，而基线里这两个也是靠左的）。

### M2. 打开「模式选择」后不改模式直接确定，会把已选的自定义难度打回内置档
- 前端：`index.tsx:132-136` `onConfirm={(i) => setState(s => ({...s, modeIndex: i, presetIndex: entries[s.presetIndex]?.index ?? s.presetIndex}))}` —— 无论 `i` 是否等于当前 `modeIndex` 都会把 `presetIndex` 归一到「继承的内置档下标」。
- 基线：`CommanderLobby.cs:320-322` `if(i!=modeIndex){presetIndex=presets[presetIndex].Index; modeIndex=i; LoadCustomPresets();}` —— 只有在真的换了模式时才折叠。
- 应该是：`i === modeIndex` 时原样保留 `presetIndex`。现在用户选好自定义档 → 点模式钮 → 点确定（什么都没改），难度就悄悄退回「标准」。

### M3. 键盘与焦点：初始焦点、Tab 循环、关窗还原、校验聚焦四件都没做
- 前端：`DifficultyStep.tsx:71-81` / `ExtraStep.tsx:46-56` 只在容器上 `tabIndex={-1} autoFocus`，只处理 Esc；列表行是 `<Button>`（`ui/lobby.tsx:37-45`），没有方向键语义；关闭时不做任何 focus 还原（`index.tsx:130/146/159` 只是 `setDialog(null)`）；`validateLobby` 失败只返回字符串，不聚焦种子框（`index.tsx:47-51`）。
- 基线：`BridgeWindow.xaml:445` `KeyboardNavigation.TabNavigation="Cycle"`；`CommanderLobby.cs:277` `PickerList.SelectedIndex=…`、`:278` `PickerList.Focus()`（**在 ShowDialog 的 `DialogOk.Focus()` 之后执行，所以最终焦点在列表上**，↑↓ 直接浏览预览）；`:65` 种子非法时 `SeedInput.Focus()`；`:338` `CloseDialog(){... dialogOwner?.Focus();}`。
- 应该是：打开浮窗后焦点落在列表（可方向键切换）、Tab 在浮窗内循环、Esc/确定后焦点回到打开它的那颗按钮、种子校验失败聚焦输入框。现在 Tab 可以跑到被压暗的页面后面去（`DifficultyStep` 不是 Fluent Dialog，没有焦点陷阱）。

### M4. 浮窗的压暗层只覆盖 1120×746 的布局盒，不覆盖整窗
- 前端：`index.tsx:122-168` 把三个浮窗作为 `children` 传进 `CommanderScreen`，而 `CommanderScreen.tsx:372` 把 `{children}` 渲染在 `.layout`（`:104`，1120×746、带 `transform:scale`）内部；`DifficultyStep.tsx:14` 的遮罩是 `position:absolute; inset:0`，因此只铺满这块 1120×746。
- 基线：`BridgeWindow.xaml:445` `LobbyOverlay` 是 `OfficerPage` 的直接子元素、铺满整窗（`#AF01060C`）。
- 应该是：窗口宽高比不是 1120:746 时，上/下或左/右会露出没被压暗的边（基线是整窗压暗）。修法是把浮窗移到 `.layout` 之外、或额外铺一层全窗遮罩。

### M5. 难度仪表没有 Viewbox，316×184 塞进 145 高的格子里溢出了 39px
- 前端：`DifficultyStep.tsx:28-31` `artBox{height:145px}` + `gauge{width:316px;height:184px}`（`overflow:hidden` 只在 gauge 自己身上），指针 `:31` 固定 `left:128px;top:4px`。
- 基线：`BridgeWindow.xaml:452` `<Grid Height="145">…<Viewbox Name="DifficultyGauge"><Canvas Width="316" Height="184">` —— Viewbox 默认 Uniform，整块缩到 145 高（≈249×145），指针与三张底图一起缩。
- 应该是：外面套一层等比缩放。现在仪表比格子高 39px，会盖住下方 `ChoiceTitle`（`:33` `margin:10px 0 6px`），并把 `ChoiceDetail` 挤下去。
- 附带待确认：`needle` 被强制 `width:316;height:184;fit="fill"`（`:115-120`），基线里那张 `Image` 只有 `Canvas.Left=128/Top=4`、没有宽高，按自然尺寸绘制 —— 如果 needle.png 是局部小图，前端会把它拉伸成整张脸。

### M6. 选角页左栏比基线整体下移约 26px
- 前端：`CommanderScreen.tsx:127` `titleRow{height:68px;flex:0 0 68px}`，`:130` `hint{font-size:13.5px;margin:4px 0}` 是**并列在 68px 行之外**的下一块，`:131` 的 `officers` 因此从 y≈94 开始；按钮行 `:175` 只有 42px，没有基线第 6 行的 70px。
- 基线：`BridgeWindow.xaml:401` 行高 `68 / 105 / 59 / 31 / * / 70`；`:402` 的 `LobbyHint` 是**第 0 行那个 StackPanel 的第二行**（标题行 inside the 68px row）；`:443` 的 `UniformGrid Height="42"` 在第 6 行（70px）里 `VerticalAlignment="Bottom"`。
- 应该是：hint 收进 68px 行内（`68 - 标题` 的余量正好放得下 13.5px + 4px 边距），第 6 行留 70px 让 42px 按钮底对齐。现在指挥官头像行、姓名（32px）、三个页签整体下移约 26px，信息框高度只差 2px，所以看起来像是「整块往下挪了一格」。

### M7. 随指挥官换色的三处皮肤没接（信息框边、阵营栏边、阵营栏底图）
- 前端：`CommanderScreen.tsx:136` `infoFrame{border:"1px solid #3d678a"}` 固定色；`:140` `racePanel{borderRight:"1px solid #385c7b"; background:"rgba(5,14,24,0.212)"}` 固定色，**没有任何 `sc2_ui_coop_detail_background_<id>.png`**；accent 只用在 `:315-316` 的两条渐变上（`accent` 从 `:233` 取）。
- 基线：`CommanderLobby.cs:82` `OfficerInfoFrame.BorderBrush = Color.FromArgb(140, accent…)`；`:85` `RacePanel.BorderBrush = Color.FromArgb(88, accent…)`；`:88-92` `RacePanel.Background = ImageBrush(Blizzard("sc2_ui_coop_detail_background_"+item.Id+".png"), UniformToFill)`（文件不存在才留透明）。
- 应该是：边框用 accent α140 / α88，阵营栏铺该指挥官的详情背景图。XAML 里的 `#3D678A/#385C7B` 只是设计期初值，运行时六个人六种颜色。

### M8. 自定义难度存盘后，档位顺序与选中项与基线不一致
- 前端：`index.tsx:86-87` `const visible = [...state.customs.filter(p => presetMode(p)===mode && p.Name!==preset.Name), preset]; setState(... presetIndex: PRESETS.length + Math.max(0, visible.findIndex(...)))` —— 覆盖同名档时把该档**从原位删掉再追加到末尾**，并且这里用的是 `saveCustom` 之前闭包里的 `state.customs`。
- 基线：`CustomDifficulty.cs:89-94` `var list=customPresets.ToList(); int index=list.FindIndex(p=>p.Name==title && PresetMode(p)==DifficultyMode); if(index<0){list.Add(result);} else list[index]=result; … LoadCustomPresets(); PickerList.SelectedIndex=defaults.Length+visiblePresets.FindIndex(p=>p.Name==title);` —— 同名原位替换。
- 应该是：覆盖时保持原位置，选中项按替换后的顺序算。现在覆盖保存后，新档会跳到列表末尾、`presetIndex` 指向的位置与玩家刚保存的那条不一致（若 `findIndex` 因过滤条件返回 -1 还会退成「当前模式的第一个自定义档」）。

---

## 轻微

### L1. 信息框顶部那条 56px 光晕的渐变方向反了
- 前端：`CommanderScreen.tsx:315` `linear-gradient(90deg, rgba(accent,34), rgba(accent,0)) 90deg` —— CSS 的 `90deg` 是**从左到右**（末尾那个多余的 `90deg` 不是合法 CSS，被丢弃）。
- 基线：`CommanderLobby.cs:84` `new LinearGradientBrush(α34, α0, 90)` —— WPF 角度 0 才是左→右，90 是**上→下**。
- 应该是：`linear-gradient(180deg, …)`（竖直渐隐）。`:316` 那条 2px 的 accent 线方向（左→右）是对的。

### L2. stukov 的主阵营图标应缩到 52（混族），前端固定 70
- 前端：`CommanderScreen.tsx:324` `style={{width:"70px",height:"70px"}}`，`:325-327` 只在旁边追加一张 52 的 zerg 图标。
- 基线：`CommanderLobby.cs:95-98` `bool mixed=item.Id=="stukov"; FactionIcon.Width=FactionIcon.Height=mixed?52:70;`。
- 应该是：stukov 主图标 52 + 次图标 52（现在是 70+52，比例与间距都不对）。

### L3. 遗物名没有 Viewbox 的「只缩不放」
- 前端：`CommanderScreen.tsx:338` `<div className={s.relicName}>{officer?.Relic}</div>`，`:149` 只有 `nowrap`。
- 基线：`BridgeWindow.xaml:433-435` `<Viewbox Stretch="Uniform" StretchDirection="DownOnly">` 包住 `RelicName`。
- 应该是：长遗物名缩到栏宽，而不是溢出/被裁。

### L4. 遗物钮没有 tooltip
- 前端：`CommanderScreen.tsx:333-339` 无 `title/ToolTip`。
- 基线：`CommanderLobby.cs:100` `RelicButton.ToolTip=item.Description;`。
- 应该是：悬停显示指挥官描述（现在这段文本在遗物被删掉后基本没地方读了，见 S2）。

### L5. 玩家头像的 id 映射不同
- 前端：`CommanderScreen.tsx:263` `assets/commanders/${avatar}_icon.png`，直接用存储里的 id（`useSetup.ts:60` 缺省 `"raynor"`）。
- 基线：`CommanderLobby.cs:300-301` `profile.Avatar=="custom" && File.Exists(desktop-avatar.png) ? ReadArt(desktop-avatar.png,96) : OfficerImage((profile.Avatar is "kerrigan" or "artanis" ? profile.Avatar : "raynor")+"_icon",96)`。
- 应该是：除 kerrigan/artanis 外一律 raynor 图标，且 `custom` 走 `desktop-avatar.png`。现在选 dehaka 当头像，头像是 dehaka（基线会是 raynor）；`custom` 会去加载 `assets/commanders/custom_icon.png` 得到占位块。

### L6. 目录卡没有图标时的文字兜底
- 前端：`CommanderScreen.tsx:423-437` 一律 `<AssetImage>`；`ui/AssetImage.tsx:35-49` 缺图退成 `#0B1C2E` 空块。
- 基线：`CommanderLobby.cs:191-201` `bool hasIcon=File.Exists(file);` 无图标时单位卡**显示单位名**（11.5px 居中），军备卡则只留文字。
- 应该是：缺图时把名字画进卡里，否则 48×48 的格子里什么都看不到（素材缺失时尤其明显）。

### L7. 军备卡的内边距差 1-2px
- 前端：`CommanderScreen.tsx:431` 用 `ItemAction` 默认 `padding:5px 7px`（`ui/actions.tsx:199-204`）。
- 基线：`CommanderLobby.cs:208` 这两类卡都覆写 `Padding = lobbyTab=="units" ? 0 : new Thickness(6,4,6,4)`。
- 应该是：138×46 的军备卡内边距 6,4。

### L8. 「模式选择」的确定少了基线那道 `i>1` 守卫
- 前端：`index.tsx:132-136` 直接接受任意下标。
- 基线：`CommanderLobby.cs:321` `if(i<0 || i>1)return;`。
- 现状：无限模式那一行是 `disabled`（`DifficultyStep.tsx:96`，Fluent Button 的 HTML disabled），点不到，所以只是少一层兜底。

### L9. 舞台不接 `fps` / `motion`，失焦后仍满帧渲染
- 前端：`CommanderScreen.tsx:80-83` 只发 `{type:"select"}`。
- 基线：`CommanderStage.cs:149-151` `SetFrameLimit(fps)`、`SetMotion(motion && IsLoaded && IsVisible && !covered)`；`CommanderLobby.cs:38-39` `Activated/Deactivated → Stage.SetMotion(...)`，`:42` `Stage.SetMotion(IsActive && AnimateMenu)`。`stage.js:201-202` 两个消息都认。
- 应该是：窗口失焦/被浮窗盖住时停机。现在是常驻 60fps 的 three.js，切到别的窗口也不停。

### L10. 浮窗显示没有 `CommandDeck.Reveal` 的 220ms 淡入
- 前端：`DifficultyStep.tsx:71-82` / `ExtraStep.tsx:46-57` 直接出现。
- 基线：`CommanderLobby.cs:290` `if(AnimateMenu)CommandDeck.Reveal(LobbyOverlay);`（`CommandDeck.cs:163-168`，且尊重系统「客户端区域动画」开关）。
- 应该是：开浮窗时 0→1 淡入；系统关动画时不动。

### L11. 难度预设读的是静态快照，注释指向的源文件在协议目录里不存在
- 前端：`data.ts:8-12` 说明来自 `generate.py --presets`，但 `data.ts:51` 直接 `import presetsJson`；注释写「`Archipelago/slay_run_options.py:11-17`」。
- 基线：`JourneySetup.cs:17-25,31` 每次 `LoadSetup` 都跑 `generate.py --presets` 现取；值定义在 `Backend/slay_run_options.py:11-17`（`Archipelago/` 下没有 `slay_run_options.py`，也没有 `generate.py`，只有 `Desktop/generate.py`）。
- 现状：`presets.json` 当前五项与基线逐字段一致（id / name / difficulty / mutation_frequency / blessing_frequency / victory_credit_reward_multiplier / starting_credits / item_credit_reward 全对得上），所以**今天没差**；但这只是快照，改一次 `PRESETS` 就会静默漂移。注释里的行号/路径也该改成 `Backend/slay_run_options.py`。

---

## 缺失项清单

> 与上文对应项在括号里注明；未标的是只在清单里出现。

| # | 缺失的东西 | 基线依据 | 备注 |
|---|---|---|---|
| P1 | 遗物详情浮窗（relic） | `CommanderLobby.cs:144-160`、`BridgeWindow.xaml:456-460` | 见 S2 |
| P2 | 单位/军备详情浮窗（detail，确定=「关闭」、取消隐藏） | `CommanderLobby.cs:134-140,213-215,280-291` | 见 S2 |
| P3 | 「随机命名」按钮（74×28 MiniAction）+ `generate.py --name` | `BridgeWindow.xaml:390`、`JourneySetup.cs:46-50` | 前端只有 placeholder「留空自动命名」 |
| P4 | 「从图片选择…」头像钮 + `avatar="custom"` + `desktop-avatar.png` 落盘 | `BridgeWindow.xaml:461`、`CommanderLobby.cs:315-318,326-331` | `ExtraStep.tsx:23` 定义了 `pick` 样式却没渲染（死样式） |
| P5 | 舞台失败 → 立绘兜底 + 「模型暂时无法播放，已显示指挥官立绘。」+ tooltip 原因 | `CommanderLobby.cs:36-37,116-123`、`CommanderStage.cs:74-79` | 见 S3 |
| P6 | 舞台覆盖时冻结（`captureCommander` 截帧、`SetOverlay`） | `CommanderLobby.cs:30-35`、`CommanderStage.cs:94-136`、`stage.js:204` | 现在浮窗底下 three.js 仍在跑 |
| P7 | 生成中「页面禁用 + 屏内提示『群岛正在生成旅程…』+ 关窗拦截」 | `BridgeWindow.xaml.cs:166-169,41` | 前端 `BusyModal.tsx:31-44` 改成一扇 420px 的 Fluent 模态卡 + Spinner，基线没有这扇窗；卡里显示的是 Status 那句「群岛正在生成种子与服务器文件…」，「群岛正在生成旅程…」全仓 0 命中 |
| P8 | 预设加载失败 → hint 显示异常 + 按钮变「重新读取」可重试 | `CommanderLobby.cs:47-49,62-63` | 前端 `useSetup.ts:49-67` 两个 `catch` 吞掉后恒为 ready，没有重试入口 |
| P9 | 每个指挥官的阵营栏背景图 `sc2_ui_coop_detail_background_<id>.png` | `CommanderLobby.cs:88-92` | 见 M7 |
| P10 | 点击/悬停音效（Push/Navigation/Hover...） | `BridgeWindow.xaml.cs:30-40`、`CommandDeck.cs:135-161` | setup 下 `grep "deck.click"` 0 命中；`AudioHost` 只做了窗口焦点 |
| P11 | 关窗焦点还原 | `CommanderLobby.cs:338` | 见 M3 |

---

## 对得上、不必动的部分（抽样核对过）

- 提交体：`journey.ts:82-98` 的 `version/mode/preset/custom/commander/races/layers/choices/name/player/seed` 与 `JourneySetup.cs:51-57` 逐键一致；`custom` 只在选中自定义档时给（`entry.custom ? … : null`）也与 `presetIndex<defaults.Length?null:…` 等价。
- `layers` 恒 `"30"`（`data.ts:82` ↔ `CommanderLobby.cs:18`），`choices` 恒 `"4"`（`journey.ts:93` ↔ `JourneySetup.cs:55`）。
- 默认落位：冒险模式 / 第 3 档（`useSetup.ts:42-44` ↔ `JourneySetup.cs:28`）；预览指挥官 dehaka/stukov（`data.ts:43` ↔ `Landing.cs:11`）。
- 难度摘要：冒险模式去「因子/祝福倍率」、自定义档「内置档打底 + Data 覆盖」（`journey.ts:28-49` ↔ `CustomDifficulty.cs:14-22,28-32,63`）。
- 自定义难度的字段清单、四档战斗难度、四个开发者开关、校验文案与阈值（0–1000000 / 数量 0–20 / 质量 0–5）与 `CustomDifficulty.cs:41-51,85-86` 一一对应。
- 浮窗尺寸：模式/难度/资料 700×500、内层 25,23、标题 25 Bold、列表头 `#102A41`、列表 `#040E18/#32506A`、条目 38 高（`DifficultyStep.tsx:16-36` ↔ `BridgeWindow.xaml:446-452`）；自定义难度 560×540（`index.tsx:72-73` ↔ `CustomDifficulty.cs:36`）。
- 选角页的固定坐标与字号（1120×746、53 头栏、91/50 边距、530 宽、144 阵营栏、68/105/59/31 行、42 按钮行高度）（`CommanderScreen.tsx:30-176` ↔ `BridgeWindow.xaml:331-443`）。
- 页签宽度 74/80/98 与 `selected` 换贴图（`ui/tabs.tsx` 的 InfoSkin/UnitSkin/SupplySkin ↔ `BridgeWindow.xaml:347-349`）。
