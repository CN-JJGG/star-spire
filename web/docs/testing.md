# 测试策略：能用真后端就别用假帧

> 这一页是硬规则，不是建议。写测试/做验收时先对号入座：**你这一条到底证明了什么**。

## 分层（从低到高，越往上越接近"真的能用"）

| 层 | 起什么 | 证明什么 | 不能证明什么 |
|---|---|---|---|
| L0 静态 | 什么都不起 | 类型、契约、文件存在 | 运行时行为 |
| L1 fixture | 真 aiohttp 服务 + fixture 帧 | 传输层、UI 渲染、协议形状 | **后端业务逻辑** |
| L2 真后端（in-process） | 真 handler + 真 `slay_*` 模块 | 业务逻辑、字段、错误分支 | SC2 交互 |
| L3 真会话（子进程） | `entry.py` → 真 `session.py` | 导入链、协议通道、进程生命周期 | 没有存档时进不到战斗 |
| L4 真机 | SC2 + 真存档 | 全链路 | —— |

**规则**：任何"后端可用 / 这个动作能跑"的结论，至少要有 **L2 或 L3** 的证据。
只用 L1（fixture）得出的结论，必须写成「UI 可用」，不许写成「后端可用」。

## 现在各道门禁在哪一层

| 门禁 | 层 | 说明 |
|---|---|---|
| `pnpm typecheck`、`check-protocol.py` | L0 | 名字与类型 |
| `check-fixtures.py` | L0 | fixture 的键/值与 emit 源码对得上（`--selftest` 守值规则） |
| `check-pages.py` | L0 | Kivy 真页面有没有 React 落点（清单 `page-checklist.md` 是唯一人工输入） |
| `baseline.py --check` | L1 | 只证明渲染没变 |
| `e2e.py` | L1 + 真浏览器 | 真点击、真 WS，但帧是 fixture |
| `state_matrix_probe.py`（走 `probes.py`） | L1 + 真浏览器 | 可达状态 × 可点按钮逐个真点，断言不落到空白/错误页 |
| `unittest web/tests` / `test.py -j 4` | L0+1+2+3 | `test_hub/test_fixtures/test_server` 起真 aiohttp；`test_kivy_free` 走真 handler；`test_session_boot` 起真子进程 |
| `acceptance.py` | L0 | 结构完备度，不代表功能完备 |

## 必须真起后端的三类事

1. **改后端 handler 或 `slay_*` 模块** → 至少 L2（真模块 + 桩 env）；能起 L3 更好。
2. **改传输层（`server/hub/session_proc/entry/record`）** → 必须 L3：真子进程 + 真 WS 客户端。
3. **改协议字段** → L2 起手，并在汇报里给出**字段来源行号**；只用 fixture 改的，标 `TODO(真机)`。

## 怎么跑

```bash
# L2 + L3（不需要 SC2、不需要存档）
Runtime/Python/python.exe -m unittest discover -s web/tests -v

# L1 的浏览器层：真点击 + 真 WS
Runtime/Python/python.exe web/scripts/e2e.py

# 一条命令跑全部门禁（含 e2e / baseline；--skip 掉慢的）
Runtime/Python/python.exe web/scripts/gate.py
Runtime/Python/python.exe web/scripts/gate.py --skip e2e,baseline

# 浏览器探针（状态 × 控件矩阵、导航扫描、选角页…）：不进 CI，按需跑
Runtime/Python/python.exe web/scripts/probes.py --list
Runtime/Python/python.exe web/scripts/probes.py --only nav_scan,state_matrix

# L3 真会话（需要存档；没有就跳过，不许用假帧顶替）
Runtime/Python/python.exe web/scripts/dev.py --run "<存档目录>"
```

### 真会话（L3）怎么造数据

L3 要的不是「存档文件」，是一个 **run 目录** —— `session.py` 只收一个路径。

#### 必需文件与字段

| 文件 | 谁读 | 必需字段 | 缺了会怎样 |
|---|---|---|---|
| `run.json` | `session.py:88` 把目录写进 `SLAY_RUN_DIR`；`slay_the_starcraft.py:1760-1768` 拼成 `<run>/run.json`，`_load_local_config`（`:1897-1937`）解读 | `enabled: true`、`player_name`（须与连上的 slot 同名，`:1923-1937`），以及生成器写进去的整套配置（`run_id`/`run_seed`/`nodes`/`races`…） | 判成「Slay 模式关闭」，后续全空 |
| `seed.zip` | `slay_launcher.py:795-799` 先拒；再喂给 MultiServer | 生成器产出的 `AP_*.zip` 改名即可 | `RuntimeError: Missing seed.zip in …` |
| `manifest.json` | `slay_launcher.load_manifest`（`:162-178`）；`session.py:94` 用 `player_name` 当登录名 | `player_name`；`created_utc`/`last_played_utc` 只影响列表排序 | 返回 `{}` → `ctx.auth` 为空，AP 登录失败 |
| `slay_state.json` | `journey_saves.py:16` 的 `REQUIRED`；路径 `slay_the_starcraft.py:1987-1995`，读 `:2227-2243`，写 `:2693-2727` | —— | **启动不需要**：没有就地新建。只有 `journey_saves.capture()`（存档）要求它已经在 |
| `player.yaml` | 没有运行时代码读它（全仓 grep 只命中生成器） | —— | 不影响启动，留着当记录 |

两个「隐形文件」：`.journey.lock` 由 `journey_saves.exclusive`（`:21-29`）独占，同一个 run 只能开一个会话；`server.apsave` 由服务端写。

#### 官方生成路径（优先用它，别手写 run.json）

`slay_launcher.generate_run()`（`Runtime/Archipelago/worlds/sc2/slay_launcher.py:378-666`）就是启动器「生成旅程」按钮，两步子进程 + 落盘：

1. `SlayTheStarCraft.py`（与 `generate_slay_run.py` 同一份）→ 写 `Runtime/Archipelago/slay_the_starcraft_run.json` 与 `SlayTheStarCraftPlayers/SlayTheStarCraft.yaml`（`generate_slay_run.py:5153-5169`）
2. `Generate.py --player_files_path <players> --multi 1 --seed <run_seed> --outputpath <out>`（`slay_launcher.py:583-603`）→ 一个 `AP_*.zip` → 改名 `seed.zip`
3. 写 `run.json`（`:577`）、`player.yaml`（`:579`）、`manifest.json`（`:621-664`）

#### 这台机器上它停在哪（2026-12 实测）

1. **`ModuleUpdate` 的 pip 前置检查**：`Generate.py:18` 调 `ModuleUpdate.update()`（`ModuleUpdate.py:86-153`），逐条 `pkg_resources.require()` `Runtime/Archipelago/requirements.txt`。`requirements.txt:11` 的 `cython==3.2.4` 在本机 `Runtime/Python/Lib/site-packages` 里根本没有，于是它 `input()` 问「press enter to install it」：无 tty（直跑 Generate.py）→ `EOFError`、退出码 1；挂在管道上（session 的子进程）→ **永久卡住、一帧都不发**。服务端子进程（`MultiServer`）的导入链同样撞上它：`ServerProcess.start` 的 `output_tail` 里就是这条 cython 报错，于是 20 秒后抛 `Archipelago server did not become ready.`（`slay_launcher.py:888`）—— 这是本机 L3 唯一的硬卡点，与 SC2 无关。注意 `input()` 拿不到输入时它还会去 `pip install -r requirements.txt`（探针里出现过一次 pypi 索引请求），复现时别让它真跑完。（2026-12 起已用本页末尾「ModuleUpdate gate」里的开关关掉，本段保留为当时的实测记录。）
2. **跳过 gate 后还有一道 AP 断言**：`BaseClasses.py:694-700` 的 `fulfills_accessibility`（`Main.py:237/363` 调用）会拒掉一部分 seed，抛 `Fill.FillError: Could not access required locations…`。同一份 yaml 换个 AP seed 就过，所以要**换 seed 重来**：实测 `seed=1` 过，`424242`/`2026`/`20251206` 都被这条拒掉。

#### 本机最多能验到哪一步

| 步骤 | 结果 |
|---|---|
| 真生成器造 run 目录 | ✅ `run.json` + `player.yaml` + `seed.zip` + `manifest.json`（`seed=1`、`run_id=1d8f6162830f6e5e`） |
| `dev.py --run <dir>` | ✅ `SLAY_WEB_READY {"port": 8790…}`；✅ 会话子进程起得来；❌ 卡在 `ModuleUpdate` 的 `input()`，**零帧** |
| 跳过 gate 直跑 `session.py` | 走到 `server.start` 又撞同一个 gate → 只发一帧 `{"event":"error","message":"Archipelago server did not become ready."}` |
| 跳过 gate 起 MultiServer | ✅ `seed.zip` 有效：`Hosting game at 127.0.0.1:38070` / `server listening` |
| 会话连真本地 AP 服务端 | ✅ 真 `route` 帧（`missions`/`chart`/`credits`），并写出 `slay_state.json`；SC2 全程未启动 |

结论：**除游戏本体外的链路，本机能验到「真 session 连真本地 AP 服务端 + 真 route 帧」**（前提是跳过 pip gate）。

> 2026-12 更正：pip gate 已用引擎自带的 `SKIP_REQUIREMENTS_UPDATE` 在 web 的两条链路上关掉
> （见本页末尾「ModuleUpdate gate」一节），所以「`dev.py --run` 的原样路径上限是子进程启动即挂」
> 这一条**不再成立**；上表保留为关闭之前的实测记录。

#### 复现用的探针

都在 `Runtime/Archipelago/SlayTheStarCraftPlayers/_probe_run/`（被 `.gitignore:11` 的 `/Runtime/Archipelago/*` 忽略，不会提交）：

```bash
# 1) 真生成器两步跑（_ap_generate.py 只把 ModuleUpdate.update_ran 预设成 True，不装任何东西）
Runtime/Python/python.exe -X utf8 Runtime/Archipelago/SlayTheStarCraftPlayers/_probe_run/_build2.py 1
# 2) 原样路径：后端
Runtime/Python/python.exe web/scripts/dev.py --run "<绝对路径 …/_probe_run>" --port 8790
# 3) 跳过 gate 的会话（能到「服务端没起来」这步）
Runtime/Python/python.exe Runtime/Archipelago/SlayTheStarCraftPlayers/_probe_run/_session_probe.py "<绝对路径 …/_probe_run>" < /dev/null
# 4) 手动起本地 AP 服务端，再让 session 连它（只替换 server.start）
Runtime/Python/python.exe Runtime/Archipelago/SlayTheStarCraftPlayers/_probe_run/_multiserver_probe.py
PROBE_AP_PORT=38070 Runtime/Python/python.exe Runtime/Archipelago/SlayTheStarCraftPlayers/_probe_run/_session_live.py < /dev/null
```

探针里的 `manifest.json` 是按 `slay_launcher.py:625-657` 的键、拿真 `run.json` 的值补写的 —— `generate_run()` 里写它的那一步在本机过不了 gate，整条走不完。

两个坑：

- `--run` **必须给绝对路径**。`dev.py:16` 收 `Path` 原样转发，`session.py:359` 按**子进程 cwd（`Runtime/Archipelago`）**解析，相对路径会被拼成 `Runtime/Archipelago/Runtime/Archipelago/…` 然后 `FileNotFoundError`。
- 会话异常退出会留下 `.journey.lock`，下一个会话报「这个旅程已在另一个启动器中打开」；确认没有残留 python 进程后重跑即可。

## 反面清单（这些都算偷懒）

- 用 fixture 帧断言某个 action 生效。
- 在测试里 patch 掉 `session_proc.command()` 然后说"入口验证过"。
- 只跑 `check-protocol.py` 就说"协议没问题"（它只看名字）。
- "我在本地手点过"却没有脚本 —— 手点要么落成测试，要么落成 `docs/` 里一段可复制的命令。

## 已知无法自动化的部分

- **SC2 交互**：需要真存档 + 游戏进程。这类改动必须在汇报里写明「未在真机验证」，并给人工步骤。
- **触屏惯性**、OS 级鼠标移出窗口：headless 环境不可复现，只能靠指针捕获语义 + 人工核对。
### L2 覆盖不到的动作分支（缺什么才能跑）

`web/tests/test_actions_l2.py`（桩 env 在 `web/tests/_env.py`）真跑了 57 条处理器分支。
下面这些分支**没有**测试，因为跑通它们需要的东西不在 L2 的范围内；补测试前先补这些依赖，
不许用假帧顶替：

| action | 分支 | 缺什么才能跑 |
|---|---|---|
| `inventory` `use_material` | 真的用掉/装配消耗品 | `Inventory.use()` 走 `slay_consumable_actions` 与 `ctx.inventory_rows`：**真 slot 数据（连上 Archipelago 服务端的会话）** |
| `inventory` `discard_material` | 真的丢掉一件物资 | `discard_owned()` 要读已拥有消耗品：同上 |
| `shop` `buy` | 成交 / 价格变化 / 余额不足 | `Shop.buy()` 过 `shop_render_states`、`spending_power`、`purchase`：**真存档（run 目录的 `slay_state.json`）+ 服务端** |
| `shop` `lock_tech` `reroll_shop` `shop_service` | 真的锁定/刷新/丢弃 | 要 `records()` 的 `desktop_shop_hold` 与 `shop_stock`：**真存档** |
| `facility` `primal_open` `primal_edit` | 真的改造进化腔 | `PrimalChamber(rules, ctx)` 读德哈卡基因组：**真存档 + 德哈卡指挥官** |
| `mengsk_fiscal` `mengsk_slider` `mengsk_slot` | 真的调预算/换政策 | `slay_mengsk_statecraft.enabled(ctx)` 读指挥官配置：**真存档（蒙斯克）** |
| `bounty_accept` `bounty_cancel` `bounty_refresh` | 真的接/撤/刷新悬赏 | `slay_raynor_bounty` 的奖品板在 `ctx` 里：**真存档（雷诺）** |
| `facility` `facility_buy` `allocate` | 真的买 / 分配 | `Facility.buy/allocate` 读设施状态：**真存档** |
| `developer_shop` `developer_buy` | 真的买开发者商品 | `slay_developer_mode.enabled(ctx)` + 目录：**真存档且开了开发者模式** |
| `battle.room` | `launch` / `skip_battle` / `chest` / `gift` / `event choose` 成交 | `ctx.play_mission()` 要起 SC2；宝箱与馈赠走 `slay_battle_supplies` / `slay_expedition` 的真状态：**SC2 + 真存档** |
| `battle.room` | `developer_play` | `start_practice()` 会真起 SC2 进程：**SC2** |
| `route` `set_free_select` | 真读已安装关卡列表 | `slay_free_select.catalog()` 扫安装目录：**装过关卡的真实游戏目录** |

## fixture 真实性门禁（`check-fixtures.py`）

fixture 是手写帧，最容易和真机走偏。这个门禁只回答一件事：**fixture 里的键，后端真发得出来吗**。

- 真值取 `session.py` 与 `web/backend/slay_web/actions/*.py` 里每个事件的 emit 关键字参数；
  `emit("<event>", ...)` 和 `emit(target_event, ...)` 的映射都扫。
- `**xxx.snapshot()` 这类展开**不写白名单**，按接收者进源码读该函数的 `return` 键
  （`SOURCES`：shop / facility / inventory / rewards / primal_chamber / supply_cache / 蒙斯克）。
  所以 `rows`、`options`、`sections` 是解析出来的，不是「信任」出来的。
- fixture 有、emit 没有 → `SUSPECT`（失败）；emit 有、fixture 没有 → `MISSING`（信息级，不算失败）。
- 另加两条值检查 —— 键对不代表内容对：`world` 必须是 AP 任务名（`mission_tables.py`，
  例如 `Devil's Playground`）；`name`/`title` 出现机器键要查（`unit::Marine`；正常帧这里是显示名，真机也这样就说明条目缺显示名）。
- 输出 `FIXTURES_OK` 或 `FIXTURES_SUSPECT n`，后者非零退出；CI 里是强制的一步。

例外清单（`EXCEPTIONS`）只有 `event`：它是 `emit()` 自己加的信封键，不是任何关键字参数。
清单刻意保持这么窄 —— 一旦把 `**dict` 展开发出的键或协议层别名抄进去，`sections`
这种「后端根本不发」的键就会跟着被豁免，门禁就成摆设。新增例外必须写清原因，并按事件挂
（`EXCEPTIONS[event]`）。

不证明什么：值类型与业务语义、嵌套行键的完整性、真实业务逻辑 —— 那些归 L2/L3。
临时目录可以直接验证：`python web/scripts/check-fixtures.py .tmp-fixtures/`。

### 值校验（2026-12 加，`--selftest` 守门）

上面那条门禁原本只管「键」—— 键对了值照样能走偏（`token` 写成 `"tok-1"`、`price` 写成字符串、
`name` 与 `title` 不是同一个东西）。现在同一支脚本多判下面这几类值，报告都指到 `文件:行号`：

| 检查 | 真值来源 | 允许的形状 |
|---|---|---|
| `token`（`rows[]` / `options[]` / `services[]` / `permissions[]` / `cultures[]` / `removeOptions[]` / `discardOptions[]`） | `secrets.token_hex(12)`：`shop.py:121`、`facility.py:84`、`inventory.py:88` | 24 位小写 hex；不可操作的行发空串（`inventory.py:75`） |
| `options[].id` | 报价键来自 `rewards.py:31` 的 `token_hex(12)`；事件分支自己挑的是语义键 | 24 位小写 hex，或语义键 `[a-z][a-z0-9_]*`（可带 `:数字`）：`chest` / `relic` / `page:1` / `overmind_*` |
| `price` / `credits` / `refreshCost` / `slotsPrice` | `shop.py:144`、`facility.py` 的 `quote_row` | 数字（int/float，布尔不算）；`price >= 0` |
| `chart[].id` / `chart[].lane_count` | `route_view.py:46-47`（`mid` / `max(2,int(...))`） | `id` 是整数；`lane_count` 存在时是 1–6 的整数 |
| `rows[].name` 与 `rows[].title` 同时存在 | `inventory.py:43` 会拼「 · 已进化」 | 两者相等，或 `title` = `name` + ` · …` / `（…）` / ` (…)` / `：…` |

改规则先跑 `python web/scripts/check-fixtures.py --selftest`：它不读磁盘，在内存里造 5 个坏样例
（每条规则一个）和 1 个好样例，断言坏样例各自被抓到、好样例一条不报，最后打印 `SELFTEST_OK`。

所以上面「不证明什么」里的**值类型**从此不再成立；业务语义（这个 token 真能买、这个价格真会变）
与真实存档下的取值仍然归 L2/L3。

### ModuleUpdate gate：为什么「开始新冒险」会挂住，以及它怎么关掉的（2026-12）

#### 根因（一条链，逐环节可复现）

1. `Generate.py:18` 与 `CommonClient.py:15` 在 import 之后立刻调 `ModuleUpdate.update()`
   （`Runtime/Archipelago/ModuleUpdate.py:86-153`）。会话子进程是 `session.py:39` → `CommonClient`，
   所以**生成**和**装载旅程**走的是同一道 gate。
2. `update()` 逐条 `pkg_resources.require()` `Runtime/Archipelago/requirements.txt`；
   `requirements.txt:11` 的 `cython==3.2.4` 在 `Runtime/Python/Lib/site-packages` 里不存在。
3. 不满足 → `ModuleUpdate.py:152` 的 `confirm()` → `input("\n… press enter to install it")`：
   - stdin = `/dev/null`（直跑）→ `EOFError`，退出码 1；
   - stdin = **活管道**（`session_proc` 给会话子进程的 `stdin=PIPE`，后端进程本身也是）→
     **永不 EOF，永久挂住**，一帧都不发（实测 10s 无进展）；
   - 真回了车 → `update_command()` → `python -m pip install -r …` → **联网到 pypi**。

#### 关掉它不需要改 Runtime 一行

`ModuleUpdate.py:20-25` 自带官方开关 `SKIP_REQUIREMENTS_UPDATE=1`（`1`/`true`/`yes` 都认）。
它在 **import 时**求值成 `_skip_update`，`update_ran` 随之直接为 True，`update()` 见
`if not update_ran` 不成立就返回 —— 不读 stdin、不开 socket、不跑 pip、也不扫 `worlds/*/requirements.txt`。

设置点有两处，**少一个就有一条链路会挂**：

| 链路 | 位置 | 备注 |
|---|---|---|
| 会话子进程（`entry.py` → `session.py` → `CommonClient`） | `web/backend/slay_web/session_proc.py` 的 `environment()` | 这是会话子进程环境的唯一来源 |
| 生成（`actions/journey.py` → `slay_launcher.generate_run`） | `web/backend/slay_web/actions/journey.py`，在调 `_generate_run()` 之前 `os.environ.setdefault(...)` | 生成器子进程由 `_run_streamed` 起（`slay_launcher.py:316-356`），`Popen` **不传 `env=`**，继承调用方这一刻的 `os.environ` |

#### 门禁清单：ModuleUpdate 在 Web 无 tty 环境下每一道 gate 的表现

| 位置 | 条件 | 无 tty 的表现 | 要不要处理 |
|---|---|---|---|
| `:8-17` | import 时的 Python 版本检查（win32/darwin 要 3.11.9 ≤ v < 3.14，其它平台 3.11 ≤ v < 3.14） | `RuntimeError` 退出 1，**不挂、不问** | 不用。便携运行时是 3.13.16，在范围内；换解释器版本会立刻炸出来，不会被掩盖 |
| `:12-14` | 3.11.9 ≤ v < 3.11.13 | 一条 `UserWarning`（已知安全修复缺口） | 不用 |
| `:20-25` `sys.frozen` / `multiprocessing.parent_process()` | 冻结版或非父进程 | 自动跳过 | 不用；web 两条链路都不是这两种 |
| `:20-25` `SKIP_REQUIREMENTS_UPDATE` | 我们设的那条 | 跳过 | **这就是修法** |
| `:54-59` `check_pip()` | 只在真的要动 pip 时调用 | `RuntimeError: pip not available`，不挂 | 不用；本机有 pip |
| `:62-67` + `:149-152` `confirm()` → `input()` | 任一 requirements 不满足 | 无 tty：`EOFError` 退出 1；活管道：**永久挂住** | **已用开关绕开**。只要 `SKIP_REQUIREMENTS_UPDATE=1`，走不到这里 |
| `:76-83` `install_pkg_resources()` | `pkg_resources` 缺失 | 同样 `input()` → 上述两种结局 | 同上（本机 `pkg_resources` 就在 `site-packages` 里，不会进这一支） |
| `:70-73` + `:94-96` `update_command()` → `pip install -r` | `force=True` 或确认之后 | **联网到 pypi**，无超时地重试 | 同上；开关下不会调用 |
| `:157-168` `__main__` 命令行（`-y`/`-f`/`-a`） | 手动跑 ModuleUpdate | 与 web 无关 | 不用 |

#### 回归测试

`web/tests/test_module_update_gate.py` 在**真解释器**里跑**真 `ModuleUpdate.py`**
（`_skip_update` 是 import 时求值的，所以换 env 必须在子进程里换）：

```bash
Runtime/Python/python.exe -m unittest discover -s web/tests -p "test_module_update_gate.py" -v
```

四条断言：

1. `SKIP_REQUIREMENTS_UPDATE=1` 时 `update()` 立即返回；`input` / `socket.socket` /
   `subprocess.Popen` 的替身计数全为 0 —— 不读 stdin（不挂）、不开 socket（不联网）、不起 pip。
2. 同一个探针**去掉开关**，它会真的问「press enter to install it」并以 `EOFError` 退出 1 ——
   证明第 1 条不是空断言。探针会临时往 `requirements_files` 里塞一条不存在的依赖，
   所以这条不依赖「本机恰好缺 Cython」。
3. `session_proc.environment()` 带这个变量。
4. `journey.generate()` 在调生成器**之前**就把它设进 `os.environ`（子进程靠继承拿）。

#### 验证：真生成器在 temp 目录产出一个 run（2026-12 实测）

```bash
cd <项目根>
export SLAY_PORTABLE_ROOT="<temp 目录>"      # 只把 run 目录改到 temp，不碰 Runtime
export SKIP_REQUIREMENTS_UPDATE=1
echo '{"version":1,"mode":"adventure","preset":2,"races":["terran"],"player":"Probe","name":"probe-gate","commander":"raynor","choices":4,"seed":"1"}' \
  | Runtime/Python/python.exe -X utf8 generate.py
```

实测：**6 秒、退出码 0**，产出 `<temp>/Runs/b749abb2ffb4aac0/{run.json,seed.zip,manifest.json,player.yaml}`；
`_load_local_config`（`slay_the_starcraft.py:1897`）能装配它：`enabled=true`、
`game_mode=adventure`、`nodes=59`、`run_id` 与目录名一致。
（`seed` 必须是**字符串**，`generate.py:32` 对它调 `.isascii()`；传数字会 AttributeError。）

#### Cython 到底要不要：不需要

全仓真正用 Cython 的只有可选加速模块 `Runtime/Archipelago/_speedups.pyx`
（`setup.py:62,655` 编译；`NetUtils.py:517-537` 拿不到就**退回纯 Python** `LocationStore`，
只打一条 `UserWarning`）。`requirements.txt:11` 把它列成硬依赖只是 pip 检查的口径，
与实际运行无关 —— 上面那次真生成全程只多一条 `_speedups not available. Falling back to pure
python LocationStore.` 的警告，其余一切照跑。所以正确做法是**跳过 gate**，不是补装 wheel
（本机也不许联网装）。

## CI 里跑什么（`.github/workflows/ci.yml`）

干净 checkout 的判据：只有入库文件（`git archive HEAD`），没有 `Runtime/Archipelago` 引擎、
没有 `Runtime/Python`、没有 Blizzard 资产、没有 `node_modules`。本地用 Python 3.12 实测：

| 命令 | 需要什么 | 干净 checkout 结果 |
|---|---|---|
| `python web/scripts/check-protocol.py` | 纯标准库；读 `app/session.py`、`web/backend/slay_web/{protocol.py,actions/}`、`frontend/src/protocol/*.ts` | ✅ 19 events / 53 actions 对齐，exit 0 |
| `python web/scripts/check-fixtures.py` | 纯标准库；`Runtime/Archipelago/worlds/sc2/mission_tables.py` 缺失只 warn 并跳过 world 校验 | ✅ FIXTURES_OK，exit 0 |
| `python web/scripts/acceptance.py` | 纯标准库；依赖 `web/.github/workflows/frontend.yml` 仍在场 | ✅ ACCEPTANCE 5/5，exit 0 |
| `python web/scripts/check-file-size.py` | 纯标准库；只告警，永远 exit 0 | ✅ exit 0（本机 6 个文件超限） |
| `python web/scripts/check-docs.py` | **需要引擎**：`unittest.discover` 会 import 4 个 L2 模块（`test_fields_l2` / `test_icons_l2` / `test_new_content_l2` / `test_summary_l2`），顶层 `import worlds.sc2...`；另外要 `aiohttp` / `websockets` | ❌ exit 2（4 个 `_FailedTest`）；CI 里有引擎才跑，否则打 warning 跳过 |
| `python web/scripts/test.py -j 4` | 纯标准库 + `aiohttp` / `websockets`；引擎相关模块由脚本按 `Runtime/Archipelago/Utils.py` 不存在自行跳过 | CI `tests` job |
| `pnpm -C web/frontend install --frozen-lockfile` → `typecheck` → `build` | Node 22 + pnpm 11（`pnpm-lock.yaml` 是 v9.0） | ✅ 本机 pnpm 11.21 / node 24 实测通过（96 modules，163ms） |

三个 job：

- `frontend`：`pnpm install --frozen-lockfile` → `pnpm typecheck` → `pnpm build` → 调 `check-file-size.py`（告警不拦路）。
- `gates`：`check-protocol.py`、`check-fixtures.py`、`check-docs.py`（有引擎才跑）、`acceptance.py`；**不装第三方包** —— 上面三道能跑的门禁都是纯标准库。
- `tests`：`python web/scripts/test.py -j 4`；装 `aiohttp websockets`（`web/tests` 的 L1/L2 需要）。

触发是 `push` 到 `main` + `pull_request`，`concurrency` 按 ref 取消旧跑。CI 里**不跑**的：`smoke.py` / `e2e.py` / `baseline.py`（要浏览器或完整运行时）、`dev.py`（要真存档）。这些的判断标准见本页开头「分层」。

