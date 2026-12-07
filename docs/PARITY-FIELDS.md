# 帧字段对照（PARITY-FIELDS）

> 由 `python scripts/check-fields.py --write` 自动生成，**不要手改**。
> 后端字段来自 `../基线源代码/Archipelago/*.py` 里每个 `emit(...)` 的关键字参数
> （`**snapshot()` 会追进对应模块的返回 dict）；前端读取来自
> `apps/web/src/**/*.tsx`（screens 与 ui，跳过 fixtures/测试）里绑到帧上的变量（PORT-CONTRACT 第 5 节）。

字段集**不完整**的帧不能据此断定「字段不存在」，下表如实标注；
这类帧在 check-fields.py 里只报 INFO，不会误判 FAIL。

## 汇总

| 帧 | 字段 | 已读 | 未读 | 字段集 |
| --- | --- | --- | --- | --- |
| `briefing` | 13 | 2 | 11 | **不完整** |
| `choices` | 13 | 8 | 5 | 完整 |
| `console` | 1 | 0 | 1 | 完整 |
| `developer_shop` | 5 | 0 | 5 | 完整 |
| `effects` | 1 | 0 | 1 | 完整 |
| `error` | 1 | 0 | 1 | 完整 |
| `event_detail` | 3 | 3 | 0 | 完整 |
| `facility` | 18 | 3 | 15 | 完整 |
| `inventory` | 4 | 3 | 1 | 完整 |
| `launch` | 1 | 1 | 0 | 完整 |
| `mengsk_fiscal` | 18 | 0 | 18 | 完整 |
| `mengsk_policy` | 18 | 0 | 18 | 完整 |
| `notice` | 1 | 0 | 1 | 完整 |
| `primal` | 8 | 4 | 4 | 完整 |
| `primal_error` | 2 | 2 | 0 | 完整 |
| `route` | 27 | 12 | 15 | 完整 |
| `save_prompt` | 1 | 1 | 0 | 完整 |
| `shop` | 12 | 0 | 12 | 完整 |

## `briefing`

- 来源：`{key:model[key] for key in ("credits","factors","equipment","events","checkpoints")}`
- 字段集：**不完整**（** 或动态构造）

| 字段 | 读取者 |
| --- | --- |
| `canSkip` | —（还没移植） |
| `difficulty` | apps/web/src/screens/story/index.tsx:489 |
| `english` | —（还没移植） |
| `floor` | —（还没移植） |
| `floorToken` | —（还没移植） |
| `kind` | —（还没移植） |
| `mission` | —（还没移植） |
| `preview` | —（还没移植） |
| `race` | —（还没移植） |
| `reward` | —（还没移植） |
| `sector` | —（还没移植） |
| `title` | —（还没移植） |
| `world` | apps/web/src/screens/story/index.tsx:457<br>apps/web/src/screens/story/index.tsx:462 |

## `choices`

- 来源：`offer`, `next_reward`, `supply_cache.cards(rules,ctx,mid,preview)`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `ancient` | apps/web/src/screens/story/index.tsx:286 |
| `art` | —（还没移植） |
| `command` | apps/web/src/screens/story/index.tsx:651 |
| `layout` | apps/web/src/screens/story/index.tsx:842 |
| `mission` | —（还没移植） |
| `navigation` | —（还没移植） |
| `options` | apps/web/src/screens/story/index.tsx:287<br>apps/web/src/screens/story/index.tsx:648 |
| `preview` | apps/web/src/screens/story/index.tsx:284<br>apps/web/src/screens/story/index.tsx:649 |
| `refresh` | apps/web/src/screens/story/index.tsx:652 |
| `scene` | apps/web/src/screens/story/index.tsx:281<br>apps/web/src/screens/story/index.tsx:841 |
| `story` | —（还没移植） |
| `title` | apps/web/src/screens/story/index.tsx:647 |
| `unit` | —（还没移植） |

## `console`

- 来源：emit 关键字参数
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `message` | —（还没移植） |

## `developer_shop`

- 来源：`page`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `page` | —（还没移植） |
| `pages` | —（还没移植） |
| `request` | —（还没移植） |
| `rows` | —（还没移植） |
| `total` | —（还没移植） |

## `effects`

- 来源：emit 关键字参数
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `rows` | —（还没移植） |

## `error`

- 来源：emit 关键字参数
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `message` | —（还没移植） |

## `event_detail`

- 来源：`detail(rules,ctx,command["key"])`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `description` | apps/web/src/screens/story/index.tsx:796 |
| `related` | apps/web/src/screens/story/index.tsx:790 |
| `title` | apps/web/src/screens/story/index.tsx:852 |

## `facility`

- 来源：`facility.snapshot()`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `bonuses` | —（还没移植） |
| `bounty` | —（还没移植） |
| `capacity` | —（还没移植） |
| `commander` | apps/web/src/screens/facility/index.tsx:57<br>apps/web/src/screens/facility/index.tsx:69<br>apps/web/src/screens/facility/index.tsx:71<br>apps/web/src/screens/facility/index.tsx:73<br>apps/web/src/screens/facility/index.tsx:75<br>apps/web/src/screens/facility/index.tsx:77<br>apps/web/src/screens/primal/index.tsx:108<br>apps/web/src/screens/primal/index.tsx:109<br>apps/web/src/screens/primal/index.tsx:457 |
| `creditFloor` | —（还没移植） |
| `credits` | apps/web/src/screens/primal/index.tsx:109 |
| `cultures` | —（还没移植） |
| `factions` | —（还没移植） |
| `fee` | —（还没移植） |
| `level` | —（还没移植） |
| `levelCap` | —（还没移植） |
| `offers` | —（还没移植） |
| `permissions` | —（还没移植） |
| `remaining` | —（还没移植） |
| `running` | apps/web/src/screens/facility/index.tsx:58<br>apps/web/src/screens/primal/index.tsx:108 |
| `services` | —（还没移植） |
| `traits` | —（还没移植） |
| `used` | —（还没移植） |

## `inventory`

- 来源：`inventory.snapshot()`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `primal` | apps/web/src/screens/inventory/index.tsx:213 |
| `rows` | apps/web/src/screens/inventory/index.tsx:238 |
| `running` | apps/web/src/screens/inventory/index.tsx:231 |
| `summary` | —（还没移植） |

## `launch`

- 来源：emit 关键字参数
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `accepted` | apps/web/src/screens/story/index.tsx:844 |

## `mengsk_fiscal`

- 来源：`snap`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `band` | —（还没移植） |
| `breakdown` | —（还没移植） |
| `creditFloor` | —（还没移植） |
| `credits` | —（还没移植） |
| `floorsDone` | —（还没移植） |
| `government` | —（还没移植） |
| `history` | —（还没移植） |
| `modifiers` | —（还没移植） |
| `nextDraftIn` | —（还没移植） |
| `overdraftLimit` | —（还没移植） |
| `ownedPolicies` | —（还没移植） |
| `pendingCount` | —（还没移植） |
| `running` | —（还没移植） |
| `sliders` | —（还没移植） |
| `slots` | —（还没移植） |
| `stability` | —（还没移植） |
| `topbarSkills` | —（还没移植） |
| `totalCatalogCount` | —（还没移植） |

## `mengsk_policy`

- 来源：`snap`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `band` | —（还没移植） |
| `breakdown` | —（还没移植） |
| `creditFloor` | —（还没移植） |
| `credits` | —（还没移植） |
| `floorsDone` | —（还没移植） |
| `government` | —（还没移植） |
| `history` | —（还没移植） |
| `modifiers` | —（还没移植） |
| `nextDraftIn` | —（还没移植） |
| `overdraftLimit` | —（还没移植） |
| `ownedPolicies` | —（还没移植） |
| `pendingCount` | —（还没移植） |
| `running` | —（还没移植） |
| `sliders` | —（还没移植） |
| `slots` | —（还没移植） |
| `stability` | —（还没移植） |
| `topbarSkills` | —（还没移植） |
| `totalCatalogCount` | —（还没移植） |

## `notice`

- 来源：emit 关键字参数
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `message` | —（还没移植） |

## `primal`

- 来源：`chamber.snapshot()`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `capacity` | —（还没移植） |
| `dirty` | apps/web/src/screens/primal/index.tsx:92 |
| `inventory` | —（还没移植） |
| `limit` | —（还没移植） |
| `message` | apps/web/src/screens/primal/index.tsx:91 |
| `units` | apps/web/src/screens/primal/index.tsx:88 |
| `used` | —（还没移植） |
| `visit` | apps/web/src/screens/primal/index.tsx:103<br>apps/web/src/screens/primal/index.tsx:86 |

## `primal_error`

- 来源：emit 关键字参数
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `message` | apps/web/src/screens/primal/index.tsx:100 |
| `visit` | apps/web/src/screens/primal/index.tsx:98 |

## `route`

- 来源：emit 关键字参数
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `activeAct` | apps/web/src/screens/route/Hud.tsx:12 |
| `capacity` | —（还没移植） |
| `chart` | apps/web/src/screens/route/Chart.tsx:78<br>apps/web/src/screens/route/Chart.tsx:79<br>apps/web/src/screens/route/Chart.tsx:81 |
| `commander` | —（还没移植） |
| `creditFloor` | —（还没移植） |
| `credits` | —（还没移植） |
| `dataIssue` | apps/web/src/screens/route/Hud.tsx:13 |
| `developerBattles` | —（还没移植） |
| `developerEvents` | —（还没移植） |
| `floor` | apps/web/src/screens/route/Hud.tsx:12 |
| `freeSelect` | apps/web/src/screens/settings/index.tsx:127<br>apps/web/src/screens/settings/index.tsx:136 |
| `gearEnabled` | —（还没移植） |
| `mengskPending` | —（还没移植） |
| `missions` | apps/web/src/screens/route/index.tsx:44 |
| `mode` | —（还没移植） |
| `outdated` | apps/web/src/screens/route/Hud.tsx:13 |
| `pending` | —（还没移植） |
| `prepared` | —（还没移植） |
| `race` | apps/web/src/screens/inventory/index.tsx:221<br>apps/web/src/screens/route/Hud.tsx:19<br>apps/web/src/screens/story/index.tsx:833 |
| `relics` | —（还没移植） |
| `running` | apps/web/src/screens/route/index.tsx:43<br>apps/web/src/screens/route/index.tsx:65 |
| `sector` | apps/web/src/screens/route/Chart.tsx:78<br>apps/web/src/screens/route/Chart.tsx:79<br>apps/web/src/screens/route/Hud.tsx:10 |
| `sectors` | —（还没移植） |
| `supplies` | —（还没移植） |
| `support` | apps/web/src/screens/route/Hud.tsx:314 |
| `unclaimed` | —（还没移植） |
| `viewAct` | apps/web/src/screens/route/Chart.tsx:78<br>apps/web/src/screens/route/Chart.tsx:79<br>apps/web/src/screens/route/Hud.tsx:12 |

## `save_prompt`

- 来源：emit 关键字参数
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `name` | apps/web/src/screens/saves/index.tsx:265 |

## `shop`

- 来源：`shop.snapshot()`
- 字段集：完整

| 字段 | 读取者 |
| --- | --- |
| `canRefresh` | —（还没移植） |
| `commander` | —（还没移植） |
| `creditFloor` | —（还没移植） |
| `credits` | —（还没移植） |
| `developerShop` | —（还没移植） |
| `discardOptions` | —（还没移植） |
| `refreshPrice` | —（还没移植） |
| `refreshToken` | —（还没移植） |
| `removeOptions` | —（还没移植） |
| `removePrice` | —（还没移植） |
| `rows` | —（还没移植） |
| `running` | —（还没移植） |

## 无法判定

后端找不到对应字段，但该帧字段集不完整或整帧没解析出来：

- briefing.checkpoints（该帧字段集不完整，无法判定）（apps/web/src/screens/story/index.tsx:493）
- briefing.credits（该帧字段集不完整，无法判定）（apps/web/src/screens/story/index.tsx:479）
- briefing.equipment（该帧字段集不完整，无法判定）（apps/web/src/screens/story/index.tsx:492）
- briefing.events（该帧字段集不完整，无法判定）（apps/web/src/screens/story/index.tsx:491）
- briefing.factors（该帧字段集不完整，无法判定）（apps/web/src/screens/story/index.tsx:490）

## FAIL（字段真的不存在）

- choices.briefingStory 不存在（apps/web/src/screens/story/index.tsx:650）
- event_detail.icon 不存在（apps/web/src/screens/story/index.tsx:795）
- event_detail.quality 不存在（apps/web/src/screens/story/index.tsx:795）

## 覆盖度提示

- apps/web/src/screens/console/index.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/facility/artanis.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/facility/stukov.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/home/index.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/mengsk/Fiscal.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/mengsk/index.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/mengsk/parts.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/mengsk/Policy.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/primal/Market.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/setup/CommanderScreen.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/screens/shop/developer.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/session/client.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/ui/overlay.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- apps/web/src/ui/primitives.tsx 提到帧但没检出字段读取（本脚本可能不认识这种写法）
- screens/home 还没读它该读的帧（route/launch/notice）
- screens/setup 还没读它该读的帧（launch/notice/error）
- screens/shop 还没读它该读的帧（shop/developer_shop/notice）
- screens/mengsk 还没读它该读的帧（mengsk_fiscal/mengsk_policy）
- screens/console 还没读它该读的帧（console/effects）

## 已知范围

- 只查**顶层**字段；嵌套结构（`chart[]`、`rows[]`、`options[]` 里的键）不查。
- 只认这几类绑定：`useLatest("x")`、`.latest["x"]`、`变量: XFrame`、`变量 as XFrame`。
  用别的方式摸帧（`Object.keys(frame)`、转发未标注类型的对象）不会进表。
