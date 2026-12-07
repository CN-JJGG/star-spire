# 蒙斯克区域（mengsk）源码一致性审计 — 只读审计员 #18

范围：`apps/web/src/screens/mengsk/{index.tsx, parts.tsx, Fiscal.tsx, Policy.tsx}`（208 / 347 / 256 / 401 行），以及它们在行为上依赖的 `shell/{frameRoutes.ts, useScreenNav.ts, panels.ts, dock.tsx}`、`screens/route/Hud.tsx`、`ui/{tabs.tsx, overlay.tsx, Skin.tsx}`（只在与本区耦合处引用）。
基线（唯一权威）：`../基线源代码/Desktop/MengskStatecraft.cs`（781 行）、`BridgeWindow.xaml`（231-261 面板与横幅、466-470 底部 RaceDock）、`BridgeWindow.xaml.cs`（30-40 全局音效分发、51-124 帧分发）、`RouteHud.cs`、`CommandDeck.cs`、`Facility.cs`（117-162 / 42-87 共用控件）。
协议：`../基线源代码/Archipelago/session.py`（396、484-486、514-540）、`../基线源代码/Backend/slay_mengsk_statecraft.py`（880-935、1547-1711）。
本报告只读，未改动任何源码。行号为当前工作树（2026-12-07）实测。

## 结论

两页的**卡片级数值移植是准的**（94/82/66 三层高度、五段稳定度条、九档条配色、226×172 槽位、238×196 政策卡、480×420 替换浮窗、四条滑条、待办角标都逐值对得上），但**壳与路由全错位**：面板被做成独立整屏，基线那条 54px 命令条与 51px RaceDock 只剩两枚不导航的假钮；页签是本地 state 而非由 `mengsk_fiscal`/`mengsk_policy` 帧驱动，从星图点「帝国政策」会落到财政页；帧 → 面板的显隐状态机（`applyPanels`/`panelBox`）只被测试引用，从未挂到界面。**不合格。**

计数：**严重 3 条 · 中等 12 条 · 轻微 6 条 · 缺失项 9 条**。

> 与前一份 `docs/parity/facility-mengsk-primal.md` 的关系：该文 M1（94 当成横幅自身高度）、M5（页签固定高 34）、M6（卸下用下标）三条在本次工作树里 M1/M5 已修（横幅现为 82/100%，页签为 `minHeight 30`），M6 仍在（本报告 M3）。其余条目本报告不复述，只补它漏掉的**壳、路由、帧驱动、音效、滚动复位**这一层。

---

## 严重（行为与基线不符 / 功能缺失 / 会静默出错）

1. **页签与页面内容不由帧驱动：从星图点「帝国政策」，落地看到的是「帝国财政」**
   前端 `screens/mengsk/index.tsx:110`（`const [tab, setTab] = useState<Tab>("fiscal")`）、`:118`（`snap = tab === "policy" ? policyFrame ?? fiscalFrame : fiscalFrame ?? policyFrame`）、`:163-168`（按 `tab` 选 `<Policy>` / `<Fiscal>`）、`:113-116`（**挂载即** `send({action:"mengsk_fiscal"})`）
   ↔ 基线 `BridgeWindow.xaml.cs:103-104`（`case "mengsk_fiscal": ShowMengskFiscal(...)`、`case "mengsk_policy": ShowMengskPolicy(...)`：**帧决定画哪页**）、`MengskStatecraft.cs:110-116` 与 `:408-413`（两个 Show 各自重头画 `FacilityContent`）、`RouteHud.cs:19-22`（点钮只发动作，页面由回来的帧决定）。
   **应该是**：删掉本地 `tab` 的页面语义，改为「最后到达的 mengsk 帧决定当前页」；或至少让 `mengsk_policy` 帧到达时把 `tab` 切成 policy。现状具体后果：星图底部 `帝国政策` 先发 `mengsk_policy` 再 `navigate("/session/<run>/mengsk")`（`route/Hud.tsx:414-418`），新挂载的屏 `tab` 初值 fiscal 且立刻又发一次 `mengsk_fiscal`，于是用户点「帝国政策」看到的是财政页；在屏内点底部两枚钮才是唯一能切对的地方。

2. **底部 RaceDock 被换成两枚「不导航」的假钮，且屏内没有 54px 命令条 —— 返回星图的路没了**
   前端 `screens/mengsk/index.tsx:176-205`（自绘 `dock`：只有 `帝国财政`/`帝国政策` 两枚 `RouteDestination`，`onClick` 只 `setTab` + `send`，**没有 navigate`）、`:74-87`（`height 51px`、`maxWidth 832`、无 `justifyContent:center`）
   ↔ 基线 `BridgeWindow.xaml:466-470`（`RaceDock` Height=51，`UniformGrid Rows=1` 里六枚：`NavMap 星图` / `NavShop 商店` / `NavArsenal 军备库` / `NavFacility 帝国指挥所` / `NavMengskFiscal` / `NavMengskPolicy`）、`RouteHud.cs:13-24`（`DockSelection` 维护 lit/idle 与 DockHover）、`:56-64`（`NavFacility.Content = FacilityTitle(cmdId)`，蒙斯克为「帝国指挥所」；`RaceDockInner.MaxWidth = isMengsk ? 1080 : 832`）、`BridgeWindow.xaml:52-87`（54px 命令条是 `Route` 的第一个子元素，`FacilityPanel` 用 `Margin="0,54,0,0"` 只是**让位**，不是不画）。
   **应该是**：蒙斯克面板挂在 `Route` 之上，顶部保留 54px 命令条，底部保留完整六钮 RaceDock（1080 宽、六等分、星图钮发 refresh 回星图）；屏内不要复制一条残缺 dock。现状玩家进入 `/session/<run>/mengsk` 后，只能靠后端恰好在 `刷新/待办` 时回一帧 `route` 才被 `useScreenNav` 带走（`index.tsx:182` 的待办按钮），否则无法回星图/商店/军备库/设施。

3. **帧 → 面板的显隐映射从未接线：`mengsk_fiscal`/`mengsk_policy` 帧不会打开任何东西**
   前端 `shell/frameRoutes.ts:68-71`（两个帧都返回 `{...stay, overlay:"facility"}`，而 `useScreenNav.ts:35-40` 只取 `.screen`，`stay` 意味着**不跳转**）、`shell/panels.ts:43-74`（`applyPanels` 里 `:67-70` 正确写了 bag/market/facility 的互斥，但全仓消费点只有 `__tests__/shell.test.ts`）、`shell/dock.tsx:39-43`（`JourneyDock` 同样无人挂载）
   ↔ 基线 `BridgeWindow.xaml.cs:69`（`route` 帧关 FacilityPanel）、`:103-104`（两个 mengsk 帧打开 FacilityPanel 内容）、`MengskStatecraft.cs:40-47`（`SetupMengskHeader`：关 PrimalStage/BagPanel/Market → `FacilityPanel.Visibility = Visible` → `DockSelection(activeNav)`；`FacilityScroll.ScrollToTop()`；新开时才 `CommandDeck.Reveal`）。
   **应该是**：这两个帧走同一套面板状态机（打开 facility 面板、关兄弟面板、更新 dock 选中、滚到顶），面板挂在 `Route` 上而不是切一条路由。现状 `panelBox`/`applyPanels`/`routeFrame().overlay` 是死代码，行为和测试断言已经脱钩（`shell.test.ts:81-83` 仍然"通过"，但界面不消费）。

---

## 中等

### M1 政策库分类页签选中态没换成 `SettingsTabSelected`，前景色与行高都不对
- 前端：`screens/mengsk/Policy.tsx:295-308` —— 用 `<SettingsTab active={filter===tab}>`（`ui/tabs.tsx:25-37`），`active` 只把底皮换成 `row-selected`，文字色仍取 `--ss-settings-fg`（#C9E2F3）；`:300` 的 `minHeight 30` 又被 `tabs.tsx:12` 的 `alignSelf:"stretch"` 抵消（flex 行里会被拉到最高一枚）。
- 基线：`MengskStatecraft.cs:609-614` —— 按 `mengskPolicyFilter == fTab` 取 `SettingsTabSelected` / `SettingsTab` 两个**不同 Style**；`BridgeWindow.xaml:42` 只有 `MinHeight 30`、无 Height，`:43` 的 Selected 版把 `Foreground` 设为 **#F1FAFF**。
- 应该是：选中项走 `SettingsTabSelected`（前景 #F1FAFF），并且不要让 `alignSelf stretch` 改写 30px 行高。

### M2 点击/悬停音效的 cue 全部错配，卡片悬停干脆没有声
- 前端：`mengsk/parts.tsx:247`（`onClickCapture={() => deck.click("Upgrade")}` —— **所有** `FactionButton` 都播 Upgrade）、`:132-145`（`FacilityFrame` 悬停只换皮肤，**无 `deck.click("Hover")`**）、`Fiscal.tsx:240`（九档分段钮播 `Navigation`）、`Policy.tsx:302`（分类页签播 `Navigation`）。
- 基线：`BridgeWindow.xaml.cs:30-37` —— 全窗口 `Button.Click` 统一分发：`Landing`/`RaceDock` 内 → `ClickCue.Navigation`，`Chart`/`DraftCards` 内 → `CommandCard`，**其余一律 `Push`**（蒙斯克面板内的所有钮都落在这一支）；`:38-40` —— 任何启用 Button 的 `MouseEnter` → `ClickCue.Hover`；`Facility.cs:146` —— `FacilityFrame` 悬停额外 `deck.Click(ClickCue.Hover)`。
- 应该是：蒙斯克面板内按钮统一 `Push`（本机缺 `push` 音源时静默，正是基线的现象），卡片悬停补 `Hover`；不要给分段钮/页签安 `Navigation`，也不要把 `Upgrade` 挂在所有阵营按钮上（那是 `Facility.cs:455/524` 购买与加点的专属 cue）。

### M3 「已装配 · 点击卸下」按数组下标卸载，基线发的是槽位的 `index` 字段
- 前端：`Policy.tsx:343-347` —— `slots.findIndex(...)` 得到 `eqSlot` 后 `unslot(send, eqSlot)`；同一文件 `:357-361` 的「装入 N号」用的是 `target`（`compatibleSlots` 里的 **index 值**）。两种口径混用。
- 基线：`MengskStatecraft.cs:657-670` —— 扫到匹配卡后取 `sEl.GetProperty("index")` 作为 `targetUnslot`，`Send(mengsk_slot, slot = targetUnslot)`；`:538` 的槽位卡卸下同样用 `sIdx`（来自 `slotEl.index`）。
- 应该是：发 `slot = num(slot,"index")`。**待确认**：若后端恒有 `slots[i].index === i`（`slay_mengsk_statecraft.py:1637-1643` 目前确实按 `enumerate` 生成），暂时无实害；但协议字段存在就应按字段发。

### M4 没有 `mengsk_policy` 帧时拿 `mengsk_fiscal` 帧顶替渲染政策页
- 前端：`index.tsx:118`（`policyFrame ?? fiscalFrame`）、`:163-168`。
- 基线：`MengskStatecraft.cs:408-420` —— `ShowMengskPolicy` 只读 `mengsk_policy` 帧；帧没到就什么都不画（面板仍是上一次的内容或关闭状态）。
- 应该是：政策帧未到就保持加载/空态，不要把另一页的快照塞进来。**待确认**：后端两帧都发同一份 `ui_snapshot()`（`slay_mengsk_statecraft.py:1670-1711`），字段同构，所以现值"看起来能画"；但 `running` 与 `pendingCount` 属于**那一帧**的快照，混用会让锁定态与角标滞后一帧。

### M5 切页不复位滚动，也不做 `ScrollToTop`
- 前端：`index.tsx:159-174` —— `body > scroll` 常驻，切 `tab` 只换子节点，滚动位置保留。
- 基线：`MengskStatecraft.cs:43`（`FacilityScroll.ScrollToTop()`，条件是不在可见或换了 dock 项）、`:67`（每次 `SetupMengskHeader` 都 `FacilityContent.Children.Clear()` 重画）。
- 应该是：换页（以及每次收到新的 mengsk 帧）把滚动条归零，否则从长政策库切回财政页会停在半空。

### M6 缺 `CommandDeck.Reveal` 的 220ms 淡入
- 前端：`index.tsx:125`（根节点直接渲染，无任何出现动画）；全仓 `mengsk/` 与 `facility/` 目录无 `requestAnimationFrame`/`transition`（已 grep）。
- 基线：`MengskStatecraft.cs:44-45`（`if (AnimateMenu && FacilityPanel.Visibility != Visible) CommandDeck.Reveal(FacilityPanel)` → `CommandDeck.cs:163-168`：`DoubleAnimation(0→1, 220ms)`，且受 `SystemParameters.ClientAreaAnimation` 开关）。
- 应该是：面板首次出现时做一次 0→1 的 220ms 淡入；切页不重播。现状面板"硬切"出现（这条与"迁移与重排动画"同源，基线里蒙斯克屏**只有**这一个出现动画，卡片重排没有动画）。

### M7 屏内 dock 宽 832 且靠左，蒙斯克应为 1080 并居中
- 前端：`index.tsx:77`（`maxWidth:"832px"`）、`:75`（`dock` 无 `justifyContent`，`dockInner` 用 `margin:"4px 18px"`，达到 maxWidth 后靠左）。
- 基线：`RouteHud.cs:59`（`RaceDockInner.MaxWidth = isMengsk ? 1080 : 832`）、`BridgeWindow.xaml:467`（`RaceDockInner` `HorizontalAlignment="Stretch"` + `MaxWidth` ⇒ 超出上限后在 Grid 里居中）。对照 `route/Hud.tsx:121-122` 的 `dock` 有 `justifyContent:"center"`。
- 应该是：蒙斯克 1080；`dock` 加 `justifyContent:center`（或在 `dockInner` 上 `margin-inline:auto`）。

### M8 `ItemIcon` 的内图小 6px：`size-9` 顶替了基线的 `size-3`
- 前端：`mengsk/parts.tsx:191-209` —— 外框 `width/height = size`、`border: 1.5px`、`margin: 3px`（这几项对），但内图 `<AssetImage width={size-9} height={size-9}>`（`:207`）。
- 基线：`Market.cs:123-124` —— `Border{Width=size, Height=size, BorderThickness=1.5, Margin=3}`，`Child = new Image{Stretch=Uniform}` **不给尺寸**，图片可占内容区 `size-3`。
- 应该是：内图 `size-3`。现状 38/42/58 的图标分别只有 29/33/49，整张卡的行高也随之少 6px（全局 `box-sizing:border-box`，`base.css:2-6`）。

### M9 横幅立绘用非等比 `fill` 铺满，基线是「先按 ShopBust 裁剪、再 UniformToFill 进 76×76」
- 前端：`index.tsx:95-96`（`bustWidth = 76/(right-left)`、`bustHeight = 76/(bottom-top)`）、`:129-138`（`fit="fill"` + 负偏移）。
- 基线：`MengskStatecraft.cs:48` → `Market.cs:134-145`（`ShopBust`：按 `.31,.12,.70,.58` 裁出 `CroppedBitmap`，解码宽 1024）→ `BridgeWindow.xaml:238`（`Image Stretch="UniformToFill" VerticalAlignment="Top"`）。
- 应该是：裁出的区域**等比**铺满 76×76 并裁掉溢出（`object-fit: cover` + 裁剪平移），而不是横向/纵向各自拉满。**待确认**：若 `assets/commanders/mengsk.png` 原图是正方（`sync-assets.py:116-133` 只是把 `mengsk_icon.png` 复制成 `mengsk.png`，图集里的 icon 多为方形），则 baseline 还会纵向再裁一刀，取景与现状差约 18%。

### M10 「帝国政策 (n)」角标取的是快照字段，基线取 route 帧的 `mengskPending`
- 前端：`index.tsx:119`（`pending = num(snap,"pendingCount")`）、`:200`（屏内 dock 用它拼文案）。
- 基线：`RouteHud.cs:60-61` —— dock 上的角标固定读 **route 帧** `mengskPending`（`session.py:396` 由 `ui_snapshot()["pendingCount"]` 喂入）；而面板里的待办按钮读 mengsk 帧 `pendingCount`（`MengskStatecraft.cs:418/436`）。
- 应该是：dock 文案用 `RouteFrame.mengskPending`（`route/Hud.tsx:377/417` 的做法），面板内的按钮才用快照。现状两者混在同一个 `snap` 上，角标会随"当前可见的是哪一页/哪一帧"漂移。

### M11 立绘/矿图/图标路径没走 `pub()`，在 `/session/:run/mengsk` 下会被解析到深链目录
- 前端：`index.tsx:131`（`path="assets/commanders/mengsk.png"`）、`:148`（`theme/Blizzard/Factions/icon_minerals.png`）、`parts.tsx:207`（`assets/icons/${icon}`）；`ui/AssetImage.tsx:52` 直接 `src={path}`，没有 `pub()`（`ui/paths.ts:9-10` 就是为此存在的）。
- 基线：`Market.cs:136` / `Landing.cs:16-21` 都是 `Path.Combine(Assets, …)` 的绝对文件路径，不存在相对基准问题。
- 应该是：`pub(path)` 后再给 `img`。**待确认**：这是我这一区能看到的写法，但 `facility/`、`route/`、`shop/` 等全仓 `AssetImage` 调用点（grep 到 30+ 处）都同样传裸相对路径，且构建产物 `dist/index.html` 没有 `<base>` —— 如果线上图片显示正常，说明宿主另做了 URL 兜底（未在 `server/slay_web/app.py:172-183` 里看到）；否则这是**跨区**缺陷，蒙斯克屏的头像与军费图标同样 404。

### M12 替换浮窗的「取消」用了阵营按钮皮肤，基线是默认 `ActionButton`
- 前端：`Policy.tsx:126-130` —— `<FactionButton skinUp="up" skinOver="over">取消</FactionButton>`（`mengsk/parts.tsx:214-271` 会给它 `minHeight 31 / padding 4,10 / 字重 600 / AliceBlue`）。
- 基线：`MengskStatecraft.cs:775` —— `ActionButton("取消")` → `OptionsDialog.cs:14-16`：`Height 34`、`Padding 12,3`、`Margin 3`，走 `BridgeWindow.xaml:11-15` 的默认按钮模板（字重 Normal、前景 #E6F5FF、禁用 #8999A4）。
- 应该是：用 `DefaultAction`（`ui/faction.tsx:66-75`，尺寸 34 / 12,3 / 前景令牌），不要复用阵营按钮。

---

## 轻微

1. **挂载即发 `mengsk_fiscal`，并自造了一句空态文案**
   前端 `index.tsx:113-116`（`send({action:"mengsk_fiscal"})` on mount）、`:170`（`正在读取帝国政务…`）
   ↔ 基线 `MengskStatecraft.cs:13-14`（只有点 `NavMengskFiscal`/`NavMengskPolicy` 才发）；帧到达前面板保持 `Collapsed`（`BridgeWindow.xaml:231`），源码里没有这句文案。
   应该是：由导航动作发帧；未收到帧时不画面板（或复用全局的连接态文案）。

2. **`unslot` 的类型断言与注释已过时**
   前端 `Policy.tsx:35-40` —— 注释称「协议类型 `MengskSlot.policy` 目前写成 string，故此处绕过类型；已报 lead 放宽」，但 `protocol/actions.ts:98-103` 已经写成 `string | null`。`:40` 的 `as unknown as Action` 可以去掉。
   应该是：直接 `send({ action:"mengsk_slot", slot, policy: null })`。

3. **禁用态的分段钮悬停不转白边**
   前端 `mengsk/parts.tsx:335`（`border: ${…} solid ${hover && !disabled ? "#FFFFFF" : border}`）
   ↔ 基线 `MengskStatecraft.cs:363-368` —— `IsMouseOver` 的 Setter 与 `IsEnabled=False` 的 Opacity 触发**同时**生效，禁用时悬停仍转白边（只是整体 0.45）。
   应该是：`hover ? "#FFFFFF" : border`，禁用只加透明度。

4. **稳定度指针在 0 处的位置**
   前端 `Fiscal.tsx:111`（`pinAt = clamp(0..100)`）、`:119`（`left: ${pinAt}%` + `translateX(-100%)`）
   ↔ 基线 `MengskStatecraft.cs:179-190` —— 两列星宽 `max(0.5, stability)` / `max(0.5, 100-stability)`，stability=0 时指针右缘在 `0.5/100.5 ≈ 0.5%`；stability>100 时列宽仍是正数（不夹取）。
   应该是：`left = clamp/normalize 到 0.5/100.5 的口径`（极端值，实际影响 ~0.5% 宽度）。

5. **阵营按钮缺少基线的内容内缩与悬停白字**
   前端 `mengsk/parts.tsx:252-265` —— `padding:"4px 10px"`、`color:"#F0F8FF"` 固定、无 `:hover` 换色
   ↔ 基线 `Facility.cs:52`（`ContentPresenter Margin 8,3`）、`:59`（`overTrigger` 把 `Foreground` 设 `Brushes.White`）、`:82`（`Padding 10,4`）。
   应该是：内容再让 8,3，悬停文字转白。现状文字偏左上一点点，悬停只换底皮。

6. **账本左标签没有 `nowrap`**
   前端 `Fiscal.tsx:33`（`label: { fontSize:"13.2px", color:C.gainsboro }`，无 `whiteSpace`）
   ↔ 基线 `MengskStatecraft.cs:90-95`（`TextBlock` 默认 `NoWrap`，长标签只在右侧挤压）。
   应该是：`whiteSpace:"nowrap"`（否则窄窗下「帝国冲锋队预算」会折行，行高与基线不同）。

---

## 缺失项清单

1. **54px Route 命令条**（`BridgeWindow.xaml:52-87`）在蒙斯克屏内完全不渲染 —— 前端只有 `top: var(--ss-panel-offset)` 让出的空白（`index.tsx:28`），没有 `<Hud>`（对照 `screens/route/index.tsx:71-85`）。
2. **完整 RaceDock 的其余四钮**：`星图`/`商店`/`军备库`/`帝国指挥所`（`BridgeWindow.xaml:470`、`RouteHud.cs:56-58`）以及 `DockSelection` 的选中态维护（`RouteHud.cs:13-24`）。
3. **面板与兄弟面板的互斥显隐**：`PrimalStage`/`BagPanel`/`Market` 关闭 + `FacilityPanel` 打开（`MengskStatecraft.cs:40-47`）；前端状态机 `shell/panels.ts:43-74` 是死代码。
4. **`FacilityScroll.ScrollToTop()`**（`MengskStatecraft.cs:43`）。
5. **`CommandDeck.Reveal` 的 220ms 淡入**（`MengskStatecraft.cs:44-45` → `CommandDeck.cs:163-168`）。
6. **`FacilityFrame` 的悬停音效 `ClickCue.Hover`**（`Facility.cs:146`）。
7. **帧驱动页签**：`mengsk_fiscal`/`mengsk_policy` 各自决定 `FacilityContent` 画哪页（`BridgeWindow.xaml.cs:103-104`）。
8. **战斗锁的音频联动 `deck.SetBattle(running)`**（`BridgeWindow.xaml.cs:79`；前端 `shell/status.ts:55-59` 的 `nextBattleLock` 只被测试引用，`audio/deck.ts:173` 的 `setBattle` 全仓无业务调用）。面板里的禁用态本身是对的（`Fiscal.tsx:237`、`Policy.tsx:259/346`），缺的是 BGM/音效随战斗静音这一层。
9. **面板在帧未到/离开时不留残影的处理**：基线在 `route` 帧与 `finally` 里强制 `FacilityPanel = Collapsed`（`BridgeWindow.xaml.cs:69`、`:121`）；前端离开 `/mengsk` 靠路由卸载，但 `useLatest` 里的旧帧仍保留，再次进入会先闪一帧旧数据（`index.tsx:108-109`、`:163`）。

---

## 已核对通过（记录结论，不计入问题）

- **94 / 82 / 66 三层高度**：`index.tsx:37` 横幅 `height 82` + `margin 8 12 4`（=94）、`:39` `bannerDock` `margin 8 16 8 12` + `height 100%`（内行 66）、76 的头像被外层 `overflow:hidden` 上下各切 5 ↔ `BridgeWindow.xaml:232`（`RowDefinition Height="94"`）、`:234`（`Margin 12,8,12,4`）、`:236`（`Margin 12,8,16,8`）、`:237-239`（76×76 + `ClipToBounds`）。前一份审计的 M1 已修。
- **面板底色**：`#220F10 → #080F18` 纵向渐变 ↔ `MengskStatecraft.cs:53-56` 的 `LinearGradientBrush(...,90)`（WPF 90° = 自上而下）。
- **横幅皮肤**：`dominion-panel` 同时铺在横幅与内容区 ↔ `:52`（`FacilityLeftSkin.State = FacilityRightSkin.State = "dominion-panel"`）；色值表实存（`基线源代码/Desktop/Theme/Blizzard/Factions/dominion-panel.png`）。
- **强调色与钱包**：`#F28068`（`parts.tsx:29` ↔ `MengskStatecraft.cs:38`）；`可用军费 / {credits} 军费（底线 {floor}）`、负值 `#FF8A7E`、正值 `#F6D78F`（`index.tsx:147-155` ↔ `BridgeWindow.xaml:240-247` + `MengskStatecraft.cs:58-63`）。
- **五段稳定度条**：列宽 `20/20/25/20/15`、1px 缝、`opacity .72`、五色 #B93E3E/#C4843A/#487698/#60A854/#40C484、内条 10 居 18 高框、指针 6×18 白 + 1px 黑 + r2（`Fiscal.tsx:107-121` ↔ `MengskStatecraft.cs:151-191`）。
- **九档预算条**：9 档、首格外 `margin-left 2`、`height 32`、选中 2px 边、5 档中性（青）、<5 红 `#9C4836`/>5 黄 `#B07A2A`、禁用 `.45`（`parts.tsx:289-346` + `Fiscal.tsx:231-244` ↔ `MengskStatecraft.cs:329-379`）。
- **账本**：四项固定 + `govPolDelta != 0` 才出「政体与法案固定补贴」+ 利息带备注 + 1px 分隔 + 净收支高亮 15.5 粗，`{+0;-0;0}` 的零值写法（`Fiscal.tsx:73-105/160-176` ↔ `MengskStatecraft.cs:71-108/203-224`）。
- **批示与历史**：`#F5DA92 / 12.8`（battles>0 才带「剩余 N 场战斗」）、历史 `LightSteelBlue / 12.2` 取前 6（`Fiscal.tsx:179-203` ↔ `MengskStatecraft.cs:227-263`）。
- **政体横幅**：金条、58 图标、`第 N 阶层` 标题、`开放 N 个政策卡槽（…）` 徽章、待办按钮条件 `pendingCount > 0 && !running` 与 `refresh`（`Policy.tsx:159-188` ↔ `MengskStatecraft.cs:425-476`）。
- **顶部支援条**：`(N / 4)` 标题、橙色、376 宽卡 / chip `maxWidth 360` / 38 图标（`Policy.tsx:190-215` ↔ `MengskStatecraft.cs:479-496`）。
- **槽位板**：226×172、头栏 1.5px 下边 + `rgba(16,30,44,.235)`、卸下/筛选钮 `minHeight 26`、空槽三种文案、通配/军事槽的筛选目标映射（`Policy.tsx:42-44/228-281` ↔ `MengskStatecraft.cs:514-596/566-592`）。
- **政策卡**：238×196、14 粗、11.5 元信息两段色、12.4 描述行高 18.2、已装配金条 + `#FFE498`、空槽优先（先专用后通配）、三条按钮分支与 `当前政体无匹配槽` 禁用（`Policy.tsx:331-397` ↔ `MengskStatecraft.cs:639-751`）。
- **分类筛选语义**：`军事槽` 含 `顶部支援`、其余按 `slotName` 等值、空结果两种文案（`Policy.tsx:312-327` ↔ `MengskStatecraft.cs:619-637`）。
- **替换浮窗**：`装入《X》`、480×420、18 margin、逐兼容槽「替换 N号X（当前：…）」、按钮 36 高、取消在最后（`Policy.tsx:78-133` ↔ `MengskStatecraft.cs:755-780`）。
- **两栏比例**：`3.8fr / 12px / 6.2fr`、`Margin 0,4,0,4`（`parts.tsx:149-175` + `Fiscal.tsx:255` ↔ `MengskStatecraft.cs:405` + `Facility.cs:151-162`）。
- **共用件**：`SectionHeader`（17.5 / 2,6,2,8 / 标签 11.5 + ARGB40,200,220,255 + r3）、`FacilityFrame`（margin 4 / 3px 条 4,6,0,6 / padding 14|12,10）、`rankColor` 表、`hexColor` 只认 6 位（`parts.tsx:45-175` ↔ `Facility.cs:117-149`、`Market.cs:75-76`、`MengskStatecraft.cs:16-34`）。
- **筛选状态跨页保留**：`index.tsx:111` 的 `filter` 提到屏级（等价 `MengskStatecraft.cs:11` 的 `mengskPolicyFilter` 实例字段），符合基线。
- **战斗锁的禁用面**：滑条 `disabled = running || !active`、卸下 `disabled = running`、装入/替换 `enabled = !running`、待办按钮隐藏（`Fiscal.tsx:237`、`Policy.tsx:181/259/346/360` ↔ `MengskStatecraft.cs:347/436/538/670/704/709`）。
- **协议**：`mengsk_fiscal/policy` 无参、`mengsk_slider {key, level}`、`mengsk_slot {slot, policy|null}`（`protocol/actions.ts:85-103` ↔ `session.py:514-540`）；卸下必须发 `null`（`slay_mengsk_statecraft.py:914` 的 `if not policy_id`）。

---

## 复核方法

逐文件通读前端 4 个文件（208/347/256/401 行）与基线 `MengskStatecraft.cs` 全 781 行、`BridgeWindow.xaml:8-52/226-261/466-471`、`BridgeWindow.xaml.cs:18-125`、`RouteHud.cs` 全 106 行、`CommandDeck.cs` 全 177 行、`Facility.cs:38-162`、`Market.cs:108-146`、`OptionsDialog.cs:8-33`、`OverlayPanel.cs` 全 80 行、`session.py:380-540`、`slay_mengsk_statecraft.py:876-940/1547-1711`；并交叉核对 `shell/{frameRoutes,useScreenNav,panels,dock}.ts|tsx`、`route/Hud.tsx`、`ui/{tabs,overlay,Skin,actions,faction,paths,AssetImage}.tsx`。未运行构建、未改源码。
