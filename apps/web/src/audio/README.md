# 音频层 —— CommandDeck 的移植

> 权威：`基线源代码/Desktop/CommandDeck.cs`（163 行）。本文每个结论都带那里的行号。
> 契约：PORT-CONTRACT §7 第 2 条 ——`sounds/*.wav` 缺失时静默跳过，照 `RegisterCue` 的 `if (!File.Exists) return;`。

## 文件

| 文件 | 对应 |
|---|---|
| `deck.ts` | `CommandDeck.cs` 整个类，一个方法对一个方法（平台差异写在文件头注释里） |
| `useAudio.ts` | 没有源码对应物：单例的 React 订阅壳 + 焦点事件（`BridgeWindow.xaml.cs:26-27`） |
| `index.ts` | 出口 |

## 用法

```tsx
import { useAudio } from "../../audio";

const audio = useAudio();
<BlueAction onClick={() => { audio.click("Push"); send(...); }} />
<div onMouseEnter={() => audio.click("Hover")} />   // Market.cs:201 / Facility.cs:146 / RewardCards.cs:34 / Bag.cs:111
```

`useAudio()` 返回 `{ click, setRace, setTheme, setLevels, setActive, setBattle, toggle, muted }`，全部打到**同一个**
`CommandDeck` 实例（`deck`），不各建 `<audio>`。要自己的实例用 `useAudioDeck(createDeck(base))`。

## 每个 Cue 的源码出处

`ClickCue` 九个（`CommandDeck.cs:7`），键由 `ResolveKey`（`CommandDeck.cs:135-146`）按 `currentRace` 选。

| Cue | ResolveKey 返回 | 音源 | CommandDeck.cs | 谁触发（源码行号） |
|---|---|---|---|---|
| `Push` | `push`（default 分支） | `assets/sounds/ui_pushbuttonselect.wav` | 145 / 43 | `BridgeWindow.xaml.cs:34-36` 的兜底分支 |
| `Navigation` | `nav` / `click_protoss` / `click_zerg` | `assets/sounds/ui_navbuttonselect.wav` 或 `theme/Audio/click_{protoss,zerg}.wav` | 143 / 44 / 49-50 | `BridgeWindow.xaml.cs:34`（Landing、RaceDock 祖先内的按钮）；`Facility.cs:251,302,322,348,383,492` |
| `CommandCard` | `card` / `click_protoss` / `click_zerg` | `assets/sounds/ui_commandcardbuttonselect.wav` 或 `click_*.wav` | 144 / 45 / 49-50 | `BridgeWindow.xaml.cs:35`（`Chart` / `DraftCards` 祖先内的按钮） |
| `Hover` | `hover_terran` / `hover_protoss` / `hover_zerg` | `theme/Audio/hover_*.wav`，**0.28×** | 137 / 80 | `BridgeWindow.xaml.cs:39`（任何启用的 Button，`Audio` 按钮除外）；`Bag.cs:111`、`Facility.cs:146`、`Market.cs:201`、`RewardCards.cs:34` |
| `Upgrade` | `upgrade_terran` / `upgrade_protoss` / `upgrade_zerg` | `theme/Audio/upgrade_*.wav` | 138 / 48 / 51 | `Facility.cs:455`、`Facility.cs:524` |
| `Launch` | `launch_mission` | `theme/Audio/launch_mission.wav` | 139 / 52 | `BridgeWindow.xaml.cs:33`（`ConfirmBattle` / `StartGame`，**先 return，不落 Push**） |
| `Reward` | `reward_reveal` | `theme/Audio/reward_reveal.wav` | 140 / 53 | `BridgeWindow.xaml.cs:141`（`layout=cards` 的抉择）、`Market.cs:159`（购买成功）、`DeveloperMarket.cs:73` |
| `Zoom` | `starmap_zoom` | `theme/Audio/starmap_zoom.wav` | 141 / 54 | `RouteChart.cs:47`、`RouteHud.cs:74`（切星区）、`Briefing.cs:24` |
| `Error` | `ui_error` | `theme/Audio/ui_error.wav` | 142 / 55 | `BridgeWindow.xaml.cs:115`（`launch.accepted == false`）、`Market.cs:162` |

门禁与回退，逐行照抄：

- 放行条件（`CommandDeck.cs:150`）：`!ready || Muted || !active || battle || !EffectsEnabled || EffectsVolume == 0` → 直接返回。
- 悬停节流（`CommandDeck.cs:151-156`）：`Environment.TickCount64` 差值 `< 75` 就丢；移植用 `Date.now()`。
- 找不到键（`CommandDeck.cs:157-159`）：先查 `ResolveKey` 的结果，再退回 `push`，两样都没有就什么都不播。
- 播放（`CommandDeck.cs:159-160`）：`Position = 0` 再 `Play()`。

## 音源表与「本机缺失」

| 目录 | 内容 | 本机 |
|---|---|---|
| `theme/Audio/*.wav` | `hover_terran/protoss/zerg`、`click_protoss/zerg`、`upgrade_terran/protoss/zerg`、`launch_mission`、`starmap_zoom`、`reward_reveal`、`ui_error` | ✔ 12 个全在（`Desktop/Theme/Audio`） |
| `theme/Music/*.mp3` | `terran` / `protoss` / `zerg` | ✔ 在（`Desktop/Theme/Music`） |
| `assets/sounds/*.wav` | `ui_pushbuttonselect` / `ui_navbuttonselect` / `ui_commandcardbuttonselect`（`slay_assets/sounds`） | ✘ 缺 —— 404 后该 key 从表里划掉 |

因此 **terran 的 Push 现在不响**（`push` 退回也是同一条缺文件），这就是源码在同样缺文件时的行为：
`RegisterCue` 不登记、`Click` 什么也不做。protoss / zerg 的 Navigation 与 CommandCard 落在
`click_protoss` / `click_zerg`，这两个文件在，所以种族不是 terran 时 Navigation 与 CommandCard 仍响。

## BGM

- `Theme/Music/{terran,protoss,zerg}.mp3`，循环（`CommandDeck.cs:42` 的 MediaEnded 归零再播 == `loop = true`）。
- 响的条件（`CommandDeck.cs:118`）：`audible && MusicVolume > 0`，其中 `audible = active && !battle && !muted`（`:107`）。
- `SetTheme`（`:64-72`）只在 track 变了才换源，并把 `playing` 归零后重跑 `SyncPlayback`；不改源就不会把正在放的曲子打断。
- 音量 = `MusicVolume / 100`（`:81`）。
- **静默降级**：`Theme/Music` 为空时 `play()` 被拒（NotSupported），只是没有 BGM，不报错、不影响音效。

## 偏好持久化

原版是 `%LOCALAPPDATA%/SlayTheStarCraft/desktop-muted` 文件（`CommandDeck.cs:20-22`；`Toggle` 里建目录、写/删，`:119-124`）。
WebView2 里换成 `localStorage`，语义一一对应：

| 原版 | 这里 | 语义 |
|---|---|---|
| 文件存在 == 静音 | `slay-starcraft:desktop-muted` 存在 == 静音，值是 `"1"`（`:119-122`） | `toggle()` 切换它 |
| `DisplayOptions`（`DisplayOptions.cs:14-16,28,30-32`） | `slay-starcraft:desktop-audio`，存 `{theme,sound,effects,volume,music}` | `setLevels` / `setConfig` 写；默认 terran / 32 / 20 / true |

读写都在 `try/catch` 里：隐私模式或配额满时设置只在本次会话生效，绝不往界面抛异常。

## 已知差异（平台限制，均已注释在代码里）

1. **File.Exists**：浏览器没有文件系统。`registerCue` 先登记、`error` 事件到了把该 key 作废，效果等于源码里那句 `return`。
2. **play() 异步**：`MediaOpened` 之后 `Play()` 失败在 WPF 里是同步异常；这里只有 Promise 的 reject，所以失败一律静默吞掉（源码失败也是什么都不做）。
3. **自动播放策略**：首次用户手势前 `play()` 会被拒。`AudioHost` 在首次 `mousedown` 时 `resume()`；源码（MediaPlayer）没有这个问题。
4. **悬停节流**：系统开了「减少动态效果」时 75ms → 1200ms（源码没有这条，无障碍补丁；关掉该设置即与源码一致）。

## 验收

```bash
cd apps/web && node node_modules/typescript/bin/tsc --noEmit   # 0 错
# 只查音频层：node node_modules/typescript/bin/tsc --noEmit --strict --jsx react-jsx  
#   --module ESNext --moduleResolution bundler --lib ES2022,DOM src/audio/index.ts
```

（`pnpm typecheck` 在本机会先跑依赖检查并因 `ERR_PNPM_IGNORED_BUILDS` 失败，所以我直接调本地 `tsc`；
两者的编译选项相同，`pnpm typecheck` 的脚本就是 `tsc --noEmit`。）
