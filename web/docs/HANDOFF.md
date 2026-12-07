# 交接文档（HANDOFF）—— 2026-12-06 晚

> 迁移主体完成。本轮（2026-12-06 晚）把资源与开发产物归位（`assets/`、`dev/`）、
> 顶栏与选角屏重做、四基元（面板 / 按钮 / 标题 / 输入）按 Kivy 换皮，并把门禁收成
> `web/scripts/gate.py` 一条命令。

## 1. 门禁（本轮实测，2026-12-06 22:30–22:50）

| 门禁 | 结果 |
|---|---|
| `pnpm -C web/frontend typecheck` | ✅ 通过（第二轮跑；第一次是 `screens/settings/index.tsx` 的 `fill` 未定义，别人并行改完即绿） |
| `pnpm -C web/frontend build` | 未复跑：本轮别人并行在改前端，构建会与他们的 `dist` 争产物；以自己跑一遍 `pnpm -C web/frontend build` 为准 |
| `python web/scripts/gate.py` | 一条命令串 11 项（typecheck→build→contract→fixtures→docs→acceptance→pages→test→e2e→state_matrix→baseline）；说明见 `docs/gate.md`。`state_matrix` 跑的是 `web/tests/state_matrix_probe.py`（实测 `STATE_MATRIX_OK 368/368`）|
| `check-protocol.py` | ✅ emit 扫描 16 项 / actions 53 对齐（`protocol.py` 与 `protocol/*.ts` 均为 19 events / 53 actions；3 个 event 是变量 emit 或传输层自有） |
| `check-fixtures.py`（含 `--selftest`） | ✅ `SELFTEST_OK` + `FIXTURES_OK`（1 条信息级 MISSING：summary 帧的 `launching`） |
| `check-docs.py` | ✅ `DOCS_OK`（真源 events=19 actions=53 dispatch=42 tests=217 L2=53） |
| `acceptance.py` | ✅ 5/5（action 53：接线 49 / 白名单 4 / 未处理 0；event 19：有 case 18、缺 0） |
| `check-pages.py` | `PAGES_OK 45/45`（其中 1 行 EXEMPT：Hints 页签属上游 Archipelago 客户端，不移植） |
| `test.py -j 4` | ✅ 23 个模块 / 217 条测试 / 25.9 s，跳过 0 |
| `smoke.py` | ✅ ready→route→shop→briefing（军费 800、节点 7） |
| `e2e.py` / `baseline.py --check` / `probes.py` / `kivy_reachability.py` | 未复跑：要真浏览器与 `frontend/dist`，本轮与其它代理并行，跑了也是假信号 |

**操作纪律**（都踩过）：

1. `baseline.py --update` 与 `e2e.py` **不能同程序跑**（前者连开 10 个 Chrome，会抢资源让 e2e 假红）。
2. 用 `frontend/dist` 跑任何脚本前先 `pnpm -C web/frontend build`，否则是旧产物假红。
3. 门禁一次跑全用 `gate.py`；探针用 `probes.py`（`--list` 看清单），别再逐个手敲。

## 2. 本轮（2026-12-06 晚）落点

| 项 | 落点 |
|---|---|
| 资源目录收进 `assets/` | `assets/Theme`（立绘 / 音乐 / 3D）、`assets/Wiki`、`assets/BattleUI`；`slay_web/paths.py` 的 `ASSETS_ROOT`；`/theme` 只挂 `assets/Theme/Music` |
| 截图 / 打包 / 探针收进 `dev/` | `dev/shots`（含 `baseline/`）、`dev/build`、`dev/probes`、`dev/pristine_old`；`/dev/` gitignored |
| 启动器源码收进 `web/packaging/launcher/` | `main.c`（C，双击起后端并退场）+ `build.cmd`（MSVC→MinGW）+ `make_ico.py` / `extract_icon.py`；产物 `星际尖塔.exe` 在根目录，gitignored |
| 顶栏改版 | `web/frontend/src/ui/NavBar.tsx`：crest 30 · 菜单 88 · 目的地 112×N · 页名（吃剩余）· 设置 80，高 46 / 间距 10 / 内边距 14，照 `slay_theme.py:558-570`；主菜单页整条不显示 |
| 选角屏 | `screens/setup/CommanderScreen.tsx`（`?screen=commander`）+ `commanderData.ts` + `commander-stage.ts` + `commander.css` |
| 四基元换皮 | `styles/sc2.css`：`.sc2-panel`（切角边 / 颗粒 / 顶部亮线）、`.sc2-btn`（四态 9-slice 贴图 + 发光条）、`.sc2-heading`、`.sc2-field`；`ui/Panel`、`ui/Button` 接入 |
| 旅程创建拆页 | `screens/setup/DifficultyStep.tsx` / `ExtraStep.tsx` / `DeveloperStep.tsx`（Kivy“难度设定 / 额外设置 / 开发者选项”三段） |
| 旅程创建阻断 | `screens/setup/BusyModal.tsx` + `App.tsx` 的 `busy`（生成 / 读档时挡住界面；新帧、后端回话、120 s 兜底三处收起） |
| 设置页音效 | `screens/settings/sfx.ts`（点击音，音量接 `sound` / `volume`，75 ms 去抖） |
| 事件详情 | `screens/story/EventDetail.tsx`（图标 / 品质 / 相关科技网格） |
| 状态 × 控件矩阵 | `web/tests/state_matrix_probe.py`、`action_matrix_probe.py`、`nav_scan_probe.py`、`commander_probe.py`、`nav_back_probe.py`、`home_sheets_probe.py`、`idle_actions_probe.py`；由 `web/scripts/probes.py` 统一跑 |
| 门禁总控 | `web/scripts/gate.py`（`--only` / `--skip`，末行 `GATE_OK n/m`） |
| 页面清单门禁 | `web/scripts/check-pages.py` + `docs/page-checklist.md`：把 Kivy 的页签 / 导航项 / 弹窗解析出来，逐条逼清单与 React 文件认领 |

## 3. 仍然缺的（可做，未做）

1. `launch` 遮罩的**关卡名与阶段文案**（launch / route 帧都没有这两个字段）。
2. 顶栏的「难度设置」「运行日志」两个**链接**（导航菜单里有，条上只有旅程设置 / 当前航线）。
3. 仓库的**分类侧栏与视图切换**（商店已有；检视栏本轮已补，仍缺 170 px 侧栏与 16 条/页的列表态）。
4. 窄屏另一套排布（Kivy 有；我们只到“不破版”）、`background_<theme>.png` 未用。
5. Hints 页签（`kvui.py:946`）：后端没有 hint 这一路帧。
6. 真机全链路（没有存档、没跑通 `--record`，所有“真帧”结论仍来自源码 + L2 + fixture）。

## 4. 下一轮建议

```bash
cd web
../Runtime/Python/python.exe -X utf8 scripts/gate.py                  # 全跑（≈ 十几分钟，e2e/baseline 要浏览器）
../Runtime/Python/python.exe -X utf8 scripts/gate.py --skip e2e,baseline
../Runtime/Python/python.exe -X utf8 scripts/probes.py --list         # 探针清单
../Runtime/Python/python.exe -X utf8 scripts/probes.py --only nav_scan,state_matrix
../Runtime/Python/python.exe -X utf8 scripts/check-pages.py --list    # Kivy 页面与清单覆盖
```

拿到真存档后：`dev.py --run "<存档>" --record web/_captures/x`，用真帧替换手写 fixture
（今天已出现 6 次 fixture 与真机不符的教训）。

## 5. 作者 1.3.0 移植（2026-12-06 下午）

| 项 | 结果 |
|---|---|
| 作者新增文件（不含 logs） | 447 → 已进 **446**，剩下 1 个 `slay_primal_desktop.py` 是主动退役的 Kivy 入口 |
| 作者改过的 32 个文件 | 全部合并；`slay_imperial.py` 是唯一“两边都改”的文件，作者 4 个修改块逐块在位 |
| 漏合审计 | **0**（三方 sha256 + 行级块校验，见审计报告） |
| 帝国阵营 | 133 个资产（90 MB）+ 10 件物品进商店帧 |
| boss 变异 Omen | 15 个文件；`native_files` 打 13 个（含 `APLastBastion.galaxy`）；组扫描改为白名单+目录 |
| 虚空诅咒 | 新参数 `act/adaptive` 随 `SpireVoidCurse.galaxy` 一起同步；无 UI 面（Kivy 也没有） |
| Wiki | 1095 文件与作者逐字节相同；`/wiki` 的 403 修好 |
| 图标 404 | 归一抽成 `assets_url.py`，覆盖 shop/inventory/facility/route/briefing/event_detail/赠礼/primal；fixture 洗值 |

**图标 404 的补路由已落地**：`paths.EXTRA_ASSETS`（stukov-heart / protoss-expansion / protoss-nebula /
protoss-reaffirmer）由 `server.RESOURCES` 挂到 `/assets/extra/<slug>`，排在 `/assets` 之前。
仍有一处内容 bug：`briefing.events` 里两个写死的图标名在 `slay_assets` 下不存在。

## 6. 目录结构（2026-12-06 晚）

根目录只有启动脚本与文件夹：

| 路径 | 内容 |
|---|---|
| `Slay.py` / `Slay.cmd` | 启动入口（双击 cmd；`星际尖塔.exe` 是 C 启动器，源码在 `web/packaging/launcher/`） |
| `app/` | 战役逻辑模块：`session.py`、`shop.py`、`inventory.py`、`facility.py`、`generate.py`、`event_copy.py`、`route_view.py`、`rewards.py`、`primal_chamber.py`、`journey_saves.py`、`supply_cache.py` |
| `web/` | React 客户端 + aiohttp 后端 + 门禁脚本 + 文档 |
| `assets/` | `Theme/`（立绘 / 音乐 / 3D）、`Wiki/`（离线 wiki）、`BattleUI/`（原生脚本与效果出口）；路径常量集中在 `paths.py` 与 `slay_mapcache.py` |
| `Config/` | 版本号 `VERSION.txt`、安装器设置 `slay_install.json`、`licenses/` |
| `Runtime/` | 便携 Python、Archipelago 引擎与 `slay_*.py`、原生资产 |
| `dev/` | 开发产物，gitignored：`shots/`（截图与 10 张基线）、`build/`（`release/` + `python/`）、`probes/`（一次性探针）、`pristine_old/` |

`web/` 内部：

| 路径 | 内容 |
|---|---|
| `frontend/` | React 18 + TS(strict) + Vite；`src/styles/sc2.css` 是四基元，`src/styles/tokens.css` 是颜色令牌 |
| `backend/slay_web/` | `server` / `hub` / `fixtures` / `session_proc` / `entry` / `record` / `protocol` / `paths` |
| `scripts/` | `gate`（总控）· `check-protocol` · `check-fixtures` · `check-docs` · `check-pages` · `check-file-size` · `acceptance` · `test` · `e2e` · `baseline` · `probes` · `smoke` · `dev` · `launch` · `shot` · `kivy_reachability` |
| `packaging/` | `slim_runtime` · `build_release` · `verify_release` · `bench_startup` · `launcher/`（C 启动器） |
| `tests/` | 后端回归（`test_*.py`，标准库 unittest）+ 浏览器探针（`*_probe.py`、`*_cdp.py`、`*_e2e.py`） |
| `docs/` | 本目录（`page-checklist.md` 是 `check-pages.py` 的唯一人工输入；`gate.md` 是门禁说明） |

**路径常量**：`web/backend/slay_web/paths.py` 的 `APP = ROOT/"app"`、`SESSION = APP/"session.py"`、
`ASSETS_ROOT = ROOT/"assets"`；`entry.py` 给会话子进程摆 `(RUNTIME, ROOT, APP)` 三条路径，
`slay_web/__init__.py` 与 `tests/_support.py` 补同样的两条。
文档里 `session.py:316` 这类旧行号引用现在指 `app/session.py`。
