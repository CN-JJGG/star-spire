# 质量审计报告 · 星际尖塔 React 客户端

<sub>数字为当时快照，机器校验跳过本文件</sub>

> 快照：2026-12-05 23:20 CST｜范围：`web/frontend/src`（62 个源文件）+ `web/` 工作区
> 方法：全量源码静态计数（导出/引用、CSS 选择器与声明块、行数与括号跨度、`any`/`as`/`!`、`console`/`TODO`），关键结论逐条回读复核。所有引用行号在写报告前又核对过一遍。
> 审计期间 `screens/{story,settings,setup}` 与 `ui/blocks.tsx` 正在被并行改写，数字是这一时刻的快照（见 §8 注）。

## 0. 结论

1. 代码本身干净：`any` **0** 处、未引用 import **0** 处、`console.log` **0** 处、无名可交互元素 **0** 个；单文件超 400 行的只有 **1** 个 CSS。
2. 真正的问题不是垃圾堆积，是**协议缺字段**（`TODO(protocol)` **20** 处）与**跨屏 CSS 复制**（**32** 组声明块逐字相同，共 **77** 处）。
3. 本轮删掉 **37** 个构建残留文件（**4.73 MB**）+ **2** 个死导出。**2** 条确认无用的 CSS 规则落在他人负责的屏，按要求没动。
4. 商店/仓库的迁移是干净的：`inventory.css` 只剩 **8** 条规则、`shop.css` **26** 条，卡片/网格/分页/搜索框 **0** 条自写，全部复用 `ui/blocks`。
5. 门禁：`pnpm typecheck` 绿，`check-protocol.py` 绿（16 events / 43 actions），`unittest` 绿（16 → 17 tests：审计期间他人新增 1 个，终检 17 全过）。

## 1. 死代码

### 1.1 未被任何文件引用的导出：4（清理前 6）

口径：`^export (function|const|class|type|interface)` 共 **170** 个导出；某标识符在其余 45 个 TS 文件里出现 **0** 次、在定义文件里只出现 **1** 次（仅定义）即算未引用。

| 导出 | 位置 | 说明 | 处置 |
| --- | --- | --- | --- |
| `connectionState()` | `session/connect.ts`（原 73 行） | 函数体只有 `return "idle"`，恒定值 | **本轮删除** |
| `dismissNotice()` | `session/store.ts`（原 73-75 行） | 通知区只渲染 `.slice(-3)`，没有关闭入口 | **本轮删除** |
| `NoticeFrame` | `protocol/events.ts:204` | 协议帧类型 | 保留（`protocol/**` 不在可改范围） |
| `ReadyFrame` | `protocol/events.ts:208` | 协议帧类型 | 保留（同上） |
| `MengskFrame` | `protocol/events.ts:279` | 协议帧类型 | 保留（同上） |
| `CommanderEntry` | `screens/setup/types.ts:34` | 类型 | 保留（`screens/setup/**` 在他人手里） |

### 1.2 未使用的 import：0

`web/frontend/tsconfig.json:15-16` 开了 `noUnusedLocals` / `noUnusedParameters`，多余 import 是编译错误，不可能存在。这一项的 0 是查过之后的 0。

### 1.3 未使用的 CSS 类：2

口径：16 个 CSS 共 **580** 个规则块；选择器里的类名在 46 个 tsx 里搜不到字符串，且它的**字面量前缀**也没出现（覆盖 `route-node--${state}` 与 `" brief__row--" + tone` 两种拼法）才判死。候选 21 个，排除 19 个动态拼名，实剩 **2** 个：

| 规则 | 位置 | 为什么是死的 | 处置 |
| --- | --- | --- | --- |
| `.console__collapsed`（4 条声明） | `screens/console/console.css:22` | 全仓 0 次 `console__collapsed`，也没有 `console__${…}` 拼名 | 未删（console 屏在他人手里） |
| `.facility__services .facility__quotes`（4 条声明） | `screens/facility/facility.css:121` | `.facility__services` 全仓 0 次；`.facility__quotes` 另有独立规则（`facility.css:53`）在用 | 未删（facility 屏在他人手里） |

被排除的 19 个举例：`.route-node--selected/locked/abandoned/open`（`RouteNode.tsx:89` 的 `route-node--${node.state}`）、`.route-wire--r0/r1/r2`（`Route.tsx:163` 的 `route-wire--r${edge.rank}`）、`.block-card--rare/epic/legendary`（`ui/blocks.tsx:40` 的 `block-card--${quality}`）、`.panel--flat/accent`、`.btn--primary/link`（`ui/Panel.tsx:7`、`ui/Button.tsx:7` 的模板拼名）、`.home__item--new/load`（`home/index.tsx:85`）、`.brief__row--danger/ok`（`Briefing.tsx:278` 的字符串拼接）。

### 1.4 未被引用的 fixture：3 个 JSON

`src/fixtures/` 下的 `facility-dehaka.json`（164 B）、`facility-mengsk.json`（587 B）、`reward.json`（1 297 B）在全仓（py/ts/tsx/md/json）**0** 次引用；`fixtures/index.ts:1-8` 只 import 了 route/shop/inventory/facility/choices/briefing/mengsk/primal 八个。未删 —— 面板迁移还在进行，这批是给 `?panel=` 截图用的候选数据。

## 2. 重复

### 2.1 声明逐字相同的规则块：32 组 / 77 处

口径：把每条规则的声明按 `prop:value` 排序拼成 key，跨全部 16 个 CSS 分组，key 相同且声明数 ≥2 的算一组。

- **7 处** `color:var(--muted) + font-size:12px` — `facility.css:78` `.facility__rail-tier`、`facility.css:161`、`facility.css:168`、`setup.css:50` `.setup__mode small`、`story.css:162` `.brief__count`、`blocks.css:43` `.block-tab__meta`、`blocks.css:75` `.block-toggle__hint`
- **5 处** `border-color:var(--accent) + outline:none`（focus 样式）— `console.css:19`、`console.css:40`、`settings.css:56`、`blocks.css:34` `.block-search:focus`、`blocks.css:66` `.block-field__control:focus`
- **4 处** `border-color:var(--accent) + color:var(--text)`（选中态）— `settings.css:32`、`settings.css:87`、`setup.css:51`、`setup.css:134`
- **3 处** `color:var(--warn) + font-size:12px + margin:0` — `facility.css:90/98/200`
- **3 处** `color:var(--muted) + font-size:11px + font-style:normal` — `facility.css:117/166/195`
- **3 处** `color:var(--muted) + font-size:11px` — `route.css:80`、`story.css:102`、`story.css:111`

剩下 27 组是两两成对。最集中的两对屏：

| 对 | 组数 | 例子 |
| --- | --- | --- |
| shop ↔ inventory | 4 | `inventory.css:1` `.inv` 与 `shop.css:1` `.shop` 的 7 条声明逐字相同；`.inv--waiting`/`.shop--waiting`；`.inv__title`/`.shop__title`；`.inv__credits`/`.shop__credits` |
| story/gift ↔ story/supply | 4 | `.gift__head-ico`/`.supply__head-ico`（52×52）、`.gift__top`/`.supply__top`（50 高）、`.gift__ico`/`.supply__ico`（46×46）、`.gift__card .btn`/`.supply__card .btn`（34 高） |

### 2.2 已被 `ui/blocks` 覆盖却还留着的：0 条重复实现

审计开始时 `screens/story/gift.css` 还留着 `.gift__empty`（与 `ui/blocks.css` 的 `.block-empty` 四条声明逐字相同）；审计过程中 `GiftCatalog.tsx:120` 改成了 `<Empty text={"当前没有可领取的奖励。"} />`，这条规则随之**已经消失**。现在全仓 `<Empty` 用点 9 处，`gift__empty` / `supply__empty` 类已不存在。

剩下的都是**扩展**而不是复制：

- `screens/story/gift.css:40` `.block-grid.gift__grid`：只覆盖 gap / padding / 列宽 / 行高，骨架仍在 `ui/blocks` 的 `.block-grid`（选择器是双类，优先级靠后，不会打架）。
- `screens/shop/shop.css:2` `.shop .block-search, .shop .block-lock { flex: none; }`、`shop.css:16` `.shop .block-card__actions .shop__detail { flex: 0 0 24%; }`：给 block 类补布局，不是重写。
- `screens/inventory/inventory.css` 只剩 8 条，全部是屏级壳/标题/计数，**0** 条碰卡片、网格、分页、搜索框。

## 3. 规模

### 3.1 文件 > 300 行（5 个；> 400 行 1 个）

| 行数 | 文件 | 拆分建议 |
| --- | --- | --- |
| 420 | `screens/story/story.css` | 按屏切：`.brief__*`（37-193）、`.planet__*`（193-245）、`.event__*`（245-352）、`.supply__*`（352-408）四段各成文件，由对应 tsx import |
| 377 | `screens/facility/Mengsk.tsx` | `Policy`（252 行起）单独成文件；`MengskView` 的解析（28-84）移到 `mengskView.ts` |
| 363 | `protocol/events.ts` | 按帧族切 route/shop/story/facility 四文件 + `index.ts` 重导出；注意 `check-protocol.py:45` 只认 `export const EVENTS`，拆的时候别把它挪走 |
| 355 | `screens/facility/PrimalChamber.tsx` | `PrimalPanels`（155-342）单独成文件；`readPrimal` 解析（128 起）移到 `primalView.ts` |
| 327 | `screens/route/route.css` | 图（`.route__canvas/__wires`、`node__*`）与 HUD（`.route-hud__*`、`.route-gear__*`）分两文件 |

项目自己的门禁 `web/scripts/check-file-size.py:10-11` 是 tsx 800 / css 900 行，以上都不触发告警；这里用的是审计口径 400 行。

### 3.2 组件 ≥ 140 行（5 个；> 200 行 0 个）

| 行数 | 组件 | 拆分建议 |
| --- | --- | --- |
| 191 | `screens/setup/index.tsx:38` `Setup` | 表单分块：数字字段组、种族组、指挥官组各出一个子组件（`setup.css` 已按模块写，直接复用类名） |
| 188 | `screens/facility/PrimalChamber.tsx:155` `PrimalPanels` | 槽位区与库存区两块 |
| 173 | `screens/shop/index.tsx:77` `Shop` | 检视栏与卡网格两块 |
| 168 | `screens/settings/index.tsx:40` `Settings` | 每个页签一个子组件（现在是一个大 switch 里写 JSX） |
| 150 | `screens/route/Route.tsx:35` `Route` | HUD 已拆出 `RouteHud`；剩下的缩放手势与分页可再抽 hook |

## 4. 类型纪律

| 指标 | 数 | 位置 |
| --- | --- | --- |
| `any` | **0** | 46 个 TS 文件 0 行命中 `: any` / `<any>` / `as any` / `any[]` |
| `as` 断言 | **38** 处 | `session/store.ts` 7、`screens/settings/index.tsx` 4、`settings/types.ts` 3、`shop/index.tsx` 3、`ui/pan.ts` 3、`App.tsx` 2、`Mengsk.tsx` 2、`setup/index.tsx` 2、`Briefing.tsx` 2，其余 10 个文件各 1 |
| 其中 `as unknown as X` 双重断言 | **8** 处 | `session/store.ts:52-56`（`applyFrame` 的 switch 五连）、`story/Briefing.tsx:48`、`story/GiftCatalog.tsx:72`、`story/Supplies.tsx:31` |
| `!` 非空断言 | **1** 处 | `main.tsx:7` 的 `document.getElementById("root")!` |

唯一值得收的是 `session/store.ts:52-56`：五连 `raw as unknown as XFrame` 把「事件名 → 帧类型」塞进 switch，正确写法是一张 `{route: RouteFrame, shop: ShopFrame, …}` 映射表 + 一次断言，顺带能删 3 个重复分支。其余 33 处是 DOM（`document.activeElement as HTMLElement`）与边界解析（`JSON.parse(...) as Record<string, unknown>`），属于该断言的场合。

## 5. 遗留物

### 5.1 `console.*`：3 处（`console.log` 为 0）

| 位置 | 调用 | 用途 |
| --- | --- | --- |
| `session/connect.ts:21` | `console.info("[fixtures] action", a)` | 离线 fixtures 模式下打印动作 |
| `session/connect.ts:50` | `console.error("[slay] bad frame", e, ev.data)` | 坏帧诊断 |
| `session/store.ts:64` | `console.debug("[slay] unhandled event", event, raw)` | 未知事件只记日志、不抛错 |

三条都带前缀且只在错误/离线分支上，建议保留。

### 5.2 `TODO(protocol)` / `TODO(parity)`：20 + 1 处

全量清单在 [`web/docs/todo-protocol.md`](todo-protocol.md)：20 条协议缺口（屏 → 字段 → 阻塞原因 → 现在怎么降级）+ 1 条 `TODO(parity)`（`screens/inventory/index.tsx:16` 的分类页签与「分解」按钮未移植）。源码注释一处未改。

### 5.3 构建残留

| 目录 | 删除前 | 处置 |
| --- | --- | --- |
| `web/frontend/dist-audit` … `dist-shop`（9 个） | 27 个文件 / 2 501 571 B | **已删** |
| `web/_shots/_check` | 10 个 PNG / 2 228 391 B | **已删** |
| 合计 | **37 个文件 / 4 729 962 B（4.73 MB）** | 空目录随后 `rmdir` |

保留 `web/frontend/dist`（288 KB，`vite.config.ts:22` 的正式 `outDir`）与 `web/_shots/baseline`（10 张视觉基线）。清理完成后再看，`web/frontend/dist-comp` 又出现了 —— 那是别人正在跑的构建，未动。

## 6. 可访问性

| 检查 | 结果 |
| --- | --- |
| 无可读名字的可交互元素 | **0**：16 个原生 `<button>` + 40 个 `<Button>` 逐个核对，都有文本子节点或 `aria-label`（设施滑块用 `Mengsk.tsx:213` 的模板 `aria-label`） |
| 装饰元素 `aria-hidden` | **16** 处：`home/index.tsx:64-73`（6）、`RouteNode.tsx:95-105`（6）、`Route.tsx:159`、`Choices.tsx:73`、`Briefing.tsx:292`、`Icon.tsx:19` |
| `aria-live` | **1** 处（`Route.tsx:138` 的缩放百分比） |

四处真实缺口（行为改动，只记录不动手）：

1. `role="tablist"` **2** 处：`Route.tsx:111` 有 `aria-label`，`ui/blocks.tsx` 的 `.block-tabs` 没有 —— 读屏会读成无名标签组。
2. 两个 tablist **0** 个 `onKeyDown`：方向键切页签（WAI-ARIA tabs 必需）没实现，只能 Tab 逐个走。
3. 动态区**没有 live region**：`App.tsx` 的通知条 `.app__notices` 与控制台日志都是后端推来的，读屏不播报；`setup/index.tsx:224` 的错误行有 `role="alert"`，照它补即可。
4. `ui/Sheet.tsx:20` 的遮罩是 `<div onClick>`：Esc 已处理（`Sheet.tsx:12`），但遮罩本身没有键盘等价物与语义角色。

## 7. 清理记录（逐条）

| # | 动作 | 位置 | 依据 |
| --- | --- | --- | --- |
| 1 | 删 `connectionState()` 及随之无用的 `SessionState` 类型 import | `session/connect.ts`（原 1、73 行） | 全仓 0 引用；函数体恒 `return "idle"` |
| 2 | 删 `dismissNotice()` | `session/store.ts:73-75` | 全仓 0 引用；通知区没有关闭入口 |
| 3 | 删 9 个 `dist-*` 目录（27 文件、2 501 571 B） | `web/frontend/` | 并行截图用的临时构建；正式输出是 `dist` |
| 4 | 删 `web/_shots/_check`（10 PNG、2 228 391 B） | `web/_shots/` | 与 `baseline` 同名的比对中间产物 |
| 5 | 新建 `web/docs/todo-protocol.md` | — | 21 条 TODO 汇总表 |
| 6 | 新建 `web/docs/quality-report.md` | — | 本报告 |

**没做**：CSS 一条没删（2 条死规则都在他人屏）；`protocol/**`、`ui/blocks.tsx`、`ui/pan.ts`、`screens/{facility,story,settings,setup,console}/**` 一行没碰；没跑 `pnpm build`；没刷新视觉基线；没改任何行为或公开组件名。

## 8. 清理前后对比

| 指标 | 清理前 | 清理后 | 差 |
| --- | --- | --- | --- |
| 未引用导出 | 6 | 4 | **−2**（另 4 个受归属限制） |
| 未引用 import | 0 | 0 | 0 |
| 声明重复的 CSS 规则块 | 32 组 / 77 处 | 32 组 / 77 处 | 0（未删 CSS） |
| 未使用 CSS 类 | 2 | 2 | 0（均在他人屏） |
| `web/` 目录体积 | 201 958 KB | 197 228 KB | **−4 730 KB（−2.3%）** |
| `dist-*` + `_check` | 10 个目录 / 37 文件 | 0 | **−4.73 MB** |
| 源文件数 | 62 | 62 | 0（只删函数，不删文件） |
| 源码行数 | ts/tsx 5 593 + css 1 812 | ts/tsx 5 587 + css 1 812 | −6 行（两个死函数） |

注：绝对值在审计期间一直在动 —— `ui/blocks.tsx` 从 109 行长到 217 行（新增 `Field`/`Toggle`，且已被 settings/setup 接走），`gift.css` 迁到 `.block-grid.gift__grid`，`inventory.css` 从 12 行缩到 8 行。上表前后两列是**同一口径的两次测量**，差值只反映本轮删除。

## 9. 需要人决策的

1. **2 条死 CSS**：`console.css:22` `.console__collapsed`、`facility.css:121` `.facility__services .facility__quotes` —— 各删 1 条规则即可，但文件在他人手里。
2. **3 个协议死类型**：`protocol/events.ts:204 NoticeFrame`、`:208 ReadyFrame`、`:279 MengskFrame` —— 删前确认不是「后端计划要发、前端先写类型」。
3. **`CommanderEntry`**（`screens/setup/types.ts:34`）：是被 `Commander` 取代了还是留着？setup 正在被改写，交给 owner。
4. **3 个未引用 fixture**（`facility-dehaka` / `facility-mengsk` / `reward`，合计 2 048 B）：截图脚本要不要留？
5. **`web/_shots/` 根目录 62 张一次性截图（12 585 974 B ≈ 12 MB）**：不在删除授权里，但和 `_check` 同类，建议连同 `before-*` / `pan-*` / `audit-*` 一起清掉，只留 `baseline/`。
6. **`web/_build/`（约 104 MB，内置 Python 运行时）**：打包产物不是源码残留，要不要进 `.gitignore` / 出仓由人定。
7. **`web/scripts/__pycache__`（5 个 pyc）+ `web/tests/__pycache__`（12 个 pyc）**：跑一次门禁就重生，删了没有持久收益 —— 建议进 `.gitignore` 而不是手工删。
8. **`session/store.ts:52-56` 的五连 `as unknown as`**：可收敛成映射表，属于行为边界，没动。
9. **可访问性 4 条**（§6）：tablist 的 `aria-label` 与方向键、通知/控制台的 live region、Sheet 遮罩语义 —— 都是行为改动，等人拍板。

## 10. 验收（本轮实际跑过的）

```
cd web/frontend && pnpm typecheck                          # tsc --noEmit → exit 0
Runtime/Python/python.exe -X utf8 web/scripts/check-protocol.py
  [ok] events: 16 项对齐   [ok] actions: 43 项对齐
  [ok] protocol.py events: 16 项对齐   [ok] protocol.py actions: 43 项对齐
Runtime/Python/python.exe -X utf8 -m unittest discover -s web/tests
  Ran 16 tests in 1.134s — OK        # 清理前
  Ran 17 tests in 3.624s — OK        # 终检（他人期间新增 1 个测试）
```

`typecheck` 在删掉两个导出之后重跑过，仍 exit 0；两条 python 门禁在改动前后各跑一次，结果一致。
