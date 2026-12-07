# 只读审计 #05 · settings（启动器设置）

**审计对象**：`apps/web/src/screens/settings/index.tsx`（662 行）、`apps/web/src/screens/settings/display.ts`（171 行）
**基线**：`基线源代码/Desktop/OptionsDialog.cs`、`DisplayOptions.cs`、`OverlayPanel.cs`、`SettingsStyles.xaml`、`BridgeWindow.xaml:42-43,49,471`
**协议**：`server/slay_web/{app,store,process,session}.py`
**方式**：逐行对读，只读，未运行 GUI、未安装依赖、未做 git 操作。

---

## 结论

**控件清单、文案、页签顺序基本齐，但「安装目录」这条链路（读 → 校验 → 写盘）整段是断的，旅程内没有设置入口，Esc 被提到全局抢在浮层之前，选中页签与三类表单控件没有按 SettingsStyles.xaml 还原——共 5 处严重、10 处中等、7 处轻微。**

---

## 严重

### S1 安装目录永远读不出来，因此也永远存不下去
- 前端：`screens/settings/index.tsx:186-191`（`api.install().then((info) => info.path ?? "")`）、`:173-175`、`:198-199`、`:246-249`（`if (installed && folder !== installed)`）
- 接口：`session/http.ts:57-63` 声明 `{ ok, path, version, branch }`；服务端实际返回 `{ root, gameDirectory, found, archipelago, session }`（`server/slay_web/store.py:84-89`）
- 基线：`OptionsDialog.cs:20`（`var folder=runtime.GameDirectory`）、`:65`（把 folder 显示在「星际Ⅱ安装目录」后面）、`:111-116`（`folder != runtime.GameDirectory` 就写 `slay_install.json`）
- 应该是什么：读 `gameDirectory`（或让后端补 `path`），把它填进标签与 `installed`；`installed` 为空不是「不保存」的理由——基线在没有探测到安装时照样接受用户选的目录并写盘（这正是 `AGENTS.md §14.1` 兜底 1 的场景）。
- 现状后果：标签恒为空（「星际Ⅱ安装目录　」），`installed === ""` 使 `:246` 的条件恒假，**用户选了目录、点应用，什么都没写**。

### S2 「选择安装目录」不做任何校验，无条件收下
- 前端：`index.tsx:481-499`（`isPlausiblePath` 只匹配 `^[a-zA-Z]:[\\/]` / UNC，然后 `void api.install().catch(() => null).then(() => onAccept(folder))`）
- 基线：`OptionsDialog.cs:66-72` —— 必须 `Versions` 存在，且任一 `Versions\\Base*` 里有 `SC2_x64.exe`，否则 `ShowNotice("请选择含有 Versions 和 SC2_x64.exe 的游戏目录。")` 并且**不收下**。
- 应该是什么：对**用户刚输入的路径**校验（前端可让后端加一个 `?path=` 探测，或本地规则 + 明确提示），失败就停在对话框里并给基线那句话。现在的 `api.install()` 探测的是**已保存**的旧路径，与输入无关，等于没校验；基线那句文案在 Web 里一次都不会出现。

### S3 旅程内没有设置入口：菜单项不渲染、顶栏按钮恒禁用
- 前端：`screens/route/Hud.tsx:187-205`（菜单里的「设置」包在 `{onSettings && …}` 里）、`:299-301`（顶栏「设置」`disabled={!onSettings}`）；**全仓没有任何调用点传 `onSettings`**（`screens/route/index.tsx:71-85` 只传了 console/saves/returnHome/inventory）
- 基线：`OptionsDialog.cs:185` —— 菜单第 2 项就是「设置」：`ActionButton("设置",()=>{w.Close();OpenOptions();})`；`RouteHud.cs` 顶栏**没有**设置按钮（只有菜单 / 日志）
- 应该是什么：`route/index.tsx` 传 `onSettings={() => navigate("/settings")}`（并保留返回路径），或者删掉顶栏那颗臆造的「设置」按钮。现在：菜单里没有设置（玩家进不了设置），顶栏多一颗永远点不动的按钮。
- 修入口时注意：`/settings` 是顶层路由，进入时 `run` 变成 `""`，`SessionProvider` 的 cleanup 会 `close()`（`session/client.tsx:33-41` → `app.py:125-130` `DELETE /api/sessions/{sid}` → `session.py:113-126` `kill()`，先发 `close` 再等 2 秒）。基线打开设置**完全不碰会话**（`OverlayPanel` 只是禁用 MainViews）。接入口之前要么把设置改回浮窗，要么别让会话随路由卸载。

### S4 任一浮层打开时按 Esc，会退出整个设置并回滚
- 前端：`index.tsx:277-287` 在 `window` 上挂了 **capture 阶段** 的 Esc 监听，只挡了 `capturing` 一种情况；`ui/overlay.tsx:173-180` 的 Esc 在 `DialogSurface` 上（冒泡阶段）永远轮不到
- 基线：`OverlayPanel.cs:61-66` —— Esc 只关 `ToolsOverlay` 栈顶那扇；设置窗自己没挂 Esc（`OptionsDialog.cs:97-103` 只在捕获快捷键时接管），关确认框 / 目录框 / 命令帮助都不会带走设置
- 应该是什么：Esc 只在「本屏是栈顶」时退出设置（比如 `overlay.size === 0` 才绑监听），否则交给浮层。现状：15 秒确认框、选择目录框、命令帮助任一张开着，按 Esc 都直接离开 /settings；确认框还因此 resolve(false) → `apply` 走 `finally` 回滚（`index.tsx:239,258-260`），与基线「Esc = 恢复并留在设置」的行为完全不同。

### S5 「界面主题 / 音量 / 音效」应用后不生效
- 前端：`display.ts:169-171` 的 `applyDisplay` 只写 `--ss-faction-accent`；**该变量全仓无消费者**（grep 只命中写入处）；`home/audio.ts:100` 的 `setTheme(_theme)` 是空实现；`apply`（`index.tsx:236`）不调 `deck.setTheme / setLevels`
- 基线：`DisplayOptions.cs:81-85` —— `ApplyDisplay` 当场 `Resources["FactionAccent"]=…`（HomeCommand 等用它作前景色）、`deck.SetTheme`、`deck.SetLevels(Sound, Volume, Music)`、`SetFrameLimit`、`SetMotion`
- 应该是什么：应用时调用 `useAudio()` 的 `setTheme/setLevels`，并让主题真正落到配色（现在 `--ss-home-command-fg` 是写死的 #a9c8de，与主题无关）。现状：主题三选一选完，界面与声音都不动；音量只在回到 /home 重新挂载后由 `home/index.tsx:143-151` 读配置才生效。

---

## 中等

### M1 页签被 flex 撑满整列（不是 34px 行）
- 前端：`index.tsx:100`（`nav` 固定 130 宽、列布局）、`:101`（`navTab: { flex: 1, minHeight: "34px" }`）、`:296-313`
- 基线：`OptionsDialog.cs:33`（nav 是 `StackPanel`，不做纵向分配）、`:95-96` + `:14-17`（`ActionButton` 局部 `Height=34, Margin=3`，`SettingsTab` 只给 `MinHeight=30`，所以每行 34 高、上下留 3）
- 应该是什么：4~5 颗页签各 34px 高、间距 6px、从顶部往下排（`flex: none` + `height: 34px` + `margin: 3px`）。现状每颗页签分到约 90px，整列被拉满——这是本屏最显眼的布局偏差。注释「StackPanel 不滚动，页签等分栏高」是对基线的误读。

### M2 下拉框没有按 SettingsStyles.xaml 还原（用的是 Fluent Dropdown 原样）
- 前端：`index.tsx:553-567`（`Dropdown/Option`，样式只有 `combo: { minWidth: 0 }`，`:127`）
- 基线：`SettingsStyles.xaml:3-12`（ComboBoxItem：`#C4D9E6` 字色、`Padding 12,6`、`#071421` 底 + `row-normal/row-selected/row-hover` 皮肤、悬停转白）、`:13-33`（ComboBox：`#DAEEF9` 字色、`MinHeight 32`、`row-normal` 底、右侧 `#A4D9F6` 三角、弹层 `#071421` / `#416985` 边 / `MaxHeight 236`、键盘焦点框 `#73C9F4`、禁用 `Opacity .47`）
- 应该是什么：一个按 XAML 写死的下拉控件（`CommandSkin row-*` + 三角 + 弹层边），不是 Fluent 的默认外观。

### M3 复选框没有按 SettingsStyles.xaml 还原
- 前端：`index.tsx:348-359`、`:372-377`、`:411-416`（`Checkbox` + `toggle` 类，`:123` 只有 margin 与 `color: aliceblue`）
- 基线：`SettingsStyles.xaml:34-40` —— `#D5EAF8` 字、`Cursor Hand`、18×18 方框（`#4D8BB0` 边 / `#071019` 底）、`#8EE3FF` 2px 对勾、内容左距 9、键盘焦点方框转白
- 应该是什么：自绘 18×18 方框 + 对勾的控件；现在用 Fluent 的圆形/方块勾选，尺寸与配色都不对。

### M4 滑块没有按 SettingsStyles.xaml 还原
- 前端：`index.tsx:580`（`Slider` 直接复用 Fluent，`ui/primitives.tsx:248` `export { Slider }`）；`:573-583`
- 基线：`SettingsStyles.xaml:41-51` —— `Height 26`、`IsMoveToPointEnabled`、轨道 5px `#07121C` + `#335D76` 边、已选段 3px `#3DA9E0`、拇指 16×16 圆 `#194663` + `#68D7FF` 2px
- 应该是什么：自绘滑块。现在轨道是 Fluent 的，粗细/颜色/拇指全不同。

### M5 按钮用错了皮（应用/取消、快捷键、目录、确认、控制台）
- 前端：`index.tsx:441-446`（应用/取消 = `BlueAction` → `mediumbluebutton_*` 整张贴图，`ui/actions.tsx:113-115`）、`:389-403` / `:363-365` / `:425-435` / `:644-649`（`MiniAction`，12.5px、`minWidth 55`）
- 基线：全部走 `OptionsDialog.cs:14-17` 的 `ActionButton`（`Height 34, Padding 12,3, Margin 3`）+ 默认 Button 皮（`BridgeWindow.xaml:11-15`，贴图 `sc2_ui_glues_bluebuttons_taskbarsmall{up,over,down}`，字色 `#E6F5FF`、禁用 `#8999A4`）；只有应用/取消另外设 `Width=110, Height=36`（`:125`）
- 应该是什么：默认任务栏按钮皮 + `ActionButton` 的尺寸；`BlueAction`（medium 蓝板）只该出现在别处。

### M6 开发者页的开关没有战斗锁禁用
- 前端：`index.tsx:409-421` —— 勾选框无 `disabled`
- 基线：`OptionsDialog.cs:87-88` —— `body.Children[^1].IsEnabled = !deck.InBattle;`
- 应该是什么：`frame.running`（`shell/status.ts:54-59` 的战斗锁）为真时禁用这颗勾选框。基线在这里拦住「战斗中途改自由选关」。

### M7 「控制台与运行日志」被加了「无旅程就拒绝」的门，且顶层路由拼不出目标
- 前端：`index.tsx:264-274` —— `if (!hasJourney) { showNotice("当前没有进行中的旅程…") ; return; }`，然后 `navigate("/session/" + encodeURIComponent(run) + "/console")`；在 `/settings`（不在 `/session/` 下）`run` 是 `""`，得到 `/session//console`
- 基线：`OptionsDialog.cs:92,163-174` —— 先 `w.Close()` 再 `OpenConsole()`；`OpenConsole` 打开日志**不需要** `client`，只有「执行战役命令」才需要（`:168` 的 else 分支往日志里追加一句）
- 应该是什么：无旅程也能看运行日志；有旅程时进 `/session/:run/console`。现在这颗按钮在唯一可达的入口（主菜单）下永远只弹一句自造提示；有 route 帧残留时又跳到 `/session//console`，会落到 `App.tsx:96` 的 `*` → `/home`（**待确认** react-router 对空段的行为，但无论如何都不该拼空 run）。

### M8 「开发者」页签的判据是最后一帧 route，不是「有没有会话」
- 前端：`index.tsx:164-165`（`useLatest("route") !== null`）；`session/client.tsx:33-41` 在 `run === ""` 时**只** `setConnected(false)`，不 `frames.reset()`，所以离开旅程后回主菜单，`latest.route` 仍在
- 基线：`OptionsDialog.cs:21-22` —— `journey=client`，`hasJourney = journey != null && lastHud 是对象`，会话结束即没有这一页
- 应该是什么：用会话句柄/连接状态判定。现状：玩过一局再回主菜单开设置，会冒出「开发者」页签，且 `set_free_select` 会发给一个已关闭的句柄（`client.tsx:64-66` 静默 no-op）。

### M9 800×550 是死尺寸，基线是 Max
- 前端：`index.tsx:67-77`（`width: 800px; height: 550px`，另加 `maxWidth/maxHeight: calc(100vw - 36px)`）
- 基线：`OptionsDialog.cs:25` `ToolWindow("启动器设置",800,550)` + `OverlayPanel.cs:17-18` `MaxWidth=width; MaxHeight=height; Margin=18`（内容小的页会更矮、窗口贴合内容）
- 应该是什么：`max-width/max-height` 而不是固定尺寸（音量 / 快捷键页在基线下会明显矮一截）。**待确认**：如果产品决定 Web 端一律整块 800×550，这条降级为轻微。

### M10 `slay_install` 的「改目录前一次性备份」被口头交代掉了，实际没有
- 前端：`index.tsx:247` 注释「备份由后端写盘时负责」
- 后端：`server/slay_web/store.py:72-81` `write_config` 只做 tmp + `replace`，**没有任何备份**
- 基线：`OptionsDialog.cs:111-116` —— 旧文件存在且备份不存在时 `File.Copy(old, backup)` 到 `slay_install.before-directory-selection.json`
- 应该是什么：要么前端在写之前先复制一份，要么后端加这条；注释不能替实现。

### M11 显示模式 / 分辨率 / 帧率 / 游戏窗口模式 只写盘、不生效
- 前端：`index.tsx:317-359` 提供四项；`display.ts:169-171` 只写了主题色变量
- 基线：`DisplayOptions.cs:63-80,84-85` —— `WindowState/WindowStyle/ResizeMode/Width/Height/Left/Top`、`Stage/World/BriefPlanet.SetFrameLimit`、`SetMotion`
- 应该是什么：Web 宿主没有窗口/帧率可套。**待确认**产品取舍——至少应在 UI 上标注「仅桌面版生效」或隐藏，否则玩家会以为改了没反应（与 S5 同因）。

---

## 轻微

### L1 死样式 + 选中页签缺 SemiBold
- 前端：`index.tsx:103-115` 的 `tab` / `tabSelected` **从未被使用**（渲染用的是 `ui/tabs.tsx:25-68` 的 `SettingsTab/SettingsTabSelected`）；这两颗组件也没有 `fontWeight`
- 基线：`OptionsDialog.cs:53-56` —— 选中项 `FontWeight = SemiBold`、`Foreground = White`、换 `SettingsTabSelected` 皮
- 应该是什么：选中页签加 `fontWeight: 600`，删掉没人用的样式。

### L2 标签 / 勾选框的 margin 与基线（也与自己注释）不符
- 前端：`index.tsx:120-123` —— `label: margin "6px 0 2px 4px"`、`toggle: margin "8px 0 2px 4px"`，但同行注释抄的是 4,8,0,3 与 4,12,0,4
- 基线：`OptionsDialog.cs:36`（`Margin 4,8,0,3`）、`:42`（`Margin 4,12,0,4`）
- 应该是什么：`margin: "8px 0 3px 4px"` 与 `"12px 0 4px 4px"`。**待确认**是否故意压缩（注释与代码至少有一边是错的）。

### L3 权限错误文案被扩写
- 前端：`index.tsx:655-661`（`permissionText` 追加「写入被系统拒绝：该项操作需要管理员权限…」）
- 基线：`OptionsDialog.cs:122` —— `ShowNotice(ex.Message,"设置")`，原样显示
- 应该是什么：按基线原样；要加提权引导就写明这是 Web 端新增，别混在「1:1」里。

### L4 fixtures 下「应用」静默丢弃改动
- 前端：`index.tsx:240-245` —— 离线样本直接 `keep = true; exit()`
- 基线：没有 fixtures 概念（这只是演示模式）
- 应该是什么：**待确认**——演示模式至少给一句提示，否则「应用」看起来成功了。

### L5 内容框滚动条可见
- 前端：`index.tsx:117` `overflow: auto`（`styles/base.css:41-53` 自绘滚动条）
- 基线：`OptionsDialog.cs:34` `VerticalScrollBarVisibility=Hidden`
- 应该是什么：隐藏滚动条（内容超长时基线的行为就是「没有条、能滚」）。

### L6 快捷键捕获时额外 `blur()`
- 前端：`index.tsx:395` `event.currentTarget.blur()`（注释说是为了不让空格/回车被按钮吃掉）
- 基线：`OptionsDialog.cs:81-84` 没有这一步（靠 `PreviewKeyDown` 在窗口层吃掉）
- 应该是什么：无害但属臆造；保留也行，注释里别说成基线的行为。

### L7 构建产物与源码不是同一份实现
- `apps/web/dist/static/settings-C-nLsBA_.js` 与 `apps/host/bin/Debug/net8.0-windows/apps/web/dist/static/settings-Cfg25w6o.js` 是两份**互不相同**、也都与当前 `screens/settings/index.tsx` 不同的编译结果（前者有「未检测到」占位与禁用的控制台按钮、`navTab` 还带 `height:34`；后者 `main` 是 `grid 130px 1fr`）。
- 影响：任何拿 dist / exe 验收「设置页长什么样」的结论都不代表被审源码。**待确认**：是否忘了重新 `vite build`。

---

## 缺失项清单

| # | 缺失内容 | 基线锚点 | 现状 |
|---|---|---|---|
| 1 | 安装目录读取（`gameDirectory`）与写盘 | OptionsDialog.cs:20,65,111-116 | 读的是不存在的 `path`，`installed` 恒空 → 永不写盘（S1） |
| 2 | 安装目录校验（`Versions` + `SC2_x64.exe`）与失败提示 | OptionsDialog.cs:66-72 | 只有盘符正则，探测的还是旧路径（S2） |
| 3 | 旅程内「菜单 → 设置」入口 | OptionsDialog.cs:185 | `onSettings` 无人传，菜单项不渲染；顶栏多一颗恒禁用按钮（S3） |
| 4 | Esc 分层：先关浮窗、再关设置 | OverlayPanel.cs:61-66 | 全局 capture 直接退出设置（S4） |
| 5 | 主题/音量/音效应用即生效 | DisplayOptions.cs:81-85 | 只写无人读的 CSS 变量；deck 未调用（S5） |
| 6 | 无旅程时也能打开「控制台与运行日志」 | OptionsDialog.cs:163-168 | 加了一道拒绝门，且顶层路由拼出 `/session//console`（M7） |
| 7 | 「当前旅程允许自由选关」的战斗锁禁用 | OptionsDialog.cs:87-88 | 缺 `disabled`（M6） |
| 8 | `slay_install.before-directory-selection.json` 一次性备份 | OptionsDialog.cs:111-115 | 注释说后端做，后端没做（M10） |
| 9 | 页签 34px 行高 / 6px 间距 / 选中 SemiBold | OptionsDialog.cs:14-17,33,53-56,95 | 页签被 flex 撑满；选中无加粗（M1、L1） |
| 10 | ComboBox / CheckBox / Slider 的 SettingsStyles 皮肤 | SettingsStyles.xaml:3-51 | 全部是 Fluent 原语（M2-M4） |
| 11 | 原生目录选择框（FolderBrowserDialog） | OptionsDialog.cs:67 | 改为粘贴路径（平台差异，**待确认**是否接受；但校验不能一起丢） |
| 12 | 窗口几何（模式/分辨率/位置）与帧率、动画开关的真实套用 | DisplayOptions.cs:63-86 | Web 无宿主，只写盘（M11，**待确认**产品取舍） |

---

### 附：核对到的「一致」项（不算发现，供其它审计对齐）
- 默认值：`DisplayOptions.cs:11-17` ↔ `display.ts:7-64`（8 档分辨率、7 档帧率、4 个键位、32/20 音量、主题 terran）全部一致。
- 读配置的容错语义（`Pick/Number/Flag/Clamp`、快捷键正则、非法值回落默认）`DisplayOptions.cs:19-38` ↔ `display.ts:76-110` 一致；键位手势转换 `:47-58` ↔ `display.ts:133-159` 一致（含「无 Ctrl/Alt 的普通字母不接受」「Escape 只对 menu 特例」）。
- 写回字段名与合并策略 `DisplayOptions.cs:39-45` ↔ `display.ts:113-127` 一致。
- 页签集合与顺序、开发者页的条件出现、画面/音量/快捷键/控制台四页的控件与文案、`OptionsDialog.cs:126` 的默认页「画面」、15 秒确认框的 200ms 轮询与文案，均与基线同构。
- 浮窗外壳（`800×550` 上限、`Margin 18`、`#06121F` 底、标题 20px/600/`#BCDFF4`、`DockPanel Margin 17`、panel 皮肤）与 `OverlayPanel.cs:16-24` + `BridgeWindow.xaml:49` 对齐（尺寸语义见 M9）。
