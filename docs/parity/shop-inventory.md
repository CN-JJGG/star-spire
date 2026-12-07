# 商店 / 军备库屏 1:1 审计（Market · DeveloperMarket · Bag）

被审对象：`apps/web/src/screens/shop/**`、`apps/web/src/screens/inventory/**`、`apps/web/src/ui/**`
基线：`../基线源代码/Desktop/Market.cs`、`DeveloperMarket.cs`、`Bag.cs`、`Facility.cs`（FactionButton 模板）、`OptionsDialog.cs`（ActionButton）、`BridgeWindow.xaml`

## 结论

骨架、尺寸、品质色表、一次性 token 与 running 只读都逐值对得上，但 **FitTechCards 的观察器在“先到屏、后到帧”时永远挂不上**，且 **科技/器官卡的说明区被裁成不可滚**——两处会直接改变可见内容与布局；此外按钮皮肤被统一换成 BlueAction、开发者商店的输入框和下拉被换成了别的控件。**不合格。**

数量：严重 2 · 中等 15 · 轻微 8 · 自造装饰 9。

### 已核对通过（记录核对结论，不计入问题）

- 两栏 264 / `*`：index.tsx:44 ↔ xaml:172；左 Grid Margin 12,10,6,12（index.tsx:48 ↔ xaml:174）；右 Grid Margin 4,10,12,12（index.tsx:101 ↔ xaml:209）；左右 `{faction}-panel` 皮肤（index.tsx:410/476 ↔ Market.cs:253；源码里 MarketRightSkin 在左、MarketLeftSkin 在右，但取值相同，无影响）。
- 卡片尺寸 230×284 / 186×248 / 142×156、Margin 0,0,8,8、ClipToBounds（index.tsx:122-129/197-203 ↔ Market.cs:196）；品质条 3px + Margin 4,3,4,0 + r1（index.tsx:131 ↔ Market.cs:200）；卡体 DockPanel Margin 10,12,10,10（index.tsx:133 ↔ Market.cs:203）；图标 50/34、标题 14/13 AliceBlue SemiBold 居中（index.tsx:211-212 ↔ Market.cs:214-216）；品质行 11.5、说明 12.8 LightSteelBlue、器官逐行 LineHeight 18 + Margin 3（index.tsx:142-146/216-228 ↔ Market.cs:220-227）。
- FitTechCards 公式逐项一致：`avail=max(200, w-32)`、`cols=clamp(floor(avail/184),2,5)`、`width=clamp(floor(avail/cols)-9,158,250)`（index.tsx:319-321 ↔ Market.cs:315-317）。算式移植正确，**挂载时机不对（见 S1）**。
- 三段货架：分派 technology|organ / relic|primal / 其余（index.tsx:382-384 ↔ Market.cs:292）；标题 17/16/16 + Margin 4,2,0,6 + #AEE0F8/#E9CB85/#A7D5E9（index.tsx:107-111 ↔ xaml:213/219/223）；1*/1.45* 与左列 Margin 0,0,12,0（index.tsx:115-116 ↔ xaml:217-218）；两列 WrapPanel 顺序（index.tsx:482-491 ↔ xaml:216-226）；「本轮暂无商品」13 LightSlateGray（index.tsx:118/480-489 ↔ Market.cs:305）。
- 品质色/名逐值一致：0|8 Wheat「初始」、6 Turquoise「单位遗物」、7 YellowGreen「事件遗物」、2 LightGreen「精良」、3 DeepSkyBlue「稀有」、4 Orchid「史诗」、5 Gold「传说」、默认 Silver「普通」（parts.tsx:6-32 ↔ Market.cs:75-76）；CSS 颜色名与 WPF Brushes 同名同值。
- 金框锁定：2px Gold r4、只在 locked 时挂、取消锁定即摘（index.tsx:151-157/252 ↔ Market.cs:208/289-290）；锁定钮文案 取消锁定 / 已保留一次 / 锁定科技（index.tsx:196 ↔ Market.cs:287）；只有 technology 有锁定钮（index.tsx:232 ↔ Market.cs:207）。
- 余额与透支线：`creditFloor<0` 才显示「（底线 X）」、负数 #FF8E82 / 正常 #F7D88E、17 Bold（index.tsx:430-432 + xaml:193 ↔ Market.cs:246-247）；「不可购买 / 超出透支线 / 军费不足 / 购买」与 `wallet-price>=creditFloor` 判定（index.tsx:193-195/245 ↔ Market.cs:282-284）。
- 四个底部按钮：顺序 刷新 / 移除单位 / 全商品商店(条件) / 丢弃物品、Height 38、Margin 0,0,0,6 与末项 0（index.tsx:437-469 ↔ xaml:198-203）；禁用条件四条逐条对应（index.tsx:388-390/439/444/450/465 ↔ Market.cs:262-269）。
- 一次性 token：buy/lock_tech 用 row.token、刷新用 refreshToken、服务用 option.token、开发者用 row.token，前端没有自造任何 token（index.tsx:330-334/352/440、developer.tsx:88-99/195 ↔ Market.cs:157-163/279/287；shop.py:95/113/124）。动作名与 session.py 分发表一致。
- running 只读：买、锁、刷新、移除、丢弃、全商品商店全部禁用（index.tsx:236/245/439/444/450/465 ↔ Market.cs:262-288）；军备库 running 时不挂右键菜单（index.tsx:263 ↔ Bag.cs:147）。
- DeveloperMarket：820×690（developer.tsx:59-64 ↔ DeveloperMarket.cs:20）；layout Margin 18、filters Margin 0,0,0,10、footer Margin 0,8,0,0（developer.tsx:23/25/35 ↔ DeveloperMarket.cs:22/23/31）；220ms 防抖 + 换组立即拉第 0 页（developer.tsx:123-130/159-163 ↔ DeveloperMarket.cs:41-44）；request 序号丢弃旧回包（developer.tsx:115-119 ↔ DeveloperMarket.cs:60）；计数「  n / m 页　共 k 件」与翻页可用性（developer.tsx:206-208 ↔ DeveloperMarket.cs:63-64）；空态 15 LightSteelBlue（developer.tsx:174 ↔ DeveloperMarket.cs:66）；行内 名字 15 品质色 + 说明 12.5 LightSteelBlue + 购买钮 MinWidth 96 + 图标 40（developer.tsx:46-50/186-198 ↔ DeveloperMarket.cs:73-81）；关闭时补发 shop（developer.tsx:107-110 ↔ DeveloperMarket.cs:45）；卡皮肤前缀 protoss/swarm/terran（index.tsx:377 ↔ DeveloperMarket.cs:67）。
- Bag：段落顺序与原始进化多出的器官/基因（index.tsx:23-25 ↔ Bag.cs:13/46）；两个模式页签 + 分类页签 + Separator 15（index.tsx:309-315/45 ↔ Bag.cs:32-44）；分类时消耗品/遗物合并（index.tsx:237 ↔ Bag.cs:47）；标题 24 Bold #D4EEFC + 3px 分隔线 6,6 Opacity .7（index.tsx:39-41 ↔ xaml:266）；单位纵向、其余横向（index.tsx:53-54/327 ↔ Bag.cs:51）；卡宽 258/224、MinHeight 74/50、Margin 3（index.tsx:122 ↔ Bag.cs:102-106）；左侧色条 3px + Margin 4,6,0,6 + r1.5 + 停用 Gray（index.tsx:58/130 ↔ Bag.cs:110）；列 Auto/2*/3*、内边距 10,5,9,5（index.tsx:60-68 ↔ Bag.cs:113-115）；图标 52/35（index.tsx:132 ↔ Bag.cs:116）；标题拼装（index.tsx:102-107/134 ↔ Bag.cs:118-119）；关联科技徽标 34 +「（已获得）/（未获得）」（index.tsx:137-155 ↔ Bag.cs:125-130）；遗物/消耗品点击开 480×330 详情（index.tsx:241-259/123 ↔ Bag.cs:132-146）；右键 use/discard 与丢弃二次确认（index.tsx:180-189/266 ↔ Bag.cs:150-157）；「设为首位支援 / 恢复启用 / 下关停用」（index.tsx:266 ↔ Bag.cs:151）；详情标题「分类　·　品质名　counter」15 + 说明 15 AliceBlue（index.tsx:251-254 ↔ Bag.cs:139-140）。

## 严重

### S1 FitTechCards 的 ResizeObserver 在“先到屏、后到帧”时永远挂不上，科技卡宽度锁死 186
- 前端：screens/shop/index.tsx:315-327 —— `useEffect(..., [])` 里 `const el = shelfRef.current; if (!el) return;`，而帧未到时组件在 index.tsx:361-368 提前 return，货架 div 此刻不在 DOM；空依赖导致帧到达后 effect 不会再跑。
- 源码：Market.cs:308（ShowShop 末尾调 FitTechCards）、:312（TechShelf.SizeChanged → FitTechCards）、:313-319。
- 应该是什么：货架真正挂上之后再观察（依赖里带上 `frame`，或改用 callback ref / 在 `frame` 变化时补算一次）。现状：首次进屏若帧慢一拍，科技卡整屏停在初始 186px，col clamp 与 width clamp 一次都不执行。

### S2 科技 / 器官卡说明区不可滚动，超长文字被直接裁掉
- 前端：screens/shop/index.tsx:140 —— `techBody: { overflow: "hidden" }`。
- 源码：Market.cs:228-233 —— `ScrollViewer{VerticalScrollBarVisibility=ScrollBarVisibility.Hidden}`（可滚、无条）；器官卡额外套 `CatalogPan`（xaml:46 = ShelfScroll 系：PreviewMouseWheel/LeftButtonDown/Move/Up → Market.cs:17-23 `InsideScrollableDescription`、:65-74 `ShelfWheel` 的 `MarketDescription` 分支）。
- 应该是什么：说明区可滚（滚动条隐藏，滚轮与按住拖动都能翻）。现在卡高固定 248/284，器官卡逐行 12.8 的说明一超标后半段就读不到——不是「少个滚动条」，是内容读不全。

## 中等

### M1 军需官立绘没有做胸像裁剪，直接铺整张指挥官图
- 前端：screens/shop/index.tsx:412-418（`assets/commanders/<id>.png` + `object-fit: cover; object-position: top center`）。
- 源码：Market.cs:134-146 `ShopBust` —— 先读 1024 宽原图，再按 id 取 `Int32Rect(left,top,right,bottom)` 裁切：raynor (.10,.00,.91,.53)、kerrigan (.32,.15,.85,.62)、artanis (.16,.00,.80,.58)、mengsk (.31,.12,.70,.58)、stukov (.21,.05,.72,.56)、默认 (.0,.0,1.0,.64)（:138-142）；:136 文件不存在时返回 null。
- 应该是什么：先按 :138-142 的比例裁切，再 UniformToFill 到 215 高。

### M2 立绘底部渐变少了 0.9 停靠点
- 前端：screens/shop/index.tsx:64-71 —— `linear-gradient(to bottom, transparent, #ee07121c)`。
- 源码：BridgeWindow.xaml:180 —— 第二个 GradientStop 带 `Offset=".9"`。
- 应该是什么：`linear-gradient(to bottom, transparent 0%, #ee07121c 90%)`（现在颜色从顶到底一路线性，底部提前变暗）。

### M3 底栏四钮与卡内两钮的皮肤：源码是阵营 `-btn-up/-over`，前端换成了 BlueAction
- 前端：screens/shop/index.tsx:437-469（刷新 / 移除单位 / 全商品商店 / 丢弃物品）、:232-249（锁定 / 购买）全部 `<BlueAction>`。
- 源码：BridgeWindow.xaml:199-202（四个 `Button`，不设 Style）+ Market.cs:254 `ApplyFactionButtonSkin(b, btnPrefix)`；Facility.cs:42-66 的模板 = 一张 `CommandSkin`（State `prefix+"-btn-up"`；hover → `prefix+"-btn-over"` + Foreground White；IsEnabled=false → Opacity .45），ContentPresenter Margin 8,3；Facility.cs:68-74 另设 Foreground AliceBlue + SemiBold；卡片钮 Market.cs:204-211 走 `FactionButton`（同模板；MinHeight 31 / Padding 10,4 被 :205/:210 的 30|27 与 4,0 覆盖）。
- 应该是什么：`<CommandSkin state={btnPrefix + "-btn-up" | "-btn-over" | "-btn-down"} />`（`public/theme/Blizzard/Factions/*-btn-up.png` 已存在），字号 13.5 继承、SemiBold。现状是人族蓝色 mediumbluebutton 贴图，与卡/面板的阵营皮不配套，换阵营也不变。

### M4 凡源码走 `ActionButton` 的地方前端都用了 BlueAction
- 前端：screens/shop/index.tsx:287-288（移除/丢弃浮窗的确定 + 返回）、screens/shop/developer.tsx:192-198（购买）、:206-210（上一页/下一页/返回）、screens/inventory/index.tsx:255（详情 → 关闭）。
- 源码：OptionsDialog.cs:14 `ActionButton` —— `Height=34, Padding=12,3,12,3, Margin=3`，不设 Style，因此走 xaml:11-15 的默认 Button 模板（CommandSkin + hover/焦点/down/禁用 触发器）。调用点：Market.cs:178-185、DeveloperMarket.cs:32-36/73、Bag.cs:141。
- 应该是什么：默认 Button 皮肤、高 34、内边距 12,3、外边距 3；不是 mediumbluebutton 贴图、也不是 4/9 的内边距。

### M5 开发者商店一行的内边距被算了两遍
- 前端：screens/shop/developer.tsx:40（`padding: "6px 8px"`）+ :42（`margin: "6px 8px"`）→ 实际左右 16、上下 12。
- 源码：DeveloperMarket.cs:82（外层 wrap Grid `Margin 0,2,0,4`）+ :70（内层 DockPanel `Margin 8,6,8,6`）→ 只算一次 8,6。
- 应该是什么：外层 2/4，内层 8,6（删掉 `s.row` 的 padding，或删掉 `rowBody` 的 margin）。

### M6 开发者搜索框：单行 TextBox 变成多行 Textarea，且没套窗口级 TextBox 样式
- 前端：screens/shop/developer.tsx:141-151（Fluent `Textarea`，`resize="none"`、`minHeight 30`）。
- 源码：DeveloperMarket.cs:28 `new TextBox{MinHeight=30, Margin=0,0,12,0, VerticalContentAlignment=Center}`；xaml:44 的 TextBox 样式：Background `#080F19`、Foreground `#E6F5FF`、BorderBrush `#406279`、Padding 9,6、CaretBrush White；字号继承窗口 13.5。
- 应该是什么：单行 TextBox + 上述配色/内边距 + 13.5。`styles/base.css` 里没有任何 input/textarea 覆盖（grep 为空），所以现在用的是控件库默认外观——具体渲染值待确认，但已知不等于源码那套色与字号。

### M7 分组是 Width=120 的下拉，前端做成了 7 个页签
- 前端：screens/shop/developer.tsx:152-169（`SettingsTab` / `SettingsTabSelected` 平铺 7 项，`justifyContent: "flex-end"`）。
- 源码：DeveloperMarket.cs:24 —— `ComboBox{Width=120, ItemsSource=7 项, SelectedIndex=0}` + :25 `DockPanel.SetDock(developerGroup, Dock.Right)`。
- 应该是什么：一个 120 宽、右对齐的下拉。控件层目前没有 ComboBox——这是对「一个源码控件对应一个前端控件」的偏离，需要决定补控件还是接受替换并写进契约；7 个页签还把搜索框挤窄了，与源码 120 的占位不等宽。

### M8 移除/丢弃浮窗里的 ComboBox 被换成 Tile 列表
- 前端：screens/shop/index.tsx:280-285（`Tile` 平铺 + `selected`）。
- 源码：Market.cs:174-177 —— `ComboBox{MinHeight=34}` + `ComboBoxItem{Content=name, Tag=token}`；确认钮初始禁用、`SelectionChanged` 后才启用（:183-184）。
- 应该是什么：下拉选择（与 M7 同一偏离）。现在把所有选项一次摊开，选项多时浮窗高度会变（前端另有 maxHeight 250 兜住，见自造装饰 2）。

### M9 军备库卡是「两层壳」：UnitCardAction 自带的底/边/gloss + CommandSkin
- 前端：screens/inventory/index.tsx:120-129 —— `<UnitCardAction className={s.card}> … <CommandSkin state={race+"-card"} />`。
- 源码：Bag.cs:102-110 —— 只是一个 `Grid`（Margin 3、MinHeight、ToolTip），子级 = CommandSkin（:108）+ 左侧色条（:110）+ body；卡自己没有任何第二套背景/描边。
- 应该是什么：只用 CommandSkin + 色条。`ui/actions.tsx:225-258` 的 UnitCardAction 壳（Background `--ss-unit-card-bg`、Border `--ss-unit-card-border`、顶部 1px gloss）在这屏是加出来的。

### M10 军备库卡没有 hover 皮肤态（源码切 `-card-hover`）
- 前端：screens/inventory/index.tsx:129 —— `state={race + "-card"}`，无 onMouseEnter / onMouseLeave。
- 源码：Bag.cs:111-112 —— MouseEnter → `cardPrefix+"-card-hover"`，MouseLeave → `cardPrefix+"-card"`（同时 `deck.Click(ClickCue.Hover)`）。
- 应该是什么：悬停切 `{prefix}-card-hover`（`public/theme/Blizzard/Factions/*-card-hover.png` 已存在）。商店卡（index.tsx:204-207）做了，军备库卡漏了。

### M11 遗物/消耗品详情浮窗的图标：120px 品质边框 vs 源码的原尺寸 NativeIcon
- 前端：screens/inventory/index.tsx:249 —— `<ItemIcon icon={row.icon} quality={row.quality} size={120} />`（#0B141D 底 + 品质色 1.5px 边）。
- 源码：Bag.cs:136-138 —— `NativeIcon{Source = File.Exists(path) ? ReadArt(path,0) : ItemArt(path)}`，居中；NativeIcon.cs:8-19 的 MeasureOverride = `min(可用, 位图像素)`，无边框、无背景。
- 应该是什么：原尺寸图（按像素、受可用空间夹住）居中摆放，不套 ItemIcon 的框。

### M12 军备库滚动条应隐藏
- 前端：screens/inventory/index.tsx:47 —— `overflowY: "auto"`。
- 源码：BridgeWindow.xaml:269 —— `ArsenalScroll VerticalScrollBarVisibility="Hidden"`（可滚、不显示条）。
- 应该是什么：隐藏滚动条。商店右栏 TechShelf 是 `Auto`，前端 shop/index.tsx:103 的 auto 是对的，不要一起改。

### M13 ItemIcon 的 3px 被做成了内边距，源码是外边距
- 前端：screens/shop/parts.tsx:46-56 与 :72-78 —— `padding: "3px"` + `width/height = size`，且 `styles/base.css:5` 是全局 `box-sizing: border-box`。
- 源码：Market.cs:123-124 —— `Border{Width=size, Height=size, BorderThickness=1.5, Margin=new Thickness(3)}`：Margin 在 Border 之外（占位 size+6），图内容 = size-3。
- 应该是什么：外 3px 的间距、图区 size-3。现在图标在外层占位里比源码小 6px，也少了外围 3px 的呼吸位（商店卡、军备库卡、关联徽标都受影响）。

### M14 段落标题的左右外边距
- 前端：screens/inventory/index.tsx:49 —— `margin: "2px 0"`。
- 源码：Bag.cs:49 用 `CardText` → Market.cs:77-78 固定 `Margin = new Thickness(3,2,3,2)`。
- 应该是什么：`margin: "2px 3px"`（商店的 empty / rankLine 写对了，这里漏了左右 3）。

### M15 资源缺口：立绘与物品图标在本机全是占位（待确认）
- 前端：screens/shop/index.tsx:415（`assets/commanders/<id>.png`）、screens/shop/parts.tsx:38-44（`assets/icons` / `assets/effects`）。
- 源码：Market.cs:85-89 —— 依次试 `<Assets>/<file>`、`<Assets>/icons/<name>`、`<Assets>/effects/<name>`，取不到返回 null；Market.cs:136 立绘同样先判存在。
- 事实：本机 `apps/web/public/assets/commanders/` 不存在，`assets/icons/` 只有 2 个文件；`scripts/sync-assets.py:23-24` 的真图集指向 `D:/tmp/bsp1/…/slay_assets`，不存在时退回 `基线源代码/Backend/slay_assets`（只有 2 张）。AssetImage（ui/AssetImage.tsx:35-49）会退成同尺寸占位块，不报错。
- 待确认：这是「本机没跑同步」还是发布包也会这样；若是后者，整屏商品图标与军需官立绘都会是空块。

## 轻微

### L1 进屏时才按「没有帧」补一次请求；源码每次 Open 都发
- 前端：screens/shop/index.tsx:305-307、screens/inventory/index.tsx:206-211。
- 源码：BridgeWindow.xaml:470 `NavShop → OpenShop`（Bag.cs:19 `Send shop`）、`NavArsenal → OpenInventory`（Bag.cs:20 → :15-18 `Send inventory`）——无条件发。
- 应该是什么：每次进屏都发。当前靠 route/Hud.tsx:398-401 在切换时先发了一次，大概率不表现；真实导航路径是否都经过 Hud 待确认。

### L2 打开商店没有 `TechShelf.ScrollToTop()`
- 前端：screens/shop/index.tsx:305-312 无对应。
- 源码：Market.cs:309 —— `if(opening){TechShelf.ScrollToTop(); …}`。
- 应该是什么：进屏把右侧货架滚回顶部。

### L3 开发者商店打开后没有聚焦搜索框
- 前端：screens/shop/developer.tsx:104-112。
- 源码：DeveloperMarket.cs:46 —— `dialog.Show(); developerSearch.Focus();`。

### L4 切分组时没有取消未到期的搜索防抖
- 前端：screens/shop/developer.tsx:159-163（直接 `fetchPage(0)`）。
- 源码：DeveloperMarket.cs:44 —— `delay.Stop(); FetchDeveloperPage(0);`。
- 应该是什么：先 clearTimeout 再拉。现在 220ms 后还会多打一次同样的第 0 页请求（无害，但多一次回包）。

### L5 开发者商店空态漏了 CardText 的默认外边距
- 前端：screens/shop/developer.tsx:51 / :174 —— `empty` 无 margin。
- 源码：DeveloperMarket.cs:66 `CardText("没有匹配的商品",15,Brushes.LightSteelBlue)`，CardText 自带 `Margin 3,2,3,2`（Market.cs:77-78）。（商店侧 index.tsx:118 的 `2px 3px` 是对的。）

### L6 详情浮窗内部间距是加的
- 前端：screens/inventory/index.tsx:76 —— `gap: "10px"`。
- 源码：Bag.cs:135-142 —— StackPanel 只有 Margin 22，子项之间没有间距。

### L7 悬停 / 购买音效没有对应实现
- 前端：screens/shop/index.tsx:204-207、screens/shop/developer.tsx:180-181、screens/inventory/index.tsx:120-129 均无音频。
- 源码：Market.cs:201 `deck.Click(ClickCue.Hover)`、Market.cs:159（buy 时 `ClickCue.Reward`）、DeveloperMarket.cs:73/86、Bag.cs:111。
- 待确认：音效是否由壳层统一负责；若归本屏，这里缺。

### L8 品质表在 shop 与 inventory 各存一份
- 前端：screens/shop/parts.tsx:6-32 与 screens/inventory/parts.tsx:9-35 逐字重复。
- 源码：只有 Market.cs:75-76 一份。
- 说明：inventory/parts.tsx:4-7 的注释解释了「屏幕之间不互相 import」的约定，属于可接受的维护成本；改色时两处必须同步。

## 自造装饰（源码里找不到出处的样式）

1. **screens/shop/index.tsx:96** —— `actions` 的 `paddingTop: "8px"`。源码 xaml:198 的按钮 StackPanel 只 Dock=Bottom，没有上边距（中间靠 xaml:204 的空 `<Grid/>` 占位）。
2. **screens/shop/index.tsx:164** —— `picker` 的 `maxHeight: "250px" / overflowY: "auto"`。源码 Market.cs:174 的 ComboBox 只有 `MinHeight=34`，没有高度上限。
3. **screens/inventory/index.tsx:43** —— `filters` 的 `gap: "2px"`。源码 Bag.cs:33 的页签是 `ActionButton`（OptionsDialog.cs:14：`Margin=3`），间距应是 6，且该用 Margin 而不是 gap。
4. **screens/inventory/index.tsx:70** —— `copy` 的 `marginLeft: "6px"`。源码 Bag.cs:113-117 的 body Grid 只有 Auto 与 2* 两列，列间无间距。
5. **screens/inventory/index.tsx:76** —— `details` 的 `gap: "10px"`。源码 Bag.cs:135-142 的 StackPanel 无间距。
6. **screens/inventory/index.tsx:120-122** —— `UnitCardAction` 的自带壳（Background / Border / Gloss，见 ui/actions.tsx:225-258）。源码 Bag.cs:102-110 的卡没有第二层底与描边。
7. **screens/inventory/index.tsx:190** —— 右键菜单里的「返回」项。源码 Bag.cs:150-157 只有「使用 / 丢弃（含确认）」两项，ContextMenu 没有返回项。
8. **screens/inventory/index.tsx:249** —— 详情浮窗的 `ItemIcon size={120}`（含品质色边框与 #0B141D 底）。源码 Bag.cs:136-138 用无框的 NativeIcon 原尺寸。
9. **screens/shop/developer.tsx:185** —— 开发者行图标外挂的 `GameTooltip`。源码 DeveloperMarket.cs:77 的 `ItemIcon(...,40)` 不挂 ToolTip。

- 待确认：这是「本机没跑同步」还是发布包也会这样；若是后者，整屏商品图标与军需官立绘都会是空块。

