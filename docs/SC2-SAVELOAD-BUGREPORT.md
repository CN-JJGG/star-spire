# SC2 国服客户端：自定义地图存档读取必然崩溃（ACCESS_VIOLATION）

## 环境
- 客户端：网易国服，版本 5.0.17.98370（.build.info Version=5.0.17.98370，CDN=blzdist-s2.necdn.leihuo.netease.com）
- 安装：D:\Game\BLZ\StarCraft II，同时存在 Versions/Base97579 与 Versions/Base98370
- 启动：SC2_x64.exe -listen 127.0.0.1 -port <p> -dataDir "D:\Game\BLZ\StarCraft II" -tempDir <t> -displayMode 0 -windowwidth 1280 -windowheight 720
- 地图：Maps/SlayZhCNRuntime/WoL/*.SC2Map（打包 MPQ，依赖 Mods/SlayZhCNRuntime/Archipelago*.SC2Mod）

## 复现
1. 以 -listen 方式起任意一张上述地图，1 名 Participant（create_game + join_game）；
2. 游戏内 ESC 菜单 → 保存（生成 Documents/StarCraft II/Saves/Multiplayer/*.SC2Save）；
3. ESC 菜单 → 读取该存档 → 进程立即 ACCESS_VIOLATION 退出。

## 崩溃数据（16 次复现，逐字节一致）
```
<ErrorType>   ACCESS_VIOLATION (0xC0000005)
Summary       reading from 0x0000000000000005
Fault         SC2_x64.exe+0x9D964C
Code bytes    0F B6 48 05  FE C9 80 F9 01  77 0A  0F BE 48 06
              movzx ecx, BYTE PTR [rax+5]      ; rax == 0
Stack         +0x9D964C <- +0x13C664D <- +0xD289D7 <- +0x127993 <- +0x9286CE <- +0xCFE94C <- ...
Archives      priority 0, MPQ, .../Saves/Multiplayer/<所加载的档>.SC2Save
GameLoop      等于存档内的 loop（不是崩溃时的实时 loop）
```

## 出错逻辑（反汇编）
```
1409D9635  cmp  BYTE PTR [1442A8D3A],0     ; 全局“玩家槽位表有效”标志
1409D963C  jne  1409D9642
1409D963E  xor  eax,eax                    ; 标志为 0 → 指针置 NULL
1409D9640  jmp  1409D964C
1409D9642  ...
1409D9647  call 140629F60                  ; 取第 i 个槽位对象（i = 0..15）
1409D964C  movzx ecx,BYTE PTR [rax+0x5]    ; ← 空指针解引用
```
该标志只由 0x140640A10（函数边界 0x140640A10..0x140640F24）写入，入口即 xor r12d,r12d，
mov BYTE PTR [1442A8D3A], r12b 无条件写 0；唯一调用点在全局拆除例程 0x140566430..0x14056666E 内（0x140566509）。
即：读档前拆会话把玩家表作废，随后抄 16 个槽位时未判空。

## 已排除的变量（同一崩溃字节、16 次）
| 变量 | 改动 | 结果 |
|---|---|---|
| mod Galaxy | 去掉 SaveGame/SaveGameDone 回调 | 照崩 |
| mod Galaxy | 再去掉菜单选择/读档完成监听 | 照崩 |
| mod 依赖 | 去掉 Campaigns\Swarm/SwarmStory | 照崩 |
| mod 状态位 | 去掉 c_playerStateRestartEnabled | 照崩 |
| 地图 | 换成 ap_liberation_day | 照崩 |
| 存档内容 | 原样重打包 / 改字符串 / 旧构建的档 / 交叉替换 save.details | 全部照崩 |

结论：崩溃与地图内容、模组 Galaxy 代码、存档内容均无关；只与“自定义地图 + 该客户端读档”这一组合有关。

## 期望
读档应正常恢复；即使不支持自定义地图存档，也应给出提示而不是进程崩溃。