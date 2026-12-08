

## 8. 决策（lead 裁定，2026-12-07）

> **已过期**：本节及全篇的**视觉规格**（尺寸、颜色、控件皮肤、间距）在美化阶段不再具有约束力，
> 详见 [AGENTS.md](../../AGENTS.md#当前阶段美化2026-12-起)。本文件保留作历史记录：
> 其中关于**路由、帧/动作字段、浮窗与 Esc 语义、面板显隐**的部分仍然有效。

### 8.1 路由（App.tsx 已接线，别再猜）

| 路径 | 屏幕 | 说明 |
|---|---|---|
| `/home` | home | 主菜单 |
| `/setup` | setup | **新建旅程**。setup 屏自己 POST /api/journeys，成功后 `navigate(\`/session/\${id}/route\`)` |
| `/saves` | saves | 读取旅程（列表 + 存档槽） |
| `/settings` | settings | 设置/选项（OptionsDialog + DisplayOptions） |
| `/session/:run/route|story|shop|inventory|facility|mengsk|primal|console` | 各屏 | 局内 |

「开始冒险」→ `/setup`；「读取旅程」→ `/saves`；「设置」→ `/settings`。**不要**再用假 run id 拼路径。

### 8.2 控件缺口（foundation 正在补，名称已定）

| 控件 | 来源 | 规格 |
|---|---|---|
| `FactionButton` | Facility.cs:42-87 | CommandSkin `<prefix>-btn-up/-over`；MinHeight 31、Padding 10,4、AliceBlue、SemiBold、Cursor Hand、禁用 opacity .45；悬停文字变白 |
| `DefaultAction` | BridgeWindow.xaml:11-15 隐式 Button 样式 | CommandSkin `sc2_ui_glues_bluebuttons_taskbarsmall*`；Padding 18,10、Margin 0,0,6,0、#E6F5FF（禁用 #8999A4） |
| `ProgressBar` | Facility.cs:422-426 / :498 | 高 6 / 高 5 两种，Foreground accent、Background #122622 / #161A24 |

在它们导出之前，各屏**保留本地 provisional 实现并标 `// provisional: 待 src/ui 导出 FactionButton（Facility.cs:42-87）`**，
之后一条 import 换掉。命名规则：局部件必须以屏名做前缀（如 `MengskFrame`），**禁止**叫 `FacilityFrame` 这种跨屏通用名，
以免同屏内重复声明。

### 8.3 协议类型缺口（foundation 正在补）

- `MengskSlot.policy: string | null`（session.py:530，卸下必须发 null）
- `BriefingFrame`：canSkip / floorToken / race / sector / floor / difficulty / kind / reward / credits / factors / equipment / events / checkpoints（session.py:220-226）
- `ChoicesFrame`：navigation / refresh / drops / unit / briefingTitle / briefingStory；options[] 的 quality / rarity / color / group / icon / available / disabled
- `FacilityFrame`：照 facility.py:89-143 的 snapshot

各屏此前在本地声明的类型**保留**，等 frames.ts 补齐后改成 import。

### 8.4 素材

真图集在 `D:/tmp/bsp1/SlayTheStarCraft_v1.3.0/slaythestracraft启动器/Runtime/Archipelago/slay_assets`
（icons 400+、planets 43、item_btn_icons.json）。由 `scripts/sync-assets.py` 同步到 `apps/web/public/assets`。
`commanders/`、`sounds/`、`changelog.json` 仍然不存在 → 继续走 AssetImage 占位，不做特例。

### 8.5 顶栏

`RaceDock`（BridgeWindow.xaml:470）是全局 54px 常显，**由 screens/route 的 Hud.tsx 提供并被其他屏复用**。
mengsk 屏顶部的「帝国财政/帝国政策」两页切换暂留屏内；等 Hud 提供插槽后合并。
