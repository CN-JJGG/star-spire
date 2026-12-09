# SHIP-CHECK —— 别人 clone 之后能不能跑

> 核查日期 2026-12-08。核查对象：`origin/main`，写入本文件时 tip 为
> `7da9ab3d1cdf7c275cd989b9347e762f5146e2a5`（chore(runtime): 日志与生成态不入库）。
> 核查期间 origin/main 动了三次（`7fe9f57` → `72b5764` runtime 入库 → `7da9ab3`），
> 下面所有"实测"都是**在最终 tip 上、干净 clone 里**重跑出来的。
> 只读核查：主工作区未改动、未提交、未安装依赖。

核查环境：Windows 10/11 · node v24.19.0 · pnpm 11.21.0 · Python 3.14.7（`C:\Python314`）·
dotnet SDK 8.0.400 · 星际争霸 II 已装于 `D:\Game\BLZ\StarCraft II`（含 `Versions/`、`Maps/`、`Mods/`）。

干净 clone 位置：`C:\Users\ROG\AppData\Local\Temp\ship2`（`git clone --depth 1`）。

---

## 0. 一句话结论

**能跑，但不要照 README 从头到尾照抄。**

| 目标 | 最少步数 | 现状 |
|---|---|---|
| 打开界面（fixtures 回放） | **3 步** | 通；前置是 `pip install aiohttp`（README 未写） |
| 真实模式（真生成旅程 / 真会话 / 真帧） | **5 步** | 通；其中 2 步 README 没写（`SLAY_PORTABLE_ROOT` 指到仓库自带 `runtime/`、设置页选游戏目录） |
| WPF 外壳（`apps/host`） | **+1 步** | 今天**跑不起来**：`Vendor/WebView2` 被 gitignore，csproj 却引用它 |
| 照 README 原样执行 | —— | 第 0 步 `sync-assets.py` 直接抛异常；第 3 步 `dotnet run` 编译失败 |

一句话给新开发者：**clone → `pnpm -C apps/web install && pnpm -C apps/web build` →
`cd server && SLAY_PORTABLE_ROOT=../runtime python -m slay_web` → 浏览器开 → 设置页选游戏目录。**
素材（美术/图标）在干净 clone 里是空的：`/theme/*`、`/assets/*` 一律 404，界面退化成占位图。

---

## 1. 逐条实测

| # | README 步骤（行号） | 命令 | 结果 | 证据 / 耗时 |
|---|---|---|---|---|
| A | 克隆 | `git clone --depth 1 origin` | ✅ | 3 分 59 秒；`.git` 456 MB；工作区 1.3 GB（`runtime/` 722 MB，7318 个文件入库） |
| B | 第 1 步（README:31-32） | `pnpm -C apps/web install --frozen-lockfile` | ✅ | 225 个包，33.8 s（本机 pnpm store 已热；冷机看网络） |
| C | 第 1 步（README:32） | `pnpm -C apps/web build` | ✅ | tsc + vite，2268 modules，5.2 s |
| D | 第 0 步（README:28-29） | `python scripts/sync-assets.py` | ❌ **崩** | 见 §2.1：`ValueError: path is on mount 'D:', start on 'C:'`（`scripts/sync-assets.py:93`）；同盘时只打印 `MISS 基线源代码\Desktop\Theme 不存在` 后 exit 1 |
| E | 第 2 步（README:34-35） | `cd server && python -m slay_web --fixtures --port 8770` | ✅ | `/api/health` 200；`python selfcheck.py` → **SELFCHECK OK**（health/session/两帧/动作/长轮询/410/DELETE/穿越/SPA 全绿） |
| F | 静态素材 | `GET /theme/Blizzard/mainmenustars.png`、`/assets/commanders/raynor_icon.png` | ❌ 404 | `public/theme`、`public/assets` 从未生成；`/` 仍 200（AssetImage 走占位） |
| G | 真实模式·无参数 | `cd server && python -m slay_web` | ⚠️ 起得来但不可用 | root=`<clone>/../_素材库`（不存在）→ `/api/install.runtime=false`；`POST /api/journeys` → **503 RUNTIME_MISSING**（错误文案与"下一步"都对） |
| H | 真实模式·指到仓库自带运行时 | `cd server && SLAY_PORTABLE_ROOT=../runtime python -m slay_web` | ✅ | `runtime:true`；建旅程 **9.5 s**（id `1ace2fcad716cb26`）；会话 `ready` + **真实 `route` 帧**（raynor / credits 800 / 真实任务表）；一条 `console`：`地图版本记录缺失或损坏` |
| I | 游戏目录探测 | 同 H，不写任何配置 | ⚠️ 找错盘 | `gameDirectory=C:\Program Files (x86)\StarCraft II`、`found:false`；会话日志刷 `All map files missing from C:\Program Files (x86)\...\Maps\ArchipelagoCampaign` 与 6 条 `Archipelago mod could not be found ...\Mods\Archipelago*.SC2Mod` —— 游戏其实在 `D:\Game\BLZ\StarCraft II` |
| J | 在设置页选目录 | `PUT /api/config/slay_install`（设置页「选择安装目录」写的就是它） | ✅ | `found:true`、`gameDirectory=D:\Game\BLZ\StarCraft II` |
| K | 第 3 步（README:38） | `dotnet build apps/host/Launcher.csproj` | ❌ 编译失败 | 1.1 s：`warning MSB3245` ×2（Microsoft.Web.WebView2.Core / .Wpf 解析不到）+ `error MC3074`（XAML 里 `<WebView2>` 标记不存在）。原因：`apps/host/Vendor/` 被 `.gitignore` 的 `vendor/` 规则排除 |
| L | 门禁（README:69-76） | 见 §2.4 | ⚠️ 2 红 1 噪 1 静默跳过 | `check-protocol.py` exit 1；`check-frames.py` exit 1；`check-file-size.py` 281 条 warning；`check-fields.py` SKIP |
| M | 未列在 README 的测试 | `npx vitest run` | ❌ 1 红 | 54 条里 1 条失败：`src/session/store.test.ts` 期望控制台 200 行，`store.ts` 上限已改成 650 |

---

## 2. 逐项问题

### 2.1 P0：README 第 0 步在干净 clone 上必崩，且素材其实就在仓库里

`scripts/sync-assets.py` 只认两个"开发机邻居"：`../基线源代码/Desktop/Theme` 与 `../_素材库`，
外加一个写死的 `D:/tmp/bsp1/SlayTheStarCraft_v1.3.0/.../slay_assets`（`sync-assets.py:32`）。
干净 clone 里这些都不存在；更糟的是 `relpath` 在 `is_dir()` 检查**之前**执行（`:93`），
源在 D 盘、clone 在 C 盘时直接抛 `ValueError`，连 "MISS" 都打不出来。

而 `runtime/Theme/` 与 `runtime/Runtime/Archipelago/slay_assets/` 现在**已经入库**（含
`Theme/Music/{terran,protoss,zerg}.mp3`、`slay_assets/{commanders,sounds,command,events,planets,icons,bgm}`）。
脚本从未看向 `runtime/`。

后果：新人的界面**没有任何美术**（`/theme/*`、`/assets/*` 全 404），但不会报错——最容易被误判成"移植没做完"。

> 建议（一处改动）：`PAIRS` 换成 `(REPO_ROOT/"runtime"/"Theme", public/"theme")` 与
> `(REPO_ROOT/"runtime"/"Runtime"/"Archipelago"/"slay_assets", public/"assets")`；
> 保留旧路径作备用源。或者干脆把这一步从 README 删掉、另立一节「想要完整美术再做」。

### 2.2 P0：`runtime/` 入库了，但后端默认不认它

`server/slay_web/layout.py:31-41` 的 `portable_root()` 依次试
`SLAY_PORTABLE_ROOT` → `<repo>/../_素材库` → 两个基线路径 → 兜底 `_素材库`。
**没有 `<repo>/runtime`**。于是"仓库自带运行时"这件事只对读过源码的人成立；
默认真实模式仍然是 `runtime:false` + `503 RUNTIME_MISSING`。

（主工作区里 `layout.py` 的 `REPO_RUNTIME` 与 `process.py` 的 `runpy` 引导启动**还没提交**，
所以 origin/main 上确实没有。）

> 建议：`_DETECT` 最前面加 `REPO_ROOT / "runtime"`，并让 README 的"找根顺序"里写上它。

### 2.3 P0：真实模式下游戏目录默认找错（装了也当没装）

`server/slay_web/process.py:game_directory()` 的顺序是
`runtime/Config/slay_install.json` → 逐级父目录里有没有 `Versions/` → `SC2PATH` → `C:\Program Files (x86)\StarCraft II`。
干净 clone 没有 `Config/`（已 gitignore），clone 的父目录也没有 `Versions/`，
于是**即使游戏装在 D 盘，也一律指向 `C:\Program Files (x86)\StarCraft II`**，
会话起来后地图与 Mods 全部报缺失（§1-I）。

能救的两条路，README 都没写：
1. 设置页「选择安装目录」（写 `runtime/Config/slay_install.json`，实测有效，§1-J）；
2. `export SC2PATH=D:/Game/BLZ/StarCraft II`（代码路径支持，需带 `Versions/`）。

> 建议：README 的「真实」一行加一句"首次运行先在设置页选游戏目录"；顺手把 `version` 读不出来的
> 问题一起看掉（本次 `/api/install.version` 恒为空，`found:true` 时也一样）。

### 2.4 P1：README 的门禁清单在干净 clone 上是红的 / 是噪音

| 命令 | 结果 | 原因 |
|---|---|---|
| `python scripts/check-protocol.py` | **exit 1** | `FAIL 找不到协议真源：<clone>/../基线源代码/Archipelago/session.py`。CI 里是"文件不存在就跳过"，README 没写这个前提 |
| `python scripts/check-fields.py` | exit 0 / **SKIP** | 同上，静默跳过；等于什么都没查 |
| `python scripts/check-frames.py` | **exit 1** | `docs/PORT-CONTRACT.md` 现在只剩 §8（文件从第 3 行直接是 `## 8. 决策`），脚本要找 `**帧**`/`**动作**` 段落 → `ValueError: substring not found`。README 却把它列为门禁 |
| `python scripts/check-file-size.py` | exit 0 / **281 条 warning** | 新入库的 `runtime/Runtime/Python/Lib/site-packages/**` 被一起扫了（805/806/808 行的第三方文件）；自有代码里 `apps/web/src/screens/story/index.tsx` 1104 行、`scripts/check-fields.py` 897 行 |
| `npx vitest run`（README 未列） | **1 失败** | `session/store.test.ts:26` 期望 200 行，`store.ts` 已按 `OptionsDialog.cs:160` 改成 650 |

> 建议：`check-protocol/check-fields` 在 README 里标"需要 `../基线源代码`"；
> `check-file-size.py` 排除 `runtime/`；`docs/PORT-CONTRACT.md` 的 §1–7 补回来（README 仍称它是移植口径的权威）；
> `store.test.ts` 跟着 650 改。

### 2.5 P1：WPF 外壳缺依赖，README 第 3 步跑不通

`apps/host/Launcher.csproj` 用 `HintPath=Vendor/WebView2/lib_manual/...` 引 WebView2 DLL
（刻意不走 NuGet，为了离线），但 `.gitignore:13` 的 `vendor/` 把整个 `apps/host/Vendor/` 排除了。
干净 clone 里没有这个目录 → `MSB3245` + `MC3074`，`dotnet run --project apps/host` 直接失败。

> 建议二选一：把 `apps/host/Vendor/WebView2` 入库（DLL 十几 MB，换"clone 即编译"），
> 或在 README 写明"先从 `基线源代码/Desktop/Vendor/WebView2` 拷到 `apps/host/Vendor/WebView2`"。

### 2.6 P2：README 没写的运行前提

- **aiohttp**：仓库根没有 `requirements*.txt`（只有 `runtime/Runtime/Archipelago/requirements.txt`，是 AP 自己的）。
  `python -m slay_web` 缺 `aiohttp` 就是 `ModuleNotFoundError`。本机恰好有 3.14.5。
- **从仓库根跑**：`python -m slay_web` → `No module named slay_web`，必须 `cd server`（README 有写，容易漏）。
- **Node/pnpm 版本**：CI 是 node 22 + pnpm 11，README 没写；本机 node 24 可用。
- **Python 最低版本**：未写；代码用了 `X | None`、`str.removeprefix`，3.10+ 起步。

### 2.7 P2：仓库卫生（会咬到新人）

- `.tmp-start-repro/{brief,chain,driver,replay}.mjs` 4 个临时脚本入库了。
- `runtime/星际尖塔.exe`（基线 WPF 启动器二进制）入库；我们的外壳是 `apps/host`，这份用不上。
- 跑一次真实会话会把**入库文件** `runtime/Runtime/Archipelago/SlayTheStarCraftPlayers/SlayTheStarCraft.yaml` 改脏
  （`git status` 出现 ` M`）；同期 `runtime/Runs/`、`runtime/Config/`、`runtime/Runtime/Logs/` 已正确忽略。
- `.gitignore` 里同时写着"素材由 sync-assets 同步，不入库"与 `runtime/` 已入库的 Theme/slay_assets —— 两套说法并存。

---

## 3. 安装根清单对照（基线 `星际尖塔重构版/` ↔ 仓库）

基线根：`../基线源代码/星际尖塔重构版 (1)/星际尖塔重构版/`（765 MB）。

### 3.1 仓库里有（`runtime/` 就是这份安装根）

| 基线条目 | 仓库位置 | 备注 |
|---|---|---|
| `session.py generate.py route_view.py shop.py facility.py inventory.py rewards.py journey_saves.py primal_chamber.py supply_cache.py event_copy.py`（11 个） | `runtime/*.py` | 与基线同名同位置，`process.resolve_script` 第一候选就是根 |
| `Runtime/Archipelago/`（Generate.py、SlayTheStarCraft.py、`worlds/`、`slay_assets/`） | `runtime/Runtime/Archipelago/` | `slay_assets` 含 `commanders/`、`sounds/`、`command/`、`events/`、`planets/`、`icons/`、`bgm/` |
| `Runtime/Python/python.exe`（带 `python313._pth` isolated） | `runtime/Runtime/Python/` | 真实模式实测能用它跑 generate/session |
| ~~`Runtime/KivyHome/`~~ | — | **已删除**：去 Kivy 化后不再需要，会话环境变量里也没有 `KIVY_HOME` |
| `Theme/`（Audio、Blizzard、Commanders、Planets、json、jpg） | `runtime/Theme/` | **比基线多**：`Theme/Music/{terran,protoss,zerg}.mp3` 这次也入库了 |
| `BattleUI/`、`Wiki/`、`Vendor/`、`runtimes/`、`VERSION.txt` | `runtime/…` | — |
| `星际尖塔.exe`（基线 WPF 启动器） | `runtime/星际尖塔.exe` | 对我们无用（外壳是 `apps/host`） |
| 前端编译所需 `commanders/mission-planets/lobby-catalog.json` | `apps/web/src/data/` | 随仓库提供，CI 能在空仓库 build |
| 前端音效（18 个 wav/mp3） | `apps/web/public/audio/` | 入库，开箱有声 |

### 3.2 靠安装 / 机器提供

| 依赖 | 谁提供 | 缺了会怎样 |
|---|---|---|
| 星际争霸 II 本体（`Versions/`、`Maps/`、`Mods/`） | 玩家安装（本机 `D:\Game\BLZ\StarCraft II`） | 真实模式会话能起，但地图/Mods 全缺；界面与 fixtures 不受影响 |
| 游戏侧 `Maps/ArchipelagoCampaign`、`Mods/Archipelago*.SC2Mod` | 基线 `install_slay.py` 铺设（本机已在） | 同上：登录战役前必须先装 |
| `aiohttp` | `pip install aiohttp`（README 未写） | 后端起不来 |
| Node ≥22、pnpm 11 | 开发机 | 前端装不了 |
| dotnet SDK 8 + WebView2 运行时 | 开发机（只在跑 WPF 外壳时需要） | `apps/host` 编译/启动失败 |
| `apps/host/Vendor/WebView2` DLL | 从基线 `Desktop/Vendor/WebView2` 拷（被 gitignore） | **今天 clone 下来编译必失败** |

### 3.3 两边都没有 / 需要人补

| 项 | 现状 | 建议 |
|---|---|---|
| `apps/host/Vendor/WebView2` | 基线有、仓库被 ignore、clone 里没有 | 入库或 README 写拷贝步骤 |
| `runtime/Config/*.json` 默认值 | 基线有 5 个（display/language/install/hotkeys/difficulties）；仓库 gitignore，代码缺省返回 `{}` | 能跑，但显示/语言选项回到默认；可在 README 说明"首次运行会生成" |
| `docs/PORT-CONTRACT.md` §1–7 | 文件现在只剩 §8（协议/帧/路由正文丢了） | 补回；否则 `check-frames.py` 与"移植口径以它为准"都落空 |
| 3D 场景页 `chrome.webview` shim | 页面文件原样来自 `runtime/Theme/Commanders/`，React 侧已做 iframe shim + 兜底 | 代码缺口（README 已知缺口第 2 条），不是缺文件 |
| 游戏目录自动发现（注册表） | 基线 `CampaignRuntime` 有 Config + 注册表；我们只有 Config/env | 可选：加注册表探测，或 README 写清手工路径 |

---

## 4. README 哪一步说不清（按修补优先级）

1. **第 0 步素材**：必崩 + 指向不存在的 `../基线源代码`；而素材就在 `runtime/`。（§2.1）
2. **「真实」一行**：没写 `SLAY_PORTABLE_ROOT=../runtime`，也没写"首次运行去设置页选游戏目录"。（§2.2、§2.3）
3. **依赖**：没写 `pip install aiohttp` / Python 最低版本 / node-pnpm 版本。（§2.6）
4. **第 3 步 `dotnet run`**：缺 `Vendor/WebView2`，失败原因与修法都没写。（§2.5）
5. **门禁**：`check-protocol` / `check-fields` 需要 `../基线源代码`；`check-frames` 今天脚本本身是坏的；`check-file-size` 被 `runtime/` 淹没；`pnpm test` 没列且 1 红。（§2.4）
6. **已知缺口**："本机缺 `slay_assets/{commanders,sounds}` 与 `Theme/Music`"这句已过期——这三样现在都在 `runtime/` 里；真正缺的是"没同步到 `public/`"。

---

## 5. 建议的最小修复顺序（都不大）

1. `layout.py`：`_DETECT` 加 `REPO_ROOT/"runtime"`（工作区已有未提交版本，提交即可）。
2. `sync-assets.py`：`PAIRS` 改指 `runtime/Theme` 与 `runtime/Runtime/Archipelago/slay_assets`；`relpath` 挪到 `is_dir()` 之后。
3. README：第 0 步改写；「真实」补两条（root、游戏目录）；依赖补 `aiohttp`；第 3 步加 Vendor 说明；门禁加前提。
4. `check-file-size.py` 排除 `runtime/`；`store.test.ts` 改 650；`docs/PORT-CONTRACT.md` 补回 §1–7。
5. `apps/host/Vendor/WebView2` 入库（或 README 写拷贝），让第 3 步成立。
6. 清掉 `.tmp-start-repro/`；决定 `runtime/星际尖塔.exe` 是否留（用不上的二进制）。

---

## 6. 复现命令（干净 clone）

```bash
git clone --depth 1 https://github.com/CN-JJGG/star-spire.git /tmp/ship2
cd /tmp/ship2

python scripts/sync-assets.py                     # ← 今天会抛 ValueError / MISS
pnpm -C apps/web install --frozen-lockfile        # OK 33.8s
pnpm -C apps/web build                            # OK 5.2s

cd server && python -m slay_web --fixtures --port 8770   # OK（需 aiohttp）
python selfcheck.py                                      # SELFCHECK OK

SLAY_PORTABLE_ROOT=../runtime python -m slay_web --port 8773   # 真实模式：runtime:true
curl -s localhost:8773/api/install                # 看 runtime / gameDirectory
# 设置页选目录（或直接写配置）后：
curl -s -X PUT -H 'Content-Type: application/json' \
  -d '{"sc2_root":"D:\\Game\\BLZ\\StarCraft II","sc2_root_user_selected":true}' \
  localhost:8773/api/config/slay_install
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"version":1,"mode":"adventure","preset":2,"custom":null,"commander":"raynor",
       "races":["terran"],"layers":"5","choices":"4","name":"ship2-check",
       "player":"shipverify","seed":"4242"}' localhost:8773/api/journeys   # 9.5s 返回 id

dotnet build apps/host/Launcher.csproj            # ← 今天失败（缺 Vendor/WebView2）
```
