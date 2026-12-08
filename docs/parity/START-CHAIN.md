# START-CHAIN：从选指挥官到进关卡（实测建档）

> 复现时间：2026-12-08 11:40–12:00（Asia/Hong_Kong）
> 复现方式：两个后端实例 + Playwright（chromium-1148）真实点按，截图与响应体落在 `star-spire/.acceptance/start/`
> 基线权威：`../基线源代码/Desktop/*.cs`、`../基线源代码/Archipelago/*.py`（只读，本次未改动）
> 本文只记录**实际命令输出**与**行号**；推断单独标「推断」。

---

## 0. 两个实例

| 实例 | 启动 | health 实测 |
| --- | --- | --- |
| 8772（别人在用，只读探测） | `python -m slay_web --fixtures --port 8772`（PID 12360，非本会话启动） | `{"ok": true, "version": "0.1.0", "fixtures": true, "sessions": 19}` |
| 8899（本会话自己的真实模式） | `python -X utf8 -m slay_web --port 8899` | `{"ok": true, "version": "0.1.0", "fixtures": false, "sessions": 0}` |

⚠️ 复现期间 `server/slay_web/process.py` 被并发修改了两次（11:47:48 → 11:48:39）。本文把**两个时点的实测**都记下来，并注明 mtime，避免把旧结果当现状。

---

## 1. 时序表：从选指挥官到进关卡

| # | 谁发起 | 调什么 | 期望 | fixtures 实测（8772） | 真实模式实测（8899） |
| --- | --- | --- | --- | --- | --- |
| 1 | 浏览器 `/setup` | `GET /api/config/desktop_profile`、`GET /api/config/desktop-difficulties` | 200，读玩家名与自定义难度 | **OK** 200 / 200 | **OK** 200 / 200 |
| 2 | 点「开始游戏」 | 前端 `start()`：`api.createJourney(setupRequest(...))` | POST `/api/journeys` | **OK** 200，4.8 ms | **FAIL** 400（0.11 s）／旧代码时 503 |
| 3 | 后端 | `app.create_journey` → `_synthesize_journey(body)` 或 `process.generate(body)` | 返回 `{id}` | **OK** 走本地合成 | **FAIL** 走真生成器，子进程非 0 退出 |
| 4 | 浏览器 | `navigate("/session/<id>/route")` | 进星图 | **OK** 落在 `/session/20261208-81ae0b/route` | **FAIL** 停在 `/setup`，弹「生成失败」 |
| 5 | 前端 session 层 | `POST /api/sessions {run}` | 200 `{sid, port}` | **OK** 200 | **OK** 200（`{"sid":"s429aa7a42db6"...}`），但子进程立刻崩 |
| 6 | 前端长轮询 | `GET /api/sessions/<sid>/frames?after=0` | 收到 `ready`/`route` 帧 | **OK** 22 帧一次返回 | **FAIL** 首帧即 `{"event":"error"}` + traceback（见 §3.3） |
| 7 | 用户点关卡节点 | `POST /api/sessions/<sid>/actions` | 回 `briefing` 帧 | **部分** 200 `{"ok":true}`，但**没有**新帧（回放是单向的） | 不可达（第 6 步已崩） |
| 8 | 点「开始任务」 | `{action:"launch"}` | `{"event":"launch","accepted":true}` | **只有回放里自带**（见 §2.3） | 不可达 |

---

## 2. fixtures 模式（对照组）

### 2.1 交互链：从 /setup 点「开始游戏」到进星图 —— OK

Playwright 实测（`.acceptance/start/fixtures-report.json`）：

```
POST /api/journeys   -> 200   {"id": "20261208-81ae0b"}
POST /api/sessions   -> 200   {"sid": "sc6d2a928f04a", "port": 8772}
GET  /api/journeys   -> 200
GET  /api/sessions/sc6d2a928f04a/frames -> 200
finalUrl             = http://127.0.0.1:8772/session/20261208-81ae0b/route
consoleErrors        = []
pageErrors           = []
```

截图：`.acceptance/start/fixtures-01-setup.png` … `fixtures-10-route.png`（星图正常渲染）。

代码依据：`server/slay_web/app.py:181-184`（fixtures 走 `_synthesize_journey`）、`app.py:79-106`（合成 manifest）、`server/slay_web/session.py:47-50`（fixtures 不起子进程）。

### 2.2 但 fixtures 的回放**不能**被用户点出来

`session.py:47-50` 里 fixtures 只 `_play_fixture()`，把 `fixtures/session.jsonl` 22 行**一次性**灌进帧缓冲；前端第一次轮询就把 22 帧全收了：

```
（replay.mjs 实测，.acceptance/start/fixtures-replay.json）
893 ms 收到全部帧：ready, route, choices×4, briefing, event_detail, effects,
        console, launch(accepted=true), shop, inventory, primal,
        mengsk_fiscal, mengsk_policy, facility×6
之后 4 秒×10 次采样：briefing 覆盖层 = false，页面上没有「开始任务」按钮
```

点节点之后再 `POST /actions` 返回 200，但**不产生任何新帧**（`fixtures-brief.json`：`actions` 只有一条 200，`frameEvents` 为空）。

结论：**fixtures 能证明「端点通、路由通、星图能渲染」，不能证明「选关→简报→开始任务」这条交互链通。** 简报面板只在回放恰好经过 `briefing` 帧的瞬间存在，人点不出来。

### 2.3 「launch 验过」的真实含义

回放脚本里确实有一帧 `launch`：

```
$ grep '"event":"launch"' server/slay_web/fixtures/session.jsonl
{"event":"launch","sources":["基线源代码/Archipelago/session.py:676-687",
 "基线源代码/Desktop/BridgeWindow.xaml.cs:115"],"accepted":true}
```

它是**录好的样本**，不是本机跑出来的。`frameRoutes.ts:55-57` 对 `launch` 只更新战斗锁、不切屏，所以这帧在 UI 上等于没发生。

---

## 3. 真实模式（不带 --fixtures）

### 3.1 第 2 步就断：`POST /api/journeys` 400

```
$ curl -s -w '
status=%{http_code} time=%{time_total}s
' -H 'content-type: application/json'     -d '{"version":1,"mode":"adventure","preset":2,"custom":null,"commander":"raynor",
         "races":["terran"],"layers":"4","choices":"4","name":"final-probe",
         "player":"Player","seed":""}'  http://127.0.0.1:8899/api/journeys

{"error": "Traceback (most recent call last):
  File "…\_素材库\app\generate.py", line 111, in <module>

    directory, _ = generate_run(**generation_options(request))

  File "…\_素材库\Runtime\Archipelago\worlds\sc2\slay_launcher.py", line 467, in generate_run

    raise RuntimeError(f"Slay/Archipelago generator files are missing from {ap_root}")

RuntimeError: Slay/Archipelago generator files are missing from …\_素材库\Runtime\Archipelago
"}
status=400 time=0.113020s
```

断点位置与原因：

| 位置 | 代码 | 事实 |
| --- | --- | --- |
| `server/slay_web/process.py:59-88` | `resolve_script("generate.py")` 依次试 `portable_root`、`ap_dir`、`app_dir`、基线的 Archipelago/Desktop/Backend | 现落到 `_素材库/app/generate.py` |
| `server/slay_web/process.py:91-108` | 子进程 `cwd = layout.ap_dir()`（`Runtime/Archipelago`） | 与真安装一致 |
| `_素材库/Runtime/Archipelago/worlds/sc2/slay_launcher.py:459-467` | `generate_run` 要求 `ap_root/SlayTheStarCraft.py` 与 `ap_root/Generate.py` 都存在 | 两个文件都**不在** ap_root |
| `server/slay_web/process.py:128-144` | `child_error` 只把 `ModuleNotFoundError` 转成结构化 503，其余照旧 `ValueError(text[-1600:])` | 于是这次是 **400 + 原始 traceback** 直接进「生成失败」弹窗 |

缺失资产实测：

```
$ ls _素材库/Runtime/Archipelago/SlayTheStarCraft.py _素材库/Runtime/Archipelago/Generate.py
ls: cannot access '_素材库/Runtime/Archipelago/SlayTheStarCraft.py': No such file or directory
ls: cannot access '_素材库/Runtime/Archipelago/Generate.py': No such file or directory

$ ls _素材库/Runtime/Archipelago/ | head
APRogue.galaxy  …  slay_*.py  worlds/  BattleUI/  slay_zhcn.py   # 没有 Generate.py / SlayTheStarCraft.py / slay_zhcn.json
```

### 3.2 更早时点的同一跳（process.py 11:47:48 之前的解析顺序）

```
{"error": "Traceback (most recent call last):
  File "…\基线源代码\Desktop\generate.py", line 84, in <module>

    from worlds.sc2.slay_launcher import generate_run

ModuleNotFoundError: No module named 'worlds.sc2.slay_launcher'
"}
status=400   （11:41 实测，旧 process.py：只试 ap_dir 与基线三个目录，cwd 取脚本所在目录）
```

11:47 之后同一跳变成结构化 503（消息 `生成旅程失败：Python 运行库缺少 worlds.sc2.slay_launcher。`），11:48 之后又变成 §3.1 的 400。**同一台机器、同一次点击，错误码和文案在 20 分钟里变了三次** —— 这本身就是「别的开发者报无法启动」的一部分来源。

### 3.3 第 5–6 步：旅程目录建好了，会话子进程也起不来

即使用已有旅程目录直接开会话（绕过生成器）：

```
$ curl -s -H 'content-type: application/json' -d '{"run":"20261208-ffb015"}' http://127.0.0.1:8899/api/sessions
{"sid": "s429aa7a42db6", "port": 8899}                      # 200，进程确实拉起来了

$ curl -s 'http://127.0.0.1:8899/api/sessions/s429aa7a42db6/frames?after=0&timeout=4000'
{"next": 20, "frames": [
 {"event":"error","message":"[Errno 2] No such file or directory: '…\_素材库\Runtime\Archipelago\slay_zhcn.json'"},
 {"event":"console","message":"Traceback (most recent call last):"},
 {"event":"console","message":"  File "…\_素材库\app\session.py", line 431, in <module>"},
 …
 {"event":"console","message":"  File "…\_素材库\app\session.py", line 79, in session"},
 {"event":"console","message":"    from BattleUI.effects import battle_rows, commands as battle_help_commands"},
 {"event":"console","message":"  File "…\Runtime\Archipelago\BattleUI\effects.py", line 7, in <module>"},
 {"event":"console","message":"    from slay_zhcn import tr"},
 {"event":"console","message":"  File "…\Runtime\Archipelago\slay_zhcn.py", line 15, in <module>"},
 {"event":"console","message":"    DATA = json.loads(RESOURCE.read_text(encoding="utf-8"))"}]}
```

链条：`server/slay_web/session.py:51-52` 用 `process.start("session.py", …)` → `process.py:59-88` 解析到 `_素材库/app/session.py` → 该脚本 `_素材库/app/session.py:79` 导入 `BattleUI.effects` → `Runtime/Archipelago/BattleUI/effects.py:7` 导入 `slay_zhcn` → `Runtime/Archipelago/slay_zhcn.py:15` 读 `slay_zhcn.json` → **文件不在**。

```
$ find . -name 'slay_zhcn.json'
./星际尖塔-开发/基线源代码/星际尖塔重构版 (1)/星际尖塔重构版/Runtime/Archipelago/slay_zhcn.json
./星际尖塔-开发/废弃/星际尖塔重构版-基线/…/slay_zhcn.json
./星际尖塔-开发/废弃/未合并新版资产/…/slay_zhcn.json
                                       # _素材库/Runtime/Archipelago 下没有
```

### 3.4 界面表现

- 旧状态（11:41）：`生成失败` + 整段 Python traceback（`.acceptance/start/real-04-after-start.png`）。
- 结构化状态（11:52）：`生成失败 / 生成旅程失败：Python 运行库缺少 worlds.sc2.slay_launcher。`（`real2-04-after-start.png`）。**提示文案第三行被弹窗右边裁掉**（"只想看/界面可用 --fixtures。" 卡在边框上）。
- 当前状态（11:58，process.py 11:48:39）：又退回 400 + 原始 traceback。
- 三种情况用户都停在 `/setup`，「开始游戏」可以重复点。

---

## 4. 三档归类

### A. 在开发者机器上**必然失败**

| # | 现象 | 根因（file:line） | 证据 |
| --- | --- | --- | --- |
| A1 | 真实模式点「开始游戏」必失败，永远进不了星图 | `_素材库/Runtime/Archipelago` 缺 `Generate.py` + `SlayTheStarCraft.py`，而 `worlds/sc2/slay_launcher.py:459-467` 硬性要求两者；`server/slay_web/app.py:185` 无条件走真生成器 | §3.1 的 400 响应体；`ls` 两条 No such file |
| A2 | 就算旅程目录已有，真实会话也起不来 | `Runtime/Archipelago/slay_zhcn.json` 缺；`slay_zhcn.py:15` 直接读它；导入链 `app/session.py:79 → BattleUI/effects.py:7 → slay_zhcn` | §3.3 的 `{"event":"error"}` 首帧 |
| A3 | 基线源码树**不提供**这些文件，回退救不了 | `基线源代码/Archipelago` 只有 session/shop/facility/… 12 个 `.py`，没有 `Generate.py`/`SlayTheStarCraft.py`/`slay_zhcn.*`（`ls` 实测）；存在的那几份都在 `星际尖塔重构版 (1)/`（AGENTS.md 明令「不要按这些做移植依据」）与 `废弃/` | §3.3 的 `find` 输出 |

### B. **条件失败**（机器/时点不同就不同）

| # | 现象 | 根因（file:line） | 证据 |
| --- | --- | --- | --- |
| B1 | 错误码与文案在 20 分钟内从 400→503→400 跳 | `process.py:128-144` 的 `child_error` 只看 `ModuleNotFoundError`；`process.py:68-78` 的 `resolve_script` 候选表被反复改 | 同一台机器三次实测（§3.1/§3.2） |
| B2 | 第一次解析落到基线 `Desktop/generate.py` 时，报的是"找不到 worlds.sc2.slay_launcher" | 旧 `process.py` 把 `cwd` 设成脚本目录，`Desktop/` 下没有 `worlds` 包；基线 `Backend/` 里那份也救不了（无 `__init__.py`，实测仍 ModuleNotFound） | `Desktop/generate.py:84` + 实跑 `PYTHONPATH=Backend;Archipelago;Desktop` 仍报同一句 |
| B3 | 换台装了完整 Archipelago 的机器就能过 A1 | 推断（未在其他机器实测）：官方发行包里 `Runtime/Archipelago` 带 `Generate.py`/`SlayTheStarCraft.py`/`slay_zhcn.json` | `杀戮际霸/…/Runtime/Archipelago/Generate.py` 存在（`find` 命中） |

### C. **只是提示不清**（功能不坏，但会把开发者带到错方向）

| # | 现象 | 根因（file:line） | 证据 |
| --- | --- | --- | --- |
| C1 | 「生成失败」弹窗把 Python traceback 原样贴给用户，或 503 文案第三行被裁 | `screens/setup/index.tsx:61-63` 直接把 `error.message` 交给 `showNotice`；`process.py:144` 返回 `text[-1600:]`；`BusyModal.tsx:31-44` 不换行不滚动 | `real-04-after-start.png`、`real2-04-after-start.png` |
| C2 | 文档/注释仍写「fixtures 下整条链通」，容易被当成"真实模式也能走" | `app.py:182-184` 注释只说"开发时走得通"；实际 fixtures **点不出**简报（§2.2） | `fixtures-replay.json` |
| C3 | `useSetup.ts:11-13` 的 shortcut 注释说 `desktop_profile`/`desktop-difficulties` 会被 404 挡，实际 `layout.py:61-69` 已放行、实测 200 | 注释过期 | `GET /api/config/desktop_profile -> 200` |
| C4 | 失败要等 30 s 才看到（前端 `waitForURL` 超时前一直转圈） | `screens/setup/index.tsx:52` 先进 busy，`BusyModal` 没有超时/取消；`BusyModal.tsx:34` `onOpenChange={() => undefined}` 关不掉 | `real-report.json`：点击 6.7 s → 37.5 s 才出弹窗 |

---

## 5. 别的开发者最可能卡在哪三处（排序猜测 + 依据）

1. **A1：真实模式根本没有完整 Archipelago 运行时**（依据最强）
   一行 `curl` 就能复现：`RuntimeError: Slay/Archipelago generator files are missing from …\Runtime\Archipelago`（§3.1），且缺的两个文件在权威基线里也不存在（A3）。任何"重新拉代码、重开服务"都修不了。
2. **A2：旅程有了，会话仍然起不来（slay_zhcn.json 缺失）**
   报错发生在 `BattleUI/effects.py:7`，看起来像 UI 代码坏了，实际是缺一个 JSON 资源（§3.3）。
3. **C1+B1：错误信息在三种形态之间跳，且不带可执行指引**
   同一台机器 20 分钟内 400(traceback) / 503(结构化) / 400(traceback) 三种表现；用户拿到的最后一屏要么是 traceback，要么是被裁掉一半的句子（§3.4、C1）。这会让人先去查前端或解析器，而不是查运行时。

---

## 6. 交付清单（现象 / 根因 / 最小修法 / 谁改）

| # | 现象 | 根因（file:line） | 最小修法 | 谁改 |
| --- | --- | --- | --- | --- |
| 1 | 真实模式点「开始游戏」400/503，进不了星图 | `worlds/sc2/slay_launcher.py:459-467` 要求 `Runtime/Archipelago/{SlayTheStarCraft.py,Generate.py}`；这两个文件不在素材库 | 把发行包里的 `Generate.py`、`SlayTheStarCraft.py` 补进 `_素材库/Runtime/Archipelago/`（打包/素材负责人），**不要**改生成器 | 运行时打包负责人（素材库），非后端代码 |
| 2 | 会话子进程首帧就 `error` | `Runtime/Archipelago/slay_zhcn.py:15` 读 `slay_zhcn.json`，文件缺 | 同 1，把 `slay_zhcn.json` 一并补进 `Runtime/Archipelago/` | 运行时打包负责人 |
| 3 | 失败被报成 400 + 原始 traceback | `server/slay_web/process.py:128-144` 只匹配 `ModuleNotFoundError`；`RuntimeError(...missing...)` 落到 `ValueError(text[-1600:])` | `child_error` 增加两条：`RuntimeError: Slay/Archipelago generator files are missing` 与 `No such file or directory: …slay_zhcn.json` → 结构化 `RuntimeMissing("RUNTIME_INCOMPLETE", …)`（503 + hint）。约 6 行 | 后端（`server/slay_web/process.py`） |
| 4 | 「生成失败」弹窗把 traceback 糊给用户、第三行被裁 | `screens/setup/index.tsx:61-63`；`BusyModal.tsx:31-44` | 前端只显示 `error.code`/`hint`（`http.ts` 的 `ApiError` 已带 status，补一个 body 解析取 `hint`）；弹窗加 `overflow:auto` + `white-space:pre-wrap` | 前端（`screens/setup`） |
| 5 | fixtures 被当成"整条链通"的证据 | `server/slay_web/session.py:47-50` 一次性灌 22 帧；`fixtures/session.jsonl` 里 launch 是**录好的** | 两种做法二选一：①在 `app.py:182-184` 注释与 README 里写明「fixtures 只覆盖 GET/渲染，不覆盖 actions」；②让 fixtures 按 `actions` 推进回放（按帧序号推进，收到 actions 才吐下一帧）。推荐 ①（零代码） | 文档/后端任一人（推荐 ①） |
| 6 | 失败前后 30 s 无反馈、弹窗关不掉 | `screens/setup/index.tsx:52`；`BusyModal.tsx:34` | `api.createJourney` 加 `AbortSignal`（`http.ts:88` 已经透传 signal）；超时 15 s 后 `showNotice("生成超时")` 并复位 busy | 前端（`screens/setup`、`session/http.ts`） |
| 7 | 注释过期，误导排查方向 | `useSetup.ts:11-13`（说配置端点 404，实际 200）；`process.py:62-64`（说 Runtime 里只有 session.py，实际还有 worlds/BattleUI） | 改注释，不动代码 | 前端/后端各自 |

---

## 7. 复现命令（可照抄）

```bash
cd <repo>/star-spire/server
C:/Python314/python.exe -X utf8 -m slay_web --port 8899      # 真实模式

BODY='{"version":1,"mode":"adventure","preset":2,"custom":null,"commander":"raynor",
 "races":["terran"],"layers":"4","choices":"4","name":"probe","player":"Player","seed":""}'
curl -s -w '
status=%{http_code}
' -H 'content-type: application/json' -d "$BODY"   http://127.0.0.1:8899/api/journeys          # 期望 {"id": ...}，实测 400 + traceback
curl -s -H 'content-type: application/json' -d '{"run":"<任一已存在旅程>"}'   http://127.0.0.1:8899/api/sessions          # 200，随后 frames 首帧就是 error
```

Playwright 驱动脚本（本次用的，未入库）：`.tmp-start-repro/{driver,chain,brief,replay}.mjs`；证据：`.acceptance/start/*.{png,json}`。

---

## 8. 没验证的

- 没有在**装有完整 Archipelago 运行时**的机器上跑过真实模式，所以「补上 3 个文件后整条链能不能通」是推断（B3）。
- 没有验证 `launch` 在真实会话里的行为（真实会话在第 6 步就崩了）。
- 8772 是别人的实例，只做了只读探测与一次 `POST /api/journeys`（产生 `_素材库/Runs/20261208-*` 的 fixture 目录）。
