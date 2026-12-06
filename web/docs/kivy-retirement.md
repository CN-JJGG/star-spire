# Kivy 界面层退役（移动，不删除）

结论先放前面，因为这才是这活儿真正的产出：

- **静态能证明「后端永远不导入」的 `slay_*.py` 只有 1 个**：`slay_primal_desktop.py`（108 行）。
  已移到 `Runtime/Archipelago/_kivy_legacy/`，**内容一个字节没改**。
- **Kivy 界面层不能整块退役**。含 `kivy`/`kivymd` 导入的模块 37 个，搬走 1 个之后**还有 31 个可达**。
  不是因为分析太保守，而是因为**UI 代码就长在游戏逻辑模块里**：`slay_expedition.open_room()`、
  `slay_events.open_event()`、`slay_mission_briefing` 的简报弹窗……函数体头几行就是
  `from slay_command_ui import …`。静态分析必须把它们算成边（运行时可能走到），于是目标模块不可搬。
- 另外 5 个不可达的：3 个被 `install_slay.py` / `verify_*_release.py` 按文件名读写（不动），
  2 个是 Archipelago 上游非 `slay_*` 文件（硬规则不动）。

> **第二轮复核（2026-12-05 23:37，见 §7）**：`backend-kivy-cut` 之后重跑同一份分析，
> [2] 含 Kivy 的模块 **27** 个（可达 22、不可达 5）、[3] **不可达 5 个**、**可搬 0 个**。
> 也就是说这一轮没有可合法移动的模块——原因不是分析更保守，而是 UI 簇仍挂在 7 条根/上游
> 模块的惰性导入上，全在本轮「不动」的范围里。逐条证据与验收输出见 §7。

## 1. 为什么这么退役

1. **先证明，再挪。** 没有静态证明就不动；宁可少搬，也不靠“应该没人用”。
2. **只挪不删。** 搬错就是 `mv` 回来，`sha256` 前后一致（见 §4e）。
3. **不猜动态导入。** `__import__(变量)` 这种静态看不见的，列进风险清单，而不是假设它不跑。
4. **不碰工具链。** 不可达但被安装/校验脚本按文件名读写的模块一律留在原地——把它们搬走只是把
   安装器弄坏，不会让后端少加载一行代码。

## 2. 可达性算法

`web/scripts/kivy_reachability.py`（纯标准库，无新依赖）：

| 项 | 取值 |
|---|---|
| 入口 | `web/backend/slay_web/entry.py` |
| 入口链第二跳 | 它 `runpy.run_path(str(SESSION))` 执行根 `session.py`——常量折叠解析出 `SESSION`（`Path(__file__).resolve().parents[3] / "session.py"`），把 `session.py` 当根模块接着走 |
| 搜索根 | 项目根、`Runtime/Archipelago`（含 `worlds/**`）、`web/backend`。第三个不是拍脑袋：`session.py:71-72` 自己把 `web/backend` 插进 `sys.path`，生产子进程同样如此 |
| 边 | `import X` / `from X import y`（**任意位置，含函数内惰性导入**）、`__import__("x")`、`importlib.import_module("x")`（含 `__import__(a if c else b)` 两支）、`runpy.run_path(<常量路径>)` |
| 常量折叠 | 只认 `Path(__file__).resolve().parents[N]` / `str(...)` / `with_name` / `joinpath` 这类写法；折不出来就放弃，不猜 |
| 排除 | `site-packages`、`web/_build`、`Runtime/Python`、`__pycache__`、`_kivy_legacy`（自己的产物不进分析） |
| 判定 | 模块的 AST 里有 `import kivy*` / `from kivy*` / `from kivymd*` 才算“含 Kivy”（`install_slay.py` 里那些 `"from kivy.uix…" in text` 是字符串比较，不算导入） |

**方向为什么是“宁可多算”**：多算一条边 = 少搬一个模块 = 保守；少算一条边 = 搬走活代码。所以函数内
惰性导入一律算边。代价就是这份报告里那 31 个“其实只在 UI 分支里被引用”的模块。

跑法：

    python web/scripts/kivy_reachability.py            # 三份清单 + 可搬/扣留
    python web/scripts/kivy_reachability.py --paths    # 每个 Kivy 模块的最短导入链
    python web/scripts/kivy_reachability.py --json     # 机器可读（本文件的数字都从这里来）
    python web/scripts/kivy_reachability.py --verify   # 真入口链 + 导入 guard → NO_LEGACY_IMPORTS

## 3. 结果

三份清单（移动之后重跑，结果稳定可复现）：

    [1] 可达模块 208 个
    [2] 含 Kivy 导入的模块 36 个（移动前 37；搬走的那个已不在分析范围内）
    [3] 不可达且含 Kivy 的模块 5 个
        可搬 0 个
        扣留 3 个（被工具脚本按文件名引用）

### 3.1 已退役（移动到 `_kivy_legacy/`）

| 模块 | 行数 | 它 import 的 kivy 名 | React 对应 |
|---|---|---|---|
| `slay_primal_desktop.py` | 108 | `kivy.base.EventLoop`、`kivy.base.async_runTouchApp`、`kivy.config.Config`、`kivy.core.window.Window`、`kivy.metrics.Metrics` | `web/frontend/src/screens/facility/PrimalChamber.tsx`（3D 是后端 `/stage` 路由供的 `primal/scene.html`） |

它的活儿是拿 `SetParent` 把 Kivy/SDL 窗口塞进启动器设施页、再按宿主 DPI 改 `Metrics.density`。
Web 版没这一段：iframe 本来就在面板里。

### 3.2 不可达但扣留（3 个 + 2 个非 `slay_*`）

| 模块 | 行数 | 引用它的工具脚本（按文件名读写） |
|---|---|---|
| `slay_launcher.py` | 2012 | `install_slay.py:4638/4677/4903/4963/5117`、`verify_release.py:15`、`verify_upstream_release.py:158/206/634` |
| `slay_endless_ui.py` | 103 | `install_slay.py:4967/5121/5529`、`verify_upstream_release.py:636` |
| `slay_ui_support.py` | 117 | `install_slay.py:4967/5121/5529`、`verify_upstream_release.py:635` |
| `OptionsCreator.py` | 709 | 不是 `slay_*`（Archipelago 上游 GUI），硬规则只动 `slay_*.py` |
| `setup.py` | 684 | 同上，Archipelago 打包脚本 |

### 3.3 可达但含 Kivy（31 个）——下一波的目标

“被谁拉进来”是最短导入链的最后一步（`--paths` 的机器版）；“kivy 导入”是该文件里的 kivy/kivymd
导入语句条数（不是文件行数）。

| 模块 | 被谁拉进来 | kivy 导入 |
|---|---|---|
| `CommonClient.py` | `session.py:39` | 1 |
| `Launcher.py` | `worlds/LauncherComponents.py:269` | 20 |
| `Utils.py` | `CommonClient.py:19` | 1 |
| `kvui.py` | `CommonClient.py:33` | 60 |
| `slay_adventure_gear.py` | `session.py:107` | 9 |
| `slay_battle_supplies.py` | `session.py:124` | 7 |
| `slay_command_ui.py` | `slay_adventure_gear.py:646` | 29 |
| `slay_commander_ui.py` | `worlds/sc2/slay_launcher.py:1879` | 21 |
| `slay_console.py` | `slay_theme.py:553` | 10 |
| `slay_dehaka_renderer.py` | `slay_dehaka_ui.py:181` | 20 |
| `slay_dehaka_ui.py` | `slay_command_ui.py:1445` | 15 |
| `slay_developer_events.py` | `session.py:109` | 7 |
| `slay_display.py` | `slay_theme.py:47` | 14 |
| `slay_event_scene.py` | `slay_events.py:592` | 18 |
| `slay_event_text.py` | `slay_event_scene.py:264` | 6 |
| `slay_events.py` | `session.py:108` | 14 |
| `slay_expedition.py` | `session.py:106` | 4 |
| `slay_game_init.py` | `worlds/sc2/client.py:1887` | 1 |
| `slay_home.py` | `slay_theme.py:539` | 17 |
| `slay_initial_relics.py` | `session.py:123` | 3 |
| `slay_launch.py` | `worlds/sc2/client.py:1836` | 7 |
| `slay_mission_briefing.py` | `session.py:159` | 14 |
| `slay_room_ui.py` | `slay_adventure_gear.py:647` | 15 |
| `slay_run_options.py` | `inventory.py:21` | 11 |
| `slay_setup_layout.py` | `slay_run_options.py:65` | 5 |
| `slay_text.py` | `slay_command_ui.py:52` | 1 |
| `slay_theme.py` | `slay_adventure_gear.py:648` | 25 |
| `slay_zhcn.py` | `session.py:110` | 1 |
| `worlds/sc2/client_gui.py` | `slay_adventure_gear.py:650` | 23 |
| `worlds/sc2/slay_launcher.py` | `session.py:81` | 15 |
| `event_copy.py`（项目根） | `web/backend/slay_web/actions/battle.py:207` | 1 |

**第一刀要切的 14 处**（把 UI 簇拽进可达集的第一层，全在游戏逻辑模块里）：

    session.py:39    CommonClient            session.py:81    worlds.sc2.slay_launcher
    session.py:106   slay_expedition          session.py:107   slay_adventure_gear
    session.py:108   slay_events              session.py:109   slay_developer_events
    session.py:110   slay_zhcn                session.py:123   slay_initial_relics
    session.py:124   slay_battle_supplies     session.py:159   slay_mission_briefing
    worlds/sc2/client.py:1143 client_gui      worlds/sc2/client.py:1836 slay_launch
    worlds/sc2/client.py:1887 slay_game_init

把这 14 个混合模块里的 UI 分支（`open_room` / `open_event` / 简报弹窗 / 主题安装 …）切出去或改成
运行时查找，31 个里绝大多数就会掉出可达集，再跑一次本脚本即可看到新的“可搬”清单。

## 4. 验证证据（全部实跑，2026-12-05）

### a. 真实入口链 + 导入 guard

`--verify` 干两件事：先证明 guard 不是摆设，再跑真入口链。

    $ python web/scripts/kivy_reachability.py --verify
    [verify] 入口链：...\Runtime\Python\python.exe
    [verify] guard 灵敏度：触发（把 _kivy_legacy 挂上 sys.path 后 import slay_primal_desktop）
            GUARD_FIRES LEGACY_IMPORT ...\_kivy_legacy\slay_primal_desktop.py
    [verify] 入口链退出码 0，协议帧 1 条，guard 命中 否
            {"event": "error", "message": "[WinError 2] ... '_verify_missing_run_'"}
            NO_LEGACY_IMPORTS
    NO_LEGACY_IMPORTS
    exit=0

跑的是 `Runtime/Python/python.exe`（发布用的那个），`sys.argv[1]` 给一个不存在的存档目录：
入口链一路导入到 `session.py` 的 argv 校验才停，**不需要 SC2、不需要存档**。guard 同时装在
`sys.meta_path`（拦 `PathFinder` 解析出的 origin）和审计钩子 `import` 事件上，两条都认
`_kivy_legacy` 前缀即抛 `LEGACY_IMPORT`。

> 边界说明：这一段是本仓库唯一能在 CI 里自动跑的真实导入链。再往深（`session()` 里的
> `slay_web.actions` / SC2 客户端）要真实存档和游戏，不在门禁能力内；那部分的安全性由 §2 的
> 静态闭包负责——它比运行时更严格（把所有函数内惰性导入都算上）。

### b. 两个门禁仍绿

    $ "Runtime/Python/python.exe" -X utf8 web/scripts/check-protocol.py
    [ok] events: 16 项对齐
    [ok] actions: 43 项对齐
    [ok] protocol.py events: 16 项对齐
    [ok] protocol.py actions: 43 项对齐
    proto_exit=0

    $ "Runtime/Python/python.exe" -X utf8 web/scripts/smoke.py
    [ok] WS 序列 ready→route→shop→briefing，军费=800，节点=7
    smoke_exit=0

### c. 体积与行数（移动前后）

    $ du -sh Runtime/Archipelago        # 移动前：275M   移动后：275M
    $ du -sb Runtime/Archipelago        # 移动前：282632432   移动后：282632432（一个字节没变）
    $ du -sb Runtime/Archipelago        # 写完 _kivy_legacy/README.md 之后：282635803（+3371 B，就是那份 README）
    $ du -sh Runtime/Archipelago/_kivy_legacy   # 8.0K
    $ wc -l Runtime/Archipelago/_kivy_legacy/slay_primal_desktop.py   # 108

`du` 不变是**预期**：只挪位置不复制，退役瘦的是“活跃代码面”，不是磁盘（唯一增长是那份说明 README：+3371 B）。真正变化的是
`slay_primal_desktop.py` 从 `sys.path` 可见的命名空间里消失（`import slay_primal_desktop` 现在
`ModuleNotFoundError`），而 `_kivy_legacy/` 不在任何搜索路径上。

### d. 活跃代码里没有残留引用

被搬走的模块：

    $ grep -rn 'slay_primal_desktop' --include='*.py' Runtime/Archipelago | grep -v _kivy_legacy
    （无输出，0 处）
    $ grep -rn 'slay_primal_desktop' Runtime/Archipelago --exclude-dir=_kivy_legacy --exclude-dir=__pycache__
    （无输出，0 处；连 json/iss/md 里也没有）

任务里点名要查的两个模块 **`slay_theme` / `slay_command_ui` 没有搬**，因为分析说它们可达：

    $ grep -rn 'slay_theme\|slay_command_ui' --include='*.py' Runtime/Archipelago | grep -v _kivy_legacy | wc -l
    115        # 分布在 27 个文件

这 115 处正是“为什么不能搬”的证据：它们是活跃代码（`session.py`、`shop.py`、`inventory.py`、
`slay_events.py` …）在 Kivy UI 分支里对这两个模块的惰性引用。搬走它们，后端第一次进入那些分支就会
`ModuleNotFoundError`；而只要还留着，`slay_theme` / `slay_command_ui` 就仍在可达集里。要退役它们，
先执行 §3.3 的“第一刀”。

### e. 回滚命令实跑过

    $ cd Runtime/Archipelago && cp -a _kivy_legacy/. . && rm -rf _kivy_legacy
    $ sha256sum slay_primal_desktop.py
    1ca9424d1c0947d695654fc605f410b2204239a2569fbf07d9e68eb3e54a824c   ← 与移动前一致
    （随后又原样搬回 _kivy_legacy/，再跑分析：可搬 0 个、入口链仍 NO_LEGACY_IMPORTS）

## 5. 回滚

    cd Runtime/Archipelago && cp -a _kivy_legacy/. . && rm -rf _kivy_legacy

搬回后跑 `python web/scripts/kivy_reachability.py`：`slay_primal_desktop.py` 会重新出现在第 3 份清单里。

## 6. 遗留与风险

1. **`slay_client_entry.py` 这条老启动路径已经废了。** 它是 Kivy 桌面的入口
   （`slay_client_entry.py` → `slay_launcher.py` → 各屏），而 `slay_launcher.py` 在 `_kivy_legacy/`
   里躺着。Web 侧的对应物是 `web/host/launcher.py`：起后端 → 等 `SLAY_WEB_READY` →
   开 Chrome/Edge app 窗口 → 退出时互相收尸。`slay_client_entry.py` 本身没有 kivy 导入，按硬规则
   没动它；它现在 `import slay_launcher` 会失败——这是预期结果，不是回归。
2. **`install_slay.py` / `verify_*_release.py` 还按文件名盯着 3 个不可达模块。** 下一波搬它们之前，
   要么先改这些工具（它们装的是 Kivy 桌面分发，本来就该跟着退役），要么接受“工具坏、后端不受影响”。
3. **7 处动态导入静态看不见**（6 个文件；`__import__(变量)` / `importlib.import_module(变量)`）：
   `settings.py:774/791`、`Utils.py:476`、`rule_builder/options.py:72`、
   `rule_builder/field_resolvers.py:105`、`worlds/sc2/slay_the_starcraft.py:1663`。它们都不指向被搬走的
   模块，但 `worlds/__init__.py:59` 那种按包名拼模块名的写法意味着**新增 world 包不需要改这里**——
   哪天有人把 slay 模块塞进被动态加载的包，静态分析不会报。
4. **便携运行时里 kivy / kivymd 的包没删。** `Runtime/Python/Lib/site-packages/kivy`、`kivymd`、
   `asynckivy` 原样在盘上（本次任务只搬 `Runtime/Archipelago` 下的模块，删包是另一件事）。
   体积收益要等 `web/packaging/slim_runtime.py` 的 `PACKAGES` 白名单真正生效才有。
5. **`__pycache__/slay_primal_desktop.cpython-313.pyc` 还在。** Python 3 不会在源码缺席时从
   `__pycache__/` 里导入（那是 sourceless 模式的规则），所以无害；按“不删任何文件”的硬规则也没清。
6. **入口链验证只到 `session.py` 的 argv 校验为止。** 再往下的导入需要真实存档 + SC2；那部分由静态
   闭包兜底（见 §4a 的边界说明）。

## 7. 第二轮退役（2026-12-05 深夜）——结论：可搬 0 个

`backend-kivy-cut` 把 9 个混合模块（`slay_events`、`slay_expedition`、`slay_adventure_gear`、
`slay_battle_supplies`、`slay_developer_events`、`slay_initial_relics`、`slay_run_options`、
`slay_zhcn`、`event_copy`）里的 Kivy 导入清掉了，所以 §3 里的 [2] 从 36 降到 27、可达 Kivy
从 31 降到 22；**但第 3 份清单（不可达且含 Kivy）还是 5 个，可搬还是 0 个**。这一轮一个模块都没搬，
不是漏跑，是硬规则下确实没有可搬的。

### 7.1 最新三份清单（2026-12-05 23:37）

```text
$ python web/scripts/kivy_reachability.py
[entry] web/backend/slay_web/entry.py（根：web/backend, Runtime/Archipelago, .）

[1] 可达模块 208 个
[2] 含 Kivy 导入的模块 27 个          # 可达 22，不可达 5
[3] 不可达且含 Kivy 的模块 5 个
     Runtime/Archipelago/OptionsCreator.py  709 行  [不动（非 Archipelago/slay_*）]
     Runtime/Archipelago/setup.py  684 行  [不动（非 Archipelago/slay_*）]
     Runtime/Archipelago/slay_endless_ui.py  103 行  [可搬]
     Runtime/Archipelago/slay_launcher.py  2012 行  [可搬]
     Runtime/Archipelago/slay_ui_support.py  117 行  [可搬]

[把 Kivy 拉进来的 import 站点 159 处（39 个文件）]
[可搬 0 个]
[扣留 3 个 —— 被工具脚本按文件名引用]
```

### 7.2 五个候选逐个判定：全部扣留

| 模块 | 行数 | 判定 | 证据 |
|---|---|---|---|
| `OptionsCreator.py` | 709 | 扣留 | 上游 Archipelago 的选项 GUI。可达的 `worlds/LauncherComponents.py:228` 用字面量 `"OptionsCreator"` 把它注册成组件，`Launcher.py:197` 按 `<script_name>.py` 拼路径、`Launcher.py:503` 起子进程跑它——属于「被可达模块按文件名点名」。不是本项目的界面代码。 |
| `setup.py` | 684 | 扣留 | 上游 Archipelago 的 PyInstaller/打包入口；kivy 只出现在 `setup.py:352-375`（拷 `kivy/data`）与 `658/664`（PyInstaller packages / zip_exclude），是**分发配置**不是界面。搬走不会让后端少导入一行，只会弄坏上游重建；没有 React 等价物。 |
| `slay_launcher.py` | 2012 | 扣留 | `install_slay.py`、`verify_release.py:15`、`verify_upstream_release.py:158/206/634` 按文件名读写。 |
| `slay_endless_ui.py` | 103 | 扣留 | `install_slay.py`、`verify_upstream_release.py:636`、`web/scripts/acceptance.py`。 |
| `slay_ui_support.py` | 117 | 扣留 | `install_slay.py`、`verify_upstream_release.py:635`。 |

**动态导入复核**：工具列出的 7 处 `unresolved_dynamic`（`rule_builder/field_resolvers.py:105`、
`rule_builder/options.py:72`、`settings.py:774/791`、`Utils.py:476`、`worlds/__init__.py:59`、
`worlds/sc2/slay_the_starcraft.py:1663`）**没有一处**指向上面 5 个模块。所以 5 个全部扣留，
`可搬 0`。

### 7.3 为什么可搬还是 0：22 个可达 Kivy 模块挂在 7 条惰性边上

`--paths` 的最短链（每条都从头到尾可复现）：

| 入口边（可达文件） | 被它拉进来的 Kivy 模块 |
|---|---|
| `session.py:39` `CommonClient` | `CommonClient`、`Utils`（`kvui` 只在 `CommonClient.py:32` 的 `if typing.TYPE_CHECKING:` 里 import，运行时不会走；默认分析按设计仍算边） |
| `session.py:81` `worlds.sc2.slay_launcher` | `worlds/sc2/slay_launcher.py` → `slay_commander_ui` → `slay_command_ui` → `slay_mission_briefing` / `slay_dehaka_ui` / `slay_dehaka_renderer` / `slay_room_ui` / `slay_text`；`slay_theme` → `slay_home` / `slay_display` / `slay_console` / `slay_setup_layout`；`slay_event_scene` / `slay_event_text` |
| `session.py:159`（`show_briefing`，**0 处调用**） | `slay_mission_briefing` |
| `worlds/sc2/client.py:1143` `run_gui` | `worlds/sc2/client_gui` |
| `worlds/sc2/client.py:1836` `starcraft_launch` | `slay_launch` |
| `worlds/sc2/client.py:1887` `on_step` | `slay_game_init` |
| `worlds/sc2/__init__.py:39` → `worlds/LauncherComponents.py:269` | `Launcher`（上游 Kivy 启动器） |

其中 `session.py:158-174` 的 `show_briefing` 是**真死代码**：`grep -rn show_briefing` 只有
定义（:158）和 `env.show_briefing=show_briefing`（:322）两处，没有任何调用者。**但只切它没有用**：
模拟把 `session.py:159` 的边去掉后，可达集仍是 208、不可达仍是那 5 个——因为 `session.py:81` 要用的
`worlds/sc2/slay_launcher.py`（真数据模块，`ap.load_manifest` / `ap.RUN_DIR_ENV` /
`ap.ServerProcess` 都在用）在 `1879` 行还惰性 import `slay_commander_ui`，照样把整簇拉进来。

结论：要退役这 22 个，必须改 `session.py` / `worlds/sc2/*` 里的 UI 分支（把 UI 惰性导入改成
运行时查找，或把 `BRIEFING_TEXT` 这类数据从 UI 模块挪走）。这些文件全在本轮硬规则
「不动项目根后端模块 / 不动上游」的范围内，所以本轮只出诊断、不搬。

### 7.4 验收（全部真跑，2026-12-05 23:37–23:40）

a. 真入口链 + guard：

```text
$ python web/scripts/kivy_reachability.py --verify
[verify] 入口链：...\Runtime\Python\python.exe
[verify] guard 灵敏度：触发（把 _kivy_legacy 挂上 sys.path 后 import slay_primal_desktop）
        GUARD_FIRES LEGACY_IMPORT ...\_kivy_legacy\slay_primal_desktop.py
[verify] 入口链退出码 0，协议帧 1 条，guard 命中 否
NO_LEGACY_IMPORTS
verify_exit=0
```

b. 35 个 action 闭包：

```text
$ python web/scripts/kivy_reachability.py --actions | tail -3
[不计入失败] 上游 Archipelago 里只在 Kivy 运行时执行的惰性导入：CommonClient.py, Utils.py, worlds/sc2/slay_launcher.py
ACTIONS_KIVY_FREE 35/35
```

c. 三方门禁：

```text
$ python web/scripts/check-protocol.py
[ok] events: 16 项对齐
[ok] actions: 43 项对齐
[ok] protocol.py events: 16 项对齐
[ok] protocol.py actions: 43 项对齐
proto_exit=0

$ python web/scripts/smoke.py
[ok] WS 序列 ready→route→shop→briefing，军费=800，节点=7
smoke_exit=0

$ Runtime/Python/python.exe -X utf8 -m unittest discover -s web/tests
.......................................................
Ran 55 tests in 3.417s
OK
```

d. `test_session_boot`（真子进程 + 真入口链）：

```text
$ Runtime/Python/python.exe -X utf8 -m unittest discover -s web/tests -p "test_session_boot.py" -v
test_does_not_import_kivy ... ok
test_emits_protocol_error_frame ... ok
test_entry_script_exists ... ok
test_fails_fast_on_missing_run_dir ... ok
Ran 4 tests in 0.165s
OK
```

e. 发布入口自检：

```text
$ Runtime/Python/python.exe web/scripts/launch.py --self-check
[self-check] 起后端（fixtures 模式），不开窗口
[backend] [slay-web] 后端 pid=716
[self-check] port=53528 节点=7 军费=800
SELF_CHECK_OK
```

f. 体积与行数：**本轮没有移动文件**，所以

```text
$ du -sh Runtime/Archipelago      # 前 276M   后 276M
$ du -sb Runtime/Archipelago      # 前 283281733   后 283282324（+591 B，就是 README 的第二轮注记）
$ du -sb Runtime/Archipelago/_kivy_legacy   # 后 8691（README 3371→3962，+591 B）
$ 被移动文件总行数                 # 0
```

### 7.5 回滚

本轮**没有移动任何模块**，`_kivy_legacy/` 里仍只有第一轮的 `slay_primal_desktop.py`，
所以没有要搬回来的文件；§5 的第一轮回滚命令不受影响。

若要撤回本轮的三份文档改动（`kivy-retirement.md` 的 §7 + 顶部提示、`migration-status.md`
两处、`_kivy_legacy/README.md` 的「第二轮」注记），先删 §7 与顶部提示：

```bash
python - <<'PY'
from pathlib import Path
p = Path("web/docs/kivy-retirement.md")
t = p.read_text("utf-8")
note, ch1 = t.index("\n> **第二轮复核"), t.index("## 1. 为什么这么退役")
t = t[:note] + "\n" + t[ch1:]
p.write_text(t[: t.index("\n## 7. 第二轮退役")] + "\n", "utf-8")
PY
```

然后删掉 `migration-status.md` 两处与 `_kivy_legacy/README.md` 一处带「第二轮」的句子
（各只有一句，没有脚本依赖这些文字）。
