# 打包：怎么做出一个「小体积、双击就开」的 exe

结论先说：**复用 `Runtime/Python` + 瘦启动器**。负载 **50.99 MB**（Python 50.42 + 应用 0.56），
资源 485.23 MB **不复制**（装到安装根后按相对路径解析），后端冷启动 **680 ms**。
本文的体积/启动数字都是本机（Windows，Python 3.13.16）**实测**，测量时间
**2026-12-06 12:26–12:28（+08:00）**（前端 `dist` 构建于 12:26:38，发布产物组装于 12:26:49），
复现命令见第五节；PyInstaller / Nuitka 两行因为本机没装这些工具、也不联网装包，
**明确标为估算**。

工具都在 `web/packaging/`：

| 文件 | 干什么 |
|---|---|
| `slim_runtime.py` | 按排除清单把 `Runtime/Python` 复制成小的；源目录只读 + 自检 import |
| `build_release.py` | 组装 `web/_build/release/`，写 `MANIFEST.json`，起后端自检 |
| `verify_release.py` | 用发布目录里的解释器验「运行时没有 kivy + 进事件房间仍通」 |
| `bench_startup.py` | 冷启动测量（下表数字由它产出，可复现） |
| `launcher_stub.py` | 被 PyInstaller 冻成 `星际尖塔.exe` 的 20 行外壳 |
| `_import_probe.py` | 瘦身自检探针（缺哪个模块就报哪个） |

---

## 一、五种方案：体积 / 冷启动 / 维护成本

| 方案 | 谁解释 `session.py` | 体积 | 冷启动（双击→可交互） | 维护成本 | 依据 |
|---|---|---|---|---|---|
| **复用运行时 + 瘦启动器（采用）** | 安装根里的 `Runtime/Python` | **50.99 MB**（运行时 50.42 + 应用 0.56） | **0.68 s**（后端就绪 680 ms）+ 窗口 ~1–2 s | 低 | **实测** |
| PyInstaller onedir | 冻结的解释器 | ≈ 20–25 MB | ≈ 0.6–1.2 s | 中 | 估算：解释器本体 22.63 MB + 实际导入的 site-packages 4.1 MB（都实测，PyInstaller 会裁掉一部分） |
| PyInstaller onefile | 冻结的解释器 | ≈ 18–22 MB | ≈ 2–4 s（先解压到 %TEMP%） | 高 | 估算（upx 后体积 + 解压时间） |
| Nuitka `--standalone` | 编译进 .pyd 的解释器 | ≈ 30–45 MB | ≈ 0.5–1 s | 高（C 工具链、每版重编） | 估算 |
| embeddable + zipapp | 安装根里的 `Runtime/Python` | **50.99 MB**（= 实测运行时 + 负载） | ≈ 0.6–0.7 s | 低 | 体积按实测组件求和；多一次 zipimport 扫描属估算 |

说明：

- 「冷启动」= 双击到后端吐出 `SLAY_WEB_READY`（`bench_startup.py --runs 5` 实测，中位数）。
  之后还要起一个 Chrome/Edge 的 `--app` 窗口，本机没测（会弹 GUI），按 1–2 s 估。
- 冻结方案（2–4 行）**没有**在本机跑过：PyInstaller / Nuitka 都不在 `Runtime/Python` 里，
  规则也不许联网装包。数字是「实测组件求和 + 常见量级」，别当验收。
- 第 1 行和第 5 行体积几乎一样，差别只在「怎么装」；见第四节。

## 二、为什么推荐「复用运行时 + 瘦启动器」

1. **后端必须能拿同一个解释器起子进程。** `slay_web/session_proc.py` 用 `paths.PYTHON`
   （= `Runtime/Python/python.exe`）跑 `entry.py → session.py`，再由 session.py 拉 `SC2_x64.exe`。
   把后端冻进 exe 之后，「谁解释 session.py」会变成第二个运行时问题 —— 省一个 50 MB 目录的代价，
   是多一条维护链。
2. **体积大头是能删的 kivy，不是「要不要打包」。** 瘦身一项就砍掉 71.15 MB（58.5%），
   比在冻结方案里抠 5 MB 有效得多。
3. **启动器只是外壳。** exe / `Slay.cmd` 里没有业务代码，换后端、换前端都不用重打 exe。
4. **退役路径短。** 根目录的 `星际尖塔.exe`（Kivy）退役后，由 `Slay.cmd` 或冻出来的同名 exe 顶替；
   回退就是把旧 exe 放回去。

## 三、瘦身清单：每一项的实测收益

`python web/packaging/slim_runtime.py` 的真实输出：

```
BEFORE    121.57 MB   3952 files
AFTER      50.42 MB   1062 files
SAVED      71.15 MB   2890 files  (58.5%)
```

| 规则 | 省掉 | 文件 | 说明 |
|---|---:|---:|---|
| `kivy_deps(share)` | 22.19 MB | 31 | `Lib/site-packages/kivy_deps` 只有 10 KB 的壳，真正的 DLL 在 `share/{angle,glew,sdl2}`；只删目录只省 4 KB |
| `kivy` | 11.62 MB | 545 | |
| `__pycache__` | 7.37 MB | 461 | 代价：首次 import 要重新编译，见下 |
| `kivymd` | 4.98 MB | 186 | |
| `pygments` | 4.58 MB | 343 | |
| `pythonwin` | 3.64 MB | 115 | |
| `win32` | 3.61 MB | 188 | |
| `pywin32(胶水)` | 3.47 MB | 5 | `pywin32_system32` + `PyWin32.chm` + `pywin32.pth`；**不删 .pth 每次启动都会刷一行** `ModuleNotFoundError: pywin32_bootstrap` |
| `win32comext` | 2.78 MB | 130 | |
| `setuptools` | 2.76 MB | 402 | |
| `docutils` | 2.13 MB | 204 | |
| `win32com` | 1.08 MB | 120 | |
| `dist-info` | 0.52 MB | 85 | 删包同时删它的元数据，否则 `importlib.metadata` 还看得见一个不存在的包 |
| `pkg_resources` | 0.20 MB | 19 | |
| `wheel` | 0.09 MB | 15 | |
| `*.pyi` | 0.09 MB | 28 | |
| `tests` | 0.03 MB | 9 | |
| `kivy_deps` | ≈ 0 | 4 | |

删完仍能跑（同一个脚本连跑两次真 import）：

```
NOTE python313._pth 生效，PYTHONPATH 被忽略；探针自己插了 web/backend（这不是配置错误）
IMPORT_OK aiohttp, websockets, orjson, yaml, slay_web.entry  (python 3.13.16, 290 个模块文件共 4.1 MB)
```

**删 `__pycache__` 的代价（实测）**：反复 import 那四个包，无 `.pyc` 时
623/621/627/625/639 ms（中位 ≈ 625 ms），有 `.pyc` 时 449/348/378/347/357 ms（中位 ≈ 357 ms）。
发布物**第一次**启动多花 ≈ 0.27 s；玩家机器上会写回 `.pyc`，第二次起回到 357 ms。
想省这 0.27 s 就别删 `__pycache__`，但要多带 7.37 MB。

**运行产物不许再长出 `.pyc`**（2026-12-06）：在发布目录里跑 `Slay.py --self-check` 曾当场落下 7–96 个
`.pyc`，产物文件数与 `MANIFEST.json` 对不上。三处一起堵住了：`host/launcher.py` 置
`sys.dont_write_bytecode = True` 并给后端子进程加 `-B`；生成的 `Slay.py` 入口同样先置该标志再 import；
`build_release.py` 写 MANIFEST 前清掉 `__pycache__`。复测：自检后只剩 1 个
`Runtime/Python/Lib/site-packages/_distutils_hack/__pycache__`（自检启动解释器时 site 的 `.pth` 先导入它，
早于 `Slay.py` 置 `dont_write_bytecode`；与后端无关，实测自检前 0 个、自检后 1 个）。

**还能再省的（没做）**：`PIL` 15.87 MB 是清单外最大的单包，后端 `slay_web` 一行都没 import 它。
删之前要先确认 Archipelago 侧没人用（本次没查，所以按清单保留）。

## 四、产物与体积账（`python web/packaging/build_release.py`）

```
RELEASE_SIZE（MANIFEST.json 不计入）
  Runtime/Python      50.42 MB   1062 files
  应用负载              0.56 MB     48 files
  合计                 50.99 MB   1110 files
  含 MANIFEST          50.99 MB   1111 files
RESOURCES_NOT_COPIED（装到安装根后按相对路径解析）
  Theme                                      200.06 MB
  Runtime/Archipelago                        285.14 MB
  Runtime/Archipelago/slay_assets             90.82 MB
  Runtime/Archipelago/slay_fonts              16.51 MB
  session.py                                   0.02 MB
```

`web/_build/release/` 的目录（**解压到安装根**，与 `session.py` / `Theme` / `Runtime/Archipelago` 同级）：

```
release/
├── Slay.py               发布入口：设路径 → web/host/launcher.py 的 main()（不重写监督逻辑）
├── Slay.cmd              没有 exe 时的兜底：pythonw 最小化起 Slay.py
├── launcher_stub.py      冻 exe 用的 20 行外壳（PyInstaller 的输入）
├── pyinstaller.spec      pyinstaller pyinstaller.spec → onedir 的「星际尖塔.exe」
├── MANIFEST.json         版本 / 构建时间 / 文件数 / 体积账 / 自检结果
├── Runtime/Python/       瘦身后的运行时（50.42 MB）
└── web/
    ├── backend/slay_web/ 后端包（19 个 .py，46.5 KB）
    ├── frontend/dist/    前端产物（3 个文件，338,084 B）
    ├── frontend/src/fixtures/  离线数据（20 个，152.6 KB；只为自检/演示，真机用 --run <存档>）
    ├── host/launcher.py  监督者（原样拷贝，16.2 KB）
    └── scripts/dev.py    后端启动器（原样拷贝，1.0 KB）
```

体积账要点：

- **运行时 vs 资源分开报**：负载 50.99 MB；不复制的是 `Theme` + `Runtime/Archipelago` + `session.py`
  ≈ 485.23 MB。装完的安装根 ≈ **536 MB**，其中只有 50.99 MB 是这次发的东西。
- `slay_assets`（90.82 MB）与 `slay_fonts`（16.51 MB）**在** `Runtime/Archipelago` 里面，别重复相加。
- `Runtime/Archipelago` 与 `Theme` 都按 `slay_web/paths.py` 的 `ROOT = parents[3]` 解析 ——
  **发行物不能挪出安装根**，放错层级的表现是后端 503「前端尚未构建」或 `/assets` 全 404。

exe 的两条路（`distlib` 缺席，本仓库不联网装包）：

- 今天就能用：`Slay.cmd`（双击 → `pythonw Slay.py`，无控制台窗口）。
- 有 PyInstaller 的构建机：`pyinstaller pyinstaller.spec` → onedir 的 `星际尖塔.exe`
  （估算 ≈ 7 MB，只冻外壳）。onedir 而不是 onefile，原因见第六节第 3 条。
- `distlib`（能合成 `t.exe`/`w.exe` 模板的那个包）不在 `Runtime/Python` 里，所以没有
  「零依赖造 exe」这条路；`MANIFEST.json` 的 `launch.exe.distlib` 会如实写这一条。

## 五、怎么验

```bash
python -X utf8 web/packaging/slim_runtime.py      # BEFORE/AFTER/节省比例 + IMPORT_OK
python -X utf8 web/packaging/build_release.py     # 组装 + 自检 + RELEASE_SELFCHECK_OK
python -X utf8 web/packaging/verify_release.py    # 无 kivy 运行时下跑「进事件房间」+ RELEASE_KIVY_FREE_OK
python -X utf8 web/packaging/bench_startup.py --python web/_build/release/Runtime/Python/python.exe
```

自检做的事（全标准库，不开 GUI、不依赖 `websockets`）：

1. 用 release **自带的** `Runtime/Python/python.exe` 起 `web/scripts/dev.py --fixtures --port 0`；
2. 等 `SLAY_WEB_READY {"port": …}`；
3. `urllib` 拉 `/` → 200 + 397 B 的 HTML；
4. 手搓 WS 握手连 `/ws`，首帧必须是 `{"event": "ready"}`；
5. 收掉整棵后端进程树，末行打
   `RELEASE_SELFCHECK_OK version=1.3.0 port=… http=200 ws=ready`。

真入口也单独验过（`Slay.py → launcher.py → dev.py` 全链路，只是不开窗）：

```
cd web/_build/release && PYTHONDONTWRITEBYTECODE=1 Runtime/Python/python.exe -B -X utf8 -s Slay.py --self-check
# [self-check] port=57489 节点=7 军费=800
# SELF_CHECK_OK
```

**无 kivy 运行时下的最小路径**（`verify_release.py`）：发布运行时里 `kivy`/`kivymd`/`kivy_deps` 已经不存在，
此时「进事件房间」的 `choose` 分支照样通 —— 复用 `web/tests/test_kivy_free.py` 的 GUARD
（桩规则 + 桩上下文 + kivy 导入拦截器），只把解释器与后端目录换成发布目录里的那份：

```
RELEASE …\web\_build\release
--- 运行时里有没有 kivy（exit=0）---
python 3.13.16
KIVY_ABSENT_OK
--- 进事件房间（choose 分支）（exit=0）---
KIVY_GUARD_OK
MEASURED_AT 2026-12-06T12:27:10+08:00
RELEASE_KIVY_FREE_OK python=3.13.16 backend=web\backend
```

同一段 GUARD 在瘦身前的 `Runtime/Python` 上也跑过：同样 `KIVY_GUARD_OK`，差别只是那边有 kivy。
输出里那条 `NetUtils.py: _speedups not available` 是 Archipelago 的 C 扩展没编译（源目录里只有 `.pyx`），
**源运行时同样会打**，不是瘦身弄掉的模块。

**打包进去的前端是不是当前的 `dist`**（只比文件名与 sha256；产物名带内容哈希，对不上就说明打进去的是旧前端）：

```bash
diff <(cd web/frontend/dist && sha256sum index.html static/*) \
     <(cd web/_build/release/web/frontend/dist && sha256sum index.html static/*) \
  && echo FRONTEND_DIST_MATCH_OK
```

2026-12-06 这一轮的实际输出（当前前端 `index-qRRh1bXB.js` + `index-B7u3wTkO.css`）：

```
FRONTEND_DIST_MATCH_OK
---
e82eb44763a2fde91217f419bf58f8317d6084eb9d1bf2959339ebca5ba8c568  index.html
639d08139c37bb17f0248077891a44c11c5c4920430d3a785644467eb62f35ca  static/index-qRRh1bXB.js
2a6df72ab9d31ad1ecd2b4a4c101558197d74857107c3222fb8bf3382a4c879b  static/index-B7u3wTkO.css
```

上一版发布里是 `index-BfR4bzbX.js`（252,266 B，2026-12-06 12:01 组装），这一轮换成
`index-qRRh1bXB.js`（281,034 B）—— 文件名里就是内容哈希，**不一样就是不一样**。

冷启动实测（`bench_startup.py --runs 5`，中位数；发布物是**刚组装完、没有 `.pyc`** 的状态）：

```
COLD_START web/_build/release/Runtime/Python/python.exe  (5 runs, median)
  interpreter         31 ms
  imports            497 ms   (import aiohttp, websockets, orjson, yaml)
  backend ready      680 ms   (fixtures, port 58144)
COLD_START Runtime/Python/python.exe        # 瘦身前（带着 .pyc）  (5 runs, median)
  interpreter         43 ms
  imports            413 ms
  backend ready      472 ms
```

瘦身后 imports 多 0.08 s、后端就绪多 0.21 s，就是第三节那个 `__pycache__`：原运行时带着 `.pyc`，瘦身版按清单删了。
本轮同一产物连测 4 次（每次 `--runs 5`），后端就绪分别是 **680 / 645 / 612 / 578 ms** —— 这台机器当时有其它负载，
绝对值的抖动（±0.1 s）比瘦身本身的代价还大，所以按量级看，别拿单次当验收。

## 六、坑（每条都在这台机器上撞过或验过）

1. **构建机的 Python 必须 3.13。** PyInstaller 跟随解释器：用 3.14 打的 exe 会要求 3.14 的 VC 运行时，
   而这里的 `python313.dll` / `python313.zip` / `python313._pth` 都是 3.13 的。
2. **`--windowed`（`console=False`）会吞 stdout。** `SLAY_WEB_READY`、后端崩溃栈、协议报错全看不见。
   调试一律 `Runtime\Python\python.exe -X utf8 Slay.py --fixtures`；exe 只负责双击。
3. **onefile 每次启动解压到 `%TEMP%`。** 被杀软拦过、被清理工具删过、启动多 1.5–3 s。
   要 exe 就用 onedir；本方案干脆不让 exe 承担后端。
4. **WebView2 运行时依赖 —— 本方案没有。** 窗口是 Chrome/Edge 的 `--app`，系统自带；
   换 pywebview/WebView2 就多一条「用户机器没 WebView2 → 双击一闪就没」（同 `web/docs/host.md` 的结论）。
5. **便携运行时带 `python313._pth`：PYTHONPATH 会被忽略。** 实测 `PYTHONPATH=web/backend` 仍然
   `ModuleNotFoundError: No module named 'slay_web'`，而且 `sys.path` 里**没有脚本目录** ——
   所以 `build_release.py` 要自己 `sys.path.insert` 才能 import 同目录的 `slim_runtime`；
   `Slay.cmd` 用 `PYTHONNOUSERSITE=1` + `-s` 挡掉玩家 `%APPDATA%` 里的包（否则会被顶掉）。
6. **资源不复制 = 必须装到安装根。** 发行物是「盖在安装根上的增量」，不是自包含 app。
7. **`web/frontend/src/fixtures` 是开发数据**（跟着前端长），进 release 只为离线自检与演示；
   真机启动用 `--run <存档>`。
8. **进程树要整棵收。** `launcher.py` 用 `taskkill /T /F` 收后端（它下面是 `session.py` 与 `SC2_x64.exe`）；
   直接 kill 监督者会留孤儿。
9. **在发布目录里跑任何脚本都会长 `.pyc`，已从三处堵住（2026-12-06）。**
   `host/launcher.py` 置 `sys.dont_write_bytecode = True` 并给后端子进程加 `-B`；生成的 `Slay.py`
   入口同样先置标志再 `import launcher`；`build_release.py` 写 MANIFEST 前 prune `__pycache__`。
   复测（不设任何环境变量）：自检前 0 个 `.pyc`，自检后 **1 个** ——
   `Runtime/Python/Lib/site-packages/_distutils_hack/__pycache__`，来自解释器启动时 site 的 `.pth`，
   早于 `Slay.py` 设置标志，无法用代码避免；文件数 1110 → 1111。要严格对齐 MANIFEST 就删掉那个目录。

## 七、缺口（如实记）

- PyInstaller / Nuitka 两行是估算：本机没装，规则也不许联网装包。要变成实测，在构建机跑
  `pyinstaller pyinstaller.spec` 后把 `dist/星际尖塔/` 的体积填回来。
- 「双击 → 窗口可交互」只验到后端就绪（`Slay.py --self-check`），窗口本身没进 CI（会弹 GUI）。
- `launcher_stub.py` 只验了失败路径（没有 `Runtime/Python` 时退出码 2 + 提示）；成功路径要等真 exe。
- 按清单保留的 kivy 生态残留（`asynckivy` / `materialyoucolor` / `garden` / `PIL`）没有清，见第三节末。
- 本轮（2026-12-06 12:26–12:28）用**当前前端**重打并由无 kivy 的发布运行时复验：瘦身 import 自检、release 自检、
  `Slay.py --self-check`、事件房间 `choose` 分支全部通过，并核对了「打包的 JS == 当前 `dist` 的 JS」
  （`FRONTEND_DIST_MATCH_OK`）。除第六节新增的「自检会落 `.pyc`」（第 9 条）外没有别的发现。
