# 严格回退清单（STRICT-FALLBACKS）

> 只读排查产物。**没有改动任何源码**，也不跑 build、不开 GUI。
> 扫描范围：`star-spire/apps/web/src/**`（128 个文件，含测试与 fixtures）。
> 触发口径：用户明确「不接受回退方案」——把「没迁完」伪装成「已经好了」的写法一律记账。

| 项 | 值 |
| --- | --- |
| 扫描文件 | 128（`apps/web/src` 全量） |
| 命中行（粗筛） | `catch` 42 处 · `??` 默认值 167 处 · `localStorage` 6 处 · `fetch` 12 处 · 帧可选链 16 处 |
| 本清单条目 | **47**（删 6 / 出声 28 / 留 13） |
| 生成时间 | 2026-12-07 |

---

## 0. 两个前置事实（不修这两条，任何「删」都会变成白屏）

### 0.1 没有 ErrorBoundary

`main.tsx:6-12` 直接把 `<App/>` 挂到 `createRoot`，全仓 grep `ErrorBoundary|componentDidCatch|getDerivedStateFromError` **零命中**。

后果：现在把任何一个回退删掉，render 期抛错 = 整页空白 + 控制台一行红字，用户看到的比回退更糟。
**删类处置的前置条件：先挂一个顶层 ErrorBoundary（以及每屏一个），把异常渲染成可见的红块。** 本清单里 6 条「删」都以它为前提。

### 0.2 缺口登记处只有 1 个调用点

`diag.ts:32 reportGap()` 全仓只有 `ui/AssetImage.tsx:39` 一处在用。`GapOverlay` 已经挂进 App（import `App.tsx:9`、渲染 `App.tsx:112`），但除了 404 图，没有任何东西往里报。

后果：**`reportGap` 目前等于「只覆盖了图片」**。本清单里 28 条「出声」全部需要新增 `reportGap(...)` 调用，否则缺口条永远不会亮。
这也解释了为什么空图标方块能被发现、而「钱包 0 军费」「背包空」没被发现——后者根本不进缺口登记处。

### 0.3 协议类型本身在「许可」静默默认值

`protocol/frames.ts:177-197` 把 facility 的 `level / levelCap / remaining / traits / factions / bounty / used / capacity / fee` 全部声明为**可选**（`?`），`GearSlot.icon` 是 `Json`（可为 null）。

后果：`frame.level ?? 0` 在类型上是**正确**的，TS 不会报，审查也看不出。前端无法区分「协议本来就允许缺」和「后端/移植漏发了」。
**建议单独开一份「帧字段必填/选填」审计**：凡是前端需要它才能正确显示的钱、层数、选项列表，都应改成必填；确认可缺的，才允许 `??`，且必须在调用点写理由。

---

## 1. 删（6 条）——回退没有产品理由，只是盖住没迁完的部分

处置含义：删掉兜底，让错误抛到 ErrorBoundary / 显式红色致命条。判定按用户口径「功能没实现 = 删回退，宁可见红」。

| # | 文件:行 | 代码摘要 | 它会掩盖什么缺陷 | 处置 | 严重 | 基线出处 |
| --- | --- | --- | --- | --- | --- | --- |
| D1 | `screens/settings/index.tsx:553-564` | `probeInstall()`：`fetch /api/install?path=` 失败或返回不可判定 → `return null`，调用方「只按路径形状收下」 | 安装目录**校验根本不存在**。任何形如 `D:\…` 的字符串都会被当成合法 SC2 根目录存进 `slay_install`；下一屏按这个假路径找不到游戏，用户以为是游戏装坏了 | 删 | 高 | 代码自带 shortcut 注释 `:551`；`OptionsDialog.cs:66-72` 要求必须是 `Versions\Base*\SC2_x64.exe` 那一层 |
| D2 | `screens/setup/useSetup.ts:52-53` | `api.config("desktop_profile").catch(() => ({}))` / `api.config(CONFIG).catch(() => null)` | 两个配置端点 404 时，玩家名恒为 `Player`、自定义难度恒为空。**整个「旅程设置持久化」是假的**，但界面显示一切都是正常初值 | 删 | 高 | 文件头 shortcut `useSetup.ts:11-13` 自己写明端点未放行 |
| D3 | `screens/setup/useSetup.ts:70-73` | `setPlayer()`：`saveConfig(...).catch(() => undefined)` | 改名字看起来生效（内存态变了），重进页面又变回旧名。写失败与写成功在界面上完全一样 | 删 | 高 | `CommanderLobby.cs:331-332` |
| D4 | `screens/setup/index.tsx:160-166` | 玩家资料弹窗 `onCommit`：`saveConfig(...).catch(() => undefined)` 紧接着 `setDialog(null)` | 弹窗**以「保存成功」的姿态关闭**，实际一个字节没落盘。下次开局头像/名字丢失，无从解释 | 删 | 高 | `CommanderLobby.cs:331-332` |
| D5 | `screens/home/index.tsx:269-282` | `pickLanguage()`：`saveConfig("slay_language", …).catch(() => undefined)` 后立即 `setPage("languages")` | 语言切换假成功：本会话 UI 变英文，重进主菜单又回中文；且界面会给当前语言打 `✓`（`:561/:564`），等于把没写进去的状态画成「已选」 | 删 | 高 | `HomeMenu.cs:21-27 SaveOption`（先读盘、只改一个键、再写回） |
| D6 | `screens/home/index.tsx:148-155` | HomeScreen 自己再拉一次 `api.journeys()`，失败 `.catch(() => undefined)`；结果 `journeys = loaded ?? outlet?.journeys ?? []`（`:107`） | 与 `App.tsx:41-53` 的 `useJourneys` **重复且竞争**：两个 loader 各持一份结果，路由壳那份可能被这一份用空数组覆盖。失败语义也因此有两套 | 删（合并为一个 loader） | 中 | `BridgeWindow.xaml.cs:46 ReadJourney.IsEnabled` |

删类共同注意：D2/D3/D4/D5 都是「配置端点没放行」的衍生品。删完之后，setup/home/settings 会在没有后端配置端点时**明确报错**而不是假装成功——这正是要的效果，但要先确认 `layout.py:56 CONFIG_FILES` 补齐，否则删完等于把功能按钮变成报错按钮。

---

## 2. 出声（28 条）——降级可以留，但必须登记 + 可见

处置含义：改成 `reportGap({kind, where, expected, got, source})`，同时把界面画成「看得出是坏的」（缺图那种红框/虚线块）。用户环境类不加红。

### 2.1 初始化 / fetch 被吞（8 条）

| # | 文件:行 | 代码摘要 | 它会掩盖什么缺陷 | 处置 | 严重 | 基线出处 |
| --- | --- | --- | --- | --- | --- | --- |
| E1 | `App.tsx:46-49` | `api.journeys().then(setItems).catch(() => setItems([]))` | 取旅程列表失败 = 空列表。Home 的「读取旅程」按钮由 `journeys.length > 0` 决定禁用（`home/index.tsx:309,471`），于是**后端挂了和「你还没有存档」长得一模一样** | 出声 | 高 | `BridgeWindow.xaml.cs:46` |
| E2 | `screens/saves/index.tsx:272-275` | 同上，`.catch(() => setJourneys([]))` | 存档浏览屏整屏空，无一句解释；用户会去游戏目录翻文件 | 出声 | 高 | `SaveBrowser.cs:66` |
| E3 | `screens/saves/index.tsx:307-321` | 槽位请求 `.catch(() => alive && setSlots([]))` | 失败被读成「这个旅程没有存档」，但合成行「继续当前进度」（`:339`）仍在，**用户可以对着一份根本没读到的存档点下去** | 出声 | 高 | `SaveBrowser.cs:12-26 / :88` |
| E4 | `screens/home/index.tsx:158-166` | `api.config("slay_language").catch(() => undefined)` | 语言配置读失败 → 停在中文，并给中文打 `✓`，把「读不到」画成「你选的就是它」 | 出声 | 中 | `HomeMenu.cs:28-31` |
| E5 | `screens/home/index.tsx:167-180` | `config("slay_display").catch(() => { applyDisplay(readDisplay({})); deck.setLevels(true,32,20) })` | 任何错误（500/超时/解析失败）都按「首次运行」处理：主题回 terran、音量回 32/20。用户改过的画面选项被静默重置 | 出声（**404 缺文件可留，其余必须出声**） | 中 | `DisplayOptions.cs:14-16` |
| E6 | `screens/settings/index.tsx:192-196` | `api.config("slay_display").catch(() => ({}))` → `setBase({})` | **最危险的一条**：设置页以「全是默认值」打开，`base` 变 `{}`；用户一按保存，`writeDisplay(draft, base)`（`:269`）就把默认值写回磁盘，**覆盖掉真实配置**。一个读失败变成一次写坏 | 出声（读失败必须禁止保存） | 高 | `OptionsDialog.cs:20-23` |
| E7 | `screens/settings/index.tsx:197-203` | `api.install().then(...).catch(() => "")` | 已安装的游戏显示成「未设置安装目录」（`setInstalled("")`），用户会去重装/重选目录 | 出声 | 中 | `OptionsDialog.cs:20-23` |
| E8 | `screens/story/index.tsx:521-533` | `config("slay_display").catch(() => {})` | `windowed` 停在 `false`，`launch` 动作（`:555`）就按**全屏**发出去。画面选项读失败被伪装成「用户选了全屏」 | 出声 | 中 | `BridgeWindow.xaml.cs:126 / DisplayOptions.cs:31` |

### 2.2 静态资源被吃掉（2 条）

| # | 文件:行 | 代码摘要 | 它会掩盖什么缺陷 | 处置 | 严重 | 基线出处 |
| --- | --- | --- | --- | --- | --- | --- |
| E9 | `screens/story/index.tsx:284-299` | `mission-planets.json` 失败 → `{}`（`:290`），`planetSurface()` 一律回 `DEFAULT_PLANET = "planet_trev.png"`（`:283,297`） | **整张星球贴图表丢了也看不出来**：每个世界都画同一张 Trev 地表，像是美术只做了一张图。这是我们自己 `sync-assets.py` 同步的资源，按口径必须出声 | 出声 | 高 | `Briefing.cs:28-30`；`sync-assets.py` |
| E10 | `audio/deck.ts:110,245` | `el.addEventListener("error", () => slot.failed = true)`，`play()` 遇到 `failed` 直接 `return` | 音效 404 / 解码失败 **一声不响**：按钮、导航、战斗音全部静音，界面上没有任何东西表示「音频资源没同步到」 | 出声 | 中 | 审计 `23-core-client` 已记 `slay_assets/sounds/*` 未覆盖 |

### 2.3 帧缺失时的自造空屏 / 无退出路径（7 条）

先说结论：这些地方的**视觉**大多与基线一致（基线里面板就是 `Collapsed`），问题不在「画了空壳」，而在**没有超时、没有登记、没有出路**——帧永远不来时，界面会永远停在「正在载入…」。

| # | 文件:行 | 代码摘要 | 它会掩盖什么缺陷 | 处置 | 严重 | 基线出处 |
| --- | --- | --- | --- | --- | --- | --- |
| E11 | `screens/facility/index.tsx:75-81` | `if (!frame) return <div data-screen="facility">指挥官设施正在载入…</div>` | 进屏即 `send({action:"facility"})`（`:66-68`），但动作可能被 `connect.ts:174` 吞进队列、或后端不回。**永远「正在载入…」**，无超时、无重试按钮、无缺口登记 | 出声（超时后 reportGap kind=frame） | 高 | `Facility.cs:89 OpenFacility` |
| E12 | `screens/route/index.tsx:60-67` | `if (!frame) return <…>正在连接本局群岛服务器…</>` | 同上。这是**开局第一屏**：连不上就永远停在连接文案，用户不知道是卡住还是慢 | 出声（超时） | 高 | `BridgeWindow.xaml.cs:58` |
| E13 | `screens/inventory/index.tsx:336-345` | `if (!frame) return <Caption>尚未收到军备库数据。</Caption>` | 与基线「面板收起」不等价：这里用的是**带边框的面板**（`PanelFrame`），看起来像「背包是空的」而不是「数据没到」 | 出声 | 中 | `Bag.cs:21` |
| E14 | `screens/shop/index.tsx:487` | `if (!frame) return <div data-screen="shop" />;` | **纯空白，一个字都没有**。全仓最像「白屏」的一行；连「载入中」都没写 | 出声（至少给缺口条） | 高 | `Market.cs:307 / xaml:171 Collapsed` |
| E15 | `screens/mengsk/index.tsx:130-134` | `{tab && (<div …>…</div>)}` | 没收到 `mengsk_*` 帧时**整屏不画任何东西**，也不发动作去要帧（`fresh()` 还会把进屏前的旧帧判掉，见 `:101-104`）。用户可能永远等在空白页 | 出声 | 中 | `xaml:231 Visibility` |
| E16 | `shell/dock.tsx:39-42` | `if (!frame \|\| active === null) return null;` | 没有 route 帧时**底部六个导航钮整条消失**；星图以外的屏（商店/背包/设施/财政）因此没有任何出路 | 出声 | 高 | `xaml:466 Route.Visibility` |
| E17 | `shell/SessionChrome.tsx:37` | `if (!run \|\| !route \|\| screen === "route" \|\| screen === "story") return null;` | 顶栏 + 导航一起消失，和 E16 叠加成「一片空白连标题都没有」。同时 `frames.connected` / `session.status` **在本组件里根本没渲染**，重连退避（`connect.ts:138-153`）对用户完全不可见 | 出声（显示连接态） | 高 | `BridgeWindow.xaml.cs:54-87` |

> 补充：`connect.ts:138-153` 本身是有状态的（`setStatus("retrying", msg)`），`console/index.tsx:140-142` 也正确地在发不出去时写了一行说明——**这是本仓正确的做法**，应该推广到 E11-E17。

### 2.4 协议字段用 `??` 兜底（9 条，按文件归并）

以下每一行都按「字段缺失 = 后端/移植对不上」处理，不走 UI 偏好那套。表格内 `位置` 列列出了该文件内所有需要处理的点。

| # | 文件:行 | 代码摘要 | 它会掩盖什么缺陷 | 处置 | 严重 | 基线出处 |
| --- | --- | --- | --- | --- | --- | --- |
| E18 | `screens/facility/parts.tsx:641-642`<br>`screens/facility/parts.tsx:455`<br>`screens/facility/parts.tsx:568-571`<br>`screens/facility/parts.tsx:61` | `credits ?? 0` / `creditFloor ?? 0`；`row.quality ?? 0`；`level ?? 0`、`levelCap ?? 100`、`remaining ?? 0`、`traits ?? []`；`TITLES[id] ?? ""`、`OWNERS[id] ?? OWNERS.raynor` | 钱包显示 **0 军费**（玩家以为自己破产）；品质缺 → `rankColor(0)` 画成**最低档边框**（「无底卡片」的近亲）；`levelCap` **凭空造了 100**；未知指挥官 id 静默**画成 Raynor 的所有者** | 出声 | 高 | `Facility.cs:537-591`；`facility.py:89-143` |
| E19 | `screens/shop/index.tsx:491-492`<br>`screens/shop/index.tsx:506-509` | `creditFloor ?? 0`、`refreshPrice ?? 250`；`removeOptions ?? []`、`discardOptions ?? []` | **凭空定价 250**，并据此算「刷新按钮能不能点」；移除/丢弃选项缺字段 → 按钮静默禁用，玩家以为功能没做 | 出声 | 高 | `Market.cs:263-269` |
| E20 | `screens/facility/raynor.tsx:213-214` | `bounty ?? null`、`maxActive ?? 2` | 悬赏面板整块消失；`2` 这个上限是**前端编的**，后端改了也不会跟着变 | 出声 | 中 | `Facility.cs` 雷诺分支 |
| E21 | `screens/facility/stukov.tsx:48-50,103` | `used ?? 0`、`capacity ?? 1`（还有 `Math.max(1,…)` 二次兜底）、`fee ?? 0`、`cultures ?? []` | 显示 0/1 用度、0 费用；培养列表空 | 出声 | 中 | `Facility.cs` 斯托科夫分支 |
| E22 | `screens/facility/artanis.tsx:46` | `frame.factions ?? []` | **达拉姆议席画出一个空盘**（四道弧 + 0 个座次点 + 空图例），像是「没有阵营」而不是「帧字段丢了」 | 出声 | 中 | `Facility.cs:537-591 BuildCouncilPane` |
| E23 | `screens/inventory/index.tsx:293-301,353-354` | `frame?.primal ?? false`；`(frame.rows ?? [])` | 背包**显示「你什么都没有」**；`primal` 缺字段还会触发 `:296-301` 把用户的「器官/基因」页签**强制改回科技**，不解释 | 出声 | 高 | `Bag.cs:25-26 / :46-54` |
| E24 | `screens/story/index.tsx:535`<br>`screens/story/index.tsx:547-550`<br>`screens/story/index.tsx:795,806,848,853,893` | `credits ?? {}`；`factors/events/equipment/checkpoints ?? []`；`drops ?? []`、`navigation ?? []`、`related ?? []`、`quality` 非数字就不画图标、`options ?? []` | 军费明细出现「基础军费　」后面**空值**；简报四段静默空；**`navigation ?? []` 直接抹掉「返回星图」的按钮——玩家被困在事件屏**；奖励卡没有选项 | 出声 | 高 | `Briefing.cs:28-32`；`Encounter.cs:78` |
| E25 | `screens/primal/Genome.tsx:58-63,290-291,475`<br>`screens/primal/Market.tsx:72`<br>`screens/primal/Mast.tsx:113` | `slots/traits/special_bonuses/recessive_bonuses/unlockable_traits/genes/expressions/choices ?? []`；`facility[sec.field] ?? []`；`used ?? 0` | 进化腔**整块器官/基因区画成空**，看起来像「还没解锁」；市场分区空；遮幅进度条恒 0 | 出声 | 中 | `PrimalChamber` / 原始进化腔 |
| E26 | `screens/primal/index.tsx:98-99,125-130,234-242,260`<br>`screens/route/Hud.tsx:291,340,387`<br>`screens/route/Chart.tsx:199-200,207`<br>`screens/shop/developer.tsx:153-156` | `units ?? []`、`expressions[0] ?? ""`、`slots[0]?.id ?? ""`；`frame.gearEnabled && <SupportStrip/>`、`support ?? []`、`mengskPending ?? 0`；`developerBattles/Events ?? []`、`backdrop && <AssetImage/>`；`page?.rows ?? []` 等 | 自动替玩家**选第一个单位/表情/槽位**（选择被静默改掉）；支援条与开发者商店内容整块消失；星图底图层静默缺失；开发者商店显示第 0 页空列表 | 出声 | 中 | `RouteChart.cs:24`；`DeveloperMarket` |

### 2.5 短路导致整块消失 + 其他（2 条）

| # | 文件:行 | 代码摘要 | 它会掩盖什么缺陷 | 处置 | 严重 | 基线出处 |
| --- | --- | --- | --- | --- | --- | --- |
| E27 | `screens/story/index.tsx:287-291`（同 E9 的读取侧）<br>`screens/primal/Preview.tsx:56-68`<br>`screens/primal/Tile.tsx:96-100` | `r.ok ? r.json() : {}`；3D 页面消息 `m.message ?? ""` → `onError("模型预览：" )`；非法拖拽载荷 `catch {}` 丢弃 | 非 2xx 被当成「空表」而不是失败；**错误提示里没有原因**（后半截是空字符串）；自己发出的 `CYCLE_MIME` 载荷解析失败被当成「外部垃圾」丢掉 | 出声 | 低/中 | `PrimalPreview.cs` / 行 357 判空 |
| E28 | `screens/setup/CommanderScreen.tsx:265,362,400,407,409-421,552,565,571`<br>`screens/setup/DifficultyStep.tsx:68,110` | `officer?.Name ?? ""`、`BIO[id]?.[0] ?? ""`、`entry.Icon ?? ""`；`dossier.Mechanic && <MechanicBanner/>`；`art ?? ""` 传给 `AssetImage` | **空名字 / 空头像（空图标方块的老家）**、空 bio；`Mechanic` 缺字段时横幅整块不画；`art ?? ""` 走到 `AssetImage.tsx:35-39` 时 `path` 为空 → **既不报缺口、又画一个空框**（`AssetImage` 只在 `path` 非空时才 `reportGap`） | 出声 | 中 | `CommanderLobby` / 审计 `03-setup-flow.md:108-110` |

---

## 3. 留（13 条）——确实是产品需要的降级，必须写清理由

| # | 文件:行 | 兜底行为 | 为什么允许留（前提 / 条件） |
| --- | --- | --- | --- |
| K1 | `stage3d/WebViewHost.tsx:98-112` | 3 秒收不到 `ready` 或页面取不到 → `fail(reason)` → `onFail` → 静态立绘 + `note` 文案 | **基线本来就要求这样**（`CommanderLobby.cs:116-123`）。触发条件见下方 §4，**前提：`fallback`/`note` 必须给**，否则退化成空舞台——目前是可选 prop（`:20,26`），调用方必须自查 |
| K2 | `screens/home/index.tsx:185-195` | `VERSION.txt` 缺失 → 不显示版本号 | 基线 `HomeMenu.cs:34` 就是「没有这个文件就不显示」。纯装饰，无功能影响 |
| K3 | `screens/home/changelog.ts:15-29` | 读取失败 → `[]` | 有**可见**空状态文案（`home/index.tsx:522-531`「本机没有更新日志（assets/changelog.json 不存在或为空）」），且 `PORT-CONTRACT §7.3` 明确允许。**前提**：文案要区分 404（真没有）和 500/解析失败（我们的问题） |
| K4 | `screens/home/index.tsx:285-297` | Wiki 打不开 → `announce("未找到 Wiki/index.html 文件。")` | 已经出声（弹提示），不是静默。**前提**：`catch` 丢掉的原因要带进文案（现在是网络错也报「未找到」） |
| K5 | `screens/console/wiki.tsx:46-55` | `wikiExists()` 失败 → `false` | 同上，失败路径有可见提示；并且这里必须排除「SPA 回落成首页」的假 200（`:43-51` 已做） |
| K6 | `audio/deck.ts:35-53` | `localStorage` 读写失败 → `DEFAULT_AUDIO` / 仅本会话生效 | **用户环境问题**（隐私模式 / 配额满），不是我们的缺陷。代价是音量设置不持久。**前提**：至少 console 记一次，不要求界面红框 |
| K7 | `audio/deck.ts:255-258,267-275`<br>`screens/home/audio.ts:114` | `el.play().catch(() => undefined)`、`seek` 失败忽略 | 浏览器自动播放策略（无用户手势时必然被拒），属环境。**注意**：真正的 404 由 K 外的 E10 负责，这两条只该吞 `NotAllowedError` 一类，不该连 `NotSupportedError` 一起吞 |
| K8 | `session/http.ts:18-24` | `res.text().catch(() => "")` 然后仍然 `throw new ApiError(status, text \|\| statusText)` | **不是回退**：只降级了错误消息的正文，异常照抛。保留 |
| K9 | `session/connect.ts:178-183` | `closeSession().catch(() => undefined)` | 拆会话时没人能看这个错误，且已经 `disposed = true`。保留 |
| K10 | `session/connect.ts:120-155` | 断线按退避重连，`setStatus("retrying", err.message)` | 重连是正确的；**前提是状态要可见**——目前只有控制台浮窗读 `session.status`（`console/index.tsx:140`），主界面不显示（见 E17）。修好 E17 后这条可以放心留 |
| K11 | `screens/settings/display.ts:89-105`<br>`screens/home/index.tsx:97-100` | 配置值非法/缺省 → 默认值（`number()`、`flag()`、`clamp()`） | 这是**用户配置文件**，不是协议字段；基线 `DisplayOptions.cs:19-38` 同样是「非法值回落默认」。与 E5/E6 的区别：那两条是**读取失败**，这里只是**值不合法** |
| K12 | `screens/setup/useSetup.ts:79-94` | `saveCustom` 失败 → 返回 `false`，**调用方已经出声**（`setup/index.tsx:82-83` `showNotice("预设已应用，但未能写入配置文件。")`） | **这是本仓要的形态**：兜底 + 返回值 + 调用点可见提示。建议拿它当「出声」的样板，而不是再发明一套 |
| K13 | `screens/setup/index.tsx:54-57` | `VITE_FIXTURES === "1"` 时跳过真生成，直接进 `/route` | 显式开关（`fixtures/index.ts:26`），默认关闭，不会在真实构建里误触发 |

> 另有一条不算「留」但需要记录：`screens/saves/index.tsx:360` `localStorage.setItem("ss:pendingSlot", …)` **没有 try/catch**。隐私模式下这一行会在 onClick 里抛错——它不会静默，但也绝不会被妥善处理。建议一并包进 try + 提示。

---

## 4. WebViewHost 的 3 秒兜底：触发条件清单

`stage3d/WebViewHost.tsx` 是唯一一个**回退本身合理**的地方（基线就是这么写的），但它的触发条件目前散在三个地方，需要写清：

| 触发 | 代码位置 | 现象 | 是否合理 |
| --- | --- | --- | --- |
| 3 秒内没收到 `ready` 消息 | `:98` `setTimeout(() => fail("3 秒内没有收到 ready"), HANDSHAKE_MS)` | `failed=true`，iframe 卸载，显示 `fallback` + `note` | 合理（`CommanderStage.cs:90` 在 WebView2 上等 40 秒；浏览器里 3 秒足够） |
| 页面文件取不到 / 非 2xx | `:100-101` `fetch(url).then(r => r.ok ? r.text() : Promise.reject(…))` → `:112 catch → fail("页面不存在：" + url)` | 同上 | 合理，且**文案带上了 URL** |
| `document.write` 注入后脚本自身报错 | `:78-83`：页面通过 `chrome.webview.postMessage` 上报 `error`，只写 `pageNote` | **不置 `failed`**，舞台留在原地，叠一行小字 | **需要复核**：页面自己报错时仍显示 iframe（可能是一片黑或半渲染），`note` 是否被看见取决于调用方 |
| 页面加载成功但确实没有 ready（例如 stage.js 404） | 无独立触发，靠 3 秒超时兜住 | 同上 | 可接受 |

两个必须盯的缺口：

1. `fallback` / `note` 都是**可选** prop（`:20,26`），`WebViewHost.tsx:138` 是 `{(failed ? note : null) ?? pageNote}`。调用方不给 = 失败时**舞台全空**，这正是「缺帧时的空屏」。建议把 `fallback` 改成必填，或在 `fail()` 里补一次 `reportGap({kind:"stage"})`（目前 `fail` 不登记缺口）。
2. `:35` 的 `GHOST` 选择器里写的是 `[data-stageing]`，而组件实际输出的是 `data-stage`（`:123`）。握手期间 iframe 会**照常吃鼠标**，盖住下面的立绘——一个不影响本清单结论、但顺手该修的小 bug。

---

## 5. TOP 10（按严重度，最该先改的十条）

排序依据：**假象的迷惑性 × 影响范围 × 是否会造成数据损坏**。

| 排名 | 条目 | 位置 | 为什么排这里 |
| --- | --- | --- | --- |
| 1 | 设置页读失败 → 保存覆盖真配置 | `screens/settings/index.tsx:196` + `:269` | 唯一一条**会把用户配置写坏**的回退。读失败当默认值，一个「保存」就把真设置抹了 |
| 2 | 旅程设置持久化全是假的 | `screens/setup/useSetup.ts:52-53,72` + `setup/index.tsx:164` | 名字/头像/自定义难度四个入口，全部「看起来存了」。这正是「没迁完伪装成好了」的原型 |
| 3 | 语言切换假成功 | `screens/home/index.tsx:269-282` | 有 `✓` 做背书，用户会认为已生效。刷新即回退，且无提示 |
| 4 | 帧缺失家族（7 处）没有超时也没有出路 | `facility:75` `route:60` `inventory:336` `shop:487` `mengsk:134` `dock:41` `SessionChrome:37` | 一处一封是小事，合起来是「整个局内可以永远停在『正在载入…』且导航全消失」。shop:487 更是纯空白 |
| 5 | 事件屏没有「返回星图」 | `screens/story/index.tsx:806` `navigation ?? []` | 玩家会被困在事件屏——功能性死锁，却只是一行 `?? []` |
| 6 | 星球贴图表丢了看不出来 | `screens/story/index.tsx:284-299` | 所有星球画同一张图，像「美术只做了一张」，而不像「资源没同步」。按口径资源缺失必须出声 |
| 7 | 商店凭空定价 250 | `screens/shop/index.tsx:491-492` | 用前端编的价格算按钮可用性；军费相关的错误最容易被玩家当真 |
| 8 | 设施钱包显示 0 军费 / 背包显示空 | `facility/parts.tsx:641-642`、`inventory/index.tsx:353-354` | 玩家会据此做错误决策（以为没钱、以为没物品），且两处都不进缺口条 |
| 9 | 音效 404 静默 | `audio/deck.ts:110,245` | 资源缺失被吃掉的典型；`slot.failed` 有这个事实，却谁也不告诉 |
| 10 | `send()` 吞掉 4xx | `session/connect.ts:166-177` | 动作永久重试且无声：点「开始关卡」没反应，界面当没事发生 |

**立即动作建议**：先做 0.1（ErrorBoundary）与 0.2（扩大 `reportGap` 调用面），再按上表从 1 往下推「删/出声」。否则改完之后用户看到的只是「少了个空块」，而不是「多了一条红线」。

---

## 6. 查证边界（没查到的，不假装查到）

1. **不做动态验证**：全部结论来自静态阅读与 grep，没有跑 build / 没有开 GUI / 没有连后端。E11-E17 的「永远载入」是**推断**（基于代码没有超时分支），实际后端是否会 100% 回帧未验证。
2. **协议字段的必填性未定案**：`??` 类条目里，哪些是「协议允许缺」、哪些是「后端漏发」，需要对照 `session.py` / `facility.py` / `shop.py` 的 emit 逐帧确认。本清单按用户口径一律先判「出声」。
3. **`??` 全量 167 处没有逐条判**：只收录了落在**协议字段**上的（约 90 处，归并为 E18-E26 九行）。其余是 UI 偏好、URL 解析、`className ?? ""` 一类，不属本清单口径。
4. **`screens/home/index.tsx` 与 `saves/index.tsx` 的 journeys 双重拉取**：只确认了重复与竞争的方向，没有验证在真实后端下哪一份会赢。
5. **未覆盖 `apps/*` 之外的包**：`packages/` / `server/` 不在本次扫描范围（`apps/web/src/**`）。

---

## 7. 计数复核

| 处置 | 条数 | 其中「高」 |
| --- | --- | --- |
| 删 | 6 | 5 |
| 出声 | 28 | 14（另 13「中」、1「低/中」） |
| 留 | 13 | — |
| **合计** | **47** | — |

> 说明：「出声」的 28 条里有 9 条是**按文件归并**的协议字段行（E18-E26），每行内列了该文件全部命中行号；按单个 `??` 站点数，实际涉及约 90 个位置。
