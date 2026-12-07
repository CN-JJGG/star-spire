# 只读审计 #01 — home

审计对象：`star-spire/apps/web/src/screens/home/**`（index.tsx / layout.ts / audio.ts / changelog.ts / credits.ts / notice.tsx）
基线：`../基线源代码/Desktop/{Landing,HomeMenu,MenuPlate}.cs`、`BridgeWindow.xaml:272-302`、`BridgeWindow.xaml.cs`、`MenuStyles.xaml`、`DisplayOptions.cs`、`CommandDeck.cs`、`OrbitPlanet.cs`、`OverlayPanel.cs`、`WikiWindow.cs`
只读审计：未运行 pnpm / git / GUI。行号均为实际读取所得。

## 结论

**HomeSizeChanged 的算式是逐条 1:1 的（这是本区做得最扎实的部分），三张子页的文案/结构也基本齐；真正掉链子的是「看不见的皮肤层」：HomeCommand 的 `FactionAccent` 与 MenuPlate 斜切边在 Web 端整体缺位，pressed 色未接、禁用态在文本色上失效，导致所有主菜单按钮（开始冒险/读取旅程/5 个工具项/退出）视觉与基线不一致；另有一处 4-5 张背景图因缺 `pub()` 前缀在非根路由下 404。**

---

## 严重

### S1. HomeCommand 的 Foreground 用了错误的基色，`FactionAccent` 动态资源未接
- 前端：`ui/links.tsx:59` `color: var(--ss-home-command-fg)` → `styles/tokens.css:120` 写死 `#a9c8de`。
- 基线：`MenuStyles.xaml:9` `<Setter Property="Foreground" Value="{DynamicResource FactionAccent}"/>`；资源由 `DisplayOptions.cs:81-82` 按主题赋值：terran `#45C2FF` / zerg `#C77BEF` / protoss `#F5C45C`。
- 现状：`#A9C8DE` 是 **MenuLink**（`MenuStyles.xaml:3`）的颜色，不是 HomeCommand 的。前端其实已经有 `--ss-faction-accent`（`screens/settings/display.ts:169-170` 写入、`ACCENT` 三色表），但 **home 从不读它、也从不调 `applyDisplay`**（`grep applyDisplay` 只命中 `screens/settings/index.tsx:236,259`）。
- 应该是：HomeCommand 的默认前景 = 当前主题强调色（按 `slay_display.theme` 解析，缺省 terran），且 home 在挂载时按 `HomeMenu.cs:30-32 InitHome → ApplyDisplay(displayOptions,true)` 应用一次 —— 目前 home 只读了 `sound/volume/bgm_volume/theme` 交给 `deck.indices`，**没有应用主题强调色**。
- 连带：`--ss-home-command-fg-hover:*`/focus 之外，`:disabled` 场景（见 S3）也受影响。
- 前端 index.tsx:146-150 ↔ DisplayOptions.cs:31,81-82 — 待确认的是「强调色该由哪一层应用」（目前只有设置页应用，离开设置页回到 home 后仍是设置页留下的值，刷新后丢失）。

### S2. MenuPlate（按钮斜切边／战役框）在 Web 端完全没有对应物
- 前端：`grep "MenuPlate|menu-plate|chamfer|clipPath"` 在 `apps/web/src` 下 **0 命中**。
- 基线：`MenuPlate.cs:1-51` 是一个完整自绘控件：外框斜切（`cut = clamp(h*.15, 5, 11)`，六边形路径 `MenuPlate.cs:17-27`）、主/次两套渐变面（`PrimaryFace` `#304E63→#182F43→#102334`，`SecondaryFace` `#1D3344→#102231→#0C1926`，`MenuPlate.cs:33-45`）、描边/高光/投影三条线（`#7291A3`/`#3C5566`/`#577D93`/`#344E60`/`#081521`）。
- 应该是：HomeCommand 的皮肤就是 MenuPlate 的「战役框」外观（菜单按钮随高度增长时斜角尺寸固定 —— `MenuPlate.cs:6` 的注释）。当前 `ui/links.tsx:85-93` 的 HomeCommand 只画了 Marker + Rule + Label，没有面/边/斜角。**这不是"没资源"的问题，是缺一个纯 CSS clip-path 自绘控件。**
- 待确认：MenuPlate 在基线里是否有其它调用点（我只在该文件内确认了它是 FrameworkElement，没找到 XAML 里的 `art:MenuPlate` 引用）；若只服务于主菜单，则本区缺失成立。

### S3. HomeCommand 的禁用态是"假禁用"：文字不变灰，只有 opacity .48
- 前端：`ui/links.tsx:67` `":disabled": { opacity: 0.48 }`，前景仍走 `--ss-home-command-fg`。
- 基线：`MenuStyles.xaml:22` `<Trigger Property="IsEnabled" Value="False"><Setter Property="Opacity" Value=".48"/></Trigger>` —— 确实只有 opacity。**这点一致**；但基线同时受 `BridgeWindow.xaml:14` 默认 Button 的 `Foreground #8999A4` 兜底影响 —— HomeCommand 自己的 Style 覆盖了 Foreground，所以基线也保持强调色 × .48。→ **本条判为「一致」，移出严重**，改列轻微（见 L9）：opacity 用 Fluent 的 `:disabled` 伪类，而 `ActionButton` 同时挂了 `data-disabled` 属性，两套禁用表达并存，后续改样式容易只改一半。

### S3（替换）. 「读取旅程」的禁用条件与基线不同：基线用"有存档"，实现用"旅程列表非空"
- 前端：`index.tsx:260` `const canLoad = journeys.length > 0;`，来源 `App.tsx:39-51` 的 `/api/journeys`（失败时为 `[]`）。
- 基线：`BridgeWindow.xaml.cs:46` `ReadJourney.IsEnabled = runtime.Saves().Any();`，由 `Refresh()` 在 `Loaded`(`:25`) 与 **每次会话结束回到首页**(`:121 Guard(Refresh)`) 调用。
- 差异：①语义 —— "旅程" vs "存档"是否等价我**无法从 `CampaignRuntime.cs` 之外确认**（待确认）；②刷新时机 —— 基线的 `Refresh()` 会在「退出战役回到首页」时重跑，前端只在 `App.tsx:41-49` 挂载时拉一次，`/home` 路由被复用时不会重拉。
- 应该是：回到 home 时重新求值一次（至少用 `location.key` 或路由变化作依赖）。

### S4. Esc 回首页的"焦点还回去"目标错了
- 前端：`index.tsx:187-189` `focusMenu = () => menuRef.current?.querySelector("button")?.focus()`，`menuRef` 挂在 `index.tsx:346` 的 **StartActions** 上 → 聚焦的是「开始冒险」。
- 基线：`HomeMenu.cs:40` `... SwitchPanel("home"); NewJourney.Focus(); e.Handled=true;` —— 确实也是 NewJourney。**一致。**
- **但**前端另外两处"返回"也复用了 `focusMenu()`：`index.tsx:445-450` 的「‹ 返回主菜单」按钮。基线 `HomeMenu.cs:102` `CloseMenuPanel => SwitchPanel("home")`，**没有** `NewJourney.Focus()`。→ 轻微（见 L3）。本条降级。

### S4（替换）. 语言切换把三种状态写进同一个 `language` 对象，会丢用户其它键并触发错误的"重进本页"
- 前端：`index.tsx:224-233` `pickLanguage` 用 `setLanguage({...language, language: en ? "enUS" : "zhCN"})` 后 `api.saveConfig("slay_language", next)`。
- 基线：`HomeMenu.cs:154` `SaveOption("slay_language.json","language",en?"enUS":"zhCN")` → `HomeMenu.cs:21-27` `Preferences(file)` 先**读盘**、只改一个键、再原子写回。
- 差异：若 `slay_language.json` 里还有别的键，前端用**内存里的旧快照**覆盖写，把盘上新增的键冲掉；且 `language` 初始为 `{}` 时（`index.tsx:103`）只要 `api.config` 尚未返回就点语言，会写出一份只剩 `language` 的文件。基线每次都现读。
- 应该是：写之前重新 `api.config("slay_language")` 拿最新对象再合并（或用后端 `saveConfig` 的合并语义 —— 待确认 `api.saveConfig` 是否本身就是 merge-over-disk，若是则只剩"未就绪"这一支）。

---

## 中等

### M1. 背景/月球/标题图缺 `pub()`，在 `/home` 路由下解析成 `/session/...` 之外的错误路径
- 前端：`ui/AssetImage.tsx:53` `<img src={path}>` —— **直接用传入的 path**，没有过 `ui/paths.ts:10` 的 `pub()`。而 `screens/home/index.tsx:282-284,311,324,334,394` 传入的都是 `"theme/...` 相对串。
- 基线：`BridgeWindow.xaml:274-276,279,284,294` 用 `Theme/...` 资源路径，永远相对 exe 目录。
- 后果：页面在 `/home`（以及任何 `/session/:run/*`）下，`src="theme/..."` 会按**当前文档 URL** 解析。`/home` 是单段路径，浏览器补成 `/theme/...`，侥幸正确；但一旦深链到 `/session/demo/route` 再返回或直接在两级路由挂载 home，就会变成 `/session/theme/...` → 404 → `AssetImage` 退化成 `#0B1C2E` 占位块。`ui/paths.ts:1-6` 的注释**正是**为这个坑写的，而 home 没走它。
- 应该是：`AssetImage` 内部统一 `pub(path)`（这是"一个源码控件 = 一个导出组件"该收口的地方），或 home 全部改用 `pub()`。
- 旁证：`dist/` 里 `theme/` 与 `assets/` 都在根，说明静态资源确实按根挂，只是 URL 拼法没统一。

### M2. 字色/面板色枚举：HomeConsole 背景写成了 rgba(5,14,24,.92) 而非 #EB050E18 的精确值
- 前端：`index.tsx:57` `background: "rgba(5, 14, 24, 0.92)"`。
- 基线：`BridgeWindow.xaml:292` `<Border Background="#EB050E18" Margin="4"/>`。WPF 的 `#AARRGGBB`：A=`EB`=235/255=`0.9216`，RGB=`050E18`=(5,14,24)。
- 判定：`.92` vs `.9216` 差 0.16% —— **可忽略，判一致**。改列轻微不用。→ 本条撤掉。

### M2（替换）. 背景三层叠图与基线同源，但 `Stars` 的 Source 是运行时赋值，静态层漏了 Blizzard 命名空间前缀的等价断言
- 前端：`index.tsx:282` `theme/Blizzard/ui_screens_zeratul_prologue_starfield_generic_diff.png`；`index.tsx:283` `...nebula01.png`；`index.tsx:284` `theme/Blizzard/mainmenustars.png`。
- 基线：`BridgeWindow.xaml:274-275` 两张相对 `Theme/Blizzard/` 的图；`:276` `<Image x:Name="Stars" Stretch="UniformToFill" Opacity=".95"/>` 的 **Source 在代码里给**：`Landing.cs:26` `Stars.Source=Blizzard("mainmenustars.png")`。
- 判定：三者路径与 opacity(.45/.95) 都一致 ✅。**但 Opacity 叠加顺序上有个细节**：基线的 `Stars` 是**独立 Image 覆盖**（0.95），前两张没有 opacity（=1）。前端一致。✅ 本条撤掉。

### M2（替换）. 关卡「更新日志」有空状态文案，基线没有（是会白屏崩溃的）
- 前端：`index.tsx:399-407` `changelogRows.length === 0` 时显示"本机没有更新日志…"。
- 基线：`HomeMenu.cs:117-121` 直接 `JsonDocument.Parse(File.ReadAllBytes(changelog.json))` —— 文件缺失会抛 `FileNotFoundException`，`SwitchPanel` 由 `History` 直接调（`Landing.cs:49`，**没有 `Guard` 包裹**），WPF 会崩。
- 判定：这是**前端有意加的兜底**（PORT-CONTRACT §7.3），属于"臆造的行为"但方向正确。按审计口径应记为「不一致」，写进轻微（L5），不建议回退。

### M3. 「设置 / 选项」的返回路径与基线不同（基线是模态窗，前端是路由）
- 前端：`index.tsx:374` `go("/settings")`；返回由 `screens/settings/index.tsx:141-144` `navigate(-1)` 或兜底 `/home`。
- 基线：`HomeMenu.cs:104` `MenuSettings => OpenOptions()`，`OptionsDialog.cs:18` 开一个 **Owner = 主窗口的模态窗**，关闭即回到原页面（`OptionsDialog.cs:124 w.Close()`）。
- 差异：基线设置是浮窗，home 的状态（当前子页、滚动位置、语言）全部保留；前端换了路由，home 组件被卸载，`page` 重置为 `"home"`。若用户在「更新日志」页点设置再返回，基线会回到更新日志页，前端会回到主菜单。
- 应该是：要么把设置做成 `overlay.push`（项目里已有这套浮窗栈），要么接受"返回主菜单"并在报告里登记为设计决策。当前代码的注释（`index.tsx:259` PORT-CONTRACT §8.1）声称三条顶层路由是契约，**但基线没有这条契约** —— 属于臆造。
- 待确认：PORT-CONTRACT 是否存在且允许覆盖基线。

### M4. 声音：home 从不调用 `deck.setRace()`，而基线按主题/种族选 cue
- 前端：`home/audio.ts:34` `let race = "terran"` 初值，`setRace`（`audio.ts:92-95`）在 `screens/home` 内 **0 调用**（grep 只命中定义处）。
- 基线：`CommandDeck.cs:24` 同样默认 `"terran"`，`SetRace` 何时被调需在 `BridgeWindow.xaml.cs` 里确认 —— **待确认**。若基线在 home 期也从未 setRace，则一致；否则 zerg/protoss 主题下悬停/点击音效选错文件。
- 另：`CommandDeck.cs:150` 有一串总开关 `!ready || Muted || !active || battle || !EffectsEnabled || EffectsVolume==0`，前端 `audio.ts:105` 只检查 `effects/fxVolume`，**缺 `Muted`/`active`(窗口焦点)/`battle`**。home 期 `battle=false` 不影响，但"静音"状态在当前架构下没有入口（见 L6）。

### M5. `HomeConsole` 的可见性由"page!==home"控制 —— 与基线一致；但 `PanelBack` 在 home 页被整块移除而非隐藏
- 前端：`index.tsx:385` `{page !== "home" && (...)}` 整块条件渲染，返回链接在其中 `index.tsx:445`。
- 基线：`HomeMenu.cs:111` `PanelBack.Visibility=page=="home"?Collapsed:Visible`；`HomeMenu.cs:112` `HomeConsole.Visibility=page=="home"?Collapsed:Visible`。
- 判定：条件渲染等价于 Collapsed，**行为一致** ✅。但 WPF 是"保留控件、改 Visibility"，x:Name 元素仍在可视树里；前端整块挂载/卸载会让 `BriefScroll` 的 `ScrollToTop`（`HomeMenu.cs:111`，前端 `index.tsx:204-206`）在"面板重新挂载"时天然归零 —— 结果相同。**本条判一致，移出。**

### M5（替换）. 语言页的选项控件用错：基线是默认 Button + 145 宽，前端用 `Tile`（选项卡）
- 前端：`index.tsx:434-439` 用 `<Tile selected={...}>`，皮肤 `ui/primitives.tsx:60-92`（`#07111B` 底 + `#375065` 边 + 选中 3px `#55C8FF` 指示条）。
- 基线：`HomeMenu.cs:105-108` `Option()` 造的是 `new Button{Content=caption, MinWidth=145, Margin=Thickness(0,4,0,4)}` —— **无 Style**，落 `BridgeWindow.xaml:11-15` 的默认 Button 皮肤（`CommandSkin` 九宫格 + `Padding 18,10` + `Foreground #E6F5FF`），选中态只靠文案前缀 `"✓  "`。
- 差异：外观（选项卡 vs 贴图按钮）、Padding、前景色、选中表达全部不同。前端还多画了一条基线没有的指示条。
- 应该是：两个默认皮肤 Button（`CommandSkin` + `Padding 18,10` + `Margin 0,4,0,4` + `MinWidth 145`），文字里带 `✓`。

### M6. 制作名单：中英文名字的取值方向反了（英文模式显示中文）
- 前端：`index.tsx:420` `{english ? entry.nameEn : entry.name}`；`credits.ts:51-52` `name: "塞恩", nameEn: "Sion (塞恩)"`，`credits.ts:72-73` `name: "Dave、AlleyVsc…", nameEn: "Dave, AlleyVsc…"`。
- 基线：`HomeMenu.cs:131` `(Local("塞恩","Sion (塞恩)"), …)` → `Local(zh,en)` 即 `english?en:zh`。**取值方向一致** ✅。
- 但名字本身：`HomeMenu.cs:135` 的 `Local("SC2 Mapster社区的所有人","Everyone in the SC2 Mapster Community")` —— 前端 `credits.ts:79-80` 一致 ✅。**本条撤掉。**

### M6（替换）. 制作名单条目间距算法不同（近似而非 1:1）
- 前端：`index.tsx:411` `marginTop: index === 0 ? 0 : bodySize * 1.9`。
- 基线：`HomeMenu.cs:145-146` 每条之间插入 `LineBreak()` ×2，**字号是逐 Run 赋的**（名字 `bodySize+3.5`/`+2`，描述 `bodySize`），两个换行继承的是 `Brief` 的字号与 `LineHeight`（`BridgeWindow.xaml:296` `FontSize=15 LineHeight=25`；运行时被 `HomeMenu.cs:60` 改成 `clamp(safeWidth/91,14,21)` × 1.6）。
- 应该是：间距 = `2 × brief.lineHeight`（即 `2 × fontSize × 1.6`），前端用的是 `1.9 × bodySize`，`bodySize = clamp(fontSize-1, 13.5, 16.5)` —— 在 1600×900 下：基线 `2×(17.58×1.6)=56.3`，前端 `1.9×16.58=31.5`，**少 44%**。

---

## 轻微

### L1. `brief.fontSize` 里 `clamp` 的上下限与基线一致，但 `homeMetrics` 的 `lineHeight` 只跟 fontSize 走，没跟 `Brief.LineHeight` 的实际赋值绑定
- 前端：`layout.ts:64-67` —— `lineHeight: clamp(safeWidth/91,14,21) * 1.6`（重新算一遍 clamp）。
- 基线：`HomeMenu.cs:60` `Brief.FontSize=Math.Clamp(safeWidth/91,14,21);Brief.LineHeight=Brief.FontSize*1.6;` —— **先赋值再乘**，等价。✅ **一致，撤掉。**

### L1（替换）. `HomeLayout` 使用 `right`/`bottom` 而不是 `width`/`height` 推导，在 `position:absolute` 下等价，但依赖父级定位上下文
- 前端：`index.tsx:37` `layout: { position: "absolute", ... }`，`index.tsx:330` 用 `left/top/right/bottom` 四边定位。
- 基线：`BridgeWindow.xaml:282` `<Grid x:Name="HomeLayout" Margin="64,38">` + `HomeMenu.cs:58` `HomeLayout.Margin=new Thickness(inset+left,top,inset+safeWidth*.07,h*.035)`。
- 判定：WPF 的 `Margin` 在 Grid 里就是"四边内缩"，与 CSS 四边定位完全等价，且 `s.layout` 缺 `width/height` 也没问题。✅ **一致，撤掉。**

### L1（替换）. `Moon` 用了 `prologue-planet.png`，基线是 `Theme/Blizzard/prologue-planet.png` —— 一致；但 `World` 把 3D 球换成了同一张平面图
- 前端：`index.tsx:323-326` `path="theme/Blizzard/prologue-planet.png"` + `borderRadius: "50%"`。
- 基线：`BridgeWindow.xaml:280` `<art:OrbitPlanet x:Name="World"/>` —— `OrbitPlanet.cs:10-42` 是真 3D：`Viewport3D` + `Sphere()`（48×96 网格）+ `Theme/Blizzard/prologue-surface.jpg` 贴图 + 方向光 `#97B6D4` 与 `#151B25` 环境光 + 外发光环（`OrbitPlanet.cs:31-38`，四段 RadialGradient + 对角 OpacityMask）+ **220 秒一圈自转**（`OrbitPlanet.cs:46`）。
- 差异：星球视觉（自转、明暗、光晕）全部丢失，只剩一张圆裁图；且没有用 `prologue-surface.jpg`。
- 待确认：`src/stage3d/`（`apps/web/src` 下确有该目录）是否已在别处实现了 3D 球而未接上。

### L2. 行星的"动画开关"缺失
- 基线：`HomeMenu.cs:36-37` `Activated/Deactivated` 里 `World.SetMotion(AnimateMenu)`；`HomeMenu.cs:85` `AnimateMenu => menuMotion && SystemParameters.ClientAreaAnimation`。
- 前端：无对应（因为 L1 的 3D 已换成了静态图）。`effects`（`index.tsx:104,149`）只用于透明度过渡，没有驱动任何持续动画。
- 应该是：若恢复 3D 球，需接"窗口失焦即暂停"。

### L3. 「‹ 返回主菜单」按钮点击后多做了 `focusMenu()`
- 前端：`index.tsx:445-450`。
- 基线：`HomeMenu.cs:102` `CloseMenuPanel => SwitchPanel("home")`（无聚焦）。
- 应该是：去掉 `focusMenu()`，或与 Esc 分支　(`HomeMenu.cs:40`)　对齐前先确认意图。

### L4. 语言切换后"重进本页"的实现是 `setPage("languages")`（同页重设），基线是 `SwitchPanel("languages")` 重画
- 前端：`index.tsx:230-231` `setPage("languages")` —— 若 `page` 已是 `"languages"`，React 不会重渲染（状态不变），**"✓ 迁移 + 文案刷新"靠 `english` 的变化驱动，实际能刷新**。
- 基线：`HomeMenu.cs:154` `SwitchPanel("languages")` 会重跑整个 case 分支（重设 `BriefTitle`、重画选项、`BriefScroll` 淡入）。
- 差异：基线每次切换还会 `BriefScroll.BeginAnimation(Fade(.55,1,160))`（`HomeMenu.cs:157`），前端 `index.tsx:169-177` 的淡入只在 `effects` 挂载时跑一次，**子页切换没有淡入**。

### L5. 子页切换的淡入动画缺失
- 基线：`HomeMenu.cs:157` `if(AnimateMenu)BriefScroll.BeginAnimation(OpacityProperty,Fade(.55,1,160));` —— **每次** `SwitchPanel` 都跑。
- 前端：无。`index.tsx:280` 只有整个 landing 的 `opacity`（对应 `OpenHomeScene` `HomeMenu.cs:88-92`）。
- 应该是：`page` 变化时对 `.consoleBody` 做一次 160ms 的 .55→1 淡入。

### L6. 主菜单没有"静音 / 开启声音"入口
- 基线：`BridgeWindow.xaml:71` 在 `Route` 工具栏里（`Route` 是 `Visibility="Collapsed"` 的战役栏，home 期不可见），所以 **home 期基线也看不到** ✅。
- 但前端比基线少了 `CommandDeck.cs:114` 的 `Muted` 维度，见 M4。

### L7. `HomeVersion` 读取来源
- 前端：`index.tsx:158` `fetch(`${BASE_URL}VERSION.txt`)`，`public/` 下**没有** VERSION.txt（glob 为空，`dist/` 也没有）。
- 基线：`HomeMenu.cs:34` `HomeVersion.Text="v"+File.ReadAllText(runtime.Root/"VERSION.txt").Trim()` —— 文件不存在时基线直接抛，由 `Loaded` 的 `Guard` 捕获成提示。
- 判定：前端"没有就不显示"是**更稳的臆造**，结果界面一致（都不显示版本号）但错误处理不同。**记录为设计决策，不改。**
- 另：基线是照抄 `Trim()` 全文，前端额外做了首行截断 + 正则校验（`index.tsx:161-162`）—— 若 VERSION.txt 有多行，显示会不同。

### L8. 标题图 `TitleArt`
- 前端：`index.tsx:334` `path="theme/slay-starcraft-title-v1.png"`，`fit="contain"`，宽 100%/高 `m.titleHeight`。
- 基线：`HomeMenu.cs:35` `TitleArt.Source=ReadArt(Apk/"slay_assets"/"slay-starcraft-title-v1.png",1855)`；`BridgeWindow.xaml:284` `Stretch=Uniform` + `AutomationProperties.Name="星际争霸：杀戮之星际尖塔"`。
- 差异：①基线从 `slay_assets` 取，前端从 `theme/` 取（`dist/theme/slay-starcraft-title-v1.png` 存在，✅ 资源在）；②**基线解码宽度上限 1855**（`Landing.cs:40-43` `DecodePixelWidth`），前端加载原图 2.1 MB（无 srcset）—— 性能差异；③`alt` 前端有 ✅ (`index.tsx:335`)。
- 应该是：保留 alt，考虑给 `<img>` 加 `decoding="async"` 或尺寸提示。

### L9. 禁用态的两套表达并存
- 前端：`ui/links.tsx:67` `:disabled { opacity: .48 }` 与 `ui/actions.tsx:57` `"data-disabled": disabled ? "" : undefined` 同时存在；`base.css:93-105` 的 `.ss-skin:not([data-disabled])` 规则只对贴皮层生效，HomeCommand 没有贴皮层。改禁用样式时容易只改一边。

### L10. `Option` 按钮的 `Margin` 单位
- 前端：`index.tsx:74` `option: { minWidth: "145px", margin: "4px 0" }` ✅ 对齐 `HomeMenu.cs:106` `Margin=Thickness(0,4,0,4)`。（但控件本身选错，见 M5。）

### L11. 语言页标题文案
- 前端：`index.tsx:274` 写死 `"语言 / Language"`（不随语言变）✅ 对齐 `HomeMenu.cs:153` `BriefTitle.Text="语言 / Language"`（同样写死）。
- 子标题：前端 `index.tsx:431` `local("主菜单语言","Main menu language")` ✅ 对齐 `HomeMenu.cs:153`。

### L12. 子页正文容器的滚动条
- 基线：`BridgeWindow.xaml:296` `ScrollViewer ... VerticalScrollBarVisibility="Hidden"`（滚轮可滚，条不可见）。
- 前端：`index.tsx:68` `consoleBody: { overflow: "auto" }` —— Chrome 默认会画滚动条。应为 `overflow: auto; scrollbar-width: none` 或等价隐藏。

### L13. 上下文菜单 / 右键
- 基线：WPF 无自定义右键菜单。前端也未加 ✅。

---

## 缺失项清单

| # | 缺失内容 | 前端应有位置 | 基线 |
|---|---|---|---|
| D1 | **MenuPlate 皮肤**（斜切战役框、主/次渐变面、三条描边） | `ui/links.tsx:85` HomeCommand | `MenuPlate.cs:13-50` |
| D2 | **FactionAccent 主题强调色** | `ui/links.tsx:59` + home 挂载时应用 | `MenuStyles.xaml:9` + `DisplayOptions.cs:81-82` |
| D3 | **3D 自转星球 OrbitPlanet**（球面贴图/方向光/发光环/220s 自转/失焦暂停） | `index.tsx:323-326` | `OrbitPlanet.cs:10-62`、`HomeMenu.cs:36-37,79-80` |
| D4 | **子页切换的 BriefScroll 淡入**（.55→1, 160ms） | `index.tsx:204-206` 附近 | `HomeMenu.cs:157` |
| D5 | **离场淡出 `GoFromHome` 的 `.Completed` 回调复位** | `index.tsx:209-221` | `HomeMenu.cs:93-101`（漏：失败/中断时 `leavingHome` 未复位） |
| D6 | **回到 home 时刷新 ReadJourney 可用性** | `index.tsx:260` | `BridgeWindow.xaml.cs:46,121` |
| D7 | **首页缺失版本文件时的 Guard 提示** | `index.tsx:156-166` | `HomeMenu.cs:34` |
| D8 | **音频 `Muted` / 窗口焦点 `active` / `battle` 三个总开关** | `home/audio.ts:104-115` | `CommandDeck.cs:114,150` |
| D9 | **隐藏滚动条** | `index.tsx:68` | `BridgeWindow.xaml:296` |
| D10 | **语言切换写盘前重读** | `index.tsx:226-229` | `HomeMenu.cs:21-27,154` |

---

## 附：已核对为 1:1 的部分（不计入问题）

- **`HomeSizeChanged` 全量算式** `HomeMenu.cs:50-84` ↔ `layout.ts:44-90`：`compact`、`safeWidth=min(w,h*2.05)`、`inset`、`layout` 四边、`consoleHeight=min(h*.78, compact?355:clamp(h*.63,365,660))`、`brief`、`columnWidth=safeWidth*.36`、`titleHeight=h*.28`、`subtitle`、`startMarginTop=h*.323`、`newJourney`、`readJourney`、`toolLink`、`quit`、`world`、`moon`、`orbitFar/orbitNear` —— **逐条一致**，含 `w<=0` 返回 null（`HomeMenu.cs:51`）。`layout.test.ts` 用手算值兜住 1600×900 与 compact 边界。
- **三张子页的文案**：更新日志（`HomeMenu.cs:118-121` ↔ `changelog.ts:15-39`，`版本号+\n+· 条目`、段间空行、`english&&row.en` 取英文）；制作名单 12 条中英文（`HomeMenu.cs:125-138` ↔ `credits.ts:14-99`，含 `lead` 标记、`#F6D27A`/`#7AE2FF`/`#DCE7F4` 三色、`bodySize+3.5`/`+2` 字号）；语言页两条选项与 `✓` 前缀（`HomeMenu.cs:155`）。
- **Esc 回首页**：`HomeMenu.cs:39-41` ↔ `index.tsx:192-201`，均只在 `page!="home"` 时生效、回 home + 聚焦 NewJourney。world 级监听 vs `PreviewKeyDown` 的差异在 Web 端等价。
- **HomeConsole 显隐**：`HomeMenu.cs:111-112` ↔ `index.tsx:385`。
- **`HomeTools` 5 项顺序**：日志 / 语言 / 制作 / 设置 / Wiki ↔ `index.tsx:364-381`，与 `BridgeWindow.xaml:300` 一致。
- **`QuitLink` 位置与尺寸**：`Grid.Column=2, Row=1, Right/Bottom` + `safeWidth*.26`/`NewJourney.Height`/`h*.058` ↔ `index.tsx:459-466` + `layout.ts:79-84`。
- **MenuLink（返回按钮）**：`MenuStyles.xaml:3-5` 四色 + `focus bar #79DBFF` ↔ `links.tsx:8-37`、`tokens.css:112-117`。
- **Language ▸ 写盘名**：`slay_language.json` 的 `language` 键、`enUS`/`zhCN` 两值 ↔ `index.tsx:226-229`。
