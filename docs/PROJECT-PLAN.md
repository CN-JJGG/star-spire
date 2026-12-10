# 星际尖塔开发计划与迁移残留盘点

2026-12-09，检查基于 `fix/root-webview-launcher` 的 `82add1d` 及当前工作树。该分支比本地 `main` 多两个提交。检查开始时已有 15 个修改，涉及星图、协议夹具、文档和运行时启动链。

## 项目边界

- `star-spire/` 是开发和交付仓库。`apps/web/` 是 React 客户端，`server/slay_web/` 提供 HTTP 会话和静态资源，`apps/host/` 是 Windows WebView2 外壳，`runtime/` 提供真实模式的 Python 与游戏运行时。
- `../基线源代码/Desktop/` 是 WPF 客户端行为参照，`../基线源代码/Archipelago/` 是移植时的协议参照。运行时协议继续随 `runtime/` 演进，已观察到部分同名文件分叉。当前帧以实际发出的数据为准，基线用于追溯行为和有意变更。视觉以设计稿为准，路由、键盘和浮窗行为继续沿用基线约定。见 [项目约定](../AGENTS.md)和[源码指引](../SOURCE-GUIDE.md)。
- `../_素材库/`、旧发行包、`Desktop/bin` 与 `Backend/` 仍有消费者。`runtime/BattleUI/` 也参与简报和地图准备，`runtime/session.py:131` 与 `slay_mapcache.py` 有直接引用。`runtime/Saves/` 是用户数据，`runtime/Runs/` 是旧存档目录，均保留。

## 开发顺序

1. **冻结一份可复测的工作树。** 先确认现有星图和启动链修改，分别核对路由帧、夹具与真实会话。记录具体提交，在该版本执行 `pnpm -C apps/web build`、`pnpm -C apps/web exec vitest run`、`server/selfcheck.py` 和桌面构建。浏览器回放覆盖主菜单、建旅程、星图、读档、Esc 浮窗与退出。真实模式验证 `/api/install`、创建旅程、实际 `ready` / `route` 帧、进入关卡及退出后重新读档。旧验收结果仅作为复测线索。见 [历史交付检查](parity/SHIP-CHECK.md)。
2. **让干净检出可构建和启动。** 固定 `monohud` 的来源和版本并写入安装步骤，统一素材同步为优先取 `runtime/`。补齐协议和帧检查的仓库内输入，修复 `check-frames.py` 对旧文档章节的依赖，并让 CI 真正执行。浏览器、桌面及 `SLAY_PORTABLE_ROOT` 显式覆盖分别复测。验收在隔离检出中进行，并确保执行路径与读到的素材均不来自开发机的旧副本。见 [前端构建入口](../apps/web/vite.config.ts)、[素材同步](../scripts/sync-assets.py)和 [CI](../.github/workflows/frontend.yml)。
3. **按设计稿完成美化。** 先统一共享控件和 `tokens.css`，再推进主菜单与选角、星图与浮窗、商店与设施等屏。每批附关键画面，并跑对应的交互回归。旧逐屏报告只提取功能问题，逐条复测后再入待办。
4. **按依赖顺序处理残留。** 小型、可复原的残留可单独提交，和美化并行。外围档案等第 2 步切断开发回退并通过验证后再处理。

## 迁移审计记录（清理前）

后续清理按用户确定的范围在 `star-spire/` 内执行。已将进化腔草稿与确认迁入 `runtime/primal_chamber.py`，移除旧 UI、重复 DLL 和误提交截图。启动链和素材同步默认使用仓库运行时，协议检查和夹具形状检查已使用入库的实现。下表保留清理前证据。

| 优先级 | 路径 | 依据与处理 |
| --- | --- | --- |
| 先处理 | `runtime/runtimes/win-x64/native/WebView2Loader.dll` | 与 `apps/host/Vendor/WebView2/runtimes/win-x64/native/WebView2Loader.dll` 的 SHA-256 相同。`Launcher.csproj:30` 引用 host 副本。保留 host 副本，移除 runtime 副本后构建外壳。 |
| 先处理 | `apps/web/apps/web/.shots/setup-stage.png`、`.gitignore` 中 `star-spire/.acceptance/` | 前者是唯一受跟踪的误嵌套截图。验收目录已由仓库内 `.acceptance/` 规则覆盖。 |
| 保留 | `runtime/Runtime/Archipelago/slay_dehaka_ui.py` | `runtime/primal_chamber.py:5` 直接从它导入 `make_draft` 和 `confirm_draft`。修正源码指引里的删除说明，后续可单独评估模块命名。 |
| 可按需回收 | `runtime/星际尖塔.exe`、`.acceptance/`、空的 `../.save-ops-shots/` | 前者是已忽略的旧发行版启动器。后两者是本地验收目录。仓库根的 `星际尖塔.exe` 是当前桌面交付入口，由 `build-launcher.cmd` 生成。 |
| 先换引用 | `../基线源代码/Desktop/{bin,obj}`、`../基线源代码/星际尖塔重构版 (1)/` | `layout.py:26` 仍将旧发行包及 WPF publish 产物列为安装候选，`process.py:67` 还会搜索安装目录和临近的旧脚本。同步脚本 `:37`、`:43`、`:45` 从旧路径取声音、版本和更新记录，`runtime/` 已有这些素材类别。先对照首屏实际所需资源，再改来源并验证；`Desktop/{bin,obj}` 约 1.2 GiB。 |
| 先换引用 | `../基线源代码/Backend/`、`../_素材库/` | `check-fields.py:29`、`frames_lib.py:13`、`sync-assets.py:33` 和 `apps/host/Program.cs:35` 有引用。`Backend/` 与 `runtime/Runtime/Archipelago/` 的同路径 Python 样本中，44 个有 21 个字节一致、23 个有差异。先为校验与夹具选定稳定输入，保留历史来源，避免整树去重。 |
| 归档评估 | `../废弃/`、`../基线源代码/*.7z`、`../_技术验证/` | `废弃/` 约 17 GiB，旧树中共同的 Python 文件高度重复。压缩包、地图、模组、烘焙资产尚无完整逐文件对照。先对归档内外做清单及哈希比较，保留独有项和 `废弃/_author_diff.md`，再估算可释放空间。技术验证目录还有 3D 集成说明的出处引用。 |
| 文档归位 | `../docs/parity/audit2/22-ui-shell-ui-shell（外壳件与资源）.md` | 工作区外层只剩这篇审计，项目内 `audit2/` 缺 22 号。归位时保留历史背景，修正 `SOURCE-GUIDE.md` 的 Backend 说明与视觉规则，并为旧交付报告标注适用版本。 |

上表的外围目录和 `.7z` 属于原始审计范围。后续实施范围为 `star-spire/`。真实启动 SC2 并进入关卡仍待手动验收。
