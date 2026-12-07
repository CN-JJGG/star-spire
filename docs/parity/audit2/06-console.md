# 控制台区域（console）源码一致性审计 — 只读审计员 #06

范围：`apps/web/src/screens/console/{index.tsx, help.tsx, wiki.tsx}`（132 / 92 / 131 行），以及它们依赖的 `ui/overlay.tsx`、`session/store.ts`、`ui/actions.tsx`（仅在与本区行为耦合处引用）。
基线（唯一权威）：`../基线源代码/Desktop/{OptionsDialog.cs, WikiWindow.cs, CommandDeck.cs, OverlayPanel.cs, DisplayOptions.cs}`、`BridgeWindow.xaml`（`OverlayFrame` 模板）、`BridgeWindow.xaml.cs`。
协议：`../基线源代码/Archipelago/session.py`。
本报告只读，未改动任何源码。行号为当前工作树（2026-12-07）实测。

## 结论

三个文件都没有超 650 行；`/help` 分支、650 行上限的**字面值**、Wiki 的尺寸算式与顶栏配色都写对了 —— 但**真正的行为都没落到基线**：控制台/命令帮助/资料库三扇窗全是整屏路由而非浮窗，`console_hotkey`（F10）与 Esc 关窗全缺，Wiki 少了 WebView2 失败时的「外链兜底 + 关窗」，控制台多了两个基线没有的按钮并丢了输入焦点与「静默失败」分支，帮助窗用了等宽字体、尺寸与浮窗栈协议不符。

计数：**严重 12 条 · 中等 13 条 · 轻微 9 条 · 缺失项 12 条**。

> 说明：`docs/parity/home-saves-console.md` 已登记过其中若干条（日志 650、等宽字体、整屏路由、标题文案、空状态第二行、发送按钮外边距、help 行高、两个臆造按钮）。本报告保留它们以便本区域自成一份完整清单，并补上该文**漏掉**的行为项（无「首行即 650」截断、Wiki 兜底、Esc/F10、焦点、ToolTip、/help 后的输入、无匹配文案、连接类错误文案等）。

---

## 严重（行为与基线不符 / 功能缺失 / 会静默出错）

1. **控制台、命令帮助、资料库三扇窗都是「整屏路由」，基线全是叠在主视图上的浮窗（OverlayPanel）**
   前端 `screens/console/index.tsx:31`（`root: { position: "absolute", inset: 0 }`）、`screens/console/help.tsx:47-52`（`overlay.push`，是全仓唯一正确用浮窗的）、`screens/console/wiki.tsx:57-66`（`overlay.push`）
   ↔ 基线 `OptionsDialog.cs:163-165`（`OpenConsole()` → `ToolWindow("控制台与运行日志",820,520)`，窗口**内容**只是一个 `DockPanel{Margin=15}`）、`:175-176`（命令帮助 → `ToolWindow("控制台命令帮助",680,510)`，内容是 `DockPanel{Margin=12}`）、`WikiWindow.cs:34-42`（独立 `Window`，`Owner=this`，`CenterOwner`）；浮窗协议 `OverlayPanel.cs:26-35`（叠在主视图上、旧浮窗隐藏、`MainViews.IsEnabled=false`、焦点进浮窗）。
   应该是：控制台与资料库都走 `overlay.push({title, width, height})`，像 `help.tsx` 那样；屏幕内容放在 `OverlayFrame` 的 DockPanel 里，用 `inset:0 + padding:15px` 冒充「整屏里的一个框」既丢了半透明叠层，也丢了 `MainViews` 禁用。
   **待确认**：`PORT-CONTRACT.md:13` 把 `/session/:run/console` 登记成屏幕路由，属于设计决策；但它与基线浮窗行为冲突，且没有任何文档说明「为什么允许偏离 OverlayPanel.cs」。

2. **资料库（Wiki）在 WebView2 不可用时的「外链兜底 + 关窗」缺失**
   前端 `screens/console/wiki.tsx:113-127`（只有 `missing` → 空状态、`ready` → iframe，其它一律 `null`）
   ↔ 基线 `WikiWindow.cs:112-127`（`EnsureCoreWebView2Async` 抛异常 → `Process.Start(indexPath)` 用系统浏览器打开 → `win.Close()`）。
   应该是：iframe 加载失败（`onError` / `load` 后仍不可用）时提示「已改用外部浏览器打开」并关掉本窗，而不是停在空行外面什么都不显示。

3. **资料库「文件不存在」的处理与基线相反：基线不窗、只弹提示**
   前端 `screens/console/wiki.tsx:114-118`（在窗内渲染两行空状态，第二行是自造文案）
   ↔ 基线 `WikiWindow.cs:20-24`（`File.Exists` 失败 → `ShowNotice("未找到 Wiki/index.html 文件。","资料库")` 后 `return`，**不建窗口**）。
   应该是：打开前先探测；不存在就只出 `ShowNotice`（530×270），资料库浮窗根本不出现。

4. **资料库标题文案错**（`home-saves-console.md` 已登记，此处复核仍存在）
   前端 `screens/console/wiki.tsx:61`（`title: "战术资料库 Wiki"`）
   ↔ 基线 `WikiWindow.cs:36`（`Title = "星际尖塔 · 战术资料库 Wiki"`）。
   应该是：`"星际尖塔 · 战术资料库 Wiki"`。

5. **资料库是单例窗口：基线重复点击只 `Activate()` 已开的窗**
   前端 `screens/console/wiki.tsx:57-66`（每次 `openWiki()` 都 `overlay.push` 一扇新窗）
   ↔ 基线 `WikiWindow.cs:26-32`（`if (wikiWindow != null) { 最小化则还原; Activate(); return; }`）。
   应该是：已开就聚焦那一扇，不再叠第二扇。同理 `OpenConsole` 是 toggle（`OptionsDialog.cs:164`，见第 6 条），命令帮助则可叠（基线没有去重）。

6. **`console_hotkey`（F10）未接线：设置里能改键，界面里没人读**
   前端 `screens/settings/display.ts:49`（`console_hotkey: "f10"`）、`display.ts:22`（`BINDINGS` 含它）；全仓 `grep console_hotkey` 只有这两处定义，无任何消费点
   ↔ 基线 `OptionsDialog.cs:144`（`if(key==displayOptions.Keys["console_hotkey"]){OpenConsole();e.Handled=true;return;}`）、`:172`（控制台开着时再按一次关窗）。
   应该是：全局按键处理器按当前绑定值开/关控制台；控制台开着时同一键关窗。

7. **控制台没有 Esc 关窗**（`home-saves-console.md` 第 8 条，复核仍存在）
   前端 `screens/console/index.tsx` 全文无 `Escape`
   ↔ 基线 `OptionsDialog.cs:172`（`w.PreviewKeyDown += … if(e.Key==Key.Escape||…console_hotkey) w.Close();`）。
   应该是：Esc 关掉控制台（作为浮窗时即 `overlay.closeTop()`；`OverlayPanel.cs:61-66` 也兜一层）。

8. **650 行上限：字面值对了，但「单条字符串内含多行」没有拆行，一帧即可超限**
   前端 `screens/console/index.tsx:21-28`（`appendLines` 对 `incoming` 的每个 chunk 才 `split("\n")`，而 `useConsole()` 每帧只送**一个** `message` 字符串）、`session/store.ts:55`（`.slice(-650)` 按**帧**截，不是按**行**截）
   ↔ 基线 `OptionsDialog.cs:157-162`（`foreach(var row in line.Split('\n')) consoleLines.Enqueue(row.TrimEnd());` 之后才 `while(consoleLines.Count>650) consoleLines.Dequeue();`，上限按**行**计）。
   应该是：入队时就把 `message` 拆成行、逐行 `TrimEnd`、再按行封顶 650。现在一条多行日志等于一条「行」，`store` 的 650 帧与屏内的 650 行是两套不同的单位。

9. **「静默失败」分支缺失：没有会话时输入命令不报错**
   前端 `screens/console/index.tsx:95-96`（`else if (connected) session.send(…); else setLines(…"读取或开始旅程后可执行战役命令。")`）—— 但 `session.send` 的底层 `session/connect.ts:166-177` 在无 `sid` 时只是**排队**、不报错；`useFrames().connected` 为 true 而会话尚未建立时会静默吞掉
   ↔ 基线 `OptionsDialog.cs:167-168`（`else if(client!=null)Send(…); else AppendConsole("读取或开始旅程后可执行战役命令。")`）。
   应该是：以「会话句柄存在」而不是「frames.connected」作判据；发不出去时回一行提示，不能悄悄丢掉用户命令。

10. **输入框焦点：基线打开就 `input.Focus()`，前端没有**
    前端 `screens/console/index.tsx:113-128`（`Input` 无 `autoFocus` / `ref` / `focus()`）
    ↔ 基线 `OptionsDialog.cs:173`（`w.Show(); input.Focus();`）。
    应该是：打开控制台即聚焦输入行（作为浮窗时由 `OverlayPanel.cs:34` 的 `MoveFocus(First)` 把焦点给**第一个可聚焦元素**，而前端第一元素是「命令帮助」按钮，见第 11 条，所以还得显式指定）。

11. **标题栏右侧两个按钮是臆造：基线控制台窗口没有它们**
    前端 `screens/console/index.tsx:103-109`（`命令帮助`、`资料库` 两个 `MiniAction`）
    ↔ 基线 `OptionsDialog.cs:163-173`（`dock` 只放 `bottom` / `logView` 两个子元素，没标题、没按钮；命令帮助只从设置页 `:91`、route 菜单 `:192`「运行日志」与 `/help` 进入）。`WikiWindow.cs` 也从控制台进不去（入口在主菜单 `BridgeWindow.xaml.cs:162`）。
    应该是：删掉这两个按钮；控制台里的标题也不该由屏自己画（浮窗标题由 `OverlayFrame` 出，`BridgeWindow.xaml:49`）。

12. **命令帮助里的「无匹配」文案与基线不同**
    前端 `screens/console/help.tsx:86-88`（`blocks.length === 0 ? "未找到 theme/command-help.txt…" : "没有匹配的命令。"`）
    ↔ 基线 `OptionsDialog.cs:180`（`body.Text = string.Join("\n\n", help.Where(x => x.Contains(search.Text, OrdinalIgnoreCase)))` —— 过滤为空时正文就是空字符串，没有「没有匹配的命令。」这句）。
    应该是：空集就渲染空正文；「没有匹配的命令。」是臆造文案。同理 `:87` 的「未找到 theme/command-help.txt。运行 scripts/sync-assets.py…」也是自造（基线 `File.ReadAllText` 抛异常会走 `BridgeWindow.xaml.cs:49` 的 `Guard → ShowNotice(ex.Message,"星际尖塔")`）。

---

## 中等（尺寸、间距、字号、颜色、层级、控件用法与基线不符）

1. **命令帮助窗尺寸成了 `MaxWidth/MaxHeight` 而不是窗口宽高，且缺 `Margin 18` 的语义**
   `help.tsx:47-52`（`width: 680, height: 510` → `overlay.tsx:171` `style={{width, height}}`）
   ↔ `OptionsDialog.cs:14-19`（`OverlayPanel` 构造函数把参数写进 `MaxWidth/MaxHeight`，另加 `Margin=18`）；`overlay.tsx:107-109` 已把 `margin:18px` 与 `maxWidth/maxHeight: calc(100vw-36px)` 硬编码，外层给的 `width/height` 只是 `DialogSurface` 的 style。
   **待确认**：`maxWidth` 与 `style.width` 同时生效时，实际表现是「680 的宽度上限」还是「680 固定宽」，需在浏览器里实测；按 CSS 优先顺序应是后者，那就与基线「小于 680 也能缩小」相反。

2. **命令帮助正文没有 `DockPanel Margin 12`**
   `help.tsx:16`（`root: { gap: "8px" }`，无外边距）、`help.tsx:18`（`search: height 32`）
   ↔ `OptionsDialog.cs:177`（`var dock = new DockPanel{ Margin = new Thickness(12) }`）。
   应该是：内容区四边内缩 12px（现在 `OverlayFrame` 的 `margin:17px` 由外层统一给，帮助窗因此比基线宽 10px、高 10px）。

3. **搜索框与正文之间的间距是自造的 8px**
   `help.tsx:16`（`gap: "8px"`）
   ↔ `OptionsDialog.cs:177-179`（`search` `Dock=Top`、`body` 填满剩余，DockPanel 默认无间距）。
   应该是：无间距，正文紧贴搜索框。

4. **命令帮助正文用了等宽字体、行高与输入框皮肤**
   `help.tsx:23-26`（`overflow:auto`、`lineHeight:1.6`、`color: var(--ss-input-fg)`，但**没有** `fontFamily`，实际继承 `--ss-font`）—— 这一项与 `home-saves-console.md` 轻微 13 重复；`lineHeight:1.6` 在基线 `TextBox` 里没有
   ↔ `OptionsDialog.cs:179`（普通只读 `TextBox`：`IsReadOnly=true, TextWrapping=Wrap, VerticalScrollBarVisibility=Hidden`，无字体、无行高、无边框覆盖）。
   应该是：去掉 `lineHeight` 与自定义配色，纵向滚动条隐藏（现在 `auto`）。

5. **控制台日志正文：等宽字体 + 1px 边框 + 内边距 + 行高 1.55，全部无出处**（`home-saves-console.md` 第 11 条 + 自造装饰 12）
   `index.tsx:39-52`（`fontFamily: 'Consolas, "Cascadia Mono", "Courier New", monospace'`、`lineHeight:1.55`、`background: var(--ss-input-bg)`、`border:1px solid`、`padding:6px 8px`）
   ↔ `OptionsDialog.cs:171`（`logView` 是继承窗口样式的普通 `TextBox`：`Microsoft YaHei UI` 13.5，无字体/边框/内边距设置）；`AGENTS.md:18`（「字体只有 `Microsoft YaHei UI`」）。
   应该是：删掉等宽字体与全部自造盒子样式，让只读 TextBox 的皮肤生效。

6. **控制台内容框重复套了一层 panel 皮肤与 17px 内边距**
   `index.tsx:31`（`root padding:15px`）+ `:33`（`frame: background var(--ss-overlay-bg), padding:17px`）+ `:102`（`<CommandSkin state="panel" />`）
   ↔ `OptionsDialog.cs:165`（窗口内容只有 `DockPanel{Margin=15}`，panel 皮肤由 `OverlayFrame` 模板给一次，`BridgeWindow.xaml:49`）。
   应该是：只有 15px 一层内边距 —— 作为浮窗时 `OverlayFrame` 已给 17px，屏内再加 17px 就是双倍。

7. **命令帮助的非阻塞行为与基线不同：基线的帮助是 `owner` 之上的另一扇，前端叠进同一浮窗栈 —— 一致；但基线的 `ToolWindow` 会禁用主视图，前端 `help` 走 `overlay` 也会。此处仅记录「帮助窗打开时 `OverlayPanel.cs:30` 会把下层控制台 `Visibility=Collapsed`」，前端 `overlay.tsx:163` `open={top}` 已等价**（复核通过，列为无差异）。`

8. **资料库根背景与 bar 的像素值对得上，但 `root` 少了默认字色**
   `wiki.tsx:15`（`background:"#060b14"`，无 `color`）
   ↔ `WikiWindow.cs:41`（窗口 `Background rgb(6,11,20)`，前景继承应用默认 `Foreground`）。
   应该是：补 `color: var(--ss-window-fg)`（或等价的 `#EDF4FF`），否则顶栏标题之外的文字在个别浏览器默认色下会变黑。

9. **资料库顶栏按钮缺少 `Cursor=Hand`**
   `wiki.tsx:29-39`（`barButton` 无 `cursor`）
   ↔ `WikiWindow.cs:77`（`Cursor = System.Windows.Input.Cursors.Hand`）。
   应该是：`cursor: pointer`。

10. **资料库「刷新」语义：基线重载 iframe，前端 `nonce` 重挂 iframe**
    `wiki.tsx:87,104,121`（`nonce` 递增 → `wikiExists()` 重跑 + `key` 变化重挂）
    ↔ `WikiWindow.cs:83`（`CoreWebView2.Reload()`，只重载页面本身，不重跑存在性判断）。
    应该是：存在性只判一次（基线在 `:20` 判完就不再判），刷新只触发 iframe reload。现在是「每次刷新都闪一次空帧」（`state` 会在 `useEffect` 里保持旧值，但 `key` 变了会重新加载）。

11. **资料库「在浏览器中打开」打开的不是本地文件**
    `wiki.tsx:108`（`window.open(WIKI_INDEX, "_blank", "noopener")`，打开站内 `/assets/wiki/index.html`）
    ↔ `WikiWindow.cs:84-88`（`Process.Start(new ProcessStartInfo(indexPath){UseShellExecute=true})`，打开的是磁盘上的 `<runtime.Root>\Wiki\index.html`）。
    **待确认**：网页版没有「磁盘路径」这回事，但打开站内页与「用外部浏览器打开磁盘文件」是两种行为；如果 Wiki 页依赖 `file://` 相对路径或 WebView2 的虚拟主机映射，站内打开会缺资源。

12. **控制台底部输入栏：发送按钮多出 6px 外边距，高度用了 34**（`home-saves-console.md` 轻微 10）
    `index.tsx:125`（`style={{ height: 34, marginLeft: 6 }}`）
    ↔ `OptionsDialog.cs:169`（`DockPanel.SetDock(send, Dock.Right)`，紧贴；`ActionButton` 自身 `Height=34, Margin=3`，见 `:15`）。
    应该是：去掉 `marginLeft`（基线的 3px 由 `ActionButton` 的 `Margin(3)` 提供，整个四周都有）。

13. **输入行与日志之间的 7px 间距被 `gap:0` 抵消掉一半语义**
    `index.tsx:54`（`bottom: { height:"35px", marginTop:"7px", gap:"0" }`）
    ↔ `OptionsDialog.cs:166`（`DockPanel{Height=35, Margin=new Thickness(0,7,0,0)}`）。数值一致，复核**通过**；仅提示 `gap: "0"` 是冗余写法，不是差异。

---

## 轻微（文案、注释、命名、冗余）

1. `index.tsx:10-12` 注释写「OptionsDialog.cs:163-174」，核心实现到 `:173`（`:174` 是 `OpenRouteMenu`），`:182` 也是 `ShowCommandHelp` 的结尾 —— 引用区间多一行。
2. `index.tsx:9-13` 注释「上标题、中日志、下 35px 输入行」—— 基线控制台没有标题（标题由浮窗模板给），这句话描述的是**浮窗**的标题，容易误读成屏内自绘。
3. `index.tsx:21-28` 的 `appendLines` 注释写「丢空行、按 \n 拆行、trimEnd、封顶 650 行」，但函数实际是「先按 chunk 判空，再对 chunk 内拆行」，与注释的「丢空行」不一致（空行没被丢，只在 chunk 级判空）。
4. `index.tsx:74-80` 注释「BridgeWindow.xaml.cs:99 AppendConsole」正确；但 `seen.current` 在 `storeLines.length < seen.current` 时归零的 `frames.reset()` 分支，基线 `consoleLines` 从不清空（`OptionsDialog.cs:11` 只 `Dequeue`），属额外逻辑。
5. `index.tsx:101` 用 `opacity` 过渡做 Reveal，但没有读 `prefers-reduced-motion`；基线 `CommandDeck.cs:165` 先判 `SystemParameters.ClientAreaAnimation` 才做动画。
6. `help.tsx:75-82` 把 ToolTip「搜索命令或说明」实现成 `GameTooltip`（自绘）；基线 `:177` 是原生 `ToolTip`，程度可接受，但 `GameTooltip` 的样式来自 `BridgeWindow.xaml:3` `GameTipStyle`，未在此核对 `FontSize 14`（AGENTS §硬规则）。**待确认**。
7. `help.tsx:33,39-43`：`filterCommandHelp` 复用了 `block.toLowerCase().includes(needle)`，与 `String.Contains(…, OrdinalIgnoreCase)` 在土耳其语 `i/İ` 上不等价；中文场景基本无影响，记录为已知偏差。
8. `wiki.tsx:12` 路径是 `/assets/wiki/index.html`，注释说同步自 `_素材库/assets/Wiki`；但 `scripts/sync-assets.py:35-38` 的 `PAIRS` **只同步 `Desktop/Theme` 与 `slay_assets`，没有 Wiki**（`:104-122` 只借用 Wiki 的几位指挥官图标到 `commanders/`）。`wiki.tsx:117` 那句「把 _素材库/assets/Wiki 同步到 public/assets/wiki」指向一个不存在的步骤。
9. `index.tsx:31` 的 `background: var(--ss-main-bg)`（`#06101a`）在主视图之上又铺了一层不透明底；作为浮窗时基线下层是半透明叠层（`OverlayPanel.cs:19` `Background #06121F` 只是**浮窗**底色，没有整屏遮罩，遮罩来自 `OverlayFrame` 宿主）。此处因为整屏化而变成「整页换底」。

---

## 缺失项清单

| # | 缺失内容 | 基线 | 前端应有位置 |
|---|---|---|---|
| 1 | `console_hotkey` 开/关控制台 | `OptionsDialog.cs:144`, `:172` | 全局按键处理器（`shell/`） |
| 2 | Esc 关控制台 | `OptionsDialog.cs:172` | `screens/console/index.tsx` |
| 3 | 已开控制台再开时「toggle 关闭」 | `OptionsDialog.cs:164` | 控制台入口处 |
| 4 | 打开即聚焦输入框 | `OptionsDialog.cs:173` | `index.tsx:114` |
| 5 | 无会话时命令静默失败 → 回一行提示 | `OptionsDialog.cs:168` | `index.tsx:95` |
| 6 | 逐行拆 `\n` 并按**行**封顶 650 | `OptionsDialog.cs:157-162` | `index.tsx:21-28` + `session/store.ts:55` |
| 7 | Wiki 已开不复开（`Activate`） | `WikiWindow.cs:26-32` | `wiki.tsx:57` |
| 8 | Wiki 文件缺失 → `ShowNotice` 且不开窗 | `WikiWindow.cs:20-24` | `wiki.tsx:57-66` |
| 9 | Wiki 渲染失败 → 外链兜底 + 关窗 | `WikiWindow.cs:122-127` | `wiki.tsx:119-127` |
| 10 | 命令帮助缺失文件的错误走 `ShowNotice(ex.Message)` | `BridgeWindow.xaml.cs:49` + `OptionsDialog.cs:178` | `help.tsx:63-65,87` |
| 11 | 资料库入口仅在主菜单（控制台没有入口） | `BridgeWindow.xaml.cs:162` | `index.tsx:107` 应删除 |
| 12 | 三扇窗的浮窗栈（禁用主视图、隐藏下层、还原焦点） | `OverlayPanel.cs:26-46` | `index.tsx:31`、`wiki.tsx:60` |

---

## 复核通过（不计入问题，供 cross-check）

- 650 **常量**：`index.tsx:16` `MAX_LINES=650` ↔ `OptionsDialog.cs:160` 一致；`store.ts:55` 已经改成 650 帧（早前报告的「截到 200」已修复，但换成「按帧」的单位问题，见严重 8）。
- 命令帮助窗 **680×510**：`help.tsx:48-49` ↔ `OptionsDialog.cs:176` 一致；控制台 **820×520** 在基线 `:165`，浮窗宿主虽未体现，但控制台作为整屏屏不涉及；资料库 **max(1080, min(1380, 0.92W)) × max(680, min(880, 0.90H))**：`wiki.tsx:58-59` ↔ `WikiWindow.cs:37-38` 算式一致。
- 搜索框 **Height 32**：`help.tsx:18` ↔ `OptionsDialog.cs:177` 一致。
- 命令帮助切块规则 `ReplaceLineEndings("\n").Split("\n\n", RemoveEmptyEntries)`：`help.tsx:31-36` ↔ `:178` 一致；过滤 `OrdinalIgnoreCase` ↔ `:180` 一致（仅轻微 7 的语言学差异）。
- `/help` **本地处理、不下发**：`index.tsx:94` ↔ `OptionsDialog.cs:168` 一致；命令回显 `"> " + command` 一致。
- 输入框 **Enter 提交**：`index.tsx:119-123` ↔ `:170` 一致。
- 资料库顶栏像素：`#091220` / `rgba(88,166,230,0.35)` / `padding 8,14` / 标题 `#91e6ff` `14.5px` `600` / 按钮 `12.5px`、`AliceBlue`、`#12223a`、`#4898d4`、`margin 6,0,0,0`、`padding 12,4`：`wiki.tsx:17-39` ↔ `WikiWindow.cs:45-81` 全部对得上；`#060b14` 根底 ↔ `:41` 一致。
- 资料库顶栏标题文案：`wiki.tsx:101`（`"星际尖塔 · 内置战术资料库"`）↔ `WikiWindow.cs:57` 一致。
- 资料库按钮顺序（刷新 → 在浏览器中打开）：`wiki.tsx:104-110` ↔ `WikiWindow.cs:83-88` 一致；`borderRadius: 0` / `minWidth: 0` / `height: "auto"` 是合理的「还原 WPF 默认按钮」处理。
- `OverlayFrame`（标题 `SemiBold 20` / `#BCDFF4` / `margin 8,4,8,9` / `padding 17`）：`overlay.tsx:118-135,198-209` ↔ `BridgeWindow.xaml:49` 一致。
- `/help` 打开后输入框清空：`index.tsx:92-94` ↔ `OptionsDialog.cs:167` 一致。
- `frames.ts:81` 的 `console` 帧与 `session.py:188,295` 的 `emit("console", message=…)` 字段一致；`session.py:453-456` 收的是 `{"action":"console","text":…}`，`index.tsx:95` 的 `{action:"console", text:command}` 对得上。
