# 真点击 E2E：点了按钮到底发了什么

`web/scripts/e2e.py` 用无头 Chrome 的 CDP 做**真鼠标点击 / 真按键**，断言两件事：

1. 后端收到的 action JSON 与预期逐字段一致；
2. 界面有对应的可见变化。

截图（shot.py / baseline.py）证明「画得对」，smoke.py 证明「帧能推」，这个脚本证明「手点下去发的东西对」。
`--run`（真会话）那条只证明「后端真发来 route 帧、星图真渲染出节点」，不证明任何 action。

---

## 跑

```bash
python web/scripts/e2e.py                     # 15 条 fixture 场景（真点击）；dist 不存在会提示构建并退出 2
python web/scripts/e2e.py --dist <目录>        # 换一份构建产物（负向证明 / 多代理并行）
python web/scripts/e2e.py --browser <exe>     # 或 SLAY_BROWSER；默认按 shot.py 的顺序探测 Chrome/Edge
python web/scripts/e2e.py --run <存档目录>     # 真会话（起 dev.py --run，会启动 SC2）；与 --dist 互斥
```

- **不装依赖**：只用标准库 + 项目便携运行时自带的 `websockets`。用系统 `python` 跑时，
  若没有 websockets 会自动 `execv` 到 `Runtime/Python/python.exe` 再跑一次（同一份 argv）。
- **不跑构建**：直接用现有 dist；没有就提示 `pnpm --dir web/frontend build`。dist 必须是含当前 `screens/developer` 的构建——产物早于开发者房间时，只有 n 会红（不是测试误报，先重建）。
- 退出码：全绿 0；有失败 1；dist 缺失 / `--run` 与 `--dist` 同用 / `--run` 目录不存在 2。
- 没传 `--run` 时最后有一行 `[SKIP] run 真会话（--run <存档目录>）SKIP(no run dir)`：
  **真会话没法用 fixture 冒充，所以只跳过、不代跑**。

---

## 一次运行做了什么

### fixture 模式（默认，15 条场景）

1. **起后端（fixtures，端口 0）**，带 `--log-actions`：

   ```
   python -c "import os, pathlib, sys; sys.path.insert(0, sys.argv[1]); import slay_web.server as s;
              s.DIST = pathlib.Path(os.environ.get('SLAY_E2E_DIST') or s.DIST); s.main(sys.argv[2:])"
          <web/backend> --fixtures --port 0 --log-actions
   ```

   从 stdout 读 `SLAY_WEB_READY {"port": ...}` 拿端口。
   便携运行时是 embed 版（`python313._pth` 不含 cwd），`-m slay_web.server` 找不到包，所以用 `-c` 显式插 `sys.path`。
   `--dist` 只改 `server.DIST`（通过环境变量 `SLAY_E2E_DIST`），共享 dist 一个字节不动。
2. **起浏览器**：`--headless=new --disable-gpu --remote-debugging-port=<空闲端口>`，读 `<profile>/DevToolsActivePort`。
   注意：Chrome 158 只在 `--remote-debugging-port=0` 时写这个文件；固定端口不写（实测）。
   脚本两种都处理——文件写了就以它为准，没写就用已探测的空闲端口，并先用 `/json/list` 确认端口能应答。
3. **连 CDP**（`websockets.sync`）→ `Page.enable` → 注入 `Page.addScriptToEvaluateOnNewDocument`：
   包一层 `WebSocket`，数「页面收到几帧」（`window.__e2e.frames`）并记下每个事件最近一帧
   （`window.__e2e.last[event]`）→ `Page.navigate` → 等到星图节点出现。
   **断言里要用的 id（mission / option）都从 `last` 里那帧读**，不写死 fixture 的值。
4. **输入全走浏览器输入管线**：
   - 点击 = `Input.dispatchMouseEvent`（`mousePressed` / `mouseReleased`），坐标取元素中心；
     点之前用 `elementFromPoint` 确认命中目标，被遮挡/没渲染直接判失败（不会「点了别的东西还过」）。
   - 按键 = `Input.dispatchKeyEvent`（`rawKeyDown` / `keyUp`，带 `windowsVirtualKeyCode`）。
5. **断言后端收到的 action**：解析 stderr 里的 `ACTION <原始 JSON>` 行——这是「后端收到了什么」的唯一依据，
   不是看页面自己记的日志。

### `--run` 真会话

```bash
python web/scripts/e2e.py --run "<存档目录>"
# 内部起的进程（一条命令，等价于手跑 dev.py）：
Runtime/Python/python.exe web/scripts/dev.py --run "<存档目录>" --port 0
```

- 从 dev.py 的 stdout 读 `SLAY_WEB_READY {"port": ...}`（`server.serve()` 打印）拿端口；
  session.py 的日志走同一条 stderr，失败时会打尾 20 行。
- 打开页面，等页面收到 `route` 帧（`window.__e2e.last.route`）且 `.route-node` 数量 > 0，**超时 120s**
  （SC2 要起来，这条不受「场景 ≤20s」约束）。
- 断言：`.route-node > 0`；打印 `.route-node` 个数、`route.chart` 节点数、军费、指挥官。
- 这一模式**不带** `--log-actions`（dev.py 不转发它），所以不看 action —— 它验的是「协议通道 + 渲染」。
- 失败：截图 `dev/shots/e2e-run.png` + 后端 stderr 尾 20 行。

> 状态：本篇写的时候手边没有存档目录，`--run` 这条**只在代码层面接好、未实测**（见「不覆盖什么」）。
> 只实测了两条拒绝路径：`--run C:/nope/not-a-run` → `存档目录不存在`（退出 2）；
> `--run X --dist Y` → `--run 与 --dist 互斥`（退出 2）。

---

## 场景与断言

fixture 模式 15 条，全部真点击（`Runtime/Python/python.exe web/scripts/e2e.py` → `E2E_OK 15/15`）。

| 场景 | 动作 | 后端 action 断言 | 界面断言 | 输出行（实测） |
|---|---|---|---|---|
| a | 星图点第一个「可选」节点 | `{"action":"select","mission":<id>}`，id 读自该按钮渲染时的 React props（不写死） | 被点的节点获得焦点；应用 1 个新 route 快照；星图仍在 | `action = {"action": "select", "mission": -1}（mission 读自界面节点「初始馈赠」的 React props，没有写死 id）` |
| b | F3 → 点一张卡的「购买」 | F3：`{"action":"shop"}`；购买：键恰好 `action`/`token`，token 非空 | 商店面板出现在 `[role=dialog]` 里；购买后新 shop 快照被应用，面板仍在 | `点「购买 · 120 军费」→ action = {"action":"buy","token":"tok-1"}（token 非空）` |
| c | F2 → Escape | F2：`{"action":"inventory"}` | `[role=dialog] .inv` 出现；Escape 后 `[role=dialog]` 与 `.inv` 都从 DOM 消失 | `Escape → [role=dialog] 与 .inv 都不存在（DOM 上确认面板真的关了）` |
| d | F10 按两次 | 全程 0 个 action | 第一次 `.app__console` 出现、第二次消失；先 F2/Escape 预热一次重渲染 | `F10 全程 0 个 action（纯前端开关，符合预期）` |
| e | 星图「设施」入口 → 点「刷新」→ Escape | `{"action":"facility"}`（整帧逐字段相等） | `[role=dialog]` 里出现「指挥官设施」；刷新后应用 1 个新 facility 快照，面板仍在；Escape 后 `[role=dialog]` 消失 | `点「刷新」→ action = {"action": "facility"}；[role=dialog] 里出现「指挥官设施」` |
| f | `?panel=choices` → 先点 disabled 选项 → 再点第一个可用选项 | 点 disabled：**0 个 action**；点可用：`{"action":"choose","option":<id>}`，id 取自页面收到的 choices 帧 | disabled 选项渲染成 `disabled` 卡片且面板不动；可用选项发出后应用 1 个新 choices 快照；Escape 关掉 | `点第一个可用选项 → action = {"action": "choose", "option": "chest"}（option 取自页面收到的 choices 帧）` |
| g | `?panel=briefing` → 点「开始任务」 | `{"action":"launch","mission":<id>,"windowed":false}` | 点完等 1.5s：`[role=dialog]` **仍在**、按钮已置灰（一份简报只放行一次）—— 面板等后端 launch 帧，不自己关（修过的缺陷） | `1.5s 后 [role=dialog] 仍在、按钮已置灰：面板等后端 launch 帧，不自己关（修过的缺陷）` |
| h | `?panel=reward` → 点「领取」 | `{"action":"reward","option":<24 位小写 hex>}`，id 取自页面收到的 reward 帧 | 领按钮在第一张奖励卡里（`[role=dialog]` 内按可见文字找） | `option = 9f2c1a7b4e0d3c5a8b6e1f20（24 位小写 hex，取自页面收到的 reward 帧）` |
| i | 顶栏「菜单」→「保存旅程」→ 对话框 → 点「保存」（航线页没有「保存进度」按钮，Kivy 的入口在导航菜单 slay_theme.py:660） | `{"action":"save_prompt"}`；`{"action":"save_slot","name":<save_prompt 帧的 name>}`，name 来自页面收到的帧（不写死） | 对话框出现，输入框预填帧里的 name、提示「留空则使用「…」」；保存后对话框关闭、后端 notice「已保存旅程进度」渲染到 `.app__notices` | `点「保存」→ action = {"action": "save_slot", "name": "第1层 · 序章"}（name 取自帧，不写死）；对话框关闭` |
| j | 星图点「自由选关」开关 | `{"action":"set_free_select","enabled":true}`（初始 checked=false） | 后端回 `freeSelect=true` 的 route 帧（`fixtures/route_free.json`），开关变开；应用 1 个新快照 | `点「自由选关」开关（初始 checked=false）→ action = {"action": "set_free_select", "enabled": true}` |
| k | `?panel=shop` → 点「人类升级」页签 → 点「锁定」 | `{"action":"lock_tech","token":<shop 帧 canLock 行的 token>}` | 后端回 `locked=true` 的 shop 帧（`fixtures/shop_locked.json`），按钮变「解锁」；应用 1 个新快照 | `点页签「人类升级」→ 点「锁定」→ action = {"action": "lock_tech", "token": "tok-2"}（token 取自页面收到的 shop 帧里 canLock 的那一行）` |
| l | `?panel=shop` → 服务区点「移除单位」「丢弃」 | 两次 `{"action":"shop_service","token":<removeOptions/discardOptions 的 token>}` | 服务区按帧渲染「陆战队员」「遗物 · 金晶矿脉」；每次动作后应用 1 个新 shop 快照，面板仍在 | `点「移除单位」→ action = {"action": "shop_service", "token": "tok-svc-unit"}（token 取自帧，不写死）` |
| m | 星图工具条点「商店」→ Escape → 点「仓库」（「设施」已在 e 里点过） | 商店：`{"action":"shop"}`；仓库：`{"action":"inventory"}` | 每次都在 `[role=dialog]` 里出现对应面板（`.shop` / `.inv`），Escape 后 `[role=dialog]` 消失；每次应用 1 个新快照 | `星图点「商店」→ action = {"action": "shop"}；星图点「仓库」→ action = {"action": "inventory"}` |
| n | `?panel=developer` → 点「开始事件」→ 点「购买」 | 事件：`{"action":"start_developer_event","option":<route 帧 developerEvents[0].id>}`；购买：`{"action":"developer_buy","request":"buy","token":<developer_shop 帧第一件可购买行的 token>,"query":"","group":"全部","page":<该帧的 page>}` | 开发者房间（`.dev`）出现；事件卡与商品卡按帧渲染；两次动作后房间仍在、各应用 1 个新帧；Escape 关闭 | `点「开始事件」（滑脚栈桥）→ action = {"action": "start_developer_event", "option": "slippery_bridge"}；点「购买」→ action = {"action": "developer_buy", "request": "buy", "token": "0123456789abcdef01234567", "query": "", "group": "全部", "page": 0}` |
| o | `?screen=settings` 打开设置页 → 点「语言」页签 → 点 `English` → 点「简体中文」 | 切到英文：`{"action":"set_language","lang":"enUS"}`；切回：`{"action":"set_language","lang":"zhCN"}` | `document.documentElement.lang` `zh-CN → en → zh-CN`；可见文案（不绑屏内 class）：设置标题「Launcher display, appearance and controls」、页签「Language」、返回栏「← Back to star map」出现，切回后「启动器画面、外观与操作」/「语言」/「← 返回星图」复原；`localStorage["slay.language.v1"]` `null → enUS → zhCN` | `点「语言」页签 → 点 English → action = {"action": "set_language", "lang": "enUS"}；html lang=zh-CN → en，标题变「Launcher display, appearance and controls」、页签变「Language」、返回栏变「← Back to star map」，localStorage= enUS` |
| run | `--run <存档>` | 不看 action | `route` 帧到达 + `.route-node > 0`（≤120s） | 没传 `--run`：`[SKIP] run 真会话（--run <存档目录>）SKIP(no run dir)` |

### 面板场景怎么开

`?panel=<x>` 是后端与前端早就有的联调钩子：`connect.ts:12` 把查询串拼进 WS URL，
`server.py:47-52` 在握手时把 `fixtures/<x>.json` 只推给这个连接（`PANELS` 里有
shop / inventory / facility / choices / briefing / facility-mengsk / facility-dehaka / primal / reward / developer_shop；`developer` 是它的别名，推的是 `developer_shop.json`）。
所以「打开某块面板」= 导航到 `/?panel=<x>`，之后全是真点击。

场景 o 不打开面板、也不换后端：用 `?screen=settings`（`ui/nav.ts` 的 `screen` 深链）进设置页，
之后点「语言」页签、点 `English` / 「简体中文」都是真点击。它不绑屏内 class，只断言
`document.documentElement.lang`、`document.body.innerText` 里的具体文案（设置标题 / 页签 / 返回栏）
与 `localStorage["slay.language.v1"]`，并在切回中文后逐项确认复原。
fixture 后端对 `set_language` 只回一条 notice（`fixtures.py` 不落盘），
真正写 `Config/slay_language.json` 的行为归 `--run` / L2。

**每条面板场景都换一个全新后端**（`open_panel`）。原因：`Hub.replay` 会把 `last` 里的快照全推一遍，
前面场景留下的 shop/inventory 会盖过 facility —— App 按帧推导面板，优先级是
`choices > briefing > shop > inventory > facility > developer`（`App.tsx` 的 `active` 推导）。只换页面不换后端，
场景 e 打开的会是商店。换后端之后场景之间互不依赖顺序。

> **星图入口**：`screens/route/Route.tsx` 的 `PANEL_ENTRIES` 现在有「商店 / 仓库 / 设施」三个按钮
> （发 `{"action":"shop"}` / `{"action":"inventory"}` / `{"action":"facility"}`）。场景 e 点「设施」再点「刷新」，
> 场景 m 依次点「商店」「仓库」；三条入口共用 App 的帧推导，所以 m 不重复设施那一段。

新接线的四条（i–l）用到的帧：`save_prompt.json` / `save_done.json` / `route_free.json`
（route 帧 + `freeSelect:true`）/ `shop_locked.json`（shop 帧 + 该科技行 `locked:true`）。
字段按真实后端形状补：`save_prompt.name` 来自 `session.py:245-252` 的 `current_name()`（`第N层 · 名称`，
`slot_name()` 在 `session.py:198-206`）；`canLock/locked/removeOptions/discardOptions/removePrice`
来自 `shop.py:109-147` 的 `Shop.snapshot()`。`python -X utf8 web/scripts/check-fixtures.py` → `FIXTURES_OK`。

开发者房间（n）用到的帧：`developer_shop.json`（`server.py` 的 `PANEL_ALIASES` 把 `?panel=developer` 映射到它）
+ `route.json` 的 `developerEvents`。商品行的 `token/eligible/page` 按 `slay_web/actions/shop.py` 的 `developer_page()` 形状；
fixtures 没有 `start_developer_event` 的回放（只回一条 notice），所以这一步断言的是「动作真的发出去了」，真实事件/购买流程归 L2/L3。
参数名以后端 `slay_web/actions/battle.py` 的 `command.get("option")` 为准（早期 `actions.ts` 写过 id/key，前端 `developer/index.tsx` 已改回 option）。

### 选择器

- 优先**可见文字**（`button_js("领取", exact=True)` / `button_js("购买")` 前缀匹配价格后缀），
  再优先 `[role=dialog]` / `[role=tablist]` 这类语义边界；
- 绑 class 的只有三处，都是「没有语义 role 又必须按顺序对帧」的容器：事件选项卡片
  （`.event__body`，`screens/story/Choices.tsx:76-94`）、开发者事件卡（`[aria-labelledby="dev-events"]`）、
  开发者商品卡（`.dev__grid`）；后两处先用卡片的 `.block-card__name` 对齐帧里的事件/商品，再点按钮。
- 断言的 id 一律从页面收到的帧（`window.__e2e.last[event]`）里读，不写死 fixture 的值。

场景之间用 `reset()` 还原成「无面板、无控制台」：只用键盘（Escape / F10）关，不发后端 action。
某条场景失败不会中断后面的场景，最后统一非零退出。

---

## 失败长什么样

更早那次负向证明（12 条时代，把构建产物里的 `save_slot` 改成 `save_slot_x`）的真实输出：

```
[FAIL] i 星图「保存进度」→ 对话框 → save_slot
       点「保存」发出的不是 {"action": "save_slot", "name": "第1层 · 序章"}：收到 {"action": "save_slot_x", "name": "第1层 · 序章"}
       截图：...\web\_shots\e2e-i.png
       后端 stderr 最后 20 行：
         ACTION {"action":"reward","option":"9f2c1a7b4e0d3c5a8b6e1f20"}
         ACTION {"action":"save_prompt"}
         ACTION {"action":"save_slot_x","name":"第1层 · 序章"}
...
E2E_FAILED 11/12        # 退出码 1；只有 i 红，其余 11 条仍绿
```

本轮新增 n 的负向证明（把副本里的 `start_developer_event` 改成 `start_developer_event_x`）：

```
[FAIL] n 开发者房间 → start_developer_event / developer_buy
       点「开始事件」发出的不是 {"action": "start_developer_event", "option": "slippery_bridge"}：收到 {"action": "start_developer_event_x", "option": "slippery_bridge"}
       截图：web/_shots/e2e-n.png
       后端 stderr 最后 20 行：
         ACTION {"action":"start_developer_event_x","option":"slippery_bridge"}
E2E_FAILED 13/14        # 只有 n 红，其余 13 条仍绿
```

本轮新增 o 的负向证明（把英文标题断言改成带 `WRONG` 的串）：

```
[FAIL] o 设置页切语言 → English → 切回中文（html lang / 可见文案 / localStorage 复原）
       等界面「设置页标题变成英文」超时：(document.body.innerText || '').includes('Launcher display, appearance and controls WRONG')
       截图：...\web\_shots\e2e-o.png
       后端 stderr 最后 20 行：
         ACTION {"action":"set_language","lang":"enUS"}
E2E_FAILED 14/15        # 退出码 1；只有 o 红，其余 14 条仍绿
```

- 截图：`Page.captureScreenshot` → `dev/shots/e2e-<a..o|run>.png`；
- 后端 stderr 最后 20 行（含 ACTION 行，能一眼看出「到底发没发」）；
- 每轮开始会清掉旧的 `e2e-*.png`，上一轮的红图不会留到这一轮的绿。

---

## 超时与收场

- 每个 fixture 场景 ≤ **20s**：所有等待和单次 CDP 调用都按「场景剩余预算」收紧（`E2E.limit` / `CDP.timeout`）。
- fixture 模式整体 ≤ **180s**：预算耗尽后剩余场景直接记 FAIL。
- `--run` **不受 20s 约束**：等 route 帧 120s（`RUN_TIMEOUT`），总预算 120s + 30s 收尾。
- `finally` 里收掉 Chrome 整棵进程树（Windows `taskkill /T /F`）与后端，删临时 profile；
  浏览器构造到一半失败时 `Chrome.__init__` 自己收尸（对象还没交出去）。
- 面板场景换后端时，旧后端的整棵进程树先收掉再起新的。
- Windows 上所有子进程都带 `CREATE_NO_WINDOW`，不弹黑框。

---

## 负向证明（故意改坏一处，确认能变红）

**必须真的红一次**，否则「15/15」不能说明测试能发现问题。做法不去碰共享源码 ——
复制一份构建产物、只改里面的 action 名：

```bash
# 1. 复制 dist 到临时目录，把 "start_developer_event" 改成 "start_developer_event_x"（全文件只出现 1 次）
# 2. 用改坏的产物跑（--dist 只把 server.DIST 指过去，共享 dist 一个字节不动）
python web/scripts/e2e.py --dist <临时目录>
# 3. 删掉临时目录，再跑一次全绿
python web/scripts/e2e.py --dist web/frontend/dist-actions
```

实测（Chrome 158 / 2026-12-06，15 条场景）：把 o 的英文标题断言改成 `Launcher display, appearance and controls WRONG`
→ `E2E_FAILED 14/15`（只有 o 红；截图 `dev/shots/e2e-o.png`，后端 stderr 里有
`ACTION {"action":"set_language","lang":"enUS"}`）；改回来 → `E2E_OK 15/15`。

更早的负向证明（14 条场景时代）：改坏 `start_developer_event` → `E2E_FAILED 13/14`（只有 n 红，报错见上一节）；
删掉临时目录 → `E2E_OK 14/14`。

更早的负向证明（8 条场景时代）：改设施「刷新」的 action 名 → `E2E_FAILED 7/8`（只有 e 红）；
改 `App.tsx` 的 `e.key === "F3"` → `"F4"` 也会让 b 红，但会动共享源码，多代理并行时别用。

---

## 环境事实与坑（都踩过）

| 事实 | 说明 |
|---|---|
| 固定调试端口不写 `DevToolsActivePort` | Chrome 158 只在 `--remote-debugging-port=0` 时写；脚本先读文件、读不到用自己挑的空闲端口 |
| `Page.enable` 必须先调 | 不 enable 时 `Page.addScriptToEvaluateOnNewDocument` 不生效（钩子静默不跑） |
| 便携运行时 `-m` 找不到 `slay_web` | embed 版 `python313._pth` 不含 cwd；用 `-c` 显式插 `sys.path` |
| `returnByValue` 不能返回 DOM 节点 | `Runtime.evaluate` 返回 Element（或整个帧对象）会报 "Object reference chain is too long"；表达式一律返回布尔/数字/JSON 字符串 |
| `Hub.replay` 会重推所有快照 | 面板场景只换页面不换后端时，旧的 shop/inventory 会盖过 facility；所以每条面板场景起新后端 |
| `DevToolsActivePort` 可能被独占 | 刚写完时 `read_text` 可能 PermissionError，要重试 |
| `dev.py` 不转发 `--log-actions` | `--run` 模式拿不到 ACTION 行；这条模式只看 route 帧与渲染，不看 action |
| 中文输出 | 脚本把 stdout/stderr 重配成 UTF-8；中文路径也能进 `-c` 的 argv |

---

## 不覆盖什么

- **fixture 模式的结论只能写成「UI 可用」**（`web/docs/testing.md` 的分层）：帧是回放的，
  后端业务逻辑改没改对，要靠 `web/tests`（L2/L3）。
- `--run` 只断言「ready + route 帧 → 星图渲染」，**没有**在真存档 + SC2 上实测过；
  也没有覆盖真会话里的 action（那需要真存档里的 shop/facility 状态）。
- 星图三个入口（商店 / 仓库 / 设施）都已真点击：e 点设施，m 点商店与仓库。开发者房间的 `start_developer_event` 在 fixtures 里只回一条 notice（没有真实事件流程），动作层已覆盖，业务结果归 L2/L3。
- o 只覆盖运行时界面文案切换与 `localStorage`；`set_language` 落盘（`Config/slay_language.json`）和重启后后端数据换语言归 L2/L3，fixture 模式不落盘。
- 视觉细节仍归 `shot.py` / `baseline.py`；帧序列仍归 `smoke.py`。
