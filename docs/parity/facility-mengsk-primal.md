# 设施 / 帝国政务 / 原始进化腔 1:1 审计（Facility · MengskStatecraft · PrimalChamber）

被审对象：`apps/web/src/screens/facility/**`、`apps/web/src/screens/mengsk/**`、`apps/web/src/screens/primal/**`、`apps/web/src/ui/**`
基线：`../基线源代码/Desktop/Facility.cs`、`MengskStatecraft.cs`、`PrimalChamber.xaml`、`PrimalChamber.xaml.cs`、`BridgeWindow.xaml`、`Market.cs`（ItemIcon / RankColor / CardText / ShopBust / ItemTip）

## 结论

皮肤前缀、强调色、94px 头部条、两栏星数比、九档滑条、五段稳定度条、四道同心弧与座次点、三培养皿、5 格基因条这些「数值型」移植逐值对得上；但**德哈卡的入口行为与源码相反**（源码自动进原始进化腔并整块覆盖，前端要用户再点一个源码里不存在的按钮），另外蒙斯克屏把 94px 的**行高**当成横幅自身高度、两页页签放错层（源码在底部 RaceDock），以及若干控件被换成别的皮肤（单位下拉、原始种群筛选钮、头像取景）。**不合格。**

数量：严重 1 · 中等 13 · 轻微 6 · 自造装饰 7。

## 严重

### S1 德哈卡设施不会自动进原始进化腔，且覆盖层不盖住 94px 横幅
- 前端：`screens/facility/dehaka.tsx:26-36` —— 只渲染一个居中的「正在载入原始进化腔…」提示 + 自造按钮「进入原始进化腔」，必须再点一次才 `navigate("../primal")`；该块只占内容区，94px 横幅照常显示。
- 源码：`Facility.cs:206-210` —— `if (id == "dehaka") { OpenPrimal(msg, running); return; }`，进设施即整块接管，用户没有中间点击；`Facility.cs:91-115`（`OpenPrimal` 首次进入就 `chamberPage.Enter(primalVisit)` + `Send(primal_open)`）；`BridgeWindow.xaml:256` —— `PrimalStage` 是 `Grid.RowSpan="2"`，行 0（94px 横幅）也一并盖住，底色 `#09121A`。
- 应该是什么：进入德哈卡设施就等价于进入原始进化腔（挂载即跳转或直接渲染腔体），且覆盖层盖住横幅。现在多一次点击，并出现了源码里不会并存的「横幅 + 正在载入」组合。

## 中等

### M1 蒙斯克屏把 94px 行高当成横幅自身高度，整块头部高 12px
- 前端：`screens/mengsk/index.tsx:44`（`banner: height "94px" + margin "8px 12px 4px"` → 实际占 106px）、`:46`（`bannerDock: height "78px"`）。
- 源码：`BridgeWindow.xaml:232` —— `RowDefinition Height="94"`；`:234` —— 横幅 `Grid Margin="12,8,12,4"`（94−8−4 = **82**）；`:236` —— `DockPanel Margin="12,8,16,8"`（内高 **66**，76 的头像上下各被 `ClipToBounds` 切掉 5）。
- 应该是什么：横幅 82、内行 66。`screens/facility/parts.tsx:585-587` 的写法（82 / 100%）是对的，蒙斯克屏应与之一致；现状整屏内容比源码低 12px，头像也不再被裁。

### M2 蒙斯克两页页签放到了顶部，源码在底部 RaceDock
- 前端：`screens/mengsk/index.tsx:34-42`（自建 `--ss-hud-height` 54px 顶部条）、`:119-126`（里面放两枚 `SectorTab`）。
- 源码：`BridgeWindow.xaml:466-470` —— 导航在窗口底部的 `RaceDock`（`Height="51"`，`UniformGrid Rows="1" Margin="5,3"` 里的 `NavMengskFiscal` / `NavMengskPolicy`，两者是默认 dock Button，不是扇区页签）；面板 `Margin="0,54,0,0"`（`:231`）让出的才是顶部 54px。
- 应该是什么：两页入口在底部 RaceDock（51px，UniformGrid），顶部 54px 保持让出，页签用默认按钮皮肤而不是 `SectorTab`（`:18-30` 是星图扇区页签）。

### M3 ItemIcon 用 padding 顶替 Margin，图标与占位各小 6px
- 前端：`screens/facility/parts.tsx:173-182` —— `itemIcon: padding "3px"`，盒子 `width/height = size`。
- 源码：`Market.cs:123-124` —— `Border{Width=size, Height=size, BorderThickness=1.5, Margin=new Thickness(3)}`：盒子就是 size，外边距 3 在盒**外**。
- 应该是什么：`margin: 3px`、盒子 `size`、内部图约 `size-3`；现状内部图 `size-6-3`，38/44 的图标实际只有 29/35，整张卡的行高也少 6px。（`screens/mengsk/parts.tsx:189-208` 用的是 `margin: "3px"`，写法正确。）

### M4 设施头像没有按 ShopBust 的裁剪矩形取景
- 前端：`screens/facility/parts.tsx:555` —— `AssetImage path={"assets/commanders/" + frame.commander + ".png"} fit="cover"`（整张立绘等比铺满）；`screens/mengsk/index.tsx:131-133` 同。
- 源码：`Facility.cs:185` / `MengskStatecraft.cs:48` 都走 `ShopBust(id)`，`Market.cs:134-145` 按 id 给不同裁剪矩形（raynor `.10,.00,.91,.53`、kerrigan `.32,.15,.85,.62`、artanis `.16,.00,.80,.58`、mengsk `.31,.12,.70,.58`、stukov `.21,.05,.72,.56`、其余 `.0,.0,1,.64`）。
- 应该是什么：按上表裁剪（object-position + 缩放，或预裁图）。现状六个指挥官的头像取景都与源码不同。

### M5 政策页分类页签高度 34px，源码是 MinHeight 30
- 前端：`screens/mengsk/Policy.tsx:295-299` —— `style={{ height: "34px", ... }}`。
- 源码：`BridgeWindow.xaml:42` —— SettingsTab 只有 `Setter MinHeight 30`，没有 Height；`MengskStatecraft.cs:609-614` 用的正是 `SettingsTab` / `SettingsTabSelected` + `Margin 0,0,6,4`。
- 应该是什么：`minHeight: 30px`，不要加固定高度。

### M6 政策页「已装配 · 点击卸下」按数组下标卸载，源码发的是槽位的 index 字段
- 前端：`screens/mengsk/Policy.tsx:339-342` —— `const eqSlot = slots.findIndex(...)`，随后 `unslot(send, eqSlot)`。
- 源码：`MengskStatecraft.cs:657-670` —— 扫到匹配卡后取 `sEl.GetProperty("index")`，`Send(mengsk_slot, slot = targetUnslot)`。
- 应该是什么：发 `slot = num(slot, "index")`。**待确认**：若后端恒有 `slots[i].index === i` 则暂时无实害，但同一文件里两种口径混用（`:354` 的「装入 N号」用 index 值，`:340` 的卸下用下标）。

### M7 没有 mengsk_policy 帧时用 fiscal 帧兜底渲染政策页
- 前端：`screens/mengsk/index.tsx:106`（`snap = tab === "policy" ? policyFrame ?? fiscalFrame : ...`）、`:158-163`。
- 源码：`MengskStatecraft.cs:408-420` —— `ShowMengskPolicy` 只读 `mengsk_policy` 帧的 `government / slots / ownedPolicies / topbarSkills`，帧没到就不画这一页。
- 应该是什么：政策帧未到就保持空态/加载态。现状把财政帧塞进 Policy：`government` 为 `{}`，标题渲染成「当前执政政体（第 0 阶层）」、槽位板为空。**待确认**：`index.tsx:19-21` 注释称两帧是同一份 `ui_snapshot`；同构则只是兜底写法，不同构即为错误页。

### M8 原始进化腔的高度断点按整窗高算，源码按腔体高算（差 54px）
- 前端：`screens/primal/index.tsx:64`（初始 1280×800）、`:73-82`（ResizeObserver 量 `root` 内容区，而 root 是 `inset: 0`）、`:250`（`size.h < 500 ? 46 : size.h < 660 ? 60 : 74`）。
- 源码：`PrimalChamber.xaml.cs:290` —— `Mast.Height = ActualHeight < 500 ? 46 : ActualHeight < 660 ? 60 : 74`，`ActualHeight` 是腔体高：`BridgeWindow.xaml:231` 的 `FacilityPanel Margin="0,54,0,0"` + `:256` 的 `PrimalStage` 跨两行 ⇒ 腔体高 = 窗高 − 54。
- 应该是什么：观察「窗高 − 54」再比 500/660（或让 root 让出 54px）。现状 46/60/74 的切换点整体晚 54px：窗高 546 时源码已是 46，前端仍是 60。

### M9 「旋转 · 关」不随页签隐藏，源码只保留在器官页
- 前端：`screens/primal/index.tsx:376-385` —— 「复位视角」「旋转 · 关」无条件渲染，只有动作/形态/组织在 `tab === "organ"` 里。
- 源码：`PrimalChamber.xaml.cs:517` —— `Layer.Visibility = MotionClip.Visibility = AutoSpinBtn.Visibility = tab == "organ" ? Visible : Collapsed`（`OrbitReset` 不隐藏）。
- 应该是什么：基因页/科技页隐藏「旋转」按钮，保留「复位视角」。

### M10 原始种群筛选钮没有走默认按钮皮肤，自绘了描边框
- 前端：`screens/primal/Roster.tsx:126-141` —— Fluent `Button appearance="transparent"` + 自加 `border: 1px solid #3e5e4b; borderRadius 3`。
- 源码：`PrimalChamber.xaml:157` —— `<Button Name="RosterFilter" MinHeight="22" Padding="7,2" FontSize="11" Content="全部"/>`，走 `:43-58` 的默认 Button 模板（`primal-btn-up/over/down` 九宫格 + 1px 透明 Tint）。
- 应该是什么：用 `ChamberButton`（尺寸仍是 22 / 7,2 / 11）。现状没有 `primal-btn-*` 底皮，悬停也没有 `-over`。

### M11 窄窗单位下拉换成 Fluent Dropdown 默认外观
- 前端：`screens/primal/Tabs.tsx:106-122`。
- 源码：`PrimalChamber.xaml:21-41` —— ComboBox 有整块自定义模板：`primal-btn-up/over/down` 底皮、右侧 `#8CE6BD` 三角箭头（Margin 0,0,14,0）、`MinHeight 32`、Popup 边框 `#6B8E72` / `MaxHeight 260` / `Padding 2`、Item `:10-19`（`#111C17` / `#192921` / 选中 `#2A4633` + 金边 `#E8C27A`）。
- 应该是什么：按该模板画（至少套 `primal-btn-*` 底皮 + 三角箭头）。现状是本仓库 Fluent 的默认下拉。

### M12 设施屏完全没有 ClickCue 音效
- 前端：`screens/facility/index.tsx`、`parts.tsx`、`raynor.tsx`、`stukov.tsx`、`artanis.tsx`、`mengsk.tsx` 均未 import `../../audio`（对照 `src/audio/index.ts:5` 已导出 `deck`）。
- 源码：`Facility.cs:146`（`FacilityFrame` 悬停 → `ClickCue.Hover`）、`:251` / `:383`（页签 → `Navigation`）、`:302` / `:322` / `:348`（悬赏接取 / 退约 / 刷新 → `Navigation`）、`:455`（购买 → `Upgrade`）、`:492` / `:524`（重置 / 加点 → `Navigation` / `Upgrade`）。
- 应该是什么：卡片悬停 `Hover`、页签与悬赏 `Navigation`、购买与加点 `Upgrade`。现状整屏静音（`PrimalChamber.xaml.cs` 本身无 cue，故只影响设施屏）。

### M13 页签/筛选状态不跨进屏保留
- 前端：`screens/facility/raynor.tsx:191`（`useState(false)`）、`stukov.tsx:44`、`primal/index.tsx:52-56`（`onlyUnlocked / onlySpare / focusModel / autoSpin`）。
- 源码：`Facility.cs:239`（`raynorBountyTab`）、`:376`（`cultureTab`）、`PrimalChamber.xaml.cs:23` —— 都是 BridgeWindow / PrimalChamber 的实例字段（PrimalChamber 在 `Facility.cs:93-106` 里只 new 一次，跨进出复用同一实例）。
- 应该是什么：离开设施再回来仍是上次的页签（腔体同理）。现在每次挂载都回到初始页。

## 轻微

- `screens/facility/index.tsx:39` + `:56` —— 「指挥官设施正在载入…」与 `empty` 样式在源码里没有对应物（源码设施帧同屏到达）。**待确认**是否配合 fixture 保留。
- `screens/primal/Market.tsx:61-68` —— 「科技页需要设施快照（facility 帧）。」是新增文案；源码 `PrimalChamber.xaml.cs:820-822` 在 `facility` 不是对象时直接 `return`，页面为空。
- `screens/facility/parts.tsx:209-213` 注释称「src/ui 还没有这个控件」——`src/ui/index.ts:20` 已导出 `FactionButton`；同文件 `:328` 称 ProgressBar「等 src/ui 收编」——`src/ui/faction.tsx:96` 已导出。注释过期。
- `screens/facility/parts.tsx:172` 把 ItemIcon 记成 `Market.cs:115-121`，定义实际到 `:125`（`:123-124` 是尺寸/边框那一行）。
- `screens/facility/dehaka.tsx:22` 注释把 PrimalStage 记成 `BridgeWindow.xaml:247`，实际是 `:256`。
- `screens/primal/Genome.tsx:327` 基因条固定 `repeat(5, 46px)` 不换行；源码是 `WrapPanel`（`PrimalChamber.xaml.cs:670`），极窄窗下 5×46+缝隙会溢出。**待确认**（750–900 区间实测是否溢出）。

## 自造装饰（源码里找不到出处）

- `screens/facility/dehaka.tsx:12-24` —— `stage`：flex 居中、`gap: 14px`、`minHeight: 320px`。源码 `BridgeWindow.xaml:256` 的 PrimalStage 只是一个铺满的 Grid + 一个居中 TextBlock，没有 gap、没有 min-height（`#09121A` 本身有出处，同 :256）。
- `screens/facility/dehaka.tsx:32-34` —— 「进入原始进化腔」按钮。`Facility.cs:206-210` + `BridgeWindow.xaml:256` 都没有这个控件（进入即自动接管）。
- `screens/mengsk/index.tsx:34-42` —— 54px 顶部条（`background: var(--ss-hud-bg)`、`border-bottom: 1px solid var(--ss-hud-border)`）。源码的 54px 顶栏是 `BridgeWindow.xaml:54` 的 `Route` 命令条，与蒙斯克导航无关；导航本体在 `:466-470` 的底部 RaceDock。
- `screens/mengsk/index.tsx:120-125` —— 用 `SectorTab` 画导航。源码 `BridgeWindow.xaml:469` 是 `UniformGrid` 里的默认 dock Button；`SectorTab`（`:18-30`）只用于星图扇区。
- `screens/mengsk/Policy.tsx:298` —— 页签固定高 34px。源码 `BridgeWindow.xaml:42` 只有 `MinHeight 30`。
- `screens/primal/Roster.tsx:129-138` —— 筛选钮的 `border: 1px solid #3e5e4b` + `borderRadius: 3`。源码 `PrimalChamber.xaml:157` 用的默认 Button 样式（`:43-58`，`primal-btn-up` 皮肤，Tint 的 1px 边是**透明**且 Opacity .35）。
- `screens/primal/Tabs.tsx:107-121` —— Fluent `Dropdown` 的默认外观（自带箭头/弹层样式）。源码 `PrimalChamber.xaml:21-41` 是完全自定义的 ComboBox 模板（primal-btn 底皮 + 右三角 + 自定 Popup）。

## 已核对通过（记录核对结论，不计入问题）

- 皮肤前缀 `FacilitySkinPrefix`：kerrigan→swarm、stukov→infested、mengsk→dominion、artanis→protoss、其余 terran（`parts.tsx:51-56` ↔ `Facility.cs:34-40`）。
- 六个强调色逐值一致（`parts.tsx:42-48` ↔ `Facility.cs:167-174`：dehaka YellowGreen #9ACD32、stukov #6CEBC6、mengsk #F57A66、kerrigan #DE92FA、artanis #76D4FF、默认 #7ECCF5）。蒙斯克屏自己的 #F28068（`mengsk/parts.tsx:29` ↔ `MengskStatecraft.cs:38`）是另一处源码值，两者各自正确。
- 面板渐变：`accent/7 → #050B12`，WPF 32° 换算成 CSS 122deg 正确（`parts.tsx:67-74` ↔ `Facility.cs:198-199`）。
- 94px 头部条（设施屏）：行高 94 / 横幅 82 / 内行 66 / 头像 76×76 + 14 / 钱包 20 图标 + Padding 14,7 / 归属 14 半粗 / 标题 25 粗（`parts.tsx:581-598` ↔ `BridgeWindow.xaml:232-253`）；军费文案的 `creditFloor < 0` 分支与负色 #FF8E82 一致（`parts.tsx:548-571` ↔ `Facility.cs:202-203`）。
- 两栏星数比全部一致：凯瑞甘 4.3/5.7（`kerrigan.tsx:8-9` ↔ `Facility.cs:221`）、阿塔尼斯 4.7/5.3（`artanis.tsx:85-87` ↔ `:226`）、雷诺 3.6/6.4（`raynor.tsx:207-208` ↔ `:266`）、斯托科夫 4.2/5.8（`stukov.tsx:62-63` ↔ `:398`）、蒙斯克 3.8/6.2（`mengsk/Fiscal.tsx:251` ↔ `MengskStatecraft.cs:405`）、中间 12px 空列（`parts.tsx:303` ↔ `Facility.cs:155`）。
- 雷诺：两页签 UniformGrid 2 / MaxWidth 520 / Margin 4,2,4,10 / 选中写 Gold（`raynor.tsx:197-204` ↔ `Facility.cs:247-260`）；执行中卡金边 1.2 + r4 + ARGB190,22,34,52（`:17-23` ↔ `:304-313`）；榜单 3 列 + 卡 ARGB175,14,24,38 + 阵营边（`:25-31/167` ↔ `:330/350-360`）；星级 4 星起 OrangeRed（`:91` ↔ `:342`）；「悬赏栏已满 / 接取悬赏」与 `activeCount < maxActive`（`:106-108` ↔ `:347-348`）；历史与 subtitle 空则不出标签（`:172-183` ↔ `:364-373`）。
- 斯托科夫：三培养皿 3 列、种数 18 粗金、标签 15.5 半粗阵营色、`−min(33,3n)%`（`stukov.tsx:18-29/82-94` ↔ `Facility.cs:403-418`）；感染点数标题用全角空格、进度条高 6 / 底 #122622 / Margin 4,0,4,8（`:95-100` ↔ `:420-426`）。
- 阿塔尼斯：四道同心弧 `r = 62/104/146/188`、1.42 横向压扁、`A r*1.42 r 0 0 1`、ARGB(50,118,212,255)、Canvas 580×220 经 Viewbox 缩到 212（`artanis.tsx:51-62` ↔ `Facility.cs:546-555/588`）；座次点 `rings = max(4, ⌈√(count+1)⌉)`、每圈 `3+2·ring`、`angle = π − (i+(j+.5)/n)·π/4`、`radius = 62 + 124·ring/(rings−1)`、`size = min(8.5, 62/rings)`、未亮 .14、描边 .6 白（`:14-42` ↔ `:557-582`）；四个议席色 #38C4FF/#4AE0A8/#FFD45C/#F56C6C 与「护甲与护盾护甲不带 %」（`:6-8/71` ↔ `:542-544/585`）。
- 蒙斯克设施页：两段货架、权限 4 列 compact、军需 3 列非 compact、副标题逐字一致（`mengsk.tsx:8-29` ↔ `Facility.cs:228-231`）。
- 财政页：五段稳定度条 20/20/25/20/15 + 1px 缝 + Opacity .72 + 五色 #B93E3E/#C4843A/#487698/#60A854/#40C484（`Fiscal.tsx:107-121` ↔ `MengskStatecraft.cs:151-175`）；钉 6×18 白 + 1px 黑边 + r2（`:57/118` ↔ `:181-191`）；九档条 9 组底色/边色逐值一致、选中 2px、悬停转白、禁用 .45、5 档中性（`mengsk/parts.tsx:290-343` ↔ `:331-378`）；`{+0;-0;0}` 的零值写法（`Fiscal.tsx:27` ↔ `:290`）；批示 #F5DA92、记录 12.2 LightSteelBlue 取前 6 条（`Fiscal.tsx:45-47/191-202` ↔ `:227-263`）。
- 政策页：政体横幅金色条 + 58 图标 + 「开放 N 个政策卡槽（第2/3/4阶层初始馈赠后可改组政体）」+ 待办按钮条件 `pendingCount > 0 && !running`（`Policy.tsx:159-187` ↔ `MengskStatecraft.cs:425-476`）；顶部支援 376 宽 / chip MaxWidth 360 / 图标 38 / 橙边（`:190-214` ↔ `:479-496`）；槽位 226×172 + 头栏 1.5px 下边 + 卸下/筛选钮 MinHeight 26（`:42-44/237-278` ↔ `:514-596`）；政策卡 238×196 + 12.4 描述 + 已装配金条 + 「装入 N号X / 替换已有槽位… / 当前政体无匹配槽」三条分支与空槽优先规则（`:326-391` ↔ `:639-751`）；替换浮窗 480×420 + 按钮 36 高 + 「替换 N号X（当前：…）」（`:77-132` ↔ `:755-780`）。
- 原始进化腔：遮幅 46/60/74、标题 19/24、印章 32/44、`ActualWidth >= 1100` 左栏 196、`< 750` 单栏、`>= 950` 视图星比 1.15 否则 0.88、编辑列 1.05（`index.tsx:247-256` ↔ `PrimalChamber.xaml.cs:289-312`，高度基准除外见 M8）；四行栅格 + Margin 12,8,12,8 + #0D1512/#EFE8D6（`index.tsx:266-277` ↔ `xaml:2/99-100`）；遮幅底图 .68 / 罩色 .78 / 外框 #4C7358 / 底线 #D6AD60 .55（`Mast.tsx:11-21` ↔ `xaml:103-107`）；补给框 Padding 10,4 + 条 136×4 + 军费 14.5 #F8D88E（`Mast.tsx:22-45/104-118` ↔ `xaml:110-124`）；三页签 13.5 半粗 Padding 15,6 + active/over/down 皮肤（`Tabs.tsx:11-61` ↔ `xaml:76-90`）；标本腔抬头 18.5 粗 #FFF2CE / 形态标签 12/10,4 / 状态徽章 11.5 + #162820 + 两套边框色（`index.tsx:336-356` ↔ `xaml:168-176`）；底栏 0,7,0,0 + Padding 8,5 + #0F1B17/#395A47 + 8px 圆点（`index.tsx:478-499` ↔ `xaml:206-216`）；每表达固定 5 格 + 46×46 格 + 标签宽 46 + n/5（`Genome.tsx:287-373` ↔ `PrimalChamber.xaml.cs:661-695`）；槽位 46×46、Margin 0,1,4,2、图 Margin 5、品质条 3px/5,0,5,3、空槽「+」18（`Tile.tsx:11-34` ↔ `:602-641`）；模块卡 34 图标 + 品质/库存药丸 + 容量/矿/气三枚 CostPill + 装配/替换所选 28 高（`Genome.tsx:524-627` ↔ `:733-816`）；两页签市场 18 粗标题 + 卡片 Margin 0,4,10,10 + 按钮文案「状态　·　价格 军费」（`Market.tsx:11-47` ↔ `:820-862`）；科技页列数 3/2/1 档 1100/760（`index.tsx:467` ↔ `:828`）。
