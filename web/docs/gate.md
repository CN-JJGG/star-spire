# 门禁总控：`gate.py`

`web/scripts/gate.py` 把散在各处的门禁串成一条命令：按固定顺序跑、逐项打印 `OK/FAIL` 与耗时、
末行汇总。它**不替代**任何一项门禁的判定口径，只做调度与汇总；只用标准库。

## 怎么跑

```bash
python web/scripts/gate.py                        # 全跑（含 e2e / baseline，慢）
python web/scripts/gate.py --only check-protocol,check-fixtures,acceptance,check-pages
python web/scripts/gate.py --skip e2e,baseline    # 只跑不需要浏览器的
```

- 从任意目录都能跑（脚本以 `web/` 为根，子脚本一律绝对路径调用）。
- `--only` / `--skip` 用逗号或空格分隔；写了不认识的名字直接退出 2，并把全部可选名字列出来。
- 子进程解释器：有 `Runtime/Python/python.exe` 就用它（本地惯例，aiohttp / websockets 装在那份里），
  没有（干净 checkout / CI）才退回启动 gate.py 的那个解释器。两者都加 `-X utf8`。
- 单项超时 1800s；超时算 FAIL。

## 读输出

- 每项一行 `[OK] 名字 1.2s` 或 `[FAIL] 名字 1.2s（exit 1）`；子脚本的输出原样打在它上面，
  失败细节就在那段输出里。
- `[SKIP]` 表示前置文件不在（`check-docs` 缺引擎、`state_matrix` 还没写），**不计入分母**。
- 末行 `GATE_OK n/m` = 过了 n 项、跑了 m 项；有失败时是 `GATE_FAILED n/m`，退出码 1。

## 每一项查什么

| 名字 | 跑什么（可手跑） | 查什么 | 失败意味着什么 / 怎么修 |
|---|---|---|---|
| `typecheck` | `pnpm -C web/frontend typecheck` | TS 类型（`tsc --noEmit`） | 类型或协议形状对不上：按报错改类型与调用点，不要用 `as any` 消音；`node_modules` 没装先 `pnpm -C web/frontend install` |
| `build` | `pnpm -C web/frontend build` | 同上 + Vite 打包（`tsc --noEmit && vite build`） | 打包链断了（import 路径、CSS、插件）。e2e 与 baseline 都读 `web/frontend/dist`，这条红，后两条必红 |
| `check-protocol` | `python web/scripts/check-protocol.py` | 后端的 `emit("…")` 与 dispatch 表 ↔ `frontend/src/protocol/*.ts` 与 `slay_web/protocol.py` | 名字对不上：后端新帧没登记就补 TS；故意还没做的进脚本 `NOT_YET`（写原因），传输层自有事件进 `TRANSPORT_ONLY` |
| `check-fixtures` | `python web/scripts/check-fixtures.py` | fixture 的键必须是 emit 真发得出来的键（`**xxx.snapshot()` 按接收者进源码取 return 的键） | fixture 自己编了后端不发的键（踩过三次）：照 emit 源码改 fixture，不许往例外表加；改规则先跑 `--selftest` |
| `check-docs` | `python web/scripts/check-docs.py` | `docs/*.md` 里「N 个 action / N 个 event / N 条测试」必须等于真源（protocol.py、dispatch 表、`unittest.discover`、TS） | `DOCS_STALE` 给出 文件:行号；`python web/scripts/check-docs.py --fix` 只改数字，改完人工读一遍再提交。缺 `Runtime/Archipelago` 时整项 SKIP（CI 同样跳过） |
| `acceptance` | `python web/scripts/acceptance.py` | 五项结构完备度：屏幕对应 / 协议覆盖 / 共享控件纪律 / 门禁在场 / 文档在位 | 按 `[FAIL] 目标 —— 依据` 那一行改：Kivy 模块要有落地的 React 屏；action 要么接线要么进白名单（写原因）；屏级 CSS 不许用通用块选择器；CI 步骤与文档章节不能缺 |
| `check-pages` | `python web/scripts/check-pages.py` | Kivy 真页面（`add_client_tab` / 导航项 / `Popup`）↔ `docs/page-checklist.md` 的认领行 ↔ React 文件存在 | `PAGES_MISSING`：解析出的每页都要在清单里写 `文件.py:行号`；React 列必须指到真文件。「缺」是如实记录，但**照样算红** —— 这一项红到那页落地为止 |
| `test` | `python web/scripts/test.py -j 4` | `web/tests/test_*.py` 按模块分片、多进程跑 | 脚本打出失败模块与 traceback；引擎不在时相关模块 `SKIP(no engine)`（CI 同样），本地有引擎就必须全跑 |
| `e2e` | `python web/scripts/e2e.py` | fixtures 后端 + 无头 Chrome 真点击：后端收到的 action JSON 与界面可见变化 | 截图在 `dev/shots/e2e-*.png`，后端 stderr 后 20 行会打出来；改协议或交互要同时改场景断言。要 `dist`（先 build）与 Chrome/Edge |
| `state_matrix` | `python web/tests/state_matrix_probe.py --budget 1700` | 枚举「状态 × 可达控件」逐个点击并断言不崩溃 | `[SKIP]` 是正常状态，不是通过 |
| `baseline` | `python web/scripts/baseline.py --check` | 固定 10 张截图与 `dev/shots/baseline/` 比像素差 | 渲染变了：有意的改动 `python web/scripts/baseline.py --update` 重截并提交基线；不是有意的就修样式 |

## 顺序为什么是这样

便宜的先跑、贵的且依赖前面的后跑：

1. `typecheck` / `build` 最先 —— e2e 与 baseline 都吃 `dist`，build 红了两条必然红，先挡住。
2. 中间全是静态门禁（协议 / fixture / 文档 / 验收 / 页面），不用设备，秒级返回。
3. `test` 在两条浏览器门禁之前 —— 先让逻辑层红，不用等浏览器。
4. `e2e` 在 `baseline` 之前 —— e2e 管「点了到底发了什么」，baseline 只比像素差；前者红时后者的截图没有参考价值。

## 与 CI 的对应

| CI job | 跑的门禁 | 备注 |
|---|---|---|
| `frontend` | `typecheck`、`build` | 另跑 `check-file-size.py`（只告警，永远 exit 0） |
| `gates` | `check-protocol`、`check-fixtures`、`check-pages`、`check-docs`、`acceptance` | 只用标准库；check-docs 缺引擎时由 workflow 跳过 |
| `tests` | `test` | 先 `pip install aiohttp websockets`，再跑同一条 `test.py -j 4` |

CI **不跑** `e2e` / `baseline` / `state_matrix`：前两条要真浏览器与基线截图，最后一条还没写。
`check-file-size` 只告警，不在 gate.py 的清单里。

## 规矩

- **不许拿 `--skip` 掩盖红。** 跳过的理由只能是「本机跑不了」（没有浏览器 / 没有引擎），
  别人复跑必须能看出你少跑了哪一段。
- 门禁红了先判断它在哪一层（见 `docs/testing.md` 的分层表），再动代码；
  改判定口径要同时改脚本和本文。
- `gate.py` 自己不判任何一项；结论仍归各脚本（`DOCS_OK` / `ACCEPTANCE n/m` / `PAGES_OK` /
  `E2E_OK` / `GATE_*`）。
