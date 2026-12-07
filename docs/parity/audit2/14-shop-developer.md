# 商店 · 开发者「全商品商店」（shop/developer）源码一致性审计 — 只读审计员 #14

审计对象：`apps/web/src/screens/shop/developer.tsx`（214 行）
基线（唯一权威）：`../基线源代码/Desktop/DeveloperMarket.cs`、`OverlayPanel.cs`、`OptionsDialog.cs`（`ActionButton`）、`Market.cs`（`CardText` / `RankColor` / `ItemIcon`）、`BridgeWindow.xaml`（默认 Button 样式 :11-15、TextBox 样式 :44、`OverlayFrame` :49）
协议：`../基线源代码/Archipelago/session.py:571-581`、`shop.py:135-183`
只读审计：未改动任何源码，未跑 pnpm / git / GUI。行号为当前工作树（2026-12-07）实测。

## 结论

骨架、820×690、220ms 防抖、`request` 序号丢弃旧回包、`query/group/page` 三字段、翻页可用性、计数文案、品质色与「购买后回同页」的**接线**都逐项对得上；真正掉链子的是「控件替换」和两处几何：分组下拉被换成 7 个页签把搜索框挤到约 120px，单行 TextBox 被换成多行 Textarea（回车即写入换行、查询必然匹配不到），`ActionButton` 被换成 mediumbluebutton，行内边距被算两遍，购买钮因缺 `flex:1` 不贴右，且 `request` 序号跨窗口不再单调递增（旧帧会被当成新回包）。**不合格。**

计数：**严重 0 · 中等 9 · 轻微 9 · 缺失项 8**。

### 已核对通过（记录结论，不计入问题）

- 浮窗而非整屏：`developer.tsx:59-64` `overlay.push({title:"全商品商店", width:820, height:690})` ↔ `DeveloperMarket.cs:20` `new OverlayPanel(this,"全商品商店",820,690)`；标题、尺寸、背景与 `OverlayPanel.cs:19`（#06121F）、`BridgeWindow.xaml:49` 的 `panel` 皮肤 / 标题 20 SemiBold #BCDFF4 一致；浮窗栈、栈顶 Esc、焦点还原由 `ui/overlay.tsx:87-89/173-180/81-83` 承担 ↔ `OverlayPanel.cs:26-46/61-66`。
- 内边距层级：surface `margin:18` + frame dock `margin:17` + 本屏 root `margin:18px`（`developer.tsx:23`）↔ `OverlayPanel.cs:18`(`Margin=18`) + `xaml:49`(`DockPanel Margin=17`) + `DeveloperMarket.cs:22`(`Margin=18`)。
- 三段布局：filters `marginBottom:10`（:25）↔ :23；rows 纵向滚动（:33）↔ :39-40 `ScrollViewer` `Auto`；footer `marginTop:8` + `Dock.Bottom`（:35）↔ :31/38。
- 页脚顺序与文案：上一页 / 下一页 / 计数 / 返回（:205-211）↔ :32-38；计数格式 `"  n / m 页　共 k 件"` 13px LightSteelBlue（:37/208）↔ :37/63；返回在最右（:210 用 `spacer`）↔ `DockPanel.SetDock(close,Dock.Right)`。
- 行为：220ms 防抖（:122-130）↔ :41-43；换组立刻拉第 0 页（:159-163）↔ :44；打开即拉第 0 页（:104-105）↔ :46；`request` 只认最新回包（:115-119）↔ :60；请求失败/在途时禁用翻页（:206-207 的 `busy`）↔ :53；翻页边界 `current>0` / `current+1<pages`（:206-207）↔ :64；关闭补发 `shop`（:107-110）↔ :45。
- 协议：`developer_shop` / `developer_buy` 的动作名、`request/query/group/page/token` 字段与 `session.py:571-581`、`shop.py:135-183` 一致；购买走 `row.token`，前端不自造 token（:195）↔ :73、`shop.py:165-176`；购买后**回同页**靠 `developer_buy` 一并回传 `page`（:95），与 `session.py:579` 的 `developer_page(query,group,page)` 对得上。
- 一次性 token 失效后的失败路径：服务端先发 `notice` 再发 `developer_shop`（`session.py:578-580`），前端 `notice` 走 530×270 浮窗叠在上面（`ui/notify.tsx:17-36`）↔ `OverlayPanel.cs:48-60` —— 顺序与层级一致。
- 行结构：皮肤 + 内容（:177-199）↔ :82-88；品质色名（`parts.tsx:18`）↔ `Market.cs:75`；图标 40（:186）↔ :77；名字 15 + 品质色、说明 12.5 LightSteelBlue（:46-48/189-190）↔ :79-80；`购买　{price}` / `不可购买`（:197）↔ :73；`MinWidth 96`（:50）↔ :74；hover 切 `{prefix}-card-hover`（:180-183）↔ :86-87。
- 战斗锁与入口：底栏「全商品商店」在 `running` 时禁用（`index.tsx:492`）↔ `Market.cs:261-262`；窗内购买不看 `running`（:194 只看 `eligible/busy`）↔ `session.py:576-578` 同样不判 `running`。

---

## 严重

**0 条。** 未发现路由/面板缺失、返回路径断裂、字段错位或会静默改数据的逻辑错误。

---

## 中等

### M1. 购买钮不贴右：`rowText` 少了 `flex: 1`
- 前端：`screens/shop/developer.tsx:188`（`rowText: { display:"flex", flexDirection:"column", margin:"0 10px", minWidth:0 }`，无 `flex`/`grow`）；父级 `rowBody` 是 `flex:1` 的行（:42），子项为 图标 / 文本 / 购买钮。
- 基线：`DeveloperMarket.cs:75` `DockPanel.SetDock(buy,Dock.Right)` + :77-81（图标左、文字填充、购买钮贴右边缘）。
- 应该是什么：文字块 `flex: 1`（或把购买钮 `margin-left:auto`），让按钮恒贴行右。现状：文字短的行（说明为空/一行）里剩余空间落在购买钮**右侧**，按钮停在中段，与 :75 的右对齐不一致。

### M2. 分组从 120 宽的下拉换成 7 个平铺页签，搜索框被挤到约 120px
- 前端：`developer.tsx:152-169`（`GROUPS` 七项全铺 `SettingsTab/SettingsTabSelected`，`groups: { display:"flex", flexWrap:"wrap", justifyContent:"flex-end" }` :31）。
- 基线：`DeveloperMarket.cs:24` `ComboBox{Width=120, ItemsSource=7 项, SelectedIndex=0}` + :25 `SetDock(developerGroup,Dock.Right)`；:26-29 标签 8px、`TextBox` 填满其余宽度。
- 应该是什么：一个宽 120、右对齐的下拉；搜索框独占剩余宽度。现状（按 820 窗宽估算）：标题 20 + `frame`/`root` 内边距 70 + 页签约 570 → 搜索框 ≈ 120px，基线约 570px，**搜索（本窗的核心功能，还带 220ms 防抖）实际不可用**。
- 附注：`docs/PORT-CONTRACT.md:17-27` 的控件缺口表里没有 ComboBox，也没有「允许用页签替代下拉」的裁定 —— 这是对「一个源码控件 = 一个导出控件」的偏离，需要补控件或写进契约。`docs/parity/shop-inventory.md:71-74` 已登记同一偏离，本报告保留以自成清单。

### M3. 搜索框：单行 `TextBox` 变成多行 `Textarea`，且没有基线那套配色与字号
- 前端：`developer.tsx:141-151` `<Textarea resize="none" style={{minHeight:"30px"}}>`（`ui/primitives.tsx:6` 直接再导出 Fluent `Textarea`，无任何样式覆盖）。
- 基线：`DeveloperMarket.cs:28` `new TextBox{MinHeight=30, Margin=0,0,12,0, VerticalContentAlignment=Center}`；`BridgeWindow.xaml:44` `TextBox` 样式：Background #080F19、Foreground #E6F5FF、BorderBrush #406279、Padding 9,6、CaretBrush White；字号继承窗口 13.5（`xaml:1`）。
- 应该是什么：单行输入 + 上述四项配色/内边距 + 13.5。现状：多行控件会让**回车插入换行**，该换行随后进入 `query` 发往服务端（`shop.py:155` 用 `term in r[3]` 做子串匹配），一次回车就等于「查不到任何东西」；同时 Fluent `Textarea` 的默认高度远大于 30（`待确认`：默认 rows/min-height 具体值），filters 行会比基线高。基线单行 TextBox 与前端 `styles/base.css` 中都没有 input/textarea 覆盖（grep 为空）。

### M4. 购买 / 上一页 / 下一页 / 返回：`ActionButton` 被换成 `BlueAction`（mediumbluebutton）
- 前端：`developer.tsx:192-198`（购买）、`206-210`（上一页 / 下一页 / 返回）全部 `<BlueAction>`（`ui/actions.tsx:113` `MediumButton file="mediumbluebutton"`，尺寸 `padding:4px 9px; margin:0 3px 0 0; minWidth:62`，:88-91）。
- 基线：`DeveloperMarket.cs:32-36/73` 全走 `OptionsDialog.cs:14-17` 的 `ActionButton` = `Height=34, Padding=12,3,12,3, Margin=3` 且**不设 Style**，因此命中 `BridgeWindow.xaml:11-15` 的默认 Button 模板：`CommandSkin`（up/over/down/disabled 触发器）+ Foreground #E6F5FF + 禁用 #8999A4。
- 应该是什么：默认按钮皮肤、高 34、内边距 12,3、外边距 3；不是 mediumbluebutton 贴图，也不是 4px/9px 与 minWidth 62。现状：整窗四类按钮的贴图、高度（约 30 vs 34）、内边距、禁用态表现都与基线不同，且与行内 `{prefix}-card` 皮肤不配套。

### M5. 行内边距被算了两遍
- 前端：`developer.tsx:40`（`row: { margin:"2px 0 4px", padding:"6px 8px" }`）+ :42（`rowBody: { margin:"6px 8px" }`）→ 内容相对行边 = 左右 16、上下 12（上面 `2+6+6`、下面 `4+6+6`）。
- 基线：`DeveloperMarket.cs:82` 外层 `Grid{Margin=0,2,0,4}` + :70 内层 `DockPanel{Margin=8,6,8,6}` → 只算一次 8,6。
- 应该是什么：外层 2/4、内层 8,6（删掉 `s.row` 的 padding，或删掉 `rowBody` 的 margin）。现状：内容左右各多 8px、上下各多约 6px；`CommandSkin` 仍铺满行（与基线一致），但皮肤到内容的留白比基线宽一倍。

### M6. `request` 序号跨窗口不再单调，旧帧会被当成新回包应用
- 前端：`developer.tsx:84` `const serial = useRef(0)`（每次挂载从 0 起）、:104-105（挂载即发 `request=1`）、:115-119 只比较 `latest.request !== serial.current`；帧由全局 store 永久保留（`session/store.ts:50-51/77-80`，关窗不清）。
- 基线：`DeveloperMarket.cs:15` `developerSerial` 是窗口字段，:45 关闭时 `developerSerial++`，:60 同时校验 `developerWindow!=null` 与 `request==developerSerial` —— 旧回包与新窗口的序号永不重合。
- 应该是什么：序号跨窗口单调（模块级计数器，或关闭时 +1），并让「窗口已关」这一条件参与判定。现状：上一窗口若只发过 1 次请求（打开后不改搜索/不翻页就关），重开时全店第一帧 `request` 也是 1 → 上一窗口的旧帧会被立刻当成新回包：`setPage` + `setBusy(false)`，先显示一批 **已被服务端 `developer_quotes.clear()` 作废的 token**（`shop.py:159`），此时点购买会走失败分支再弹提示。真正回包到达后才纠正，所以是「闪一下旧数据 + 可能点到失效 token」，不是永久错误。

### M7. 打开时不聚焦搜索框
- 前端：`developer.tsx:104-112` 只发请求，全文无 `autoFocus` / `ref.focus()`；`ui/overlay.tsx:162-188` 也没指定初始焦点。
- 基线：`DeveloperMarket.cs:46` `dialog.Show(); developerSearch.Focus(); FetchDeveloperPage(0);`；`OverlayPanel.cs:34` `Focus(); MoveFocus(FocusNavigationDirection.First)`。
- 应该是什么：打开即把光标放进搜索框（现在要点一下才能输入）。**待确认**：Fluent `Dialog` 默认把焦点交给 `DialogSurface`（`tabIndex=-1`）还是第一个可聚焦子元素 —— 若前者，则本窗打开后无任何输入焦点，与 :46 不一致；若后者，则恰好落在 search 上，本条降为无问题。

### M8. 协议类型没声明 `developer_buy` 的 `request/query/group/page`
- 前端：`protocol/actions.ts:140-143` `interface DeveloperBuy { action:"developer_buy"; token:string }`；`developer.tsx:91-98` 靠 `as unknown as Action` 把四个字段硬塞进去。
- 基线/协议：`session.py:576-580` —— `developer_buy` 与 `developer_shop` 走同一分支，买完用 `command.get("query")` / `get("group")` / `get("page")` **重新生成同一页**再 `emit("developer_shop", request=command.get("request"))`。
- 应该是什么：`DeveloperBuy` 补 `request`、`query?`、`group?`、`page?: number`。现状：运行时字段是对的（所以「购买后回同页」能用），但类型契约与实际线协议不符 —— 一旦有人按类型「修掉」这次强转，`page` 会退化成 0，购买后直接跳回第一页；`page` 缺失时服务端 `int(None)` 还会抛异常（`session.py:579`）。

### M9.（待确认）提示浮窗叠上来时，开发者窗口的页码/搜索词是否还在
- 前端：`ui/overlay.tsx:151-168` 用 `<Dialog open={top}>`，非栈顶浮窗「隐藏」；`ui/notify.tsx:20-35` 在失败购买时（`session.py:578`）会压一扇 530×270 的提示在**它上面**。
- 基线：`OverlayPanel.cs:30` 只把上一层 `Visibility=Collapsed`，控件树与状态原样保留。
- 应该是什么：提示关掉后回到同一页、同一搜索词、同一批行。**待确认**：Fluent v9 `Dialog` 在 `open=false` 时是保留子树（等价 `hidden`）还是卸载子树（本机未装 node_modules，无法核对）；若是卸载，则本窗会整块重挂 —— 页码/搜索词丢失、重发 `developer_shop`，且卸载清理会再发一次 `shop` 并调用 `onClosed`（`developer.tsx:107-110`）把 `index.tsx:497` 的单实例标志清掉。

---

## 轻微

### L1. 窗口尺寸用「固定」而非「最大」
- 前端：`ui/overlay.tsx:171` `style={{ width: entry.width, height: entry.height }}`（820×690 写死）。
- 基线：`OverlayPanel.cs:18` `MaxWidth=width; MaxHeight=height`（内容少时窗更小）。
- 应该是什么：`max-width/max-height` 语义。现状：结果不足 10 行时（如 `total` = 3），基线的窗会收缩到内容高度，前端仍是一整块 690 高的空框。属共享 `overlay` 实现，非本文件独有。

### L2. `CardText` 的 3px 左右内边距在四处缺失
- 前端：`developer.tsx:46`（名字）、:48（说明）、:37（计数）、:51（空态）都是裸 `span`。
- 基线：`Market.cs:77-78` `CardText` 固定 `Margin=3,2,3,2` + `TextWrapping=Wrap`，被 `DeveloperMarket.cs:63/66/79/80` 使用。
- 应该是什么：四处各加 `margin: 2px 3px`（或统一走一个 CardText 等价组件）。现状：文字整体左移/上移 3px，行首与图标、皮肤的对齐与基线差一点。

### L3. 首帧未到就显示「没有匹配的商品」
- 前端：`developer.tsx:132-135` 把 `page` 为空折算成 `total=0`，:173-174 立刻渲染空态。
- 基线：`DeveloperMarket.cs:65-66` 只在收到回包后（`total==0`）才插入这句；此前 `developerRows` 是空的。
- 应该是什么：只在拿到回包后判空。现状：打开的一瞬间会闪一句「没有匹配的商品」，与基线「先是空列表」不一致（帧正常时极短）。

### L4. 换组没有取消待触发的搜索防抖
- 前端：`developer.tsx:159-163` 换组时直接 `fetchPage(0)`，但没有清掉 :128 的 220ms 定时器。
- 基线：`DeveloperMarket.cs:44` `delay.Stop(); FetchDeveloperPage(0);`。
- 应该是什么：换组先停表。现状：先输字、220ms 内换组 → 会多发一次 `developer_shop`（第二次把页码又打回 0，结果相同，只是多一轮请求/回包）。

### L5. 行内物品提示（tooltip）是加出来的
- 前端：`developer.tsx:185-187` `GameTooltip + ItemTipContent` 包住图标。
- 基线：`DeveloperMarket.cs:77` 只放 `ItemIcon`，本窗**没有任何 ToolTip**（`Market.cs:126-132` 的 `ItemTip` 只用于商店卡）。
- 应该是什么：去掉，或确认「开发者商店也提供说明提示」是产品决定。现状是自造交互（内容本身与基线 `ItemTip` 一致，问题在基线没有）。

### L6. 页脚按钮间距 9px 而非 6px
- 前端：`developer.tsx:35` `footer: { gap:"6px" }` + `ui/actions.tsx:90` `margin:"0 3px 0 0"` → 相邻按钮实际间隔 9px。
- 基线：`OptionsDialog.cs:15` `Margin=3`（两侧各 3）= 6px。
- 应该是什么：间隔 6。现状：上一页/下一页/计数之间各多 3px。

### L7. 搜索标签到输入框、输入框到分组的间距与基线不等
- 前端：`developer.tsx:25` `gap: 8px`（左右都 8）。
- 基线：`DeveloperMarket.cs:27` 标签右 8、:28 输入框右 12。
- 应该是什么：标签右 8、输入框右 12。现状：输入框与分组之间少 4px（被 M2 的页签布局掩盖，但同样是几何偏差）。

### L8. 抓取中只禁用购买钮与翻页，不禁止悬停/滚动
- 前端：`developer.tsx:194` `disabled={!row.eligible || busy}`；行本身照常 hover（:180-183）、照常滚动。
- 基线：`DeveloperMarket.cs:52` `developerRows.IsEnabled=false`（整块行容器禁用，含悬停与按钮）。
- 应该是什么：在途时整列表禁用（或至少不切 hover 皮肤）。现状差异很小（按钮已不可点），但禁用范围与基线不同。

### L9. 挂载即拉页 + 卸载即发 `shop` 的两处副作用
- 前端：`developer.tsx:104-112` `useEffect(..., [])` 里 `fetch(0)` 且 cleanup 发 `shop`；`main.tsx:7` 开着 `StrictMode`。
- 基线：`DeveloperMarket.cs:46` 只在 `Show()` 后拉一次；`shop` 只在 `Closed`（:45）发。
- 应该是什么：开发态下 `StrictMode` 会把挂载 effect 跑两遍（两次 `developer_shop`，且第一次的 cleanup 会立刻发 `shop`）；另外从此屏导航走也会走 cleanup 发 `shop`。生产构建无 `StrictMode` 双跑，故只列轻微。

---

## 缺失项清单（基线有、前端没有）

1. **打开即聚焦搜索框**（`DeveloperMarket.cs:46`）—— 见 M7。
2. **购买音效**：`DeveloperMarket.cs:73` `deck.Click(ClickCue.Reward)`；前端 `developer.tsx:195` 只发请求，全屏（`screens/shop/**`）都未 import `audio` —— 本区该点的 Reward 音缺失。
3. **120 宽的分组下拉**（`DeveloperMarket.cs:24-25`）及其键盘选择（上下键/首字母）—— 见 M2。
4. **单行 `TextBox` 及窗口级样式**（`BridgeWindow.xaml:44`：背景 #080F19 / 前景 #E6F5FF / 边框 #406279 / Padding 9,6 / 白色光标 / 13.5）—— 见 M3。
5. **`ActionButton` 默认皮肤与 34 高 / 12,3 内边距**（`OptionsDialog.cs:14-17` + `xaml:11-15`）—— 见 M4。
6. **跨窗口单调的 `request` 序号**（`DeveloperMarket.cs:15/45`）—— 见 M6。
7. **换组时停掉防抖定时器**（`DeveloperMarket.cs:44`）—— 见 L4。
8. **`MaxWidth/MaxHeight` 语义**（`OverlayPanel.cs:18`）—— 见 L1。

> 另记（不计入上表，因为属于**契约缺口**而非缺功能）：`DeveloperBuy` 的 `request/query/group/page` 未进类型（M8）；`docs/PORT-CONTRACT.md` 的控件缺口表没有 ComboBox 条目，也没有对「页签替代下拉」的裁定（M2）。
