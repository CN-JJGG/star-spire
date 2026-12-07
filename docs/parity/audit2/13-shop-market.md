# 13 · 商店 / 军需市场屏（Market）1:1 审计

被审对象：`apps/web/src/screens/shop/index.tsx`、`apps/web/src/screens/shop/fit.ts`
基线：`../基线源代码/Desktop/Market.cs`、`BridgeWindow.xaml`（:171-230 / :466-470）、`BridgeWindow.xaml.cs`、`OptionsDialog.cs`、`Facility.cs`
协议：`../基线源代码/Archipelago/shop.py`、`session.py:582-589`
方法：逐行读源码对照，未启动 GUI、未跑构建；不确定处标「待确认」。

## 结论

公式与逐值尺寸（264/*、三段货架、卡 248·284、品质色名、金框、余额透支线、token 与 running）都对得上，但**商店屏没有底部的 RaceDock、也没有 54px 顶栏内容，进得来出不去**；此外器官卡多出一个基线没有的锁定钮、说明区盒宽取错一个基准、商品浮窗换成了通用 tooltip 皮肤。

数量：**严重 1 · 中等 8 · 轻微 8 · 缺失项 6**。

## 严重

### S1 商店屏没有 RaceDock（也没有顶栏）——屏内没有任何返回路径，内容区比基线高 51px

- 前端：`screens/shop/index.tsx:444-541` —— 整屏只有 `<div data-screen="shop"><PanelFrame><div class=grid>…`，没有导航条。
  `shell/dock.tsx:39-43` 有专门给「从星图跳过去的屏」补的 `JourneyDock`，但**全仓没有任何调用点**（grep `JourneyDock` 只命中定义处）；对照 `screens/route/index.tsx:97`、`screens/story/index.tsx:140` 各自挂 `<RaceDock>`，`screens/mengsk/index.tsx:74` 自建了一条副本。
- 基线：`BridgeWindow.xaml:466-470` —— RaceDock 是 `MainViews` 的第 2 行（Height 51、#0B141B、顶 1px #426279、MaxWidth 832），`Visibility` 绑 `Route.Visibility`；`Market`（xaml:171）是 Route 的**兄弟面板**（RowSpan=2 + Margin 0,54,0,0），所以商店屏下沿始终压着这条导航。
  `Market.cs:242` `if(opening)DockSelection(NavShop)` 点亮「商店」；`NavMap → Reload → Send(new{action="refresh"})`，route 帧回来后 `BridgeWindow.xaml.cs:69` 收起 Market。
- 应该是什么：商店屏底部渲染同一条 RaceDock（商店高亮、星图钮发 refresh 后换屏），面板盒 = 上 54 / 下 51。
- 现状两个连带后果：
  1. `ui/primitives.tsx:240` 的 PanelFrame 只让出 54（`shell/panels.ts:29-40` 的 `panelBox("market")` 也把 bottom 记成 0）→ 商店内容比基线**高 51px**。
  2. 基线那 54 是 Route 顶栏，Market 从 54 开始，所以顶栏是**可见的**；前端没有任何组件在 /shop 上画顶栏 → 顶部空 54px 白条。
  3. 屏内没有任何按钮能离开（只能靠浏览器后退）。

## 中等

### M1 器官卡多出一个基线没有的「锁定科技」按钮

- 前端：`index.tsx:222` `const tech = category==="technology" || category==="organ"` → `:267-277` 只要 `tech` 就渲染 lock_tech 钮（`:289` 的金框也同源）。
- 基线：`Market.cs:207-212` —— **只有** `if(offer.Category=="technology")` 才建 `LockFrame` 与 `Hold`；协议 `shop.py:102` `canLock = category == "technology" and name not in used`。
- 应该是什么：锁定钮/取消锁定只出现在科技卡；器官卡（dehaka 的「器官」货架，category=`organ`）只有购买钮。现状：每张器官卡多一条**恒禁用**（canLock 永远是 false）的 26px 按钮，把 248/284 的说明区又吃掉 26px。

### M2 FitTechCards 的宽度基准取成了 clientWidth（不含纵向滚动条），基线取 ScrollViewer.ActualWidth（含滚动条）

- 前端：`index.tsx:356` `fitTechWidth(shelf.clientWidth)`；`fit.ts:5-9`。
- 基线：`Market.cs:314-317` `double avail=Math.Max(200, TechShelf.ActualWidth-32)` —— WPF 的 ScrollViewer 把纵向滚动条放在自己的可视树里，`ActualWidth` **包含**滚动条；CSS 的 `clientWidth` **不含**。
- 应该是什么：两端取同一个盒宽。滚动条出现时前端 avail 少约 15–17px，`floor(avail/184)` 与 `floor(avail/cols)-9` 会在边界上掉一档（列数或卡宽跳变）。公式本身（`max(200,w-32)` / `clamp(floor(avail/184),2,5)` / `clamp(floor(avail/cols)-9,158,250)`）逐项正确。
- 待确认：基线那个 `-32` 是经验补偿，其中多少是滚动条无法从源码判定；需在两端同样「有滚动条」的状态下比一帧。

### M3 商品卡浮窗不是 ItemTip 那套皮肤，而且内外边距叠了两层

- 前端：`index.tsx:233` `<GameTooltip relationship="description" content={<ItemTipContent …/>}>`；`parts.tsx:136` 内层再写 `maxWidth 360 / padding 6px 8px`；`ui/primitives.tsx:178-233` 外层是 `tooltip-lobby` 皮肤 + padding 12/17 + maxWidth 390。
- 基线：`Market.cs:126-132` —— `new ToolTip{Background=#081823, Foreground=White, BorderBrush=RankColor(quality)}`，内容 `TextBlock{MaxWidth 360, Margin 8,6, LineHeight 20}`；**不走** xaml:3-10 的 GameTipStyle，没有 CommandSkin 外框。
- 应该是什么：一张按品质色描边、#081823 底、内边距 8,6 的浮窗；不要再套一层 tooltip 皮肤与 17,12（现在实际内边距是 8+17 / 6+12）。

### M4 军需官立绘没有按指挥官裁切

- 前端：`index.tsx:452-464` —— `fit="cover"` + `objectPosition:"top center"`。
- 基线：`Market.cs:134-146` `ShopBust` —— 读 1024 宽原图后按 id 取 `Int32Rect`：raynor (.10,.00,.91,.53)、kerrigan (.32,.15,.85,.62)、artanis (.16,.00,.80,.58)、mengsk (.31,.12,.70,.58)、stukov (.21,.05,.72,.56)、其他 (.0,.0,1.0,.64)；:136 文件不存在时返回 null（整个 ImageBrush 为空，不留框）。
- 应该是什么：先按上表比例裁切再 UniformToFill 到 215 高。

### M5 悬停 / 购买 / 失败三条音效缺失

- 前端：`index.tsx` 全文件没有 `deck`/`audio` 引用（对照 `screens/facility/parts.tsx:294`、`screens/home/index.tsx:252`、`screens/mengsk/parts.tsx:247` 都调了 `deck.click(...)`）。
- 基线：`Market.cs:201` 卡 MouseEnter → `deck.Click(ClickCue.Hover)`；`:159` buy → `deck.Click(ClickCue.Reward)`；`:162` 发送失败 → `deck.Click(ClickCue.Error)`。
- 应该是什么：卡 hover 触发 Hover，购买路径触发 Reward（失败补 Error）。

### M6 未收到帧时自造了一屏基线里不存在的占位文案

- 前端：`index.tsx:395-405` —— `<Caption>尚未收到商店数据。</Caption>`。
- 基线：`BridgeWindow.xaml:171` `Visibility="Collapsed"`；`Market.cs:307` 在整帧（含卡片）画完之后才 `Market.Visibility=Visible`；`Bag.cs:19` `OpenShop` 只 `Send(new{action="shop"})`，**不切屏**——帧到了才把面板盖上来。
- 应该是什么：未收到帧时保持上一屏，不渲染商店层；也不该出现基线没有的空屏文案。

### M7 移除/丢弃浮窗的两个按钮：皮肤与高度都不是基线的

- 前端：`index.tsx:324-325` —— `FactionButton prefix="terran"`（minHeight 31、terran 阵营皮、inline-flex 不撑满）。
- 基线：`Market.cs:178-185` 用 `ActionButton`（`OptionsDialog.cs:14`：Height 34、Padding 12,3、Margin 3、**不设 Style** → 走 xaml:11-15 的默认 Button 模板）；两者是 `StackPanel` 子项，默认水平拉伸 → 满宽。
- 应该是什么：`DefaultAction`（`ui/faction.tsx:66-75` 已有）+ 高 34，满宽。

### M8 立绘底部渐变少了 0.9 停靠点

- 前端：`index.tsx:74` `linear-gradient(to bottom, transparent, #ee07121c)`。
- 基线：`BridgeWindow.xaml:180` —— 第二个 `GradientStop Offset=".9"`。
- 应该是什么：`linear-gradient(to bottom, transparent 0, #ee07121c 90%)`（现在底部提前变暗）。

## 轻微

### L1 fit 缺 `width<=0` 早退，进屏会先按 158 兜一帧

- 前端：`index.tsx:354-360` —— `setShelf` 一挂上就 `fit()`；`fit.ts:6` `Math.max(200, 0-32)` 把 0 兜成 200 → cols 2 → 158。
- 基线：`Market.cs:314` `if(TechShelf==null||TechCards==null||TechShelf.ActualWidth<=0)return;`。
- 应该是什么：宽度 ≤0 时不写 state，等第一次有宽度再算。

### L2 器官说明区的 CatalogPan 内层不拉伸（待确认）

- 前端：`index.tsx:187-196`（organ 用 `CatalogPan` 包 `techScroll`）+ `ui/primitives.tsx:97-101`：ShelfScroll 的内层 `track` 是 `display:inline-flex; alignItems:center`。
- 基线：`Market.cs:228-233` —— ScrollViewer 的 Content 是 StackPanel，横向按卡宽 stretch。
- 待确认：收缩宽度的 flex 项里，器官逐行 12.8 的长描述是否仍按卡宽换行还是被裁；需要在浏览器里看一张超长描述（本审计不跑 GUI）。

### L3 `actions` 多了一个 paddingTop 8px

- 前端：`index.tsx:100` `actions: { marginTop:"auto", paddingTop:"8px" }`。
- 基线：`BridgeWindow.xaml:198-204` —— 按钮 StackPanel 只 Dock=Bottom，中间靠 `:204` 的空 `<Grid/>` 占位，没有上边距。

### L4 picker 的 `maxHeight 250 / overflowY auto` 是自造，且丢了 MinHeight 34

- 前端：`index.tsx:180`。
- 基线：`Market.cs:174` 的 ComboBox 只有 `MinHeight=34`，没有高度上限（下拉是弹层）。（ComboBox→Tile 的控件替换本身已在 `docs/parity/shop-inventory.md` 记为既定偏离，这里只记多出来的高度上限与缺失的 MinHeight。）

### L5 `.cardButton` 的 `padding: 0 4px` 与 FactionButton 的 `4px 10px` 同权重

- 前端：`index.tsx:165` 与 `ui/faction.tsx:15` 同一个类属性，靠 emotion 注入顺序决出胜负（`mergeClasses` 不改变优先级）。
- 基线：`Market.cs:205/210` 显式 `Padding=4,0`，覆盖 `Facility.cs:82` 的 `10,4`。
- 待确认：当前能覆盖；一旦样式注入顺序变化，卡内两钮的内边距会回到 10px。

### L6 商品卡 React key 用 `row.itemId`

- 前端：`index.tsx:432`。
- 基线：`Market.cs:147/278` 以整条 `Offer`（Id+Category+Name+Description+Group+Icon+Quality）为字典键。
- 待确认：正常商店数据 itemId 唯一，无实际影响；同 id 不同类（如开发者目录）会撞键。

### L7 没有 Reveal 的 220ms 淡入

- 前端：`index.tsx:354-361` 之外没有进场动画（对照 `screens/console/index.tsx:17`、`screens/saves/index.tsx:30` 都实现了）。
- 基线：`Market.cs:309` `if(opening){TechShelf.ScrollToTop(); if(AnimateMenu)CommandDeck.Reveal(Market);}`。

### L8 ItemIcon 的 3px 仍是 padding 而不是 margin（旧审计 M13，未修）

- 前端：`shop/parts.tsx:46-56/72-78` —— `padding:"3px"` + `width/height=size`，且 `styles/base.css` 是全局 `box-sizing:border-box`。
- 基线：`Market.cs:123-124` `Border{Width=size, Height=size, BorderThickness=1.5, Margin=Thickness(3)}`（Margin 在 Border 之外）。
- 影响：图标占位比源码小 6px，且少了外围 3px 呼吸位（商店卡、军备库、关联徽标都受影响）。属 ui 层公共件。

## 缺失项清单

| # | 缺什么 | 基线出处 | 前端现状 |
|---|---|---|---|
| 1 | 底部 RaceDock + 54px 顶栏（返回路径、「商店」高亮） | xaml:466-470、Market.cs:242、xaml.cs:69 | 无（`JourneyDock` 定义了但无人挂）——见 S1 |
| 2 | 卡 hover / 购买 / 失败的 ClickCue | Market.cs:159/162/201 | 无音频引用——见 M5 |
| 3 | ItemTip 的品质色描边 + #081823 浮窗 | Market.cs:126-132 | 通用 `tooltip-lobby`——见 M3 |
| 4 | ShopBust 的按 id 裁切 | Market.cs:134-146 | cover 铺图——见 M4 |
| 5 | 基线「未收到帧=不显示」的显隐语义 | xaml:171、Market.cs:307 | 自造占位屏——见 M6 |
| 6 | 进屏 220ms 淡入 | Market.cs:309 | 无——见 L7 |

已确认**没有**缺的功能（对着源码逐条核过，不计入问题）：
一次性 token（`row.token` / `refreshToken` / `option.token`，前端不自造）；`marketPending` 单发锁（`index.tsx:364-368` ↔ `Market.cs:157-163`，帧 `seq` 变化解锁 `index.tsx:348-350` ↔ `:240`）；running 战斗锁（四条禁用 + 卡内两钮，`index.tsx:426-428/480/485/492/508` ↔ `Market.cs:262-288`）；余额与透支线文案/配色（`index.tsx:470-472/227-228` ↔ `Market.cs:246-247/283`）；金框锁定只在 locked 时挂（`index.tsx:289` ↔ `Market.cs:289-290`）；三段货架分派与「本轮暂无商品」（`index.tsx:420-422/523-532` ↔ `Market.cs:292/305`）；dehaka 三处标题改写（`index.tsx:522/527/531` ↔ `Market.cs:255-257`）；`全商品商店` 的条件可见与 running 禁用（`index.tsx:488-503` ↔ `Market.cs:261-262`）。

## 已核对一致（逐值）

- 两栏：`gridTemplateColumns: 264px minmax(0,1fr)`（`index.tsx:48` ↔ xaml:172）；左 Margin 12,10,6,12（`:52` ↔ xaml:174）；右 Margin 4,10,12,12（`:105` ↔ xaml:209）；左右都是 `{faction}-panel` 皮肤（`:450/519` ↔ Market.cs:253；源码里 MarketRightSkin 挂在左栏、MarketLeftSkin 在右栏，取值相同无影响）。
- 左栏：立绘框 215 / 圆角 4 / #496F8A / #091520（`:56-65` ↔ xaml:177）；「军需官」12 #98C0D6 + 名字 20 Bold #F6FBFF + 底 8（`:79-81` ↔ xaml:181-183）；钱包 12 下距 / padding 12,8 / #B00A1926 / #758F6A / 图标 22 + 右 9 /「可用军费」12 #A8C7D9 / 余额 17 Bold（`:83-98` ↔ xaml:188-193）。
- 底部四钮：顺序 刷新/移除单位/全商品商店(条件)/丢弃物品、Height 38、Margin 0,0,0,6、末项 0、阵营皮（`:476-513` ↔ xaml:198-203 + Market.cs:254）；`primal` 退回 `terran`（`:32` ↔ `Market.cs:206/252`）。
- 商品卡：230×284 / 186×248 / 142×156、Margin 0,0,8,8、overflow hidden（`:126-133/230-231` ↔ `Market.cs:196`）；品质条 3px + 4,3,4,0 + r1（`:135` ↔ `:200`）；卡体 Margin 10,12,10,10（`:137` ↔ `:203`）；图标 50/34、标题 14/13 AliceBlue 600 居中、CardText Margin 3,2,3,2（`:142/244-245` ↔ `Market.cs:77-78/214-216`）；品质行 11.5 居中、说明 12.8 LightSteelBlue、器官逐行 LineHeight 18 + Margin 3、`Split('\n',RemoveEmptyEntries)+Trim`（`:158/160/162/253-259` ↔ `Market.cs:220-227`）；购买钮 MinHeight 30/27 + Margin 0,3,0,0 + Padding 4,0（`:165/281` ↔ `:205`）；锁定钮 MinHeight 26 + Margin 0,4,0,0（`:271` ↔ `:210`）；非科技卡标题区垂直居中（`:140` ↔ `:213` + DockPanel LastChildFill）。
- FitTechCards：`avail=max(200,w-32)`、`cols=clamp(floor(avail/184),2,5)`、`w=clamp(floor(avail/cols)-9,158,250)`（`fit.ts:5-9` ↔ `Market.cs:315-317`）；两次调用时机等价——帧到达后算一次 + 观察货架尺寸（`index.tsx:354-361` 的 `[shelf, frame]` 依赖 + ResizeObserver ↔ `Market.cs:308` 结尾那次 + `:312` SizeChanged）；**只改科技/器官卡**，遗物/消耗品保持 142（`:236` ↔ `:318` 只遍历 TechCards）。
- 三段货架：technology|organ / relic|primal / 其余（`:420-422` ↔ `:292`）；标题 17 #AEE0F8 / 16 #E9CB85 / 16 #A7D5E9 + Margin 4,2,0,6（`:111-115` ↔ xaml:213/219/223）；`1fr 1.45fr` + 左列右 12（`:119-120` ↔ xaml:217-218）；WrapPanel 下距 14（`:117` ↔ xaml:214）；「本轮暂无商品」13 LightSlateGray + Margin 2px 3px（`:122/523-532` ↔ `Market.cs:305`）。
- 品质色/名：0|8 Wheat「初始」、6 Turquoise「单位遗物」、7 YellowGreen「事件遗物」、2 LightGreen「精良」、3 DeepSkyBlue「稀有」、4 Orchid「史诗」、5 Gold「传说」、默认 Silver「普通」（`parts.tsx:6-32` ↔ `Market.cs:75-76`）。
- 浮窗：470×480（`:378-379` ↔ `Market.cs:171`）；内容 Margin 18（`:177` ↔ `:172`）；提示 15 LightSteelBlue（`:178` ↔ `:173`）；选择器 Margin 0,12,0,18（`:180` ↔ `:174`）；确认钮初始禁用、选中后启用（`:324` ↔ `:183-184`）；标题 20 SemiBold 居中 #BCDFF4（`ui/overlay.tsx:128-134` ↔ xaml:49）；Esc 关栈顶 + 关闭还原焦点（`overlay.tsx:71-89/173-180` ↔ `OverlayPanel.cs:36-46/61-66`）。
