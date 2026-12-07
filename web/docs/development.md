# 开发文档（web/）

> 这份文档回答「这套东西怎么跑、为什么这么分层、我要加一块东西该动哪些文件」。
> 逐屏对齐细节在 [`parity.md`](parity.md)，迁移进度在 [`migration-status.md`](migration-status.md)，
> 宿主与打包分别在 [`host.md`](host.md) / [`packaging.md`](packaging.md)。

## 1. 它是什么

《星际尖塔》的桌面客户端，从 Kivy 迁到 **React + WebView**。游戏本体（SC2 地图）与规则一行没动。

```
SC2 地图(Galaxy) ⇄ SC2 API ⇄ 会话进程(session.py + actions/*)
                                      │ stdout JSON 行 / stdin JSON 行
                                      ▼
                          slay_web（aiohttp：静态站 + /ws）
                                      │ WebSocket
                                      ▼
                             React 18（WebSocket + 全量快照）
```

两个关键取舍：

1. **快照权威**：后端每次推全量快照，前端只重建、不做增量、不做乐观更新。
2. **传输层零逻辑**：`session_proc.py` 只是把会话进程的 JSON 行原样搬到 WebSocket；游戏逻辑仍在 Python 里。

## 2. 目录与归属

```
web/
├─ frontend/           React 18 + TS(strict) + Vite
│  ├─ src/protocol/    事件/动作契约（唯一真源 → protocol.py 与 TS 双向对齐）
│  ├─ src/session/     WS 连接 + 极简 store（useSyncExternalStore，无状态库）
│  ├─ src/ui/          Panel / Button / Icon / Sheet / NavBar / Menu / TechGrid / pan
│  ├─ src/styles/      tokens.css（三套阵营色板）+ sc2.css（四基元）+ base.css
│  ├─ src/i18n/        zh.json / en.json 与 useLang
│  ├─ src/fixtures/    离线帧（与后端 fixture 模式共用同一批 JSON）
│  └─ src/screens/     home route shop inventory console facility story setup settings developer
├─ backend/slay_web/   server / hub / fixtures / session_proc / entry / record / protocol / paths
├─ scripts/            gate · check-protocol · check-fixtures · check-docs · check-pages · check-file-size
│                      acceptance · test · e2e · baseline · probes · smoke · dev · launch · shot · kivy_reachability
├─ tests/              后端回归（test_*.py，标准库 unittest）+ 浏览器探针（*_probe.py / *_cdp.py）
├─ host/               msedge --app 桌面承载（替代 .NET 外壳）
├─ packaging/          运行时瘦身 + 发布目录组装 + launcher/（C 启动器）
└─ docs/               本目录（page-checklist.md / gate.md）
```

`web/` 下不再有产物目录：截图在根目录 `dev/shots/`、一次性探针在 `dev/probes/`、打包产物在 `dev/build/`（`/dev/` 已 gitignore）。
仓库根的其它目录：`app/`（战役逻辑模块）、`assets/`（`Theme` / `Wiki` / `BattleUI`）、`Config/`（版本与安装设置）、`Runtime/`（便携 Python 与 Archipelago 引擎）。

**依赖方向**：`screens → ui/session/protocol`，`protocol ← backend`。
屏幕之间**不互相 import**；面板挂载点集中在 `App.tsx` 的一个 switch 里。

## 3. 跑起来

```bash
# A. 纯前端 + 离线帧（不需要 Python）
pnpm --dir web/frontend dev:fixtures        # http://127.0.0.1:5184

# B. 前端 dev + 后端 fixture（推荐：走真 WebSocket）
python web/scripts/dev.py --fixtures        # 后端 8770
pnpm --dir web/frontend dev                 # 前端 5184，/ws 自动反代

# C. 真机会话（会启动 SC2）
python web/scripts/dev.py --run "<存档目录>" [--record _captures/x]

# D. 桌面窗口（等价于原来的 exe）
python web/scripts/launch.py --fixtures     # 或 --run <存档>
python web/scripts/launch.py --self-check   # 不开窗，只验后端可连
```

**便携运行时**是 `Runtime/Python/python.exe`（3.13.16，带 aiohttp/websockets）。
系统 Python 若缺包，`smoke.py` 会自动 re-exec 到便携运行时；`dev.py` 没有这层兜底，建议直接用便携运行时的 python。

## 4. 契约

### 事件（后端 → 前端，19 个）

`ready` `route` `briefing` `shop` `inventory` `facility` `primal` `primal_error` `choices` `event_detail` `effects` `developer_shop` `notice` `console` `mengsk_fiscal` `mengsk_policy` `save_prompt` `launch` `error`

其中 `route/shop/inventory/facility` 是**快照**：后端缓存最近一份，客户端晚连上也会先收到。

### 动作（前端 → 后端，53 个）

见 `src/protocol/actions.ts`。三条不变量：

1. **一次性 token**：`buy` / `use_material` / `shop_service` 必须回传后端给的 token，快照变了 token 就失效。
2. **战斗锁**：`route.running` 为真时，后端拒绝一切写操作并回 `notice`；前端同时置灰。
3. **无乐观更新**：动作成功后靠下一帧快照重建界面。

### 加一个动作的完整步骤

1. `Runtime` 侧（或 `web/backend/slay_web/actions/`）写 handler，往 `emit("…")` 里加字段；
2. `web/backend/slay_web/protocol.py` 的 `ACTIONS` 加名字（若走 dispatch 表则表键即来源）；
3. `src/protocol/actions.ts` 加联合类型；
4. `src/protocol/events.ts` 加事件（若新事件）与字段（**只加可选字段**）；
5. `src/fixtures/*.json` 加一帧，`web/backend/slay_web/fixtures.py` 的 `RESPONSES` 加映射；
6. 跑 `python web/scripts/check-protocol.py` —— 四方不一致会当场变红。

### 开发者房间的入口

`screens/developer` 由 `developer_shop` 帧挂载（`App.tsx:49`），**入口在 设置 → 开发者 → 开发者模式**：
开关落本机偏好 `slay.settings.v1` 的 `developer_mode`（`screens/settings/types.ts`），开启后同一页出现
「打开开发者房间」，点它发 `{"action":"developer_shop"}`。

这条路径照 Kivy 的语义：开关是启动器设置页的「开发者」分组复选框（`slay_launcher.py:1223-1226`），
运行界面里的入口再按 `ctx.slay_config['developer_mode']` 显隐（`slay_command_ui.py:1554,1574`）——
不是常驻可见项。前端这个开关只是同一语义的本机镜像，**真正的放行在后端**（`actions/shop.py:9`），
未开启时只回一条 notice。

## 4.5 组件化（必须遵守）

屏幕级区块（卡片、网格、分页、搜索框、页签、战斗锁条、空态）集中在 `src/ui/blocks.tsx`，
**屏内不许重写一遍**；判据与迁移进度见 [`components.md`](components.md)。

## 5. 状态模型

- store 只有一份 `SessionState`：`route/shop/inventory/facility/choices/briefing/primal/mengsk + notices/consoleLines`。
- **面板由帧推导**（`App.tsx`）：哪个快照帧非空就显示哪块，关闭 = 清空该帧。
  所以不存在「帧说商店开着、界面却没开」的分裂，也不需要额外 UI 状态。
- 主菜单/星图/设置这类**基底屏**走 `ui/nav.ts` 的 `go()/useScreen()`，不入 store。

## 6. 校验体系（门禁）

| 命令 | 拦什么 |
|---|---|
| `pnpm --dir web/frontend build` | 类型错误 + 打包失败 |
| `python web/scripts/check-protocol.py` | 事件/动作名在 4 处不一致 |
| `python web/scripts/check-fixtures.py` | fixture 的键/值与后端 emit 对不上（`FIXTURES_SUSPECT`；`--selftest` 自检规则） |
| `python web/scripts/check-docs.py` | `docs/*.md` 里的 action / 事件 / 测试 / dispatch 计数与代码真源不一致（`DOCS_STALE`） |
| `python web/scripts/acceptance.py` | 迁移完成度 5 项（屏幕对应 / 协议覆盖 / 控件纪律 / 门禁在场 / 文档在位） |
| `python web/scripts/check-pages.py` | Kivy 真页面（页签 / 导航项 / 弹窗）有没有 React 落点认领（`PAGES_MISSING`） |
| `python web/scripts/smoke.py` | WS 帧序列断（ready→route→shop→briefing） |
| `python web/scripts/test.py -j 4` / `python -m unittest discover -s web/tests` | 后端语义回归（Hub 缓存、fixture 映射、入口拼装、静态路由） |
| `python web/scripts/baseline.py --check` | 视觉回归（10 屏，阈值 0.2%） |
| `python web/scripts/e2e.py` | 真点击 → 后端收到的 action 是否符合契约 |

### 一条命令跑全部：`gate.py`

```bash
python web/scripts/gate.py                        # 11 项按序全跑
python web/scripts/gate.py --only check-protocol,acceptance
python web/scripts/gate.py --skip e2e,baseline    # 慢的（要真浏览器）跳过
```

顺序固定为 typecheck → build → check-protocol → check-fixtures → check-docs → acceptance →
check-pages → test → e2e → state_matrix → baseline；缺引擎时 check-docs 自动 SKIP，
`state_matrix` 跑 `web/tests/state_matrix_probe.py`（`--budget 1700`，避免撞上 gate 的 1800s 超时）。末行 `GATE_OK n/m` / `GATE_FAILED n/m`，
退出码 0/1。每项查什么、失败怎么修见 [`gate.md`](gate.md)。

`check-pages.py` 另有 `--list`（只列 Kivy 页面与清单覆盖）与 `--self-test`（解析器自检）；
唯一人工输入是 [`page-checklist.md`](page-checklist.md)。

### 探针：`probes.py`

浏览器探针（`web/tests/*_probe.py`）是“点一遍看会不会碎”的那一层，不进 CI：

```bash
python web/scripts/probes.py --list                        # 清单（名字 / 依赖 / 说明）
python web/scripts/probes.py                               # 全跑
python web/scripts/probes.py --only nav_scan,state_matrix  # 只跑两条
python web/scripts/probes.py --only commander -v
```

依赖探测不到的项记 SKIP 并写明原因（没有 `frontend/dist`、找不到 Chrome/Edge、
解释器缺 aiohttp/websockets）；末行 `PROBES_OK n/m`，退出码 0/1。

**测试层级纪律（硬规则）**：能用真后端就别用假帧 —— 改后端 handler / `slay_*` 模块至少要 L2（真模块 + 桩 env），
改传输层必须 L3（真子进程 + 真 WS）；只用 fixture 得出的结论只能写成「UI 可用」。
完整分层、反面清单与跑法见 [`testing.md`](testing.md)。

**基线纪律**：任何改到界面的合并之后，必须按 `build → baseline --update → baseline --check` 的顺序刷新；
不允许在混合状态下刷基线（那会把回归盖掉）。带无限动画的屏（home/briefing/choices）截图必须带 `--freeze`。

## 7. 交互约定

- **缩放**：只在星图上，**滚轮**（×1.12，以指针为锚点）与图例条的**滑杆**（208 宽，范围 0.05–1.5），两者共用同一个 `zoom`。
- **滚动**：全站**隐藏滚动条**，内容靠**按住左键拖拽**平移（`src/ui/pan.ts`，全局装一次，任何 overflow 容器自动生效）。
  拖拽超过 4px 会吞掉随之而来的 click —— 否则拖地图会误点节点。
- **热键**：`F10` 控制台、`F2` 仓库、`F3` 商店、`Esc` 关面板。弹窗打开时热键不穿透（Kivy 的 `toggle()` 同样直接 return）。
- **焦点**：弹窗是模态，Tab 在 `.sheet__body` 内循环，关闭后焦点还原。

## 8. 后端要点

- **入口链**：`slay_web/entry.py` → `sys.path` 补 `Runtime/Archipelago`、项目根与 `app/` → `runpy` 执行 `app/session.py`。
  为什么不能只靠 `PYTHONPATH`：便携运行时带 `python313._pth`（实测），环境变量会被忽略。
- **Kivy 不是后端依赖**：入口链导入 0 条 Kivy 日志。改后端时不许破坏这条（阻断测试见 `migration-status.md`）。
- **actions/**：`session.py` 只留会话装配 + stdin 循环；42 项动作在 `slay_web/actions/` 的 dispatch 表里。
- **录帧**：`--record <dir>` 把真实会话的帧落成 `frames.jsonl` + 每类快照单独一个 json，可直接替换 fixtures。

### 设置类 HTTP 端点（WS 动作的例外）

安装目录是**启动器设置**，不是游戏会话状态：塞进 `actions/` 会把启动器偏好混进游戏协议，
会话进程里也没有「设置页」这个房间；新增事件又要改 `session/store.ts` 才能落地。所以它走 HTTP，
只碰 `Config/slay_install.json`：

- `GET /config/install` → `{path, updated}`（解析顺序照 `slay_theme.installation_root`，**不扫盘**）。
- `POST /config/install` body `{path}` → 绝对路径 + 目录存在 + `Versions/Base*/SC2_x64.exe` 校验；
  原子写、保留其它键，首次覆盖前备份成 `slay_install.before-directory-selection.json`。
- 非法输入 400 + 人话错误；不接受任意文件路径，只写这一个配置文件。
- 设置页挂载时 fetch 一次，改动直接 POST（`screens/settings/InstallDir.tsx`），不新增 WS 动作。

## 9. 打包与发布

- `web/packaging/launcher/`：C 启动器源码（`main.c` + `build.cmd`），双击起 `Runtime\Python\pythonw.exe Slay.py` 后立刻退场；产物 `星际尖塔.exe` 在仓库根、不入库。
- `web/packaging/slim_runtime.py`：复制运行时到 `dev/build/python`，排除 kivy/kivymd/pygments/win32/setuptools 等（实测 121 MB → 50 MB），**源目录零改动**。
- `web/packaging/build_release.py`：组装 `dev/build/release`（运行时 + 应用 + MANIFEST），资源（Theme / Archipelago）不复制、按相对路径解析。
- 详见 [`packaging.md`](packaging.md)。桌面承载见 [`host.md`](host.md)。

## 10. 并行开发约定

1. **目录归属**见 [`ownership.md`](ownership.md)：`protocol/` `session/` `ui/` 只由集成方改。
2. 并行时各自构建到 `dist-<名字>`，用 `scripts/shot.py --dist frontend/dist-<名字>` 截图，**不要碰共享的 `dist`**。
3. 跨目录的顺手改动一律拒绝；确实必要（如门禁脚本要扫新目录）要在汇报里单列，由集成方复核。
4. 每块交付必须自带：`pnpm typecheck` 通过 + 至少一张 `--freeze` 截图 + 门禁输出。

## 11. 坑（都踩过）

| 坑 | 表现 | 处理 |
|---|---|---|
| Vite 产物默认进 `/assets` | 与后端 SC2 图标路由撞车 → 整站白屏 | `assetsDir: "static"` |
| `Sheet` 没底色 | 星图从商店面板里透出来 | `.sheet__body` 实底 + 描边 |
| 帧里的图标名可能不存在 | 破图 | `Icon` 的 `onError` 回落 |
| React 的 `onWheel` 是被动的 | `preventDefault` 无效、页面跟着滚 | 挂原生监听 `{passive:false}` |
| `emit(target_event, …)` 用变量发射 | 契约门禁看不见 | 门禁加 `DYNAMIC_EVENTS` 白名单并注明行号 |
| 端口决定 localStorage 的 origin | 端口被占退回随机端口，设置看着像丢了 | 长期方案：设置存后端 |

## 12. 待办（按优先级）

1. 用真机存档跑一次 `--record`，把手工 fixtures 换成实测帧（设施/蒙斯克/进化腔/奖励的字段形状只有这一步能定稿）。
2. 设置持久化搬到后端（`Config/slay_display.json`，与 Kivy 同 schema）。
3. ~~包一层 `gate.py`~~ 已完成：`web/scripts/gate.py`（探针另走 `probes.py`）。
4. 仓库的分类侧栏与视图切换、顶栏的「难度设置 / 运行日志」链接（见 `parity-gaps.md` §1.2 / §1.6）。