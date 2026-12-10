# JOURNEY-GEN：建旅程 → 会话 → 选关 → 简报 → launch 全链路排障记录

> 复现时间：2026-12-08 12:48–13:40（Asia/Hong_Kong）
> 只读约束：**没有删改** 基线安装（`基线源代码/星际尖塔重构版 (1)/星际尖塔重构版/`）里的任何文件；
> 只在它的 `Runs/` 下**新增**了实验旅程（§7 清单，可整体删除）。
> 实验后端都是临时实例（8901 → 基线根，8902/8903 → 本仓 `runtime/`），实验结束已全部停止，没有留下游戏进程。
> 实测内容来自本机真实运行；推断单独标「推断」。

---

## 0. 一句话结论

**`KeyError: 'gear'` 与请求体无关：是 `run.json` 的 `"enabled"` 为 `false` 时 Slay 状态机整体关掉（`state()` 返回没有 `rooms` 的 `DEFAULT_STATE`），
而覆盖层 `slay_battle_potions.py:206` 仍按 `state_ready()==True` 调 `gear()`。同一份旅程只把 `enabled` 改成 `false` 就 100% 复现（§3.1），改回 `true` 就 100% 不出现（§3.2）。**

请求体 `mode=expedition / preset=2 / custom=null / layers="30" / choices=4` **不需要改**；`rooms.expedition` 是**开局时由客户端 `initialize_context` 链**写进 `slay_state.json`，生成阶段从不产生它（§4）。

实测可用组合（§5）：本仓 `runtime/generate.py`（与基线逐字节相同）+ 我们 runtime → route → 初始馈赠 → 事件 → **battle briefing → launch accepted**，整段会话 **0 个 KeyError/Traceback**；基线 `generate.py` 经 8901 + 我们 runtime 同样通过（`{"event":"launch","accepted":true}`，SC2 启动，帧里出现 `?SendMessage 检查点完成…`）。

⚠️ 另一个会挡住玩家的问题：`launch` 不带 `windowed` 时只重发简报、**不进游戏**（`session.py:667`，§6.1）。

---

## 1. 基线安装里「能正常玩的旅程」长什么样

`Runs/` 下 18 个旅程，只有 `d0a2a106e30a5207` 带 `checkpoints/`（存档点），状态最完整：

```
Runs/d0a2a106e30a5207/
  manifest.json  player.yaml  run.json  seed.apsave  seed.zip  slay_state.json
  checkpoints/bdeaa0d788f5404eb05389906a4aaa89/{manifest.json, run.json, slay_state.json, slot.json}
```

新生成的旅程（本次实验 `Runs/f3958982f5ff2a14`）只有 `manifest.json / player.yaml / run.json / seed.zip`：**`slay_state.json` 是开局之后才出现的**，`seed.apsave` 是进过游戏之后才有。

`rooms.expedition` 在 `slay_state.json` → `rooms` → `expedition` → `gear`。能玩的旅程里 `rooms.expedition` 有 9 个键：
`acquired / awarded / battle_supplies / commander / gear / initial_gifts / initial_relics / raynor_bounty / relic_expansion`；`gear` 形如：

```json
{"bought":{},"capacity":5,"combat_slots":[],"extra_material_slots":0,"inventory_overflow":[],
 "inventory_version":2,"pending":[],"potions":[],"relic_effect_ownership":{...},
 "relics":["commander_hyperion","initial_shrimp_dice","initial_giant_capsule","eraser","smooth_stone"],
 "stock":{},"support":["combat_5"]}
```

`manifest.json` 没有模式/难度字段；模式在 **`run.json`**（`game_mode / generation_mode / difficulty_preset / campaign_length / choice_layers / fog_of_war / standard_supply / minimum_mutators …`）。

---

## 2. 请求体与两处 generate.py

| 键 | 我们发的 | `generation_options` 怎么用 |
|---|---|---|
| `version` | `1` | 必须等于 1 |
| `mode` | `expedition` | `expedition/adventure/endless` 之一，决定 `campaign_length`（adventure 30，其它 12） |
| `preset` | `2` | **数组下标**；expedition 下决定内置因子/祝福数（`difficulty_preset`） |
| `custom` | `null` | 非空才生效（校验 difficulty 与 6 个数值，可写 `developer_*`、`act_*`） |
| `commander` | `raynor` | 非 endless 必填；决定 `selected_races` |
| `races` | `["terran"]` | 有指挥官时被等级树的 race 覆盖（`generate_run:416-420`） |
| `layers` | `"30"` | **根本没被读**（`generate.py` 里 `grep layers` 0 命中） |
| `choices` | `"4"` | 只有 endless 用；其它模式恒 4 |
| `seed` | `""` | 空 → 随机；非空必须纯数字 |

**两处入口的差别只有 `enable_potions / enable_relics`**：基线 `<安装>/generate.py` 第 65-66 行在 `mode != "expedition"` 时写这两个键；本仓 `runtime/generate.py` **与基线逐字节相同**（`diff -u` 无输出），
它 `__main__` 引的 `Runtime/Archipelago/slay_launcher.py` 与基线同名文件 `diff` 也**无输出**。生成出的 `run.json` 由 `SlayTheStarCraft.py:4552` 写 `"enabled": True`，`slay_launcher.py:537` 再合并 `content_options`。

结论：**请求体不会让 `rooms.expedition` 变空**；它只在开局后被客户端写。

---

## 3. 根因：`run.json.enabled == false` → 状态机整体关掉，覆盖层还在读 `rooms`

| 位置（`runtime/Runtime/Archipelago`，与基线同源） | 内容 |
|---|---|
| `slay_the_starcraft.py:1774-1778` | `enabled(ctx)` = `bool(cfg.get("enabled", False))` |
| `slay_the_starcraft.py:1917-1919` | `_load_local_config`：`if not cfg.get("enabled"): return {}` → `ctx.slay_config = {}` |
| `slay_the_starcraft.py:2249-2267` | `initialize_context`：`if not enabled(ctx): return` —— **提前返回**，`slay_state` 仍是 `DEFAULT_STATE` |
| `slay_the_starcraft.py:2677-2687` | `state(ctx)`：`if not enabled(ctx): return copy.deepcopy(DEFAULT_STATE)`（`DEFAULT_STATE` 里**没有** `rooms`） |
| `slay_the_starcraft.py:2665-2671` | `state_ready(ctx)`：`if not enabled(ctx): return True` —— **关掉反而报「就绪」** |
| `slay_battle_potions.py:203-207` | `if s.state_ready(ctx): gear(s,ctx)` |
| `slay_adventure_gear.py:125-133` | `records()` = `state(ctx).setdefault('rooms',{}).setdefault('expedition',{})` —— 写进的是 `DEFAULT_STATE` 的**临时拷贝**；下一行 `data = records(s,ctx)['gear']` 再取一份新拷贝 → **KeyError: 'gear'** |

实测调用栈（8902，`enabled:false`）：

```
CommonClient.py:1013  slay.initialize_context(self)
slay_boss_factors.py:392  result = old_initialize(ctx)
slay_progression_rules.py:164  old_init(ctx);initialize_opening(s,ctx)
slay_battle_potions.py:206  if s.state_ready(ctx):gear(s,ctx);native_slots(s,ctx)
slay_battle_potions.py:137  data=old_gear(mod,ctx)
slay_adventure_gear.py:133  data=records(s,ctx)['gear']
KeyError: 'gear'
```

宿主把它包成 `notice Lost connection to the multiworld server, type /connect to reconnect | 'gear'`，所以界面看起来是「掉线」。

**这是运行时 bug（基线同源），不是我们的移植问题**：`slay_the_starcraft.py` / `slay_launcher.py` / `slay_run_options.py` / `slay_features.py` / `SlayTheStarCraft.py` 在基线与本仓之间 `diff` 全部无输出。

### 3.2 对照（同一份生成物，只改 `enabled`）

把基线新生成的 `Runs/4f179996332e7322` 复制两份到本仓 `runtime/Runs/`（基线原样未动），只改 `run.json.enabled`：

| 旅程 | `enabled` | 首帧 | 结论 |
|---|---|---|---|
| `probe_enabled_false` | `false` | `console`×2 → `notice … | 'gear'` → `console Traceback` | **必现** |
| `probe_enabled_true` | `true` | `console`×3 → `route` | **正常** |

---

## 4. 我们那份与能玩的那份差在哪

| 字段（`run.json`） | 基线能玩的 `d0a2a106e30a5207` | 我们 `b2e7f1406cd68390` | 说明 |
|---|---|---|---|
| `enabled` | `false` | `true` | 基线那份其实已被关掉；它能玩是因为走的是基线 Kivy 端（§6.3） |
| `game_mode` | `adventure` | `expedition` | 模式不同 |
| `campaign_length` / `choice_layers` | `30` / `29` | `40` / `39` | 由生成器决定，**与请求体 `layers` 无关** |
| `fog_of_war` | `false` | `true` | expedition 默认开；基线那份是 Kivy 端传了 fog=false |
| `enable_potions` / `enable_relics` | `true` | 缺 | expedition 分支不写；**实测不影响** |
| `developer_free_select` | `true` | 缺 | 只有 custom 才写；**battle 选关实测不需要** |
| `minimum_mutators` / `minimum_blessings` | `0` / `0` | `2` / `2` | expedition 固定 2（`generate_run:410-411`） |

请求体逐项替换（读代码 + 两次真实生成，见下）：`layers` / `choices` 改了**生成物不变**；`seed` 只换随机流；`custom=null → 开发自定义档` 只多出 `developer_*` 与 `difficulty_preset:null`；`mode` 换分支但两种都正常开局。

- 我们的后端 8903（`SLAY_PORTABLE_ROOT=本仓 runtime`）+ 我们的请求体 → `01bdd505e09f4f49`：`{enabled: True, game_mode: 'expedition', difficulty_preset: 2, campaign_length: 40, choice_layers: 39, fog_of_war: True, minimum_mutators: 2}`。
- 基线根 8901 + 同一请求体 → `4f179996332e7322`：`{enabled: True, game_mode: 'expedition', difficulty_preset: 2, developer_free_select: <MISSING>, enable_potions: <MISSING>}`。

「少了文件」只是开局前后的差异（`slay_state.json / seed.apsave / .journey.lock / checkpoints/`）；「`rooms.expedition` 空字典」只会在 `enabled:false` 的会话里被看到 —— 那是 §3 里 `DEFAULT_STATE` 的拷贝。

---

## 5. 实测：建旅程 → 会话 → select → briefing → launch

**我们自己的 runtime（推荐）**：8903，`POST /api/journeys` → `01bdd505e09f4f49`（`enabled: True`）；`POST /api/sessions` → 首帧 `console`×3 + `route`（无 Traceback）；
`select {"mission":23}` → `choices 初始馈赠`；`choose …initial_jade_charm` → `route`（frontier：`142 battle` / `32 event`）；
`select {"mission":142}` → `briefing 神勇小白鼠 / Lab Rat (Terran) factors=['劫掠者杀戮小队','沃菲尔德的援军']`；
`launch {"mission":142,"windowed":true}` → `{"event":"launch"}` + `route(running)`，日志 `正在准备地图和模组 → 正在准备快捷键配置 → 正在启动星际2并连接本地接口 → SC2 startup version …`。
**整段会话 83 帧：KeyError=0，Traceback=0。**

**基线 generate.py + 我们 runtime**：8901 → `4f179996332e7322` → 会话 `s4b5d27f3fe4e`：`route(23 gift)` → `choices 初始馈赠` → `choose initial_giant_capsule` → `launch 32` → `choices ！？蛇？!` → `select 2` → `briefing 不法之徒 / The Outlaws (Terran)` → `launch {"mission":2,"windowed":true}` → `{"event":"launch","accepted":true}` → SC2 启动 → `?SendMessage 检查点完成：叛军基地；获得：+50军费`。**KeyError=0。**

---

## 6. 顺带发现（会挡住玩家，不在本次「修 KeyError」范围）

1. **`launch` 不带 `windowed` 只发简报**：`session.py:667` `if kind == "battle" and (action == "inspect" or action == "launch" and "windowed" not in command): show_briefing(); continue`。实测 `launch {"mission":2}` 只有 briefing，带 `windowed` 才有 `launch accepted`。前端只发 mission 时表现就是「点了开始任务没反应」。
2. **状态文件路径变量名不一致**：`slay_the_starcraft.py:1740-1750` 只认 `SLAY_RUN_DIR`；`server/slay_web/process.py:36` 设的是 `SLAY_DESKTOP_RUN`。目前实测状态仍落进 `runtime/Runs/<id>/slay_state.json`（另有路径），但若哪天落到 `Archipelago/` 下全局单份，多份旅程会互相覆盖。
3. **基线那份能玩的旅程自己 `enabled:false`**：基线 Kivy 端在 `initialize_context` 前配好了 `slay_config`（`slay_launcher.py:1915-1930`）。用「客户端自己 `_load_local_config`」的这套去开**任何** `enabled:false` 的 run.json 都必炸（§3.2）。**这解释了「同一错误在基线安装下也复现」**。
4. **动作字段是 `mission` 不是 `node`**：`session.py:595` `mid = command.get("mission")`；发 `{"action":"select","node":23}` 会得到 `notice 节点状态已变化，请重新选择。`

---

## 7. 本次实验留下/新增的东西（可安全删除；基线已有文件一个没删没改）

| 路径 | 说明 |
|---|---|
| `基线…/Runs/f3958982f5ff2a14` | 8901 建旅程（custom 开发档），含 `slay_state.json`（有 `gear`） |
| `基线…/Runs/4f179996332e7322` | 8901 建旅程（我们的请求体），含 `slay_state.json`（有 `gear`） |
| `本仓 runtime/Runs/probe_enabled_false`、`probe_enabled_true` | §3.2 的复制对照 |
| `本仓 runtime/Runs/01bdd505e09f4f49` | §5 的完整通关验证 |
| 上一级 `星际尖塔-开发/probe_*.py`、`probe_req*.json`、`.acceptance/journey-gen-890{1,2,3}.log` | 临时脚本与后端日志 |

---

## 8. 可用的请求体（照抄即可）

```json
{"version":1,"mode":"expedition","preset":2,"custom":null,"commander":"raynor","races":["terran"],
 "layers":"30","choices":"4","name":"probe-ours","player":"Player","seed":""}
```

要基线 `Config/desktop-difficulties.json` 那条「标准（自定义）」时，把 `custom` 换成：

```json
{"difficulty":"hard","developer_mode":true,"developer_events_enabled":true,"developer_skip_battles":true,
 "developer_free_select":true,"victory_credit_reward_multiplier":1,"starting_credits":800,"item_credit_reward":50,
 "mutation_quality":0,"blessing_quality":0,"act_mutations_1":1,"act_blessings_1":1,"act_mutations_2":2,"act_blessings_2":0,
 "act_mutations_3":3,"act_blessings_3":0,"act_mutations_4":7,"act_blessings_4":0}
```

前提两条：**`run.json.enabled` 必须是 `true`**（生成器默认 true，别手改）；**`launch` 带 `windowed`**（§6.1）。

---

## 9. 复现命令

```bash
cd star-spire/server
SLAY_PORTABLE_ROOT=../runtime SC2PATH="D:/Game/BLZ/StarCraft II" python -X utf8 -m slay_web --port 8903 &
curl -s -X POST -H "content-type: application/json" -d '{"version":1,"mode":"expedition","preset":2,"custom":null,"commander":"raynor","races":["terran"],"layers":"30","choices":"4","name":"probe-ours","player":"Player","seed":""}' http://127.0.0.1:8903/api/journeys
curl -s -X POST -H "content-type: application/json" -d '{"run":"<run>"}' http://127.0.0.1:8903/api/sessions
curl -s -X POST -H "content-type: application/json" -d '{"action":"select","mission":23}'  .../actions
curl -s -X POST -H "content-type: application/json" -d '{"action":"choose","mission":23,"option":"<id>"}' .../actions
curl -s -X POST -H "content-type: application/json" -d '{"action":"select","mission":<battle>}' .../actions
curl -s -X POST -H "content-type: application/json" -d '{"action":"launch","mission":<battle>,"windowed":true}' .../actions
```
