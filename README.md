# star-spire · 星际尖塔移植版

把 `../基线源代码/Desktop/`（C# / net7.0-windows / WPF，33 个 `.cs` + 4 个 `.xaml`）移植成
**React + WebView2** 客户端，前端与后端的连接由 **WebSocket 改为 HTTP**。游戏逻辑（`Archipelago/*.py`）一行未改。

> **阶段**：移植（2026-11）已完成，现在是**美化阶段**——视觉以设计稿为准，不再要求与基线一致；
> 行为与协议仍以基线为准。细则见 [AGENTS.md](AGENTS.md#当前阶段美化2026-12-起)。
> 主菜单已接入 [monohud](https://github.com/jshguo-labs/monohud) 组件库。

> 移植口径见 [`docs/PORT-CONTRACT.md`](docs/PORT-CONTRACT.md)；源码的权威是 `../基线源代码/Desktop`（界面）与
> `../基线源代码/Archipelago`（协议）。改造记录见 [`docs/parity/`](docs/parity/)。

## 结构

```
apps/web/        React 18 + TS + Vite + Fluent UI v9
  src/ui/        控件库：一个源码控件 = 一个导出组件（24 个 + CommandSkin 九宫格）
  src/screens/   home / setup / route / story / shop / inventory / facility / mengsk / primal / saves / settings / console
  src/session/   长轮询客户端 + 帧 store
  src/protocol/  帧与动作类型（照 session.py 抄）
  src/shell/     帧 → 屏 的路由（FrameRoutes / panels / status / dock）
  src/audio/     CommandDeck.cs 的音效与 BGM
  src/stage3d/   3D 舞台 iframe 桥（原版是 WebView2 + postMessage）
server/slay_web/ aiohttp：HTTP API + 静态托管（替代 WebSocket）
apps/host/       WPF net8 + WebView2 外壳（只开窗，不做业务）
scripts/         sync-assets / check-protocol / check-fields / check-frames / check-file-size / shots
```

## 跑起来

最省事：双击根目录的 **`启动网页版.bat`**（起后端 + 开浏览器；关窗口即结束，子进程会被一并回收）。
加参数 `启动网页版.bat --fixtures` 走离线回放。

手动步骤：

```bash
# 前置：HTTP 服务使用系统 Python（3.11+）
pip install aiohttp

# 0) 素材：从仓库自带的 runtime/ 同步
python scripts/sync-assets.py

# 1) 首次检出时获取 monohud 源码，再构建前端
git clone https://github.com/jshguo-labs/monohud.git vendor/monohud
git -C vendor/monohud checkout c32d7208135ced75e7a821a20f51b7335b3a06a4
pnpm -C apps/web install && pnpm -C apps/web build

# 2) 后端（--fixtures 离线回放，不需要 SC2；真会话去掉这个参数）
cd server && python -m slay_web --fixtures --port 8770

# 3) 浏览器打开 http://127.0.0.1:8770/
#    或跑 WPF 外壳：dotnet run --project apps/host
#      从仓库运行外壳时，与网页版共用仓库的 server/、apps/web/dist/ 和 runtime/。
```

### Windows 桌面外壳

运行仓库根目录的 [build-launcher.cmd](build-launcher.cmd)，脚本会重新构建前端并更新同目录的 [星际尖塔.exe](星际尖塔.exe)。首次构建需先同步素材、执行 `pnpm -C apps/web install`，并安装 .NET 8 SDK。

双击启动真实模式，演示模式使用 `星际尖塔.exe --fixtures`。运行需要 Windows x64、.NET 8 Desktop Runtime 和 WebView2 Runtime。启动器优先使用仓库自带的 Python，也可用 `SLAY_PYTHON` 指定解释器。

开发时前端可单独跑：`pnpm dev`（`/api` 反代到 8770，见 `vite.config.ts`）。

### Windows x64 分发包

在仓库根执行 `python scripts/package-release.py`。打包机需要按上文安装前端依赖及 .NET 8 SDK，并准备 Node.js 22+、npm 和 `python -m pip install Pillow==11.3.0`。脚本重新构建前端和桌面外壳，在暂存区安装指定版本的 GLB 转换工具，完成资源压缩后用包内 Python 验证离线回放和素材，输出 `release/star-spire-win-x64.zip`。`release/` 已由 Git 忽略。使用 `--no-build` 可复用现有前端和仓库根的启动器，仍会执行暂存、压缩和验证。

| 包内路径 | 用途 |
| --- | --- |
| `星际尖塔.exe` | 单文件桌面启动器，负责启动 HTTP 服务与 WebView2 窗口 |
| `server/slay_web/` | HTTP 服务和离线回放数据 |
| `apps/web/dist/` | 已构建的前端、浏览器音频和 3D 舞台 |
| `启动网页版.bat` | 使用包内 Python 启动服务，等待实际监听后打开浏览器 |
| `apps/host/`、`apps/web/src/`、`server/`、`scripts/`、`docs/`、`vendor/monohud/` | 桌面与前端源码、服务端与工具源码、项目文档和前端组件源码 |
| `runtime/` | 游戏脚本、便携 Python（含 aiohttp）、Archipelago 运行时、战斗界面和共用素材 |
| 许可证文件 | 项目和随包发布的组件许可 |

整包解压到可写目录，双击 `星际尖塔.exe`。接收端需要 Windows x64、.NET 8 Desktop Runtime 和 WebView2 Runtime。真实模式还需要安装 SC2 以及配套地图和模组，在设置页选择 SC2 安装目录。使用 `星际尖塔.exe --fixtures` 可离线回放。存档、配置、日志和已安装的开发依赖由分发包排除。`apps/web/public/audio/` 和 `apps/web/public/commander-stage/` 的大体积资源只保留在 `apps/web/dist/` 或相应的 `runtime/Theme/` 目录。打包先合并逐字节一致的资源，再对浏览器美术和德哈卡预览 GLB 压缩。普通美术使用 WebP q90，独立法线和数据贴图及 76×76 小图使用无损 WebP，编码后体积未减少的文件保留原格式。SC2 原生图集和扩展包图片保留原文件。预览 GLB 统一做 accessor 去重并嵌入 `EXT_texture_webp`，法线用 near-lossless q60，普通贴图用 q92，保留 alpha。包内 HTTP 服务按 `.asset-aliases.json` 提供原 URL，完整解压后也可双击 Wiki 的 `index.html` 离线查看。重新打包须在源码工作树执行，发行包内的素材已做去重和压缩。

### 启动参数

```bat
start "" /wait "星际尖塔.exe" --sc2-path "D:\Games\StarCraft II" --port 8790
启动网页版.bat --sc2-path "D:\Games\StarCraft II" --port 8790
```

`--sc2-path` 指定包含 `Versions` 的游戏目录，优先于已保存的设置，仅对本次启动生效。`--port` 指定首选端口。若端口已占用，顺延查找，最多退避 100 位且不会超过 65535。监听成功后，标准输出返回实际地址，例如 `{"port":8791,"url":"http://127.0.0.1:8791/"}`，网页版会打开该地址。离线回放可追加 `--fixtures`。

### 两种后端模式

| 模式 | 命令 | 需要什么 | 能做什么 |
|---|---|---|---|
| 演示（fixtures） | `python -m slay_web --fixtures` | 只要仓库 | 12 屏、菜单、商店、建旅程、选关、简报、控制台；`launch` 是脚本里录好的样本 |
| 真实 | `python -m slay_web` | 一份**完整安装**（见下） | 真生成旅程、真会话、真帧 |

**运行时随仓库提供**：完整安装根就是 `runtime/`（入库），真实模式**不需要**机器上装过启动器。

```
runtime/ session.py generate.py route_view.py shop.py facility.py …   ← 11 个 mod 脚本
runtime/ Runtime/Archipelago/Generate.py + SlayTheStarCraft.py + worlds/ + slay_assets/   ← AP 核心
runtime/ Runtime/Python/python.exe   Runtime/ Saves/  Theme/  BattleUI/  VERSION.txt
```

旅程写入 `runtime/Saves/<id>/`。旧 `runtime/Runs/` 不读取、不迁移；目录不会被自动删除。这些存档与日志、配置不入库。存档管理 API 见 [服务端说明](server/README.md#存档目录与管理)。

后端只读取仓库自带的 `runtime/`，或 `SLAY_PORTABLE_ROOT` 显式指定的安装。不再探测旧副本。
任何一个都没有时 `/api/install` 的 `runtime` 为 `false`，建旅程返回结构化错误（`RUNTIME_MISSING` / `RUNTIME_INCOMPLETE` + 人话 + 下一步）。

仓库自带 `runtime/`（完整安装），默认就用它；要换别处的安装：
`SLAY_PORTABLE_ROOT="D:/path/to/星际尖塔重构版" python -m slay_web`。

**游戏目录**：默认探测注册表/常见路径，找不到时用 `SC2PATH` 或设置页的「选择安装目录」指定，
例如 `SC2PATH="D:\Game\BLZ\StarCraft II"`。

> 静态资源全部走**显式 MIME 表** + `X-Content-Type-Options: nosniff`，
> 不读系统 MIME 注册表（有的机器把 `.js` 注册成 `text/plain`，模块脚本会被浏览器拒绝执行）。

> 打包解释器带 `python313._pth`（isolated）：`sys.path` 只有 `Runtime/Python`、`Lib/site-packages` 与
> `Runtime/Archipelago`，不认 `PYTHONPATH`、不认 cwd、**不认脚本所在目录**。所以当脚本解析到根目录
> （session.py / generate.py 与它们 import 的模块就住在那儿）时，`process.start` 用引导式启动
> `python -c "import sys,runpy; sys.path.insert(0, <根>); sys.argv=[…]; runpy.run_path(<脚本>, run_name='__main__')"`，
> `__file__` 仍是脚本真实路径；`Runtime/Archipelago` 里的脚本本来就在 `sys.path`，照旧直接跑。

> 前端编译需要的三份目录数据（`commanders.json` / `mission-planets.json` / `lobby-catalog.json`）
> 已放在 `apps/web/src/data/`，**随仓库提供**，不依赖素材同步——这也是 CI 能在空仓库里 build 的原因。

## 门禁

```bash
pnpm -C apps/web typecheck            # tsc --noEmit（strict + verbatimModuleSyntax）
pnpm -C apps/web build                # 类型检查 + Vite 构建
python scripts/check-protocol.py       # 前端动作/帧 ↔ runtime/session.py 与 HTTP 会话
python scripts/check-fields.py         # 帧字段读写 ↔ emit(...) 的关键字（嵌套字段查不到，见脚本注释）
python scripts/check-frames.py         # docs/frames/*.jsonl 的形状
python scripts/check-file-size.py      # 行数告警（不拦路）
```

## 出图验收（headless，不开窗口）

```bash
cd apps/web && BASE_URL=http://127.0.0.1:8770 node scripts/shots.mjs   # → .shots/<screen>.png
cd apps/web && node scripts/probe.mjs                                  # DOM/样式体检 + console 错误
```

## 已知缺口

- 3D 场景页（`Theme/Commanders/primal/scene.html`）只认 `window.chrome.webview`；
  React 侧已有 iframe 桥与兜底图，页面侧还需加 3 行 shim（见 `src/stage3d/README.md`）。
- 设置页的原生目录框、窗口几何、全局热键在浏览器里没有对应能力，已按最接近的方式降级（见 `docs/parity/home-saves-console.md`）。
