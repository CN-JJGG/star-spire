# 关内存档 / 读档崩溃 —— 现场证据与结论（2026-12-11）

> 对象：`Maps/SlayZhCNRuntime/WoL/ap_the_outlaws.SC2Map`（不法之徒），SC2 `Base98370 / 5.0.15.98370`。
> 现象：游戏内保存后读取该存档，SC2 进程 ACCESS_VIOLATION 退出。

## 1. 崩溃点（5 份转储完全一致）

崩溃报告目录：`Documents/StarCraft II/GameLogs/<时间> TANGTIAN-ROG-SC B98370 Crash/`

| 时间 | 存档 | GameLoop | 崩溃地址 |
|---|---|---|---|
| 2026-12-10 21:51:25 | TESTSAVE | 156 | `SC2_x64.exe+0x9D964C` |
| 2026-12-10 23:24:21 | 不法之徒 | 96 | 同上 |
| 2026-12-11 08:38:05 | TSETSAVE2 | 95 | 同上 |
| 2026-12-11 08:46:57 | TSETSAVE3 | 59 | 同上 |
| 2026-12-11 08:50:18 | TSETSAVE4 | 88 | 同上 |

每份的 `<BlizzardError.Summary>` 都是 `ACCESS_VIOLATION reading from 0x0000000000000005`，
`ErrorType = ACCESS_VIOLATION (0xC0000005)`。

### 1.1 出错的指令（CodeBytes 直接给出）

```
1409D9635  cmp  BYTE PTR [1442A8D3A],0     ; 全局 BSS 标志
1409D963C  jne  1409D9642
1409D963E  xor  eax,eax                    ; 标志为 0 → 指针置 NULL
1409D9640  jmp  1409D964C
1409D9642  xor  edx,edx
1409D9644  movzx ecx,bl                    ; ecx = 槽位 0..15
1409D9647  call 140629F60                  ; 取槽位对象
1409D964C  movzx ecx,BYTE PTR [rax+0x5]    ; ← 崩溃：rax == 0
```

即：**引擎自己用一个全局标志决定「不查表」，把指针写成 0，然后照样解引用**。
`(byte[rax+5] - 1) <= 1` 成立时才把 `byte[rax+6]` 写进 `int[16]` 表（`0x144469170`），
循环上界 `cmp bl,0x10` —— 固定 16 个槽位。

`0x144469170` 这张 `int[16]` 表在整个二进制里只有 4 处引用
（`0x9D7E24 / 0x9D8529 / 0x9D962E / 0x9D9759`），都在同一段 UI/会话更新代码里；
清标志的函数在 `0x140640D80` 那一段（退出前 `mov BYTE PTR [1442A8D3A], r12b`）。

### 1.2 进入条件

崩溃函数 `0x14009D9550` 的前置判断：

```
call 14011C5D0                     ; 1) 就绪
cmp QWORD PTR [1447CF5F0],0        ; 2) 全局会话单例非空
mov eax,[1444690EC] ; (eax-5)<=2    ; 3) 状态 ∈ {5,6,7}
...
cmp QWORD PTR [rsp+30],0           ; 4) 64 位句柄非零
```

调用者是 `0x14013C6648`（一段每帧/状态切换都会跑的更新例程）。

## 2. 崩溃发生在「读档恢复」阶段

每次崩溃报告的 `Archives` 里，存档都以 **优先级 0 的 MPQ DataSource** 出现：

```
0  1  MPQ  C:\Users\ROG\Documents\StarCraft II\Saves\Multiplayer\TSETSAVE4.SC2Save
```

并且 `GameLoop` 记录的是**存档里那一刻的 loop**（59/88/95/156），不是崩溃时的实时 loop。
即引擎正在把这份快照挂进当前地图上下文、重建会话/玩家槽位时炸的。

## 2.1 这个函数的身份（反汇编补充）

崩溃函数有两个几乎相同的副本：`0x14009D84F0`、`0x14009D9550`，都读 16 个玩家槽位，
最后都跳到共用尾巴 `0x14009D85F0`。尾巴干三件事：

```
1409D8601  mov  DWORD PTR [1444690EC], 8      ; 状态从 5/6/7 直接置 8 —— 会话拆解完成
1409D860B  call 140569F10
1409D8610  mov  rbx,[143BB88C8]               ; 一组 0x30 字节/条的会话记录
...                                          ; 逐条 call 140133EE0 并清空
1409D867A  jmp  140A51300
```

也就是说这一段是「关掉当前会话 / 给存档做快照」的收尾：先把 16 个玩家槽位抄进 `int[16]`，
拆掉会话记录链，再把状态置 8。**抄槽位这一步要求玩家表仍然有效**；
玩家表被清（`1442A8D3A == 0`）时它不判空就抄 —— 崩在这里。

## 2.2 谁把这条路打开了

全装目录里只有一处代码会打开原生存档相关入口：

```
Mods/ArchipelagoTriggers.SC2Mod/Base.SC2Data/APRogue.galaxy:19263
    PlayerSetState(primaryPlayer, c_playerStateRestartEnabled, true);
    UISetGameMenuItemVisible(menuPlayers, c_gameMenuDialogSaveButton, true);
    UISetGameMenuItemVisible(menuPlayers, c_gameMenuDialogLoadButton, true);
    UISetGameMenuItemVisible(menuPlayers, c_gameMenuDialogRestartButton, true);
    TriggerAddEventSaveGame / SaveGameDone / LoadGameDone
    TriggerAddEventGameMenuItemSelected(..., LoadButton / LoadLastButton)
```

`ArchipelagoCore` / `ArchipelagoPatches` / `ArchipelagoPlayer*` 里没有任何一处碰这些菜单项，
grep 结果为空。自定义地图默认不显示 Save/Load，是这层 Slay 代码主动打开的。

因此 mod 侧唯一能动的开关就是这段；它决定用户能不能点到「读取/保存」，
也就决定能不能走到上面那个收尾函数。

## 2.3 三种可选补丁（按代价排序，需要游戏内验证）

| 补丁 | 改哪一行 | 预期 |
|---|---|---|
| P1 只关 Load（保留 Save/Restart） | 删 19265 的 `c_gameMenuDialogLoadButton` 与 19272/19273 的 Load/LoadLast 监听 | 玩家仍能存档，但读不了 → 崩溃入口消失；用来确认「读档」是唯一触发点 |
| P2 关 Restart 状态位 | 删 19263 的 `c_playerStateRestartEnabled` | 若不再崩，说明是「重开快照 + 读档」的组合导致的会话拆解 |
| P3 全关原生存读档 | 删 19263-19274 整段 + Python 侧 `SLAY_EXPERIMENTAL_BATTLE_QUICKLOAD` | 彻底回到启动器旅程快照；这是唯一 100% 不会崩的做法 |

崩溃发生在会话拆解阶段，早于 `LoadGameDone` → `APRG_ClearNativeTransition`，
所以任何 Galaxy 侧「读档后修补」都赶不上，只能在入口处关掉。

## 2.4 为什么 mod/map 侧没有可写的开关（硬证据）

清玩家表的函数是 `0x140640A10`（`.pdata` 边界 `0x140640A10..0x140640F24`），入口就是：

```
140640A29  xor r12d,r12d          ; r12 恒为 0
...
140640E8F  mov BYTE PTR [1442A8D3A], r12b   ; 无条件写 0
```

即整个函数**只会把「玩家表有效」这个标志清零，从不置 1**；它唯一的调用点是
`0x140566509`，落在一个全局拆除例程（`0x140566430..0x14056666E`）里，
那一段是连续几十个 `call 0xXXXX` 的系统销毁序列。

而崩溃函数在标志为 0 时直接 `xor eax,eax` → `movzx ecx,[rax+5]`，不判空。
也就是说：**引擎自己在“拆除会话”时先把玩家表作废，随后又去抄 16 个槽位，抄的时候不判空。**
这条链上没有任何一个输入来自地图、模组或存档的可写字段。

## 2.5 我踩过的坑（后人别重复）

- `Maps/SlayZhCNRuntime/WoL/*.SC2Map` 是**打包 MPQ**；`Maps/ArchipelagoCampaign/**` 是**组件目录**，
  API 的 `create_game` 只接受前者（对目录返回 `InvalidMapPath`）。
- 运行时模组 `Mods/SlayZhCNRuntime/Archipelago*.SC2Mod` 是**构建产物**：
  源目录是 `Mods/Archipelago*.SC2Mod`（组件目录），`slay_mapcache.py` 打包时会把
  `Mods\Archipelago*.SC2Mod` 路径改写成 `Mods\SlayZhCNRuntime\...` 再封成 MPQ，
  署名写在 `*.source.json`（size+mtime+sha256）。直接改源目录后**必须走启动器的 staging**
  （`slay_launch.prepare_files` → `slay_mapcache.priced_mission_map`）才会重新打包；
  绕过 staging 直接 `create_game` 跑的还是旧包 —— 于是任何 mod 侧改动看起来都“无效”。
- `create_game` 不支持用观察者填满 16 槽：`InvalidPlayerSetup: Only 1v1 is supported when using multiple agents`。
- 用 15 个电脑填满 16 槽后再存读，仍然在 `0x9D964C` 崩（GameLoop 93，TESTSAVE6）→ “空槽位”假设排除。

## 3. 已经落地的两个事实

1. **直启脚本黑屏的原因找到了**：`ArchipelagoCore` 的 `AP_Core_mapLoadStart` 会盖一张
   全屏黑图，只有 `initFinished` 置位后 `AP_Core_mapLoadEnd` 才淡出；而正式（非测试地图）模式下
   `initFinished` 只由客户端的聊天握手 `?LoadFinished` 触发
   （`Lib5BD4895D.galaxy:1657` 起、`:2232` 的 `TriggerAddEventChatMessage(..., "?LoadFinished", ...)`）。
   直启脚本没发这条 → 永远黑屏。补上后实测：loop 45→132、单位 33→34、矿 100→115，画面正常。
2. **`Maps/ArchipelagoCampaign/**` 是未打包的组件目录地图**，SC2 的 `create_game` 直接拒绝
   （`InvalidMapPath: ... file doesn't exist`）。API 只能起打包成 MPQ 的地图；
   这也解释了日志里的 `All map files missing from ...\Maps\ArchipelagoCampaign`。

## 4. 还没被证据排除的三种可能

| 假设 | 判别实验 |
|---|---|
| A. 与 mod/map 无关，是引擎 bug，只要用 API（`-listen` + `create_game`）起的局存读档就崩 | **不用启动器**，用官方 SC2 客户端正常开一张关卡，存档→读档；不崩则 A 成立 |
| B. 存档里只写了 1 个玩家槽位，恢复时 16 槽位表有一部分为 NULL | 起局时把 16 个槽位填满（`--fill-computers 15`）再存读；不崩则 B 成立 |
| C. 群岛基底（ArchipelagoCore/Patches/Triggers）某个读档钩子造成的 | 把 `Maps/ArchipelagoCampaign` 打包成 MPQ 后同样存读一次 |

## 5. 工具

- `scripts/native-save-probe.py`：API 起局 + 地图初始化握手 + 事件记录 + 崩溃报告抓取。
  `--no-save-load --hold-seconds N` 只起局并把机器让给人手动存读档；
  `--fill-computers N` 用于假设 B。
- `_技术验证/re/disasm_range.py`、`xref_scan.py`：按 RVA 取字节 / 扫 RIP 相对引用，
  用于在 `SC2_x64.exe`（无 PDB）上复现上面的反汇编。
## 6. 完整排除矩阵（每格都实测过，崩溃字节始终一致）

| # | 切的是什么 | 具体改动 | 结果 |
|---|---|---|---|
| A | mod 存读档回调 | 摘 `TriggerAddEventSaveGame`/`SaveGameDone` | 崩 |
| B | mod 菜单/读档监听 | 摘 `GameMenuItemSelected`/`LoadGameDone` | 崩 |
| C | mod 依赖（虫心） | 摘 `Campaigns\Swarm`+`SwarmStory` | 崩 |
| D | 地图 | 换 `ap_liberation_day` | 崩 |
| E | 重开状态位 | 摘 `c_playerStateRestartEnabled` | 崩 |
| F | 菜单可见性 | 摘三条 `UISetGameMenuItemVisible`（入口仍存在，是引擎自带） | 崩 |
| G | 难度逐槽写入 | `PlayerSetDifficulty` 只对真实玩家 | 崩 |
| H | 颜色逐槽写入 | `PlayerSetColorIndex`/rainbow 只对真实玩家 | 崩 |
| L | 全屏黑幕 Dialog | 摘 `AP_Core_mapLoadStart` 的 DialogCreate 块 | 崩 |
| M | TradeSystem 依赖 | 摘 `ArchipelagoTradeSystem` | 崩 |
| N | Slay 层初始化 | `APRogue_Init()` 不执行（整层不注册） | 崩 |
| O | Core 触发器 | `lib5BD4895D_InitTriggers()` 不执行 | 崩 |
| P | 地图战役依赖 | 去掉 `Campaigns\Liberty*` 的副本图 | 崩 |
| Q | 存档内容 | 原样重打包 / 改字符串 / 旧构建档 / 交叉 `save.details` | 全崩 |
| R | 完全原版 | 全部还原后 | 崩 |

→ mod/map/存档三个轴都已切到“再切就编译不过或图起不来”的边界。

## 7. 已定位的引擎调用链（反汇编）

```
主循环 0x14010D867
  → thunk 0x1413CA240
    → 更新例程 0x1413C61F0        每帧更新
      → 0x1409D9550              抄 16 个玩家槽位
        → 0x9D964C movzx ecx,[rax+5]   rax == 0 → 崩
```

把玩家表作废的拆除例程 `0x140566430` **不在这条链上**：拆除先发生，之后引擎又跑了一帧更新。

