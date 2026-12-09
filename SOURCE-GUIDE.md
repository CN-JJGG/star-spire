# 源码指引 —— 移植前必读

> 这一页回答一个问题：**这个客户端到底该按哪份代码移植。**
> 读完再动手，不要凭印象找文件。

## 0. 一句话

**行为与协议**的权威是 `基线源代码/Desktop/` 里的 33 个 `.cs` 与 4 个 `.xaml`，
以及 `基线源代码/Archipelago/` 里的那些 `.py`。
其余目录要么是游戏内容，要么不是这个客户端的界面。

> **界面已进入美化阶段（2026-12 起）**：视觉不再要求与基线一致，设计稿是唯一依据。
> 本页与 `Desktop/*.xaml` 现在用来读**行为**（路由、状态机、键盘、浮窗语义、字段），
> 不再用来量像素。见 [AGENTS.md](AGENTS.md) 的「当前阶段」。

## 1. `基线源代码/Desktop/` —— 启动器源码（真正的工程）

它是一个完整的 C# 工程，不是任何形式的二次加工产物：

```
Launcher.csproj   net7.0-windows / UseWPF=true / AssemblyName=星际尖塔
根目录            33 个 .cs + 4 个 .xaml
```

### 1.1 四个 XAML —— 结构与样式的权威

| 文件 | 大小 | 内容 |
|---|---|---|
| `BridgeWindow.xaml` | 65,453 B | 主窗口整棵树：`MainViews` 三行、七个面板、54 顶栏、`RaceDock`、`ToolsOverlay`、各 `ToolWindow` 的 `ControlTemplate` |
| `PrimalChamber.xaml` | 15,229 B | 原始进化腔：mast / 页签行 / Work 三列 / 底栏 |
| `SettingsStyles.xaml` | 5,289 B | 设置页样式 |
| `MenuStyles.xaml` | 2,994 B | 菜单浮窗样式 |

> 这几个 XAML 里的属性值形如 `TypeConverterMarkupExtension`（值在配套资源表里）。
> **层级只看 XAML 的元素嵌套；具体数值去 `.cs` 里找赋值语句，或读配套资源表。**

### 1.2 三十三个 `.cs` —— 行为与数值的权威

| 文件 | 字节 | 负责 |
|---|---|---|
| `BridgeWindow.xaml.cs` | 12,416 | 主窗口：帧分发、面板显隐、键盘处理 |
| `HomeMenu.cs` | 11,860 | `Landing` 主菜单与右侧控制台四页 |
| `CommanderLobby.cs` | 24,066 | `OfficerPage` 选指挥官页 |
| `CommanderStage.cs` | 7,414 | 选角页 3D 舞台 |
| `JourneySetup.cs` | 3,670 | 旅程信息与难度入口 |
| `CustomDifficulty.cs` | 8,063 | 自定义难度浮窗 |
| `RouteChart.cs` | 13,424 | 星图：节点定位、连线、缩放、拖拽平移 |
| `RouteNode.cs` | 6,891 | 单个星图节点 |
| `RouteHud.cs` | 7,364 | 54 顶栏 |
| `Encounter.cs` | 13,428 | 事件场景（星图内容格里那一块） |
| `Briefing.cs` | 6,733 | 战前简报（三页签） |
| `RewardCards.cs` | 6,994 | 奖励卡与军需补给点 |
| `Market.cs` | 20,160 | 商店（左 264 / 右 `*`、三段货架、卡片宽度计算） |
| `Bag.cs` | 10,793 | 军备库与图鉴 |
| `Facility.cs` | 33,381 | 设施族（六指挥官、94 高头部条、两栏星数比） |
| `MengskStatecraft.cs` | 38,804 | 蒙斯克：设施 / 帝国财政 / 帝国政策 |
| `PrimalChamber.xaml.cs` | 46,654 | 原始进化腔（三页签、46×46 瓦片、每表达 5 格） |
| `PrimalPreview.cs` / `PrimalSurface.cs` / `OrbitPlanet.cs` / `PreviewEnvironment.cs` | 5,346 / 1,129 / 4,504 / 1,066 | 3D 预览 |
| `DeveloperMarket.cs` | 5,502 | 开发者全商品商店 |
| `OptionsDialog.cs` | 14,894 | 启动器设置 |
| `DisplayOptions.cs` | 5,626 | 画面选项 |
| `SaveBrowser.cs` | 6,249 | 存档浏览（左侧分组 + 二级列表 + 右侧预览） |
| `CommandDeck.cs` | 6,323 | 控制台 / 命令台 |
| `MenuPlate.cs` | 2,540 | 菜单浮窗 |
| `OverlayPanel.cs` | 3,624 | 所有浮窗的公共实现：记焦点、弹性栈、Esc 关栈顶、焦点还原 |
| `CommandSkin.cs` | 5,319 | 九宫格皮肤渲染：`GetSlices` 切片 / `DrawCaps` 画边 |
| `NativeIcon.cs` | 853 | 原生图标 |
| `WikiWindow.cs` | 4,571 | 资料 / Wiki 窗 |
| `CampaignRuntime.cs` | 4,498 | 战役运行时桥 |
| `Landing.cs` | 2,563 | 主菜单壳 |

### 1.3 `Desktop/` 里不是界面源码的东西

| 项 | 是什么 |
|---|---|
| `bin/`（1,181 MB）、`obj/`（75 MB） | 构建产物（dll / exe / 生成的 `.baml` / NuGet 中间文件），`dotnet build` 可重新生成 |
| `BattleUI/` | **SC2 游戏内的战斗界面**（`.SC2Layout` / `Hud.galaxy` / `NoticeStyle.xml` / `effects.py`），与启动器界面无关 |
| `Theme/` | 贴图资源（`Blizzard/**`）；取图可以，不要当布局依据 |
| `Vendor/` | 第三方依赖（WebView2 等） |
| `generate.py` | 通过 `Link` 指向 `../Archipelago`，真源在那边 |

## 2. `基线源代码/Archipelago/*.py` —— 协议与数据

`Launcher.csproj` 把这些文件 `Link` 进产物，它们就是启动器配对的服务器侧：

```
session.py  generate.py  shop.py  facility.py  inventory.py  rewards.py
route_view.py  event_copy.py  primal_chamber.py  journey_saves.py  supply_cache.py
```

**凡是「帧里有哪些字段」「某个动作发什么」的问题，读这些文件。**

## 3. 不是这个客户端界面的源码（读之前先确认）

| 路径 | 是什么 |
|---|---|
| `*.kv`、`slay_*_ui.py`（`slay_command_ui.py` / `slay_theme.py` / `slay_display.py` / `slay_console.py` / `slay_dehaka_ui.py` 等）、`kvui.py`、内置 kivy | **Kivy 旧界面，已从仓库删除**（去 Kivy 化）。只在旧副本 / 基线里还能看到；它的绘制层、`ModalView`、16px 边框、卡片度量与 `Desktop/` 这套 WPF 客户端没有关系 |
| `desktop/BattleUI/`（同上 §1.3） | SC2 游戏内战斗界面 |
| `基线源代码/星际尖塔重构版 (1)/` | 旧项目的一份副本（含 `slay_*.py` 与 `BattleUI/`） |
| `Desktop/bin`、`Desktop/obj` | 构建产物 |

## 4. 移植硬规则

1. **层级看 `.xaml`，行为与数值看 `.cs`，协议看 `Archipelago/*.py`。** 冲突时按这个顺序。
2. **一个源码控件对应一个前端控件。** 源码里的控件各有一套模板与皮肤：
   `NodeButton`、`ItemAction`、`UnitCardAction`、`MiniAction`、`LobbyListItem`、`OfficerTile`、
   `InfoSkin`、`UnitSkin`、`SupplySkin`、`BlueAction`、`GoldAction`、`SettingsTab`、`SettingsTabSelected`、
   `SectorTab`、`RouteDestination`、`OverlayFrame`、`Strip`、`Caption`、`Tile`、`CatalogPan`、`ShelfScroll`、`MenuLink`。
   **不要用一个通用按钮去顶替多个控件。**
3. **不自造装饰。** 圆角 / 发光 / 描边环 / 渐变 / 颗粒 / 切角，每一条都要能在源码里指到出处。
4. **尺寸 1:1。** `Width=320` 即 `320px`，不乘系数。
5. **字体只有一个：`Microsoft YaHei UI`。** 根字号 **13.5**，`ToolTip` 为 **14**。
6. **浮窗行为照 `OverlayPanel.cs`：** `Show()` 记焦点并禁用主视图；`Close()` 弹栈，栈空时放开并还原焦点。
   **Esc 关闭最上层浮窗**；没有浮窗时 Esc 才是「打开菜单」（见 `BridgeWindow.xaml.cs` 的 `OnKeyDown`）。
7. **页内面板不是模态。** `Market` / `BagPanel` / `FacilityPanel` 是 `MainViews` 的兄弟，
   `RowSpan=2` + `Margin 0,54,0,0` 主动让出 54 顶栏；`RaceDock` 是 `Grid.Row=2` 常显。
8. **结论都要带行号。** 拿不到行号就写「待确认」，不要写成事实。

## 5. 上手顺序

```bash
less "基线源代码/Desktop/BridgeWindow.xaml"       # 1) 主窗口的树
less "基线源代码/Desktop/BridgeWindow.xaml.cs"    # 2) 帧分发、面板显隐、键盘
less "基线源代码/Desktop/OverlayPanel.cs"         # 3) 浮窗基础设施
less "基线源代码/Desktop/CommandSkin.cs"          # 4) 九宫格皮肤
less "基线源代码/Desktop/Market.cs"               # 5) 具体某一屏
less "基线源代码/Archipelago/shop.py"             # 6) 对应协议
```

## 6. 目录

```
star-spire/                        新开发在这里进行（仓库只留指引，6 MB）
├── SOURCE-GUIDE.md                本文件
├── AGENTS.md                      指向本文件的最短入口
├── README.md
└── LICENSE

../基线源代码/
├── Desktop/                       ✅ 启动器源码（33 个 .cs + 4 个 .xaml）
├── Archipelago/                   ✅ 协议与数据
├── Backend/                       ⚠️ 与 Archipelago 重复的 Python 拷贝，优先用 Archipelago
└── Maps/                          ✅ 游戏内容

../_素材库/                        按需取，不进仓库（395 MB）
├── assets/                        贴图与图鉴（Theme/Blizzard、Wiki、BattleUI）
├── Runtime/                       Archipelago 与便携 Python
├── Theme/  BattleUI/  scripts/  payload/     SC2 侧内容
└── app/  Slay.py  Slay.cmd  metadata.json    宿主与入口
```

> **不要整批复制** `_素材库` 回来。需要哪一份就搬哪一份，用完不需要了再放回去。
