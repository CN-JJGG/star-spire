# 验收：迁移完成度判定（可机器复现）

`web/scripts/acceptance.py` 是这一项的**唯一判定口径**：只读、不写任何产品文件、只用标准库。

> **2026-12-06 更正**：下面正文写于工具刚建成时，「`developer_*` 未接线 / `developer_shop` 事件无 case」等条目**已过时** ——
> 开发者房间已迁成 `screens/developer`，四个动作全部接线（接线 37 / 白名单 7），`store.ts` 也处理了 `developer_shop` 帧。
> 正文保留为**当时快照**；现状以运行 `acceptance.py` 的结果与 `migration-status.md` 为准。
它把「迁移做完了没有」拆成 5 个可判定的项，逐项打印 `[PASS]/[FAIL]/[SKIP] 项 —— 依据`，最后一行
`ACCEPTANCE n/m`；任一 FAIL 退出 1。判定不靠回忆，跑一次就行。

## 怎么跑

```bash
python web/scripts/acceptance.py            # 判定表 + ACCEPTANCE n/m
python web/scripts/acceptance.py --json     # 机器可读（UTF-8，全量行都在里面）
python web/scripts/acceptance.py --strict   # SKIP 也算失败（当前快照会红，见下）
```

脚本以 `web/` 为根（`Path(__file__).resolve().parents[1]`），从任意目录调用都可以。
退出码：`0` = 全项 PASS；`1` = 有 FAIL，或 `--strict` 下有 SKIP。

## 判定项

| # | 项 | 规则 | 读数来源 |
|---|---|---|---|
| 1 | 屏幕对应 | 内置 Kivy 模块 → React 屏映射（抄自 `docs/migration-status.md` 的「界面模块」表）；逐条断言 React 路径存在；「明确不需要」的标 SKIP | `SCREEN_MAP` |
| 2 | 协议覆盖 | `actions.ts` 的每个 action 必须在 `screens/**` 或 `App.tsx` 里以 `action: "…"` 出现，否则必须进白名单（带原因）；`events.ts` 的每个 event 必须在 `session/store.ts` 的 `applyFrame` 有 `case`，`ready` 属传输层除外 | `actions.ts` / `events.ts` / `store.ts` |
| 3 | 共享控件纪律 | `screens/**/*.css` 里不许出现 `.card / .grid / .pages / .search / .lock` 这类通用块选择器；屏级覆盖必须写成 `.屏 .block-xxx` | 选择器解析（注释先去掉） |
| 4 | 门禁在场 | `web/.github/workflows/frontend.yml` 必须有 typecheck/build、check-protocol、smoke、unittest、e2e、baseline、file-size 这些步骤（子串匹配，缺哪个报哪个） | 工作流文本 |
| 5 | 文档在位 | `docs/` 下 11 份文档各抽查 1 个关键章节标题；`quality-report.md` 可缺（SKIP） | 文档正文 |

规则细节（写死在脚本里，改口径要同时改这里）：

- **屏幕路径**：`screens/home` 这种写法会依次尝试 `home` / `home.tsx` / `home.ts` / `home/index.tsx` / `home/index.ts`。
- **action 引用**：扫 `screens/**/*.ts*` 与 `App.tsx` 里的 `action: "…"` 字面量（`send` 的入参就是这个形状；对象先存变量再 `send` 也算，`Supplies.tsx` 就是）。
- **event case**：只扫 `applyFrame` 函数体内的 `case "…"`，别处同名的不算。
- **通用块**：类名**恰好**是那五个才违规 —— `.shop .block-search`、`.facility__grid` 放行。
- **门禁**：typecheck/build 要求两段都在（`build` + `typecheck/tsc/类型检查`），因为 `pnpm build` 本身就是 `tsc --noEmit && vite build`。

## 今天的真实输出（2026-12-05）

```
迁移完成度验收（只读）· D:\Code\Rust\HSCL\reference\战役与补丁\星际尖塔-开发\星际尖塔重构版\web
[PASS] 1 屏幕对应 —— 16/16 个 React 路径存在；2 个模块标 SKIP
    [SKIP] slay_catalog_ui.py —— 明确不需要：数据管线（SQLite/XML），不是界面
    [SKIP] slay_endless_ui.py —— 明确不需要：旧存档兼容适配器
[FAIL] 2 协议覆盖 —— action 43：接线 25、白名单 18、未处理 0；event 19：有 case 16、缺 2
    [PASS] actions.ts —— 43 个 action：25 接线 / 18 白名单 / 0 未处理
    [FAIL] events.ts —— 19 个 event：16 在 applyFrame 有 case / 2 缺 / 1 传输层除外
    [FAIL] event event_detail —— session/store.ts 的 applyFrame 没有对应 case
    [FAIL] event developer_shop —— session/store.ts 的 applyFrame 没有对应 case
[PASS] 3 共享控件纪律 —— 10 个样式文件，0 处通用块选择器
[PASS] 4 门禁在场 —— 7/7 道门禁在 web/.github/workflows/frontend.yml 里
[PASS] 5 文档在位 —— 11/11 个文档有抽查章节；1 个可缺文档 SKIP
    [SKIP] docs/quality-report.md —— 可缺，未生成

ACCEPTANCE 4/5
```

退出码 1（协议覆盖有 FAIL）。`--strict` 同一份代码也是 1，额外打印「3 个 SKIP 计入失败」。

## 待补的口子（人工清单）

- **星图没有「商店 / 仓库 / 设施」入口按钮**：现在只能靠 F2/F3 热键打开，设施只能靠 `screens/facility` 内部触发。Kivy 的太空指令菜单是有入口的。e2e 因此用 `?panel=facility` 绕开（见 `docs/e2e.md`）。
- `Tabs` 的 `aria-controls` 面板侧未接线（`panelId` 需要 `screens/**` 传）。
- 视觉基线待统一刷新。

## 已知不通过项（不美化）

| 项 | 现象 | 原因 | 负责人 |
|---|---|---|---|
| 协议覆盖 · 事件 `event_detail` | `applyFrame` 没有 case，帧到达只会走 `console.debug` | 前端没有事件详情面板；`check-protocol.py` 已把对应 action 列进 NOT_YET | 未解决 |
| 协议覆盖 · 事件 `developer_shop` | 同上 | 开发者房间整块没迁（动作侧也在白名单里） | 未解决 |
| 协议覆盖 · 白名单 9 项 | 前端确实发不出这些动作 | 见下表「未接线」 | 未解决 |

这两条是**真缺口**，不是判定规则太严：Kivy 有对应入口，React 侧没有，收口时要补屏或补 action，补完把 case / 接线加上，这一项自然变绿。

### 白名单 12 条（每条都写了原因）

> 2026-12-05 第二轮接线：`save_prompt` / `save_slot` / `set_free_select` / `stored` /
> `lock_tech` / `shop_service` 已接进 React（商店的锁定与移除/丢弃、仓库的待领取、星图的
> 存档与自由选关）。白名单 18 → 12，其中「未接线」15 → 9。

| action | 性质 | 原因 |
|---|---|---|
| `preview` | 未接线 | 后端 battle.py 出任务预习帧；简报页只走 launch/skip_battle，预习入口没做 |
| `refresh` | 合理豁免 | 后端 route.refresh（重算星图）；每次 select/sector 后端都会主动推新 route 帧，前端不必单独发 |
| `allocate` | 未接线 | 后端 facility 的点数分配；指挥官设施屏只做 facility/facility_buy |
| `primal_close` | 合理豁免 | 后端 facility.primal_close；前端靠清空 primal 帧关闭，未发该动作 |
| `mengsk_policy` | 未接线 | 后端 facility 的 mengsk_policy 分支；蒙斯克屏只接 fiscal/slider/slot |
| `event_detail` | 未接线 | 前端没有事件详情面板（与上面的 FAIL 同一条） |
| `inspect` | 未接线 | 后端 battle.py 的检视分支（不带 windowed 的 launch/inspect）；前端固定发 launch |
| `start_developer_event` | 未接线 | 开发者房间入口；开发者页未迁（battle.py 分支） |
| `developer_shop` | 未接线 | 开发者商店；未接线（shop.py 分支，事件侧也没处理） |
| `developer_buy` | 未接线 | 开发者购买；未接线（shop.py 分支） |
| `developer_play` | 未接线 | 开发者试玩；check-protocol.py 的 NOT_YET，未接线（battle.py 分支） |
| `close` | 合理豁免 | 后端 console.close；前端控制台用本地 state 收起，不发动作 |

9 条「未接线」= **53 个 action 里 21% 只完成了后端**。这个数字比 4/5 更能说明现在到哪了。

## 负向证明（证明它不是永远绿的）

临时把 `web/frontend/src/screens/story/GiftCatalog.tsx` 改名成 `.bak`（映射表第 12 条指向它），再跑：

```
[FAIL] slay_adventure_gear.py —— 缺 frontend/src/screens/story/GiftCatalog
ACCEPTANCE 3/5
EXIT=1
```

随后原样改回，`sha256` 前后一致：

```
sha_before=084fbeef78568b820ea1f48b2910461de00dd6bd0dbc2f7bfa43c7f512dc6944
sha_after=084fbeef78568b820ea1f48b2910461de00dd6bd0dbc2f7bfa43c7f512dc6944
```

另外三项的抓错能力用同一套函数验过（把常量指向临时目录，**没有动产品文件**）：

- 临时目录里放一条 `.card { … }` + 一条 `.shop .block-search { … }` → 第 3 项只报 `.card` 那一条。
- 临时 workflow 只留 `run: pnpm build` → 第 4 项把七道门禁全部点名（含 typecheck/build）。
- 临时 docs 只留 `parity.md` → 第 5 项报 10 条缺文件，`quality-report.md` 仍是 SKIP。

## 已知局限

- **正则不是 AST**：`action` 名从变量拼出来、或用 `send(buildPayload())` 这类写法会漏判（当前代码没有这种）。
- **只查在场，不查跑通**：门禁项只断言步骤字符串存在，CI 是否真的绿、e2e 是否真的点了，不在本脚本范围。
- **事件只查 `applyFrame`**：有 case 但 case 里什么也不做，判定看不出来。
- **文档只抽查 1 个标题/份**：标题在、内容是空的，判定看不出来。
- **`--strict` 现在必然红**：2 个「明确不需要」的模块 + 1 个可缺文档都是 SKIP，按定义就是失败。它防的是「以后新增一项检查却全是 SKIP 还报绿」，不是今天的闸门；日常闸门用默认模式。
- **沙箱无关**：脚本不访问网络、不装依赖、不启动进程，可以进任何 CI。
