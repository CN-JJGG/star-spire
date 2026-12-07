# 原始进化腔（screens/primal）源码一致性审计 — 只读审计员 #19

范围：`apps/web/src/screens/primal/{index,Mast,Tabs,Roster,Preview,Genome,Market,Tile,bits,types}.tsx/ts`（505 / 124 / 111 / 158 / 156 / 650 / 87 / 134 / 267 / 154 行），以及它们在行为上依赖的 `screens/routes.tsx`、`ui/{Skin,AssetImage,actions,commandSkin}`。
基线（唯一权威）：`../基线源代码/Desktop/PrimalChamber.xaml`（219 行）、`PrimalChamber.xaml.cs`（898 行）、`PrimalPreview.cs`、`Facility.cs`（91-115/164-211）、`BridgeWindow.xaml`（54 / 231 / 256 / 466-470）。
协议：`../基线源代码/Archipelago/session.py`（487-513、541-548）、`Archipelago/primal_chamber.py`（27-76、78-126）、`Archipelago/facility.py`（82-143）。
本报告只读，未改动任何源码。行号为当前工作树（2026-12-07）实测。

## 结论

四个断点值（46/60/74、750/950/1100）、三页签、每表达固定 5 格、46×46 格、底栏四项、皮肤前缀与品质色都逐值抄对了，但**腔体没让出顶部 54px、中央 3D 标本腔在真实路由下根本载不进来**，加上按钮普遍缺 `minWidth:0`、底栏文案不换行、科技页购买钮不整宽等布局偏差，**不合格**。

计数：**严重 2 条 · 中等 8 条 · 轻微 8 条 · 缺失项 5 条**。

> 与旧文 `docs/parity/facility-mengsk-primal.md` 的关系：该文 M8（高度断点）、M9（旋转钮）、M10（筛选钮）、M11（单位下拉）、M13（状态不跨进出）在本次工作树里仍然存在（本报告 S2 / M3 / M7 / M6 / M8），但它把 M8 写成「按整窗高算」已不准确 —— 现在已改成 `h-54`（`index.tsx:250-252`），错的是**布局没跟着让位**与**量的是内容盒**这两半。该文的已核对项不再复述。

---

## 严重（会静默出错 / 核心面板不可用）

### S1 3D 预览用相对路径，`/session/:run/primal` 下永远打不开
- 前端：`Preview.tsx:14` `const SCENE = "theme/Commanders/primal/scene.html"`；`:64` `fetch(SCENE,{method:"HEAD"})`；`:151` `src={SCENE}`。渲染期路径是 `/session/<run>/primal`，相对地址解析成 `/session/<run>/theme/Commanders/primal/scene.html`。
- 基线：`PrimalPreview.cs:11-12` 是**绝对** `Host/Page`（`https://primal.spire.example/Theme/Commanders/primal/scene.html`），`:90` `core.Navigate(Page)`；`:56-77` 还按 host 前缀做资源白名单与导航拦截，说明这页本来就该由固定绝对 URL 提供。
- 应该是什么：用 `ui/paths.ts:9-10` 的 `pub()` 拼成 `/theme/Commanders/primal/scene.html`（全仓图与页一律走它，见该文件 :4-6 的告警）。现状两种失败：dev 下 Vite 的 SPA 回退对未知路径返回 `index.html`（HEAD 也 200 ⇒ `available=true`），iframe 里会再挂一份整个应用；静态服务下 404，整块显示自造的「3D 预览页面未随素材同步」。无论哪种，**中央标本腔都没有模型**。

### S2 腔体没让出顶部 54px：四行比源码高 54px、整体上移 54px，断点却按 −54 补偿
- 前端：`index.tsx:269-280` —— root 是 `position:absolute; inset:0`（整窗）+ `padding:8px 12px`；`:250-252` —— 只把 `chamberH = size.h - 54` 用在遮幅断点上。
- 基线：`BridgeWindow.xaml:231` `FacilityPanel Margin="0,54,0,0" Grid.RowSpan="2"`、`:256` `PrimalStage Grid.RowSpan="2"`（腔体撑满该面板）⇒ 腔体实际高度 = 窗高 − 54，顶上是 `BridgeWindow.xaml:54` 的 54px 命令条；`PrimalChamber.xaml.cs:290` 的 `ActualHeight` 量的正是这个高度。
- 应该是什么：二选一，不能一半。要么 root 让位（`top: var(--ss-panel-offset)`，兄弟屏 `facility/index.tsx:31-34`、`mengsk/index.tsx:27-30`、`ui/primitives.tsx:240` 都这么做）并直接用 `size.h`；要么保持整窗但把四行整体下移 54px。现状：布局按整窗排（多 54px、整体上移、盖住顶部命令条所在的一条），断点按 `h-54` 算 —— 两者相差 54px，且一旦按 `PORT-CONTRACT §8.5` 把 54px 顶栏挂上来，腔体遮幅会被压住。

---

## 中等

### M1 所有腔内按钮缺 `minWidth: 0`，被 Fluent 的 96px 下限撑宽
- 前端：`bits.tsx:58-75`（ChamberButton 的 `useButton.root`）、`:110-127`（PrimalPrimary）、`Tabs.tsx:13-29`（TabButton）都只设了 `minHeight`，没有 `minWidth`。
- 对照：本仓贴皮按钮的内核 `ui/actions.tsx:80` 明确写了 `minWidth: "0"`；本屏 `Roster.tsx:131` 的筛选钮也单独补了 `minWidth: 0`，说明作者知道这条，只是三个按钮壳漏了。
- 基线：`PrimalChamber.xaml:43-45` 默认按钮只有 `MinHeight 32 / Padding 12,5 / Margin 0,2,5,2`，`:76-77` 页签 `Padding 15,6`，**没有 Width/MinWidth** —— 宽度=内容+内边距。
- 应该是什么：三个壳补 `minWidth: 0`。现状「幼体」「前移」「卸下」「装配」「复位视角」「旋转 · 关」「撤销更改」「确认改造」等一律至少 96px 宽，标本腔工具条与模块卡会被撑开，与源码按内容排版不同。

### M2 断点量的是内容盒，比源码的 ActualWidth/ActualHeight 少 24/16px
- 前端：`index.tsx:73-82` `new ResizeObserver(...) → entries[0].contentRect`，而 root 自己带 `padding:8px 12px`（`:274`、`boxSizing:"border-box"`）⇒ 记录下来的 `size` = (宽−24, 高−16)。
- 基线：`PrimalChamber.xaml.cs:289-312` 用 `ActualWidth/ActualHeight`；`PrimalChamber.xaml:99` 的 `Margin="12,8,12,8"` 在 UserControl **内部**，所以 Actual 值含这圈边距。
- 应该是什么：用 border-box 尺寸（`el.getBoundingClientRect()` 或 `entries[0].borderBoxSize`）再比 500/660/750/950/1100。现状 46/60/74 的切换点偏 16px、750/1100 偏 24px（例：窗宽 1110 时源码已是宽版，前端按 1086 判窄版；窗高 676 时源码已回 74，前端仍 60）。

### M3 「旋转 · 关」不随页签隐藏，源码只留在器官页
- 前端：`index.tsx:377-388` —— 「复位视角」「旋转」无条件渲染；只有动作/形态/组织在 `tab === "organ"` 里（`:389-408`）。
- 基线：`PrimalChamber.xaml.cs:517` `Layer.Visibility = MotionClip.Visibility = AutoSpinBtn.Visibility = tab == "organ" ? Visible : Collapsed`（只有 `OrbitReset` 常显，`:867`）。
- 应该是什么：把「旋转」也放进 `tab === "organ"` 分支；基因页/科技页只剩「复位视角」。

### M4 底栏反馈不换行，长文案把「撤销更改 / 确认改造」挤出可视区
- 前端：`index.tsx:493` —— `<span style={{fontSize,color,marginRight:8,whiteSpace:"pre-wrap"}}>`，既没有 `flex:1/minWidth:0`，也没有 `wordBreak`；按钮区在 `:494` 用 `marginLeft:auto; flexShrink:0`。
- 基线：`PrimalChamber.xaml:214` `TextBlock TextWrapping="Wrap"`，`:208-211` 的按钮用 `DockPanel.Dock="Right"` 先占位，文字只在剩余宽度里换行。
- 应该是什么：文字块 `flex:1; min-width:0; word-break:break-word`。现状协议里稍长的消息（`session.py:507`「战斗进行中，无法改造。」、`:512`「进化腔加载失败：…」）会把右侧两个按钮顶出底栏。

### M5 科技页购买钮没有整宽、也没有贴底
- 前端：`Market.tsx:40-44` —— 按钮包在 `<div style={{marginTop:"8px"}}>` 里，`Buy` 是 inline-flex，宽度只按文字（+Fluent 96 下限）；卡片是普通块级流，描述区没有 `flex:1`。
- 基线：`PrimalChamber.xaml.cs:841-849` —— `DockPanel.SetDock(buy, Dock.Bottom); body.Children.Add(buy);`，DockPanel 会把它拉成卡片整宽并钉在底部（`LastChildFill` 让描述区吃掉剩余高度）。
- 应该是什么：卡片 `display:flex; flex-direction:column`，描述区 `flex:1`，按钮 `width:100%` 贴底。现状同一行里描述长短不同的卡片，按钮不在同一水平线，按钮宽度也随文案变。

### M6 窄窗单位下拉是 Fluent 默认外观，没套 ComboBox 模板
- 前端：`Tabs.tsx:92-107` 直接用 `<Dropdown>`（`:95` 只设了 max/min 宽）。
- 基线：`PrimalChamber.xaml:21-41` 是整块自定义 ComboBox 模板：`primal-btn-up/over/down` 底皮（`:25-28`）、右侧 `#8CE6BD` 三角（`:27`，Margin 0,0,14,0）、`MinHeight 32`、Popup 边框 `#6B8E72` / `MaxHeight 260` / `Padding 2`（`:33-35`）、条目 `:10-19`（`#111C17`/`#192921`、选中 `#2A4633`+金边 `#E8C27A`、高亮 `#254032`+白字）。
- 应该是什么：下拉钮、弹层、条目三处按该模板画（至少套 `primal-btn-*` 底皮 + 三角箭头）。

### M7 「原始种群」筛选钮自加 1px 边框，且没走 `primal-btn` 皮肤
- 前端：`Roster.tsx:126-141` —— 裸 Fluent `Button appearance="transparent"` + `border:"1px solid #3e5e4b"; borderRadius:3`，没有 `SkinStack`，悬停无 `-over`。
- 基线：`PrimalChamber.xaml:157` `<Button Name="RosterFilter" MinHeight="22" Padding="7,2" FontSize="11" Content="全部"/>`，走 `:43-58` 的默认模板（`primal-btn-up/over/down` 九宫格；`:49` 的 Tint 1px 边是 **Transparent**、Opacity .35）。
- 应该是什么：用 `ChamberButton`（22 / 7,2 / 11），去掉自绘边。

### M8 `onlyUnlocked / onlySpare / autoSpin` 不跨进出保留
- 前端：`index.tsx:53-56` 三个都是 `useState`，卸载即回初值（`:42` 的 `visit` 也是每次挂载新生成）。
- 基线：`PrimalChamber.xaml.cs:23` 是实例字段；`:116-122` 的 `Enter()` 只重置 `tab/unitId/slotId/focusModel/gene/stage/layer/hoverKey/busy`，**不**碰这三个；`Facility.cs:93-106` 只 `new` 一次腔体，跨进出复用同一实例。
- 应该是什么：这三项应跨「离开腔体再回来」保留（tab 本来按源码回 organ，现在一致）。

---

## 轻微

### m1 科技页无 facility 帧时是自造文案
- 前端：`Market.tsx:61-68` —— 「科技页需要设施快照（facility 帧）。」
- 基线：`PrimalChamber.xaml.cs:820-822` `if (facility.ValueKind != JsonValueKind.Object) return;` —— Offers 保持空，**没有任何文字**。
- 应该是什么：帧未到时只留空面板。

### m2 检视器空态是自造文案
- 前端：`index.tsx:453-457` —— `state && unit ? <Genome/> : <Line>没有可改造的原始单位。/正在读取原始部队…</Line>`。
- 基线：`PrimalChamber.xaml.cs:394` `if (!Ready) return;`（`:403` 清空后不写任何内容），`:116-122` 只把「正在读取原始部队…」写进底栏（`:121`）。
- 应该是什么：检视器留空，加载提示只走底栏。

### m3 未就绪时画了源码没有的「—」占位
- 前端：`Mast.tsx:108`（`器官容量 —`）、`:118`（军费 `—`）、`index.tsx:340`（单位名 `—`）。
- 基线：`PrimalChamber.xaml:114/122/173` 的 TextBlock 初值都是空串，只有 `Apply`/`SetMarket` 才写（`xaml.cs:137/153`）。
- 应该是什么：未就绪时不画占位符（否则源码里不会出现的「—」会闪一下）。

### m4 动作/形态按钮的初始文案与源码不同
- 前端：`index.tsx:261`（clips 空 ⇒「无可切换动作」）、`:401`（恒为「形态 · 幼体」）。
- 基线：`PrimalChamber.xaml:186` 初值「动作 · 待机」，只有模型加载后 `SetClip` 在空列表时才改成「无可切换动作」（`xaml.cs:884`）；`:187` 初值「幼体」，`DrawEditor` 之后才成「形态 · 幼体」（`xaml.cs:516`）。
- 应该是什么：未加载前分别是「动作 · 待机」与「幼体」。

### m5 遮幅底图与首领印章没做「缺图不画」，缺图会露出占位框
- 前端：`Mast.tsx:85-94`、`:98` 无条件 `<AssetImage>`。
- 基线：`PrimalChamber.xaml.cs:90-95` 先 `File.Exists` 才设 `MastArt.Source`，印章走 `art(...)`（缺图即 `null`，图层为空）。
- 应该是什么：缺图时该层不画。现状 `AssetImage` 缺图会渲染 `#0B1C2E` 底 + 1px 边的占位块（`ui/AssetImage.tsx:36-50`），在 74px 遮幅里就是一块凭空出现的底板。

### m6 AutomationId 一个都没落
- 前端：本屏全部控件只有 `aria-label`（例如 `Tile.tsx:112`、`Roster.tsx:52`），没有任何 id/testid。
- 基线：`PrimalChamber.xaml.cs:566`（首个器官格 `OrganSlot`）、`:780`（`Equip_<moduleId>`）、`:847`（`PrimalCapacity` / `PrimalOffer<n>`）。
- 应该是什么：对应元素补 `data-testid`（基线用 AutomationId 做自动化定位，是源码的一部分）。

### m7 注释把出处写成 `xaml:231`，实际在 BridgeWindow.xaml
- 前端：`index.tsx:250` —— 「xaml:231 是 Margin="0,54,0,0"」。`PrimalChamber.xaml` 只有 219 行，`Margin="0,54,0,0"` 在 `BridgeWindow.xaml:231`。
- 应该是什么：改成 `BridgeWindow.xaml:231`（本报告 S2 的判据就靠这一句，写错会让后来人找不到）。

### m8 格子容器从 `WrapPanel` 换成固定列 grid（**待确认**）
- 前端：`Genome.tsx:194` 器官 `repeat(auto-fill, 46px)`、`:327` 基因 `repeat(5, 46px)`。
- 基线：`PrimalChamber.xaml.cs:551`（器官）与 `:670`（基因）都是 `WrapPanel`，格子 46×46 + `Margin 0,1,4,2`（`:626`），宽度不够时**换行**。
- 应该是什么：同一格距（46+4=50）在常规宽度下等价，但极窄窗（编辑器可用宽 < 292）基因条会横向溢出而不是换行。**待确认**：750-900 区间实测是否溢出。

---

## 缺失项清单

1. **顶部 54px 命令条与底部 51px RaceDock 在这条路由上都不存在，进化腔没有返回路径。** 前端：`App.tsx:92` 直接把 `primal` 挂成一条独立路由，`index.tsx` 全文没有 `Hud`/`RaceDock`；`shell/frameRoutes.ts:72-75` 对 `primal` 帧只返回 `overlay:"primal"`（不导航）。基线：`BridgeWindow.xaml:54`（菜单/日志/设置…）+ `:466-470`（星图/商店/军备库/设施…）在腔体期间常显（`:156` 的 Route 一直 Visible），`Facility.cs:91-115` 只叠 PrimalStage，不撤这两条。**归属待确认**：`PORT-CONTRACT §8.5` 说 Hud 由 route 屏提供并「被其他屏复用」，而 facility/mengsk 也都没挂 —— 与 `18-mengsk.md` 严重 2 是同一处骨架缺口；若裁定归壳层，本屏只需让出 54px（S2）。
2. **预览宿主的安全/交互约束未移植。** 基线 `PrimalPreview.cs:54-55` 关右键菜单、缩放、DevTools、浏览器快捷键，`:56-77` 资源白名单 + `NavigationStarting` 取消 + `NewWindowRequested` 拦截、`:49` 设 `DefaultBackgroundColor(13,29,32)`；前端 iframe 只有背景色（`Preview.tsx:153`），场景里可右键、可被页面导航走。应该是什么：至少 `sandbox` + 拦 `contextmenu`，或由壳统一处理。
3. **拖拽阈值未实现。** 基线 `PrimalChamber.xaml.cs:335-341` 用 `SystemParameters.MinimumHorizontalDragDistance/MinimumVerticalDragDistance` 判起拖；前端 `Tile.tsx:80-85`、`Genome.tsx:557-562` 是 HTML5 `draggable`，鼠标一动就起拖 —— 在 46×46 格子上容易误拖。应该是什么：pointerdown 后位移超过阈值再起拖。
4. **预览载入失败文案与来源不同。** 基线 `PrimalPreview.cs:76` 是「模型页面未能载入：<WebErrorStatus>」、`:91`「模型预览无法打开：<ex>」；前端只有 `Preview.tsx:141` 自造的一句「3D 预览页面未随素材同步（…）」。
5. **没有 commander 前置校验，可被直接 URL 进入并永久停在加载态。** 前端 `index.tsx:85-91` 挂载即发 `primal_open`；基线由 `Facility.cs:206-210` 保证只有 `dehaka` 才开腔。协议 `session.py:494-495` 对非 dehaka 直接 `continue`（连错误帧都不发），于是 `/session/:run/primal` 直接打开时永远显示「正在读取原始部队…」。应该是什么：进屏前确认 `facility.commander === "dehaka"`，否则退回设施/星图。

---

## 已核对通过（记录结论，不计入问题）

- 四行栅格与内外边距：`xaml:99-100`（Auto/Auto/*/Auto + Margin 12,8,12,8）/ `:206`（底栏 0,7,0,0、Padding 8,5、#0F1B17/#395A47）↔ `index.tsx:273-274`、`:481-490`；遮幅 46/60/74 的取值、标题 19/24、印章 32/44 ↔ `xaml.cs:290-292` / `index.tsx:252-254`；三列 196 / 1.15* / 1.05*、<950 时 0.88*、<750 单栏 ↔ `xaml.cs:294-312`。
- 遮幅：底图 `UniformToFill .68` + 罩色 `Fill .78`、外框 #4C7358、底线 #D6AD60 .55、补给框 `#99101E17`/`#456E54`/Padding 10,4、条 136×4 `#7AE8B8`/`#23372C`、军费 `#991D1A0E`/`#9C8043` 14.5 #F8D88E、印章格 48/6/1.5 #88B68C/#122119 ↔ `Mast.tsx:11-62` / `xaml:103-133`。
- 三页签：13.5 SemiBold Padding 15,6、底皮 up/selected/over/btn-down、选中前景 #FFF4D4、悬停白 ↔ `Tabs.tsx:11-47` / `xaml:76-90`；窄窗「查看模型/返回装配」只在 `compact && !market` 出现 ↔ `xaml.cs:298-300`。
- 标本腔抬头（18.5 Bold #FFF2CE、形态标签 12 #98C0A8 Margin 10,4,0,0、状态徽章 11.5 + #162820 + 未解锁金边 #8C723E）、爪形框、工具条内边距 10,2,10,8 ↔ `index.tsx:339-409` / `xaml:168-189`。
- 器官槽：分组「体内/体外」（36 宽、Margin 0,14,0,0、Jade/Accent）、46×46 格 + 图 Margin 5 + 底部 3px 品质条 + 空槽「+」18、悬停/选中/已装/空四态优先级 ↔ `Genome.tsx:177-234`、`Tile.tsx:11-34` / `xaml.cs:537-641`；详情卡 3px 左边条 + 「卸下」28 高 ↔ `Genome.tsx:236-270` / `:577-599`。
- 基因页：每表达固定 5 格 + 标签 46 宽 + `n/5`、空位选中规则（`n === indices.length`）、拖拽四分支（move/replace/append/remove）、工具条前移/后移/转为/卸下、两枚「序列注入」+ 选中前景 Accent、`核心基因 · 固有` 分支 ↔ `Genome.tsx:294-449` / `xaml.cs:643-731`。
- 模块卡：左侧 3px 品质条（3,5,0,5）、34 图标 + 9 间距、品质/库存药丸 11.5、容量/矿/气三枚 CostPill（14 图标 + 4 间距 + 10 右距 + 12 字）、库存 0 时整卡 .62、装配 28 高、`替换所选` 只在有选中基因时出、显性取 `half` 其余取 `description` ↔ `Genome.tsx:524-628` / `xaml.cs:733-818`；筛选头「全部 (n) / 仅有库存 (n)」→ `10.5`…（`:739` 文案格式）一致。
- 协议动作名与参数：`organ / swap / append / remove / expression / move / replace / discard / save` + `module/slot/index/target/targetSlot/expression` 与 `primal_chamber.py:27-76` 完全对得上；`primal_open/primal_close` 带 `visit`、`facility_buy` 带 `token` ↔ `session.py:487-513/541-548`；`running` 取自 facility 帧的 `running`（`session.py:546` 含 `battle_committed`），`time`/`credits`/`offers`/`services` 字段名与 `facility.py:98-143` 一致。
- 按钮/药丸/文本工厂：`Line`（Margin 0,1,0,2、默认 AliceBlue）、`PillBadge`（ARGB 40,80,140,105 ⇒ .157、6,1、11.5）、`CostPill`、`Heading`（14.5 Accent + 右侧 Jade 徽章）、品质色/品质名五档 ↔ `xaml.cs:59-77/159-189`；`PrimalPrimary` 禁用 .40 / 默认按钮 .42 ↔ `xaml:43-74`；底栏四项（圆点 8、反馈、撤销、确认）与圆点四色（Quiet/Accent/Jade/#65D9FF）↔ `xaml:206-216` / `xaml.cs:128-131/325`。
- `PrimalSurface.cs`（SDL HwndHost）在基线里没有任何实例化点，属于死代码，无需移植（`grep PrimalSurface` 只命中定义本身）。
