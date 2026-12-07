# facility-core 1:1 审计（第 16 号 · 只读）

被审对象：`apps/web/src/screens/facility/parts.tsx`、`index.tsx`、`raynor.tsx`
基线：`../基线源代码/Desktop/Facility.cs`、`BridgeWindow.xaml`、`BridgeWindow.xaml.cs`、`Market.cs`（ItemIcon / ItemTip / ShopBust / ItemArt）、`Bag.cs`（AppendUnitInlines）、`CommandDeck.cs`；协议 `../基线源代码/Archipelago/facility.py`、`session.py`

## 结论

皮肤前缀、六阵营强调色、钱包负色与「底线」文案、94px 行高、两栏星数比、品质色/框体几何、悬赏两页签与接取/退约/刷新三钮这些数值与文案基本逐值对上；但**设施屏整条底部 RaceDock / 返回路径缺失**、**德哈卡被改成独立路由且无出口**、**头部立绘的裁剪容器未定位（取景与裁剪都不成立）**，另有图标路径、页签生命周期、滚动、ClickCue、ItemTip 等未对齐。**不合格。**

---

## 严重

### S1 设施屏没有底部 RaceDock，失去返回星图/商店/军备库的路径
- 前端：`screens/facility/index.tsx:80-103` 只渲染 root（顶栏让位 54px）+ `FacilityHeader` + body，没有导航条；`shell/dock.tsx:39` 的 `JourneyDock` 全仓库没有被挂载（仅测试引用），`screens/route/index.tsx:97` 也只在星图屏渲染 `RaceDock`。
- 源码：`BridgeWindow.xaml:466-470` —— 底部 `RaceDock`（51px，`UniformGrid Rows=1`）的 Visibility 绑定到 `Route.Visibility`；`Facility.cs:177` 的 `ShowFacility` 只收起 `BagPanel` / `Market`，**没有收起 Route**，所以设施页上这条导航始终可见；`Facility.cs:184` 还把 `NavFacility` 设为当前 dock（`DockSelection(NavFacility)`）。
- 应该是什么：设施页底部保留 51px RaceDock，设施钮点亮；点击「星图」/「商店」/「军备库」按 RouteHud 的语义发动作并换屏。现状进了设施只能靠浏览器后退，且没有任何「当前在设施」的导航指示。

### S2 德哈卡设施被改成独立路由，原始进化腔没有任何关闭/返回，形成死路
- 前端：`screens/facility/index.tsx:76-78` 直接 `<Navigate to="../primal" replace />`，设施屏本身不再渲染；`screens/primal/index.tsx:84-91` 只在挂载/卸载时发 `primal_open` / `primal_close`，整屏（`:265-280`，`inset:0`、深色底）没有关闭钮，也没有 RaceDock；`screens/routes.tsx:30` 把 primal 登记成独立屏。
- 源码：`Facility.cs:206-210` —— 德哈卡分支先画好设施面板（横幅、钱包）再 `OpenPrimal(msg, running); return;`；`Facility.cs:91-115` 的腔体挂在 `PrimalStage`；`BridgeWindow.xaml:256` 的 `PrimalStage` 是设施面板内的 `Grid.RowSpan=2` 覆盖层，盖住 94px 横幅但**不盖住底部 RaceDock**（RaceDock 不受设施面板两行的覆盖），玩家随时能点星图离开；`Facility.cs:98-105` 在 `PrimalStage` 隐藏时发 `primal_close` 并 `Leave()`。
- 应该是什么：德哈卡设施 = 设施面板 + 覆盖其上的 PrimalStage（或等价地让 primal 路由保留底部导航并提供关闭）；不能出现「重定向到 primal → 无 dock → 无关闭」，浏览器后退还会被 facility 的 replace 再次踢回 primal。

### S3 94px 头部立绘：裁剪容器没有定位，且用 fill 拉伸，ShopBust 的取景与裁剪都不成立
- 前端：`screens/facility/parts.tsx:640` —— `.portrait` 只有宽高/overflow/border，**没有 `position`**；`:606` 用 `<CommanderBust crop />`；`:351-364` 里立绘是 `position:absolute`、`fit="fill"`，并按 `76/(right-left)`、`76/(bottom-top)` 给出宽高和负偏移。
- 源码：`BridgeWindow.xaml:237-238` —— 76×76 `Border` + `ClipToBounds=True`，内部 `Image Stretch="UniformToFill" VerticalAlignment="Top"`；`Market.cs:134-146` —— `ShopBust` 用 `CroppedBitmap` 按六个矩形裁源图后再交给该 Image。
- 应该是什么：裁剪容器必须是定位祖先（`.portrait { position: relative }` 或用背景图），立绘按 `UniformToFill` 等比铺满后居中裁切，不能 `fill`。现状绝对定位的包含块实际是 `.bannerRow`（`parts.tsx:638` 有 `position:relative`），`.portrait` 的 `overflow:hidden` 对它不生效（CSS 2.1 §11.1.1：绝对定位元素不会被夹在它与包含块之间的祖先裁剪），立绘会按 93.8×143.4 溢出 76×76 框、压到标题/钱包上；同时 `fill` 把 0.81×0.53 的取景横纵非等比拉伸（雷诺横向约压 35%）。**待确认**：不同浏览器是否对 `overflow` 的绝对定位后代做额外裁剪，但取景偏移按 `.bannerRow` 坐标算这一条是确定的。

---

## 中等

### M1 94px 横幅内的行高 100% 没有扣掉上下 8px margin，内容整体下移并裁掉立绘底部
- 前端：`screens/facility/parts.tsx:636` `banner: height 82`；`:638` `bannerRow: height "100%" + margin "8px 16px 8px 12px"`。
- 源码：`BridgeWindow.xaml:234` 横幅 `Margin="12,8,12,4"`（94−8−4=82）；`:236` `DockPanel Margin="12,8,16,8"`，可用高 **66**，76 的头像在 66 内居中（上下各出 5，但仍在 82 的横幅内）。
- 应该是什么：`bannerRow` 高 66（`calc(100% - 16px)`）或改用 banner 的上下 padding。现状 `height:100%` 按 82 算、再加 8px 上下 margin，内容中心从 41 落到 49，立绘底边到 87 被 82 的 `overflow:hidden` 切掉约 5px。（上一轮审计把「82/100%」当作正确写法，这个判断漏了 margin 不参与百分比高度。）

### M2 ItemIcon 不按 ItemArt 解析图标路径，回退目录与绝对路径都没处理
- 前端：`screens/facility/parts.tsx:326-334` —— 非 http 图标一律 `"assets/" + icon`；没有去绝对路径取文件名，也没有 `assets/icons/`、`assets/effects/` 回退。
- 源码：`Market.cs:79-91` —— 依次试 `Assets/local`、`Assets/icons/<basename>`、`Assets/effects/<basename>`；`inventory.py:10` 的 `local_item_icon` 被商店侧注释描述为「本机绝对路径」（`screens/shop/parts.tsx:34-44` 已按此实现）。设施 `facility.py:87` 复用的正是同一个 `item_visuals`。
- 应该是什么：与 `shop/parts.tsx:38-44` 的 `itemArt()` 同一套解析（`\\` 归一、取 basename、http→assets/icons、其余→assets/icons 或 assets/effects），再交给 `AssetImage` 兜底。**待确认**：图标字段实际可能是 `icons/xxx.png`（fixtures 如此，当前写法侥幸可用）；若是绝对路径或裸文件名，则设施所有物品图标都会退成占位框。

### M3 页签状态随路由卸载重置，源码是 BridgeWindow 的实例字段
- 前端：`screens/facility/index.tsx:23-27,56` —— `tabs` 是 `FacilityScreen` 的 `useState`，离开 /facility 路由即卸载；`raynor.tsx:206-212` 直接用 `tabs.bounty`。
- 源码：`Facility.cs:239` `bool raynorBountyTab;`、`:376` `bool cultureTab;` —— 挂在窗口实例上，进出设施、切商店再回来都不重置（只在进程退出时丢失）。
- 应该是什么：页签状态提到路由之外（会话 store 或 shell 级）并跨设施进出保留。现状从悬赏页离开再进设施会回到「佣兵事务所」。

### M4 切换悬赏页签不滚回顶部
- 前端：`raynor.tsx:208-209,216-221` —— 点击只 `setBountyTab`；`index.tsx:86` 的滚动容器没有暴露 ref，也没有滚动操作。
- 源码：`Facility.cs:248-255`（以及 `:380-386`）—— `Select` 先 `FacilityScroll.ScrollToTop()`，再清空内容重画。
- 应该是什么：切页签（即使点的是当前页签）把 `FacilityScroll` 回顶。现状在悬赏页向下滚后切回佣兵、或反向切换，会停在原偏移，露出半截内容。

### M5 ClickCue 与源码不符：全局 Push 缺失，所有 FactionButton 抢播 Navigation，按钮 Hover 也缺失
- 前端：`parts.tsx:259` 每个 `FactionButton` 都在 `onClickCapture` 播 `Navigation`；`parts.tsx:294` 只有 `FacilityFrame` 悬停播 `Hover`；`parts.tsx:434,544,569,579` 与 `raynor.tsx:69,117,177` 再各自补 Upgrade/Navigation。
- 源码：`BridgeWindow.xaml.cs:30-40` —— 窗口级 `AddHandler(Button.ClickEvent)`：Landing/RaceDock 内是 Navigation，Chart/DraftCards 内是 CommandCard，其余（含设施）是 **Push**；`MouseEnter` 对所有启用 Button 播 Hover。设施自己的显式 cue 在 `Facility.cs:146`（Hover）、`:251/302/322/348/383/492`（Navigation）、`:455/524`（Upgrade）。
- 应该是什么：基线的实际序列是「Push + 显式 Navigation/Upgrade」，按钮悬停另有 Hover。现状页签/刷新/接取/退约/重置变成 **Navigation + Navigation**（同一音效叠两次），购买/加点变成 **Navigation + Upgrade**（少了 Push、多了 Navigation），且鼠标扫过按钮没有 Hover。

### M6 设施物品 ToolTip 丢掉 AppendUnitInlines 的三段式排版与品质色边框
- 前端：`parts.tsx:385-394` `TipBody` 只把 detail 当普通文本 `pre-wrap`；`:414` 用的 `GameTooltip` 默认 `tooltip-lobby` 皮肤（源码 `Facility.cs:476` 挂的是 `ItemTip`）。
- 源码：`Market.cs:126-132` —— `ItemTip` 用 `AppendUnitInlines(tb, detail, 13, false, true)`，ToolTip 的 `BorderBrush=RankColor(quality)`、背景 `#081823`；`Bag.cs:61-78` —— 描述最后一行以「定位：」开头时拆成「简介 / 台词（斜体米色）/ 定位（两段蓝）」四色排版。
- 应该是什么：复用 `shop/parts.tsx:94-132` 的 `UnitDetail` 与 `ItemTipContent`（同一条 `Market.cs:61-78` 规则），ToolTip 外壳用品质色描边。现状佣兵/单位说明会整段同色平铺，「定位：」不再高亮。

### M7 两枚页签撑满 520px，源码 UniformGrid 左对齐按内容宽度
- 前端：`parts.tsx:190` —— `tabRow: display:grid; gridTemplateColumns:1fr 1fr; width:100%; maxWidth:520`。
- 源码：`Facility.cs:247` —— `UniformGrid{Columns=2, Margin=(4,2,4,10), MaxWidth=520, HorizontalAlignment=Left}`；左对齐 + MaxWidth 只是上限，实际宽度由两个按内容测量的按钮决定。
- 应该是什么：页签条按内容宽（`inline-grid` / `width:max-content`，`max-width:520`），两枚钮各自内容宽。现状每枚固定 260（总 520），斯托科夫 / 雷诺页签明显比源码更长。

### M8 进入设施先渲染缓存帧并发第二次 facility，撞上一次性 token 被清空的窗口
- 前端：`index.tsx:55` 直接取 `latest.facility` 渲染；`:59-61` 挂载即 `send({action:"facility"})`；`screens/route/Hud.tsx:405` 点导航时已经发过一次 `facility`。两次请求之间旧帧的 token 仍可点。
- 源码：`Facility.cs:89` 只在点导航时发一次；面板直到 `ShowFacility`（`:164-204`）收到新快照才显示。协议侧 `facility.py:82-87` 每次快照重新发 token，`:146-147` `buy` 先 `pop` token；`session.py:544-546` 失败只回 notice 再发新快照。
- 应该是什么：一次进入只发一次 facility；面板等新快照到达后再放开按钮（或至少不要渲染旧帧的可点卡片）。现状旧 token 在两次快照之间被点掉时，会得到「当前无法进行该操作。」而不是购买。

---

## 轻微

### L1 FactionButton 的内容内缩是 10/4，源码模板是 8/3
- 前端：`parts.tsx:222-224` —— `minHeight 31`、`padding "4px 10px"`。
- 源码：`Facility.cs:81-82` 虽然设了 `MinHeight=31` / `Padding=10,4`，但 `CreateFactionButtonTemplate`（`:42-66`）的 `ContentPresenter Margin="8,3,8,3"` 并不读 Button.Padding。
- 应该是什么：内容内缩 8/3（按钮外框仍可按 31 高）。现状左右各多 2px、上下各多 1px，页签/按钮整体略大。另外默认 Button 样式（`BridgeWindow.xaml:12`）给所有按钮留了 `Margin 0,0,6,0`，FactionButton 未覆盖，页签/刷新/重置/接取/退约都少 6px 右间距（购买钮在 `Facility.cs:458` 覆盖为 `0,8,0,0`，不受影响）。

### L2 加点面板的间距是 24px / 6px，源码是 12px / 3px
- 前端：`parts.tsx:193-194` `traitsHead: gap 12px` 且 `traitsLevel: marginRight 12px`；`:200` `traitButtons: gap 6px`。
- 源码：`Facility.cs:496` 只有 `lvlStack Margin=(0,0,12,0)`；`:527` 加减钮 `Margin` 分别是 `(0,0,3,0)` / `(3,0,0,0)`。
- 应该是什么：等级块与重置钮之间 12px（现状 24），加减钮之间 3px（现状 6）。

### L3 OfferCards 的 CSS 行高逐行计算，UniformGrid 是整表统一行高
- 前端：`parts.tsx:471` —— CSS `grid-template-columns`，行高 `auto`。
- 源码：`Facility.cs:443` —— `UniformGrid{Columns=columns}` 把所有单元按同一最大尺寸排布。
- 应该是什么：多于一行时各行等高。现状第二行起可能比第一行矮/高（3 列 6 张卡时可见）。

### L4 悬赏历史用文本当 React key，重复记录会冲突
- 前端：`raynor.tsx:194` —— `key={line}`。
- 源码：`Facility.cs:368-371` —— 只是顺序追加 TextBlock，没有键概念。
- 应该是什么：用索引或「索引+文本」；历史里两条相同文案会触发重复 key，导致复用错位/告警。

### L5 BountyBoard 的新字段没有源码的默认值与可选读取
- 前端：`raynor.tsx:175-181` 直接读 `bounty.refreshCost` / `bounty.canRefresh`；`:189` 直接 `bounty.history.length`；`types.ts:54-61` 全设为必填。
- 源码：`Facility.cs:319-320` —— `refreshCost` 缺省 100，`canRefresh` 缺省 false；`:364` —— `history` 用 `TryGetProperty`，没有就不画。
- 应该是什么：三个字段可选/带缺省，缺 history 时不崩。现状字段已存在时无差别，旧帧/裁剪帧会白屏（React 抛异常）。

### L6 设施帧类型重复声明，且注释否定了真实存在的协议类型
- 前端：`types.ts:1-7` 声称 `protocol/frames.ts`「目前只到 GenericFrame」，但 `protocol/frames.ts:172-211` 已有完整的 `FacilityFrame` / `FacilityQuote`；`index.tsx:55` 还用 `as unknown as FacilityView` 绕过类型。
- 源码：`facility.py:89-143` 的 snapshot 是唯一形状来源。
- 应该是什么：直接复用 `FacilityFrame`（或只保留一份扩展类型），去掉 unknown 双重断言；否则协议加字段时设施屏类型会静默漂移。

### L7 头部注释里的 XAML 行号漂移
- 前端：`parts.tsx:633` 写 `BridgeWindow.xaml:233` 是 94 行高（实际 `:232`）；`:637` 写 `:235` 是 DockPanel（实际 `:236`）；`:641` 写 `:239-248` 是钱包（实际 `:240-248`）。
- 源码：`BridgeWindow.xaml:232` / `:236` / `:240-248`。
- 应该是什么：注释行号改准，否则后续照注释核对会错位。

### L8 矿物图标用默认 fill，源码是 Uniform；缺立绘时显示占位框而源码是空图
- 前端：`parts.tsx:617` / `:441` —— `AssetImage` 没传 `fit`，默认 `fill`；`:606` 缺 `commanders/<id>.png` 时 `AssetImage` 画占位框。
- 源码：`BridgeWindow.xaml:242` `Image Stretch="Uniform"`；`Market.cs:136` 缺文件返回 null（边框内为空）。
- 应该是什么：矿物图标 `fit="contain"`；缺立绘保持空框。（矿物图是正方形时无肉眼差别，**待确认**实际素材尺寸。）

### L9 面板渐变按 sRGB 插值，WPF 默认 scRGB 线性插值
- 前端：`parts.tsx:68-75` —— `linear-gradient(122deg, accent/7, #050B12)`（CSS 默认 sRGB 插值）。
- 源码：`Facility.cs:199` —— `LinearGradientBrush(Color..., Color..., 32)`，WPF 默认 `ColorInterpolationMode=ScRgbLinearInterpolation`。
- 应该是什么：中段亮度会略有差别（起点/终点相同）。**待确认**是否值得为 1:1 引入中间色停靠点。

### L10 键盘焦点会露出 hover 皮肤，源码 FactionButton 只看 IsMouseOver
- 前端：`styles/base.css` 的 `.ss-skin:focus-visible > [data-state="over"] { opacity:1 }` 对所有 `.ss-skin` 生效，`parts.tsx:253` 的 FactionButton 也带这个类。
- 源码：`Facility.cs:57-64` —— 模板触发器只有 `IsMouseOver` 与 `IsEnabled`；键盘焦点不会换成 `-btn-over`。
- 应该是什么：FactionButton 只由 hover 换皮；焦点保留 WPF 默认的焦点提示（如需无障碍，可另画焦点框，不要复用 hover 贴图）。**待确认**是否属于全站有意统一的无障碍增强。

---

## 缺失项清单

1. **底部 RaceDock 与 NavFacility 选中态**：`BridgeWindow.xaml:466-470`、`Facility.cs:178-184`；前端只有 `shell/dock.tsx:39` 一个未挂载的 `JourneyDock`。
2. **PrimalStage 覆盖层与 visit 生命周期**：`Facility.cs:91-115`、`BridgeWindow.xaml:256`；前端改成 `index.tsx:76-78` 的独立路由，腔体不覆盖 94px 横幅、也不与设施面板共存。
3. **面板打开动画**：`Facility.cs:181` `CommandDeck.Reveal(FacilityPanel)`（`CommandDeck.cs:163-168`，220ms 透明度）；前端路由直出，无淡入。
4. **窗口级点击/悬停音效**：`BridgeWindow.xaml.cs:30-40` 的 Push / Navigation / CommandCard / Hover 分发；前端没有等价层，只有零散的 `deck.click`。
5. **ItemArt 的目录回退**：`Market.cs:79-91` 的 `Assets` → `Assets/icons` → `Assets/effects`；设施只用 `assets/ + icon`。
6. **ItemTip 的 `AppendUnitInlines`**：`Market.cs:126-132`、`Bag.cs:61-78` 的「简介/台词/定位」四色排版与 `RankColor` 边框；设施 `TipBody` 没有。
7. **切页签回顶**：`Facility.cs:252,384` 的 `FacilityScroll.ScrollToTop()`；前端 `raynor.tsx:208-209` 没有。
8. **页签跨进出的生命周期**：`Facility.cs:239,376` 的窗口字段；前端 `index.tsx:23-27` 的组件 state 随路由卸载。
9. **只在收到新快照后显示设施面板**：`Facility.cs:89,164-204`；前端 `index.tsx:55` 先渲染缓存帧，导致旧 token 可点（见 M8）。
