# 桌面承载：用浏览器窗口替换 Kivy + .NET 壳

现状：双击 `星际尖塔.exe` 起 Kivy 界面，界面再把 `session.py` 拉起来。
目标：同一条命令起「后端（aiohttp + WebSocket）→ Chrome/Edge 的 app 窗口」，不再依赖 Kivy，
也不再需要那个 exe。游戏逻辑、协议、前端一行不改。

文件：

| 文件 | 职责 |
|---|---|
| `web/host/launcher.py` | 监督者：起后端 → 等 `SLAY_WEB_READY` → 开窗口 → 退出时互相收尸；单实例；`--self-check` |
| `web/scripts/launch.py` | 极薄 CLI（`--fixtures` / `--run <存档>` / `--port` / `--self-check`），只做 import |
| `web/docs/host.md` | 本文 |

## 跑

```bash
python web/scripts/launch.py --fixtures                     # 离线：回放 frontend/src/fixtures
python web/scripts/launch.py --run "Runtime/Archipelago/SlayTheStarCraftPlayers/<存档>"   # 真实会话（起 SC2）
python web/scripts/launch.py --self-check                   # CI：只起后端 + 连 WS
```

窗口：`msedge.exe --app=http://127.0.0.1:8770/ --window-size=1280,800`
（探测顺序与 `scripts/shot.py` 的 `CHROME` 相同：Chrome → Edge(x86) → Edge；
都找不到就退回默认浏览器并提示；`SLAY_BROWSER` 可指定路径）。

前端要先构建（`pnpm --dir web/frontend build`），否则 `/` 返回 503
「前端尚未构建」，窗口里就显示这行字。

## 进程关系：谁等谁

监督者是 `launcher.py` 自己；两个子进程互不等待：

| 先发生什么 | 监督者做什么 | 退出码 |
|---|---|---|
| 用户关窗口（浏览器进程退出） | `taskkill /T /F` 整棵后端树 | 0 |
| 后端退出（崩溃 / 会话结束 / 端口被占） | 关掉窗口进程树 | 后端退出码（0 记作 1） |
| Ctrl+C | 先收窗口，再收后端 | 130 |

三条路径都走同一个 `stop()`：Windows 用 `taskkill /T /F` 收整棵树
（后端自己拉起的 `session.py` / `SC2_x64.exe` 在树里），POSIX 用进程组 SIGTERM。
`finally` 里也收一次，所以异常退出同样不留孤儿。
两个子进程各自开新进程组（Windows `CREATE_NEW_PROCESS_GROUP`、POSIX `setsid`），
终端的 Ctrl+C 只打到监督者，收尸仍由它统一做。

## 单实例

Windows：命名互斥 `Local\SlayTheStarCraft.Host`（`CreateMutexW`，不落盘）。
其它平台：`<temp>/slay-host.lock` 的 `fcntl.flock` 非阻塞锁。
第二个实例拿不到锁 → 按窗口标题（页面 `<title>` = 星际尖塔）枚举可见窗口，
`SetForegroundWindow` 聚焦已有窗口后退出（找不到窗口就只提示）。

## 端口

默认固定 `8770`：界面设置存在 `localStorage`，按 origin（协议+主机+**端口**）隔离；
每次换端口就等于换了一份设置。端口被占时自动退到 OS 分配的端口并提示 —— 那一次的设置不会留存。
`--self-check` 固定用 0（随机端口），CI 上不会撞。

## 为什么是 `msedge --app`，不是 pywebview

1. **不往运行时里塞 pythonnet**：pywebview 走 .NET/WebView2 或 GTK，pip 装的是 `pythonnet`
   （CLR 互操作）。这会改 `Runtime/Python` 的依赖面，也让「便携树」多一份 .NET 运行时
   版本问题；现在的后端只用 aiohttp + 标准库。
2. **本机已有 Chromium**：Chrome/Edge 在所有目标机器上都在（截图与验收也用它），
   `--app` 已经能得到没有地址栏、只有一个窗口的观感。
3. **进程边界清楚**：窗口就是一个普通进程，生命周期 = 关窗口；监督者用 `taskkill` 收尸。
   WebView2 嵌在进程里时，崩溃/卡死与后端纠缠在一起，没有 DevTools 可用。
4. **调试便宜**：窗口里 `F12` 就是完整 DevTools，和浏览器里看到的完全一致。

代价：不能自定义无边框标题栏/托盘图标（pywebview 可以），窗口标题来自页面 `<title>`。
真需要无边框或单 exe 打包时再上 pywebview，先把 `host/` 的进程监督层保留（它已经独立成函数）。

## 替换 .NET 壳的步骤

1. **前端构建**：`pnpm --dir web/frontend build`（产物 `web/frontend/dist/`，由后端托管）。
2. **冒烟**：`python web/scripts/launch.py --fixtures`，窗口里能点开星图/商店 = 传输层通。
3. **真实会话**：`python web/scripts/launch.py --run <存档>`，确认 `session.py` 的
   `[session]` 日志来自后端、关窗后 `session.py` 与 SC2 一起消失（任务管理器看）。
4. **换入口**：桌面快捷方式的目标从 `星际尖塔.exe` 改成
   `<项目>\Runtime\Python\pythonw.exe -X utf8 <项目>\web\scripts\launch.py --run <存档>`
   （`pythonw.exe` 不弹控制台；调试期先用 `python.exe` 看日志）。
5. **退役 exe**：后端去 Kivy 依赖（`KIVY_FREE_OK`，见 `migration-status.md`）之后，
   把 `星际尖塔.exe` 从发布物里去掉；在此之前它仍能用，回退成本为零。

## 回退路径

| 场景 | 退路 |
|---|---|
| 没有 Chrome/Edge | 自动退回系统默认浏览器（无法监督窗口；关掉页面后 Ctrl+C 收后端） |
| 只要浏览器看效果 | `python web/scripts/dev.py --fixtures` + 手动开 `http://127.0.0.1:8770/` |
| 窗口/端口出怪问题 | `python web/scripts/launch.py --self-check` 先分离「后端 + WS」与「窗口」 |
| 新承载不可用 | 继续用 `星际尖塔.exe`（Kivy 链路没动过） |

## 自检（CI）

```bash
python web/scripts/launch.py --self-check   # 末行必须是 SELF_CHECK_OK
```

它只做三件事：用 `dev.py --fixtures --port 0` 起后端 → 读 `SLAY_WEB_READY`
拿到真实端口 → 用**标准库**手搓的 WS 客户端连 `/ws`，收到 `ready` 与 `route`
就退出并收掉后端。不开窗口，不依赖 `websockets`（CI 的解释器未必装），
没有前端构建也能跑（WS 与静态站点是两条路由）。
唯一依赖：后端解释器要能 `import aiohttp` —— 优先用 `Runtime/Python/python.exe`，
没有就退回当前解释器（CI 里按 `smoke.py` 那样 `pip install aiohttp websockets`）。

## 已知限制 / TODO

- 窗口位置与大小不落盘（Chrome 自己的 profile 会记住上次；我们只给首次的 1280×800）。
- 浏览器 profile 在 `%TEMP%\slay-host-profile\<chrome|msedge>`，没有清理逻辑（很小，影响仅限设置留存）。
- 用 `taskkill /F` 直接杀监督者会跳过 `finally`，留下后端与窗口 —— 正常退出请关窗口或 Ctrl+C。
- 非 Windows 的「聚焦已有窗口」只打印提示（没有跨桌面窗口枚举）。
- 还没接托盘图标/开机自启/更新器；这些属于外壳层，和本目录分开做。
