# 会话内核与协议（core-client）源码一致性审计 — 只读审计员 #23-core-client

范围：`apps/web/src/{session,protocol,audio,stage3d,shell}/**`（2675 行，逐文件核对）。
基线（唯一权威）：`../基线源代码/Desktop/{BridgeWindow.xaml,BridgeWindow.xaml.cs,CommandDeck.cs,PrimalPreview.cs,CommandSkin.cs}`。
协议：`../基线源代码/Archipelago/session.py`（816 行，`emit()` 与 `while line := …` 的 action 分派全部逐条比对）。
对照的服务端（不是基线，但决定契约是否成立）：`server/slay_web/{app.py,session.py}`；契约文档 `docs/PORT-CONTRACT.md`。
行号为当前工作树（2026-12-07）实测；未跑 pnpm / git / GUI，未改动任何源码。

## 结论

**action 与帧字段的逐条比对基本是对的**：`actions.ts` 的 37 个 action 名与 `session.py:412-789` 的分派分支可一一对上（`preview` 有别名说明）；`frames.ts` 里 route / briefing / facility / closed 的字段名与 `emit(...)` 的关键字逐字一致；`deck.ts` 的 Cue 表、75ms 节流、悬停 0.28×、静音偏好、`SetTheme` 只在换曲时重开源也都按行抄对了。
**垮在「没有接线」这一层**，而且全是**沉默缺失**（编译过、props 对、就是没有效果）：

1. `stage3d/`（437 行，5 文件）**整棵没人 import**；真正跑的是 `screens/setup/CommanderScreen.tsx` 与 `screens/primal/Preview.tsx` 各写的一份桥，两份都用**相对路径** → `/session/<run>/theme/...` 一律 404，页面永远不说话。
2. `CommandDeck` 只有 `loadAudio` 与三处 `click` 在跑：**没有一处 `setRace`**（`currentRace` 恒为 terran）、**没有窗口失焦停乐**（`AudioHost` 只绑 focus/blur，切标签页不算 blur）、**没有静音按钮接线**（`Hud.onAudio` 无人传，`audioLabel` 写死「静音」）。
3. 帧层：`launch accepted=false` 不播 Error、不弹「当前无法启动该关卡。」；`error` 帧不收会话，而 `NoticeBridge` 对同一条 notice 会在**之后任意帧**到达时重复弹。

计数：**严重 8 条 · 中等 13 条 · 轻微 14 条 · 缺失项 11 条**。

> 口径说明：PORT-CONTRACT 已处理 `docs/frames/*.json` 改键名（`developerBattleKeys`），所以 `developerBattles` 的 id/title 形状只记为待确认。

---

## 严重（会静默出错 / 核心功能不可用）

### S1 `stage3d/` 整棵死代码，且其中一条逻辑与基线不等价
- 前端：`stage3d/Bridge.tsx`（255 行）、`messages.ts`（92）、`useStage.ts`（81）、`Fallback.tsx`（33）在 `apps/web/src` 全仓**零 import**（`grep -rn stage3d src` 只命中它自己的注释）。真正在跑的是 `screens/setup/CommanderScreen.tsx:76-120`、`screens/primal/Preview.tsx:38-157`。
- 基线：`PrimalChamber.xaml.cs:16,97` `preview = new PrimalPreview()`；`CommanderStage.cs:52-89`。两者是同一套「宿主 ↔ 页面」桥。
- 应该是什么：二选一 —— 删掉 `stage3d/` 并把它纠正的两条搬回 screens；或 screens 改 `import { PrimalPreview } from "../../stage3d/Bridge"`。现状两个组件各写一份桥，死的这份反而更接近基线。
- 不等价点：`Bridge.tsx:134-138` 的 `motion` 挂在 `useStage` 的 ready 队列上，而 `useStage.ts:45` 只在 `connecting` 时排队 —— **页面先 ready、再切 motion=false 时这条消息被丢弃**；`CommanderStage.cs:148-157` 的 `Post` 是无条件写入，`:151` 的 `Command("motion", moving)` 随时生效。
- `Bridge.tsx:28` `HANDSHAKE_MS = 3000` 自称「原版是 40 秒」（`CommanderStage.cs:55,90`），浏览器 iframe 实际首帧未测（见待确认 3）。

### S2 3D 页面用相对路径：`/session/<run>/…` 下请求全部落空
- 前端：`screens/primal/Preview.tsx:15` `const SCENE = pub("theme/Commanders/primal/scene.html")`；`screens/setup/CommanderScreen.tsx:97` `fetch("theme/Commanders/stage.html")`、`:103` `<base href="theme/Commanders/">`。
- 基线：`PrimalPreview.cs:11-12` 是**绝对** `Host/Page`（`https://primal.spire.example/Theme/Commanders/primal/scene.html`），`:56-77` 按 host 前缀做资源白名单；`CommanderStage.cs` 同样用绝对 `https://` 地址 `Navigate`。
- 应该是什么：用 `ui/paths.ts:10` 的 `pub()` —— 该文件 `:4-5` 已写明「不用相对路径：/session/:run/route 下会被解析成 /session/theme/... 而 404（审计 a01 抓到的同类问题）」，**这两处是 a01 定过的坑又踩一遍**。
- 现状：dev 下 Vite SPA 回退回 `index.html`（HEAD 200 ⇒ `available=true`），iframe 再挂一份整个应用，`scene.js:42` 的 `chrome.webview` 首行即抛错 ⇒ 永不发 `ready`、也没有兜底（`useStage` 的 3 秒超时只在死代码里）；静态服务下 404。与审计 #19 S1 同根因：**不先修 stage3d 的接线，改 screens 哪一处都不生效**。

### S3 `currentRace` 永远是 terran：`SetRace` 没有调用方
- 前端：`audio/deck.ts:76` `currentRace: Race = "terran"`；`useAudio.ts:58-61` 有 `setRace`，但 `grep -rn setRace src` 只命中 `deck.ts`/`useAudio.ts` 自身。
- 基线：`CommandDeck.cs:58-62` `SetRace`，`:135-146` `ResolveKey` 用它选 `hover_{race}` / `click_protoss` / `click_zerg` / `upgrade_{race}`；`BridgeWindow.xaml.cs:79` 的 route 分派里就带着 `msg.race`（`session.py:399`）。
- 应该是什么：route 帧到达时（或 `Hud`/`RaceDock` 读 `frame.race` 处）调 `audio.setRace(frame.race)`。
- 现状：protoss/zerg 听到的是 terran 的音；更糟的是 terran 的 `push`/`nav`/`card` 源文件不存在（M10），所以 protoss/zerg 本该落到存在的 `click_*.wav` 的 Navigation/CommandCard 也一起没了 —— **四族一视同仁地没按钮音**。

### S4 `AudioHost` 没有窗口失焦停乐
- 前端：`audio/useAudio.ts:101-113` 只监听 `window.focus` / `window.blur`。
- 基线：`BridgeWindow.xaml.cs:27-28` `Activated += deck.SetActive(true); Deactivated += deck.SetActive(false);`；`CommandDeck.cs:114` `audible = active && !battle && !Muted`。
- 应该是什么：补 `document.visibilitychange`（`hidden` ⇒ `setActive(false)`）。
- 现状：浏览器里切标签页、最小化都不触发 `blur`，`useAudio.ts:96` 注释写「窗口焦点 = SetActive」但实现只覆盖一半 —— 用户在别的标签页时 BGM 一直在放，WPF 版此刻是静的。

### S5 `launch accepted=false`：不播 Error、不弹提示
- 前端：`shell/status.ts:46-49` `launch` 分支只处理 `accepted === true`，false 返回 `null`；`shell/frameRoutes.ts:55-57` 只有注释「accepted=false 额外弹提示，不切屏」，无实现；`grep -rn 'deck.click("Error")' src` 0 命中。
- 基线：`BridgeWindow.xaml.cs:115` `if(!accepted){deck.Click(ClickCue.Error); ShowNotice("当前无法启动该关卡。");}`。
- 应该是什么：`accepted === false` 时 `deck.click("Error")` + `showNotice("当前无法启动该关卡。")`（`ui/notify.tsx` 已有）。

### S6 `error` 帧不收会话；`notice` 帧被重复弹
- 前端：`shell/frameRoutes.ts:87-89` 把 `error` 与 `notice` 合进 `default`（注释「提示框另走 NoticeBridge」）；`ui/notify.tsx:43-52` 每次 store 推送都读**当前** notice，无 seq 比对。
- 基线：`BridgeWindow.xaml.cs:111-114` `case "notice": …ShowNotice(msg…, "航线"); case "error": throw new IOException(msg…);` —— `error` 是**异常出口**，由 `:120` 的 catch 收掉会话、`:121-123` 回主菜单。
- 应该是什么：`error` ⇒ 关会话 + 回 `/home` + 弹「群岛会话」；`notice` 每条 seq 只弹一次。
- 现状（可复现）：store 里 notice 一直保留（`store.ts:60-61`），之后**任何** route / console / choices 帧都会让 `NoticeBridge` 再弹同一条。`notify.tsx:12` 的去重只对「栈顶就是同一句」有效。

### S7 读档槽位交接断路（`props.slot` 整条悬空）
- 前端：`session/client.tsx:24-29` 收 `slot`，`App.tsx:78` 只传 `run`；`screens/saves/index.tsx:311` `session.send({action:"save_slot", name})`，而 `/saves` 下 `client.tsx:33-40` 提前 return，`handle.current` 为 null ⇒ `client.tsx:64-66` `void handle.current?.send(...)` **静默丢弃**；`:355-360` 写 `ss:pendingSlot` —— **全仓无人读**（`grep -rn pendingSlot src` 只有写）。
- 基线：`BridgeWindow.xaml.cs:51` `EnterCampaign(Save save, string slot=null)` → `:60` 槽位进子进程参数；`:122` `resumeSlot` 换槽重启。
- 应该是什么：读档走 `/session/:id/route?slot=…`（或读 `ss:pendingSlot`）并在 `App.tsx` 传给 `SessionProvider`。现状 `connect.ts:128` 的 `opts.slot ? {slot}` 永远不成立。

### S8 404 一律重置 `after=0`，且状态条先切回「正在连接…」
- 前端：`session/connect.ts:146-149` `if (err instanceof ApiError && err.status === 404 && sid) { sid = null; lastSeq = 0; }`；`:124-131` 重开时先 `setStatus("connecting")`。
- 服务端：`server/slay_web/app.py:47-50,61-65` 会话池无此 sid / 路由段不匹配都是 `KeyError` ⇒ 404；`:111-113` 进程退出后**先交 closed 帧、之后一路 410**。
- 应该是什么：404 后**保留** `lastSeq`（`server/slay_web/session.py:42-44` 的 `read(after)` 按绝对 seq 定位，`connect.ts:117` 的 `next > lastSeq` 兜底正是为此）；只有确认不再有该 sid 才重建。
- 现状：任何 404 都丢续读位置 + 状态条闪回「正在连接本局群岛服务器…」（`status.ts:37-38` 的 phase 优先级又让它一直显示连接中）。

## 中等

### M1 `loadAudio` 忽略构造参数 `base`：`push/nav/card` 写死 `/assets/sounds/`
- 前端：`audio/deck.ts:121-124` `const assets = "assets/sounds/"`（不走 `this.prefix`）；`:132` 的 12 条走 `this.prefix + "Audio/"`。
- 基线：`CommandDeck.cs:37-45` `LoadAudio(string assets, string theme, …)`，`assets` 由调用方给；12 条走 `Path.Combine(AppContext.BaseDirectory,"Theme","Audio")`。
- 应该是什么：三条按钮音的根也走构造参数，否则 `createDeck(base)` 只影响音乐与 `Audio/`。
- 另：`deck.ts:107-115` `registerCue` 无条件 `cues.set`，404 只置 `slot.failed`（`:112`），并非 `README.md:56` 说的「从表里划掉」—— 行为等价（`:246` 会 return），表述不符。

### M2 静音偏好两份真相
- 前端：`audio/deck.ts:18` 两个键；`:35-44` 读时 `cfg.muted` 永远被 `localStorage.getItem(STORAGE.muted) !== null` 覆盖；`:46-54` 写时 `cfg` 里又存一份 `muted:false`。
- 基线：`CommandDeck.cs:14-17` 文件在即静音（只有一份）。
- 应该是什么：只留 `STORAGE.muted`，`cfg` 里不再出现 `muted`；`toggle()`（`:204-208`）与 `CommandDeck.cs:127-133` 等价，这一点是对的。

### M3 `useAudio` 暴露 7 个方法，实际接线只有 2~3 个
- 前端：`useAudio.ts:42-51`；`toggle`（`:78-81`）全仓 0 调用；`Hud.tsx:291-292` 的按钮 `disabled={!onAudio}` 且无人传 `onAudio`，文案 `{audioLabel ?? "静音"}` 恒为「静音」。
- 基线：`BridgeWindow.xaml.cs:22` `Audio.Content=deck.Muted ? "开启声音" : "静音"`；`:43` `SwitchAudio` 调 `deck.Toggle()` 后立刻改文案。
- 应该是什么：`shell/SessionChrome.tsx:28` 给 `Hud` 传 `onAudio` 与 `audioLabel`。供给侧的 `toggle`/`muted` 已就绪，缺口在外壳。

### M4 54 顶栏与 51 RaceDock 都不给内容让位（面板最后 51px 被盖住）
- 前端：`shell/SessionChrome.tsx:26` 外框 `position:absolute;inset:0;zIndex:3`，`:30-39` 的 `JourneyDock` `bottom:0` —— **压在 content 之上**；`shell/panels.ts:19` 只有 `TOOLBAR_HEIGHT = 54`，`:29-40` `panelBox` 的 `room/market/facility/bag` 一律 `bottom: 0`，**51 这个值在 shell 里根本不存在**。
- 基线：`BridgeWindow.xaml:466` `RaceDock Grid.Row=2 Height=51`（`MainViews` 的第 2 行），`:171/231/262` 的 `Market/FacilityPanel/BagPanel` 是 `RowSpan=2 Margin="0,54,0,0"` ⇒ 它们的可用高度 = 窗高 − 54 − 51。
- 应该是什么：`panelBox` 返回 `bottom: 51`（新常量 `RACE_DOCK_HEIGHT`），或把 dock 改成 grid 的第三行而不是绝对定位。现状：商店/设施/军备库/帝国财政的底部 51px 永远被导航条盖住 —— 这是「组件在、props 对、没有一条规则负责留位」的典型。

### M5 `SessionChrome` 按当前路由决定挂不挂顶栏，与基线按 `Route.Visibility` 不同
- 前端：`shell/SessionChrome.tsx:24` `if (!run || !route || screen === "route" || screen === "story") return null;`。
- 基线：`BridgeWindow.xaml:466` `Visibility="{Binding Visibility,ElementName=Route}"`，顶栏（`:54-87`）是 `Route` DockPanel 的第一个子 —— **Route 可见就一直在**，与「当前屏」无关（`:69/92` 只在 route 帧里改 Route 可见性）。
- 现状：`/session/:run/setup`（`App.tsx:92` 注册了）与 `/session/:run/console` 不挂，`/session/:run/saves` 挂 —— 四个局内路由三种处理。

### M6 `ChoicesFrame.navigation` / `refresh` 的类型与 `session.py` 不符
- 前端：`protocol/frames.ts:132-134` `navigation?: boolean`；`:135` `refresh?: boolean`。
- 基线：`session.py:358-359` `navigation=[dict(id=f"page:{target}",title=label) …]` —— **数组**；`refresh` 只作为 action 出现（`:484`），不出现在任何 `emit("choices",…)`。
- 应该是什么：`navigation?: { id: string; title: string }[]`；`refresh` 删掉。类型造了不存在的字段，消费方按 boolean 判断就会永远走 false。

### M7 `status.ts` 整族没有消费者：状态条永远空
- 前端：`shell/status.ts:25-52` 的 `STATUS_TEXT`/`statusText`/`nextBattleLock` 除测试（`shell/__tests__/shell.test.ts:25-26,66,114-120`）外 0 命中；`shell/SessionChrome.tsx:28` 渲染 `<Hud frame title/>` **没有传 `status`**（`Hud.tsx:146-159` 收 `status`）。
- 基线：`BridgeWindow.xaml:84` `Status` 在 54 顶栏里；`:58/92/169/41` 四处赋值（`status.ts:6-11` 自己抄对了行号）。
- 应该是什么：`SessionChrome` 把 `statusText(last frame, phase)` 传给 `Hud.status`；`phase` 应由 `SessionProvider`（`client.tsx:47-50` 的 `onStatus`）落到 store。

### M8 `panels.ts` 整套显隐状态机 + `RouteResult.overlay` 没有消费者
- 前端：`shell/panels.ts:43-74` `applyPanels`、`:77-79` `closePanels`、`:82-84` `visible`，`frameRoutes.ts:34-39` 的 `RouteResult.overlay` —— 全仓除测试外 0 调用。
- 基线：`BridgeWindow.xaml.cs:55/69/121` 的显隐**每一帧都执行**（`:69` 一次关五个面板，`:121` finally 再关一次）；`:135` `BriefingPanel RowSpan=3` 是盖住全局的叠层。
- 现状：显隐改由路由（`App.tsx:93-101`）切 URL 决定，于是「简报盖住全局」「save_prompt / effects / event_detail 是 ToolWindow（`OverlayPanel`）」在浏览器里都退化成切屏，`overlay` 字段空转。

### M9 `/assets/sounds/` 整个目录不存在：terran 的按钮音全哑
- 前端：`deck.ts:120-124` 三条 `assets/sounds/ui_*select.wav`；`apps/web/public/assets/` 下只有 `commanders/ icons/ planets/ item_btn_icons.json` 与若干 png，**没有 `sounds/`**。
- 基线：`CommandDeck.cs:41-45` 从调用方给的 `assets` 根取；PORT-CONTRACT §8.4 已写明「`sounds/` 仍然不存在 → 继续走 AssetImage 占位，不做特例」。
- 应该是什么：`scripts/sync-assets.py` 把 `slay_assets/sounds/*` 一并同步进来（或删掉三条登记）。现状不是「素材缺失」而是「同步脚本没覆盖 sounds/」，所有 terran 的 Push/Navigation/CommandCard 静默无声。

### M10 `audio/README.md` 与实现互相打脸（文档即规则）
- 前端：`README.md:45-48` 记「放行条件照抄」「找不到键先查 ResolveKey 再退回 push」—— 实现 `deck.ts:235-248` 一致；但 `README.md:56` 的「404 后该 key 从表里划掉」（实现不删，见 M1）、`README.md:87` 的「减少动态效果 ⇒ 悬停节流 1200ms」（`deck.ts:296-298`，**源码没有这条**）没有进「已知差异」表，而在正文里被写成「无障碍补丁」。
- 基线：`CommandDeck.cs:151-156` 只有 75ms 条。
- 应该是什么：把 `hover 1200ms` 与 failed-key 两条写进 README「已知差异」1-4 号，并让代码与文字一致。

### M11 `frames.ts` 与 `session.py` 的字段对照（正常项也留档）
- `RouteFrame`（`frames.ts:36-65`）vs `session.py:394-407`：24 个键逐个对上；`developerEvents`（`:201` 的 `{id,title}`）与 `developerBattles` 的 `{id,title}` 记**待确认 1**。
- `BriefingFrame`（`:147-170`）vs `session.py:220-226`：`preview/mission/title/english/world/canSkip/floorToken/race/sector/floor/difficulty/kind/reward/credits/factors/equipment/events/checkpoints` 全对。
- `FacilityFrame`（`:177-197`）vs `facility.py:89-143` + `session.py:546` 的 `running=…`：全对。
- `GearSlot`（`:68-73`）vs `session.py:388-391`：`name/icon/detail/counter` 全对。

### M12 `connect.ts` 的发送队列会丢动作
- 前端：`connect.ts:100-105` `flush()` **先 `queue.shift()` 再 `await api.actions(...)`**；`:131` 首次连上时 `await flush()` 抛错 ⇒ 冒泡到 `:138` catch，那一条已被移出队列、**永久丢失**。`:166-177` 的注释承诺「留在队列里，下一轮 live 时补发」。
- 基线：`BridgeWindow.xaml.cs:125` `Send` 是 `client?.StandardInput.WriteLine(...)` 带 `Guard`，动作不会因一次写失败静默消失。
- 应该是什么：成功后再出队（`const a = queue[0]; await api.actions(...); queue.shift();`）。

### M13 `deck.setActive` 在 ready 前也改状态，与源码的 `SyncPlayback` 早退不同（等价，留档）
- 前端：`deck.ts:167-170` 改 `active` 再 `syncPlayback()`，`:190-191` `if (!this.ready) return;`。
- 基线：`CommandDeck.cs:99-103` 同形，`:113` `if (!ready) return;` —— 一致，**本项无问题**，列在这里是为了说明「音频层的状态机是对的，缺的是调用方」。

## 轻微

### L1 `.ss-skin-label` 的 `padding: inherit` 在层叠上等于 0（辐射全仓按钮）
- 前端：`styles/base.css:76-86` `.ss-skin-label { position:relative; display:inline-flex; align-items:center; justify-content:inherit; width:100%; height:100%; min-width:0; text-align:center; padding: inherit; }`；`.ss-skin`（`:69-74`）自己 `padding: 0`。
- 基线：`BridgeWindow.xaml:11-15 / :42-43 / :345` 的 `<ContentPresenter Margin="{TemplateBinding Padding}"/>` 用的是模板内**自值**，不是 CSS 的 inherit 语义。
- 应该是什么：`padding: inherit` 在层叠里取**父元素计算值**，父元素 `.ss-skin` 是 0 ⇒ 标签拿到 0。控件把 XAML 的 `Padding` 写在外壳上（`ui/actions.tsx:76-88` 的 `useMediumRoot` 给 `4px 9px`），于是**按钮文字没有内缩**。这正对上「`.ss-skin-label` 没有 CSS 规则导致文字全错位」那条：现在有规则，但这条规则等于没有。
- 修法：由控件把 XAML 的 `Padding` 写成 CSS 变量，`.ss-skin-label { padding: var(--ss-skin-padding, 0) }`；或让 `.ss-skin` 拿 padding、标签不拿。

### L2 `stage3d` 的两份 `note` 样式重复且一份是死样式
- 前端：`stage3d/Bridge.tsx:44-52` 与 `stage3d/Fallback.tsx:10-18` 同一组值写两遍（`left:12px/bottom:10px/padding:2px 6px/fontSize:12px/#a8c8da/rgba(7,17,27,0.55)`）；`Bridge.tsx:72` 的 `<StageFallback />` 从没传 `note` ⇒ `Fallback` 的 note 永不显示。
- 基线：无对应物（`PrimalPreview.cs` 只有 `Failed` 事件）。
- 应该是什么：合并成一份，或删掉 `Bridge.tsx:44-52`。

### L3 `useStage.ts:76` 用「没有 canvas 就算失败」代替 `NavigationCompleted.IsSuccess`
- 前端：`stage3d/useStage.ts:71-78` `if (!doc.querySelector("canvas")) fail();`。
- 基线：`PrimalPreview.cs:76` `core.NavigationCompleted += (_,e)=>{ if(!e.IsSuccess) Failed?.Invoke("模型页面未能载入："+e.WebErrorStatus); }`。
- 现状：页面若「加载成功但 canvas 由 JS 后插 / 在 shadow root 里」会被误判；两个真页面现在是静态 canvas，恰好成立（待确认 4）。

### L4 `?probe=1` 逃生口没按环境裁剪
- 前端：`shell/useScreenNav.ts:31-32`（注释还多缩进 2 格）：`if (new URLSearchParams(search).has("probe")) return;` —— 帧不再跳屏。
- 基线：无对应物。
- 应该是什么：用 `import.meta.env.DEV` 包起来，别让线上任何人加参数就能让整个应用不响应帧。

### L5 局内 `save_prompt` / `effects` / `event_detail` 的 overlay 空转（与 `screens/saves` 的重复实现）
- 前端：`frameRoutes.ts:27` 把三者列进 `OverlayName`；`screens/saves/index.tsx:306` 另用 `useLatest("save_prompt")` 自己弹窗。
- 基线：`BridgeWindow.xaml.cs:93` `ManualSaveDialog`、`:97` `ShowEventDetail`、`:98` `ShowEffects` 都是 `ToolWindow`（`OverlayPanel.cs:26-35`）。
- 现状：局内 `save_prompt` 帧没有渲染者；`/saves` 屏另弹一套（审计 #04 严重项）。

### L6 `ACTION_NAMES` 少 4 个动作名，且门禁抓不到
- 前端：`protocol/actions.ts:231-239` 37 个名字；类型里（`:149-164`）有 `buy`/`lock_tech`/`reroll_shop`/`shop_service`，但数组里**没有**这 4 个；`session.py:582` 的 `if action in ("shop","buy","lock_tech","reroll_shop","shop_service")` 是 5 条。
- 应该是什么：数组补 4 条。`scripts/check-protocol.py:70` 只扫 `action: "x"` 字面量，所以门禁不会报。

### L7 `session/store.test.ts` 的用例名与断言是旧值（200 vs 650）
- 前端：`store.ts:58` `.slice(-650)`；`store.test.ts:22-28` 用例名「console 累积并截到 200 行」，断言 `toHaveLength(200)` 且压了 205 行 —— `.slice(-650)` 对 205 行原样返回 ⇒ 断言应为 205，**按静态推导这条测试应当红**（待确认 7）。
- 基线：`OptionsDialog.cs:160` 650 行；`screens/console/index.tsx:23` `MAX_LINES = 650`。

### L8 `connect.ts`（185 行）零测试
- 前端：`session/client.test.tsx:29-40` 只有「无 run 不请求」一条；410 / 404 / 退避 / 队列全无覆盖。
- 应该是什么：至少补 410 与 404 两条（它们各对应一个端到端的收会话路径）。

### L9 简报的「全窗叠层」只在注释里，`RouteResult.overlay` 的语义与基线不同
- 前端：`frameRoutes.ts:58-60` `{...stay, overlay: "briefing"}`、注释引 `Briefing.cs:40 / xaml:135 RowSpan=3`。
- 基线：`BridgeWindow.xaml.cs:94-96` `case "briefing": ShowBriefing(msg); break;`；`:135` `BriefingPanel RowSpan=3 Panel.ZIndex=4`。
- 现状：真实行为是切到 `/story`（审计 #11 已判「不是全窗模态」），这里的 overlay 无宿主（同 M8）。

### L10 `DEFAULT_AUDIO` 的 32 / 20 未与 `DisplayOptions.cs` 出厂值核对
- 前端：`audio/deck.ts:29` `{ volume: 32, music: 20 }`。
- 基线：`DisplayOptions.cs:14-16, 28-32`（本次未读，待确认 5）。

### L11 `shell/index.ts` 的 `export *` 把 `isCards` 从两处导出
- 前端：`shell/index.ts:1-2` `export * from "./frameRoutes"; export * from "./panels";`；`frameRoutes.ts:93` 又 `export { isCards }` 转发 `panels.ts:87` —— ESM 里同名星号导出不报错、按顺序取一个，调换行序即换实现。
- 应该是什么：删掉 `frameRoutes.ts:93` 的转发。

### L12 `closePanels()` 与会话结束的 finally 不一致
- 前端：`shell/panels.ts:76-79` 返回 `only("main")`。
- 基线：`BridgeWindow.xaml.cs:121` 还 `Route.Visibility=Collapsed; Landing.IsEnabled=true;` 并回主菜单 —— 会话结束**连 Route 一起收**。
- 现状：`closePanels` 无调用方（M8），只记语义偏差：真正的「会话结束」现在只会让 `frameRoutes.ts:41` 的 `closed` 帧走 `default`（什么都不做）。

### L13 卸载后 `onStatus` 仍能改全局 store
- 前端：`session/client.tsx:47-50` 的 `onStatus: (s) => frames.setConnected(...)`；`connect.ts:157` `void loop()` 在 `close()`（`:178-184`）之后仍可能走一轮 `setStatus`（`disposed` 只在 `:122` 判），把 `connected` 改回 true。
- 应该是什么：`onStatus`/`onFrame` 里先判 `disposed`。

### L14 `session/connect.ts:117` 的 `next` 语义与 `server` 的 `next` 不一致
- 前端：`handle(...)` 先把每帧 `lastSeq += 1`，再用 `if (next > lastSeq) lastSeq = next`。
- 服务端：`server/slay_web/session.py:38` `self.next += 1`（每帧一次），`:114` 返回 `{"next": item.next, "frames": frames}` —— 是**下一帧的 seq**。前端按「帧数」递增、再取 `max` 兜底，两者在缓冲未丢帧时相等；缓冲丢帧（`BUFFER_LIMIT=5000`，`:37`）时前端的 `lastSeq` 小于服务端 `next`，被 `:117` 拉齐 —— 这段是对的，但不是自证，靠巧合（`frames.ts:15` 的注释「seq 是 HTTP 层加的递增序号」与实现一致）。记档。

## 缺失项（导出了、props 对了、没有任何 CSS 规则 / 调用让它生效）

| # | 缺什么 | 证据（前端 ↔ 基线） |
|---|---|---|
| D1 | 没有任何屏渲染 `stage3d/` 的组件 | `stage3d/*` ↔ `PrimalPreview.cs:9-92`、`CommanderStage.cs`（S1） |
| D2 | `.ss-skin-label` 的内缩实际为 0 | `styles/base.css:85` ↔ XAML `TemplateBinding Padding`（L1） |
| D3 | 51px RaceDock 的让位常量在 shell 里不存在 | `shell/panels.ts:19,29-40` ↔ `BridgeWindow.xaml:466`（M4） |
| D4 | `Hud.status` 没有消费者 | `shell/status.ts:25-52`、`SessionChrome.tsx:28` ↔ `BridgeWindow.xaml:84`（M7） |
| D5 | `deck.toggle()` / `onAudio` 没有消费者 | `useAudio.ts:78-81`、`Hud.tsx:291-292` ↔ `BridgeWindow.xaml.cs:22,43`（M3） |
| D6 | `setRace` 没有消费者 | `deck.ts:138-140` ↔ `CommandDeck.cs:58-62`（S3） |
| D7 | 窗口失焦停乐没有规则 | `useAudio.ts:101-113` ↔ `BridgeWindow.xaml.cs:27-28`（S4） |
| D8 | `overlay` / `applyPanels` / `closePanels` / `panelBox` 没有消费者 | `frameRoutes.ts:34-39`、`panels.ts:29-84` ↔ `BridgeWindow.xaml.cs:55,69,121`（M8） |
| D9 | `launch accepted=false` 的 Error 音与提示没有实现 | `status.ts:46-49`、`frameRoutes.ts:55-57` ↔ `BridgeWindow.xaml.cs:115`（S5） |
| D10 | `error` 帧「收会话」没有实现 | `frameRoutes.ts:87-89`、`ui/notify.tsx:43-52` ↔ `BridgeWindow.xaml.cs:114,120-123`（S6） |
| D11 | `props.slot` 通路整条悬空、`ss:pendingSlot` 无人读 | `client.tsx:24-29`、`App.tsx:78`、`saves/index.tsx:360` ↔ `BridgeWindow.xaml.cs:51,60,122`（S7） |

补充：`protocol/frames.ts:213-221` 的 `GenericFrame` 声明的 `shop/inventory/mengsk_*/primal/event_detail/effects/developer_shop` 在 `session.py` 里**都确实 emit 过**（`:508/512/534/580/588/593/465/468`），兜底合法，不算缺失。

## 待确认清单（本报告无法定论，下一轮或 lead 裁定）

1. `developerBattles` / `developerEvents` 的 `{id,title}` 形状是否已被 PORT-CONTRACT 的 frames 改写覆盖（`session.py:201,398` vs `frames.ts:46`）。
2. `ChoicesFrame.navigation` 在 `supply_cache.py` 里是否也产出 boolean（`session.py:358-359` 是数组）。
3. `Bridge.tsx:28` 的 3 秒握手 vs `CommanderStage.cs:55,90` 的 40 秒：浏览器 iframe 实际首帧未测。
4. `useStage.ts:76` 的「无 canvas 即失败」是否会误判后插 canvas 的页面（现在两页都是静态 canvas）。
5. `DEFAULT_AUDIO` 的 32/20 是否等于 `DisplayOptions.cs:14-16` 的出厂值（本次未读该文件）。
6. `Fallback.tsx:5` 引用的 `theme/Blizzard/sc2_ui_coop_detail_background_dehaka.png` 是否真实存在于 `public/`（未逐个 stat）。
7. `store.test.ts:22-28` 是否在本机 CI 红（静态推导：205 行被 `.slice(-650)` 原样返回，`toHaveLength(200)` 失败；本次未跑测试）。
8. `Hud` 的 `status`/`onAudio`/`audioLabel` 三个 prop 与审计 #09 的「设置/资料/静音三入口永久禁用」是同一根因（外壳没接线）还是三处独立缺口 —— 需要 #09 的作者确认。
