# 帧字段：必发 / 条件出现（FRAMES-REQUIRED）

> 目的：把 `apps/web/src/protocol/frames.ts` 里「后端每次必发」的字段改成必填，把「只有某分支才带」的字段保留可选
> 并写成判别联合，让 `frame.x ?? 0` 这类静默回退在编译期就站不住。
> 基线（唯一权威）：`../基线源代码/Archipelago/*.py`；Backend/ 与 Desktop/ 只在 Archipelago 没有对应实现时引用，并标注。

## 0. 结论（先看这段）

1. `frames.ts` 里原先标 `?` 的 facility 字段（`bounty / used / capacity / fee / bonuses / cultures / level / levelCap /
   remaining / traits / factions / services`）**没有一个是「随便可以缺」**：它们各自只在**一个指挥官**的快照里出现
   （facility.py:99-137）。正确的表达是**判别联合**，不是全体可选 —— 已按指挥官拆成六个成员（§3）。
2. facility 外壳里 `credits / creditFloor / permissions / offers / running` 是**每次必发**，已改必填；
   `permissions`/`offers` 只是「可能是空数组」，不是「可能没有这个键」。
3. `RouteFrame` 原本 24 个键里，真正会「缺」的一个都没有；反而有 **2 个类型写错了**（§5.1）：
   `activeAct`/`viewAct` 实际可以是 `null`，`briefing.credits` 实际是 **dict 不是数字**。
4. `seq` **不是**后端字段（服务端帧里没有，前端 `session/connect.ts:68,114` 补），原注释已改。
5. 必填化后 tsc 只抓到 **1 条**真错（`screens/route/Chart.tsx:197`，见 §6.1）。其余被 `??` 掩盖的问题
   **tsc 抓不到**，因为屏幕全部用 `as unknown as <本地宽松类型>` 把协议类型扔掉了（§6.3 逐处列出）——
   那 12 处才是 lead 要分派的活。

## 1. 判定口径

| 判定 | 含义 | 证据形态 |
| --- | --- | --- |
| **必发** | 该帧的**每个**发射点都无条件带这个键 | 同一个 `dict(...)` 字面量里的键；或 `emit(**snapshot())` 里 snapshot 的返回 dict 字面量 |
| **条件出现** | 只有某个分支 / 某个 `commander` / 某次请求才带 | `result["x"] = …` 写在 `if` 里；或 `if xxx: emit(…)` |
| **显式 null** | 键一定在，值可能是 `None` | `dict(x=…)` 里的值表达式可能为 None —— **不是**「可选」，别写成 `?` |

`emit(**snapshot())` 的展开同样无条件：少一个键，后端自己先 `KeyError`。所以「必有键」的判据是
**字面量里写了这个键**，而不是「前端用得上」。

## 2. `route`（session.py:394-407 / route_view.py:45-52）

| 字段 | 判定 | 后端行号 | 改前 | 处置 |
| --- | --- | --- | --- | --- |
| `commander` | 必发 | session.py:394（facility.py:19-21） | 必填 | 保持 |
| `running` | 必发 | session.py:394 | 必填 | 保持 |
| `credits` | 必发 | session.py:394 | 必填 | 保持 |
| `creditFloor` | 必发 | session.py:395 | 必填 | 保持 |
| `mengskPending` | 必发（无蒙斯克时为 0） | session.py:396 | 必填 | 保持 |
| `missions[].name` | 必发 | session.py:372-374 | **可选** | **改必填** |
| `chart` | 必发（可能空数组） | session.py:397 | 必填 | 保持 |
| `developerEvents` / `developerBattles` | 必发（开关关时为空数组） | session.py:398 | 必填 | 保持 |
| `freeSelect` | 必发 | session.py:398 | 必填 | 保持 |
| `race` | 必发 | session.py:399 | 必填 | 保持；取值域未核（:399 取指挥官定义里的 race，取不到用 races 配置首项） |
| `mode` | 必发 | session.py:399 | 必填 | 保持 |
| `activeAct` | 必发，**值可为 null** | session.py:378-380、:399 | 必填但**类型错**（写死 number） | **改 `number \| null`** |
| `viewAct` | 同上 | session.py:378-380、:399 | 同上 | **改 `number \| null`** |
| `sectors` | 必发 | session.py:400 | 必填 | 保持 |
| `sector` | 必发（可能空串） | session.py:401 | 必填 | 保持 |
| `support` / `pending` | 必发（可能空数组） | session.py:402 | 必填 | 保持 |
| `unclaimed` | 必发 | session.py:403 | 必填 | 保持 |
| `gearEnabled` | 必发 | session.py:403 | 必填 | 保持 |
| `outdated` | 必发 | session.py:404 | 必填 | 保持 |
| `dataIssue` | 必发（可能空串） | session.py:404 | 必填 | 保持 |
| `floor` | 必发 | session.py:405 | 必填 | 保持 |
| `supplies` / `relics` | 必发（可能空数组） | session.py:406 | 必填 | 保持 |
| `capacity` / `prepared` | 必发 | session.py:407 | 必填 | 保持 |

**ChartNode**（route_view.py:45-52）：`id / layer / lane / x / next / name / world / preview / kind / boss / risk / free /
frontier / state` 十四项全在一个 `chart.append(dict(...))` 里 → 全必发。`x` 取 `node.get("route_x")`（:46），
地图数据没这个键时是 `None` → `number | null`（原样保持）。

**GearSlot**（session.py:388-391）：`name / icon / detail / counter` 全必发；`icon` 取
`catalog_entry(...).get("icon")`，无图标是 `null` 而不是缺键 → 类型仍是 `Json`；`counter` 非 relics 组恒 `null`。

## 3. `facility`（facility.py:89-143 + session.py:546/566）

外壳（六个指挥官都发）：`commander`(facility.py:98)、`credits`(:98)、`creditFloor`(:98)、`permissions`(:98，
dehaka/artanis/stukov 为空数组)、`offers`(:98，:138-142 填充)、`running`(session.py:546/566)。

| 字段 | commander | 判定 | 后端行号 | 改前 | 处置 |
| --- | --- | --- | --- | --- | --- |
| `services` | dehaka | **条件** | facility.py:99-103 | `?` | 判别联合：`DehakaFacilityFrame` 必填 |
| `bounty` | raynor | **条件**（抓取失败也发，值是 `None`） | facility.py:111-114 | `?: Json\|null` | `RaynorFacilityFrame` 必填 `Json \| null` |
| `permissions` | raynor / mengsk 有内容 | 必发 | facility.py:104-120 | 必填 | 保持 |
| `used / capacity / fee / bonuses / cultures` | stukov | **条件** | facility.py:121-128 | `?` | `StukovFacilityFrame` 必填 |
| `level / levelCap / remaining / traits` | kerrigan、stukov | **条件** | facility.py:129-133 | `?` | 两个成员各自必填 |
| `factions` | artanis | **条件** | facility.py:134-137 | `?` | `ArtanisFacilityFrame` 必填 |
| `rarity / color` | 无 | **不存在** | facility.py:86-87 只展开 `item_visuals`（quality/icon） | `?` | **删** |

**FacilityQuote**（facility.py:82-87 + inventory.py:6-10）：`token / name / description / price / eligible / status` 在
`quote_row` 的返回字面量里；`quality / icon` 来自 `**item_visuals(...)`，也无条件 → 全部改必填。

> 注意 `bounty`：facility.py:112-114 是 `try: result["bounty"]=snapshot() except: result["bounty"]=None`，
> 键**一定在**。所以前端 `frame.bounty ?? null`（raynor.tsx:214）是**永不生效的死回退**，它掩盖的是「拿到了非雷诺帧」。

## 4. `choices`（7 种形状，判别键 scene / command）

`mission / title / options` 三种必发（每个发射点都带）。其余按发射点分支：

| 形状 | 判别 | 必发字段（出处） | 条件字段 |
| --- | --- | --- | --- |
| 奖励/抽取 | `command:"reward"` | `layout`(rewards.py:63/:110)、`unit`、`refresh`(:63-64/:110，值可为 `null`) | `drops` —— 仅「有 checkpoint 行」那一支（rewards.py:46-64）；`:110` 那支没有这个键 |
| 待领取物资 | `command:"collect"` | 只有 `mission/title/options`（session.py:474） | 无 |
| 阶层馈赠抽取 | `command:"choose"` | `layout:"cards"`、`unit:false`、`navigation`（session.py:358-361） | 无 |
| 军需补给点 | 既无 scene 也无 command | `layout:"cards"`、`preview`、`unit:false`、`navigation`、`refresh`（supply_cache.py:21-23） | `refresh` 值可为 `null` |
| 初始馈赠 | `scene:"gift"` | `ancient`、`story`（session.py:339-346） | 无 |
| 事件场景 | `scene:"event"` | `preview`、`art`、`story`（session.py:737、:779） | 无 |
| 事件结算 | `scene:"outcome"` | `art`、`story`、`options:[]`（session.py:785） | 无 |

**ChoiceOption**：`id/title/description` 必发；`quality/rarity/color/group/icon` 只有卡面装饰的分支带
（rewards.py:8-14、supply_cache.py:14、session.py:355-357）；`available` 只有事件场景带（session.py:727、:772）；
`unit` 只有「阶层馈赠」带（session.py:356）。原类型里的 `disabled` **后端从不发** → 已删
（`disabled` 是 inventory 行上的字段，inventory.py:45-47）。

## 5. 其余帧（已读，供后续收编用；屏幕目前自带类型）

### 5.1 `briefing`（session.py:220-226）

`preview / mission / title / english / world / canSkip / floorToken / race / sector / floor / difficulty / kind / reward`
全在同一个 `emit(...)` 里；`credits / factors / equipment / events / checkpoints` 由 :226 的
`**{key: model[key] for key in (...)}` 展开 —— model 里没有这个键就 `KeyError`，所以也是必发。
`factors/equipment/events` 来自 `battle_rows()`，该函数恒返回三个 list（Desktop/BattleUI/effects.py:152）。

- **`credits` 是 dict 不是数字**：`scripts/frames_scene.py:64` 的 `credits=dict(...)`、`docs/frames/briefing.jsonl` 里是
  `{base, severity, factor, adjustment}`（算法见 `_素材库/Runtime/Archipelago/slay_mission_briefing.py:85-90`；
  基线 `Archipelago/` 目录里没有这个文件）。原类型写 `credits: number` → 已改 `BriefingCredits = Dict`。

### 5.2 `shop`（shop.py:130-133 + session.py:588）

必发：`developerShop / credits / creditFloor / refreshPrice / rows / refreshToken / commander / removeOptions /
discardOptions / removePrice / canRefresh`（同一个 `return dict(...)`）+ `running`（session.py:588）。
`rows[]`（shop.py:99-105）：`itemId/name/group/category/price/locked/lockUsed/canLock/eligible/bought/description/token`
+ `quality/icon`（`**item_visuals`）。`removeOptions/discardOptions[]`（:113/:124）：只有 `token/name`。
`rows` 为空数组合法（货架可能空），但**不会没有这个键**。

### 5.3 `inventory`（inventory.py:92 + session.py:593）

必发：`rows / primal / summary`（`return dict(...)`）+ `running`（session.py:593）。
`rows[]` 三种分支共用键集：`name/group/category/description/token/action/discard/disabled/related/count` +
`quality/icon`；`counter` 只有遗物/消耗品行给（:45），其余行为没有这个键（所以屏幕侧 `counter` 用 `number|string` 勉强）。
`related[]`（:84-86）：`name/description/owned` + `quality/icon`。

### 5.4 `mengsk_fiscal` / `mengsk_policy`（session.py:533-535 + Backend/slay_mengsk_statecraft.py:1547-1711）

两个帧**共用同一份快照**，只是 `target_event` 不同（:534）；`running` 由 :535 补。顶层键（对
`docs/frames/mengsk_fiscal.jsonl` 逐键核对）：`credits / overdraftLimit / creditFloor / stability / band / sliders /
breakdown / modifiers / history / government / slots / topbarSkills / ownedPolicies / totalCatalogCount / floorsDone /
nextDraftIn / pendingCount`——全在同一份返回 dict 里 → 全必发。
（Backend/ 不在基线目录内，本条按「返回 dict 键集」核对，未逐行读到 `return {` 起点。）

### 5.5 `primal` / `primal_error`（primal_chamber.py:125-126 + session.py:508/512）

`primal`：`visit`、`message`（session.py:508）+ `units / inventory / capacity / used / limit / dirty`（primal_chamber.py:125-126）。
`primal_error`：`visit`、`message`（session.py:512）—— 只有两个键。

### 5.6 `event_detail` / `effects` / `developer_shop`

- `event_detail`（event_copy.py:126-140）：`title / description / related` + `quality / icon`；`related[]` = `key/title/owned` + `quality/icon`（:130）。
- `effects`（session.py:468）：只有 `rows`；行形状来自 `slay_events.effect_history`（session.py:170 import，
  **该模块不在基线目录**），键集按 `docs/frames/effects.jsonl`：`event/option/id/effect/lifetime/duration/remaining/affects_battle/description/source`。
- `developer_shop`（shop.py:169 + session.py:580）：`rows / page / pages / total` 必发；`request` 是
  **客户端请求字段的回显**（`command.get("request")`），客户端不传就是 `None` → 属「条件」（不是后端保证的）。

### 5.7 小帧与传输层

| 帧 | 字段 | 判定 | 出处 |
| --- | --- | --- | --- |
| `notice` | `message` | 必发 | session.py:153 等 30+ 处 |
| `console` | `message` | 必发 | session.py:188、:295 |
| `error` | `message` | 必发 | session.py:815 |
| `launch` | `accepted` | 必发 | session.py:602、:685 |
| `save_prompt` | `name` | 必发 | session.py:444 |
| `closed` | `code` | 必发 | **传输层**：server/slay_web/session.py:84 |
| `ready` | `session/run/mode` | 项目自定义（基线无发射点） | docs/frames/ready.jsonl:1；server/selfcheck.py:86 |
| 所有帧 | `seq` | **后端不发** | 前端补：session/connect.ts:68,114 |

## 6. 因必填化暴露的问题（交 lead 分派）

### 6.1 tsc 直接抓到的（1 条，真 bug）

```
src/screens/route/Chart.tsx(197,36): error TS2538: Type 'null' cannot be used as an index type.
```

- 代码：`const backdrop = SECTOR_BACKDROP[frame.viewAct];`（`SECTOR_BACKDROP: Record<number, string>`，Chart.tsx:32）
- 证据：session.py:378-380 —— 非远征（`expedition.enabled()` 为假）时 `act=None`，`active_act=view_act=None`；
  :401 对同一个值做了 `if titles and view_act` 的保护，:405/:407 也照此办理。
- 也就是说：**非远征存档下星图背景会拿 `undefined` 当键查表**，原来被 `viewAct: number` 的谎话盖住了。
- 修法留给 lead 定（按基线：没有 act 就不画星区背景，:92-93 的依赖数组也要带 null），**我没有动屏幕**。

### 6.2 tsc 抓不到、但本轮判定已证明是死回退的（13 处，全部 `??`）

这些键**每次必发**，`??` 永远走不到；它们唯一的实际作用是「后端/移植漏发时，把协议不一致伪装成正常值」。

| # | 位置 | 回退 | 为什么是死的（证据） | 真实的失败长什么样 |
| --- | --- | --- | --- | --- |
| 1 | `screens/route/Hud.tsx:387` | `frame.mengskPending ?? 0` | session.py:396 恒为 int（无蒙斯克时后端自己给 0） | 帝国批示角标永远不显示 |
| 2 | `screens/facility/parts.tsx:643` | `frame.credits ?? 0` | facility.py:98 | 「军费 0」 |
| 3 | `screens/facility/parts.tsx:644` | `frame.creditFloor ?? 0` | facility.py:98 | 透支底线变 0 |
| 4 | `screens/facility/parts.tsx:571` | `frame.levelCap ?? 100` | facility.py:131（kerrigan/stukov） | 上限显示 100 |
| 5 | `screens/facility/parts.tsx:572` | `frame.remaining ?? 0` | facility.py:131 | 剩余点数 0、加点键全灰 |
| 6 | `screens/facility/parts.tsx:573` | `frame.traits ?? []` | facility.py:131-133 | 属性面板空白 |
| 7 | `screens/facility/artanis.tsx:46` | `frame.factions ?? []` | facility.py:136-137 | 四议席空白 |
| 8 | `screens/facility/raynor.tsx:214` | `frame.bounty ?? null` | facility.py:112-114（失败也发 None） | 悬赏页静默变「无悬赏」 |
| 9 | `screens/facility/stukov.tsx:48-50` | `used ?? 0` / `capacity ?? 1` / `fee ?? 0` | facility.py:124 | 感染点数 0/1、费用 0；`capacity ?? 1` 还会把真实的 0 悄悄改成 1 |
| 10 | `screens/shop/index.tsx:490` | `frame.creditFloor ?? 0` | shop.py:128-130 | 商店透支底线消失 |
| 11 | `screens/inventory/index.tsx:318` | `frame?.running ?? false` | session.py:593 | 战斗中仍可点使用（只读闸失效） |
| 12 | `screens/mengsk/index.tsx:123` | `route.running ?? false` | session.py:394 | 同上，蒙斯克页 |
| 13 | `screens/story/index.tsx:538` | `frame.credits ?? {}` | session.py:226（model 必有该键） | 军费分解整块空白 |

（表里 13 行：11 条 facility/route/shop/inventory/mengsk + `story:538` 的 briefing 军费 + `Hud:387`。）

### 6.3 为什么 tsc 只抓到 1 条：屏幕把协议类型全扔了

所有读帧的屏都用 `useLatest(...) as unknown as <本地宽松类型>`，于是协议层再怎么改都影响不到它们 ——
这正是「编译器与 review 都抓不到」的根因。分派建议：逐个换成 `FrameOf<"…">`（frames.ts 已提供，
`session/store.ts` 的 `useLatest` 还没用它，改 store 不在本轮授权内）。

| 位置 | 现状 |
| --- | --- |
| `screens/facility/index.tsx:62` | `as unknown as FacilityView`（本地类型里 12 个字段全是 `?`） |
| `screens/inventory/index.tsx:272-273` | `as unknown as InventoryFrame` / `{ race?: string }` |
| `screens/mengsk/index.tsx:76` | `as unknown as Obj`（整帧当 `Record<string, unknown>` 读） |
| `screens/primal/index.tsx:39-45` | `primal / facility / primal_error` 三个都 cast |
| `screens/shop/index.tsx:421-422`；`shop/developer.tsx:88` | `as unknown as ShopFrame` / `DeveloperFrame` |
| `screens/story/index.tsx:960-964` | `briefing / choices / launch / route / event_detail` 五个都 cast |
| `shell/frameRoutes.ts:49`、`shell/panels.ts:49` | `frame as ChoicesFrame`（这个至少走了一次断言，仍不算检查） |

**仍然合法的 `??`（别一起砍）**：`story/index.tsx:713 refresh`、`:800 drops`、`:811 navigation` ——
它们对应 §4 里真正的条件字段；改法不是删回退，而是按判别键（`command/scene`）取用。

## 7. `frames.ts` 改动摘要

1. **facility 拆成判别联合**：`FacilityBase` + `DehakaFacilityFrame` / `RaynorFacilityFrame` /
   `MengskFacilityFrame` / `StukovFacilityFrame` / `KerriganFacilityFrame` / `ArtanisFacilityFrame`；
   `FacilityFrame` 变成六者之并。原先 12 个 `?` 字段全部落到各自指挥官成员上并变必填。
2. **FacilityQuote**：`quality / icon` 改必填；删掉后端从不发的 `rarity / color`。
3. **choices 拆成判别联合**（7 个成员，两两互斥的 `scene`/`command` 做判别键）；
   `ChoiceOption` 删掉后端从不发的 `disabled`，其余可选字段逐个注明出处。
   不含 `scene`/`layout` 的成员显式写 `scene?: undefined` / `layout?: undefined`，
   这样 `shell/frameRoutes.ts:51`、`shell/panels.ts:87` 那两处**跨成员读法照旧成立**（不必 cast 掉）。
4. **RouteFrame**：`missions[].name` 改必填；`activeAct`/`viewAct` 改 `number | null`（类型修正，见 §6.1）。
5. **BriefingFrame**：`credits` 从 `number` 改 `BriefingCredits = Dict`（类型修正）。
6. **FrameBase 注释**：`seq` 标明「不是后端字段，connect.ts:68,114 补」。
7. **GenericFrame**：删掉重复的 `"facility"`（已有专型），补 `"ready"` 并注明是项目自定义帧。
8. 新增 `TraitRow` / `FactionRow` / `RefreshToken` / `DropOption` 四个具名类型（原先内联或缺失）。
9. 其余帧（shop/inventory/mengsk/primal/event_detail/effects/developer_shop）**不动**，在 §5 给出逐键判定，
   等屏幕侧收编协议类型时一起做。

## 8. 事件名对账（frames.ts ↔ 读到的 `emit(...)`）

基线 `emit("event", …)` 的首参全集（session.py 全文 grep）：

| 事件名 | 发射点（session.py） | frames.ts 现状 | 处置 |
| --- | --- | --- | --- |
| `notice` | :153、:197、:238、:291、:416、:427、:435、:442、:449、:451、:472、:479、:521、:525、:528、:532、:539、:545、:550、:565、:569、:574、:578、:587、:592、:598、:608、:612、:641、:655、:673、:694、:705、:754、:788 | NoticeFrame | ✓ |
| `console` | :188、:295 | ConsoleFrame | ✓ |
| `briefing` | :220 | BriefingFrame | ✓ |
| `choices` | :320、:346、:360、:474、:481、:700、:707、:737、:779、:785 | ChoicesFrame（7 形状） | ✓ |
| `route` | :394 | RouteFrame | ✓ |
| `save_prompt` | :444 | SavePromptFrame | ✓ |
| `event_detail` | :465 | GenericFrame | ✓（待收编） |
| `effects` | :468 | GenericFrame | ✓ |
| `primal` | :508、:548 | GenericFrame | ✓ |
| `primal_error` | :512 | GenericFrame | ✓ |
| `mengsk_fiscal` / `mengsk_policy` | :535（`target_event` 动态二选一） | GenericFrame | ✓ |
| `facility` | :546、:566 | FacilityFrame（联合） | ✓；并从 GenericFrame 的列表里删掉重复项 |
| `developer_shop` | :580 | GenericFrame | ✓ |
| `shop` | :588、:697 | GenericFrame | ✓ |
| `inventory` | :593 | GenericFrame | ✓ |
| `launch` | :602、:685 | LaunchFrame | ✓ |
| `error` | :815 | ErrorFrame | ✓ |
| `closed` | **不在 session.py**：server/slay_web/session.py:84 | ClosedFrame | ✓ 保留（传输层） |
| `ready` | **不在 session.py**：docs/frames/ready.jsonl、server/selfcheck.py:86 | 原缺 → 现列入 GenericFrame | 补：项目自定义帧，字段无契约 |

**结论：缺 0 个、多 1 个**（GenericFrame 的 `event` 联合里重复列了 `"facility"`，已删）。

## 9. 未做的验证 / 边界

1. 只跑了 `node ./node_modules/typescript/bin/tsc --noEmit -p tsconfig.json`，没有 build、没有开 GUI、没有连后端。
2. 本轮期间 `screens/story/index.tsx` 与 `screens/inventory/index.tsx` 被其他 agent 改了
   （mtime 落在我的两次 tsc 之间）。改前 3 条 tsc 错误（inventory:376、inventory:416、story:499）在改后消失，
   **与本轮改动无关**；Chart.tsx:197 那条则由 `viewAct` 类型修正直接引起。
3. `_素材库/Runtime/Archipelago/` 与 `Backend/` 的文件（`slay_mission_briefing`、`slay_events`、
   `slay_mengsk_statecraft`）不在基线目录内，相关行号按「该文件里的实现」标注，已在表内注明。
4. `primal` 的 `core.traits` / `unlockable_traits`（primal/Genome.tsx:59,71,299）来自
   `slay_dehaka_genetics.display_units()`，本轮未核对该模块 → 没有对这两处 `??` 下结论。
