# 全量验收 · 还差什么（PARITY-STATUS）

> 口径：以**当前最终构建**为准，12 条路由各出 1600×900 与 DPR=1.6（= 原版 2560×1600 同口径）两张图，
> 再回头逐条对照 `docs/parity/audit2/` 的 23 份报告与 10 个 align-* 的交付。
> 只读验收：除本文件外未改动任何源码；`apps/web/dist` 是验收时按门禁命令重建的构建产物。

- 验收时间：2026-12-07 22:00–22:30（+08:00）
- 构建：`apps/web` → `npx vite build`；快照 `star-spire/.acceptance/verify`（index.html sha256 前缀 `bb1b0f26ffcf1acf`）
- 服务：`python -m slay_web --fixtures --port 8830`（自建端口，**未触碰 8772**，验收后已 kill）
- 出图：24 张，`.acceptance/shots/<route>-1600.png` / `<route>-dpr16.png`（1600×900 / 2560×1440 像素）

---

## 0. 一句话结论

**能跑通的部分已经相当接近基线**：12 条路由全部 200、零 404、零 console 报错（primal 除外），
54 顶栏 + 51 RaceDock 已提升为全局外框，帧路由改成「最新一帧」，存档槽位交接也接上了。
**但还不是「可发布」状态**：门禁里 `tsc` 在本轮中途由 0 错变成 34 错（工作树被并发改动），
`server/selfcheck.py` 红在最后一步，primal 的 3D 预览仍然 4 条 404，顶栏「资料 / 设置」仍是死钮。

---

## 1. 门禁结果（本机实跑）

| 门禁 | 命令 | 结果 |
|---|---|---|
| 类型 | `cd apps/web && node ./node_modules/typescript/bin/tsc --noEmit -p tsconfig.json` | **先 0 错，后 34 错**（见 §5 N1，工作树在验收期间被改写） |
| 构建 | `npx vite build` | ✅ built in 8.54s |
| 零 404 | `node scripts/_404.mjs`（改指 8830） | ✅ 12 路由 **零 404** |
| 服务自检 | `python server/selfcheck.py` | ❌ **EXIT=1**，卡在最后一步 `after-close`（`ConnectionResetError`），见 §5 N2 |
| 协议 | `python ../../scripts/check-protocol.py` | ⚠️ 2 个 OK + 2 个 WARN（前端未接 `inspect` 动作；未处理 `closed/developer_shop/error/notice/ready` 帧） |

`check-protocol` 的 WARN 里，`closed` 与 `error` 是**真缺口**（见 §4 M/20-S5），其余是「还没移植」。

---

## 2. 12 条路由 · 逐屏结论

图集：`.acceptance/shots/`。下表「剩余」= 该屏审计条目 − 本轮已用代码/截图**确认修好**的条目；
**未复核的条目一律计入剩余**（宁多不少）。

| # | 路由 | 对应报告 | 条目 | 已确认修好 | 剩余 |
|---|---|---|---|---|---|
| 1 | `/home` | 01-home | 29 | S1 FactionAccent（`applyDisplay` 已接）、M1 图走 `pub()`（背景三层齐全）、S3/S4 复核一致、M2/M2′ 自撤 | **24** |
| 2 | `/setup` | 02-setup-lobby + 03-setup-flow | 43 | S1 两处 ARGB 色值（信息框已是深蓝，不再泛红） | **42** |
| 3 | `/saves` | 04-saves | 6 | 1 槽位接口（`api.slots` + server 路由在）、2 槽位交接（`shell/pendingSlot.ts` + `App.tsx:84 slot=`）、3 手动存档渲染者（`shell/ManualSave.tsx`） | **3** |
| 4 | `/settings` | 05-settings | 20 | — | **20** |
| 5 | `/session/:run/console` | 06-console | 34 | S1 三扇窗已浮窗化（截图：控制台叠在星图上，URL 仍是 route） | **33** |
| 6 | `/session/:run/route`（星图） | 07-route-chart | 24 | S1 滚轮方向（`Chart.tsx:155 -event.deltaY`）、S2 running 只锁节点不锁平移缩放 | **22** |
| 7 | 星图节点 | 08-route-node | 14 | — | **14** |
| 8 | 54 顶栏 / 51 dock | 09-route-hud | 19 | S2 顶栏全局化（`shell/SessionChrome.tsx`）、S7 静音钮接了 `audio.toggle` | **17** |
| 9 | 事件屏 | 10-story-encounter | 17 | — | **17** |
| 10 | 战前简报 | 11-story-briefing | 18 | — | **18** |
| 11 | 奖励卡 / 选项 | 12-story-rewards | 19 | — | **19** |
| 12 | `/session/:run/shop` | 13-shop-market | 19 | S1 屏内已有顶栏 + dock | **18** |
| 13 | 开发者商店 | 14-shop-developer | 17 | — | **17** |
| 14 | `/session/:run/inventory` | 15-inventory | 33 | S1/S2 顶栏 + dock 到位 | **31** |
| 15 | `/session/:run/facility` | 16-facility-core + 17-facility-others | 33 | S1/S2 外壳与 dock（德哈卡仍是独立路由） | **31** |
| 16 | `/session/:run/mengsk` | 18-mengsk | 12 | 顶栏在 | **12** |
| 17 | `/session/:run/primal` | 19-primal | 20 | S2 腔体已让出 54px（截图顶栏可见） | **19** |
| 18 | 全局路由 | 20-routing | 28 | S1 取「最新一帧」（`FrameRouter` 用 `last`）、S3 顶栏、S4 dock（部分：只有 4 项）、S6 槽位交接 | **23** |
| 19 | 贴皮控件 | 21-ui-controls | 20 | — | **20** |
| 20 | 会话内核 | 23-core-client | 13 | S3 `setRace`（`SessionChrome` setRaceFromFrame） | **12** |

**合计剩余约 430 条**（其中严重级约 45 条）。条目数按各报告内 `###` 分节计，06/07 按严重/中等/轻微逐条编号计。

### 逐屏要点（只写本轮看得见或读得出来的）

- **home**：主菜单结构、背景、字色都对；**S2 MenuPlate 斜切战役框仍未做**（`ui/links.tsx` 只有 Marker+Rule+Label，
  截图里按钮就是一列文字 + 一条细线）。`读取旅程` 在 fixtures 下是灰的（无常驻会话，符合预期）。
- **setup**：选角页信息框、遗物卡、按钮排布与基线接近；**遗物/单位详情浮窗仍缺**（点卡片无浮窗）。
  右下 3D 舞台退化成「模型暂时无法播放，已显示指挥官立绘」——兜底在，但 3D 本身没起来。
- **saves / settings**：saves 的四个分类页签、旅程名、读取/取消都在。settings 的六个页签在，
  **点「取消」会直接离开本页**（`settings-1600.png` 的空白页就是点取消后的落点，属于 05-S4 同类）。
- **route**：54 顶栏 + 扇区页签 + 自由选关/触发事件 + 底部 dock 齐全；**顶栏「资料」「设置」仍是灰的**
  （`SessionChrome.tsx` 只传了 `onAudio`，没传 `onWiki/onSettings`）——这是 a09-S1/a20-S7 的残留。
- **shop / inventory / facility / mengsk / primal**：五屏都有 54 顶栏 + 51 dock（本轮已修）。
  但 **dock 只有 4 项（星图/商店/军备库/佣兵事务所）**，mengsk 屏拿不到「帝国财政 / 帝国政策」两个入口
  （a18-M7、a20-S4 的残留后半段），mengsk 屏内也没有自己的页签。
- **primal**：顶栏在，内容区正常；**3D 预览 4 条请求全 404**，页面报 `无法读取模型清单 asset-manifest`
  （a19-S1 / a23-S2，仍未修）；底栏 `撤销更改 / 确认改造` 目前是纯文本，不是按钮。
- **console**：已是浮窗（a06-S1 修好），但**窗口只有约 300×500**，基线 `ToolWindow("控制台与运行日志",820,520)`；
  且深链 `/session/demo/console` 会把 URL 改回 `/session/demo/route`。
- **story**：简报层**没盖住 54 顶栏**（截图里顶栏仍露出），a11-S1 未修。

---

## 3. 本轮新发现（前 23 份审计里没有的）

**N1 · 工作树在验收期间被改写，`tsc` 从 0 错变 34 错。**
22:03 的 `tsc --noEmit` 是 0 错；22:13 起同一命令报 34 错，且两次运行报错的屏不同
（先 `inventory/index.tsx` 的 `InventoryFrame` 没导出，再 `mengsk/index.tsx` 与 `primal/*` 的类型断言崩），
22:20 又变成 `Genome.tsx / Market.tsx` 一片 `Json` 收窄错误。→ **没有「最终构建」可验收**，
必须先让所有改写落到一个静止的树上，重跑门禁再重出一次图（本轮图集对应 22:03 那次构建）。

**N2 · `server/selfcheck.py` 红在最后一步，但服务本身是对的。**
`closing` 之后的 `after-close` 期望 410，实际拿到连接被重置（客户端 `ConnectionResetError`）。
手工用 curl 复现同一序列（close → drain → 再 GET）返回 **410 `{"error":"会话进程已退出"}`** 正确。
→ 这是**竞态**：会话进程退出与 tombstone 之间有一段窗口，请求正好落在里面就会重置连接。
自检因此不可用作门禁，建议：服务端保留 tombstone 到 DELETE，或自检这一步加重试。

**N3 · `?probe=1` 与正常访问的解构路径不同，出图别带它。**
第一轮 24 张带了 `?probe=1`（audit20-L5 说它会关掉帧跳转），第二轮不带；两轮 UI 状态不一致。
**本报告与图集一律不带 `probe`**，后续出图也应如此。

**N4 · `save_prompt` 浮窗曾「自己弹出来」。**
22:04 那轮 24 张图里有 14 张（route/story/shop/inventory/facility/mengsk/primal/console × 2 视口）
在**没有任何点击**的情况下压着「手动存档 / 存档名称 / 第3层·欢迎来到丛林」模态，把整屏压暗。
冻结快照（22:03 构建）复现不出来，fixtures 里也没有 `save_prompt` 帧，故**判定为待复核**；
但代码里确有成因：`shell/ManualSave.tsx:19` 把 `latest.save_prompt` 解构出来当依赖 ——
`latest` 是「按 event 归档」的，一旦来过一次 `save_prompt`，**之后任何一帧刷新都会把它重放一次**。
最小修法（三行，未落地，本任务是只读）：
```ts
const frame = last?.event === "save_prompt" ? last : null;   // 只认「刚到的这一帧」
...
}, [count, last, send]);
```

**N5 · 控制台深链会把 URL 改写。**
`/session/demo/console` 打开后 `location.pathname` 变成 `/session/demo/route`（`data-screen` 同时有 `route` 与 `console`）。
浮窗语义对，但地址栏不可分享、刷新后回不到控制台。

**N6 · 军备库/商店的页签与卡片仍是 Fluent 默认皮。**
`inventory-1600.png` 的「全部陈列 / 分类查看」是 Fluent Tab 的样式（圆角、灰底），
a21（贴皮控件）要的那套 `SettingsTab / SettingsTabSelected` 没有落到这两处。

---

## 4. 可分派清单（按 screens 文件 → 谁改哪几条）

| 目标文件 | 要改的条目 | 来源 |
|---|---|---|
| `apps/web/src/screens/primal/*`（Preview.tsx / index.tsx / bits.tsx） | 3D 预览改走项目内可服务的路径（现在请求 `/Runtime/Archipelago/slay_dehaka_preview/model-preview/*`，server 没有这条路由）；`撤销更改/确认改造` 补按钮皮肤；`旋转·关` 随页签隐藏 | 19-S1/S3、19-M3/M4、新 N（4 条 404） |
| `apps/web/src/shell/SessionChrome.tsx` + `screens/route/Hud.tsx` | 传 `onWiki`/`onSettings`（顶栏「资料/设置」现在永久禁用）；dock 补「帝国财政 / 帝国政策」两项（mengsk）；菜单固定六项 | 09-S1、20-S7、18-M7、20-S4 |
| `apps/web/src/screens/story/*` | 简报层要盖到整窗（含 54 顶栏）；「查看航线/返回事件」文案与显隐；事件叠层语义 | 11-S1、10-S1/S2、20-M11 |
| `apps/web/src/screens/console/*` | 浮窗尺寸改 820×520（现在约 300×500）；关闭/Esc；深链不改 URL | 06 中等 1/2、新 N5 |
| `apps/web/src/shell/ManualSave.tsx` | 用 `last` 而不是 `latest.save_prompt` 做依赖（见 N4） | 20-M4、新 N4 |
| `apps/web/src/screens/settings/*` | 「取消」不应离开页面（改为回滚并留在本页）；Esc 分层 | 05-S4、05-M 系列 |
| `apps/web/src/screens/route/Chart.tsx` + `layout.ts` | 滚轮归一化 120、缩放按钮 ±140、换图保留倍率、居中偏移命中、自由选关复位、开发者事件两步 | 07 严重 2（已修）/3、中等 1/2/4/5 |
| `apps/web/src/ui/*`（贴皮控件层） | Tab/卡片的 `SettingsTab` 皮肤落到 inventory / shop；`natural` 缺省 −1 与 `.ss-skin` padding 冲突；禁用贴图 | 21-S1/S2/S3/M1-M6 |
| `apps/web/src/screens/{shop,developer}` | 器官卡「锁定科技」、FitTechCards 基准宽、ItemTip 皮肤、开发者页签/搜索框/按钮皮 | 13-M1/M2/M3、14-M2/M3/M4 |
| `apps/web/src/screens/{inventory,facility,mengsk}` | 顶栏已到位，剩卡片/浮窗/音效/页签保留等 | 15-M1…M11、16/17 余项、18-M1…M12 |
| `apps/web/src/shell/useScreenNav.ts` / `session/client.tsx` | `closed` / `error` 帧要断会话并回 `/home` | 20-S5、23-S6 |
| `server/slay_web/*` | 会话 tombstone 保留到 DELETE（修 selfcheck 竞态） | 新 N2 |

---

## 5. 最需要先修的 10 条（按「挡住验收 / 挡住玩家」排序）

1. **把树停下来重跑门禁**：`tsc` 现在 34 错（mengsk / primal / inventory），本轮图集对应的构建已不是最新源码。→ N1
2. **primal 3D 预览 404 ×4**（`asset-manifest / anatomy-map / external-organ-manifest`）：模型预览永远打不开。→ 19-S1 / 23-S2
3. **顶栏「资料 / 设置」死钮**：`SessionChrome` 只接了静音；局内没有设置与资料入口。→ 09-S1 / 20-S7
4. **简报层不盖顶栏**（story 截图可见），且 `briefing` 帧在 `/route` 上没有消费方 —— 星图上点关卡不会弹简报。→ 11-S1 / 20-S2
5. **dock 缺「帝国财政 / 帝国政策」**：mengsk 屏两条主线内容没有任何入口。→ 18-M7 / 20-S4
6. **控制台浮窗尺寸 300×500（应 820×520）+ 深链改写 URL**。→ 06 / N5
7. **`save_prompt` 重放**：一次 `save_prompt` 之后任何帧都会重开「手动存档」模态。→ N4 / 20-M4
8. **`closed` / `error` 帧不收尾**：会话断了仍停在旧星图，点什么都发不出去（协议检查也点名了 `closed/error`）。→ 20-S5 / 23-S6
9. **`selfcheck.py` 竞态**（after-close 连接被重置）：这条门禁现在不能用来判「服务正常」。→ N2
10. **settings「取消」直接离页**（空白页截图）：用户点取消就丢了整页状态。→ 05-S4

---

## 6. 方法与局限

- 出图：Playwright（Edge，headless）× 12 路由 × 2 视口，**不带 `?probe=1`**；
  每屏加载后等 3s，若 `/session/*` 上出现「手动存档」模态则点「取消」再拍（本轮快照未再出现，见 N4）。
- 逐条复核只覆盖了「严重 + 部分中等」：L 级条目（注释行号、1–3px 间距）没有逐条量像素，
  因此表中的「剩余」是**上界**。
- align-* 的交付物在本仓库里只剩 `apps/web/scripts/align-route.mjs` 与 `align-route-shots.mjs`
  （10 个 align-* 的其余部分没有以文件形式留下），所以「align 是否逐条落地」只能按现有代码复核。
- 未触碰 `8772`；验收用的 8830 已 kill。
