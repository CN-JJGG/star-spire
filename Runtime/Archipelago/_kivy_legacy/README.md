# _kivy_legacy —— 退役的 Kivy 界面模块（移动，不删除）

这里的东西原本在 `Runtime/Archipelago/` 下。`web/scripts/kivy_reachability.py` 从真实入口
（`web/backend/slay_web/entry.py` → `runpy` 根 `session.py`）做静态导入分析，证明 Web 后端
**永远不会导入**这些模块，所以把它们整块挪到这里——**只挪位置，一个字节都没改**。

搬回来就等于什么都没发生，见下面「回滚」。

## 被移走的模块

| 原路径 | 现路径 | 行数 | 它 import 的 kivy / kivymd 名 | 对应的 React 屏 |
|---|---|---|---|---|
| `Runtime/Archipelago/slay_primal_desktop.py` | `Runtime/Archipelago/_kivy_legacy/slay_primal_desktop.py` | 108 | `kivy.base.EventLoop`、`kivy.base.async_runTouchApp`、`kivy.config.Config`、`kivy.core.window.Window`、`kivy.metrics.Metrics` | `web/frontend/src/screens/facility/PrimalChamber.tsx`（3D 由后端 `/stage` 路由供的 `primal/scene.html` 铺满 iframe） |

它原来是干什么的：把 Kivy/SDL 的窗口用 `SetParent` 塞进启动器（WPF）的设施页里，再按宿主窗口
DPI 手动改 `Window.dpi` / `Metrics.density`，让德哈卡进化腔的 3D 工作台看起来像内嵌面板。
Web 版不需要这一段：WebView 里的 iframe 天然就是面板的一部分，没有第二个原生窗口要收编。

- 移动前 sha256：`1ca9424d1c0947d695654fc605f410b2204239a2569fbf07d9e68eb3e54a824c`
- 移动后 sha256：`1ca9424d1c0947d695654fc605f410b2204239a2569fbf07d9e68eb3e54a824c`（同）
- 移动后全仓库对 `slay_primal_desktop` 的引用：**0 处**（`grep -rn slay_primal_desktop`，排除本目录）

## 没搬的（以及为什么）

同一次分析里，「不可达且含 Kivy」一共 6 个，其中只有上面那 1 个满足全部条件：

| 模块 | 行数 | 为什么还在原地 |
|---|---|---|
| `slay_launcher.py` | 2012 | 不可达，但 `install_slay.py:4638/4677/4903/4963/5117` 与 `verify_release.py:15`、`verify_upstream_release.py:158/206/634` 按文件名读写它 —— 搬走会先把安装/校验工具弄坏（硬规则：工具脚本引用不搬） |
| `slay_endless_ui.py` | 103 | 同上，`install_slay.py:4967/5121/5529`、`verify_upstream_release.py:636` |
| `slay_ui_support.py` | 117 | 同上，`install_slay.py:4967/5121/5529`、`verify_upstream_release.py:635` |
| `OptionsCreator.py` | 709 | Archipelago 上游文件，不是 `slay_*`（硬规则：只动 `slay_*.py`） |
| `setup.py` | 684 | 同上，Archipelago 的打包脚本 |

另外 31 个含 Kivy 的模块（`slay_home`、`slay_command_ui`、`slay_theme`、`slay_console`、
`slay_room_ui`、`slay_dehaka_ui` …）**是可达到的**：它们被游戏逻辑模块（`slay_expedition`、
`slay_events`、`slay_mission_briefing` 等）里的**函数内惰性导入**拉着。要退役它们，得先把那些
UI 分支从游戏逻辑模块里切出去——逐条清单在 `web/docs/kivy-retirement.md`。

## 第二轮（2026-12-05 深夜）：没有新增

同一次分析在 `backend-kivy-cut` 之后重跑：含 Kivy 的模块 **27** 个、不可达 **5** 个、
**可搬 0 个**。5 个候选全部扣留——3 个（`slay_launcher.py`、`slay_endless_ui.py`、
`slay_ui_support.py`）被 `install_slay.py` / `verify_*_release.py` 按文件名读写，另外 2 个
（`OptionsCreator.py`、`setup.py`）是上游 Archipelago 的选项 GUI / 打包入口。原因与逐条证据见
`web/docs/kivy-retirement.md` §7：UI 簇仍挂在根/上游模块的惰性导入上，不是这里漏搬。

## 回滚

把目录内容原样搬回原位即可恢复。**这条命令实跑过**（搬回后 sha256 与原来一致，随后又搬了回来）：

```bash
cd Runtime/Archipelago && cp -a _kivy_legacy/. . && rm -rf _kivy_legacy
```

搬完跑一遍 `python web/scripts/kivy_reachability.py`：第 3 份清单里应该重新出现 `slay_primal_desktop.py`，
`--verify` 仍然打印 `NO_LEGACY_IMPORTS`。
