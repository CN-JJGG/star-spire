# Kivy → React 功能对账（穷尽式）

目标：把 Kivy 侧**用户可触达**的每一项点名，逐条给出 React 对应物或判为缺失。
不改产品代码，只记录。

## 0. 口径（先读这一节，否则会把"已退役"误判成"缺失"）

- 判定记号：✅ 已移植 ／ ⚠️ 部分（能用但有行为/字段差） ／ ❌ 缺失 ／ ⛔ 不适用（附理由） ／ ➕ React 有而 Kivy 无。
- 行号以本次读取的源码为准；`slay_*.py` 在 `Runtime/Archipelago/`，根目录的下划线文件是 Web 后端承载层。
- **本快照里 Kivy 的一批 UI 入口已被主动删除**（迁移中间态）。这些不是"React 缺失"，而是"React 必须
  自己接后端帧"。已删除的入口（源码里留有 `# …：Kivy 弹窗/控件入口已删除` 注释）：

| 已删入口 | 位置 | 现在由谁承担 |
|---|---|---|
| `attach_route_hud` | `slay_adventure_gear.py:640` | route 帧（`screens/route/RouteHud.tsx`） |
| `open_supply` | `slay_adventure_gear.py:663` | choices 帧 `command="catalog"`（`GiftCatalog.tsx`） |
| `request_reward` / `open_reward` | `slay_battle_supplies.py:233/236` | choices 帧 `command="reward"`（`Supplies.tsx`） |
| `open_stored` | `slay_battle_supplies.py:285` | choices 帧 `command="collect"`（`Choices.tsx`） |
| `setup_controls` | `slay_run_options.py:26` | 旅程创建页（`screens/setup/`）——**含四个开发者开关** |
| `signal_texture` / `open_event` | `slay_events.py:559/561` | choices 帧 `scene="event"`（`Choices.tsx`） |
| `open_effects` | `slay_events.py:606` | effects 帧（**React 没接，见 1.15**） |
| `open_room` / `open_sale` | `slay_expedition.py:1142/1146` | choices / shop 帧 |
| `request_pending` / `open_pending` | `slay_initial_relics.py:336/338` | inventory 的 stored 入口 |
| `open_extra_supply` / `install_saved_presets` | `slay_run_options.py:227/346` | 旅程创建页 |
| Kivy 字体注册 | `slay_zhcn.py:187` | `/fonts` 静态路由 |

- 仍在用、必须逐条对的 Kivy 模块：`slay_home.py`、`slay_display.py`、`slay_console.py`、
  `slay_theme.py`、`slay_command_ui.py`、`slay_room_ui.py`、`slay_event_scene.py`、
  `slay_mission_briefing.py`、`slay_commander_ui.py`、`slay_dehaka_ui.py`、`slay_launcher.py`。
- 不是界面、不进本表的：`slay_catalog_ui.py`（数据管线）、`slay_hotkeys.py` /
  `slay_hotkey_profiles.py`（SC2 热键档生成/切换）、`slay_endless_ui.py`（旧存档适配器，
  `migration-status.md` 已记为不迁移）。

---

## 1. 总表

### 1.1 `slay_home.py` —— 主菜单

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 「开始冒险」 | `slay_home.py:204` | 切到旅程创建页 | `home/index.tsx:37` → `App.tsx:205` `go("setup")` | ✅ |
| 「读取旅程」 | `slay_home.py:205` | `native_load.dispatch('on_release')`，弹 Kivy 存档列表 | `App.tsx:82-107` 打开 `/journeys` 列表 → `load_save`（`server.py:117-131`） | ✅ 已补：主菜单与导航菜单共用同一个存档对话框；空列表给「开始新旅程」 |
| 「更新日志」 | `slay_home.py:206` | 弹 `open_changelog`（折叠版本、默认展开最新） | `App.tsx:206` → 设置页 `ChangelogPanel`（`InfoPanels.tsx:43-108`，行为 1:1：默认展开首条） | ✅ |
| 「语言」 | `slay_home.py:207` | 弹 `open_language`（zhCN/enUS，保存后提示重启） | `App.tsx:206` → `LanguagePanel`（`InfoPanels.tsx:12-31`，含 `set_language`） | ✅ |
| 「制作 / Credits」 | `slay_home.py:208` `manager.slay_credits_callback` | 弹参与方名单（`slay_theme.py:397-431`，13 条） | `home/index.tsx:85-93, 160-164` + `home/Credits.tsx`（入口在 Home 内闭环） | ✅ `screens/home/Credits.tsx`（11 条照抄 `slay_theme.py:398-410`；入口在 Home 内闭环，没动 `App.tsx`） |
| 「设置 / 选项」 | `slay_home.py:209` | `open_settings` | `App.tsx:206` `go("settings")` | ✅ |
| 「Wiki」 | `slay_home.py:210` `open_wiki` | `os.startfile` 打开离线 Wiki；找不到给路径提示 | `App.tsx:207` `window.open("/wiki/index.html")`（`server.py:31` 有 `/wiki` 路由） | ✅ |
| 「退出」 | `slay_home.py:211` | `manager.stop()` | `home/index.tsx:98-102` 发 `close` + `home/index.tsx:165-193` 退出确认面板 | ✅ 既有 `close` 动作（`actions/console.py:4-6`）+ `window.close()` 关 app 窗口；浏览器退化为断开提示 |
| 前言正文 | `slay_home.py:226-236` `manager.slay_briefing_text` | 主菜单右侧「前言」框正文 | `home/index.tsx` 用 `route.prefaceText` + `Rich` 渲染 | ✅ 已补：`session.py` route emit 带 `prefaceText=tr(ap.BRIEFING_TEXT)`，与简报 `briefingText` 同一个常量 |
| 标题图 / 副标题 | `slay_home.py:189-201` | 标题图缺失时退回文字 | `home/index.tsx:76-79` | ✅ |
| 五颗行星 / 星野 / 星尘 / 轨道 / 地球 | `slay_home.py:161-187, 238-273` | GLSL 球体 + 贴图布局 | `home/index.tsx:28-75`（CSS 替身，`parity.md` 允许） | ✅ |
| 悬停高亮 / 指示灯 / 下划线 | `slay_home.py:109-135` | 自绘 hover | `home.css` `:hover` | ✅ |
| 有存档时禁用「开始冒险」 | `slay_theme.py:603` `slay_home_commands['new'].disabled=bool(ctx.slot)` | 防重复开新旅程 | `home/index.tsx:85-101, 143-157`：`/journeys` 有存档、或 route 帧 `stateReady`（本局旅程已载入，ctx.slot 的近似）时 `disabled` | ✅ 已补（「读取旅程」不受影响；route 帧仍没有 slot 字段，用现有端点代替） |
| 菜单项键盘 Enter/Space | `slay_theme.py:39-44` | `CommandButton` 键盘触发 | 原生 `<button>` | ✅ |

### 1.2 `slay_theme.py` —— 外壳、顶栏、导航菜单

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 顶部导航条（菜单按钮 / 运行日志 / 难度设置 / 页面名 / 设置） | `slay_theme.py:558-570` | 非主菜单页顶部条 | `ui/NavBar.tsx`（`App.tsx:240-247` 挂载）：crest 30 / 菜单 88 / 目的地 112×N / 页名（吃剩余）/ 设置 80，高 46 / 间距 10 / 内边距 14；目的地 = 旅程设置 + 当前航线（`App.tsx:167-170`），主菜单页整条不显示 | ⚠️ 仍部分（2026-12-06 晚复核）：结构与尺寸已 1:1；条上仍缺「运行日志」「难度设置」两个链接（菜单里有） |
| 「菜单」按钮 → 导航弹窗 | `slay_theme.py:561, 638-642` | 见下一条 | `ui/NavBar.tsx` 的「菜单」按钮 → `App.tsx:242` 的 `onMenu` → `setMenuOpen(true)`；Esc / `menu_hotkey` 也可开（`App.tsx:193-196`） | ✅ 已补（2026-12-06 晚复核） |
| 导航弹窗整组（主菜单/旅程设置/难度设置/当前航线/运行日志/关闭当前存档/保存旅程/读取存档/启动器设置/简报/关闭） | `slay_theme.py:638-667` | Esc 或热键呼出的全局导航 | `App.tsx:315-330` 的 `<Menu>`：主菜单或关闭当前存档 / 旅程设置 / 难度设置 / 当前航线 / 运行日志 / 保存旅程 / 读取存档 / 启动器设置 / 简报 + 关闭 | ✅ 已补（2026-12-06 复核）：十项控件全接（十一个标签：主菜单与关闭当前存档同一槽位）；无会话时置灰、有会话时首项换「关闭当前存档」（`items` 的 `disabled` 与 `closeRun`），同 `slay_theme.py:642-647` |
| 「关闭当前存档」 | `slay_theme.py:644` `manager.slay_close_run()` | 结束本局回到主菜单 | `App.tsx:111-115` → `server.py:60-65` 软关会话并回主菜单 | ✅ 已补（`close_run` 由后端拦下，Runner 回到 idle） |
| 「保存旅程」 | `slay_theme.py:649-660` | 落盘 + 回读校验 + 按钮文案三态 | `Route.tsx:217-224` → `SaveDialog.tsx:25-28` → `saves.py:13-17`；结果只走 notice | ⚠️ 仍部分：没有落盘回读校验，也没有按钮文案三态 |
| 「读取存档」 | `slay_theme.py:661` `manager.slay_load_run()` | 换存档 | `App.tsx:82-107` 与主菜单共用同一对话框 | ✅ 已补 |
| 「简报」 | `slay_theme.py:663-666` | 任意时刻看战役简介 | `App.tsx:265` 发 `briefing` → `saves.py:20-26` 回 `event_detail` 帧 | ✅ 已补（复用事件详情面板显示简报正文） |
| 屏幕切换淡入（`effects` 开关） | `slay_theme.py:634-636` | 页面 opacity 动画 | `App.css:1-11` 与 `styles/base.css` 没有页面过渡动画 | ⚠️ 仍缺：`effects` 开关只管画布替身，页面切换没有淡入 |
| 页面可达性（`settings_accessible`） | `slay_theme.py:521-524, 598-609` | 有 slot 时禁「旅程设置」等 | `App.tsx:315-330` 的菜单项与 `ui/NavBar.tsx` 的 `disabled`（`!!s.route`）都会置灰 | ⚠️ 仍部分（2026-12-06 复核）：界面入口已拦；`ui/nav.ts` 的 `go()` 与 URL 深链不判断会话，仍可绕过 |
| 按钮音效 / 悬停皮肤 / 禁用态 | `slay_theme.py:168-207, 325-362` | 点击声 + 三态贴图 | `screens/settings/sfx.ts`：点击音 `/assets/sounds/ui_pushbuttonselect.wav`，音量接 `sound` / `volume`，75 ms 去抖（`main.tsx` 副作用 import）；`styles/sc2.css:118-140` 的 `.sc2-btn::before` 四态 9-slice（up / over / down / disabled）+ 底部发光条 | ✅ 已补（2026-12-06 晚复核） |
| 「感谢参与方」入口（旅程创建页右栏上方） | `slay_theme.py:395-432, 449` | 与主菜单同一弹窗 | `screens/setup/index.tsx:371-379` 右栏顶部按钮 → `Sheet` + `home/Credits.tsx`（`:400-404`）；位置同 `slay_theme.py:449` 把按钮放进 guide | ✅ 已补（2026-12-06 复核） |
| 旅程创建页「指挥官简报」栏 | `slay_theme.py:447-466` | 旅程创建页右侧简报 | `screens/setup/index.tsx:377-380` 的「指挥官简报」+ `Rich text={briefing}`；正文取 route 帧 `prefaceText`（`setup/index.tsx:69`） | ✅ 已补（2026-12-06 复核） |

### 1.3 `slay_display.py` —— 启动器设置

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 页签：画面 / 音量 / 快捷键 / **控制台** | `slay_display.py:157-166` | 四页 | `settings/index.tsx:22-29` 七页：画面/音量/快捷键/**控制台**/语言/更新历史/开发者 | ✅ |
| 分辨率下拉 | `slay_display.py:177` | 8 档 | `settings/index.tsx:146-153`（只落盘） | ⚠️ 仍部分：宿主窗口不随设置变（显示模式一条已判 ⛔） |
| 显示模式（窗口/无边框/全屏） | `slay_display.py:178` | 真改 Kivy 窗口 | `settings/index.tsx:141-147`（只落盘） | ⛔ 窗口由 WebView2 宿主决定 |
| 帧率上限 | `slay_display.py:179` | `Config`+`Clock._max_fps` | `settings/index.tsx:161-167`（只落盘） | ⚠️ 仍部分：没有限帧，浏览器刷新率即上限 |
| 界面主题 | `slay_display.py:180` | 三套调色板 | `settings/index.tsx:155-161` + `data-theme` | ✅ |
| **星际2 安装目录**（路径标签 + 「选择星际2安装目录」+ 目录选择器） | `slay_display.py:182-185`、`slay_theme.py:252-283` | 选目录、校验 `Versions`/`SC2_x64.exe`、回报缺 Mod/地图 | `settings/InstallDir.tsx`：只读展示 + 手动输入，后端 `GET/POST /config/install`（`backend/slay_web/installation.py`）校验并原子写 `Config/slay_install.json`；无目录浏览/扫描 | ✅（无目录选择器；缺 Mod/地图回报未做） |
| 界面动画开关 | `slay_display.py:186-188` | `effects` | `settings/index.tsx:162-167` | ✅（落盘） |
| 界面音效开关 | `slay_display.py:186-188` | `sound` | `settings/index.tsx:187-192` → `screens/settings/sfx.ts` 的 `volume`（关掉即 0） | ✅ 已补（2026-12-06 晚复核） |
| 界面音量滑杆 | `slay_display.py:189-190` | 0–100 | `settings/index.tsx:193-202` → `sfx.ts` 的 Gain 值（`volume/100`） | ✅ 已补（2026-12-06 晚复核） |
| 背景音乐音量 + 战场音乐说明 | `slay_display.py:191-194` | 0–100 + 提示 | `settings/index.tsx:203-216` → 滑杆即 `session/useBgm.ts` 的播放音量 | ✅ |
| BGM 播放/暂停（游戏运行时静音） | `slay_display.py:41-75` | `refresh_music`/`attach_music` | `session/useBgm.ts`（`/theme/<theme>.mp3`，`server.py:32` 的静态路由） | ⚠️ 部分：播放/循环/音量/自动播放策略已接；「游戏运行时暂停」等 launch 帧 |
| 四个热键捕获按钮（菜单/背包/商店/控制台） | `slay_display.py:196-215` | 捕获、去重、Esc 特例 | `settings/index.tsx:206-215` + `types.ts:125-139` | ✅（UI 层） |
| 「打开命令帮助」 | `slay_display.py:217-219` | 控制台页签按钮 | `settings/index.tsx` 控制台页 → 复用 `console/HelpDialog.tsx` | ✅ |
| 「开启控制台」 | `slay_display.py:220-223` | 关弹窗并切到控制台 | `settings/index.tsx` 控制台页 → 发 F10（`App.tsx:63-72` 的开关；设置是页面不是弹窗，所以不关页） | ✅ |
| 应用 / 取消 + **15 秒保留确认** | `slay_display.py:235-263` | 改分辨率后倒计时回滚 | `settings/index.tsx:51-121, 334-368`：draft/applied 双态 + 底部「应用／取消」+ 确认层 | ✅ 已补：改动只落草稿（主题即时预览），应用才 `save()`；分辨率/显示模式变化时 15 秒确认，超时或「恢复」回滚（与 :235-263 同流程） |
| 无边框时禁用分辨率 | `slay_display.py:224-225` | —— | `settings/index.tsx:137` | ✅ |
| 底部说明（仅影响启动器） | `slay_display.py:226-227` | —— | `settings/index.tsx:242-244` | ✅ |
| DPI / 窗口尺寸引导 | `slay_display.py:81-106` | Kivy 启动参数 | —— | ⛔ 宿主 |

### 1.4 `slay_console.py` —— 控制台与命令帮助

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 控制台面板（标题/日志/输入） | `slay_console.py:106-121` | 运行日志页签 | `screens/console/index.tsx:19-64` | ✅ |
| 「命令帮助」按钮 | `slay_console.py:117-118` | 开帮助 | `console/index.tsx:42` | ✅ |
| 帮助弹窗（尺寸/搜索/关闭） | `slay_console.py:70-94` | `min(1000,90%)×min(720,90%)` | `console/HelpDialog.tsx:14-54` | ✅ |
| 帮助过滤（按空行切块整块匹配） | `slay_console.py:87-91` | 不区分大小写 | `console/help.ts:46-51` | ✅ |
| 28 条命令说明 | `slay_console.py:13-42` `HELP_ZH` | 文案源 | `console/help.ts:12-41`（28/28 逐条对齐） | ✅ |
| **参数签名**（`<必填>` / `[可选]`，由 `inspect.signature` 生成） | `slay_console.py:49-67` | 每条命令显示参数表 | `help.ts:1-7` 明写「先只显示命令名」 | ✅ 后端 console 帧的 `commands`（`actions/console.py` 现取签名） |
| 运行时命令表（遍历 `self.commands`，随模块注册变化） | `slay_console.py:56` | 帮助永远等于真实命令集 | `help.ts` 静态 28 条 | ✅ 名字与顺序随帧；静态 28 条只作无帧时的兜底 |
| 键名归一 `key_name` | `slay_console.py:97-103` | 热键捕获 | `settings/types.ts:125-139` | ✅ |
| F10 切换 + 有弹窗时不响应 | `slay_console.py:124-133` | —— | `App.tsx:63-72`（`panelOpen` 时 return） | ✅ |
| 切换后聚焦输入框 | `slay_console.py:130` | `textinput.focus=True` | `console/index.tsx:82` 的 `Field` 带 `autoFocus` | ✅ 已补（2026-12-06 晚复核） |
| 记住上一页、关闭时返回 | `slay_console.py:122-129` | —— | `console/index.tsx:19-66`（底部抽屉，页面不变） | ⚠️ 仍缺：没有「打开前的页」可回 |
| 输入框 hint 文案 | `slay_console.py:121` | —— | `i18n` `console.inputPlaceholder` | ✅ |

### 1.5 `slay_command_ui.py` —— 星图（build_chart / decorate_node / mission_callback）

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 节点（星球/光环/轨道环/高危弧/勾叉/名称牌/状态） | `slay_command_ui.py:848-940` | 205×165 卡片 | `route/RouteNode.tsx:85-121` | ✅ |
| 节点 tooltip（markup，多行） | `slay_command_ui.py:863,867,871,873,874,878,880` | 事件记录/馈赠提示/随机事件整句/战斗未收集清单 | `route/RouteNode.tsx:64-83, 98` 原生 `title` | ✅ 已换成 markup tooltip（`route/Tip.tsx`）；事件房正文用 route 帧的 `event_record`（`slay_events.record_text`）；战斗节点按 `mission_tooltip_section`（`worlds/sc2/slay_the_starcraft.py:11497-11593`）补齐 State / Layer / 胜利奖励 / 凯瑞甘 / 亚顿之矛 / 突变 / 祝福 / 未收集清单（`route_view.battle_tooltip`），奖励名带 `item_reward_markup` 颜色并由 `Rich` 渲染 |
| 点击战斗节点 → 简报 | `slay_command_ui.py:1629-1665` → `slay_mission_briefing.open_briefing` | 左键开简报 | `RouteNode.tsx:100` 发 `select` → 后端 `battle.py:152-153` 转 inspect → briefing 帧 → `Briefing.tsx` | ✅ |
| **右键战斗节点 → 跳过简报直接启动** | `slay_command_ui.py:1648,1660-1665` `last_touch.button!='right'` | 快捷启动 | 无 | ✅ `RouteNode.tsx` 的 onContextMenu 发 launch（带 `windowed`，battle.py:160 因此不再回简报） |
| 点击 gift / merchant → 房间 | `slay_command_ui.py:1651-1653` | `open_room`（已退役） | 后端 `launch` 帧（gift_scene / shop 帧） | ✅ |
| 点击 chest → 宝箱弹窗 | `slay_command_ui.py:171-176, 1652` | 三选一 + 重抽 | choices 帧 `supply_cache.cards` → `Choices.tsx` | ✅ |
| 锁定/隐藏节点 → 「航线状态」弹窗 | `slay_command_ui.py:1396-1425`，触发 `1651-1655` | 说清为什么不能进 | `route/RouteNode.tsx:226-247`（`blocked` 时 `tip.show` 弹「航线状态」，不发动作） | ✅ 锁定 / 迷雾节点都用 `aria-disabled`：hover 出 tooltip，点击弹「航线状态」原因且不发动作。文案按 route 帧 `status`（`node_status` 原值）走 :1416-1417（future/loading）/ :1418-1419（其余状态），completed/abandoned 见 :1404-1407；迷雾门用 route 帧 `hidden`（`slay_expedition.hidden` :991-1001 → Kivy :1641-1642）。先知视野的 `preview` 仍可只读查看 |
| 冒险完成总结弹窗 | `slay_command_ui.py:1610-1627` `expedition.summary` | 一局结束的战绩 | `screens/home/AdventureSummary.tsx`（挂载 `App.tsx:283-284`）：正文 = route 帧 `summary`，面板只按 `runName` 去重 | ✅ 已补（2026-12-06）：`summary` 就是 `slay_expedition.summary(s, ctx)`（`slay_expedition.py:1004-1015`）的原文 —— 累计军费、六种房间计数、三项获得品全在里面；发帧条件由后端按 Kivy 同一组事实判（`slay_command_ui.py:1619` → `session.py` 的 route emit）。证据 `web/tests/test_summary_l2.py`、`dev/shots/summary.png` |
| 启动中「正在启动游戏：<关卡>」遮罩 | `slay_command_ui.py:1501-1516` | 启动阶段文案 | `screens/home/LaunchOverlay.tsx` + `session/store.ts:91-97` 的 `launch` 字段（挂载 `App.tsx:283-284`） | ⚠️ 仍部分（2026-12-06 收起帧已补）：route 帧加 `launching`（`session.py` 的 `launching()`：任务还活着且本关 bot 尚未 `setup_done`；Kivy 的 `manager.launching` 是同一条件 —— `worlds/sc2/client_gui.py:153/:1695` 置位、`slay_command_ui.py:1479-1488` 的 `finish_launching` 看门狗与 `slay_launch.py:380` 的 finally 清掉；状态翻转时由 `watch_victories` 补发 route 帧），遮罩从 `launch.accepted` 挂到某帧 `launching===false`（`screens/home/LaunchOverlay.tsx`）。仍缺：关卡名（launch 帧不带）与 `ctx.slay_launch_stage` 阶段行。证据 `web/tests/polish_cdp.py`、`dev/shots/polish-launch.png` |
| 图例条（模式/星区/层 + 可选/已完成/高危） | `slay_command_ui.py:1010-1017` | —— | `Route.tsx:147-155` | ✅ |
| 「事件效果」按钮 | `slay_command_ui.py:1026-1027` → `slay_events.open_effects`（已删） | 开事件效果历史 | `Route.tsx:185` 发 `effects`；`App.tsx:254-256` + `ui/Effects.tsx` 渲染；`store.ts:73-77` 收行 | ✅ 已补 |
| 缩放滑杆 + 百分比 | `slay_command_ui.py:1035-1043` | 0.05–1.5 | `Route.tsx:157-169`：`<input type="range">` 208 + 百分比 62 + 适应窗口 104，范围 0.05–1.5；滚轮缩放同 `:1107-1120` | ✅ 已补（2026-12-06 晚复核） |
| 「适应窗口」 | `slay_command_ui.py:1044` | —— | `Route.tsx:194` `fit()` | ✅ |
| 无尽历史「较早航线/较新航线 + x/y」 | `slay_command_ui.py:1045-1060` | 24 节点/页 | `Route.tsx:196-202` | ✅ |
| 星区（act）页签 | `slay_command_ui.py:1151-1166` 区域分页 | 切 act | `Route.tsx:131-145` `sector` | ✅ |
| 航线连线 draw_edges | `slay_command_ui.py:1252-1304` | 贝塞尔 + 出入短干 | `route/routeLayout.ts` + `Route.tsx:214-224` | ✅ |
| 层标「第 N 层」 | `slay_command_ui.py:1101-1107`（仅无尽） | —— | `Route.tsx:228-232`（两种模式都画） | ✅ |
| HUD 军费/物资/遗物/计数 | `slay_adventure_gear.attach_route_hud`（已删） | —— | `route/RouteHud.tsx:12-65` | ✅ |
| 顶部**旅程名**（run name / 冒险 id） | `slay_command_ui.py:1583-1594`、`worlds/sc2/client_gui.py:225` | 标题栏显示存档名 | `route/RouteHud.tsx` 的 `.route-hud__run` | ✅ route 帧 `runName`（manifest 的 save_name，`slay_launcher.py:1682`） |
| 顶部 INVENTORY / SHOP 按钮 | `worlds/sc2/client_gui.py:231-235`；可用性 `slay_command_ui.py:1570-1576` | 冒险模式未开商店时隐藏 | `Route.tsx:192-203` 按 `panels.ts:17-33` 禁用；`App.tsx:155-156` 的热键仍无门槛 | ⚠️ 仍部分：按钮已带门槛，F2/F3 未合并 |
| 顶部「原始进化腔」按钮（德哈卡） | `slay_command_ui.py:1435-1462` | 直接开进化腔 | `Route.tsx:207-216`（`primalEntry`/`primalHint`，仅德哈卡旅程） | ✅ 已补（点开进设施页，由 `PrimalPanels` 发 `primal_open`） |
| 商店缓存预热/失效 | `slay_command_ui.py:1689-1710` | 打开商店前预读 | 无（每次开面板等帧） | ⛔ 性能优化，非功能 |

### 1.6 `slay_command_ui.py` —— 商店 / 仓库（CardConsole）

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 面板外壳 + 标题（星际尖塔商店/背包；冒险模式「商店」） | `slay_command_ui.py:327-339` | —— | `shop/index.tsx:166-171`、`inventory/index.tsx:50-55` | ✅ |
| 冒险模式商店房间图标 | `slay_command_ui.py:332-335` | 38px 小贩图标 | `shop/index.tsx:227-233`：`adventure` 时标题左侧 38px `Icon`（`btn-tips-mercenary.png`，即 `slay_room_ui.ROOMS['merchant'][2]`） | ✅ 已补 |
| 军费标签 | `slay_command_ui.py:336` | `军费：N` | `shop/index.tsx:170` | ✅ |
| **卡牌 / 列表视图切换** | `slay_command_ui.py:337, 480-486`；页大小 8 / 16（`:326`） | 列表 36 条/页 + 分类分组总览 `render_overview` `:619-658` | 商店：`shop/index.tsx:124-146, 227-236, 264-300`（视图按钮、列表 36 条/页、按分类分组、列表态撤分类页签与检视栏）；仓库：`inventory/index.tsx:43` 仍固定 `PAGE = 8`，没有 `view_button`（`slay_command_ui.py:337`），列表态的 16 条/页（`:326`）无处切 | ⚠️ 仍部分（2026-12-06 晚复核）：商店已补（分组按分类单列，不是 Kivy 的按种族分列；服务区在列表态保留）；仓库缺视图切换（检视栏本轮已补） |
| 搜索框（名称或效果） | `slay_command_ui.py:341, 388-396` | 命中名称/描述/规范名 | `shop/index.tsx:173-177`、`inventory/index.tsx:68` | ✅ |
| 分类侧栏（含计数、高亮） | `slay_command_ui.py:346-353, 600-601` | —— | 商店：`shop/index.tsx:182-188`（Tabs + count）；仓库：`inventory/index.tsx` 的 `inv__body` 只有网格 + 检视栏，没有 170px 侧栏（`slay_command_ui.py:346` 的 `width=dp(170)`）与分类计数 | ⚠️ 仍部分（2026-12-06 晚复核）：商店有；仓库缺 |
| 分类标题 / 页码 / 上一页 / 下一页 | `slay_command_ui.py:355, 360-363` | —— | `shop/index.tsx:191, 246`；`inventory:104` | ✅ |
| 右侧检视栏（图标/标题/描述/品质行/相关科技/操作） | `slay_command_ui.py:365-374, 494-514` | —— | 商店：`shop/index.tsx:267-301`（品质行仍无）；仓库：`inventory/index.tsx:227-256` 的 `inv__side`（`inv__inspect`，240px / 内边距 14 / 间距 10；标题 48、正文下限 100、相关科技 46px 格、动作行）；品质行仍未渲染（`quality_line` 需后端字段，`app/shop.py:170` 只发 description） | ⚠️ 仍部分（2026-12-06 晚复核）：仓库整栏已补；品质行仍缺 |
| 底部「返回航线」 | `slay_command_ui.py:378` | 关面板 | `Sheet` 关闭 | ✅ |
| 卡片：品质色 / 「限时折扣」 / 价格划线 | `slay_command_ui.py:233-317` | —— | `shop/index.tsx:70-76, 196-241` | ✅ |
| 卡片：持有 ×N / 等级：N / 来源：xxx | `slay_command_ui.py:219-230` | 背包卡信息 | `inventory/index.tsx:98-104` 显示帧里的 `holding` / `origin` | ✅ 已补（2026-12-06）：`actions/inventory.py` 的 `snapshot()` 直接调 `shop.py` 的 `holding_text` / `origin_text`（同一份函数），`inventory.py` 的行只加 `canonical`；证据 `web/tests/test_fields_l2.py` 的 `InventoryHoldingText` 与 `web/tests/gear_hud_cdp.py` |
| 购买（普通/服务） | `slay_command_ui.py:398-400, 1711-1740` | token 报价 | `shop/index.tsx:226-239, 295-301` | ✅ |
| **移除单位**（`shop::remove_unit` 卡片 → 弹窗） | `slay_command_ui.py:399, 661-699` | 逐个兵种列价、按 `spending_power` 禁用、总费用行 | `shop/index.tsx:568-600`：标题「军费：N · 移除费用 M」+ 逐兵种按钮，`credits < removeCost` 时禁用；入口在侧栏的「移除与丢弃」段 | ✅ 已补（2026-12-06 晚复核）：总费用行与禁用都有；Kivy 用 `spending_power`，这里用 `credits`（同一门槛） |
| **出售视图（原价 50%）** | `slay_command_ui.py:703-709, 780, 398-420, 749-763` | `open_console(..., sale=True)` 半价回收 | 无 | ⛔ Kivy 入口已删（`slay_expedition.py:1146 open_sale` 退役；`slay_adventure_shop.py:142 footer()` 空实现），后端 `sell()`/`sellable()` 无可达触发点 |
| 科技锁定/解锁（`lock_tech`） | `slay_command_ui.py:421-423` → `shop.py:227-249` | 保留栏 | `shop/index.tsx:216-225` | ✅ |
| 消耗品：立即使用 / 为下关准备 / 丢弃 | `slay_command_ui.py:516-545`；`slay_consumable_ui.py:11-26` | 分 combat/普通、丢弃 1 份 | `inventory/index.tsx:117-140` 按帧里的 `action` 分流：`use` →「使用」、`arm` →「为下一战准备」、`discard` →「丢弃」 | ⚠️ 仍部分（2026-12-06 晚复核）：「为下一战准备」已补；combat 单独文案仍与普通共用 |
| 临时禁用 / 下关恢复（科技、遗物） | `slay_command_ui.py:549-555`；`slay_room_ui.py:227-228` | `toggle_disabled` | `inventory/index.tsx:117-124` 的 `action==="toggle"`：`disabled` →「下关恢复启用」/ 否则「临时禁用（下关生效）」→ `use_material`；`actions/inventory.py:7` → `inventory.py:100-108` 的 `toggle_disabled` | ✅ 已补（2026-12-06 晚复核） |
| 分解（德哈卡，1 器官 + 20% 基因） | `slay_command_ui.py:546-548, 558-584` | 确认弹窗 | `screens/inventory/index.tsx`（卡片「分解」→ 确认框照 :565 的两段文案）+ 后端 `actions/inventory.py` 的 `salvage`：行上的 `salvage` 标记来自 `slay_dehaka_genetics.salvage_choices`，`genetics.salvage` 的 `text` 原样走 notice | ✅ 已补（2026-12-06）：证据 `web/tests/test_salvage_practice.py`、`web/tests/final_cdp.py` |
| 单位卡「Technology」→ 相关科技弹窗 | `slay_command_ui.py:92-169` | 46px 图标网格 + tooltip | 无 | ✅ 检视栏按 related[] 渲染图标 + tooltip（`shop/index.tsx`）；点词条发 `event_detail`，字段由 `shop.py:110-113` 的 `display_related_tech` 发出 |
| 仓库「待领取物资」入口 | `slay_battle_supplies.open_stored`（已删） | —— | `inventory/index.tsx:45-65`（stored 按钮） | ✅ |

### 1.7 `slay_room_ui.py`

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 事件窗口 `event_shell`（头/状态/插画/正文/页脚） | `slay_room_ui.py:55-82` | 670×820 上限 | `Choices.tsx:62-105` | ✅ |
| 选项行 `event_option`（图标/标题/徽章/描述/可用性） | `slay_room_ui.py:84-97` | —— | `Choices.tsx:80-96` | ✅ |
| CRT 扫描线 `display_filter` | `slay_room_ui.py:22-53` | 4px 横纹 + 亮带 | `Choices.tsx:75` + story.css 动画 | ✅ |
| 奖励卡 `reward_card`（徽章/计数/相关科技） | `slay_room_ui.py:123-150` | —— | `Supplies.tsx:73` 有徽章；无计数徽章与相关科技 | ⚠️ 仍部分：计数徽章与相关科技仍缺 |
| **装备档案 `gear_collection`**（永久遗物 / 已准备物资，全/普通/单位/初始筛选） | `slay_room_ui.py:238-266` | 浏览全部遗物与物资 | `screens/inventory/GearArchive.tsx`（仓库页「装备档案」按钮）：四个槽位页签 + 遗物的四档筛选 + 卡片计数徽章；数据是 inventory 帧的 `archive`（`actions/inventory.py` 的 `archive()`） | ✅ 已补（2026-12-06） |
| **遗物/消耗品详情 `gear_details`**（品质色/计数徽章/使用/禁用/丢弃） | `slay_room_ui.py:192-236` | —— | `screens/inventory/GearArchive.tsx` 的详情层：76 图标 + 计数徽章 + 品质色标题 + 正文 + 准备/禁用恢复/丢弃；`RouteHud.tsx:20-27` 的 tooltip 不变 | ✅ 已补（2026-12-06） |
| 遗物计数徽章 | `slay_room_ui.py:152-163` | 右下角 N | `RouteHud.tsx:58` | ✅ |

### 1.8 `slay_event_scene.py`

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 事件场景 `open_scene`（背景图/两栏/叙事/选项/页脚） | `slay_event_scene.py:240-356` | 1740 宽上限 | `Choices.tsx:62-105` | ✅ |
| 选项可用性原因（红字） | `web/backend/slay_web/actions/events.py:8-20` | —— | `Choices.tsx:94` + 后端字段 | ✅ |
| 键盘 1/2/3 选、Esc 关 | `slay_event_scene.py:327-336` | —— | `Choices.tsx:36-50` | ✅ |
| 结论页「继续航行」 | `slay_event_scene.py:308` | —— | `Choices.tsx:99-101` | ✅ |
| **[ref=...] 可点链接**（`link`/`_item_link`，正文与选项描述里） | `slay_event_scene.py:22-27`、根 `event_copy.py:9-16`，后端 `actions/battle.py:207,239,252` 已把 `[ref=item:…]` 写进 description | 点名称 → 物品详情 | `story/parts.tsx:45-121` 解析 `[ref=]` 并发送 `event_detail` | ✅ 已补（正文与选项描述都走 `Rich`） |
| **`open_link` 物品详情弹窗**（描述 + 关联科技网格 + 消耗品丢弃） | `slay_event_scene.py:179-234` | `item:<key>` → 弹窗 | `screens/story/EventDetail.tsx`（`App.tsx:303` 挂载）：76px 图标 + 品质色标题 + 描述 + 46px 相关科技网格（未拥有去色）+ 关闭 | ⚠️ 仍部分（2026-12-06 晚复核）：相关科技网格已补；消耗品丢弃入口仍无（Kivy `:216-234` 带） |
| Kivy 标记（[b][u][color][ref]）整体渲染 | Kivy Label markup | —— | `parts.tsx:45-81`：`[ref]/[color]/[u]/[b]/[shake]` 都吃掉标记，并还原 `&bl;/&br;/&amp;` | ⚠️ 仅 `[b]` 不加粗（`parts.tsx:77`）；`[u]`/颜色/链接已 1:1 |


### 1.9 `slay_mission_briefing.py` —— 任务简报

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 简报弹窗（页头/双栏/星球/分隔线/页脚） | `slay_mission_briefing.py:166-215` | min(1320,96%)×min(900,94%) | `story/Briefing.tsx:86-152` | ✅ |
| 页签：任务情报 / 遗物与物资 / 事件效果 / 检查点奖励 | `slay_mission_briefing.py:336-339` | 四页 | `Briefing.tsx:31-36, 122-132` | ✅ |
| 情报页：本关因子 + 本关祝福（含严重度） | `slay_mission_briefing.py:298-303` | —— | `Briefing.tsx:156-192` | ✅ |
| 遗物与物资页 | `slay_mission_briefing.py:306-312` | 分 relic/potion | `Briefing.tsx`（帧里的 `kind` 分两组，状态与数量都显示） | ✅ |
| 事件效果页（剩余战斗数 / 持续生效） | `slay_mission_briefing.py:314-321` | —— | `Briefing.tsx:219-235` | ✅ |
| 检查点页（主要/次要/精通三组） | `slay_mission_briefing.py:323-328` | —— | `Briefing.tsx:237-259` | ✅ |
| 军费拆解（基础 / 严重度 / 其他） | `slay_mission_briefing.py:251-255` | —— | `Briefing.tsx:64-71` | ✅ |
| 难度、种族、关卡类型、层数 | `slay_mission_briefing.py:231-246` | —— | `Briefing.tsx:96-112` | ✅ |
| 旋转星球缩略图 | `slay_mission_briefing.py:96-165` | GLSL 球体 | `Briefing.tsx:100` `Planet` + `route/planets.ts` | ⚠️ 仍部分：贴图真、球面是 CSS（无 GLSL 旋转） |
| 「返回航线」/「开始任务」 | `slay_mission_briefing.py:340,362` | —— | `Briefing.tsx:137,143` | ✅ |
| **「跳过战斗」** | Kivy 简报里**没有**这个按钮（`session.py:169` 只发 `canSkip`，Kivy 侧未消费） | 开发者跳关 | `Briefing.tsx:138-140` 发 `skip_battle` | ➕ React 超前（按 `battle.py:27-76` 实现） |
| 启动被拒时留在简报 | `slay_mission_briefing.py:342-350` | 等 `launch` 回调才关 | `Briefing.tsx:73-79` + `session/store.ts` 的 `launch` case（`accepted!==true` 只清遮罩） | ✅ 已补（2026-12-06） |
| **「练习模式」（Web 新增入口）** | Kivy 侧**没有**练习入口：整仓只有 `slay_free_select.play_copy:24-49` 会带 `--developer-play` 起子进程（还要求开发者「自由选关」`:85-86`），`session.py:379` 认的就是这个参数 | 让 `session.py:100-102` 的 practice 分支变成可走路径 | `screens/story/Briefing.tsx` 页脚「练习模式」→ `{action:"practice",mission}` → `actions/practice.py`：抄三件 run 文件 + 写 `practice.json`（`play_local` 读的五个键）+ 子会话 `entry.py <temp> --developer-play` | ➕ React 超前（Kivy 无入口）；证据 `web/tests/practice_probe.py`（L3）、`web/tests/final_cdp.py`（L1） |

### 1.10 `slay_commander_ui.py` —— 指挥官模式

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 「指挥官模式」开关（折在旅程创建页） | `slay_commander_ui.py:6-38` | 开启后隐藏种族面板 | `setup/index.tsx:146-152` | ✅ |
| **独立指挥官选择页**（全屏：头像/背景/六头像/详情栏/确认） | `slay_commander_ui.py:40-294` | 选人 → 确认开始 | `screens/setup/CommanderScreen.tsx`（`?screen=commander`，`App.tsx:353` 路由；入口在旅程创建页底栏「下一步 · 选择指挥官」）：存档名/种子/玩家 → 六头像行 → 名字 + 三个页签 → 整屏立绘/背景 → 底栏开始；旅程创建页仍保留指挥官卡片行 | ✅ 已补（2026-12-06 复核）：身份数据走 `GET /commanders`（`server.py` → `actions/facility.py` 的 `commander_roster()`），页签数据是 `setup/commanderData.ts` 里 `commander_detail()` 的快照 |
| 详情：种族 / 初始兵种（德哈卡为军团） | `slay_commander_ui.py:213-235` | —— | `facility/index.tsx:61-65` + `facility/parts.tsx:27-35` 显示种族与初始兵种/军团；选择页卡片显示种族（图标+名称）与「初始兵种 X，初始遗物 Y」一句说明 | ✅ 已补（2026-12-06）：一句说明由 `commander_roster()` 拼；游戏数据没有逐指挥官的介绍文案 |
| 详情：初始遗物（独特 · 指挥官遗物） | `slay_commander_ui.py:236-243` | 图标 + 名称 + 说明 | `screens/facility/CommanderPanel.tsx` 的「初始遗物」块：catalog_entry 的图标/名称/说明 + `quality_line` 的「独特 · 指挥官遗物」 | ✅ 已补：帧字段 `facility.detail.startingRelic`（`actions/facility.py` 的 `commander_detail()`） |
| 详情：禁用军需品清单 | `slay_commander_ui.py:244-249` | 46px 图标网格 | `CommanderPanel.tsx` 的 46px 图标网格 + hover tooltip；清单来自 `forbidden_items`（凯瑞甘为空，照 :245 的例外） | ✅ 已补：`detail.forbidden` |
| 详情：特色军需品（单位/科技分组 + 计数） | `slay_commander_ui.py:250-261` | —— | `CommanderPanel.tsx` 两组：「单位与建筑 N」「科技 N」各一片图标网格；总数=units+technology（照 :251-252） | ✅ 已补：`detail.supplies`（`supply_groups`） |
| 详情：特色消耗品 | `slay_commander_ui.py:261-264` | —— | `CommanderPanel.tsx` 的「特色消耗品 N」图标网格 | ✅ 已补：`detail.consumables` |
| 军需品图标 hover tooltip（名称+说明） | `slay_commander_ui.py:149-186` | `ServerToolTip` | 无 | ✅ 设施屏报价行图标走 `route/Tip.tsx`（`facility/parts.tsx` 的 Quote） |
| 初始单位 `[ref=starting-unit]` 链接 → 单位详情 | `slay_commander_ui.py:228-229, 266-268` | \`open_link\` | `CommanderPanel.tsx` 的 `Rich` 正文 `[ref=starting-unit][u]名称[/u][/ref]`；`story/parts.tsx` 的 `onRef` 把键映到 `item:<unit>`，与 `[ref=item:…]` 同一条 event_detail 通道 | ✅ 已补（2026-12-06） |
| 指挥官头像/背景贴图 | `slay_commander_ui.py:68-69, 100, 207-208` | `ASSETS/commanders/*` | `CommanderPanel.tsx` 的头图：`/assets/commanders/<cid>.png` 立绘 + `background_<档>.png` 背景 + `race_<race>.png` 三种族图标（`/assets` 路由 `server.py:28-34`） | ✅ 已补：`detail.portrait/background/raceIcons`（帧里发 slay_assets 相对路径） |
| 确认 · 开始旅程 / 返回设置 | `slay_commander_ui.py:130-133` | —— | `setup/index.tsx` 页脚：提交按钮即「确认 · 开始旅程」（与既有提交合并）+ 重置 | ✅ 已补（2026-12-06）：「返回设置」不适用 —— 本页就是设置页 |

### 1.11 `slay_dehaka_ui.py` —— 原始进化腔

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 3D 场景 | `slay_dehaka_ui.py:135-176` + `slay_dehaka_renderer.py` | 自绘/嵌窗 | `facility/PrimalChamber.tsx:229-247` iframe `/stage/primal/scene.html` | ✅ |
| 六类槽位网格（48 高 / 62 宽） | `slay_dehaka_ui.py:844-965` | 器官/基因 | `PrimalChamber.tsx:637-661` + `facility.css:102-104`（3 列、行高 48、标题条 12） | ✅ 已补（列宽自适应，不是 Kivy 的固定 62） |
| **拖拽换槽 / 拖入装配** | `slay_dehaka_ui.py:89-134, 506-560` | 触摸拖放 + 高亮 | `PrimalChamber.tsx:389-403`（点击装配/卸下）+ `:435-456`（`dropOn` 拖放） | ✅ 背包→槽位 `op=organ`、槽位→槽位 `op=swap`、不兼容只报原因；CDP：`web/tests/primal_interact_e2e.py` |
| **右键清槽** | `slay_dehaka_ui.py:492-497, 807-813` | 清空槽位 | 无 | ✅ 右键槽位发 `op=organ` 不带 module（卸下归还）；CDP 同上 |
| **DNA 片段拖放**（`pick_dna`/`drag_dna_band`） | `slay_dehaka_ui.py:498-505, 699-706` | 基因带拖入 | `PrimalChamber.tsx:405-500` 列表拖拽；`Theme/Commanders/primal/scene.js:381-386` 3D 带 pick，`PrimalChamber.tsx:371-380` 收 move | ✅ 已补（3D 链段可点选与重排，scene.js 发 pick/move；列表侧仍可拖） |
| 基因分页 / 表达切换（显性↔隐性） / 移除 | `slay_dehaka_ui.py:661-693` | 逐条操作 | `PrimalChamber.tsx:716-784`（分页 / 表达按钮 / 卸下） | ✅ 一页 12 条（:168）上下页、`op=expression`、`op=remove`（按钮 + 右键）；CDP 同上（>12 条的分页没有真帧可验） |
| 模块详情弹窗（费用/兼容槽/说明） | `slay_dehaka_ui.py:561-624` | —— | `PrimalChamber.tsx:272-289`（tooltip：费用/库存/兼容性） | ⚠️ 仍部分：没有独立详情面板，也没有「可装哪些槽」清单 |
| 单位选择 / 类别筛选（器官 vs 基因） | `slay_dehaka_ui.py:633-660` | —— | `PrimalChamber.tsx:596-604` 单位下拉 + `:624-636` 器官分层 + 器官/基因分栏 | ✅ 已补（没有 organ/gene 页签，靠版面分栏） |
| 3D 分层 / 动画循环 | `slay_dehaka_ui.py:694-698, 822-843` | 视图层切换 | `PrimalChamber.tsx:624-636` 分层（`:321-337` 随 scene 状态发给 3D）+ `:580-590` 动画/阶段按钮 | ✅ 已补：层筛 3D 地标（`scene.js:240`）、`cycle_clip`/`cycle_stage`（`scene.js:116-128`）都接上 |
| 槽位/模块 tooltip | `slay_dehaka_ui.py:386-421` | 内容自适应 | 无 | ✅ 槽位与库存模块各一张（`PrimalChamber.tsx` 的 slotTip/moduleTip） |
| 确认（保存）/ 取消（丢弃） | `slay_dehaka_ui.py:966-996` | —— | `PrimalChamber.tsx:252-254` | ✅ |
| 未保存提示 | `slay_dehaka_ui.py:176, 844` | `dirty` | `PrimalChamber.tsx:255` | ✅ |

### 1.12 `slay_launcher.py` —— 旅程创建（Setup）

| 条目 | Kivy 位置 | 它的作用 | React 位置 | 判定 |
|---|---|---|---|---|
| 游戏模式（标准/无尽/冒险） | `slay_launcher.py:1311-1345` | Spinner | `setup/index.tsx:104-118` | ✅ |
| 可用种族（至少留一个） | `slay_launcher.py:1372-1389` | 三个复选 | `setup/index.tsx:233-248` | ✅ |
| **固定三族工人祝福**（`multi_class`） | `slay_launcher.py:1396-1400` | 每关额外 SCV/工蜂/探机 | `setup/index.tsx`「额外设置」开关 → `generate.py` 收 `always_multi_class`（别名 `multi_class`）→ `run.json.always_multi_class` | ✅ 已补（带指挥官时生成端强制关，`slay_launcher.py:421`） |
| **战争迷雾**（`fog_of_war`，冒险默认开、无尽隐藏） | `slay_launcher.py:1402-1414` | 只显示后两层 | `setup/index.tsx`「额外设置」开关（切冒险默认开、无尽不显示）→ `generate.py` 收 `fog_of_war` → `run.json.fog_of_war` | ✅ 已补 |
| 玩家名称 / 存档名称 | `slay_launcher.py:1249-1253` | 两个输入框 | `setup/index.tsx:122-127` | ✅ |
| **「随机命名」按钮** | `slay_launcher.py:1254-1263` | \`slay_run_names.random_name\` | `setup/index.tsx` 存档名称旁的「随机命名」→ `setup/names.ts`（池子是 `slay_run_names.json` 的副本，`web/tests/test_setup_options.py` 比对） | ✅ 已补（本地取池即可，不必新增 action） |
| 难度 / 祝福倍率 / 胜利军费 / 初始军费 / 因子倍率 / 物品军费 | `slay_launcher.py:1471-1489` | 六项数值 | `setup/index.tsx:150-156` | ✅ |
| **游戏速度**（`game_speed`） | `slay_launcher.py:1341-1345` | 六档 | `setup/index.tsx`「额外设置」下拉 → `generate.py` 收 `game_speed` → `run.json.game_speed` | ✅ 已补 |
| 种子 | `slay_launcher.py:1489` | 留空随机 | `setup/index.tsx:128-133` | ✅ |
| **扩展商店栏位 / 开局带亚顿之矛 / 开局带凯瑞甘** | `slay_launcher.py:1490-1496` | 三项 | `setup/index.tsx`「额外设置」下拉/开关 → `generate.py` 收 `extra_shop_slots` / `start_with_spear` / `start_with_kerrigan` → `run.json` 同名字段 | ✅ 已补（带指挥官时后两项由 `slay_launcher.py:421` 强制关） |
| 五档预设（含徽章贴图） | `slay_run_options.py:12-18` + `PresetPanel` | —— | `setup/PresetPanel.tsx` + `types.ts:57-72` | ✅ |
| Generate Run / Reset to Default | `slay_launcher.py:1495-1499` | —— | `setup/index.tsx:275-284`（提交/重置） | ✅ |
| **创建/读档的在途阻断**（`set_busy`） | `slay_launcher.py:1519-1565`（`set_busy(True,'正在准备旅程…')` 在 `:1664`） | 置忙时禁用生成/读档/重置、种族/指挥官与全部数值输入等控件，并弹 `auto_dismiss=False` 的「正在准备旅程」模态框，完成或失败才 `set_busy(False)` | `screens/setup/BusyModal.tsx`（`App.tsx:340` 挂载）+ `App.tsx` 的 `busy`：生成 `:128`、读档 `:136` 置忙；新帧 `:87`、后端回话 `:96`、120 s 兜底 `:104` 收起。弹窗是 Sheet 模态，遮罩挡住底下控件 | ✅ 已补（2026-12-06 晚复核）：控件不另置灰，由模态遮罩等效达成 |
| **Load Existing Run（存档列表弹窗）** | `slay_launcher.py:1943-2000` | 列出 launcher 创建的存档 | `App.tsx:82-107`（主菜单 / 导航菜单的读取存档） | ✅ 等价（入口不在 setup 页，但功能可达） |
| 状态栏文案（建新/读档提示） | `slay_launcher.py:1502-1511` | —— | `App.tsx:76-79, 98, 105` 的 notice | ⚠️ 仍部分：只有 toast，没有常驻状态栏 |
| 「难度设定 / 额外设置 / 开发者选项」分组页 | `slay_theme.py:500-520` + `slay_launcher.py:1223-1226` | 三组字段分页 | `screens/setup/DifficultyStep.tsx` / `ExtraStep.tsx` / `DeveloperStep.tsx`，由 `setup/index.tsx:229-233` 按 Kivy 顺序排在同一滚动页 | ✅ 已补（2026-12-06 晚复核）：字段与顺序照 `slay_launcher.py:1417-1429` / `:1223-1226` |
| **四个开发者开关** | `developer_mode` / `developer_events_enabled` / `developer_skip_battles` / `developer_free_select` 的 Kivy 控件原在 `setup_controls`（`slay_run_options.py:26` **已删**） | 开开发者商店/事件/跳关/自由选关 | `settings/index.tsx`「开发者」页三个开关（`developer_mode` / `developer_events_enabled` / `developer_skip_battles`）；自由选关在 `Route.tsx:182-190` | ✅ |


### 1.13 键盘 / 鼠标全表

| 触发 | Kivy 位置 | 行为 | React 位置 | 判定 |
|---|---|---|---|---|
| Esc 或 `menu_hotkey` | `slay_theme.py:571-577` | 打开「导航菜单」 | `App.tsx:148-152`（Esc / `menu_hotkey` 都开导航菜单） | ✅ 已补 |
| `inventory_hotkey`（默认 F2） | `slay_theme.py:580-587` | 需 `state_ready`；冒险模式还需 `merchant_open`，否则不响应 | `App.tsx:155` 无条件发；门槛只在 `route/panels.ts:30-33` | ⚠️ 仍部分：热键还没接门槛 |
| `shop_hotkey`（默认 F3） | `slay_theme.py:580-587` | 同上 | `App.tsx:156` 无条件发；同上 | ⚠️ 仍部分：热键还没接门槛 |
| `console_hotkey`（默认 F10） | `slay_console.py:131-134` | 切控制台页签 | `App.tsx:66` | ✅ |
| 任意弹窗打开时热键失效 | `slay_console.py:124`、`slay_theme.py:573` | —— | `App.tsx:60-65` `panelOpen` | ✅ |
| **文本框聚焦时热键失效** | `slay_theme.py:578-579` | 输命令时不误开商店 | `App.tsx:144-145, 153`（`typing` 时 return） | ✅ 已补 |
| 星图滚轮缩放 | `slay_command_ui.py:1107-1120` | ×/÷1.12，指针为锚 | `Route.tsx:64-85` | ✅ |
| 事件选项 1/2/3 | `slay_event_scene.py:331-334` | 只对 `available` 生效 | `Choices.tsx:44-46` | ✅ |
| 事件场景 Esc | `slay_event_scene.py:335` | 关窗 | `Choices.tsx:40-42` | ✅ |
| 选项 / 按钮 Enter·Space | `slay_event_scene.py:171-175`、`slay_theme.py:41-44` | 键盘提交 | 原生 `<button>` | ✅ |
| 设置页热键捕获（含「已被占用」） | `slay_display.py:203-216` | 写回 `draft` | `settings/index.tsx:68-91` | ✅ UI（但见下行） |
| **设置页热键真的生效** | `slay_display.py:125-131` 应用 `PREFERENCES` → `slay_theme.py:577` 读 | 改键即改行为 | `App.tsx:143-156` 每键读 `loadSettings()` 并走 `keyName` | ✅ 已补 |
| 星图节点右键直启 | `slay_command_ui.py:1648,1660-1665` | 跳过简报 | 无 | ✅ `RouteNode.tsx` 的 onContextMenu 发 launch（windowed:false，跳过简报） |
| 进化腔编辑器按键 | `slay_dehaka_ui.py:492-497` | 取消拖拽/交互 | 无（无拖拽） | ⛔ 随拖拽一起 |

### 1.14 提示条 / tooltip 全表（ServerToolTip / MDTooltip）

| tooltip 位置 | Kivy 位置 | 内容 | React 位置 | 判定 |
|---|---|---|---|---|
| 星图节点 | `slay_command_ui.py:863,867,871,873,874,878,880`（生命周期 `1306-1396`） | 任务未收集清单 / 事件记录 / 房间提示 / 随机事件整句 | `RouteNode.tsx:98` 原生 `title` | ✅ 已换 markup 卡片（`route/Tip.tsx`）；事件记录用 `event_record`；战斗节点补齐 `mission_tooltip_section` 全段（State / Layer / 奖励 / 凯瑞甘 / 亚顿之矛 / 突变 / 祝福 / 未收集，`route_view.battle_tooltip` + `RouteNode.tsx` 的 `battleLines`） |
| 相关科技图标（46px） | `slay_command_ui.py:100-125` | 名称 + 已拥有状态 + 说明 | 无（无科技网格） | ✅ 图标 + tooltip（`shop/index.tsx`）；related[] 由 `shop.py` 发，来源 `slay_features.display_related_tech` |
| 顶部「原始进化腔」 | `slay_command_ui.py:1448` | 「原始进化腔 · 原始器官与基因改造」 | `Route.tsx:207-216` 按钮 + tooltip（`primalHint`） | ✅ 已补（德哈卡旅程才出现） |
| 指挥官军需品图标 | `slay_commander_ui.py:149-186` | 名称 + 说明 | 无 | ✅ 报价行图标（`facility/parts.tsx`）：名称加粗 + 说明两行 |
| 进化腔槽位/模块 | `slay_dehaka_ui.py:386-421` | 模块、费用、兼容性 | 无 | ✅ 槽位 + 库存模块两张（`PrimalChamber.tsx`）；模块 tooltip 带 compatible（来源 `slay_dehaka_genetics.compatible`） |
| 旧 AP 任务按钮 | `slay_command_ui.py:1543-1544` | `mission_tooltip_section` | 由星图节点代替 | ⛔ 按钮本身不迁；正文已并入星图节点 tooltip（`route_view.battle_tooltip` + `RouteNode.tsx`） |
| 无尽历史节点 | `slay_endless_ui.py:87` | 历史层说明 | 无 | ⛔ 适配器未迁移 |
| AP 服务器/客户端文本 tooltip | `kvui.py:263-335` | 上游 GUI | 不适用 | ⛔ |

React 侧仍保留浏览器原生 `title` 的只剩「按钮禁用原因」这类短提示（`shop/index.tsx`、`facility/Panels.tsx`）。
Kivy 用 `ServerToolTip(markup=True)` 的地方已统一换成 `screens/route/Tip.tsx` 的卡片：
星图节点（`RouteNode.tsx`）、HUD 物资/遗物格（`RouteHud.tsx`）、设施报价行图标（`facility/parts.tsx`）、
进化腔槽位与模块（`PrimalChamber.tsx`）、蒙斯克顶栏支援技能（`facility/Mengsk.tsx`）、
商店检视栏的相关科技（`shop/index.tsx`）。`<b>` 即 Kivy 的 `[b]`。

### 1.15 协议帧覆盖（后端会发，前端是否渲染）

| 帧 | 后端发出点 | React 落点 | 判定 |
|---|---|---|---|
| `route` / `shop` / `inventory` / `facility` | `session.py:303-316`、`shop.py:34`、`inventory.py:19` | `store.ts:55-58` + 四个屏 | ✅ |
| `briefing` | `session.py:168-174` | `Briefing.tsx` | ✅ |
| `choices`（event/reward/gift/collect/outcome） | `battle.py:217,246,252`、`events.py:62,77` | `App.tsx:156-163` 按 `command` 分流 | ✅ |
| `event_detail` | `events.py:23-25` | `App.tsx:320-341`（纯文本 + 相关按钮） | ⚠️ 仍部分：无富文本分段 |
| `primal` / `primal_error` | `facility.py:29-33` | `PrimalChamber.tsx:246, 344`（`message`） | ✅ |
| `mengsk_fiscal` / `mengsk_policy` | `facility.py:58-59` | `Mengsk.tsx` | ✅ |
| `developer_shop` | `shop.py:16,150-184` | `Developer.tsx` | ✅ |
| **`effects`** | `events.py:28-30` | `App.tsx:254-256` + `ui/Effects.tsx` | ✅ 已补 |
| **`error`** | `session_proc.py:77`、`session.py:366` | `App.tsx:184-190` → `ui/ErrorReport.tsx`（正文 + 复制） | ✅ 已补 |
| `notice` | 各处 `env.emit("notice",…)` | `App.tsx:213-222` | ✅ |
| `console` | `session.py:126` | `console/index.tsx` | ✅ |
| `save_prompt` | `saves.py:10` | `SaveDialog.tsx` | ✅ |
| `launch` | `battle.py:178` | `store.ts:91-99` 只清 `launch` 遮罩，被拒时简报留在原地；`actions/battle.py:178-182` 紧跟一帧 notice | ✅ 已补（2026-12-06）：证据 `web/tests/test_salvage_practice.py` 的 `LaunchFeedback`、`dev/shots/final-launch-rejected.png` |
| `ready` | `server.py` | `store.ts:76` | ✅ |
| `practice_done`（试玩结束） | `slay_free_select.py:129` | `actions/practice.py` 的 `pump()` 把它翻成 notice「练习结束，已返回旅程。」（`EVENTS` 不变） | ✅ 已补（2026-12-06） |

### 1.16 点名：`inspect` 与 `mengsk_policy`

| 项 | 结论 |
|---|---|
| `inspect` | 协议里声明（`protocol/actions.ts:38`），**前端 0 处发送**（全仓 grep 只在 `shop/index.tsx` 的 CSS 类名和注释里）。Kivy 侧没有同名动作，但有等价触发点：`mission_callback` 左键战斗节点 → `open_briefing`（`slay_command_ui.py:1629-1665`）；Web 后端把「点战斗节点」命名为 `inspect`（`battle.py:151-168`）。React 用 `select`（`RouteNode.tsx:100`）走 `battle.py:152-153` 同一分支，**行为已达成**。判定 ⛔（条目多余，非缺失）；如要字面接上，把 `RouteNode` 对 `kind==="battle"` 改发 `inspect` 即可。 |
| `mengsk_policy` | Kivy 侧**没有触发点**：`slay_mengsk_statecraft.py` 里没有任何 Kivy 控件（grep `Button(/Popup(` = 0，只有 `install()`），`set_slider/slot_policy/ui_snapshot` 在 Kivy 代码里 0 调用点。React 的 `Mengsk.tsx` 发 `mengsk_fiscal/slider/slot/policy` 是**新增界面**（同 `migration-status.md` 对悬赏板的记法）。判定 ➕，不是缺口。 |

### 1.17 点名：商店出售视图（`sale=True`）

| 项 | 结论 |
|---|---|
| Kivy 侧代码 | `open_console(manager, shop, sale=False, refresh=False)`（`slay_command_ui.py:703`）支持 `sale`；`CardConsole` 的出售分支在 `slay_command_ui.py:398-420`（按钮文案「出售 · N 军费」，价 = `slay_scaled_base_price//2`）、`749-763`（只列 `sellable`）、`780`（标题「出售军需品」）。 |
| 触发点 | **没有**。唯一的挂点 `slay_expedition.py:883 merchant_actions → `slay_adventure_shop.py:142 footer()` 已是空实现；`slay_expedition.py:1146` 明写 `open_sale` 已退役。后端 `sell()`（`slay_expedition.py:978`）/`sellable()`（`:966`）仍在，但**没有任何 UI 能到达**。 |
| React | 无出售视图（也不需要）。`shop/index.tsx` 的「出售」区块其实是 `removeOptions/discardOptions`（`shop.py:116-147` 的移除单位/丢弃遗物消耗品），与半价回收不是同一功能。 |
| 判定 | ⛔ 不适用。若将来要恢复半价回收，需要先在 Kivy/后端重新给出入囗（`sellable/sell` 之上加 action），再接 React——现在补 React 只会做出一个永远打不开的面板。 |

### 1.18 点名：控制台 28 条命令对比

| 项 | 结论 |
|---|---|
| Kivy 帮助表 | `slay_console.py:13-42` 共 **28** 条（10 条来自 `CommonClient.py` 的 `_cmd_*`：connect/disconnect/exit/item_groups/items/location_groups/locations/missing/ready/received；16 条来自 SC2 客户端：rogue_poc/addtest/cleartest/canceltest/victory/boon/credits/godmode/difficulty/game_speed/option/color/windowed_mode/disable_mission_check/set_path/download_data；再加 help 与 license）。 |
| React 帮助表 | `console/help.ts:12-41` 逐条一致，**28/28**。 |
| 执行通道 | `actions/console.py:9-13` 把文本原样交给 `env.processor`，就是同一个 `CommandProcessor` —— **命令集本身没有差异**，不是"React 只支持少数命令"。 |
| 真正缺的 | ① 参数签名（`slay_console.py:56-63` 用 `inspect.signature` 生成 `<必填>`/`[可选]`，React 只有命令名，`help.ts:1-7` 自述）；② 帮助随运行时命令表变化（Kivy 遍历 `self.commands`；React 是静态表，模块新增/移除命令后不会同步）。 |
| 判定 | 命令覆盖 ✅；帮助完整度 ✅（参数签名与运行时命令表随 `console` 帧下发，`actions/console.py:13-28` → `help.ts:47-53`）。 |

---

## 2. 缺失清单（按影响排序：玩家可见 > 开发者用）

> 行首 `P0` = 玩家一眼能撞上；`P1` = 玩家会用到但绕得过去；`P2` = 开发者/边角。
> 「补完要动」只列文件，不写实现。

**P0**

1. **导航菜单**（Esc / `menu_hotkey`）—— ✅ 已补（2026-12-06 晚复核）：`App.tsx:315-330` 的 `<Menu>` 九项 + 关闭，对应 Kivy 的十一项标签；`ui/NavBar.tsx` 也有顶栏「菜单」「设置」按钮、旅程设置 / 当前航线两个链接与页名。仍缺的只是顶栏「运行日志」「难度设置」两个链接（`NavBar` 的 `items` 加两项即可，页面都已有）。
2. **事件正文 `[ref=item:…]` 链接与 Kivy 标记** —— ✅ 已补：`story/parts.tsx:45-121` 解析 `[ref]/[color]/[u]/[b]/[shake]` 与 `&bl;/&br;/&amp;`，点链接发 `event_detail`。
3. **「事件效果」按钮** —— ✅ 已补：`Route.tsx:185` → `App.tsx:254-256` + `ui/Effects.tsx`。
4. **后端 `error` 帧正文** —— ✅ 已补：`App.tsx:184-190` → `ui/ErrorReport.tsx`（正文 + 复制）。
5. **主菜单「制作 / Credits」与「退出」** —— ✅ 已补：`home/index.tsx:85-102, 160-194` + `home/Credits.tsx`。
6. **读取存档** —— ✅ 已补：`App.tsx:82-107`（`/journeys` → `load_save`，`server.py:117-131`）。
7. **设置页热键生效** —— ✅ 已补：`App.tsx:143-156` 每键读 `loadSettings()`。
8. **星际2 安装目录** —— ✅ 已补（只读展示 + 手动输入 + `GET/POST /config/install`，`installation.py:59-97`）；目录选择器与缺 Mod/地图回报未做。
9. **主菜单前言** —— ✅ 已补：route 帧 `prefaceText`（`session.py:334`）→ `home/index.tsx:155-157`。
10. **卡牌↔列表视图切换** —— ⚠️ 仍部分（2026-12-06 晚复核）：商店侧已补（`screens/shop/index.tsx`：视图按钮、36 条/页、分类分组、列表态撤页签与检视栏）；仓库侧没有 —— `inventory/index.tsx:43` 固定 8 条/页，无视图按钮、无 170px 分类侧栏；检视栏（240px）本轮已补（`inv__side`），见 §1.6。
11. **仓库条目按 `action` 分流** —— ✅ 已补（2026-12-06 晚复核）：`inventory/index.tsx:117-140` 按帧里的 `action`（toggle/use/arm/discard）与 `discard`/`disabled` 出按钮与文案；`protocol/events.ts` 的 `ShopRow` 已带这些字段。
12. **右键直启 / 航线状态 / 启动遮罩** —— 三项 ✅/⚠️（`RouteNode.tsx:243-247`、`Route.tsx:238-241`）；启动遮罩 ⚠️ 已补前端面板（`screens/home/LaunchOverlay.tsx` + store 的 `launch` 字段），关卡名/阶段与收起信号仍要后端帧。
13. **冒险结束总结弹窗** —— ✅ 已补（2026-12-06）：正文走 route 帧 `summary`（后端原样转发 `slay_expedition.summary`），触发条件也在后端按 Kivy 同一组事实判（`slay_command_ui.py:1619`）；前端只排版 + 按 `runName` 去重。
14. **指挥官选择页** —— ✅ 已补（2026-12-06 复核）：独立的 `screens/setup/CommanderScreen.tsx`（`?screen=commander`，入口是旅程创建页底栏「下一步 · 选择指挥官」，`setup/index.tsx:161-165`）照 `slay_commander_ui.py:40-294` 做了全屏页（六头像行 + 三个页签 + 整屏立绘/背景 + 底栏开始）；旅程创建页仍保留指挥官卡片行；详情卡另在设施页（`screens/facility/CommanderPanel.tsx`，帧字段 `facility.detail`）。
    → 卡片数据走只读端点 `GET /commanders`（`server.py` → `actions/facility.py` 的 `commander_roster()`，与 `commander_detail()` 共用 `commander_identity()`）；没有改协议事件，也没有开 setup 帧。
15. **进化腔交互** —— ✅ 已补：拖拽、右键清槽、基因拖放、表达切换、分层与 3D 动画都已接（`PrimalChamber.tsx` + `Theme/Commanders/primal/scene.js` 的 layer / cycle_clip / cycle_stage / pick / move）；只剩模块详情面板（§1.11 的 234）。

**P1**

16. **顶栏** —— ⚠️ 旅程名 ✅（`RouteHud.tsx:42`）、原始进化腔 ✅（`Route.tsx:207-216`）、商店门槛 ✅（`Route.tsx:192-203`）；F2/F3 热键仍无门槛（`App.tsx:155-156`）。
17. **装备档案 / 遗物详情** —— ✅ 已补（2026-12-06）：`screens/inventory/GearArchive.tsx` + inventory 帧的 `archive`（`actions/inventory.py` 的 `archive()`）；证据 `web/tests/test_gear_l2.py`。
18. **设置页「控制台」页签** —— ✅ 已补（`settings/index.tsx:233-251`）。
19. **命令帮助参数签名** —— ✅ 已补（`actions/console.py:13-28` → 帧 → `help.ts:47-53`）。
20. **有存档时禁用「开始冒险」** —— ✅ 已补：`home/index.tsx:85-101, 143-157`（`/journeys` 有存档或 route `stateReady` → `disabled`；不用新加 `hasRun` 字段）。
21. **应用/取消 + 15 秒回滚** —— ✅ 已补：`settings/index.tsx:51-121, 334-368`（草稿态、应用落盘、15 秒保留确认，超时回滚）。
22. **界面音效** —— ✅ 已补（2026-12-06 晚复核）：`screens/settings/sfx.ts`（点击音 + 音量，`main.tsx` 副作用 import；见 §1.2 的按钮音效行）。
23. **旅程创建缺 multi_class / fog_of_war / game_speed / 扩展商店栏位 / 开局亚顿之矛 / 开局凯瑞甘** —— ✅ 已补（2026-12-06）：`generate.py` 收这六个键（校验 + 归一），控件在 `screens/setup/index.tsx`「额外设置」，落 `run.json` 同名字段（`always_multi_class` / `fog_of_war` / `game_speed` / `extra_shop_slots` / `start_with_spear` / `start_with_kerrigan`）。
    证据：`web/tests/test_setup_options.py`（合法值落 run.json、非法值有人话拒绝）。
24. **顶部导航条** —— ⚠️ 仍部分（2026-12-06 晚复核）：`ui/NavBar.tsx` 有 crest / 菜单 / 旅程设置 / 当前航线 / 页名 / 设置（`App.tsx:240-247`）；仍缺「运行日志」「难度设置」两个链接（菜单里有，页面都已就位）。
25. **文本框聚焦时热键失效** —— ✅ 已补（`App.tsx:144-145, 153`）。
26. **F2/F3 的 `merchant_open` 门槛** —— ⚠️ 门槛已写成 `panels.ts:30-33`，`App.tsx` 未用。
27. **控制台聚焦 / 返回上一屏** —— ⚠️ 部分（2026-12-06 晚复核）：「打开后聚焦」已补（`console/index.tsx:82` 的 `autoFocus`）；「记住上一页、关闭返回」仍缺（底部抽屉，页面不变）。

**P2（开发者）**

28. **开发者开关** —— ✅ 已补（`settings/index.tsx:259-288` + `actions/settings.py:80-87`）。
29. **开发者商店分类过滤** —— ❌ 缺（`developer/index.tsx:40-46` 固定 `group:"全部"`）。
30. **`launch` 帧 `accepted=false`** —— ✅ 已补（2026-12-06）：后端 notice + 简报不关（`actions/battle.py`、`session/store.ts`）。
31. **`practice_done` 帧** —— ✅ 已补（2026-12-06）：`actions/practice.py` 的 pump 翻成 notice，事件表不变。
32. **检视栏品质行** —— ⚠️ 部分（2026-12-06 晚复核）：商店与仓库的相关科技都已接（仓库检视栏本轮补上）；`quality_line` 仍缺后端字段（`app/shop.py:170`）。

---

### 附：判定统计


按判定符号统计上表的**数据行**（不含表头/分隔行；1.16–1.18 的结论行不计；同一缺口在多个小节互相印证时按行计）：

| 判定 | 行数 | 说明 |
|---|---|---|
| ✅ 已移植 | 163 | 本轮（2026-12-06 晚）又改判 9 行 §1 数据行：8 条 ⚠️→✅ + 在途阻断 ❌→✅ |
| ⚠️ 部分 | 27 | 能用，但有字段或行为差 |
| ❌ 缺失 | 1 | 只剩 §2 #29 开发者商店分类过滤（§1 表内 0 行） |
| ⛔ 不适用 | 8 | 已退役的 Kivy 入口、宿主窗口、性能优化、上游适配器 |
| ➕ React 超前 | 1 | 简报里的「跳过战斗」 |

上一批（纯前端杂项）改判 6 行：卡牌/列表视图切换、商店房间图标、有存档禁用「开始冒险」、应用/取消 + 15 秒确认 → ✅；
冒险完成总结弹窗 → ✅（route 帧 `summary`）、启动中遮罩 → ⚠️（面板已补，缺后端帧）。
2026-12-06 晚本批改判：顶栏结构、按钮音效 / 四态贴图、界面音效开关与音量、控制台聚焦、星图缩放滑杆、
仓库检视栏、移除单位的总费用与禁用、消耗品「为下一战准备」、临时禁用的文案与状态位、事件详情相关科技网格、
旅程创建三组页 → ✅；在途阻断 ❌→✅。第 2 节的「缺失清单」仍是**可执行口径：32 条**（P0 15 / P1 12 / P2 5）：
重判后 24 条已闭环、8 条仍有工作（#10 视图切换、#12 遮罩字段、#16 F2/F3 门槛、#24 两个顶栏链接、
#26 热键门槛、#27 控制台返回、#29 开发者商店过滤、#32 品质行）；与上表的 1 行 ❌ 是聚合关系
——清单把同一功能的多处表现合成一条（例如「事件富文本」同时含 [ref] 链接、标记渲染与详情弹窗）。


---

## 3. 仍未补齐（只列 ❌ 与 ⚠️，按玩家可见性排序）

> 24 条里 21 条已闭环，剩 3 条 ⚠️（#7 视图切换、#14 启动遮罩字段、#15 BGM 运行时暂停）；2026-12-06 晚复核；编号是 §1 的行号；「补它要动」只列文件，不写实现。
> 顺序按「玩家进游戏就会撞上」→「要点开两层才看见」→「开发者边角」排。

1. **1.12 战争迷雾（`fog_of_war`）** —— ✅ 已补（2026-12-06）：`generate.py` 收键（非法值给人话拒绝），控件在 `screens/setup/index.tsx`「额外设置」（切冒险默认开、无尽不显示），落 `run.json.fog_of_war` / `show_future_acts`（`slay_launcher.py:539-540`）。证据：`web/tests/test_setup_options.py`。
2. **1.12 扩展商店栏位 / 开局带亚顿之矛 / 开局带凯瑞甘** —— ✅ 已补（2026-12-06）：三项都收进 `generate.py`（`extra_shop_slots` 0–3、两个布尔），控件在「额外设置」，落 `run.json` 同名字段；带指挥官时后两项由 `slay_launcher.py:421` 强制关。证据：`web/tests/test_setup_options.py`。
3. **1.12 游戏速度（`game_speed`）** —— ✅ 已补（2026-12-06）：六档下拉（默认 faster），`generate.py` 收键并校验，落 `run.json.game_speed` + `manifest.json.game_speed`。证据：`web/tests/test_setup_options.py`。
4. **1.12 固定三族工人祝福（`multi_class`）** —— ✅ 已补（2026-12-06）：`generate.py` 收 `always_multi_class`（兼容 Kivy 的 `multi_class` 键名），落 `run.json.always_multi_class`；带指挥官时强制关。证据：`web/tests/test_setup_options.py`。
5. **1.7 装备档案（`gear_collection`）** —— ✅ 已补（2026-12-06）：`screens/inventory/GearArchive.tsx`（仓库页「装备档案」按钮）+ inventory 帧的 `archive`（`actions/inventory.py` 的 `archive()`：`slay_adventure_gear.gear()` 的四个槽、`title/description/icon_path`、`relic_counter`、`item_color` 的色表）。四槽页签与遗物的四档筛选照 `slay_room_ui.py:242-262`。证据：`web/tests/test_gear_l2.py` 的 `GearArchiveFields` / `GearArchiveActions`。
6. **1.7 遗物/消耗品详情（`gear_details`）** —— ✅ 已补（2026-12-06）：`screens/inventory/GearArchive.tsx` 的详情层（76 图标 + 计数徽章 + 品质色标题 + 正文 + 准备/禁用恢复/丢弃，三个动作走 `use_material` / `discard_material` 的档案令牌）。`RouteHud.tsx` 的 tooltip 保持只读。证据同上。
7. **1.6 卡牌 / 列表视图切换** —— ⚠️ 仍部分（2026-12-06 晚复核）：商店侧已补（视图按钮 + 36 条/页 + 分类分组，证据 `web/tests/misc_cdp.py`）；仓库侧没有 —— `inventory/index.tsx:43` 固定 8 条/页、无视图按钮、无 170px 分类侧栏；**检视栏已补**（`inventory/index.tsx:227-256`）。
8. **1.5 冒险完成总结弹窗** —— ✅ 已补（2026-12-06）：面板 `screens/home/AdventureSummary.tsx`（挂载 `App.tsx:283-284`），正文 = route 帧 `summary`（`session.py` 的 route emit 原样转发 `slay_expedition.summary`，条件同 `slay_command_ui.py:1619`）。证据：`web/tests/test_summary_l2.py`、`dev/shots/summary.png`。
9. **1.10 指挥官头像 / 背景贴图** —— ✅ 已补（2026-12-06）：`screens/facility/CommanderPanel.tsx` 的头图（立绘 + `background_<档>.png` + 种族图标），字段 `facility.detail.portrait/background/raceIcons/accent`（`/assets/commanders/*` 走 `server.py` 的 `/assets`）。选择页另有独立全屏页 `screens/setup/CommanderScreen.tsx`（见 §1.10 的独立选择页一行，2026-12-06 复核）。
10. **1.10 初始遗物（独特 · 指挥官遗物）** —— ✅ 已补（2026-12-06）：`detail.startingRelic`（`actions/facility.py` 的 `commander_detail()`：`catalog_entry` 的图标 + `title` + `effect_description` + `quality_line` 的「独特 · 指挥官遗物」）。
11. **1.10 禁用军需品清单** —— ✅ 已补（2026-12-06）：`detail.forbidden`（`slay_commanders.forbidden_items`；凯瑞甘为空，照 `slay_commander_ui.py:245`）。
12. **1.10 特色军需品（单位/科技分组 + 计数）** —— ✅ 已补（2026-12-06）：`detail.supplies`（`slay_commanders.supply_groups` 的 units / technology 两组，各自带计数与 46px 图标网格）。
13. **1.10 特色消耗品** —— ✅ 已补（2026-12-06）：`detail.consumables`（同一份 `supply_groups` 的 consumables）。
14. **1.5 启动中「正在启动游戏：<关卡>」遮罩** —— ⚠️ 收起帧已补（2026-12-06，仍缺阶段行）：route 帧 `launching`（`session.py` 的 `launching()`：任务还活着且本关 bot 尚未 `setup_done`；Kivy `manager.launching` 的同一条件：`worlds/sc2/client_gui.py:153/:1695` 置位、`slay_command_ui.py:1479-1488` 的 `finish_launching` 看门狗与 `slay_launch.py:380` 清掉；翻转时由 `watch_victories` 补发 route 帧），`screens/home/LaunchOverlay.tsx` 从 `launch.accepted` 挂到 `launching===false`（`session/store.ts:91-97` 仍负责 launch 帧本身；挂载 `App.tsx:283-284`）。仍缺后端字段：关卡名、`slay_launch_stage` 阶段文案。证据：`web/tests/polish_cdp.py`（`dev/shots/polish-launch.png`）。
15. **1.3 BGM 播放 / 暂停（游戏运行时静音）** —— ✅ 已补：`server.py` 的 `/theme` 静态路由（只挂 `Theme/Music`）+ `session/useBgm.ts`（`App.tsx` 挂一次，音量接 `bgm_volume`；交互前不 play）。仍差「游戏运行时暂停」—— 要等 launch 帧。证据：`web/tests/bgm_cdp.py`。
16. **1.6 卡片：持有 ×N / 等级 / 来源** —— ✅ 商店与仓库都已补（2026-12-06）：`shop.py` 的 snapshot 用 `inventory_rows`（`slay_the_starcraft.py:5913-5935` 的 canonical_name / ap_count / shop_count / total）算出 Kivy `holding_text` / `origin_text`（`slay_command_ui.py:219-230`）的原文，行上发 `holding` / `origin`，卡片与列表行原样显示（`screens/shop/index.tsx`）。仓库卡的同一行由 `actions/inventory.py` 的 `snapshot()` 补上（调的仍是 `shop.py` 同一份函数；`inventory.py` 的行只加 `canonical`），`screens/inventory/index.tsx` 原样显示。Esc 三层（仓库 → 档案 → 详情）由 `GearArchive.tsx` 的捕获闸保证：详情关完才关档案，档案关完才轮到仓库。证据：`web/tests/test_fields_l2.py` 的 `ShopHoldingText` / `InventoryHoldingText`（从 `slay_command_ui.py` 源码里取真函数逐字比对）、`web/tests/gear_hud_cdp.py`（三下 Esc + 卡片信息行）。
17. **1.3 应用 / 取消 + 15 秒保留确认** —— ✅ 已补：`screens/settings/index.tsx:51-121, 334-368`。证据：`web/tests/misc_cdp.py`（`dev/shots/misc-settings-confirm.png`；15 秒超时回滚也在里面断言）。
18. **1.1 有存档时禁用「开始冒险」** —— ✅ 已补：`screens/home/index.tsx:85-101, 143-157`，用已有 `/journeys` 端点 + route 帧 `stateReady`，不必加 `hasRun`。证据：`web/tests/misc_cdp.py`（`dev/shots/misc-home-disabled.png`）。
19. **1.2 「感谢参与方」入口 / 「指挥官简报」栏** —— ✅ 已补（2026-12-06 复核）：`screens/setup/index.tsx:371-380` 右栏照 `slay_theme.py:447-466` 放了参与方按钮（开 `Sheet` + `home/Credits.tsx`）与「指挥官简报」，正文取 route 帧 `prefaceText`。
20. **1.12「随机命名」按钮** —— ✅ 已补（2026-12-06）：`screens/setup/index.tsx` 存档名称旁；名字池是 `Runtime/Archipelago/slay_run_names.json` 的副本（`setup/names.json` + `names.ts`，按语言取），`web/tests/test_setup_options.py` 比对两份池子，池子漂了会红。不必新增 action。
21. **1.6 冒险模式商店房间图标** —— ✅ 已补：`screens/shop/index.tsx:227-233`（`btn-tips-mercenary.png`，38px）。证据：`web/tests/misc_cdp.py`（`dev/shots/misc-shop-icon.png`）。
22. **1.6 分解（德哈卡）** —— ✅ 已补（2026-12-06）：动作 `salvage`（`actions/inventory.py`，调 `slay_dehaka_genetics.salvage`）+ 仓库卡片「分解」→ 确认框；显示条件由后端算成行的 `salvage`（`slay_command_ui.py:546-548` 的同一处 `salvage_choices`）。证据：`web/tests/test_salvage_practice.py`、`web/tests/final_cdp.py`。
23. **1.10 初始单位 `[ref=starting-unit]` 链接** —— ✅ 已补（2026-12-06）：`detail.startingUnit.markup` 就是 Kivy 的 `[ref=starting-unit][u]名称[/u][/ref]`；`story/parts.tsx` 的 `Rich` 新增可选 `onRef`，指挥官卡把键映到 `item:<unit>`，与 `[ref=item:…]` 同一条 `event_detail` 通道（Kivy 的 `on_ref_press → show_unit`）。
24. **1.12 旅程创建的在途阻断（`set_busy`）** —— ✅ 已补（2026-12-06 晚复核）：`screens/setup/BusyModal.tsx` + `App.tsx` 的 `busy`（生成 `:128`、读档 `:136` 置忙；新帧 `:87`、后端回话 `:96`、120 s 兜底 `:104` 收起）。连点被模态遮罩挡住，与 Kivy 的 `auto_dismiss=False` 同效。

