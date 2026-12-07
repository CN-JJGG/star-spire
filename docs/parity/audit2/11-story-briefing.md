# 战前简报 Briefing · 1:1 审计（只读 #11 story-briefing）

被审对象：`apps/web/src/screens/story/index.tsx`（`BriefGroup` / `Briefing` / 屏壳的叠层判定），连带 `screens/story/scene.ts`（`field` / `skinPrefix` / `itemArt`）、`apps/web/src/shell/panels.ts`、`shell/status.ts`、`protocol/frames.ts`。
基线：`../基线源代码/Desktop/Briefing.cs`、`BridgeWindow.xaml`（135-170 简报面板、16-17 按钮样式、42-43 页签样式）、`BridgeWindow.xaml.cs`（30-40 点击/悬停音、66-116 帧分发、126 启动、160 刷新）、`OptionsDialog.cs:14`（ActionButton）、`OrbitPlanet.cs`、`DisplayOptions.cs`、`RouteHud.cs`；协议 `../基线源代码/Archipelago/session.py`（210-226 简报帧、81-90 跳关校验、635-687 分发）。
方法：逐行对读 + 数值/字符串逐项比对；未运行 GUI、未构建、未开浏览器。

## 结论

三页签、分组卡与左侧色条、军费明细的四段文案、难度映射表、按钮几何与「开始任务 / 跳过战斗」的置灰一次性锁、`windowed` 取值来源都逐项对上；**但简报层不是全窗口模态（顶栏与 RaceDock 仍可见可点）、战斗锁 `deck.SetBattle` 在前端根本没接线、启动遮罩是基线没有的臆造物、被拒启动没有任何提示** —— 属于「截图看着像、用起来不像」的一类偏差，另有 12 处轻微数值/兜底差异。

### 已核对通过（记录结论，不计入问题）

- 三页签：标签数组 `任务情报 / 本关战斗效果 / 检查点奖励`（`Briefing.cs:38` ↔ index.tsx:436）、选中样式 `SettingsTabSelected`/`SettingsTab`（`Briefing.cs:47` ↔ :592-602，ui/tabs.tsx:25/56）、每份新简报重置到「任务情报」（`Briefing.cs:37-40` ↔ :489-492）。
- 分组卡：组标题 `标题　数量`、SkyBlue 17、Margin 0,9,0,5（`Briefing.cs:49-50` ↔ :444-445 与样式 :225-226）；卡片外框 Margin 0,0,0,6 + `-card` 皮肤 + 左侧 3px 色条（left 3 / top 4 / bottom 4 / r1.5）+ Padding 14,9,11,9（`Briefing.cs:68-72` ↔ :462-473 与样式 :227-230）；名称 14 SemiBold 白、状态 12 LightSteelBlue #B0C4DE、说明 #C4DCEA 且 Margin 4（`Briefing.cs:65-67` ↔ :468-470 与 :233-235）；图标 34×34 + 右 10（`Briefing.cs:61` ↔ :466）。
- 色条取值：`#80D7B5` 祝福 / `#EE967F` 诅咒且非祝福补「　·　严重度 N」（`Briefing.cs:54-57` ↔ :456-459），事件 `#7DBBD2`、遗物 `#DFC481`、检查点 `#719ABC`（`Briefing.cs:78-82` ↔ :605-621）全部原文一致。
- 检查点三组标题 `主要目标 / 次要目标 / 挑战目标`、`检查点奖励　…`、`已完成/未完成`（`Briefing.cs:53/82` ↔ :437/451-454）。
- 军费明细四段（含全角空格与「 × 25 = 」）：`基础军费／因子严重度／其他调整`，且 adjustment==0 时不加最后一行（`Briefing.cs:34-36` ↔ :519-528 与 :589）。
- 难度映射表 `starter/easy/medium/hard/very_hard → 入门/简单/中等/困难/极难`、前缀 `关卡难度　`（`Briefing.cs:32-33` ↔ :438/580）。
- 左卡：DockPanel Margin 20、MissionPlace 顶、标题 28 Bold #F1F8FF、英文 #89AECB MT5、chips 15.5 #C4E5F5 MT8、星球区 Margin 18（`BridgeWindow.xaml:144-150` ↔ :559-577 与样式 :203-210）；背景星野 .55 + `-card` 皮肤 .65（xaml:145-146 ↔ :560-565）。
- 右栏：Margin 14,10,18,12（xaml:151 ↔ :212）；军费条 Padding 12,8 / `#88091A28` / 边 `#395F7A` / r3（xaml:153 ↔ :215）；金额 24 Bold #F4D793 + 「胜利军费」12 #ACC8DA + 22×22 矿图标（xaml:156-158 ↔ :583-587）。
- 底栏：Height 46、`1* / Auto / 2*`、Margin 0,12,0,2、返回航线 BlueAction / 跳过战斗 BlueAction MinWidth 108 / 开始任务 GoldAction（xaml:163-168 ↔ :628-642）；按钮皮肤 Padding 9,4 · Margin 0,0,3,0 · MinWidth 62 · 禁用 opacity .55（xaml:16-17 ↔ ui/actions.tsx:88-115、tokens.css:13）。
- 「开始任务 / 跳过战斗」点击即双向禁用、只有新简报才放开（`Briefing.cs:22/40/43-44`、`BridgeWindow.xaml.cs:126` ↔ :535-548 与 :639/:633），**置灰这一条本身是对的**（遮罩另见 M1）。
- preview 时开始任务禁用（`Briefing.cs:40` ↔ :639）；跳过战斗仅在 `canSkip` 为真时出现（`Briefing.cs:21` ↔ :632）。
- `windowed` 来源：`displayOptions.GameWindowed` ← 配置 `slay_display.game_windowed`（`DisplayOptions.cs:31/41`、`BridgeWindow.xaml.cs:126` ↔ :504-517 的 `api.config("slay_display").game_windowed`）；launch 必带 windowed 才会跳过二次简报（session.py:667/676-685）。
- 简报收起时机：route 帧与会话结束（`BridgeWindow.xaml.cs:69/121` ↔ :951-955 的 seq 判定）；Esc 基线在简报里没有处理（只有 Encounter.cs:181-188 的场景有），前端同样没有 —— 一致。
- 皮肤前缀：`dockRace` 的 protoss/zerg→protoss/swarm、其余 terran（`Briefing.cs:23/69`、`RouteHud.cs:62` ↔ scene.ts:65-69）。

## 严重

### S1 简报不是全窗口模态：顶栏与 RaceDock 在简报期间仍然可见可点
- 前端：简报渲染在 story 屏的**内容格**里 —— index.tsx:1011 放在 `s.content`（:1004-1012）内，根层 `briefingRoot` 是 `position:absolute; inset:0`（:194），只能铺满 content；而同一个屏在简报期间照旧渲染 54px 顶栏 `<Hud>`（:989-1003）与 51px `<RaceDock>`（:1014-1022，条件是 `route && !room`，简报时 room 为 undefined）。
- 基线：`BridgeWindow.xaml:50` 根 Grid 三行（`* / Auto / Auto`），`Route` RowSpan=2（:52）、`RaceDock` Row=2 高 51（:466）、`BriefingPanel` **RowSpan=3 + Panel.ZIndex=4**（:135）—— 简报盖住顶栏、内容格与底部导航；且 `ShowBriefing` 只把它设 Visible（`Briefing.cs:40`），不关 Route 但已完全遮住。
- 应该是：简报层要提到与 HUD 同级（或全窗口）并压住 54+51，content 内的可点区域应为 0。现状后果：① 简报期间还能点控制台/存档/背包/菜单与底部六个导航，发出去的 action 在基线里是不可能的；② 简报可用高度被顶栏 54 + 底栏 51 吃掉，`maxHeight:900` 永远达不到，1280×810 窗口下实际只有 ≈705 高，卡片区比基线矮一截。
- 旁证：`shell/panels.ts:35-38` 自己给 `briefing` 记的是 `{top:0,bottom:0}`（全窗），但 `panelBox` 目前只有测试在用（`__tests__/shell.test.ts:96`），story 屏并没有按它铺层。

### S2 战斗锁 `deck.SetBattle` 没有接线：开始任务后 BGM 与音效照常
- 前端：`shell/status.ts:54-59` 写了 `nextBattleLock`（route.running / launch.accepted），但全仓只有 `__tests__/shell.test.ts` 引用；`useAudio` 暴露了 `setBattle`（audio/useAudio.ts:48/74-77），story 屏没有 import 音频层（index.tsx:1-23），`masked` 只是画了个遮罩（:962）。
- 基线：`BridgeWindow.xaml.cs:72` 每个 route 帧 `deck.SetBattle(running)`、`:115` launch 帧 `deck.SetBattle(accepted)`；`CommandDeck.cs:105-125` 的 `SyncPlayback` 在 battle 时暂停 ambience 且 `foreach cues p.Stop()`，即「进战斗=全场静音」。
- 应该是：收到 route 帧 / launch 帧时把锁灌进音频 deck 与 UI（按钮禁用同理），关卡启动后音乐立即停。现状：开始任务后背景音乐和按钮音继续响，与基线相反。

## 中等

### M1 启动遮罩是基线没有的臆造物，并且把「返回航线」一起挡住
- 前端：index.tsx:237-239 的 `mask`（z-index 5，rgba(2,8,16,.72)）+ :646-651 的「关卡启动中或进行中」+ :962 的 `masked`（launch.accepted===true 且 seq 更新）。注释自称照 `BridgeWindow.xaml.cs:115`。
- 基线：`BridgeWindow.xaml.cs:115` 只做两件事 —— `deck.SetBattle(accepted)` 与（accepted=false 时）错误音 + 提示；**没有任何遮罩、没有状态文案**（状态条 `Status` 只在 route 帧 :92 写）。启动被受理后简报原样留在原地直到下一帧。
- 应该是：去掉这层全盖遮罩（或至少不盖住左下「返回航线」—— 基线该按钮在启动后仍可点，其 Click 是 :165 → :160 发 refresh）。现状：受理瞬间整块简报（含返回航线）变不可点，且多出一句基线没有的文案。

### M2 启动被拒没有任何反馈（提示 + 错误音都缺）
- 前端：launch 帧只用于 `masked`（:962），`accepted=false` 时什么都不做；两个按钮因 `busy` 一直是禁用（:633/:639），简报留在原地。
- 基线：`BridgeWindow.xaml.cs:115` —— `if(!accepted){ deck.Click(ClickCue.Error); ShowNotice("当前无法启动该关卡。"); }`。
- 应该是：accepted=false 时弹「当前无法启动该关卡。」并播 `ui_error`。现状：玩家点「开始任务」后按钮灰掉、没有任何解释，只能退回去点「返回航线」。

### M3 简报全程没有音效（打开 / 开始 / 返回 / 切页 / 悬停 / 出错）
- 前端：story 屏没有音频调用（index.tsx:1-23 的 import 表里无 `useAudio`/`../../audio`）；同期 facility、mengsk 等屏都用 `deck.click(...)`（如 facility/parts.tsx:259/294）。
- 基线：`Briefing.cs:24` `deck.Click(ClickCue.Zoom)`（打开简报，`starmap_zoom`）；`BridgeWindow.xaml.cs:33` `ConfirmBattle ⇒ ClickCue.Launch`（`launch_mission`，且**先 return**，不落 Push）；`:34-36` 其余按钮 Push/Navigation/CommandCard；`:38-40` 任何启用按钮悬停 Hover；`:115` 被拒 Error。对应音表在 audio/README.md:36-41 已备好。
- 应该是：挂上 `useAudio()`，打开简报播 `zoom`、开始任务播 `launch`、返回/切页播 `push`、悬停播 `hover`、被拒播 `error`。现状：整屏静音，与基线的手感差一个量级（此项与 S2 是两条独立缺口）。

### M4 星球退化成静态图片：3D 球体、光照、大气辉光、自转全缺
- 前端：index.tsx:568-571 —— `<AssetImage path={planet} fit="cover" />`，样式 `height:86%; aspectRatio:1/1; maxWidth:100%`（:207），注释自认「静态等价物，不转」。
- 基线：`OrbitPlanet.cs:10-40` —— `Viewport3D` + 球面 `GeometryModel3D` 贴行星图、`DirectionalLight(151,182,212)` 斜射、半径 0.945-0.986 的环形大气辉光（OpacityMask 线性渐变）、`AxisAngleRotation3D` 约 60fps 自转；尺寸 = `min(w,h)*0.86` 的正方形（`Briefing.cs:16-18`）；运动条件是 `IsActive && AnimateMenu`（`Briefing.cs:31`）。
- 应该是：至少还原「圆形裁切 + 大气光环 + 亮暗面」，转动可降级但需在交付说明里明写；现状是正方形 JPG 直接铺在卡里，气质与基线差最明显的一处。另外 `maxWidth:100%` 在容器高宽比 <1 时会把方块压成矩形（aspect-ratio 失效），与基线的正方形取小边不符。

## 轻微

### L1 难度未知值兜底用「原始串」，基线用「归一化串」
- 前端：index.tsx:580 `DIFFICULTIES[difficulty] ?? field(frame.difficulty)`。
- 基线：`Briefing.cs:33` `_ => difficulty` —— 兜底的是已 `Trim().ToLower().Replace(' ','_').Replace('-','_')` 的串。
- 应该是：`?? difficulty`（归一化后的值）。现在遇到未收录难度时，基线显示 `custom_hard`、前端显示 `Custom Hard`（未 trim 时还带前后空格）。

### L2 难度归一化的替换范围比基线宽
- 前端：:529 `/[\s-]/g`（把所有空白含制表符、全角空格都换掉）。
- 基线：`Briefing.cs:32` 只 `Replace(' ','_')` 与 `Replace('-','_')`（仅半角空格与连字符）。
- 应该是：`/ [\-]/g` 两个字符。只在异常难度串上可见，属精度问题。

### L3 简报不滚回顶部（切页签、换下一份简报都不回）
- 前端：切 tab 只有 `setTab`（:592-602），`briefScroll`（:604）保留 scrollTop；新简报只重置 tab 与 busy（:489-492），组件不重建，滚动位置延续。
- 基线：`Briefing.cs:48` `BriefScroll`/`MissionScroll.ScrollToTop()` 在每次 `DrawBriefing` 都执行（切页与开新简报都走这里）。
- 应该是：切页签与 `frame.seq` 变化时把卡片区滚回 0。

### L4 头部 50px 行与 3px 分隔线的位置不对
- 前端：:198 `briefHead`（height 50 + margin-top 6 + justify-content center）+ :554-557 标题与图片同一列居中。
- 基线：`BridgeWindow.xaml:138-142` —— 行高固定 50，DockPanel Margin 18,6,18,0，分隔图 `DockPanel.Dock="Bottom"` 贴底，标题在剩余 44px 里垂直居中。
- 应该是：分隔线贴 50px 行的底边；现在整列居中使 3px 线约上浮 10px，且 head 实际占 56px（margin 加在 50 之外），正文整体比基线低 6px。

### L5 MissionPlace 兜底「任务航线」是前端加的
- 前端：:567 `(field(frame.sector) || "任务航线") + " / 第 N 层"`。
- 基线：`Briefing.cs:26` 只拼 `sector + " / 第 " + floor + " 层"`，sector 为空就是空。
- 应该是：`field(frame.sector) + " / 第 … 层"`。服务端 `session.py:218` 本来就兜底「任务航线」，所以只在字段缺失/空串时可见 —— 但那是前端自造的分支。

### L6 检查点分组标题越界时给空串，基线是抛异常
- 前端：:619 `CHECKPOINT_LABELS[index] ?? ""`。
- 基线：`Briefing.cs:82` `labels[i++]`，超过三组直接 `IndexOutOfRangeException`（被 `Guard` 兜成提示）。
- 应该是：正常数据只有三组，两边等价；记录差异即可，不建议改成抛错。

### L7 缺图图标仍画占位框，基线是不画
- 前端：:466 `row.icon ? <AssetImage ... width={34} height={34} />`，缺图时 AssetImage 退成 34×34 的 `#0B1C2E` + `#395F80` 占位（ui/AssetImage.tsx:33-49）。
- 基线：`Briefing.cs:60` `if(icon.Length>0 && File.Exists(Path.Combine(Assets,icon)))` —— 文件不存在就**不加**这个 Image。
- 应该是：先判存在再画，否则缺图卡片会比基线多一个空框（布局也会右移 44px）。

### L8 「跳过战斗」缺 ToolTip
- 前端：:632-635 只有文案与点击。
- 基线：`BridgeWindow.xaml:166` `ToolTip="直接结算本关胜利和胜利奖励"`。
- 应该是：补同文案的提示（`GameTooltip`/`title`），玩家否则不知道这一下会结算胜利与奖励。

### L9 缺 floorToken 时静默省略，基线一定带
- 前端：:543-546 只有 `typeof frame.floorToken === "number"` 才带，否则发不含该字段的 `skip_battle`。
- 基线：`Briefing.cs:44` `floorToken=briefing.GetProperty("floorToken").GetInt32()`（缺字段会抛，被 Guard 兜成提示）；服务端 `session.py:87` 要求 `type(floor_token) is int and floor_token == floor`，缺了就拒。
- 应该是：缺字段时不要发（或先提示「简报数据不完整」），不要静默发一条必被拒的请求。顺带：`protocol/actions.ts:196` 把 `floorToken` 声明成 `string`，与实现（int）不符，story/actions 两处已各自绕过，建议校协议类型。

### L10 windowed 初值竞态：配置没回来就点「开始任务」会按 false 发
- 前端：:484 `useState(false)`，:505-517 异步读 `slay_display`，读回前按钮已可点（:639 只看 busy/preview）。
- 基线：`BridgeWindow.xaml.cs:126` 直接读内存里的 `displayOptions.GameWindowed`（`DisplayOptions.cs:31` 启动时已从配置读好），不存在未初始化窗口。
- 应该是：配置未回填前禁用开始任务，或把 windowed 放进会话级配置缓存（settings 屏已在启动时读过一次）。影响：慢网/首次打开时可能以窗口化模式启动全屏任务。

### L11 协议类型漂移：`BriefingFrame.credits` 声明成 number
- 前端协议：`protocol/frames.ts:165` `credits: number`，:157 `floorToken: number`，:149 `preview: boolean`。
- 实现：`session.py:226` `credits` 是对象（`base/severity/factor/adjustment`，由 `mission_model` 出），story 屏因此另写了 `BriefingX`（index.tsx:51-72）。
- 应该是：把 `BriefingFrame.credits` 改成对象类型（结构照 :67），否则任何用 `BriefingFrame` 的消费方（含以后的测试/夹具）都会拿到错类型，且 `pnpm check:protocol` 抓不到这种对象/数字级差异。

### L12 更新的 choices 帧会让简报消失（待确认）
- 前端：:961 `shownBriefing = visible && briefing && briefingSeq > choicesSeq` —— 只要来了更新序号的 choices，简报就不渲染。
- 基线：简报面板只在 route 帧（`BridgeWindow.xaml.cs:69`）与会话结束（:121）收起；`ShowRoom`（:132-154）不碰 `BriefingPanel`，且 ZIndex=4 的简报仍压在 Room 之上。
- 应该是：与基线一致地「只由 route 帧收起」。现状把「叠层先后」当成了「互斥」。
- 待确认：正常流程里服务端不会在简报未决时发 choices（`session.py:667-675` 简报后 continue），是否会出现这种帧序需按真实对局确认；若确实不可能，本条降为记录。

## 缺失项清单

| # | 缺什么 | 基线依据 | 现状 |
| --- | --- | --- | --- |
| 1 | 简报的全窗口模态层 | `BridgeWindow.xaml:135` RowSpan=3 / ZIndex=4 | 只在 content 内铺（index.tsx:194/1011），顶栏与 RaceDock 可点（S1） |
| 2 | 战斗锁 `deck.SetBattle` | `BridgeWindow.xaml.cs:72/115`、`CommandDeck.cs:105-125` | `shell/status.ts:54` 有纯函数但无人调用（S2） |
| 3 | 简报音效五连（zoom/launch/push/hover/error） | `Briefing.cs:24`、`BridgeWindow.xaml.cs:33-40/115` | story 屏零音频（M3） |
| 4 | OrbitPlanet 3D 球体 + 大气辉光 + 自转 | `OrbitPlanet.cs:10-40`、`Briefing.cs:16-31` | 静态 JPG（M4） |
| 5 | 启动被拒的提示与错误音 | `BridgeWindow.xaml.cs:115` | 无任何反馈（M2） |
| 6 | 每次重绘简报的 ScrollToTop | `Briefing.cs:48` | 无（L3） |
| 7 | 「跳过战斗」ToolTip | `BridgeWindow.xaml:166` | 无（L8） |
| 8 | 分组卡图标的 File.Exists 判定 | `Briefing.cs:60` | 缺图也画占位框（L7） |

## 未核对 / 风险

- 未跑 GUI、未构建，所有「可见可点」「高度被吃掉」的结论都从 DOM 层级与样式推得，建议在 1280×810 下截一张简报图核对 S1/M4。
- `apps/web/public/theme` 是指向基线主题目录的链接，OPS 不跟随软链，本审计未能逐个确认 `ui_battlenet_glue_campaign_panelborder.png`、`ui_screens_zeratul_prologue_starfield_generic_diff.png`、`Factions/icon_minerals.png`、`Planets/*.jpg`、`mediumbluebutton_*`、`mediumorangebutton_*`、`row-normal/row-hover/row-selected` 的存在；`apps/web/dist/theme` 里这些文件都在，按构建产物判断可用。
- 军费明细里「 × 25 」是硬编码常量（`Briefing.cs:35`），服务端若改权重此处两边会一起错，本审计只记录它确实是照抄。
